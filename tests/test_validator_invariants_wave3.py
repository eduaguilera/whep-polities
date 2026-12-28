"""Comprehensive offline synthetic invariant tests for 12 polity validators (Wave 3)
plus regression coverage for the empty-GeoDataFrame crash in
``scripts/validate_coexisting_overlaps.py``.

Each test class exercises both positive (valid synthetic fixtures pass with exit
code 0) and negative (planted defects fail with exit code 1 or 2 and report the
expected diagnostic), plus bidirectional baseline pinning and boundary semantics,
for twelve high-value geometry, area, containment, naming, FAOSTAT-map, alias,
subunit, straddle, item-correction, cell-overlap, and succession validators not
covered by Wave 1 (``tests/test_validator_invariants.py``) or Wave 2
(``tests/test_validator_invariants_wave2.py``):

1.  ``scripts/validate_area_convention.py``
2.  ``scripts/validate_area_revision_boundaries.py``
3.  ``scripts/validate_containment_sibling_overlaps.py``
4.  ``scripts/validate_live_name_ambiguity.py``
5.  ``scripts/validate_map_area_year.py``
6.  ``scripts/validate_map_era_scope.py``
7.  ``scripts/validate_unranged_aliases.py``
8.  ``scripts/validate_subunit_codes.py``
9.  ``scripts/validate_period_straddles.py``
10. ``scripts/validate_label_item_corrections.py``
11. ``scripts/validate_same_polity_overlaps.py``
12. ``scripts/validate_succession_geography.py``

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
    polygon_source: str = "cshapes-2.0",
    polygon_feature_id: str = "1",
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
        "polygon_feature_year": "1900",
        "polygon_status": polygon_status,
        "polygon_area_km2": polygon_area_km2,
        "predecessor": predecessor,
        "successor": successor,
        "polygon_feature_date": "",
        "polygon_area_source": "geodesic_wgs84",
        "stated_area_km2": "",
    }


POLITY_FIELDS = list(_polity_row("AAA-1800-1900", 1800, 1900).keys())
CONTAINMENT_FIELDS = [
    "member_code",
    "container_code",
    "start_year",
    "end_year",
    "basis",
]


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


# ---------------------------------------------------------------------------
# 0. Regression guard: scripts/validate_coexisting_overlaps.py empty GeoDataFrame
# ---------------------------------------------------------------------------


def _stage_coexisting_overlaps(
    tmp_path: Path,
    monkeypatch,
    db_rows: list[dict],
    gpkg_records: list[dict],
    *,
    containment_rows: list[dict] | None = None,
    years: tuple[int, ...] = (1990, 2000),
    tail_budget: dict[int, float] | None = None,
):
    mod = importlib.import_module("validate_coexisting_overlaps")
    csv_path = _write_csv(tmp_path / "polities_database.csv", POLITY_FIELDS, db_rows)
    gpkg_path = _write_gpkg(tmp_path / "polities_database.gpkg", gpkg_records)
    cont_path = tmp_path / "polity_containment.csv"
    if containment_rows is not None:
        _write_csv(cont_path, CONTAINMENT_FIELDS, containment_rows)
    monkeypatch.setattr(mod, "CSV", str(csv_path))
    monkeypatch.setattr(mod, "GPKG", str(gpkg_path))
    monkeypatch.setattr(mod, "_CONTAINMENT", str(cont_path))
    monkeypatch.delattr(mod._declares_container, "_cache", raising=False)
    monkeypatch.setattr(mod, "YEARS", years)
    monkeypatch.setattr(mod, "DECIDED_OVERLAPS", {})
    monkeypatch.setattr(mod, "LARGE_SLIVERS", {})
    monkeypatch.setattr(
        mod,
        "TAIL_BUDGET_KM2",
        {y: 0.0 for y in years} if tail_budget is None else tail_budget,
    )
    monkeypatch.setattr(mod, "ENCLAVE_PINS", {})
    monkeypatch.setattr(mod, "RESOLVED_TOPOLOGY_MAX_KM2", {})
    monkeypatch.setattr(sys, "argv", ["validate_coexisting_overlaps.py"])
    return mod


class TestValidateCoexistingOverlapsEmptyGdf:
    def test_empty_active_any_returns_empty_per_year_and_passes(
        self, tmp_path, monkeypatch, capsys
    ):
        """No non-exempt live rows active in YEARS must not crash on g[[]]."""
        p_a = _rect(0.0, 0.0, 1.0, 1.0)
        db_rows = [
            _polity_row("AAA-1800-1950", 1800, 1950),
            _polity_row("AGG-1800-2025", 1800, 2025, ptype="aggregate"),
            _polity_row("DED-1800-2025", 1800, 2025, status="retired"),
            _polity_row("AAA-01-1800-2025", 1800, 2025, ptype="subnational"),
        ]
        gpkg_records = [
            {"polity_code": "AAA-1800-1950", "geometry": p_a},
            {"polity_code": "AGG-1800-2025", "geometry": p_a},
            {"polity_code": "DED-1800-2025", "geometry": p_a},
            {"polity_code": "AAA-01-1800-2025", "geometry": p_a},
        ]
        cont = [
            {
                "member_code": "AAA-01-1800-2025",
                "container_code": "AGG-1800-2025",
                "start_year": "1800",
                "end_year": "2025",
                "basis": "exempt",
            }
        ]
        mod = _stage_coexisting_overlaps(
            tmp_path,
            monkeypatch,
            db_rows,
            gpkg_records,
            containment_rows=cont,
            years=(1990, 2000),
        )
        live = mod.read_live()
        assert mod.overlaps_by_year(live) == {1990: [], 2000: []}
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 0
        assert "PASS:" in out

    def test_active_rows_missing_from_gpkg_do_not_crash(
        self, tmp_path, monkeypatch, capsys
    ):
        """Active live rows with no matching GPKG geometry produce empty g cleanly."""
        db_rows = [_polity_row("AAA-1800-2025", 1800, 2025)]
        gpkg_records = [
            {"polity_code": "OTHER-1800-2025", "geometry": _rect(0.0, 0.0, 1.0, 1.0)}
        ]
        mod = _stage_coexisting_overlaps(
            tmp_path, monkeypatch, db_rows, gpkg_records, years=(1990,)
        )
        assert mod.overlaps_by_year(mod.read_live()) == {1990: []}
        assert mod.main() == 0
        assert "PASS:" in capsys.readouterr().out

    def test_mixed_active_and_empty_year_slices(self, tmp_path, monkeypatch, capsys):
        """A year slice with zero active polygons alongside a populated slice passes."""
        db_rows = [_polity_row("AAA-1800-1980", 1800, 1980)]
        gpkg_records = [
            {"polity_code": "AAA-1800-1980", "geometry": _rect(0.0, 0.0, 1.0, 1.0)}
        ]
        mod = _stage_coexisting_overlaps(
            tmp_path, monkeypatch, db_rows, gpkg_records, years=(1970, 2000)
        )
        assert mod.overlaps_by_year(mod.read_live()) == {1970: [], 2000: []}
        assert mod.main() == 0
        assert "PASS:" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# 1. scripts/validate_area_convention.py
# ---------------------------------------------------------------------------


def _make_area_convention_records(
    band_lats: list[tuple[str, list[float]]],
    *,
    area_mode: str = "wgs84",
) -> list[dict]:
    """Build synthetic GPKG records spanning specified latitude bands."""
    pyproj = pytest.importorskip("pyproj")
    pytest.importorskip("spherely")
    mod = importlib.import_module("validate_area_convention")
    repair = importlib.import_module("repair_s2_polygons")
    geod = pyproj.Geod(ellps="WGS84")
    records = []
    idx = 0
    for tag, lats in band_lats:
        for lat in lats:
            idx += 1
            poly = _rect(float(idx), lat, float(idx) + 1.0, lat + 1.0)
            if area_mode == "wgs84":
                area = mod._wgs84_geodesic_km2(poly, geod)
            elif area_mode == "s2":
                area = repair.geodesic_area_km2(poly)
            elif area_mode == "shifted":
                area = mod._wgs84_geodesic_km2(poly, geod) * 1.03
            elif area_mode == "none":
                area = None
            else:
                raise ValueError(area_mode)
            records.append(
                {
                    "polity_code": f"{tag}{idx:02d}-1800-2025",
                    "polygon_area_km2": area,
                    "geometry": poly,
                }
            )
    return records


def _stage_area_convention(tmp_path: Path, monkeypatch, records: list[dict] | None):
    mod = importlib.import_module("validate_area_convention")
    gpkg_path = tmp_path / "polities_database.gpkg"
    if records is not None:
        _write_gpkg(gpkg_path, records)
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "GPKG", str(gpkg_path))
    return mod


class TestValidateAreaConvention:
    _VALID_BANDS = [
        ("EQ", [2.0, 3.0, 4.0, 5.0, 6.0]),
        ("MD", [32.0, 33.0, 34.0, 35.0, 36.0]),
        ("HI", [52.0, 53.0, 54.0, 55.0, 56.0]),
    ]

    def test_valid_wgs84_published_areas_and_latitude_signature_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        records = _make_area_convention_records(self._VALID_BANDS, area_mode="wgs84")
        mod = _stage_area_convention(tmp_path, monkeypatch, records)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 0
        assert "15 polygons measured both ways" in out
        assert "PASS:" in out

    def test_catches_published_areas_drifting_to_spherical_s2_or_bias(
        self, tmp_path, monkeypatch, capsys
    ):
        for mode in ("s2", "shifted"):
            records = _make_area_convention_records(self._VALID_BANDS, area_mode=mode)
            mod = _stage_area_convention(tmp_path / mode, monkeypatch, records)
            rc = mod.main()
            out = capsys.readouterr().out
            assert rc == 1
            assert "no longer track the WGS84 geodesic convention" in out

    def test_catches_missing_published_polygon_area_km2(
        self, tmp_path, monkeypatch, capsys
    ):
        records = _make_area_convention_records(self._VALID_BANDS, area_mode="none")
        mod = _stage_area_convention(tmp_path, monkeypatch, records)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "no polity publishes polygon_area_km2" in out

    def test_catches_arm_a_median_out_of_envelope_and_arm_b_underpopulated(
        self, tmp_path, monkeypatch, capsys
    ):
        # All polygons above 50 deg -> projected/s2 median > 1.0000 (Arm A fails).
        high_only = [
            ("HI", [52.0, 53.0, 54.0, 55.0, 56.0]),
            ("PL", [62.0, 63.0, 64.0, 65.0, 66.0]),
        ]
        records = _make_area_convention_records(high_only, area_mode="wgs84")
        mod = _stage_area_convention(tmp_path / "high", monkeypatch, records)
        assert mod.main() == 1
        assert "outside 0.995-1.0" in capsys.readouterr().out

        # Fewer than two latitude bands with >= 5 polygons -> Arm B fails.
        one_band = [
            ("MD", [32.0, 33.0, 34.0, 35.0, 36.0]),
            ("EQ", [2.0, 3.0]),
        ]
        records2 = _make_area_convention_records(one_band, area_mode="wgs84")
        mod2 = _stage_area_convention(tmp_path / "oneband", monkeypatch, records2)
        assert mod2.main() == 1
        assert "only 1 latitude band(s) have >= 5 polygons" in capsys.readouterr().out

    def test_catches_arm_a_spread_and_arm_b_non_monotonic_latitude_inversion(
        self, tmp_path, monkeypatch, capsys
    ):
        records = _make_area_convention_records(self._VALID_BANDS, area_mode="wgs84")
        mod = _stage_area_convention(tmp_path, monkeypatch, records)
        repair = importlib.import_module("repair_s2_polygons")
        orig = repair.geodesic_area_km2

        def _inverted_s2(geom):
            # Inflate s2 at higher latitudes so projected/s2 falls with latitude and spreads > 0.02.
            factor = 1.0 + 0.001 * abs(geom.centroid.y)
            return orig(geom) * factor

        monkeypatch.setattr(repair, "geodesic_area_km2", _inverted_s2)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "above 0.02" in out
        assert "no longer rises monotonically with latitude" in out

    def test_missing_gpkg_and_wgs84_geodesic_helper_geometry_types(
        self, tmp_path, monkeypatch, capsys
    ):
        pyproj = pytest.importorskip("pyproj")
        shapely_geom = pytest.importorskip("shapely.geometry")
        mod = _stage_area_convention(tmp_path, monkeypatch, None)
        assert mod.main() == 1
        assert "missing" in capsys.readouterr().out

        geod = pyproj.Geod(ellps="WGS84")
        outer = [(0, 0), (2, 0), (2, 2), (0, 2), (0, 0)]
        hole = [(0.5, 0.5), (1.5, 0.5), (1.5, 1.5), (0.5, 1.5), (0.5, 0.5)]
        full_area = mod._wgs84_geodesic_km2(shapely_geom.Polygon(outer), geod)
        holed_area = mod._wgs84_geodesic_km2(shapely_geom.Polygon(outer, [hole]), geod)
        multi = shapely_geom.MultiPolygon([_rect(0, 0, 1, 1), _rect(2, 0, 3, 1)])
        multi_area = mod._wgs84_geodesic_km2(multi, geod)
        assert 0 < holed_area < full_area
        assert multi_area == pytest.approx(2 * mod._wgs84_geodesic_km2(_rect(0, 0, 1, 1), geod), rel=1e-6)
        assert mod._wgs84_geodesic_km2(shapely_geom.Point(0, 0), geod) == 0.0
        assert mod._wgs84_geodesic_km2(None, geod) == 0.0


# ---------------------------------------------------------------------------
# 2. scripts/validate_area_revision_boundaries.py
# ---------------------------------------------------------------------------


BASIS_FIELDS = ["polity_code", "source", "note"]


def _rev_row(
    label: str,
    source: str,
    y0: int | str,
    y1: int | str,
    a0: float | str,
    a1: float | str,
    code: str,
    ps: int | str,
    pe: int | str,
    verdict: str,
    *,
    footnote: str = "",
    step_pct: float | str | None = None,
) -> dict:
    if step_pct is None:
        step = f"{abs(float(a1) / float(a0) - 1.0) * 100:.1f}"
    else:
        step = str(step_pct)
    return {
        "label": label,
        "footnote": footnote,
        "source": source,
        "step_pct": step,
        "year_before": str(y0),
        "year_after": str(y1),
        "area_before": str(a0),
        "area_after": str(a1),
        "polity_code": code,
        "polity_start": str(ps),
        "polity_end": str(pe),
        "verdict": verdict,
    }


def _stage_area_revisions(
    tmp_path: Path,
    monkeypatch,
    rev_rows: list[dict] | None,
    polity_rows: list[dict] | None,
    basis_rows: list[dict] | None,
    *,
    min_agreeing: int = 2,
    baseline_self_refuting: int = 1,
    rev_fields: list[str] | None = None,
):
    mod = importlib.import_module("validate_area_revision_boundaries")
    table_path = tmp_path / "area_revision_boundaries.csv"
    pol_path = tmp_path / "polities_database.csv"
    basis_path = tmp_path / "source_stated_area_basis.csv"
    if rev_rows is not None:
        _write_csv(table_path, rev_fields or mod.FIELDS, rev_rows)
    if polity_rows is not None:
        _write_csv(pol_path, POLITY_FIELDS, polity_rows)
    if basis_rows is not None:
        _write_csv(basis_path, BASIS_FIELDS, basis_rows)
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "TABLE", str(table_path))
    monkeypatch.setattr(mod, "POLITIES", str(pol_path))
    monkeypatch.setattr(mod, "BASIS", str(basis_path))
    monkeypatch.setattr(mod, "MIN_AGREEING", min_agreeing)
    monkeypatch.setattr(mod, "BASELINE_SELF_REFUTING_POLITIES", baseline_self_refuting)
    return mod


class TestValidateAreaRevisionBoundaries:
    def _base_fixture(self):
        pols = [
            _polity_row("AAA-1919-1962", 1919, 1962),
            _polity_row("BBB-1920-1940", 1920, 1940),
            _polity_row("CCC-1920-1940", 1920, 1940),
        ]
        revs = [
            # AAA carries BOTH verdicts (counts as 1 self-refuting polity).
            _rev_row("A_span", "iia", 1921, 1932, 100, 200, "AAA-1919-1962", 1919, 1962, "one_polity_spans_the_revision"),
            _rev_row("A_agree", "iia", 1913, 1929, 100, 200, "AAA-1919-1962", 1919, 1962, "our_boundary_falls_between"),
            # Exclusive end_year: y1 == pe (1940) falls OUTSIDE [1920, 1940) -> boundary agrees.
            _rev_row("B_agree", "iia", 1930, 1940, 100, 180, "BBB-1920-1940", 1920, 1940, "our_boundary_falls_between"),
        ]
        basis = [{"polity_code": "CCC-1920-1940", "source": "iia", "note": "known OCR slip"}]
        return pols, revs, basis

    def test_valid_revisions_with_exclusive_end_and_pinned_self_refuting_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        pols, revs, basis = self._base_fixture()
        mod = _stage_area_revisions(tmp_path, monkeypatch, revs, pols, basis)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 0
        assert "PASS:" in out

    def test_arm_a_rejects_bad_step_floor_nonpositive_nonfinite_and_inverted_years(
        self, tmp_path, monkeypatch, capsys
    ):
        pols, revs, basis = self._base_fixture()
        revs.extend(
            [
                _rev_row("bad_step", "iia", 1921, 1930, 100, 200, "CCC-1920-1940", 1920, 1940, "one_polity_spans_the_revision", step_pct="80.0"),
                _rev_row("low_step", "iia", 1921, 1930, 100, 120, "CCC-1920-1940", 1920, 1940, "one_polity_spans_the_revision", step_pct="20.0"),
                _rev_row("neg_area", "iia", 1921, 1930, 0, 200, "CCC-1920-1940", 1920, 1940, "one_polity_spans_the_revision", step_pct="100.0"),
                _rev_row("inf_val", "iia", 1921, 1930, "inf", 200, "CCC-1920-1940", 1920, 1940, "one_polity_spans_the_revision", step_pct="100.0"),
                _rev_row("rev_yr", "iia", 1935, 1930, 100, 200, "CCC-1920-1940", 1920, 1940, "one_polity_spans_the_revision"),
                _rev_row("inv_span", "iia", 1921, 1930, 100, 200, "CCC-1920-1940", 1940, 1940, "our_boundary_falls_between"),
                _rev_row("bad_verd", "iia", 1921, 1930, 100, 200, "CCC-1920-1940", 1920, 1940, "unknown_verdict"),
            ]
        )
        mod = _stage_area_revisions(tmp_path, monkeypatch, revs, pols, basis)
        assert mod.main() == 1
        err = capsys.readouterr().err
        assert "step_pct 80.0 !=" in err
        assert "below the 50% floor" in err
        assert "non-positive stated area" in err
        assert "non-finite numeric field" in err
        assert "year_after 1930 does not follow year_before 1935" in err
        assert "empty or inverted exclusive span [1940, 1940)" in err
        assert "verdict 'unknown_verdict' not in" in err

    def test_arm_b_rejects_verdict_mismatch_exclusive_end_and_bad_polity_refs(
        self, tmp_path, monkeypatch, capsys
    ):
        pols, revs, basis = self._base_fixture()
        pols.append(_polity_row("DED-1920-1940", 1920, 1940, status="retired"))
        # Mark exclusive end y1 == pe as spanning (wrong!) + dead/unknown/span-mismatch polities.
        revs[2]["verdict"] = "one_polity_spans_the_revision"
        revs.extend(
            [
                _rev_row("dead", "iia", 1922, 1930, 100, 200, "DED-1920-1940", 1920, 1940, "one_polity_spans_the_revision"),
                _rev_row("ghost", "iia", 1922, 1930, 100, 200, "GHOST-1920-1940", 1920, 1940, "one_polity_spans_the_revision"),
                _rev_row("drift", "iia", 1922, 1930, 100, 200, "CCC-1920-1940", 1919, 1940, "one_polity_spans_the_revision"),
            ]
        )
        mod = _stage_area_revisions(tmp_path, monkeypatch, revs, pols, basis)
        assert mod.main() == 1
        err = capsys.readouterr().err
        assert "should be 'our_boundary_falls_between'" in err
        assert "DED-1920-1940 is retired" in err
        assert "GHOST-1920-1940 is not a polity" in err
        assert "disagrees with polities_database.csv 1920-1940" in err

    def test_arms_c_d_e_f_reject_explained_duplicate_footnote_floor_and_self_refuting(
        self, tmp_path, monkeypatch, capsys
    ):
        pols, revs, basis = self._base_fixture()
        # Arm C: (BBB, iia) is explained in basis -> must fail.
        basis_c = [*basis, {"polity_code": "BBB-1920-1940", "source": "iia", "note": "explained"}]
        mod = _stage_area_revisions(tmp_path / "c", monkeypatch, revs, pols, basis_c)
        assert mod.main() == 1
        assert "already explained" in capsys.readouterr().err

        # Arm D: duplicate exact row AND rows differing only by footnote.
        revs_d = [
            *revs,
            dict(revs[2]),
            _rev_row("B_agree", "iia", 1930, 1940, 100, 180, "BBB-1920-1940", 1920, 1940, "our_boundary_falls_between", footnote="princely"),
        ]
        mod_d = _stage_area_revisions(tmp_path / "d", monkeypatch, revs_d, pols, basis)
        assert mod_d.main() == 1
        err_d = capsys.readouterr().err
        assert "two rows share (label, footnote, source, years)" in err_d
        assert "rows differing only by footnote" in err_d

        # Arm E: below MIN_AGREEING floor.
        mod_e = _stage_area_revisions(tmp_path / "e", monkeypatch, revs, pols, basis, min_agreeing=5)
        assert mod_e.main() == 1
        assert "below the floor of 5" in capsys.readouterr().err

        # Arm F: bidirectional baseline_self_refuting check (too low and too high).
        mod_f_hi = _stage_area_revisions(tmp_path / "fhi", monkeypatch, revs, pols, basis, baseline_self_refuting=0)
        assert mod_f_hi.main() == 1
        assert "above the expected 0" in capsys.readouterr().err

        mod_f_lo = _stage_area_revisions(tmp_path / "flo", monkeypatch, revs, pols, basis, baseline_self_refuting=2)
        assert mod_f_lo.main() == 1
        assert "below the expected 2" in capsys.readouterr().err

    def test_missing_inputs_and_bad_header_fail_cleanly(
        self, tmp_path, monkeypatch, capsys
    ):
        pols, revs, basis = self._base_fixture()
        for name, r, p, b, fields, msg in [
            ("notbl", None, pols, basis, None, "missing"),
            ("badhdr", [{"label": "A", "source": "iia"}], pols, basis, ["label", "source"], "header is"),
            ("nobasis", revs, pols, None, None, "arm C cannot check"),
            ("nopol", revs, None, basis, None, "cannot verify polity spans"),
        ]:
            mod = _stage_area_revisions(
                tmp_path / name, monkeypatch, r, p, b, rev_fields=fields
            )
            assert mod.main() == 1
            assert msg in capsys.readouterr().err


# ---------------------------------------------------------------------------
# 3. scripts/validate_containment_sibling_overlaps.py
# ---------------------------------------------------------------------------


def _stage_sibling_overlaps(
    tmp_path: Path,
    monkeypatch,
    edges: list[dict] | None,
    gpkg_records: list[dict] | None,
    *,
    min_pairs: int = 1,
    baseline: dict[tuple[str, str, str], str] | None = None,
    argv: list[str] | None = None,
):
    mod = importlib.import_module("validate_containment_sibling_overlaps")
    edges_path = tmp_path / "polity_containment.csv"
    gpkg_path = tmp_path / "polities_database.gpkg"
    if edges is not None:
        _write_csv(edges_path, CONTAINMENT_FIELDS, edges)
    if gpkg_records is not None:
        _write_gpkg(gpkg_path, gpkg_records)
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "EDGES", str(edges_path))
    monkeypatch.setattr(mod, "GPKG", str(gpkg_path))
    monkeypatch.setattr(mod, "MIN_PAIRS_MEASURED", min_pairs)
    monkeypatch.setattr(mod, "BASELINE", {} if baseline is None else baseline)
    monkeypatch.setattr(
        sys, "argv", ["validate_containment_sibling_overlaps.py", *(argv or [])]
    )
    return mod


class TestValidateContainmentSiblingOverlaps:
    def test_disjoint_siblings_exclusive_adjacent_intervals_and_subthreshold_sliver_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        # A and B overlap by 1% (<= 2% threshold); C is identical to A but only after A's exclusive end.
        p_a = _rect(0.0, 0.0, 1.0, 1.0)
        p_b = _rect(0.99, 0.0, 1.99, 1.0)
        edges = [
            {"member_code": "AAA-01-1800-1900", "container_code": "AAA-1800-2025", "start_year": "1800", "end_year": "1900", "basis": "a"},
            {"member_code": "AAA-02-1800-2025", "container_code": "AAA-1800-2025", "start_year": "1800", "end_year": "2025", "basis": "b"},
            {"member_code": "AAA-03-1900-2025", "container_code": "AAA-1800-2025", "start_year": "1900", "end_year": "2025", "basis": "c"},
        ]
        gpkg = [
            {"polity_code": "AAA-01-1800-1900", "geometry": p_a},
            {"polity_code": "AAA-02-1800-2025", "geometry": p_b},
            {"polity_code": "AAA-03-1900-2025", "geometry": p_a},
        ]
        mod = _stage_sibling_overlaps(tmp_path, monkeypatch, edges, gpkg, min_pairs=2)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 0
        assert "2 sibling pair(s) with overlapping years measured" in out
        assert "PASS:" in out

    def test_catches_unbaselined_overlap_allows_baselined_and_rejects_stale_baseline(
        self, tmp_path, monkeypatch, capsys
    ):
        p_whole = _rect(0.0, 0.0, 2.0, 2.0)
        p_part = _rect(0.0, 0.0, 1.0, 1.0)
        edges = [
            {"member_code": "AAA-01-1800-2025", "container_code": "AAA-1800-2025", "start_year": "1800", "end_year": "2025", "basis": "part"},
            {"member_code": "AAA-UN-1800-2025", "container_code": "AAA-1800-2025", "start_year": "1800", "end_year": "2025", "basis": "union"},
        ]
        gpkg = [
            {"polity_code": "AAA-01-1800-2025", "geometry": p_part},
            {"polity_code": "AAA-UN-1800-2025", "geometry": p_whole},
        ]
        key = ("AAA-1800-2025", "AAA-01-1800-2025", "AAA-UN-1800-2025")

        # Unbaselined 100% overlap fails.
        mod_fail = _stage_sibling_overlaps(tmp_path / "fail", monkeypatch, edges, gpkg)
        assert mod_fail.main() == 1
        assert "OVERLAP: AAA-01-1800-2025 and AAA-UN-1800-2025" in capsys.readouterr().out

        # Baselined straddle passes.
        mod_ok = _stage_sibling_overlaps(
            tmp_path / "ok", monkeypatch, edges, gpkg, baseline={key: "straddle"}
        )
        assert mod_ok.main() == 0
        assert "PASS:" in capsys.readouterr().out

        # Stale baseline when polygons become disjoint fails.
        gpkg_disjoint = [
            {"polity_code": "AAA-01-1800-2025", "geometry": p_part},
            {"polity_code": "AAA-UN-1800-2025", "geometry": _rect(5.0, 0.0, 7.0, 2.0)},
        ]
        mod_stale = _stage_sibling_overlaps(
            tmp_path / "stale", monkeypatch, edges, gpkg_disjoint, baseline={key: "old"}
        )
        assert mod_stale.main() == 1
        assert "STALE BASELINE: AAA-01-1800-2025 / AAA-UN-1800-2025" in capsys.readouterr().out

    def test_enforces_min_pairs_floor_counts_missing_geometry_and_handles_missing_files(
        self, tmp_path, monkeypatch, capsys
    ):
        edges = [
            {"member_code": "AAA-01-1800-2025", "container_code": "AAA-1800-2025", "start_year": "1800", "end_year": "2025", "basis": "a"},
            {"member_code": "AAA-02-1800-2025", "container_code": "AAA-1800-2025", "start_year": "1800", "end_year": "2025", "basis": "b"},
            {"member_code": "AAA-03-1800-2025", "container_code": "AAA-1800-2025", "start_year": "1800", "end_year": "2025", "basis": "c"},
        ]
        # AAA-03 has no geometry in GPKG -> 2 pairs without geometry, only 1 measured.
        gpkg = [
            {"polity_code": "AAA-01-1800-2025", "geometry": _rect(0.0, 0.0, 1.0, 1.0)},
            {"polity_code": "AAA-02-1800-2025", "geometry": _rect(3.0, 0.0, 4.0, 1.0)},
        ]
        mod = _stage_sibling_overlaps(tmp_path / "floor", monkeypatch, edges, gpkg, min_pairs=5)
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "1 sibling pair(s) with overlapping years measured, 2 without geometry" in out
        assert "LIVE: only 1 sibling pair(s) were measured (expected >= 5)" in out

        mod_missing = _stage_sibling_overlaps(tmp_path / "missing", monkeypatch, None, gpkg)
        assert mod_missing.main() == 2
        assert "missing" in capsys.readouterr().out

    def test_max_share_cli_flag_and_multi_edge_pair_deduplication(
        self, tmp_path, monkeypatch, capsys
    ):
        # 5% overlap of 1x1 squares: fails default 2%, passes with --max-share 0.10.
        p_a = _rect(0.0, 0.0, 1.0, 1.0)
        p_b = _rect(0.95, 0.0, 1.95, 1.0)
        # Member A has two separate edges to the same container -> pair measured once across union span.
        edges = [
            {"member_code": "AAA-01-1800-2025", "container_code": "AAA-1800-2025", "start_year": "1800", "end_year": "1900", "basis": "e1"},
            {"member_code": "AAA-01-1800-2025", "container_code": "AAA-1800-2025", "start_year": "1900", "end_year": "2025", "basis": "e2"},
            {"member_code": "AAA-02-1800-2025", "container_code": "AAA-1800-2025", "start_year": "1850", "end_year": "1950", "basis": "b"},
        ]
        gpkg = [
            {"polity_code": "AAA-01-1800-2025", "geometry": p_a},
            {"polity_code": "AAA-02-1800-2025", "geometry": p_b},
        ]
        mod_strict = _stage_sibling_overlaps(tmp_path / "strict", monkeypatch, edges, gpkg, min_pairs=1)
        assert mod_strict.main() == 1
        out_strict = capsys.readouterr().out
        assert "1 sibling pair(s) with overlapping years measured" in out_strict
        assert "for 1850-1950" in out_strict

        mod_relaxed = _stage_sibling_overlaps(
            tmp_path / "relaxed", monkeypatch, edges, gpkg, min_pairs=1, argv=["--max-share", "0.10", "--list"]
        )
        assert mod_relaxed.main() == 0
        assert "PASS:" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# 4. scripts/validate_live_name_ambiguity.py
# ---------------------------------------------------------------------------


def _stage_live_name_ambiguity(
    tmp_path: Path,
    monkeypatch,
    rows: list[dict] | None,
    baseline_lines: list[str],
):
    mod = importlib.import_module("validate_live_name_ambiguity")
    csv_path = tmp_path / "polities_database.csv"
    if rows is not None:
        _write_csv(csv_path, POLITY_FIELDS, rows)
    base_path = _write_lines(tmp_path / "baseline.txt", baseline_lines)
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "CSV_PATH", str(csv_path))
    monkeypatch.setattr(mod, "BASELINE_PATH", str(base_path))
    return mod


class TestValidateLiveNameAmbiguity:
    def test_touching_exclusive_periods_dead_siblings_and_baselined_overlap_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            # Touching exclusive boundary [1830, 1881) and [1881, 1913) -> NOT ambiguous.
            _polity_row("GRC-1830-1881", 1830, 1881, name="Greece (1830-1881)"),
            _polity_row("GRC-1881-1913", 1881, 1913, name="Greece"),
            # Dead row overlapping in years is excluded.
            _polity_row("GRC-OLD-1830-1913", 1830, 1913, name="The Greece", status="superseded"),
            # Baselined overlapping pair.
            _polity_row("BLZ-1800-2025", 1800, 2025, name="Belize"),
            _polity_row("BLZ-1981-2025", 1981, 2025, name="Belize (independent)"),
        ]
        mod = _stage_live_name_ambiguity(tmp_path, monkeypatch, rows, ["belize"])
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 0
        assert "PASS: name ambiguity among live polities matches the baseline exactly (1 tracked)" in out

    def test_catches_new_normalized_collision_and_stale_baseline(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            # Accents, leading "the", parenthetical qualifiers, and punctuation fold identically.
            _polity_row("REP-1850-1920", 1850, 1920, name="The République (Early)"),
            _polity_row("REP-1900-1950", 1900, 1950, name="Republique!"),
            _polity_row("OLD-1800-1900", 1800, 1900, name="Resolved"),
        ]
        mod = _stage_live_name_ambiguity(tmp_path, monkeypatch, rows, ["resolved"])
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "NEW  republique" in out
        assert "not baselined: ['republique']" in out
        assert "baselined names that no longer overlap — remove them: ['resolved']" in out

    def test_missing_csv_returns_2(self, tmp_path, monkeypatch, capsys):
        mod = _stage_live_name_ambiguity(tmp_path, monkeypatch, None, [])
        assert mod.main() == 2
        assert "missing" in capsys.readouterr().out

    def test_norm_helper_and_empty_or_unparseable_spans_do_not_collide(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            _polity_row("AAA-1900-1900", 1900, 1900, name="EmptySpan"),
            _polity_row("AAA-1900-2000", 1900, 2000, name="EmptySpan"),
            _polity_row("BAD-YEAR", "bad", "2000", name="EmptySpan"),
        ]
        mod = _stage_live_name_ambiguity(tmp_path, monkeypatch, rows, [])
        assert mod.norm("The Côte d'Ivoire (1960-2025)") == "cote d ivoire"
        assert mod.main() == 0
        assert "PASS:" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# 5. scripts/validate_map_area_year.py
# ---------------------------------------------------------------------------


FAO_MAP_FIELDS = ["area_code", "source_label", "polity_code", "year_start", "year_end", "rows_observed"]


def _stage_map_area_year(
    tmp_path: Path,
    monkeypatch,
    db_rows: list[dict],
    map_rows: list[dict],
    *,
    containment_rows: list[dict] | None = None,
    baseline_past: frozenset[tuple[str, str]] = frozenset(),
):
    mod = importlib.import_module("validate_map_area_year")
    db_path = _write_csv(tmp_path / "polities_database.csv", POLITY_FIELDS, db_rows)
    map_path = _write_csv(tmp_path / "faostat_area_polity_map.csv", FAO_MAP_FIELDS, map_rows)
    edges_path = tmp_path / "polity_containment.csv"
    if containment_rows is not None:
        _write_csv(edges_path, CONTAINMENT_FIELDS, containment_rows)
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "DB", str(db_path))
    monkeypatch.setattr(mod, "MAP", str(map_path))
    monkeypatch.setattr(mod, "EDGES", str(edges_path))
    monkeypatch.setattr(mod, "BASELINE_YEAR_END_PAST_COVERAGE", baseline_past)
    return mod


class TestValidateMapAreaYear:
    def test_valid_handover_member_handover_open_ended_and_baselined_overshoot_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        db = [
            _polity_row("DWI-1800-1917", 1800, 1917),
            _polity_row("VIR-1917-2025", 1917, 2025),
            _polity_row("CYP-1879-2025", 1879, 2025),
            _polity_row("CYP-RA-1975-2025", 1975, 2025),
            _polity_row("SUD-1956-2011", 1956, 2011),
            _polity_row("DEAD-1900-2000", 1900, 2000, status="retired"),
        ]
        m = [
            # Standard handover: transfer year 1917 belongs to incoming VIR.
            {"area_code": "240", "source_label": "USVI", "polity_code": "DWI-1800-1917", "year_start": "1850", "year_end": "1916", "rows_observed": "0"},
            {"area_code": "240", "source_label": "USVI", "polity_code": "VIR-1917-2025", "year_start": "1917", "year_end": "2025", "rows_observed": "100"},
            # Member handover: CYP-RA is a declared member of CYP at 1975.
            {"area_code": "50", "source_label": "Cyprus", "polity_code": "CYP-1879-2025", "year_start": "1961", "year_end": "1974", "rows_observed": "100"},
            {"area_code": "50", "source_label": "Cyprus", "polity_code": "CYP-RA-1975-2025", "year_start": "1975", "year_end": "2025", "rows_observed": "100"},
            # Dead row overlapping area 50 is ignored for ambiguity.
            {"area_code": "50", "source_label": "Cyprus", "polity_code": "DEAD-1900-2000", "year_start": "1961", "year_end": "1980", "rows_observed": "0"},
            # Baselined final reported year overshoot on closed single-row area.
            {"area_code": "206", "source_label": "Sudan", "polity_code": "SUD-1956-2011", "year_start": "1961", "year_end": "2011", "rows_observed": "50"},
        ]
        edges = [
            {"member_code": "CYP-RA-1975-2025", "container_code": "CYP-1879-2025", "start_year": "1975", "end_year": "2025", "basis": "member"},
        ]
        mod = _stage_map_area_year(
            tmp_path,
            monkeypatch,
            db,
            m,
            containment_rows=edges,
            baseline_past=frozenset({("206", "SUD-1956-2011")}),
        )
        assert mod.main() == 0
        assert "PASS:" in capsys.readouterr().out

    def test_catches_ambiguity_handover_arm_a_without_ambiguity_and_arm_b_gap(
        self, tmp_path, monkeypatch, capsys
    ):
        db = [
            _polity_row("AAA-1950-1975", 1950, 1975),
            _polity_row("AAA-1975-2025", 1975, 2025),
            _polity_row("BBB-1950-1975", 1950, 1975),
            _polity_row("BBB-1975-2025", 1975, 2025),
            _polity_row("CCC-1950-1975", 1950, 1975),
            _polity_row("CCC-1975-2025", 1975, 2025),
        ]
        m = [
            # Area 1: ambiguity (both claim 1975).
            {"area_code": "1", "source_label": "A", "polity_code": "AAA-1950-1975", "year_start": "1961", "year_end": "1975", "rows_observed": "10"},
            {"area_code": "1", "source_label": "A", "polity_code": "AAA-1975-2025", "year_start": "1975", "year_end": "2025", "rows_observed": "10"},
            # Area 2: Arm A violation WITHOUT ambiguity (outgoing keeps 1975, incoming starts 1976).
            {"area_code": "2", "source_label": "B", "polity_code": "BBB-1950-1975", "year_start": "1961", "year_end": "1975", "rows_observed": "10"},
            {"area_code": "2", "source_label": "B", "polity_code": "BBB-1975-2025", "year_start": "1976", "year_end": "2025", "rows_observed": "10"},
            # Area 3: Arm B gap (1975 unclaimed).
            {"area_code": "3", "source_label": "C", "polity_code": "CCC-1950-1975", "year_start": "1961", "year_end": "1974", "rows_observed": "10"},
            {"area_code": "3", "source_label": "C", "polity_code": "CCC-1975-2025", "year_start": "1976", "year_end": "2025", "rows_observed": "10"},
        ]
        mod = _stage_map_area_year(tmp_path, monkeypatch, db, m)
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "NEW ambiguity: area 1 year 1975" in out
        assert "handover in area 2: BBB-1950-1975 maps through 1975 but covers ..1974" in out
        assert "handover in area 3: CCC-1950-1975 maps through 1974 but CCC-1975-2025 starts 1976, which leaves 1975 unclaimed" in out

    def test_catches_unbaselined_overshoot_stale_baseline_and_inverted_range(
        self, tmp_path, monkeypatch, capsys
    ):
        db = [
            _polity_row("AAA-1950-2000", 1950, 2000),
            _polity_row("BBB-1950-2000", 1950, 2000),
            _polity_row("CCC-1950-2025", 1950, 2025),
        ]
        m = [
            # Unbaselined overshoot.
            {"area_code": "10", "source_label": "A", "polity_code": "AAA-1950-2000", "year_start": "1961", "year_end": "2000", "rows_observed": "10"},
            # Previously baselined row now fixed -> stale baseline.
            {"area_code": "11", "source_label": "B", "polity_code": "BBB-1950-2000", "year_start": "1961", "year_end": "1999", "rows_observed": "10"},
            # Inverted range.
            {"area_code": "12", "source_label": "C", "polity_code": "CCC-1950-2025", "year_start": "2010", "year_end": "2000", "rows_observed": "10"},
        ]
        mod = _stage_map_area_year(
            tmp_path,
            monkeypatch,
            db,
            m,
            baseline_past=frozenset({("11", "BBB-1950-2000")}),
        )
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "NEW year_end past coverage: area 10 -> AAA-1950-2000" in out
        assert "remove it from BASELINE_YEAR_END_PAST_COVERAGE" in out
        assert "inverted year range: area 12 -> CCC-1950-2025 has year_start 2010 > year_end 2000" in out

    def test_member_handover_requires_containment_edge_active_at_in_start(
        self, tmp_path, monkeypatch, capsys
    ):
        db = [
            _polity_row("CYP-1879-2025", 1879, 2025),
            _polity_row("CYP-RA-1975-2025", 1975, 2025),
        ]
        m = [
            {"area_code": "50", "source_label": "Cyprus", "polity_code": "CYP-1879-2025", "year_start": "1961", "year_end": "1974", "rows_observed": "100"},
            {"area_code": "50", "source_label": "Cyprus", "polity_code": "CYP-RA-1975-2025", "year_start": "1975", "year_end": "2025", "rows_observed": "100"},
        ]
        # Edge ends at exclusive 1975 -> does NOT cover in_start=1975 -> Arm A must fail!
        stale_edges = [
            {"member_code": "CYP-RA-1975-2025", "container_code": "CYP-1879-2025", "start_year": "1970", "end_year": "1975", "basis": "too early"},
        ]
        mod = _stage_map_area_year(tmp_path, monkeypatch, db, m, containment_rows=stale_edges)
        assert mod.main() == 1
        assert "handover in area 50: CYP-1879-2025 maps through 1974 but covers ..2024" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# 6. scripts/validate_map_era_scope.py
# ---------------------------------------------------------------------------


def _stage_map_era_scope(
    tmp_path: Path,
    monkeypatch,
    db_rows: list[dict] | None,
    map_rows: list[dict] | None,
    manifest: dict | None,
):
    mod = importlib.import_module("validate_map_era_scope")
    db_path = tmp_path / "polities_database.csv"
    map_path = tmp_path / "faostat_area_polity_map.csv"
    man_path = tmp_path / "polities_manifest.json"
    if db_rows is not None:
        _write_csv(db_path, POLITY_FIELDS, db_rows)
    if map_rows is not None:
        _write_csv(map_path, FAO_MAP_FIELDS, map_rows)
    if manifest is not None:
        man_path.write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "DB", str(db_path))
    monkeypatch.setattr(mod, "MAP", str(map_path))
    monkeypatch.setattr(mod, "MANIFEST", str(man_path))
    return mod


VALID_MANIFEST = {
    "faostat_area_map": {
        "coverage": {
            "reporting_era_first_year": 1961,
            "pre_reporting_era": "out-of-scope",
            "pre_coverage_rule": "use earliest anchor row and label as reconstruction",
        }
    }
}


class TestValidateMapEraScope:
    def test_valid_reporting_era_registry_pre1961_and_manifest_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        db = [
            _polity_row("AAA-1900-2025", 1900, 2025),
            _polity_row("AND-1800-2025", 1800, 2025),
        ]
        m = [
            {"area_code": "1", "source_label": "Alpha", "polity_code": "AAA-1900-2025", "year_start": "1961", "year_end": "2025", "rows_observed": "500"},
            # No-data registry area may start before 1961 if >= polity start_year.
            {"area_code": "6", "source_label": "Andorra", "polity_code": "AND-1800-2025", "year_start": "1800", "year_end": "2025", "rows_observed": "0"},
        ]
        mod = _stage_map_era_scope(tmp_path, monkeypatch, db, m, VALID_MANIFEST)
        assert mod.main() == 0
        assert "PASS:" in capsys.readouterr().out

        # Missing manifest skips Arm D cleanly and still passes.
        mod_noman = _stage_map_era_scope(tmp_path / "noman", monkeypatch, db, m, None)
        assert mod_noman.main() == 0
        out = capsys.readouterr().out
        assert "D. SKIP: polities_manifest.json missing" in out
        assert "PASS:" in out

    def test_catches_arms_a_b_c_pre1961_observed_ambiguous_anchor_and_predating_polity(
        self, tmp_path, monkeypatch, capsys
    ):
        db = [
            _polity_row("AAA-1900-2025", 1900, 2025),
            _polity_row("BBB-1970-2025", 1970, 2025),
            _polity_row("CCC-1961-2025", 1961, 2025),
        ]
        m = [
            # Arm A: observed row starting before 1961.
            {"area_code": "1", "source_label": "Alpha", "polity_code": "AAA-1900-2025", "year_start": "1955", "year_end": "2025", "rows_observed": "12"},
            # Arm B: two rows sharing earliest year_start 1961 for area 2.
            {"area_code": "2", "source_label": "Beta", "polity_code": "AAA-1900-2025", "year_start": "1961", "year_end": "1970", "rows_observed": "10"},
            {"area_code": "2", "source_label": "Beta", "polity_code": "CCC-1961-2025", "year_start": "1961", "year_end": "2025", "rows_observed": "10"},
            # Arm C: starts in 1965 before BBB-1970-2025 exists (1970).
            {"area_code": "3", "source_label": "Gamma", "polity_code": "BBB-1970-2025", "year_start": "1965", "year_end": "2025", "rows_observed": "5"},
        ]
        mod = _stage_map_era_scope(tmp_path, monkeypatch, db, m, VALID_MANIFEST)
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "before the reporting era (1961), while carrying 12 observed rows" in out
        assert "area 2 has 2 rows starting in 1961" in out
        assert "area 3 -> BBB-1970-2025 starts 1965 but that polity starts 1970" in out

    def test_arm_d_catches_manifest_coverage_drift_and_missing_inputs_skip(
        self, tmp_path, monkeypatch, capsys
    ):
        db = [_polity_row("AAA-1900-2025", 1900, 2025)]
        m = [{"area_code": "1", "source_label": "Alpha", "polity_code": "AAA-1900-2025", "year_start": "1961", "year_end": "2025", "rows_observed": "10"}]

        # Missing coverage block.
        mod1 = _stage_map_era_scope(tmp_path / "m1", monkeypatch, db, m, {"faostat_area_map": {}})
        assert mod1.main() == 1
        assert "has no `coverage` block" in capsys.readouterr().out

        # Wrong first year, wrong pre_reporting_era, empty pre_coverage_rule.
        bad_man = {
            "faostat_area_map": {
                "coverage": {
                    "reporting_era_first_year": 1950,
                    "pre_reporting_era": "in-scope",
                    "pre_coverage_rule": "   ",
                }
            }
        }
        mod2 = _stage_map_era_scope(tmp_path / "m2", monkeypatch, db, m, bad_man)
        assert mod2.main() == 1
        out2 = capsys.readouterr().out
        assert "drifted apart" in out2
        assert "pre_reporting_era: out-of-scope" in out2
        assert "pre_coverage_rule` is empty" in out2

        # Missing MAP skips cleanly with exit 0.
        mod3 = _stage_map_era_scope(tmp_path / "m3", monkeypatch, db, None, VALID_MANIFEST)
        assert mod3.main() == 0
        assert "SKIP:" in capsys.readouterr().out

    def test_unsorted_multi_row_area_unique_anchor_and_blank_rows_observed_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        db = [
            _polity_row("AAA-1960-1980", 1960, 1980),
            _polity_row("AAA-1980-2025", 1980, 2025),
        ]
        # Later row listed first in CSV; earliest year_start is uniquely 1961.
        m = [
            {"area_code": "7", "source_label": "Alpha", "polity_code": "AAA-1980-2025", "year_start": "1980", "year_end": "2025", "rows_observed": ""},
            {"area_code": "7", "source_label": "Alpha", "polity_code": "AAA-1960-1980", "year_start": "1961", "year_end": "1979", "rows_observed": "25"},
        ]
        mod = _stage_map_era_scope(tmp_path, monkeypatch, db, m, VALID_MANIFEST)
        assert mod.main() == 0
        assert "PASS:" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# 7. scripts/validate_unranged_aliases.py
# ---------------------------------------------------------------------------


ALIAS_MAP_FIELDS = ["source_label", "source", "year_start", "year_end", "polity_code"]


def _stage_unranged_aliases(
    tmp_path: Path,
    monkeypatch,
    rows: list[dict],
    *,
    baseline: frozenset[tuple[str, str]] = frozenset(),
    baseline_early: frozenset[tuple[str, str]] = frozenset(),
):
    mod = importlib.import_module("validate_unranged_aliases")
    map_path = _write_csv(tmp_path / "label_alias_map.csv", ALIAS_MAP_FIELDS, rows)
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "MAP", str(map_path))
    monkeypatch.setattr(mod, "BASELINE", baseline)
    monkeypatch.setattr(mod, "BASELINE_EARLY", baseline_early)
    return mod


class TestValidateUnrangedAliases:
    def test_bounded_half_open_floor_open_ended_and_baselined_aliases_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            # Fully bounded alias on closed polity.
            {"source_label": "Syria", "source": "", "year_start": "1946", "year_end": "1966", "polity_code": "SYR-1946-1967"},
            # Half-open alias bounded above on polity starting at 1800 floor -> passes BOTH arms.
            {"source_label": "italy", "source": "iia", "year_start": "", "year_end": "1860", "polity_code": "SAR-1800-1860"},
            # Unranged alias on open-ended 1800-2025 polity -> passes BOTH arms.
            {"source_label": "Portugal", "source": "", "year_start": "", "year_end": "", "polity_code": "PRT-1800-2025"},
            # Baselined late + early unranged alias on ended post-1800 polity.
            {"source_label": "Belgian Congo", "source": "", "year_start": "", "year_end": "", "polity_code": "COD-1908-1960"},
        ]
        mod = _stage_unranged_aliases(
            tmp_path,
            monkeypatch,
            rows,
            baseline=frozenset({("Belgian Congo", "")}),
            baseline_early=frozenset({("Belgian Congo", "")}),
        )
        assert mod.main() == 0
        assert "PASS:" in capsys.readouterr().out

    def test_catches_new_late_new_early_and_stale_bidirectional_baselines(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            # Unranged late (blank year_end) AND unbounded early (blank year_start, target starts 1946 > 1800).
            {"source_label": "Syria", "source": "", "year_start": "", "year_end": "", "polity_code": "SYR-1946-1967"},
            # year_end exceeds target end (1970 > 1967) -> treated as unranged late.
            {"source_label": "Syria Overshoot", "source": "iia", "year_start": "1946", "year_end": "1970", "polity_code": "SYR-1946-1967"},
            # Previously baselined row now bounded on both ends -> stale in BOTH baselines.
            {"source_label": "Cape of Good Hope", "source": "", "year_start": "1850", "year_end": "1909", "polity_code": "CAP-1850-1910"},
        ]
        mod = _stage_unranged_aliases(
            tmp_path,
            monkeypatch,
            rows,
            baseline=frozenset({("Cape of Good Hope", "")}),
            baseline_early=frozenset({("Cape of Good Hope", "")}),
        )
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "NEW unbounded-below alias: 'Syria'" in out
        assert "NEW unranged alias to an ended polity: 'Syria'" in out
        assert "NEW unranged alias to an ended polity: 'Syria Overshoot'" in out
        assert "'Cape of Good Hope' (source any) is baselined as unbounded-below but no longer is" in out
        assert "'Cape of Good Hope' (source any) is baselined as unranged-to-ended but no longer is" in out

    def test_empty_alias_map_returns_2(self, tmp_path, monkeypatch, capsys):
        mod = _stage_unranged_aliases(tmp_path, monkeypatch, [])
        assert mod.main() == 2
        assert "alias map is empty" in capsys.readouterr().err

    def test_bounded_start_open_end_and_non_periodized_codes_handled_cleanly(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            # Bounded start on post-1800 open-ended 2025 polity -> safe on BOTH early and late arms.
            {"source_label": "Modern State", "source": "", "year_start": "1991", "year_end": "", "polity_code": "MOD-1991-2025"},
            # Non-periodized code without -YYYY suffix is skipped cleanly.
            {"source_label": "Legacy", "source": "", "year_start": "", "year_end": "", "polity_code": "UNPERIODIZED"},
        ]
        mod = _stage_unranged_aliases(tmp_path, monkeypatch, rows)
        assert mod.main() == 0
        assert "PASS:" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# 8. scripts/validate_subunit_codes.py
# ---------------------------------------------------------------------------


def _rename_row(
    old_code: str,
    new_code: str,
    *,
    renamed_on: str = "2026-10-02",
) -> dict:
    return {
        "old_code": old_code,
        "new_code": new_code,
        "renamed_on": renamed_on,
        "change_ref": "#700",
        "rule_applied": "iso3166-2",
        "iso3166_2": "AR-M",
        "reason": "standardise",
    }


def _stage_subunit_codes(
    tmp_path: Path,
    monkeypatch,
    db_rows: list[dict] | None,
    rename_rows: list[dict] | None,
    *,
    rename_fields: list[str] | None = None,
):
    mod = importlib.import_module("validate_subunit_codes")
    db_path = tmp_path / "polities_database.csv"
    ren_path = tmp_path / "polity_code_renames.csv"
    if db_rows is not None:
        _write_csv(db_path, POLITY_FIELDS, db_rows)
    if rename_rows is not None:
        _write_csv(ren_path, rename_fields or mod.RENAME_FIELDS, rename_rows)
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "DB", str(db_path))
    monkeypatch.setattr(mod, "RENAMES", str(ren_path))
    return mod


class TestValidateSubunitCodes:
    def test_valid_subunit_shapes_feature_bindings_and_one_way_renames_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        db = [
            _polity_row("ESP-1833-2025", 1833, 2025),
            _polity_row("ESP-17-1833-2025", 1833, 2025, ptype="subnational", polygon_source="mapspain-ign", polygon_feature_id="17"),
            _polity_row("BRA-RS-1889-2025", 1889, 2025, ptype="subnational", polygon_source="geobr-ibge", polygon_feature_id="RS"),
            _polity_row("ARG-M-1880-2025", 1880, 2025, ptype="subnational"),
            _polity_row("CHL-BINB-1902-2025", 1902, 2025, ptype="subnational"),
        ]
        ren = [_rename_row("ARG-MENDOZA-1880-2025", "ARG-M-1880-2025")]
        mod = _stage_subunit_codes(tmp_path, monkeypatch, db, ren)
        assert mod.main() == 0
        out = capsys.readouterr().out
        assert "PASS: 4 subunit codes are standard" in out
        assert "1 renames are one-to-one, unchained and never reused" in out

    def test_catches_bad_subunit_shapes_and_esp_bra_feature_id_mismatches(
        self, tmp_path, monkeypatch, capsys
    ):
        db = [
            _polity_row("ARG-MENDOZA-1880-2025", 1880, 2025, ptype="subnational"),
            _polity_row("ESP-17-1833-2025", 1833, 2025, ptype="subnational", polygon_source="mapspain-ign", polygon_feature_id="28"),
            _polity_row("BRA-RS-1889-2025", 1889, 2025, ptype="subnational", polygon_source="geobr-ibge", polygon_feature_id="SP"),
        ]
        mod = _stage_subunit_codes(tmp_path, monkeypatch, db, [])
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "ARG-MENDOZA-1880-2025: subunit part 'MENDOZA' is not 1-4 characters" in out
        assert "ESP-17-1833-2025: bound to mapspain-ign feature '28'" in out
        assert "BRA-RS-1889-2025: bound to geobr-ibge feature 'SP'" in out

    def test_catches_every_rename_table_defect_and_missing_files(
        self, tmp_path, monkeypatch, capsys
    ):
        db = [
            _polity_row("ARG-M-1880-2025", 1880, 2025, ptype="subnational"),
            _polity_row("ARG-X-1880-2025", 1880, 2025, ptype="subnational"),
            _polity_row("ARG-D-1880-2025", 1880, 2025, ptype="subnational", status="retired"),
        ]
        ren = [
            _rename_row("", "ARG-M-1880-2025"),
            _rename_row("OLD-1-1880-2025", "ARG-M-1880-2025"),
            _rename_row("OLD-1-1880-2025", "ARG-X-1880-2025"),  # duplicate old_code
            _rename_row("ARG-X-1880-2025", "ARG-X-1880-2025"),  # identity + reused
            _rename_row("OLD-2-1880-2025", "GHOST-1880-2025"),  # unknown new
            _rename_row("OLD-3-1880-2025", "ARG-D-1880-2025"),  # dead new
            _rename_row("OLD-4-1880-2025", "OLD-5-1880-2025"),  # chain
            _rename_row("OLD-5-1880-2025", "ARG-M-1880-2025", renamed_on="2026-02-30"),  # invalid date
        ]
        mod = _stage_subunit_codes(tmp_path / "ren", monkeypatch, db, ren)
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "blank old_code" in out
        assert "OLD-1-1880-2025 is renamed twice" in out
        assert "ARG-X-1880-2025 is renamed to itself" in out
        assert "retired code ARG-X-1880-2025 is a polity code again" in out
        assert "GHOST-1880-2025 is not a polity code" in out
        assert "ARG-D-1880-2025 is retired/superseded" in out
        assert "OLD-4-1880-2025 -> OLD-5-1880-2025 chains" in out
        assert "expected valid YYYY-MM-DD" in out

        # Wrong header fails cleanly.
        mod_hdr = _stage_subunit_codes(
            tmp_path / "hdr", monkeypatch, db, [], rename_fields=["old_code", "new_code"]
        )
        assert mod_hdr.main() == 1
        assert "polity_code_renames.csv header is" in capsys.readouterr().out

        # Missing input returns 2.
        mod_miss = _stage_subunit_codes(tmp_path / "miss", monkeypatch, None, [])
        assert mod_miss.main() == 2
        assert "missing" in capsys.readouterr().out

    def test_other_polygon_sources_not_constrained_by_feature_is_sub_and_bad_date_format(
        self, tmp_path, monkeypatch, capsys
    ):
        db = [
            # ESP bound to gadm-4.1 (not mapspain-ign) may carry any polygon_feature_id.
            _polity_row("ESP-17-1833-2025", 1833, 2025, ptype="subnational", polygon_source="gadm-4.1", polygon_feature_id="ESP.9_1"),
        ]
        ren_ok = [_rename_row("ESP-GI-1833-2025", "ESP-17-1833-2025", renamed_on="2026-10-02")]
        mod_ok = _stage_subunit_codes(tmp_path / "ok", monkeypatch, db, ren_ok)
        assert mod_ok.main() == 0

        ren_bad_fmt = [_rename_row("ESP-GI-1833-2025", "ESP-17-1833-2025", renamed_on="2026/10/02")]
        mod_bad = _stage_subunit_codes(tmp_path / "badfmt", monkeypatch, db, ren_bad_fmt)
        assert mod_bad.main() == 1
        assert "expected valid YYYY-MM-DD" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# 9. scripts/validate_period_straddles.py
# ---------------------------------------------------------------------------


APPLIED_ALIAS_FIELDS = [
    "source_label",
    "source",
    "year_start",
    "year_end",
    "common_name",
    "polity_code",
    "confidence",
    "basis",
    "observed_rows",
    "disposition",
    "indicator",
]


def _straddle_row(
    code: str,
    s: int,
    e: int,
    period: str,
    p0: int,
    p1: int,
    before: int,
    after: int,
    direction: str,
    covered: int,
    plen: int,
    end_only: str,
    *,
    observed_rows: int | str = 10,
    sources: str = "fao1952",
    n_sources: int | str = 1,
) -> dict:
    return {
        "polity_code": code,
        "start_year": str(s),
        "end_year": str(e),
        "period": period,
        "period_first": str(p0),
        "period_last": str(p1),
        "years_before_start": str(before),
        "years_after_end": str(after),
        "direction": direction,
        "years_covered": str(covered),
        "period_years": str(plen),
        "end_year_boundary_only": end_only,
        "observed_rows": str(observed_rows),
        "sources": sources,
        "n_sources": str(n_sources),
    }


def _alias_row(
    label: str,
    code: str,
    *,
    source: str = "",
    year_start: str = "",
    year_end: str = "",
    disposition: str = "",
) -> dict:
    return {
        "source_label": label,
        "source": source,
        "year_start": year_start,
        "year_end": year_end,
        "common_name": code,
        "polity_code": code,
        "confidence": "high",
        "basis": "synthetic test",
        "observed_rows": "5",
        "disposition": disposition,
        "indicator": "",
    }


def _stage_period_straddles(
    tmp_path: Path,
    monkeypatch,
    straddle_rows: list[dict] | None,
    polity_rows: list[dict] | None,
    alias_rows: list[dict] | None,
    *,
    header: list[str] | None = None,
):
    mod = importlib.import_module("validate_period_straddles")
    tbl = tmp_path / "period_straddles.csv"
    pol = tmp_path / "polities_database.csv"
    ali = tmp_path / "applied_aliases.csv"
    if straddle_rows is not None:
        _write_csv(tbl, header or list(mod.EXPECTED_COLS), straddle_rows)
    if polity_rows is not None:
        _write_csv(pol, POLITY_FIELDS, polity_rows)
    if alias_rows is not None:
        _write_csv(ali, APPLIED_ALIAS_FIELDS, alias_rows)
    # Keep mod.REPO pointing at real repo so pipelines/polity-autoimprove/matchlib imports.
    monkeypatch.setattr(mod, "TABLE", str(tbl))
    monkeypatch.setattr(mod, "POLITIES", str(pol))
    monkeypatch.setattr(mod, "ALIASES", str(ali))
    return mod


class TestValidatePeriodStraddles:
    def test_valid_partial_end_boundary_both_and_back_cast_zero_coverage_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        pols = [
            _polity_row("AAA-1920-1938", 1920, 1938),
            _polity_row("BBB-1935-1937", 1935, 1937),
            _polity_row("CCC-1945-2025", 1945, 2025),
        ]
        rows = [
            # Exclusive end_year=1938 means 1934-1938 overhangs 1938 by 1 (end_year_boundary_only=yes).
            _straddle_row("AAA-1920-1938", 1920, 1938, "1934-1938", 1934, 1938, 0, 1, "after", 4, 5, "yes"),
            # Straddles both sides of [1935, 1937).
            _straddle_row("BBB-1935-1937", 1935, 1937, "1934-1938", 1934, 1938, 1, 2, "both", 2, 5, "no", sources="fao1952;iia", n_sources=2),
            # Zero-coverage straddle [1934, 1938] against [1945, 2025), backed by back_cast alias.
            _straddle_row("CCC-1945-2025", 1945, 2025, "1934-1938", 1934, 1938, 5, 0, "before", 0, 5, "no"),
        ]
        aliases = [
            _alias_row("Postwar C", "CCC-1945-2025", source="fao1952", year_start="1934", year_end="1938", disposition="back_cast"),
        ]
        mod = _stage_period_straddles(tmp_path, monkeypatch, rows, pols, aliases)
        assert mod.main() == 0
        out = capsys.readouterr().out
        assert "1 end_year_boundary_only, 1 back_cast zero-coverage" in out
        assert "PASS:" in out

    def test_checks_a_and_b_reject_dead_span_drift_non_straddle_and_exclusive_end_errors(
        self, tmp_path, monkeypatch, capsys
    ):
        pols = [
            _polity_row("AAA-1920-1938", 1920, 1938),
            _polity_row("DED-1920-1938", 1920, 1938, status="superseded"),
        ]
        rows = [
            # Unknown polity.
            _straddle_row("GHOST-1920-1938", 1920, 1938, "1934-1938", 1934, 1938, 0, 1, "after", 4, 5, "yes"),
            # Dead polity.
            _straddle_row("DED-1920-1938", 1920, 1938, "1934-1938", 1934, 1938, 0, 1, "after", 4, 5, "yes"),
            # Recorded span disagrees with DB.
            _straddle_row("AAA-1920-1938", 1919, 1938, "1934-1938", 1934, 1938, 0, 1, "after", 4, 5, "yes"),
            # Duplicate key + wrong exclusive-end arithmetic (claims 0 after instead of 1, obs=0, bad n_sources).
            _straddle_row("AAA-1920-1938", 1920, 1938, "1934-1938", 1934, 1938, 0, 0, "after", 5, 5, "no", observed_rows=0, sources="fao1952", n_sources=2),
            # Period wholly inside [1920, 1938) -> does not straddle.
            _straddle_row("AAA-1920-1938", 1920, 1938, "1925-1929", 1925, 1929, 0, 0, "after", 5, 5, "no"),
        ]
        mod = _stage_period_straddles(tmp_path, monkeypatch, rows, pols, [])
        assert mod.main() == 1
        err = capsys.readouterr().err
        assert "GHOST-1920-1938 is not a polity" in err
        assert "DED-1920-1938 is superseded" in err
        assert "disagrees with polities_database.csv 1920-1938" in err
        assert "duplicate (polity_code, period) key" in err
        assert "!= exclusive-end expected (0, 1)" in err
        assert "observed_rows must be a positive integer" in err
        assert "disagrees with n_sources='2'" in err
        assert "fits wholly inside [1920, 1938) and does not straddle" in err

    def test_checks_c_d_and_header_reject_unbacked_zero_coverage_empty_table_and_missing(
        self, tmp_path, monkeypatch, capsys
    ):
        pols = [_polity_row("CCC-1945-2025", 1945, 2025)]
        rows = [
            _straddle_row("CCC-1945-2025", 1945, 2025, "1934-1938", 1934, 1938, 5, 0, "before", 0, 5, "no"),
        ]
        # Alias with non-back_cast disposition and a back_cast alias outside 1934-1938 -> still unbacked.
        aliases = [
            _alias_row("Regular C", "CCC-1945-2025", year_start="1934", year_end="1938", disposition=""),
            _alias_row("Late Backcast", "CCC-1945-2025", year_start="1940", year_end="1944", disposition="back_cast"),
        ]
        mod_c = _stage_period_straddles(tmp_path / "c", monkeypatch, rows, pols, aliases)
        assert mod_c.main() == 1
        assert "covers 0 years of [1945, 2025) and has no disposition=back_cast alias" in capsys.readouterr().err

        # Check D: empty table fails.
        mod_d = _stage_period_straddles(tmp_path / "d", monkeypatch, [], pols, [])
        assert mod_d.main() == 1
        assert "is empty — checks A-C cannot run on zero rows" in capsys.readouterr().err

        # Bad header & missing file fail.
        mod_hdr = _stage_period_straddles(tmp_path / "hdr", monkeypatch, [], pols, [], header=["polity_code"])
        assert mod_hdr.main() == 1
        assert "header ['polity_code']" in capsys.readouterr().err

        mod_miss = _stage_period_straddles(tmp_path / "miss", monkeypatch, None, pols, [])
        assert mod_miss.main() == 1
        assert "missing" in capsys.readouterr().err

    def test_unparseable_period_wrong_metadata_and_unbounded_back_cast_alias(
        self, tmp_path, monkeypatch, capsys
    ):
        pols = [_polity_row("CCC-1945-2025", 1945, 2025)]
        # Unbounded back_cast alias (blank year_start & year_end) backs zero-coverage straddle.
        rows_ok = [
            _straddle_row("CCC-1945-2025", 1945, 2025, "1934-1938", 1934, 1938, 5, 0, "before", 0, 5, "no"),
        ]
        aliases_unbounded = [_alias_row("Any C", "CCC-1945-2025", disposition="back_cast")]
        mod_ok = _stage_period_straddles(tmp_path / "ok", monkeypatch, rows_ok, pols, aliases_unbounded)
        assert mod_ok.main() == 0

        # Unparseable period + wrong period_first/direction/end_year_boundary_only.
        rows_bad = [
            _straddle_row("CCC-1945-2025", 1945, 2025, "not-a-period", 1934, 1938, 5, 0, "before", 0, 5, "no"),
            _straddle_row("CCC-1945-2025", 1945, 2025, "1934-1938", 1933, 1938, 5, 0, "after", 0, 5, "yes"),
        ]
        mod_bad = _stage_period_straddles(tmp_path / "bad", monkeypatch, rows_bad, pols, aliases_unbounded)
        assert mod_bad.main() == 1
        err = capsys.readouterr().err
        assert "unparseable period label 'not-a-period'" in err
        assert "period bounds 1933-1938 != 1934-1938" in err
        assert "direction 'after' != expected 'before'" in err
        assert "end_year_boundary_only 'yes' != expected 'no'" in err


# ---------------------------------------------------------------------------
# 10. scripts/validate_label_item_corrections.py
# ---------------------------------------------------------------------------


CORR_FIELDS = [
    "source",
    "source_label",
    "item",
    "year_start",
    "year_end",
    "unit",
    "indicator",
    "correct_label",
    "polity_code",
    "observed_rows",
    "issue",
    "evidence",
]


def _corr_row(
    source: str,
    source_label: str,
    item: str,
    y0: int,
    y1: int,
    correct_label: str,
    polity_code: str,
    *,
    unit: str = "",
    indicator: str = "",
    observed_rows: int | str = 10,
    issue: str = "675",
    evidence: str = "verified yearbook footnote",
) -> dict:
    return {
        "source": source,
        "source_label": source_label,
        "item": item,
        "year_start": str(y0),
        "year_end": str(y1),
        "unit": unit,
        "indicator": indicator,
        "correct_label": correct_label,
        "polity_code": polity_code,
        "observed_rows": str(observed_rows),
        "issue": issue,
        "evidence": evidence,
    }


def _stage_label_item_corrections(
    tmp_path: Path,
    monkeypatch,
    corr_rows: list[dict] | None,
    polity_rows: list[dict],
    alias_rows: list[dict],
    *,
    baseline_rules: int,
    baseline_rows: int,
    baseline_scoped: int,
    probes: tuple = (),
):
    mod = importlib.import_module("validate_label_item_corrections")
    extdata = importlib.import_module("extdata")
    tbl = tmp_path / "source_label_item_corrections.csv"
    pol = tmp_path / "polities_database.csv"
    ali = tmp_path / "applied_aliases.csv"
    if corr_rows is not None:
        _write_csv(tbl, CORR_FIELDS, corr_rows)
    _write_csv(pol, POLITY_FIELDS, polity_rows)
    _write_csv(ali, APPLIED_ALIAS_FIELDS, alias_rows)
    monkeypatch.setattr(mod, "TABLE", str(tbl))
    monkeypatch.setattr(mod, "POLDB", str(pol))
    monkeypatch.setattr(mod, "ALIASES", str(ali))
    monkeypatch.setattr(mod, "MATCHED", str(tmp_path / "no_matched.parquet"))
    monkeypatch.setattr(mod, "BASELINE_RULES", baseline_rules)
    monkeypatch.setattr(mod, "BASELINE_ROWS", baseline_rows)
    monkeypatch.setattr(mod, "BASELINE_SCOPED_RULES", baseline_scoped)
    monkeypatch.setattr(mod, "OFFLINE_PROBES", probes)
    monkeypatch.setattr(extdata, "LAYER_B", str(tmp_path / "no_layer_b.parquet"))
    return mod


class TestValidateLabelItemCorrections:
    def _base_polities_and_aliases(self):
        pols = [
            _polity_row("AAA-1850-2025", 1850, 2025, name="Alpha", iso3="AAA"),
            _polity_row("BBB-1850-1950", 1850, 1950, name="Beta", iso3="BBB"),
            _polity_row("CCC-1945-2025", 1945, 2025, name="Gamma", iso3="CCC"),
            _polity_row("DED-1850-1950", 1850, 1950, name="Deadland", status="retired"),
        ]
        aliases = [
            _alias_row("alpha", "AAA-1850-2025", source="iia", year_start="1850", year_end="2024"),
            _alias_row("beta", "BBB-1850-1950", source="iia", year_start="1850", year_end="1949"),
            _alias_row("gamma postwar", "CCC-1945-2025", source="iia", year_start="1934", year_end="1944", disposition="back_cast"),
        ]
        return pols, aliases

    def test_valid_live_scoped_back_cast_unrouted_rules_and_offline_probes_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        pols, aliases = self._base_polities_and_aliases()
        rules = [
            # 1. Unit-scoped rule (tonnes only).
            _corr_row("iia", "alpha", "rice", 1910, 1938, "beta", "BBB-1850-1950", unit="tonnes", observed_rows=12),
            # 2. Disjoint unit scope (ha) on same key & overlapping years (1934-1938) -> permitted!
            _corr_row("iia", "alpha", "rice", 1934, 1938, "gamma postwar", "CCC-1945-2025", unit="ha", observed_rows=4),
            # 3. Unscoped back_cast rule (pre-start_year allowed only via back_cast alias).
            _corr_row("iia", "alpha", "rye", 1934, 1938, "gamma postwar", "CCC-1945-2025", observed_rows=8),
            # 4. UNROUTED sentinel rule.
            _corr_row("iia", "alpha", "cotton", 1930, 1935, "unrouted_doubled_total", "UNROUTED", observed_rows=5),
        ]
        probes = (
            ("iia", "alpha", "AAA", "rice", "tonnes", None, 1915, None, "BBB-1850-1950", True, "unit=tonnes moves to beta"),
            ("iia", "alpha", "AAA", "rice", "ha", None, 1915, None, "AAA-1850-2025", False, "unit=ha outside 1934-1938 stays on alpha"),
            ("iia", "alpha", "AAA", "rice", "ha", None, 1936, None, "CCC-1945-2025", True, "unit=ha in 1934-1938 moves to gamma"),
            ("iia", "alpha", "AAA", "rye", "tonnes", None, None, "1934-1938", "CCC-1945-2025", True, "period back_cast routes to gamma"),
        )
        mod = _stage_label_item_corrections(
            tmp_path,
            monkeypatch,
            rules,
            pols,
            aliases,
            baseline_rules=4,
            baseline_rows=29,
            baseline_scoped=2,
            probes=probes,
        )
        assert mod.main() == 0
        out = capsys.readouterr().out
        assert "offline end-to-end probes: 4/4 passed" in out
        assert "PASS:" in out

    def test_arms_a_and_b_reject_bad_shape_unknown_unit_overlap_and_chaining(
        self, tmp_path, monkeypatch, capsys
    ):
        pols, aliases = self._base_polities_and_aliases()
        rules = [
            # Bad observed_rows, blank evidence, unknown unit.
            _corr_row("iia", "alpha", "oats", 1910, 1915, "beta", "BBB-1850-1950", unit="bushels", observed_rows=0, evidence=""),
            # Overlapping unscoped + scoped rules on same (source, source_label, item).
            _corr_row("iia", "alpha", "rice", 1910, 1920, "beta", "BBB-1850-1950", unit="tonnes", observed_rows=5),
            _corr_row("iia", "alpha", "rice", 1915, 1925, "beta", "BBB-1850-1950", unit="", observed_rows=5),
            # Chained rules: alpha -> beta and beta -> gamma postwar overlapping on barley.
            _corr_row("iia", "alpha", "barley", 1934, 1938, "beta", "BBB-1850-1950", observed_rows=3),
            _corr_row("iia", "beta", "barley", 1934, 1938, "gamma postwar", "CCC-1945-2025", observed_rows=3),
        ]
        mod = _stage_label_item_corrections(
            tmp_path,
            monkeypatch,
            rules,
            pols,
            aliases,
            baseline_rules=5,
            baseline_rows=16,
            baseline_scoped=2,
        )
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "observed_rows '0' is not a positive count" in out
        assert "empty `evidence`" in out
        assert "unit scope 'bushels' is not a layer-B unit of iia" in out
        assert "overlapping rules on ('iia', 'alpha', 'rice')" in out
        assert "chained rules on ('iia', 'barley')" in out

    def test_arms_c_cprime_d_and_g_reject_dead_uncovered_redundant_ceiling_and_probe_drift(
        self, tmp_path, monkeypatch, capsys
    ):
        pols, aliases = self._base_polities_and_aliases()
        rules = [
            # Dead polity.
            _corr_row("iia", "alpha", "wheat", 1910, 1912, "beta", "DED-1850-1950", observed_rows=4),
            # Outside polity span without back_cast (BBB ends 1950, exclusive).
            _corr_row("iia", "alpha", "maize", 1949, 1951, "beta", "BBB-1850-1950", observed_rows=4),
            # Redundant rule: beta already resolves to BBB-1850-1950.
            _corr_row("iia", "beta", "oats", 1910, 1912, "Beta", "BBB-1850-1950", observed_rows=4),
            # UNROUTED whose correct_label still resolves to a polity.
            _corr_row("iia", "alpha", "cotton", 1910, 1912, "beta", "UNROUTED", observed_rows=4),
            # UNROUTED whose source_label already resolves to nothing (redundant).
            _corr_row("iia", "nowhere", "flax", 1910, 1912, "also_nowhere", "UNROUTED", observed_rows=4),
        ]
        bad_probes = (
            ("iia", "alpha", "AAA", "rice", "tonnes", None, 1915, None, "BBB-1850-1950", True, "expected hit"),
        )
        mod = _stage_label_item_corrections(
            tmp_path,
            monkeypatch,
            rules,
            pols,
            aliases,
            baseline_rules=4,  # mismatch vs 5
            baseline_rows=10,  # mismatch vs 20
            baseline_scoped=1,  # mismatch vs 0
            probes=bad_probes,
        )
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "DED-1850-1950 is retired/superseded" in out
        assert "BBB-1850-1950 (1850-1950) does not cover 1950" in out
        assert "`beta` already resolves to BBB-1850-1950" in out
        assert "UNROUTED rule's `beta` resolves to BBB-1850-1950" in out
        assert "`nowhere` already resolves to nothing" in out
        assert "5 rules against the pinned 4" in out
        assert "cover 20 rows against the pinned 10" in out
        assert "0 unit/indicator-scoped rules against the pinned 1" in out
        assert "offline probe ('alpha', 'rice', 'tonnes', 1915): got AAA-1850-2025" in out

    def test_check_layer_b_alignment_accepts_relabelled_iso3c_clear_and_rejects_drift(
        self,
    ):
        pd = pytest.importorskip("pandas")
        mod = importlib.import_module("validate_label_item_corrections")
        lb = pd.DataFrame(
            [
                {"source": "iia", "year": 1915, "item": "rice", "unit": "tonnes", "country": "alpha", "iso3c": "AAA"},
                {"source": "iia", "year": 1915, "item": "rice", "unit": "ha", "country": "alpha", "iso3c": "AAA"},
            ]
        )
        # Row 0 relabelled (country changed, iso3c cleared); row 1 untouched.
        m_ok = pd.DataFrame(
            [
                {"source": "iia", "year": 1915, "item": "rice", "unit": "tonnes", "country": "beta", "source_label_raw": "alpha", "iso3c": None},
                {"source": "iia", "year": 1915, "item": "rice", "unit": "ha", "country": "alpha", "source_label_raw": "alpha", "iso3c": "AAA"},
            ]
        )
        assert mod.check_layer_b_alignment(lb, m_ok) == []

        # Mutating iso3c on the UNRELABELLED row fails alignment.
        m_bad_iso = m_ok.copy()
        m_bad_iso.loc[1, "iso3c"] = "ZZZ"
        errs = mod.check_layer_b_alignment(lb, m_bad_iso)
        assert any("`iso3c` differs from layer B `iso3c` on 1 row(s)" in e for e in errs)

        # Row-count mismatch fails cleanly.
        errs_len = mod.check_layer_b_alignment(lb, m_ok.iloc[:1])
        assert any("cannot align them" in e for e in errs_len)

    def test_catches_unknown_polity_relabel_target_mismatch_and_loader_errors(
        self, tmp_path, monkeypatch, capsys
    ):
        pols, aliases = self._base_polities_and_aliases()
        rules = [
            # Unknown polity_code.
            _corr_row("iia", "alpha", "wheat", 1910, 1912, "beta", "GHOST-1850-1950", observed_rows=3),
            # correct_label ("alpha") resolves to AAA, not recorded BBB.
            _corr_row("iia", "nowhere", "oats", 1910, 1912, "alpha", "BBB-1850-1950", observed_rows=3),
        ]
        mod = _stage_label_item_corrections(
            tmp_path / "armc",
            monkeypatch,
            rules,
            pols,
            aliases,
            baseline_rules=2,
            baseline_rows=6,
            baseline_scoped=0,
        )
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "GHOST-1850-1950 is not in the database" in out
        assert "`alpha` resolves to AAA-1850-2025 at 1910, not the recorded BBB-1850-1950" in out

        # Missing table & no-op rule fail in load_label_item_corrections().
        mod_miss = _stage_label_item_corrections(
            tmp_path / "miss", monkeypatch, None, pols, aliases, baseline_rules=0, baseline_rows=0, baseline_scoped=0
        )
        assert mod_miss.main() == 1
        assert "missing" in capsys.readouterr().out

        noop_rules = [_corr_row("iia", "alpha", "wheat", 1910, 1912, "alpha", "AAA-1850-2025", observed_rows=3)]
        mod_noop = _stage_label_item_corrections(
            tmp_path / "noop", monkeypatch, noop_rules, pols, aliases, baseline_rules=1, baseline_rows=3, baseline_scoped=0
        )
        assert mod_noop.main() == 1
        assert "correction is a no-op" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# 11. scripts/validate_same_polity_overlaps.py
# ---------------------------------------------------------------------------


SAME_POL_FIELDS = [
    "whep_code",
    "source",
    "label_a",
    "label_b",
    "relation",
    "shared_cells",
    "n_equal",
    "n_a_gt_b",
    "n_b_gt_a",
    "distinct_values",
    "years",
    "rows_a",
    "rows_b",
]


def _overlap_row(
    code: str,
    source: str,
    la: str,
    lb: str,
    relation: str,
    shared: int | str,
    n_eq: int | str,
    n_gt: int | str,
    n_lt: int | str,
) -> dict:
    return {
        "whep_code": code,
        "source": source,
        "label_a": la,
        "label_b": lb,
        "relation": relation,
        "shared_cells": str(shared),
        "n_equal": str(n_eq),
        "n_a_gt_b": str(n_gt),
        "n_b_gt_a": str(n_lt),
        "distinct_values": "1",
        "years": "1950",
        "rows_a": "2",
        "rows_b": "2",
    }


def _stage_same_polity_overlaps(
    tmp_path: Path,
    monkeypatch,
    rows: list[dict] | None,
    polity_rows: list[dict] | None,
    *,
    baseline_pairs: int,
    baseline_supported: frozenset[tuple[str, str, str, str, str]],
):
    mod = importlib.import_module("validate_same_polity_overlaps")
    tbl = tmp_path / "same_polity_overlaps.csv"
    pol = tmp_path / "polities_database.csv"
    if rows is not None:
        _write_csv(tbl, SAME_POL_FIELDS, rows)
    if polity_rows is not None:
        _write_csv(pol, POLITY_FIELDS, polity_rows)
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "TABLE", str(tbl))
    monkeypatch.setattr(mod, "POLITIES", str(pol))
    monkeypatch.setattr(mod, "BASELINE_PAIRS", baseline_pairs)
    monkeypatch.setattr(mod, "BASELINE_SUPPORTED", baseline_supported)
    return mod


class TestValidateSamePolityOverlaps:
    def test_matching_ceiling_and_supported_pins_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        pols = [
            _polity_row("AAA-1910-2025", 1910, 2025),
            _polity_row("BBB-1910-2025", 1910, 2025),
        ]
        rows = [
            _overlap_row("AAA-1910-2025", "mitchell", "prov a", "country a", "identical", 12, 12, 0, 0),
            _overlap_row("BBB-1910-2025", "iia", "b1", "b2", "undetermined", 2, 1, 1, 0),
        ]
        mod = _stage_same_polity_overlaps(
            tmp_path,
            monkeypatch,
            rows,
            pols,
            baseline_pairs=2,
            baseline_supported=frozenset({("AAA-1910-2025", "mitchell", "prov a", "country a", "identical")}),
        )
        assert mod.main() == 0
        assert "same-polity label overlaps: 2 sharing cells (ceiling 2), 1 supported (pinned 1)" in capsys.readouterr().out

    def test_catches_bidirectional_ceiling_and_supported_verdict_drift(
        self, tmp_path, monkeypatch, capsys
    ):
        pols = [_polity_row("AAA-1910-2025", 1910, 2025)]
        # Signal A above ceiling + Signal B new containment + missing pinned verdict.
        rows_hi = [
            _overlap_row("AAA-1910-2025", "mitchell", "prov a", "country a", "containment", 6, 0, 0, 6),
            _overlap_row("AAA-1910-2025", "iia", "a1", "a2", "undetermined", 2, 2, 0, 0),
        ]
        mod_hi = _stage_same_polity_overlaps(
            tmp_path / "hi",
            monkeypatch,
            rows_hi,
            pols,
            baseline_pairs=1,
            baseline_supported=frozenset({("AAA-1910-2025", "mitchell", "prov a", "country a", "identical")}),
        )
        assert mod_hi.main() == 1
        err_hi = capsys.readouterr().err
        assert "above the ceiling of 1" in err_hi
        assert "NEW containment: AAA-1910-2025 receives 'prov a' and 'country a'" in err_hi
        assert "is pinned as identical but the table no longer says so" in err_hi

        # Signal A below ceiling.
        mod_lo = _stage_same_polity_overlaps(
            tmp_path / "lo",
            monkeypatch,
            [],
            pols,
            baseline_pairs=1,
            baseline_supported=frozenset(),
        )
        assert mod_lo.main() == 1
        assert "below the pinned ceiling of 1" in capsys.readouterr().err

    def test_catches_inconsistent_counts_underfloor_directional_duplicates_and_bad_polities(
        self, tmp_path, monkeypatch, capsys
    ):
        pols = [
            _polity_row("AAA-1910-2025", 1910, 2025),
            _polity_row("DED-1910-2025", 1910, 2025, status="retired"),
        ]
        rows = [
            _overlap_row("AAA-1910-2025", "iia", "a", "b", "bogus_rel", 3, 1, 1, 0),  # unknown rel + sum mismatch (2 != 3)
            _overlap_row("AAA-1910-2025", "iia", "a", "b", "disagreement", 3, 0, 2, 1),  # duplicate pair + < 5 directional floor
            _overlap_row("DED-1910-2025", "iia", "d1", "d2", "undetermined", 0, 0, 0, 0),  # dead polity + shared_cells <= 0
            _overlap_row("GHOST-1910-2025", "iia", "g1", "g2", "undetermined", "bad", 0, 0, 0),  # unknown polity + non-int
        ]
        mod = _stage_same_polity_overlaps(
            tmp_path / "bad",
            monkeypatch,
            rows,
            pols,
            baseline_pairs=4,
            baseline_supported=frozenset({
                ("AAA-1910-2025", "iia", "a", "b", "bogus_rel"),
                ("AAA-1910-2025", "iia", "a", "b", "disagreement"),
            }),
        )
        assert mod.main() == 1
        err = capsys.readouterr().err
        assert "duplicate overlap row" in err
        assert "unknown relation 'bogus_rel'" in err
        assert "does not add to 3 shared cells" in err
        assert "claims disagreement on 3 cells, under the floor of 5" in err
        assert "must be positive shared_cells (0)" in err
        assert "non-integer cell count(s)" in err
        assert "DED-1910-2025 is retired" in err
        assert "GHOST-1910-2025 is not a polity" in err

        # Missing POLITIES file fails loudly (never silently skips).
        mod_nopol = _stage_same_polity_overlaps(
            tmp_path / "nopol", monkeypatch, [], None, baseline_pairs=0, baseline_supported=frozenset()
        )
        assert mod_nopol.main() == 1
        assert "is missing, so no code here can be checked" in capsys.readouterr().err

        # Missing TABLE fails loudly.
        mod_notbl = _stage_same_polity_overlaps(
            tmp_path / "notbl", monkeypatch, None, pols, baseline_pairs=0, baseline_supported=frozenset()
        )
        assert mod_notbl.main() == 1
        assert "missing" in capsys.readouterr().err

    def test_directional_floor_boundary_at_five_cells_and_other_valid_relations(
        self, tmp_path, monkeypatch, capsys
    ):
        pols = [_polity_row("AAA-1910-2025", 1910, 2025)]
        rows_ok = [
            _overlap_row("AAA-1910-2025", "iia", "a", "b", "containment", 5, 0, 5, 0),
            _overlap_row("AAA-1910-2025", "iia", "c", "d", "orthographic_variant", 2, 2, 0, 0),
            _overlap_row("AAA-1910-2025", "iia", "e", "f", "identical_indistinct", 1, 1, 0, 0),
        ]
        pins = frozenset({
            ("AAA-1910-2025", "iia", "a", "b", "containment"),
            ("AAA-1910-2025", "iia", "c", "d", "orthographic_variant"),
            ("AAA-1910-2025", "iia", "e", "f", "identical_indistinct"),
        })
        mod_ok = _stage_same_polity_overlaps(
            tmp_path / "ok5", monkeypatch, rows_ok, pols, baseline_pairs=3, baseline_supported=pins
        )
        assert mod_ok.main() == 0

        # 4 cells (< MIN_DIRECTIONAL=5) for containment must fail even when pinned.
        rows_4 = [_overlap_row("AAA-1910-2025", "iia", "a", "b", "containment", 4, 0, 4, 0)]
        mod_4 = _stage_same_polity_overlaps(
            tmp_path / "bad4",
            monkeypatch,
            rows_4,
            pols,
            baseline_pairs=1,
            baseline_supported=frozenset({("AAA-1910-2025", "iia", "a", "b", "containment")}),
        )
        assert mod_4.main() == 1
        assert "claims containment on 4 cells, under the floor of 5" in capsys.readouterr().err


# ---------------------------------------------------------------------------
# 12. scripts/validate_succession_geography.py
# ---------------------------------------------------------------------------


def _stage_succession_geography(
    tmp_path: Path,
    monkeypatch,
    db_rows: list[dict] | None,
    gpkg_records: list[dict] | None,
    *,
    baseline: frozenset[tuple[str, str, str]] = frozenset(),
):
    mod = importlib.import_module("validate_succession_geography")
    csv_path = tmp_path / "polities_database.csv"
    gpkg_path = tmp_path / "polities_database.gpkg"
    if db_rows is not None:
        _write_csv(csv_path, POLITY_FIELDS, db_rows)
    if gpkg_records is not None:
        _write_gpkg(gpkg_path, gpkg_records)
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "POLITIES_CSV", str(csv_path))
    monkeypatch.setattr(mod, "POLITIES_GPKG", str(gpkg_path))
    monkeypatch.setattr(mod, "BASELINE", baseline)
    return mod


class TestValidateSuccessionGeography:
    def test_touching_links_multivalued_delimiters_make_valid_dead_exclusion_and_baseline_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        shapely_geom = pytest.importorskip("shapely.geometry")
        # Bowtie self-intersecting polygon healed by make_valid(), touches p_b at x=1.
        bowtie = shapely_geom.Polygon([(0, 0), (1, 1), (1, 0), (0, 1), (0, 0)])
        p_b = _rect(1.0, 0.0, 2.0, 1.0)
        p_c = _rect(1.5, 0.0, 2.5, 1.0)
        p_island = _rect(20.0, 20.0, 21.0, 21.0)

        db = [
            _polity_row("AAA-1800-1900", 1800, 1900, successor="BBB-1900-1950"),
            _polity_row("BBB-1900-1950", 1900, 1950, predecessor="AAA-1800-1900; CCC-1800-1900"),
            _polity_row("CCC-1800-1900", 1800, 1900, successor="['BBB-1900-1950']"),
            # Baselined overseas separation across water.
            _polity_row("ISL-1900-2025", 1900, 2025, predecessor="BBB-1900-1950"),
            # Dead disjoint row is ignored.
            _polity_row("DED-1800-1900", 1800, 1900, status="retired", successor="BBB-1900-1950"),
        ]
        gpkg = [
            {"polity_code": "AAA-1800-1900", "geometry": bowtie},
            {"polity_code": "BBB-1900-1950", "geometry": p_b},
            {"polity_code": "CCC-1800-1900", "geometry": p_c},
            {"polity_code": "ISL-1900-2025", "geometry": p_island},
            {"polity_code": "DED-1800-1900", "geometry": p_island},
        ]
        mod = _stage_succession_geography(
            tmp_path,
            monkeypatch,
            db,
            gpkg,
            baseline=frozenset({("ISL-1900-2025", "predecessor", "BBB-1900-1950")}),
        )
        assert mod.main() == 0
        out = capsys.readouterr().out
        assert "succession links with geometry on both sides: 5" in out
        assert "PASS: disjoint succession links match the baseline exactly" in out

    def test_catches_new_disjoint_link_in_semicolon_list_and_stale_baseline(
        self, tmp_path, monkeypatch, capsys
    ):
        p_near = _rect(0.0, 0.0, 1.0, 1.0)
        p_touch = _rect(1.0, 0.0, 2.0, 1.0)
        p_far = _rect(30.0, 30.0, 31.0, 31.0)
        db = [
            _polity_row("AAA-1800-1900", 1800, 1900),
            _polity_row("FAR-1800-1900", 1800, 1900),
            # Second token after ';' is disjoint -> must NOT fail open!
            _polity_row("BBB-1900-2025", 1900, 2025, predecessor="AAA-1800-1900; FAR-1800-1900"),
        ]
        gpkg = [
            {"polity_code": "AAA-1800-1900", "geometry": p_near},
            {"polity_code": "BBB-1900-2025", "geometry": p_touch},
            {"polity_code": "FAR-1800-1900", "geometry": p_far},
        ]
        mod = _stage_succession_geography(
            tmp_path,
            monkeypatch,
            db,
            gpkg,
            # Stale baseline: BBB/AAA now touch!
            baseline=frozenset({("BBB-1900-2025", "predecessor", "AAA-1800-1900")}),
        )
        assert mod.main() == 1
        out = capsys.readouterr().out
        assert "NEW disjoint link: BBB-1900-2025 predecessor FAR-1800-1900" in out
        assert "BBB-1900-2025 predecessor AAA-1800-1900 now intersects — remove it from the baseline" in out

    def test_missing_gpkg_or_csv_returns_2(self, tmp_path, monkeypatch, capsys):
        mod1 = _stage_succession_geography(tmp_path / "nogpkg", monkeypatch, [], None)
        assert mod1.main() == 2
        assert "missing" in capsys.readouterr().out

        mod2 = _stage_succession_geography(
            tmp_path / "nocsv",
            monkeypatch,
            None,
            [{"polity_code": "AAA-1800-2025", "geometry": _rect(0, 0, 1, 1)}],
        )
        assert mod2.main() == 2
        assert "missing" in capsys.readouterr().out

    def test_parse_links_formats_and_unresolvable_targets_skipped_cleanly(
        self, tmp_path, monkeypatch, capsys
    ):
        mod = importlib.import_module("validate_succession_geography")
        assert mod.parse_links("") == []
        assert mod.parse_links("[]") == []
        assert mod.parse_links("NA") == []
        assert mod.parse_links("['AAA-1800-1900', 'NA', 'BBB-1800-1900']") == [
            "AAA-1800-1900",
            "BBB-1800-1900",
        ]
        assert mod.parse_links("AAA-1800-1900; 'BBB-1800-1900', CCC-1800-1900") == [
            "AAA-1800-1900",
            "BBB-1800-1900",
            "CCC-1800-1900",
        ]

        # Link pointing at a polity lacking geometry is counted as unresolvable, not a crash.
        db = [
            _polity_row("AAA-1800-1900", 1800, 1900, successor="NOGEOM-1900-2025"),
            _polity_row("NOGEOM-1900-2025", 1900, 2025),
        ]
        gpkg = [{"polity_code": "AAA-1800-1900", "geometry": _rect(0, 0, 1, 1)}]
        mod = _stage_succession_geography(tmp_path, monkeypatch, db, gpkg)
        assert mod.main() == 0
        assert "succession links with geometry on both sides: 0" in capsys.readouterr().out
