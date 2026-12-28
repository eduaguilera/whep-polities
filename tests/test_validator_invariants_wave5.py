"""Comprehensive offline synthetic invariant tests for 12 polity validators (Wave 5)
plus test-first regression coverage for two latent validator bugs fixed in:

- ``scripts/validate_panel_units_shared_polity.py`` (empty ``pairs`` parquet filter crash)
- ``scripts/validate_polygon_binding_determinism.py`` (retired/deleted ``BASELINE`` entries
  misclassified as unverifiable instead of failing as stale)

Each test class exercises both positive (valid synthetic fixtures pass with exit
code 0) and negative (planted defects fail with exit code 1 or 2 and report the
expected diagnostic), plus bidirectional baseline pinning and boundary semantics,
for twelve high-value geometry, spherical, simplification, schema-contract,
wiki-reference, citation, declared-source, coverage-target, unmapped-registry,
matcher-orphan-guard, and atomic-state-write validators not covered by Waves 1–4:

1.  ``scripts/validate_reporting_areas.py``
2.  ``scripts/validate_s2_polygons.py``
3.  ``scripts/validate_spherical_edges.py``
4.  ``scripts/validate_simplification_loss.py``
5.  ``scripts/validate_schema_contract.py``
6.  ``scripts/validate_references.py``
7.  ``scripts/validate_citations.py``
8.  ``scripts/validate_declared_sources.py``
9.  ``scripts/validate_coverage_targets.py``
10. ``scripts/validate_registry_unmapped.py``
11. ``scripts/validate_matcher_orphan_guard.py``
12. ``scripts/validate_atomic_state_writes.py``

All fixtures are generated strictly inside ``tmp_path`` with no reads from
committed ``data/final/``, ``wiki/``, ``data/external/``, SACO, or external
networks.
"""
from __future__ import annotations

import csv
import importlib
import json
import sqlite3
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))


# ---------------------------------------------------------------------------
# Shared synthetic fixture helpers
# ---------------------------------------------------------------------------


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return path


def _write_text(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _polity_row(
    code: str,
    start: int | str = 1800,
    end: int | str = 2025,
    *,
    name: str | None = None,
    ptype: str = "national",
    iso3: str = "",
    cow: str = "",
    status: str = "verified",
    predecessor: str = "",
    successor: str = "",
    polygon_source: str = "cshapes-2.0",
    polygon_feature_id: str = "1",
    polygon_feature_year: str = "1900",
    polygon_feature_date: str = "",
    polygon_status: str = "assigned",
    polygon_area_km2: str = "",
) -> dict:
    return {
        "polity_code": code,
        "polity_name": name if name is not None else code,
        "start_year": str(start),
        "end_year": str(end),
        "polity_type": ptype,
        "iso3_code": iso3,
        "cow_code": cow,
        "continent": "Europe",
        "wiki_status": status,
        "last_ingest": "2026-01-01",
        "polygon_source": polygon_source,
        "polygon_feature_id": polygon_feature_id,
        "polygon_feature_year": str(polygon_feature_year),
        "polygon_status": polygon_status,
        "polygon_area_km2": polygon_area_km2,
        "predecessor": predecessor,
        "successor": successor,
        "polygon_feature_date": polygon_feature_date,
        "polygon_area_source": "geodesic_wgs84",
        "stated_area_km2": "",
    }


POLITY_FIELDS = list(_polity_row("AAA-1800-1900", 1800, 1900).keys())


def _rect(lon0: float, lat0: float, lon1: float, lat1: float):
    shapely_geom = pytest.importorskip("shapely.geometry")
    return shapely_geom.Polygon(
        [
            (lon0, lat0),
            (lon1, lat0),
            (lon1, lat1),
            (lon0, lat1),
            (lon0, lat0),
        ]
    )


def _densified_rect(
    lon0: float, lat0: float, lon1: float, lat1: float, step: float = 0.25
):
    """Rectangle whose east-west parallel edges are densified so great-circle sagitta stays tiny."""
    shapely_geom = pytest.importorskip("shapely.geometry")
    n = max(1, int(round(abs(lon1 - lon0) / step)))
    bottom = [(lon0 + (lon1 - lon0) * i / n, lat0) for i in range(n + 1)]
    top = [(lon1 - (lon1 - lon0) * i / n, lat1) for i in range(n + 1)]
    return shapely_geom.Polygon(bottom + top + [bottom[0]])


def _cea_km2(geom) -> float:
    gpd = pytest.importorskip("geopandas")
    gs = gpd.GeoSeries([geom], crs="EPSG:4326").to_crs(
        "+proj=cea +lat_ts=0 +lon_0=0 +units=m"
    )
    return float(gs.area.iloc[0] / 1e6)


def _write_gpkg(path: Path, records: list[dict]) -> Path:
    gpd = pytest.importorskip("geopandas")
    pd = pytest.importorskip("pandas")
    path.parent.mkdir(parents=True, exist_ok=True)
    if not records:
        gdf = gpd.GeoDataFrame(
            {"polity_code": pd.Series(dtype="str")},
            geometry=gpd.GeoSeries([], crs="EPSG:4326"),
            crs="EPSG:4326",
        )
    else:
        geoms = gpd.GeoSeries([r["geometry"] for r in records], crs="EPSG:4326")
        attrs = [{k: v for k, v in r.items() if k != "geometry"} for r in records]
        gdf = gpd.GeoDataFrame(attrs, geometry=geoms, crs="EPSG:4326")
    gdf.to_file(path, driver="GPKG")
    return path


# ---------------------------------------------------------------------------
# Regression A: scripts/validate_panel_units_shared_polity.py (empty pairs guard)
# ---------------------------------------------------------------------------

PANEL_LEDGER_FIELDS = [
    "unit_id",
    "matched_polity_code",
    "page_polity_code",
    "coverage_json",
]


def _stage_panel_shared(
    tmp_path: Path,
    monkeypatch,
    ledger_rows: list[dict],
    *,
    shared: dict[tuple[str, str, str], str] | None = None,
    panel_df_rows: list[dict] | None = None,
):
    mod = importlib.import_module("validate_panel_units_shared_polity")
    ledger_path = _write_csv(
        tmp_path / "routing_verdicts.csv", PANEL_LEDGER_FIELDS, ledger_rows
    )
    panel_path = tmp_path / "subnational_panel.parquet"
    if panel_df_rows is not None:
        pd = pytest.importorskip("pandas")
        pytest.importorskip("pyarrow")
        panel_path.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(panel_df_rows).to_parquet(panel_path, index=False)
    monkeypatch.setattr(mod, "LEDGER", str(ledger_path))
    monkeypatch.setattr(mod, "PANEL", str(panel_path))
    monkeypatch.setattr(mod, "SHARED", {} if shared is None else shared)
    return mod


class TestValidatePanelUnitsSharedPolityEmptyPairsRegression:
    def test_empty_pairs_with_present_panel_parquet_passes_without_arrow_error(
        self, tmp_path, monkeypatch, capsys
    ):
        ledger = [
            {
                "unit_id": "ESP-A",
                "matched_polity_code": "ESP-01-1833-2025",
                "page_polity_code": "",
                "coverage_json": json.dumps(
                    {"segments": [{"start_year": 1900, "end_year": 1950, "disposition": "matched"}]}
                ),
            },
            {
                "unit_id": "ESP-B",
                "matched_polity_code": "ESP-02-1833-2025",
                "page_polity_code": "",
                "coverage_json": json.dumps(
                    {"segments": [{"start_year": 1900, "end_year": 1950, "disposition": "matched"}]}
                ),
            },
        ]
        panel_rows = [
            {
                "admin_unit_id": "ESP-A",
                "item_clean": "wheat",
                "indicator": "area",
                "unit_canonical": "ha",
                "year": 1920,
            }
        ]
        mod = _stage_panel_shared(
            tmp_path, monkeypatch, ledger, shared={}, panel_df_rows=panel_rows
        )
        assert mod.main() == 0
        out = capsys.readouterr().out
        assert "0 pair(s) (registered 0)" in out
        assert "PASS:" in out

    def test_empty_pairs_with_present_panel_parquet_still_catches_stale_shared(
        self, tmp_path, monkeypatch, capsys
    ):
        ledger = [
            {
                "unit_id": "ESP-A",
                "matched_polity_code": "ESP-01-1833-2025",
                "page_polity_code": "",
                "coverage_json": json.dumps(
                    {"segments": [{"start_year": 1900, "end_year": 1950, "disposition": "matched"}]}
                ),
            }
        ]
        panel_rows = [
            {
                "admin_unit_id": "ESP-A",
                "item_clean": "wheat",
                "indicator": "area",
                "unit_canonical": "ha",
                "year": 1920,
            }
        ]
        stale_key = ("ESP-07-1833-2025", "ESP-ES53", "ESP-ES531")
        mod = _stage_panel_shared(
            tmp_path,
            monkeypatch,
            ledger,
            shared={stale_key: "stale"},
            panel_df_rows=panel_rows,
        )
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert f"registered pair {stale_key} no longer shares a polity" in out


# ---------------------------------------------------------------------------
# Regression B: scripts/validate_polygon_binding_determinism.py (stale baseline guard)
# ---------------------------------------------------------------------------

DET_INDEX_FIELDS = [
    "source",
    "feature_id",
    "start_year",
    "end_year",
    "start_date",
    "end_date",
    "area_km2",
]

DEFAULT_SOURCES_CFG = {
    "sources": {
        "cshapes-2.0": {
            "file": "data/geodata/cshapes.shp",
            "id_type": "int",
            "temporal": {"match_year": "within"},
        },
        "unfetched-src": {
            "file": "data/geodata/missing.shp",
            "id_type": "int",
            "temporal": {"match_year": "within"},
        },
    }
}


def _stage_binding_determinism(
    tmp_path: Path,
    monkeypatch,
    csv_rows: list[dict],
    index_rows: list[dict] | None,
    *,
    baseline: dict[str, str] | None = None,
):
    mod = importlib.import_module("validate_polygon_binding_determinism")
    csv_path = _write_csv(
        tmp_path / "data/final/polities_database.csv", POLITY_FIELDS, csv_rows
    )
    sources_path = _write_text(
        tmp_path / "scripts/sources.yaml", yaml.safe_dump(DEFAULT_SOURCES_CFG)
    )
    if index_rows is not None:
        _write_csv(
            tmp_path / "data/final/polygon_feature_index.csv",
            DET_INDEX_FIELDS,
            index_rows,
        )
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "CSV_PATH", str(csv_path))
    monkeypatch.setattr(mod, "SOURCES", str(sources_path))
    monkeypatch.setattr(mod, "BASELINE", {} if baseline is None else baseline)
    return mod


class TestValidatePolygonBindingDeterminismStaleBaselineRegression:
    def test_retired_and_superseded_baseline_polities_fail_as_stale(
        self, tmp_path, monkeypatch, capsys
    ):
        index_rows = [
            {"source": "cshapes-2.0", "feature_id": "1", "start_year": "1900", "end_year": "2000", "start_date": "", "end_date": "", "area_km2": "50000"},
            {"source": "cshapes-2.0", "feature_id": "2", "start_year": "1900", "end_year": "2000", "start_date": "", "end_date": "", "area_km2": "40000"},
            {"source": "cshapes-2.0", "feature_id": "2", "start_year": "1900", "end_year": "2000", "start_date": "", "end_date": "", "area_km2": "40000"},
        ]
        csv_rows = [
            _polity_row("OK-1900-2000", 1900, 2000, polygon_source="cshapes-2.0", polygon_feature_id="1", polygon_feature_year="1950"),
            _polity_row("RET-1900-2000", 1900, 2000, status="retired", polygon_source="cshapes-2.0", polygon_feature_id="2", polygon_feature_year="1950"),
            _polity_row("SUP-1900-2000", 1900, 2000, status="superseded", polygon_source="cshapes-2.0", polygon_feature_id="2", polygon_feature_year="1950"),
        ]
        mod = _stage_binding_determinism(
            tmp_path,
            monkeypatch,
            csv_rows,
            index_rows,
            baseline={"RET-1900-2000": "old tie", "SUP-1900-2000": "old tie"},
        )
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "RET-1900-2000" in out
        assert "SUP-1900-2000" in out
        assert "PARTIAL PASS" not in out
        assert "source not fetched" not in out

    def test_deleted_or_absent_baseline_polity_fails_as_stale(
        self, tmp_path, monkeypatch, capsys
    ):
        index_rows = [
            {"source": "cshapes-2.0", "feature_id": "1", "start_year": "1900", "end_year": "2000", "start_date": "", "end_date": "", "area_km2": "50000"},
        ]
        csv_rows = [
            _polity_row("OK-1900-2000", 1900, 2000, polygon_source="cshapes-2.0", polygon_feature_id="1", polygon_feature_year="1950"),
        ]
        mod = _stage_binding_determinism(
            tmp_path,
            monkeypatch,
            csv_rows,
            index_rows,
            baseline={"GONE-1900-2000": "renamed away"},
        )
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "GONE-1900-2000" in out
        assert "absent from polities_database.csv" in out
        assert "PARTIAL PASS" not in out
        assert "source not fetched" not in out

    def test_stale_dead_baseline_fails_alongside_genuine_unfetched_baseline(
        self, tmp_path, monkeypatch, capsys
    ):
        index_rows = [
            {"source": "cshapes-2.0", "feature_id": "1", "start_year": "1900", "end_year": "2000", "start_date": "", "end_date": "", "area_km2": "50000"},
        ]
        csv_rows = [
            _polity_row("OK-1900-2000", 1900, 2000, polygon_source="cshapes-2.0", polygon_feature_id="1", polygon_feature_year="1950"),
            _polity_row("UNF-1900-2000", 1900, 2000, polygon_source="unfetched-src", polygon_feature_id="9", polygon_feature_year="1950"),
            _polity_row("RET-1900-2000", 1900, 2000, status="retired", polygon_source="cshapes-2.0", polygon_feature_id="1", polygon_feature_year="1950"),
        ]
        mod = _stage_binding_determinism(
            tmp_path,
            monkeypatch,
            csv_rows,
            index_rows,
            baseline={"UNF-1900-2000": "source unfetched", "RET-1900-2000": "retired"},
        )
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "baselined but unverifiable, source not fetched: 1" in out
        assert "RET-1900-2000" in out
        assert "PARTIAL PASS" not in out

    def test_stale_dead_or_deleted_baseline_fails_even_when_zero_checked(
        self, tmp_path, monkeypatch, capsys
    ):
        csv_rows = [
            _polity_row("NONE-1900-2000", 1900, 2000, polygon_source="none", polygon_feature_id=""),
            _polity_row("RET-1900-2000", 1900, 2000, status="retired", polygon_source="cshapes-2.0", polygon_feature_id="1"),
        ]
        mod = _stage_binding_determinism(
            tmp_path,
            monkeypatch,
            csv_rows,
            [],
            baseline={"RET-1900-2000": "retired", "GONE-1900-2000": "deleted"},
        )
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "RET-1900-2000" in out
        assert "GONE-1900-2000" in out
        assert "FAIL:" in out

    def test_live_unfetched_baseline_with_zero_checked_still_skips_cleanly(
        self, tmp_path, monkeypatch, capsys
    ):
        csv_rows = [
            _polity_row("UNF-1900-2000", 1900, 2000, polygon_source="unfetched-src", polygon_feature_id="9", polygon_feature_year="1950"),
        ]
        mod = _stage_binding_determinism(
            tmp_path,
            monkeypatch,
            csv_rows,
            [],
            baseline={"UNF-1900-2000": "unfetched source"},
        )
        assert mod.main() == 0
        out = capsys.readouterr().out
        assert "SKIP: no polygon source is fetched" in out


# ---------------------------------------------------------------------------
# 1. scripts/validate_reporting_areas.py
# ---------------------------------------------------------------------------


def _stage_reporting_areas(
    tmp_path: Path,
    monkeypatch,
    builder_code: str | None,
    *,
    baseline: dict[str, tuple[str, ...]] | None = None,
):
    mod = importlib.import_module("validate_reporting_areas")
    builder_path = tmp_path / "scripts/sources/reporting-areas/build.py"
    if builder_code is not None:
        _write_text(builder_path, builder_code)
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "BUILDER", str(builder_path))
    monkeypatch.setattr(mod, "BASELINE", {} if baseline is None else baseline)
    return mod


class TestValidateReportingAreas:
    def test_disjoint_components_and_intra_aggregate_duplicates_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        code = (
            "REPORTING_AREAS = {\n"
            "    'AGG1-1850-2025': {'components': ['AAA', 'BBB', 'AAA']},\n"
            "    'AGG2-1850-2025': {'components': ['CCC', 'DDD']},\n"
            "    'EMPTY-1850-2025': {'components': None},\n"
            "}\n"
        )
        mod = _stage_reporting_areas(tmp_path, monkeypatch, code)
        assert mod.main() == 0
        out = capsys.readouterr().out
        assert "claimed by more than one:         0" in out
        assert "PASS:" in out

    def test_annotated_assignment_syntax_parsed_cleanly(
        self, tmp_path, monkeypatch, capsys
    ):
        code = (
            "REPORTING_AREAS: dict[str, dict] = {\n"
            "    'AGG1-1850-2025': {'components': ['AAA']},\n"
            "    'AGG2-1850-2025': {'components': ['BBB']},\n"
            "}\n"
        )
        mod = _stage_reporting_areas(tmp_path, monkeypatch, code)
        assert mod.main() == 0
        assert "PASS:" in capsys.readouterr().out

    def test_catches_new_unbaselined_double_claim(
        self, tmp_path, monkeypatch, capsys
    ):
        code = (
            "REPORTING_AREAS = {\n"
            "    'RLAM-1850-2025': {'components': ['BES', 'CUW']},\n"
            "    'ANT-1961-2010': {'components': ['BES', 'SXM']},\n"
            "}\n"
        )
        mod = _stage_reporting_areas(tmp_path, monkeypatch, code)
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "NEW double claim: BES is in ANT-1961-2010, RLAM-1850-2025" in out

    def test_bidirectional_baseline_accepts_matching_and_rejects_resolved(
        self, tmp_path, monkeypatch, capsys
    ):
        code = (
            "REPORTING_AREAS = {\n"
            "    'ANT-1961-2010': {'components': ['BES']},\n"
            "    'RLAM-1850-2025': {'components': ['BES', 'CUW']},\n"
            "}\n"
        )
        mod_ok = _stage_reporting_areas(
            tmp_path / "ok",
            monkeypatch,
            code,
            baseline={"BES": ("ANT-1961-2010", "RLAM-1850-2025")},
        )
        assert mod_ok.main() == 0
        assert "PASS:" in capsys.readouterr().out

        mod_stale = _stage_reporting_areas(
            tmp_path / "stale",
            monkeypatch,
            code,
            baseline={
                "BES": ("ANT-1961-2010", "RLAM-1850-2025"),
                "CUW": ("ANT-1961-2010", "RLAM-1850-2025"),
            },
        )
        assert mod_stale.main() == 1
        assert "CUW is baselined as double-claimed but no longer is" in capsys.readouterr().out

    def test_catches_changed_owner_set_for_baselined_component(
        self, tmp_path, monkeypatch, capsys
    ):
        code = (
            "REPORTING_AREAS = {\n"
            "    'RNAM-1850-2025': {'components': ['UMI']},\n"
            "    'RASI-1850-2025': {'components': ['UMI']},\n"
            "}\n"
        )
        mod = _stage_reporting_areas(
            tmp_path,
            monkeypatch,
            code,
            baseline={"UMI": ("RNAM-1850-2025", "ROCE-1850-2025")},
        )
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "UMI is still double-claimed but by different aggregates" in out

    def test_missing_builder_returns_exit_code_2(
        self, tmp_path, monkeypatch, capsys
    ):
        mod = _stage_reporting_areas(tmp_path, monkeypatch, None)
        assert mod.main() == 2
        assert "missing" in capsys.readouterr().err

    def test_empty_or_non_dict_reporting_areas_returns_exit_code_2(
        self, tmp_path, monkeypatch, capsys
    ):
        mod_empty = _stage_reporting_areas(
            tmp_path / "empty", monkeypatch, "REPORTING_AREAS = {}\n"
        )
        assert mod_empty.main() == 2
        assert "parsed no components" in capsys.readouterr().err

        mod_list = _stage_reporting_areas(
            tmp_path / "list", monkeypatch, "REPORTING_AREAS = ['not-a-dict']\n"
        )
        assert mod_list.main() == 2
        assert "parsed no components" in capsys.readouterr().err

    def test_three_way_overlap_reports_sorted_aggregate_tuple(
        self, tmp_path, monkeypatch, capsys
    ):
        code = (
            "REPORTING_AREAS = {\n"
            "    'ZZZ-1850-2025': {'components': ['ISL']},\n"
            "    'AAA-1850-2025': {'components': ['ISL']},\n"
            "    'MMM-1850-2025': {'components': ['ISL']},\n"
            "}\n"
        )
        mod = _stage_reporting_areas(tmp_path, monkeypatch, code)
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "NEW double claim: ISL is in AAA-1850-2025, MMM-1850-2025, ZZZ-1850-2025" in out


# ---------------------------------------------------------------------------
# 2. scripts/validate_s2_polygons.py
# ---------------------------------------------------------------------------


def _stage_s2_polygons(
    tmp_path: Path,
    monkeypatch,
    csv_rows: list[dict] | None,
    gpkg_records: list[dict] | None,
    *,
    regression_pins: dict[str, float] | None = None,
    unrepairable: dict[str, str] | None = None,
    pin_tolerance: float = 0.02,
):
    pytest.importorskip("spherely")
    mod = importlib.import_module("validate_s2_polygons")
    csv_path = tmp_path / "polities_database.csv"
    gpkg_path = tmp_path / "polities_database.gpkg"
    if csv_rows is not None:
        _write_csv(csv_path, POLITY_FIELDS, csv_rows)
    if gpkg_records is not None:
        _write_gpkg(gpkg_path, gpkg_records)
    monkeypatch.setattr(mod, "POLITIES_CSV", str(csv_path))
    monkeypatch.setattr(mod, "POLITIES_GPKG", str(gpkg_path))
    monkeypatch.setattr(
        mod, "REGRESSION_PINS", {} if regression_pins is None else regression_pins
    )
    monkeypatch.setattr(
        mod, "UNREPAIRABLE", {} if unrepairable is None else unrepairable
    )
    monkeypatch.setattr(mod, "PIN_TOLERANCE", pin_tolerance)
    return mod


class TestValidateS2Polygons:
    def test_valid_polygons_and_empty_geometries_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        shapely_geom = pytest.importorskip("shapely.geometry")
        csv_rows = [
            _polity_row("AAA-1800-2025"),
            _polity_row("EMPTY-1800-2025"),
            _polity_row("NONE-1800-2025"),
        ]
        gpkg = [
            {"polity_code": "AAA-1800-2025", "geometry": _rect(0, 0, 1, 1)},
            {"polity_code": "EMPTY-1800-2025", "geometry": shapely_geom.Polygon()},
            {"polity_code": "NONE-1800-2025", "geometry": None},
        ]
        mod = _stage_s2_polygons(tmp_path, monkeypatch, csv_rows, gpkg)
        assert mod.main() == 0
        out = capsys.readouterr().out
        assert "s2 loads and measures: 1   s2 rejects: 0" in out
        assert "PASS: every published polygon is measurable on the sphere" in out

    def test_catches_s2_unmeasurable_live_and_dead_polygons(
        self, tmp_path, monkeypatch, capsys
    ):
        shapely_geom = pytest.importorskip("shapely.geometry")
        bowtie = shapely_geom.Polygon([(0, 0), (2, 2), (2, 0), (0, 2), (0, 0)])
        csv_rows = [
            _polity_row("LIVE-1800-2025", status="verified"),
            _polity_row("DEAD-1800-2025", status="retired"),
        ]
        gpkg = [
            {"polity_code": "LIVE-1800-2025", "geometry": bowtie},
            {"polity_code": "DEAD-1800-2025", "geometry": bowtie},
        ]
        mod = _stage_s2_polygons(tmp_path, monkeypatch, csv_rows, gpkg)
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "s2 cannot measure LIVE-1800-2025 (LIVE)" in out
        assert "s2 cannot measure DEAD-1800-2025 (dead)" in out

    def test_bidirectional_unrepairable_accepts_declared_and_rejects_repaired(
        self, tmp_path, monkeypatch, capsys
    ):
        shapely_geom = pytest.importorskip("shapely.geometry")
        bowtie = shapely_geom.Polygon([(0, 0), (2, 2), (2, 0), (0, 2), (0, 0)])
        csv_rows = [
            _polity_row("BAD-1800-2025"),
            _polity_row("OK-1800-2025"),
        ]
        gpkg = [
            {"polity_code": "BAD-1800-2025", "geometry": bowtie},
            {"polity_code": "OK-1800-2025", "geometry": _rect(5, 5, 6, 6)},
        ]
        mod_ok = _stage_s2_polygons(
            tmp_path / "ok",
            monkeypatch,
            csv_rows,
            gpkg,
            unrepairable={"BAD-1800-2025": "documented source defect"},
        )
        assert mod_ok.main() == 0
        assert "PASS:" in capsys.readouterr().out

        mod_stale = _stage_s2_polygons(
            tmp_path / "stale",
            monkeypatch,
            csv_rows,
            gpkg,
            unrepairable={
                "BAD-1800-2025": "documented source defect",
                "OK-1800-2025": "already repaired",
            },
        )
        assert mod_stale.main() == 1
        assert "OK-1800-2025 is listed in UNREPAIRABLE but s2 measures it fine now" in capsys.readouterr().out

    def test_regression_pin_passes_within_tolerance(
        self, tmp_path, monkeypatch, capsys
    ):
        r2 = importlib.import_module("repair_s2_polygons")
        poly = _rect(0, 0, 1, 1)
        expected = r2.geodesic_area_km2(poly)
        mod = _stage_s2_polygons(
            tmp_path,
            monkeypatch,
            [_polity_row("PIN-1800-2025")],
            [{"polity_code": "PIN-1800-2025", "geometry": poly}],
            regression_pins={"PIN-1800-2025": expected * 1.01},
        )
        assert mod.main() == 0
        out = capsys.readouterr().out
        assert "pin PIN-1800-2025" in out
        assert " ok" in out

    def test_regression_pin_fails_when_area_drifts_beyond_tolerance(
        self, tmp_path, monkeypatch, capsys
    ):
        r2 = importlib.import_module("repair_s2_polygons")
        poly = _rect(0, 0, 1, 1)
        expected = r2.geodesic_area_km2(poly) * 1.25
        mod = _stage_s2_polygons(
            tmp_path,
            monkeypatch,
            [_polity_row("PIN-1800-2025")],
            [{"polity_code": "PIN-1800-2025", "geometry": poly}],
            regression_pins={"PIN-1800-2025": expected},
        )
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "OFF" in out
        assert "regression pin PIN-1800-2025 measures" in out

    def test_regression_pin_fails_when_polity_vanishes_from_gpkg(
        self, tmp_path, monkeypatch, capsys
    ):
        mod = _stage_s2_polygons(
            tmp_path,
            monkeypatch,
            [_polity_row("OTHER-1800-2025")],
            [{"polity_code": "OTHER-1800-2025", "geometry": _rect(0, 0, 1, 1)}],
            regression_pins={"GONE-1800-2025": 10000.0},
        )
        assert mod.main() == 1
        assert "regression pin GONE-1800-2025 has vanished from the GeoPackage" in capsys.readouterr().out

    def test_regression_pin_fails_when_geometry_dropped_to_empty(
        self, tmp_path, monkeypatch, capsys
    ):
        mod = _stage_s2_polygons(
            tmp_path,
            monkeypatch,
            [_polity_row("PIN-1800-2025"), _polity_row("OK-1800-2025")],
            [
                {"polity_code": "PIN-1800-2025", "geometry": None},
                {"polity_code": "OK-1800-2025", "geometry": _rect(0, 0, 1, 1)},
            ],
            regression_pins={"PIN-1800-2025": 10000.0},
        )
        assert mod.main() == 1
        assert "regression pin PIN-1800-2025 no longer yields a geodesic area" in capsys.readouterr().out

    def test_zero_or_non_finite_geodesic_area_flagged_as_failure(
        self, tmp_path, monkeypatch, capsys
    ):
        r2 = importlib.import_module("repair_s2_polygons")
        mod = _stage_s2_polygons(
            tmp_path,
            monkeypatch,
            [_polity_row("ZERO-1800-2025")],
            [{"polity_code": "ZERO-1800-2025", "geometry": _rect(0, 0, 1, 1)}],
        )
        monkeypatch.setattr(r2, "geodesic_area_km2", lambda _geom: 0.0)
        assert mod.main() == 1
        assert "geodesic area is 0.0" in capsys.readouterr().out

    def test_missing_gpkg_or_csv_returns_exit_code_2(
        self, tmp_path, monkeypatch, capsys
    ):
        mod_nogpkg = _stage_s2_polygons(tmp_path / "nogpkg", monkeypatch, [], None)
        assert mod_nogpkg.main() == 2
        assert "missing" in capsys.readouterr().out

        mod_nocsv = _stage_s2_polygons(
            tmp_path / "nocsv",
            monkeypatch,
            None,
            [{"polity_code": "AAA-1800-2025", "geometry": _rect(0, 0, 1, 1)}],
        )
        assert mod_nocsv.main() == 2
        assert "missing" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# 3. scripts/validate_spherical_edges.py
# ---------------------------------------------------------------------------


def _stage_spherical_edges(
    tmp_path: Path,
    monkeypatch,
    gpkg_records: list[dict] | None,
    *,
    known_answer: tuple = (),
    argv: list[str] | None = None,
):
    mod = importlib.import_module("validate_spherical_edges")
    gpkg_path = tmp_path / "polities_database.gpkg"
    if gpkg_records is not None:
        _write_gpkg(gpkg_path, gpkg_records)
    monkeypatch.setattr(mod, "POLITIES_GPKG", str(gpkg_path))
    monkeypatch.setattr(mod, "KNOWN_ANSWER_PARALLELS", known_answer)
    monkeypatch.setattr(
        sys, "argv", ["validate_spherical_edges.py"] + (argv or [])
    )
    return mod


class TestValidateSphericalEdges:
    def test_densified_parallel_border_passes_general_and_known_answer(
        self, tmp_path, monkeypatch, capsys
    ):
        usa_poly = _densified_rect(-120.0, 46.0, -96.0, 49.0, step=0.25)
        mod = _stage_spherical_edges(
            tmp_path,
            monkeypatch,
            [
                {
                    "polity_code": "USA-1959-2025",
                    "polygon_source": "cshapes-2.0",
                    "geometry": usa_poly,
                }
            ],
            known_answer=(
                ("USA-1959-2025", 49.0, (-123.0, -95.0), 49.25, "the 49th parallel"),
            ),
        )
        assert mod.main() == 0
        out = capsys.readouterr().out
        assert "edges whose great circle strays further than that: 0" in out
        assert "ok           USA-1959-2025" in out
        assert "PASS:" in out

    def test_sparse_long_parallel_chord_fails_general_and_known_answer(
        self, tmp_path, monkeypatch, capsys
    ):
        sparse_usa = _rect(-122.0, 46.0, -96.0, 49.0)
        mod = _stage_spherical_edges(
            tmp_path,
            monkeypatch,
            [
                {
                    "polity_code": "USA-1959-2025",
                    "polygon_source": "cshapes-2.0",
                    "geometry": sparse_usa,
                }
            ],
            known_answer=(
                ("USA-1959-2025", 49.0, (-123.0, -95.0), 49.25, "the 49th parallel"),
            ),
        )
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "LEAVES LINE  USA-1959-2025" in out
        assert "distinct border edges behind them:" in out
        assert "FAIL: 2 problem(s)" in out

    def test_general_arm_deduplicates_shared_border_edge_across_neighbours(
        self, tmp_path, monkeypatch, capsys
    ):
        shapely_geom = pytest.importorskip("shapely.geometry")
        # Two neighbours sharing ONLY the single sparse 49th-parallel edge (-115,49)->(-100,49);
        # their other horizontal edges are densified so ONLY the shared edge fails.
        n = 60
        south_bot = [(-115.0 + 15.0 * i / n, 46.0) for i in range(n + 1)]
        south = shapely_geom.Polygon(south_bot + [(-100.0, 49.0), (-115.0, 49.0), south_bot[0]])
        north_top = [(-100.0 - 15.0 * i / n, 52.0) for i in range(n + 1)]
        north = shapely_geom.Polygon([(-115.0, 49.0), (-100.0, 49.0)] + north_top + [(-115.0, 49.0)])

        mod = _stage_spherical_edges(
            tmp_path,
            monkeypatch,
            [
                {"polity_code": "SOUTH-1900-2025", "polygon_source": "src", "geometry": south},
                {"polity_code": "NORTH-1900-2025", "polygon_source": "src", "geometry": north},
            ],
            known_answer=(),
        )
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "1 distinct edge(s), on 2 polity period(s)" in out

    def test_general_arm_scans_interior_holes_and_multipolygons(
        self, tmp_path, monkeypatch, capsys
    ):
        shapely_geom = pytest.importorskip("shapely.geometry")
        outer = _densified_rect(-20.0, 40.0, 20.0, 50.0, step=0.25)
        sparse_hole = [(-10.0, 44.0), (10.0, 44.0), (10.0, 46.0), (-10.0, 46.0), (-10.0, 44.0)]
        with_hole = shapely_geom.Polygon(outer.exterior.coords, [sparse_hole])
        multi = shapely_geom.MultiPolygon(
            [_densified_rect(25.0, 40.0, 30.0, 45.0, step=0.25), _rect(35.0, 45.0, 55.0, 48.0)]
        )
        mod = _stage_spherical_edges(
            tmp_path,
            monkeypatch,
            [
                {"polity_code": "HOLE-1900-2025", "polygon_source": "src", "geometry": with_hole},
                {"polity_code": "MULT-1900-2025", "polygon_source": "src", "geometry": multi},
            ],
            known_answer=(),
        )
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "HOLE-1900-2025" in out
        assert "MULT-1900-2025" in out

    def test_known_answer_fails_on_missing_polity_code(
        self, tmp_path, monkeypatch, capsys
    ):
        mod = _stage_spherical_edges(
            tmp_path,
            monkeypatch,
            [{"polity_code": "OTHER-1900-2025", "polygon_source": "src", "geometry": _densified_rect(0, 0, 1, 1)}],
            known_answer=(
                ("MISSING-1900-2025", 49.0, (-123.0, -95.0), 49.25, "the 49th parallel"),
            ),
        )
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "MISSING  MISSING-1900-2025" in out
        assert "not in the database" in out

    def test_known_answer_fails_on_inert_polity_with_no_edges_on_parallel(
        self, tmp_path, monkeypatch, capsys
    ):
        mod = _stage_spherical_edges(
            tmp_path,
            monkeypatch,
            [{"polity_code": "FAR-1900-2025", "polygon_source": "src", "geometry": _densified_rect(0, 10, 2, 12)}],
            known_answer=(
                ("FAR-1900-2025", 49.0, (-123.0, -95.0), 49.25, "the 49th parallel"),
            ),
        )
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "NO EDGES FAR-1900-2025" in out
        assert "inert" in out

    def test_southern_hemisphere_parallel_bulge_reports_min_lat(
        self, tmp_path, monkeypatch, capsys
    ):
        sparse_south = _rect(120.0, -35.0, 145.0, -32.0)
        mod = _stage_spherical_edges(
            tmp_path,
            monkeypatch,
            [{"polity_code": "AUS-1901-2025", "polygon_source": "src", "geometry": sparse_south}],
            known_answer=(
                ("AUS-1901-2025", -35.0, (118.0, 147.0), -35.25, "southern parallel"),
            ),
        )
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "LEAVES LINE  AUS-1901-2025" in out
        assert "past the -35.25 cell row" in out

    def test_custom_tolerance_cli_flag_controls_threshold(
        self, tmp_path, monkeypatch, capsys
    ):
        # 4-degree edge at lat 45 has ~0.017 deg bulge: fails at 0.001, passes at 0.05
        poly = _rect(0.0, 44.0, 4.0, 45.0)
        mod_strict = _stage_spherical_edges(
            tmp_path / "strict",
            monkeypatch,
            [{"polity_code": "MID-1900-2025", "polygon_source": "src", "geometry": poly}],
            argv=["--tolerance", "0.001"],
        )
        assert mod_strict.main() == 1
        assert "FAIL:" in capsys.readouterr().out

        mod_loose = _stage_spherical_edges(
            tmp_path / "loose",
            monkeypatch,
            [{"polity_code": "MID-1900-2025", "polygon_source": "src", "geometry": poly}],
            argv=["--tolerance", "0.05"],
        )
        assert mod_loose.main() == 0
        assert "PASS:" in capsys.readouterr().out

    def test_missing_gpkg_returns_exit_code_2(
        self, tmp_path, monkeypatch, capsys
    ):
        mod = _stage_spherical_edges(tmp_path, monkeypatch, None)
        assert mod.main() == 2
        assert "missing" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# 4. scripts/validate_simplification_loss.py
# ---------------------------------------------------------------------------

SIMP_INDEX_FIELDS = ["source", "feature_id", "area_km2"]


def _stage_simplification_loss(
    tmp_path: Path,
    monkeypatch,
    gpkg_records: list[dict] | None,
    index_rows: list[dict] | None,
    *,
    argv: list[str] | None = None,
):
    mod = importlib.import_module("validate_simplification_loss")
    gpkg_path = tmp_path / "polities_database.gpkg"
    index_path = tmp_path / "polygon_feature_index.csv"
    if gpkg_records is not None:
        _write_gpkg(gpkg_path, gpkg_records)
    if index_rows is not None:
        _write_csv(index_path, SIMP_INDEX_FIELDS, index_rows)
    monkeypatch.setattr(mod, "GPKG", str(gpkg_path))
    monkeypatch.setattr(mod, "INDEX", str(index_path))
    monkeypatch.setattr(
        sys, "argv", ["validate_simplification_loss.py"] + (argv or [])
    )
    return mod


class TestValidateSimplificationLoss:
    def test_shipped_polygons_within_five_percent_of_source_index_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        poly = _rect(0, 0, 1, 1)
        km2 = _cea_km2(poly)
        gpkg = [
            {
                "polity_code": "AAA-1800-2025",
                "polygon_source": "gadm-4.1-adm0",
                "polygon_feature_id": "AAA",
                "geometry": poly,
            }
        ]
        index = [
            {"source": "gadm-4.1-adm0", "feature_id": "AAA", "area_km2": f"{km2 * 1.02:.2f}"}
        ]
        mod = _stage_simplification_loss(tmp_path, monkeypatch, gpkg, index)
        assert mod.main() == 0
        out = capsys.readouterr().out
        assert "1 shipped polygon(s) compared against their source area; 0 not present" in out
        assert "PASS:" in out

    def test_catches_area_loss_and_gain_beyond_tolerance(
        self, tmp_path, monkeypatch, capsys
    ):
        poly = _rect(0, 0, 1, 1)
        km2 = _cea_km2(poly)
        gpkg = [
            {"polity_code": "LOST-1800-2025", "polygon_source": "src", "polygon_feature_id": "1", "geometry": poly},
            {"polity_code": "GAIN-1800-2025", "polygon_source": "src", "polygon_feature_id": "2", "geometry": poly},
        ]
        index = [
            {"source": "src", "feature_id": "1", "area_km2": f"{km2 / 0.80:.2f}"},  # -20% loss
            {"source": "src", "feature_id": "2", "area_km2": f"{km2 / 1.15:.2f}"},  # +15% gain
        ]
        mod = _stage_simplification_loss(tmp_path, monkeypatch, gpkg, index)
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "FAIL: 2 polygon(s) moved more than the tolerance" in out
        assert "LOST-1800-2025" in out
        assert "GAIN-1800-2025" in out

    def test_closest_candidate_selected_for_multi_step_temporal_feature(
        self, tmp_path, monkeypatch, capsys
    ):
        poly = _rect(0, 0, 1, 1)
        km2 = _cea_km2(poly)
        gpkg = [
            {"polity_code": "TMP-1900-1950", "polygon_source": "cshapes-2.0", "polygon_feature_id": "100", "geometry": poly}
        ]
        index = [
            {"source": "cshapes-2.0", "feature_id": "100", "area_km2": f"{km2 * 0.5:.1f}"},
            {"source": "cshapes-2.0", "feature_id": "100", "area_km2": f"{km2 * 1.01:.1f}"},
            {"source": "cshapes-2.0", "feature_id": "100", "area_km2": f"{km2 * 2.0:.1f}"},
        ]
        mod = _stage_simplification_loss(tmp_path, monkeypatch, gpkg, index)
        assert mod.main() == 0
        assert "PASS:" in capsys.readouterr().out

    def test_float_dot_zero_feature_id_normalization_matches_int_index(
        self, tmp_path, monkeypatch, capsys
    ):
        poly = _rect(0, 0, 1, 1)
        km2 = _cea_km2(poly)
        gpkg = [
            {"polity_code": "RUS-1991-2014", "polygon_source": "cshapes-2.0", "polygon_feature_id": "365.0", "geometry": poly}
        ]
        index = [
            {"source": "cshapes-2.0", "feature_id": "365", "area_km2": f"{km2:.2f}"}
        ]
        mod = _stage_simplification_loss(tmp_path, monkeypatch, gpkg, index)
        assert mod.main() == 0
        assert "PASS:" in capsys.readouterr().out

    def test_microstate_index_rounding_allowance_prevents_false_alarm(
        self, tmp_path, monkeypatch, capsys
    ):
        # Tiny square measuring ~0.53 km2: recorded as 0.5 in index (+6% raw > 5%,
        # but allowed = 0.05 + 0.05/0.5 = 15% -> PASS). At 0.35 recorded (+51%) -> FAIL.
        tiny = _rect(0.0, 0.0, 0.00655, 0.00655)
        km2 = _cea_km2(tiny)
        assert 0.52 < km2 < 0.54
        gpkg = [
            {"polity_code": "VAT-1929-2025", "polygon_source": "gadm", "polygon_feature_id": "VAT", "geometry": tiny}
        ]
        mod_ok = _stage_simplification_loss(
            tmp_path / "ok",
            monkeypatch,
            gpkg,
            [{"source": "gadm", "feature_id": "VAT", "area_km2": "0.5"}],
        )
        assert mod_ok.main() == 0
        assert "PASS:" in capsys.readouterr().out

        mod_fail = _stage_simplification_loss(
            tmp_path / "fail",
            monkeypatch,
            gpkg,
            [{"source": "gadm", "feature_id": "VAT", "area_km2": "0.35"}],
        )
        assert mod_fail.main() == 1
        assert "VAT-1929-2025" in capsys.readouterr().out

    def test_catches_unreferenced_shipped_polygon_absent_from_index(
        self, tmp_path, monkeypatch, capsys
    ):
        poly = _rect(0, 0, 1, 1)
        km2 = _cea_km2(poly)
        gpkg = [
            {"polity_code": "OK-1800-2025", "polygon_source": "src", "polygon_feature_id": "1", "geometry": poly},
            {"polity_code": "MISS-1800-2025", "polygon_source": "src", "polygon_feature_id": "999", "geometry": poly},
        ]
        index = [{"source": "src", "feature_id": "1", "area_km2": f"{km2:.2f}"}]
        mod = _stage_simplification_loss(tmp_path, monkeypatch, gpkg, index)
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "1 shipped polygon(s) have no entry in data/final/polygon_feature_index.csv" in out
        assert "MISS-1800-2025" in out

    def test_zero_only_source_area_flags_large_shipped_and_skips_sub_rounding(
        self, tmp_path, monkeypatch, capsys
    ):
        big = _rect(0, 0, 1, 1)
        tiny = _rect(0, 0, 0.001, 0.001)  # ~0.012 km2 <= 0.05 INDEX_ROUNDING_KM2
        assert _cea_km2(tiny) < 0.05
        index = [
            {"source": "src", "feature_id": "ZERO_BIG", "area_km2": "0.0"},
            {"source": "src", "feature_id": "ZERO_TINY", "area_km2": "0.0"},
        ]
        mod_tiny = _stage_simplification_loss(
            tmp_path / "tiny",
            monkeypatch,
            [{"polity_code": "TINY-1800-2025", "polygon_source": "src", "polygon_feature_id": "ZERO_TINY", "geometry": tiny}],
            index,
        )
        assert mod_tiny.main() == 0

        mod_big = _stage_simplification_loss(
            tmp_path / "big",
            monkeypatch,
            [{"polity_code": "BIG-1800-2025", "polygon_source": "src", "polygon_feature_id": "ZERO_BIG", "geometry": big}],
            index,
        )
        assert mod_big.main() == 1
        assert "BIG-1800-2025" in capsys.readouterr().out

    def test_custom_tolerance_flag_overrides_default(
        self, tmp_path, monkeypatch, capsys
    ):
        poly = _rect(0, 0, 1, 1)
        km2 = _cea_km2(poly)
        gpkg = [{"polity_code": "AAA-1800-2025", "polygon_source": "src", "polygon_feature_id": "1", "geometry": poly}]
        index = [{"source": "src", "feature_id": "1", "area_km2": f"{km2 * 1.03:.2f}"}]

        mod_def = _stage_simplification_loss(tmp_path / "def", monkeypatch, gpkg, index)
        assert mod_def.main() == 0

        mod_tight = _stage_simplification_loss(
            tmp_path / "tight", monkeypatch, gpkg, index, argv=["--tolerance", "0.01"]
        )
        assert mod_tight.main() == 1
        assert "AAA-1800-2025" in capsys.readouterr().out

    def test_missing_gpkg_or_empty_index_returns_exit_code_1(
        self, tmp_path, monkeypatch, capsys
    ):
        mod_nogpkg = _stage_simplification_loss(
            tmp_path / "nogpkg",
            monkeypatch,
            None,
            [{"source": "src", "feature_id": "1", "area_km2": "100"}],
        )
        assert mod_nogpkg.main() == 1
        assert "missing" in capsys.readouterr().out

        mod_noidx = _stage_simplification_loss(
            tmp_path / "noidx",
            monkeypatch,
            [{"polity_code": "AAA-1800-2025", "polygon_source": "src", "polygon_feature_id": "1", "geometry": _rect(0, 0, 1, 1)}],
            [],
        )
        assert mod_noidx.main() == 1
        assert "missing or carries no areas" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# 5. scripts/validate_schema_contract.py
# ---------------------------------------------------------------------------

SYNTH_POL_COLS = ["polity_code", "polity_name", "start_year", "end_year"]
SYNTH_AUX_COLS = ["member_code", "container_code"]
SYNTH_MANIFEST_KEYS = ["_comment", "counts", "polities_schema"]
SYNTH_GPKG_EXTRA = ["computed_polygon_area_km2"]


def _write_sqlite_gpkg(
    path: Path,
    *,
    table_name: str = "polities",
    columns: list[str] | None = None,
    include_contents_row: bool = True,
    system_cols: tuple[str, ...] = ("fid", "geom"),
) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    con = sqlite3.connect(str(path))
    try:
        con.execute(
            "CREATE TABLE gpkg_contents (table_name TEXT, data_type TEXT)"
        )
        if include_contents_row:
            con.execute(
                "INSERT INTO gpkg_contents (table_name, data_type) VALUES (?, 'features')",
                (table_name,),
            )
            col_defs = [f'"{c}" TEXT' for c in (*system_cols, *(columns or []))]
            con.execute(f'CREATE TABLE "{table_name}" ({", ".join(col_defs)})')
        con.commit()
    finally:
        con.close()
    return path


def _stage_schema_contract(
    tmp_path: Path,
    monkeypatch,
    *,
    csv_files: dict[str, list[str] | None] | None = None,
    manifest_obj: object = "DEFAULT",
    manifest_raw: str | None = None,
    gpkg_cols: list[str] | None = None,
    gpkg_mode: str = "valid",
    gpkg_system_cols: tuple[str, ...] = ("fid", "geom"),
    version: int = 3,
    cols_at_version: dict[int, int] | None = None,
):
    mod = importlib.import_module("validate_schema_contract")
    contract = {
        "data/final/polities_database.csv": list(SYNTH_POL_COLS),
        "data/final/polity_containment.csv": list(SYNTH_AUX_COLS),
    }
    actual_csvs = (
        {k: list(v) for k, v in contract.items()}
        if csv_files is None
        else csv_files
    )
    for rel, cols in actual_csvs.items():
        if cols is not None:
            _write_csv(tmp_path / rel, cols, [])

    mpath = tmp_path / "data/final/polities_manifest.json"
    if manifest_raw is not None:
        _write_text(mpath, manifest_raw)
    elif manifest_obj == "DEFAULT":
        default_man = {
            "_comment": "synthetic",
            "counts": {},
            "polities_schema": {
                "version": version,
                "csv_columns": list(SYNTH_POL_COLS),
                "gpkg_extra_fields": list(SYNTH_GPKG_EXTRA),
            },
        }
        _write_text(mpath, json.dumps(default_man))
    elif manifest_obj is not None:
        _write_text(mpath, json.dumps(manifest_obj))

    gpkg_path = tmp_path / "data/final/polities_database.gpkg"
    if gpkg_mode == "valid":
        _write_sqlite_gpkg(
            gpkg_path,
            columns=(SYNTH_POL_COLS + SYNTH_GPKG_EXTRA) if gpkg_cols is None else gpkg_cols,
            include_contents_row=True,
            system_cols=gpkg_system_cols,
        )
    elif gpkg_mode == "no_layer":
        _write_sqlite_gpkg(gpkg_path, include_contents_row=False)
    elif gpkg_mode == "corrupt":
        _write_text(gpkg_path, "not a sqlite database")
    elif gpkg_mode == "missing":
        pass

    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "CSV_CONTRACT", contract)
    monkeypatch.setattr(mod, "MANIFEST_KEYS", list(SYNTH_MANIFEST_KEYS))
    monkeypatch.setattr(mod, "POLITIES_SCHEMA_VERSION", version)
    monkeypatch.setattr(
        mod,
        "POLITIES_CSV_COLUMNS_AT_VERSION",
        {version: len(SYNTH_POL_COLS)} if cols_at_version is None else cols_at_version,
    )
    monkeypatch.setattr(mod, "GPKG_EXTRA_FIELDS", list(SYNTH_GPKG_EXTRA))
    return mod


class TestValidateSchemaContract:
    def test_matching_csv_manifest_and_gpkg_contract_passes(
        self, tmp_path, monkeypatch, capsys
    ):
        mod = _stage_schema_contract(tmp_path, monkeypatch)
        assert mod.main() == 0
        out = capsys.readouterr().out
        assert "tables with a pinned column list: 5" in out
        assert "PASS: every table's columns match the pinned contract" in out

    def test_catches_missing_added_and_reordered_csv_columns(
        self, tmp_path, monkeypatch, capsys
    ):
        mod_miss = _stage_schema_contract(
            tmp_path / "miss",
            monkeypatch,
            csv_files={
                "data/final/polities_database.csv": SYNTH_POL_COLS[:-1],
                "data/final/polity_containment.csv": SYNTH_AUX_COLS,
            },
        )
        assert mod_miss.main() == 1
        assert "GONE: ['end_year']" in capsys.readouterr().out

        mod_add = _stage_schema_contract(
            tmp_path / "add",
            monkeypatch,
            csv_files={
                "data/final/polities_database.csv": SYNTH_POL_COLS,
                "data/final/polity_containment.csv": SYNTH_AUX_COLS + ["relation_role"],
            },
        )
        assert mod_add.main() == 1
        assert "NEW: ['relation_role']" in capsys.readouterr().out

        mod_reord = _stage_schema_contract(
            tmp_path / "reord",
            monkeypatch,
            csv_files={
                "data/final/polities_database.csv": SYNTH_POL_COLS,
                "data/final/polity_containment.csv": list(reversed(SYNTH_AUX_COLS)),
            },
        )
        assert mod_reord.main() == 1
        assert "columns REORDERED" in capsys.readouterr().out

    def test_catches_missing_csv_file(self, tmp_path, monkeypatch, capsys):
        mod = _stage_schema_contract(
            tmp_path,
            monkeypatch,
            csv_files={
                "data/final/polities_database.csv": SYNTH_POL_COLS,
                "data/final/polity_containment.csv": None,
            },
        )
        assert mod.main() == 1
        assert "data/final/polity_containment.csv: missing" in capsys.readouterr().out

    def test_catches_manifest_missing_unreadable_non_dict_and_key_drift(
        self, tmp_path, monkeypatch, capsys
    ):
        mod_miss = _stage_schema_contract(tmp_path / "miss", monkeypatch, manifest_obj=None)
        assert mod_miss.main() == 1
        assert "polities_manifest.json: missing" in capsys.readouterr().out

        mod_bad = _stage_schema_contract(tmp_path / "bad", monkeypatch, manifest_raw="{not json")
        assert mod_bad.main() == 1
        assert "unreadable" in capsys.readouterr().out

        mod_list = _stage_schema_contract(tmp_path / "list", monkeypatch, manifest_obj=["not", "dict"])
        assert mod_list.main() == 1
        assert "expected a JSON object, got list" in capsys.readouterr().out

        mod_keys = _stage_schema_contract(
            tmp_path / "keys",
            monkeypatch,
            manifest_obj={
                "_comment": "ok",
                "unexpected_key": 1,
                "polities_schema": {
                    "version": 3,
                    "csv_columns": SYNTH_POL_COLS,
                    "gpkg_extra_fields": SYNTH_GPKG_EXTRA,
                },
            },
        )
        assert mod_keys.main() == 1
        out = capsys.readouterr().out
        assert "GONE: ['counts']" in out
        assert "NEW: ['unexpected_key']" in out

    def test_catches_polities_schema_version_columns_and_gpkg_extra_drift(
        self, tmp_path, monkeypatch, capsys
    ):
        mod_ver = _stage_schema_contract(
            tmp_path / "ver",
            monkeypatch,
            manifest_obj={
                "_comment": "ok",
                "counts": {},
                "polities_schema": {
                    "version": 2,
                    "csv_columns": SYNTH_POL_COLS,
                    "gpkg_extra_fields": SYNTH_GPKG_EXTRA,
                },
            },
        )
        assert mod_ver.main() == 1
        assert "polities_schema.version is 2, this gate pins 3" in capsys.readouterr().out

        mod_cols = _stage_schema_contract(
            tmp_path / "cols",
            monkeypatch,
            manifest_obj={
                "_comment": "ok",
                "counts": {},
                "polities_schema": {
                    "version": 3,
                    "csv_columns": SYNTH_POL_COLS[:-1],
                    "gpkg_extra_fields": ["wrong_field"],
                },
            },
        )
        assert mod_cols.main() == 1
        out = capsys.readouterr().out
        assert "polities_schema.csv_columns differs" in out
        assert "polities_schema.gpkg_extra_fields differs" in out

        mod_nosch = _stage_schema_contract(
            tmp_path / "nosch",
            monkeypatch,
            manifest_obj={"_comment": "ok", "counts": {}, "polities_schema": None},
        )
        assert mod_nosch.main() == 1
        assert "`polities_schema` missing" in capsys.readouterr().out

    def test_catches_version_column_count_table_mismatch(
        self, tmp_path, monkeypatch, capsys
    ):
        mod = _stage_schema_contract(
            tmp_path, monkeypatch, cols_at_version={3: len(SYNTH_POL_COLS) + 1}
        )
        assert mod.main() == 1
        assert "columns moved without a version bump" in capsys.readouterr().out

    def test_catches_gpkg_missing_missing_layer_and_unreadable(
        self, tmp_path, monkeypatch, capsys
    ):
        mod_miss = _stage_schema_contract(tmp_path / "miss", monkeypatch, gpkg_mode="missing")
        assert mod_miss.main() == 1
        assert "polities_database.gpkg: missing" in capsys.readouterr().out

        mod_nolyr = _stage_schema_contract(tmp_path / "nolyr", monkeypatch, gpkg_mode="no_layer")
        assert mod_nolyr.main() == 1
        assert "no features layer in gpkg_contents" in capsys.readouterr().out

        mod_bad = _stage_schema_contract(tmp_path / "bad", monkeypatch, gpkg_mode="corrupt")
        assert mod_bad.main() == 1
        assert "polities_database.gpkg: unreadable" in capsys.readouterr().out

    def test_catches_gpkg_missing_extra_and_reordered_attribute_columns(
        self, tmp_path, monkeypatch, capsys
    ):
        mod_miss = _stage_schema_contract(
            tmp_path / "miss", monkeypatch, gpkg_cols=list(SYNTH_POL_COLS)
        )
        assert mod_miss.main() == 1
        assert "GONE: ['computed_polygon_area_km2']" in capsys.readouterr().out

        mod_extra = _stage_schema_contract(
            tmp_path / "extra",
            monkeypatch,
            gpkg_cols=SYNTH_POL_COLS + SYNTH_GPKG_EXTRA + ["rogue_col"],
        )
        assert mod_extra.main() == 1
        assert "NEW: ['rogue_col']" in capsys.readouterr().out

        mod_reord = _stage_schema_contract(
            tmp_path / "reord",
            monkeypatch,
            gpkg_cols=SYNTH_GPKG_EXTRA + SYNTH_POL_COLS,
        )
        assert mod_reord.main() == 1
        assert "attribute fields REORDERED" in capsys.readouterr().out

    def test_gpkg_ignores_fid_geom_geometry_system_columns(
        self, tmp_path, monkeypatch, capsys
    ):
        mod = _stage_schema_contract(
            tmp_path, monkeypatch, gpkg_system_cols=("fid", "geom", "geometry")
        )
        assert mod.main() == 0
        assert "PASS:" in capsys.readouterr().out

    def test_git_tracked_check_catches_uncommitted_contracted_csv(
        self, tmp_path, monkeypatch, capsys
    ):
        mod = _stage_schema_contract(tmp_path, monkeypatch)
        monkeypatch.setattr(
            subprocess,
            "run",
            lambda *a, **kw: SimpleNamespace(
                stdout="data/final/polities_database.csv\n"
            ),
        )
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "pinned but NOT COMMITTED" in out
        assert "data/final/polity_containment.csv" in out


# ---------------------------------------------------------------------------
# 6. scripts/validate_references.py
# ---------------------------------------------------------------------------

SYNTH_BUILDER_PY = """
CSV_COLUMN_TO_FM_KEY = {
    "polity_code": "polity_code",
    "polity_name": "polity_name",
    "start_year": "start_year",
    "end_year": "end_year",
    "wiki_status": "status",
    "iso3_code": "iso3",
    "cow_code": "cow",
    "predecessor": "predecessor",
    "successor": "successor",
    "polygon_source": "polygon_source",
    "polygon_status": "polygon_status",
}
"""


def _stage_references(
    tmp_path: Path,
    monkeypatch,
    csv_rows: list[dict],
    pages: dict[str, str],
    *,
    baseline_lines: list[str] | None = None,
):
    mod = importlib.import_module("validate_references")
    _write_text(tmp_path / "scripts/build_database.py", SYNTH_BUILDER_PY)
    csv_path = _write_csv(
        tmp_path / "data/final/polities_database.csv", POLITY_FIELDS, csv_rows
    )
    pol_dir = tmp_path / "wiki/polities"
    pol_dir.mkdir(parents=True, exist_ok=True)
    for fname, content in pages.items():
        _write_text(pol_dir / fname, content)
    baseline_path = tmp_path / "scripts/validate_references_baseline.txt"
    if baseline_lines is not None:
        _write_text(baseline_path, "\n".join(baseline_lines) + "\n")
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "POLITIES", str(pol_dir))
    monkeypatch.setattr(mod, "CSV_PATH", str(csv_path))
    monkeypatch.setattr(mod, "BASELINE", str(baseline_path))
    return mod


class TestValidateReferences:
    def test_valid_pages_symmetric_chains_and_descriptive_keys_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        csv_rows = [
            _polity_row("AAA-1800-1900", 1800, 1900, status="verified"),
            _polity_row("AAA-1900-2025", 1900, 2025, status="verified"),
        ]
        pages = {
            "aaa-1800-1900.md": (
                "---\n"
                "polity_code: AAA-1800-1900\n"
                "polity_name: Alpha (1800-1900)\n"
                "start_year: 1800\n"
                "end_year: 1900\n"
                "status: verified\n"
                "successor: [AAA-1900-2025]\n"
                "sources: [src-a]\n"
                "polygon_notes: clean\n"
                "---\n"
                "# Alpha (to 1900)\n"
                "Successor: [AAA-1900-2025](aaa-1900-2025.md)\n"
            ),
            "aaa-1900-2025.md": (
                "---\n"
                "polity_code: AAA-1900-2025\n"
                "polity_name: Alpha (from 1900)\n"
                "start_year: 1900\n"
                "end_year: 2025\n"
                "status: verified\n"
                "predecessor: [AAA-1800-1900]\n"
                "---\n"
                "# Alpha (1900-2025)\n"
                "Predecessor: [AAA-1800-1900](aaa-1800-1900.md)\n"
            ),
        }
        mod = _stage_references(tmp_path, monkeypatch, csv_rows, pages)
        assert mod.main([]) == 0
        out = capsys.readouterr().out
        assert "PASS: 0 bad frontmatter key(s)" in out
        assert "0 warning(s) ignored" in out

    def test_check_0_catches_malformed_and_non_mapping_yaml_frontmatter(
        self, tmp_path, monkeypatch, capsys
    ):
        csv_rows = [_polity_row("AAA-1800-2025"), _polity_row("BBB-1800-2025")]
        pages = {
            "aaa-1800-2025.md": "---\npolity_code: [unterminated\n---\n# Bad\n",
            "bbb-1800-2025.md": "---\n- just\n- a list\n---\n# List\n",
        }
        mod = _stage_references(tmp_path, monkeypatch, csv_rows, pages)
        assert mod.main([]) == 1
        out = capsys.readouterr().out
        assert "0. MALFORMED FRONTMATTER YAML: 2 page(s)" in out
        assert "invalid YAML frontmatter" in out
        assert "frontmatter must be a YAML mapping, got list" in out

    def test_check_1_distinguishes_csv_column_typos_from_unknown_keys(
        self, tmp_path, monkeypatch, capsys
    ):
        csv_rows = [_polity_row("AAA-1800-2025")]
        pages = {
            "aaa-1800-2025.md": (
                "---\n"
                "polity_code: AAA-1800-2025\n"
                "wiki_status: verified\n"
                "iso3_code: AAA\n"
                "mystery_field: 42\n"
                "---\n# Alpha\n"
            )
        }
        mod = _stage_references(tmp_path, monkeypatch, csv_rows, pages)
        assert mod.main([]) == 1
        out = capsys.readouterr().out
        assert "`wiki_status:` is a CSV column name; the builder reads `status:`" in out
        assert "`iso3_code:` is a CSV column name; the builder reads `iso3:`" in out
        assert "`mystery_field:` is read by nothing" in out

    def test_check_2_catches_dangling_chain_refs_and_honors_baseline_and_no_baseline(
        self, tmp_path, monkeypatch, capsys
    ):
        csv_rows = [_polity_row("CAN-1948-2025", 1948, 2025)]
        pages = {
            "can-1948-2025.md": (
                "---\n"
                "polity_code: CAN-1948-2025\n"
                "start_year: 1948\n"
                "end_year: 2025\n"
                "predecessor: [CAN-1866-1948]\n"
                "---\n# Canada\n"
            )
        }
        mod_fail = _stage_references(tmp_path / "fail", monkeypatch, csv_rows, pages)
        assert mod_fail.main([]) == 1
        assert "predecessor: CAN-1866-1948  (no such row)" in capsys.readouterr().out

        mod_base = _stage_references(
            tmp_path / "base",
            monkeypatch,
            csv_rows,
            pages,
            baseline_lines=["can-1948-2025 CAN-1866-1948"],
        )
        assert mod_base.main([]) == 0
        assert "1 baselined" in capsys.readouterr().out
        assert mod_base.main(["--no-baseline"]) == 1
        assert "CAN-1866-1948" in capsys.readouterr().out

    def test_check_3_asymmetry_and_frontmatter_dead_targets_warn_only(
        self, tmp_path, monkeypatch, capsys
    ):
        csv_rows = [
            _polity_row("AAA-1800-1900", 1800, 1900, status="verified"),
            _polity_row("AAA-1900-2025", 1900, 2025, status="verified"),
            _polity_row("OLD-1800-1900", 1800, 1900, status="retired"),
        ]
        pages = {
            "aaa-1800-1900.md": (
                "---\npolity_code: AAA-1800-1900\nstart_year: 1800\nend_year: 1900\n"
                "status: verified\nsuccessor: [AAA-1900-2025, OLD-1800-1900]\n---\n# A1\n"
            ),
            "aaa-1900-2025.md": (
                "---\npolity_code: AAA-1900-2025\nstart_year: 1900\nend_year: 2025\n"
                "status: verified\n---\n# A2\n"
            ),
            "old-1800-1900.md": (
                "---\npolity_code: OLD-1800-1900\nstart_year: 1800\nend_year: 1900\n"
                "status: retired\n---\n# Old\n"
            ),
        }
        mod = _stage_references(tmp_path, monkeypatch, csv_rows, pages)
        assert mod.main(["--warnings"]) == 0
        out = capsys.readouterr().out
        assert "PASS:" in out
        assert "does not list it as predecessor" in out
        assert "successor: OLD-1800-1900 is retired" in out

    def test_check_4_catches_broken_links_and_asserted_subunit_codes_ignoring_fences_and_banners(
        self, tmp_path, monkeypatch, capsys
    ):
        csv_rows = [
            _polity_row("AAA-1800-2025", 1800, 2025, status="verified"),
            _polity_row("RET-1800-2025", 1800, 2025, status="retired"),
        ]
        pages = {
            "aaa-1800-2025.md": (
                "---\npolity_code: AAA-1800-2025\nstart_year: 1800\nend_year: 2025\n"
                "status: verified\n---\n# Alpha\n"
                "Successor: COL-CAU-1886-2025\n"
                "See [missing](no-such-page.md).\n"
                "A bare prose mention ZZZ-1800-1900 is warning only.\n"
                "```markdown\n"
                "Successor: FENCED-1800-1900\n"
                "[ignored](fenced-missing.md)\n"
                "```\n"
            ),
            "ret-1800-2025.md": (
                "---\npolity_code: RET-1800-2025\nstart_year: 1800\nend_year: 2025\n"
                "status: retired\nredirect: GHOST-1800-2025\n---\n# Retired\n"
                "Successor: GHOST-1800-2025\n"
            ),
        }
        mod = _stage_references(tmp_path, monkeypatch, csv_rows, pages)
        assert mod.main([]) == 1
        out = capsys.readouterr().out
        assert "COL-CAU-1886-2025 does not exist" in out
        assert "link to no-such-page.md, which is not in wiki/polities/" in out
        assert "FENCED-1800-1900" not in out
        assert "fenced-missing.md" not in out
        assert "GHOST-1800-2025" not in out  # exempted as dead-page redirect banner

    def test_check_4b_catches_live_links_into_dead_rows_unless_history_marker_present(
        self, tmp_path, monkeypatch, capsys
    ):
        csv_rows = [
            _polity_row("LIVE-1800-2025", 1800, 2025, status="verified"),
            _polity_row("OK-1800-2025", 1800, 2025, status="verified"),
            _polity_row("DEAD-1800-1900", 1800, 1900, status="superseded"),
        ]
        pages = {
            "live-1800-2025.md": (
                "---\npolity_code: LIVE-1800-2025\nstart_year: 1800\nend_year: 2025\n"
                "status: verified\n---\n# Live\n"
                "See [Dead](dead-1800-1900.md).\n"
                "Predecessor: DEAD-1800-1900\n"
            ),
            "ok-1800-2025.md": (
                "---\npolity_code: OK-1800-2025\nstart_year: 1800\nend_year: 2025\n"
                "status: verified\n---\n# Ok\n"
                "Replaced the superseded [Dead](dead-1800-1900.md).\n"
                "Predecessor: DEAD-1800-1900 (formerly active)\n"
            ),
            "dead-1800-1900.md": (
                "---\npolity_code: DEAD-1800-1900\nstart_year: 1800\nend_year: 1900\n"
                "status: superseded\n---\n# Dead\n"
            ),
        }
        mod = _stage_references(tmp_path, monkeypatch, csv_rows, pages)
        assert mod.main([]) == 1
        out = capsys.readouterr().out
        assert "LIVE LINKS INTO DEAD ROWS: 2" in out
        assert "live-1800-2025" in out
        assert "ok-1800-2025" not in out

    def test_check_5_title_and_polity_name_period_claims_and_exclusive_end_year(
        self, tmp_path, monkeypatch, capsys
    ):
        csv_rows = [
            _polity_row("OK1-1800-1900", 1800, 1900),
            _polity_row("OK2-1800-1900", 1800, 1900),
            _polity_row("BAD-1800-2025", 1800, 2025),
        ]
        pages = {
            # Both end_year (1900) and end_year - 1 (1899) are accepted; banner skipped.
            "ok1-1800-1900.md": (
                "---\npolity_code: OK1-1800-1900\npolity_name: Ok1 (1800-1899)\n"
                "start_year: 1800\nend_year: 1900\n---\n# Ok1 (to 1900) (SUPERSEDED)\n"
            ),
            "ok2-1800-1900.md": (
                "---\npolity_code: OK2-1800-1900\npolity_name: Ok2 (from 1800)\n"
                "start_year: 1800\nend_year: 1900\n---\n# Ok2 (to 1899)\n"
            ),
            "bad-1800-2025.md": (
                "---\npolity_code: BAD-1800-2025\npolity_name: Bad (1820-2025)\n"
                "start_year: 1800\nend_year: 2025\n---\n# Bad (to 1889)\n"
            ),
        }
        mod = _stage_references(tmp_path, monkeypatch, csv_rows, pages)
        assert mod.main([]) == 1
        out = capsys.readouterr().out
        assert "5. TITLE PERIODS: 2 claimed period(s)" in out
        assert "title claims (to 1889), but the row is 1800-2025" in out
        assert "polity_name claims (1820-2025), but the row is 1800-2025" in out
        assert "ok1-1800-1900" not in out
        assert "ok2-1800-1900" not in out

    def test_check_6_reports_stale_baseline_lines_as_warnings_not_failures(
        self, tmp_path, monkeypatch, capsys
    ):
        csv_rows = [_polity_row("AAA-1800-2025", 1800, 2025)]
        pages = {
            "aaa-1800-2025.md": (
                "---\npolity_code: AAA-1800-2025\nstart_year: 1800\nend_year: 2025\n---\n# A\n"
            )
        }
        mod = _stage_references(
            tmp_path,
            monkeypatch,
            csv_rows,
            pages,
            baseline_lines=["aaa-1800-2025 OLD-1800-1900"],
        )
        assert mod.main(["--warnings"]) == 0
        out = capsys.readouterr().out
        assert "6. STALE BASELINE LINES (warnings, do not fail): 1 of 1" in out
        assert "OLD-1800-1900 is no longer named by the page" in out

    def test_empty_csv_or_missing_pages_fails(self, tmp_path, monkeypatch, capsys):
        mod_nocsv = _stage_references(
            tmp_path / "nocsv",
            monkeypatch,
            [],
            {"aaa-1800-2025.md": "---\npolity_code: AAA-1800-2025\n---\n# A\n"},
        )
        assert mod_nocsv.main([]) == 1
        assert "holds no polity rows" in capsys.readouterr().out

        mod_nopages = _stage_references(
            tmp_path / "nopages",
            monkeypatch,
            [_polity_row("AAA-1800-2025")],
            {},
        )
        assert mod_nopages.main([]) == 1
        assert "no polity pages found" in capsys.readouterr().out

    def test_underscore_template_page_excluded_from_checks(
        self, tmp_path, monkeypatch, capsys
    ):
        csv_rows = [_polity_row("AAA-1800-2025", 1800, 2025)]
        pages = {
            "aaa-1800-2025.md": "---\npolity_code: AAA-1800-2025\nstart_year: 1800\nend_year: 2025\n---\n# A\n",
            "_template.md": "---\nwiki_status: draft\nbogus_placeholder: 1\n---\n[bad](missing.md)\n",
        }
        mod = _stage_references(tmp_path, monkeypatch, csv_rows, pages)
        assert mod.main([]) == 0
        assert "PASS:" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# 7. scripts/validate_citations.py
# ---------------------------------------------------------------------------


def _stage_citations(
    tmp_path: Path,
    monkeypatch,
    sources: dict[str, str],
    pages: dict[str, str],
):
    mod = importlib.import_module("validate_citations")
    src_dir = tmp_path / "wiki/sources"
    pol_dir = tmp_path / "wiki/polities"
    src_dir.mkdir(parents=True, exist_ok=True)
    pol_dir.mkdir(parents=True, exist_ok=True)
    for fname, text in sources.items():
        _write_text(src_dir / fname, text)
    for fname, text in pages.items():
        _write_text(pol_dir / fname, text)
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "SOURCES", str(src_dir))
    monkeypatch.setattr(mod, "POLITIES", str(pol_dir))
    return mod


class TestValidateCitations:
    def test_valid_file_and_anchor_citations_with_inline_markup_headings_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        sources = {
            "biger-1995.md": (
                "---\ntitle: Biger 1995\n---\n"
                "# Biger 1995\n"
                "## **Key** _Dates_ (2020)\n"
                "### Ghana\n"
            )
        }
        pages = {
            "gha-1957-2025.md": (
                "---\npolity_code: GHA-1957-2025\n---\n"
                "See [Biger](../sources/biger-1995.md) and "
                "[dates](../sources/biger-1995.md#key-dates-2020) and "
                "[Ghana](../sources/biger-1995.md#ghana).\n"
            )
        }
        mod = _stage_citations(tmp_path, monkeypatch, sources, pages)
        assert mod.main([]) == 0
        out = capsys.readouterr().out
        assert "1 source files; 3 citations across 1 polity pages" in out
        assert "PASS: 0 missing source(s), 0 missing anchor(s)" in out

    def test_catches_missing_source_file_and_non_md_target(
        self, tmp_path, monkeypatch, capsys
    ):
        sources = {"real.md": "# Real\n"}
        pages = {
            "aaa-1800-2025.md": (
                "Bad [file](../sources/missing.md#sec) and "
                "[noext](../sources/not-markdown).\n"
            )
        }
        mod = _stage_citations(tmp_path, monkeypatch, sources, pages)
        assert mod.main([]) == 1
        out = capsys.readouterr().out
        assert "UNRESOLVABLE SOURCE FILE: 2" in out
        assert "missing.md#sec" in out
        assert "not-markdown" in out

    def test_catches_missing_and_blank_anchor(
        self, tmp_path, monkeypatch, capsys
    ):
        sources = {"real.md": "# Real\n## Valid Heading\n"}
        pages = {
            "aaa-1800-2025.md": (
                "Bad [missing](../sources/real.md#nonexistent) and "
                "[blank](../sources/real.md#).\n"
            )
        }
        mod = _stage_citations(tmp_path, monkeypatch, sources, pages)
        assert mod.main([]) == 1
        out = capsys.readouterr().out
        assert "UNRESOLVABLE ANCHOR: 2" in out
        assert "real.md#nonexistent" in out

    def test_ignores_citations_and_headings_inside_frontmatter_and_fences(
        self, tmp_path, monkeypatch, capsys
    ):
        sources = {
            "real.md": (
                "---\n# Not A Heading\n---\n"
                "# Real\n"
                "```\n## Fenced Heading\n```\n"
                "~~~\n## Tilde Heading\n~~~\n"
            )
        }
        pages_ok = {
            "aaa-1800-2025.md": (
                "---\nnote: \"[fm](../sources/nope.md#x)\"\n---\n"
                "See [Real](../sources/real.md#real).\n"
                "```markdown\n[fenced](../sources/nope.md#x)\n```\n"
                "~~~\n[tilde](../sources/nope.md#y)\n~~~\n"
            )
        }
        mod_ok = _stage_citations(tmp_path / "ok", monkeypatch, sources, pages_ok)
        assert mod_ok.main([]) == 0
        assert "PASS:" in capsys.readouterr().out

        pages_bad = {
            "aaa-1800-2025.md": "Ref [fenced](../sources/real.md#fenced-heading).\n"
        }
        mod_bad = _stage_citations(tmp_path / "bad", monkeypatch, sources, pages_bad)
        assert mod_bad.main([]) == 1
        assert "real.md#fenced-heading" in capsys.readouterr().out

    def test_excludes_underscore_template_source_and_polity_files(
        self, tmp_path, monkeypatch, capsys
    ):
        sources = {"real.md": "# Real\n", "_template.md": "# Placeholder\n"}
        pages_ok = {
            "aaa-1800-2025.md": "See [Real](../sources/real.md#real).\n",
            "_template.md": "Broken [x](../sources/missing.md#bad).\n",
        }
        mod_ok = _stage_citations(tmp_path / "ok", monkeypatch, sources, pages_ok)
        assert mod_ok.main([]) == 0

        pages_bad = {
            "aaa-1800-2025.md": "See [Tpl](../sources/_template.md#placeholder).\n"
        }
        mod_bad = _stage_citations(tmp_path / "bad", monkeypatch, sources, pages_bad)
        assert mod_bad.main([]) == 1
        assert "_template.md" in capsys.readouterr().out

    def test_fix_report_groups_anchor_failures_by_target(
        self, tmp_path, monkeypatch, capsys
    ):
        sources = {"src.md": "# Source\n"}
        pages = {
            "aaa-1800-2025.md": "[x](../sources/src.md#bad-sec)\n",
            "bbb-1800-2025.md": "[y](../sources/src.md#bad-sec)\n",
        }
        mod = _stage_citations(tmp_path, monkeypatch, sources, pages)
        assert mod.main(["--fix-report"]) == 1
        out = capsys.readouterr().out
        assert "FAIL src.md#bad-sec  (2 page(s))" in out

    def test_empty_sources_or_empty_polities_dir_fails(
        self, tmp_path, monkeypatch, capsys
    ):
        mod_nosrc = _stage_citations(
            tmp_path / "nosrc", monkeypatch, {}, {"aaa-1800-2025.md": "# A\n"}
        )
        assert mod_nosrc.main([]) == 1
        assert "no source files found" in capsys.readouterr().out

        mod_nopol = _stage_citations(
            tmp_path / "nopol", monkeypatch, {"src.md": "# S\n"}, {}
        )
        assert mod_nopol.main([]) == 1
        assert "no polity pages found" in capsys.readouterr().out

    def test_heading_slug_collapses_punctuation_and_mixed_case(
        self, tmp_path, monkeypatch, capsys
    ):
        sources = {"src.md": "### Cote d'Ivoire / Gold Coast -- 1886!\n"}
        pages = {
            "civ-1886-1960.md": "[CIV](../sources/src.md#cote-d-ivoire-gold-coast-1886)\n"
        }
        mod = _stage_citations(tmp_path, monkeypatch, sources, pages)
        assert mod.main([]) == 0
        assert "PASS:" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# 8. scripts/validate_declared_sources.py
# ---------------------------------------------------------------------------

BASIS_FIELDS = ["polity_code", "layerb_data_rows"]


def _stage_declared_sources(
    tmp_path: Path,
    monkeypatch,
    sources: dict[str, str],
    pages: dict[str, str],
    *,
    basis_rows: list[dict] | None = None,
    sources_yaml: dict | None = None,
    baseline_lines: list[str] | None = None,
):
    mod = importlib.import_module("validate_declared_sources")
    src_dir = tmp_path / "wiki/sources"
    pol_dir = tmp_path / "wiki/polities"
    src_dir.mkdir(parents=True, exist_ok=True)
    pol_dir.mkdir(parents=True, exist_ok=True)
    for fname, text in sources.items():
        _write_text(src_dir / fname, text)
    for fname, text in pages.items():
        _write_text(pol_dir / fname, text)
    basis_path = tmp_path / "pipelines/polity-autoimprove/state/territory_basis.csv"
    if basis_rows is not None:
        _write_csv(basis_path, BASIS_FIELDS, basis_rows)
    _write_text(
        tmp_path / "scripts/sources.yaml",
        yaml.safe_dump(
            sources_yaml
            or {"sources": {"cshapes-2.0": {}, "gadm-4.1-adm0": {}}}
        ),
    )
    baseline_path = tmp_path / "scripts/validate_declared_sources_baseline.txt"
    if baseline_lines is not None:
        _write_text(baseline_path, "\n".join(baseline_lines) + "\n")
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "POLITIES", str(pol_dir))
    monkeypatch.setattr(mod, "SOURCES", str(src_dir))
    monkeypatch.setattr(mod, "BASIS", str(basis_path))
    monkeypatch.setattr(mod, "BASELINE_PATH", str(baseline_path))
    return mod


class TestValidateDeclaredSources:
    def test_valid_declared_sources_inline_citations_and_polygon_source_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        sources = {"cshapes-2.0.md": "# CShapes\n", "biger-1995.md": "# Biger\n"}
        pages = {
            "aaa-1800-2025.md": (
                "---\npolygon_source: cshapes-2.0\nsources: [cshapes-2.0, biger-1995]\n---\n# A\n"
            ),
            "bbb-1800-2025.md": (
                "---\npolygon_source: none\n---\nSee [Biger](../sources/biger-1995.md).\n"
            ),
        }
        basis = [
            {"polity_code": "AAA-1800-2025", "layerb_data_rows": "500"},
            {"polity_code": "BBB-1800-2025", "layerb_data_rows": "120"},
        ]
        mod = _stage_declared_sources(
            tmp_path, monkeypatch, sources, pages, basis_rows=basis
        )
        assert mod.main([]) == 0
        out = capsys.readouterr().out
        assert "PASS: 0 unbaselined unregistered slug(s)" in out

    def test_arm_d_catches_unregistered_blank_and_null_polygon_source(
        self, tmp_path, monkeypatch, capsys
    ):
        sources = {"src.md": "# S\n"}
        pages = {
            "est-1800-2025.md": "---\npolygon_source: ESTIMATE\nsources: [src]\n---\n",
            "blk-1800-2025.md": "---\npolygon_source: ''\nsources: [src]\n---\n",
            "nul-1800-2025.md": "---\npolygon_source: null\nsources: [src]\n---\n",
            "ok-1800-2025.md": "---\nsources: [src]\n---\n",  # omitted polygon_source is fine
        }
        mod = _stage_declared_sources(
            tmp_path,
            monkeypatch,
            sources,
            pages,
            basis_rows=[],
            # Also test list-form sources.yaml handling
            sources_yaml={"sources": [{"slug": "cshapes-2.0"}, "gadm-4.1-adm0"]},
        )
        assert mod.main([]) == 1
        out = capsys.readouterr().out
        assert "3 outside it" in out
        assert "est-1800-2025.md: polygon_source 'ESTIMATE'" in out
        assert "blk-1800-2025.md: polygon_source ''" in out
        assert "nul-1800-2025.md: polygon_source ''" in out
        assert "ok-1800-2025.md" not in out

    def test_arm_a_catches_unbaselined_unregistered_declared_slug(
        self, tmp_path, monkeypatch, capsys
    ):
        sources = {"real.md": "# R\n"}
        pages = {
            "aaa-1800-2025.md": "---\npolygon_source: cshapes-2.0\nsources: [ghost-slug]\n---\n"
        }
        mod = _stage_declared_sources(
            tmp_path,
            monkeypatch,
            sources,
            pages,
            basis_rows=[{"polity_code": "AAA-1800-2025", "layerb_data_rows": "42"}],
        )
        assert mod.main([]) == 1
        out = capsys.readouterr().out
        assert "UNBASELINED UNREGISTERED SLUGS: 1" in out
        assert "ghost-slug" in out
        assert "42 layer-B rows" in out

    def test_arm_a_bidirectional_baseline_accepts_listed_and_rejects_resolved_or_unused(
        self, tmp_path, monkeypatch, capsys
    ):
        sources = {"now-exists.md": "# Exists\n"}
        pages = {
            "aaa-1800-2025.md": "---\npolygon_source: cshapes-2.0\nsources: [pending-slug]\n---\n"
        }
        mod_ok = _stage_declared_sources(
            tmp_path / "ok",
            monkeypatch,
            sources,
            pages,
            basis_rows=[],
            baseline_lines=["pending-slug"],
        )
        assert mod_ok.main([]) == 0
        assert "PASS:" in capsys.readouterr().out

        mod_stale = _stage_declared_sources(
            tmp_path / "stale",
            monkeypatch,
            sources,
            pages,
            basis_rows=[],
            baseline_lines=["pending-slug", "now-exists", "nobody-uses-this"],
        )
        assert mod_stale.main([]) == 1
        out = capsys.readouterr().out
        assert "BASELINED SLUGS THAT ARE NO LONGER UNREGISTERED: 2" in out
        assert "wiki/sources/now-exists.md now exists" in out
        assert "no page declares it any more" in out

    def test_arm_b_catches_data_receiving_page_with_no_evidence_at_all(
        self, tmp_path, monkeypatch, capsys
    ):
        sources = {"real.md": "# R\n"}
        pages = {
            "naked-1800-2025.md": "---\npolygon_source: cshapes-2.0\n---\nNo citations.\n",
            "zero-1800-2025.md": "---\npolygon_source: cshapes-2.0\n---\nZero data rows ok.\n",
            "inline-1800-2025.md": "---\npolygon_source: cshapes-2.0\n---\n[R](../sources/real.md)\n",
            "baselined-1800-2025.md": "---\npolygon_source: cshapes-2.0\nsources: [pending]\n---\n",
        }
        basis = [
            {"polity_code": "NAKED-1800-2025", "layerb_data_rows": "250"},
            {"polity_code": "ZERO-1800-2025", "layerb_data_rows": "0"},
            {"polity_code": "INLINE-1800-2025", "layerb_data_rows": "100"},
            {"polity_code": "BASELINED-1800-2025", "layerb_data_rows": "80"},
        ]
        mod = _stage_declared_sources(
            tmp_path,
            monkeypatch,
            sources,
            pages,
            basis_rows=basis,
            baseline_lines=["pending"],
        )
        assert mod.main([]) == 1
        out = capsys.readouterr().out
        assert "B. DATA-RECEIVING PAGES NAMING NO SOURCE AT ALL: 1" in out
        assert "NAKED-1800-2025" in out
        assert "ZERO-1800-2025" not in out
        assert "INLINE-1800-2025" not in out
        assert "BASELINED-1800-2025" not in out

    def test_list_flag_orders_unregistered_slugs_by_exposure(
        self, tmp_path, monkeypatch, capsys
    ):
        sources = {"real.md": "# R\n"}
        pages = {
            "low-1800-2025.md": "---\nsources: [slug-low]\n---\n",
            "high-1800-2025.md": "---\nsources: [slug-high]\n---\n",
        }
        basis = [
            {"polity_code": "LOW-1800-2025", "layerb_data_rows": "5"},
            {"polity_code": "HIGH-1800-2025", "layerb_data_rows": "999"},
        ]
        mod = _stage_declared_sources(
            tmp_path,
            monkeypatch,
            sources,
            pages,
            basis_rows=basis,
            baseline_lines=["slug-high", "slug-low"],
        )
        assert mod.main(["--list"]) == 0
        out = capsys.readouterr().out
        assert out.index("slug-high") < out.index("slug-low")

    def test_malformed_and_non_mapping_frontmatter_fails(
        self, tmp_path, monkeypatch, capsys
    ):
        sources = {"real.md": "# R\n"}
        pages = {
            "bad-1800-2025.md": "---\nsources: [broken\n---\n",
            "seq-1800-2025.md": "---\n- not\n- mapping\n---\n",
        }
        mod = _stage_declared_sources(
            tmp_path, monkeypatch, sources, pages, basis_rows=[]
        )
        assert mod.main([]) == 1
        out = capsys.readouterr().out
        assert "MALFORMED FRONTMATTER YAML: 2" in out

    def test_scalar_sources_and_deduplication(self, tmp_path, monkeypatch, capsys):
        sources = {"real.md": "# R\n"}
        pages = {
            "aaa-1800-2025.md": "---\nsources: real\n---\n",
            "bbb-1800-2025.md": "---\nsources: [real, real, null]\n---\n",
        }
        mod = _stage_declared_sources(
            tmp_path, monkeypatch, sources, pages, basis_rows=[]
        )
        assert mod.main([]) == 0
        assert mod.declared_slugs("---\nsources: [a, b, a]\n---\n") == ["a", "b"]

    def test_missing_basis_sources_or_polities_fails(
        self, tmp_path, monkeypatch, capsys
    ):
        mod_nobasis = _stage_declared_sources(
            tmp_path / "nobasis",
            monkeypatch,
            {"s.md": "# S\n"},
            {"a-1800-2025.md": "---\nsources: [s]\n---\n"},
            basis_rows=None,
        )
        assert mod_nobasis.main([]) == 1
        assert "not found" in capsys.readouterr().out

        mod_nosrc = _stage_declared_sources(
            tmp_path / "nosrc",
            monkeypatch,
            {},
            {"a-1800-2025.md": "---\n---\n"},
            basis_rows=[],
        )
        assert mod_nosrc.main([]) == 1
        assert "no source records found" in capsys.readouterr().out

        mod_nopol = _stage_declared_sources(
            tmp_path / "nopol",
            monkeypatch,
            {"s.md": "# S\n"},
            {},
            basis_rows=[],
        )
        assert mod_nopol.main([]) == 1
        assert "no polity pages found" in capsys.readouterr().out

    def test_underscore_templates_ignored_and_not_registered_as_sources(
        self, tmp_path, monkeypatch, capsys
    ):
        sources = {"real.md": "# R\n", "_template.md": "# T\n"}
        pages_ok = {
            "aaa-1800-2025.md": "---\nsources: [real]\n---\n",
            "_template.md": "---\npolygon_source: BAD\nsources: [nonexistent]\n---\n",
        }
        mod_ok = _stage_declared_sources(
            tmp_path / "ok", monkeypatch, sources, pages_ok, basis_rows=[]
        )
        assert mod_ok.main([]) == 0

        pages_bad = {"aaa-1800-2025.md": "---\nsources: [_template]\n---\n"}
        mod_bad = _stage_declared_sources(
            tmp_path / "bad", monkeypatch, sources, pages_bad, basis_rows=[]
        )
        assert mod_bad.main([]) == 1
        assert "_template" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# 9. scripts/validate_coverage_targets.py
# ---------------------------------------------------------------------------

COV_LEDGER_FIELDS = ["unit_id", "coverage_json"]


def _stage_coverage_targets(
    tmp_path: Path,
    monkeypatch,
    polity_rows: list[dict] | None,
    ledger_rows: list[dict] | None,
    *,
    ledger_fields: list[str] | None = None,
):
    mod = importlib.import_module("validate_coverage_targets")
    poldb_path = tmp_path / "data/final/polities_database.csv"
    ledger_path = tmp_path / "pipelines/agent-harness/state/routing_verdicts.csv"
    if polity_rows is not None:
        _write_csv(poldb_path, POLITY_FIELDS, polity_rows)
    if ledger_rows is not None:
        _write_csv(
            ledger_path,
            COV_LEDGER_FIELDS if ledger_fields is None else ledger_fields,
            ledger_rows,
        )
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "POLDB", str(poldb_path))
    monkeypatch.setattr(mod, "LEDGER", str(ledger_path))
    return mod


class TestValidateCoverageTargets:
    def test_valid_dict_and_list_segments_including_blank_non_backcast_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        polities = [
            _polity_row("FRA-67-1919-2025", 1919, 2025, status="verified"),
            _polity_row("ESP-01-1833-2025", 1833, 2025, status="draft"),
        ]
        ledger = [
            {
                "unit_id": "FRA-FRF11",
                "coverage_json": json.dumps(
                    {
                        "segments": [
                            {"start_year": 1862, "end_year": 1918, "disposition": "back_cast", "polity_code": "FRA-67-1919-2025"},
                            {"start_year": 1919, "end_year": 2020, "disposition": "matched", "polity_code": ""},
                        ]
                    }
                ),
            },
            {
                "unit_id": "ESP-01",
                "coverage_json": json.dumps(
                    [
                        {"start_year": 1900, "end_year": 2000, "disposition": "proposed", "polity_code": "ESP-01-1833-2025"},
                        {"start_year": 1850, "end_year": 1899, "disposition": "unroutable"},
                    ]
                ),
            },
            {"unit_id": "EMPTY-U", "coverage_json": ""},
        ]
        mod = _stage_coverage_targets(tmp_path, monkeypatch, polities, ledger)
        assert mod.main() == 0
        out = capsys.readouterr().out
        assert "PASS: all 4 coverage segment(s) name a live polity" in out

    def test_arm_a_catches_invented_or_unit_id_polity_code(
        self, tmp_path, monkeypatch, capsys
    ):
        polities = [_polity_row("FRA-67-1919-2025", 1919, 2025)]
        ledger = [
            {
                "unit_id": "FRA-FRF11",
                "coverage_json": json.dumps(
                    {"segments": [{"start_year": 1862, "end_year": 1918, "disposition": "back_cast", "polity_code": "FRA-BASRHIN-1919-2025"}]}
                ),
            },
            {
                "unit_id": "BRA-TOCANTINS",
                "coverage_json": json.dumps(
                    {"segments": [{"start_year": 1900, "end_year": 1987, "disposition": "matched", "polity_code": "BRA-TOCANTINS"}]}
                ),
            },
        ]
        mod = _stage_coverage_targets(tmp_path, monkeypatch, polities, ledger)
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "FAIL: 2 coverage segment(s) name no live polity" in out
        assert "'FRA-BASRHIN-1919-2025'" in out
        assert "'BRA-TOCANTINS'" in out

    def test_arm_a_rejects_retired_and_superseded_polity_targets(
        self, tmp_path, monkeypatch, capsys
    ):
        polities = [
            _polity_row("LIVE-1800-2025", status="verified"),
            _polity_row("RET-1800-2025", status="retired"),
            _polity_row("SUP-1800-2025", status="superseded"),
        ]
        ledger = [
            {
                "unit_id": "U1",
                "coverage_json": json.dumps(
                    [
                        {"start_year": 1900, "end_year": 1950, "disposition": "matched", "polity_code": "RET-1800-2025"},
                        {"start_year": 1950, "end_year": 2000, "disposition": "back_cast", "polity_code": "SUP-1800-2025"},
                    ]
                ),
            }
        ]
        mod = _stage_coverage_targets(tmp_path, monkeypatch, polities, ledger)
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "'RET-1800-2025'" in out
        assert "'SUP-1800-2025'" in out

    def test_arm_b_requires_polity_code_on_back_cast_segments(
        self, tmp_path, monkeypatch, capsys
    ):
        polities = [_polity_row("PRT-11-1835-2025")]
        ledger = [
            {
                "unit_id": "PRT-PT11",
                "coverage_json": json.dumps(
                    {"segments": [{"start_year": 1870, "end_year": 1985, "disposition": "back_cast", "polity_code": "   "}]}
                ),
            }
        ]
        mod = _stage_coverage_targets(tmp_path, monkeypatch, polities, ledger)
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "PRT-PT11 1870-1985 (back_cast)" in out
        assert "names no polity, and the schema requires a back_cast" in out

    def test_catches_malformed_json_and_wrong_container_types(
        self, tmp_path, monkeypatch, capsys
    ):
        polities = [_polity_row("LIVE-1800-2025")]
        ledger = [
            {"unit_id": "U-SYNTAX", "coverage_json": "{bad json"},
            {"unit_id": "U-SCALAR", "coverage_json": "42"},
            {"unit_id": "U-BADSEGS", "coverage_json": '{"segments": "not-list"}'},
            {"unit_id": "U-BADITEM", "coverage_json": '["not-dict"]'},
            {"unit_id": "U-BADCODE", "coverage_json": '[{"disposition": "matched", "polity_code": 123}]'},
        ]
        mod = _stage_coverage_targets(tmp_path, monkeypatch, polities, ledger)
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "FAIL: 5 malformed coverage_json entry(ies)" in out
        assert "U-SYNTAX: unparseable coverage_json" in out
        assert "U-SCALAR: coverage_json must decode to a list or dict" in out
        assert "U-BADSEGS: coverage_json segments must be a list" in out
        assert "U-BADITEM: coverage_json segment #0 must be an object" in out
        assert "U-BADCODE: segment #0 polity_code must be a string" in out

    def test_missing_coverage_json_column_fails(self, tmp_path, monkeypatch, capsys):
        mod = _stage_coverage_targets(
            tmp_path,
            monkeypatch,
            [_polity_row("LIVE-1800-2025")],
            [{"unit_id": "U1"}],
            ledger_fields=["unit_id"],
        )
        assert mod.main() == 1
        assert "missing required column 'coverage_json'" in capsys.readouterr().out

    def test_missing_ledger_or_poldb_fails(self, tmp_path, monkeypatch, capsys):
        mod_noled = _stage_coverage_targets(
            tmp_path / "noled", monkeypatch, [_polity_row("LIVE-1800-2025")], None
        )
        assert mod_noled.main() == 1
        assert "absent" in capsys.readouterr().out

        mod_nodb = _stage_coverage_targets(
            tmp_path / "nodb", monkeypatch, None, []
        )
        assert mod_nodb.main() == 1
        assert "absent" in capsys.readouterr().out

    def test_database_with_zero_live_polities_fails(
        self, tmp_path, monkeypatch, capsys
    ):
        mod = _stage_coverage_targets(
            tmp_path,
            monkeypatch,
            [_polity_row("RET-1800-2025", status="retired")],
            [],
        )
        assert mod.main() == 1
        assert "has no live polities" in capsys.readouterr().out

    def test_reports_both_unresolved_and_unnamed_backcast_together(
        self, tmp_path, monkeypatch, capsys
    ):
        polities = [_polity_row("LIVE-1800-2025")]
        ledger = [
            {
                "unit_id": "U-BOTH",
                "coverage_json": json.dumps(
                    [
                        {"start_year": 1900, "end_year": 1920, "disposition": "matched", "polity_code": "NOPE-1900-1920"},
                        {"start_year": 1880, "end_year": 1899, "disposition": "back_cast"},
                    ]
                ),
            }
        ]
        mod = _stage_coverage_targets(tmp_path, monkeypatch, polities, ledger)
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "FAIL: 2 coverage segment(s) name no live polity" in out
        assert "'NOPE-1900-1920'" in out
        assert "U-BOTH 1880-1899 (back_cast)" in out


# ---------------------------------------------------------------------------
# 10. scripts/validate_registry_unmapped.py
# ---------------------------------------------------------------------------

UNMAPPED_FIELDS = ["area_code", "source_label", "iso3", "note"]
MAP_FIELDS = ["area_code", "polity_code"]


def _stage_registry_unmapped(
    tmp_path: Path,
    monkeypatch,
    *,
    unmapped_rows: list[dict] | None,
    map_rows: list[dict] | None,
    db_rows: list[dict] | None,
):
    mod = importlib.import_module("validate_registry_unmapped")
    unm_path = tmp_path / "pipelines/faostat-era-matching/state/registry_unmapped.csv"
    map_path = tmp_path / "data/final/faostat_area_polity_map.csv"
    db_path = tmp_path / "data/final/polities_database.csv"
    if unmapped_rows is not None:
        _write_csv(unm_path, UNMAPPED_FIELDS, unmapped_rows)
    if map_rows is not None:
        _write_csv(map_path, MAP_FIELDS, map_rows)
    if db_rows is not None:
        _write_csv(db_path, POLITY_FIELDS, db_rows)
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "UNMAPPED", str(unm_path))
    monkeypatch.setattr(mod, "MAP", str(map_path))
    monkeypatch.setattr(mod, "DB", str(db_path))
    return mod


class TestValidateRegistryUnmapped:
    def test_genuinely_unmapped_areas_including_na_iso3_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        unmapped = [
            {"area_code": "30", "source_label": "Antarctica", "iso3": "ATA", "note": "no polity"},
            {"area_code": "252", "source_label": "Unspecified", "iso3": "NA", "note": "accounting"},
            {"area_code": "253", "source_label": "Other", "iso3": "", "note": "accounting"},
        ]
        mapped = [{"area_code": "68", "polity_code": "FRA-1945-2025"}]
        db = [_polity_row("FRA-1945-2025", iso3="FRA")]
        mod = _stage_registry_unmapped(
            tmp_path, monkeypatch, unmapped_rows=unmapped, map_rows=mapped, db_rows=db
        )
        assert mod.main() == 0
        assert "PASS: every area listed as unmapped really has no live polity" in capsys.readouterr().out

    def test_signal_a_catches_live_polity_matching_iso3_code(
        self, tmp_path, monkeypatch, capsys
    ):
        unmapped = [{"area_code": "22", "source_label": "Aruba", "iso3": "ABW", "note": "no polity"}]
        db = [_polity_row("NLD-AW-1986-2025", iso3="ABW")]
        mod = _stage_registry_unmapped(
            tmp_path, monkeypatch, unmapped_rows=unmapped, map_rows=[], db_rows=db
        )
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "area 22 (Aruba)" in out
        assert "ABW matches NLD-AW-1986-2025 via iso3_code" in out

    def test_signal_a_catches_live_polity_matching_code_prefix_when_iso3_is_na(
        self, tmp_path, monkeypatch, capsys
    ):
        """Polities minted with iso3=NA must still be caught via polity_code prefix."""
        unmapped = [{"area_code": "43", "source_label": "Cocos Islands", "iso3": "CCK", "note": "no polity"}]
        db = [_polity_row("CCK-1857-2025", iso3="NA")]
        mod = _stage_registry_unmapped(
            tmp_path, monkeypatch, unmapped_rows=unmapped, map_rows=[], db_rows=db
        )
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "CCK matches CCK-1857-2025 via polity_code prefix" in out

    def test_signal_a_reports_both_channels_when_iso3_and_prefix_both_match(
        self, tmp_path, monkeypatch, capsys
    ):
        unmapped = [{"area_code": "22", "source_label": "Aruba", "iso3": "ABW", "note": "no polity"}]
        db = [_polity_row("ABW-1986-2025", iso3="ABW")]
        mod = _stage_registry_unmapped(
            tmp_path, monkeypatch, unmapped_rows=unmapped, map_rows=[], db_rows=db
        )
        assert mod.main() == 1
        assert "ABW matches ABW-1986-2025 via iso3_code and polity_code prefix" in capsys.readouterr().out

    def test_signal_a_case_insensitive_matching(self, tmp_path, monkeypatch, capsys):
        unmapped = [{"area_code": "22", "source_label": "Aruba", "iso3": "abw", "note": "no polity"}]
        db = [_polity_row("ABW-1986-2025", iso3="ABW")]
        mod = _stage_registry_unmapped(
            tmp_path, monkeypatch, unmapped_rows=unmapped, map_rows=[], db_rows=db
        )
        assert mod.main() == 1
        assert "ABW matches ABW-1986-2025" in capsys.readouterr().out

    def test_signal_b_catches_area_present_in_both_unmapped_and_published_map(
        self, tmp_path, monkeypatch, capsys
    ):
        unmapped = [{"area_code": "30", "source_label": "Antarctica", "iso3": "ATA", "note": "no polity"}]
        mapped = [{"area_code": "30", "polity_code": "ROW-1850-2025"}]
        db = [_polity_row("ROW-1850-2025", iso3="")]
        mod = _stage_registry_unmapped(
            tmp_path, monkeypatch, unmapped_rows=unmapped, map_rows=mapped, db_rows=db
        )
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "B. listed here AND present in the published map:        1" in out
        assert "area 30 (Antarctica) is in BOTH registry_unmapped.csv and the published map" in out

    def test_dead_polity_prefix_and_iso3_do_not_trigger_signal_a(
        self, tmp_path, monkeypatch, capsys
    ):
        unmapped = [{"area_code": "43", "source_label": "Cocos Islands", "iso3": "CCK", "note": "no polity"}]
        db = [
            _polity_row("CCK-1857-2025", iso3="CCK", status="retired"),
            _polity_row("CCK-1900-2025", iso3="CCK", status="superseded"),
        ]
        mod = _stage_registry_unmapped(
            tmp_path, monkeypatch, unmapped_rows=unmapped, map_rows=[], db_rows=db
        )
        assert mod.main() == 0
        assert "PASS:" in capsys.readouterr().out

    def test_missing_input_files_skip_with_exit_zero(
        self, tmp_path, monkeypatch, capsys
    ):
        for missing_which in ("unmapped", "map", "db"):
            mod = _stage_registry_unmapped(
                tmp_path / missing_which,
                monkeypatch,
                unmapped_rows=None if missing_which == "unmapped" else [],
                map_rows=None if missing_which == "map" else [],
                db_rows=None if missing_which == "db" else [],
            )
            assert mod.main() == 0
            assert "SKIP:" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# 11. scripts/validate_matcher_orphan_guard.py
# ---------------------------------------------------------------------------


def _stage_matcher_orphan_guard(
    tmp_path: Path,
    monkeypatch,
    *,
    polity_rows: list[dict] | None,
    crosswalk_rows: dict[str, tuple[list[str], list[dict]] | None],
    writer_sources: dict[str, str | None],
    decl_sources: dict[str, str | None],
    crosswalk_spec: tuple[tuple[str, str], ...] | None = None,
    writer_spec: tuple[tuple[str, str, str], ...] | None = None,
    decl_spec: tuple[tuple[str, str], ...] | None = None,
):
    mod = importlib.import_module("validate_matcher_orphan_guard")
    if polity_rows is not None:
        _write_csv(
            tmp_path / "data/final/polities_database.csv", POLITY_FIELDS, polity_rows
        )
    for rel, spec in crosswalk_rows.items():
        if spec is not None:
            fields, rows = spec
            _write_csv(tmp_path / rel, fields, rows)
    for rel, text in writer_sources.items():
        if text is not None:
            _write_text(tmp_path / rel, text)
    for rel, text in decl_sources.items():
        if text is not None:
            _write_text(tmp_path / rel, text)

    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(
        mod,
        "CROSSWALKS",
        (("data/final/xwalk.csv", "polity_code"),)
        if crosswalk_spec is None
        else crosswalk_spec,
    )
    monkeypatch.setattr(
        mod,
        "GUARDED_WRITERS",
        (("pipelines/m.py", "refuse_orphan_codes(", "to_parquet("),)
        if writer_spec is None
        else writer_spec,
    )
    monkeypatch.setattr(
        mod,
        "GUARD_DECLARATIONS",
        (("pipelines/extdata.py", "def refuse_orphan_codes("),)
        if decl_spec is None
        else decl_spec,
    )
    return mod


class TestValidateMatcherOrphanGuard:
    def test_live_crosswalks_guarded_writers_and_declarations_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        mod = _stage_matcher_orphan_guard(
            tmp_path,
            monkeypatch,
            polity_rows=[_polity_row("FRA-1945-2025", status="verified")],
            crosswalk_rows={
                "data/final/xwalk.csv": (["polity_code"], [{"polity_code": "FRA-1945-2025"}])
            },
            writer_sources={
                "pipelines/m.py": "refuse_orphan_codes(df)\ndf.to_parquet('out.parquet')\n"
            },
            decl_sources={
                "pipelines/extdata.py": "def refuse_orphan_codes(df):\n    pass\n"
            },
        )
        assert mod.main() == 0
        out = capsys.readouterr().out
        assert "PASS: every committed crosswalk names a live polity" in out

    def test_check_a_catches_absent_and_dead_polity_targets(
        self, tmp_path, monkeypatch, capsys
    ):
        mod = _stage_matcher_orphan_guard(
            tmp_path,
            monkeypatch,
            polity_rows=[
                _polity_row("LIVE-1800-2025", status="verified"),
                _polity_row("RET-1800-1900", status="retired"),
            ],
            crosswalk_rows={
                "data/final/xwalk.csv": (
                    ["polity_code"],
                    [
                        {"polity_code": "LIVE-1800-2025"},
                        {"polity_code": "ZZZ-1800-1900"},
                        {"polity_code": "RET-1800-1900"},
                    ],
                )
            },
            writer_sources={"pipelines/m.py": "refuse_orphan_codes(df)\ndf.to_parquet('x')\n"},
            decl_sources={"pipelines/extdata.py": "def refuse_orphan_codes(df): pass\n"},
        )
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "target ZZZ-1800-1900, which is absent" in out
        assert "target RET-1800-1900, which is retired/superseded" in out

    def test_check_a_catches_blank_polity_code_rows(
        self, tmp_path, monkeypatch, capsys
    ):
        mod = _stage_matcher_orphan_guard(
            tmp_path,
            monkeypatch,
            polity_rows=[_polity_row("LIVE-1800-2025")],
            crosswalk_rows={
                "data/final/xwalk.csv": (
                    ["polity_code"],
                    [{"polity_code": "LIVE-1800-2025"}, {"polity_code": "  "}],
                )
            },
            writer_sources={"pipelines/m.py": "refuse_orphan_codes(df)\ndf.to_parquet('x')\n"},
            decl_sources={"pipelines/extdata.py": "def refuse_orphan_codes(df): pass\n"},
        )
        assert mod.main() == 1
        assert "1 row(s) have a blank 'polity_code'" in capsys.readouterr().out

    def test_check_a_catches_missing_empty_or_renamed_column_crosswalk(
        self, tmp_path, monkeypatch, capsys
    ):
        base_kw = dict(
            polity_rows=[_polity_row("LIVE-1800-2025")],
            writer_sources={"pipelines/m.py": "refuse_orphan_codes(df)\ndf.to_parquet('x')\n"},
            decl_sources={"pipelines/extdata.py": "def refuse_orphan_codes(df): pass\n"},
        )
        mod_miss = _stage_matcher_orphan_guard(
            tmp_path / "miss", monkeypatch, crosswalk_rows={"data/final/xwalk.csv": None}, **base_kw
        )
        assert mod_miss.main() == 1
        assert "missing or empty" in capsys.readouterr().out

        mod_empty = _stage_matcher_orphan_guard(
            tmp_path / "empty", monkeypatch, crosswalk_rows={"data/final/xwalk.csv": (["polity_code"], [])}, **base_kw
        )
        assert mod_empty.main() == 1
        assert "missing or empty" in capsys.readouterr().out

        mod_col = _stage_matcher_orphan_guard(
            tmp_path / "col", monkeypatch, crosswalk_rows={"data/final/xwalk.csv": (["wrong_col"], [{"wrong_col": "LIVE-1800-2025"}])}, **base_kw
        )
        assert mod_col.main() == 1
        assert "no 'polity_code' column" in capsys.readouterr().out

    def test_check_b_catches_missing_guard_and_guard_after_write(
        self, tmp_path, monkeypatch, capsys
    ):
        base_kw = dict(
            polity_rows=[_polity_row("LIVE-1800-2025")],
            crosswalk_rows={"data/final/xwalk.csv": (["polity_code"], [{"polity_code": "LIVE-1800-2025"}])},
            decl_sources={"pipelines/extdata.py": "def refuse_orphan_codes(df): pass\n"},
        )
        mod_noguard = _stage_matcher_orphan_guard(
            tmp_path / "noguard",
            monkeypatch,
            writer_sources={"pipelines/m.py": "df.to_parquet('out.parquet')\n"},
            **base_kw,
        )
        assert mod_noguard.main() == 1
        assert "never calls the orphan guard" in capsys.readouterr().out

        mod_after = _stage_matcher_orphan_guard(
            tmp_path / "after",
            monkeypatch,
            writer_sources={"pipelines/m.py": "df.to_parquet('out.parquet')\nrefuse_orphan_codes(df)\n"},
            **base_kw,
        )
        assert mod_after.main() == 1
        assert "calls the orphan guard AFTER its write" in capsys.readouterr().out

    def test_check_b_catches_commented_out_guard_via_strip_comments(
        self, tmp_path, monkeypatch, capsys
    ):
        base_kw = dict(
            polity_rows=[_polity_row("LIVE-1800-2025")],
            crosswalk_rows={"data/final/xwalk.csv": (["polity_code"], [{"polity_code": "LIVE-1800-2025"}])},
            decl_sources={"pipelines/extdata.py": "def refuse_orphan_codes(df): pass\n"},
        )
        mod_commented = _stage_matcher_orphan_guard(
            tmp_path / "commented",
            monkeypatch,
            writer_sources={"pipelines/m.py": "# refuse_orphan_codes(df)\ndf.to_parquet('x')\n"},
            **base_kw,
        )
        assert mod_commented.main() == 1
        assert "never calls the orphan guard" in capsys.readouterr().out

        mod_hash_in_str = _stage_matcher_orphan_guard(
            tmp_path / "hashstr",
            monkeypatch,
            writer_sources={"pipelines/m.py": 'msg = "step #1"\nrefuse_orphan_codes(df)\ndf.to_parquet("x")\n'},
            **base_kw,
        )
        assert mod_hash_in_str.main() == 0

    def test_check_b_catches_missing_writer_or_missing_write_token(
        self, tmp_path, monkeypatch, capsys
    ):
        base_kw = dict(
            polity_rows=[_polity_row("LIVE-1800-2025")],
            crosswalk_rows={"data/final/xwalk.csv": (["polity_code"], [{"polity_code": "LIVE-1800-2025"}])},
            decl_sources={"pipelines/extdata.py": "def refuse_orphan_codes(df): pass\n"},
        )
        mod_miss = _stage_matcher_orphan_guard(
            tmp_path / "miss", monkeypatch, writer_sources={"pipelines/m.py": None}, **base_kw
        )
        assert mod_miss.main() == 1
        assert "a guarded writer disappeared" in capsys.readouterr().out

        mod_nowrite = _stage_matcher_orphan_guard(
            tmp_path / "nowrite", monkeypatch, writer_sources={"pipelines/m.py": "refuse_orphan_codes(df)\n"}, **base_kw
        )
        assert mod_nowrite.main() == 1
        assert "cannot find its write" in capsys.readouterr().out

    def test_check_b_catches_missing_or_commented_guard_declaration(
        self, tmp_path, monkeypatch, capsys
    ):
        base_kw = dict(
            polity_rows=[_polity_row("LIVE-1800-2025")],
            crosswalk_rows={"data/final/xwalk.csv": (["polity_code"], [{"polity_code": "LIVE-1800-2025"}])},
            writer_sources={"pipelines/m.py": "refuse_orphan_codes(df)\ndf.to_parquet('x')\n"},
        )
        mod_miss = _stage_matcher_orphan_guard(
            tmp_path / "miss", monkeypatch, decl_sources={"pipelines/extdata.py": None}, **base_kw
        )
        assert mod_miss.main() == 1
        assert "no longer declares" in capsys.readouterr().out

        mod_comm = _stage_matcher_orphan_guard(
            tmp_path / "comm", monkeypatch, decl_sources={"pipelines/extdata.py": "# def refuse_orphan_codes(df):\n"}, **base_kw
        )
        assert mod_comm.main() == 1
        assert "no longer declares" in capsys.readouterr().out

    def test_missing_or_empty_polities_database_fails(
        self, tmp_path, monkeypatch, capsys
    ):
        mod_miss = _stage_matcher_orphan_guard(
            tmp_path / "miss",
            monkeypatch,
            polity_rows=None,
            crosswalk_rows={},
            writer_sources={},
            decl_sources={},
        )
        assert mod_miss.main() == 1
        assert "missing or empty" in capsys.readouterr().out

        mod_empty = _stage_matcher_orphan_guard(
            tmp_path / "empty",
            monkeypatch,
            polity_rows=[],
            crosswalk_rows={},
            writer_sources={},
            decl_sources={},
        )
        assert mod_empty.main() == 1
        assert "missing or empty" in capsys.readouterr().out

    def test_strip_comments_preserves_hash_inside_quotes_and_escapes(self):
        mod = importlib.import_module("validate_matcher_orphan_guard")
        src = (
            'a = "keep # inside \\"escaped\\" quotes"  # drop me\n'
            "b = 'also # kept' # drop too\n"
            "# full line comment\n"
        )
        stripped = mod._strip_comments(src)
        assert 'keep # inside \\"escaped\\" quotes' in stripped
        assert "also # kept" in stripped
        assert "drop me" not in stripped
        assert "drop too" not in stripped
        assert "full line comment" not in stripped


# ---------------------------------------------------------------------------
# 12. scripts/validate_atomic_state_writes.py
# ---------------------------------------------------------------------------

DEFAULT_ATOMIC_DOC = '''"""Atomic writers for applied_aliases.csv and source_conventions.csv."""
import os, tempfile

def write_csv_atomic(dest, rows):
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(dest))
    try:
        with os.fdopen(fd, "w") as fh:
            fh.write("")
        os.replace(tmp, dest)
    except BaseException:
        os.unlink(tmp)
        raise
'''


def _stage_atomic_writes(
    tmp_path: Path,
    monkeypatch,
    py_files: dict[str, str],
    *,
    atomic_py: str | None = DEFAULT_ATOMIC_DOC,
    min_write_sites: int = 1,
    mkstemp_allowed: dict | None = None,
):
    mod = importlib.import_module("validate_atomic_state_writes")
    if atomic_py is not None:
        _write_text(tmp_path / "pipelines/polity-autoimprove/atomic.py", atomic_py)
    for rel, code in py_files.items():
        _write_text(tmp_path / rel, code)
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "MIN_WRITE_SITES", min_write_sites)
    monkeypatch.setattr(
        mod,
        "MKSTEMP_WITHOUT_CLEANUP_ALLOWED",
        {} if mkstemp_allowed is None else mkstemp_allowed,
    )
    return mod


class TestValidateAtomicStateWrites:
    def test_safe_atomic_writers_and_append_mode_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        mod = _stage_atomic_writes(
            tmp_path,
            monkeypatch,
            {
                "scripts/safe.py": (
                    'LEDGER = "state/applied_aliases.csv"\n'
                    'open(LEDGER, "a").write("ok\\n")\n'
                    'open("other_regenerable.csv", "w").write("ok")\n'
                    'open(tmp_path, "w").write("atomic")\n'
                )
            },
            min_write_sites=2,
        )
        assert mod.main() == 0
        out = capsys.readouterr().out
        assert "PASS: no tool truncates a tracked state file" in out

    def test_arm_a_catches_direct_and_constant_resolved_open_truncation(
        self, tmp_path, monkeypatch, capsys
    ):
        mod = _stage_atomic_writes(
            tmp_path,
            monkeypatch,
            {
                "scripts/bad_open.py": (
                    'from pathlib import Path\n'
                    'STATE_DIR = "pipelines/polity-autoimprove/state"\n'
                    'LEDGER = f"{STATE_DIR}/applied_aliases.csv"\n'
                    'CONVENTIONS = "state/source_conventions.csv"\n'
                    'open("applied_aliases.csv", "w")\n'
                    'open(file=LEDGER, mode="x")\n'
                    'Path(CONVENTIONS).open(mode="w")\n'
                )
            },
            min_write_sites=1,
        )
        assert mod.main() == 1
        err = capsys.readouterr().err
        assert "FAIL: 3 non-atomic state-write problem(s)" in err
        assert "truncates applied_aliases.csv" in err
        assert "truncates source_conventions.csv" in err

    def test_arm_a_catches_pandas_and_pathlib_truncating_sinks(
        self, tmp_path, monkeypatch, capsys
    ):
        mod = _stage_atomic_writes(
            tmp_path,
            monkeypatch,
            {
                "pipelines/bad_sinks.py": (
                    'TARGET = "state/applied_aliases.csv"\n'
                    'CONV = "state/source_conventions.csv"\n'
                    'df.to_csv(TARGET)\n'
                    'df.to_parquet(path=TARGET)\n'
                    'df.to_json(path_or_buf=CONV)\n'
                    'TARGET.write_text("x")\n'
                    'CONV.write_bytes(b"x")\n'
                )
            },
            min_write_sites=1,
        )
        assert mod.main() == 1
        err = capsys.readouterr().err
        assert "FAIL: 5 non-atomic state-write problem(s)" in err
        assert "to_csv(TARGET)" in err
        assert "to_parquet(TARGET)" in err
        assert "to_json(CONV)" in err
        assert "write_text(TARGET)" in err
        assert "write_bytes(CONV)" in err

    def test_arm_a_allows_append_and_read_modes_and_temp_targets(
        self, tmp_path, monkeypatch, capsys
    ):
        mod = _stage_atomic_writes(
            tmp_path,
            monkeypatch,
            {
                "scripts/ok_modes.py": (
                    'from pathlib import Path\n'
                    'LEDGER = "state/applied_aliases.csv"\n'
                    'open(LEDGER, "a")\n'
                    'open(LEDGER, "r")\n'
                    'Path(LEDGER).open("a")\n'
                    'open(tmp_applied_aliases_path, "w")\n'
                )
            },
            min_write_sites=1,
        )
        assert mod.main() == 0
        assert "PASS:" in capsys.readouterr().out

    def test_arm_b_catches_missing_atomic_py_or_docstring_drift(
        self, tmp_path, monkeypatch, capsys
    ):
        mod_miss = _stage_atomic_writes(
            tmp_path / "miss",
            monkeypatch,
            {"scripts/w.py": 'open("other.csv", "w")\n'},
            atomic_py=None,
            min_write_sites=1,
        )
        assert mod_miss.main() == 1
        assert "atomic.py is gone" in capsys.readouterr().err

        mod_drift = _stage_atomic_writes(
            tmp_path / "drift",
            monkeypatch,
            {"scripts/w.py": 'open("other.csv", "w")\n'},
            atomic_py='"""Only mentions applied_aliases.csv."""\n',
            min_write_sites=1,
        )
        assert mod_drift.main() == 1
        assert "atomic.py no longer mentions source_conventions.csv" in capsys.readouterr().err

    def test_arm_c_catches_write_site_coverage_drop_and_syntax_error(
        self, tmp_path, monkeypatch, capsys
    ):
        mod_floor = _stage_atomic_writes(
            tmp_path / "floor",
            monkeypatch,
            {"scripts/empty.py": "x = 1\n"},
            min_write_sites=10,
        )
        assert mod_floor.main() == 1
        assert "below the floor of 10" in capsys.readouterr().err

        mod_syn = _stage_atomic_writes(
            tmp_path / "syn",
            monkeypatch,
            {"scripts/broken.py": "def oops(:\n"},
            min_write_sites=1,
        )
        assert mod_syn.main() == 1
        assert "does not parse" in capsys.readouterr().err

    def test_arm_d_catches_mkstemp_without_unlink_in_function_and_module_scope(
        self, tmp_path, monkeypatch, capsys
    ):
        mod = _stage_atomic_writes(
            tmp_path,
            monkeypatch,
            {
                "scripts/leak.py": (
                    "import tempfile, os\n"
                    "fd0, tmp0 = tempfile.mkstemp()\n"
                    "os.replace(tmp0, 'x.csv')\n"
                    "def leaky_writer():\n"
                    "    fd, tmp = tempfile.mkstemp()\n"
                    "    os.replace(tmp, 'y.csv')\n"
                )
            },
            min_write_sites=1,
        )
        assert mod.main() == 1
        err = capsys.readouterr().err
        assert "scripts/leak.py::<module> calls mkstemp with no try/except" in err
        assert "scripts/leak.py::leaky_writer() calls mkstemp with no try/except" in err

    def test_arm_d_enforces_scope_isolation_for_nested_functions(
        self, tmp_path, monkeypatch, capsys
    ):
        """A try/unlink inside a nested helper must NOT satisfy the outer mkstemp caller."""
        mod = _stage_atomic_writes(
            tmp_path,
            monkeypatch,
            {
                "scripts/nested.py": (
                    "import tempfile, os\n"
                    "def outer():\n"
                    "    fd, tmp = tempfile.mkstemp()\n"
                    "    def inner():\n"
                    "        try:\n"
                    "            pass\n"
                    "        except Exception:\n"
                    "            os.unlink(tmp)\n"
                    "    os.replace(tmp, 'out.csv')\n"
                )
            },
            min_write_sites=1,
        )
        assert mod.main() == 1
        err = capsys.readouterr().err
        assert "scripts/nested.py::outer() calls mkstemp with no try/except" in err

    def test_arm_d_accepts_finally_remove_and_explicit_allowlist(
        self, tmp_path, monkeypatch, capsys
    ):
        mod = _stage_atomic_writes(
            tmp_path,
            monkeypatch,
            {
                "scripts/clean.py": (
                    "import tempfile, os\n"
                    "def clean_finally():\n"
                    "    fd, tmp = tempfile.mkstemp()\n"
                    "    try:\n"
                    "        os.replace(tmp, 'a.csv')\n"
                    "    finally:\n"
                    "        if os.path.exists(tmp):\n"
                    "            os.remove(tmp)\n"
                    "def allowed_leak():\n"
                    "    fd, tmp = tempfile.mkstemp()\n"
                    "    return tmp\n"
                )
            },
            min_write_sites=1,
            mkstemp_allowed={("scripts/clean.py", "allowed_leak"): "returns path to caller"},
        )
        assert mod.main() == 0
        assert "PASS:" in capsys.readouterr().out

    def test_selftest_gates_py_exempted_from_scan(
        self, tmp_path, monkeypatch, capsys
    ):
        mod = _stage_atomic_writes(
            tmp_path,
            monkeypatch,
            {
                "scripts/selftest_gates.py": (
                    'open("applied_aliases.csv", "w")\n'
                    "import tempfile\n"
                    "tempfile.mkstemp()\n"
                )
            },
            min_write_sites=1,
        )
        assert mod.main() == 0
        assert "PASS:" in capsys.readouterr().out
