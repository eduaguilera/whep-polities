#!/usr/bin/env python3
"""Offline red-before-fix regression tests for polity-autoimprove stages 00-04.

Each test runs the actual stage script in a tiny isolated temporary repository
(synthetic polities CSV/GPKG, synthetic state tables, zero network, < 500 MB RAM).
"""
from __future__ import annotations

import csv
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

import geopandas as gpd
import pandas as pd
from shapely.geometry import box

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PIPE_SRC = os.path.join(REPO, "pipelines", "polity-autoimprove")

PIPELINE_FILES = (
    "00_intake.py",
    "01_match_and_findings.py",
    "02_territorial_evidence.py",
    "03_confidence.py",
    "04_territory_basis.py",
    "matchlib.py",
    "extdata.py",
    "atomic.py",
    "protocol.py",
    "verify_assertions.workflow.js",
)

POLITY_COLS = [
    "polity_code", "polity_name", "start_year", "end_year", "polity_type",
    "iso3_code", "cow_code", "continent", "wiki_status", "last_ingest",
    "polygon_source", "polygon_feature_id", "polygon_feature_year",
    "polygon_status", "polygon_area_km2", "predecessor", "successor",
    "polygon_feature_date", "polygon_area_source", "stated_area_km2",
]

ALIAS_COLS = [
    "source_label", "source", "year_start", "year_end", "polity_code",
    "disposition", "indicator", "basis",
]

OCR_COLS = ["source", "ocr_label", "correct_label", "issue", "evidence"]
LABEL_ITEM_COLS = [
    "source", "source_label", "item", "year_start", "year_end",
    "unit", "indicator", "correct_label", "polity_code",
    "observed_rows", "issue", "evidence",
]
VALUE_SCALE_COLS = [
    "source", "item", "unit", "year_start", "year_end", "divisor",
    "exempt_labels", "observed_rows", "issue", "evidence", "labels", "volume",
]
ITEM_WITHHOLD_COLS = ["source", "item", "unit", "observed_rows", "issue", "evidence"]
VALUE_NULL_COLS = [
    "source", "source_label", "item", "unit", "year", "printed_value",
    "evidence_rule", "printed_glyph", "evidence_ref", "observed_rows",
    "issue", "evidence",
]


def _write_csv(path: str, fieldnames: list[str], rows: list[dict]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fieldnames})


def _polity_row(
    code: str,
    name: str,
    start: int | str = 1800,
    end: int | str = 1950,
    ptype: str = "national",
    iso: str = "",
    wiki_status: str = "draft",
    polygon_source: str = "constructed",
    polygon_feature_year: int | str = "",
    polygon_status: str = "assigned",
    polygon_area_km2: float | str = 1000.0,
) -> dict:
    return {
        "polity_code": code,
        "polity_name": name,
        "start_year": start,
        "end_year": end,
        "polity_type": ptype,
        "iso3_code": iso,
        "cow_code": "",
        "continent": "Europe",
        "wiki_status": wiki_status,
        "last_ingest": "2026-01-01",
        "polygon_source": polygon_source,
        "polygon_feature_id": code,
        "polygon_feature_year": polygon_feature_year,
        "polygon_status": polygon_status,
        "polygon_area_km2": polygon_area_km2,
        "predecessor": "",
        "successor": "",
        "polygon_feature_date": "",
        "polygon_area_source": "geodesic_wgs84",
        "stated_area_km2": "",
    }


def _strict_json_loads(path: str):
    def _bad_const(val):
        raise ValueError(f"Non-standard JSON constant {val!r} in {path}")

    with open(path, encoding="utf-8") as fh:
        return json.loads(fh.read(), parse_constant=_bad_const)


class StageSandbox:
    """Isolated tiny whep-polities tree inside a TemporaryDirectory."""

    def __init__(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.root = self._td.name
        self.pipe = os.path.join(self.root, "pipelines", "polity-autoimprove")
        self.state = os.path.join(self.pipe, "state")
        self.final = os.path.join(self.root, "data", "final")
        self.wiki_pol = os.path.join(self.root, "wiki", "polities")
        self.fao_state = os.path.join(self.root, "pipelines", "faostat-era-matching", "state")
        for d in (self.pipe, self.state, self.final, self.wiki_pol, self.fao_state):
            os.makedirs(d, exist_ok=True)
        for name in PIPELINE_FILES:
            shutil.copy2(os.path.join(PIPE_SRC, name), os.path.join(self.pipe, name))
        # Empty tracked correction tables required by stage 01
        _write_csv(os.path.join(self.final, "source_label_ocr_corrections.csv"), OCR_COLS, [])
        _write_csv(os.path.join(self.final, "source_label_item_corrections.csv"), LABEL_ITEM_COLS, [])
        _write_csv(os.path.join(self.final, "source_value_scale_corrections.csv"), VALUE_SCALE_COLS, [])
        _write_csv(os.path.join(self.final, "source_item_withholds.csv"), ITEM_WITHHOLD_COLS, [])
        _write_csv(os.path.join(self.final, "source_value_null_corrections.csv"), VALUE_NULL_COLS, [])
        _write_csv(os.path.join(self.state, "applied_aliases.csv"), ALIAS_COLS, [])
        _write_csv(
            os.path.join(self.state, "source_value_precision.csv"),
            ["source", "unit", "era", "verdict"],
            [],
        )

    def cleanup(self) -> None:
        self._td.cleanup()

    def write_polities(self, rows: list[dict]) -> None:
        _write_csv(os.path.join(self.final, "polities_database.csv"), POLITY_COLS, rows)

    def write_gpkg(self, rows: list[dict], rel_path: str = "data/final/polities_database.gpkg") -> None:
        path = os.path.join(self.root, rel_path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if not rows:
            gdf = gpd.GeoDataFrame(
                {"polity_code": pd.Series(dtype=str), "polity_name": pd.Series(dtype=str)},
                geometry=gpd.GeoSeries([], crs="EPSG:4326"),
            )
        else:
            gdf = gpd.GeoDataFrame(rows, geometry="geometry", crs="EPSG:4326")
        gdf.to_file(path, layer="polities", driver="GPKG")

    def run_stage(
        self,
        script: str,
        args: list[str] | None = None,
        extra_env: dict[str, str] | None = None,
    ) -> subprocess.CompletedProcess:
        env = os.environ.copy()
        env.pop("WHEP_LEDGER_BACKFILL", None)
        env["WHEP_COMMON_NAMES"] = os.path.join(self.root, "nonexistent_common_names.csv")
        env.setdefault("OMP_NUM_THREADS", "1")
        env.setdefault("OPENBLAS_NUM_THREADS", "1")
        env.setdefault("MKL_NUM_THREADS", "1")
        env.setdefault("GDAL_NUM_THREADS", "1")
        env.setdefault("ARROW_NUM_THREADS", "1")
        env.setdefault("ARROW_IO_THREADS", "1")
        if extra_env:
            env.update(extra_env)
        cmd = [sys.executable, os.path.join(self.pipe, script)] + (args or [])
        return subprocess.run(cmd, cwd=self.root, env=env, capture_output=True, text=True, timeout=60)


class TestStage00Intake(unittest.TestCase):
    def setUp(self) -> None:
        self.sb = StageSandbox()
        self.sb.write_polities([
            _polity_row("ALP-1800-1850", "Alpina", 1800, 1850, "national", "XAA", polygon_feature_year=1830),
            _polity_row("ALP-1850-1900", "Alpina", 1850, 1900, "national", "XAA", polygon_feature_year=1870),
            _polity_row("BET-1800-1900", "Betaland", 1800, 1900, "national", "XBB", polygon_feature_year=1850,
                        polygon_area_km2=float("inf")),
        ])

    def tearDown(self) -> None:
        self.sb.cleanup()

    def test_00_aggregate_col_string_false_and_nullable_na(self) -> None:
        inp = os.path.join(self.sb.root, "input.csv")
        _write_csv(
            inp,
            ["country", "iso3", "year", "item", "value", "unit", "source", "is_aggregate"],
            [
                {"country": "Alpina", "iso3": "XAA", "year": 1820, "item": "wheat", "value": 100, "unit": "t", "source": "s1", "is_aggregate": "False"},
                {"country": "Alpina", "iso3": "XAA", "year": 1825, "item": "wheat", "value": 120, "unit": "t", "source": "s1", "is_aggregate": ""},
                {"country": "World", "iso3": "", "year": 1820, "item": "wheat", "value": 9999, "unit": "t", "source": "s1", "is_aggregate": "True"},
            ],
        )
        out = os.path.join(self.sb.state, "assertions.json")
        res = self.sb.run_stage(
            "00_intake.py",
            [
                "--input", inp, "--label-col", "country", "--year-col", "year",
                "--iso-col", "iso3", "--item-col", "item", "--value-col", "value",
                "--unit-col", "unit", "--source-col", "source",
                "--aggregate-col", "is_aggregate", "--out", out,
            ],
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        data = _strict_json_loads(out)
        self.assertEqual(data["summary"]["rows"], 2)
        self.assertEqual(data["summary"]["rows_routed"], 2)

    def test_00_empty_input_and_all_aggregate_no_crash_valid_json(self) -> None:
        inp = os.path.join(self.sb.root, "empty.csv")
        _write_csv(inp, ["country", "year", "source", "is_aggregate"], [])
        out = os.path.join(self.sb.state, "assertions_empty.json")
        res = self.sb.run_stage(
            "00_intake.py",
            [
                "--input", inp, "--label-col", "country", "--year-col", "year",
                "--source-col", "source", "--aggregate-col", "is_aggregate", "--out", out,
            ],
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        data = _strict_json_loads(out)
        self.assertEqual(data["summary"]["rows"], 0)
        self.assertEqual(data["summary"]["route_pct"], 0.0)
        self.assertEqual(data["assertions"], [])
        self.assertEqual(data["unresolved"], [])

    def test_00_period_average_uses_max_coverage_not_end_year(self) -> None:
        inp = os.path.join(self.sb.root, "period.csv")
        _write_csv(
            inp,
            ["country", "iso3", "year", "period", "source"],
            [
                {"country": "Alpina", "iso3": "XAA", "year": "", "period": "1846-1850", "source": "s1"},
            ],
        )
        out = os.path.join(self.sb.state, "assertions_period.json")
        res = self.sb.run_stage(
            "00_intake.py",
            [
                "--input", inp, "--label-col", "country", "--year-col", "year",
                "--iso-col", "iso3", "--period-col", "period", "--source-col", "source",
                "--out", out,
            ],
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        data = _strict_json_loads(out)
        self.assertEqual(len(data["assertions"]), 1)
        # 1846-1850 has 4 years in [1800, 1850) vs 1 year in [1850, 1900)
        self.assertEqual(data["assertions"][0]["candidate"], "ALP-1800-1850")

    def test_00_nan_label_and_nan_source_row_conservation(self) -> None:
        inp = os.path.join(self.sb.root, "nan_labels.csv")
        _write_csv(
            inp,
            ["country", "iso3", "year", "source"],
            [
                {"country": "", "iso3": "XAA", "year": 1820, "source": "s1"},
                {"country": "Alpina", "iso3": "XAA", "year": 1830, "source": ""},
                {"country": "", "iso3": "", "year": 1820, "source": "s1"},
            ],
        )
        out = os.path.join(self.sb.state, "assertions_nan.json")
        res = self.sb.run_stage(
            "00_intake.py",
            [
                "--input", inp, "--label-col", "country", "--year-col", "year",
                "--iso-col", "iso3", "--source-col", "source", "--out", out,
            ],
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        data = _strict_json_loads(out)
        routed_rows = sum(a["rows"] for a in data["assertions"])
        unresolved_rows = sum(u["rows"] for u in data["unresolved"])
        self.assertEqual(data["summary"]["rows"], 3)
        self.assertEqual(data["summary"]["rows_routed"], 2)
        self.assertEqual(routed_rows, 2)
        self.assertEqual(unresolved_rows, 1)
        self.assertEqual(routed_rows + unresolved_rows, data["summary"]["rows"])

    def test_00_disambiguated_collision_key_recognizes_banked_ledger_row(self) -> None:
        inp = os.path.join(self.sb.root, "collide.csv")
        _write_csv(
            inp,
            ["country", "year", "prior_code", "source"],
            [
                {"country": "Alpina", "year": "", "prior_code": "ALP-1800-1850", "source": "s1"},
                {"country": "Alpina", "year": "", "prior_code": "ALP-1850-1900", "source": "s1"},
            ],
        )
        out = os.path.join(self.sb.state, "assertions_collide.json")
        args = [
            "--input", inp, "--label-col", "country", "--year-col", "year",
            "--prior-code-col", "prior_code", "--source-col", "source", "--out", out,
        ]
        res1 = self.sb.run_stage("00_intake.py", args)
        self.assertEqual(res1.returncode, 0, res1.stdout + res1.stderr)
        d1 = _strict_json_loads(out)
        self.assertEqual(len(d1["assertions"]), 2)
        proto_v = d1["summary"]["protocol_version"]
        # Bank both emitted disambiguated keys into review_ledger.csv
        ledger_rows = [
            {
                "key": a["key"],
                "status": "correct",
                "evidence_hash": a["evidence_hash"],
                "protocol_version": str(proto_v),
                "last_run": "2026-12-25",
            }
            for a in d1["assertions"]
        ]
        _write_csv(
            os.path.join(self.sb.state, "review_ledger.csv"),
            ["key", "status", "evidence_hash", "protocol_version", "last_run"],
            ledger_rows,
        )
        res2 = self.sb.run_stage("00_intake.py", args)
        self.assertEqual(res2.returncode, 0, res2.stdout + res2.stderr)
        d2 = _strict_json_loads(out)
        statuses = {a["key"]: a["status"] for a in d2["assertions"]}
        self.assertEqual(set(statuses.values()), {"banked"}, f"got statuses: {statuses}")

    def test_00_inf_values_filtered_deterministic_and_nested_out_dir(self) -> None:
        inp1 = os.path.join(self.sb.root, "inf1.csv")
        inp2 = os.path.join(self.sb.root, "inf2.csv")
        rows = [
            {"country": "Betaland", "iso3": "XBB", "year": 1840, "item": "wheat", "value": "inf", "unit": "t", "source": "s1"},
            {"country": "Betaland", "iso3": "XBB", "year": 1841, "item": "wheat", "value": "100", "unit": "t", "source": "s1"},
            {"country": "Betaland", "iso3": "XBB", "year": 1842, "item": "wheat", "value": "200", "unit": "t", "source": "s1"},
            {"country": "Alpina", "iso3": "XAA", "year": 1820, "item": "wheat", "value": "50", "unit": "t", "source": "s1"},
            {"country": "Alpina", "iso3": "XAA", "year": 1860, "item": "wheat", "value": "60", "unit": "t", "source": "s1"},
        ]
        cols = ["country", "iso3", "year", "item", "value", "unit", "source"]
        _write_csv(inp1, cols, rows)
        _write_csv(inp2, cols, list(reversed(rows)))
        out1 = os.path.join(self.sb.root, "nested", "sub", "a1.json")
        out2 = os.path.join(self.sb.root, "nested", "sub", "a2.json")
        for inp, out in ((inp1, out1), (inp2, out2)):
            res = self.sb.run_stage(
                "00_intake.py",
                [
                    "--input", inp, "--label-col", "country", "--year-col", "year",
                    "--iso-col", "iso3", "--item-col", "item", "--value-col", "value",
                    "--unit-col", "unit", "--source-col", "source", "--out", out,
                ],
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        d1 = _strict_json_loads(out1)
        d2 = _strict_json_loads(out2)
        beta = [a for a in d1["assertions"] if a["candidate"] == "BET-1800-1900"][0]
        self.assertIsNone(beta["candidate_meta"]["area_km2"])
        self.assertEqual(beta["staple_magnitudes"]["wheat"], "median 150 t (n=2)")
        self.assertEqual(
            [a["key"] for a in d1["assertions"]],
            [a["key"] for a in d2["assertions"]],
        )


class TestStage01MatchAndFindings(unittest.TestCase):
    def setUp(self) -> None:
        self.sb = StageSandbox()
        self.sb.write_polities([
            _polity_row("GHO-1800-2025", "Ghostland", 1800, 2025, "national", "XAE", wiki_status="retired"),
            _polity_row("GHO-1900-1950", "Ghostland", 1900, 1950, "national", "XAE", wiki_status="draft"),
            _polity_row("ALP-1800-1850", "Alpina", 1800, 1850, "national", "XAA", wiki_status="draft"),
            _polity_row("NANY-1900-1950", "Nanyland", "", "", "national", "XNY", wiki_status="draft"),
        ])

    def tearDown(self) -> None:
        self.sb.cleanup()

    def _write_lb(self, rows: list[dict], filename: str = "layer_b.parquet", use_iso3_lower: bool = False) -> str:
        path = os.path.join(self.sb.root, filename)
        cols = [
            "source", "source_detail", "continent", "country", "item", "item_code",
            "indicator", "year", "period", "value", "unit", "iso3c",
            "iso3_lower" if use_iso3_lower else "polity_code", "is_aggregate",
        ]
        if not rows:
            df = pd.DataFrame({c: pd.Series(dtype=object) for c in cols})
            df["is_aggregate"] = df["is_aggregate"].astype(bool)
        else:
            df = pd.DataFrame(rows)
            for c in cols:
                if c not in df.columns:
                    df[c] = None
            df = df[cols]
        df.to_parquet(path, index=False)
        return path

    def test_01_dead_prior_code_not_trusted(self) -> None:
        lb = self._write_lb(
            [
                {
                    "source": "s1", "country": "Ghostland", "item": "wheat",
                    "year": 1920, "period": None, "value": 100.0, "unit": "tonnes",
                    "iso3c": "XAE", "iso3_lower": "GHO-1800-2025", "is_aggregate": False,
                },
                {
                    "source": "s1", "country": "Alpina", "item": "wheat",
                    "year": 1820, "period": None, "value": 50.0, "unit": "tonnes",
                    "iso3c": "XAA", "iso3_lower": "xaa", "is_aggregate": False,
                },
            ],
            use_iso3_lower=True,
        )
        res = self.sb.run_stage("01_match_and_findings.py", extra_env={"WHEP_LAYER_B": lb, "WHEP_LAYERB": lb})
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        mr = pd.read_parquet(os.path.join(self.sb.state, "matched_rows.parquet"))
        self.assertEqual(mr["whep_code"].tolist(), ["GHO-1900-1950", "ALP-1800-1850"])

    def test_01_nullable_is_aggregate_na_no_crash(self) -> None:
        path = os.path.join(self.sb.root, "lb_nullable.parquet")
        df = pd.DataFrame({
            "source": ["s1", "s1", "s1"],
            "source_detail": ["d", "d", "d"],
            "continent": ["Europe", "Europe", "Europe"],
            "country": ["Alpina", "Alpina", "World"],
            "item": ["wheat", "wheat", "wheat"],
            "item_code": ["1", "1", "1"],
            "indicator": ["i", "i", "i"],
            "year": [1820.0, 1825.0, 1820.0],
            "period": [None, None, None],
            "value": [10.0, 20.0, 999.0],
            "unit": ["tonnes", "tonnes", "tonnes"],
            "iso3c": ["XAA", "XAA", None],
            "polity_code": ["xaa", "xaa", None],
            "is_aggregate": pd.array([False, pd.NA, True], dtype="boolean"),
        })
        df.to_parquet(path, index=False)
        res = self.sb.run_stage("01_match_and_findings.py", extra_env={"WHEP_LAYER_B": path, "WHEP_LAYERB": path})
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        data = _strict_json_loads(os.path.join(self.sb.state, "findings.json"))
        self.assertEqual(data["summary"]["total_rows"], 2)
        self.assertEqual(data["summary"]["matched_rows"], 2)

    def test_01_empty_after_aggregate_filter_no_crash_valid_json(self) -> None:
        lb = self._write_lb([
            {
                "source": "s1", "country": "World", "item": "wheat",
                "year": 1820, "period": None, "value": 999.0, "unit": "tonnes",
                "iso3c": None, "polity_code": None, "is_aggregate": True,
            },
        ])
        res = self.sb.run_stage("01_match_and_findings.py", extra_env={"WHEP_LAYER_B": lb, "WHEP_LAYERB": lb})
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        data = _strict_json_loads(os.path.join(self.sb.state, "findings.json"))
        self.assertEqual(data["summary"]["total_rows"], 0)
        self.assertEqual(data["summary"]["match_pct"], 0.0)

    def test_01_na_country_mixed_source_and_all_nan_family_span_no_crash(self) -> None:
        lb = self._write_lb([
            {
                "source": "s1", "country": None, "item": "wheat",
                "year": 1820, "period": None, "value": 10.0, "unit": "tonnes",
                "iso3c": None, "polity_code": None, "is_aggregate": False,
            },
            {
                "source": None, "country": "Nowhereland", "item": "wheat",
                "year": 1820, "period": None, "value": 10.0, "unit": "tonnes",
                "iso3c": None, "polity_code": None, "is_aggregate": False,
            },
            {
                "source": "s1", "country": "Nowhereland", "item": "wheat",
                "year": 1821, "period": None, "value": 12.0, "unit": "tonnes",
                "iso3c": None, "polity_code": None, "is_aggregate": False,
            },
            {
                "source": "s1", "country": "Nanyland", "item": "wheat",
                "year": 1920, "period": None, "value": 15.0, "unit": "tonnes",
                "iso3c": "XNY", "polity_code": "xny", "is_aggregate": False,
            },
        ])
        res = self.sb.run_stage("01_match_and_findings.py", extra_env={"WHEP_LAYER_B": lb, "WHEP_LAYERB": lb})
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        data = _strict_json_loads(os.path.join(self.sb.state, "findings.json"))
        self.assertEqual(data["summary"]["unmatched_rows"], 4)
        self.assertEqual(sum(f["rows"] for f in data["findings"]), 4)

    def test_01_faostat_ambiguous_numeric_year_bounds(self) -> None:
        _write_csv(
            os.path.join(self.sb.fao_state, "ambiguous.csv"),
            ["area_code", "source_label", "iso3", "observed_rows", "year_start", "year_end", "polity_code"],
            [
                {"area_code": "99", "source_label": "AmbArea", "iso3": "XAA", "observed_rows": "5", "year_start": "990", "year_end": "1975", "polity_code": "ALP-1800-1850"},
                {"area_code": "99", "source_label": "AmbArea", "iso3": "XAA", "observed_rows": "5", "year_start": "1961", "year_end": "1990", "polity_code": "GHO-1900-1950"},
                {"area_code": "100", "source_label": "BlankStart", "iso3": "XAA", "observed_rows": "3", "year_start": "", "year_end": "1970", "polity_code": "ALP-1800-1850"},
                {"area_code": "100", "source_label": "BlankStart", "iso3": "XAA", "observed_rows": "3", "year_start": "1961", "year_end": "1985", "polity_code": "GHO-1900-1950"},
            ],
        )
        lb = self._write_lb([
            {
                "source": "s1", "country": "Alpina", "item": "wheat",
                "year": 1820, "period": None, "value": 10.0, "unit": "tonnes",
                "iso3c": "XAA", "polity_code": "xaa", "is_aggregate": False,
            },
        ])
        res = self.sb.run_stage("01_match_and_findings.py", extra_env={"WHEP_LAYER_B": lb, "WHEP_LAYERB": lb})
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        data = _strict_json_loads(os.path.join(self.sb.state, "findings.json"))
        by_ent = {f["entity"]: f["years"] for f in data["findings"]}
        self.assertEqual(by_ent["AmbArea"], "990-1990")
        self.assertEqual(by_ent["BlankStart"], "1961-1985")

    def test_01_ledger_backfill_without_hash_column_preserves_other_statuses(self) -> None:
        _write_csv(
            os.path.join(self.sb.state, "review_ledger.csv"),
            ["key", "status", "last_run"],
            [
                {"key": "unrelated_entity", "status": "correct", "last_run": "2026-01-01"},
                {"key": "nowhereland", "status": "wrong", "last_run": "2026-01-02"},
                {"key": "nowhereland", "status": "correct", "last_run": "2026-01-03"},
            ],
        )
        lb = self._write_lb([
            {
                "source": "s1", "country": "Nowhereland", "item": "wheat",
                "year": 1820, "period": None, "value": 10.0, "unit": "tonnes",
                "iso3c": None, "polity_code": None, "is_aggregate": False,
            },
        ])
        res = self.sb.run_stage(
            "01_match_and_findings.py",
            extra_env={"WHEP_LAYER_B": lb, "WHEP_LAYERB": lb, "WHEP_LEDGER_BACKFILL": "1"},
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        with open(os.path.join(self.sb.state, "review_ledger.csv"), encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        self.assertIn("evidence_hash", rows[0])
        self.assertEqual(rows[1]["status"], "wrong")
        self.assertEqual(rows[1]["evidence_hash"], "")
        self.assertEqual(rows[2]["status"], "correct")
        self.assertEqual(len(rows[2]["evidence_hash"]), 16)


class TestStage02TerritorialEvidence(unittest.TestCase):
    def setUp(self) -> None:
        self.sb = StageSandbox()

    def tearDown(self) -> None:
        self.sb.cleanup()

    def _write_matched(self, rows: list[dict]) -> None:
        df = pd.DataFrame(rows)
        df.to_parquet(os.path.join(self.sb.state, "matched_rows.parquet"), index=False)

    def test_02_uses_polities_database_gpkg_and_exclusive_end_year_overlap(self) -> None:
        # BIG-1850-1900 is flagged via vintage drift (span 50 >= 25, fy=1900, data 1860 -> drift 40 >= 15)
        # ADJ-1900-1950 sits inside BIG's polygon, starts at BIG's exclusive end_year 1900 -> NOT concurrent!
        # CON-1870-1920 sits inside BIG's polygon, overlaps [1850, 1900) on 1870-1899 -> IS concurrent!
        self.sb.write_polities([
            _polity_row("BIG-1850-1900", "Bigland", 1850, 1900, "national", "XBG", polygon_feature_year=1900),
            _polity_row("ADJ-1900-1950", "Adjland", 1900, 1950, "national", "XAD", polygon_feature_year=1920),
            _polity_row("CON-1870-1920", "Conland", 1870, 1920, "national", "XCN", polygon_feature_year=1890),
        ])
        self.sb.write_gpkg([
            {"polity_code": "BIG-1850-1900", "polity_name": "Bigland", "geometry": box(0, 0, 10, 10)},
            {"polity_code": "ADJ-1900-1950", "polity_name": "Adjland", "geometry": box(1, 1, 4, 4)},
            {"polity_code": "CON-1870-1920", "polity_name": "Conland", "geometry": box(6, 6, 9, 9)},
        ])
        self._write_matched([
            {"source": "s1", "country": "Bigland", "iso3c": "XBG", "year": 1860, "item": "wheat", "value": 100.0, "unit": "tonnes", "whep_code": "BIG-1850-1900"},
            {"source": "s1", "country": "Adjland", "iso3c": "XAD", "year": 1910, "item": "wheat", "value": 50.0, "unit": "tonnes", "whep_code": "ADJ-1900-1950"},
            {"source": "s1", "country": "Conland", "iso3c": "XCN", "year": 1880, "item": "wheat", "value": 40.0, "unit": "tonnes", "whep_code": "CON-1870-1920"},
        ])
        res = self.sb.run_stage("02_territorial_evidence.py")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        flagged = _strict_json_loads(os.path.join(self.sb.state, "territorial_flagged.json"))
        by_code = {f["polity_code"]: f for f in flagged}
        self.assertIn("BIG-1850-1900", by_code)
        contained_codes = [c["code"] for c in by_code["BIG-1850-1900"].get("contained_with_concurrent_data", [])]
        self.assertIn("CON-1870-1920", contained_codes)
        self.assertNotIn("ADJ-1900-1950", contained_codes)

    def test_02_dead_polities_excluded_from_nper_and_containment(self) -> None:
        self.sb.write_polities([
            _polity_row("DRF-1850-1920", "Driftland", 1850, 1920, "national", "XDR", wiki_status="draft", polygon_feature_year=1920),
            _polity_row("DRF-1800-2025", "Driftland", 1800, 2025, "national", "XDR", wiki_status="retired", polygon_feature_year=1900),
            _polity_row("DEADSUB-1860-1910", "Deadsub", 1860, 1910, "subnational", "", wiki_status="superseded", polygon_feature_year=1880),
        ])
        self.sb.write_gpkg([
            {"polity_code": "DRF-1850-1920", "polity_name": "Driftland", "geometry": box(0, 0, 10, 10)},
            {"polity_code": "DEADSUB-1860-1910", "polity_name": "Deadsub", "geometry": box(1, 1, 5, 5)},
        ])
        self._write_matched([
            {"source": "s1", "country": "Driftland", "iso3c": "XDR", "year": 1860, "item": "wheat", "value": 100.0, "unit": "tonnes", "whep_code": "DRF-1850-1920"},
            {"source": "s1", "country": "Deadsub", "iso3c": None, "year": 1870, "item": "wheat", "value": 20.0, "unit": "tonnes", "whep_code": "DEADSUB-1860-1910"},
        ])
        res = self.sb.run_stage("02_territorial_evidence.py")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        flagged = _strict_json_loads(os.path.join(self.sb.state, "territorial_flagged.json"))
        by_code = {f["polity_code"]: f for f in flagged}
        self.assertIn("DRF-1850-1920", by_code)
        self.assertEqual(by_code["DRF-1850-1920"]["family_periods"], ["DRF-1850-1920 1850-1920"])
        self.assertNotIn("contained_with_concurrent_data", by_code["DRF-1850-1920"])

    def test_02_staples_comma_1000_unit_million_tonnes_and_inf(self) -> None:
        self.sb.write_polities([
            _polity_row("STP-1850-1920", "Stapleland", 1850, 1920, "national", "XST", polygon_feature_year=1920),
        ])
        self.sb.write_gpkg([
            {"polity_code": "STP-1850-1920", "polity_name": "Stapleland", "geometry": box(0, 0, 5, 5)},
        ])
        self._write_matched([
            {"source": "s1", "country": "Stapleland", "iso3c": "XST", "year": 1860, "item": "wheat", "value": 5.0, "unit": "1,000 tonnes", "whep_code": "STP-1850-1920"},
            {"source": "s1", "country": "Stapleland", "iso3c": "XST", "year": 1861, "item": "wheat", "value": 15.0, "unit": "1,000 tonnes", "whep_code": "STP-1850-1920"},
            {"source": "s1", "country": "Stapleland", "iso3c": "XST", "year": 1862, "item": "wheat", "value": float("inf"), "unit": "1,000 tonnes", "whep_code": "STP-1850-1920"},
            {"source": "s1", "country": "Stapleland", "iso3c": "XST", "year": 1863, "item": "rice", "value": 2.0, "unit": "1000000 tonnes", "whep_code": "STP-1850-1920"},
        ])
        res = self.sb.run_stage("02_territorial_evidence.py")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        flagged = _strict_json_loads(os.path.join(self.sb.state, "territorial_flagged.json"))
        staples = flagged[0]["staple_magnitudes"]
        self.assertIn("wheat=10,000 tonnes (n2)", staples)
        self.assertIn("rice=2 1000000 tonnes (n1)", staples)

    def test_02_ledger_backfill_missing_hash_column_and_whitespace_notes_bridge(self) -> None:
        self.sb.write_polities([
            _polity_row("EGY-1850-1920", "Egypt", 1850, 1920, "national", "EGY", polygon_feature_year=1920),
            _polity_row("NUL-1850-1920", "Nuliso", 1850, 1920, "national", "", polygon_feature_year=1920),
        ])
        self.sb.write_gpkg([
            {"polity_code": "EGY-1850-1920", "polity_name": "Egypt", "geometry": box(0, 0, 5, 5)},
            {"polity_code": "NUL-1850-1920", "polity_name": "Nuliso", "geometry": None},
        ])
        _write_csv(
            os.path.join(self.sb.state, "iia_territorial_notes.csv"),
            ["country", "note", "year_min", "year_max", "n_rows"],
            [
                {"country": "egypt", "note": "excl sudan", "year_min": "1909", "year_max": "1913", "n_rows": "10"},
                {"country": "nan", "note": "bogus nan note", "year_min": "1900", "year_max": "1910", "n_rows": "1"},
            ],
        )
        _write_csv(
            os.path.join(self.sb.state, "review_ledger.csv"),
            ["key", "status", "last_run"],
            [
                {"key": "UNRELATED-1900-1950", "status": "correct", "last_run": "2026-01-01"},
                {"key": "NUL-1850-1920", "status": "wrong", "last_run": "2026-01-02"},
                {"key": "NUL-1850-1920", "status": "correct", "last_run": "2026-01-03"},
            ],
        )
        self._write_matched([
            {"source": "iia", "country": " Egypt ", "iso3c": "EGY", "year": 1860, "item": "wheat", "value": 100.0, "unit": "tonnes", "whep_code": "EGY-1850-1920"},
            {"source": "iia", "country": " Egypt ", "iso3c": "", "year": 1861, "item": "wheat", "value": 100.0, "unit": "tonnes", "whep_code": "EGY-1850-1920"},
            {"source": "iia", "country": "Nuliso", "iso3c": None, "year": 1860, "item": "wheat", "value": 50.0, "unit": "tonnes", "whep_code": "NUL-1850-1920"},
        ])
        res = self.sb.run_stage("02_territorial_evidence.py", extra_env={"WHEP_LEDGER_BACKFILL": "1"})
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        flagged = _strict_json_loads(os.path.join(self.sb.state, "territorial_flagged.json"))
        self.assertEqual([f["polity_code"] for f in flagged], ["EGY-1850-1920"])
        self.assertTrue(any("excl sudan" in n for n in flagged[0].get("source_notes", [])))
        with open(os.path.join(self.sb.state, "review_ledger.csv"), encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        self.assertIn("evidence_hash", rows[0])
        self.assertEqual(rows[1]["evidence_hash"], "")
        self.assertEqual(len(rows[2]["evidence_hash"]), 16)


class TestStage03Confidence(unittest.TestCase):
    def setUp(self) -> None:
        self.sb = StageSandbox()
        self.base_polities = [
            _polity_row("AUS-1901-2025", "Australia", 1901, 2025, "national", "AUS"),
            _polity_row("IND-EXB-1900-1937", "British India (excl. Burma)", 1900, 1937, "colonial", "IND"),
            _polity_row("DEU-1949-1990", "West Germany", 1949, 1990, "national", "DEU"),
            _polity_row("MND-1920-1948", "Territory of Mnd", 1920, 1948, "colonial", ""),
            _polity_row("COL-1900-1950", "Colony Alpha", 1900, 1950, "colonial", ""),
            _polity_row("DEAD-1900-1950", "Deadland", 1900, 1950, "national", "XDD", wiki_status="retired"),
        ]
        self.sb.write_polities(self.base_polities)

    def tearDown(self) -> None:
        self.sb.cleanup()

    def _run_03(self, rows: list[dict]) -> pd.DataFrame:
        pd.DataFrame(rows).to_parquet(os.path.join(self.sb.state, "matched_rows.parquet"), index=False)
        res = self.sb.run_stage("03_confidence.py")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        return pd.read_csv(os.path.join(self.sb.state, "match_confidence.csv"), keep_default_na=False)

    def test_03_wp_p5_qualified_label_not_auto_trusted_safe(self) -> None:
        out = self._run_03([
            {"country": "Australia (excl. Victoria)", "source": "s1", "whep_code": "AUS-1901-2025", "iso3c": "AUS", "year": 1920, "match_method": "iso"},
            {"country": "British India (excl. Burma)", "source": "s1", "whep_code": "IND-EXB-1900-1937", "iso3c": "IND", "year": 1920, "match_method": "iso"},
        ])
        by_lbl = out.set_index("source_label").to_dict("index")
        self.assertEqual(by_lbl["australia (excl. victoria)"]["name_ok"], False)
        self.assertEqual(by_lbl["australia (excl. victoria)"]["confidence_class"], "suspect_iso_only")
        self.assertEqual(by_lbl["british india (excl. burma)"]["name_ok"], True)
        self.assertEqual(by_lbl["british india (excl. burma)"]["confidence_class"], "safe_iso_name")

    def test_03_applied_alias_back_cast_and_name_after_iso_year_gap(self) -> None:
        out = self._run_03([
            {"country": "Germany Western", "source": "fao1952", "whep_code": "DEU-1949-1990", "iso3c": None, "year": 1937, "match_method": "applied_alias_back_cast"},
            {"country": "Mandaria", "source": "mitchell", "whep_code": "MND-1920-1948", "iso3c": "XAN", "year": 1930, "match_method": "name_after_iso_year_gap"},
        ])
        by_lbl = out.set_index("source_label").to_dict("index")
        self.assertEqual(by_lbl["germany western"]["confidence_class"], "asserted_alias")
        self.assertEqual(by_lbl["germany western"]["name_ok"], True)
        self.assertEqual(by_lbl["mandaria"]["name_ok"], True)
        self.assertEqual(by_lbl["mandaria"]["confidence_class"], "suspect_iso_conflict")

    def test_03_nan_iso3_not_literal_NAN_and_blank_iso3c_not_conflict(self) -> None:
        out = self._run_03([
            {"country": "Colony Alpha", "source": "s1", "whep_code": "COL-1900-1950", "iso3c": "nan", "year": 1920, "match_method": "name"},
            {"country": "Colony Alpha", "source": "s2", "whep_code": "COL-1900-1950", "iso3c": "", "year": 1920, "match_method": "name"},
        ])
        by_src = out.set_index("source").to_dict("index")
        self.assertEqual(by_src["s1"]["iso_ok"], False)
        self.assertEqual(by_src["s1"]["confidence_class"], "suspect_iso_conflict")
        self.assertEqual(by_src["s2"]["iso_ok"], False)
        self.assertEqual(by_src["s2"]["confidence_class"], "ok_name_only")

    def test_03_dead_polities_excluded_empty_method_inf_year_and_na_source(self) -> None:
        self.sb.write_polities(
            self.base_polities
            + [_polity_row("NANY-1900-1950", "Nanyland", "", "", "national", "XNY", wiki_status="draft")]
        )
        out = self._run_03([
            {"country": "Deadland", "source": "s1", "whep_code": "DEAD-1900-1950", "iso3c": "XDD", "year": 1920, "match_method": "iso"},
            {"country": "Australia", "source": None, "whep_code": "AUS-1901-2025", "iso3c": "AUS", "year": float("inf"), "match_method": None},
        ])
        self.assertNotIn("DEAD-1900-1950", set(out["polity_code"]))
        self.assertEqual(len(out), 1)
        self.assertEqual(out.iloc[0]["polity_code"], "AUS-1901-2025")
        self.assertEqual(str(out.iloc[0]["year_min"]), "")


class TestStage04TerritoryBasis(unittest.TestCase):
    def setUp(self) -> None:
        self.sb = StageSandbox()
        self.sb.write_polities([
            _polity_row("OLD-1900-1920", "Oldland", 1900, 1920, "national", "XOL", polygon_feature_year=1910),
            _polity_row("LON-1850-1920", "Longland", 1850, 1920, "national", "XLN", polygon_feature_year=1886),
            _polity_row("DEAD-1900-1950", "Deadland", 1900, 1950, "national", "XDD", wiki_status="retired", polygon_feature_year=1920),
        ])
        self.sb.write_gpkg([
            {"polity_code": "OLD-1900-1920", "polity_name": "Oldland", "geometry": box(0, 0, 2, 2)},
            {"polity_code": "LON-1850-1920", "polity_name": "Longland", "geometry": box(3, 3, 5, 5)},
            {"polity_code": "DEAD-1900-1950", "polity_name": "Deadland", "geometry": box(6, 6, 8, 8)},
        ])
        _write_csv(
            os.path.join(self.sb.state, "border_stability.csv"),
            ["polity_code", "border_verdict", "source_gap_pct"],
            [
                {"polity_code": "OLD-1900-1920", "border_verdict": "no_reference", "source_gap_pct": ""},
                {"polity_code": "LON-1850-1920", "border_verdict": "stable_confirmed", "source_gap_pct": "0.50"},
                {"polity_code": "DEAD-1900-1950", "border_verdict": "no_reference", "source_gap_pct": ""},
            ],
        )
        # Create both untracked inputs initially so bootstrap generation works
        pd.DataFrame([
            {"whep_code": "OLD-1900-1920"},
            {"whep_code": "LON-1850-1920"},
        ]).to_parquet(os.path.join(self.sb.state, "matched_rows.parquet"), index=False)
        with open(os.path.join(self.sb.state, "territorial_flagged.json"), "w", encoding="utf-8") as fh:
            json.dump([{"polity_code": "OLD-1900-1920"}], fh)

    def tearDown(self) -> None:
        self.sb.cleanup()

    def test_04_unknown_cli_flag_exits_nonzero_without_writing(self) -> None:
        dest = os.path.join(self.sb.state, "territory_basis.csv")
        sentinel = "polity_code\nSENTINEL\n"
        with open(dest, "w", encoding="utf-8") as fh:
            fh.write(sentinel)
        res = self.sb.run_stage("04_territory_basis.py", ["--chek"])
        self.assertNotEqual(res.returncode, 0, "typo --chek must refuse, not write")
        with open(dest, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), sentinel)

    def test_04_orphan_guard_rejects_retired_polity_in_matched_rows(self) -> None:
        pd.DataFrame([
            {"whep_code": "DEAD-1900-1950"},
        ]).to_parquet(os.path.join(self.sb.state, "matched_rows.parquet"), index=False)
        res = self.sb.run_stage("04_territory_basis.py", ["--check"])
        self.assertNotEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("DEAD-1900-1950", res.stdout + res.stderr)

    def test_04_check_detects_duplicate_polity_code_and_missing_column_cleanly(self) -> None:
        # Bootstrap valid file first
        res0 = self.sb.run_stage("04_territory_basis.py")
        self.assertEqual(res0.returncode, 0, res0.stdout + res0.stderr)
        dest = os.path.join(self.sb.state, "territory_basis.csv")
        with open(dest, encoding="utf-8") as fh:
            lines = fh.readlines()
        # Inject duplicate row for OLD-1900-1920
        with open(dest, "w", encoding="utf-8") as fh:
            fh.writelines(lines + [lines[1]])
        res_dup = self.sb.run_stage("04_territory_basis.py", ["--check"])
        self.assertEqual(res_dup.returncode, 1)
        self.assertIn("FAIL:", res_dup.stdout)
        self.assertNotIn("Traceback", res_dup.stderr)
        # Drop last column from CSV -> missing column must fail cleanly without KeyError traceback
        df = pd.read_csv(dest, keep_default_na=False, dtype=str).drop_duplicates(subset=["polity_code"])
        df.drop(columns=["basis_reason"]).to_csv(dest, index=False)
        res_col = self.sb.run_stage("04_territory_basis.py", ["--check"])
        self.assertEqual(res_col.returncode, 1)
        self.assertIn("FAIL:", res_col.stdout)
        self.assertNotIn("Traceback", res_col.stderr)

    def test_04_splice_blank_layerb_rows_and_preserves_new_footnote_priority_review(self) -> None:
        res0 = self.sb.run_stage("04_territory_basis.py")
        self.assertEqual(res0.returncode, 0, res0.stdout + res0.stderr)
        dest = os.path.join(self.sb.state, "territory_basis.csv")
        # Set OLD-1900-1920 layerb_data_rows to blank "" in committed file
        df = pd.read_csv(dest, keep_default_na=False, dtype=str)
        df.loc[df["polity_code"] == "OLD-1900-1920", "layerb_data_rows"] = ""
        df.to_csv(dest, index=False)
        # Add NEW-1900-1920 with a footnote flag, and remove untracked inputs
        self.sb.write_polities([
            _polity_row("OLD-1900-1920", "Oldland", 1900, 1920, "national", "XOL", polygon_feature_year=1910),
            _polity_row("LON-1850-1920", "Longland", 1850, 1920, "national", "XLN", polygon_feature_year=1886),
            _polity_row("DEAD-1900-1950", "Deadland", 1900, 1950, "national", "XDD", wiki_status="retired", polygon_feature_year=1920),
            _polity_row("NEW-1900-1920", "Newland", 1900, 1920, "national", "XNW", polygon_feature_year=1910),
        ])
        self.sb.write_gpkg([
            {"polity_code": "OLD-1900-1920", "polity_name": "Oldland", "geometry": box(0, 0, 2, 2)},
            {"polity_code": "LON-1850-1920", "polity_name": "Longland", "geometry": box(3, 3, 5, 5)},
            {"polity_code": "DEAD-1900-1950", "polity_name": "Deadland", "geometry": box(6, 6, 8, 8)},
            {"polity_code": "NEW-1900-1920", "polity_name": "Newland", "geometry": box(9, 9, 11, 11)},
        ])
        _write_csv(
            os.path.join(self.sb.state, "footnote_flags.csv"),
            ["polity_code", "n_footnotes", "actions", "territories", "sample_footnote"],
            [{"polity_code": "NEW-1900-1920", "n_footnotes": "1", "actions": "separate_entity", "territories": "X", "sample_footnote": "excl X"}],
        )
        os.unlink(os.path.join(self.sb.state, "matched_rows.parquet"))
        os.unlink(os.path.join(self.sb.state, "territorial_flagged.json"))
        res = self.sb.run_stage("04_territory_basis.py", ["--splice", "--allow-collapsed-columns"])
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        out = pd.read_csv(dest, keep_default_na=False, dtype=str).set_index("polity_code")
        self.assertEqual(out.at["OLD-1900-1920", "layerb_data_rows"], "0")
        self.assertEqual(out.at["NEW-1900-1920", "priority_review"], "True")

    def test_04_missing_border_stability_handled_by_check_and_splice(self) -> None:
        res0 = self.sb.run_stage("04_territory_basis.py")
        self.assertEqual(res0.returncode, 0, res0.stdout + res0.stderr)
        dest = os.path.join(self.sb.state, "territory_basis.csv")
        # Remove border_stability.csv
        os.unlink(os.path.join(self.sb.state, "border_stability.csv"))
        # --check must pass skipping border_stability-dependent columns
        res_chk = self.sb.run_stage("04_territory_basis.py", ["--check"])
        self.assertEqual(res_chk.returncode, 0, res_chk.stdout + res_chk.stderr)
        # --splice must preserve border_source_gap_pct and territory_assumed for LON-1850-1920
        res_spl = self.sb.run_stage("04_territory_basis.py", ["--splice"])
        self.assertEqual(res_spl.returncode, 0, res_spl.stdout + res_spl.stderr)
        out = pd.read_csv(dest, keep_default_na=False, dtype=str).set_index("polity_code")
        self.assertEqual(out.at["LON-1850-1920", "border_check"], "stable_confirmed")
        self.assertEqual(out.at["LON-1850-1920", "border_source_gap_pct"], "0.50")
        self.assertEqual(out.at["LON-1850-1920", "territory_assumed"], "False")

    def test_04_refusal_reports_diff_count_when_polity_added(self) -> None:
        res0 = self.sb.run_stage("04_territory_basis.py")
        self.assertEqual(res0.returncode, 0, res0.stdout + res0.stderr)
        # Add a 4th polity so len(out) != len(_prior), remove matched_rows.parquet
        self.sb.write_polities([
            _polity_row("OLD-1900-1920", "Oldland", 1900, 1920, "national", "XOL", polygon_feature_year=1910),
            _polity_row("LON-1850-1920", "Longland", 1850, 1920, "national", "XLN", polygon_feature_year=1886),
            _polity_row("DEAD-1900-1950", "Deadland", 1900, 1950, "national", "XDD", wiki_status="retired", polygon_feature_year=1920),
            _polity_row("NEW-1900-1920", "Newland", 1900, 1920, "national", "XNW", polygon_feature_year=1910),
        ])
        os.unlink(os.path.join(self.sb.state, "matched_rows.parquet"))
        res = self.sb.run_stage("04_territory_basis.py")
        self.assertEqual(res.returncode, 1)
        self.assertIn("layerb_data_rows: 2 of 3", res.stdout)
        self.assertNotIn("no rows would change right now", res.stdout)

    def test_04_multi_row_gpkg_empty_geom_does_not_overwrite_true(self) -> None:
        self.sb.write_gpkg([
            {"polity_code": "OLD-1900-1920", "polity_name": "Oldland", "geometry": box(0, 0, 2, 2)},
            {"polity_code": "OLD-1900-1920", "polity_name": "Oldland", "geometry": None},
            {"polity_code": "LON-1850-1920", "polity_name": "Longland", "geometry": box(3, 3, 5, 5)},
            {"polity_code": "DEAD-1900-1950", "polity_name": "Deadland", "geometry": box(6, 6, 8, 8)},
        ])
        res = self.sb.run_stage("04_territory_basis.py")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        out = pd.read_csv(os.path.join(self.sb.state, "territory_basis.csv"), keep_default_na=False, dtype=str).set_index("polity_code")
        self.assertEqual(out.at["OLD-1900-1920", "territory_basis"], "measured")


if __name__ == "__main__":
    unittest.main()
