#!/usr/bin/env python3
"""Offline regression tests for footnote extraction, subnational generator, and family shadowing.

Covers mechanical defects across:
  - pipelines/footnote-territory-extraction/consolidate_footnotes.py
  - pipelines/footnote-territory-extraction/prepare_batches.py
  - pipelines/footnote-territory-extraction/validate_proposals.py
  - pipelines/subnational-vocabulary/10_generate_pages.py
  - scripts/audit_family_shadowing.py

Every test uses tiny in-memory/tempdir fixtures only (zero network, no repo writes).
"""
from __future__ import annotations

import csv
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import geopandas as gpd
import openpyxl
import pandas as pd
import yaml
from shapely.geometry import Point, Polygon

REPO = Path(__file__).resolve().parent.parent
CONSOLIDATE_SCRIPT = (
    REPO / "pipelines" / "footnote-territory-extraction" / "consolidate_footnotes.py"
)
BATCHES_SCRIPT = (
    REPO / "pipelines" / "footnote-territory-extraction" / "prepare_batches.py"
)
VALIDATE_SCRIPT = (
    REPO / "pipelines" / "footnote-territory-extraction" / "validate_proposals.py"
)
SUBNAT_SCRIPT = (
    REPO / "pipelines" / "subnational-vocabulary" / "10_generate_pages.py"
)
SHADOW_SCRIPT = REPO / "scripts" / "audit_family_shadowing.py"
COMMON_SCRIPT = REPO / "scripts" / "_common.py"


def _load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, str(path))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _ascii_locale_env() -> dict[str, str]:
    env = os.environ.copy()
    env["LC_ALL"] = "C"
    env["LANG"] = "C"
    env["PYTHONCOERCECLOCALE"] = "0"
    env["PYTHONUTF8"] = "0"
    return env


def _write_footer_xlsx(path: Path, rows: list[tuple]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["page_number", "table_number", "footer_text"])
    for r in rows:
        ws.append(list(r))
    wb.save(path)
    wb.close()


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def _stage_validate_tree(root: Path, sentinel: str = "ORIGINAL-FLAGS-SENTINEL\n") -> tuple[Path, Path]:
    script_dst = root / "pipelines" / "footnote-territory-extraction" / "validate_proposals.py"
    script_dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(VALIDATE_SCRIPT, script_dst)
    flags_dst = root / "pipelines" / "polity-autoimprove" / "state" / "footnote_flags.csv"
    flags_dst.parent.mkdir(parents=True, exist_ok=True)
    flags_dst.write_text(sentinel, encoding="utf-8")
    return script_dst, flags_dst


def _stage_subnat_tree(
    root: Path,
    db_rows: list[dict],
    gadm_gdf: gpd.GeoDataFrame,
    panel_df: pd.DataFrame,
) -> tuple[Path, Path, Path]:
    script_dst = root / "pipelines" / "subnational-vocabulary" / "10_generate_pages.py"
    script_dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(SUBNAT_SCRIPT, script_dst)

    db_path = root / "data" / "final" / "polities_database.csv"
    _write_csv(
        db_path,
        ["polity_code", "polity_type", "start_year", "end_year", "wiki_status"],
        db_rows,
    )

    gadm_path = root / "data" / "geodata" / "gadm-4.1" / "gadm41_adm1.gpkg"
    gadm_path.parent.mkdir(parents=True, exist_ok=True)
    gadm_gdf.to_file(gadm_path, driver="GPKG")

    wiki_dir = root / "wiki" / "polities"
    wiki_dir.mkdir(parents=True, exist_ok=True)

    panel_path = root / "panel.parquet"
    panel_df.to_parquet(panel_path, index=False)
    return script_dst, panel_path, wiki_dir


def _stage_shadow_tree(root: Path, gdf: gpd.GeoDataFrame) -> Path:
    scripts_dir = root / "scripts"
    scripts_dir.mkdir(parents=True, exist_ok=True)
    script_dst = scripts_dir / "audit_family_shadowing.py"
    shutil.copy(SHADOW_SCRIPT, script_dst)
    shutil.copy(COMMON_SCRIPT, scripts_dir / "_common.py")

    gpkg_path = root / "data" / "final" / "polities_database.gpkg"
    gpkg_path.parent.mkdir(parents=True, exist_ok=True)
    gdf.to_file(gpkg_path, driver="GPKG")
    return script_dst


def _box(x0: float, y0: float, size: float = 1.0) -> Polygon:
    return Polygon([
        (x0, y0),
        (x0 + size, y0),
        (x0 + size, y0 + size),
        (x0, y0 + size),
        (x0, y0),
    ])


def _pinned_disjoint_base_rows() -> list[dict]:
    """Minimal disjoint live rows for all polity codes named in PINNED_DISJOINT."""
    codes = [
        "IDN-OTH-1949-1951",
        "NNG-1949-1963",
        "IDN-JVM-1949-1951",
        "IDN-BLB-1949-1951",
        "FRIN-1816-1954",
        "HYD-1724-1948",
        "INU-1937-1947",
        "IND-XFP-1949-1954",
        "PTIND-1816-1961",
        "IND-XPT-1954-1961",
        "TRP-1943-1951",
        "CYR-1949-1951",
        "FEZ-1943-1951",
        "CYR-1943-1949",
    ]
    rows = []
    for idx, code in enumerate(codes):
        x = float(idx * 5)
        rows.append({
            "polity_code": code,
            "polity_name": code,
            "iso3_code": "NA",
            "polity_type": "territory",
            "start_year": 1900,
            "end_year": 2000,
            "wiki_status": "draft",
            "geometry": _box(x, 0.0, 1.0),
        })
    return rows


class TestConsolidateFootnotes(unittest.TestCase):
    def test_parse_meta_year_before_page_range(self):
        mod = _load_module(CONSOLIDATE_SCRIPT, "consolidate_footnotes_test1")
        src, yr, topic, comm, pr, _leaf, _rel = mod.parse_meta(
            "/base/fao_crops/fao_crops_1961_39_40_barley/footers_1.xlsx",
            "/base",
        )
        self.assertEqual(src, "fao")
        self.assertEqual(yr, "1961")
        self.assertEqual(topic, "crops")
        self.assertEqual(pr, "39-40")
        self.assertEqual(comm, "barley")

        # Single page after year must not steal year as start of page range
        _, yr2, _, comm2, pr2, _, _ = mod.parse_meta(
            "/base/fao_crops/fao_crops_1961_39_barley/footers_1.xlsx",
            "/base",
        )
        self.assertEqual(yr2, "1961")
        self.assertEqual(pr2, "")
        self.assertEqual(comm2, "fao_crops_1961_39_barley")

        # Without year prefix, two-number page range still parses
        _, _, _, comm3, pr3, _, _ = mod.parse_meta(
            "/base/fao_crops/fao_crops_39_40_barley/footers_1.xlsx",
            "/base",
        )
        self.assertEqual(pr3, "39-40")
        self.assertEqual(comm3, "barley")

    def test_parse_meta_topic_word_boundary_and_case(self):
        mod = _load_module(CONSOLIDATE_SCRIPT, "consolidate_footnotes_test2")
        # "upland_rice" must not match topic "land" before "crops"
        _, _, topic1, _, _, _, _ = mod.parse_meta(
            "/base/fao_crops/fao_crops_1961_39_40_upland_rice/footers_1.xlsx",
            "/base",
        )
        self.assertEqual(topic1, "crops")

        # "land_uses" must not be shadowed by "land_use"
        _, _, topic2, _, _, _, _ = mod.parse_meta(
            "/base/fao_land_uses_1955/leaf/footers_1.xlsx",
            "/base",
        )
        self.assertEqual(topic2, "land_uses")

        # Exact "land_use" still matches "land_use"
        _, _, topic3, _, _, _, _ = mod.parse_meta(
            "/base/fao_land_use_1955/leaf/footers_1.xlsx",
            "/base",
        )
        self.assertEqual(topic3, "land_use")

        # Uppercase FAO + country substring "finland" must resolve source="fao", topic="trade"
        src4, _, topic4, _, _, _, _ = mod.parse_meta(
            "/base/FAO_TRADE_1955/finland/footers_1.xlsx",
            "/base",
        )
        self.assertEqual(src4, "fao")
        self.assertEqual(topic4, "trade")

    def test_sheet_rows_closes_workbook_on_full_and_early_exit(self):
        mod = _load_module(CONSOLIDATE_SCRIPT, "consolidate_footnotes_test3")
        with tempfile.TemporaryDirectory() as td:
            xlsx = Path(td) / "footers.xlsx"
            _write_footer_xlsx(xlsx, [(1, 1, "Note A"), (2, 1, "Note B")])

            closed = []
            real_load = mod.openpyxl.load_workbook

            def tracking_load(*args, **kwargs):
                wb = real_load(*args, **kwargs)
                orig_close = wb.close

                def wrapped_close():
                    closed.append(True)
                    return orig_close()

                wb.close = wrapped_close
                return wb

            with mock.patch.object(mod.openpyxl, "load_workbook", side_effect=tracking_load):
                rows = list(mod._sheet_rows(str(xlsx)))
                self.assertEqual(len(rows), 2)
                self.assertEqual(len(closed), 1)

                gen = mod._sheet_rows(str(xlsx))
                first = next(gen)
                self.assertEqual(first[2], "Note A")
                gen.close()
                self.assertEqual(len(closed), 2)

    def test_mitchell_skips_corrupt_xlsx_and_ignores_excel_lock_files(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            in_dir = root / "in"
            mitchell_dir = root / "mitchell"
            out_dir = root / "out"

            _write_footer_xlsx(
                in_dir / "fao_crops" / "fao_crops_1955_10_11_wheat" / "footers_1.xlsx",
                [(10, 1, "Prewar boundaries.")],
            )
            # Excel temporary lock file in FAO tree must be ignored cleanly
            lock_file = in_dir / "fao_crops" / "fao_crops_1955_10_11_wheat" / "~$footers_1.xlsx"
            lock_file.write_bytes(b"not-a-zip-lockfile")

            # Valid + corrupt Mitchell files
            _write_footer_xlsx(
                mitchell_dir / "page51-100" / "footers_page51-100.xlsx",
                [(52, 1, "See p. 99 for footnotes."), (53, 2, "Java and Madura only.")],
            )
            corrupt = mitchell_dir / "page101-150" / "footers_page101-150.xlsx"
            corrupt.parent.mkdir(parents=True, exist_ok=True)
            corrupt.write_bytes(b"corrupt-xlsx-bytes")

            p = subprocess.run(
                [sys.executable, str(CONSOLIDATE_SCRIPT), str(in_dir), str(out_dir), str(mitchell_dir)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p.returncode, 0, msg=p.stderr)
            self.assertIn("WARN:", p.stderr)
            self.assertNotIn("~$footers_1.xlsx", p.stderr)

            with open(out_dir / "footnotes_consolidated.csv", encoding="utf-8", newline="") as fh:
                rows = list(csv.DictReader(fh))
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]["source"], "fao")
            self.assertEqual(rows[0]["page_range"], "10-11")
            self.assertEqual(rows[0]["commodity"], "wheat")
            self.assertEqual(rows[1]["source"], "mitchell")
            self.assertEqual(rows[1]["footer_text"], "Java and Madura only.")

    def test_missing_input_dir_exits_nonzero_without_clobbering_output(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            out_dir = root / "out"
            out_dir.mkdir()
            existing = out_dir / "footnotes_consolidated.csv"
            existing.write_text("SENTINEL-KEEP-ME\n", encoding="utf-8")

            p = subprocess.run(
                [sys.executable, str(CONSOLIDATE_SCRIPT), str(root / "does_not_exist"), str(out_dir), "-"],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(p.returncode, 0)
            self.assertEqual(existing.read_text(encoding="utf-8"), "SENTINEL-KEEP-ME\n")

    def test_utf8_output_under_ascii_locale_and_no_tmp_left(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            in_dir = root / "in"
            out_dir = root / "out"
            _write_footer_xlsx(
                in_dir / "fao_crops" / "fao_crops_1950_1_2_rye" / "footers.xlsx",
                [(1, 1, "Apr\u00e8s-guerre: \u00c9tablissements fran\u00e7ais \u2014 excl. Sarre.")],
            )
            p = subprocess.run(
                [sys.executable, str(CONSOLIDATE_SCRIPT), str(in_dir), str(out_dir), "-"],
                capture_output=True,
                text=True,
                env=_ascii_locale_env(),
            )
            self.assertEqual(p.returncode, 0, msg=p.stderr)
            with open(out_dir / "footnotes_consolidated.csv", encoding="utf-8", newline="") as fh:
                rows = list(csv.DictReader(fh))
            self.assertEqual(len(rows), 1)
            self.assertIn("\u00c9tablissements fran\u00e7ais", rows[0]["footer_text"])
            self.assertEqual([x.name for x in out_dir.glob("*.tmp")], [])


class TestPrepareBatches(unittest.TestCase):
    def test_zero_negative_and_non_integer_batch_size_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src = root / "in.csv"
            _write_csv(
                src,
                ["source", "year", "topic", "commodity", "footer_text"],
                [{"source": "fao", "year": "1950", "topic": "crops", "commodity": "rye", "footer_text": "Note"}],
            )
            for bad_bs in ("0", "-5", "abc"):
                out_dir = root / f"out_{bad_bs}"
                p = subprocess.run(
                    [sys.executable, str(BATCHES_SCRIPT), str(src), str(out_dir), bad_bs],
                    capture_output=True,
                    text=True,
                )
                self.assertNotEqual(p.returncode, 0, msg=f"batch_size={bad_bs} should fail")
                self.assertFalse(out_dir.exists(), msg=f"out_dir should not be created for batch_size={bad_bs}")
                self.assertNotIn("Traceback", p.stderr)

    def test_stale_batch_files_removed_when_batch_count_shrinks(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src = root / "in.csv"
            out_dir = root / "batches"
            rows = [
                {"source": "fao", "year": "1950", "topic": "crops", "commodity": f"c{i}", "footer_text": f"Note {i}"}
                for i in range(5)
            ]
            _write_csv(src, ["source", "year", "topic", "commodity", "footer_text"], rows)

            p1 = subprocess.run(
                [sys.executable, str(BATCHES_SCRIPT), str(src), str(out_dir), "1"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p1.returncode, 0, msg=p1.stderr)
            self.assertEqual(len(list(out_dir.glob("batch_*.json"))), 5)

            p2 = subprocess.run(
                [sys.executable, str(BATCHES_SCRIPT), str(src), str(out_dir), "5"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p2.returncode, 0, msg=p2.stderr)
            self.assertEqual([x.name for x in sorted(out_dir.glob("batch_*.json"))], ["batch_000.json"])

    def test_missing_input_csv_exits_nonzero_without_creating_out_dir(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            out_dir = root / "new_out"
            p = subprocess.run(
                [sys.executable, str(BATCHES_SCRIPT), str(root / "missing.csv"), str(out_dir), "10"],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(p.returncode, 0)
            self.assertFalse(out_dir.exists())
            self.assertNotIn("Traceback", p.stderr)

    def test_missing_required_columns_exits_nonzero_cleanly(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src = root / "bad.csv"
            out_dir = root / "batches"
            _write_csv(src, ["source", "year", "topic", "commodity"], [{"source": "fao", "year": "1950", "topic": "crops", "commodity": "rye"}])
            p = subprocess.run(
                [sys.executable, str(BATCHES_SCRIPT), str(src), str(out_dir), "10"],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(p.returncode, 0)
            self.assertIn("footer_text", p.stderr)
            self.assertNotIn("Traceback", p.stderr)

    def test_utf8_under_ascii_locale_and_short_row_null_coercion(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src = root / "in.csv"
            out_dir = root / "batches"
            src.write_text(
                "source,year,topic,commodity,footer_text\n"
                "fao,1950,crops,rye,\u00c9tablissements fran\u00e7ais\n"
                "fao,1951,crops,wheat\n",
                encoding="utf-8",
            )
            p = subprocess.run(
                [sys.executable, str(BATCHES_SCRIPT), str(src), str(out_dir), "10"],
                capture_output=True,
                text=True,
                env=_ascii_locale_env(),
            )
            self.assertEqual(p.returncode, 0, msg=p.stderr)
            data = json.loads((out_dir / "batch_000.json").read_text(encoding="utf-8"))
            self.assertEqual(len(data), 2)
            self.assertEqual(data[0]["text"], "\u00c9tablissements fran\u00e7ais")
            self.assertEqual(data[1]["text"], "")
            self.assertEqual(list(out_dir.glob("*.tmp")), [])


class TestValidateProposals(unittest.TestCase):
    PROP_COLS = [
        "host_country",
        "territory",
        "host_polity_code",
        "territory_polity_code",
        "year",
        "action",
        "relation",
        "confidence",
        "text_en",
    ]
    TB_COLS = [
        "polity_code",
        "start_year",
        "end_year",
        "territory_basis",
        "priority_review",
    ]

    def test_active_end_year_is_exclusive_and_safe_on_edge_values(self):
        mod = _load_module(VALIDATE_SCRIPT, "validate_proposals_test1")
        ref = {"DEU-1945-1949": {"start_year": "1945", "end_year": "1949"}}
        self.assertTrue(mod._active(ref, "DEU-1945-1949", "1945"))
        self.assertTrue(mod._active(ref, "DEU-1945-1949", "1948"))
        self.assertTrue(mod._active(ref, "DEU-1945-1949", "1948.0"))
        # end_year=1949 is EXCLUSIVE: 1949 is NOT covered by [1945, 1949)
        self.assertFalse(mod._active(ref, "DEU-1945-1949", "1949"))
        self.assertIsNone(mod._active(ref, "DEU-1945-1949", None))
        self.assertIsNone(mod._active(ref, "DEU-1945-1949", "1948.5"))
        self.assertIsNone(mod._active(ref, "DEU-1945-1949", "inf"))

    def test_empty_kept_writes_headers_and_clears_stale_crosscheck(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            script, _ = _stage_validate_tree(root)
            props = root / "props.csv"
            tb = root / "tb.csv"
            out_dir = root / "out"
            out_dir.mkdir()
            stale_cc = out_dir / "footnote_territory_basis_crosscheck.csv"
            stale_cc.write_text("host_polity_code,year\nOLD-1900-1950,1920\n", encoding="utf-8")

            _write_csv(
                props,
                self.PROP_COLS,
                [{
                    "host_country": "Germany",
                    "territory": "Saar",
                    "host_polity_code": "DEU-1945-1949",
                    "territory_polity_code": "SAR-1947-1957",
                    "year": "1948",
                    "action": "separate_entity",
                    "relation": "exclusion",
                    "confidence": "0.50",
                    "text_en": "Low confidence note.",
                }],
            )
            _write_csv(
                tb,
                self.TB_COLS,
                [{
                    "polity_code": "DEU-1945-1949",
                    "start_year": "1945",
                    "end_year": "1949",
                    "territory_basis": "assumed_constant",
                    "priority_review": "True",
                }],
            )
            p = subprocess.run(
                [sys.executable, str(script), str(props), str(tb), str(out_dir)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p.returncode, 0, msg=p.stderr)
            with open(out_dir / "footnote_proposals_validated.csv", encoding="utf-8", newline="") as fh:
                r = csv.DictReader(fh)
                self.assertIn("host_active_in_year", r.fieldnames or [])
                self.assertEqual(list(r), [])
            with open(stale_cc, encoding="utf-8", newline="") as fh:
                r = csv.DictReader(fh)
                self.assertIn("classifier_basis", r.fieldnames or [])
                self.assertEqual(list(r), [])

    def test_blank_host_and_territory_not_false_self_referential(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            script, _ = _stage_validate_tree(root)
            props = root / "props.csv"
            tb = root / "tb.csv"
            out_dir = root / "out"

            _write_csv(
                props,
                self.PROP_COLS,
                [
                    {
                        "host_country": "",
                        "territory": "",
                        "host_polity_code": "DEU-1945-1949",
                        "territory_polity_code": "",
                        "year": "1948",
                        "action": "territory_basis",
                        "relation": "boundary",
                        "confidence": "0.95",
                        "text_en": "Bizone only.",
                    },
                    {
                        "host_country": "France",
                        "territory": "france",
                        "host_polity_code": "FRA-1919-2025",
                        "territory_polity_code": "",
                        "year": "1950",
                        "action": "separate_entity",
                        "relation": "exclusion",
                        "confidence": "0.95",
                        "text_en": "Self-ref by name.",
                    },
                    {
                        "host_country": "A",
                        "territory": "B",
                        "host_polity_code": " FRA-1919-2025 ",
                        "territory_polity_code": "FRA-1919-2025",
                        "year": "1950",
                        "action": "separate_entity",
                        "relation": "exclusion",
                        "confidence": "0.95",
                        "text_en": "Self-ref by code with whitespace.",
                    },
                ],
            )
            _write_csv(
                tb,
                self.TB_COLS,
                [
                    {"polity_code": "DEU-1945-1949", "start_year": "1945", "end_year": "1949", "territory_basis": "assumed_constant", "priority_review": "False"},
                    {"polity_code": "FRA-1919-2025", "start_year": "1919", "end_year": "2025", "territory_basis": "measured", "priority_review": "False"},
                ],
            )
            p = subprocess.run(
                [sys.executable, str(script), str(props), str(tb), str(out_dir)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p.returncode, 0, msg=p.stderr)
            with open(out_dir / "footnote_proposals_validated.csv", encoding="utf-8", newline="") as fh:
                kept = list(csv.DictReader(fh))
            self.assertEqual(len(kept), 1)
            self.assertEqual(kept[0]["host_polity_code"], "DEU-1945-1949")
            self.assertEqual(kept[0]["self_referential"], "False")

    def test_dead_status_rows_excluded_from_ref_and_flags(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            script, flags_dst = _stage_validate_tree(root)
            props = root / "props.csv"
            tb = root / "tb.csv"
            out_dir = root / "out"

            _write_csv(
                props,
                self.PROP_COLS,
                [
                    {
                        "host_country": "Canada",
                        "territory": "Newfoundland",
                        "host_polity_code": "CAN-1948-2025",
                        "territory_polity_code": "NFL-1855-1949",
                        "year": "1949",
                        "action": "composed_union",
                        "relation": "inclusion",
                        "confidence": "0.95",
                        "text_en": "Dead host polity.",
                    },
                    {
                        "host_country": "Canada",
                        "territory": "Newfoundland",
                        "host_polity_code": "CAN-1949-2025",
                        "territory_polity_code": "NFL-1855-1949",
                        "year": "1950",
                        "action": "composed_union",
                        "relation": "inclusion",
                        "confidence": "0.95",
                        "text_en": "Live host polity.",
                    },
                ],
            )
            _write_csv(
                tb,
                self.TB_COLS + ["wiki_status"],
                [
                    {"polity_code": "CAN-1948-2025", "start_year": "1948", "end_year": "2025", "territory_basis": "assumed_constant", "priority_review": "False", "wiki_status": "superseded"},
                    {"polity_code": "CAN-1949-2025", "start_year": "1949", "end_year": "2025", "territory_basis": "assumed_constant", "priority_review": "False", "wiki_status": "draft"},
                    {"polity_code": "NFL-1855-1949", "start_year": "1855", "end_year": "1949", "territory_basis": "measured", "priority_review": "False", "wiki_status": "retired"},
                ],
            )
            p = subprocess.run(
                [sys.executable, str(script), str(props), str(tb), str(out_dir)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p.returncode, 0, msg=p.stderr)
            with open(out_dir / "footnote_proposals_validated.csv", encoding="utf-8", newline="") as fh:
                by_host = {r["host_polity_code"]: r for r in csv.DictReader(fh)}
            self.assertEqual(by_host["CAN-1948-2025"]["host_valid"], "False")
            self.assertEqual(by_host["CAN-1949-2025"]["host_valid"], "True")
            self.assertEqual(by_host["CAN-1949-2025"]["territory_in_db"], "False")

            with open(flags_dst, encoding="utf-8", newline="") as fh:
                flag_codes = [r["polity_code"] for r in csv.DictReader(fh)]
            self.assertEqual(flag_codes, ["CAN-1949-2025"])

    def test_flags_output_override_does_not_clobber_default_state(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            script, default_flags = _stage_validate_tree(root, "KEEP-DEFAULT-FLAGS\n")
            props = root / "props.csv"
            tb = root / "tb.csv"
            out_dir = root / "out"
            custom_flags = root / "custom_flags.csv"

            _write_csv(
                props,
                self.PROP_COLS,
                [{
                    "host_country": "Germany",
                    "territory": "Saar",
                    "host_polity_code": "DEU-1945-1949",
                    "territory_polity_code": "NOT_IN_DB",
                    "year": "1948",
                    "action": "separate_entity",
                    "relation": "exclusion",
                    "confidence": "0.95",
                    "text_en": "Excludes Saar.",
                }],
            )
            _write_csv(
                tb,
                self.TB_COLS,
                [{"polity_code": "DEU-1945-1949", "start_year": "1945", "end_year": "1949", "territory_basis": "assumed_constant", "priority_review": "False"}],
            )
            p = subprocess.run(
                [sys.executable, str(script), str(props), str(tb), str(out_dir), str(custom_flags)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p.returncode, 0, msg=p.stderr)
            self.assertEqual(default_flags.read_text(encoding="utf-8"), "KEEP-DEFAULT-FLAGS\n")
            with open(custom_flags, encoding="utf-8", newline="") as fh:
                flag_rows = list(csv.DictReader(fh))
            self.assertEqual([r["polity_code"] for r in flag_rows], ["DEU-1945-1949"])

            # Passing "-" skips writing flags altogether
            p2 = subprocess.run(
                [sys.executable, str(script), str(props), str(tb), str(out_dir), "-"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p2.returncode, 0, msg=p2.stderr)
            self.assertEqual(default_flags.read_text(encoding="utf-8"), "KEEP-DEFAULT-FLAGS\n")

    def test_deterministic_tie_ordering_across_input_permutations(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            script, _ = _stage_validate_tree(root)
            tb = root / "tb.csv"
            _write_csv(
                tb,
                self.TB_COLS,
                [{"polity_code": "IND-1949-2025", "start_year": "1949", "end_year": "2025", "territory_basis": "assumed_constant", "priority_review": "False"}],
            )
            row_a = {
                "host_country": "India",
                "territory": "Burma",
                "host_polity_code": "IND-1949-2025",
                "territory_polity_code": "NOT_IN_DB",
                "year": "1950",
                "action": "composed_union",
                "relation": "inclusion",
                "confidence": "0.95",
                "text_en": "Alpha note including Burma.",
            }
            row_b = {
                "host_country": "India",
                "territory": "Kashmir",
                "host_polity_code": "IND-1949-2025",
                "territory_polity_code": "NOT_IN_DB",
                "year": "1950",
                "action": "composed_union",
                "relation": "inclusion",
                "confidence": "0.95",
                "text_en": "Zeta note including Kashmir.",
            }

            outputs = []
            for label, pair in (("fwd", [row_a, row_b]), ("rev", [row_b, row_a])):
                props = root / f"props_{label}.csv"
                out_dir = root / f"out_{label}"
                flags = root / f"flags_{label}.csv"
                _write_csv(props, self.PROP_COLS, pair)
                p = subprocess.run(
                    [sys.executable, str(script), str(props), str(tb), str(out_dir), str(flags)],
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(p.returncode, 0, msg=p.stderr)
                outputs.append((
                    (out_dir / "footnote_proposals_validated.csv").read_text(encoding="utf-8"),
                    flags.read_text(encoding="utf-8"),
                ))
            self.assertEqual(outputs[0], outputs[1])

    def test_none_and_inf_confidence_and_missing_optional_tb_cols_no_crash(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            script, _ = _stage_validate_tree(root)
            props = root / "props.csv"
            tb = root / "tb.csv"
            out_dir = root / "out"
            flags = root / "flags.csv"

            # Short row produces None for confidence/text_en; inf row must be dropped
            props.write_text(
                ",".join(self.PROP_COLS) + "\n"
                "Germany,Saar,DEU-1945-1949\n"
                "Germany,Saar,DEU-1945-1949,NOT_IN_DB,1948,separate_entity,exclusion,inf,Infinite conf\n"
                "Germany,Saar,DEU-1945-1949,NOT_IN_DB,1948,territory_basis,boundary,0.95,\u00c9tats-Unis\n",
                encoding="utf-8",
            )
            # tb omits priority_review
            _write_csv(
                tb,
                ["polity_code", "start_year", "end_year", "territory_basis"],
                [{"polity_code": "DEU-1945-1949", "start_year": "1945", "end_year": "1949", "territory_basis": "assumed_constant"}],
            )
            p = subprocess.run(
                [sys.executable, str(script), str(props), str(tb), str(out_dir), str(flags)],
                capture_output=True,
                text=True,
                env=_ascii_locale_env(),
            )
            self.assertEqual(p.returncode, 0, msg=p.stderr)
            with open(out_dir / "footnote_proposals_validated.csv", encoding="utf-8", newline="") as fh:
                kept = list(csv.DictReader(fh))
            self.assertEqual(len(kept), 1)
            self.assertEqual(kept[0]["text_en"], "\u00c9tats-Unis")

    def test_missing_input_file_exits_nonzero_cleanly(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            script, default_flags = _stage_validate_tree(root, "KEEP-FLAGS\n")
            p = subprocess.run(
                [sys.executable, str(script), str(root / "no_props.csv"), str(root / "no_tb.csv"), str(root / "out")],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(p.returncode, 0)
            self.assertNotIn("Traceback", p.stderr)
            self.assertEqual(default_flags.read_text(encoding="utf-8"), "KEEP-FLAGS\n")


class TestSubnationalGeneratePages(unittest.TestCase):
    def test_residual_filter_preserves_presidente_and_rother_while_skipping_residuals(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            db_rows = [
                {"polity_code": "JPN-1800-1895", "polity_type": "national", "start_year": "1800", "end_year": "1895", "wiki_status": "draft"},
                {"polity_code": "JPN-1895-2025", "polity_type": "national", "start_year": "1895", "end_year": "2025", "wiki_status": "draft"},
            ]
            gadm = gpd.GeoDataFrame(
                [
                    {"GID_0": "JPN", "GID_1": "JPN.1_1", "NAME_1": "Aichi", "ISO_1": "JP-23", "geometry": _box(137.0, 35.0, 0.5)},
                    {"GID_0": "JPN", "GID_1": "JPN.2_1", "NAME_1": "Hy\u014dgo", "ISO_1": None, "geometry": _box(135.0, 35.0, 0.5)},
                ],
                crs="EPSG:4326",
            )
            panel = pd.DataFrame([
                {"country_clean": "Japan", "admin_unit_id": "JPN-PRESIDENCY", "admin_name_clean": "Aichi", "admin_level": 1, "year": 1900, "indicator": "rice"},
                {"country_clean": "Japan", "admin_unit_id": "JPN-ROTHER", "admin_name_clean": "Hyogo", "admin_level": 1, "year": 1900, "indicator": "rice"},
                {"country_clean": "Japan", "admin_unit_id": "JPN-RESID", "admin_name_clean": "Aichi", "admin_level": 1, "year": 1900, "indicator": "rice"},
                {"country_clean": "Japan", "admin_unit_id": "JPN-OTHER_PREFS", "admin_name_clean": "Aichi", "admin_level": 1, "year": 1900, "indicator": "rice"},
                {"country_clean": "Japan", "admin_unit_id": "JPN-NATIONAL", "admin_name_clean": "Aichi", "admin_level": 1, "year": 1900, "indicator": "rice"},
            ])
            script, panel_path, wiki_dir = _stage_subnat_tree(root, db_rows, gadm, panel)
            env = os.environ.copy()
            env["WHEP_SUBNATIONAL"] = str(panel_path)
            p = subprocess.run(
                [sys.executable, str(script), "--country", "Japan"],
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(p.returncode, 0, msg=p.stdout + p.stderr)
            written = sorted(x.name for x in wiki_dir.glob("*.md"))
            self.assertEqual(written, ["jpn-23-1871-2025.md", "jpn-28-1871-2025.md"])

    def test_container_eras_excludes_dead_handles_float_years_and_sorts_deterministically(self):
        mod = _load_module(SUBNAT_SCRIPT, "subnat_test_eras")
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "polities_database.csv"
            _write_csv(
                db,
                ["polity_code", "polity_type", "start_year", "end_year", "wiki_status"],
                [
                    {"polity_code": "JPN-1800-1895", "polity_type": "national", "start_year": "1800.0", "end_year": "1895.0", "wiki_status": "draft"},
                    {"polity_code": "JPN-1895-1945", "polity_type": "national", "start_year": "1895", "end_year": "1945", "wiki_status": " Retired "},
                    {"polity_code": "JPN-1895-1945B", "polity_type": "national", "start_year": "1895", "end_year": "1945", "wiki_status": "superseded"},
                    {"polity_code": "JPN-BAD-0000-0000", "polity_type": "national", "start_year": "", "end_year": "", "wiki_status": "draft"},
                    {"polity_code": "JPN-1945-2025", "polity_type": "national", "start_year": "1945", "end_year": "2025", "wiki_status": "reviewed"},
                ],
            )
            orig_db = mod.DB
            try:
                mod.DB = db
                eras = mod.container_eras("JPN", 1871, 2025)
            finally:
                mod.DB = orig_db
            self.assertEqual(eras, [("JPN-1800-1895", 1871, 1895), ("JPN-1945-2025", 1945, 2025)])

    def test_norm_none_and_nan_return_empty(self):
        mod = _load_module(SUBNAT_SCRIPT, "subnat_test_norm")
        self.assertEqual(mod.norm(None), "")
        self.assertEqual(mod.norm(float("nan")), "")
        self.assertEqual(mod.norm("Hy\u014dgo"), "hyogo")

    def test_duplicate_output_code_aborts_instead_of_clobbering(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            db_rows = [
                {"polity_code": "JPN-1800-2025", "polity_type": "national", "start_year": "1800", "end_year": "2025", "wiki_status": "draft"},
            ]
            gadm = gpd.GeoDataFrame(
                [{"GID_0": "JPN", "GID_1": "JPN.1_1", "NAME_1": "Aichi", "ISO_1": "JP-23", "geometry": _box(137.0, 35.0, 0.5)}],
                crs="EPSG:4326",
            )
            panel = pd.DataFrame([
                {"country_clean": "Japan", "admin_unit_id": "JPN-AICHI_OLD", "admin_name_clean": "Aichi", "admin_level": 1, "year": 1890, "indicator": "rice"},
                {"country_clean": "Japan", "admin_unit_id": "JPN-AICHI_NEW", "admin_name_clean": "Aichi", "admin_level": 1, "year": 1910, "indicator": "wheat"},
            ])
            script, panel_path, wiki_dir = _stage_subnat_tree(root, db_rows, gadm, panel)
            env = os.environ.copy()
            env["WHEP_SUBNATIONAL"] = str(panel_path)
            p = subprocess.run(
                [sys.executable, str(script), "--country", "Japan"],
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertNotEqual(p.returncode, 0, msg="duplicate code must abort")
            self.assertEqual(list(wiki_dir.glob("*.md")), [])

    def test_nan_indicator_nan_year_and_empty_gadm_geometry_no_crash(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            db_rows = [
                {"polity_code": "JPN-1800-2025", "polity_type": "national", "start_year": "1800", "end_year": "2025", "wiki_status": "draft"},
            ]
            gadm = gpd.GeoDataFrame(
                [
                    {"GID_0": "JPN", "GID_1": "JPN.1_1", "NAME_1": "Aichi", "ISO_1": "JP-23", "geometry": _box(137.0, 35.0, 0.5)},
                    {"GID_0": "JPN", "GID_1": "JPN.2_1", "NAME_1": "EmptyPref", "ISO_1": "JP-99", "geometry": None},
                ],
                crs="EPSG:4326",
            )
            panel = pd.DataFrame([
                {"country_clean": "Japan", "admin_unit_id": "JPN-AICHI", "admin_name_clean": "Aichi", "admin_level": 1, "year": 1900.0, "indicator": "rice"},
                {"country_clean": "Japan", "admin_unit_id": "JPN-AICHI", "admin_name_clean": "Aichi", "admin_level": 1, "year": 1901.0, "indicator": None},
                {"country_clean": "Japan", "admin_unit_id": "JPN-NOYEAR", "admin_name_clean": "Aichi", "admin_level": 1, "year": float("nan"), "indicator": "rice"},
                {"country_clean": "Japan", "admin_unit_id": "JPN-EMPTYGEOM", "admin_name_clean": "EmptyPref", "admin_level": 1, "year": 1900.0, "indicator": "rice"},
            ])
            script, panel_path, wiki_dir = _stage_subnat_tree(root, db_rows, gadm, panel)
            env = os.environ.copy()
            env["WHEP_SUBNATIONAL"] = str(panel_path)
            p = subprocess.run(
                [sys.executable, str(script), "--country", "Japan"],
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(p.returncode, 0, msg=p.stdout + p.stderr)
            self.assertEqual([x.name for x in sorted(wiki_dir.glob("*.md"))], ["jpn-23-1871-2025.md"])

    def test_yaml_escaping_and_south_west_hemisphere_formatting(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            db_rows = [
                {"polity_code": "JPN-1800-2025", "polity_type": "national", "start_year": "1800", "end_year": "2025", "wiki_status": "draft"},
            ]
            # Feature placed in SW hemisphere with YAML-special characters in name
            gadm = gpd.GeoDataFrame(
                [
                    {"GID_0": "JPN", "GID_1": "JPN.13_1", "NAME_1": "Tokyo: Central #1", "ISO_1": "JP-13", "geometry": _box(-71.0, -34.0, 1.0)},
                    {"GID_0": "JPN", "GID_1": "JPN.12_1", "NAME_1": "Hokkaido", "ISO_1": "JP-01", "geometry": _box(141.0, 43.0, 1.0)},
                ],
                crs="EPSG:4326",
            )
            panel = pd.DataFrame([
                {"country_clean": "Japan", "admin_unit_id": "JPN-TOKYO", "admin_name_clean": "Tokyo: Central #1", "admin_level": 1, "year": 1900, "indicator": "rice"},
                {"country_clean": "Japan", "admin_unit_id": "JPN-HOKKAIDO", "admin_name_clean": "Hokkaido", "admin_level": 1, "year": 1900, "indicator": "rice"},
            ])
            script, panel_path, wiki_dir = _stage_subnat_tree(root, db_rows, gadm, panel)
            env = os.environ.copy()
            env["WHEP_SUBNATIONAL"] = str(panel_path)
            p = subprocess.run(
                [sys.executable, str(script), "--country", "Japan"],
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(p.returncode, 0, msg=p.stdout + p.stderr)

            tokyo_text = (wiki_dir / "jpn-13-1871-2025.md").read_text(encoding="utf-8")
            fm = yaml.safe_load(tokyo_text.split("---", 2)[1])
            self.assertEqual(fm["polity_name"], "Tokyo: Central #1 (prefecture of Japan)")
            self.assertIn("33.50\u00b0S 70.50\u00b0W", tokyo_text)
            self.assertNotIn("-33.50\u00b0N", tokyo_text)

            # Standard Hokkaido keeps bit-exact unquoted frontmatter and N/E hemispheres
            hok_text = (wiki_dir / "jpn-01-1871-2025.md").read_text(encoding="utf-8")
            self.assertIn("polity_name: Hokkaido (prefecture of Japan)\n", hok_text)
            self.assertIn("43.50\u00b0N 141.50\u00b0E", hok_text)

    def test_missing_gadm_exits_nonzero_cleanly(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            db_rows = [
                {"polity_code": "JPN-1800-2025", "polity_type": "national", "start_year": "1800", "end_year": "2025", "wiki_status": "draft"},
            ]
            gadm = gpd.GeoDataFrame(
                [{"GID_0": "JPN", "GID_1": "JPN.1_1", "NAME_1": "Aichi", "ISO_1": "JP-23", "geometry": _box(137.0, 35.0, 0.5)}],
                crs="EPSG:4326",
            )
            panel = pd.DataFrame([
                {"country_clean": "Japan", "admin_unit_id": "JPN-AICHI", "admin_name_clean": "Aichi", "admin_level": 1, "year": 1900, "indicator": "rice"},
            ])
            script, panel_path, _ = _stage_subnat_tree(root, db_rows, gadm, panel)
            (root / "data" / "geodata" / "gadm-4.1" / "gadm41_adm1.gpkg").unlink()
            env = os.environ.copy()
            env["WHEP_SUBNATIONAL"] = str(panel_path)
            p = subprocess.run(
                [sys.executable, str(script), "--country", "Japan"],
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertNotEqual(p.returncode, 0)
            self.assertNotIn("Traceback", p.stderr)


class TestAuditFamilyShadowing(unittest.TestCase):
    def test_import_has_no_side_effects(self):
        old_argv = sys.argv
        try:
            sys.argv = ["unittest", "--not-a-valid-audit-flag"]
            mod = _load_module(SHADOW_SCRIPT, "audit_family_shadowing_import_test")
            self.assertIsInstance(mod.BASELINE, dict)
            self.assertIsInstance(mod.PINNED_DISJOINT, dict)
        finally:
            sys.argv = old_argv

    def test_invalid_ratio_rejected_nonzero(self):
        for bad_ratio in ("0", "-2.5", "nan", "inf"):
            p = subprocess.run(
                [sys.executable, str(SHADOW_SCRIPT), "--ratio", bad_ratio],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(p.returncode, 0, msg=f"--ratio {bad_ratio} must fail")

    def test_case_whitespace_dead_row_excluded_and_split_iso_caught(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            rows = _pinned_disjoint_base_rows() + [
                {
                    "polity_code": "TST-1900-1950",
                    "polity_name": "Testland",
                    "iso3_code": "TST",
                    "polity_type": "national",
                    "start_year": 1900,
                    "end_year": 1950,
                    "wiki_status": "draft",
                    "geometry": _box(100.0, 10.0, 2.0),
                },
                {
                    "polity_code": "TST-DEAD-1900-1950",
                    "polity_name": "Testland Dead",
                    "iso3_code": "TST",
                    "polity_type": "national",
                    "start_year": 1900,
                    "end_year": 1950,
                    "wiki_status": " Retired ",
                    "geometry": _box(100.0, 10.0, 1.0),
                },
                {
                    "polity_code": "TST-TWIN-1910-1940",
                    "polity_name": "Testland Twin",
                    "iso3_code": " tst ",
                    "polity_type": "National",
                    "start_year": 1910,
                    "end_year": 1940,
                    "wiki_status": "draft",
                    "geometry": _box(103.0, 10.0, 1.0),
                },
            ]
            gdf = gpd.GeoDataFrame(rows, crs="EPSG:4326")
            script = _stage_shadow_tree(root, gdf)
            p = subprocess.run([sys.executable, str(script)], capture_output=True, text=True)
            self.assertNotEqual(p.returncode, 0)
            self.assertNotIn("TST-DEAD-1900-1950", p.stdout)
            self.assertIn("TST-TWIN-1910-1940", p.stdout)

    def test_zero_area_degenerate_geometry_not_silently_skipped(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            rows = _pinned_disjoint_base_rows() + [
                {
                    "polity_code": "AAA-1900-1950",
                    "polity_name": "Alpha",
                    "iso3_code": "AAA",
                    "polity_type": "national",
                    "start_year": 1900,
                    "end_year": 1950,
                    "wiki_status": "draft",
                    "geometry": _box(100.0, 10.0, 2.0),
                },
                {
                    "polity_code": "AAA-DEGEN-1910-1940",
                    "polity_name": "Alpha Point",
                    "iso3_code": "AAA",
                    "polity_type": "national",
                    "start_year": 1910,
                    "end_year": 1940,
                    "wiki_status": "draft",
                    "geometry": Point(101.0, 11.0),
                },
            ]
            gdf = gpd.GeoDataFrame(rows, crs="EPSG:4326")
            script = _stage_shadow_tree(root, gdf)
            p = subprocess.run([sys.executable, str(script)], capture_output=True, text=True)
            self.assertNotEqual(p.returncode, 0)
            self.assertIn("AAA-DEGEN-1910-1940", p.stdout)

    def test_equal_ratio_and_equal_area_deterministic_order(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            pair_rows = [
                {
                    "polity_code": "BBB-B-1900-1950",
                    "polity_name": "Beta B",
                    "iso3_code": "BBB",
                    "polity_type": "national",
                    "start_year": 1900,
                    "end_year": 1950,
                    "wiki_status": "draft",
                    "geometry": _box(10.0, 10.0, 1.0),
                },
                {
                    "polity_code": "BBB-A-1900-1950",
                    "polity_name": "Beta A",
                    "iso3_code": "BBB",
                    "polity_type": "national",
                    "start_year": 1900,
                    "end_year": 1950,
                    "wiki_status": "draft",
                    "geometry": _box(12.0, 10.0, 1.0),
                },
                {
                    "polity_code": "AAA-B-1900-1950",
                    "polity_name": "Alpha B",
                    "iso3_code": "AAA",
                    "polity_type": "national",
                    "start_year": 1900,
                    "end_year": 1950,
                    "wiki_status": "draft",
                    "geometry": _box(20.0, 10.0, 1.0),
                },
                {
                    "polity_code": "AAA-A-1900-1950",
                    "polity_name": "Alpha A",
                    "iso3_code": "AAA",
                    "polity_type": "national",
                    "start_year": 1900,
                    "end_year": 1950,
                    "wiki_status": "draft",
                    "geometry": _box(22.0, 10.0, 1.0),
                },
            ]
            base = _pinned_disjoint_base_rows()
            out_fwd = subprocess.run(
                [sys.executable, str(_stage_shadow_tree(root / "fwd", gpd.GeoDataFrame(base + pair_rows, crs="EPSG:4326")))],
                capture_output=True,
                text=True,
            )
            out_rev = subprocess.run(
                [sys.executable, str(_stage_shadow_tree(root / "rev", gpd.GeoDataFrame(base + list(reversed(pair_rows)), crs="EPSG:4326")))],
                capture_output=True,
                text=True,
            )
            self.assertEqual(out_fwd.stdout, out_rev.stdout)

    def test_invalid_self_intersecting_geometry_in_pinned_disjoint_no_crash(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            rows = _pinned_disjoint_base_rows()
            bowtie = Polygon([(0.0, 0.0), (2.0, 2.0), (2.0, 0.0), (0.0, 2.0), (0.0, 0.0)])
            overlap_box = Polygon([(0.5, 0.0), (1.5, 0.0), (1.5, 1.0), (0.5, 1.0), (0.5, 0.0)])
            for r in rows:
                if r["polity_code"] == "FRIN-1816-1954":
                    r["geometry"] = bowtie
                elif r["polity_code"] == "HYD-1724-1948":
                    r["geometry"] = overlap_box
            script = _stage_shadow_tree(root, gpd.GeoDataFrame(rows, crs="EPSG:4326"))
            p = subprocess.run([sys.executable, str(script)], capture_output=True, text=True)
            self.assertNotEqual(p.returncode, 0)
            self.assertNotIn("Traceback", p.stderr)
            self.assertIn("FAIL  FRIN-1816-1954 / HYD-1724-1948: intersect", p.stdout)

    def test_duplicate_live_polity_code_detected_not_silently_overwritten(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            rows = _pinned_disjoint_base_rows()
            # First copy of IDN-OTH overlaps NNG; second copy is disjoint and overwrites by_code
            nng_geom = next(r["geometry"] for r in rows if r["polity_code"] == "NNG-1949-1963")
            for r in rows:
                if r["polity_code"] == "IDN-OTH-1949-1951":
                    r["geometry"] = nng_geom
            rows.append({
                "polity_code": "IDN-OTH-1949-1951",
                "polity_name": "Duplicate clean",
                "iso3_code": "NA",
                "polity_type": "territory",
                "start_year": 1949,
                "end_year": 1951,
                "wiki_status": "draft",
                "geometry": _box(120.0, 0.0, 1.0),
            })
            script = _stage_shadow_tree(root, gpd.GeoDataFrame(rows, crs="EPSG:4326"))
            p = subprocess.run([sys.executable, str(script)], capture_output=True, text=True)
            self.assertNotEqual(p.returncode, 0)
            self.assertIn("duplicate", p.stdout.lower())

    def test_stale_baseline_count_not_conflated_with_unbaselined(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            script = _stage_shadow_tree(root, gpd.GeoDataFrame(_pinned_disjoint_base_rows(), crs="EPSG:4326"))
            p = subprocess.run([sys.executable, str(script)], capture_output=True, text=True)
            self.assertNotEqual(p.returncode, 0)
            # Zero live pairs exist, so 0 pairs are outside the baseline (stale entries are distinct)
            self.assertIn("0 outside the baseline", p.stdout)
            self.assertIn("stale", p.stdout.lower())

    def test_exclusive_adjacent_transition_not_flagged_and_1y_overlap_flagged(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            rows = _pinned_disjoint_base_rows() + [
                # Adjacent [1900, 1950) and [1950, 2000): NO overlap
                {"polity_code": "ZZZ-1900-1950", "polity_name": "Z1", "iso3_code": "ZZZ", "polity_type": "national", "start_year": 1900, "end_year": 1950, "wiki_status": "draft", "geometry": _box(90.0, 10.0, 1.0)},
                {"polity_code": "ZZZ-1950-2000", "polity_name": "Z2", "iso3_code": "ZZZ", "polity_type": "national", "start_year": 1950, "end_year": 2000, "wiki_status": "draft", "geometry": _box(92.0, 10.0, 1.0)},
                # 1-year overlap [1900, 1951) and [1950, 2000) covering 1950: FLAGGED
                {"polity_code": "YYY-1900-1951", "polity_name": "Y1", "iso3_code": "YYY", "polity_type": "national", "start_year": 1900, "end_year": 1951, "wiki_status": "draft", "geometry": _box(94.0, 10.0, 1.0)},
                {"polity_code": "YYY-1950-2000", "polity_name": "Y2", "iso3_code": "YYY", "polity_type": "national", "start_year": 1950, "end_year": 2000, "wiki_status": "draft", "geometry": _box(96.0, 10.0, 1.0)},
            ]
            script = _stage_shadow_tree(root, gpd.GeoDataFrame(rows, crs="EPSG:4326"))
            p = subprocess.run([sys.executable, str(script)], capture_output=True, text=True)
            self.assertNotEqual(p.returncode, 0)
            self.assertNotIn("ZZZ-1900-1950", p.stdout)
            self.assertIn("YYY-1900-1951", p.stdout)


if __name__ == "__main__":
    unittest.main()
