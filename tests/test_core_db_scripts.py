#!/usr/bin/env python3
"""Offline unit tests for core database, manifest, and geometry scripts.

Covers:
  - scripts/_common.py
  - scripts/build_database.py
  - scripts/write_manifest.py
  - scripts/spherical_edges.py
  - scripts/repair_s2_polygons.py

All tests run 100% offline using temporary directories and tiny synthetic
fixtures (zero network calls, minimal RAM).
"""
from __future__ import annotations

import csv
import datetime
import importlib
import io
import json
import math
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

import numpy as np
import shapely
from osgeo import gdal, ogr, osr
from shapely.geometry import GeometryCollection, LineString, MultiPolygon, Polygon

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import _common  # noqa: E402
import build_database as bd  # noqa: E402
import repair_s2_polygons as r2  # noqa: E402
import spherical_edges as se  # noqa: E402


def _call_cli_main(fn, argv: list[str]) -> int:
    with mock.patch.object(sys, "argv", ["prog", *argv]):
        return fn()


def _make_square_wkt(x0: float = 0.0, y0: float = 0.0, size: float = 1.0) -> str:
    x1, y1 = x0 + size, y0 + size
    return (
        f"MULTIPOLYGON ((({x0} {y0}, {x1} {y0}, {x1} {y1}, {x0} {y1}, {x0} {y0})))"
    )


def _create_tiny_gpkg(
    gpkg_path: Path,
    rows: list[dict],
    geoms: dict[str, ogr.Geometry | None],
    columns: list[str] | None = None,
    include_computed_area: bool = True,
    add_layer: bool = True,
) -> None:
    """Create a tiny GeoPackage with the polities schema for offline testing."""
    ogr.UseExceptions()
    gdal.SetConfigOption("OGR_CURRENT_DATE", bd.GPKG_FIXED_TIMESTAMP)
    if gpkg_path.exists():
        gpkg_path.unlink()
    drv = ogr.GetDriverByName("GPKG")
    ds = drv.CreateDataSource(str(gpkg_path))
    if not add_layer:
        ds = None
        return
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(4326)
    srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    lyr = ds.CreateLayer("polities", srs, ogr.wkbMultiPolygon)
    cols = bd.CSV_COLUMNS if columns is None else columns
    for col in cols:
        ftype = ogr.OFTInteger if col in ("start_year", "end_year") else ogr.OFTString
        lyr.CreateField(ogr.FieldDefn(col, ftype))
    if include_computed_area:
        lyr.CreateField(ogr.FieldDefn(bd.COMPUTED_AREA_FIELD, ogr.OFTReal))
    defn = lyr.GetLayerDefn()
    for row in rows:
        feat = ogr.Feature(defn)
        for col in cols:
            val = row.get(col, "")
            if val == "" or val is None:
                continue
            if col in ("start_year", "end_year"):
                feat.SetField(col, int(val))
            else:
                feat.SetField(col, str(val))
        g = geoms.get(row["polity_code"])
        if g is not None:
            feat.SetGeometry(g)
            if include_computed_area:
                area = bd.geodesic_area_km2(g)
                if area is not None:
                    feat.SetField(bd.COMPUTED_AREA_FIELD, area)
        lyr.CreateFeature(feat)
    lyr = None
    ds = None


def _wiki_page_text(
    polity_code: str = "TST-1900-2000",
    polity_name: str = "Testland",
    start_year: int | str = 1900,
    end_year: int | str = 2000,
    status: str = "draft",
    polity_type: str = "national",
    polygon_status: str = "assigned",
    extra_fm: str = "",
) -> str:
    return (
        "---\n"
        f"polity_code: {polity_code}\n"
        f"polity_name: {polity_name}\n"
        f"start_year: {start_year}\n"
        f"end_year: {end_year}\n"
        f"type: {polity_type}\n"
        "iso3: TST\n"
        "cow: NA\n"
        "continent: Europe\n"
        f"status: {status}\n"
        "last_ingest: 2026-01-01\n"
        "polygon_source: none\n"
        f"polygon_status: {polygon_status}\n"
        f"{extra_fm}"
        "---\n\n"
        f"# {polity_name}\n"
    )


def _setup_mini_build_repo(
    tmp: Path,
    pages: dict[str, str],
    gpkg_rows: list[dict] | None = None,
    gpkg_geoms: dict[str, ogr.Geometry | None] | None = None,
    sources_yaml_text: str = "sources: {}\n",
) -> tuple[Path, Path, Path, Path]:
    """Build a minimal isolated repo tree for build_database.main()."""
    wiki_dir = tmp / "wiki" / "polities"
    scripts_dir = tmp / "scripts"
    out_dir = tmp / "data" / "final"
    wiki_dir.mkdir(parents=True, exist_ok=True)
    scripts_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    sources_yaml = scripts_dir / "sources.yaml"
    sources_yaml.write_text(sources_yaml_text, encoding="utf-8")

    for name, content in pages.items():
        (wiki_dir / name).write_text(content, encoding="utf-8")

    gpkg_path = out_dir / "polities_database.gpkg"
    csv_path = out_dir / "polities_database.csv"

    if gpkg_rows is None:
        parsed_rows = []
        for p in sorted(wiki_dir.glob("*.md")):
            fm = bd.parse_frontmatter(p)
            if isinstance(fm, dict) and fm.get("polity_code"):
                parsed_rows.append(bd.flatten_row(fm))
        gpkg_rows = parsed_rows
    if gpkg_geoms is None:
        gpkg_geoms = {
            r["polity_code"]: ogr.CreateGeometryFromWkt(_make_square_wkt())
            for r in gpkg_rows
        }

    areas = {}
    for code, g in gpkg_geoms.items():
        if g is not None and not g.IsEmpty():
            a = bd.geodesic_area_km2(g)
            if a is not None:
                areas[code] = a
    bd.apply_geodesic_polygon_areas(gpkg_rows, areas)
    _create_tiny_gpkg(gpkg_path, gpkg_rows, gpkg_geoms)
    with open(csv_path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=bd.CSV_COLUMNS, lineterminator="\n")
        w.writeheader()
        for r in gpkg_rows:
            w.writerow({c: r.get(c, "") for c in bd.CSV_COLUMNS})

    return wiki_dir, sources_yaml, out_dir, csv_path


# ---------------------------------------------------------------------------
# 1. scripts/_common.py
# ---------------------------------------------------------------------------


class TestCommon(unittest.TestCase):
    def test_load_baseline_missing_file_returns_empty(self):
        with tempfile.TemporaryDirectory() as td:
            self.assertEqual(_common.load_baseline(os.path.join(td, "nope.txt")), set())

    def test_load_baseline_strips_utf8_bom_and_comments(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "baseline.txt"
            path.write_bytes(
                b"\xef\xbb\xbfAAA-1800-1900\n"
                b"# full-line comment\n"
                b"  BBB-1900-2000  # inline comment\n"
                b"\n"
            )
            self.assertEqual(
                _common.load_baseline(str(path)),
                {"AAA-1800-1900", "BBB-1900-2000"},
            )

    def test_atomic_write_text_replaces_and_cleans_up_on_failure(self):
        self.assertTrue(
            hasattr(_common, "atomic_write_text"),
            "_common.atomic_write_text must exist for atomic file writes",
        )
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "out.txt"
            target.write_text("original\n", encoding="utf-8")

            # Failure during replace must keep original intact and leave zero temp files.
            with mock.patch("os.replace", side_effect=OSError("simulated crash")):
                with self.assertRaises(OSError):
                    _common.atomic_write_text(str(target), "partial\n")
            self.assertEqual(target.read_text(encoding="utf-8"), "original\n")
            self.assertEqual([p.name for p in Path(td).iterdir()], ["out.txt"])

            # Normal call atomically replaces content with exact newlines.
            _common.atomic_write_text(str(target), "updated\nline2\n")
            self.assertEqual(target.read_bytes(), b"updated\nline2\n")
            self.assertEqual([p.name for p in Path(td).iterdir()], ["out.txt"])


# ---------------------------------------------------------------------------
# 2. scripts/build_database.py
# ---------------------------------------------------------------------------


class TestBuildDatabase(unittest.TestCase):
    def test_parse_frontmatter_handles_crlf_bom_and_eof_delimiter(self):
        with tempfile.TemporaryDirectory() as td:
            p_crlf = Path(td) / "crlf.md"
            p_crlf.write_bytes(
                b"\xef\xbb\xbf---\r\npolity_code: AAA-1900-2000\r\nstart_year: 1900\r\n---\r\n# Body\r\n"
            )
            fm_crlf = bd.parse_frontmatter(p_crlf)
            self.assertIsInstance(fm_crlf, dict)
            self.assertEqual(fm_crlf["polity_code"], "AAA-1900-2000")

            p_eof = Path(td) / "eof.md"
            p_eof.write_text("---\npolity_code: BBB-1900-2000\n---", encoding="utf-8")
            fm_eof = bd.parse_frontmatter(p_eof)
            self.assertIsInstance(fm_eof, dict)
            self.assertEqual(fm_eof["polity_code"], "BBB-1900-2000")

    def test_parse_frontmatter_rejects_non_dict_yaml(self):
        with tempfile.TemporaryDirectory() as td:
            for name, body in (
                ("scalar.md", "---\njust a string\n---\n"),
                ("list.md", "---\n- item1\n- item2\n---\n"),
            ):
                p = Path(td) / name
                p.write_text(body, encoding="utf-8")
                with redirect_stderr(io.StringIO()):
                    self.assertIsNone(
                        bd.parse_frontmatter(p),
                        f"non-dict frontmatter in {name} must return None",
                    )

    def test_load_sources_config_utf8_under_c_locale_and_validates_structure(self):
        # Real scripts/sources.yaml contains UTF-8 characters (em-dash, arrows).
        # Under C locale with PYTHONUTF8=0, open() without encoding="utf-8" crashes.
        env = os.environ.copy()
        env["LC_ALL"] = "C"
        env["LANG"] = "C"
        env["PYTHONUTF8"] = "0"
        proc = subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys; sys.path.insert(0, 'scripts'); "
                "import build_database as bd; "
                "cfg = bd.load_sources_config(); assert 'cshapes-2.0' in cfg",
            ],
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
        )
        self.assertEqual(
            proc.returncode,
            0,
            f"load_sources_config failed under ASCII locale: {proc.stderr}",
        )

        # Corrupt/empty YAML must raise ValueError cleanly rather than TypeError/KeyError.
        with tempfile.TemporaryDirectory() as td:
            bad = Path(td) / "sources.yaml"
            bad.write_text("", encoding="utf-8")
            with mock.patch.object(bd, "SOURCES_YAML", bad):
                with self.assertRaises(ValueError):
                    bd.load_sources_config()

    def test_date_key_rejects_invalid_calendar_dates_and_trailing_garbage(self):
        self.assertEqual(bd._date_key("1919-09-10"), (1919, 9, 10))
        self.assertEqual(bd._date_key("1919/09/10"), (1919, 9, 10))
        self.assertEqual(bd._date_key("1919-09-10 00:00:00"), (1919, 9, 10))
        self.assertEqual(bd._date_key(datetime.date(1919, 9, 10)), (1919, 9, 10))
        self.assertIsNone(bd._date_key("1919-13-45"))
        self.assertIsNone(bd._date_key("1919-02-30"))
        self.assertIsNone(bd._date_key("1919-09-10garbage"))
        self.assertIsNone(bd._date_key("1919"))

    def test_find_feature_handles_string_year_3digit_and_bce_years(self):
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            gj = td_path / "src.geojson"
            geojson = {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "properties": {
                            "name": "Ancient",
                            "FromYear": -500,
                            "ToYear": -200,
                        },
                        "geometry": {
                            "type": "Polygon",
                            "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]],
                        },
                    },
                    {
                        "type": "Feature",
                        "properties": {
                            "name": "Medieval",
                            "FromYear": "910/01/01",
                            "ToYear": "990/12/31",
                        },
                        "geometry": {
                            "type": "Polygon",
                            "coordinates": [[[2, 0], [3, 0], [3, 1], [2, 1], [2, 0]]],
                        },
                    },
                    {
                        "type": "Feature",
                        "properties": {
                            "name": "Modern",
                            "FromYear": "1900/01/01",
                            "ToYear": "1950/12/31",
                        },
                        "geometry": {
                            "type": "Polygon",
                            "coordinates": [[[4, 0], [5, 0], [5, 1], [4, 1], [4, 0]]],
                        },
                    },
                    {
                        "type": "Feature",
                        "properties": {
                            "name": "None",
                            "FromYear": "1900/01/01",
                            "ToYear": "1950/12/31",
                        },
                        "geometry": {
                            "type": "Polygon",
                            "coordinates": [[[6, 0], [7, 0], [7, 1], [6, 1], [6, 0]]],
                        },
                    },
                ],
            }
            gj.write_text(json.dumps(geojson), encoding="utf-8")
            cfg = {
                "test-src": {
                    "file": "src.geojson",
                    "id_column": "name",
                    "id_type": "str",
                    "temporal": {
                        "start_column": "FromYear",
                        "end_column": "ToYear",
                        "match_year": "within",
                    },
                },
                "bad-policy": {
                    "file": "src.geojson",
                    "id_column": "name",
                    "id_type": "str",
                    "temporal": {
                        "start_column": "FromYear",
                        "end_column": "ToYear",
                        "match_year": "invalid_policy",
                    },
                },
            }
            with mock.patch.object(bd, "REPO_ROOT", td_path):
                reader = bd.SourceReader(cfg)
                # String feature_year must not crash with TypeError.
                f_mod = reader.find_feature("test-src", "Modern", "1920")
                self.assertIsNotNone(f_mod)
                # 3-digit year string "910/01/01" must parse cleanly instead of ValueError.
                f_med = reader.find_feature("test-src", "Medieval", 950)
                self.assertIsNotNone(f_med)
                # Negative BCE year -500 must not be truncated to -50.
                f_anc = reader.find_feature("test-src", "Ancient", -300)
                self.assertIsNotNone(f_anc)
                self.assertIsNone(reader.find_feature("test-src", "Ancient", -100))
                # feature_id=None must not match literal "None".
                self.assertIsNone(reader.find_feature("test-src", None, 1920))
                # Unknown match_year policy must fail loud instead of matching everything.
                with self.assertRaises(ValueError):
                    reader.find_feature("bad-policy", "Modern", 1920)

    def test_gpkg_attribute_mismatches_detects_missing_rows_dupes_schema_and_empty_gpkg(self):
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            r1 = bd.flatten_row(
                {
                    "polity_code": "AAA-1900-2000",
                    "polity_name": "Alpha",
                    "start_year": 1900,
                    "end_year": 2000,
                    "type": "national",
                    "status": "draft",
                    "polygon_status": "assigned",
                }
            )
            r2 = bd.flatten_row(
                {
                    "polity_code": "BBB-1900-2000",
                    "polity_name": "Beta",
                    "start_year": 1900,
                    "end_year": 2000,
                    "type": "national",
                    "status": "draft",
                    "polygon_status": "unassigned",
                }
            )
            sq = ogr.CreateGeometryFromWkt(_make_square_wkt())
            areas = {"AAA-1900-2000": bd.geodesic_area_km2(sq)}
            bd.apply_geodesic_polygon_areas([r1, r2], areas)

            # 1) GPKG missing r2 (present in wiki, absent from GPKG)
            gpkg_missing = td_path / "missing_row.gpkg"
            _create_tiny_gpkg(gpkg_missing, [r1], {"AAA-1900-2000": sq})
            mismatches = bd.gpkg_attribute_mismatches([r1, r2], gpkg_missing, geom_areas=areas)
            self.assertTrue(
                any(code == "BBB-1900-2000" and fld == "<row>" for code, fld, _, _ in mismatches),
                f"Expected missing GPKG row BBB-1900-2000 to be flagged, got {mismatches}",
            )

            # 2) GPKG with duplicate polity_code
            gpkg_dup = td_path / "dup_row.gpkg"
            _create_tiny_gpkg(gpkg_dup, [r1, r1], {"AAA-1900-2000": sq})
            mismatches_dup = bd.gpkg_attribute_mismatches([r1], gpkg_dup, geom_areas=areas)
            self.assertTrue(
                any(code == "AAA-1900-2000" and fld == "<row>" for code, fld, _, _ in mismatches_dup),
                f"Expected duplicate GPKG row to be flagged, got {mismatches_dup}",
            )

            # 3) GPKG missing a required column (`stated_area_km2`)
            gpkg_col = td_path / "missing_col.gpkg"
            short_cols = [c for c in bd.CSV_COLUMNS if c != "stated_area_km2"]
            _create_tiny_gpkg(gpkg_col, [r1], {"AAA-1900-2000": sq}, columns=short_cols)
            mismatches_col = bd.gpkg_attribute_mismatches([r1], gpkg_col, geom_areas=areas)
            self.assertTrue(
                any(fld == "stated_area_km2" for _, fld, _, _ in mismatches_col),
                f"Expected missing GPKG column stated_area_km2 to be flagged, got {mismatches_col}",
            )

            # 4) 0-layer empty GPKG must not crash with AttributeError
            gpkg_empty = td_path / "nolayer.gpkg"
            _create_tiny_gpkg(gpkg_empty, [], {}, add_layer=False)
            self.assertEqual(bd.gpkg_geodesic_areas(gpkg_empty), {})
            mismatches_empty = bd.gpkg_attribute_mismatches([r1], gpkg_empty, geom_areas=areas)
            self.assertTrue(mismatches_empty)

    def test_check_fails_on_unreadable_duplicate_missing_code_and_inverted_years(self):
        # (a) Unreadable YAML page added alongside valid pages
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            wiki_dir, sources_yaml, out_dir, _ = _setup_mini_build_repo(
                td_path,
                {"aaa-1900-2000.md": _wiki_page_text("AAA-1900-2000", "Alpha")},
            )
            (wiki_dir / "broken.md").write_text("---\npolity_code: [unclosed\n---\n", encoding="utf-8")
            with mock.patch.multiple(
                bd, REPO_ROOT=td_path, WIKI_DIR=wiki_dir, SOURCES_YAML=sources_yaml, OUT_DIR=out_dir
            ):
                with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                    rc = _call_cli_main(bd.main, ["--check"])
            self.assertNotEqual(rc, 0, "--check must fail when a wiki page has unreadable frontmatter")

        # (b) Page with valid YAML but missing polity_code
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            wiki_dir, sources_yaml, out_dir, _ = _setup_mini_build_repo(
                td_path,
                {"aaa-1900-2000.md": _wiki_page_text("AAA-1900-2000", "Alpha")},
            )
            (wiki_dir / "nocode.md").write_text("---\npolity_name: Nameless\n---\n", encoding="utf-8")
            with mock.patch.multiple(
                bd, REPO_ROOT=td_path, WIKI_DIR=wiki_dir, SOURCES_YAML=sources_yaml, OUT_DIR=out_dir
            ):
                with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                    rc = _call_cli_main(bd.main, ["--check"])
            self.assertNotEqual(rc, 0, "--check must fail when a wiki page lacks polity_code")

        # (c) Duplicate polity_code across two pages
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            wiki_dir, sources_yaml, out_dir, _ = _setup_mini_build_repo(
                td_path,
                {"aaa-1900-2000.md": _wiki_page_text("AAA-1900-2000", "Alpha")},
            )
            (wiki_dir / "dup-1900-2000.md").write_text(
                _wiki_page_text("AAA-1900-2000", "Alpha Duplicate"), encoding="utf-8"
            )
            with mock.patch.multiple(
                bd, REPO_ROOT=td_path, WIKI_DIR=wiki_dir, SOURCES_YAML=sources_yaml, OUT_DIR=out_dir
            ):
                with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                    rc = _call_cli_main(bd.main, ["--check"])
            self.assertNotEqual(rc, 0, "--check must fail on duplicate polity_code")

        # (d) Exclusive [start_year, end_year): start_year >= end_year must fail --check
        for bad_start, bad_end in ((1950, 1950), (1960, 1950)):
            with tempfile.TemporaryDirectory() as td:
                td_path = Path(td)
                wiki_dir, sources_yaml, out_dir, _ = _setup_mini_build_repo(
                    td_path,
                    {
                        "bad-1950-1950.md": _wiki_page_text(
                            "BAD-1950-1950", "BadSpan", start_year=bad_start, end_year=bad_end
                        )
                    },
                )
                with mock.patch.multiple(
                    bd,
                    REPO_ROOT=td_path,
                    WIKI_DIR=wiki_dir,
                    SOURCES_YAML=sources_yaml,
                    OUT_DIR=out_dir,
                ):
                    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                        rc = _call_cli_main(bd.main, ["--check"])
                self.assertNotEqual(
                    rc,
                    0,
                    f"--check must fail on invalid exclusive span [{bad_start}, {bad_end})",
                )

    def test_sync_attributes_fails_without_clobbering_csv_when_gpkg_polities_differ(self):
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            wiki_dir, sources_yaml, out_dir, csv_path = _setup_mini_build_repo(
                td_path,
                {"aaa-1900-2000.md": _wiki_page_text("AAA-1900-2000", "Alpha")},
            )
            original_csv = csv_path.read_text(encoding="utf-8")
            # Add a second wiki page absent from the GPKG.
            (wiki_dir / "bbb-1900-2000.md").write_text(
                _wiki_page_text("BBB-1900-2000", "Beta"), encoding="utf-8"
            )
            with mock.patch.multiple(
                bd, REPO_ROOT=td_path, WIKI_DIR=wiki_dir, SOURCES_YAML=sources_yaml, OUT_DIR=out_dir
            ):
                with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                    rc = _call_cli_main(bd.main, ["--sync-attributes"])
            self.assertNotEqual(
                rc, 0, "--sync-attributes must return non-zero when GPKG polity set differs"
            )
            self.assertEqual(
                csv_path.read_text(encoding="utf-8"),
                original_csv,
                "--sync-attributes must not overwrite CSV when GPKG sync cannot proceed",
            )

    def test_full_build_aborts_before_overwriting_outputs_on_skipped_pages(self):
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            wiki_dir, sources_yaml, out_dir, csv_path = _setup_mini_build_repo(
                td_path,
                {"aaa-1900-2000.md": _wiki_page_text("AAA-1900-2000", "Alpha")},
            )
            gpkg_path = out_dir / "polities_database.gpkg"
            orig_csv = csv_path.read_bytes()
            orig_gpkg = gpkg_path.read_bytes()
            (wiki_dir / "dup.md").write_text(
                _wiki_page_text("AAA-1900-2000", "Duplicate"), encoding="utf-8"
            )
            with mock.patch.multiple(
                bd, REPO_ROOT=td_path, WIKI_DIR=wiki_dir, SOURCES_YAML=sources_yaml, OUT_DIR=out_dir
            ):
                with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                    rc = _call_cli_main(
                        bd.main, ["--allow-fewer-geometries", "--simplify-tolerance", "0"]
                    )
            self.assertNotEqual(rc, 0)
            self.assertEqual(csv_path.read_bytes(), orig_csv)
            self.assertEqual(gpkg_path.read_bytes(), orig_gpkg)

    def test_write_gpkg_and_write_csv_are_atomic_on_error(self):
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            row = bd.flatten_row(
                {
                    "polity_code": "AAA-1900-2000",
                    "polity_name": "Alpha",
                    "start_year": 1900,
                    "end_year": 2000,
                    "type": "national",
                    "status": "draft",
                    "polygon_status": "assigned",
                }
            )
            sq = ogr.CreateGeometryFromWkt(_make_square_wkt())
            gpkg_path = td_path / "polities_database.gpkg"
            _create_tiny_gpkg(gpkg_path, [row], {"AAA-1900-2000": sq})
            orig_gpkg = gpkg_path.read_bytes()

            # Simulate an error mid-write inside write_gpkg.
            with mock.patch.object(
                bd, "densify_planar_edges", side_effect=RuntimeError("mid-write boom")
            ):
                with self.assertRaises(RuntimeError):
                    bd.write_gpkg(
                        [row],
                        {"AAA-1900-2000": sq},
                        gpkg_path,
                        simplify_tolerance=0.0,
                        densify_tolerance=0.001,
                    )
            self.assertTrue(gpkg_path.exists(), "existing GPKG must not be deleted on failure")
            self.assertEqual(gpkg_path.read_bytes(), orig_gpkg)
            self.assertEqual([p.name for p in td_path.iterdir()], ["polities_database.gpkg"])

            # Simulate an error mid-write inside write_csv (extra unexpected key).
            csv_path = td_path / "polities_database.csv"
            csv_path.write_text("existing-csv-content\n", encoding="utf-8")
            bad_row = dict(row, unexpected_extra_column="boom")
            with self.assertRaises(ValueError):
                bd.write_csv([row, bad_row], csv_path)
            self.assertEqual(csv_path.read_text(encoding="utf-8"), "existing-csv-content\n")
            self.assertEqual(
                sorted(p.name for p in td_path.iterdir()),
                ["polities_database.csv", "polities_database.gpkg"],
            )

    def test_polygonal_only_drops_empty_polygon_and_rejects_bad_tolerances(self):
        empty_poly = ogr.Geometry(ogr.wkbPolygon)
        self.assertIsNone(
            bd._polygonal_only(empty_poly),
            "_polygonal_only must return None for an empty Polygon",
        )
        sq = ogr.CreateGeometryFromWkt(_make_square_wkt())
        with self.assertRaises(ValueError):
            bd.densify_planar_edges(sq, float("nan"))
        with self.assertRaises(SystemExit) as cm:
            with redirect_stderr(io.StringIO()):
                _call_cli_main(bd.main, ["--simplify-tolerance", "-0.01", "--check"])
        self.assertEqual(cm.exception.code, 2)


# ---------------------------------------------------------------------------
# 3. scripts/write_manifest.py
# ---------------------------------------------------------------------------


def _import_write_manifest_safely():
    """Import write_manifest with bogus argv so pre-fix import-time CLI fails safely
    without touching data/final/polities_manifest.json."""
    sys.modules.pop("write_manifest", None)
    with mock.patch.object(sys, "argv", ["write_manifest.py", "--not-a-real-flag"]):
        with redirect_stderr(io.StringIO()):
            return importlib.import_module("write_manifest")


def _setup_mini_manifest_repo(tmp: Path, csv_rows: list[dict] | None = None) -> Path:
    data_final = tmp / "data" / "final"
    scripts_dir = tmp / "scripts"
    data_final.mkdir(parents=True, exist_ok=True)
    scripts_dir.mkdir(parents=True, exist_ok=True)

    rows = (
        [
            {
                "polity_code": "AAA-1900-2000",
                "polity_name": "Alpha",
                "start_year": "1900",
                "end_year": "2000",
                "polity_type": "national",
                "iso3_code": "AAA",
                "cow_code": "100",
                "continent": "Europe",
                "wiki_status": "reviewed",
                "last_ingest": "2026-01-01",
                "polygon_source": "none",
                "polygon_feature_id": "",
                "polygon_feature_year": "",
                "polygon_status": "unassigned",
                "polygon_area_km2": "",
                "predecessor": "",
                "successor": "",
                "polygon_feature_date": "",
                "polygon_area_source": "",
                "stated_area_km2": "",
            }
        ]
        if csv_rows is None
        else csv_rows
    )
    csv_path = data_final / "polities_database.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=bd.CSV_COLUMNS, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow(r)
    return tmp


class TestWriteManifest(unittest.TestCase):
    def test_import_has_no_cli_side_effects(self):
        wm = _import_write_manifest_safely()
        self.assertTrue(callable(getattr(wm, "main", None)))
        self.assertTrue(callable(getattr(wm, "build_manifest", None)))

    def test_area_map_coverage_handles_inf_nan_zero_year_and_missing_area(self):
        wm = _import_write_manifest_safely()
        rows = [
            {"area_code": "1", "year_start": "0", "year_end": "2000"},
            {"area_code": "2", "year_start": "inf", "year_end": "-inf"},
            {"area_code": "3", "year_start": "nan", "year_end": "1970"},
            {"area_code": "4", "year_start": "1992", "year_end": "2025"},
            {"year_start": "1961", "year_end": "2025"},  # missing area_code
        ]
        cov = wm.area_map_coverage(rows)
        self.assertEqual(cov["earliest_year_start"], 0)
        self.assertEqual(cov["latest_year_end"], 2025)
        self.assertEqual(cov["areas_with_a_row_covering_the_era_start"], 1)
        self.assertEqual(cov["areas_first_covered_after_the_era_start"], 1)
        self.assertEqual(cov["pre_reporting_rows"], 1)

    def test_missing_empty_and_duplicate_csv_fail_cleanly(self):
        wm = _import_write_manifest_safely()
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            # Missing CSV -> exit code 2
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                rc_missing = wm.main(["--check"], repo=str(td_path))
            self.assertEqual(rc_missing, 2)

            # Empty 0-byte CSV -> exit code 2 (not unhandled StopIteration)
            csv_path = td_path / "data" / "final" / "polities_database.csv"
            csv_path.parent.mkdir(parents=True, exist_ok=True)
            csv_path.write_text("", encoding="utf-8")
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                rc_empty = wm.main(["--check"], repo=str(td_path))
            self.assertEqual(rc_empty, 2)

        # Duplicate polity_code -> exit code 1 (not silent non-deterministic hash)
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            base_row = {c: "" for c in bd.CSV_COLUMNS}
            base_row.update(
                {
                    "polity_code": "DUP-1900-2000",
                    "polity_name": "One",
                    "start_year": "1900",
                    "end_year": "2000",
                    "wiki_status": "draft",
                }
            )
            dup_row = dict(base_row, polity_name="Two")
            _setup_mini_manifest_repo(td_path, [base_row, dup_row])
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                rc_dup = wm.main(["--check"], repo=str(td_path))
            self.assertEqual(rc_dup, 1)

    def test_check_reports_partial_json_and_all_section_diffs(self):
        wm = _import_write_manifest_safely()
        with tempfile.TemporaryDirectory() as td:
            td_path = _setup_mini_manifest_repo(Path(td))
            manifest_path = td_path / "data" / "final" / "polities_manifest.json"
            # Valid JSON missing `counts` must NOT print "unparseable".
            manifest_path.write_text("{}\n", encoding="utf-8")
            out = io.StringIO()
            with redirect_stdout(out), redirect_stderr(io.StringIO()):
                rc = wm.main(["--check"], repo=str(td_path))
            self.assertEqual(rc, 1)
            self.assertNotIn("unparseable", out.getvalue())

            # Write valid manifest, then mutate a section (`local_iso3_codes`) and verify
            # `--check` names the drifted section.
            with redirect_stdout(io.StringIO()):
                rc_w = wm.main([], repo=str(td_path))
            self.assertEqual(rc_w, 0)
            man = json.loads(manifest_path.read_text(encoding="utf-8"))
            man["local_iso3_codes"] = ["DRIFT"]
            manifest_path.write_text(json.dumps(man, indent=1) + "\n", encoding="utf-8")
            out2 = io.StringIO()
            with redirect_stdout(out2):
                rc2 = wm.main(["--check"], repo=str(td_path))
            self.assertEqual(rc2, 1)
            self.assertIn("local_iso3_codes", out2.getvalue())

    def test_atomic_write_short_csv_rows_and_bom_local_iso3(self):
        wm = _import_write_manifest_safely()
        with tempfile.TemporaryDirectory() as td:
            td_path = _setup_mini_manifest_repo(Path(td))
            # UTF-8 BOM + duplicate entry in local_iso3 baseline
            baseline = td_path / "scripts" / "validate_local_iso_codes_baseline.txt"
            baseline.write_bytes(
                b"\xef\xbb\xbfAUH # local historical code\n"
                b"AUH # local duplicate\n"
                b"FRA # iso\n"
            )
            # Short row in stated_area_basis (missing `source` -> None from DictReader)
            basis = td_path / "data" / "final" / "source_stated_area_basis.csv"
            basis.write_text(
                "polity_code,source,basis_flag\nAAA-1900-2000\nAAA-1900-2000,iia,ok\n",
                encoding="utf-8",
            )
            manifest, _ = wm.build_manifest(repo=str(td_path))
            self.assertEqual(manifest["local_iso3_codes"], ["AUH"])
            self.assertEqual(manifest["stated_area_basis"]["sources"], ["iia"])

            # Atomic write failure leaves original manifest intact with zero temp files.
            manifest_path = td_path / "data" / "final" / "polities_manifest.json"
            manifest_path.write_text('{"sentinel": true}\n', encoding="utf-8")
            with mock.patch("os.replace", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    with redirect_stdout(io.StringIO()):
                        wm.main([], repo=str(td_path))
            self.assertEqual(
                manifest_path.read_text(encoding="utf-8"), '{"sentinel": true}\n'
            )
            tmp_files = list((td_path / "data" / "final").glob("*.tmp"))
            self.assertEqual(tmp_files, [])


# ---------------------------------------------------------------------------
# 4. scripts/spherical_edges.py
# ---------------------------------------------------------------------------


class TestSphericalEdges(unittest.TestCase):
    def test_densify_edge_enforces_tolerance_on_all_subsegments_and_is_symmetric(self):
        tol = 0.001
        for p1, p2 in (
            ((0.0, 0.0), (20.0, 75.0)),
            ((-10.0, -20.0), (20.0, 60.0)),
            ((-123.0, 49.0), (-95.0, 49.0)),
        ):
            fwd_mid = se.densify_edge(*p1, *p2, tolerance_deg=tol)
            rev_mid = se.densify_edge(*p2, *p1, tolerance_deg=tol)
            self.assertEqual(
                len(fwd_mid),
                len(rev_mid),
                f"densify_edge must be direction-symmetric for {p1}->{p2}",
            )
            pts = [p1] + fwd_mid + [p2]
            max_dev = float(se.path_deviations_deg(pts, samples=65).max())
            self.assertLessEqual(
                max_dev,
                tol,
                f"every sub-segment of {p1}->{p2} must stay <= {tol} deg, got {max_dev}",
            )

    def test_densify_ring_empty_input_and_invalid_tolerance(self):
        self.assertEqual(se.densify_ring([]), [])
        self.assertEqual(se.densify_ring([(10.0, 20.0)]), [(10.0, 20.0)])
        for bad_tol in (0.0, -0.01, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                se.densify_edge(0.0, 49.0, 20.0, 49.0, tolerance_deg=bad_tol)
            with self.assertRaises(ValueError):
                se.densify_ring([(0.0, 49.0), (20.0, 49.0)], tolerance_deg=bad_tol)

    def test_antipodal_and_pole_degenerate_edges(self):
        # Antipodal pole-to-pole edge has no unique great circle and must not return
        # floating-point garbage deviation (was 15.79 deg).
        self.assertEqual(se.edge_deviation_deg(0.0, 90.0, 90.0, -90.0), 0.0)
        # Antipodal endpoints in rendered_latitudes must raise ValueError instead of
        # returning floating-point garbage [90, 52.046, 0, -52.046, -90].
        with self.assertRaises(ValueError):
            se.rendered_latitudes(0.0, 90.0, 0.0, -90.0, samples=5)
        with self.assertRaises(ValueError):
            se.rendered_latitudes(0.0, 0.0, 180.0, 0.0, samples=5)
        # Coincident points at the North Pole stay at 90.0 without NaN.
        lats = se.rendered_latitudes(0.0, 90.0, 90.0, 90.0, samples=5)
        self.assertTrue(np.allclose(lats, 90.0))

    def test_parameter_and_nonfinite_guards(self):
        with self.assertRaises(ValueError):
            se.path_deviations_deg([(0.0, 49.0), (20.0, 49.0)], samples=0)
        with self.assertRaises(ValueError):
            se.path_deviations_deg([(0.0, 49.0), (20.0, 49.0)], chunk=0)
        with self.assertRaises(ValueError):
            se.path_deviations_deg([(float("nan"), 49.0), (20.0, 49.0)])
        with self.assertRaises(ValueError):
            se.edge_displaced_area_m2(0.0, 49.0, 20.0, 49.0, samples=0)
        with self.assertRaises(ValueError):
            se.rendered_latitudes(0.0, 49.0, 20.0, 49.0, samples=0)
        # Antimeridian wrap in edge_displaced_area_m2 returns 0.0 consistently.
        self.assertEqual(se.edge_displaced_area_m2(-179.0, 10.0, 179.0, 10.0), 0.0)


# ---------------------------------------------------------------------------
# 5. scripts/repair_s2_polygons.py
# ---------------------------------------------------------------------------


class TestRepairS2Polygons(unittest.TestCase):
    def test_as_multipolygon_nested_collections_and_non_polygonal_inputs(self):
        sq = Polygon([(0, 0), (1, 0), (1, 1), (0, 1), (0, 0)])
        nested = GeometryCollection([GeometryCollection([sq]), LineString([(0, 0), (2, 2)])])
        out = r2._as_multipolygon(nested)
        self.assertEqual(out.geom_type, "MultiPolygon")
        self.assertAlmostEqual(out.area, 1.0)

        # Pure non-polygonal geometry returns empty MultiPolygon instead of crashing.
        empty_out = r2._as_multipolygon(LineString([(0, 0), (1, 1)]))
        self.assertEqual(empty_out.geom_type, "MultiPolygon")
        self.assertTrue(empty_out.is_empty)

    def test_repair_geometry_never_empties_nonempty_input_and_falls_back_to_node(self):
        # Degenerate retracing ring (s2-invalid, zero area): must NOT crash in node
        # and must NOT silently collapse to an empty geometry that s2_failure calls valid.
        retrace = Polygon([(0, 0), (2, 0), (2, 1), (2, 0), (0, 0)])
        self.assertIsNotNone(r2.s2_failure(retrace))
        for method in r2.METHODS:
            repaired = r2.repair_geometry(retrace, method=method)
            self.assertFalse(
                repaired.is_empty,
                f"repair_geometry(method={method!r}) must not turn non-empty input into EMPTY",
            )
            self.assertIsNotNone(r2.s2_failure(repaired))

        # Tiny sliver bowtie smaller than SNAP_GRID_DEGREES: `node` snaps to empty ->
        # must return original unchanged (still s2-invalid) rather than EMPTY.
        sliver = Polygon([(0, 0), (1e-12, 1e-12), (1e-12, 0), (0, 1e-12), (0, 0)])
        rep_sliver = r2.repair_geometry(sliver, method="node")
        self.assertFalse(rep_sliver.is_empty)
        self.assertIsNotNone(r2.s2_failure(rep_sliver))

        # When buffer(0) collapses to empty on a geometry `node` CAN rescue, preserve
        # must fall through to `node` instead of accepting the empty result.
        bowtie = Polygon([(0, 0), (2, 2), (2, 0), (0, 2), (0, 0)])
        with mock.patch.object(Polygon, "buffer", return_value=Polygon()):
            rep_fb = r2.repair_geometry(bowtie, method="preserve")
        self.assertFalse(rep_fb.is_empty)
        self.assertIsNone(r2.s2_failure(rep_fb))
        self.assertGreater(rep_fb.area, 0.0)

    def test_geodesic_area_km2_handles_none_and_empty(self):
        self.assertEqual(r2.geodesic_area_km2(None), 0.0)
        self.assertEqual(r2.geodesic_area_km2(Polygon()), 0.0)
        self.assertEqual(r2.geodesic_area_km2(MultiPolygon()), 0.0)

    def test_main_dry_run_readonly_unfixed_exit_code_and_corrupt_gpkg(self):
        bowtie_ogr = ogr.CreateGeometryFromWkt(
            "MULTIPOLYGON (((0 0, 2 2, 2 0, 0 2, 0 0)))"
        )
        retrace_ogr = ogr.CreateGeometryFromWkt(
            "MULTIPOLYGON (((0 0, 2 0, 2 1, 2 0, 0 0)))"
        )
        row_fix = {"polity_code": "FIX-1900-2000"}
        row_bad = {"polity_code": "BAD-1900-2000"}

        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            gpkg = td_path / "test.gpkg"
            _create_tiny_gpkg(
                gpkg,
                [row_fix, row_bad],
                {"FIX-1900-2000": bowtie_ogr, "BAD-1900-2000": retrace_ogr},
                columns=["polity_code"],
                include_computed_area=False,
            )
            # Make file read-only: --dry-run must open read-only and still report exit 1
            # because BAD-1900-2000 remains unfixed even though FIX-1900-2000 is fixable!
            gpkg.chmod(stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
            try:
                with mock.patch.object(r2, "POLITIES_GPKG", str(gpkg)):
                    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                        rc_dry = _call_cli_main(r2.main, ["--dry-run"])
                self.assertEqual(
                    rc_dry,
                    1,
                    "--dry-run must exit 1 when unfixed geometries exist alongside repairable ones",
                )
            finally:
                gpkg.chmod(stat.S_IRUSR | stat.S_IWUSR)

            # Corrupt GPKG must exit 2 cleanly instead of crashing with AttributeError.
            corrupt = td_path / "corrupt.gpkg"
            corrupt.write_bytes(b"not a sqlite geopackage")
            with mock.patch.object(r2, "POLITIES_GPKG", str(corrupt)):
                with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                    rc_corrupt = _call_cli_main(r2.main, ["--dry-run"])
            self.assertEqual(rc_corrupt, 2)

            # Real write mode on a repairable GPKG fixes it cleanly with pinned timestamp.
            gpkg_rw = td_path / "rw.gpkg"
            _create_tiny_gpkg(
                gpkg_rw,
                [row_fix],
                {"FIX-1900-2000": bowtie_ogr},
                columns=["polity_code"],
                include_computed_area=False,
            )
            with mock.patch.object(r2, "POLITIES_GPKG", str(gpkg_rw)):
                with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                    rc_rw = _call_cli_main(r2.main, [])
            self.assertEqual(rc_rw, 0)
            ds = ogr.Open(str(gpkg_rw))
            lyr = ds.GetLayer(0)
            feat = lyr.GetNextFeature()
            repaired_geom = shapely.from_wkb(bytes(feat.GetGeometryRef().ExportToWkb()))
            ds = None
            self.assertIsNone(r2.s2_failure(repaired_geom))
            self.assertGreater(repaired_geom.area, 0.0)


if __name__ == "__main__":
    unittest.main()
