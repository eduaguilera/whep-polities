"""Comprehensive offline synthetic invariant tests for 12 polity validators (Wave 4).

Each test class exercises both positive (valid synthetic fixtures pass with exit
code 0) and negative (planted defects fail with exit code 1 or 2 and report the
expected diagnostic), plus bidirectional baseline pinning and boundary semantics,
for twelve high-value geometry, period-fit, binding-determinism, shared-polygon,
source-change, coverage, family-order, wiki page-depth, prose-frontmatter, and
subnational-panel routing validators not covered by Wave 1
(``tests/test_validator_invariants.py``), Wave 2
(``tests/test_validator_invariants_wave2.py``), or Wave 3
(``tests/test_validator_invariants_wave3.py``):

1.  ``scripts/validate_polygon_validity.py``
2.  ``scripts/validate_polygon_period_fit.py``
3.  ``scripts/validate_polygon_binding_determinism.py``
4.  ``scripts/validate_shared_polygons.py``
5.  ``scripts/validate_source_change_steps.py``
6.  ``scripts/validate_data_without_geometry.py``
7.  ``scripts/validate_order_decided_families.py``
8.  ``scripts/validate_page_depth.py``
9.  ``scripts/validate_polygon_status_prose.py``
10. ``scripts/validate_routed_units_are_aliased.py``
11. ``scripts/validate_panel_units_shared_polity.py``
12. ``scripts/validate_alias_labels_cross_country.py``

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
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
AUTOIMPROVE_DIR = REPO_ROOT / "pipelines" / "polity-autoimprove"
for _p in (str(SCRIPTS_DIR), str(AUTOIMPROVE_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)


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


def _equal_area_km2(geom) -> float:
    gpd = pytest.importorskip("geopandas")
    gs = gpd.GeoSeries([geom], crs="EPSG:4326").to_crs("ESRI:54034")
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
        gdf = gpd.GeoDataFrame(records, crs="EPSG:4326")
    gdf.to_file(path, driver="GPKG")
    return path


# ---------------------------------------------------------------------------
# 1. scripts/validate_polygon_validity.py
# ---------------------------------------------------------------------------


def _stage_polygon_validity(
    tmp_path: Path,
    monkeypatch,
    csv_rows: list[dict] | None,
    gpkg_records: list[dict] | None,
):
    mod = importlib.import_module("validate_polygon_validity")
    csv_path = tmp_path / "polities_database.csv"
    gpkg_path = tmp_path / "polities_database.gpkg"
    if csv_rows is not None:
        _write_csv(csv_path, POLITY_FIELDS, csv_rows)
    if gpkg_records is not None:
        _write_gpkg(gpkg_path, gpkg_records)
    monkeypatch.setattr(mod, "CSV_PATH", str(csv_path))
    monkeypatch.setattr(mod, "GPKG_PATH", str(gpkg_path))
    return mod


class TestValidatePolygonValidity:
    def test_valid_polygons_and_multipolygons_with_holes_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        shapely_geom = pytest.importorskip("shapely.geometry")
        with_hole = shapely_geom.Polygon(
            [(0, 0), (4, 0), (4, 4), (0, 4), (0, 0)],
            [[(1, 1), (1, 2), (2, 2), (2, 1), (1, 1)]],
        )
        multi = shapely_geom.MultiPolygon([_rect(10, 0, 11, 1), _rect(12, 0, 13, 1)])
        csv_rows = [
            _polity_row("AAA-1800-2025", polygon_source="cshapes-2.0"),
            _polity_row("BBB-1800-2025", polygon_source="gadm-4.1-adm0"),
            _polity_row("CCC-1800-2025", polygon_source="constructed"),
        ]
        gpkg = [
            {"polity_code": "AAA-1800-2025", "geometry": _rect(0, 10, 1, 11)},
            {"polity_code": "BBB-1800-2025", "geometry": with_hole},
            {"polity_code": "CCC-1800-2025", "geometry": multi},
        ]
        mod = _stage_polygon_validity(tmp_path, monkeypatch, csv_rows, gpkg)
        assert mod.main() == 0
        out = capsys.readouterr().out
        assert "polygons: 3" in out
        assert "invalid: 0" in out
        assert "PASS: all polygons are GEOS-valid" in out

    def test_catches_self_intersecting_bowtie_and_reports_source(
        self, tmp_path, monkeypatch, capsys
    ):
        shapely_geom = pytest.importorskip("shapely.geometry")
        bowtie = shapely_geom.Polygon([(0, 0), (2, 2), (2, 0), (0, 2), (0, 0)])
        assert not bowtie.is_valid
        csv_rows = [
            _polity_row("GOOD-1800-2025", polygon_source="cshapes-2.0"),
            _polity_row("BAD-1800-2025", polygon_source="cliopatria"),
        ]
        gpkg = [
            {"polity_code": "GOOD-1800-2025", "geometry": _rect(5, 5, 6, 6)},
            {"polity_code": "BAD-1800-2025", "geometry": bowtie},
        ]
        mod = _stage_polygon_validity(tmp_path, monkeypatch, csv_rows, gpkg)
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "invalid: 1" in out
        assert "NEW invalid polygon: BAD-1800-2025 from 'cliopatria'" in out
        assert "GOOD-1800-2025" not in out

    def test_catches_hole_outside_shell_and_nested_shells_with_sorted_counts(
        self, tmp_path, monkeypatch, capsys
    ):
        shapely_geom = pytest.importorskip("shapely.geometry")
        hole_outside = shapely_geom.Polygon(
            [(0, 0), (2, 0), (2, 2), (0, 2), (0, 0)],
            [[(5, 5), (6, 5), (6, 6), (5, 6), (5, 5)]],
        )
        nested = shapely_geom.MultiPolygon(
            [_rect(10, 10, 14, 14), _rect(11, 11, 13, 13)]
        )
        bowtie = shapely_geom.Polygon([(20, 0), (22, 2), (22, 0), (20, 2), (20, 0)])
        csv_rows = [
            _polity_row("B1-1800-2025", polygon_source="src-b"),
            _polity_row("A1-1800-2025", polygon_source="src-a"),
            _polity_row("A2-1800-2025", polygon_source="src-a"),
        ]
        gpkg = [
            {"polity_code": "B1-1800-2025", "geometry": hole_outside},
            {"polity_code": "A1-1800-2025", "geometry": nested},
            {"polity_code": "A2-1800-2025", "geometry": bowtie},
        ]
        mod = _stage_polygon_validity(tmp_path, monkeypatch, csv_rows, gpkg)
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "invalid: 3" in out
        assert "NEW invalid polygon: A1-1800-2025 from 'src-a'" in out
        assert "NEW invalid polygon: A2-1800-2025 from 'src-a'" in out
        assert "NEW invalid polygon: B1-1800-2025 from 'src-b'" in out
        # src-a (2) must appear before src-b (1)
        assert out.index("src-a") < out.index("src-b")

    def test_unknown_csv_code_reports_none_source_bucket(
        self, tmp_path, monkeypatch, capsys
    ):
        shapely_geom = pytest.importorskip("shapely.geometry")
        bowtie = shapely_geom.Polygon([(0, 0), (2, 2), (2, 0), (0, 2), (0, 0)])
        mod = _stage_polygon_validity(
            tmp_path,
            monkeypatch,
            [_polity_row("OTHER-1800-2025", polygon_source="cshapes-2.0")],
            [{"polity_code": "ORPHAN-1800-2025", "geometry": bowtie}],
        )
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "NEW invalid polygon: ORPHAN-1800-2025 from ''" in out
        assert "(none)" in out

    def test_null_and_empty_geometries_ignored_and_empty_frame_passes(
        self, tmp_path, monkeypatch, capsys
    ):
        shapely_geom = pytest.importorskip("shapely.geometry")
        csv_rows = [
            _polity_row("NULL-1800-2025"),
            _polity_row("EMPTY-1800-2025"),
        ]
        gpkg = [
            {"polity_code": "NULL-1800-2025", "geometry": None},
            {"polity_code": "EMPTY-1800-2025", "geometry": shapely_geom.Polygon()},
        ]
        mod = _stage_polygon_validity(tmp_path, monkeypatch, csv_rows, gpkg)
        assert mod.main() == 0
        out = capsys.readouterr().out
        assert "polygons: 0" in out
        assert "invalid: 0" in out
        assert "PASS:" in out

    def test_missing_gpkg_or_csv_skips_with_exit_zero(
        self, tmp_path, monkeypatch, capsys
    ):
        mod1 = _stage_polygon_validity(tmp_path / "nogpkg", monkeypatch, [], None)
        assert mod1.main() == 0
        assert "SKIP:" in capsys.readouterr().out

        mod2 = _stage_polygon_validity(
            tmp_path / "nocsv",
            monkeypatch,
            None,
            [{"polity_code": "AAA-1800-2025", "geometry": _rect(0, 0, 1, 1)}],
        )
        assert mod2.main() == 0
        assert "SKIP:" in capsys.readouterr().out

    def test_native_validity_checked_without_silent_repair(
        self, tmp_path, monkeypatch, capsys
    ):
        """A self-touching figure-eight valid after buffer(0) must still fail natively."""
        shapely_geom = pytest.importorskip("shapely.geometry")
        fig8 = shapely_geom.Polygon(
            [(0, 0), (1, 0), (1, 1), (2, 1), (2, 2), (1, 2), (1, 1), (0, 1), (0, 0)]
        )
        assert not fig8.is_valid
        assert fig8.buffer(0).is_valid
        mod = _stage_polygon_validity(
            tmp_path,
            monkeypatch,
            [_polity_row("FIG-1800-2025", polygon_source="constructed")],
            [{"polity_code": "FIG-1800-2025", "geometry": fig8}],
        )
        assert mod.main() == 1
        assert "NEW invalid polygon: FIG-1800-2025" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# 2. scripts/validate_polygon_period_fit.py
# ---------------------------------------------------------------------------

INDEX_FIELDS = ["source", "feature_id", "start_year", "end_year", "area_km2"]


def _stage_period_fit(
    tmp_path: Path,
    monkeypatch,
    csv_rows: list[dict],
    index_rows: list[dict] | None,
    gpkg_records: list[dict] | None = None,
    *,
    wiki_pages: dict[str, str] | None = None,
    baseline: frozenset[str] = frozenset(),
):
    mod = importlib.import_module("validate_polygon_period_fit")
    csv_path = _write_csv(tmp_path / "polities_database.csv", POLITY_FIELDS, csv_rows)
    index_path = tmp_path / "polygon_feature_index.csv"
    if index_rows is not None:
        _write_csv(index_path, INDEX_FIELDS, index_rows)
    gpkg_path = tmp_path / "polities_database.gpkg"
    if gpkg_records is not None:
        _write_gpkg(gpkg_path, gpkg_records)
    wiki_dir = tmp_path / "wiki_polities"
    wiki_dir.mkdir(parents=True, exist_ok=True)
    for code, text in (wiki_pages or {}).items():
        (wiki_dir / f"{code.lower()}.md").write_text(text, encoding="utf-8")
    monkeypatch.setattr(mod, "CSV_PATH", str(csv_path))
    monkeypatch.setattr(mod, "INDEX", str(index_path))
    monkeypatch.setattr(mod, "GPKG", str(gpkg_path))
    monkeypatch.setattr(mod, "WIKI", str(wiki_dir))
    monkeypatch.setattr(mod, "BASELINE", baseline)
    return mod


class TestValidatePolygonPeriodFit:
    def test_in_span_temporal_and_non_temporal_bindings_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        csv_rows = [
            _polity_row(
                "AAA-1900-1950",
                1900,
                1950,
                polygon_source="cshapes-2.0",
                polygon_feature_id="100",
                polygon_feature_year="1900",
            ),
            # Non-temporal source with out-of-span modern vintage is allowed.
            _polity_row(
                "BBB-1800-1850",
                1800,
                1850,
                polygon_source="gadm-4.1-adm0",
                polygon_feature_id="BBB",
                polygon_feature_year="2020",
            ),
        ]
        index_rows = [
            {"source": "cshapes-2.0", "feature_id": "100", "start_year": "1886", "end_year": "1899", "area_km2": "50000"},
            {"source": "cshapes-2.0", "feature_id": "100", "start_year": "1900", "end_year": "1950", "area_km2": "80000"},
            {"source": "gadm-4.1-adm0", "feature_id": "BBB", "start_year": "1800", "end_year": "1850", "area_km2": "10000"},
            {"source": "gadm-4.1-adm0", "feature_id": "BBB", "start_year": "2020", "end_year": "2025", "area_km2": "90000"},
        ]
        mod = _stage_period_fit(tmp_path, monkeypatch, csv_rows, index_rows)
        assert mod.main() == 0
        out = capsys.readouterr().out
        assert "0 flagged, 0 baselined" in out
        assert "PASS:" in out

    def test_signal_a_catches_out_of_span_vintage_with_differently_sized_alternative(
        self, tmp_path, monkeypatch, capsys
    ):
        csv_rows = [
            _polity_row(
                "LAG-1910-1930",
                1910,
                1930,
                polygon_source="cshapes-2.0",
                polygon_feature_id="200",
                polygon_feature_year="1900",  # predecessor's step
            )
        ]
        index_rows = [
            {"source": "cshapes-2.0", "feature_id": "200", "start_year": "1890", "end_year": "1909", "area_km2": "100000"},
            {"source": "cshapes-2.0", "feature_id": "200", "start_year": "1910", "end_year": "1930", "area_km2": "150000"},
        ]
        mod = _stage_period_fit(tmp_path, monkeypatch, csv_rows, index_rows)
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "A LAG-1910-1930: covers 1910-1929 but polygon_feature_year=1900 is OUTSIDE" in out
        assert "+50.0%" in out
        assert "[the page declares no proxy or vintage note]" in out

    def test_signal_a_exclusive_end_year_boundary_and_two_percent_tolerance(
        self, tmp_path, monkeypatch, capsys
    ):
        """fy == end_year IS out-of-span (exclusive end_year); <=2% diff stays silent."""
        csv_rows = [
            # fy == end_year (1920) -> out of [1900, 1920), >2% diff -> MUST FAIL
            _polity_row(
                "END-1900-1920",
                1900,
                1920,
                polygon_source="cshapes-europe",
                polygon_feature_id="10",
                polygon_feature_year="1920",
            ),
            # fy == 1890 out of [1900, 1920), but in-span step differs by only 1.5% -> PASS
            _polity_row(
                "SMALL-1900-1920",
                1900,
                1920,
                polygon_source="cliopatria",
                polygon_feature_id="20",
                polygon_feature_year="1890",
            ),
        ]
        index_rows = [
            {"source": "cshapes-europe", "feature_id": "10", "start_year": "1900", "end_year": "1919", "area_km2": "100000"},
            {"source": "cshapes-europe", "feature_id": "10", "start_year": "1920", "end_year": "1940", "area_km2": "120000"},
            {"source": "cliopatria", "feature_id": "20", "start_year": "1880", "end_year": "1899", "area_km2": "100000"},
            {"source": "cliopatria", "feature_id": "20", "start_year": "1900", "end_year": "1920", "area_km2": "101500"},
        ]
        mod = _stage_period_fit(tmp_path, monkeypatch, csv_rows, index_rows)
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "A END-1900-1920:" in out
        assert "SMALL-1900-1920" not in out

    def test_signal_a_declares_proxy_suppresses_missing_note_annotation_only(
        self, tmp_path, monkeypatch, capsys
    ):
        """A page declaring proxy still fails unless baselined, but omits the missing-note tag."""
        csv_rows = [
            _polity_row(
                "PRX-1910-1930",
                1910,
                1930,
                polygon_source="cshapes-2.0",
                polygon_feature_id="300",
                polygon_feature_year="1900",
            )
        ]
        index_rows = [
            {"source": "cshapes-2.0", "feature_id": "300", "start_year": "1890", "end_year": "1909", "area_km2": "100000"},
            {"source": "cshapes-2.0", "feature_id": "300", "start_year": "1910", "end_year": "1930", "area_km2": "140000"},
        ]
        mod = _stage_period_fit(
            tmp_path,
            monkeypatch,
            csv_rows,
            index_rows,
            wiki_pages={"PRX-1910-1930": "---\npolygon_status: proxy\n---\n"},
        )
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "A PRX-1910-1930:" in out
        assert "[the page declares no proxy or vintage note]" not in out

    def test_signal_b_catches_duplicate_binding_when_alternative_step_covers_later_row(
        self, tmp_path, monkeypatch, capsys
    ):
        poly = _rect(0.0, 0.0, 1.0, 1.0)
        km2 = _equal_area_km2(poly)
        csv_rows = [
            _polity_row(
                "DUP-1900-1930",
                1900,
                1930,
                polygon_source="cshapes-2.0",
                polygon_feature_id="50",
                polygon_feature_year="1900",
            ),
            _polity_row(
                "DUP-1930-1960",
                1930,
                1960,
                polygon_source="cshapes-2.0",
                polygon_feature_id="50",
                polygon_feature_year="1900",
            ),
        ]
        index_rows = [
            {"source": "cshapes-2.0", "feature_id": "50", "start_year": "1900", "end_year": "1929", "area_km2": f"{km2:.1f}"},
            {"source": "cshapes-2.0", "feature_id": "50", "start_year": "1930", "end_year": "1960", "area_km2": f"{km2 * 1.5:.1f}"},
        ]
        gpkg = [
            {
                "polity_code": "DUP-1900-1930",
                "wiki_status": "verified",
                "start_year": 1900,
                "polygon_source": "cshapes-2.0",
                "polygon_feature_id": "50",
                "polygon_feature_year": 1900,
                "geometry": poly,
            },
            {
                "polity_code": "DUP-1930-1960",
                "wiki_status": "verified",
                "start_year": 1930,
                "polygon_source": "cshapes-2.0",
                "polygon_feature_id": "50",
                "polygon_feature_year": 1900,
                "geometry": poly,
            },
        ]
        mod = _stage_period_fit(
            tmp_path,
            monkeypatch,
            csv_rows,
            index_rows,
            gpkg,
            # Baseline Signal A so we verify Signal B fires independently too
            baseline=frozenset({"A:DUP-1930-1960"}),
        )
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "B DUP-1900-1930 / DUP-1930-1960: identical geometry" in out
        assert "covers the later row" in out

    def test_signal_b_allows_shared_geometry_without_alternative_or_distinct_bindings(
        self, tmp_path, monkeypatch, capsys
    ):
        poly = _rect(0.0, 0.0, 1.0, 1.0)
        km2 = _equal_area_km2(poly)
        csv_rows = [
            # Decolonisation: same binding & geometry, alternative step has same size (<2%)
            _polity_row("DEC-1920-1960", 1920, 1960, polygon_source="cshapes-2.0", polygon_feature_id="70", polygon_feature_year="1920"),
            _polity_row("DEC-1960-2025", 1960, 2025, polygon_source="cshapes-2.0", polygon_feature_id="70", polygon_feature_year="1920"),
            # Distinct bindings producing identical geometry -> Signal B ignores
            _polity_row("DIS-1900-1950", 1900, 1950, polygon_source="cshapes-2.0", polygon_feature_id="80", polygon_feature_year="1900"),
            _polity_row("DIS-1950-2000", 1950, 2000, polygon_source="cshapes-2.0", polygon_feature_id="80", polygon_feature_year="1950"),
        ]
        index_rows = [
            {"source": "cshapes-2.0", "feature_id": "70", "start_year": "1920", "end_year": "1959", "area_km2": f"{km2:.1f}"},
            {"source": "cshapes-2.0", "feature_id": "70", "start_year": "1960", "end_year": "2025", "area_km2": f"{km2 * 1.005:.1f}"},
            {"source": "cshapes-2.0", "feature_id": "80", "start_year": "1900", "end_year": "1949", "area_km2": f"{km2:.1f}"},
            {"source": "cshapes-2.0", "feature_id": "80", "start_year": "1950", "end_year": "2000", "area_km2": f"{km2 * 2.0:.1f}"},
        ]
        gpkg = [
            {"polity_code": "DEC-1920-1960", "wiki_status": "verified", "start_year": 1920, "polygon_source": "cshapes-2.0", "polygon_feature_id": "70", "polygon_feature_year": 1920, "geometry": poly},
            {"polity_code": "DEC-1960-2025", "wiki_status": "verified", "start_year": 1960, "polygon_source": "cshapes-2.0", "polygon_feature_id": "70", "polygon_feature_year": 1920, "geometry": poly},
            {"polity_code": "DIS-1900-1950", "wiki_status": "verified", "start_year": 1900, "polygon_source": "cshapes-2.0", "polygon_feature_id": "80", "polygon_feature_year": 1900, "geometry": poly},
            {"polity_code": "DIS-1950-2000", "wiki_status": "verified", "start_year": 1950, "polygon_source": "cshapes-2.0", "polygon_feature_id": "80", "polygon_feature_year": 1950, "geometry": poly},
        ]
        mod = _stage_period_fit(tmp_path, monkeypatch, csv_rows, index_rows, gpkg)
        assert mod.main() == 0
        assert "PASS:" in capsys.readouterr().out

    def test_dead_rows_exempt_from_both_signals(self, tmp_path, monkeypatch, capsys):
        poly = _rect(0.0, 0.0, 1.0, 1.0)
        km2 = _equal_area_km2(poly)
        csv_rows = [
            _polity_row("DED-1900-1930", 1900, 1930, status="retired", polygon_source="cshapes-2.0", polygon_feature_id="90", polygon_feature_year="1890"),
            _polity_row("DED-1930-1960", 1930, 1960, status="superseded", polygon_source="cshapes-2.0", polygon_feature_id="90", polygon_feature_year="1890"),
        ]
        index_rows = [
            {"source": "cshapes-2.0", "feature_id": "90", "start_year": "1880", "end_year": "1899", "area_km2": f"{km2:.1f}"},
            {"source": "cshapes-2.0", "feature_id": "90", "start_year": "1900", "end_year": "1960", "area_km2": f"{km2 * 3.0:.1f}"},
        ]
        gpkg = [
            {"polity_code": "DED-1900-1930", "wiki_status": "retired", "start_year": 1900, "polygon_source": "cshapes-2.0", "polygon_feature_id": "90", "polygon_feature_year": 1890, "geometry": poly},
            {"polity_code": "DED-1930-1960", "wiki_status": "superseded", "start_year": 1930, "polygon_source": "cshapes-2.0", "polygon_feature_id": "90", "polygon_feature_year": 1890, "geometry": poly},
        ]
        mod = _stage_period_fit(tmp_path, monkeypatch, csv_rows, index_rows, gpkg)
        assert mod.main() == 0
        assert "0 flagged, 0 baselined" in capsys.readouterr().out

    def test_bidirectional_baseline_accepts_observed_and_rejects_stale(
        self, tmp_path, monkeypatch, capsys
    ):
        csv_rows = [
            _polity_row("OKB-1910-1930", 1910, 1930, polygon_source="cshapes-2.0", polygon_feature_id="400", polygon_feature_year="1900"),
        ]
        index_rows = [
            {"source": "cshapes-2.0", "feature_id": "400", "start_year": "1890", "end_year": "1909", "area_km2": "100000"},
            {"source": "cshapes-2.0", "feature_id": "400", "start_year": "1910", "end_year": "1930", "area_km2": "150000"},
        ]
        mod = _stage_period_fit(
            tmp_path / "pass",
            monkeypatch,
            csv_rows,
            index_rows,
            baseline=frozenset({"A:OKB-1910-1930"}),
        )
        assert mod.main() == 0
        assert "1 flagged, 1 baselined" in capsys.readouterr().out

        mod_stale = _stage_period_fit(
            tmp_path / "stale",
            monkeypatch,
            csv_rows,
            index_rows,
            baseline=frozenset({"A:OKB-1910-1930", "A:FIXED-1910-1930"}),
        )
        assert mod_stale.main() == 1
        assert "A:FIXED-1910-1930 is baselined but no longer flagged" in capsys.readouterr().out

    def test_missing_index_skips_with_exit_zero(self, tmp_path, monkeypatch, capsys):
        mod = _stage_period_fit(tmp_path, monkeypatch, [], None)
        assert mod.main() == 0
        assert "SKIP:" in capsys.readouterr().out

    def test_missing_gpkg_still_runs_signal_a(self, tmp_path, monkeypatch, capsys):
        csv_rows = [
            _polity_row("NOG-1910-1930", 1910, 1930, polygon_source="cshapes-2.0", polygon_feature_id="500", polygon_feature_year="1900"),
        ]
        index_rows = [
            {"source": "cshapes-2.0", "feature_id": "500", "start_year": "1890", "end_year": "1909", "area_km2": "100000"},
            {"source": "cshapes-2.0", "feature_id": "500", "start_year": "1910", "end_year": "1930", "area_km2": "200000"},
        ]
        mod = _stage_period_fit(tmp_path, monkeypatch, csv_rows, index_rows, gpkg_records=None)
        assert mod.main() == 1
        assert "A NOG-1910-1930:" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# 3. scripts/validate_polygon_binding_determinism.py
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
        "cliopatria": {
            "file": "data/geodata/cliopatria.geojson",
            "id_type": "str",
            "temporal": {"match_year": "exact_start"},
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
    sources_cfg: dict | None = None,
    baseline: dict[str, str] | None = None,
):
    mod = importlib.import_module("validate_polygon_binding_determinism")
    csv_path = _write_csv(
        tmp_path / "data/final/polities_database.csv", POLITY_FIELDS, csv_rows
    )
    sources_path = tmp_path / "scripts/sources.yaml"
    sources_path.parent.mkdir(parents=True, exist_ok=True)
    sources_path.write_text(
        yaml.safe_dump(sources_cfg or DEFAULT_SOURCES_CFG), encoding="utf-8"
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


class TestValidatePolygonBindingDeterminism:
    def test_unique_match_within_and_exact_start_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        csv_rows = [
            _polity_row(
                "AAA-1900-1950",
                1900,
                1950,
                polygon_source="cshapes-2.0",
                polygon_feature_id="365.0",
                polygon_feature_year="1925",
            ),
            _polity_row(
                "BBB-1800-1850",
                1800,
                1850,
                polygon_source="cliopatria",
                polygon_feature_id="Kingdom_B",
                polygon_feature_year="1820",
            ),
        ]
        index_rows = [
            {"source": "cshapes-2.0", "feature_id": "365", "start_year": "1900", "end_year": "1950", "start_date": "1900-01-01", "end_date": "1950-12-31", "area_km2": "500000"},
            {"source": "cliopatria", "feature_id": "Kingdom_B", "start_year": "1820", "end_year": "1850", "start_date": "", "end_date": "", "area_km2": "100000"},
            {"source": "cliopatria", "feature_id": "Kingdom_B", "start_year": "1800", "end_year": "1840", "start_date": "", "end_date": "", "area_km2": "90000"},
        ]
        mod = _stage_binding_determinism(tmp_path, monkeypatch, csv_rows, index_rows)
        assert mod.main() == 0
        out = capsys.readouterr().out
        assert "bindings resolved against a source: 2" in out
        assert "order-dependent: 0" in out
        assert "PASS:" in out

    def test_exact_start_year_tiebreak_disambiguates_overlapping_candidates(
        self, tmp_path, monkeypatch, capsys
    ):
        """Two steps contain 1920, but ONLY ONE starts in 1920 -> deterministic."""
        csv_rows = [
            _polity_row(
                "TIE-1920-1940",
                1920,
                1940,
                polygon_source="cshapes-2.0",
                polygon_feature_id="100",
                polygon_feature_year="1920",
            )
        ]
        index_rows = [
            {"source": "cshapes-2.0", "feature_id": "100", "start_year": "1910", "end_year": "1920", "start_date": "1910-01-01", "end_date": "1920-06-01", "area_km2": "100000"},
            {"source": "cshapes-2.0", "feature_id": "100", "start_year": "1920", "end_year": "1940", "start_date": "1920-06-02", "end_date": "1940-12-31", "area_km2": "120000"},
        ]
        mod = _stage_binding_determinism(tmp_path, monkeypatch, csv_rows, index_rows)
        assert mod.main() == 0
        assert "PASS:" in capsys.readouterr().out

    def test_catches_order_dependence_for_zero_or_multiple_exact_starts(
        self, tmp_path, monkeypatch, capsys
    ):
        csv_rows = [
            # Two steps contain 1915, NEITHER starts in 1915 -> zero exact starts
            _polity_row("ZERO-1910-1920", 1910, 1920, polygon_source="cshapes-2.0", polygon_feature_id="10", polygon_feature_year="1915"),
            # Two steps BOTH start in 1919 -> multiple exact starts
            _polity_row("MULT-1919-1920", 1919, 1920, polygon_source="cshapes-2.0", polygon_feature_id="20", polygon_feature_year="1919"),
        ]
        index_rows = [
            {"source": "cshapes-2.0", "feature_id": "10", "start_year": "1910", "end_year": "1920", "start_date": "1910-01-01", "end_date": "1920-01-01", "area_km2": "50000"},
            {"source": "cshapes-2.0", "feature_id": "10", "start_year": "1912", "end_year": "1918", "start_date": "1912-01-01", "end_date": "1918-01-01", "area_km2": "60000"},
            {"source": "cshapes-2.0", "feature_id": "20", "start_year": "1919", "end_year": "1919", "start_date": "1919-01-01", "end_date": "1919-06-30", "area_km2": "70000"},
            {"source": "cshapes-2.0", "feature_id": "20", "start_year": "1919", "end_year": "1920", "start_date": "1919-07-01", "end_date": "1920-06-01", "area_km2": "80000"},
        ]
        mod = _stage_binding_determinism(tmp_path, monkeypatch, csv_rows, index_rows)
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "ZERO-1910-1920" in out
        assert "no candidate starts in the queried year, so the FIRST of 2 is taken" in out
        assert "MULT-1919-1920" in out
        assert "2 candidates start in the queried year, so the FIRST is taken" in out

    def test_polygon_feature_date_unique_hit_resolves_tie_and_ambiguous_date_fails(
        self, tmp_path, monkeypatch, capsys
    ):
        index_rows = [
            {"source": "cshapes-2.0", "feature_id": "290", "start_year": "1919", "end_year": "1919", "start_date": "1919-06-28", "end_date": "1919-09-09", "area_km2": "177762"},
            {"source": "cshapes-2.0", "feature_id": "290", "start_year": "1919", "end_year": "1920", "start_date": "1919-09-10", "end_date": "1920-10-06", "area_km2": "256575"},
        ]
        # Unique date hit (with slash format normalized by iso_date) -> PASS
        mod_ok = _stage_binding_determinism(
            tmp_path / "ok",
            monkeypatch,
            [
                _polity_row(
                    "POL-1919-1920",
                    1919,
                    1920,
                    polygon_source="cshapes-2.0",
                    polygon_feature_id="290",
                    polygon_feature_year="1919",
                    polygon_feature_date="1919/09/10",
                )
            ],
            index_rows,
        )
        assert mod_ok.main() == 0
        assert "PASS:" in capsys.readouterr().out

        # Date outside all spans -> falls back to year tie-break -> still order-dependent -> FAIL
        mod_miss = _stage_binding_determinism(
            tmp_path / "miss",
            monkeypatch,
            [
                _polity_row(
                    "POL-1919-1920",
                    1919,
                    1920,
                    polygon_source="cshapes-2.0",
                    polygon_feature_id="290",
                    polygon_feature_year="1919",
                    polygon_feature_date="1919-01-01",
                )
            ],
            index_rows,
        )
        assert mod_miss.main() == 1
        assert "date=1919-01-01" in capsys.readouterr().out

        # Two overlapping date spans both contain 1919-09-09 -> still order-dependent -> FAIL
        overlap_index = [
            {"source": "cshapes-2.0", "feature_id": "290", "start_year": "1919", "end_year": "1919", "start_date": "1919-06-28", "end_date": "1919-09-10", "area_km2": "177762"},
            {"source": "cshapes-2.0", "feature_id": "290", "start_year": "1919", "end_year": "1920", "start_date": "1919-09-08", "end_date": "1920-10-06", "area_km2": "256575"},
        ]
        mod_amb = _stage_binding_determinism(
            tmp_path / "amb",
            monkeypatch,
            [
                _polity_row(
                    "POL-1919-1920",
                    1919,
                    1920,
                    polygon_source="cshapes-2.0",
                    polygon_feature_id="290",
                    polygon_feature_year="1919",
                    polygon_feature_date="1919-09-09",
                )
            ],
            overlap_index,
        )
        assert mod_amb.main() == 1
        assert "date=1919-09-09" in capsys.readouterr().out

    def test_baseline_bidirectional_accepts_observed_and_rejects_resolved(
        self, tmp_path, monkeypatch, capsys
    ):
        index_rows = [
            {"source": "cshapes-2.0", "feature_id": "11", "start_year": "1900", "end_year": "1920", "start_date": "", "end_date": "", "area_km2": "50000"},
            {"source": "cshapes-2.0", "feature_id": "11", "start_year": "1900", "end_year": "1920", "start_date": "", "end_date": "", "area_km2": "60000"},
            {"source": "cshapes-2.0", "feature_id": "12", "start_year": "1900", "end_year": "1920", "start_date": "", "end_date": "", "area_km2": "70000"},
        ]
        csv_rows = [
            _polity_row("AMB-1900-1920", 1900, 1920, polygon_source="cshapes-2.0", polygon_feature_id="11", polygon_feature_year="1900"),
            _polity_row("DET-1900-1920", 1900, 1920, polygon_source="cshapes-2.0", polygon_feature_id="12", polygon_feature_year="1900"),
        ]
        mod_ok = _stage_binding_determinism(
            tmp_path / "ok",
            monkeypatch,
            csv_rows,
            index_rows,
            baseline={"AMB-1900-1920": "known tie"},
        )
        assert mod_ok.main() == 0
        assert "order-dependent: 1" in capsys.readouterr().out

        mod_stale = _stage_binding_determinism(
            tmp_path / "stale",
            monkeypatch,
            csv_rows,
            index_rows,
            baseline={"AMB-1900-1920": "known tie", "DET-1900-1920": "now resolved"},
        )
        assert mod_stale.main() == 1
        assert "DET-1900-1920 is baselined as order-dependent but is not any more" in capsys.readouterr().out

    def test_check_claimed_identity_passes_when_candidates_match_claimed_area(
        self, tmp_path, monkeypatch, capsys
    ):
        index_rows = [
            {"source": "cshapes-2.0", "feature_id": "404", "start_year": "1886", "end_year": "1974", "start_date": "", "end_date": "", "area_km2": "33242.1"},
            {"source": "cshapes-2.0", "feature_id": "404", "start_year": "1886", "end_year": "1974", "start_date": "", "end_date": "", "area_km2": "33241.9"},
        ]
        csv_rows = [
            _polity_row("GNB-1886-1974", 1886, 1974, polygon_source="cshapes-2.0", polygon_feature_id="404", polygon_feature_year="1886"),
        ]
        mod = _stage_binding_determinism(
            tmp_path,
            monkeypatch,
            csv_rows,
            index_rows,
            baseline={"GNB-1886-1974": "2 identical candidates at year 1886, all 33,242 km2"},
        )
        assert mod.main() == 0
        out = capsys.readouterr().out
        assert "baseline identical-area claims re-derived from the index: 1" in out
        assert "PASS:" in out

    def test_check_claimed_identity_catches_divergent_candidate_areas(
        self, tmp_path, monkeypatch, capsys
    ):
        index_rows = [
            {"source": "cshapes-2.0", "feature_id": "404", "start_year": "1886", "end_year": "1974", "start_date": "", "end_date": "", "area_km2": "33242"},
            {"source": "cshapes-2.0", "feature_id": "404", "start_year": "1886", "end_year": "1974", "start_date": "", "end_date": "", "area_km2": "35900"},
        ]
        csv_rows = [
            _polity_row("GNB-1886-1974", 1886, 1974, polygon_source="cshapes-2.0", polygon_feature_id="404", polygon_feature_year="1886"),
        ]
        mod = _stage_binding_determinism(
            tmp_path,
            monkeypatch,
            csv_rows,
            index_rows,
            baseline={"GNB-1886-1974": "2 identical candidates at year 1886, all 33,242 km2"},
        )
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "GNB-1886-1974: the baseline says its 2 candidates are all 33,242 km2" in out
        assert "[33242, 35900]" in out

    def test_check_claimed_identity_catches_stale_claimed_area_figure(
        self, tmp_path, monkeypatch, capsys
    ):
        index_rows = [
            {"source": "cshapes-2.0", "feature_id": "404", "start_year": "1886", "end_year": "1974", "start_date": "", "end_date": "", "area_km2": "40000"},
            {"source": "cshapes-2.0", "feature_id": "404", "start_year": "1886", "end_year": "1974", "start_date": "", "end_date": "", "area_km2": "40000"},
        ]
        csv_rows = [
            _polity_row("GNB-1886-1974", 1886, 1974, polygon_source="cshapes-2.0", polygon_feature_id="404", polygon_feature_year="1886"),
        ]
        mod = _stage_binding_determinism(
            tmp_path,
            monkeypatch,
            csv_rows,
            index_rows,
            baseline={"GNB-1886-1974": "2 identical candidates at year 1886, all 33,242 km2"},
        )
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "candidates still agree with each other at 40,000 km2" in out
        assert "the note is stale" in out

    def test_unverifiable_source_reports_partial_pass_without_spurious_stale_failure(
        self, tmp_path, monkeypatch, capsys
    ):
        index_rows = [
            {"source": "cshapes-2.0", "feature_id": "1", "start_year": "1900", "end_year": "2000", "start_date": "", "end_date": "", "area_km2": "50000"},
        ]
        csv_rows = [
            _polity_row("OK-1900-2000", 1900, 2000, polygon_source="cshapes-2.0", polygon_feature_id="1", polygon_feature_year="1950"),
            _polity_row("UNF-1900-2000", 1900, 2000, polygon_source="unfetched-src", polygon_feature_id="9", polygon_feature_year="1950"),
        ]
        mod = _stage_binding_determinism(
            tmp_path,
            monkeypatch,
            csv_rows,
            index_rows,
            baseline={"UNF-1900-2000": "source not fetched"},
        )
        assert mod.main() == 0
        out = capsys.readouterr().out
        assert "baselined but unverifiable, source not fetched: 1" in out
        assert "PARTIAL PASS:" in out

    def test_zero_checked_bindings_skips_cleanly(self, tmp_path, monkeypatch, capsys):
        csv_rows = [
            _polity_row("NONE-1900-2000", 1900, 2000, polygon_source="none", polygon_feature_id=""),
            _polity_row("DEAD-1900-2000", 1900, 2000, status="retired", polygon_source="cshapes-2.0", polygon_feature_id="1"),
        ]
        mod = _stage_binding_determinism(tmp_path, monkeypatch, csv_rows, [])
        assert mod.main() == 0
        assert "SKIP: no polygon source is fetched" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# 4. scripts/validate_shared_polygons.py
# ---------------------------------------------------------------------------


def _stage_shared_polygons(
    tmp_path: Path,
    monkeypatch,
    csv_rows: list[dict],
    gpkg_records: list[dict] | None,
    *,
    faostat_rows: list[dict] | None = None,
    regression_pairs: frozenset[tuple[str, str]] = frozenset(),
    argv: list[str] | None = None,
):
    mod = importlib.import_module("validate_shared_polygons")
    csv_path = _write_csv(tmp_path / "polities_database.csv", POLITY_FIELDS, csv_rows)
    gpkg_path = tmp_path / "polities_database.gpkg"
    if gpkg_records is not None:
        _write_gpkg(gpkg_path, gpkg_records)
    fao_path = tmp_path / "faostat_area_polity_map.csv"
    if faostat_rows is not None:
        _write_csv(fao_path, ["area_code", "polity_code"], faostat_rows)
    monkeypatch.setattr(mod, "CSV", str(csv_path))
    monkeypatch.setattr(mod, "GPKG", str(gpkg_path))
    monkeypatch.setattr(mod, "FAOSTAT_MAP", str(fao_path))
    monkeypatch.setattr(mod, "REGRESSION_PAIRS", regression_pairs)
    monkeypatch.setattr(sys, "argv", ["validate_shared_polygons.py"] + (argv or []))
    return mod


class TestValidateSharedPolygons:
    def test_distinct_coexisting_and_touching_sequential_shared_polygons_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        """Non-coexisting rows (including end_year == next start_year) may share a polygon."""
        p_shared = _rect(0.0, 0.0, 1.0, 1.0)
        p_other = _rect(5.0, 5.0, 6.0, 6.0)
        csv_rows = [
            _polity_row("AAA-1800-1900", 1800, 1900, polygon_source="cshapes-2.0", polygon_feature_id="10", polygon_feature_year="1886"),
            _polity_row("AAA-1900-2025", 1900, 2025, polygon_source="cshapes-2.0", polygon_feature_id="10", polygon_feature_year="1886"),
            _polity_row("BBB-1800-2025", 1800, 2025, polygon_source="cshapes-2.0", polygon_feature_id="20", polygon_feature_year="1886"),
        ]
        gpkg = [
            {"polity_code": "AAA-1800-1900", "geometry": p_shared},
            {"polity_code": "AAA-1900-2025", "geometry": p_shared},
            {"polity_code": "BBB-1800-2025", "geometry": p_other},
        ]
        mod = _stage_shared_polygons(tmp_path, monkeypatch, csv_rows, gpkg)
        assert mod.main() == 0
        out = capsys.readouterr().out
        assert "0 coexisting pair(s) declaring one polygon binding" in out
        assert "0 coexisting pair(s) whose polygons are the same ground" in out
        assert "PASS:" in out

    def test_signal_a_catches_coexisting_shared_binding_and_respects_feature_date(
        self, tmp_path, monkeypatch, capsys
    ):
        # Same source, feature_id, feature_year, feature_date while spans overlap -> FAIL
        csv_rows = [
            _polity_row("GNQ-1968-2025", 1968, 2025, polygon_source="cshapes-2.0", polygon_feature_id="411", polygon_feature_year="1900"),
            _polity_row("STP-1800-2025", 1800, 2025, polygon_source="cshapes-2.0", polygon_feature_id="411.0", polygon_feature_year="1900.0"),
        ]
        gpkg = [
            {"polity_code": "GNQ-1968-2025", "geometry": _rect(0, 0, 1, 1)},
            {"polity_code": "STP-1800-2025", "geometry": _rect(10, 10, 11, 11)},
        ]
        mod = _stage_shared_polygons(tmp_path / "fail", monkeypatch, csv_rows, gpkg)
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "SHARED BINDING GNQ-1968-2025 / STP-1800-2025" in out

        # Distinct polygon_feature_date separates two bindings on the same year -> PASS
        csv_dated = [
            _polity_row("X1-1919-1925", 1919, 1925, polygon_source="cshapes-2.0", polygon_feature_id="411", polygon_feature_year="1919", polygon_feature_date="1919-06-01"),
            _polity_row("X2-1919-1925", 1919, 1925, polygon_source="cshapes-2.0", polygon_feature_id="411", polygon_feature_year="1919", polygon_feature_date="1919-10-01"),
        ]
        gpkg_dated = [
            {"polity_code": "X1-1919-1925", "geometry": _rect(0, 0, 1, 1)},
            {"polity_code": "X2-1919-1925", "geometry": _rect(10, 10, 11, 11)},
        ]
        mod_ok = _stage_shared_polygons(tmp_path / "dated", monkeypatch, csv_dated, gpkg_dated)
        assert mod_ok.main() == 0
        assert "PASS:" in capsys.readouterr().out

    def test_signal_b_catches_exact_wkb_duplicate_across_different_sources(
        self, tmp_path, monkeypatch, capsys
    ):
        poly = _rect(2.0, 2.0, 3.0, 3.0)
        csv_rows = [
            _polity_row("AAA-1900-2000", 1900, 2000, polygon_source="cshapes-2.0", polygon_feature_id="1", polygon_feature_year="1900"),
            _polity_row("BBB-1950-2025", 1950, 2025, polygon_source="constructed", polygon_feature_id="BBB-1950-2025", polygon_feature_year="1950"),
        ]
        gpkg = [
            {"polity_code": "AAA-1900-2000", "geometry": poly},
            {"polity_code": "BBB-1950-2025", "geometry": poly},
        ]
        mod = _stage_shared_polygons(tmp_path, monkeypatch, csv_rows, gpkg)
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "0 coexisting pair(s) declaring one polygon binding" in out
        assert "SHARED POLYGON AAA-1900-2000 / BBB-1950-2025 occupy the same ground (IoU 1.000000)" in out

    def test_signal_b_catches_near_duplicate_and_allows_partial_overlap(
        self, tmp_path, monkeypatch, capsys
    ):
        # Two polygons differing by 0.00002 deg (IoU > 0.9999) from different sources
        p1 = _rect(0.0, 0.0, 1.0, 1.0)
        p2 = _rect(0.0, 0.0, 1.00002, 1.0)
        # Partial overlap (50% shared -> IoU ~ 0.333)
        p3 = _rect(10.0, 0.0, 12.0, 1.0)
        p4 = _rect(11.0, 0.0, 13.0, 1.0)
        csv_rows = [
            _polity_row("N1-1900-2000", 1900, 2000, polygon_source="cshapes-2.0", polygon_feature_id="1", polygon_feature_year="1900"),
            _polity_row("N2-1900-2000", 1900, 2000, polygon_source="gadm-4.1-adm0", polygon_feature_id="N2", polygon_feature_year="2020"),
            _polity_row("P1-1900-2000", 1900, 2000, polygon_source="cshapes-2.0", polygon_feature_id="3", polygon_feature_year="1900"),
            _polity_row("P2-1900-2000", 1900, 2000, polygon_source="cshapes-2.0", polygon_feature_id="4", polygon_feature_year="1900"),
        ]
        gpkg = [
            {"polity_code": "N1-1900-2000", "geometry": p1},
            {"polity_code": "N2-1900-2000", "geometry": p2},
            {"polity_code": "P1-1900-2000", "geometry": p3},
            {"polity_code": "P2-1900-2000", "geometry": p4},
        ]
        mod = _stage_shared_polygons(tmp_path / "default", monkeypatch, csv_rows, gpkg)
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "SHARED POLYGON N1-1900-2000 / N2-1900-2000" in out
        assert "P1-1900-2000" not in out

        # Lowering --identical to 0.30 catches the partial-overlap pair (IoU ~ 0.333) too
        mod_low = _stage_shared_polygons(
            tmp_path / "low", monkeypatch, csv_rows, gpkg, argv=["--identical", "0.3"]
        )
        assert mod_low.main() == 1
        out_low = capsys.readouterr().out
        assert "SHARED POLYGON P1-1900-2000 / P2-1900-2000" in out_low

    def test_dead_polity_exempt_from_both_signals(self, tmp_path, monkeypatch, capsys):
        poly = _rect(0.0, 0.0, 1.0, 1.0)
        csv_rows = [
            _polity_row("LIVE-1900-2000", 1900, 2000, polygon_source="cshapes-2.0", polygon_feature_id="10", polygon_feature_year="1900"),
            _polity_row("DEAD-1900-2000", 1900, 2000, status="retired", polygon_source="cshapes-2.0", polygon_feature_id="10", polygon_feature_year="1900"),
        ]
        gpkg = [
            {"polity_code": "LIVE-1900-2000", "geometry": poly},
            {"polity_code": "DEAD-1900-2000", "geometry": poly},
        ]
        mod = _stage_shared_polygons(tmp_path, monkeypatch, csv_rows, gpkg)
        assert mod.main() == 0
        assert "PASS:" in capsys.readouterr().out

    def test_missing_gpkg_fails_instead_of_silent_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        csv_rows = [_polity_row("AAA-1900-2000", 1900, 2000)]
        mod = _stage_shared_polygons(tmp_path, monkeypatch, csv_rows, None)
        assert mod.main() == 1
        assert "missing, so signal B did not run" in capsys.readouterr().out

    def test_regression_pairs_pass_when_resolved_by_distinct_geom_or_retirement(
        self, tmp_path, monkeypatch, capsys
    ):
        csv_rows = [
            _polity_row("GNQ-1968-2025", 1968, 2025, polygon_source="cshapes-2.0", polygon_feature_id="411", polygon_feature_year="1900"),
            _polity_row("STP-1800-2025", 1800, 2025, polygon_source="gadm-4.1-adm0", polygon_feature_id="STP", polygon_feature_year="2020"),
            _polity_row("DJI-1886-2025", 1886, 2025, polygon_source="cshapes-2.0", polygon_feature_id="522", polygon_feature_year="1977"),
            _polity_row("FRS-1977-2025", 1977, 2025, status="retired", polygon_source="cshapes-2.0", polygon_feature_id="522", polygon_feature_year="1977"),
        ]
        gpkg = [
            {"polity_code": "GNQ-1968-2025", "geometry": _rect(9, 1, 11, 2)},
            {"polity_code": "STP-1800-2025", "geometry": _rect(6, 0, 7, 1)},
            {"polity_code": "DJI-1886-2025", "geometry": _rect(42, 11, 43, 12)},
        ]
        pins = frozenset({("GNQ-1968-2025", "STP-1800-2025"), ("DJI-1886-2025", "FRS-1977-2025")})
        mod = _stage_shared_polygons(tmp_path, monkeypatch, csv_rows, gpkg, regression_pairs=pins)
        assert mod.main() == 0
        out = capsys.readouterr().out
        assert "GNQ-1968-2025 / STP-1800-2025 — resolved: distinct polygons" in out
        assert "DJI-1886-2025 / FRS-1977-2025 — resolved: FRS-1977-2025 no longer receives data" in out

    def test_regression_pairs_catch_relapse_and_missing_pinned_code(
        self, tmp_path, monkeypatch, capsys
    ):
        poly = _rect(9, 1, 11, 2)
        csv_rows = [
            _polity_row("GNQ-1968-2025", 1968, 2025, polygon_source="cshapes-2.0", polygon_feature_id="411", polygon_feature_year="1900"),
            _polity_row("STP-1800-2025", 1800, 2025, polygon_source="cshapes-2.0", polygon_feature_id="411", polygon_feature_year="1900"),
        ]
        gpkg = [
            {"polity_code": "GNQ-1968-2025", "geometry": poly},
            {"polity_code": "STP-1800-2025", "geometry": poly},
        ]
        pins = frozenset({
            ("GNQ-1968-2025", "STP-1800-2025"),
            ("GNQ-1968-2025", "GHOST-1800-2025"),
        })
        mod = _stage_shared_polygons(tmp_path, monkeypatch, csv_rows, gpkg, regression_pairs=pins)
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "REGRESSION GNQ-1968-2025 / STP-1800-2025 shares a polygon again" in out
        assert "names ['GHOST-1800-2025'], which is not in the database" in out

    def test_faostat_reach_reported_in_failure_diagnostics(
        self, tmp_path, monkeypatch, capsys
    ):
        poly = _rect(0, 0, 1, 1)
        csv_rows = [
            _polity_row("AAA-1900-2000", 1900, 2000, polygon_source="cshapes-2.0", polygon_feature_id="5", polygon_feature_year="1900"),
            _polity_row("BBB-1900-2000", 1900, 2000, polygon_source="cshapes-2.0", polygon_feature_id="5", polygon_feature_year="1900"),
        ]
        gpkg = [
            {"polity_code": "AAA-1900-2000", "geometry": poly},
            {"polity_code": "BBB-1900-2000", "geometry": poly},
        ]
        faostat = [
            {"area_code": "61", "polity_code": "AAA-1900-2000"},
            {"area_code": "62", "polity_code": "AAA-1900-2000"},
        ]
        mod = _stage_shared_polygons(tmp_path, monkeypatch, csv_rows, gpkg, faostat_rows=faostat)
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "AAA-1900-2000 (FAOSTAT-mapped via 2 area code(s))" in out
        assert "BBB-1900-2000 (not FAOSTAT-mapped)" in out

    def test_empty_gpkg_after_filtering_passes_when_no_shared_bindings(
        self, tmp_path, monkeypatch, capsys
    ):
        csv_rows = [
            _polity_row("AAA-1900-2000", 1900, 2000, polygon_source="none", polygon_feature_id=""),
        ]
        mod = _stage_shared_polygons(tmp_path, monkeypatch, csv_rows, [])
        assert mod.main() == 0
        assert "PASS:" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# 5. scripts/validate_source_change_steps.py
# ---------------------------------------------------------------------------


def _stage_source_change_steps(
    tmp_path: Path,
    monkeypatch,
    csv_rows: list[dict] | None,
    gpkg_records: list[dict] | None,
    *,
    faostat_rows: list[dict] | None = None,
    baseline: dict[str, str] | None = None,
    argv: list[str] | None = None,
):
    mod = importlib.import_module("validate_source_change_steps")
    csv_path = tmp_path / "polities_database.csv"
    gpkg_path = tmp_path / "polities_database.gpkg"
    fao_path = tmp_path / "faostat_area_polity_map.csv"
    if csv_rows is not None:
        _write_csv(csv_path, POLITY_FIELDS, csv_rows)
    if gpkg_records is not None:
        _write_gpkg(gpkg_path, gpkg_records)
    if faostat_rows is not None:
        _write_csv(fao_path, ["area_code", "polity_code"], faostat_rows)
    monkeypatch.setattr(mod, "POLITIES_CSV", str(csv_path))
    monkeypatch.setattr(mod, "POLITIES_GPKG", str(gpkg_path))
    monkeypatch.setattr(mod, "FAOSTAT_MAP", str(fao_path))
    monkeypatch.setattr(mod, "BASELINE", {} if baseline is None else baseline)
    monkeypatch.setattr(sys, "argv", ["validate_source_change_steps.py"] + (argv or []))
    return mod


class TestValidateSourceChangeSteps:
    def test_same_source_large_jump_and_small_source_change_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        csv_rows = [
            # Same source with 4x jump -> NOT a source change -> PASS
            _polity_row("SAM-1800-1900", 1800, 1900, polygon_source="cshapes-2.0"),
            _polity_row("SAM-1900-2000", 1900, 2000, polygon_source="cshapes-2.0"),
            # Source change with 1.15x (< 1.3x threshold) -> PASS
            _polity_row("CHG-1800-1900", 1800, 1900, polygon_source="cliopatria"),
            _polity_row("CHG-1900-2000", 1900, 2000, polygon_source="cshapes-2.0"),
        ]
        gpkg = [
            {"polity_code": "SAM-1800-1900", "geometry": _rect(0, 0, 1, 1)},
            {"polity_code": "SAM-1900-2000", "geometry": _rect(0, 0, 2, 2)},
            {"polity_code": "CHG-1800-1900", "geometry": _rect(10, 0, 11.0, 1.0)},
            {"polity_code": "CHG-1900-2000", "geometry": _rect(10, 0, 11.15, 1.0)},
        ]
        mod = _stage_source_change_steps(tmp_path, monkeypatch, csv_rows, gpkg)
        assert mod.main() == 0
        out = capsys.readouterr().out
        assert "source-changing steps: 1" in out
        assert "at or above 1.3x with a source change: 0" in out
        assert "PASS:" in out

    def test_catches_undocumented_expansion_and_contraction_source_change_steps(
        self, tmp_path, monkeypatch, capsys
    ):
        csv_rows = [
            # 2.0x expansion with source change
            _polity_row("EXP-1800-1900", 1800, 1900, polygon_source="cliopatria"),
            _polity_row("EXP-1900-2000", 1900, 2000, polygon_source="cshapes-2.0"),
            # 2.0x contraction with source change
            _polity_row("CON-1800-1900", 1800, 1900, polygon_source="histogis"),
            _polity_row("CON-1900-2000", 1900, 2000, polygon_source="cshapes-2.0"),
        ]
        gpkg = [
            {"polity_code": "EXP-1800-1900", "geometry": _rect(0, 0, 1, 1)},
            {"polity_code": "EXP-1900-2000", "geometry": _rect(0, 0, 2, 1)},
            {"polity_code": "CON-1800-1900", "geometry": _rect(10, 0, 12, 1)},
            {"polity_code": "CON-1900-2000", "geometry": _rect(10, 0, 11, 1)},
        ]
        mod = _stage_source_change_steps(tmp_path, monkeypatch, csv_rows, gpkg)
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "UNDOCUMENTED source-changing step: EXP-1800-1900 -> EXP-1900-2000" in out
        assert "UNDOCUMENTED source-changing step: CON-1800-1900 -> CON-1900-2000" in out

    def test_custom_ratio_threshold_via_cli_flag(self, tmp_path, monkeypatch, capsys):
        csv_rows = [
            _polity_row("AAA-1800-1900", 1800, 1900, polygon_source="cliopatria"),
            _polity_row("AAA-1900-2000", 1900, 2000, polygon_source="cshapes-2.0"),
        ]
        gpkg = [
            {"polity_code": "AAA-1800-1900", "geometry": _rect(0, 0, 1.0, 1.0)},
            {"polity_code": "AAA-1900-2000", "geometry": _rect(0, 0, 1.2, 1.0)},
        ]
        mod = _stage_source_change_steps(
            tmp_path, monkeypatch, csv_rows, gpkg, argv=["--ratio", "1.15"]
        )
        assert mod.main() == 1
        assert "UNDOCUMENTED source-changing step: AAA-1800-1900 -> AAA-1900-2000" in capsys.readouterr().out

    def test_valid_baseline_verdicts_event_artefact_scope_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        csv_rows = [
            _polity_row("EVT-1800-1900", 1800, 1900, polygon_source="cliopatria"),
            _polity_row("EVT-1900-2000", 1900, 2000, polygon_source="cshapes-2.0"),
            _polity_row("ART-1800-1900", 1800, 1900, polygon_source="paine-2024"),
            _polity_row("ART-1900-2000", 1900, 2000, polygon_source="cshapes-2.0"),
            _polity_row("SCP-1800-1900", 1800, 1900, polygon_source="constructed"),
            _polity_row("SCP-1900-2000", 1900, 2000, polygon_source="cshapes-2.0"),
        ]
        gpkg = [
            {"polity_code": "EVT-1800-1900", "geometry": _rect(0, 0, 1, 1)},
            {"polity_code": "EVT-1900-2000", "geometry": _rect(0, 0, 2, 1)},
            {"polity_code": "ART-1800-1900", "geometry": _rect(5, 0, 6, 1)},
            {"polity_code": "ART-1900-2000", "geometry": _rect(5, 0, 7, 1)},
            {"polity_code": "SCP-1800-1900", "geometry": _rect(10, 0, 11, 1)},
            {"polity_code": "SCP-1900-2000", "geometry": _rect(10, 0, 12, 1)},
        ]
        baseline = {
            "EVT-1800-1900 -> EVT-1900-2000": "EVENT: Treaty of 1900 doubled the territory cleanly.",
            "ART-1800-1900 -> ART-1900-2000": "ARTEFACT: Earlier source omitted interior desert completely.",
            "SCP-1800-1900 -> SCP-1900-2000": "SCOPE: Earlier row denotes metropolitan core only, not empire.",
        }
        mod = _stage_source_change_steps(tmp_path, monkeypatch, csv_rows, gpkg, baseline=baseline)
        assert mod.main() == 0
        out = capsys.readouterr().out
        assert "1 ARTEFACT, 1 EVENT, 1 SCOPE" in out

    def test_rejects_invalid_baseline_verdict_tag_and_short_reason(
        self, tmp_path, monkeypatch, capsys
    ):
        csv_rows = [
            _polity_row("BAD-1800-1900", 1800, 1900, polygon_source="cliopatria"),
            _polity_row("BAD-1900-2000", 1900, 2000, polygon_source="cshapes-2.0"),
            _polity_row("SHT-1800-1900", 1800, 1900, polygon_source="cliopatria"),
            _polity_row("SHT-1900-2000", 1900, 2000, polygon_source="cshapes-2.0"),
        ]
        gpkg = [
            {"polity_code": "BAD-1800-1900", "geometry": _rect(0, 0, 1, 1)},
            {"polity_code": "BAD-1900-2000", "geometry": _rect(0, 0, 2, 1)},
            {"polity_code": "SHT-1800-1900", "geometry": _rect(5, 0, 6, 1)},
            {"polity_code": "SHT-1900-2000", "geometry": _rect(5, 0, 7, 1)},
        ]
        baseline = {
            "BAD-1800-1900 -> BAD-1900-2000": "KNOWN: some long explanation with an invalid tag prefix.",
            "SHT-1800-1900 -> SHT-1900-2000": "EVENT: too short",
        }
        mod = _stage_source_change_steps(tmp_path, monkeypatch, csv_rows, gpkg, baseline=baseline)
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "opens with 'KNOWN', which is not one of ['EVENT', 'ARTEFACT', 'SCOPE']" in out
        assert "baseline entry says only 'too short'" in out

    def test_stale_baseline_rejected_when_ratio_drops_or_source_matches(
        self, tmp_path, monkeypatch, capsys
    ):
        csv_rows = [
            # Below threshold now (1.05x)
            _polity_row("LOW-1800-1900", 1800, 1900, polygon_source="cliopatria"),
            _polity_row("LOW-1900-2000", 1900, 2000, polygon_source="cshapes-2.0"),
            # Same source now (rebound)
            _polity_row("FIX-1800-1900", 1800, 1900, polygon_source="cshapes-2.0"),
            _polity_row("FIX-1900-2000", 1900, 2000, polygon_source="cshapes-2.0"),
        ]
        gpkg = [
            {"polity_code": "LOW-1800-1900", "geometry": _rect(0, 0, 1.0, 1.0)},
            {"polity_code": "LOW-1900-2000", "geometry": _rect(0, 0, 1.05, 1.0)},
            {"polity_code": "FIX-1800-1900", "geometry": _rect(5, 0, 6.0, 1.0)},
            {"polity_code": "FIX-1900-2000", "geometry": _rect(5, 0, 8.0, 1.0)},
        ]
        baseline = {
            "LOW-1800-1900 -> LOW-1900-2000": "ARTEFACT: old gap that narrowed below threshold now.",
            "FIX-1800-1900 -> FIX-1900-2000": "ARTEFACT: both rows were later unified on cshapes-2.0.",
        }
        mod = _stage_source_change_steps(tmp_path, monkeypatch, csv_rows, gpkg, baseline=baseline)
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "LOW-1800-1900 -> LOW-1900-2000 is baselined as ARTEFACT but now measures" in out
        assert "below the 1.3x threshold" in out
        assert "FIX-1800-1900 -> FIX-1900-2000 is baselined as ARTEFACT but no longer a source-changing step at all" in out

    def test_dead_polities_excluded_from_family_step_pairing(
        self, tmp_path, monkeypatch, capsys
    ):
        csv_rows = [
            _polity_row("AAA-1800-1900", 1800, 1900, polygon_source="cshapes-2.0"),
            _polity_row("AAA-1900-1950", 1900, 1950, status="retired", polygon_source="cliopatria"),
            _polity_row("AAA-1950-2000", 1950, 2000, polygon_source="cshapes-2.0"),
        ]
        gpkg = [
            {"polity_code": "AAA-1800-1900", "geometry": _rect(0, 0, 1, 1)},
            {"polity_code": "AAA-1900-1950", "geometry": _rect(0, 0, 4, 4)},
            {"polity_code": "AAA-1950-2000", "geometry": _rect(0, 0, 2, 2)},
        ]
        mod = _stage_source_change_steps(tmp_path, monkeypatch, csv_rows, gpkg)
        assert mod.main() == 0
        assert "source-changing steps: 0" in capsys.readouterr().out

    def test_missing_csv_or_gpkg_returns_exit_code_2(
        self, tmp_path, monkeypatch, capsys
    ):
        mod1 = _stage_source_change_steps(tmp_path / "nogpkg", monkeypatch, [], None)
        assert mod1.main() == 2
        assert "missing" in capsys.readouterr().out

        mod2 = _stage_source_change_steps(
            tmp_path / "nocsv",
            monkeypatch,
            None,
            [{"polity_code": "AAA-1800-2000", "geometry": _rect(0, 0, 1, 1)}],
        )
        assert mod2.main() == 2
        assert "missing" in capsys.readouterr().out

    def test_faostat_reach_reported_in_undocumented_step_diagnostic(
        self, tmp_path, monkeypatch, capsys
    ):
        csv_rows = [
            _polity_row("FAO-1800-1900", 1800, 1900, polygon_source="cliopatria"),
            _polity_row("FAO-1900-2000", 1900, 2000, polygon_source="cshapes-2.0"),
        ]
        gpkg = [
            {"polity_code": "FAO-1800-1900", "geometry": _rect(0, 0, 1, 1)},
            {"polity_code": "FAO-1900-2000", "geometry": _rect(0, 0, 2, 1)},
        ]
        mod = _stage_source_change_steps(
            tmp_path,
            monkeypatch,
            csv_rows,
            gpkg,
            faostat_rows=[{"area_code": "10", "polity_code": "FAO-1900-2000"}],
        )
        assert mod.main() == 1
        assert "FAOSTAT-mapped via 1 area code(s)" in capsys.readouterr().out

    def test_invalid_geometry_healed_with_make_valid_during_area_measurement(
        self, tmp_path, monkeypatch, capsys
    ):
        shapely_geom = pytest.importorskip("shapely.geometry")
        bowtie = shapely_geom.Polygon([(0, 0), (1, 1), (1, 0), (0, 1), (0, 0)])
        assert not bowtie.is_valid
        csv_rows = [
            _polity_row("BOW-1800-1900", 1800, 1900, polygon_source="cliopatria"),
            _polity_row("BOW-1900-2000", 1900, 2000, polygon_source="cshapes-2.0"),
        ]
        gpkg = [
            {"polity_code": "BOW-1800-1900", "geometry": bowtie},
            {"polity_code": "BOW-1900-2000", "geometry": _rect(0, 0, 2, 1)},
        ]
        mod = _stage_source_change_steps(tmp_path, monkeypatch, csv_rows, gpkg)
        assert mod.main() == 1
        assert "UNDOCUMENTED source-changing step: BOW-1800-1900 -> BOW-1900-2000" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# 6. scripts/validate_data_without_geometry.py
# ---------------------------------------------------------------------------

BASIS_FIELDS = ["polity_code", "layerb_data_rows"]


def _stage_data_without_geometry(
    tmp_path: Path,
    monkeypatch,
    basis_rows: list[dict] | None,
    csv_rows: list[dict] | None,
    gpkg_records: list[dict] | None,
    *,
    baseline: frozenset[str] = frozenset(),
):
    mod = importlib.import_module("validate_data_without_geometry")
    basis_path = tmp_path / "territory_basis.csv"
    csv_path = tmp_path / "polities_database.csv"
    gpkg_path = tmp_path / "polities_database.gpkg"
    if basis_rows is not None:
        _write_csv(basis_path, BASIS_FIELDS, basis_rows)
    if csv_rows is not None:
        _write_csv(csv_path, POLITY_FIELDS, csv_rows)
    if gpkg_records is not None:
        _write_gpkg(gpkg_path, gpkg_records)
    monkeypatch.setattr(mod, "BASIS", str(basis_path))
    monkeypatch.setattr(mod, "CSV", str(csv_path))
    monkeypatch.setattr(mod, "GPKG", str(gpkg_path))
    monkeypatch.setattr(mod, "BASELINE", baseline)
    return mod


class TestValidateDataWithoutGeometry:
    def test_all_receiving_live_polities_with_geometry_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        basis = [
            {"polity_code": "AAA-1800-2025", "layerb_data_rows": "120"},
            {"polity_code": "BBB-1800-2025", "layerb_data_rows": "0"},
        ]
        csv_rows = [
            _polity_row("AAA-1800-2025"),
            _polity_row("BBB-1800-2025", polygon_source="none"),
        ]
        gpkg = [{"polity_code": "AAA-1800-2025", "geometry": _rect(0, 0, 1, 1)}]
        mod = _stage_data_without_geometry(tmp_path, monkeypatch, basis, csv_rows, gpkg)
        assert mod.main() == 0
        out = capsys.readouterr().out
        assert "C. INPUT ALIVE — OK: 120 rows recorded across 1 polities" in out
        assert "PASS:" in out

    def test_catches_unbaselined_live_polity_missing_or_empty_geometry(
        self, tmp_path, monkeypatch, capsys
    ):
        shapely_geom = pytest.importorskip("shapely.geometry")
        basis = [
            {"polity_code": "OK-1800-2025", "layerb_data_rows": "50"},
            {"polity_code": "MISS-1800-2025", "layerb_data_rows": "40"},
            {"polity_code": "EMPTY-1800-2025", "layerb_data_rows": "90"},
        ]
        csv_rows = [
            _polity_row("OK-1800-2025"),
            _polity_row("MISS-1800-2025", polygon_source="none"),
            _polity_row("EMPTY-1800-2025", polygon_source="none"),
        ]
        gpkg = [
            {"polity_code": "OK-1800-2025", "geometry": _rect(0, 0, 1, 1)},
            {"polity_code": "EMPTY-1800-2025", "geometry": shapely_geom.Polygon()},
        ]
        mod = _stage_data_without_geometry(tmp_path, monkeypatch, basis, csv_rows, gpkg)
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "EMPTY-1800-2025 receives 90 layer-B rows and carries no geometry" in out
        assert "MISS-1800-2025 receives 40 layer-B rows and carries no geometry" in out
        # Sorted by descending row count: EMPTY (90) before MISS (40)
        assert out.index("EMPTY-1800-2025") < out.index("MISS-1800-2025")

    def test_zero_row_and_dead_polities_without_geometry_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        basis = [
            {"polity_code": "OK-1800-2025", "layerb_data_rows": "10"},
            {"polity_code": "ZERO-1800-2025", "layerb_data_rows": "0"},
            {"polity_code": "DEAD-1800-2025", "layerb_data_rows": "500"},
        ]
        csv_rows = [
            _polity_row("OK-1800-2025"),
            _polity_row("ZERO-1800-2025", polygon_source="none"),
            _polity_row("DEAD-1800-2025", status="retired", polygon_source="none"),
        ]
        gpkg = [{"polity_code": "OK-1800-2025", "geometry": _rect(0, 0, 1, 1)}]
        mod = _stage_data_without_geometry(tmp_path, monkeypatch, basis, csv_rows, gpkg)
        assert mod.main() == 0
        assert "PASS:" in capsys.readouterr().out

    def test_check_c_fails_when_all_live_row_counts_collapse_to_zero(
        self, tmp_path, monkeypatch, capsys
    ):
        basis = [
            {"polity_code": "AAA-1800-2025", "layerb_data_rows": "0"},
            {"polity_code": "DEAD-1800-2025", "layerb_data_rows": "99"},
        ]
        csv_rows = [
            _polity_row("AAA-1800-2025"),
            _polity_row("DEAD-1800-2025", status="superseded"),
        ]
        gpkg = [{"polity_code": "AAA-1800-2025", "geometry": _rect(0, 0, 1, 1)}]
        mod = _stage_data_without_geometry(tmp_path, monkeypatch, basis, csv_rows, gpkg)
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "C. INPUT ALIVE — FAIL" in out
        assert "layerb_data_rows is zero for every polity" in out

    def test_bidirectional_baseline_accepts_bare_and_rejects_fixed_silent_or_dead(
        self, tmp_path, monkeypatch, capsys
    ):
        basis = [
            {"polity_code": "BARE-1900-1950", "layerb_data_rows": "75"},
            {"polity_code": "FIXED-1900-1950", "layerb_data_rows": "30"},
            {"polity_code": "SILENT-1900-1950", "layerb_data_rows": "0"},
            {"polity_code": "DEAD-1900-1950", "layerb_data_rows": "20"},
        ]
        csv_rows = [
            _polity_row("BARE-1900-1950", polygon_source="none"),
            _polity_row("FIXED-1900-1950"),
            _polity_row("SILENT-1900-1950", polygon_source="none"),
            _polity_row("DEAD-1900-1950", status="retired", polygon_source="none"),
        ]
        gpkg = [{"polity_code": "FIXED-1900-1950", "geometry": _rect(0, 0, 1, 1)}]

        # Only BARE baselined -> PASS
        mod_ok = _stage_data_without_geometry(
            tmp_path / "ok",
            monkeypatch,
            basis,
            csv_rows,
            gpkg,
            baseline=frozenset({"BARE-1900-1950"}),
        )
        assert mod_ok.main() == 0
        assert "PASS:" in capsys.readouterr().out

        # FIXED, SILENT, DEAD baselined -> FAIL on all three stale entries
        mod_stale = _stage_data_without_geometry(
            tmp_path / "stale",
            monkeypatch,
            basis,
            csv_rows,
            gpkg,
            baseline=frozenset(
                {"BARE-1900-1950", "FIXED-1900-1950", "SILENT-1900-1950", "DEAD-1900-1950"}
            ),
        )
        assert mod_stale.main() == 1
        out = capsys.readouterr().out
        assert "FIXED-1900-1950 is baselined here but now HAS geometry" in out
        assert "SILENT-1900-1950 is baselined here but records 0 layer-B rows" in out
        assert "DEAD-1900-1950 is baselined here but records 0 layer-B rows" in out

    def test_duplicate_basis_rows_summed_and_non_finite_values_safe(
        self, tmp_path, monkeypatch, capsys
    ):
        basis = [
            {"polity_code": "DUP-1800-2025", "layerb_data_rows": "15"},
            {"polity_code": "DUP-1800-2025", "layerb_data_rows": "25.0"},
            {"polity_code": "INF-1800-2025", "layerb_data_rows": "inf"},
            {"polity_code": "NAN-1800-2025", "layerb_data_rows": "nan"},
            {"polity_code": "NEG-1800-2025", "layerb_data_rows": "-5"},
            {"polity_code": "BAD-1800-2025", "layerb_data_rows": "oops"},
        ]
        csv_rows = [
            _polity_row("DUP-1800-2025", polygon_source="none"),
            _polity_row("INF-1800-2025", polygon_source="none"),
            _polity_row("NAN-1800-2025", polygon_source="none"),
            _polity_row("NEG-1800-2025", polygon_source="none"),
            _polity_row("BAD-1800-2025", polygon_source="none"),
        ]
        gpkg = [{"polity_code": "OTHER-1800-2025", "geometry": _rect(0, 0, 1, 1)}]
        mod = _stage_data_without_geometry(tmp_path, monkeypatch, basis, csv_rows, gpkg)
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "DUP-1800-2025 receives 40 layer-B rows" in out
        assert "INF-1800-2025" not in out
        assert "NAN-1800-2025" not in out

    def test_missing_basis_csv_or_gpkg_returns_exit_code_1(
        self, tmp_path, monkeypatch, capsys
    ):
        mod1 = _stage_data_without_geometry(tmp_path / "m1", monkeypatch, None, [], [])
        assert mod1.main() == 1
        assert "missing" in capsys.readouterr().out

        mod2 = _stage_data_without_geometry(tmp_path / "m2", monkeypatch, [], None, [])
        assert mod2.main() == 1
        assert "missing" in capsys.readouterr().out

        mod3 = _stage_data_without_geometry(tmp_path / "m3", monkeypatch, [], [], None)
        assert mod3.main() == 1
        assert "missing" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# 7. scripts/validate_order_decided_families.py
# ---------------------------------------------------------------------------


def _stage_order_decided(
    tmp_path: Path,
    monkeypatch,
    csv_rows: list[dict] | None,
    *,
    alias_codes: list[str] | None = None,
    baseline: dict[tuple[str, tuple[str, ...]], str] | None = None,
):
    mod = importlib.import_module("validate_order_decided_families")
    csv_path = tmp_path / "polities_database.csv"
    alias_path = tmp_path / "applied_aliases.csv"
    if csv_rows is not None:
        _write_csv(csv_path, POLITY_FIELDS, csv_rows)
    if alias_codes is not None:
        _write_csv(
            alias_path,
            ["polity_code"],
            [{"polity_code": c} for c in alias_codes],
        )
    monkeypatch.setattr(mod, "CSV_PATH", str(csv_path))
    monkeypatch.setattr(mod, "ALIAS_PATH", str(alias_path))
    monkeypatch.setattr(mod, "BASELINE_ORDERED", {} if baseline is None else baseline)
    return mod


class TestValidateOrderDecidedFamilies:
    def test_single_member_and_unique_national_tiebreak_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        csv_rows = [
            _polity_row("FRA-1800-2025", 1800, 2025, iso3="FRA", ptype="national"),
            # One national + two subnational overlapping -> unique national decides!
            _polity_row("ESP-1800-2025", 1800, 2025, iso3="ESP", ptype="national"),
            _polity_row("ESP-01-1833-2025", 1833, 2025, iso3="ESP", ptype="subnational"),
            _polity_row("ESP-02-1833-2025", 1833, 2025, iso3="ESP", ptype="colonial"),
        ]
        mod = _stage_order_decided(tmp_path, monkeypatch, csv_rows)
        assert mod.main() == 0
        out = capsys.readouterr().out
        assert "order-decided (iso, candidate-set) groups: 0" in out
        assert "PASS:" in out

    def test_catches_zero_national_overlapping_colonial_candidates(
        self, tmp_path, monkeypatch, capsys
    ):
        csv_rows = [
            _polity_row("BNB-1881-1963", 1881, 1963, iso3="MYS", ptype="colonial"),
            _polity_row("BSW-1841-1963", 1841, 1963, iso3="MYS", ptype="colonial"),
        ]
        mod = _stage_order_decided(tmp_path, monkeypatch, csv_rows)
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "ORDER DECIDES: iso MYS has 2 live candidates for 82 year(s) 1881-1962" in out
        assert "['BNB-1881-1963', 'BSW-1841-1963']" in out

    def test_catches_multiple_national_overlapping_candidates(
        self, tmp_path, monkeypatch, capsys
    ):
        csv_rows = [
            _polity_row("CYR-1943-1951", 1943, 1951, iso3="LBY", ptype="national"),
            _polity_row("TRP-1943-1951", 1943, 1951, iso3="LBY", ptype="national"),
            _polity_row("FEZ-1943-1951", 1943, 1951, iso3="LBY", ptype="colonial"),
        ]
        mod = _stage_order_decided(tmp_path, monkeypatch, csv_rows)
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "ORDER DECIDES: iso LBY has 3 live candidates for 8 year(s) 1943-1950" in out

    def test_exclusive_end_year_touching_periods_do_not_collide(
        self, tmp_path, monkeypatch, capsys
    ):
        # Touching at 1900 (exclusive end_year) -> zero overlapping years -> PASS
        csv_ok = [
            _polity_row("COL1-1850-1900", 1850, 1900, iso3="XYZ", ptype="colonial"),
            _polity_row("COL2-1900-1950", 1900, 1950, iso3="XYZ", ptype="colonial"),
        ]
        mod_ok = _stage_order_decided(tmp_path / "ok", monkeypatch, csv_ok)
        assert mod_ok.main() == 0

        # Overlapping by a single year (1900) -> FAIL on 1900-1900
        csv_bad = [
            _polity_row("COL1-1850-1901", 1850, 1901, iso3="XYZ", ptype="colonial"),
            _polity_row("COL2-1900-1950", 1900, 1950, iso3="XYZ", ptype="colonial"),
        ]
        mod_bad = _stage_order_decided(tmp_path / "bad", monkeypatch, csv_bad)
        assert mod_bad.main() == 1
        assert "1 year(s) 1900-1900" in capsys.readouterr().out

    def test_case_insensitive_iso_grouping_and_ignores_blank_na_and_dead(
        self, tmp_path, monkeypatch, capsys
    ):
        csv_rows = [
            # Blank and NA ISO codes ignored
            _polity_row("BLANK1-1900-1950", 1900, 1950, iso3="", ptype="colonial"),
            _polity_row("BLANK2-1900-1950", 1900, 1950, iso3="", ptype="colonial"),
            _polity_row("NA1-1900-1950", 1900, 1950, iso3="NA", ptype="colonial"),
            _polity_row("NA2-1900-1950", 1900, 1950, iso3="na", ptype="colonial"),
            # Dead row ignored so single live colonial row passes
            _polity_row("LIVE-1900-1950", 1900, 1950, iso3="ABC", ptype="colonial"),
            _polity_row("DEAD-1900-1950", 1900, 1950, iso3="ABC", ptype="colonial", status="retired"),
            # Mixed-case ISO codes grouped together and caught!
            _polity_row("MIX1-1900-1910", 1900, 1910, iso3="mys", ptype="colonial"),
            _polity_row("MIX2-1900-1910", 1900, 1910, iso3="MYS", ptype="colonial"),
        ]
        mod = _stage_order_decided(tmp_path, monkeypatch, csv_rows)
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "ORDER DECIDES: iso MYS" in out
        assert "ABC" not in out
        assert "NA1" not in out

    def test_reports_unpinned_candidates_from_alias_file_and_handles_all_pinned(
        self, tmp_path, monkeypatch, capsys
    ):
        csv_rows = [
            _polity_row("A1-1900-1910", 1900, 1910, iso3="ZZZ", ptype="colonial"),
            _polity_row("A2-1900-1910", 1900, 1910, iso3="ZZZ", ptype="colonial"),
        ]
        mod_partial = _stage_order_decided(
            tmp_path / "partial", monkeypatch, csv_rows, alias_codes=["A1-1900-1910"]
        )
        assert mod_partial.main() == 1
        assert "-- no alias routes to ['A2-1900-1910']" in capsys.readouterr().out

        mod_all = _stage_order_decided(
            tmp_path / "all",
            monkeypatch,
            csv_rows,
            alias_codes=["A1-1900-1910", "A2-1900-1910"],
        )
        assert mod_all.main() == 1
        out_all = capsys.readouterr().out
        assert "ORDER DECIDES: iso ZZZ" in out_all
        assert "no alias routes to" not in out_all

    def test_bidirectional_baseline_accepts_exact_set_and_rejects_stale_or_changed(
        self, tmp_path, monkeypatch, capsys
    ):
        csv_rows = [
            _polity_row("C1-1900-1920", 1900, 1920, iso3="PNG", ptype="colonial"),
            _polity_row("C2-1900-1920", 1900, 1920, iso3="PNG", ptype="colonial"),
        ]
        key = ("PNG", ("C1-1900-1920", "C2-1900-1920"))
        mod_ok = _stage_order_decided(
            tmp_path / "ok", monkeypatch, csv_rows, baseline={key: "documented"}
        )
        assert mod_ok.main() == 0
        assert "PASS:" in capsys.readouterr().out

        # Adding a third overlapping member changes the candidate-set tuple -> both NEW and STALE fail
        csv_three = csv_rows + [
            _polity_row("C3-1900-1920", 1900, 1920, iso3="PNG", ptype="colonial")
        ]
        mod_changed = _stage_order_decided(
            tmp_path / "changed", monkeypatch, csv_three, baseline={key: "documented"}
        )
        assert mod_changed.main() == 1
        out = capsys.readouterr().out
        assert "ORDER DECIDES: iso PNG has 3 live candidates" in out
        assert "BASELINE_ORDERED ('PNG', ('C1-1900-1920', 'C2-1900-1920')) is no longer order-decided" in out

    def test_missing_csv_returns_exit_code_2(self, tmp_path, monkeypatch, capsys):
        mod = _stage_order_decided(tmp_path, monkeypatch, None)
        assert mod.main() == 2
        assert "missing" in capsys.readouterr().out

    def test_year_window_bounds_1800_to_2025_and_unparseable_years_skipped(
        self, tmp_path, monkeypatch, capsys
    ):
        csv_rows = [
            # Pre-1800 overlap outside FIRST_YEAR..LAST_YEAR window -> ignored
            _polity_row("OLD1-1700-1800", 1700, 1800, iso3="OLD", ptype="colonial"),
            _polity_row("OLD2-1750-1800", 1750, 1800, iso3="OLD", ptype="colonial"),
            # Malformed year skipped without crashing
            _polity_row("BAD-1900-2000", "unknown", 2000, iso3="OLD", ptype="colonial"),
        ]
        mod = _stage_order_decided(tmp_path, monkeypatch, csv_rows)
        assert mod.main() == 0
        assert "PASS:" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# 8. scripts/validate_page_depth.py
# ---------------------------------------------------------------------------


def _stage_page_depth(
    tmp_path: Path,
    monkeypatch,
    basis_rows: list[dict] | None,
    pages: dict[str, str],
    *,
    baseline_lines: list[str] | None = None,
):
    mod = importlib.import_module("validate_page_depth")
    basis_path = tmp_path / "territory_basis.csv"
    pages_dir = tmp_path / "wiki_polities"
    pages_dir.mkdir(parents=True, exist_ok=True)
    baseline_path = tmp_path / "validate_page_depth_baseline.txt"
    if basis_rows is not None:
        _write_csv(basis_path, BASIS_FIELDS, basis_rows)
    for code, content in pages.items():
        (pages_dir / f"{code.lower()}.md").write_text(content, encoding="utf-8")
    _write_lines(baseline_path, baseline_lines or [])
    monkeypatch.setattr(mod, "BASIS", str(basis_path))
    monkeypatch.setattr(mod, "PAGES", str(pages_dir))
    monkeypatch.setattr(mod, "BASELINE_PATH", str(baseline_path))
    return mod


class TestValidatePageDepth:
    def test_long_page_cited_short_page_and_zero_row_stub_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        basis = [
            {"polity_code": "LONG-1800-2025", "layerb_data_rows": "500"},
            {"polity_code": "CITE-1800-2025", "layerb_data_rows": "250"},
            {"polity_code": "ZERO-1800-2025", "layerb_data_rows": "0"},
        ]
        pages = {
            "LONG-1800-2025": "x" * 2600,
            "CITE-1800-2025": "Short page with [source](../sources/mitchell.md).",
            "ZERO-1800-2025": "Tiny stub with zero data rows.",
        }
        mod = _stage_page_depth(tmp_path, monkeypatch, basis, pages)
        assert mod.main([]) == 0
        out = capsys.readouterr().out
        assert "2 data-receiving polities, 750 layer-B rows" in out
        assert "PASS: 0 unbaselined stub(s), 0 graduated, 0 stale" in out

    def test_exact_2600_byte_floor_boundary(self, tmp_path, monkeypatch, capsys):
        basis = [{"polity_code": "BND-1800-2025", "layerb_data_rows": "100"}]
        # 2599 bytes and 0 citations -> stub -> FAIL
        mod_fail = _stage_page_depth(
            tmp_path / "under", monkeypatch, basis, {"BND-1800-2025": "a" * 2599}
        )
        assert mod_fail.main([]) == 1
        assert "UNBASELINED STUB PAGES: 1" in capsys.readouterr().out

        # 2600 bytes and 0 citations -> NOT a stub -> PASS
        mod_pass = _stage_page_depth(
            tmp_path / "exact", monkeypatch, basis, {"BND-1800-2025": "a" * 2600}
        )
        assert mod_pass.main([]) == 0
        assert "PASS:" in capsys.readouterr().out

    def test_catches_unbaselined_data_receiving_stub(
        self, tmp_path, monkeypatch, capsys
    ):
        basis = [
            {"polity_code": "GOOD-1800-2025", "layerb_data_rows": "100"},
            {"polity_code": "STUB-1800-2025", "layerb_data_rows": "42"},
        ]
        pages = {
            "GOOD-1800-2025": "Has [cite](../sources/fao.md).",
            "STUB-1800-2025": "Auto-generated stub mentioning external book only.",
        }
        mod = _stage_page_depth(tmp_path, monkeypatch, basis, pages)
        assert mod.main([]) == 1
        out = capsys.readouterr().out
        assert "UNBASELINED STUB PAGES: 1" in out
        assert "FAIL STUB-1800-2025" in out
        assert "receives 42 layer-B rows" in out

    def test_baselined_stub_passes_and_list_flag_orders_worst_first(
        self, tmp_path, monkeypatch, capsys
    ):
        basis = [
            {"polity_code": "SMALL-1800-2025", "layerb_data_rows": "10"},
            {"polity_code": "BIG-1800-2025", "layerb_data_rows": "900"},
        ]
        pages = {
            "SMALL-1800-2025": "stub",
            "BIG-1800-2025": "stub",
        }
        mod = _stage_page_depth(
            tmp_path,
            monkeypatch,
            basis,
            pages,
            baseline_lines=[
                "# accepted stubs",
                "SMALL-1800-2025  # small",
                "BIG-1800-2025    # big",
            ],
        )
        assert mod.main(["--list"]) == 0
        out = capsys.readouterr().out
        assert "PASS: 0 unbaselined stub(s)" in out
        # Worst first: BIG (900) appears before SMALL (10)
        assert out.index("BIG-1800-2025") < out.index("SMALL-1800-2025")

    def test_bidirectional_baseline_catches_graduation_by_length_or_citation(
        self, tmp_path, monkeypatch, capsys
    ):
        basis = [
            {"polity_code": "LEN-1800-2025", "layerb_data_rows": "50"},
            {"polity_code": "CIT-1800-2025", "layerb_data_rows": "60"},
        ]
        pages = {
            "LEN-1800-2025": "b" * 2700,
            "CIT-1800-2025": "Now cites [src](../sources/s1.md).",
        }
        mod = _stage_page_depth(
            tmp_path,
            monkeypatch,
            basis,
            pages,
            baseline_lines=["LEN-1800-2025", "CIT-1800-2025"],
        )
        assert mod.main([]) == 1
        out = capsys.readouterr().out
        assert "BASELINED PAGES THAT ARE NO LONGER STUBS: 2" in out
        assert "FAIL LEN-1800-2025" in out
        assert "FAIL CIT-1800-2025" in out

    def test_bidirectional_baseline_catches_stale_zero_rows_and_missing_page(
        self, tmp_path, monkeypatch, capsys
    ):
        basis = [
            {"polity_code": "OK-1800-2025", "layerb_data_rows": "100"},
            {"polity_code": "ZERO-1800-2025", "layerb_data_rows": "0"},
            {"polity_code": "GONE-1800-2025", "layerb_data_rows": "50"},
        ]
        pages = {
            "OK-1800-2025": "documented [cite](../sources/a.md)",
            "ZERO-1800-2025": "tiny stub",
        }
        mod = _stage_page_depth(
            tmp_path,
            monkeypatch,
            basis,
            pages,
            baseline_lines=["ZERO-1800-2025", "GONE-1800-2025"],
        )
        assert mod.main([]) == 1
        out = capsys.readouterr().out
        assert "BASELINED PAGES THAT ARE NO LONGER STUBS: 0" in out
        assert "BASELINED PAGES THAT NO LONGER RECEIVE DATA OR ARE MISSING: 2" in out
        assert "FAIL ZERO-1800-2025" in out
        assert "0 layer-B rows" in out
        assert "FAIL GONE-1800-2025" in out
        assert "page missing" in out

    def test_unbaselined_missing_page_emits_note_without_failing(
        self, tmp_path, monkeypatch, capsys
    ):
        basis = [
            {"polity_code": "OK-1800-2025", "layerb_data_rows": "100"},
            {"polity_code": "NOPAGE-1800-2025", "layerb_data_rows": "25"},
        ]
        pages = {"OK-1800-2025": "documented [cite](../sources/a.md)"}
        mod = _stage_page_depth(tmp_path, monkeypatch, basis, pages)
        assert mod.main([]) == 0
        out = capsys.readouterr().out
        assert "note: 1 data-receiving polity(ies) have no wiki page at all: NOPAGE-1800-2025" in out
        assert "PASS:" in out

    def test_missing_empty_or_all_zero_basis_fails(
        self, tmp_path, monkeypatch, capsys
    ):
        mod_missing = _stage_page_depth(tmp_path / "m1", monkeypatch, None, {})
        assert mod_missing.main([]) == 1
        assert "not found" in capsys.readouterr().out

        mod_empty = _stage_page_depth(tmp_path / "m2", monkeypatch, [], {})
        assert mod_empty.main([]) == 1
        assert "territory_basis.csv is empty" in capsys.readouterr().out

        mod_zero = _stage_page_depth(
            tmp_path / "m3",
            monkeypatch,
            [{"polity_code": "AAA-1800-2025", "layerb_data_rows": "0"}],
            {"AAA-1800-2025": "x" * 3000},
        )
        assert mod_zero.main([]) == 1
        assert "no data-receiving polities" in capsys.readouterr().out

    def test_malformed_row_count_treated_as_zero(self, tmp_path, monkeypatch, capsys):
        basis = [
            {"polity_code": "OK-1800-2025", "layerb_data_rows": "20"},
            {"polity_code": "BAD-1800-2025", "layerb_data_rows": "not-an-int"},
        ]
        pages = {
            "OK-1800-2025": "x" * 2700,
            "BAD-1800-2025": "tiny",
        }
        mod = _stage_page_depth(tmp_path, monkeypatch, basis, pages)
        assert mod.main([]) == 0
        assert "1 data-receiving polities, 20 layer-B rows" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# 9. scripts/validate_polygon_status_prose.py
# ---------------------------------------------------------------------------


def _stage_polygon_status_prose(
    tmp_path: Path,
    monkeypatch,
    pages: dict[str, str],
    *,
    baseline_lines: list[str] | None = None,
    argv: list[str] | None = None,
):
    mod = importlib.import_module("validate_polygon_status_prose")
    pol_dir = tmp_path / "wiki_polities"
    pol_dir.mkdir(parents=True, exist_ok=True)
    for slug, content in pages.items():
        (pol_dir / f"{slug}.md").write_text(content, encoding="utf-8")
    baseline_path = tmp_path / "validate_polygon_status_prose_baseline.txt"
    if baseline_lines is not None:
        _write_lines(baseline_path, baseline_lines)
    monkeypatch.setattr(mod, "POLITIES", str(pol_dir))
    monkeypatch.setattr(mod, "BASELINE", str(baseline_path))
    monkeypatch.setattr(
        sys, "argv", ["validate_polygon_status_prose.py"] + (argv or [])
    )
    return mod


class TestValidatePolygonStatusProse:
    def test_consistent_bound_and_unassigned_headlines_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        pages = {
            "bound-1800-2025": (
                "---\nstatus: verified\npolygon_status: assigned\n"
                "polygon_source: cshapes-2.0\npolygon_feature_id: 100\n---\n"
                "## Territorial extent\n\n"
                "**Polygon status:** `assigned` via CShapes 2.0 feature 100.\n"
            ),
            "unassigned-1800-2025": (
                "---\nstatus: draft\npolygon_status: unassigned\n---\n"
                "## Polygon notes\n\n"
                "**Polygon status:** Not yet assigned. No polygon is available.\n"
            ),
            "noheadline-1800-2025": (
                "---\nstatus: draft\npolygon_status: assigned\n---\n"
                "## Territorial extent\n\n"
                "The territory stretches from north to south.\n"
            ),
        }
        mod = _stage_polygon_status_prose(tmp_path, monkeypatch, pages)
        assert mod.main() == 0
        out = capsys.readouterr().out
        assert "2 page(s) with a polygon headline checked" in out
        assert "0 contradiction(s)" in out
        assert "PASS" in out

    @pytest.mark.parametrize(
        "polygon_status,headline_text",
        [
            ("assigned", "**Polygon status:** Not yet assigned."),
            ("proxy", "**Polygon:** No polygon is attached to this row."),
            ("estimate", "**Polygon source.** No geometry is yet attached."),
            ("polygon_vintage_drift", "Polygon status: `unassigned` in build."),
            ("assigned", "- **Polygon status:** Polygon status is **unassigned**."),
            ("proxy", "> Polygon status: none available."),
        ],
    )
    def test_arm_a_catches_negative_phrasings_on_bound_frontmatter(
        self, tmp_path, monkeypatch, capsys, polygon_status, headline_text
    ):
        page = (
            f"---\nstatus: verified\npolygon_status: {polygon_status}\n"
            f"polygon_source: cshapes-2.0\npolygon_feature_id: 42\n---\n"
            f"## Territorial extent\n\n{headline_text}\n"
        )
        mod = _stage_polygon_status_prose(tmp_path, monkeypatch, {"p-1800-2025": page})
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert f"frontmatter is `{polygon_status}`" in out
        assert "FAIL" in out

    @pytest.mark.parametrize(
        "fm_status,claimed",
        [
            ("unassigned", "assigned"),
            ("unassigned", "proxy"),
            ("", "estimate"),
            ("unassigned", "polygon_vintage_drift"),
        ],
    )
    def test_arm_b_catches_positive_phrasing_on_unassigned_or_empty_frontmatter(
        self, tmp_path, monkeypatch, capsys, fm_status, claimed
    ):
        fm_line = f"polygon_status: {fm_status}\n" if fm_status else ""
        page = (
            f"---\nstatus: draft\n{fm_line}---\n"
            f"## Territorial extent\n\n"
            f"**Polygon status:** `{claimed}` from CShapes.\n"
        )
        mod = _stage_polygon_status_prose(tmp_path, monkeypatch, {"u-1800-2025": page})
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert f"headline claims `{claimed}`" in out

    def test_history_labeled_paragraph_skipped_and_subsection_headline_checked(
        self, tmp_path, monkeypatch, capsys
    ):
        # History label skipped -> live headline below it passes
        good_page = (
            "---\nstatus: verified\npolygon_status: assigned\n---\n"
            "## Territorial extent\n\n"
            "**Polygon status (superseded 2026-09-24, kept as the record of what blocked it):** "
            "Not yet assigned.\n\n"
            "### Current geometry\n\n"
            "**Polygon status:** `assigned` from GADM 4.1.\n"
        )
        mod_ok = _stage_polygon_status_prose(tmp_path / "ok", monkeypatch, {"ok-1800-2025": good_page})
        assert mod_ok.main() == 0

        # History label skipped -> live headline inside ### subsection is contradicting -> FAIL
        bad_page = (
            "---\nstatus: verified\npolygon_status: assigned\n---\n"
            "## Territorial extent\n\n"
            "**Polygon status (previous 2026-01-01):** `assigned`.\n\n"
            "### Details\n\n"
            "**Polygon status:** Not yet assigned.\n"
        )
        mod_bad = _stage_polygon_status_prose(tmp_path / "bad", monkeypatch, {"bad-1800-2025": bad_page})
        assert mod_bad.main() == 1
        assert "FAIL bad-1800-2025" in capsys.readouterr().out

    def test_quoted_negative_phrase_in_headline_does_not_false_positive(
        self, tmp_path, monkeypatch, capsys
    ):
        page = (
            "---\nstatus: verified\npolygon_status: assigned\n---\n"
            "## Territorial extent\n\n"
            '**Polygon status:** `assigned`; the earlier wording "Not yet assigned" '
            "and \u201cno polygon is attached\u201d was stale.\n"
        )
        mod = _stage_polygon_status_prose(tmp_path, monkeypatch, {"q-1800-2025": page})
        assert mod.main() == 0
        assert "PASS" in capsys.readouterr().out

    def test_non_territory_sections_and_fenced_code_blocks_ignored(
        self, tmp_path, monkeypatch, capsys
    ):
        page = (
            "---\nstatus: verified\npolygon_status: assigned\n---\n"
            "## Summary\n\n"
            "**Polygon status:** Not yet assigned.\n\n"
            "## Territorial extent\n\n"
            "```markdown\n"
            "**Polygon status:** Not yet assigned.\n"
            "```\n\n"
            "## Sources\n\n"
            "**Polygon status:** No polygon is attached.\n"
        )
        mod = _stage_polygon_status_prose(tmp_path, monkeypatch, {"ign-1800-2025": page})
        assert mod.main() == 0
        assert "0 page(s) with a polygon headline checked" in capsys.readouterr().out

    def test_dead_pages_and_underscore_prefixed_files_skipped(
        self, tmp_path, monkeypatch, capsys
    ):
        contradicting = (
            "---\nstatus: {st}\npolygon_status: assigned\n---\n"
            "## Territorial extent\n\n**Polygon status:** Not yet assigned.\n"
        )
        pages = {
            "ret-1800-1900": contradicting.format(st="retired"),
            "sup-1800-1900": contradicting.format(st="superseded"),
            "_template": contradicting.format(st="verified"),
        }
        mod = _stage_polygon_status_prose(tmp_path, monkeypatch, pages)
        assert mod.main() == 0
        assert "0 page(s) with a polygon headline checked" in capsys.readouterr().out

    def test_bidirectional_baseline_accepts_known_and_rejects_stale(
        self, tmp_path, monkeypatch, capsys
    ):
        bad = (
            "---\nstatus: verified\npolygon_status: assigned\n---\n"
            "## Territorial extent\n\n**Polygon status:** Not yet assigned.\n"
        )
        good = (
            "---\nstatus: verified\npolygon_status: assigned\n---\n"
            "## Territorial extent\n\n**Polygon status:** `assigned`.\n"
        )
        mod_ok = _stage_polygon_status_prose(
            tmp_path / "ok",
            monkeypatch,
            {"known-1800-2025": bad},
            baseline_lines=["known-1800-2025  # temporary"],
        )
        assert mod_ok.main() == 0
        assert "1 contradiction(s), 1 baselined" in capsys.readouterr().out

        mod_stale = _stage_polygon_status_prose(
            tmp_path / "stale",
            monkeypatch,
            {"known-1800-2025": good},
            baseline_lines=["known-1800-2025  # already fixed"],
        )
        assert mod_stale.main() == 1
        assert "baseline line for known-1800-2025 no longer matches anything" in capsys.readouterr().out

    def test_list_flag_outputs_headline_verdicts(self, tmp_path, monkeypatch, capsys):
        page = (
            "---\nstatus: verified\npolygon_status: assigned\n---\n"
            "## Territorial extent\n\n**Polygon status:** `assigned` via CShapes.\n"
        )
        mod = _stage_polygon_status_prose(
            tmp_path, monkeypatch, {"esp-1800-2025": page}, argv=["--list"]
        )
        assert mod.main() == 0
        out = capsys.readouterr().out
        assert "esp-1800-2025" in out
        assert "L7:" in out


# ---------------------------------------------------------------------------
# 10. scripts/validate_routed_units_are_aliased.py
# ---------------------------------------------------------------------------

LEDGER_ROUTED_FIELDS = [
    "country",
    "unit_id",
    "admin_name",
    "page_polity_code",
    "matched_polity_code",
    "extra_pages",
    "coverage_json",
]
ALIAS_MAP_FIELDS = ["source_label", "polity_code", "year_start", "year_end", "source"]


def _stage_routed_units(
    tmp_path: Path,
    monkeypatch,
    ledger_rows: list[dict] | None,
    alias_rows: list[dict],
    polity_rows: list[dict],
):
    mod = importlib.import_module("validate_routed_units_are_aliased")
    ledger_path = tmp_path / "routing_verdicts.csv"
    alias_path = tmp_path / "label_alias_map.csv"
    poldb_path = tmp_path / "polities_database.csv"
    if ledger_rows is not None:
        _write_csv(ledger_path, LEDGER_ROUTED_FIELDS, ledger_rows)
    _write_csv(alias_path, ALIAS_MAP_FIELDS, alias_rows)
    _write_csv(poldb_path, POLITY_FIELDS, polity_rows)
    monkeypatch.setattr(mod, "LEDGER", str(ledger_path))
    monkeypatch.setattr(mod, "ALIASES", str(alias_path))
    monkeypatch.setattr(mod, "POLDB", str(poldb_path))
    return mod


class TestValidateRoutedUnitsAreAliased:
    def test_routed_units_covered_by_unit_id_or_normalized_admin_name_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        polities = [
            _polity_row("PRT-04-1835-2025", 1835, 2025),
            _polity_row("ARG-H-1951-2025", 1951, 2025),
        ]
        aliases = [
            # Matched via normalized admin_name (accent + case + leading "The")
            {"source_label": "the braganca", "polity_code": "PRT-04-1835-2025", "year_start": "1835", "year_end": "2025", "source": "juan"},
            # Matched via unit_id
            {"source_label": "ARG-CHACO", "polity_code": "ARG-H-1951-2025", "year_start": "1951", "year_end": "2025", "source": "juan"},
        ]
        ledger = [
            {
                "country": "PRT",
                "unit_id": "PRT-PTBG",
                "admin_name": "Bragan\u00e7a",
                "page_polity_code": "PRT-04-1835-2025",
                "matched_polity_code": "",
                "extra_pages": "",
                "coverage_json": json.dumps({"segments": [{"start_year": 1880, "end_year": 2020, "disposition": "matched"}]}),
            },
            {
                "country": "ARG",
                "unit_id": "ARG-CHACO",
                "admin_name": "Chaco",
                "page_polity_code": "",
                "matched_polity_code": "ARG-H-1951-2025",
                "extra_pages": "",
                "coverage_json": json.dumps([{"start_year": 1955, "end_year": 2010, "disposition": "proposed"}]),
            },
        ]
        mod = _stage_routed_units(tmp_path, monkeypatch, ledger, aliases, polities)
        assert mod.main() == 0
        assert "PASS: every routed year of 2 unit(s)" in capsys.readouterr().out

    def test_catches_unaliased_unit_and_partial_year_gap_braganca_shape(
        self, tmp_path, monkeypatch, capsys
    ):
        polities = [
            _polity_row("CAL-1850-2025", 1850, 2025),
            _polity_row("PRT-04-1835-2025", 1835, 2025),
        ]
        aliases = [
            # Partial alias starting in 1989 leaves 1880-1988 (109 years) uncovered
            {"source_label": "PRT-PTBG", "polity_code": "PRT-04-1835-2025", "year_start": "1989", "year_end": "2025", "source": "juan"},
        ]
        ledger = [
            {
                "country": "USA",
                "unit_id": "USA-CALIFORNIA",
                "admin_name": "California",
                "page_polity_code": "CAL-1850-2025",
                "matched_polity_code": "",
                "extra_pages": "",
                "coverage_json": json.dumps({"segments": [{"start_year": 1866, "end_year": 1900, "disposition": "matched"}]}),
            },
            {
                "country": "PRT",
                "unit_id": "PRT-PTBG",
                "admin_name": "PT_BG",
                "page_polity_code": "PRT-04-1835-2025",
                "matched_polity_code": "",
                "extra_pages": "",
                "coverage_json": json.dumps({"segments": [{"start_year": 1880, "end_year": 2000, "disposition": "proposed"}]}),
            },
        ]
        mod = _stage_routed_units(tmp_path, monkeypatch, ledger, aliases, polities)
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "PRT-PTBG" in out
        assert "1880-1988, 109 year(s) with no alias" in out
        assert "USA-CALIFORNIA" in out
        assert "1866-1900, 35 year(s) with no alias" in out
        # Worst gap (109) listed before smaller gap (35)
        assert out.index("PRT-PTBG") < out.index("USA-CALIFORNIA")

    def test_catches_alias_pointing_to_wrong_polity_code(
        self, tmp_path, monkeypatch, capsys
    ):
        polities = [
            _polity_row("AAA-01-1850-2025", 1850, 2025),
            _polity_row("AAA-02-1850-2025", 1850, 2025),
        ]
        aliases = [
            {"source_label": "AAA-NORTH", "polity_code": "AAA-02-1850-2025", "year_start": "1850", "year_end": "2025", "source": "juan"},
        ]
        ledger = [
            {
                "country": "AAA",
                "unit_id": "AAA-NORTH",
                "admin_name": "North",
                "page_polity_code": "AAA-01-1850-2025",
                "matched_polity_code": "",
                "extra_pages": "",
                "coverage_json": json.dumps({"segments": [{"start_year": 1900, "end_year": 1910, "disposition": "matched"}]}),
            }
        ]
        mod = _stage_routed_units(tmp_path, monkeypatch, ledger, aliases, polities)
        assert mod.main() == 1
        assert "1900-1910, 11 year(s) with no alias" in capsys.readouterr().out

    def test_back_cast_and_unroutable_segments_excluded(
        self, tmp_path, monkeypatch, capsys
    ):
        polities = [_polity_row("AAA-01-1900-2025", 1900, 2025)]
        ledger = [
            {
                "country": "AAA",
                "unit_id": "AAA-U1",
                "admin_name": "Unit 1",
                "page_polity_code": "AAA-01-1900-2025",
                "matched_polity_code": "",
                "extra_pages": "",
                "coverage_json": json.dumps({
                    "segments": [
                        {"start_year": 1850, "end_year": 1899, "disposition": "back_cast"},
                        {"start_year": 1900, "end_year": 1950, "disposition": "unroutable"},
                    ]
                }),
            }
        ]
        mod = _stage_routed_units(tmp_path, monkeypatch, ledger, [], polities)
        assert mod.main() == 0
        assert "0 unit(s)" in capsys.readouterr().out

    def test_segment_years_outside_polity_exclusive_span_ignored(
        self, tmp_path, monkeypatch, capsys
    ):
        """Polity [1900, 1950) excludes 1950; segment 1890-1950 needs aliases only for 1900-1949."""
        polities = [_polity_row("AAA-01-1900-1950", 1900, 1950)]
        aliases = [
            {"source_label": "AAA-U1", "polity_code": "AAA-01-1900-1950", "year_start": "1900", "year_end": "1949", "source": "juan"},
        ]
        ledger = [
            {
                "country": "AAA",
                "unit_id": "AAA-U1",
                "admin_name": "U1",
                "page_polity_code": "AAA-01-1900-1950",
                "matched_polity_code": "",
                "extra_pages": "",
                "coverage_json": json.dumps({"segments": [{"start_year": 1890, "end_year": 1950, "disposition": "matched"}]}),
            }
        ]
        mod = _stage_routed_units(tmp_path, monkeypatch, ledger, aliases, polities)
        assert mod.main() == 0
        assert "PASS:" in capsys.readouterr().out

    def test_extra_pages_json_and_delimited_eras_checked_for_aliases(
        self, tmp_path, monkeypatch, capsys
    ):
        polities = [
            _polity_row("ARG-HT-1884-1951", 1884, 1951),
            _polity_row("ARG-H-1951-2025", 1951, 2025),
        ]
        ledger_json = [
            {
                "country": "ARG",
                "unit_id": "ARG-CHACO",
                "admin_name": "Chaco",
                "page_polity_code": "ARG-H-1951-2025",
                "matched_polity_code": "",
                "extra_pages": json.dumps([{"polity_code": "ARG-HT-1884-1951", "span": "1884-1951"}]),
                "coverage_json": json.dumps({
                    "segments": [
                        {"start_year": 1900, "end_year": 1950, "disposition": "matched"},
                        {"start_year": 1951, "end_year": 2000, "disposition": "matched"},
                    ]
                }),
            }
        ]
        # Missing alias for extra_pages era (1900-1950) -> FAIL
        aliases_missing = [
            {"source_label": "ARG-CHACO", "polity_code": "ARG-H-1951-2025", "year_start": "1951", "year_end": "2025", "source": "juan"},
        ]
        mod_fail = _stage_routed_units(tmp_path / "fail", monkeypatch, ledger_json, aliases_missing, polities)
        assert mod_fail.main() == 1
        assert "1900-1950, 51 year(s) with no alias" in capsys.readouterr().out

        # Adding alias for extra_pages era (also verify plain delimited extra_pages format) -> PASS
        ledger_delim = [dict(ledger_json[0], extra_pages="ARG-HT-1884-1951; ")]
        aliases_complete = aliases_missing + [
            {"source_label": "Chaco", "polity_code": "ARG-HT-1884-1951", "year_start": "1884", "year_end": "1950", "source": "juan"},
        ]
        mod_ok = _stage_routed_units(tmp_path / "ok", monkeypatch, ledger_delim, aliases_complete, polities)
        assert mod_ok.main() == 0
        assert "PASS:" in capsys.readouterr().out

    def test_unranged_alias_covers_full_polity_span(
        self, tmp_path, monkeypatch, capsys
    ):
        polities = [_polity_row("AAA-01-1800-2025", 1800, 2025)]
        aliases = [
            {"source_label": "AAA-U1", "polity_code": "AAA-01-1800-2025", "year_start": "", "year_end": "", "source": ""},
        ]
        ledger = [
            {
                "country": "AAA",
                "unit_id": "AAA-U1",
                "admin_name": "U1",
                "page_polity_code": "AAA-01-1800-2025",
                "matched_polity_code": "",
                "extra_pages": "",
                "coverage_json": json.dumps({"segments": [{"start_year": 1800, "end_year": 2024, "disposition": "matched"}]}),
            }
        ]
        mod = _stage_routed_units(tmp_path, monkeypatch, ledger, aliases, polities)
        assert mod.main() == 0

    def test_missing_ledger_skips_with_exit_zero(self, tmp_path, monkeypatch, capsys):
        mod = _stage_routed_units(tmp_path, monkeypatch, None, [], [])
        assert mod.main() == 0
        assert "SKIP:" in capsys.readouterr().out

    def test_dead_polity_and_malformed_coverage_json_do_not_crash(
        self, tmp_path, monkeypatch, capsys
    ):
        polities = [_polity_row("DEAD-1800-2025", 1800, 2025, status="retired")]
        ledger = [
            {
                "country": "AAA",
                "unit_id": "AAA-DEAD",
                "admin_name": "Dead",
                "page_polity_code": "DEAD-1800-2025",
                "matched_polity_code": "",
                "extra_pages": "",
                "coverage_json": json.dumps({"segments": [{"start_year": 1900, "end_year": 1950, "disposition": "matched"}]}),
            },
            {
                "country": "AAA",
                "unit_id": "AAA-BADJSON",
                "admin_name": "Bad",
                "page_polity_code": "DEAD-1800-2025",
                "matched_polity_code": "",
                "extra_pages": "",
                "coverage_json": "{not valid json",
            },
        ]
        mod = _stage_routed_units(tmp_path, monkeypatch, ledger, [], polities)
        assert mod.main() == 0
        assert "0 unit(s)" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# 11. scripts/validate_panel_units_shared_polity.py
# ---------------------------------------------------------------------------

PANEL_LEDGER_FIELDS = [
    "unit_id",
    "matched_polity_code",
    "page_polity_code",
    "coverage_json",
]


def _stage_panel_shared_polity(
    tmp_path: Path,
    monkeypatch,
    ledger_rows: list[dict] | None,
    *,
    shared: dict[tuple[str, str, str], str] | None = None,
    panel_df_rows: list[dict] | None = None,
):
    mod = importlib.import_module("validate_panel_units_shared_polity")
    ledger_path = tmp_path / "routing_verdicts.csv"
    panel_path = tmp_path / "subnational_panel.parquet"
    if ledger_rows is not None:
        _write_csv(ledger_path, PANEL_LEDGER_FIELDS, ledger_rows)
    if panel_df_rows is not None:
        pd = pytest.importorskip("pandas")
        pytest.importorskip("pyarrow")
        panel_path.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(panel_df_rows).to_parquet(panel_path, index=False)
    monkeypatch.setattr(mod, "LEDGER", str(ledger_path))
    monkeypatch.setattr(mod, "PANEL", str(panel_path))
    monkeypatch.setattr(mod, "SHARED", {} if shared is None else shared)
    return mod


class TestValidatePanelUnitsSharedPolity:
    def test_non_overlapping_distinct_polities_and_unroutable_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        ledger = [
            {
                "unit_id": "ESP-A",
                "matched_polity_code": "ESP-01-1833-2025",
                "page_polity_code": "",
                "coverage_json": json.dumps({"segments": [{"start_year": 1900, "end_year": 1950, "disposition": "matched"}]}),
            },
            # Same polity, strictly non-overlapping years (1951 > 1950) -> PASS
            {
                "unit_id": "ESP-B",
                "matched_polity_code": "ESP-01-1833-2025",
                "page_polity_code": "",
                "coverage_json": json.dumps({"segments": [{"start_year": 1951, "end_year": 2000, "disposition": "proposed"}]}),
            },
            # Same polity & years, but unroutable -> ignored -> PASS
            {
                "unit_id": "ESP-C",
                "matched_polity_code": "ESP-01-1833-2025",
                "page_polity_code": "",
                "coverage_json": json.dumps({"segments": [{"start_year": 1900, "end_year": 2000, "disposition": "unroutable"}]}),
            },
        ]
        mod = _stage_panel_shared_polity(tmp_path, monkeypatch, ledger)
        assert mod.main() == 0
        out = capsys.readouterr().out
        assert "0 pair(s) (registered 0)" in out
        assert "SKIP arm B: panel absent" in out
        assert "PASS:" in out

    def test_catches_unregistered_coexisting_panel_units_on_same_polity(
        self, tmp_path, monkeypatch, capsys
    ):
        ledger = [
            {
                "unit_id": "ESP-ES705",
                "matched_polity_code": "",
                "page_polity_code": "",
                "coverage_json": json.dumps({"segments": [{"polity_code": "ESP-35-1927-2025", "start_year": 1950, "end_year": 2000, "disposition": "matched"}]}),
            },
            {
                "unit_id": "ESP-ES701",
                "matched_polity_code": "",
                "page_polity_code": "",
                "coverage_json": json.dumps({"segments": [{"polity_code": "ESP-35-1927-2025", "start_year": 1980, "end_year": 2020, "disposition": "back_cast"}]}),
            },
        ]
        mod = _stage_panel_shared_polity(tmp_path, monkeypatch, ledger)
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "ESP-ES701 and ESP-ES705 both route to ESP-35-1927-2025 in 1980-2000" in out

    def test_single_boundary_year_overlap_and_row_fallback_polity_code_caught(
        self, tmp_path, monkeypatch, capsys
    ):
        """Inclusive segment years: 1900-1950 and 1950-2000 overlap at 1950-1950."""
        ledger = [
            {
                "unit_id": "U-1",
                "matched_polity_code": "POL-1800-2025",
                "page_polity_code": "",
                "coverage_json": json.dumps({"segments": [{"start_year": 1900, "end_year": 1950, "disposition": "matched"}]}),
            },
            {
                "unit_id": "U-2",
                "matched_polity_code": "",
                "page_polity_code": "POL-1800-2025",
                "coverage_json": json.dumps([{"start_year": 1950, "end_year": 2000, "disposition": "proposed"}]),
            },
        ]
        mod = _stage_panel_shared_polity(tmp_path, monkeypatch, ledger)
        assert mod.main() == 1
        assert "U-1 and U-2 both route to POL-1800-2025 in 1950-1950" in capsys.readouterr().out

    def test_bidirectional_shared_registry_accepts_registered_and_rejects_stale(
        self, tmp_path, monkeypatch, capsys
    ):
        ledger = [
            {
                "unit_id": "ESP-ES53",
                "matched_polity_code": "ESP-07-1833-2025",
                "page_polity_code": "",
                "coverage_json": json.dumps({"segments": [{"start_year": 1960, "end_year": 2000, "disposition": "matched"}]}),
            },
            {
                "unit_id": "ESP-ES531",
                "matched_polity_code": "ESP-07-1833-2025",
                "page_polity_code": "",
                "coverage_json": json.dumps({"segments": [{"start_year": 1960, "end_year": 2000, "disposition": "matched"}]}),
            },
        ]
        reg_key = ("ESP-07-1833-2025", "ESP-ES53", "ESP-ES531")
        mod_ok = _stage_panel_shared_polity(
            tmp_path / "ok", monkeypatch, ledger, shared={reg_key: "disjoint indicators"}
        )
        assert mod_ok.main() == 0
        assert "PASS:" in capsys.readouterr().out

        stale_key = ("ESP-35-1927-2025", "ESP-ES701", "ESP-ES705")
        mod_stale = _stage_panel_shared_polity(
            tmp_path / "stale",
            monkeypatch,
            ledger,
            shared={reg_key: "live", stale_key: "gone"},
        )
        assert mod_stale.main() == 1
        assert f"registered pair {stale_key} no longer shares a polity" in capsys.readouterr().out

    def test_arm_b_passes_when_registered_pair_has_disjoint_cells_or_disjoint_years(
        self, tmp_path, monkeypatch, capsys
    ):
        ledger = [
            {
                "unit_id": "ESP-ES53",
                "matched_polity_code": "ESP-07-1833-2025",
                "page_polity_code": "",
                "coverage_json": json.dumps({"segments": [{"start_year": 1970, "end_year": 1980, "disposition": "matched"}]}),
            },
            {
                "unit_id": "ESP-ES531",
                "matched_polity_code": "ESP-07-1833-2025",
                "page_polity_code": "",
                "coverage_json": json.dumps({"segments": [{"start_year": 1970, "end_year": 1980, "disposition": "matched"}]}),
            },
        ]
        # Disjoint indicator inside overlap (1975) AND identical cell outside overlap (1990)
        panel_rows = [
            {"admin_unit_id": "ESP-ES53", "item_clean": "cattle", "indicator": "livestock_stock", "unit_canonical": "head", "year": 1975},
            {"admin_unit_id": "ESP-ES531", "item_clean": "wheat", "indicator": "area", "unit_canonical": "ha", "year": 1975},
            {"admin_unit_id": "ESP-ES53", "item_clean": "wheat", "indicator": "area", "unit_canonical": "ha", "year": 1990},
            {"admin_unit_id": "ESP-ES531", "item_clean": "wheat", "indicator": "area", "unit_canonical": "ha", "year": 1990},
        ]
        mod = _stage_panel_shared_polity(
            tmp_path,
            monkeypatch,
            ledger,
            shared={("ESP-07-1833-2025", "ESP-ES53", "ESP-ES531"): "disjoint"},
            panel_df_rows=panel_rows,
        )
        assert mod.main() == 0
        out = capsys.readouterr().out
        assert "shared 0" in out
        assert "PASS:" in out

    def test_arm_b_catches_shared_cell_within_overlap_years(
        self, tmp_path, monkeypatch, capsys
    ):
        ledger = [
            {
                "unit_id": "ESP-ES53",
                "matched_polity_code": "ESP-07-1833-2025",
                "page_polity_code": "",
                "coverage_json": json.dumps({"segments": [{"start_year": 1970, "end_year": 1980, "disposition": "matched"}]}),
            },
            {
                "unit_id": "ESP-ES531",
                "matched_polity_code": "ESP-07-1833-2025",
                "page_polity_code": "",
                "coverage_json": json.dumps({"segments": [{"start_year": 1970, "end_year": 1980, "disposition": "matched"}]}),
            },
        ]
        panel_rows = [
            {"admin_unit_id": "ESP-ES53", "item_clean": "wheat", "indicator": "area", "unit_canonical": "ha", "year": 1975},
            {"admin_unit_id": "ESP-ES531", "item_clean": "wheat", "indicator": "area", "unit_canonical": "ha", "year": 1975},
        ]
        mod = _stage_panel_shared_polity(
            tmp_path,
            monkeypatch,
            ledger,
            shared={("ESP-07-1833-2025", "ESP-ES53", "ESP-ES531"): "claimed disjoint"},
            panel_df_rows=panel_rows,
        )
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "ESP-ES53 and ESP-ES531 share 1 (item, indicator, unit, year) cell(s)" in out
        assert "WHEP would average them" in out

    def test_missing_or_malformed_ledger_returns_exit_code_1(
        self, tmp_path, monkeypatch, capsys
    ):
        mod_miss = _stage_panel_shared_polity(tmp_path / "miss", monkeypatch, None)
        assert mod_miss.main() == 1
        assert "cannot read the routing ledger" in capsys.readouterr().out

        mod_bad = _stage_panel_shared_polity(
            tmp_path / "bad",
            monkeypatch,
            [
                {
                    "unit_id": "U-1",
                    "matched_polity_code": "POL-1800-2025",
                    "page_polity_code": "",
                    "coverage_json": '{"segments": "not-a-list"}',
                }
            ],
        )
        assert mod_bad.main() == 1
        assert "not a list or segments dict" in capsys.readouterr().out

    def test_same_unit_multiple_segments_does_not_self_collide(
        self, tmp_path, monkeypatch, capsys
    ):
        ledger = [
            {
                "unit_id": "ESP-ES53",
                "matched_polity_code": "ESP-07-1833-2025",
                "page_polity_code": "",
                "coverage_json": json.dumps({
                    "segments": [
                        {"start_year": 1960, "end_year": 1980, "disposition": "matched"},
                        {"start_year": 1970, "end_year": 1990, "disposition": "back_cast"},
                    ]
                }),
            }
        ]
        mod = _stage_panel_shared_polity(tmp_path, monkeypatch, ledger)
        assert mod.main() == 0
        assert "0 pair(s)" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# 12. scripts/validate_alias_labels_cross_country.py
# ---------------------------------------------------------------------------

XC_LEDGER_FIELDS = ["unit_id", "admin_name"]
XC_NAMES_FIELDS = ["unit_id", "country", "admin_name", "first_year", "last_year", "valued_rows"]
XC_CONTAIN_FIELDS = ["member_code", "container_code"]


def _stage_alias_cross_country(
    tmp_path: Path,
    monkeypatch,
    *,
    ledger_rows: list[dict] | None,
    names_rows: list[dict] | None,
    alias_rows: list[dict] | None,
    polity_rows: list[dict] | None,
    contain_rows: list[dict] | None = None,
    panel_df_rows: list[dict] | None = None,
    argv: list[str] | None = None,
):
    mod = importlib.import_module("validate_alias_labels_cross_country")
    ledger_path = tmp_path / "routing_verdicts.csv"
    names_path = tmp_path / "panel_unit_names.csv"
    alias_path = tmp_path / "label_alias_map.csv"
    poldb_path = tmp_path / "polities_database.csv"
    contain_path = tmp_path / "polity_containment.csv"
    panel_path = tmp_path / "panel.parquet"

    if ledger_rows is not None:
        _write_csv(ledger_path, XC_LEDGER_FIELDS, ledger_rows)
    if names_rows is not None:
        _write_csv(names_path, XC_NAMES_FIELDS, names_rows)
    if alias_rows is not None:
        _write_csv(alias_path, ALIAS_MAP_FIELDS, alias_rows)
    if polity_rows is not None:
        _write_csv(poldb_path, POLITY_FIELDS, polity_rows)
    if contain_rows is not None:
        _write_csv(contain_path, XC_CONTAIN_FIELDS, contain_rows)
    if panel_df_rows is not None:
        pd = pytest.importorskip("pandas")
        pytest.importorskip("pyarrow")
        panel_path.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(panel_df_rows).to_parquet(panel_path, index=False)

    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "LEDGER", str(ledger_path))
    monkeypatch.setattr(mod, "NAMES", str(names_path))
    monkeypatch.setattr(mod, "ALIASES", str(alias_path))
    monkeypatch.setattr(mod, "POLDB", str(poldb_path))
    monkeypatch.setattr(mod, "CONTAIN", str(contain_path))
    monkeypatch.setattr(mod, "PANEL", str(panel_path))
    monkeypatch.setattr(
        sys, "argv", ["validate_alias_labels_cross_country.py"] + (argv or [])
    )
    return mod


class TestValidateAliasLabelsCrossCountry:
    def test_same_country_and_benign_non_carrying_source_scoped_rules_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        ledger = [{"unit_id": "USA-GEORGIA", "admin_name": "Georgia"}]
        names = [{"unit_id": "USA-GEORGIA", "country": "USA", "admin_name": "Georgia", "first_year": "1900", "last_year": "2020", "valued_rows": "1000"}]
        polities = [
            _polity_row("USA-GA-1800-2025", 1800, 2025, iso3="USA"),
            _polity_row("GEO-1991-2025", 1991, 2025, iso3="GEO"),
        ]
        aliases = [
            # Same country -> valid
            {"source_label": "Georgia", "source": "juan-subnational", "polity_code": "USA-GA-1800-2025", "year_start": "1900", "year_end": "2020"},
            # Source-scoped to faostat (which does NOT carry USA-GEORGIA) -> benign
            {"source_label": "Georgia", "source": "faostat", "polity_code": "GEO-1991-2025", "year_start": "1991", "year_end": "2025"},
        ]
        mod = _stage_alias_cross_country(
            tmp_path,
            monkeypatch,
            ledger_rows=ledger,
            names_rows=names,
            alias_rows=aliases,
            polity_rows=polities,
            contain_rows=[],
        )
        assert mod.main() == 0
        out = capsys.readouterr().out
        assert "PASS: no alias rule routes a panel unit's label to another country" in out
        assert "1 source-scoped rule(s) name a unit their source does not carry" in out

    def test_catches_blank_source_cross_country_rule_with_normalization(
        self, tmp_path, monkeypatch, capsys
    ):
        """Blank-source rule matching via accent/case/article folding must FAIL."""
        ledger = [{"unit_id": "ARG-FORMOSA", "admin_name": "Formosa"}]
        names = [{"unit_id": "ARG-FORMOSA", "country": "ARG", "admin_name": "Formosa", "first_year": "1900", "last_year": "1945", "valued_rows": "11284"}]
        polities = [
            _polity_row("ARG-P-1955-2025", 1955, 2025, iso3="ARG"),
            _polity_row("TWN-1895-1945", 1895, 1945, iso3="TWN"),
        ]
        aliases = [
            {"source_label": "The Formos\u00e1!", "source": "", "polity_code": "TWN-1895-1945", "year_start": "1895", "year_end": "1945"},
        ]
        mod = _stage_alias_cross_country(
            tmp_path,
            monkeypatch,
            ledger_rows=ledger,
            names_rows=names,
            alias_rows=aliases,
            polity_rows=polities,
            contain_rows=[],
        )
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "1 alias rule(s) route a panel unit's label to another country" in out
        assert "TWN-1895-1945  (blank source)" in out
        assert "is also ARG-FORMOSA (ARG; Formosa; 11,284 valued panel rows)" in out

    def test_catches_source_scoped_rule_when_source_also_carries_unit(
        self, tmp_path, monkeypatch, capsys
    ):
        """If source X carries unit via unit_id, a source-X rule on admin_name to another country fails."""
        ledger = [{"unit_id": "ARG-FORMOSA", "admin_name": "Formosa"}]
        names = [{"unit_id": "ARG-FORMOSA", "country": "ARG", "admin_name": "Formosa", "first_year": "1900", "last_year": "1945", "valued_rows": "500"}]
        polities = [
            _polity_row("ARG-P-1955-2025", 1955, 2025, iso3="ARG"),
            _polity_row("TWN-1895-1945", 1895, 1945, iso3="TWN"),
        ]
        aliases = [
            # juan-subnational carries ARG-FORMOSA via unit_id -> ARG
            {"source_label": "ARG-FORMOSA", "source": "juan-subnational", "polity_code": "ARG-P-1955-2025", "year_start": "1900", "year_end": "1945"},
            # Same source routes "Formosa" to TWN -> MUST FAIL
            {"source_label": "Formosa", "source": "juan-subnational", "polity_code": "TWN-1895-1945", "year_start": "1895", "year_end": "1945"},
        ]
        mod = _stage_alias_cross_country(
            tmp_path,
            monkeypatch,
            ledger_rows=ledger,
            names_rows=names,
            alias_rows=aliases,
            polity_rows=polities,
            contain_rows=[],
        )
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "(juan-subnational also carries ARG-FORMOSA)" in out

    def test_containment_and_successor_chains_establish_country_membership_with_cycles(
        self, tmp_path, monkeypatch, capsys
    ):
        """Polity with blank iso3 inherits country via containment and successor graphs safely."""
        ledger = [
            {"unit_id": "CAN-ON", "admin_name": "Ontario"},
            {"unit_id": "IND-PB", "admin_name": "Punjab"},
        ]
        names = [
            {"unit_id": "CAN-ON", "country": "CAN", "admin_name": "Ontario", "first_year": "1870", "last_year": "2020", "valued_rows": "100"},
            {"unit_id": "IND-PB", "country": "IND", "admin_name": "Punjab", "first_year": "1900", "last_year": "2020", "valued_rows": "100"},
        ]
        polities = [
            # Blank iso3, reaches CAN via containment edge -> container with iso3=CAN
            _polity_row("ONT-SUB-1867-2025", 1867, 2025, iso3=""),
            _polity_row("CAN-1867-2025", 1867, 2025, iso3="CAN"),
            # Blank iso3, reaches IND via 2-hop successor chain containing a cycle
            _polity_row("PNB-COL-1849-1947", 1849, 1947, iso3="", successor="PNB-MID-1947-1950"),
            _polity_row("PNB-MID-1947-1950", 1947, 1950, iso3="", successor="PNB-COL-1849-1947; IND-1950-2025"),
            _polity_row("IND-1950-2025", 1950, 2025, iso3="IND"),
        ]
        contain = [{"member_code": "ONT-SUB-1867-2025", "container_code": "CAN-1867-2025"}]
        aliases = [
            {"source_label": "Ontario", "source": "", "polity_code": "ONT-SUB-1867-2025", "year_start": "", "year_end": ""},
            {"source_label": "Punjab", "source": "", "polity_code": "PNB-COL-1849-1947", "year_start": "", "year_end": ""},
        ]
        mod = _stage_alias_cross_country(
            tmp_path,
            monkeypatch,
            ledger_rows=ledger,
            names_rows=names,
            alias_rows=aliases,
            polity_rows=polities,
            contain_rows=contain,
        )
        assert mod.main() == 0
        assert "PASS:" in capsys.readouterr().out

    def test_qualified_label_does_not_collide_with_base_panel_unit_name(
        self, tmp_path, monkeypatch, capsys
    ):
        ledger = [{"unit_id": "ARG-FORMOSA", "admin_name": "Formosa"}]
        names = [{"unit_id": "ARG-FORMOSA", "country": "ARG", "admin_name": "Formosa", "first_year": "1900", "last_year": "1945", "valued_rows": "100"}]
        polities = [_polity_row("TWN-1895-1945", 1895, 1945, iso3="TWN")]
        aliases = [
            # Qualified label keeps '(Taiwan)' in norm(), so it does not match 'formosa'
            {"source_label": "Formosa (Taiwan)", "source": "", "polity_code": "TWN-1895-1945", "year_start": "1895", "year_end": "1945"},
        ]
        mod = _stage_alias_cross_country(
            tmp_path,
            monkeypatch,
            ledger_rows=ledger,
            names_rows=names,
            alias_rows=aliases,
            polity_rows=polities,
            contain_rows=[],
        )
        assert mod.main() == 0
        assert "0 rule(s) on a unit label" in capsys.readouterr().out

    def test_catches_panel_unit_names_lagging_behind_ledger(
        self, tmp_path, monkeypatch, capsys
    ):
        ledger = [
            {"unit_id": "ARG-FORMOSA", "admin_name": "Formosa"},
            {"unit_id": "ARG-NEW", "admin_name": "New Province"},
        ]
        names = [
            {"unit_id": "ARG-FORMOSA", "country": "ARG", "admin_name": "Other Name", "first_year": "1900", "last_year": "2000", "valued_rows": "50"},
        ]
        mod = _stage_alias_cross_country(
            tmp_path,
            monkeypatch,
            ledger_rows=ledger,
            names_rows=names,
            alias_rows=[],
            polity_rows=[],
            contain_rows=[],
        )
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "2 ledger unit/name pair(s) are not in" in out
        assert "ARG-FORMOSA ('Formosa')" in out
        assert "ARG-NEW ('New Province')" in out

    def test_missing_required_input_file_returns_exit_code_1(
        self, tmp_path, monkeypatch, capsys
    ):
        mod = _stage_alias_cross_country(
            tmp_path,
            monkeypatch,
            ledger_rows=[],
            names_rows=None,  # missing panel_unit_names.csv
            alias_rows=[],
            polity_rows=[],
            contain_rows=[],
        )
        assert mod.main() == 1
        assert "is missing" in capsys.readouterr().out

    def test_refresh_generates_panel_unit_names_and_handles_missing_parquet(
        self, tmp_path, monkeypatch, capsys
    ):
        # Missing parquet -> exit 1
        mod_miss = _stage_alias_cross_country(
            tmp_path / "miss",
            monkeypatch,
            ledger_rows=None,
            names_rows=None,
            alias_rows=None,
            polity_rows=None,
            argv=["--refresh"],
        )
        assert mod_miss.main() == 1
        assert "panel not found" in capsys.readouterr().out

        # Present parquet -> aggregates non-null valued rows atomically
        panel_rows = [
            {"country_clean": "MEX", "admin_unit_id": "MEX-CMX", "admin_name_clean": "Distrito Federal", "year": 1950, "value_canonical": 10.0},
            {"country_clean": "MEX", "admin_unit_id": "MEX-CMX", "admin_name_clean": "Distrito Federal", "year": 1980, "value_canonical": 20.0},
            {"country_clean": "MEX", "admin_unit_id": "MEX-CMX", "admin_name_clean": "Distrito Federal", "year": 1990, "value_canonical": None},
            {"country_clean": "MEX", "admin_unit_id": "MEX-CMX", "admin_name_clean": "Ciudad de M\u00e9xico", "year": 2016, "value_canonical": 30.0},
        ]
        mod_ok = _stage_alias_cross_country(
            tmp_path / "ok",
            monkeypatch,
            ledger_rows=None,
            names_rows=None,
            alias_rows=None,
            polity_rows=None,
            panel_df_rows=panel_rows,
            argv=["--refresh"],
        )
        assert mod_ok.main() == 0
        out = capsys.readouterr().out
        assert "2 (unit, name) pairs over 1 units" in out
        with (tmp_path / "ok" / "panel_unit_names.csv").open(encoding="utf-8") as fh:
            written = list(csv.DictReader(fh))
        assert len(written) == 2
        df_row = [r for r in written if r["admin_name"] == "Distrito Federal"][0]
        assert df_row["first_year"] == "1950"
        assert df_row["last_year"] == "1980"
        assert df_row["valued_rows"] == "2"

    def test_unit_id_form_collision_caught_as_well_as_admin_name(
        self, tmp_path, monkeypatch, capsys
    ):
        ledger = [{"unit_id": "ESP-07", "admin_name": "Illes Balears"}]
        names = [{"unit_id": "ESP-07", "country": "ESP", "admin_name": "Illes Balears", "first_year": "1900", "last_year": "2020", "valued_rows": "300"}]
        polities = [_polity_row("FRA-1800-2025", 1800, 2025, iso3="FRA")]
        aliases = [
            # Collides on normalized unit_id ('esp 07')
            {"source_label": "ESP-07", "source": "", "polity_code": "FRA-1800-2025", "year_start": "", "year_end": ""},
        ]
        mod = _stage_alias_cross_country(
            tmp_path,
            monkeypatch,
            ledger_rows=ledger,
            names_rows=names,
            alias_rows=aliases,
            polity_rows=polities,
            contain_rows=[],
        )
        assert mod.main() == 1
        assert "FRA-1800-2025  (blank source)" in capsys.readouterr().out
