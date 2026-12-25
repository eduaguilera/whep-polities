#!/usr/bin/env python3
"""Write data/final/polygon_feature_index.csv: the candidates each binding could match.

WHY. `validate_polygon_binding_determinism.py` asks whether a declared
`polygon_feature_id` + `polygon_feature_year` could have matched more than one source
feature, with the winner then decided by shapefile ROW ORDER. Answering that needs every
CANDIDATE feature -- but `data/geodata/**` is gitignored, and the committed
`polities_database.gpkg` holds only the feature that WAS chosen, which is exactly the
information the check cannot use.

So the gate could not run in CI at all. Its selftest case had to be removed, because the
harness correctly reported it as "PASSED a mutation it claims to catch" (issue 103).

This writes the small slice the check needs: for every (source, id) the wiki actually
references, every feature carrying that id, IN FILE ORDER, with its temporal span and
area. Roughly a thousand rows against the 13 MB GeoPackage already committed.

WHAT `row_order` IS FOR. It is not decoration. The defect being detected is that
`find_feature` returns `exact[0]` -- the FIRST match -- so reproducing its choice requires
knowing which feature the source lists first. Sorting this file would destroy the only
column that matters.

WHY `area_km2` IS HERE. The useful output is not "this binding is order-dependent" but
"and its candidates differ by 1.99x". Of 25 order-dependent bindings, 9 have candidates
identical in area and are harmless today, while 16 differ and can silently change on a
re-fetch (issue 100). Without areas the gate would report 25 undifferentiated items.

Usage:
  python3 scripts/write_feature_index.py [--check]

`--check` exits 1 if the committed index is stale, without writing, for CI.
"""
import argparse
import csv
import datetime
import math
import os
import re
import sys
import tempfile

import yaml

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCES = os.path.join(REPO, "scripts/sources.yaml")
CSV_PATH = os.path.join(REPO, "data/final/polities_database.csv")
OUT = os.path.join(REPO, "data/final/polygon_feature_index.csv")
COLUMNS = ["source", "feature_id", "row_order", "start_year", "end_year", "area_km2",
           "start_date", "end_date"]
EQUAL_AREA = "+proj=cea +lat_ts=0 +lon_0=0 +units=m"


DATE_RE = re.compile(r"^\s*(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})")
YEAR_DATE_RE = re.compile(r"^\s*(-?\d{1,4})[-/.]\d{1,2}[-/.]\d{1,2}")
YEAR_INT_RE = re.compile(r"^\s*(-?\d+)(?:\.0+)?\s*$")


def _iso_date(value):
    """Normalise a source date column to `YYYY-MM-DD`, or "" if it is not a date.

    CShapes writes `1919/09/10`; the wiki writes `1919-09-10`. One spelling in the
    published index, so a consumer can compare the two as strings.
    """
    if value is None:
        return ""
    m = DATE_RE.match(str(value))
    if not m:
        return ""
    y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    try:
        datetime.date(y, mo, d)
    except ValueError:
        return ""
    return f"{y:04d}-{mo:02d}-{d:02d}"


def _parse_year(value):
    if value is None or isinstance(value, bool):
        return ""
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if math.isfinite(value) and value.is_integer():
            return int(value)
        return ""
    s = str(value).strip()
    if not s:
        return ""
    m = YEAR_DATE_RE.match(s)
    if m:
        return int(m.group(1))
    m = YEAR_INT_RE.match(s)
    if m:
        return int(m.group(1))
    return ""


def _format_feature_id(value, int_ids: bool) -> str:
    if not int_ids or isinstance(value, bool):
        return str(value)
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if math.isfinite(value) and value.is_integer():
            return str(int(value))
        return str(value)
    s = str(value).strip()
    m = YEAR_INT_RE.match(s)
    if m:
        return str(int(m.group(1)))
    return str(value)


def _write_atomic(dest: str, text: str) -> None:
    parent = os.path.dirname(os.path.abspath(dest))
    os.makedirs(parent, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(
        dir=parent, prefix=f".{os.path.basename(dest)}.", suffix=".tmp"
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            fd = -1
            fh.write(text)
        os.replace(tmp_path, dest)
    except BaseException:
        if fd >= 0:
            os.close(fd)
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def build():
    from osgeo import ogr, osr
    ogr.UseExceptions()
    osr.UseExceptions()

    with open(SOURCES, encoding="utf-8") as fh:
        doc = yaml.safe_load(fh)
    cfg = doc.get("sources") if isinstance(doc, dict) else {}
    if not isinstance(cfg, dict):
        cfg = {}
    with open(CSV_PATH, encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))

    # Which (source, id) pairs does the wiki actually reference? Indexing every feature of
    # every source would be large and pointless -- a binding can only be ambiguous among
    # features sharing the id it declares.
    wanted = {}
    for r in rows:
        slug = (r.get("polygon_source") or "").strip()
        fid = (r.get("polygon_feature_id") or "").strip()
        if slug and slug != "none" and fid:
            wanted.setdefault(slug, set()).add(fid)

    out = []
    unknown = []      # a polygon_source that names no source at all -- a DATA defect,
                      # permanent, and not a reason to distrust the index
    unfetched = []    # a real source whose file is absent -- ENVIRONMENTAL, and the only
                      # thing that makes the index unverifiable
    for slug in sorted(wanted):
        entry = cfg.get(slug)
        if not isinstance(entry, dict) or not entry.get("file"):
            unknown.append(slug)
            continue
        path = os.path.join(REPO, entry["file"])
        if not os.path.exists(path):
            unfetched.append(slug)
            continue
        ds = ogr.Open(path)
        if ds is None:
            raise RuntimeError(f"failed to open geospatial source {slug!r}: {path}")
        try:
            layer_name = entry.get("layer")
            lyr = ds.GetLayerByName(layer_name) if layer_name else ds.GetLayer()
            if lyr is None:
                raise RuntimeError(
                    f"layer {layer_name!r} not found in geospatial source {slug!r}: {path}"
                )
            src_ref = lyr.GetSpatialRef()
            tgt = osr.SpatialReference()
            tgt.ImportFromProj4(EQUAL_AREA)
            tr = osr.CoordinateTransformation(src_ref, tgt) if src_ref else None
            temporal = entry.get("temporal") or {}
            ids = wanted[slug]
            int_ids = entry.get("id_type") == "int"
            order = 0
            lyr.ResetReading()
            for feat in lyr:
                v = feat.GetField(entry["id_column"])
                if v is None:
                    order += 1
                    continue
                key = _format_feature_id(v, int_ids)
                match = key in ids or str(v) in ids
                if not match:
                    order += 1
                    continue
                s = e = ""
                sd = ed = ""
                if temporal:
                    s = _parse_year(feat.GetField(temporal["start_column"]))
                    e = _parse_year(feat.GetField(temporal["end_column"]))
                    # FULL DATES, where the source has them (issue 100). A YEAR cannot
                    # say which step a row means when a source subdivides one calendar
                    # year into three or more, which is why two bindings stayed
                    # order-dependent after every other one had been pinned. With the
                    # dates here, the gate can verify a `polygon_feature_date` lands
                    # inside exactly one candidate span WITHOUT data/geodata.
                    sdc = temporal.get("start_date_column")
                    edc = temporal.get("end_date_column")
                    if sdc:
                        sd = _iso_date(feat.GetField(sdc))
                    if edc:
                        ed = _iso_date(feat.GetField(edc))
                area = ""
                g = feat.GetGeometryRef()
                if g is not None and tr is not None:
                    gg = g.Clone()
                    try:
                        gg.Transform(tr)
                        area = round(gg.GetArea() / 1e6, 1)
                    except Exception:
                        area = ""
                out.append({
                    "source": slug, "feature_id": key, "row_order": order,
                    "start_year": s, "end_year": e, "area_km2": area,
                    "start_date": sd, "end_date": ed,
                })
                order += 1
        finally:
            ds = None
    return out, unknown, unfetched


def render(recs):
    import io
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=COLUMNS, lineterminator="\n")
    w.writeheader()
    w.writerows(recs)
    return buf.getvalue()


def skip_in_ci(message: str) -> int:
    """Print the fixed CI-skip token and record this tool in $WHEP_CI_SKIP_LOG; returns 0.

    A SKIP exits 0 and shows green, exactly like a check that verified something. The token and the
    log are what let scripts/validate_ci_skips.py require the set of skipping CI steps to equal its
    allowlist, so this skip stays a recorded decision and a NEW one cannot go silent.
    """
    print(f"SKIP-IN-CI: {message}")
    log = os.environ.get("WHEP_CI_SKIP_LOG")
    if log:
        with open(log, "a", encoding="utf-8") as fh:
            fh.write(os.path.basename(__file__) + "\n")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true",
                    help="verify without writing; exit 1 if stale")
    A = ap.parse_args(argv)

    try:
        from osgeo import ogr  # noqa: F401
    except ImportError as exc:
        print(f"SKIP: GDAL unavailable ({exc})")
        return 0

    for required in (SOURCES, CSV_PATH):
        if not os.path.exists(required):
            print(f"FAIL: required input not found: {required}", file=sys.stderr)
            return 2

    try:
        recs, unknown, unfetched = build()
    except (OSError, RuntimeError, ValueError, KeyError, yaml.YAMLError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 2
    text = render(recs)

    if A.check:
        if not os.path.exists(OUT):
            print(f"--check: FAIL — {OUT} missing; run scripts/write_feature_index.py")
            return 1
        with open(OUT, encoding="utf-8", newline="") as fh:
            have = fh.read()
        if unfetched:
            # Rebuilding from a partial set of sources would DELETE the rows of every
            # source that is not fetched, and --check would then call the committed file
            # stale. In CI nothing is fetched, so this is the normal case, not an error.
            #
            # `unknown` deliberately does NOT trigger this. Four polygon_source values in
            # the wiki name no source in sources.yaml at all, so they are skipped on every
            # run including a fully-fetched one -- treating them as "unavailable" would
            # make --check skip permanently and verify nothing, which is how a check
            # becomes decoration.
            return skip_in_ci(f"write_feature_index.py --check cannot verify, "
                              f"{len(unfetched)} source(s) not fetched: {unfetched}")
        if have == text:
            print(f"--check: PASS — feature index is current ({len(recs)} rows)")
            return 0
        print("--check: FAIL — data/final/polygon_feature_index.csv is stale; run "
              "python3 scripts/write_feature_index.py")
        return 1

    _write_atomic(OUT, text)
    print(f"wrote data/final/polygon_feature_index.csv: {len(recs)} rows")
    if unfetched:
        print(f"  not fetched, so absent from the index: {unfetched}")
    if unknown:
        print(f"  polygon_source values naming no source in sources.yaml: {unknown}")
        print("    (a data defect, not a fetch problem -- build_database reports these too)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
