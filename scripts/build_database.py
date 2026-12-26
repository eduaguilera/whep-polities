#!/usr/bin/env python3
"""
Build data/final/polities_database.{csv,gpkg} from the wiki.

The wiki (wiki/polities/*.md) is the source of truth. Each page's YAML
frontmatter declares identity + an optional polygon binding:

    polygon_source: <slug from scripts/sources.yaml>
    polygon_feature_id: <matches the source's id_column>
    polygon_feature_year: <int, for temporal sources>

For every polity page:
  1. Parse frontmatter.
  2. If polygon_source is set, look up the source in sources.yaml.
  3. Open the source file (must exist at the declared path), find the
     feature where id_column == polygon_feature_id (cast to id_type)
     and, if the source has a temporal block, start <= year <= end (or
     start == year, per match_year policy).
  4. Attach the geometry to the polity row.

Outputs:
  data/final/polities_database.csv    — one row per wiki page
  data/final/polities_database.gpkg   — same rows + geometry (where present)

Missing polygons are logged but don't abort the build. The master GPKG
size is controlled by the simplification step (--simplify-tolerance).
"""

from __future__ import annotations
import argparse
import datetime
import io
import math
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

import yaml
from osgeo import ogr, osr

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)
from _common import atomic_write_text  # noqa: E402  (needs the path above)
import spherical_edges  # noqa: E402  (needs the path above)

ogr.UseExceptions()
osr.UseExceptions()

REPO_ROOT = Path(__file__).resolve().parent.parent
WIKI_DIR = REPO_ROOT / "wiki" / "polities"
SOURCES_YAML = REPO_ROOT / "scripts" / "sources.yaml"
OUT_DIR = REPO_ROOT / "data" / "final"

# ---------------------------------------------------------------------------
# Frontmatter parsing
# ---------------------------------------------------------------------------

_FM_OPEN_RE = re.compile(r"^---[ \t]*\n")
_FM_CLOSE_RE = re.compile(r"^---[ \t]*(?:\n|$)", re.MULTILINE)


def parse_frontmatter(md_path: Path) -> dict[str, Any] | None:
    text = md_path.read_text(encoding="utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    m_open = _FM_OPEN_RE.match(text)
    if not m_open:
        return None
    m_close = _FM_CLOSE_RE.search(text, m_open.end())
    if not m_close:
        return None
    fm_text = text[m_open.end():m_close.start()]
    try:
        parsed = yaml.safe_load(fm_text)
    except yaml.YAMLError as e:
        print(f"  ! YAML error in {md_path.name}: {e}", file=sys.stderr)
        return None
    if parsed is None:
        return {}
    if not isinstance(parsed, dict):
        print(
            f"  ! Non-mapping YAML frontmatter in {md_path.name}: {type(parsed).__name__}",
            file=sys.stderr,
        )
        return None
    return parsed


# ---------------------------------------------------------------------------
# Source loading
# ---------------------------------------------------------------------------

def load_sources_config() -> dict[str, dict[str, Any]]:
    with open(SOURCES_YAML, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    if not isinstance(cfg, dict) or not isinstance(cfg.get("sources"), dict):
        raise ValueError(f"{SOURCES_YAML} must define a top-level 'sources' mapping")
    return cfg["sources"]


_DATE_RE = re.compile(r"^\s*(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?:$|[T\s].*)")
_YEAR_RE = re.compile(r"^\s*(-?\d+)(?:$|[.\s/-].*)")


def _parse_year(value: Any) -> int | None:
    """Parse an integer year from an int, finite float, date, or year/date string."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (datetime.datetime, datetime.date)):
        return value.year
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if math.isfinite(value) else None
    m = _YEAR_RE.match(str(value))
    if not m:
        return None
    return int(m.group(1))


def _date_key(value: Any) -> tuple[int, int, int] | None:
    """Normalise a date to a comparable (y, m, d), or None if it is not one.

    Accepts what actually turns up: `datetime.date` (YAML parses an unquoted
    `1919-09-10` as one), the wiki's `YYYY-MM-DD` string, and CShapes' own
    `YYYY/MM/DD` shapefile text. A bare year is deliberately NOT accepted -- a
    year is what `polygon_feature_year` is for, and silently reading `1919` as
    1919-01-01 would invent a precision nobody declared.
    """
    if value is None:
        return None
    if isinstance(value, datetime.datetime):
        value = value.date()
    if isinstance(value, datetime.date):
        return (value.year, value.month, value.day)
    m = _DATE_RE.match(str(value))
    if not m:
        return None
    y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    try:
        datetime.date(y, mo, d)
    except ValueError:
        return None
    return (y, mo, d)


class SourceReader:
    """Cache of opened OGR layers, one per source."""

    def __init__(self, sources_cfg: dict[str, dict[str, Any]]):
        self.cfg = sources_cfg
        self._layers: dict[str, ogr.Layer] = {}
        self._datasets: dict[str, Any] = {}  # hold refs so layers stay alive

    def get_layer(self, slug: str) -> ogr.Layer | None:
        if slug in self._layers:
            return self._layers[slug]
        if slug not in self.cfg:
            return None
        entry = self.cfg[slug]
        path = REPO_ROOT / entry["file"]
        if not path.exists():
            return None
        ds = ogr.Open(str(path))
        if ds is None:
            return None
        layer_name = entry.get("layer")
        lyr = ds.GetLayerByName(layer_name) if layer_name else ds.GetLayer(0)
        if lyr is None:
            return None
        self._datasets[slug] = ds
        self._layers[slug] = lyr
        return lyr

    def find_feature(
        self, slug: str, feature_id: Any, feature_year: int | None,
        feature_date: Any = None,
    ) -> ogr.Feature | None:
        entry = self.cfg.get(slug)
        if entry is None:
            return None
        lyr = self.get_layer(slug)
        if lyr is None:
            return None

        if feature_id is None:
            return None
        id_col = entry["id_column"]
        id_type = entry.get("id_type", "str")
        temporal = entry.get("temporal")

        # Cast wiki value to the column type.
        if id_type == "int":
            if isinstance(feature_id, bool):
                return None
            try:
                fid_val = int(feature_id)
            except (TypeError, ValueError):
                return None
        else:
            fid_val = str(feature_id)

        query_year: int | None = None
        if feature_year is not None:
            query_year = _parse_year(feature_year)
            if query_year is None:
                return None

        match_policy = None
        if temporal is not None and query_year is not None:
            match_policy = temporal.get("match_year", "within")
            if match_policy not in ("within", "exact_start"):
                raise ValueError(
                    f"unknown match_year policy {match_policy!r} for source {slug!r}"
                )

        # Collect all features that match the id (and temporal window),
        # then break ties by preferring the feature whose start-year equals
        # the queried year. This disambiguates cases like CShapes where two
        # adjacent time-steps share a boundary year (e.g. gwcode 380 has
        # both 1886-1905 and 1905-2019; for year=1905 we want the 1905-one).
        #
        # A YEAR is not always expressive enough. CShapes subdivides some calendar
        # years into three or more steps, and then every candidate shares its years
        # with a neighbour, so NO polygon_feature_year can single one out and the
        # binding is decided by shapefile row order -- issue 100's mechanism. Two rows
        # were in exactly that position (ROU-1919-1920, F228-1920-1921). Those pages
        # may declare `polygon_feature_date: YYYY-MM-DD`, and when the source config
        # names full-date columns the candidates are narrowed by DAY before the
        # year tie-break runs. A date that lands inside exactly one step decides the
        # binding by the data.
        feature_date_key = _date_key(feature_date)
        date_cols = None
        if temporal is not None and feature_date_key is not None:
            sc = temporal.get("start_date_column")
            ec = temporal.get("end_date_column")
            if sc and ec:
                date_cols = (sc, ec)
        candidates = []
        lyr.ResetReading()
        for feat in lyr:
            v = feat.GetField(id_col)
            if v is None:
                continue
            if id_type == "int":
                if isinstance(v, bool):
                    continue
                try:
                    if int(v) != fid_val:
                        continue
                except (TypeError, ValueError):
                    continue
            else:
                if str(v) != fid_val:
                    continue

            s_year = e_year = None
            if temporal is not None and query_year is not None:
                s = feat.GetField(temporal["start_column"])
                e = feat.GetField(temporal["end_column"])
                s_year = _parse_year(s)
                e_year = _parse_year(e)
                if s_year is None or e_year is None:
                    continue
                if match_policy == "within":
                    if not (s_year <= query_year <= e_year):
                        continue
                elif match_policy == "exact_start":
                    if s_year != query_year:
                        continue
            d_span = None
            if date_cols is not None:
                ds = _date_key(feat.GetField(date_cols[0]))
                de = _date_key(feat.GetField(date_cols[1]))
                if ds is not None and de is not None:
                    d_span = (ds, de)
            candidates.append((feat.Clone(), s_year, d_span))

        if not candidates:
            return None
        # Narrow by the declared DAY first, where one was declared and the source
        # carries full dates. Only a UNIQUE hit is allowed to decide: if a date
        # somehow lands in two spans, or in none, fall through to the year logic
        # rather than silently taking the first again.
        if feature_date_key is not None:
            on_date = [c for c in candidates
                       if c[2] is not None and c[2][0] <= feature_date_key <= c[2][1]]
            if len(on_date) == 1:
                return on_date[0][0]
        # Prefer features where start_year == queried year.
        if query_year is not None:
            exact = [f for f, s, _d in candidates if s == query_year]
            if exact:
                return exact[0]
        return candidates[0][0]


# ---------------------------------------------------------------------------
# CSV columns (order matches the existing polities_database.csv)
# ---------------------------------------------------------------------------

# CSV column → wiki-frontmatter key. The wiki uses short Obsidian-friendly
# names (iso3, type, cow); the CSV uses the longer names the downstream
# pipelines/pre1961-matching/ expects (iso3_code, polity_type, cow_code).
CSV_COLUMN_TO_FM_KEY = {
    "polity_code": "polity_code",
    "polity_name": "polity_name",
    "start_year":  "start_year",
    "end_year":    "end_year",
    "polity_type": "type",
    "iso3_code":   "iso3",
    "cow_code":    "cow",
    "continent":   "continent",
    "wiki_status": "status",
    "last_ingest": "last_ingest",
    "polygon_source":       "polygon_source",
    "polygon_feature_id":   "polygon_feature_id",
    "polygon_feature_year": "polygon_feature_year",
    "polygon_status":       "polygon_status",
    "polygon_area_km2":     "polygon_area_km2",
    "predecessor":          "predecessor",
    "successor":            "successor",
    # APPENDED, not inserted next to polygon_feature_year, because the schema
    # contract pins column ORDER for consumers that read by position; a new column
    # at the end shifts nothing. It is published rather than left in the wiki
    # because it is LOAD-BEARING: where it is set, find_feature narrows the source's
    # candidate steps by day, so this value decides which geometry ships (issue
    # 100). A published binding whose deciding input is unpublished cannot be
    # reproduced from data/final/ at all. Empty on every row that does not need it.
    "polygon_feature_date": "polygon_feature_date",
    # APPENDED for the same reason, by issue 600 (schema contract version 2, updated in version 3).
    # `polygon_area_km2` is now deterministically computed from the shipped GeoPackage geometry as
    # WGS84 ellipsoidal geodesic area (km2, rounded to 0.01), with `polygon_area_source` set to
    # `geodesic_wgs84` (and both blank for rows without geometry). Independent published/stated
    # areas declared in wiki frontmatter (`source-stated`, `official-gazetteer`,
    # `derived-arithmetic`) or explicit frontmatter `stated_area_km2` are carried strictly in
    # `stated_area_km2`.
    "polygon_area_source":  "polygon_area_source",
    "stated_area_km2":      "stated_area_km2",
}
CSV_COLUMNS = list(CSV_COLUMN_TO_FM_KEY.keys())

# Published provenance token written for every row whose `polygon_area_km2` was computed
# deterministically from its shipped GeoPackage geometry on the WGS84 ellipsoid (issue 600, WP-P6b).
PUBLISHED_POLYGON_AREA_SOURCE = "geodesic_wgs84"

# Where a wiki-frontmatter declared `polygon_area_km2` came from (issue 600). Required on wiki pages
# whenever a legacy frontmatter `polygon_area_km2` is set, empty whenever it is not.
#
#   measured-from-polygon  read off the row's own geometry (legacy; superseded on publish by
#                          deterministic `geodesic_wgs84`).
#   source-stated          a yearbook / dataset figure (FAO, IIA, the CShapes `area` attribute).
#   official-gazetteer     an official land area (national statistics office, CIA Factbook, ...).
#   derived-arithmetic     a sum/difference of published figures (island areas added up).
#   unrecorded             a legacy figure whose origin the page does not say. A CEILING, not a
#                          category to grow: new pages must pick one of the independent sources or
#                          write `stated_area_km2` directly.
POLYGON_AREA_SOURCE_VOCABULARY = (
    "measured-from-polygon", "source-stated", "official-gazetteer",
    "derived-arithmetic", "unrecorded",
)
# The wiki-frontmatter declared figures that are independent of the row's own polygon, and so are
# published as `stated_area_km2`. `unrecorded` is excluded: nothing shows it is independent.
POLYGON_AREA_INDEPENDENT = frozenset(
    {"source-stated", "official-gazetteer", "derived-arithmetic"}
)


def flatten_row(fm: dict[str, Any]) -> dict[str, Any]:
    row = {}
    for col, fm_key in CSV_COLUMN_TO_FM_KEY.items():
        v = fm.get(fm_key)
        if isinstance(v, list):
            v = "; ".join(str(x) for x in v)
        # YAML reads an unquoted `1919-09-10` as a date object. Publish it as the
        # ISO text it was written as, so the CSV and the GeoPackage's string field
        # carry the identical spelling.
        if isinstance(v, datetime.datetime):
            v = v.date()
        if isinstance(v, datetime.date):
            v = v.isoformat()
        v = "" if v is None else v
        # A frontmatter value of `NA` means missing, but YAML reads it as the
        # STRING "NA", so it reached the published CSV as text that looks present.
        # The database therefore carried two spellings of missing in one column:
        # iso3_code had 79 rows of "NA" and 3 empty, cow_code 185 and 31. A
        # consumer checking `== ""` found 3 of 82 missing ISO3 codes, and any
        # `!is.na(iso3)` guard treated 79 rows as carrying a valid code — which the
        # ISO3-keyed bridges in the WHEP package do (see eduaguilera/whep#382,
        # where the same artifact had to be undone on the reading side).
        #
        # Normalised here rather than across 266 wiki pages: `NA` is a fine thing
        # to write by hand, and the published artifact is where consistency
        # matters. "NA" is not a legitimate value for any of these fields —
        # Namibia is NAM, not NA.
        if isinstance(v, str) and v.strip() == "NA":
            v = ""
        row[col] = v
    # Preserve independent published/stated areas strictly in `stated_area_km2`: either an explicit
    # frontmatter `stated_area_km2`, or a legacy frontmatter `polygon_area_km2` tagged with an
    # independent `polygon_area_source`. `polygon_area_km2` itself is overwritten deterministically
    # from the shipped GeoPackage geometry by `apply_geodesic_polygon_areas()`.
    explicit_stated = str(row.get("stated_area_km2", "")).strip()
    if explicit_stated:
        row["stated_area_km2"] = explicit_stated
    elif str(row.get("polygon_area_source", "")).strip() in POLYGON_AREA_INDEPENDENT:
        row["stated_area_km2"] = row.get("polygon_area_km2", "")
    else:
        row["stated_area_km2"] = ""
    return row


# ---------------------------------------------------------------------------
# GeoPackage writer
# ---------------------------------------------------------------------------

def existing_geometry_count(path: Path) -> int | None:
    """How many non-empty geometries the GeoPackage at `path` already holds."""
    if not path.exists():
        return None
    ds = None
    try:
        ds = ogr.Open(str(path))
        if ds is None or ds.GetLayerCount() == 0:
            return None
        lyr = ds.GetLayer(0)
        if lyr is None:
            return None
        n = sum(1 for f in lyr
                if (g := f.GetGeometryRef()) is not None and not g.IsEmpty())
        lyr = None
        return n
    except Exception:
        return None
    finally:
        ds = None




# The MEASURED WGS84 ellipsoidal geodesic area of the shipped geometry (issue 600, WP-P6b).
# Computed identically for both `polygon_area_km2` (CSV + GeoPackage, formatted to 0.01 km2) and
# `computed_polygon_area_km2` (GeoPackage numeric mirror, rounded to 0.01 km2) using
# `pyproj.Geod(ellps="WGS84")` per-ring orientation-invariant geodesic area so clockwise vs
# counter-clockwise polygon parts never cancel each other out.
COMPUTED_AREA_FIELD = "computed_polygon_area_km2"
_WGS84_GEOD: list = []


def _get_wgs84_geod():
    if not _WGS84_GEOD:
        import pyproj
        _WGS84_GEOD.append(pyproj.Geod(ellps="WGS84"))
    return _WGS84_GEOD[0]


def _ring_geodesic_area_m2(ring: ogr.Geometry, geod) -> float:
    pts = ring.GetPoints()
    if not pts or len(pts) < 3:
        return 0.0
    lons, lats = zip(*((p[0], p[1]) for p in pts))
    area, _ = geod.polygon_area_perimeter(lons, lats)
    return abs(area)


def _geom_geodesic_area_m2(geom: ogr.Geometry, geod) -> float:
    flat = ogr.GT_Flatten(geom.GetGeometryType())
    if flat == ogr.wkbPolygon:
        if geom.GetGeometryCount() == 0:
            return 0.0
        ext = _ring_geodesic_area_m2(geom.GetGeometryRef(0), geod)
        holes = sum(
            _ring_geodesic_area_m2(geom.GetGeometryRef(i), geod)
            for i in range(1, geom.GetGeometryCount())
        )
        return max(ext - holes, 0.0)
    if flat in (ogr.wkbMultiPolygon, ogr.wkbGeometryCollection):
        return sum(
            _geom_geodesic_area_m2(geom.GetGeometryRef(i), geod)
            for i in range(geom.GetGeometryCount())
        )
    return 0.0


def geodesic_area_km2(geom: ogr.Geometry | None) -> float | None:
    """Ellipsoidal geodesic area of `geom` on WGS84, km2, rounded to 0.01. None when absent."""
    if geom is None or geom.IsEmpty():
        return None
    geod = _get_wgs84_geod()
    return round(_geom_geodesic_area_m2(geom, geod) / 1e6, 2)


def computed_area_km2(geom: ogr.Geometry | None) -> float | None:
    """Canonical published polygon area in km2 (WGS84 ellipsoidal geodesic, rounded to 0.01)."""
    return geodesic_area_km2(geom)


def format_geodesic_area(area_km2: float | None) -> str:
    """Format a geodesic km2 area cleanly to 2 decimal places, or empty string when absent."""
    return "" if area_km2 is None else f"{area_km2:.2f}"


def gpkg_geodesic_areas(gpkg_path: Path) -> dict[str, float]:
    """Compute `{polity_code: geodesic_area_km2}` for every polygonal feature in `gpkg_path`."""
    if not gpkg_path.exists():
        return {}
    try:
        ds = ogr.Open(str(gpkg_path))
    except RuntimeError:
        return {}
    if ds is None or ds.GetLayerCount() == 0:
        ds = None
        return {}
    lyr = ds.GetLayer(0)
    if lyr is None:
        ds = None
        return {}
    out: dict[str, float] = {}
    lyr.ResetReading()
    for feat in lyr:
        code = feat.GetField("polity_code")
        geom = feat.GetGeometryRef()
        area = geodesic_area_km2(geom)
        if code and area is not None:
            out[code] = area
    lyr = None
    ds = None
    return out


def apply_geodesic_polygon_areas(
    rows: list[dict[str, Any]], areas: dict[str, float]
) -> None:
    """Populate `polygon_area_km2` and `polygon_area_source` deterministically from `areas`.

    Rows with a polygonal geometry receive their WGS84 geodesic km2 area and
    `polygon_area_source = "geodesic_wgs84"`. Geometry-less (`unassigned`) rows stay blank.
    `stated_area_km2` is left untouched.
    """
    for row in rows:
        area = areas.get(row["polity_code"])
        if area is not None:
            row["polygon_area_km2"] = format_geodesic_area(area)
            row["polygon_area_source"] = PUBLISHED_POLYGON_AREA_SOURCE
        else:
            row["polygon_area_km2"] = ""
            row["polygon_area_source"] = ""


def gpkg_attribute_mismatches(
    rows: list[dict[str, Any]],
    gpkg_path: Path,
    geom_areas: dict[str, float] | None = None,
) -> list[tuple[str, str, Any, Any]]:
    """Non-geometry fields where the GeoPackage disagrees with the wiki/computed rows.

    Returns (polity_code, field, in_gpkg, expected). Empty when the file is
    absent — a missing GeoPackage is checked separately by the caller.
    """
    if not gpkg_path.exists():
        return []
    try:
        ds = ogr.Open(str(gpkg_path))
    except RuntimeError as exc:
        return [("<gpkg>", "<layer>", f"unreadable ({exc})", "valid GeoPackage")]
    if ds is None or ds.GetLayerCount() == 0:
        ds = None
        return [("<gpkg>", "<layer>", "missing layer 0", "polities layer")]
    lyr = ds.GetLayer(0)
    if lyr is None:
        ds = None
        return [("<gpkg>", "<layer>", "missing layer 0", "polities layer")]
    by_code = {r["polity_code"]: r for r in rows}
    fields = [lyr.GetLayerDefn().GetFieldDefn(i).GetName()
              for i in range(lyr.GetLayerDefn().GetFieldCount())]
    out: list[tuple[str, str, Any, Any]] = []
    expected_fields = list(CSV_COLUMNS) + (
        [COMPUTED_AREA_FIELD] if geom_areas is not None else []
    )
    for missing_col in expected_fields:
        if missing_col not in fields:
            out.append(("<schema>", missing_col, "missing from gpkg", "required column"))
    seen_in_gpkg: set[str] = set()
    lyr.ResetReading()
    for feat in lyr:
        code = feat.GetField("polity_code") if "polity_code" in fields else None
        row = by_code.get(code)
        if row is None:
            out.append((code, "<row>", "present in gpkg", "absent from the wiki"))
            continue
        if code in seen_in_gpkg:
            out.append((code, "<row>", "duplicate in gpkg", "unique in the wiki"))
            continue
        seen_in_gpkg.add(code)
        if geom_areas is not None and COMPUTED_AREA_FIELD in fields:
            want_a = geom_areas.get(code)
            have_a = feat.GetField(COMPUTED_AREA_FIELD)
            if want_a != have_a and not (
                want_a is not None and have_a is not None and abs(want_a - have_a) < 0.005
            ):
                out.append((code, COMPUTED_AREA_FIELD, have_a, want_a))
        for f in fields:
            if f not in row:
                continue
            have, want = feat.GetField(f), row.get(f, "")
            if f in ("start_year", "end_year"):
                want_s = str(want).strip()
                if not want_s:
                    want_v = None
                else:
                    try:
                        want_v = int(want_s)
                    except ValueError:
                        out.append((code, f, have, want))
                        continue
                if have != want_v:
                    out.append((code, f, have, want_v))
                continue
            have_s = "" if have is None else str(have)
            want_s = "" if want is None else str(want)
            if have_s != want_s:
                out.append((code, f, have_s, want_s))
    for missing_code in sorted(set(by_code) - seen_in_gpkg):
        out.append((missing_code, "<row>", "absent from gpkg", "present in the wiki"))
    lyr = None
    ds = None
    return out


def _gpkg_polity_codes_match(
    rows: list[dict[str, Any]], out_path: Path
) -> tuple[bool, str]:
    """Verify `out_path` opens cleanly and has the exact unique polity set of `rows`."""
    if not out_path.exists():
        return False, "  (no GeoPackage to sync)"
    try:
        ds = ogr.Open(str(out_path), update=0)
    except RuntimeError as exc:
        return False, f"  (GeoPackage could not be opened for attribute sync: {exc})"
    if ds is None or ds.GetLayerCount() == 0:
        ds = None
        return False, "  (GeoPackage could not be opened for attribute sync)"
    lyr = ds.GetLayer(0)
    if lyr is None:
        ds = None
        return False, "  (GeoPackage has no readable layer 0)"
    codes_list: list[Any] = []
    lyr.ResetReading()
    for feat in lyr:
        codes_list.append(feat.GetField("polity_code"))
    lyr = None
    ds = None
    codes_in_file = set(codes_list)
    expected_codes = {r["polity_code"] for r in rows}
    if len(codes_list) != len(codes_in_file) or codes_in_file != expected_codes:
        return (
            False,
            "  ATTRIBUTES NOT SYNCED: the GeoPackage holds a different set of "
            "polities than the wiki, so a full rebuild is required.",
        )
    return True, ""


def sync_gpkg_attributes(
    rows: list[dict[str, Any]],
    out_path: Path,
    geom_areas: dict[str, float] | None = None,
) -> str:
    """Update the GeoPackage's non-geometry fields from `rows`, in place.

    Only safe when both sides describe the same set of polities: if the row set
    differs, the shape of the table has changed and a real rebuild is needed, so
    this declines rather than guessing.

    Returns a one-line summary for the caller's message.
    """
    ok, reason = _gpkg_polity_codes_match(rows, out_path)
    if not ok:
        return reason
    from osgeo import gdal
    gdal.SetConfigOption("OGR_CURRENT_DATE", GPKG_FIXED_TIMESTAMP)

    # Schema first, on a handle that has read nothing: adding columns to a layer that has already
    # been iterated aborts GDAL when the dataset closes (issue 600).
    try:
        ds = ogr.Open(str(out_path), update=1)
    except RuntimeError:
        return "  (GeoPackage could not be opened for attribute sync)"
    if ds is None or ds.GetLayerCount() == 0:
        ds = None
        return "  (GeoPackage could not be opened for attribute sync)"
    lyr = ds.GetLayer(0)
    have_fields = [lyr.GetLayerDefn().GetFieldDefn(i).GetName()
                   for i in range(lyr.GetLayerDefn().GetFieldCount())]
    added_field = False
    for col in CSV_COLUMNS:
        if col not in have_fields:
            ftype = ogr.OFTInteger if col in ("start_year", "end_year") else ogr.OFTString
            lyr.CreateField(ogr.FieldDefn(col, ftype))
            added_field = True
    if COMPUTED_AREA_FIELD not in have_fields:
        lyr.CreateField(ogr.FieldDefn(COMPUTED_AREA_FIELD, ogr.OFTReal))
        added_field = True
    if added_field:
        lyr = None
        ds = None
        ds = ogr.Open(str(out_path), update=1)
        lyr = ds.GetLayer(0)

    by_code = {r["polity_code"]: r for r in rows}

    fields = [lyr.GetLayerDefn().GetFieldDefn(i).GetName()
              for i in range(lyr.GetLayerDefn().GetFieldCount())]
    changed = 0
    changed_codes: list[str] = []
    pending: list = []
    lyr.ResetReading()
    for feat in lyr:
        code = feat.GetField("polity_code")
        row = by_code[code]
        dirty = False
        want_area = (
            geom_areas.get(code) if geom_areas is not None
            else computed_area_km2(feat.GetGeometryRef())
        )
        have_area = feat.GetField(COMPUTED_AREA_FIELD)
        if want_area != have_area and not (
            want_area is not None and have_area is not None and abs(want_area - have_area) < 0.005
        ):
            if want_area is None:
                feat.SetFieldNull(COMPUTED_AREA_FIELD)
            else:
                feat.SetField(COMPUTED_AREA_FIELD, want_area)
            dirty = True
        for f in fields:
            if f not in row:
                continue
            want = row.get(f, "")
            have = feat.GetField(f)
            if f in ("start_year", "end_year"):
                want_v = int(want) if str(want).strip() else None
                if have != want_v:
                    feat.SetField(f, want_v) if want_v is not None else feat.SetFieldNull(f)
                    dirty = True
                continue
            want_s = "" if want is None else str(want)
            have_s = "" if have is None else str(have)
            # Store empty values as NULL, never empty STRING, matching OGR writes.
            needs_null = want_s == "" and have is not None
            if have_s != want_s or needs_null:
                if want_s == "":
                    feat.SetFieldNull(f)
                else:
                    feat.SetField(f, want_s)
                dirty = True
        if dirty:
            # Collected and written AFTER the read loop: writing while a cursor is open over a
            # table in which most rows change aborts GDAL (free(): invalid pointer).
            pending.append(feat.Clone())
            changed += 1
            changed_codes.append(code)
    for feat in pending:
        lyr.SetFeature(feat)
    pending = feat = lyr = None
    ds = None
    if changed:
        # An in-place rewrite of most rows leaves the old pages on the freelist; reclaim them.
        import sqlite3
        con = sqlite3.connect(str(out_path))
        try:
            con.isolation_level = None
            con.execute("VACUUM")
        finally:
            con.close()
    if changed == 0:
        return "  Attributes already matched the wiki; geometries untouched."
    return (f"  SYNCED {changed} row(s)' attributes in place (geometries "
            f"untouched): {', '.join(sorted(changed_codes)[:8])}"
            + (" ..." if changed > 8 else ""))


def load_s2_repair():
    """The polygon repair from scripts/repair_s2_polygons.py, or a no-op that warns.

    Imported lazily and tolerantly rather than at module scope. `--check` runs in CI
    and touches no geometry, and this builder is otherwise pure GDAL, so a missing
    shapely or spherely must not stop a wiki-to-CSV comparison. When the repair IS
    unavailable the rebuild still succeeds and says so loudly -- and
    validate_s2_polygons.py is the backstop that fails in CI if an unrepaired polygon
    reaches the committed GeoPackage.
    """
    if _SCRIPTS_DIR not in sys.path:
        sys.path.insert(0, _SCRIPTS_DIR)
    try:
        import shapely  # noqa: F401 - repair_wkb imports these lazily, so probe here
        import spherely  # noqa: F401

        from repair_s2_polygons import repair_wkb
    except ImportError as exc:
        print(
            f"  ! s2 polygon repair unavailable ({exc}); geometries written as-is. "
            f"Install shapely+spherely (requirements-ci.txt) or "
            f"validate_s2_polygons.py will fail.",
            file=sys.stderr,
        )
        return lambda wkb: None
    return repair_wkb


def load_s2_check():
    """A predicate `wkb -> bool`: can s2 load this, or the repair make it loadable?

    Used by the simplification ladder, which has to know whether a tolerance produced a
    geometry the repair below can still rescue. Unavailable dependencies degrade to "yes"
    -- same tolerance as load_s2_repair, same backstop.
    """
    if _SCRIPTS_DIR not in sys.path:
        sys.path.insert(0, _SCRIPTS_DIR)
    try:
        import shapely
        import spherely  # noqa: F401

        from repair_s2_polygons import repair_geometry, s2_failure
    except ImportError:
        return None

    def ok(wkb: bytes) -> bool:
        geom = shapely.from_wkb(wkb)
        if s2_failure(geom) is None:
            return True
        return s2_failure(repair_geometry(geom)) is None

    return ok


def densify_planar_edges(geom: ogr.Geometry, tolerance_deg: float) -> ogr.Geometry:
    """Insert vertices so each edge's GREAT CIRCLE tracks the line it was drawn as.

    Every source here is a planar product: a straight treaty border is two
    vertices, and a planar viewer joins them with the straight line the treaty
    describes. A consumer using s2 -- which `sf` does by default, and which any
    geodesic area requires -- joins them with a GREAT CIRCLE instead, and between
    two points at equal latitude that bulges poleward. The published 49th-parallel
    US/Canada border was one segment 27.6 degrees wide, so it rendered as an arc
    reaching 49.83 and booked 12.33 Mha of Canadian prairie to the United States
    (eduaguilera/whep#529).

    THIS MUST RUN AFTER SIMPLIFICATION, not before, and the ordering is the whole
    fix rather than a detail. Douglas-Peucker measures deviation from the chord in
    PLANAR degrees, so vertices lying on the chord are the first thing it deletes
    -- and that is how the worst case in this database was created rather than
    inherited: CShapes 2.0 stores that border with 124 vertices, widest gap 1.95
    degrees, and `SimplifyPreserveTopology(0.01)` collapses all 124 into one
    chord. Densifying first would simply hand DP more vertices to delete.

    Planar-side this is a no-op by construction -- the inserted points lie exactly
    ON the existing segment, so planar area is unchanged to the bit and no ring can
    gain a self-intersection. Verified on the published database: planar area delta
    0.0, and the planar-invalid count unchanged.
    """
    if not math.isfinite(tolerance_deg):
        raise ValueError(f"tolerance_deg must be finite, got {tolerance_deg!r}")
    if geom is None or geom.IsEmpty() or tolerance_deg <= 0:
        return geom
    flat = ogr.GT_Flatten(geom.GetGeometryType())
    if flat == ogr.wkbPolygon:
        out = ogr.Geometry(ogr.wkbPolygon)
        for i in range(geom.GetGeometryCount()):
            ring = geom.GetGeometryRef(i)
            coords = [
                (ring.GetX(j), ring.GetY(j)) for j in range(ring.GetPointCount())
            ]
            new_ring = ogr.Geometry(ogr.wkbLinearRing)
            for lon, lat in spherical_edges.densify_ring(coords, tolerance_deg):
                new_ring.AddPoint_2D(lon, lat)
            out.AddGeometry(new_ring)
        return out
    if flat in (ogr.wkbMultiPolygon, ogr.wkbGeometryCollection):
        out = ogr.Geometry(flat)
        for i in range(geom.GetGeometryCount()):
            out.AddGeometry(
                densify_planar_edges(geom.GetGeometryRef(i), tolerance_deg)
            )
        return out
    return geom


GPKG_FIXED_TIMESTAMP = "2000-01-01T00:00:00.000Z"


def write_gpkg(
    rows: list[dict[str, Any]],
    geometries: dict[str, ogr.Geometry],
    out_path: Path,
    simplify_tolerance: float,
    densify_tolerance: float = spherical_edges.DEFAULT_TOLERANCE_DEG,
    allow_fewer: bool = False,
    csv_path: Path | None = None,
) -> dict[str, float]:
    # GUARD: the raw polygon sources under data/geodata are gitignored, so a
    # rebuild in a fresh checkout or a git worktree attaches almost nothing and
    # would overwrite the committed GeoPackage with a near-empty one — observed
    # shrinking it from 12.6 MB to 208 KB. Refuse rather than silently destroy; a
    # legitimate reduction (rows superseded) is rare and can pass --allow-fewer.
    before = existing_geometry_count(out_path)
    after = len(geometries)
    if before is not None and after < before and not allow_fewer:
        # Refusing to rewrite geometries must NOT leave the two published
        # artifacts disagreeing. Compute deterministic geodesic polygon areas from
        # the committed GeoPackage geometries, update the CSV (if given), and sync
        # non-geometry attributes in place without touching a single geometry byte.
        existing_areas = gpkg_geodesic_areas(out_path)
        apply_geodesic_polygon_areas(rows, existing_areas)
        if csv_path is not None:
            write_csv(rows, csv_path)
        synced = sync_gpkg_attributes(rows, out_path, geom_areas=existing_areas)
        raise SystemExit(
            f"\nREFUSING to write {out_path.name}: it currently holds {before} "
            f"geometries and this run attached only {after}.\n"
            f"  Almost certainly the raw polygon sources are missing — they are "
            f"gitignored and fetched per source:\n"
            f"    bash scripts/sources/<slug>/fetch.sh   (see README 'Rebuilding from scratch')\n"
            f"  The CSV was written; only the GeoPackage geometries are untouched, so the "
            f"committed geometries are safe.\n"
            f"  If the reduction is intended (rows superseded), re-run with "
            f"--allow-fewer-geometries.\n"
            f"{synced}")
    # Resolve the simplifier BEFORE touching any file: it can refuse (issue 660), and a
    # refusal must leave the committed GeoPackage intact rather than half-written.
    if simplify_tolerance > 0:
        load_topology_simplifier()
    # The GeoPackage driver stamps gpkg_contents.last_change with the wall clock, which was the
    # ONLY byte that differed between identical rebuilds once the simplifier was deterministic
    # (issue 660). Nothing reads it; a fixed value makes a rebuild from unchanged inputs
    # byte-identical, so `git status` on the .gpkg means "the geometry changed" again.
    from osgeo import gdal
    gdal.SetConfigOption("OGR_CURRENT_DATE", GPKG_FIXED_TIMESTAMP)
    drv = ogr.GetDriverByName("GPKG")

    # Build into a same-directory temp GeoPackage and swap atomically via os.replace,
    # so any mid-write exception leaves the existing committed GeoPackage untouched.
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_gpkg = tempfile.mkstemp(
        dir=str(out_path.parent),
        prefix=f".{out_path.stem}.",
        suffix=".tmp.gpkg",
    )
    os.close(fd)
    os.unlink(tmp_gpkg)
    ds = None
    lyr = None
    try:
        ds = drv.CreateDataSource(tmp_gpkg)

        srs = osr.SpatialReference()
        srs.ImportFromEPSG(4326)
        srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)

        lyr = ds.CreateLayer("polities", srs, ogr.wkbMultiPolygon)
        for col in CSV_COLUMNS:
            ftype = ogr.OFTInteger if col in ("start_year", "end_year") else ogr.OFTString
            lyr.CreateField(ogr.FieldDefn(col, ftype))
        lyr.CreateField(ogr.FieldDefn(COMPUTED_AREA_FIELD, ogr.OFTReal))

        repair_wkb = load_s2_repair()
        s2_check = load_s2_check()
        s2_repaired: list[str] = []

        defn = lyr.GetLayerDefn()
        repairs = {"repaired": [], "skipped": [], "failed": []}
        simplifies = {"done": 0, "kept": [], "reduced": [], "s2_refined": [],
                      "s2_unresolved": [], "s2_unsimplified": []}
        final_areas: dict[str, float] = {}
        for row in rows:
            geom = geometries.get(row["polity_code"])
            area: float | None = None
            g: ogr.Geometry | None = None
            if geom is not None:
                g = geom.Clone()
                if simplify_tolerance > 0:
                    g = _simplify_if_cheap(
                        g, simplify_tolerance, row["polity_code"], simplifies, s2_check
                    )
                # After simplification, never before: see densify_planar_edges.
                g = densify_planar_edges(g, densify_tolerance)
                if g.GetGeometryType() != ogr.wkbMultiPolygon:
                    g = ogr.ForceToMultiPolygon(g)
                # TWO REPAIRS, DIFFERENT AXES, IN THIS ORDER.
                #
                # s2 first. It is area-PRESERVING and fixes the thing that makes a geometry unloadable
                # by s2geometry -- which is what R's sf uses by default, so it is the failure a consumer
                # actually hits: sf::st_area() and st_intersection() ABORT rather than returning
                # something distorted. Repaired after simplification because simplification is part of
                # what it has to clean up: a Douglas-Peucker pass can leave two non-adjacent edges of a
                # ring touching to within one ULP, which GEOS reads as no intersection and s2 -- which
                # rounds lon/lat onto unit vectors first -- reads as a crossing. Two of the ten
                # unloadable polygons were GEOS-VALID, so no planar check here could have seen them.
                #
                # GEOS second, and only when it costs almost nothing. s2-loadable is not the same as
                # GEOS-valid, and _repair_if_free() closes that gap under an area budget so a rebuild
                # never silently takes the 12,845 km2 IRN-1800-1828 decision. Running it second means it
                # judges the geometry a consumer will actually receive.
                fixed = repair_wkb(bytes(g.ExportToWkb()))
                if fixed is not None:
                    g = ogr.CreateGeometryFromWkb(fixed)
                    s2_repaired.append(row["polity_code"])
                g = _repair_if_free(g, row["polity_code"], repairs)
                area = computed_area_km2(g)
                if area is not None:
                    final_areas[row["polity_code"]] = area

            # Populate polygon_area_km2 and polygon_area_source deterministically from final geometry.
            if area is not None:
                row["polygon_area_km2"] = format_geodesic_area(area)
                row["polygon_area_source"] = PUBLISHED_POLYGON_AREA_SOURCE
            else:
                row["polygon_area_km2"] = ""
                row["polygon_area_source"] = ""

            f = ogr.Feature(defn)
            for col in CSV_COLUMNS:
                val = row[col]
                if val == "" or val is None:
                    continue
                if col in ("start_year", "end_year"):
                    try:
                        f.SetField(col, int(val))
                    except (ValueError, TypeError):
                        pass
                else:
                    f.SetField(col, str(val))
            if g is not None:
                f.SetGeometry(g)
                if area is not None:
                    f.SetField(COMPUTED_AREA_FIELD, area)
            lyr.CreateFeature(f)

        lyr = None
        ds = None
        os.replace(tmp_gpkg, out_path)
    except BaseException:
        lyr = None
        ds = None
        for suffix in ("", "-wal", "-shm", "-journal"):
            candidate = tmp_gpkg + suffix
            if os.path.exists(candidate):
                os.unlink(candidate)
        raise

    if simplifies["reduced"]:
        print(f"  simplified {len(simplifies['reduced'])} geometry(ies) at a FINER tolerance: "
              f"the requested one would have cost more than {SIMPLIFY_MAX_AREA_CHANGE:.0%} "
              f"of their area")
        for code, factor, change in sorted(simplifies["reduced"], key=lambda t: t[1]):
            print(f"    {code}: tolerance x{factor:g}, cost {change:.2%}")
    if simplifies["kept"]:
        print(f"  published {len(simplifies['kept'])} geometry(ies) UNSIMPLIFIED: even the finest "
              f"ladder step would have cost more than {SIMPLIFY_MAX_AREA_CHANGE:.0%}")
        for code, change in sorted(simplifies["kept"], key=lambda t: -t[1]):
            print(f"    {code}: coarsest step would have lost {change:.1%}")
    if repairs["repaired"]:
        print(f"  repaired {len(repairs['repaired'])} invalid geometry(ies) at "
              f"<={REPAIR_MAX_AREA_CHANGE:.1%} area cost")
    for code, change in repairs["skipped"]:
        print(f"  LEFT INVALID {code}: repair would move {change:.3%} of its area, above the "
              f"{REPAIR_MAX_AREA_CHANGE:.1%} threshold - decide it on the page")
    for code in repairs["failed"]:
        print(f"  LEFT INVALID {code}: MakeValid produced nothing usable")

    if s2_repaired:
        print(
            f"  s2-repaired {len(s2_repaired)} geometry(ies) on write: "
            + ", ".join(sorted(s2_repaired))
        )
    for code, factor in simplifies["s2_refined"]:
        print(f"  simplified {code} FINER than tolerance x{factor:g}: that step left a "
              f"geometry s2 cannot load and the repair cannot rescue")
    for code, factor in simplifies["s2_unresolved"]:
        print(f"  NO s2-LOADABLE TOLERANCE for {code}: published at x{factor:g}; "
              f"validate_s2_polygons.py will report it")
    for code, factor in simplifies.get("s2_unsimplified", []):
        print(f"  PUBLISHED UNSIMPLIFIED {code}: no tolerance from x{factor:g} down produced a "
              f"geometry s2 can load, and the source itself is loadable")
    return final_areas



# Repairing an invalid polygon is only safe when it does not move territory, so this measures the
# cost first and refuses above a threshold.
#
# WHY IT EXISTS. 44 of 703 published polygons failed is_valid, and an invalid geometry does not
# merely look untidy downstream -- IT HARD-FAILS sf's DEFAULT INTERSECTION. Measured against whep's
# committed snapshot: st_intersection over the 220 live non-aggregate polities of 2015 raises
# "Loop 82 edge 4 crosses loop 332 edge 2" with s2 enabled, which is R's default, and the single
# geometry responsible is FJI-1800-2025. So every downstream R consumer either turns s2 off or
# cannot intersect the polity set at all. That is the real cost of leaving these unrepaired, and it
# is much worse than the cosmetic reading (see eduaguilera/whep#514).
#
# WHY IT IS CONDITIONAL. make_valid is not free everywhere. Measured across all 44:
#
#     repairable with area change <= 0.01%     32
#     repairable with area change <= 0.10%     42
#     total area moved if ALL repaired    12,955 km2
#     of which IRN-1800-1828 alone        12,845 km2   (0.737%)
#
# So 43 of 44 cost 110 km2 BETWEEN THEM, and one costs 12,845 on its own. PR 140 established that
# make_valid and buffer(0) disagree by exactly that amount on Qajar Iran, and that choosing between
# them is a territorial judgement rather than a default. This threshold repairs the 43 and leaves
# the 44th alone, which is the outcome that PR's reasoning asks for.
REPAIR_MAX_AREA_CHANGE = 0.005  # 0.5%: an order of magnitude above the 42, well below IRN's 0.737%

# SIMPLIFICATION IS A FILE-SIZE OPTIMISATION, AND IT WAS SILENTLY DELETING TERRITORY.
#
# `SimplifyPreserveTopology(0.01)` preserves topology, not area. 0.01 degrees is about 1.1 km,
# which is fine for a country and catastrophic for anything whose parts are smaller than that.
# Measured on 2026-08-10 over the 57 rows bound to a gadm-4.1-adm0 feature, published area
# against raw GADM:
#
#     VAT-1929-2025   0.527 ->   0.275 km2   0.521x   the Vatican, 48% deleted
#     MDV-1800-2025 299.684 -> 172.576 km2   0.576x   the Maldives, 1,192 islands
#     NRU-1888-2025  22.151 ->  17.261 km2   0.779x
#     MHL-1874-2025 300.283 -> 252.553 km2   0.841x
#     COK-1800-2025 283.023 -> 240.835 km2   0.851x
#     SYC-1903-2025 491.200 -> 423.039 km2   0.861x
#     TUV-1800-2025  41.726 ->  36.203 km2   0.868x
#
# 15 of the 57 lost more than 5%; two lost more than 25%. Every loser is small, archipelagic or
# both -- exactly the population issue 71 describes, where an archipelago "cannot declare a true
# area" because the declared figure is compared against a geometry that has had its small islands
# thinned away. The declared areas were not wrong; the geometry was.
#
# Nothing caught it because `validate_polygons` check A skips rows where BOTH the claimed and the
# measured area are under --min-km2 200, which is every one of the worst cases by construction.
#
# So simplification now carries an AREA BUDGET, the same shape as REPAIR_MAX_AREA_CHANGE above:
# try it, measure what it cost, and keep the original if it cost too much. A row that cannot be
# simplified cheaply is simply published unsimplified -- it is small, so the file-size argument
# for simplifying it was never worth much anyway.
SIMPLIFY_MAX_AREA_CHANGE = 0.02  # 2%: below every legitimate loss, above rounding on large rows

# THE TOLERANCE IS SCALED TO THE FEATURE, not applied or abandoned.
#
# The first version of this was all-or-nothing: simplify at 0.01, and if that costs more than the
# budget, publish the geometry untouched. Correct on area, expensive on disk -- 40 rows went
# unsimplified and the GeoPackage grew from 14.6 MB to 22.4 MB, +53%, on a binary that is
# committed and rebuilt constantly.
#
# The all-or-nothing framing was the mistake. A geometry that cannot survive 1.1 km of thinning
# usually survives 110 m of it perfectly well, and 110 m of thinning still removes most of the
# vertices. So walk DOWN a ladder and take the coarsest tolerance that stays inside the budget.
SIMPLIFY_LADDER = (1.0, 0.1, 0.01)  # multipliers on the requested tolerance

# THE LADDER ALSO HAS TO STAY s2-LOADABLE, not only inside the area budget.
#
# Douglas-Peucker can leave two non-adjacent edges of a ring touching to within one ULP.
# GEOS reads that as no intersection; s2 -- which R's `sf` uses by default -- rounds
# lon/lat onto unit vectors and reads it as a crossing, and then st_area() ABORTS. The
# s2 repair below (buffer(0), then a noding fallback) normally cleans it up, and
# validate_s2_polygons.py is the backstop. But repair is not guaranteed: ROW-1850-2025 at
# tolerance 0.01 produces a crossing that NEITHER repair can fix, and the same row at
# 0.001 is clean. It reached the committed file s2-broken-but-repairable for months and
# passed only because buffer(0) happened to succeed on that exact vertex set; changing
# RASI's components (issue 48) changed the union's vertex order and buffer(0) stopped
# working, which is how the fragility surfaced. Simplifying a 53-territory union is
# precisely where it should be expected.
#
# So a ladder step must ALSO produce something s2 can load, after repair, or the ladder
# walks down. The check runs on the step already accepted on area, so the common case
# costs one s2 load per row and nothing else. If no step is both cheap and loadable, the
# cheapest one is published anyway (unchanged behaviour) and named in the output --
# validate_s2_polygons then fails, which is the right place for a defect this build
# cannot resolve.
#
# The walk-down takes HALF-STEPS, and only when s2 forced it. The ladder's own steps are
# decades apart, and dropping a whole decade for a topological reason is expensive on a
# committed binary: ROW-1850-2025 at x1 is 1.1 MB of WKB, at x0.5 1.6 MB and at x0.1
# 4.8 MB, and x0.5 is already s2-clean. So a rejected step is retried at half its
# tolerance before the next decade. The half-steps are unreachable unless an s2 rejection
# happened, which keeps every other row's geometry bit-identical to what the decade ladder
# alone produced -- the point is to fix one row, not to re-simplify 746.
S2_REFINE_FACTOR = 0.5

# THE SIMPLIFIER NEEDS A GEOS THAT DOES NOT READ FREED MEMORY (issue 660).
#
# `ogr.Geometry.SimplifyPreserveTopology` calls the GEOS that GDAL was linked against, and Ubuntu
# 24.04 -- the machine this database is built on, and CI's `ubuntu-latest` -- links GEOS 3.12.1.
# GEOS 3.12 added ring-endpoint simplification to TopologyPreservingSimplifier (3.11.4 has none), and
# its TaggedLineString::removeRingEndpoint() `delete`s the ring's last result segment WITHOUT removing
# it from the output segment index. Every later ring of the same geometry then tests its candidate
# shortcuts against that dangling pointer, so whether a vertex is removed depends on whatever the
# allocator has since written into the freed block. GEOS 3.12.3 fixed it ("TopologyPreserving-
# Simplifier: fix to remove ring endpoints safely", GH-1110).
#
# That is the whole of the drift issue 660 measured. SimplifyPreserveTopology(0.01) of the SAME
# source WKB hashes identically within one process and differently ACROSS processes
# (FJI-1800-2025: two outcomes in three runs; USA-ME-1820-2025: three in three), and two
# consecutive full rebuilds moved 55 rows. Only multi-ring geometries move -- a single ring has no
# later ring to read the freed segment -- which is why the drift looked like "a small number of
# states": the heap usually lands the same way, and sometimes does not. The tolerance ladder and
# the s2 check were suspects and are innocent; they only re-select among what the simplifier
# returns, deterministically.
#
# WHY A MINIMUM AND NOT JUST "NOT 3.12.0-3.12.2". GEOS 3.11 is deterministic too, but it predates
# ring-endpoint simplification, so it is a different algorithm and not a fix: rebuilding with
# shapely 2.0.7's GEOS 3.11.4 moved 729 of 1,201 geometries against the committed file, grew it
# from 35.0 to 38.7 MB, and broke two gates on geometry nobody edited (RASI-1850-2025 stopped
# qualifying as a container; KNA-1800-2025 fell to 93% inside BLI and BWI). GEOS 3.13.1 -- the
# fixed version of the algorithm the committed file was built with -- moved 139, with no gate
# failing beyond regenerable --check tables and one ratchet that loosened (validate_polygons A2). So the floor is the first fixed release, and a
# machine below it is refused: silently simplifying with it would make the next diff look like
# drift again, which is the failure this exists to end.
#
# shapely.simplify(preserve_topology=True) is the same GEOS call on shapely's OWN bundled GEOS
# (shapely >= 2.1 bundles 3.13.1), which is pip-installable where the system GEOS is not. It is
# preferred; GDAL's is used only when shapely is missing or older and GDAL's own GEOS is fixed.
SIMPLIFY_MIN_GEOS = (3, 12, 3)  # first release with GH-1110 fixed

# The GEOS the committed data/final/polities_database.gpkg was simplified with. Any GEOS at or
# above the floor is deterministic, but a different release is a different, equally stable
# answer, and a rebuild should say so rather than let the diff pass for drift.
COMMITTED_SIMPLIFIER_GEOS = "3.13.1"

_TOPOLOGY_SIMPLIFIER = None


def _geos_simplify_is_safe(version) -> bool:
    return tuple(version[:3]) >= SIMPLIFY_MIN_GEOS


def load_topology_simplifier():
    """`(ogr.Geometry, tolerance) -> ogr.Geometry`: a DETERMINISTIC topology-preserving simplify."""
    global _TOPOLOGY_SIMPLIFIER
    if _TOPOLOGY_SIMPLIFIER is not None:
        return _TOPOLOGY_SIMPLIFIER
    try:
        import shapely
    except ImportError:
        shapely = None
    gdal_geos = (ogr.GetGEOSVersionMajor(), ogr.GetGEOSVersionMinor(), ogr.GetGEOSVersionMicro())
    if shapely is not None and _geos_simplify_is_safe(shapely.geos_version):
        def simplify(g, tolerance):
            s = shapely.simplify(
                shapely.from_wkb(bytes(g.ExportToWkb())), tolerance, preserve_topology=True
            )
            return ogr.CreateGeometryFromWkb(shapely.to_wkb(s))
        geos = shapely.geos_version_string
        engine = f"shapely {shapely.__version__} (GEOS {geos})"
    elif _geos_simplify_is_safe(gdal_geos):
        def simplify(g, tolerance):
            return g.SimplifyPreserveTopology(tolerance)
        geos = ".".join(map(str, gdal_geos))
        engine = f"GDAL (GEOS {geos})"
    else:
        found = ("shapely is not installed" if shapely is None
                 else f"shapely {shapely.__version__} bundles GEOS {shapely.geos_version_string}")
        raise SystemExit(
            f"REFUSING to simplify: {found}, and GDAL links GEOS "
            f"{'.'.join(map(str, gdal_geos))}. Simplification needs GEOS >= "
            f"{'.'.join(map(str, SIMPLIFY_MIN_GEOS))}: 3.12.0-3.12.2 read freed memory in "
            f"TopologyPreservingSimplifier (GEOS GH-1110), so identical rebuilds publish different "
            f"geometry, and 3.11 is a different algorithm that reshapes 729 rows (issue 660).\n"
            f"  Fix: pip install 'shapely>=2.1'   (bundles GEOS 3.13.1)\n"
            f"  or pass --simplify-tolerance 0 to publish unsimplified geometry."
        )
    # Printed because the GEOS release is an input to the published geometry.
    print(f"  topology-preserving simplifier: {engine}")
    if geos != COMMITTED_SIMPLIFIER_GEOS:
        print(f"  ! the committed GeoPackage was simplified with GEOS {COMMITTED_SIMPLIFIER_GEOS}; "
              f"GEOS {geos} simplifies differently, so expect geometry diffs no input caused. "
              f"Rebuild with the committed release before reading them as edits.")
    _TOPOLOGY_SIMPLIFIER = simplify
    return simplify



def _s2_loadable(g, s2_check) -> bool:
    """Would this OGR geometry survive the s2 repair the write path applies below?"""
    if s2_check is None:
        return True
    try:
        return s2_check(bytes(g.ExportToWkb()))
    except Exception:      # a check that cannot run must not fail the build
        return True


def _simplify_if_cheap(g, tolerance: float, polity_code: str, simplifies: dict, s2_check=None):
    """Simplify at the coarsest ladder step that costs less than the budget and stays
    s2-loadable.

    Returns the geometry untouched if even the finest step is too expensive, which is the honest
    outcome: the feature's parts are smaller than anything we could thin them by.
    """
    before = g.GetArea()
    if before <= 0:
        return g
    simplify = load_topology_simplifier()
    worst = None
    cheapest = None            # first step inside the budget, s2-loadable or not
    steps = []
    for factor in SIMPLIFY_LADDER:
        steps.append((factor, False))
        steps.append((factor * S2_REFINE_FACTOR, True))
    s2_blocked = False
    for factor, s2_only in steps:
        if s2_only and not s2_blocked:
            continue
        s = simplify(g, tolerance * factor)
        if s is None or s.IsEmpty():
            continue
        change = abs(before - s.GetArea()) / before
        if worst is None:
            worst = change
        if change <= SIMPLIFY_MAX_AREA_CHANGE:
            if cheapest is None:
                cheapest = (s, factor, change)
            if not _s2_loadable(s, s2_check):
                simplifies["s2_refined"].append((polity_code, factor))
                s2_blocked = True
                continue
            simplifies["done"] += 1
            if factor != 1.0:
                simplifies["reduced"].append((polity_code, factor, change))
            return s
    if cheapest is not None:
        # NO TOLERANCE PRODUCED SOMETHING s2 CAN LOAD, so publish the geometry UNSIMPLIFIED rather
        # than a simplified one that is broken on the sphere. This used to return `cheapest` -- the
        # cheapest simplified step -- and ARG-Z-1955-2025 was published that way: the GADM
        # source loads under s2 cleanly, every ladder step from x1 down to x0.01 did not, and
        # repair_s2_polygons could not rescue any of them. The province's many small coastal islands
        # collapse into crossing rings at any tolerance (56,625 vertices to 582 at x1).
        #
        # Simplification exists to control file size; correctness outranks it for one feature, and
        # the alternative was a LIVE row that no spherical step could measure at all -- sf has s2 on
        # by default, so it aborts rather than degrades.
        s, factor, change = cheapest
        if not _s2_loadable(g, s2_check):
            # even the original is unloadable: nothing here can help, so keep the old behaviour and
            # let validate_s2_polygons report it against UNREPAIRABLE.
            simplifies["done"] += 1
            simplifies["s2_unresolved"].append((polity_code, factor))
            if factor != 1.0:
                simplifies["reduced"].append((polity_code, factor, change))
            return s
        simplifies["s2_unsimplified"].append((polity_code, factor))
        return g
    simplifies["kept"].append((polity_code, worst if worst is not None else 1.0))
    return g


def _repair_if_free(g, polity_code: str, repairs: dict):
    """Return a valid geometry if repairing costs almost no area, else the original unchanged."""
    if g.IsValid():
        return g
    fixed = g.MakeValid()
    if fixed is None or not fixed.IsValid():
        repairs["failed"].append(polity_code)
        return g
    before, after = g.GetArea(), fixed.GetArea()
    if before <= 0:
        repairs["failed"].append(polity_code)
        return g
    change = abs(after - before) / before
    if change > REPAIR_MAX_AREA_CHANGE:
        repairs["skipped"].append((polity_code, change))
        return g
    # MakeValid can return a GEOMETRY COLLECTION -- the repaired polygons plus stray lines or
    # points where a self-intersection collapsed -- and ogr.ForceToMultiPolygon does NOT reliably
    # flatten one. PR 178 shipped exactly that: GBR-1800-1921 and IND-1800-1886 were published as
    # GeometryCollection in a layer declared MultiPolygon, and nothing here noticed, because every
    # geometry gate in this repo reads areas or does containment and both work on a collection. It
    # surfaced only when validate_spherical_edges.py (PR 151) walked exterior rings and died on
    # `'GeometryCollection' object has no attribute 'exterior'`.
    #
    # Take the areal members explicitly, recursing through nested collections, and REFUSE the
    # repair if nothing polygonal survives rather than publishing a non-polygon.
    fixed = _polygonal_only(fixed)
    if fixed is None:
        repairs["failed"].append(polity_code)
        return g
    repairs["repaired"].append(polity_code)
    return fixed


def _polygonal_only(geom):
    """Flatten a MakeValid result to a MultiPolygon, discarding non-areal debris."""
    out = ogr.Geometry(ogr.wkbMultiPolygon)
    stack = [geom]
    while stack:
        g = stack.pop()
        if g is None or g.IsEmpty():
            continue
        t = ogr.GT_Flatten(g.GetGeometryType())
        if t == ogr.wkbPolygon:
            out.AddGeometry(g)
        elif t in (ogr.wkbMultiPolygon, ogr.wkbGeometryCollection):
            for i in range(g.GetGeometryCount()):
                stack.append(g.GetGeometryRef(i))
    return out if out.GetGeometryCount() else None


def write_csv(rows: list[dict[str, Any]], out_path: Path) -> None:
    import csv
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=CSV_COLUMNS, lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow(r)
    atomic_write_text(out_path, buf.getvalue())


def _report_skipped_pages(skipped_pages: list[tuple[str, str]]) -> int:
    """Print diagnostics for unreadable/missing-code/duplicate wiki pages and return 1."""
    print(f"Pages skipped:          {len(skipped_pages)}")
    for name, reason in skipped_pages:
        print(f"  - {name}: {reason}", file=sys.stderr)
    dupes = [n for n, r in skipped_pages if "duplicate" in r.lower()]
    if dupes:
        # Two pages declaring one polity_code means one TERRITORY silently leaves the table: the row
        # count still matches the code count, so nothing downstream can see the hole.
        # esp-ibz-1833-2025.md (Eivissa y Formentera) declared ESP-07-1833-2025, Illes Balears'
        # code, and Eivissa vanished -- found only because an alias could not resolve to it.
        print()
        print(f"FAIL: {len(dupes)} page(s) declare a polity_code another page already declared, so "
              f"their territory is ABSENT from the table:")
        for name in dupes:
            print(f"  - {name}")
        print("Give each territory its own code. A page's filename is not the authority — the "
              "`polity_code` in its frontmatter is.")
    unreadable = [n for n, r in skipped_pages if r == "unreadable frontmatter"]
    if unreadable:
        # This used to print a warning to stderr and exit 0, so the polity simply vanished from the
        # table. It is a silent whole-row loss with no gate able to see it: the CSV is
        # self-consistent afterwards, just missing an entry. Three pages lost their containment
        # blocks that way in one session, each time because a generated `basis` contained a
        # colon-space and broke the unquoted YAML scalar -- and each time the only symptom was a
        # containment gate complaining that a polity declared no container.
        print()
        print(f"FAIL: {len(unreadable)} page(s) have frontmatter that does not parse, so their "
              f"polities are ABSENT from the table rather than wrong in it:")
        for name in unreadable:
            print(f"  - {name}")
        print("A common cause is an unquoted value containing ': ' — YAML reads that as a nested "
              "mapping. Quote the value or replace the colon.")
    missing_code = [n for n, r in skipped_pages if r == "no polity_code in frontmatter"]
    if missing_code:
        print()
        print(f"FAIL: {len(missing_code)} page(s) have no polity_code in frontmatter, so their "
              f"polities are ABSENT from the table:")
        for name in missing_code:
            print(f"  - {name}")
    return 1


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--simplify-tolerance",
        type=float,
        default=0.01,
        help="Douglas-Peucker tolerance in degrees (0 to disable). "
             "Default 0.01 ≈ 1 km at equator; keeps the master GPKG under 5 MB.",
    )
    ap.add_argument(
        "--densify-tolerance",
        type=float,
        default=spherical_edges.DEFAULT_TOLERANCE_DEG,
        help="max angular gap in degrees, AFTER simplification, between an edge's "
             "planar line and the great circle a spherical consumer renders it as "
             "(0 to disable). Default 0.001 deg = 111 m; see "
             "scripts/spherical_edges.py for why the number is what it is.",
    )
    ap.add_argument(
        "--allow-fewer-geometries",
        action="store_true",
        help="permit writing a GeoPackage with fewer geometries than the existing "
             "one. Needed only when rows were legitimately superseded; without it "
             "a rebuild missing its polygon sources refuses rather than gutting "
             "the committed file.",
    )
    ap.add_argument(
        "--check",
        action="store_true",
        help="do not write anything: rebuild the CSV in memory from the wiki plus "
             "deterministic WGS84 geodesic areas from data/final/polities_database.gpkg "
             "and compare against the committed CSV and GeoPackage attributes, "
             "exiting non-zero on any difference. Needs no raw polygon sources under "
             "data/geodata, so it runs in CI.",
    )
    ap.add_argument(
        "--sync-attributes",
        action="store_true",
        help="rebuild data/final/polities_database.csv and sync non-geometry attributes "
             "in data/final/polities_database.gpkg in place (including deterministic WGS84 "
             "geodesic polygon_area_km2 from existing GeoPackage geometries) without touching "
             "any geometry bytes. Needs no raw polygon sources under data/geodata.",
    )
    args = ap.parse_args(argv)
    if not math.isfinite(args.simplify_tolerance) or args.simplify_tolerance < 0:
        ap.error("--simplify-tolerance must be a finite number >= 0")
    if not math.isfinite(args.densify_tolerance) or args.densify_tolerance < 0:
        ap.error("--densify-tolerance must be a finite number >= 0")

    sources_cfg = load_sources_config()
    attach_geometries = not (args.check or args.sync_attributes)
    reader = SourceReader(sources_cfg) if attach_geometries else None

    pages = sorted(p for p in WIKI_DIR.glob("*.md")
                   if not p.name.startswith("_"))
    print(f"Wiki pages: {len(pages)}")

    rows: list[dict[str, Any]] = []
    geometries: dict[str, ogr.Geometry] = {}

    n_assigned = 0
    n_missing_source = 0
    n_source_not_fetched = 0
    n_feature_not_found = 0

    missing_sources: set[str] = set()
    skipped_pages: list[tuple[str, str]] = []  # (page name, reason)
    seen_codes: dict[str, Path] = {}            # detect duplicates

    n_total = len(pages)
    for i, page in enumerate(pages, 1):
        if i % 50 == 0 or i == n_total:
            print(f"  [{i}/{n_total}] processing pages... ({n_assigned} polygons so far)")

        fm = parse_frontmatter(page)
        if fm is None:
            skipped_pages.append((page.name, "unreadable frontmatter"))
            continue
        pc = fm.get("polity_code")
        if not pc:
            skipped_pages.append((page.name, "no polity_code in frontmatter"))
            continue
        if pc in seen_codes:
            skipped_pages.append(
                (page.name,
                 f"duplicate polity_code {pc!r} (also in {seen_codes[pc].name})")
            )
            continue
        seen_codes[pc] = page

        rows.append(flatten_row(fm))

        if not attach_geometries:
            continue

        src = fm.get("polygon_source")
        fid = fm.get("polygon_feature_id")
        fyear = fm.get("polygon_feature_year")
        fdate = fm.get("polygon_feature_date")

        if not src or src == "none":
            continue
        if src not in sources_cfg:
            print(f"  ! {pc}: unknown polygon_source '{src}'", file=sys.stderr)
            n_missing_source += 1
            continue
        if reader.get_layer(src) is None:
            missing_sources.add(src)
            n_source_not_fetched += 1
            continue

        feat = reader.find_feature(src, fid, fyear, fdate)
        if feat is None:
            n_feature_not_found += 1
            print(f"  ! {pc}: no match in {src} for id={fid!r} year={fyear}",
                  file=sys.stderr)
            continue

        geom = feat.GetGeometryRef()
        if geom is None or geom.IsEmpty():
            n_feature_not_found += 1
            continue
        geometries[pc] = geom.Clone()
        n_assigned += 1

    if skipped_pages:
        return _report_skipped_pages(skipped_pages)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = OUT_DIR / "polities_database.csv"
    gpkg_path = OUT_DIR / "polities_database.gpkg"

    if args.check:
        # Compare the wiki-derived rows against the committed CSV without writing.
        # Only the CSV is checked: the GeoPackage needs the polygon sources under
        # data/geodata, which are gitignored, so it cannot be verified in CI.
        # `polygon_status` is load-bearing: validate_polygons.py keys off it
        # and the manifest builds `claims_polygon_status` from it, so a value
        # outside the documented vocabulary silently escapes both. Four legacy
        # values (`derived`, `missing`, `approximate`, `excluded`) sat on 21 rows
        # for exactly that reason — README said not to use them and the migration
        # was never done, leaving 11 rows with geometry outside the claims set.
        POLYGON_STATUS_VOCABULARY = {
            "assigned", "proxy", "estimate", "polygon_vintage_drift",
            "unassigned",
        }
        bad_status = sorted({
            (r["polity_code"], r["polygon_status"]) for r in rows
            if (r.get("polygon_status") or "").strip()
            and r["polygon_status"].strip() not in POLYGON_STATUS_VOCABULARY
        })
        if bad_status:
            print("--check: FAIL — polygon_status values outside the documented "
                  "vocabulary (see wiki/README.md, Page schema)")
            for code, st in bad_status[:10]:
                print(f"  {code}: {st!r}")
            print(f"\n  Allowed: {sorted(POLYGON_STATUS_VOCABULARY)}")
            return 1

        # A DECLARED AREA MUST SAY WHERE IT CAME FROM (issue 600). `polygon_area_km2` meant two
        # things -- a figure read off the row's own polygon, and a figure a source states -- and
        # nothing recorded which, so check A compared a polygon with itself for about half the
        # rows. Every row that sets the figure now names its origin from a closed vocabulary, and
        # a row that sets no figure must not name one.
        bad_area_src = sorted(
            (r["polity_code"], r.get("polygon_area_km2", ""), r.get("polygon_area_source", ""))
            for r in rows
            if (str(r.get("polygon_area_km2", "")).strip() != "")
            != (str(r.get("polygon_area_source", "")).strip() != "")
            or (str(r.get("polygon_area_source", "")).strip() != ""
                and r["polygon_area_source"].strip() not in POLYGON_AREA_SOURCE_VOCABULARY)
        )
        if bad_area_src:
            print("--check: FAIL - polygon_area_km2 and polygon_area_source disagree about "
                  "whether a figure is declared, or the source is outside the vocabulary "
                  "(see wiki/README.md, Page schema)")
            for code, area, src in bad_area_src[:10]:
                print(f"  {code}: polygon_area_km2={area!r} polygon_area_source={src!r}")
            print(f"\n  Allowed: {list(POLYGON_AREA_SOURCE_VOCABULARY)}")
            return 1

        # THE SAME DISCIPLINE FOR polity_type, for the same reason (issue 31).
        # polygon_status sprawled to nine values, four of which no validator could see, and
        # the fix was to enforce a vocabulary here. polity_type had begun the same drift:
        # `statistical` was a VOCABULARY OF ONE -- SYL-1944-1953 alone -- beside 23 rows of
        # identical kind typed `aggregate`.
        #
        # It matters more than tidiness because polity_type BREAKS TIES in
        # matchlib.pick_by_year. A value nothing else uses is a value no ranking rule
        # reaches, so a row carrying it silently sits outside whatever ordering the others
        # obey. That is how "Malaysia" 1961 resolved to British North Borneo (issue 44).
        POLITY_TYPE_VOCABULARY = {
            "national", "colonial", "subnational", "aggregate",
            "territory", "city-territory", "disputed",
        }
        bad_type = sorted({
            (r["polity_code"], r["polity_type"]) for r in rows
            if (r.get("polity_type") or "").strip()
            and r["polity_type"].strip() not in POLITY_TYPE_VOCABULARY
        })
        if bad_type:
            print("--check: FAIL — polity_type values outside the documented vocabulary")
            for code, t in bad_type[:10]:
                print(f"  {code}: {t!r}")
            print(f"\n  Allowed: {sorted(POLITY_TYPE_VOCABULARY)}")
            print("  A one-off type is not merely untidy: polity_type breaks ties in the\n"
                  "  matcher, so a value nothing else uses is a value no ranking rule reaches.")
            return 1

        # Exclusive [start_year, end_year): both must be integers and start_year < end_year.
        bad_years = []
        for r in rows:
            sy, ey = r.get("start_year", ""), r.get("end_year", "")
            try:
                sy_i = int(str(sy).strip())
                ey_i = int(str(ey).strip())
            except ValueError:
                bad_years.append((r["polity_code"], sy, ey, "non-integer year"))
                continue
            if sy_i >= ey_i:
                bad_years.append(
                    (r["polity_code"], sy_i, ey_i, "start_year must be < exclusive end_year")
                )
        if bad_years:
            print("--check: FAIL — invalid [start_year, end_year) polity year span(s)")
            for code, sy, ey, why in bad_years[:10]:
                print(f"  {code}: start_year={sy!r}, end_year={ey!r} ({why})")
            return 1

        # No published column may carry the literal string "NA". It means
        # missing, and a second spelling of missing is how a consumer ends up
        # treating 79 absent ISO3 codes as present.
        na_text = [
            (r["polity_code"], c)
            for r in rows for c in CSV_COLUMNS
            if isinstance(r.get(c), str) and r[c].strip() == "NA"
        ]
        if na_text:
            print("--check: FAIL — the literal string \"NA\" reached published "
                  "columns; it must be empty")
            for code, col in na_text[:10]:
                print(f"  {code}.{col}")
            return 1

        if not gpkg_path.exists():
            print(f"--check: FAIL — {gpkg_path.relative_to(REPO_ROOT)} is missing; "
                  "cannot compute deterministic geodesic polygon_area_km2")
            return 1
        geom_areas = gpkg_geodesic_areas(gpkg_path)
        apply_geodesic_polygon_areas(rows, geom_areas)

        import csv, io
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=CSV_COLUMNS, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in CSV_COLUMNS})
        expected = buf.getvalue()
        actual = csv_path.read_text(encoding="utf-8") if csv_path.exists() else ""
        if expected == actual:
            # The CSV matching is not sufficient. The two published artifacts are
            # read by DIFFERENT consumers — the manifest is derived from the CSV,
            # while the WHEP R package reads the GeoPackage — so they must agree
            # on attributes or they contradict each other downstream.
            mismatches = gpkg_attribute_mismatches(rows, gpkg_path, geom_areas=geom_areas)
            if mismatches:
                print("--check: FAIL — the GeoPackage's attributes disagree with "
                      "the wiki/computed rows")
                for code, field, have, want in mismatches[:10]:
                    print(f"  {code}.{field}: gpkg={have!r} expected={want!r}")
                if len(mismatches) > 10:
                    print(f"  ... and {len(mismatches) - 10} more")
                print("\n  Fix: re-run scripts/build_database.py --sync-attributes "
                      "(it syncs attributes in place without touching geometries).")
                return 1
            print(f"--check: PASS — the committed CSV and the GeoPackage's "
                  f"attributes match the wiki and geodesic geometry areas "
                  f"({len(rows)} rows from {len(pages)} pages, "
                  f"{len(geom_areas)} geodesic areas)")
            return 0
        exp_lines, act_lines = expected.splitlines(), actual.splitlines()
        print(f"--check: FAIL — the committed CSV does NOT match the wiki")
        print(f"  wiki-derived rows: {len(exp_lines)-1}, committed rows: {len(act_lines)-1}")
        exp_codes = {l.split(",")[0] for l in exp_lines[1:]}
        act_codes = {l.split(",")[0] for l in act_lines[1:]}
        for label, codes in (("only in the wiki", exp_codes - act_codes),
                             ("only in the CSV", act_codes - exp_codes)):
            if codes:
                print(f"  {label}: {', '.join(sorted(codes)[:12])}"
                      + (" ..." if len(codes) > 12 else ""))
        if exp_codes == act_codes:
            import difflib
            diff = list(difflib.unified_diff(act_lines, exp_lines,
                                             "committed", "wiki-derived", lineterm="", n=0))
            print("  same rows, differing content:")
            for line in diff[2:14]:
                print(f"    {line}")
        print("\n  Fix: run scripts/build_database.py --sync-attributes and commit data/final/.")
        return 1

    if args.sync_attributes:
        if not gpkg_path.exists():
            print(f"FAIL: {gpkg_path.relative_to(REPO_ROOT)} is missing; "
                  "cannot sync attributes without existing geometries.")
            return 1
        ok, reason = _gpkg_polity_codes_match(rows, gpkg_path)
        if not ok:
            print(f"FAIL:{reason}")
            return 1
        geom_areas = gpkg_geodesic_areas(gpkg_path)
        apply_geodesic_polygon_areas(rows, geom_areas)
        print(f"Writing CSV ({len(rows)} rows, {len(geom_areas)} geodesic areas)...")
        write_csv(rows, csv_path)
        summary = sync_gpkg_attributes(rows, gpkg_path, geom_areas=geom_areas)
        print(summary)
        print("Done syncing attributes (geometries untouched).")
        return 0

    print(f"Writing GeoPackage ({len(geometries)} geometries, "
          f"simplify={args.simplify_tolerance}, densify={args.densify_tolerance})...")
    final_areas = write_gpkg(rows, geometries, gpkg_path, args.simplify_tolerance,
                             densify_tolerance=args.densify_tolerance,
                             allow_fewer=args.allow_fewer_geometries,
                             csv_path=csv_path)
    apply_geodesic_polygon_areas(rows, final_areas)
    print(f"Writing CSV ({len(rows)} rows, {len(final_areas)} geodesic areas)...")
    write_csv(rows, csv_path)
    print("Done writing outputs.")

    print()
    print(f"Wiki pages scanned:     {len(pages)}")
    print(f"Rows written:           {len(rows)}"
          + ("  ✓" if len(rows) == len(pages) else "  ✗ ROW COUNT MISMATCH"))
    print(f"Geometries attached:    {n_assigned}")
    print(f"  source not fetched:   {n_source_not_fetched}"
          f"  (run scripts/sources/<slug>/fetch.*)")
    print(f"  unknown source slug:  {n_missing_source}")
    print(f"  feature not found:    {n_feature_not_found}")
    if missing_sources:
        print(f"  sources to fetch:     {', '.join(sorted(missing_sources))}")
    print()
    print(f"Wrote {csv_path.relative_to(REPO_ROOT)}")
    print(f"Wrote {gpkg_path.relative_to(REPO_ROOT)} "
          f"({gpkg_path.stat().st_size / 1e6:.2f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
