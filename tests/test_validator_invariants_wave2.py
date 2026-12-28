"""Comprehensive offline synthetic invariant tests for 12 polity validators (Wave 2).

Each test class exercises both positive (valid synthetic fixtures pass with exit
code 0) and negative (planted defects fail with exit code 1 or 2 and report the
expected diagnostic), plus bidirectional baseline pinning and boundary semantics,
for twelve high-value registry, containment, geometry, naming, alias, and routing
validators not covered by Wave 1 (``tests/test_validator_invariants.py``):

1.  ``scripts/validate_local_iso_codes.py``
2.  ``scripts/validate_polity_containment.py``
3.  ``scripts/validate_coexisting_overlaps.py``
4.  ``scripts/validate_iso_codes.py``
5.  ``scripts/validate_dissolved_iso_codes.py``
6.  ``scripts/validate_cow_codes.py``
7.  ``scripts/validate_family_areas.py``
8.  ``scripts/validate_cross_family_names.py``
9.  ``scripts/validate_alias_chain_overlaps.py``
10. ``scripts/validate_alias_year_coverage.py``
11. ``scripts/validate_matched_target_territory.py``
12. ``scripts/validate_name_labels_single_country.py``

All fixtures are generated strictly inside ``tmp_path`` with no reads from
committed ``data/final/``, ``wiki/``, ``data/external/``, SACO, or external
networks.
"""
from __future__ import annotations

import csv
import importlib
import json
import sys
from pathlib import Path

import pytest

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


def _write_lines(path: Path, lines: list[str]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    return path


def _polity_row(
    code: str,
    start: int | str,
    end: int | str,
    *,
    name: str | None = None,
    ptype: str = "national",
    iso3: str = "",
    cow: str = "",
    status: str = "verified",
    predecessor: str = "",
    successor: str = "",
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
        "polygon_source": "cshapes-2.0",
        "polygon_feature_id": "1",
        "polygon_feature_year": "1900",
        "polygon_status": "assigned",
        "polygon_area_km2": "",
        "predecessor": predecessor,
        "successor": successor,
        "polygon_feature_date": "",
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


def _write_gpkg(path: Path, records: list[dict]) -> Path:
    gpd = pytest.importorskip("geopandas")
    path.parent.mkdir(parents=True, exist_ok=True)
    gdf = gpd.GeoDataFrame(records, crs="EPSG:4326")
    gdf.to_file(path, driver="GPKG")
    return path


def _area_km2_cea(geom) -> float:
    """Measure polygon area in km2 under ESRI:54034 to match geometry validators."""
    gpd = pytest.importorskip("geopandas")
    return float(
        gpd.GeoSeries([geom], crs="EPSG:4326").to_crs("ESRI:54034").area.iloc[0] / 1e6
    )


# ---------------------------------------------------------------------------
# 1. scripts/validate_local_iso_codes.py
# ---------------------------------------------------------------------------


def _make_iso_vocab_rows(n: int = 105) -> tuple[list[dict], list[str]]:
    """Build ``n`` distinct synthetic iso3_code rows plus their baseline lines."""
    codes = [f"X{i:02d}" if i < 100 else f"Y{i - 100:02d}" for i in range(n)]
    rows = [
        _polity_row(f"{c}-1800-2025", 1800, 2025, iso3=c)
        for c in codes
    ]
    return rows, codes


def _stage_local_iso_codes(
    tmp_path: Path,
    monkeypatch,
    rows: list[dict] | None,
    baseline_lines: list[str],
    *,
    exceptions: dict[str, str] | None = None,
    fieldnames: list[str] | None = None,
):
    mod = importlib.import_module("validate_local_iso_codes")
    csv_path = tmp_path / "polities_database.csv"
    if rows is not None:
        _write_csv(csv_path, fieldnames or POLITY_FIELDS, rows)
    baseline_path = _write_lines(
        tmp_path / "validate_local_iso_codes_baseline.txt", baseline_lines
    )
    monkeypatch.setattr(mod, "CSV_PATH", str(csv_path))
    monkeypatch.setattr(mod, "BASELINE_PATH", str(baseline_path))
    monkeypatch.setattr(mod, "EXCEPTIONS", {} if exceptions is None else exceptions)
    return mod


class TestValidateLocalIsoCodes:
    def test_matching_vocabulary_and_grouping_exception_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        rows, codes = _make_iso_vocab_rows(105)
        rows.extend(
            [
                _polity_row("FCC-1862-1887", 1862, 1887, iso3="FID"),
                _polity_row("FID-1887-1954", 1887, 1954, iso3="FID"),
                # Blank iso3_code rows are skipped cleanly.
                _polity_row("NOB-1800-1900", 1800, 1900, iso3=""),
            ]
        )
        baseline_lines = [
            "# Synthetic baseline with comment and blank line",
            "",
            *codes,
            "FID  # inline comment",
        ]
        mod = _stage_local_iso_codes(
            tmp_path,
            monkeypatch,
            rows,
            baseline_lines,
            exceptions={"FCC-1862-1887": "FID"},
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 0
        assert "PASS: 106 distinct iso3_code value(s)" in out
        assert "1 grouping exception(s) hold" in out

    def test_catches_unbaselined_added_iso3_code(self, tmp_path, monkeypatch, capsys):
        rows, codes = _make_iso_vocab_rows(105)
        rows.append(_polity_row("NEW-1900-2025", 1900, 2025, iso3="NEW"))
        mod = _stage_local_iso_codes(tmp_path, monkeypatch, rows, codes)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "1 iso3_code value(s) are not baselined" in out
        assert "NEW" in out

    def test_catches_stale_removed_baseline_iso3_code(
        self, tmp_path, monkeypatch, capsys
    ):
        rows, codes = _make_iso_vocab_rows(105)
        mod = _stage_local_iso_codes(
            tmp_path, monkeypatch, rows, [*codes, "OLD"]
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "1 baselined iso3_code value(s) no longer appear" in out
        assert "OLD" in out

    def test_catches_grouping_exception_mismatch_and_missing_code(
        self, tmp_path, monkeypatch, capsys
    ):
        rows, codes = _make_iso_vocab_rows(105)
        rows.extend(
            [
                _polity_row("FCC-1862-1887", 1862, 1887, iso3="FCC"),
                _polity_row("GAP-1862-1887", 1862, 1887, iso3=""),
            ]
        )
        mod = _stage_local_iso_codes(
            tmp_path,
            monkeypatch,
            rows,
            [*codes, "FCC"],
            exceptions={"FCC-1862-1887": "FID", "GAP-1862-1887": "FID"},
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "FCC-1862-1887 is baselined as carrying FID but carries 'FCC'" in out
        assert "GAP-1862-1887 is a baselined grouping exception but carries no iso3_code" in out

    def test_rejects_vacuous_baseline_below_100_codes(
        self, tmp_path, monkeypatch, capsys
    ):
        rows, codes = _make_iso_vocab_rows(10)
        mod = _stage_local_iso_codes(tmp_path, monkeypatch, rows, codes)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "baseline holds only 10 codes" in out

    def test_missing_empty_and_bad_header_csv_fail_cleanly(
        self, tmp_path, monkeypatch, capsys
    ):
        # Missing CSV.
        mod = _stage_local_iso_codes(tmp_path / "missing", monkeypatch, None, [])
        assert mod.main() == 1
        assert "not found" in capsys.readouterr().out

        # Header-only empty CSV.
        mod = _stage_local_iso_codes(tmp_path / "empty", monkeypatch, [], [])
        assert mod.main() == 1
        assert "polities database is empty" in capsys.readouterr().out

        # CSV missing iso3_code column.
        mod = _stage_local_iso_codes(
            tmp_path / "bad_col",
            monkeypatch,
            [{"polity_code": "AAA-1800-2025"}],
            [],
            fieldnames=["polity_code"],
        )
        assert mod.main() == 1
        assert "expected a iso3_code column" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# 2. scripts/validate_polity_containment.py
# ---------------------------------------------------------------------------


CONTAINMENT_FIELDS = [
    "member_code",
    "container_code",
    "start_year",
    "end_year",
    "basis",
]


def _stage_polity_containment(
    tmp_path: Path,
    monkeypatch,
    db_rows: list[dict] | None,
    edge_rows: list[dict] | None,
    *,
    exempt: dict[str, str] | None = None,
):
    mod = importlib.import_module("validate_polity_containment")
    db_path = tmp_path / "polities_database.csv"
    edges_path = tmp_path / "polity_containment.csv"
    if db_rows is not None:
        _write_csv(db_path, POLITY_FIELDS, db_rows)
    if edge_rows is not None:
        _write_csv(edges_path, CONTAINMENT_FIELDS, edge_rows)
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "DB", str(db_path))
    monkeypatch.setattr(mod, "EDGES", str(edges_path))
    monkeypatch.setattr(mod, "EXEMPT", {} if exempt is None else exempt)
    return mod


class TestValidatePolityContainment:
    def test_valid_dag_multi_hop_changing_container_and_exempt_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        db_rows = [
            _polity_row("AAA-1800-1900", 1800, 1900),
            _polity_row("AAA-1900-2025", 1900, 2025),
            _polity_row("AAA-UNI-1900-2025", 1900, 2025, ptype="subnational"),
            _polity_row("AAA-01-1850-2025", 1850, 2025, ptype="subnational"),
            _polity_row("AAA-EX-1900-1950", 1900, 1950, ptype="subnational"),
            _polity_row(
                "AAA-OLD-1800-1900", 1800, 1900, ptype="subnational", status="retired"
            ),
        ]
        edge_rows = [
            # Multi-container member switching at exclusive 1900 boundary.
            {
                "member_code": "AAA-01-1850-2025",
                "container_code": "AAA-1800-1900",
                "start_year": "1850",
                "end_year": "1900",
                "basis": "early",
            },
            {
                "member_code": "AAA-01-1850-2025",
                "container_code": "AAA-UNI-1900-2025",
                "start_year": "1900",
                "end_year": "2025",
                "basis": "union",
            },
            # Union -> country hop.
            {
                "member_code": "AAA-UNI-1900-2025",
                "container_code": "AAA-1900-2025",
                "start_year": "1900",
                "end_year": "2025",
                "basis": "national",
            },
        ]
        mod = _stage_polity_containment(
            tmp_path,
            monkeypatch,
            db_rows,
            edge_rows,
            exempt={"AAA-EX-1900-1950": "documented island exemption"},
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 0
        assert "PASS:" in out
        assert "members whose container changes within their own span: 1" in out

    def test_check_a_rejects_unknown_dead_and_non_integer_edge_years(
        self, tmp_path, monkeypatch, capsys
    ):
        db_rows = [
            _polity_row("AAA-1900-2000", 1900, 2000),
            _polity_row("AAA-01-1900-2000", 1900, 2000, ptype="subnational"),
            _polity_row("DEAD-1900-2000", 1900, 2000, status="retired"),
        ]
        edge_rows = [
            {
                "member_code": "GHOST-1900-2000",
                "container_code": "AAA-1900-2000",
                "start_year": "1900",
                "end_year": "2000",
                "basis": "missing member",
            },
            {
                "member_code": "AAA-01-1900-2000",
                "container_code": "NOPE-1900-2000",
                "start_year": "1900",
                "end_year": "2000",
                "basis": "missing container",
            },
            {
                "member_code": "AAA-01-1900-2000",
                "container_code": "DEAD-1900-2000",
                "start_year": "1900",
                "end_year": "2000",
                "basis": "dead container",
            },
            {
                "member_code": "AAA-01-1900-2000",
                "container_code": "AAA-1900-2000",
                "start_year": "1900",
                "end_year": "bad",
                "basis": "bad year",
            },
        ]
        mod = _stage_polity_containment(tmp_path, monkeypatch, db_rows, edge_rows)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "member code 'GHOST-1900-2000' is not in polities_database.csv" in out
        assert "container code 'NOPE-1900-2000' is not in polities_database.csv" in out
        assert "container code 'DEAD-1900-2000' is retired" in out
        assert "has non-integer years" in out

    def test_checks_b_and_c_reject_edges_outside_member_or_container_span(
        self, tmp_path, monkeypatch, capsys
    ):
        db_rows = [
            _polity_row("AAA-1900-1980", 1900, 1980),
            _polity_row("AAA-01-1920-1960", 1920, 1960, ptype="subnational"),
            _polity_row("AAA-02-1880-2000", 1880, 2000, ptype="subnational"),
        ]
        edge_rows = [
            # Runs before member's start_year (1920) and past member's end_year (1960).
            {
                "member_code": "AAA-01-1920-1960",
                "container_code": "AAA-1900-1980",
                "start_year": "1910",
                "end_year": "1970",
                "basis": "outside member",
            },
            # Runs outside container's span [1900, 1980).
            {
                "member_code": "AAA-02-1880-2000",
                "container_code": "AAA-1900-1980",
                "start_year": "1890",
                "end_year": "1990",
                "basis": "outside container",
            },
        ]
        mod = _stage_polity_containment(tmp_path, monkeypatch, db_rows, edge_rows)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "B: AAA-01-1920-1960 -> AAA-1900-1980 covers 1910-1970" in out
        assert "C: AAA-02-1880-2000 -> AAA-1900-1980 covers 1890-1990" in out

    def test_check_d_rejects_self_containment_and_mutual_temporal_cycle(
        self, tmp_path, monkeypatch, capsys
    ):
        db_rows = [
            _polity_row("AAA-1900-2000", 1900, 2000),
            _polity_row("BBB-1900-2000", 1900, 2000),
        ]
        edge_rows = [
            {
                "member_code": "AAA-1900-2000",
                "container_code": "AAA-1900-2000",
                "start_year": "1900",
                "end_year": "1950",
                "basis": "self",
            },
            {
                "member_code": "AAA-1900-2000",
                "container_code": "BBB-1900-2000",
                "start_year": "1900",
                "end_year": "1960",
                "basis": "a->b",
            },
            {
                "member_code": "BBB-1900-2000",
                "container_code": "AAA-1900-2000",
                "start_year": "1940",
                "end_year": "1980",
                "basis": "b->a",
            },
        ]
        mod = _stage_polity_containment(tmp_path, monkeypatch, db_rows, edge_rows)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "D: AAA-1900-2000 contains itself" in out
        assert "D: containment cycle AAA-1900-2000 -> BBB-1900-2000 -> AAA-1900-2000 over overlapping years 1940-1960" in out

    def test_check_e_rejects_uncovered_subnational_and_stale_exemption(
        self, tmp_path, monkeypatch, capsys
    ):
        db_rows = [
            _polity_row("AAA-1900-2000", 1900, 2000),
            _polity_row("AAA-01-1900-2000", 1900, 2000, ptype="subnational"),
            _polity_row("AAA-02-1900-2000", 1900, 2000, ptype="subnational"),
        ]
        edge_rows = [
            {
                "member_code": "AAA-01-1900-2000",
                "container_code": "AAA-1900-2000",
                "start_year": "1900",
                "end_year": "2000",
                "basis": "covered",
            },
        ]
        mod = _stage_polity_containment(
            tmp_path,
            monkeypatch,
            db_rows,
            edge_rows,
            exempt={"AAA-01-1900-2000": "stale exemption"},
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "E: AAA-02-1900-2000 is a subnational polity that declares no container" in out
        assert "E: AAA-01-1900-2000 is in EXEMPT but now declares a container" in out

    def test_check_f_rejects_empty_edge_set_and_missing_edges_file(
        self, tmp_path, monkeypatch, capsys
    ):
        db_rows = [_polity_row("AAA-1900-2000", 1900, 2000)]
        mod = _stage_polity_containment(tmp_path / "empty", monkeypatch, db_rows, [])
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "F: the edge set is EMPTY" in out

        mod2 = _stage_polity_containment(tmp_path / "missing", monkeypatch, db_rows, None)
        rc2 = mod2.main()
        out2 = capsys.readouterr().out
        assert rc2 == 1
        assert "missing" in out2


# ---------------------------------------------------------------------------
# 3. scripts/validate_coexisting_overlaps.py
# ---------------------------------------------------------------------------


def _stage_coexisting_overlaps(
    tmp_path: Path,
    monkeypatch,
    db_rows: list[dict],
    gpkg_records: list[dict] | None,
    *,
    containment_rows: list[dict] | None = None,
    years: tuple[int, ...] = (1990,),
    decided: dict | None = None,
    large_slivers: dict | None = None,
    tail_budget: dict | None = None,
    enclave_pins: dict | None = None,
    resolved_topology: dict | None = None,
    argv: list[str] | None = None,
):
    mod = importlib.import_module("validate_coexisting_overlaps")
    csv_path = _write_csv(tmp_path / "polities_database.csv", POLITY_FIELDS, db_rows)
    gpkg_path = tmp_path / "polities_database.gpkg"
    if gpkg_records is not None:
        _write_gpkg(gpkg_path, gpkg_records)
    cont_path = tmp_path / "polity_containment.csv"
    if containment_rows is not None:
        _write_csv(cont_path, CONTAINMENT_FIELDS, containment_rows)
    monkeypatch.setattr(mod, "CSV", str(csv_path))
    monkeypatch.setattr(mod, "GPKG", str(gpkg_path))
    monkeypatch.setattr(mod, "_CONTAINMENT", str(cont_path))
    monkeypatch.delattr(mod._declares_container, "_cache", raising=False)
    monkeypatch.setattr(mod, "YEARS", years)
    monkeypatch.setattr(mod, "DECIDED_OVERLAPS", {} if decided is None else decided)
    monkeypatch.setattr(
        mod, "LARGE_SLIVERS", {} if large_slivers is None else large_slivers
    )
    monkeypatch.setattr(
        mod,
        "TAIL_BUDGET_KM2",
        {y: 0.0 for y in years} if tail_budget is None else tail_budget,
    )
    monkeypatch.setattr(
        mod, "ENCLAVE_PINS", {} if enclave_pins is None else enclave_pins
    )
    monkeypatch.setattr(
        mod,
        "RESOLVED_TOPOLOGY_MAX_KM2",
        {} if resolved_topology is None else resolved_topology,
    )
    monkeypatch.setattr(
        sys, "argv", ["validate_coexisting_overlaps.py", *(argv or [])]
    )
    return mod


class TestValidateCoexistingOverlaps:
    def test_disjoint_polygons_and_dead_aggregate_contained_subnational_exemptions_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        p_a = _rect(0.0, 0.0, 1.0, 1.0)
        p_b = _rect(5.0, 0.0, 6.0, 1.0)
        db_rows = [
            _polity_row("AAA-1800-2025", 1800, 2025),
            _polity_row("BBB-1800-2025", 1800, 2025),
            # Overlapping dead, aggregate, and contained subnational rows are all exempt.
            _polity_row("DED-1800-2025", 1800, 2025, status="retired"),
            _polity_row("AGG-1800-2025", 1800, 2025, ptype="aggregate"),
            _polity_row("AAA-01-1800-2025", 1800, 2025, ptype="subnational"),
        ]
        gpkg_records = [
            {"polity_code": "AAA-1800-2025", "geometry": p_a},
            {"polity_code": "BBB-1800-2025", "geometry": p_b},
            {"polity_code": "DED-1800-2025", "geometry": p_a},
            {"polity_code": "AGG-1800-2025", "geometry": p_a},
            {"polity_code": "AAA-01-1800-2025", "geometry": p_a},
        ]
        cont = [
            {
                "member_code": "AAA-01-1800-2025",
                "container_code": "AAA-1800-2025",
                "start_year": "1800",
                "end_year": "2025",
                "basis": "contained",
            }
        ]
        mod = _stage_coexisting_overlaps(
            tmp_path, monkeypatch, db_rows, gpkg_records, containment_rows=cont
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 0
        assert "PASS:" in out

    def test_signal_a_substantial_overlap_fails_unclassified_and_passes_decided(
        self, tmp_path, monkeypatch, capsys
    ):
        # 50% overlap of smaller (>= 10% substantive threshold).
        p_a = _rect(0.0, 0.0, 1.0, 1.0)
        p_b = _rect(0.5, 0.0, 1.5, 1.0)
        db_rows = [
            _polity_row("AAA-1800-2025", 1800, 2025),
            _polity_row("BBB-1800-2025", 1800, 2025),
        ]
        gpkg = [
            {"polity_code": "AAA-1800-2025", "geometry": p_a},
            {"polity_code": "BBB-1800-2025", "geometry": p_b},
        ]
        mod_fail = _stage_coexisting_overlaps(tmp_path / "unclass", monkeypatch, db_rows, gpkg)
        assert mod_fail.main() == 1
        assert "UNCLASSIFIED SUBSTANTIAL OVERLAP AAA-1800-2025 / BBB-1800-2025" in capsys.readouterr().out

        mod_ok = _stage_coexisting_overlaps(
            tmp_path / "decided",
            monkeypatch,
            db_rows,
            gpkg,
            decided={("AAA-1800-2025", "BBB-1800-2025"): "disputed"},
        )
        assert mod_ok.main() == 0
        out_ok = capsys.readouterr().out
        assert "DISPUTED" in out_ok
        assert "PASS:" in out_ok

    def test_signal_a_stale_pin_and_missing_row_pin_fail(
        self, tmp_path, monkeypatch, capsys
    ):
        db_rows = [
            _polity_row("AAA-1800-2025", 1800, 2025),
            _polity_row("BBB-1800-2025", 1800, 2025),
        ]
        gpkg = [
            {"polity_code": "AAA-1800-2025", "geometry": _rect(0.0, 0.0, 1.0, 1.0)},
            {"polity_code": "BBB-1800-2025", "geometry": _rect(5.0, 0.0, 6.0, 1.0)},
        ]
        mod = _stage_coexisting_overlaps(
            tmp_path,
            monkeypatch,
            db_rows,
            gpkg,
            decided={
                ("AAA-1800-2025", "BBB-1800-2025"): "nested",
                ("AAA-1800-2025", "GHOST-1800-2025"): "disputed",
            },
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "STALE PIN AAA-1800-2025 / BBB-1800-2025" in out
        assert "PIN NAMES A MISSING ROW GHOST-1800-2025" in out

    def test_signal_b_large_sliver_unpinned_pinned_moved_and_stale(
        self, tmp_path, monkeypatch, capsys
    ):
        # 4x4 deg (~197k km2) with 0.1 deg overlap = 2.5% (<10% substantive) and ~4,920 km2 (>500 max-sliver).
        p_a = _rect(0.0, 0.0, 4.0, 4.0)
        p_b = _rect(3.9, 0.0, 7.9, 4.0)
        sliver_km2 = _area_km2_cea(p_a.intersection(p_b))
        assert sliver_km2 > 500.0
        db_rows = [
            _polity_row("AAA-1800-2025", 1800, 2025),
            _polity_row("BBB-1800-2025", 1800, 2025),
        ]
        gpkg = [
            {"polity_code": "AAA-1800-2025", "geometry": p_a},
            {"polity_code": "BBB-1800-2025", "geometry": p_b},
        ]

        # Unpinned large sliver fails.
        mod = _stage_coexisting_overlaps(tmp_path / "unpinned", monkeypatch, db_rows, gpkg)
        assert mod.main() == 1
        assert "NEW LARGE SLIVER AAA-1800-2025 / BBB-1800-2025" in capsys.readouterr().out

        # Pinned at measured area passes.
        mod = _stage_coexisting_overlaps(
            tmp_path / "pinned",
            monkeypatch,
            db_rows,
            gpkg,
            large_slivers={("AAA-1800-2025", "BBB-1800-2025"): sliver_km2},
        )
        assert mod.main() == 0
        assert "PASS:" in capsys.readouterr().out

        # Pinned 20% off fails (> 5% tolerance).
        mod = _stage_coexisting_overlaps(
            tmp_path / "moved",
            monkeypatch,
            db_rows,
            gpkg,
            large_slivers={("AAA-1800-2025", "BBB-1800-2025"): sliver_km2 * 0.8},
        )
        assert mod.main() == 1
        assert "PINNED SLIVER MOVED AAA-1800-2025 / BBB-1800-2025" in capsys.readouterr().out

        # Stale sliver pin when polygons become disjoint fails.
        gpkg_disjoint = [
            {"polity_code": "AAA-1800-2025", "geometry": p_a},
            {"polity_code": "BBB-1800-2025", "geometry": _rect(10.0, 0.0, 14.0, 4.0)},
        ]
        mod = _stage_coexisting_overlaps(
            tmp_path / "stale",
            monkeypatch,
            db_rows,
            gpkg_disjoint,
            large_slivers={("AAA-1800-2025", "BBB-1800-2025"): sliver_km2},
        )
        assert mod.main() == 1
        assert "STALE SLIVER PIN AAA-1800-2025 / BBB-1800-2025" in capsys.readouterr().out

    def test_signal_c_tail_budget_enforces_exact_growth_shrink_and_missing_year(
        self, tmp_path, monkeypatch, capsys
    ):
        # 2% overlap of 1x1 deg (~246 km2): > 1 km2, < 10%, <= 500 km2 -> tail sliver.
        p_a = _rect(0.0, 0.0, 1.0, 1.0)
        p_b = _rect(0.98, 0.0, 1.98, 1.0)
        tail_km2 = _area_km2_cea(p_a.intersection(p_b))
        assert 10.0 < tail_km2 < 500.0
        db_rows = [
            _polity_row("AAA-1800-2025", 1800, 2025),
            _polity_row("BBB-1800-2025", 1800, 2025),
        ]
        gpkg = [
            {"polity_code": "AAA-1800-2025", "geometry": p_a},
            {"polity_code": "BBB-1800-2025", "geometry": p_b},
        ]

        # Exact budget passes.
        mod = _stage_coexisting_overlaps(
            tmp_path / "ok", monkeypatch, db_rows, gpkg, tail_budget={1990: tail_km2}
        )
        assert mod.main() == 0
        capsys.readouterr()

        # Budget 5% below measured -> TAIL GREW (> 1% tolerance).
        mod = _stage_coexisting_overlaps(
            tmp_path / "grew",
            monkeypatch,
            db_rows,
            gpkg,
            tail_budget={1990: tail_km2 * 0.95},
        )
        assert mod.main() == 1
        assert "TAIL GREW at 1990" in capsys.readouterr().out

        # Budget 2x measured -> TAIL SHRANK (> 10% shrink tolerance).
        mod = _stage_coexisting_overlaps(
            tmp_path / "shrank",
            monkeypatch,
            db_rows,
            gpkg,
            tail_budget={1990: tail_km2 * 2.0},
        )
        assert mod.main() == 1
        assert "TAIL SHRANK at 1990" in capsys.readouterr().out

        # Missing year budget -> NO TAIL BUDGET.
        mod = _stage_coexisting_overlaps(
            tmp_path / "nobudget", monkeypatch, db_rows, gpkg, tail_budget={}
        )
        assert mod.main() == 1
        assert "NO TAIL BUDGET for 1990" in capsys.readouterr().out

    def test_enclave_pins_and_resolved_topology_ceilings(
        self, tmp_path, monkeypatch, capsys
    ):
        p_out = _rect(0.0, 0.0, 2.0, 2.0)
        p_in = _rect(0.5, 0.5, 1.0, 1.0)
        p_far = _rect(10.0, 0.0, 11.0, 1.0)
        enc_km2 = _area_km2_cea(p_out.intersection(p_in))
        db_rows = [
            _polity_row("OUT-1900-1960", 1900, 1960),
            _polity_row("INN-1900-1960", 1900, 1960),
            _polity_row("REP-1900-1960", 1900, 1960),
        ]
        gpkg = [
            {"polity_code": "OUT-1900-1960", "geometry": p_out},
            {"polity_code": "INN-1900-1960", "geometry": p_in},
            {"polity_code": "REP-1900-1960", "geometry": p_far},
        ]

        # Accurate enclave pin + disjoint resolved topology passes.
        # Include one disjoint modern row active at 1990 so YEARS=(1990,) is non-empty.
        p_mod = _rect(20.0, 0.0, 21.0, 1.0)
        db_rows.append(_polity_row("MOD-1900-2025", 1900, 2025))
        gpkg.append({"polity_code": "MOD-1900-2025", "geometry": p_mod})

        mod = _stage_coexisting_overlaps(
            tmp_path / "ok",
            monkeypatch,
            db_rows,
            gpkg,
            enclave_pins={("OUT-1900-1960", "INN-1900-1960", 1950): enc_km2},
            resolved_topology={("OUT-1900-1960", "REP-1900-1960"): 0.01},
        )
        assert mod.main() == 0
        capsys.readouterr()

        # Enclave drift (>2%), out-of-span year, missing geom, and resolved topology regression all fail.
        mod = _stage_coexisting_overlaps(
            tmp_path / "bad",
            monkeypatch,
            db_rows,
            gpkg,
            enclave_pins={
                ("OUT-1900-1960", "INN-1900-1960", 1950): enc_km2 * 0.90,
                ("OUT-1900-1960", "INN-1900-1960", 1970): enc_km2,
                ("OUT-1900-1960", "NOGEOM-1900-1960", 1950): enc_km2,
            },
            resolved_topology={
                ("OUT-1900-1960", "INN-1900-1960"): 0.01,
                ("OUT-1900-1960", "NOGEOM-1900-1960"): 0.01,
            },
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "ENCLAVE PIN OUT-1900-1960 / INN-1900-1960 @1950 now measures" in out
        assert "is pinned at 1970, which is outside" in out
        assert "ENCLAVE PIN OUT-1900-1960 / NOGEOM-1900-1960 cannot be measured" in out
        assert "RESOLVED TOPOLOGY OUT-1900-1960 / INN-1900-1960 now overlaps" in out
        assert "RESOLVED TOPOLOGY OUT-1900-1960 / NOGEOM-1900-1960 cannot be measured" in out

    def test_cli_substantive_and_max_sliver_flags_control_classification(
        self, tmp_path, monkeypatch, capsys
    ):
        # 5% overlap of 4x4 deg (~9,840 km2): below 10% substantive, above 500 max-sliver.
        p_a = _rect(0.0, 0.0, 4.0, 4.0)
        p_b = _rect(3.8, 0.0, 7.8, 4.0)
        ov_km2 = _area_km2_cea(p_a.intersection(p_b))
        db_rows = [
            _polity_row("AAA-1800-2025", 1800, 2025),
            _polity_row("BBB-1800-2025", 1800, 2025),
        ]
        gpkg = [
            {"polity_code": "AAA-1800-2025", "geometry": p_a},
            {"polity_code": "BBB-1800-2025", "geometry": p_b},
        ]
        # Raising --max-sliver above ov_km2 puts it into tail -> passes with matching budget.
        mod_tail = _stage_coexisting_overlaps(
            tmp_path / "tail",
            monkeypatch,
            db_rows,
            gpkg,
            tail_budget={1990: ov_km2},
            argv=["--max-sliver", str(ov_km2 + 100.0)],
        )
        assert mod_tail.main() == 0
        capsys.readouterr()

        # Lowering --substantive to 0.02 classifies the same 5% overlap as substantial.
        mod_sub = _stage_coexisting_overlaps(
            tmp_path / "sub",
            monkeypatch,
            db_rows,
            gpkg,
            argv=["--substantive", "0.02"],
        )
        assert mod_sub.main() == 1
        assert "UNCLASSIFIED SUBSTANTIAL OVERLAP" in capsys.readouterr().out

    def test_missing_gpkg_fails_cleanly(self, tmp_path, monkeypatch, capsys):
        db_rows = [_polity_row("AAA-1800-2025", 1800, 2025)]
        mod = _stage_coexisting_overlaps(tmp_path, monkeypatch, db_rows, None)
        assert mod.main() == 1
        assert "is missing" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# 4. scripts/validate_iso_codes.py
# ---------------------------------------------------------------------------


def _stage_iso_codes(
    tmp_path: Path,
    monkeypatch,
    rows: list[dict],
    *,
    exempt: frozenset[str] = frozenset(),
):
    mod = importlib.import_module("validate_iso_codes")
    pol_path = _write_csv(tmp_path / "polities_database.csv", POLITY_FIELDS, rows)
    monkeypatch.setattr(mod, "POLITIES", str(pol_path))
    monkeypatch.setattr(mod, "EXEMPT", exempt)
    return mod


class TestValidateIsoCodes:
    def test_valid_iso_era_pre1974_aggregates_dead_blank_and_exempt_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            _polity_row("FRA-1958-2025", 1958, 2025, iso3="FRA"),
            _polity_row("ESP-1800-2025", 1800, 2025, iso3="ESP"),
            # Pre-1974 and exclusive end_year==1974 are outside ISO era.
            _polity_row("AUH-1800-1918", 1800, 1918, iso3="AUH"),
            _polity_row("PRE-1900-1974", 1900, 1974, iso3="PRE"),
            # Dead rows, blank/NA iso3, and aggregate prefixes are skipped.
            _polity_row("RET-1980-2025", 1980, 2025, iso3="ZZZ", status="retired"),
            _polity_row("SUP-1980-2025", 1980, 2025, iso3="ZZZ", status="superseded"),
            _polity_row("BLK-1980-2025", 1980, 2025, iso3=""),
            _polity_row("NAV-1980-2025", 1980, 2025, iso3="NA"),
            _polity_row("ROW-1800-2025", 1800, 2025, iso3="ROW", ptype="aggregate"),
            _polity_row("BLX-1850-1999", 1850, 1999, iso3="BLX", ptype="aggregate"),
            # Legitimately exempt non-ISO code in ISO era.
            _polity_row("KOS-2008-2025", 2008, 2025, iso3="KOS"),
        ]
        mod = _stage_iso_codes(
            tmp_path, monkeypatch, rows, exempt=frozenset({"KOS-2008-2025"})
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 0
        assert "PASS:" in out

    def test_rejects_non_iso_code_on_iso_era_polity_including_1975_boundary(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            # Exclusive end_year=1975 covers 1974 -> inside ISO era -> must fail.
            _polity_row("SUD-1956-1975", 1956, 1975, name="Sudan", iso3="SUD"),
            _polity_row("FRS-1977-2025", 1977, 2025, name="Djibouti", iso3="FRS"),
        ]
        mod = _stage_iso_codes(tmp_path, monkeypatch, rows)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "SUD-1956-1975" in out
        assert "iso3='SUD'" in out
        assert "FRS-1977-2025" in out
        assert "iso3='FRS'" in out

    def test_rejects_stale_exemptions_when_valid_retired_pre1974_or_missing(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            _polity_row("FIX-1990-2025", 1990, 2025, iso3="SRB"),
            _polity_row("RET-1990-2025", 1990, 2025, iso3="ZZZ", status="retired"),
            _polity_row("PRE-1900-1974", 1900, 1974, iso3="ZZZ"),
        ]
        mod = _stage_iso_codes(
            tmp_path,
            monkeypatch,
            rows,
            exempt=frozenset(
                {
                    "FIX-1990-2025",
                    "RET-1990-2025",
                    "PRE-1900-1974",
                    "ABS-1990-2025",
                }
            ),
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        for code in ("FIX-1990-2025", "RET-1990-2025", "PRE-1900-1974", "ABS-1990-2025"):
            assert f"STALE EXEMPT: {code}" in out

    def test_lowercase_iso_rejected_and_non_periodized_code_skipped(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            # Non-periodized code without -YYYY suffix is skipped.
            _polity_row("NONPERIOD", 1980, 2025, iso3="ZZZ"),
            # Lowercase "fra" is not a canonical ISO 3166-1 alpha-3 code.
            _polity_row("FRA-1958-2025", 1958, 2025, iso3="fra"),
        ]
        mod = _stage_iso_codes(tmp_path, monkeypatch, rows)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "FRA-1958-2025" in out
        assert "iso3='fra'" in out
        assert "NONPERIOD" not in out


# ---------------------------------------------------------------------------
# 5. scripts/validate_dissolved_iso_codes.py
# ---------------------------------------------------------------------------


def _stage_dissolved_iso(
    tmp_path: Path,
    monkeypatch,
    rows: list[dict] | None,
    entities: dict[str, tuple[str, tuple[str, ...]]],
):
    mod = importlib.import_module("validate_dissolved_iso_codes")
    pol_path = tmp_path / "polities_database.csv"
    if rows is not None:
        _write_csv(pol_path, POLITY_FIELDS, rows)
    monkeypatch.setattr(mod, "POLITIES", str(pol_path))
    monkeypatch.setattr(mod, "ENTITIES", entities)
    return mod


class TestValidateDissolvedIsoCodes:
    def test_continuing_and_terminated_entities_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            # Continuing entity (reaches LIVE_END_YEAR=2025): all rows carry live MMR.
            _polity_row("MMR-1885-1948", 1885, 1948, iso3="MMR"),
            _polity_row("MMR-1948-2025", 1948, 2025, iso3="MMR"),
            # Terminated entity (ends < 2025): all rows carry own 3166-3 CSK.
            _polity_row("F51-1918-1947", 1918, 1947, iso3="CSK"),
            _polity_row("F51-1947-1993", 1947, 1993, iso3="CSK"),
        ]
        entities = {
            "BUR": ("Burma", ("MMR-1885-1948", "MMR-1948-2025")),
            "CSK": ("Czechoslovakia", ("F51-1918-1947", "F51-1947-1993")),
        }
        mod = _stage_dissolved_iso(tmp_path, monkeypatch, rows, entities)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 0
        assert "continues -> live code MMR" in out
        assert "terminates -> own 3166-3 code CSK" in out
        assert "PASS: all 2 ISO 3166-3 entities follow the rule" in out

    def test_terminated_entity_with_blank_or_wrong_iso_fails(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            _polity_row("F51-1918-1947", 1918, 1947, iso3=""),
            _polity_row("F51-1947-1993", 1947, 1993, iso3="CZE"),
        ]
        entities = {"CSK": ("Czechoslovakia", ("F51-1918-1947", "F51-1947-1993"))}
        mod = _stage_dissolved_iso(tmp_path, monkeypatch, rows, entities)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "F51-1918-1947 carries iso3_code '(none)', expected 'CSK'" in out
        assert "F51-1947-1993 carries iso3_code 'CZE', expected 'CSK'" in out

    def test_continuing_entity_fails_when_former_code_used_anywhere(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            _polity_row("MMR-1885-1948", 1885, 1948, iso3="MMR"),
            _polity_row("MMR-1948-2025", 1948, 2025, iso3="MMR"),
            # Even an unrelated row carrying BUR breaks the unused-former-code invariant.
            _polity_row("STRAY-1900-1950", 1900, 1950, iso3="BUR"),
        ]
        entities = {"BUR": ("Burma", ("MMR-1885-1948", "MMR-1948-2025"))}
        mod = _stage_dissolved_iso(tmp_path, monkeypatch, rows, entities)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "3166-3 code must be unused, but STRAY-1900-1950 carries it" in out

    def test_continuing_entity_fails_when_live_rows_disagree_on_iso(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            _polity_row("FRS-1977-2025", 1977, 2025, iso3="DJI"),
            _polity_row("DJI-1886-2025", 1886, 2025, iso3="FRS"),
        ]
        entities = {"AFI": ("Afars and Issas", ("FRS-1977-2025", "DJI-1886-2025"))}
        mod = _stage_dissolved_iso(tmp_path, monkeypatch, rows, entities)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "do not agree on one iso3_code" in out

    def test_dead_2025_row_does_not_count_as_live_and_missing_member_fails(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            # Retired 2025 row is NOT alive(), so entity is treated as terminated -> expects CSK.
            _polity_row("F51-1947-2025", 1947, 2025, iso3="CSK", status="retired"),
        ]
        entities = {
            "CSK": ("Czechoslovakia", ("F51-1947-2025",)),
            "YUG": ("Yugoslavia", ("MISSING-1918-1991",)),
        }
        mod = _stage_dissolved_iso(tmp_path, monkeypatch, rows, entities)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "CSK" in out and "terminates -> own 3166-3 code CSK" in out
        assert "listed polity(ies) do not exist: MISSING-1918-1991" in out

    def test_missing_polities_csv_fails_cleanly(self, tmp_path, monkeypatch, capsys):
        mod = _stage_dissolved_iso(tmp_path, monkeypatch, None, {})
        assert mod.main() == 1
        assert "not found" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# 6. scripts/validate_cow_codes.py
# ---------------------------------------------------------------------------


def _stage_cow_codes(
    tmp_path: Path,
    monkeypatch,
    rows: list[dict],
    cow_states: list[dict],
    *,
    baseline: frozenset = frozenset(),
    iso3_baseline: frozenset = frozenset(),
):
    mod = importlib.import_module("validate_cow_codes")
    pol_path = _write_csv(tmp_path / "polities_database.csv", POLITY_FIELDS, rows)
    cow_path = _write_csv(
        tmp_path / "cow_state_system.csv", ["cow_code", "iso3"], cow_states
    )
    monkeypatch.setattr(mod, "POLITIES", str(pol_path))
    monkeypatch.setattr(mod, "COW_STATES", str(cow_path))
    monkeypatch.setattr(mod, "BASELINE", baseline)
    monkeypatch.setattr(mod, "ISO3_BASELINE", iso3_baseline)
    return mod


class TestValidateCowCodes:
    def test_non_overlapping_adjacent_dead_blank_and_baselined_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            # Contiguous exclusive periods sharing COW 220 do not collide.
            _polity_row("FRA-1800-1919", 1800, 1919, iso3="FRA", cow="220"),
            _polity_row("FRA-1919-2025", 1919, 2025, iso3="FRA", cow="220"),
            # Baselined colonial share + baselined iso3 mismatch.
            _polity_row("FRIN-1816-1954", 1816, 1954, iso3="FRIN", cow="220"),
            # Dead overlapping row ignored by collision check (and matches FRA iso3).
            _polity_row(
                "FRA-OLD-1850-1900", 1850, 1900, iso3="FRA", cow="220", status="retired"
            ),
            # Blank/NA cow_code or NA ref in COW state system skipped.
            _polity_row("NOC-1800-2025", 1800, 2025, iso3="NOC", cow=""),
            _polity_row("F77-1949-1990", 1949, 1990, iso3="DDR", cow="265"),
        ]
        cow_states = [
            {"cow_code": "220", "iso3": "FRA"},
            {"cow_code": "265", "iso3": "NA"},
        ]
        mod = _stage_cow_codes(
            tmp_path,
            monkeypatch,
            rows,
            cow_states,
            baseline=frozenset(
                {
                    ("220", "FRA-1800-1919", "FRIN-1816-1954"),
                    ("220", "FRIN-1816-1954", "FRA-1919-2025"),
                }
            ),
            iso3_baseline=frozenset({("FRIN-1816-1954", "220")}),
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 0
        assert "PASS:" in out

    def test_catches_new_overlapping_cow_code_collision(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            _polity_row("CAN-1867-2025", 1867, 2025, iso3="CAN", cow="20"),
            _polity_row("ICN-1800-2025", 1800, 2025, iso3="CAN", cow="20"),
        ]
        mod = _stage_cow_codes(
            tmp_path, monkeypatch, rows, [{"cow_code": "20", "iso3": "CAN"}]
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "NEW cow_code collision: ICN-1800-2025 and CAN-1867-2025 both claim 20" in out

    def test_rejects_stale_collision_baseline(self, tmp_path, monkeypatch, capsys):
        rows = [
            _polity_row("FRA-1800-1919", 1800, 1919, iso3="FRA", cow="220"),
            _polity_row("FRA-1919-2025", 1919, 2025, iso3="FRA", cow="220"),
        ]
        mod = _stage_cow_codes(
            tmp_path,
            monkeypatch,
            rows,
            [{"cow_code": "220", "iso3": "FRA"}],
            baseline=frozenset({("220", "FRA-1800-1919", "FRIN-1816-1954")}),
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "FRA-1800-1919 and FRIN-1816-1954 no longer share cow 220" in out

    def test_catches_iso3_mismatch_including_dead_rows_and_stale_iso3_baseline(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            # Superseded row with wrong country COW (issue 653 shape) is still caught.
            _polity_row(
                "IDN-1800-1889", 1800, 1889, iso3="IDN", cow="750", status="superseded"
            ),
            # Fixed row still listed in ISO3_BASELINE -> stale baseline error.
            _polity_row("IND-1949-2025", 1949, 2025, iso3="IND", cow="750"),
        ]
        mod = _stage_cow_codes(
            tmp_path,
            monkeypatch,
            rows,
            [{"cow_code": "750", "iso3": "IND"}],
            iso3_baseline=frozenset({("IND-1949-2025", "750")}),
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "IDN-1800-1889 carries cow 750, which COW files under a different iso3" in out
        assert "IND-1949-2025 no longer carries cow 750 against another iso3" in out


# ---------------------------------------------------------------------------
# 7. scripts/validate_family_areas.py
# ---------------------------------------------------------------------------


def _stage_family_areas(
    tmp_path: Path,
    monkeypatch,
    db_rows: list[dict] | None,
    gpkg_records: list[dict] | None,
    *,
    baseline: frozenset[str] = frozenset(),
    argv: list[str] | None = None,
):
    mod = importlib.import_module("validate_family_areas")
    csv_path = tmp_path / "polities_database.csv"
    gpkg_path = tmp_path / "polities_database.gpkg"
    if db_rows is not None:
        _write_csv(csv_path, POLITY_FIELDS, db_rows)
    if gpkg_records is not None:
        _write_gpkg(gpkg_path, gpkg_records)
    monkeypatch.setattr(mod, "POLITIES_CSV", str(csv_path))
    monkeypatch.setattr(mod, "POLITIES_GPKG", str(gpkg_path))
    monkeypatch.setattr(mod, "BASELINE", baseline)
    monkeypatch.setattr(sys, "argv", ["validate_family_areas.py", *(argv or [])])
    return mod


class TestValidateFamilyAreas:
    def test_consistent_family_single_period_dead_outlier_and_baselined_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        db_rows = [
            _polity_row("AAA-1800-1900", 1800, 1900),
            _polity_row("AAA-1900-1950", 1900, 1950),
            _polity_row("AAA-1950-2025", 1950, 2025),
            # Dead 25x outlier in AAA is ignored.
            _polity_row("AAA-1850-1900", 1850, 1900, status="retired"),
            # Single-period family BBB is not checked.
            _polity_row("BBB-1800-2025", 1800, 2025),
            # Baselined 9x outlier in CCC passes.
            _polity_row("CCC-1800-1900", 1800, 1900),
            _polity_row("CCC-1900-1950", 1900, 1950),
            _polity_row("CCC-1950-2025", 1950, 2025),
        ]
        gpkg = [
            {"polity_code": "AAA-1800-1900", "geometry": _rect(0.0, 0.0, 1.0, 1.0)},
            {"polity_code": "AAA-1900-1950", "geometry": _rect(0.0, 0.0, 1.2, 1.0)},
            {"polity_code": "AAA-1950-2025", "geometry": _rect(0.0, 0.0, 1.1, 1.0)},
            {"polity_code": "AAA-1850-1900", "geometry": _rect(0.0, 0.0, 5.0, 5.0)},
            {"polity_code": "BBB-1800-2025", "geometry": _rect(0.0, 0.0, 10.0, 10.0)},
            {"polity_code": "CCC-1800-1900", "geometry": _rect(0.0, 0.0, 3.0, 3.0)},
            {"polity_code": "CCC-1900-1950", "geometry": _rect(0.0, 0.0, 1.0, 1.0)},
            {"polity_code": "CCC-1950-2025", "geometry": _rect(0.0, 0.0, 1.0, 1.0)},
        ]
        mod = _stage_family_areas(
            tmp_path,
            monkeypatch,
            db_rows,
            gpkg,
            baseline=frozenset({"CCC-1800-1900"}),
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 0
        assert "PASS:" in out

    def test_catches_new_oversized_and_undersized_family_anomalies(
        self, tmp_path, monkeypatch, capsys
    ):
        db_rows = [
            # BIG family: one period ~9x larger than median.
            _polity_row("BIG-1800-1900", 1800, 1900),
            _polity_row("BIG-1900-1950", 1900, 1950),
            _polity_row("BIG-1950-2025", 1950, 2025),
            # SML family: one period ~9x smaller than median.
            _polity_row("SML-1800-1900", 1800, 1900),
            _polity_row("SML-1900-1950", 1900, 1950),
            _polity_row("SML-1950-2025", 1950, 2025),
        ]
        gpkg = [
            {"polity_code": "BIG-1800-1900", "geometry": _rect(0.0, 0.0, 3.0, 3.0)},
            {"polity_code": "BIG-1900-1950", "geometry": _rect(0.0, 0.0, 1.0, 1.0)},
            {"polity_code": "BIG-1950-2025", "geometry": _rect(0.0, 0.0, 1.0, 1.0)},
            {"polity_code": "SML-1800-1900", "geometry": _rect(0.0, 0.0, 0.33, 0.33)},
            {"polity_code": "SML-1900-1950", "geometry": _rect(0.0, 0.0, 1.0, 1.0)},
            {"polity_code": "SML-1950-2025", "geometry": _rect(0.0, 0.0, 1.0, 1.0)},
        ]
        mod = _stage_family_areas(tmp_path, monkeypatch, db_rows, gpkg)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "NEW area anomaly: BIG-1800-1900" in out
        assert "NEW area anomaly: SML-1800-1900" in out

    def test_rejects_stale_baseline_entry(self, tmp_path, monkeypatch, capsys):
        db_rows = [
            _polity_row("AAA-1800-1900", 1800, 1900),
            _polity_row("AAA-1900-2025", 1900, 2025),
        ]
        gpkg = [
            {"polity_code": "AAA-1800-1900", "geometry": _rect(0.0, 0.0, 1.0, 1.0)},
            {"polity_code": "AAA-1900-2025", "geometry": _rect(0.0, 0.0, 1.0, 1.0)},
        ]
        mod = _stage_family_areas(
            tmp_path, monkeypatch, db_rows, gpkg, baseline=frozenset({"AAA-1800-1900"})
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "AAA-1800-1900 is baselined as an area anomaly but no longer is" in out

    def test_ratio_flag_controls_threshold_and_missing_gpkg_exits_2(
        self, tmp_path, monkeypatch, capsys
    ):
        db_rows = [
            _polity_row("AAA-1800-1900", 1800, 1900),
            _polity_row("AAA-1900-1950", 1900, 1950),
            _polity_row("AAA-1950-2025", 1950, 2025),
        ]
        # 3x area ratio: passes at default 5.0, fails at 2.5.
        gpkg = [
            {"polity_code": "AAA-1800-1900", "geometry": _rect(0.0, 0.0, 3.0, 1.0)},
            {"polity_code": "AAA-1900-1950", "geometry": _rect(0.0, 0.0, 1.0, 1.0)},
            {"polity_code": "AAA-1950-2025", "geometry": _rect(0.0, 0.0, 1.0, 1.0)},
        ]
        mod_ok = _stage_family_areas(
            tmp_path / "ok", monkeypatch, db_rows, gpkg, argv=["--ratio", "5.0"]
        )
        assert mod_ok.main() == 0
        capsys.readouterr()

        mod_tight = _stage_family_areas(
            tmp_path / "tight", monkeypatch, db_rows, gpkg, argv=["--ratio", "2.5"]
        )
        assert mod_tight.main() == 1
        assert "NEW area anomaly: AAA-1800-1900" in capsys.readouterr().out

        mod_missing = _stage_family_areas(tmp_path / "nogpkg", monkeypatch, db_rows, None)
        assert mod_missing.main() == 2
        assert "missing" in capsys.readouterr().out

    @pytest.mark.parametrize("bad_ratio", ["0", "-2.5", "nan", "inf"])
    def test_non_positive_or_non_finite_ratio_exits_2(
        self, tmp_path, monkeypatch, capsys, bad_ratio
    ):
        mod = _stage_family_areas(
            tmp_path, monkeypatch, None, None, argv=["--ratio", bad_ratio]
        )
        assert mod.main() == 2
        assert "--ratio must be a finite positive number" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# 8. scripts/validate_cross_family_names.py
# ---------------------------------------------------------------------------


def _stage_cross_family_names(
    tmp_path: Path,
    monkeypatch,
    rows: list[dict],
    *,
    baseline: frozenset = frozenset(),
    faostat_codes: list[str] | None = None,
):
    mod = importlib.import_module("validate_cross_family_names")
    pol_path = _write_csv(tmp_path / "polities_database.csv", POLITY_FIELDS, rows)
    if faostat_codes is not None:
        _write_csv(
            tmp_path / "data/final/faostat_area_polity_map.csv",
            ["area_code", "polity_code"],
            [{"area_code": str(i + 1), "polity_code": c} for i, c in enumerate(faostat_codes)],
        )
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "POLITIES", str(pol_path))
    monkeypatch.setattr(mod, "BASELINE", baseline)
    return mod


class TestValidateCrossFamilyNames:
    def test_same_family_adjacent_dead_and_baselined_collisions_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            # Same-family overlapping rows with same name are ignored here.
            _polity_row("AAA-1800-1950", 1800, 1950, name="Alpha"),
            _polity_row("AAA-1900-2000", 1900, 2000, name="Alpha"),
            # Cross-family adjacent exclusive [1922, 1961) and [1961, 2025) do not overlap.
            _polity_row("TAN-1922-1961", 1922, 1961, name="Tanzania"),
            _polity_row("TZA-1961-2025", 1961, 2025, name="Tanzania"),
            # Dead cross-family overlapping row is ignored.
            _polity_row(
                "MAR-1956-1958", 1956, 1958, name="Morocco", status="retired"
            ),
            _polity_row("MOR-1911-1958", 1911, 1958, name="Morocco"),
            # Baselined cross-family collision passes.
            _polity_row("GEO-1991-2025", 1991, 2025, name="Georgia"),
            _polity_row("USA-GA-1800-2025", 1800, 2025, name="Georgia"),
        ]
        mod = _stage_cross_family_names(
            tmp_path,
            monkeypatch,
            rows,
            baseline=frozenset({("GEO-1991-2025", "USA-GA-1800-2025")}),
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 0
        assert "PASS:" in out

    def test_catches_new_cross_family_overlap_with_accent_and_qualifier_folding(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            _polity_row("ARG-X-1853-2025", 1853, 2025, name="Córdoba (Argentina)"),
            _polity_row("ESP-14-1833-2025", 1833, 2025, name="Cordoba [Province]"),
        ]
        mod = _stage_cross_family_names(tmp_path, monkeypatch, rows)
        assert mod.normalise("Córdoba (Argentina)") == "cordoba"
        assert mod.normalise("Cordoba [Province]") == "cordoba"
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "NEW cross-family name collision: ARG-X-1853-2025 and ESP-14-1833-2025" in out

    def test_rejects_stale_baseline_pair(self, tmp_path, monkeypatch, capsys):
        rows = [
            _polity_row("TAN-1922-1961", 1922, 1961, name="Tanzania"),
            _polity_row("TZA-1961-1964", 1961, 1964, name="Tanzania"),
        ]
        mod = _stage_cross_family_names(
            tmp_path,
            monkeypatch,
            rows,
            baseline=frozenset({("TAN-1922-1961", "TZA-1961-1964")}),
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "TAN-1922-1961 and TZA-1961-1964 no longer collide" in out

    def test_reports_faostat_reachability_live_and_latent_tags(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            _polity_row("AA1-1900-2000", 1900, 2000, name="ZeroMapped"),
            _polity_row("BB1-1900-2000", 1900, 2000, name="ZeroMapped"),
            _polity_row("AA2-1900-2000", 1900, 2000, name="OneMapped"),
            _polity_row("BB2-1900-2000", 1900, 2000, name="OneMapped"),
            _polity_row("AA3-1900-2000", 1900, 2000, name="BothMapped"),
            _polity_row("BB3-1900-2000", 1900, 2000, name="BothMapped"),
        ]
        mod = _stage_cross_family_names(
            tmp_path,
            monkeypatch,
            rows,
            baseline=frozenset(
                {
                    ("AA1-1900-2000", "BB1-1900-2000"),
                    ("AA2-1900-2000", "BB2-1900-2000"),
                    ("AA3-1900-2000", "BB3-1900-2000"),
                }
            ),
            faostat_codes=["AA2-1900-2000", "AA3-1900-2000", "BB3-1900-2000"],
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 0
        assert "latent (neither mapped)" in out
        assert "latent (one mapped)" in out
        assert "LIVE (both mapped)" in out


# ---------------------------------------------------------------------------
# 9. scripts/validate_alias_chain_overlaps.py
# ---------------------------------------------------------------------------


ALIAS_MAP_FIELDS = [
    "source_label",
    "source",
    "year_start",
    "year_end",
    "polity_code",
    "indicator",
    "observed_rows",
]


def _alias_map_row(
    label: str,
    polity: str,
    *,
    source: str = "faostat",
    year_start: str = "1900",
    year_end: str = "2000",
    indicator: str = "",
    observed_rows: str = "10",
) -> dict:
    return {
        "source_label": label,
        "source": source,
        "year_start": year_start,
        "year_end": year_end,
        "polity_code": polity,
        "indicator": indicator,
        "observed_rows": observed_rows,
    }


def _stage_alias_chain_overlaps(
    tmp_path: Path,
    monkeypatch,
    alias_rows: list[dict] | None,
    baseline_lines: list[str] | None = None,
):
    mod = importlib.import_module("validate_alias_chain_overlaps")
    alias_path = tmp_path / "label_alias_map.csv"
    if alias_rows is not None:
        _write_csv(alias_path, ALIAS_MAP_FIELDS, alias_rows)
    baseline_path = _write_lines(
        tmp_path / "validate_alias_chain_overlaps_baseline.txt",
        baseline_lines or [],
    )
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "ALIAS_MAP", str(alias_path))
    monkeypatch.setattr(mod, "BASELINE_PATH", str(baseline_path))
    return mod


class TestValidateAliasChainOverlaps:
    def test_disjoint_same_polity_distinct_indicator_and_baselined_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            # Strictly disjoint inclusive ranges [1885, 1965] and [1966, 2025].
            _alias_map_row("Botswana", "BEC-1885-1966", year_start="1885", year_end="1965"),
            _alias_map_row("Botswana", "BWA-1966-2025", year_start="1966", year_end="2025"),
            # Overlapping ranges pointing to the SAME polity are allowed.
            _alias_map_row("Spain", "ESP-1800-2025", year_start="1850", year_end="1950"),
            _alias_map_row("Spain", "ESP-1800-2025", year_start="1940", year_end="2000"),
            # Overlapping ranges for DISJOINT indicators are distinct chains.
            _alias_map_row(
                "Los Lagos",
                "CHL-LL-1976-2007",
                source="whep-lab-latam",
                year_start="1976",
                year_end="2023",
                indicator="area",
            ),
            _alias_map_row(
                "Los Lagos",
                "CHL-LL-2007-2025",
                source="whep-lab-latam",
                year_start="1976",
                year_end="2023",
                indicator="landuse",
            ),
            # Different sources for same label are independent chains.
            _alias_map_row("Israel", "PAL-1920-1948", source="fao1952", year_start="1920", year_end="1948"),
            _alias_map_row("Israel", "ISR-1948-1967", source="faostat", year_start="1948", year_end="1967"),
            # Baselined deliberate mid-year overlap passes.
            _alias_map_row("Cape Verde", "CPV-1800-1975", source="", year_start="1900", year_end="1975"),
            _alias_map_row("Cape Verde", "CPV-1975-2025", source="", year_start="1975", year_end="2025"),
        ]
        mod = _stage_alias_chain_overlaps(
            tmp_path, monkeypatch, rows, baseline_lines=["cape verde||"]
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 0
        assert "PASS:" in out

    def test_catches_touching_inclusive_boundary_year_and_case_folding(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            _alias_map_row("Botswana", "BEC-1885-1966", year_start="1885", year_end="1966"),
            _alias_map_row("BOTSWANA", "BWA-1966-2025", year_start="1966", year_end="2025"),
        ]
        mod = _stage_alias_chain_overlaps(tmp_path, monkeypatch, rows)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "botswana||faostat" in out
        assert "both cover 1966" in out

    def test_catches_unranged_alias_colliding_with_ranged_alias(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            _alias_map_row("Turkey", "TUR-1913-1914", year_start="1913", year_end="1914"),
            _alias_map_row("Turkey", "TUR-1920-2025", year_start="", year_end=""),
        ]
        mod = _stage_alias_chain_overlaps(tmp_path, monkeypatch, rows)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "turkey||faostat" in out

    def test_catches_same_indicator_scoped_chain_collision(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            _alias_map_row(
                "Biobio",
                "CHL-BI-1976-2018",
                source="whep-lab-latam",
                year_start="1976",
                year_end="2018",
                indicator="yield",
            ),
            _alias_map_row(
                "Biobio",
                "CHL-BI-2018-2025",
                source="whep-lab-latam",
                year_start="2018",
                year_end="2023",
                indicator="yield",
            ),
        ]
        mod = _stage_alias_chain_overlaps(tmp_path, monkeypatch, rows)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "biobio||whep-lab-latam||yield" in out

    def test_rejects_stale_baseline_and_missing_alias_map_exits_2(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            _alias_map_row("Botswana", "BEC-1885-1966", year_start="1885", year_end="1965"),
            _alias_map_row("Botswana", "BWA-1966-2025", year_start="1966", year_end="2025"),
        ]
        mod = _stage_alias_chain_overlaps(
            tmp_path / "stale",
            monkeypatch,
            rows,
            baseline_lines=["botswana||faostat"],
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "baselined chains that no longer overlap" in out
        assert "botswana||faostat" in out

        mod_missing = _stage_alias_chain_overlaps(tmp_path / "missing", monkeypatch, None)
        assert mod_missing.main() == 2
        assert "missing" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# 10. scripts/validate_alias_year_coverage.py
# ---------------------------------------------------------------------------


def _stage_alias_year_coverage(
    tmp_path: Path,
    monkeypatch,
    db_rows: list[dict] | None,
    alias_rows: list[dict] | None,
    baseline_lines: list[str] | None = None,
    *,
    argv: list[str] | None = None,
):
    mod = importlib.import_module("validate_alias_year_coverage")
    db_path = tmp_path / "polities_database.csv"
    alias_path = tmp_path / "label_alias_map.csv"
    if db_rows is not None:
        _write_csv(db_path, POLITY_FIELDS, db_rows)
    if alias_rows is not None:
        _write_csv(alias_path, ALIAS_MAP_FIELDS, alias_rows)
    baseline_path = _write_lines(
        tmp_path / "validate_alias_year_baseline.txt", baseline_lines or []
    )
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "DB", str(db_path))
    monkeypatch.setattr(mod, "ALIAS", str(alias_path))
    monkeypatch.setattr(mod, "BASELINE", str(baseline_path))
    monkeypatch.setattr(
        sys, "argv", ["validate_alias_year_coverage.py", *(argv or [])]
    )
    return mod


class TestValidateAliasYearCoverage:
    def test_within_span_live_ceiling_unranged_and_baselined_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        db_rows = [
            _polity_row("BLX-1850-1999", 1850, 1999, ptype="aggregate"),
            _polity_row("FRA-1958-2025", 1958, 2025),
        ]
        alias_rows = [
            # Strict inclusive end = exclusive end_year - 1 -> clean.
            _alias_map_row("Belux clean", "BLX-1850-1999", year_start="1961", year_end="1998"),
            # Live ceiling polity (end_year == 2025) with year_end == 2025 -> open-ended excluded.
            _alias_map_row("France", "FRA-1958-2025", year_start="1961", year_end="2025"),
            # Unranged alias (blank year_end) -> skipped cleanly.
            _alias_map_row("France unranged", "FRA-1958-2025", year_start="", year_end=""),
            # Baselined dissolved-entity final reporting year overshoot passes.
            _alias_map_row(
                "Belgium-Luxembourg",
                "BLX-1850-1999",
                source="faostat",
                year_start="1961",
                year_end="1999",
                observed_rows="5000",
            ),
        ]
        mod = _stage_alias_year_coverage(
            tmp_path,
            monkeypatch,
            db_rows,
            alias_rows,
            baseline_lines=["Belgium-Luxembourg\tfaostat\tBLX-1850-1999"],
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 0
        assert "excluded: 1 alias rows ending at the 2025 ceiling" in out
        assert "PASS:" in out

    def test_catches_ended_polity_overshoot_and_post_ceiling_2026_overclaim(
        self, tmp_path, monkeypatch, capsys
    ):
        db_rows = [
            _polity_row("BLX-1850-1999", 1850, 1999, ptype="aggregate"),
            _polity_row("AND-1800-2025", 1800, 2025),
        ]
        alias_rows = [
            # Claims exclusive end_year 1999 on ended polity.
            _alias_map_row(
                "Belgium-Luxembourg",
                "BLX-1850-1999",
                year_start="1961",
                year_end="1999",
                observed_rows="42",
            ),
            # Claims 2026 past the 2025 ceiling — NOT excluded by open-ended rule.
            _alias_map_row(
                "Andorra",
                "AND-1800-2025",
                year_start="1961",
                year_end="2026",
                observed_rows="7",
            ),
        ]
        mod = _stage_alias_year_coverage(tmp_path, monkeypatch, db_rows, alias_rows)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert 'NEW: "Belgium-Luxembourg" [faostat] claims to 1999 but BLX-1850-1999 covers only to 1998 (42 observed rows)' in out
        assert 'NEW: "Andorra" [faostat] claims to 2026 but AND-1800-2025 covers only to 2024 (7 observed rows)' in out

    def test_catches_unknown_and_dead_targets(self, tmp_path, monkeypatch, capsys):
        db_rows = [
            _polity_row("RET-1900-2000", 1900, 2000, status="retired"),
            _polity_row("SUP-1900-2000", 1900, 2000, status="superseded"),
        ]
        alias_rows = [
            _alias_map_row("Ghost", "NOPE-1900-2000", year_start="1950", year_end="1960"),
            _alias_map_row("Old A", "RET-1900-2000", year_start="1950", year_end="1960"),
            _alias_map_row("Old B", "SUP-1900-2000", year_start="1950", year_end="1960"),
        ]
        mod = _stage_alias_year_coverage(tmp_path, monkeypatch, db_rows, alias_rows)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert 'UNKNOWN TARGET: "Ghost" [faostat] -> NOPE-1900-2000' in out
        assert 'DEAD TARGET: "Old A" [faostat] -> RET-1900-2000 has wiki_status=\'retired\'' in out
        assert 'DEAD TARGET: "Old B" [faostat] -> SUP-1900-2000 has wiki_status=\'superseded\'' in out

    def test_catches_stale_baseline_and_supports_list_flag(
        self, tmp_path, monkeypatch, capsys
    ):
        db_rows = [
            _polity_row("BLX-1850-1999", 1850, 1999, ptype="aggregate"),
            _polity_row("SUN-1945-1991", 1945, 1991),
        ]
        alias_rows = [
            # Clipped to 1998 -> baseline entry is now stale.
            _alias_map_row("Belgium-Luxembourg", "BLX-1850-1999", year_start="1961", year_end="1998"),
            # Still overclaiming so --list prints it.
            _alias_map_row("USSR", "SUN-1945-1991", year_start="1961", year_end="1991", observed_rows="999"),
        ]
        mod = _stage_alias_year_coverage(
            tmp_path,
            monkeypatch,
            db_rows,
            alias_rows,
            baseline_lines=[
                "Belgium-Luxembourg\tfaostat\tBLX-1850-1999",
                "USSR\tfaostat\tSUN-1945-1991",
            ],
            argv=["--list"],
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "rows=   999" in out
        assert '"Belgium-Luxembourg" [faostat] -> BLX-1850-1999 is baselined but no longer overclaims' in out

    def test_missing_db_or_alias_file_fails_cleanly(
        self, tmp_path, monkeypatch, capsys
    ):
        mod1 = _stage_alias_year_coverage(tmp_path / "nodb", monkeypatch, None, [])
        assert mod1.main() == 1
        assert "missing" in capsys.readouterr().out

        mod2 = _stage_alias_year_coverage(
            tmp_path / "noalias",
            monkeypatch,
            [_polity_row("AAA-1800-2025", 1800, 2025)],
            None,
        )
        assert mod2.main() == 1
        assert "missing" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# 11. scripts/validate_matched_target_territory.py
# ---------------------------------------------------------------------------


LEDGER_FIELDS = [
    "unit_id",
    "country",
    "admin_name",
    "page_polity_code",
    "matched_polity_code",
    "coverage_json",
]


def _stage_matched_target_territory(
    tmp_path: Path,
    monkeypatch,
    db_rows: list[dict] | None,
    gpkg_records: list[dict] | None,
    ledger_rows: list[dict] | None,
    *,
    expected_skips: dict[str, int] | None = None,
):
    mod = importlib.import_module("validate_matched_target_territory")
    poldb_path = tmp_path / "polities_database.csv"
    gpkg_path = tmp_path / "polities_database.gpkg"
    ledger_path = tmp_path / "routing_verdicts.csv"
    if db_rows is not None:
        _write_csv(poldb_path, POLITY_FIELDS, db_rows)
    if gpkg_records is not None:
        _write_gpkg(gpkg_path, gpkg_records)
    if ledger_rows is not None:
        _write_csv(ledger_path, LEDGER_FIELDS, ledger_rows)
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "POLDB", str(poldb_path))
    monkeypatch.setattr(mod, "GPKG", str(gpkg_path))
    monkeypatch.setattr(mod, "LEDGER", str(ledger_path))
    monkeypatch.setattr(
        mod,
        "EXPECTED_SKIPS",
        {
            "coverage_json does not parse": 0,
            "page polity has no polygon": 0,
            "segment target has no polygon": 0,
            "segment years are not integers": 0,
        }
        if expected_skips is None
        else expected_skips,
    )
    return mod


class TestValidateMatchedTargetTerritory:
    def test_valid_dispositions_within_ratio_and_out_of_scope_rows_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        db_rows = [
            _polity_row("ITA-1919-2025", 1919, 2025, ptype="national"),
            _polity_row("ITA-01-1970-2025", 1970, 2025, ptype="subnational"),
            _polity_row("ITA-01-HIST-1861-1970", 1861, 1970, ptype="subnational"),
        ]
        gpkg = [
            # 10x10 national container (~100x subnational) — out of scope when page is national.
            {"polity_code": "ITA-1919-2025", "geometry": _rect(0.0, 0.0, 10.0, 10.0)},
            {"polity_code": "ITA-01-1970-2025", "geometry": _rect(0.0, 0.0, 1.0, 1.0)},
            # 2x area historical territory (<= 3.0x MAX_RATIO).
            {"polity_code": "ITA-01-HIST-1861-1970", "geometry": _rect(0.0, 0.0, 2.0, 1.0)},
        ]
        ledger = [
            {
                "unit_id": "ITA-ITC1",
                "country": "ITA",
                "admin_name": "Piemonte",
                "page_polity_code": "ITA-01-1970-2025",
                "matched_polity_code": "",
                "coverage_json": json.dumps(
                    {
                        "segments": [
                            {
                                "disposition": "matched",
                                "polity_code": "ITA-01-1970-2025",
                                "start_year": 1970,
                                "end_year": 2020,
                            },
                            {
                                "disposition": "back_cast",
                                "polity_code": "ITA-01-HIST-1861-1970",
                                "start_year": 1920,
                                "end_year": 1969,
                            },
                            # Proposed segment with blank polity_code is out of scope.
                            {
                                "disposition": "proposed",
                                "polity_code": "",
                                "start_year": 1861,
                                "end_year": 1919,
                            },
                            # Non-checked disposition ignored.
                            {
                                "disposition": "unmatched",
                                "polity_code": "ITA-1919-2025",
                                "start_year": 1800,
                                "end_year": 1860,
                            },
                        ]
                    }
                ),
            },
            # National page polity is out of scope.
            {
                "unit_id": "ITA-NAT",
                "country": "ITA",
                "admin_name": "Italy",
                "page_polity_code": "ITA-1919-2025",
                "matched_polity_code": "",
                "coverage_json": json.dumps(
                    [
                        {
                            "disposition": "matched",
                            "polity_code": "ITA-1919-2025",
                            "start_year": 1919,
                            "end_year": 2020,
                        }
                    ]
                ),
            },
            # Blank coverage_json is out of scope.
            {
                "unit_id": "ITA-BLANK",
                "country": "ITA",
                "admin_name": "Blank",
                "page_polity_code": "ITA-01-1970-2025",
                "matched_polity_code": "",
                "coverage_json": "",
            },
        ]
        mod = _stage_matched_target_territory(
            tmp_path, monkeypatch, db_rows, gpkg, ledger
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 0
        assert "matched 1, back_cast 1, proposed 0" in out
        assert "PASS:" in out

    def test_catches_oversized_matched_back_cast_and_proposed_targets(
        self, tmp_path, monkeypatch, capsys
    ):
        db_rows = [
            _polity_row("ITA-1919-2025", 1919, 2025, ptype="national"),
            _polity_row("ITA-01-1970-2025", 1970, 2025, ptype="subnational"),
        ]
        gpkg = [
            # 3x3 = ~9x the 1x1 subnational polygon (> 3.0x MAX_RATIO).
            {"polity_code": "ITA-1919-2025", "geometry": _rect(0.0, 0.0, 3.0, 3.0)},
            {"polity_code": "ITA-01-1970-2025", "geometry": _rect(0.0, 0.0, 1.0, 1.0)},
        ]
        ledger = [
            {
                "unit_id": "ITA-ITC1",
                "country": "ITA",
                "admin_name": "Piemonte",
                "page_polity_code": "ITA-01-1970-2025",
                "matched_polity_code": "",
                "coverage_json": json.dumps(
                    [
                        {
                            "disposition": "matched",
                            "polity_code": "ITA-1919-2025",
                            "start_year": 1950,
                            "end_year": 1969,
                        },
                        {
                            "disposition": "back_cast",
                            "polity_code": "ITA-1919-2025",
                            "start_year": 1930,
                            "end_year": 1949,
                        },
                        {
                            "disposition": "proposed",
                            "polity_code": "ITA-1919-2025",
                            "start_year": 1919,
                            "end_year": 1929,
                        },
                    ]
                ),
            }
        ]
        mod = _stage_matched_target_territory(
            tmp_path, monkeypatch, db_rows, gpkg, ledger
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "FAIL: 3 `back_cast`/`matched`/`proposed` segment(s)" in out
        assert "ITA-ITC1 (ITA) 1950-1969 matched -> ITA-1919-2025" in out
        assert "ITA-ITC1 (ITA) 1930-1949 back_cast -> ITA-1919-2025" in out
        assert "ITA-ITC1 (ITA) 1919-1929 proposed -> ITA-1919-2025" in out

    def test_enforces_exact_max_ratio_boundary(self, tmp_path, monkeypatch):
        db_rows = [
            _polity_row("SUB-1900-2025", 1900, 2025, ptype="subnational"),
            _polity_row("OK-1900-2025", 1900, 2025, ptype="national"),
            _polity_row("BIG-1900-2025", 1900, 2025, ptype="national"),
        ]
        # 2.9x vs 3.1x area ratio at identical latitude band [0, 1].
        gpkg = [
            {"polity_code": "SUB-1900-2025", "geometry": _rect(0.0, 0.0, 1.0, 1.0)},
            {"polity_code": "OK-1900-2025", "geometry": _rect(0.0, 0.0, 2.9, 1.0)},
            {"polity_code": "BIG-1900-2025", "geometry": _rect(0.0, 0.0, 3.1, 1.0)},
        ]
        ledger_ok = [
            {
                "unit_id": "U1",
                "country": "AAA",
                "admin_name": "Sub",
                "page_polity_code": "SUB-1900-2025",
                "matched_polity_code": "",
                "coverage_json": json.dumps(
                    [
                        {
                            "disposition": "matched",
                            "polity_code": "OK-1900-2025",
                            "start_year": 1900,
                            "end_year": 2000,
                        }
                    ]
                ),
            }
        ]
        mod_ok = _stage_matched_target_territory(
            tmp_path / "ok", monkeypatch, db_rows, gpkg, ledger_ok
        )
        assert mod_ok.main() == 0

        ledger_big = [
            {
                **ledger_ok[0],
                "coverage_json": json.dumps(
                    [
                        {
                            "disposition": "matched",
                            "polity_code": "BIG-1900-2025",
                            "start_year": 1900,
                            "end_year": 2000,
                        }
                    ]
                ),
            }
        ]
        mod_big = _stage_matched_target_territory(
            tmp_path / "big", monkeypatch, db_rows, gpkg, ledger_big
        )
        assert mod_big.main() == 1

    def test_skip_pins_are_bidirectional_across_all_unmeasurable_categories(
        self, tmp_path, monkeypatch, capsys
    ):
        db_rows = [
            _polity_row("SUB-OK-1900-2025", 1900, 2025, ptype="subnational"),
            _polity_row("SUB-NOGEOM-1900-2025", 1900, 2025, ptype="subnational"),
        ]
        gpkg = [
            {"polity_code": "SUB-OK-1900-2025", "geometry": _rect(0.0, 0.0, 1.0, 1.0)},
        ]
        ledger = [
            # 1) Unparseable coverage_json.
            {
                "unit_id": "U-BADJSON",
                "country": "AAA",
                "admin_name": "BadJson",
                "page_polity_code": "SUB-OK-1900-2025",
                "matched_polity_code": "",
                "coverage_json": "{not json",
            },
            # 2) Page polity has no polygon.
            {
                "unit_id": "U-NOPAGEGEOM",
                "country": "AAA",
                "admin_name": "NoPageGeom",
                "page_polity_code": "SUB-NOGEOM-1900-2025",
                "matched_polity_code": "",
                "coverage_json": "[]",
            },
            # 3) Segment target has no polygon + 4) non-integer segment years.
            {
                "unit_id": "U-SEGSKIPS",
                "country": "AAA",
                "admin_name": "SegSkips",
                "page_polity_code": "SUB-OK-1900-2025",
                "matched_polity_code": "",
                "coverage_json": json.dumps(
                    [
                        {
                            "disposition": "matched",
                            "polity_code": "MISSING-POLY",
                            "start_year": 1900,
                            "end_year": 2000,
                        },
                        {
                            "disposition": "back_cast",
                            "polity_code": "SUB-OK-1900-2025",
                            "start_year": "bad",
                            "end_year": 2000,
                        },
                    ]
                ),
            },
        ]
        # Upward drift from 0 pin fails with all four skip reasons.
        mod = _stage_matched_target_territory(
            tmp_path / "up", monkeypatch, db_rows, gpkg, ledger
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "coverage_json does not parse: 1, pinned 0" in out
        assert "page polity has no polygon: 1, pinned 0" in out
        assert "segment target has no polygon: 1, pinned 0" in out
        assert "segment years are not integers: 1, pinned 0" in out

        # Downward drift when pinned > 0 but actual == 0 also fails.
        mod_down = _stage_matched_target_territory(
            tmp_path / "down",
            monkeypatch,
            db_rows,
            gpkg,
            [],
            expected_skips={
                "coverage_json does not parse": 1,
                "page polity has no polygon": 0,
                "segment target has no polygon": 0,
                "segment years are not integers": 0,
            },
        )
        rc_down = mod_down.main()
        out_down = capsys.readouterr().out
        assert rc_down == 1
        assert "coverage_json does not parse: 0, pinned 1" in out_down

    def test_missing_committed_inputs_fail_cleanly(
        self, tmp_path, monkeypatch, capsys
    ):
        db_rows = [_polity_row("AAA-1900-2025", 1900, 2025)]
        gpkg = [{"polity_code": "AAA-1900-2025", "geometry": _rect(0.0, 0.0, 1.0, 1.0)}]
        for label, args in (
            ("no_ledger", (db_rows, gpkg, None)),
            ("no_gpkg", (db_rows, None, [])),
            ("no_poldb", (None, gpkg, [])),
        ):
            mod = _stage_matched_target_territory(
                tmp_path / label, monkeypatch, *args
            )
            assert mod.main() == 1
            assert "absent" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# 12. scripts/validate_name_labels_single_country.py
# ---------------------------------------------------------------------------


PANEL_NAME_FIELDS = ["country", "unit_id", "admin_name"]


def _stage_name_labels_single_country(
    tmp_path: Path,
    monkeypatch,
    ledger_rows: list[dict] | None,
    panel_name_rows: list[dict] | None,
    alias_rows: list[dict] | None,
):
    mod = importlib.import_module("validate_name_labels_single_country")
    ledger_path = tmp_path / "routing_verdicts.csv"
    names_path = tmp_path / "panel_unit_names.csv"
    aliases_path = tmp_path / "label_alias_map.csv"
    if ledger_rows is not None:
        _write_csv(ledger_path, PANEL_NAME_FIELDS, ledger_rows)
    if panel_name_rows is not None:
        _write_csv(names_path, PANEL_NAME_FIELDS, panel_name_rows)
    if alias_rows is not None:
        _write_csv(aliases_path, ALIAS_MAP_FIELDS, alias_rows)
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "LEDGER", str(ledger_path))
    monkeypatch.setattr(mod, "NAMES", str(names_path))
    monkeypatch.setattr(mod, "ALIASES", str(aliases_path))
    return mod


class TestValidateNameLabelsSingleCountry:
    def test_unique_names_id_keyed_aliases_and_same_country_names_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        ledger = [
            {"country": "ARG", "unit_id": "ARG-SANTACRUZ", "admin_name": "Santa Cruz"},
            {"country": "BOL", "unit_id": "BOL-SANTACRUZ", "admin_name": "Santa Cruz"},
            {"country": "ARG", "unit_id": "ARG-BA", "admin_name": "Buenos Aires"},
            # Two units in the SAME country sharing a name are NOT cross-country shared.
            {"country": "ESP", "unit_id": "ESP-A", "admin_name": "La Palma"},
            {"country": "ESP", "unit_id": "ESP-B", "admin_name": "La Palma"},
        ]
        aliases = [
            # Unique unit name is fine.
            _alias_map_row("Buenos Aires", "ARG-B-1853-2025"),
            # Unit-id keyed alias does NOT collide with shared bare name "Santa Cruz".
            _alias_map_row("ARG-SANTACRUZ", "ARG-Z-1955-2025", source="whep-lab-latam"),
            # Same-country name is fine.
            _alias_map_row("La Palma", "ESP-38-1833-2025"),
            # Qualified name keeps parenthetical under WP-P5 -> distinct from bare "Santa Cruz".
            _alias_map_row("Santa Cruz (Argentina)", "ARG-Z-1955-2025"),
        ]
        mod = _stage_name_labels_single_country(
            tmp_path, monkeypatch, ledger, [], aliases
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 0
        assert "PASS: no alias label names reporting units in two countries" in out
        assert "1 shared unit name(s) checked" in out

    def test_catches_alias_on_name_shared_across_countries_in_ledger(
        self, tmp_path, monkeypatch, capsys
    ):
        ledger = [
            {"country": "ARG", "unit_id": "ARG-SANTACRUZ", "admin_name": "Santa Cruz"},
            {"country": "BOL", "unit_id": "BOL-SANTACRUZ", "admin_name": "Santa Cruz"},
        ]
        aliases = [
            _alias_map_row(
                "Santa Cruz", "ARG-Z-1955-2025", source="juan-subnational"
            ),
        ]
        mod = _stage_name_labels_single_country(
            tmp_path, monkeypatch, ledger, [], aliases
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "FAIL: 1 alias label(s) name reporting units in more than one country" in out
        assert "'santa cruz'" in out
        assert "ARG-SANTACRUZ (ARG)" in out
        assert "BOL-SANTACRUZ (BOL)" in out

    def test_catches_alias_on_name_shared_via_panel_unit_names(
        self, tmp_path, monkeypatch, capsys
    ):
        # Ledger only has Distrito Federal for Brazil; panel_unit_names reveals Mexico too.
        ledger = [
            {"country": "BRA", "unit_id": "BRA-DF", "admin_name": "Distrito Federal"},
            {"country": "MEX", "unit_id": "MEX-CMX", "admin_name": "Ciudad de Mexico"},
        ]
        panel_names = [
            {"country": "MEX", "unit_id": "MEX-CMX", "admin_name": "Distrito Federal"},
        ]
        aliases = [
            _alias_map_row("Distrito Federal", "BRA-DF-1960-2025", source="juan-subnational"),
        ]
        mod = _stage_name_labels_single_country(
            tmp_path, monkeypatch, ledger, panel_names, aliases
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "'distrito federal'" in out
        assert "BRA-DF (BRA)" in out
        assert "MEX-CMX (MEX)" in out

    def test_label_key_folds_accents_case_and_leading_article(
        self, tmp_path, monkeypatch, capsys
    ):
        ledger = [
            {"country": "ARG", "unit_id": "ARG-LR", "admin_name": "La Rioja"},
            {"country": "ESP", "unit_id": "ESP-LO", "admin_name": "La Riója"},
        ]
        aliases = [
            _alias_map_row("The La Rioja", "ARG-F-1853-2025", source="faostat"),
        ]
        mod = _stage_name_labels_single_country(
            tmp_path, monkeypatch, ledger, [], aliases
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "'la rioja'" in out

    def test_missing_ledger_names_or_aliases_fails_cleanly(
        self, tmp_path, monkeypatch, capsys
    ):
        for label, args in (
            ("no_ledger", (None, [], [])),
            ("no_names", ([], None, [])),
            ("no_aliases", ([], [], None)),
        ):
            mod = _stage_name_labels_single_country(
                tmp_path / label, monkeypatch, *args
            )
            assert mod.main() == 1
            assert "is missing" in capsys.readouterr().out
