"""Comprehensive offline synthetic invariant tests for core non-validator Python
builder, geometry, shadowing, structural-change, cross-matcher, wiki-index,
manifest, and consumer-contract writer scripts in ``scripts/``.

Complements ``tests/test_core_db_scripts.py``, ``tests/test_writers_and_index.py``,
``tests/test_matchers_crosscheck.py``, and ``tests/test_footnotes_subnat_shadow.py``
with systematic behavioral, mathematical, round-trip, and determinism invariants
across 16 core non-validator scripts:

1.  ``scripts/spherical_edges.py``
2.  ``scripts/repair_s2_polygons.py``
3.  ``scripts/audit_family_shadowing.py``
4.  ``scripts/structural_change_check.py``
5.  ``scripts/crosscheck_matchers.py``
6.  ``scripts/build_database.py``
7.  ``scripts/update_wiki_index.py``
8.  ``scripts/write_manifest.py``
9.  ``scripts/write_iso3_successor_map.py``
10. ``scripts/write_faostat_area_map.py``
11. ``scripts/write_label_alias_map.py``
12. ``scripts/write_polity_containment.py``
13. ``scripts/write_source_flow_flags.py``
14. ``scripts/write_feature_index.py``
15. ``scripts/write_stated_area_basis.py``
16. ``scripts/_common.py``

All fixtures are generated strictly inside ``tmp_path`` with zero reads from
committed ``data/final/``, ``wiki/``, ``data/external/``, SACO, or networks.
"""
from __future__ import annotations

import csv
import datetime
import hashlib
import json
import math
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import shapely
import yaml
from osgeo import ogr, osr
from shapely.geometry import GeometryCollection, LineString, MultiPolygon, Point, Polygon

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
AUTOIMPROVE_DIR = REPO_ROOT / "pipelines" / "polity-autoimprove"
for _p in (str(SCRIPTS_DIR), str(AUTOIMPROVE_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import _common  # noqa: E402
import audit_family_shadowing as afs  # noqa: E402
import build_database as bd  # noqa: E402
import crosscheck_matchers as cm  # noqa: E402
import repair_s2_polygons as rsp  # noqa: E402
import spherical_edges as se  # noqa: E402
import structural_change_check as scc  # noqa: E402
import update_wiki_index as uwi  # noqa: E402
import write_faostat_area_map as wfam  # noqa: E402
import write_feature_index as wfi  # noqa: E402
import write_iso3_successor_map as wism  # noqa: E402
import write_label_alias_map as wlam  # noqa: E402
import write_manifest as wm  # noqa: E402
import write_polity_containment as wpc  # noqa: E402
import write_source_flow_flags as wsff  # noqa: E402
import write_stated_area_basis as wsab  # noqa: E402


# ---------------------------------------------------------------------------
# Shared synthetic fixture helpers (strictly inside tmp_path)
# ---------------------------------------------------------------------------


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return path


def _write_text(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _rect_poly(lon0: float, lat0: float, lon1: float, lat1: float) -> Polygon:
    return Polygon(
        [(lon0, lat0), (lon1, lat0), (lon1, lat1), (lon0, lat1), (lon0, lat0)]
    )


def _ogr_poly(geom) -> ogr.Geometry:
    return ogr.CreateGeometryFromWkb(shapely.to_wkb(geom))


def _write_ogr_gpkg(
    path: Path,
    layer_name: str,
    field_specs: list[tuple[str, int]],
    features: list[tuple[dict, object | None]],
    *,
    geom_type: int = ogr.wkbMultiPolygon,
) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    drv = ogr.GetDriverByName("GPKG")
    ds = drv.CreateDataSource(str(path))
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(4326)
    srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    lyr = ds.CreateLayer(layer_name, srs, geom_type)
    for fname, ftype in field_specs:
        lyr.CreateField(ogr.FieldDefn(fname, ftype))
    defn = lyr.GetLayerDefn()
    for attrs, geom in features:
        feat = ogr.Feature(defn)
        for k, v in attrs.items():
            if v is not None:
                feat.SetField(k, v)
        if geom is not None:
            og = _ogr_poly(geom)
            if geom_type == ogr.wkbMultiPolygon and og.GetGeometryType() != ogr.wkbMultiPolygon:
                og = ogr.ForceToMultiPolygon(og)
            feat.SetGeometry(og)
        lyr.CreateFeature(feat)
    lyr = None
    ds = None
    return path


def _polity_csv_row(
    code: str,
    start: int = 1800,
    end: int = 2025,
    *,
    name: str | None = None,
    ptype: str = "national",
    iso3: str = "AAA",
    cow: str = "",
    continent: str = "Europe",
    status: str = "reviewed",
    last_ingest: str = "2026-01-01",
    polygon_source: str = "src-a",
    polygon_feature_id: str = "1",
    polygon_feature_year: str = "1900",
    polygon_status: str = "assigned",
    polygon_area_km2: str = "",
    predecessor: str = "",
    successor: str = "",
    polygon_feature_date: str = "",
    polygon_area_source: str = "",
    stated_area_km2: str = "",
) -> dict:
    return {
        "polity_code": code,
        "polity_name": name if name is not None else code,
        "start_year": str(start),
        "end_year": str(end),
        "polity_type": ptype,
        "iso3_code": iso3,
        "cow_code": cow,
        "continent": continent,
        "wiki_status": status,
        "last_ingest": last_ingest,
        "polygon_source": polygon_source,
        "polygon_feature_id": polygon_feature_id,
        "polygon_feature_year": polygon_feature_year,
        "polygon_status": polygon_status,
        "polygon_area_km2": polygon_area_km2,
        "predecessor": predecessor,
        "successor": successor,
        "polygon_feature_date": polygon_feature_date,
        "polygon_area_source": polygon_area_source,
        "stated_area_km2": stated_area_km2,
    }


def _write_wiki_page(path: Path, fm: dict, body: str = "\nBody text.\n") -> Path:
    raw = yaml.safe_dump(fm, sort_keys=False, allow_unicode=True)
    return _write_text(path, f"---\n{raw}---\n{body}")


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _setup_synthetic_build_workspace(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    pages: list[tuple[str, dict]],
    sources_cfg: dict[str, dict],
) -> tuple[Path, Path, Path]:
    wiki_dir = tmp_path / "wiki" / "polities"
    out_dir = tmp_path / "data" / "final"
    sources_yaml = tmp_path / "scripts" / "sources.yaml"
    wiki_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    sources_yaml.parent.mkdir(parents=True, exist_ok=True)
    sources_yaml.write_text(
        yaml.safe_dump({"sources": sources_cfg}, sort_keys=False), encoding="utf-8"
    )
    for filename, fm in pages:
        _write_wiki_page(wiki_dir / filename, fm)

    monkeypatch.setattr(bd, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(bd, "WIKI_DIR", wiki_dir)
    monkeypatch.setattr(bd, "SOURCES_YAML", sources_yaml)
    monkeypatch.setattr(bd, "OUT_DIR", out_dir)
    return wiki_dir, out_dir, sources_yaml


def _install_deterministic_simplifier(monkeypatch: pytest.MonkeyPatch) -> None:
    """Inject deterministic single-ring OGR simplify so tests work on any GEOS version."""
    monkeypatch.setattr(
        bd,
        "_TOPOLOGY_SIMPLIFIER",
        lambda g, tol: g.SimplifyPreserveTopology(tol),
    )


# ===========================================================================
# 1. scripts/spherical_edges.py — S2 / spherical edge geometry invariants
# ===========================================================================


class TestSphericalEdgesInvariants:
    def test_unit_vectors_norm_one_and_cardinal_axes(self):
        lons = np.array([0.0, 90.0, 180.0, -90.0, 0.0, 0.0, 37.5, 397.5])
        lats = np.array([0.0, 0.0, 0.0, 0.0, 90.0, -90.0, -42.3, -42.3])
        vecs = se.unit_vectors(lons, lats)
        assert vecs.shape == (8, 3)
        norms = np.linalg.norm(vecs, axis=1)
        np.testing.assert_allclose(norms, 1.0, atol=1e-12)
        np.testing.assert_allclose(vecs[0], [1.0, 0.0, 0.0], atol=1e-12)
        np.testing.assert_allclose(vecs[1], [0.0, 1.0, 0.0], atol=1e-12)
        np.testing.assert_allclose(vecs[4], [0.0, 0.0, 1.0], atol=1e-12)
        np.testing.assert_allclose(vecs[5], [0.0, 0.0, -1.0], atol=1e-12)
        # 360-degree wraparound maps to the identical unit vector
        np.testing.assert_allclose(vecs[6], vecs[7], atol=1e-12)

    def test_meridian_and_equator_edges_are_exact_great_circles(self):
        for edge in [
            (0.0, 0.0, 45.0, 0.0),      # equator
            (-120.0, 0.0, -70.0, 0.0),  # equator western hemisphere
            (15.0, -60.0, 15.0, 60.0),  # meridian
            (-95.0, 20.0, -95.0, 75.0), # meridian
        ]:
            assert se.edge_deviation_deg(*edge) < 1e-12
            assert se.edge_displaced_area_m2(*edge) < 1.0
            assert se.densify_edge(*edge) == []

    def test_49th_parallel_great_circle_bulges_poleward_and_southern_symmetry(self):
        # 27.6-degree segment along the 49th parallel (US-Canada border class)
        n_lats = se.rendered_latitudes(-123.0, 49.0, -95.4, 49.0, samples=257)
        s_lats = se.rendered_latitudes(-123.0, -49.0, -95.4, -49.0, samples=257)
        assert n_lats[0] == pytest.approx(49.0, abs=1e-9)
        assert n_lats[-1] == pytest.approx(49.0, abs=1e-9)
        assert float(n_lats.max()) == pytest.approx(49.83, abs=0.05)
        np.testing.assert_allclose(s_lats, -n_lats, atol=1e-11)

        dev_n = se.edge_deviation_deg(-123.0, 49.0, -95.4, 49.0)
        dev_s = se.edge_deviation_deg(-123.0, -49.0, -95.4, -49.0)
        assert dev_n == pytest.approx(dev_s, rel=1e-9)
        assert 0.5 < dev_n < 1.0

        area_m2 = se.edge_displaced_area_m2(-123.0, 49.0, -95.4, 49.0)
        # ~12.33 Mha = 1.233e11 m^2
        assert 1.0e11 < area_m2 < 1.5e11

    def test_densification_monotonically_reduces_deviation_and_displaced_area(self):
        edge = (-123.0, 49.0, -95.4, 49.0)
        raw_area = se.edge_displaced_area_m2(*edge)
        prev_pts = 0
        prev_area = raw_area
        for tol in (0.1, 0.01, 0.001):
            mid = se.densify_edge(*edge, tolerance_deg=tol)
            pts = [edge[:2], *mid, edge[2:]]
            assert len(mid) >= prev_pts
            sub_devs = se.path_deviations_deg(np.asarray(pts), samples=65)
            assert float(sub_devs.max()) <= tol
            residual_area = sum(
                se.edge_displaced_area_m2(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1])
                for i in range(len(pts) - 1)
            )
            assert residual_area <= prev_area
            prev_pts = len(mid)
            prev_area = residual_area
        # At 0.001 deg tolerance, >99% of displaced area is eliminated
        assert prev_area < 0.01 * raw_area

    def test_densify_edge_inserted_vertices_lie_strictly_on_planar_segment(self):
        x1, y1, x2, y2 = -20.0, 35.0, 25.0, 52.0
        inserted = se.densify_edge(x1, y1, x2, y2, tolerance_deg=0.001)
        assert len(inserted) >= 4
        ts = []
        for x, y in inserted:
            tx = (x - x1) / (x2 - x1)
            ty = (y - y1) / (y2 - y1)
            assert tx == pytest.approx(ty, abs=1e-12)
            assert 0.0 < tx < 1.0
            ts.append(tx)
        assert ts == sorted(ts) and len(set(ts)) == len(ts)

    def test_densify_ring_preserves_closure_and_exact_planar_area(self):
        ring = [(-123.0, 42.0), (-95.4, 42.0), (-95.4, 49.0), (-123.0, 49.0), (-123.0, 42.0)]
        poly_before = Polygon(ring)
        densified = se.densify_ring(ring, tolerance_deg=0.001)
        assert densified[0] == densified[-1]
        assert len(densified) > len(ring)
        poly_after = Polygon(densified)
        assert poly_after.is_valid
        assert abs(poly_after.area - poly_before.area) < 1e-12
        assert float(se.path_deviations_deg(np.asarray(densified), samples=65).max()) <= 0.001

    def test_densify_ring_is_idempotent(self):
        ring = [(0.0, 45.0), (25.0, 45.0), (25.0, 50.0), (0.0, 50.0), (0.0, 45.0)]
        once = se.densify_ring(ring, tolerance_deg=0.001)
        twice = se.densify_ring(once, tolerance_deg=0.001)
        assert twice == once

    def test_densify_ring_noop_on_short_densely_digitised_ring(self):
        angles = np.linspace(0.0, 2 * math.pi, 181)
        ring = [(float(10.0 + 0.2 * math.cos(a)), float(45.0 + 0.2 * math.sin(a))) for a in angles]
        ring[-1] = ring[0]
        out = se.densify_ring(ring, tolerance_deg=se.DEFAULT_TOLERANCE_DEG)
        assert len(out) == len(ring)
        assert out == ring

    def test_antimeridian_edge_left_untouched_with_zero_deviation_and_area(self):
        for edge in [(179.0, 50.0, -179.0, 50.0), (-179.5, -18.0, 179.5, -18.0), (-90.0, 45.0, 90.0, 45.0)]:
            assert se.edge_deviation_deg(*edge) == 0.0
            assert se.edge_displaced_area_m2(*edge) == 0.0
            assert se.densify_edge(*edge, tolerance_deg=0.001) == []
        ring = [(179.0, -18.0), (-179.0, -18.0), (-179.0, -16.0), (179.0, -16.0), (179.0, -18.0)]
        assert se.densify_ring(ring, tolerance_deg=0.001) == ring

    def test_coincident_and_zero_length_edges_clamped_not_exploded(self):
        coords = [(70.123456789, 48.987654321), (70.123456789, 48.987654321), (70.123456789, 48.987654321)]
        devs = se.path_deviations_deg(coords)
        np.testing.assert_array_equal(devs, np.zeros(2))
        assert se.edge_displaced_area_m2(70.123, 48.987, 70.123, 48.987) == 0.0
        assert se.densify_ring(coords, tolerance_deg=0.001) == coords

    def test_path_deviations_chunking_invariance_single_vertex_and_3d_coords(self):
        coords = np.array([
            [-120.0, 49.0, 100.0],
            [-100.0, 49.0, 100.0],
            [-100.0, 55.0, 200.0],
            [-120.0, 55.0, 200.0],
            [-120.0, 49.0, 100.0],
        ])
        d_chunk1 = se.path_deviations_deg(coords, chunk=1)
        d_chunk2 = se.path_deviations_deg(coords, chunk=2)
        d_chunk99 = se.path_deviations_deg(coords, chunk=99)
        np.testing.assert_array_equal(d_chunk1, d_chunk2)
        np.testing.assert_array_equal(d_chunk1, d_chunk99)
        assert len(se.path_deviations_deg([(10.0, 20.0)])) == 0
        assert se.densify_ring([(10.0, 20.0, 5.0)]) == [(10.0, 20.0)]

    def test_spherical_polygon_area_octant_equals_eighth_of_sphere_orientation_invariant(self):
        expected = 0.5 * math.pi * se.S2_EARTH_RADIUS_M**2  # 4*pi*R^2 / 8
        ccw_lon = np.array([0.0, 90.0, 0.0, 0.0])
        ccw_lat = np.array([0.0, 0.0, 90.0, 0.0])
        cw_lon = ccw_lon[::-1]
        cw_lat = ccw_lat[::-1]
        a_ccw = se._spherical_polygon_area_m2(ccw_lon, ccw_lat)
        a_cw = se._spherical_polygon_area_m2(cw_lon, cw_lat)
        assert a_ccw == pytest.approx(expected, rel=1e-9)
        assert a_cw == pytest.approx(expected, rel=1e-9)
        assert se._spherical_polygon_area_m2(np.array([0.0, 1.0]), np.array([0.0, 1.0])) == 0.0

    def test_deviation_area_and_rendered_latitudes_symmetric_under_reversal(self):
        a = (-10.0, 35.0, 22.0, 48.0)
        b = (22.0, 48.0, -10.0, 35.0)
        assert se.edge_deviation_deg(*a) == pytest.approx(se.edge_deviation_deg(*b), rel=1e-11)
        assert se.edge_displaced_area_m2(*a) == pytest.approx(se.edge_displaced_area_m2(*b), rel=1e-9)
        la = se.rendered_latitudes(*a, samples=65)
        lb = se.rendered_latitudes(*b, samples=65)
        np.testing.assert_allclose(la, lb[::-1], atol=1e-11)

    def test_rendered_latitudes_and_densification_fixes_great_circle_self_crossing(self):
        # Planar-valid polygon whose long 45N edge bulges poleward into a notch at (10, 45.2)
        gc_cross = Polygon([
            (0.0, 45.0), (20.0, 45.0), (20.0, 50.0), (11.0, 50.0),
            (10.0, 45.2), (9.0, 50.0), (0.0, 50.0), (0.0, 45.0),
        ])
        assert gc_cross.is_valid
        assert rsp.s2_failure(gc_cross) is not None
        densified = Polygon(se.densify_ring(list(gc_cross.exterior.coords), se.DEFAULT_TOLERANCE_DEG))
        assert densified.is_valid
        assert rsp.s2_failure(densified) is None
        assert abs(densified.area - gc_cross.area) < 1e-12

        # Coincident points -> constant lat1; antipodal -> ValueError; bad samples -> ValueError
        np.testing.assert_array_equal(se.rendered_latitudes(10.0, 42.5, 10.0, 42.5, samples=5), np.full(5, 42.5))
        with pytest.raises(ValueError, match="antipodal"):
            se.rendered_latitudes(0.0, 0.0, 180.0, 0.0)
        with pytest.raises(ValueError):
            se.rendered_latitudes(0.0, 0.0, 1.0, 1.0, samples=0)
        with pytest.raises(ValueError):
            se.edge_displaced_area_m2(0.0, 0.0, 1.0, 1.0, samples=1)


# ===========================================================================
# 2. scripts/repair_s2_polygons.py — S2 polygon repair invariants
# ===========================================================================


class TestRepairS2PolygonsInvariants:
    def test_valid_polygon_and_multipolygon_preserved_unchanged(self):
        poly = _rect_poly(5.0, 40.0, 8.0, 43.0)
        mp = MultiPolygon([_rect_poly(5.0, 40.0, 6.0, 41.0), _rect_poly(7.0, 40.0, 8.0, 41.0)])
        for geom in (poly, mp):
            assert rsp.s2_failure(geom) is None
            for method in rsp.METHODS:
                assert rsp.repair_geometry(geom, method=method) is geom
            assert rsp.repair_wkb(shapely.to_wkb(geom)) is None

    def test_bowtie_self_intersection_repaired_to_s2_loadable_multipolygon(self):
        bowtie = Polygon([(0.0, 0.0), (2.0, 2.0), (2.0, 0.0), (0.0, 2.0), (0.0, 0.0)])
        assert rsp.s2_failure(bowtie) is not None
        for method in rsp.METHODS:
            repaired = rsp.repair_geometry(bowtie, method=method)
            assert repaired.geom_type == "MultiPolygon"
            assert not repaired.is_empty
            assert rsp.s2_failure(repaired) is None
        wkb_out = rsp.repair_wkb(shapely.to_wkb(bowtie))
        assert wkb_out is not None
        assert rsp.s2_failure(shapely.from_wkb(wkb_out)) is None

    def test_bowtie_node_repair_conserves_both_triangular_lobes_area(self):
        bowtie = Polygon([(0.0, 0.0), (2.0, 2.0), (2.0, 0.0), (0.0, 2.0), (0.0, 0.0)])
        lobe_left = Polygon([(0.0, 0.0), (1.0, 1.0), (0.0, 2.0), (0.0, 0.0)])
        lobe_right = Polygon([(2.0, 0.0), (2.0, 2.0), (1.0, 1.0), (2.0, 0.0)])
        expected_two_lobes = rsp.geodesic_area_km2(lobe_left) + rsp.geodesic_area_km2(lobe_right)

        repaired_node = rsp.repair_geometry(bowtie, method="node")
        assert rsp.geodesic_area_km2(repaired_node) == pytest.approx(expected_two_lobes, rel=1e-3)
        # buffer(0) keeps only the positively oriented lobe (~half)
        repaired_pres = rsp.repair_geometry(bowtie, method="preserve")
        assert rsp.geodesic_area_km2(repaired_pres) == pytest.approx(expected_two_lobes / 2.0, rel=1e-3)

    def test_self_overlapping_ring_preserve_vs_node_area_decision_diverges(self):
        # Self-overlapping ring: 3x3 minus corner + 1x1 overlap fold
        fold = Polygon([
            (0.0, 0.0), (3.0, 0.0), (3.0, 3.0), (1.0, 3.0),
            (1.0, 1.0), (2.0, 1.0), (2.0, 2.0), (0.0, 2.0), (0.0, 0.0),
        ])
        assert rsp.s2_failure(fold) is not None
        r_pres = rsp.repair_geometry(fold, method="preserve")
        r_node = rsp.repair_geometry(fold, method="node")
        assert rsp.s2_failure(r_pres) is None
        assert rsp.s2_failure(r_node) is None
        # `preserve` keeps the overlapping 1x1 as interior (planar 8.0); `node` punches it out (7.0)
        assert r_pres.area == pytest.approx(8.0, abs=1e-6)
        assert r_node.area == pytest.approx(7.0, abs=1e-6)
        assert rsp.geodesic_area_km2(r_pres) > rsp.geodesic_area_km2(r_node)

    def test_overlapping_multipolygon_and_duplicate_edge_repaired_conserving_union_area(self):
        mp_ov = MultiPolygon([_rect_poly(0.0, 0.0, 2.0, 2.0), _rect_poly(1.0, 0.0, 3.0, 2.0)])
        union_ov = _rect_poly(0.0, 0.0, 3.0, 2.0)
        assert rsp.s2_failure(mp_ov) is not None
        for method in rsp.METHODS:
            rep = rsp.repair_geometry(mp_ov, method=method)
            assert rsp.s2_failure(rep) is None
            assert rsp.geodesic_area_km2(rep) == pytest.approx(rsp.geodesic_area_km2(union_ov), rel=2e-3)

        mp_dup = MultiPolygon([_rect_poly(0.0, 0.0, 1.0, 1.0), _rect_poly(1.0, 0.0, 2.0, 1.0)])
        union_dup = _rect_poly(0.0, 0.0, 2.0, 1.0)
        assert rsp.s2_failure(mp_dup) is not None
        for method in rsp.METHODS:
            rep = rsp.repair_geometry(mp_dup, method=method)
            assert rsp.s2_failure(rep) is None
            assert rsp.geodesic_area_km2(rep) == pytest.approx(rsp.geodesic_area_km2(union_dup), rel=2e-3)

    def test_geos_valid_ulp_pinch_falls_back_from_buffer0_to_node_snap_rounding(self):
        # Tooth coming within 1e-14 deg of the diagonal chord: GEOS-valid, S2-invalid, buffer(0) still fails
        pinch = Polygon([
            (10.0, 45.0), (12.0, 47.0), (11.2, 47.0),
            (11.0, 46.0 + 1e-14), (10.8, 47.0), (10.0, 47.0), (10.0, 45.0),
        ])
        assert pinch.is_valid
        assert rsp.s2_failure(pinch) is not None
        assert rsp.s2_failure(pinch.buffer(0)) is not None

        repaired = rsp.repair_geometry(pinch, method="preserve")
        assert rsp.s2_failure(repaired) is None
        assert repaired.geom_type == "MultiPolygon"
        assert not repaired.is_empty
        # Area conserved against planar reference (triangle minus narrow tooth)
        assert repaired.area == pytest.approx(pinch.area, rel=1e-4)

    def test_antimeridian_split_and_wrap_geometries_preserve_area_and_never_empty(self):
        am_split = MultiPolygon([
            _rect_poly(179.0, -18.0, 180.0, -16.0),
            _rect_poly(-180.0, -18.0, -179.0, -16.0),
        ])
        am_wrap = Polygon([(179.0, -18.0), (-179.0, -18.0), (-179.0, -16.0), (179.0, -16.0), (179.0, -18.0)])
        assert rsp.s2_failure(am_split) is None
        assert rsp.s2_failure(am_wrap) is None
        # Both describe the identical 2 deg x 2 deg band around 180E
        assert rsp.geodesic_area_km2(am_split) == pytest.approx(rsp.geodesic_area_km2(am_wrap), rel=1e-3)
        assert rsp.repair_geometry(am_split) is am_split
        assert rsp.repair_geometry(am_wrap) is am_wrap

    def test_repair_geometry_is_idempotent_after_first_repair(self):
        bowtie = Polygon([(0.0, 0.0), (2.0, 2.0), (2.0, 0.0), (0.0, 2.0), (0.0, 0.0)])
        for method in rsp.METHODS:
            once = rsp.repair_geometry(bowtie, method=method)
            twice = rsp.repair_geometry(once, method=method)
            assert twice is once
            assert rsp.repair_wkb(shapely.to_wkb(once), method=method) is None

    def test_empty_none_invalid_method_and_geometry_collection_filtering(self):
        assert rsp.s2_failure(None) is None
        assert rsp.s2_failure(Polygon()) is None
        assert rsp.geodesic_area_km2(None) == 0.0
        assert rsp.geodesic_area_km2(Polygon()) == 0.0
        assert rsp.repair_geometry(Polygon()).is_empty
        with pytest.raises(ValueError, match="method must be one of"):
            rsp.repair_geometry(_rect_poly(0, 0, 1, 1), method="bogus")

        sq = _rect_poly(0.0, 0.0, 1.0, 1.0)
        gc = GeometryCollection([Point(5, 5), LineString([(0, 0), (3, 3)]), sq])
        mp = rsp._as_multipolygon(gc)
        assert mp.geom_type == "MultiPolygon"
        assert len(mp.geoms) == 1
        assert mp.area == pytest.approx(1.0, abs=1e-12)

    def test_geodesic_area_km2_equatorial_square_and_hole_subtraction(self):
        outer = _rect_poly(0.0, 0.0, 2.0, 2.0)
        hole_ring = [(0.5, 0.5), (0.5, 1.5), (1.5, 1.5), (1.5, 0.5), (0.5, 0.5)]
        with_hole = Polygon(list(outer.exterior.coords), [hole_ring])
        hole_poly = _rect_poly(0.5, 0.5, 1.5, 1.5)
        # 1 deg x 1 deg at equator on sphere R=6371.01 km is ~12,364 km2
        a_hole = rsp.geodesic_area_km2(hole_poly)
        assert 12_200.0 < a_hole < 12_500.0
        assert rsp.geodesic_area_km2(with_hole) == pytest.approx(
            rsp.geodesic_area_km2(outer) - a_hole, rel=1e-3
        )

    def test_main_in_place_repair_touches_only_broken_feature_and_idempotent_rerun(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ):
        gpkg = tmp_path / "polities.gpkg"
        valid = _rect_poly(10.0, 40.0, 12.0, 42.0)
        bowtie = Polygon([(0.0, 0.0), (2.0, 2.0), (2.0, 0.0), (0.0, 2.0), (0.0, 0.0)])
        _write_ogr_gpkg(
            gpkg,
            "polities",
            [("polity_code", ogr.OFTString)],
            [({"polity_code": "OK-1800-2025"}, valid), ({"polity_code": "BAD-1800-2025"}, bowtie)],
        )
        valid_wkb_before = bytes(
            gpd.read_file(gpkg).set_index("polity_code").loc["OK-1800-2025", "geometry"].wkb
        )
        monkeypatch.setattr(rsp, "POLITIES_GPKG", str(gpkg))

        rc1 = rsp.main([])
        assert rc1 == 0
        out1 = capsys.readouterr().out
        assert "REPAIRED BAD-1800-2025" in out1

        gdf = gpd.read_file(gpkg).set_index("polity_code")
        assert bytes(gdf.loc["OK-1800-2025", "geometry"].wkb) == valid_wkb_before
        assert rsp.s2_failure(gdf.loc["BAD-1800-2025", "geometry"]) is None

        con = sqlite3.connect(str(gpkg))
        try:
            ts = con.execute("SELECT last_change FROM gpkg_contents").fetchone()[0]
        finally:
            con.close()
        assert ts == rsp.GPKG_FIXED_TIMESTAMP

        # Rerun must be a clean no-op
        rc2 = rsp.main([])
        assert rc2 == 0
        assert "Nothing to repair." in capsys.readouterr().out

    def test_main_dry_run_byte_preserving_and_method_node_cli(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ):
        gpkg = tmp_path / "polities.gpkg"
        bowtie = Polygon([(0.0, 0.0), (2.0, 2.0), (2.0, 0.0), (0.0, 2.0), (0.0, 0.0)])
        _write_ogr_gpkg(
            gpkg, "polities", [("polity_code", ogr.OFTString)],
            [({"polity_code": "BAD-1800-2025"}, bowtie)],
        )
        sha_before = _sha256_file(gpkg)
        monkeypatch.setattr(rsp, "POLITIES_GPKG", str(gpkg))

        rc_dry = rsp.main(["--dry-run"])
        assert rc_dry == 0
        assert _sha256_file(gpkg) == sha_before
        assert "NOT written" in capsys.readouterr().out

        rc_node = rsp.main(["--method", "node"])
        assert rc_node == 0
        gdf = gpd.read_file(gpkg)
        assert rsp.s2_failure(gdf.geometry.iloc[0]) is None


# ===========================================================================
# 3. scripts/audit_family_shadowing.py — Family shadowing invariants
# ===========================================================================


class TestAuditFamilyShadowingInvariants:
    @staticmethod
    def _make_gpkg(path: Path, rows: list[dict]) -> Path:
        gdf = gpd.GeoDataFrame(rows, crs="EPSG:4326")
        gdf.to_file(path, driver="GPKG")
        return path

    @staticmethod
    def _row(
        code: str,
        iso3: str | None,
        start: int,
        end: int,
        ptype: str = "national",
        status: str = "reviewed",
        geom=None,
        name: str | None = None,
    ) -> dict:
        return {
            "polity_code": code,
            "polity_name": name or code,
            "iso3_code": iso3,
            "start_year": start,
            "end_year": end,
            "polity_type": ptype,
            "wiki_status": status,
            "geometry": geom if geom is not None else _rect_poly(0, 0, 2, 2),
        }

    def test_clean_disjoint_families_and_sequential_periods_pass(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ):
        monkeypatch.setattr(afs, "BASELINE", {})
        monkeypatch.setattr(afs, "PINNED_DISJOINT", {})
        gpkg = self._make_gpkg(
            tmp_path / "clean.gpkg",
            [
                self._row("AAA-1800-1950", "AAA", 1800, 1950, geom=_rect_poly(0, 0, 2, 2)),
                self._row("AAA-1950-2025", "AAA", 1950, 2025, geom=_rect_poly(0, 0, 2, 2)),
                self._row("BBB-1800-2025", "BBB", 1800, 2025, geom=_rect_poly(5, 0, 7, 2)),
            ],
        )
        assert afs.run_audit(str(gpkg)) == 0
        assert "PASS: 0 tied pair(s)" in capsys.readouterr().out

    def test_planted_same_iso_same_type_overlap_detected_as_unbaselined(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ):
        monkeypatch.setattr(afs, "BASELINE", {})
        monkeypatch.setattr(afs, "PINNED_DISJOINT", {})
        gpkg = self._make_gpkg(
            tmp_path / "shadow.gpkg",
            [
                self._row("AAA-1800-1960", "AAA", 1800, 1960, ptype="national", geom=_rect_poly(0, 0, 4, 4)),
                self._row("AAX-1850-1950", "AAA", 1850, 1950, ptype="national", geom=_rect_poly(0, 0, 1, 1)),
            ],
        )
        assert afs.run_audit(str(gpkg)) == 1
        out = capsys.readouterr().out
        assert "NOT BASELINED" in out
        assert "FAIL: 1 tied pair(s); 1 outside the baseline" in out

    def test_type_rank_breaks_tie_national_vs_non_national_passes(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr(afs, "BASELINE", {})
        monkeypatch.setattr(afs, "PINNED_DISJOINT", {})
        for other_type in ("subnational", "territory", "colonial", "aggregate", "city-territory"):
            gpkg = self._make_gpkg(
                tmp_path / f"rank_{other_type}.gpkg",
                [
                    self._row("AAA-1800-2025", "AAA", 1800, 2025, ptype="national", geom=_rect_poly(0, 0, 4, 4)),
                    self._row("SUB-1850-1950", "AAA", 1850, 1950, ptype=other_type, geom=_rect_poly(0, 0, 1, 1)),
                ],
            )
            assert afs.run_audit(str(gpkg)) == 0

    def test_subnational_vs_subnational_exempt_but_colonial_vs_subnational_flagged(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr(afs, "BASELINE", {})
        monkeypatch.setattr(afs, "PINNED_DISJOINT", {})
        sub_only = self._make_gpkg(
            tmp_path / "subs.gpkg",
            [
                self._row("JPN-01-1880-2025", "JPN", 1880, 2025, ptype="subnational", geom=_rect_poly(0, 0, 1, 1)),
                self._row("JPN-02-1880-2025", "JPN", 1880, 2025, ptype="subnational", geom=_rect_poly(2, 0, 3, 1)),
            ],
        )
        assert afs.run_audit(str(sub_only)) == 0

        mixed_non_nat = self._make_gpkg(
            tmp_path / "col_sub.gpkg",
            [
                self._row("IND-COL-1850-1950", "IND", 1850, 1950, ptype="colonial", geom=_rect_poly(0, 0, 1, 1)),
                self._row("IND-SUB-1850-1950", "IND", 1850, 1950, ptype="subnational", geom=_rect_poly(2, 0, 3, 1)),
            ],
        )
        assert afs.run_audit(str(mixed_non_nat)) == 1

    def test_ratio_band_classification_and_cli_ratio_threshold(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ):
        monkeypatch.setattr(afs, "BASELINE", {})
        monkeypatch.setattr(afs, "PINNED_DISJOINT", {})
        gpkg = self._make_gpkg(
            tmp_path / "bands.gpkg",
            [
                # Comparable (~1.00x)
                self._row("C1-1900-1950", "CMP", 1900, 1950, geom=_rect_poly(0, 0, 2, 2)),
                self._row("C2-1900-1950", "CMP", 1900, 1950, geom=_rect_poly(5, 0, 7, 2)),
                # Middle band (~2.0x)
                self._row("M1-1900-1950", "MID", 1900, 1950, geom=_rect_poly(0, 0, 2, 2)),
                self._row("M2-1900-1950", "MID", 1900, 1950, geom=_rect_poly(5, 0, 9, 2)),
                # Probable component (~4.0x)
                self._row("P1-1900-1950", "PRB", 1900, 1950, geom=_rect_poly(0, 0, 1, 1)),
                self._row("P2-1900-1950", "PRB", 1900, 1950, geom=_rect_poly(5, 0, 7, 2)),
            ],
        )
        assert afs.run_audit(str(gpkg), ratio_threshold=3.0) == 1
        out = capsys.readouterr().out
        assert "[comparable or identical territory]" in out
        assert "[neither reading clear]" in out
        assert "[probable component in parent]" in out

        # Raising threshold to 10.0 moves the 4.0x pair into "neither reading clear"
        assert afs.run_audit(str(gpkg), ratio_threshold=10.0) == 1
        out2 = capsys.readouterr().out
        assert "[probable component in parent]" not in out2

    def test_non_iso_sentinels_never_form_bogus_family(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr(afs, "BASELINE", {})
        monkeypatch.setattr(afs, "PINNED_DISJOINT", {})
        gpkg = self._make_gpkg(
            tmp_path / "non_iso.gpkg",
            [
                self._row("N1-1800-2025", "NA", 1800, 2025, geom=_rect_poly(0, 0, 1, 1)),
                self._row("N2-1800-2025", "na", 1800, 2025, geom=_rect_poly(2, 0, 3, 1)),
                self._row("N3-1800-2025", "", 1800, 2025, geom=_rect_poly(4, 0, 5, 1)),
                self._row("N4-1800-2025", None, 1800, 2025, geom=_rect_poly(6, 0, 7, 1)),
            ],
        )
        assert afs.run_audit(str(gpkg)) == 0

    def test_bidirectional_baseline_accepts_reversed_order_and_rejects_stale_entry(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ):
        monkeypatch.setattr(afs, "PINNED_DISJOINT", {})
        gpkg = self._make_gpkg(
            tmp_path / "base.gpkg",
            [
                self._row("AAA-1900-1950", "AAA", 1900, 1950, geom=_rect_poly(0, 0, 2, 2)),
                self._row("BBB-1900-1950", "AAA", 1900, 1950, geom=_rect_poly(5, 0, 7, 2)),
            ],
        )
        # Reversed pair order in BASELINE still matches via _pair_key
        monkeypatch.setattr(afs, "BASELINE", {"BBB-1900-1950 / AAA-1900-1950": "accepted"})
        assert afs.run_audit(str(gpkg)) == 0

        # Add a stale entry -> fails bidirectionally
        monkeypatch.setattr(
            afs,
            "BASELINE",
            {
                "BBB-1900-1950 / AAA-1900-1950": "accepted",
                "STALE-A / STALE-B": "gone",
            },
        )
        assert afs.run_audit(str(gpkg)) == 1
        assert "no longer ties" in capsys.readouterr().out

    def test_pinned_disjoint_detects_overlap_missing_side_and_honors_override(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ):
        monkeypatch.setattr(afs, "BASELINE", {})
        gpkg = self._make_gpkg(
            tmp_path / "disjoint.gpkg",
            [
                # Overlap by 0.05 deg x 0.05 deg (~30 km2 near equator)
                self._row("A-1900-1950", "AAA", 1900, 1950, geom=_rect_poly(0.0, 0.0, 1.0, 1.0)),
                self._row("B-1900-1950", "BBB", 1900, 1950, geom=_rect_poly(0.95, 0.0, 2.0, 0.05)),
            ],
        )
        monkeypatch.setattr(afs, "PINNED_DISJOINT", {("A-1900-1950", "B-1900-1950"): "must not touch"})
        monkeypatch.setattr(afs, "PIN_TOLERANCE_OVERRIDE", {})
        assert afs.run_audit(str(gpkg)) == 1
        assert "intersect" in capsys.readouterr().out

        # Override tolerance above the ~30 km2 sliver passes (even when tuple reversed)
        monkeypatch.setattr(afs, "PIN_TOLERANCE_OVERRIDE", {("B-1900-1950", "A-1900-1950"): 100.0})
        assert afs.run_audit(str(gpkg)) == 0

        # Missing side fails explicitly
        monkeypatch.setattr(afs, "PINNED_DISJOINT", {("A-1900-1950", "MISSING-1900-1950"): "missing"})
        assert afs.run_audit(str(gpkg)) == 1
        assert "no live geometry" in capsys.readouterr().out

    def test_dead_polity_excluded_from_shadowing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr(afs, "BASELINE", {})
        monkeypatch.setattr(afs, "PINNED_DISJOINT", {})
        gpkg = self._make_gpkg(
            tmp_path / "dead.gpkg",
            [
                self._row("AAA-1800-2025", "AAA", 1800, 2025, status="reviewed", geom=_rect_poly(0, 0, 2, 2)),
                self._row("OLD-1800-2025", "AAA", 1800, 2025, status="retired", geom=_rect_poly(0, 0, 2, 2)),
                self._row("SUP-1800-2025", "AAA", 1800, 2025, status="superseded", geom=_rect_poly(0, 0, 2, 2)),
            ],
        )
        assert afs.run_audit(str(gpkg)) == 0

    def test_cli_missing_gpkg_and_invalid_ratios_fail_loudly(self, tmp_path: Path, capsys):
        missing = str(tmp_path / "nope.gpkg")
        assert afs.main(["--gpkg", missing]) == 1
        assert "not found" in capsys.readouterr().err
        for bad_ratio in ("0", "-2.5", "nan", "inf"):
            assert afs.main(["--gpkg", missing, "--ratio", bad_ratio]) == 1
            assert "--ratio must be a finite number > 0" in capsys.readouterr().err


# ===========================================================================
# 4. scripts/structural_change_check.py — Structural diff & regression guard
# ===========================================================================


class TestStructuralChangeCheckInvariants:
    @staticmethod
    def _setup_env(
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        matched_rows: list[dict],
        polity_rows: list[dict],
    ) -> tuple[Path, Path, Path]:
        matched = tmp_path / "state" / "matched_rows.parquet"
        snapshot = tmp_path / "state" / "structural_snapshot.json"
        poldb = tmp_path / "data" / "final" / "polities_database.csv"
        matched.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(matched_rows).to_parquet(matched, index=False)
        _write_csv(poldb, list(bd.CSV_COLUMNS), polity_rows)

        monkeypatch.setattr(scc, "REPO", str(tmp_path))
        monkeypatch.setattr(scc, "MATCHED", str(matched))
        monkeypatch.setattr(scc, "SNAPSHOT", str(snapshot))
        monkeypatch.setattr(scc, "POLDB", str(poldb))
        return matched, snapshot, poldb

    def test_snapshot_then_identical_compare_passes_with_zero_movements(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ):
        matched_rows = [
            {"whep_code": "AAA-1800-2025", "country": "Alpha", "iso3c": "AAA"},
            {"whep_code": "AAA-1800-2025", "country": "Alpha", "iso3c": "AAA"},
            {"whep_code": "BBB-1800-2025", "country": "Beta", "iso3c": "BBB"},
        ]
        polities = [
            _polity_csv_row("AAA-1800-2025", name="Alpha", iso3="AAA", polygon_area_km2="12345.67"),
            _polity_csv_row("BBB-1800-2025", name="Beta", iso3="BBB", polygon_area_km2="67890.12"),
        ]
        _, snap_path, _ = self._setup_env(tmp_path, monkeypatch, matched_rows, polities)

        assert scc.main(["--snapshot", "--no-rematch"]) == 0
        snap = json.loads(snap_path.read_text(encoding="utf-8"))
        assert snap["total_rows"] == 3
        assert snap["matched_rows"] == 3
        assert snap["per_polity"] == {"AAA-1800-2025": 2, "BBB-1800-2025": 1}
        assert snap["labels"] == ["Alpha\tAAA", "Beta\tBBB"]
        assert snap["areas"]["AAA-1800-2025"] == pytest.approx(12345.67)

        capsys.readouterr()
        assert scc.main(["--compare", "--no-rematch", "--skip-checks"]) == 0
        out = capsys.readouterr().out
        assert "nothing moved, nothing flagged" in out
        assert "PASS: 0 blocking problem(s), 0 item(s)" in out

    def test_compare_detects_total_matched_drop_as_blocking_failure(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ):
        matched_rows = [
            {"whep_code": "AAA-1800-2025", "country": "Alpha", "iso3c": "AAA"},
            {"whep_code": "AAA-1800-2025", "country": "Alpha", "iso3c": "AAA"},
        ]
        polities = [_polity_csv_row("AAA-1800-2025", name="Alpha", iso3="AAA", polygon_area_km2="12345.67")]
        matched, _, _ = self._setup_env(tmp_path, monkeypatch, matched_rows, polities)
        assert scc.main(["--snapshot", "--no-rematch"]) == 0

        # One row becomes unmatched
        pd.DataFrame([
            {"whep_code": "AAA-1800-2025", "country": "Alpha", "iso3c": "AAA"},
            {"whep_code": None, "country": "Alpha", "iso3c": "AAA"},
        ]).to_parquet(matched, index=False)

        capsys.readouterr()
        assert scc.main(["--compare", "--no-rematch", "--skip-checks"]) == 1
        assert "DROPPED by 1" in capsys.readouterr().out

    def test_compare_detects_polity_zeroed_even_when_total_unchanged(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ):
        matched_rows = [
            {"whep_code": "AAA-1800-2025", "country": "Alpha", "iso3c": "AAA"},
            {"whep_code": "BBB-1800-2025", "country": "Beta", "iso3c": "BBB"},
        ]
        polities = [
            _polity_csv_row("AAA-1800-2025", name="Alpha", iso3="AAA", polygon_area_km2="12345.67"),
            _polity_csv_row("BBB-1800-2025", name="Beta", iso3="BBB", polygon_area_km2="67890.12"),
        ]
        matched, _, _ = self._setup_env(tmp_path, monkeypatch, matched_rows, polities)
        assert scc.main(["--snapshot", "--no-rematch"]) == 0

        # Shift Beta's row onto Alpha -> total stays 2, labels stay intact, but BBB goes to 0!
        pd.DataFrame([
            {"whep_code": "AAA-1800-2025", "country": "Alpha", "iso3c": "AAA"},
            {"whep_code": "AAA-1800-2025", "country": "Beta", "iso3c": "BBB"},
        ]).to_parquet(matched, index=False)

        capsys.readouterr()
        assert scc.main(["--compare", "--no-rematch", "--skip-checks"]) == 1
        out = capsys.readouterr().out
        assert "lost ALL their data" in out
        assert "BBB-1800-2025" in out

    def test_compare_detects_orphaned_label_even_when_total_grows(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ):
        matched_rows = [
            {"whep_code": "AAA-1800-2025", "country": "Alpha", "iso3c": "AAA"},
            {"whep_code": "AAA-1800-2025", "country": "OldName", "iso3c": "AAA"},
        ]
        polities = [_polity_csv_row("AAA-1800-2025", name="Alpha", iso3="AAA", polygon_area_km2="12345.67")]
        matched, _, _ = self._setup_env(tmp_path, monkeypatch, matched_rows, polities)
        assert scc.main(["--snapshot", "--no-rematch"]) == 0

        # OldName stops matching, while Alpha gains extra rows so total grows from 2 -> 3
        pd.DataFrame([
            {"whep_code": "AAA-1800-2025", "country": "Alpha", "iso3c": "AAA"},
            {"whep_code": "AAA-1800-2025", "country": "Alpha", "iso3c": "AAA"},
            {"whep_code": "AAA-1800-2025", "country": "Alpha", "iso3c": "AAA"},
            {"whep_code": None, "country": "OldName", "iso3c": "AAA"},
        ]).to_parquet(matched, index=False)

        capsys.readouterr()
        assert scc.main(["--compare", "--no-rematch", "--skip-checks"]) == 1
        out = capsys.readouterr().out
        assert "now UNMATCHED" in out
        assert "'OldName'" in out

    def test_compare_zero_sum_partial_shift_passes_with_human_review_item(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ):
        matched_rows = [
            {"whep_code": "AAA-1800-2025", "country": "Alpha", "iso3c": "AAA"},
            {"whep_code": "AAA-1800-2025", "country": "Alpha", "iso3c": "AAA"},
            {"whep_code": "BBB-1800-2025", "country": "Beta", "iso3c": "BBB"},
        ]
        polities = [
            _polity_csv_row("AAA-1800-2025", name="Alpha", iso3="AAA", polygon_area_km2="12345.67"),
            _polity_csv_row("BBB-1800-2025", name="Beta", iso3="BBB", polygon_area_km2="67890.12"),
        ]
        matched, _, _ = self._setup_env(tmp_path, monkeypatch, matched_rows, polities)
        assert scc.main(["--snapshot", "--no-rematch"]) == 0

        pd.DataFrame([
            {"whep_code": "AAA-1800-2025", "country": "Alpha", "iso3c": "AAA"},
            {"whep_code": "BBB-1800-2025", "country": "Alpha", "iso3c": "AAA"},
            {"whep_code": "BBB-1800-2025", "country": "Beta", "iso3c": "BBB"},
        ]).to_parquet(matched, index=False)

        capsys.readouterr()
        assert scc.main(["--compare", "--no-rematch", "--skip-checks"]) == 0
        out = capsys.readouterr().out
        assert "2 polity/polities changed row count" in out
        assert "PASS: 0 blocking problem(s), 1 item(s) needing human confirmation" in out

    def test_placeholder_area_introduced_blocks_while_preexisting_only_warns(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ):
        matched_rows = [{"whep_code": "AAA-1800-2025", "country": "Alpha", "iso3c": "AAA"}]
        polities_before = [
            _polity_csv_row("AAA-1800-2025", name="Alpha", iso3="AAA", polygon_area_km2="12345.67"),
            _polity_csv_row("PRE-1800-2025", name="PreRound", iso3="PRE", polygon_area_km2="1000000"),
            _polity_csv_row("DEAD-1800-2025", name="Dead", iso3="DED", status="retired", polygon_area_km2="2000000"),
        ]
        _, _, poldb = self._setup_env(tmp_path, monkeypatch, matched_rows, polities_before)
        assert scc.main(["--snapshot", "--no-rematch"]) == 0

        # Mock follow-up scripts in section 6 to succeed cleanly
        monkeypatch.setattr(
            scc.subprocess,
            "run",
            lambda *a, **kw: SimpleNamespace(returncode=0, stdout="PASS\n", stderr=""),
        )

        # Pre-existing 1,000,000 placeholder only warns -> PASS
        capsys.readouterr()
        assert scc.main(["--compare", "--no-rematch"]) == 0
        out_warn = capsys.readouterr().out
        assert "WARN" in out_warn
        assert "pre-existing round area(s)" in out_warn

        # Introducing a NEW 100k or 10k multiple blocks -> FAIL
        polities_after = [
            _polity_csv_row("AAA-1800-2025", name="Alpha", iso3="AAA", polygon_area_km2="500000"),
            _polity_csv_row("PRE-1800-2025", name="PreRound", iso3="PRE", polygon_area_km2="1000000"),
            _polity_csv_row("SUS-1800-2025", name="Suspect", iso3="SUS", polygon_area_km2="40000"),
            _polity_csv_row("DEAD-1800-2025", name="Dead", iso3="DED", status="retired", polygon_area_km2="3000000"),
        ]
        _write_csv(poldb, list(bd.CSV_COLUMNS), polities_after)
        capsys.readouterr()
        assert scc.main(["--compare", "--no-rematch"]) == 1
        out_fail = capsys.readouterr().out
        assert "rounded placeholder" in out_fail
        assert "suspiciously round area(s)" in out_fail

    def test_placeholder_area_ignores_mixed_case_and_padded_dead_statuses(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ):
        matched_rows = [{"whep_code": "AAA-1800-2025", "country": "Alpha", "iso3c": "AAA"}]
        polities_before = [
            _polity_csv_row("AAA-1800-2025", name="Alpha", iso3="AAA", status="Reviewed", polygon_area_km2="12345.67"),
            _polity_csv_row("RET-1800-2025", name="DeadRet", iso3="RET", status="Retired", polygon_area_km2="2000000"),
            _polity_csv_row("SUP-1800-2025", name="DeadSup", iso3="SUP", status="  SUPERSEDED  ", polygon_area_km2="500000"),
            _polity_csv_row("MIX-1800-2025", name="DeadMix", iso3="MIX", status="Superseded", polygon_area_km2="40000"),
        ]
        _, _, poldb = self._setup_env(tmp_path, monkeypatch, matched_rows, polities_before)
        assert scc.main(["--snapshot", "--no-rematch"]) == 0

        monkeypatch.setattr(
            scc.subprocess,
            "run",
            lambda *a, **kw: SimpleNamespace(returncode=0, stdout="PASS\n", stderr=""),
        )

        # Mutate placeholder areas on mixed-case/padded dead rows -> must be ignored as dead
        polities_after = [
            _polity_csv_row("AAA-1800-2025", name="Alpha", iso3="AAA", status="Reviewed", polygon_area_km2="12345.67"),
            _polity_csv_row("RET-1800-2025", name="DeadRet", iso3="RET", status="Retired", polygon_area_km2="3000000"),
            _polity_csv_row("SUP-1800-2025", name="DeadSup", iso3="SUP", status="  SUPERSEDED  ", polygon_area_km2="600000"),
            _polity_csv_row("MIX-1800-2025", name="DeadMix", iso3="MIX", status="Superseded", polygon_area_km2="70000"),
        ]
        _write_csv(poldb, list(bd.CSV_COLUMNS), polities_after)
        capsys.readouterr()
        assert scc.main(["--compare", "--no-rematch"]) == 0
        out = capsys.readouterr().out
        assert "PASS: 0 blocking problem(s), 0 item(s)" in out
        for dead_code in ("RET-1800-2025", "SUP-1800-2025", "MIX-1800-2025"):
            assert dead_code not in out

        # A non-dead mixed-case status with a newly introduced round area MUST still block
        polities_after_live = [
            _polity_csv_row("AAA-1800-2025", name="Alpha", iso3="AAA", status="Reviewed", polygon_area_km2="500000"),
            _polity_csv_row("RET-1800-2025", name="DeadRet", iso3="RET", status="Retired", polygon_area_km2="3000000"),
        ]
        _write_csv(poldb, list(bd.CSV_COLUMNS), polities_after_live)
        capsys.readouterr()
        assert scc.main(["--compare", "--no-rematch"]) == 1
        assert "rounded placeholder" in capsys.readouterr().out

    def test_followup_script_failure_propagates_as_blocking_failure(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ):
        matched_rows = [{"whep_code": "AAA-1800-2025", "country": "Alpha", "iso3c": "AAA"}]
        polities = [_polity_csv_row("AAA-1800-2025", name="Alpha", iso3="AAA", polygon_area_km2="12345.67")]
        self._setup_env(tmp_path, monkeypatch, matched_rows, polities)
        assert scc.main(["--snapshot", "--no-rematch"]) == 0

        def fake_run(cmd, **kw):
            if "audit_family_shadowing.py" in " ".join(cmd):
                return SimpleNamespace(returncode=1, stdout="FAIL shadow\n", stderr="")
            return SimpleNamespace(returncode=0, stdout="PASS\n", stderr="")

        monkeypatch.setattr(scc.subprocess, "run", fake_run)
        capsys.readouterr()
        assert scc.main(["--compare", "--no-rematch"]) == 1
        assert "audit_family_shadowing.py exited 1" in capsys.readouterr().out

    def test_missing_snapshot_corrupt_json_and_missing_keys_fail_loudly(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ):
        matched_rows = [{"whep_code": "AAA-1800-2025", "country": "Alpha", "iso3c": "AAA"}]
        polities = [_polity_csv_row("AAA-1800-2025", name="Alpha", iso3="AAA")]
        _, snap_path, _ = self._setup_env(tmp_path, monkeypatch, matched_rows, polities)

        # Missing snapshot
        assert scc.main(["--compare", "--no-rematch", "--skip-checks"]) == 1
        assert "no snapshot" in capsys.readouterr().err

        # Non-dict JSON
        snap_path.write_text("[]", encoding="utf-8")
        assert scc.main(["--compare", "--no-rematch", "--skip-checks"]) == 1
        assert "malformed snapshot" in capsys.readouterr().err

        # Missing required key
        snap_path.write_text('{"matched_rows": 1, "per_polity": {}}', encoding="utf-8")
        assert scc.main(["--compare", "--no-rematch", "--skip-checks"]) == 1
        assert "missing required keys" in capsys.readouterr().err

    def test_missing_matched_parquet_or_poldb_aborts_cleanly(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr(scc, "REPO", str(tmp_path))
        monkeypatch.setattr(scc, "MATCHED", str(tmp_path / "missing.parquet"))
        monkeypatch.setattr(scc, "SNAPSHOT", str(tmp_path / "snap.json"))
        monkeypatch.setattr(scc, "POLDB", str(tmp_path / "missing.csv"))

        with pytest.raises(SystemExit, match="does not exist"):
            scc.main(["--snapshot", "--no-rematch"])

        # Present parquet but missing POLDB
        matched = tmp_path / "matched.parquet"
        pd.DataFrame([{"whep_code": "A", "country": "A", "iso3c": "AAA"}]).to_parquet(matched, index=False)
        monkeypatch.setattr(scc, "MATCHED", str(matched))
        with pytest.raises(SystemExit, match="does not exist"):
            scc.main(["--snapshot", "--no-rematch"])

    def test_snapshot_sanitizes_nonfinite_and_blank_areas_in_strict_json(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        matched_rows = [{"whep_code": "A-1800-2025", "country": "A", "iso3c": "AAA"}]
        polities = [
            _polity_csv_row("A-1800-2025", polygon_area_km2=""),
            _polity_csv_row("B-1800-2025", polygon_area_km2="inf"),
            _polity_csv_row("C-1800-2025", polygon_area_km2="nan"),
            _polity_csv_row("D-1800-2025", polygon_area_km2="1234.5"),
        ]
        _, snap_path, _ = self._setup_env(tmp_path, monkeypatch, matched_rows, polities)
        assert scc.main(["--snapshot", "--no-rematch"]) == 0
        snap = json.loads(snap_path.read_text(encoding="utf-8"))
        assert snap["areas"]["A-1800-2025"] is None
        assert snap["areas"]["B-1800-2025"] is None
        assert snap["areas"]["C-1800-2025"] is None
        assert snap["areas"]["D-1800-2025"] == pytest.approx(1234.5)


# ===========================================================================
# 5. scripts/crosscheck_matchers.py — Cross-matcher agreement invariants
# ===========================================================================


class TestCrosscheckMatchersInvariants:
    @staticmethod
    def _setup_synthetic_matcher_repo(
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        polities: list[dict],
        aliases: list[dict],
        published: list[dict],
        pre1961: list[dict],
    ) -> dict[str, Path]:
        pol_path = _write_csv(tmp_path / "data/final/polities_database.csv", list(bd.CSV_COLUMNS), polities)
        alias_cols = ["source_label", "source", "year_start", "year_end", "polity_code", "common_name", "confidence", "observed_rows", "disposition", "indicator"]
        alias_path = _write_csv(tmp_path / "state/applied_aliases.csv", alias_cols, aliases)
        pub_cols = ["area_code", "year_start", "year_end", "polity_code", "source_label", "iso3", "match_route", "confidence", "rows_observed"]
        pub_path = _write_csv(tmp_path / "data/final/faostat_area_polity_map.csv", pub_cols, published)
        pre_cols = ["country", "polity_name", "iso3c", "year_start", "year_end", "polity_code"]
        pre_path = _write_csv(tmp_path / "state/r_crosswalk.csv", pre_cols, pre1961)

        # Three dead-status declarer files
        for rel in cm.DEAD_STATUS_DECLARERS:
            _write_text(tmp_path / rel, 'DEAD = ("retired", "superseded")\n')

        monkeypatch.setattr(cm, "REPO", str(tmp_path))
        monkeypatch.setattr(cm, "POLITIES", str(pol_path))
        monkeypatch.setattr(cm, "ALIASES", str(alias_path))
        monkeypatch.setattr(cm, "PUBLISHED", str(pub_path))
        monkeypatch.setattr(cm, "PRE1961", str(pre_path))
        monkeypatch.setattr(cm, "BASELINE_DIFFERENT", frozenset())
        monkeypatch.setattr(cm, "BASELINE_UNRESOLVED", frozenset())
        monkeypatch.setattr(cm, "BASELINE_PRE1961_DIFFERENT", frozenset())
        monkeypatch.setattr(cm, "BASELINE_PRE1961_UNRESOLVED", frozenset())
        monkeypatch.setattr(cm, "FIXTURE", ())
        monkeypatch.setattr(cm, "QUALIFIED_LABEL_YEARS", ())
        return {"pol": pol_path, "alias": alias_path, "pub": pub_path, "pre": pre_path}

    def test_expand_years_ranges_single_and_malformed_specs(self):
        assert cm.expand_years("1937") == [1937]
        assert cm.expand_years("1947-1947") == [1947]
        assert cm.expand_years("1934-1936 1939 1941-1942") == [1934, 1935, 1936, 1939, 1941, 1942]
        for bad in ("", "   ", "1950-1940", "-1950", "1950-", "abc"):
            with pytest.raises(ValueError):
                cm.expand_years(bad)

    def test_strip_hash_comments_preserves_quoted_hashes_and_escapes(self):
        src = (
            'a = "retired # not comment" # trailing comment\n'
            "b = 'superseded \\' # still string' # real comment\n"
            '# "retired" "superseded"\n'
        )
        stripped = cm._strip_hash_comments(src)
        assert '"retired # not comment"' in stripped
        assert "'superseded \\' # still string'" in stripped
        assert "trailing comment" not in stripped
        assert "real comment" not in stripped
        assert stripped.split("\n")[2] == ""
        assert '"retired" "superseded"' not in stripped

    def test_check_dead_status_declared_all_pass_and_missing_or_commented_fail(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr(cm, "REPO", str(tmp_path))
        for rel in cm.DEAD_STATUS_DECLARERS:
            _write_text(tmp_path / rel, 'DEAD = ("retired", "superseded")\n')
        assert cm.check_dead_status_declared() == []

        # Commenting out "superseded" in one file must fail
        first = tmp_path / cm.DEAD_STATUS_DECLARERS[0]
        _write_text(first, 'DEAD = ("retired",)  # "superseded"\n')
        probs = cm.check_dead_status_declared()
        assert len(probs) == 1 and "superseded" in probs[0]

        # Deleting one file must fail
        first.unlink()
        probs2 = cm.check_dead_status_declared()
        assert len(probs2) == 1 and "missing" in probs2[0]

    def test_check_pre1961_probes_boundary_years_not_only_midpoint(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        import matchlib

        pols = [
            _polity_csv_row("AAA-1800-1950", start=1800, end=1950, name="Alpha", iso3="AAA"),
            _polity_csv_row("AAA-1950-2025", start=1950, end=2025, name="Alpha", iso3="AAA"),
        ]
        paths = self._setup_synthetic_matcher_repo(
            tmp_path, monkeypatch, pols, [], [],
            [{"country": "Alpha", "polity_name": "Alpha", "iso3c": "AAA", "year_start": "1900", "year_end": "1950", "polity_code": "AAA-1800-1950"}],
        )
        full = matchlib.Matcher(str(paths["pol"]), applied_aliases_csv=str(paths["alias"]), verbose=False)
        probes, agree, diff, unres, probs = cm.check_pre1961(full, set(), {"AAA-1800-1950", "AAA-1950-2025"})
        assert probs == []
        assert unres == {}
        # Probed {1900, 1925, 1950}: 1900 and 1925 agree, boundary year 1950 disagrees (exclusive end!)
        assert probes == 3
        assert agree == 2
        assert ("Alpha", "AAA", 1950) in diff

    def test_check_pre1961_missing_or_empty_crosswalk_reports_problem(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr(cm, "REPO", str(tmp_path))
        missing = tmp_path / "missing.csv"
        monkeypatch.setattr(cm, "PRE1961", str(missing))
        _, _, _, _, probs = cm.check_pre1961(None, set(), set())
        assert len(probs) == 1 and "missing" in probs[0]

        _write_csv(missing, ["country", "polity_name", "iso3c", "year_start", "year_end", "polity_code"], [])
        _, _, _, _, probs2 = cm.check_pre1961(None, set(), set())
        assert len(probs2) == 1 and "empty" in probs2[0]

    def test_check_pre1961_catches_orphan_dead_and_inverted_years(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        import matchlib

        pols = [
            _polity_csv_row("AAA-1800-2025", name="Alpha", iso3="AAA"),
            _polity_csv_row("OLD-1800-2025", name="Old", iso3="OLD", status="retired"),
        ]
        pre = [
            {"country": "Ghost", "polity_name": "Ghost", "iso3c": "GHO", "year_start": "1900", "year_end": "1910", "polity_code": "GHO-1900-1910"},
            {"country": "Old", "polity_name": "Old", "iso3c": "OLD", "year_start": "1900", "year_end": "1910", "polity_code": "OLD-1800-2025"},
            {"country": "Alpha", "polity_name": "Alpha", "iso3c": "AAA", "year_start": "1950", "year_end": "1940", "polity_code": "AAA-1800-2025"},
        ]
        paths = self._setup_synthetic_matcher_repo(tmp_path, monkeypatch, pols, [], [], pre)
        full = matchlib.Matcher(str(paths["pol"]), applied_aliases_csv=str(paths["alias"]), verbose=False)
        _, _, _, _, probs = cm.check_pre1961(full, {"OLD-1800-2025"}, {"AAA-1800-2025", "OLD-1800-2025"})
        assert len(probs) == 3
        joined = "\n".join(probs)
        assert "not in the database" in joined
        assert "wiki_status is dead" in joined
        assert "inverted year_start > year_end" in joined

    def test_main_end_to_end_clean_agreement_exits_zero(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ):
        pols = [_polity_csv_row("AAA-1800-2025", start=1800, end=2025, name="Alpha", iso3="AAA")]
        aliases = [
            {"source_label": "alpha (former)", "source": "whep-normalize", "year_start": "1920", "year_end": "1922",
             "polity_code": "AAA-1800-2025", "common_name": "Alpha", "confidence": "high", "observed_rows": "5", "disposition": "", "indicator": ""},
        ]
        published = [
            {"area_code": "10", "year_start": "1961", "year_end": "2020", "polity_code": "AAA-1800-2025",
             "source_label": "Alpha", "iso3": "AAA", "match_route": "iso-equal", "confidence": "high", "rows_observed": "100"},
        ]
        pre = [
            {"country": "Alpha", "polity_name": "Alpha", "iso3c": "AAA", "year_start": "1900", "year_end": "1950", "polity_code": "AAA-1800-2025"},
        ]
        self._setup_synthetic_matcher_repo(tmp_path, monkeypatch, pols, aliases, published, pre)
        monkeypatch.setattr(cm, "FIXTURE", (("Alpha", "AAA", "faostat", 1980, "AAA-1800-2025"),))
        monkeypatch.setattr(cm, "QUALIFIED_LABEL_YEARS", (("alpha (former)", "AAA-1800-2025", "1920-1922"),))

        assert cm.main() == 0
        assert "PASS: agreement matches the baseline exactly" in capsys.readouterr().out

    def test_main_bidirectional_baselines_catch_new_and_stale_divergences(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ):
        pols = [
            _polity_csv_row("AAA-1800-1980", start=1800, end=1980, name="Alpha", iso3="AAA"),
            _polity_csv_row("AAA-1980-2025", start=1980, end=2025, name="Alpha", iso3="AAA"),
        ]
        published = [
            # Claims 1980 belongs to AAA-1800-1980, but matchlib hands 1980 to AAA-1980-2025
            {"area_code": "10", "year_start": "1961", "year_end": "1980", "polity_code": "AAA-1800-1980",
             "source_label": "Alpha", "iso3": "AAA", "match_route": "iso-equal", "confidence": "high", "rows_observed": "10"},
        ]
        pre = [
            {"country": "Alpha", "polity_name": "Alpha", "iso3c": "AAA", "year_start": "1900", "year_end": "1950", "polity_code": "AAA-1800-1980"},
        ]
        self._setup_synthetic_matcher_repo(tmp_path, monkeypatch, pols, [], published, pre)

        # Unbaselined disagreement at (10, 1980) -> fails
        assert cm.main() == 1
        assert "NEW disagreement at area 10, year 1980" in capsys.readouterr().out

        # Baselining (10, 1980) makes it pass
        monkeypatch.setattr(cm, "BASELINE_DIFFERENT", frozenset({(10, 1980)}))
        assert cm.main() == 0

        # Adding a stale baseline entry (10, 1961) fails bidirectionally
        monkeypatch.setattr(cm, "BASELINE_DIFFERENT", frozenset({(10, 1980), (10, 1961)}))
        capsys.readouterr()
        assert cm.main() == 1
        assert "remove it from the baseline" in capsys.readouterr().out

    def test_main_catches_fixture_mismatch_and_dead_published_target(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ):
        pols = [
            _polity_csv_row("AAA-1800-2025", start=1800, end=2025, name="Alpha", iso3="AAA"),
            _polity_csv_row("DEAD-1800-2025", start=1800, end=2025, name="Dead", iso3="DED", status="superseded"),
        ]
        published = [
            {"area_code": "99", "year_start": "1961", "year_end": "2000", "polity_code": "DEAD-1800-2025",
             "source_label": "Dead", "iso3": "DED", "match_route": "iso-equal", "confidence": "high", "rows_observed": "1"},
        ]
        pre = [
            {"country": "Alpha", "polity_name": "Alpha", "iso3c": "AAA", "year_start": "1900", "year_end": "1950", "polity_code": "AAA-1800-2025"},
        ]
        self._setup_synthetic_matcher_repo(tmp_path, monkeypatch, pols, [], published, pre)
        monkeypatch.setattr(cm, "FIXTURE", (("Alpha", "AAA", "faostat", 1980, "WRONG-1800-2025"),))

        assert cm.main() == 1
        out = capsys.readouterr().out
        assert "wiki_status is dead" in out
        assert "expected WRONG-1800-2025" in out


# ===========================================================================
# 6. scripts/build_database.py — Full builder, geometry & check invariants
# ===========================================================================


class TestBuildDatabaseInvariants:
    @staticmethod
    def _make_source_gpkg(path: Path, features: list[tuple[dict, object]]) -> Path:
        return _write_ogr_gpkg(
            path,
            "src",
            [
                ("fid_code", ogr.OFTInteger),
                ("syear", ogr.OFTInteger),
                ("eyear", ogr.OFTInteger),
                ("sdate", ogr.OFTString),
                ("edate", ogr.OFTString),
            ],
            features,
        )

    def test_full_build_roundtrip_check_parity_and_byte_identical_rebuild(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        src_rel = "data/geodata/test_src.gpkg"
        self._make_source_gpkg(
            tmp_path / src_rel,
            [
                ({"fid_code": 1, "syear": 1800, "eyear": 2025, "sdate": "1800/01/01", "edate": "2025/12/31"}, _rect_poly(0, 40, 2, 42)),
                ({"fid_code": 2, "syear": 1800, "eyear": 2025, "sdate": "1800/01/01", "edate": "2025/12/31"}, _rect_poly(5, 40, 7, 42)),
            ],
        )
        pages = [
            ("bbb-1800-2025.md", {
                "polity_code": "BBB-1800-2025", "polity_name": "Beta", "start_year": 1800, "end_year": 2025,
                "type": "national", "iso3": "BBB", "continent": "Europe", "status": "reviewed",
                "polygon_source": "src-test", "polygon_feature_id": 2, "polygon_feature_year": 1900,
                "polygon_status": "assigned", "stated_area_km2": "35000",
            }),
            ("aaa-1800-2025.md", {
                "polity_code": "AAA-1800-2025", "polity_name": "Alpha", "start_year": 1800, "end_year": 2025,
                "type": "national", "iso3": "AAA", "continent": "Europe", "status": "reviewed",
                "polygon_source": "src-test", "polygon_feature_id": 1, "polygon_feature_year": 1900,
                "polygon_status": "assigned",
            }),
            ("ccc-1800-2025.md", {
                "polity_code": "CCC-1800-2025", "polity_name": "Unassigned", "start_year": 1800, "end_year": 2025,
                "type": "territory", "iso3": "NA", "continent": "Europe", "status": "draft",
                "polygon_status": "unassigned",
            }),
        ]
        sources_cfg = {
            "src-test": {
                "file": src_rel, "id_column": "fid_code", "id_type": "int",
                "temporal": {"start_column": "syear", "end_column": "eyear", "match_year": "within"},
            }
        }
        _, out_dir, _ = _setup_synthetic_build_workspace(tmp_path, monkeypatch, pages, sources_cfg)

        assert bd.main(["--simplify-tolerance", "0"]) == 0
        csv1 = (out_dir / "polities_database.csv").read_bytes()
        gpkg1 = (out_dir / "polities_database.gpkg").read_bytes()

        # Check mode passes right after full build
        assert bd.main(["--check"]) == 0

        # Second build is byte-identical for both CSV and GPKG (fixed timestamp + deterministic order)
        assert bd.main(["--simplify-tolerance", "0"]) == 0
        assert (out_dir / "polities_database.csv").read_bytes() == csv1
        assert (out_dir / "polities_database.gpkg").read_bytes() == gpkg1

    def test_csv_row_order_deterministic_by_sorted_filename_and_schema_exact(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        pages = [
            ("zzz-1900-2025.md", {"polity_code": "ZZZ-1900-2025", "polity_name": "Zed", "start_year": 1900, "end_year": 2025, "type": "national", "status": "draft", "polygon_status": "unassigned"}),
            ("aaa-1900-2025.md", {"polity_code": "AAA-1900-2025", "polity_name": "Alpha", "start_year": 1900, "end_year": 2025, "type": "national", "status": "draft", "polygon_status": "unassigned"}),
            ("mmm-1900-2025.md", {"polity_code": "MMM-1900-2025", "polity_name": "Mid", "start_year": 1900, "end_year": 2025, "type": "national", "status": "draft", "polygon_status": "unassigned"}),
        ]
        _, out_dir, _ = _setup_synthetic_build_workspace(tmp_path, monkeypatch, pages, {})
        assert bd.main(["--simplify-tolerance", "0"]) == 0

        with (out_dir / "polities_database.csv").open(encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            assert list(reader.fieldnames) == bd.CSV_COLUMNS
            codes = [r["polity_code"] for r in reader]
        assert codes == ["AAA-1900-2025", "MMM-1900-2025", "ZZZ-1900-2025"]

        ds = ogr.Open(str(out_dir / "polities_database.gpkg"))
        lyr = ds.GetLayer(0)
        gpkg_fields = [lyr.GetLayerDefn().GetFieldDefn(i).GetName() for i in range(lyr.GetLayerDefn().GetFieldCount())]
        ds = None
        assert gpkg_fields == bd.CSV_COLUMNS + [bd.COMPUTED_AREA_FIELD]

    def test_geodesic_area_orientation_invariance_holes_and_multipolygon(self):
        ccw = Polygon([(0, 0), (2, 0), (2, 2), (0, 2), (0, 0)])
        cw = Polygon([(0, 0), (0, 2), (2, 2), (2, 0), (0, 0)])
        a_ccw = bd.geodesic_area_km2(_ogr_poly(ccw))
        a_cw = bd.geodesic_area_km2(_ogr_poly(cw))
        assert a_ccw == a_cw and a_ccw > 0

        hole = Polygon([(0, 0), (2, 0), (2, 2), (0, 2), (0, 0)], [[(0.5, 0.5), (0.5, 1.5), (1.5, 1.5), (1.5, 0.5), (0.5, 0.5)]])
        inner = Polygon([(0.5, 0.5), (1.5, 0.5), (1.5, 1.5), (0.5, 1.5), (0.5, 0.5)])
        assert bd.geodesic_area_km2(_ogr_poly(hole)) == pytest.approx(
            a_ccw - bd.geodesic_area_km2(_ogr_poly(inner)), abs=0.02
        )

        mp = MultiPolygon([_rect_poly(0, 0, 1, 1), _rect_poly(2, 0, 3, 1)])
        assert bd.geodesic_area_km2(_ogr_poly(mp)) == pytest.approx(
            2.0 * bd.geodesic_area_km2(_ogr_poly(_rect_poly(0, 0, 1, 1))), abs=0.02
        )
        assert bd.geodesic_area_km2(None) is None
        assert bd.geodesic_area_km2(ogr.Geometry(ogr.wkbPolygon)) is None
        assert bd.format_geodesic_area(None) == ""
        assert bd.format_geodesic_area(123.4) == "123.40"

    def test_flatten_row_normalizes_na_lists_dates_and_stated_area_precedence(self):
        row = bd.flatten_row({
            "polity_code": "AAA-1900-1950",
            "iso3": "NA",
            "cow": " NA ",
            "predecessor": ["P1-1800-1900", "P2-1800-1900"],
            "polygon_feature_date": datetime.date(1919, 9, 10),
            "polygon_area_km2": 50000,
            "polygon_area_source": "source-stated",
        })
        assert row["iso3_code"] == ""
        assert row["cow_code"] == ""
        assert row["predecessor"] == "P1-1800-1900; P2-1800-1900"
        assert row["polygon_feature_date"] == "1919-09-10"
        assert row["stated_area_km2"] == 50000

        # Explicit stated_area_km2 overrides legacy polygon_area_km2
        row_explicit = bd.flatten_row({
            "polity_code": "BBB-1900-1950",
            "polygon_area_km2": 50000,
            "polygon_area_source": "source-stated",
            "stated_area_km2": 48000,
        })
        assert row_explicit["stated_area_km2"] == "48000"

        # Non-independent sources (measured-from-polygon, unrecorded) never populate stated_area_km2
        for non_indep in ("measured-from-polygon", "unrecorded"):
            r = bd.flatten_row({
                "polity_code": "CCC-1900-1950",
                "polygon_area_km2": 12345,
                "polygon_area_source": non_indep,
            })
            assert r["stated_area_km2"] == ""

    def test_source_reader_temporal_policies_and_feature_date_disambiguation(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        src_rel = "data/geodata/temporal.gpkg"
        self._make_source_gpkg(
            tmp_path / src_rel,
            [
                # Three intra-year steps in 1919
                ({"fid_code": 7, "syear": 1919, "eyear": 1919, "sdate": "1919/01/01", "edate": "1919/04/30"}, _rect_poly(0, 0, 1, 1)),
                ({"fid_code": 7, "syear": 1919, "eyear": 1919, "sdate": "1919/05/01", "edate": "1919/09/30"}, _rect_poly(0, 0, 2, 2)),
                ({"fid_code": 7, "syear": 1919, "eyear": 1925, "sdate": "1919/10/01", "edate": "1925/12/31"}, _rect_poly(0, 0, 3, 3)),
            ],
        )
        monkeypatch.setattr(bd, "REPO_ROOT", tmp_path)
        cfg = {
            "within_src": {
                "file": src_rel, "id_column": "fid_code", "id_type": "int",
                "temporal": {
                    "start_column": "syear", "end_column": "eyear", "match_year": "within",
                    "start_date_column": "sdate", "end_date_column": "edate",
                },
            },
            "exact_src": {
                "file": src_rel, "id_column": "fid_code", "id_type": "int",
                "temporal": {"start_column": "syear", "end_column": "eyear", "match_year": "exact_start"},
            },
            "bad_policy": {
                "file": src_rel, "id_column": "fid_code", "id_type": "int",
                "temporal": {"start_column": "syear", "end_column": "eyear", "match_year": "bogus"},
            },
        }
        reader = bd.SourceReader(cfg)
        # Disambiguated by date -> picks the 2x2 middle step
        feat_mid = reader.find_feature("within_src", 7, 1919, feature_date="1919-07-15")
        assert feat_mid is not None and feat_mid.GetGeometryRef().GetArea() == pytest.approx(4.0)
        # Late date -> picks the 3x3 third step
        feat_late = reader.find_feature("within_src", 7, 1919, feature_date=datetime.date(1919, 11, 1))
        assert feat_late is not None and feat_late.GetGeometryRef().GetArea() == pytest.approx(9.0)
        # exact_start fails for 1920 (start is 1919) and matches for 1919
        assert reader.find_feature("exact_src", 7, 1920) is None
        assert reader.find_feature("exact_src", 7, 1919) is not None
        # Unknown policy raises ValueError
        with pytest.raises(ValueError, match="unknown match_year policy"):
            reader.find_feature("bad_policy", 7, 1919)

    def test_densify_runs_after_simplification_so_parallel_border_stays_accurate(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        _install_deterministic_simplifier(monkeypatch)
        # Rectangle along 49N with 50 collinear intermediate points that DP deletes
        xs = np.linspace(-123.0, -95.4, 51)
        ring = (
            [(float(x), 42.0) for x in xs]
            + [(float(x), 49.0) for x in reversed(xs)]
            + [(-123.0, 42.0)]
        )
        src_rel = "data/geodata/parallel.gpkg"
        self._make_source_gpkg(
            tmp_path / src_rel,
            [({"fid_code": 1, "syear": 1800, "eyear": 2025, "sdate": "", "edate": ""}, Polygon(ring))],
        )
        pages = [
            ("par-1800-2025.md", {
                "polity_code": "PAR-1800-2025", "polity_name": "Parallel", "start_year": 1800, "end_year": 2025,
                "type": "national", "iso3": "PAR", "continent": "North America", "status": "reviewed",
                "polygon_source": "par", "polygon_feature_id": 1, "polygon_feature_year": 1900,
                "polygon_status": "assigned",
            }),
        ]
        cfg = {"par": {"file": src_rel, "id_column": "fid_code", "id_type": "int"}}
        _, out_dir, _ = _setup_synthetic_build_workspace(tmp_path, monkeypatch, pages, cfg)

        assert bd.main(["--simplify-tolerance", "0.01", "--densify-tolerance", "0.001"]) == 0
        gdf = gpd.read_file(out_dir / "polities_database.gpkg")
        geom = gdf.geometry.iloc[0]
        # Every edge of the published geometry must have spherical deviation <= 0.001 deg
        for poly in geom.geoms:
            devs = se.path_deviations_deg(np.asarray(poly.exterior.coords), samples=65)
            assert float(devs.max()) <= 0.001

    def test_simplify_if_cheap_ladder_steps_down_or_keeps_micro_polygon_unsimplified(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        _install_deterministic_simplifier(monkeypatch)
        # Tiny 0.005 deg square (~0.5 km) that collapses or loses >2% at 0.01 deg
        angles = np.linspace(0, 2 * math.pi, 33)
        tiny = Polygon([(10.0 + 0.003 * math.cos(a), 45.0 + 0.003 * math.sin(a)) for a in angles])
        og = _ogr_poly(tiny)
        stats = {"done": 0, "kept": [], "reduced": [], "s2_refined": [], "s2_unresolved": [], "s2_unsimplified": []}
        out = bd._simplify_if_cheap(og, 0.01, "TINY-1800-2025", stats, s2_check=None)
        area_loss = abs(og.GetArea() - out.GetArea()) / og.GetArea()
        assert area_loss <= bd.SIMPLIFY_MAX_AREA_CHANGE
        assert stats["reduced"] or stats["kept"]

    def test_simplify_if_cheap_s2_refinement_and_unsimplified_fallback(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        _install_deterministic_simplifier(monkeypatch)
        poly = _ogr_poly(_rect_poly(0.0, 0.0, 4.0, 4.0))

        # Case 1: reject first step (x1.0), accept half-step (x0.5)
        calls = {"n": 0}

        def accept_second(_wkb: bytes) -> bool:
            calls["n"] += 1
            return calls["n"] >= 2

        stats1 = {"done": 0, "kept": [], "reduced": [], "s2_refined": [], "s2_unresolved": [], "s2_unsimplified": []}
        bd._simplify_if_cheap(poly, 0.01, "R1-1800-2025", stats1, s2_check=accept_second)
        assert stats1["s2_refined"] == [("R1-1800-2025", 1.0)]
        assert any(code == "R1-1800-2025" and factor == 0.5 for code, factor, _ in stats1["reduced"])

        # Case 2: reject all simplified steps, accept original -> publishes unsimplified
        orig_wkb = bytes(poly.ExportToWkb())
        stats2 = {"done": 0, "kept": [], "reduced": [], "s2_refined": [], "s2_unresolved": [], "s2_unsimplified": []}
        # Force simplify to return a slightly shifted copy so orig_wkb differs from simplified
        monkeypatch.setattr(
            bd, "_TOPOLOGY_SIMPLIFIER",
            lambda g, tol: _ogr_poly(_rect_poly(0.0, 0.0, 4.0 - 1e-6, 4.0)),
        )
        res2 = bd._simplify_if_cheap(poly, 0.01, "R2-1800-2025", stats2, s2_check=lambda w: w == orig_wkb)
        assert len(stats2["s2_unsimplified"]) == 1
        assert bytes(res2.ExportToWkb()) == orig_wkb

        # Case 3: reject even original -> s2_unresolved
        stats3 = {"done": 0, "kept": [], "reduced": [], "s2_refined": [], "s2_unresolved": [], "s2_unsimplified": []}
        bd._simplify_if_cheap(poly, 0.01, "R3-1800-2025", stats3, s2_check=lambda _w: False)
        assert len(stats3["s2_unresolved"]) == 1

    def test_repair_if_free_repairs_tiny_defect_and_skips_large_area_cost(self):
        # Tiny self-crossing corner (<0.1% area cost) -> repaired
        tiny_invalid = Polygon([
            (0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0),
            (0.0, 0.02), (0.02, 0.0), (0.0, 0.0),
        ])
        og_tiny = _ogr_poly(tiny_invalid)
        assert not og_tiny.IsValid()
        rep1 = {"repaired": [], "skipped": [], "failed": []}
        fixed1 = bd._repair_if_free(og_tiny, "TINY-1800-2025", rep1)
        assert fixed1.IsValid()
        assert "TINY-1800-2025" in rep1["repaired"]

        # Large self-overlap (~12.5% area cost, far above 0.5%) -> skipped, original preserved
        big_fold = Polygon([
            (0.0, 0.0), (3.0, 0.0), (3.0, 3.0), (1.0, 3.0),
            (1.0, 1.0), (2.0, 1.0), (2.0, 2.0), (0.0, 2.0), (0.0, 0.0),
        ])
        og_big = _ogr_poly(big_fold)
        assert not og_big.IsValid()
        rep2 = {"repaired": [], "skipped": [], "failed": []}
        out_big = bd._repair_if_free(og_big, "BIG-1800-2025", rep2)
        assert out_big is og_big
        assert any(code == "BIG-1800-2025" for code, _ in rep2["skipped"])

    def test_allow_fewer_geometries_guard_refuses_preserves_gpkg_and_override_allows(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        src_a = "data/geodata/a.gpkg"
        src_b = "data/geodata/b.gpkg"
        self._make_source_gpkg(tmp_path / src_a, [({"fid_code": 1, "syear": 1800, "eyear": 2025, "sdate": "", "edate": ""}, _rect_poly(0, 0, 2, 2))])
        self._make_source_gpkg(tmp_path / src_b, [({"fid_code": 1, "syear": 1800, "eyear": 2025, "sdate": "", "edate": ""}, _rect_poly(5, 0, 7, 2))])
        pages = [
            ("aaa-1800-2025.md", {"polity_code": "AAA-1800-2025", "polity_name": "Alpha", "start_year": 1800, "end_year": 2025, "type": "national", "status": "reviewed", "polygon_source": "sa", "polygon_feature_id": 1, "polygon_status": "assigned"}),
            ("bbb-1800-2025.md", {"polity_code": "BBB-1800-2025", "polity_name": "Beta", "start_year": 1800, "end_year": 2025, "type": "national", "status": "reviewed", "polygon_source": "sb", "polygon_feature_id": 1, "polygon_status": "assigned"}),
        ]
        cfg = {
            "sa": {"file": src_a, "id_column": "fid_code", "id_type": "int"},
            "sb": {"file": src_b, "id_column": "fid_code", "id_type": "int"},
        }
        _, out_dir, _ = _setup_synthetic_build_workspace(tmp_path, monkeypatch, pages, cfg)
        assert bd.main(["--simplify-tolerance", "0"]) == 0
        gpkg = out_dir / "polities_database.gpkg"
        assert bd.existing_geometry_count(gpkg) == 2

        # Delete source B -> rebuild without --allow-fewer-geometries refuses & preserves both geoms
        (tmp_path / src_b).unlink()
        with pytest.raises(SystemExit, match="REFUSING to write"):
            bd.main(["--simplify-tolerance", "0"])
        assert bd.existing_geometry_count(gpkg) == 2

        # With --allow-fewer-geometries -> succeeds and writes 1 geometry
        assert bd.main(["--simplify-tolerance", "0", "--allow-fewer-geometries"]) == 0
        assert bd.existing_geometry_count(gpkg) == 1

    def test_sync_attributes_updates_metadata_in_place_without_touching_geometry_wkb(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        src_rel = "data/geodata/s.gpkg"
        self._make_source_gpkg(tmp_path / src_rel, [({"fid_code": 1, "syear": 1800, "eyear": 2025, "sdate": "", "edate": ""}, _rect_poly(0, 0, 2, 2))])
        pages = [
            ("aaa-1800-2025.md", {
                "polity_code": "AAA-1800-2025", "polity_name": "Alpha Old", "start_year": 1800, "end_year": 2025,
                "type": "national", "iso3": "AAA", "continent": "Europe", "status": "draft",
                "polygon_source": "sa", "polygon_feature_id": 1, "polygon_status": "assigned",
            }),
        ]
        wiki_dir, out_dir, _ = _setup_synthetic_build_workspace(
            tmp_path, monkeypatch, pages, {"sa": {"file": src_rel, "id_column": "fid_code", "id_type": "int"}}
        )
        assert bd.main(["--simplify-tolerance", "0"]) == 0
        gpkg = out_dir / "polities_database.gpkg"
        wkb_before = bytes(gpd.read_file(gpkg).geometry.iloc[0].wkb)

        # Update wiki frontmatter name & status, delete source to prove --sync-attributes needs no sources
        (tmp_path / src_rel).unlink()
        _write_wiki_page(
            wiki_dir / "aaa-1800-2025.md",
            {
                "polity_code": "AAA-1800-2025", "polity_name": "Alpha Renamed", "start_year": 1800, "end_year": 2025,
                "type": "national", "iso3": "AAA", "continent": "Europe", "status": "reviewed",
                "polygon_source": "sa", "polygon_feature_id": 1, "polygon_status": "assigned",
            },
        )
        assert bd.main(["--sync-attributes"]) == 0
        gdf = gpd.read_file(gpkg)
        assert gdf["polity_name"].iloc[0] == "Alpha Renamed"
        assert gdf["wiki_status"].iloc[0] == "reviewed"
        assert bytes(gdf.geometry.iloc[0].wkb) == wkb_before
        assert bd.main(["--check"]) == 0

    def test_check_enforces_polygon_status_polity_type_and_area_source_vocabularies(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ):
        def _build_and_mutate(mutated_fm: dict) -> tuple[int, str]:
            base = {
                "polity_code": "AAA-1800-2025", "polity_name": "Alpha", "start_year": 1800, "end_year": 2025,
                "type": "national", "iso3": "AAA", "continent": "Europe", "status": "reviewed",
                "polygon_status": "unassigned",
            }
            sub = tmp_path / f"case_{len(mutated_fm)}_{abs(hash(str(sorted(mutated_fm.items()))))}"
            wiki_dir, _, _ = _setup_synthetic_build_workspace(sub, monkeypatch, [("aaa.md", base)], {})
            assert bd.main(["--simplify-tolerance", "0"]) == 0
            fm = dict(base)
            fm.update(mutated_fm)
            _write_wiki_page(wiki_dir / "aaa.md", fm)
            capsys.readouterr()
            rc = bd.main(["--check"])
            return rc, capsys.readouterr().out

        rc1, out1 = _build_and_mutate({"polygon_status": "derived"})
        assert rc1 == 1 and "polygon_status values outside" in out1

        rc2, out2 = _build_and_mutate({"type": "statistical"})
        assert rc2 == 1 and "polity_type values outside" in out2

        rc3, out3 = _build_and_mutate({"polygon_area_km2": 5000})  # missing polygon_area_source
        assert rc3 == 1 and "polygon_area_km2 and polygon_area_source disagree" in out3

        rc4, out4 = _build_and_mutate({"polygon_area_km2": 5000, "polygon_area_source": "guessed"})
        assert rc4 == 1 and "polygon_area_km2 and polygon_area_source disagree" in out4

    def test_check_rejects_inverted_zero_width_nonint_years_and_missing_gpkg(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ):
        for tag, sy, ey in [("eq", 1900, 1900), ("inv", 1950, 1900), ("bad", "abc", 1950)]:
            sub = tmp_path / f"yr_{tag}"
            _setup_synthetic_build_workspace(
                sub, monkeypatch,
                [("aaa.md", {"polity_code": "AAA-1900-1950", "polity_name": "A", "start_year": sy, "end_year": ey, "type": "national", "status": "draft", "polygon_status": "unassigned"})],
                {},
            )
            assert bd.main(["--check"]) == 1
            assert "invalid [start_year, end_year)" in capsys.readouterr().out

        # Valid years but missing GPKG
        sub_m = tmp_path / "missing_gpkg"
        _setup_synthetic_build_workspace(
            sub_m, monkeypatch,
            [("aaa.md", {"polity_code": "AAA-1900-1950", "polity_name": "A", "start_year": 1900, "end_year": 1950, "type": "national", "status": "draft", "polygon_status": "unassigned"})],
            {},
        )
        assert bd.main(["--check"]) == 1
        assert "is missing" in capsys.readouterr().out

    def test_check_detects_csv_drift_and_gpkg_computed_area_drift(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ):
        src_rel = "data/geodata/s.gpkg"
        self._make_source_gpkg(tmp_path / src_rel, [({"fid_code": 1, "syear": 1800, "eyear": 2025, "sdate": "", "edate": ""}, _rect_poly(0, 0, 2, 2))])
        pages = [
            ("aaa-1800-2025.md", {
                "polity_code": "AAA-1800-2025", "polity_name": "Alpha", "start_year": 1800, "end_year": 2025,
                "type": "national", "iso3": "AAA", "continent": "Europe", "status": "reviewed",
                "polygon_source": "sa", "polygon_feature_id": 1, "polygon_status": "assigned",
            }),
        ]
        _, out_dir, _ = _setup_synthetic_build_workspace(
            tmp_path, monkeypatch, pages, {"sa": {"file": src_rel, "id_column": "fid_code", "id_type": "int"}}
        )
        assert bd.main(["--simplify-tolerance", "0"]) == 0
        csv_path = out_dir / "polities_database.csv"
        gpkg_path = out_dir / "polities_database.gpkg"

        # 1. Corrupt CSV cell -> --check fails
        orig_csv = csv_path.read_text(encoding="utf-8")
        csv_path.write_text(orig_csv.replace("Alpha", "Tampered"), encoding="utf-8")
        assert bd.main(["--check"]) == 1
        assert "committed CSV does NOT match the wiki" in capsys.readouterr().out

        # Restore CSV, then corrupt computed_polygon_area_km2 in GPKG -> --check fails
        csv_path.write_text(orig_csv, encoding="utf-8")
        ds = ogr.Open(str(gpkg_path), update=1)
        lyr = ds.GetLayer(0)
        feat = lyr.GetNextFeature()
        feat.SetField(bd.COMPUTED_AREA_FIELD, 1.0)
        lyr.SetFeature(feat)
        feat = lyr = ds = None
        assert bd.main(["--check"]) == 1
        assert "GeoPackage's attributes disagree" in capsys.readouterr().out

    def test_underscore_templates_skipped_while_duplicate_and_bad_yaml_abort(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ):
        pages = [
            ("_template.md", {"polity_code": "TMPL-1800-2025", "start_year": 1800, "end_year": 2025}),
            ("aaa-1800-2025.md", {"polity_code": "AAA-1800-2025", "polity_name": "A", "start_year": 1800, "end_year": 2025, "type": "national", "status": "draft", "polygon_status": "unassigned"}),
        ]
        wiki_dir, out_dir, _ = _setup_synthetic_build_workspace(tmp_path, monkeypatch, pages, {})
        assert bd.main(["--simplify-tolerance", "0"]) == 0
        assert "TMPL-1800-2025" not in (out_dir / "polities_database.csv").read_text(encoding="utf-8")

        # Duplicate polity_code in a second page aborts with exit 1
        _write_wiki_page(wiki_dir / "bbb-1800-2025.md", {"polity_code": "AAA-1800-2025", "start_year": 1800, "end_year": 2025})
        assert bd.main(["--simplify-tolerance", "0"]) == 1
        assert "declare a polity_code another page already declared" in capsys.readouterr().out

    def test_geos_version_safety_guard_and_negative_tolerances_rejected(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        assert bd._geos_simplify_is_safe((3, 12, 3)) is True
        assert bd._geos_simplify_is_safe((3, 13, 1)) is True
        assert bd._geos_simplify_is_safe((3, 12, 2)) is False
        assert bd._geos_simplify_is_safe((3, 11, 4)) is False

        # Refuses when neither shapely nor GDAL meets SIMPLIFY_MIN_GEOS
        monkeypatch.setattr(bd, "_TOPOLOGY_SIMPLIFIER", None)
        monkeypatch.setattr(bd.ogr, "GetGEOSVersionMajor", lambda: 3)
        monkeypatch.setattr(bd.ogr, "GetGEOSVersionMinor", lambda: 12)
        monkeypatch.setattr(bd.ogr, "GetGEOSVersionMicro", lambda: 1)
        fake_shapely = SimpleNamespace(__version__="2.0.7", geos_version=(3, 11, 4), geos_version_string="3.11.4")
        monkeypatch.setitem(sys.modules, "shapely", fake_shapely)
        with pytest.raises(SystemExit, match="REFUSING to simplify"):
            bd.load_topology_simplifier()

        for bad_args in (
            ["--simplify-tolerance", "-0.1"],
            ["--simplify-tolerance", "nan"],
            ["--densify-tolerance", "-1"],
            ["--densify-tolerance", "inf"],
        ):
            with pytest.raises(SystemExit) as exc:
                bd.main(bad_args)
            assert exc.value.code == 2


# ===========================================================================
# 7. scripts/update_wiki_index.py — Wiki index determinism & drift invariants
# ===========================================================================


class TestUpdateWikiIndexInvariants:
    @staticmethod
    def _setup_wiki_repo(
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        polities: list[dict],
        pages: dict[str, str],
        sources: list[str],
        index_text: str,
    ) -> Path:
        csv_path = _write_csv(tmp_path / "data/final/polities_database.csv", list(bd.CSV_COLUMNS), polities)
        for name, text in pages.items():
            _write_text(tmp_path / "wiki/polities" / name, text)
        for s in sources:
            _write_text(tmp_path / "wiki/sources" / s, "# Source\n")
        index_path = _write_text(tmp_path / "wiki/index.md", index_text)
        monkeypatch.setattr(uwi, "REPO", str(tmp_path))
        monkeypatch.setattr(uwi, "CSV", str(csv_path))
        monkeypatch.setattr(uwi, "INDEX", str(index_path))
        return index_path

    def test_regenerate_then_check_roundtrip_and_idempotency(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        pols = [
            _polity_csv_row("AAA-1800-2025", name="Alpha", continent="Europe", status="reviewed"),
            _polity_csv_row("BBB-1800-2025", name="Beta", continent="Asia", status="draft"),
        ]
        pages = {
            "aaa-1800-2025.md": "See [Biger](../sources/biger-1995.md).\n",
            "bbb-1800-2025.md": "No citation.\n### oq-1 Question\n",
        }
        idx = f"# Index\n\n## Coverage\n\n{uwi.BEGIN}\nold\n{uwi.END}\n\n## Notes\n- [Alpha](polities/aaa-1800-2025.md) — `AAA-1800-2025`, reviewed.\n"
        index_path = self._setup_wiki_repo(tmp_path, monkeypatch, pols, pages, ["biger-1995.md"], idx)

        assert uwi.main([]) == 0
        first = index_path.read_text(encoding="utf-8")
        assert uwi.main(["--check"]) == 0
        assert uwi.main([]) == 0
        assert index_path.read_text(encoding="utf-8") == first

    def test_deterministic_continent_sort_count_desc_then_name_asc(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        pols = [
            _polity_csv_row("E1-1800-2025", continent="Europe", status="reviewed"),
            _polity_csv_row("E2-1800-2025", continent="Europe", status="reviewed"),
            _polity_csv_row("A1-1800-2025", continent="Africa", status="reviewed"),
            _polity_csv_row("A2-1800-2025", continent="Africa", status="reviewed"),
            _polity_csv_row("S1-1800-2025", continent="Asia", status="draft"),
        ]
        pages = {f"{r['polity_code'].lower()}.md": "text\n" for r in pols}
        idx = f"## Coverage\n\n{uwi.BEGIN}\n{uwi.END}\n"
        index_path = self._setup_wiki_repo(tmp_path, monkeypatch, pols, pages, [], idx)

        assert uwi.main([]) == 0
        out = index_path.read_text(encoding="utf-8")
        # Africa (2) before Europe (2) alphabetically, then Asia (1)
        assert "**By continent:** Africa 2 · Europe 2 · Asia 1" in out

    def test_coverage_table_counts_metrics_and_excludes_underscore_files(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        pols = [
            _polity_csv_row("A-1800-2025", status="draft"),
            _polity_csv_row("B-1800-2025", status="reviewed"),
            _polity_csv_row("C-1800-2025", status="superseded"),
            _polity_csv_row("D-1800-2025", status="retired"),
        ]
        pages = {
            "_template.md": "### oq-99 Ignored\n",
            "a-1800-2025.md": "[B](../sources/biger-1995.md)\n### oq-1 First\n### oq-2 Second\n",
            "b-1800-2025.md": "Uncited page\n",
        }
        idx = f"## Coverage\n\n{uwi.BEGIN}\n{uwi.END}\n"
        index_path = self._setup_wiki_repo(tmp_path, monkeypatch, pols, pages, ["_src.md", "biger-1995.md"], idx)

        assert uwi.main([]) == 0
        text = index_path.read_text(encoding="utf-8")
        assert "| Polities in the database | 4 |" in text
        assert "| Polity pages | 2 ⚠ differs from database |" in text
        assert "| Sources ingested | 1 |" in text
        assert "| `status: draft` | 1 |" in text
        assert "| `status: reviewed` | 1 |" in text
        assert "| `status: superseded` / `retired` | 1 / 1 |" in text
        assert "| Pages with no source citation | 1 |" in text
        assert "| Pages citing biger-1995 | 1 |" in text
        assert "| Open questions (`### oq-`) | 2 |" in text

    def test_status_drift_auto_rewritten_while_curated_prose_preserved(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        pols = [
            _polity_csv_row("AAA-1800-2025", status="reviewed"),
            _polity_csv_row("BBB-1800-2025", status="retired"),
        ]
        pages = {"aaa-1800-2025.md": "x\n", "bbb-1800-2025.md": "x\n"}
        idx = (
            f"## Coverage\n\n{uwi.BEGIN}\n{uwi.END}\n\n"
            "- [Alpha](polities/aaa-1800-2025.md) — `AAA-1800-2025`, draft, 2 open questions.\n"
            "- [Beta](polities/bbb-1800-2025.md) — `BBB-1800-2025`, draft. Custom curated note.\n"
        )
        index_path = self._setup_wiki_repo(tmp_path, monkeypatch, pols, pages, [], idx)

        assert uwi.main(["--check"]) == 1
        assert uwi.main([]) == 0
        updated = index_path.read_text(encoding="utf-8")
        assert "- [Alpha](polities/aaa-1800-2025.md) — `AAA-1800-2025`, reviewed, 2 open questions." in updated
        assert "- [Beta](polities/bbb-1800-2025.md) — `BBB-1800-2025`, retired. Custom curated note." in updated
        assert uwi.main(["--check"]) == 0

    def test_dead_bare_link_and_unknown_code_fail_both_check_and_write(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ):
        pols = [_polity_csv_row("AAA-1800-2025", status="reviewed")]
        pages = {"aaa-1800-2025.md": "x\n", "ghost-1800-2025.md": "x\n"}
        idx = (
            f"## Coverage\n\n{uwi.BEGIN}\n{uwi.END}\n\n"
            "See also [Missing](polities/missing-1800-1900.md).\n"
            "- [Ghost](polities/ghost-1800-2025.md) — `GHOST-1800-2025`, draft.\n"
        )
        self._setup_wiki_repo(tmp_path, monkeypatch, pols, pages, [], idx)

        assert uwi.main(["--check"]) == 1
        out_chk = capsys.readouterr().out
        assert "missing-1800-1900.md does not exist" in out_chk
        assert "GHOST-1800-2025 is not in the database" in out_chk

        # Non-check write still exits 1 for unfixable human issues
        assert uwi.main([]) == 1
        assert "NOT fixed automatically" in capsys.readouterr().out

    def test_first_run_replaces_handwritten_coverage_section_preserving_following_sections(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        pols = [_polity_csv_row("AAA-1800-2025", status="reviewed")]
        pages = {"aaa-1800-2025.md": "x\n"}
        idx = "# Wiki\n\n## Coverage\n\nHand-typed old numbers.\n\n## Curated Notes\nKeep me.\n"
        index_path = self._setup_wiki_repo(tmp_path, monkeypatch, pols, pages, [], idx)

        assert uwi.main([]) == 0
        text = index_path.read_text(encoding="utf-8")
        assert uwi.BEGIN in text and uwi.END in text
        assert "Hand-typed old numbers." not in text
        assert "## Curated Notes\nKeep me.\n" in text
        assert uwi.main(["--check"]) == 0

    def test_missing_coverage_section_required_columns_or_files_exit_2(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        pols = [_polity_csv_row("AAA-1800-2025", status="reviewed")]
        # Missing Coverage section
        self._setup_wiki_repo(tmp_path / "no_cov", monkeypatch, pols, {}, [], "# No coverage here\n")
        assert uwi.main(["--check"]) == 2

        # Missing required CSV column
        sub = tmp_path / "bad_cols"
        _write_csv(sub / "data/final/polities_database.csv", ["polity_code", "wiki_status"], [{"polity_code": "A", "wiki_status": "draft"}])
        _write_text(sub / "wiki/index.md", f"{uwi.BEGIN}\n{uwi.END}\n")
        monkeypatch.setattr(uwi, "REPO", str(sub))
        monkeypatch.setattr(uwi, "CSV", str(sub / "data/final/polities_database.csv"))
        monkeypatch.setattr(uwi, "INDEX", str(sub / "wiki/index.md"))
        assert uwi.main(["--check"]) == 2

        # Missing index file
        (sub / "wiki/index.md").unlink()
        assert uwi.main(["--check"]) == 2

    def test_check_mode_never_mutates_stale_index_file(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        pols = [_polity_csv_row("AAA-1800-2025", status="reviewed")]
        idx = f"## Coverage\n\n{uwi.BEGIN}\nstale\n{uwi.END}\n"
        index_path = self._setup_wiki_repo(tmp_path, monkeypatch, pols, {"aaa-1800-2025.md": "x\n"}, [], idx)
        before = index_path.read_bytes()
        assert uwi.main(["--check"]) == 1
        assert index_path.read_bytes() == before


# ===========================================================================
# 8. scripts/write_manifest.py — Manifest determinism & contract invariants
# ===========================================================================


class TestWriteManifestInvariants:
    def test_build_and_check_roundtrip_idempotent_across_csv_row_permutations(
        self, tmp_path: Path
    ):
        rows = [
            _polity_csv_row("CCC-1800-2025", name="Gamma", iso3="CCC", status="reviewed"),
            _polity_csv_row("AAA-1800-1950", name="Alpha", iso3="AAA", status="retired"),
            _polity_csv_row("BBB-1950-2025", name="Beta", iso3="BBB", status="draft"),
        ]
        _write_csv(tmp_path / "data/final/polities_database.csv", list(bd.CSV_COLUMNS), rows)
        assert wm.main([], repo=str(tmp_path)) == 0
        manifest_path = tmp_path / "data/final/polities_manifest.json"
        bytes_a = manifest_path.read_bytes()
        assert wm.main(["--check"], repo=str(tmp_path)) == 0

        # Permute CSV row order -> must yield byte-identical manifest and pass --check!
        _write_csv(tmp_path / "data/final/polities_database.csv", list(bd.CSV_COLUMNS), list(reversed(rows)))
        assert wm.main(["--check"], repo=str(tmp_path)) == 0
        assert wm.main([], repo=str(tmp_path)) == 0
        assert manifest_path.read_bytes() == bytes_a

    def test_identity_hash_invariant_to_polygon_fields_sensitive_to_identity_fields(
        self, tmp_path: Path
    ):
        base = _polity_csv_row(
            "AAA-1800-2025", name="Alpha", start=1800, end=2025, ptype="national",
            iso3="AAA", cow="100", status="reviewed", polygon_area_km2="10000.00",
            polygon_source="src-a", stated_area_km2="10100",
        )
        csv_path = tmp_path / "data/final/polities_database.csv"
        _write_csv(csv_path, list(bd.CSV_COLUMNS), [base])
        m0, _ = wm.build_manifest(repo=str(tmp_path))

        # Changing polygon_* and stated_area_km2 must NOT change identity_sha256
        poly_mod = dict(base, polygon_area_km2="99999.99", polygon_source="src-z", stated_area_km2="88888")
        _write_csv(csv_path, list(bd.CSV_COLUMNS), [poly_mod])
        m_poly, _ = wm.build_manifest(repo=str(tmp_path))
        assert m_poly["identity_sha256"] == m0["identity_sha256"]

        # Changing any IDENTITY_FIELD MUST change identity_sha256
        mutations = {
            "polity_name": "Alpha II",
            "start_year": "1801",
            "end_year": "2024",
            "polity_type": "colonial",
            "iso3_code": "AAB",
            "cow_code": "101",
            "wiki_status": "draft",
        }
        for field, val in mutations.items():
            mod = dict(base, **{field: val})
            _write_csv(csv_path, list(bd.CSV_COLUMNS), [mod])
            m_id, _ = wm.build_manifest(repo=str(tmp_path))
            assert m_id["identity_sha256"] != m0["identity_sha256"], f"{field} failed to move hash"

    def test_counts_partition_live_and_dead_disjoint_sorted_and_complete(self, tmp_path: Path):
        rows = [
            _polity_csv_row("Z-1800-2025", status="draft"),
            _polity_csv_row("A-1800-2025", status="reviewed"),
            _polity_csv_row("R-1800-2025", status="retired"),
            _polity_csv_row("S-1800-2025", status="superseded"),
        ]
        _write_csv(tmp_path / "data/final/polities_database.csv", list(bd.CSV_COLUMNS), rows)
        m, _ = wm.build_manifest(repo=str(tmp_path))
        assert m["counts"] == {"total": 4, "live": 2, "dead": 2}
        assert m["live_polity_codes"] == ["A-1800-2025", "Z-1800-2025"]
        assert m["dead_polity_codes"] == ["R-1800-2025", "S-1800-2025"]
        assert set(m["live_polity_codes"]).isdisjoint(m["dead_polity_codes"])
        assert set(m["live_polity_codes"]) | set(m["dead_polity_codes"]) == {r["polity_code"] for r in rows}

    def test_counts_partition_case_folds_and_strips_dead_statuses(self, tmp_path: Path):
        rows = [
            _polity_csv_row("L1-1800-2025", status="draft"),
            _polity_csv_row("L2-1800-2025", status="Reviewed"),
            _polity_csv_row("R1-1800-2025", status="Retired"),
            _polity_csv_row("R2-1800-2025", status="  RETIRED  "),
            _polity_csv_row("S1-1800-2025", status="SUPERSEDED"),
            _polity_csv_row("S2-1800-2025", status=" Superseded "),
        ]
        _write_csv(tmp_path / "data/final/polities_database.csv", list(bd.CSV_COLUMNS), rows)
        m, _ = wm.build_manifest(repo=str(tmp_path))
        assert m["counts"] == {"total": 6, "live": 2, "dead": 4}
        assert m["live_polity_codes"] == ["L1-1800-2025", "L2-1800-2025"]
        assert m["dead_polity_codes"] == [
            "R1-1800-2025", "R2-1800-2025", "S1-1800-2025", "S2-1800-2025",
        ]
        assert set(m["live_polity_codes"]).isdisjoint(m["dead_polity_codes"])
        assert set(m["live_polity_codes"]) | set(m["dead_polity_codes"]) == {r["polity_code"] for r in rows}

    def test_all_companion_tables_fingerprinted_with_exact_sha256_and_aggregates(self, tmp_path: Path):
        _write_csv(
            tmp_path / "data/final/polities_database.csv",
            list(bd.CSV_COLUMNS),
            [_polity_csv_row("AAA-1800-2025")],
        )
        _write_text(tmp_path / "scripts/validate_polygons_baseline.txt", "# comment\nZZZ-1\nAAA-1\n")
        _write_text(
            tmp_path / "scripts/validate_local_iso_codes_baseline.txt",
            "AUH  # local historical code\nCSK  # ISO 3166-3 dissolved\nOTT  # local empire\n",
        )
        faostat_p = _write_csv(
            tmp_path / "data/final/faostat_area_polity_map.csv",
            ["area_code", "year_start", "year_end", "polity_code"],
            [{"area_code": "10", "year_start": "1961", "year_end": "2022", "polity_code": "AAA-1800-2025"}],
        )
        alias_p = _write_csv(
            tmp_path / "data/final/label_alias_map.csv",
            ["source_label", "source", "year_start", "year_end", "polity_code", "indicator"],
            [
                {"source_label": "Alpha", "source": "iia", "year_start": "1920", "year_end": "1930", "polity_code": "AAA-1800-2025", "indicator": ""},
                {"source_label": "Alpha", "source": "panel", "year_start": "1920", "year_end": "1930", "polity_code": "AAA-1800-2025", "indicator": "area"},
            ],
        )
        succ_p = _write_csv(
            tmp_path / "data/final/iso3_successor_map.csv",
            ["modern_iso3", "year", "polity_code", "hop_depth"],
            [{"modern_iso3": "CZE", "year": "1950", "polity_code": "CSK-1945-1993", "hop_depth": "1"}],
        )
        _write_csv(
            tmp_path / "data/final/source_stated_area_basis.csv",
            ["polity_code", "source", "basis_flag"],
            [
                {"polity_code": "AAA-1800-2025", "source": "iia", "basis_flag": "review"},
                {"polity_code": "AAA-1800-2025", "source": "fao1952", "basis_flag": "agrees"},
            ],
        )
        flow_p = _write_csv(
            tmp_path / "data/final/source_flow_flags.csv",
            ["source", "label_pattern", "item_pattern", "flow_type"],
            [{"source": "iia", "label_pattern": "djibouti", "item_pattern": "coffee", "flow_type": "entrepot_transit"}],
        )
        lic_p = _write_csv(
            tmp_path / "data/final/source_label_item_corrections.csv",
            ["source", "observed_rows", "unit", "indicator"],
            [
                {"source": "mitchell", "observed_rows": "12", "unit": "", "indicator": ""},
                {"source": "iia", "observed_rows": "8", "unit": "ha", "indicator": "area"},
            ],
        )
        ren_p = _write_csv(
            tmp_path / "data/final/polity_code_renames.csv",
            ["old_code", "new_code"],
            [{"old_code": "OLD-1-1800-2025", "new_code": "NEW-1-1800-2025"}],
        )
        vp_p = _write_csv(
            tmp_path / "pipelines/polity-autoimprove/state/source_value_precision.csv",
            ["source", "unit", "era", "verdict"],
            [
                {"source": "iia", "unit": "t", "era": "pre", "verdict": "coarse_100"},
                {"source": "fao", "unit": "t", "era": "all", "verdict": "fine"},
            ],
        )

        m, _ = wm.build_manifest(repo=str(tmp_path))
        assert m["polygon_gap_polity_codes"] == ["AAA-1", "ZZZ-1"]
        assert m["local_iso3_codes"] == ["AUH", "OTT"]
        assert m["faostat_area_map"]["sha256"] == _sha256_file(faostat_p)
        assert m["label_alias_map"]["sha256"] == _sha256_file(alias_p)
        assert m["label_alias_map"]["indicator_scoped_aliases"] == 1
        assert m["iso3_successor_map"]["sha256"] == _sha256_file(succ_p)
        assert m["stated_area_basis"]["review_flagged"] == 1
        assert "sha256" not in m["stated_area_basis"]  # intentionally un-hashed (PROJ jitter)
        assert m["source_flow_flags"]["sha256"] == _sha256_file(flow_p)
        assert m["label_item_corrections"]["sha256"] == _sha256_file(lic_p)
        assert m["label_item_corrections"]["observed_rows"] == 20
        assert m["label_item_corrections"]["scoped_rules"] == 1
        assert m["polity_code_renames"]["sha256"] == _sha256_file(ren_p)
        assert m["value_precision"]["sha256"] == _sha256_file(vp_p)
        assert m["value_precision"]["verdicts"] == {"coarse_100": 1, "fine": 1}

    def test_territory_families_aggregates_only_hop_depth_1_spans(self, tmp_path: Path):
        _write_csv(tmp_path / "data/final/polities_database.csv", list(bd.CSV_COLUMNS), [_polity_csv_row("A-1800-2025")])
        _write_csv(
            tmp_path / "data/final/iso3_successor_map.csv",
            ["modern_iso3", "year", "polity_code", "hop_depth"],
            [
                {"modern_iso3": "CZE", "year": "1950", "polity_code": "CSK-1945-1993", "hop_depth": "1"},
                {"modern_iso3": "CZE", "year": "1992", "polity_code": "CSK-1945-1993", "hop_depth": "1"},
                {"modern_iso3": "CZE", "year": "1910", "polity_code": "AUH-1867-1918", "hop_depth": "2"},
                {"modern_iso3": "CZE", "year": "bad", "polity_code": "CSK-1945-1993", "hop_depth": "1"},
            ],
        )
        m, _ = wm.build_manifest(repo=str(tmp_path))
        assert m["territory_families"] == {
            "CZE": [{"family": "CSK", "year_min": 1950, "year_max": 1992}]
        }

    def test_area_map_coverage_pre_reporting_and_1961_anchor_counts(self):
        cov = wm.area_map_coverage([
            {"area_code": "1", "year_start": "1950", "year_end": "1960"},  # pre-reporting
            {"area_code": "2", "year_start": "1961", "year_end": "2020"},  # covers 1961
            {"area_code": "3", "year_start": "1992", "year_end": "2022"},  # starts after 1961
            {"area_code": "3", "year_start": "2000", "year_end": "2023"},  # second segment for area 3
        ])
        assert cov["earliest_year_start"] == 1950
        assert cov["latest_year_end"] == 2023
        assert cov["pre_reporting_rows"] == 1
        assert cov["areas_with_a_row_covering_the_era_start"] == 1
        assert cov["areas_first_covered_after_the_era_start"] == 1

    def test_missing_optional_companion_tables_emit_none_cleanly(self, tmp_path: Path):
        _write_csv(tmp_path / "data/final/polities_database.csv", list(bd.CSV_COLUMNS), [_polity_csv_row("A-1800-2025")])
        m, _ = wm.build_manifest(repo=str(tmp_path))
        for key in (
            "faostat_area_map", "label_alias_map", "label_item_corrections",
            "iso3_successor_map", "stated_area_basis", "source_flow_flags",
            "polity_code_renames", "value_precision",
        ):
            assert m[key] is None
        assert m["territory_families"] == {}
        assert m["polygon_gap_polity_codes"] == []
        assert m["local_iso3_codes"] == []

    def test_check_detects_stale_manifest_and_leaves_file_untouched(self, tmp_path: Path, capsys):
        csv_path = tmp_path / "data/final/polities_database.csv"
        _write_csv(csv_path, list(bd.CSV_COLUMNS), [_polity_csv_row("A-1800-2025", name="Alpha")])
        assert wm.main([], repo=str(tmp_path)) == 0
        manifest_path = tmp_path / "data/final/polities_manifest.json"
        committed_bytes = manifest_path.read_bytes()

        # Mutate identity -> --check fails without writing
        _write_csv(csv_path, list(bd.CSV_COLUMNS), [_polity_csv_row("A-1800-2025", name="Alpha Renamed")])
        capsys.readouterr()
        assert wm.main(["--check"], repo=str(tmp_path)) == 1
        assert "identity hash" in capsys.readouterr().out
        assert manifest_path.read_bytes() == committed_bytes

    def test_missing_empty_missing_column_and_duplicate_csv_fail_loudly(self, tmp_path: Path):
        # Missing CSV -> exit 2
        assert wm.main(["--check"], repo=str(tmp_path / "none")) == 2

        # Empty CSV -> exit 2
        sub_e = tmp_path / "empty"
        _write_text(sub_e / "data/final/polities_database.csv", "")
        assert wm.main([], repo=str(sub_e)) == 2

        # Missing polity_code -> exit 2
        sub_c = tmp_path / "nocol"
        _write_csv(sub_c / "data/final/polities_database.csv", ["polity_name"], [{"polity_name": "A"}])
        assert wm.main([], repo=str(sub_c)) == 2

        # Duplicate polity_code -> exit 1
        sub_d = tmp_path / "dup"
        _write_csv(
            sub_d / "data/final/polities_database.csv",
            list(bd.CSV_COLUMNS),
            [_polity_csv_row("A-1800-2025"), _polity_csv_row("A-1800-2025")],
        )
        assert wm.main([], repo=str(sub_d)) == 1

    def test_schema_version_and_csv_columns_recorded_verbatim(self, tmp_path: Path):
        _write_csv(tmp_path / "data/final/polities_database.csv", list(bd.CSV_COLUMNS), [_polity_csv_row("A-1800-2025")])
        m, _ = wm.build_manifest(repo=str(tmp_path))
        assert m["polities_schema"]["version"] == wm.POLITIES_SCHEMA_VERSION
        assert m["polities_schema"]["csv_columns"] == list(bd.CSV_COLUMNS)
        assert m["polities_schema"]["gpkg_extra_fields"] == ["computed_polygon_area_km2"]


# ===========================================================================
# 9. Core consumer-contract writers & _common determinism invariants
# ===========================================================================


class TestCoreWritersDeterminismInvariants:
    def test_iso3_successor_map_walks_predecessor_and_reverse_successor_edges(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        rows = [
            # A declares successor -> B (reverse-only edge); C declares predecessor -> B (forward edge)
            _polity_csv_row("EMP-1850-1900", start=1850, end=1900, iso3="EMP", successor="COL-1900-1960"),
            _polity_csv_row("COL-1900-1960", start=1900, end=1960, iso3="COL"),
            _polity_csv_row("MOD-1960-2025", start=1960, end=2025, iso3="MOD", predecessor="COL-1900-1960"),
            # Dead row pointing into MOD must be ignored
            _polity_csv_row("DEAD-1850-1960", start=1850, end=1960, iso3="DED", status="retired", successor="MOD-1960-2025"),
        ]
        csv_path = _write_csv(tmp_path / "polities.csv", list(bd.CSV_COLUMNS), rows)
        monkeypatch.setattr(wism, "REPO", str(tmp_path))
        monkeypatch.setattr(wism, "CSV_PATH", str(csv_path))
        monkeypatch.setattr(wism, "FIRST_YEAR", 1850)
        monkeypatch.setattr(wism, "LAST_YEAR", 1970)

        out = wism.build()
        mod_map = {r["year"]: (r["polity_code"], r["hop_depth"]) for r in out if r["modern_iso3"] == "MOD"}
        assert mod_map[1959] == ("COL-1900-1960", 1)
        assert mod_map[1900] == ("COL-1900-1960", 1)
        assert mod_map[1899] == ("EMP-1850-1900", 2)
        assert mod_map[1850] == ("EMP-1850-1900", 2)
        # Years covered by MOD itself (1960..1970) must not appear in successor map
        assert 1960 not in mod_map and 1970 not in mod_map

    def test_iso3_successor_map_fills_mid_family_gap_from_near_side(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        rows = [
            _polity_csv_row("ERI-1885-1952", start=1885, end=1952, iso3="ERI"),
            _polity_csv_row("ETH-1952-1993", start=1952, end=1993, iso3="ETH"),
            _polity_csv_row("ERI-1993-2025", start=1993, end=2025, iso3="ERI", predecessor="ERI-1885-1952; ETH-1952-1993"),
        ]
        csv_path = _write_csv(tmp_path / "polities.csv", list(bd.CSV_COLUMNS), rows)
        monkeypatch.setattr(wism, "REPO", str(tmp_path))
        monkeypatch.setattr(wism, "CSV_PATH", str(csv_path))
        monkeypatch.setattr(wism, "FIRST_YEAR", 1950)
        monkeypatch.setattr(wism, "LAST_YEAR", 1995)

        out = wism.build()
        eri_map = {r["year"]: (r["polity_code"], r["hop_depth"]) for r in out if r["modern_iso3"] == "ERI"}
        assert set(eri_map.keys()) == set(range(1952, 1993))
        assert all(v == ("ETH-1952-1993", 1) for v in eri_map.values())

    def test_iso3_successor_map_write_check_roundtrip_and_permutation_determinism(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        rows = [
            _polity_csv_row("OLD-1900-1960", start=1900, end=1960, iso3="OLD"),
            _polity_csv_row("NEW-1960-2025", start=1960, end=2025, iso3="NEW", predecessor="OLD-1900-1960"),
        ]
        csv_path = _write_csv(tmp_path / "polities.csv", list(bd.CSV_COLUMNS), rows)
        dest = tmp_path / "iso3_successor_map.csv"
        monkeypatch.setattr(wism, "REPO", str(tmp_path))
        monkeypatch.setattr(wism, "CSV_PATH", str(csv_path))
        monkeypatch.setattr(wism, "DEST", str(dest))
        monkeypatch.setattr(wism, "FIRST_YEAR", 1955)
        monkeypatch.setattr(wism, "LAST_YEAR", 1965)

        assert wism.main([]) == 0
        first = dest.read_text(encoding="utf-8")
        assert wism.main(["--check"]) == 0

        # Permuting CSV input produces identical output
        _write_csv(csv_path, list(bd.CSV_COLUMNS), list(reversed(rows)))
        assert wism.main(["--check"]) == 0
        assert wism.main([]) == 0
        assert dest.read_text(encoding="utf-8") == first

        # Mutating output fails --check
        dest.write_text(first + "extra\n", encoding="utf-8")
        assert wism.main(["--check"]) == 1

    def test_iso3_successor_map_excludes_mixed_case_and_padded_dead_statuses(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        rows = [
            _polity_csv_row("LIVE-1900-1960", start=1900, end=1960, iso3="OLD", status="Reviewed"),
            _polity_csv_row("MOD-1960-2025", start=1960, end=2025, iso3="MOD", status="reviewed", predecessor="LIVE-1900-1960"),
            # Mixed-case / uppercase / whitespace-padded dead rows must never enter `live`
            _polity_csv_row("DEAD1-1850-1960", start=1850, end=1960, iso3="DED", status="Retired", successor="MOD-1960-2025"),
            _polity_csv_row("DEAD2-1850-1960", start=1850, end=1960, iso3="DSU", status="  SUPERSEDED  ", successor="MOD-1960-2025"),
            # Same iso3 as MOD: if leaked as live, it would mask MOD's 1900-1959 gap completely
            _polity_csv_row("DEAD3-1850-1960", start=1850, end=1960, iso3="MOD", status="Superseded"),
        ]
        csv_path = _write_csv(tmp_path / "polities.csv", list(bd.CSV_COLUMNS), rows)
        monkeypatch.setattr(wism, "REPO", str(tmp_path))
        monkeypatch.setattr(wism, "CSV_PATH", str(csv_path))
        monkeypatch.setattr(wism, "FIRST_YEAR", 1850)
        monkeypatch.setattr(wism, "LAST_YEAR", 1965)

        out = wism.build()
        assert {r["modern_iso3"] for r in out} == {"MOD"}
        assert {r["polity_code"] for r in out} == {"LIVE-1900-1960"}
        mod_map = {r["year"]: (r["polity_code"], r["hop_depth"]) for r in out}
        assert set(mod_map.keys()) == set(range(1900, 1960))
        assert all(v == ("LIVE-1900-1960", 1) for v in mod_map.values())

    def test_faostat_area_map_filtering_quoting_permutation_invariance_and_roundtrip(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        cols = ["match_status", "area_code", "year_start", "year_end", "polity_code", "source_label", "iso3", "match_route", "confidence", "observed_rows"]
        state_rows = [
            {"match_status": "matched", "area_code": "19", "year_start": "1961", "year_end": "2020", "polity_code": "BOL-1938-2025", "source_label": "Bolivia, Plurinational State of", "iso3": "BOL", "match_route": "iso-equal", "confidence": "high", "observed_rows": "500"},
            {"match_status": "matched", "area_code": "2", "year_start": "1961", "year_end": "2020", "polity_code": "AFG-1919-2025", "source_label": "Afghanistan", "iso3": "AFG", "match_route": "iso-equal", "confidence": "high", "observed_rows": "400"},
            {"match_status": "unmatched", "area_code": "999", "year_start": "1961", "year_end": "2020", "polity_code": "XXX-1800-2025", "source_label": "Ignore", "iso3": "", "match_route": "", "confidence": "", "observed_rows": "0"},
            {"match_status": "matched", "area_code": "", "year_start": "1961", "year_end": "2020", "polity_code": "NOAREA-1800-2025", "source_label": "NoArea", "iso3": "", "match_route": "", "confidence": "", "observed_rows": "0"},
            {"match_status": "matched", "area_code": "5", "year_start": "1961", "year_end": "2020", "polity_code": "", "source_label": "NoPolity", "iso3": "", "match_route": "", "confidence": "", "observed_rows": "0"},
        ]
        state_p = _write_csv(tmp_path / "state.csv", cols, state_rows)
        out_p = tmp_path / "out.csv"
        monkeypatch.setattr(wfam, "REPO", str(tmp_path))
        monkeypatch.setattr(wfam, "STATE", str(state_p))
        monkeypatch.setattr(wfam, "OUT", str(out_p))

        assert wfam.main([]) == 0
        text1 = out_p.read_text(encoding="utf-8")
        assert wfam.main(["--check"]) == 0
        with out_p.open(encoding="utf-8", newline="") as fh:
            parsed = list(csv.DictReader(fh))
        assert [r["area_code"] for r in parsed] == ["2", "19"]
        assert parsed[1]["source_label"] == "Bolivia, Plurinational State of"
        assert parsed[1]["rows_observed"] == "500"

        # Reversed state input yields byte-identical CSV
        _write_csv(state_p, cols, list(reversed(state_rows)))
        assert wfam.main(["--check"]) == 0
        assert wfam.main([]) == 0
        assert out_p.read_text(encoding="utf-8") == text1

    def test_label_alias_map_three_state_observed_rows_disposition_indicator_and_roundtrip(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        cols = ["source_label", "source", "year_start", "year_end", "polity_code", "common_name", "confidence", "observed_rows", "disposition", "indicator", "basis"]
        reg_rows = [
            {"source_label": "Zeta", "source": "iia", "year_start": "1930", "year_end": "1940", "polity_code": "Z-1800-2025", "common_name": "Zeta", "confidence": "high", "observed_rows": "", "disposition": "back_cast", "indicator": "area", "basis": "verbose, quoted"},
            {"source_label": "Alpha", "source": "iia", "year_start": "1920", "year_end": "1930", "polity_code": "A-1800-2025", "common_name": "Alpha", "confidence": "high", "observed_rows": "0", "disposition": "", "indicator": "", "basis": "drop me"},
            {"source_label": "Beta", "source": "iia", "year_start": "1920", "year_end": "1930", "polity_code": "B-1800-2025", "common_name": "Beta", "confidence": "high", "observed_rows": "42", "disposition": "", "indicator": "", "basis": "drop me"},
            {"source_label": "EmptyTarget", "source": "iia", "year_start": "1920", "year_end": "1930", "polity_code": "", "common_name": "", "confidence": "", "observed_rows": "", "disposition": "", "indicator": "", "basis": ""},
        ]
        reg_p = _write_csv(tmp_path / "reg.csv", cols, reg_rows)
        out_p = tmp_path / "alias_map.csv"
        monkeypatch.setattr(wlam, "REPO", str(tmp_path))
        monkeypatch.setattr(wlam, "REGISTRY", str(reg_p))
        monkeypatch.setattr(wlam, "OUT", str(out_p))

        assert wlam.main([]) == 0
        assert wlam.main(["--check"]) == 0
        text1 = out_p.read_text(encoding="utf-8")
        assert "verbose, quoted" not in text1
        with out_p.open(encoding="utf-8", newline="") as fh:
            out_rows = list(csv.DictReader(fh))
        assert [r["source_label"] for r in out_rows] == ["Alpha", "Beta", "Zeta"]
        assert [r["observed_rows"] for r in out_rows] == ["0", "42", ""]
        assert out_rows[2]["disposition"] == "back_cast"
        assert out_rows[2]["indicator"] == "area"

        # Permutation invariance
        _write_csv(reg_p, cols, list(reversed(reg_rows)))
        assert wlam.main(["--check"]) == 0

    def test_polity_containment_multi_era_member_permutation_invariant_and_roundtrip(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        wiki = tmp_path / "wiki/polities"
        dest = tmp_path / "data/final/polity_containment.csv"
        _write_wiki_page(
            wiki / "man-1945-1950.md",
            {
                "polity_code": "MAN-1945-1950",
                "status": "reviewed",
                "container": [
                    {"code": "CHN-1949-1950", "start_year": 1949, "end_year": 1950, "basis": "PRC"},
                    {"code": "CHN-1945-1947", "start_year": 1945, "end_year": 1947, "basis": "ROC"},
                    {"code": "CHN-1947-1949", "start_year": 1947, "end_year": 1949, "basis": "ROC 1947"},
                ],
            },
        )
        monkeypatch.setattr(wpc, "REPO", tmp_path)
        monkeypatch.setattr(wpc, "WIKI", wiki)
        monkeypatch.setattr(wpc, "DEST", dest)

        assert wpc.main([]) == 0
        assert wpc.main(["--check"]) == 0
        with dest.open(encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
        assert [(r["container_code"], r["start_year"], r["end_year"]) for r in rows] == [
            ("CHN-1945-1947", "1945", "1947"),
            ("CHN-1947-1949", "1947", "1949"),
            ("CHN-1949-1950", "1949", "1950"),
        ]

        # Tamper committed table -> --check fails
        dest.write_text(dest.read_text(encoding="utf-8").replace("PRC", "OTHER"), encoding="utf-8")
        assert wpc.main(["--check"]) == 1

    def test_polity_containment_rejects_non_list_missing_keys_and_non_dict_entries(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        for tag, container_val in [
            ("bare_str", "CHN-1945-1947"),
            ("non_dict", ["CHN-1945-1947"]),
            ("missing_end", [{"code": "CHN-1945-1947", "start_year": 1945}]),
            ("missing_code", [{"start_year": 1945, "end_year": 1947}]),
        ]:
            sub = tmp_path / tag
            wiki = sub / "wiki/polities"
            _write_wiki_page(wiki / "x.md", {"polity_code": "X-1945-1950", "status": "reviewed", "container": container_val})
            monkeypatch.setattr(wpc, "REPO", sub)
            monkeypatch.setattr(wpc, "WIKI", wiki)
            monkeypatch.setattr(wpc, "DEST", sub / "out.csv")
            assert wpc.main([]) == 1

    def test_polity_containment_excludes_mixed_case_and_padded_dead_pages(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        wiki = tmp_path / "wiki/polities"
        dest = tmp_path / "data/final/polity_containment.csv"
        edge = [{"code": "CONT-1900-2025", "start_year": 1900, "end_year": 2025, "basis": "test"}]
        _write_wiki_page(wiki / "live-1900-2025.md", {"polity_code": "LIVE-1900-2025", "status": "Reviewed", "container": edge})
        _write_wiki_page(wiki / "ret-1900-2025.md", {"polity_code": "RET-1900-2025", "status": "Retired", "container": edge})
        _write_wiki_page(wiki / "sup-1900-2025.md", {"polity_code": "SUP-1900-2025", "status": "  SUPERSEDED  ", "container": edge})
        _write_wiki_page(wiki / "sup2-1900-2025.md", {"polity_code": "SUP2-1900-2025", "wiki_status": "Superseded", "container": edge})

        monkeypatch.setattr(wpc, "REPO", tmp_path)
        monkeypatch.setattr(wpc, "WIKI", wiki)
        monkeypatch.setattr(wpc, "DEST", dest)

        assert wpc.main([]) == 0
        with dest.open(encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
        assert [r["member_code"] for r in rows] == ["LIVE-1900-2025"]

    def test_source_flow_flags_wildcard_source_resolution_and_production_filtering(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        state_cols = ["source", "label_pattern", "item_pattern", "flow_type", "origin_iso3", "verified"]
        state_p = _write_csv(
            tmp_path / "state.csv",
            state_cols,
            [
                {"source": "iia", "label_pattern": "djibouti", "item_pattern": "coffee", "flow_type": "entrepot_transit", "origin_iso3": "ETH", "verified": "2026-08-17"},
                {"source": "iia", "label_pattern": "australia", "item_pattern": "phosphate", "flow_type": "entrepot_transit", "origin_iso3": "CXR", "verified": "2026-08-18"},
                {"source": "iia", "label_pattern": "*", "item_pattern": "transit_all", "flow_type": "entrepot_transit", "origin_iso3": "", "verified": "2026-08-18"},
                {"source": "iia", "label_pattern": "france", "item_pattern": "wheat", "flow_type": "production", "origin_iso3": "", "verified": "2026-08-18"},
                {"source": "iia", "label_pattern": "spain", "item_pattern": "wheat", "flow_type": "", "origin_iso3": "", "verified": "2026-08-18"},
            ],
        )
        alias_p = _write_csv(
            tmp_path / "aliases.csv",
            ["source_label", "source", "polity_code"],
            [
                {"source_label": "Djibouti", "source": "iia", "polity_code": "FRS-1884-1977"},
                # Blank source is wildcard -> matches iia/australia!
                {"source_label": "Australia", "source": "", "polity_code": "AUS-1901-2025"},
                {"source_label": "Australia", "source": "", "polity_code": "AUS-1800-1901"},
            ],
        )
        _write_text(tmp_path / "wiki/polities/frs-1884-1977.md", "# Djibouti\n")
        out_p = tmp_path / "source_flow_flags.csv"

        monkeypatch.setattr(wsff, "REPO", str(tmp_path))
        monkeypatch.setattr(wsff, "STATE", str(state_p))
        monkeypatch.setattr(wsff, "ALIAS", str(alias_p))
        monkeypatch.setattr(wsff, "OUT", str(out_p))

        assert wsff.main([]) == 0
        assert wsff.main(["--check"]) == 0
        with out_p.open(encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
        assert len(rows) == 3
        by_lbl = {r["label_pattern"]: r for r in rows}
        assert by_lbl["djibouti"]["polity_code"] == "FRS-1884-1977"
        assert by_lbl["djibouti"]["wiki_page"] == "wiki/polities/frs-1884-1977.md"
        # Wildcard source resolved both AUS polities, sorted, and ambiguous multi-polity -> empty wiki_page
        assert by_lbl["australia"]["polity_code"] == "AUS-1800-1901;AUS-1901-2025"
        assert by_lbl["australia"]["wiki_page"] == ""
        assert by_lbl["*"]["polity_code"] == ""

    def test_source_flow_flags_check_names_added_removed_and_changed_keys(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ):
        state_cols = ["source", "label_pattern", "item_pattern", "flow_type", "origin_iso3", "verified"]
        state_p = _write_csv(
            tmp_path / "state.csv",
            state_cols,
            [
                {"source": "iia", "label_pattern": "djibouti", "item_pattern": "coffee", "flow_type": "entrepot_transit", "origin_iso3": "ETH", "verified": "2026-08-17"},
                {"source": "iia", "label_pattern": "aden", "item_pattern": "tea", "flow_type": "entrepot_transit", "origin_iso3": "IND", "verified": "2026-08-17"},
            ],
        )
        out_p = _write_csv(
            tmp_path / "out.csv",
            list(wsff.COLUMNS),
            [
                {"source": "iia", "label_pattern": "djibouti", "item_pattern": "coffee", "flow_type": "entrepot_transit", "polity_code": "", "origin_iso3": "KEN", "wiki_page": "", "verified": "2026-08-17"},
                {"source": "iia", "label_pattern": "stale", "item_pattern": "sugar", "flow_type": "entrepot_transit", "polity_code": "", "origin_iso3": "", "wiki_page": "", "verified": "2026-08-17"},
            ],
        )
        monkeypatch.setattr(wsff, "REPO", str(tmp_path))
        monkeypatch.setattr(wsff, "STATE", str(state_p))
        monkeypatch.setattr(wsff, "ALIAS", str(tmp_path / "no_alias.csv"))
        monkeypatch.setattr(wsff, "OUT", str(out_p))

        assert wsff.main(["--check"]) == 1
        out = capsys.readouterr().out
        assert "only in the published file: iia|stale|sugar" in out
        assert "only in state: iia|aden|tea" in out
        assert "differing: iia|djibouti|coffee" in out

    def test_feature_index_preserves_file_row_order_areas_and_iso_dates(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        src_rel = "data/geodata/idx_src.gpkg"
        _write_ogr_gpkg(
            tmp_path / src_rel,
            "src",
            [
                ("gwcode", ogr.OFTInteger),
                ("syr", ogr.OFTInteger),
                ("eyr", ogr.OFTInteger),
                ("sdate", ogr.OFTString),
                ("edate", ogr.OFTString),
            ],
            [
                ({"gwcode": 99, "syr": 1900, "eyr": 1910, "sdate": "1900/01/01", "edate": "1910/12/31"}, _rect_poly(0, 0, 1, 1)),
                ({"gwcode": 7, "syr": 1920, "eyr": 1930, "sdate": "1920/05/01", "edate": "1930/06/15"}, _rect_poly(0, 0, 2, 2)),
                ({"gwcode": 7, "syr": 1910, "eyr": 1920, "sdate": "1910/01/01", "edate": "1920/04/30"}, _rect_poly(0, 0, 1, 1)),
            ],
        )
        sources_p = _write_text(
            tmp_path / "scripts/sources.yaml",
            yaml.safe_dump({
                "sources": {
                    "s1": {
                        "file": src_rel, "id_column": "gwcode", "id_type": "int",
                        "temporal": {"start_column": "syr", "end_column": "eyr", "start_date_column": "sdate", "end_date_column": "edate"},
                    }
                }
            }),
        )
        csv_p = _write_csv(
            tmp_path / "data/final/polities_database.csv",
            ["polity_code", "polygon_source", "polygon_feature_id"],
            [{"polity_code": "A-1910-1920", "polygon_source": "s1", "polygon_feature_id": "7"}],
        )
        out_p = tmp_path / "data/final/polygon_feature_index.csv"
        monkeypatch.setattr(wfi, "REPO", str(tmp_path))
        monkeypatch.setattr(wfi, "SOURCES", str(sources_p))
        monkeypatch.setattr(wfi, "CSV_PATH", str(csv_p))
        monkeypatch.setattr(wfi, "OUT", str(out_p))

        assert wfi.main([]) == 0
        assert wfi.main(["--check"]) == 0
        with out_p.open(encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
        # Unreferenced fid=99 excluded; fid=7 rows preserve exact file row_order (1 then 2, NOT sorted by year!)
        assert [(r["feature_id"], r["row_order"], r["start_year"], r["start_date"], r["end_date"]) for r in rows] == [
            ("7", "1", "1920", "1920-05-01", "1930-06-15"),
            ("7", "2", "1910", "1910-01-01", "1920-04-30"),
        ]
        assert float(rows[0]["area_km2"]) > float(rows[1]["area_km2"]) > 0

    def test_feature_index_unknown_source_does_not_skip_check(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
    ):
        sources_p = _write_text(tmp_path / "scripts/sources.yaml", yaml.safe_dump({"sources": {}}))
        csv_p = _write_csv(
            tmp_path / "data/final/polities_database.csv",
            ["polity_code", "polygon_source", "polygon_feature_id"],
            [{"polity_code": "A-1900-2000", "polygon_source": "no-such-source", "polygon_feature_id": "1"}],
        )
        out_p = _write_text(tmp_path / "data/final/polygon_feature_index.csv", "stale\n")
        monkeypatch.setattr(wfi, "REPO", str(tmp_path))
        monkeypatch.setattr(wfi, "SOURCES", str(sources_p))
        monkeypatch.setattr(wfi, "CSV_PATH", str(csv_p))
        monkeypatch.setattr(wfi, "OUT", str(out_p))

        # Must NOT skip in CI; must fail because committed file is stale
        assert wfi.main(["--check"]) == 1
        assert "stale" in capsys.readouterr().out

    def test_stated_area_basis_flag_classification_and_numeric_tolerance_check(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        fake_analysis = {
            "ours": {"A-1900-2000": 1000.0, "B-1900-2000": 2000.0, "C-1900-2000": 1000.0},
            "names": {"A-1900-2000": "Alpha", "B-1900-2000": "Beta", "C-1900-2000": "Gamma"},
            "per_source": {
                ("A-1900-2000", "iia"): {"stated": 950.0, "statements": 2, "editions": ["1930"], "labels": ["Alpha"], "digit_error_suspect": False},
                ("B-1900-2000", "iia"): {"stated": 1000.0, "statements": 1, "editions": ["1930"], "labels": ["Beta"], "digit_error_suspect": False},
                ("C-1900-2000", "fao"): {"stated": 10000.0, "statements": 1, "editions": ["1952"], "labels": ["Gamma"], "digit_error_suspect": True},
            },
        }
        dest = tmp_path / "source_stated_area_basis.csv"
        monkeypatch.setattr(wsab, "REPO", str(tmp_path))
        monkeypatch.setattr(wsab, "DEST", str(dest))
        monkeypatch.setattr(wsab.V, "analyse", lambda: fake_analysis)
        monkeypatch.setattr(wsab.V, "BASELINE", {})
        monkeypatch.setattr(wsab.V, "SOURCE_NOTES", {})

        assert wsab.main([]) == 0
        assert wsab.main(["--check"]) == 0
        with dest.open(encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
        flags = {r["polity_code"]: r["basis_flag"] for r in rows}
        assert flags == {
            "A-1900-2000": "agrees",
            "B-1900-2000": "review",
            "C-1900-2000": "source_figure_suspect",
        }

        # Tiny PROJ jitter (0.1% <= 0.5% tolerance) still passes --check
        jittered = [dict(r) for r in rows]
        jittered[0]["polygon_area_km2"] = "1001"
        _write_csv(dest, wsab.COLUMNS, jittered)
        assert wsab.main(["--check"]) == 0

        # Large drift (5% > 0.5% tolerance) fails --check
        drifted = [dict(r) for r in rows]
        drifted[0]["polygon_area_km2"] = "1050"
        _write_csv(dest, wsab.COLUMNS, drifted)
        assert wsab.main(["--check"]) == 1

    def test_stated_area_basis_note_precedence_and_whitespace_normalization(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        fake_analysis = {
            "ours": {"A-1900-2000": 2000.0, "B-1900-2000": 2000.0},
            "names": {"A-1900-2000": "Alpha", "B-1900-2000": "Beta"},
            "per_source": {
                ("A-1900-2000", "iia"): {"stated": 1000.0, "statements": 1, "editions": ["1930"], "labels": ["Alpha"], "digit_error_suspect": False},
                ("B-1900-2000", "fao"): {"stated": 1000.0, "statements": 1, "editions": ["1952"], "labels": ["Beta"], "digit_error_suspect": False},
            },
        }
        monkeypatch.setattr(wsab.V, "analyse", lambda: fake_analysis)
        monkeypatch.setattr(wsab.V, "BASELINE", {("A-1900-2000", "iia"): "Baseline\n  wins   here"})
        monkeypatch.setattr(wsab.V, "SOURCE_NOTES", {
            ("A-1900-2000", "iia"): "Should not win",
            ("B-1900-2000", "fao"): "Source\tnote\nfallback",
        })
        rows = wsab.build()
        notes = {r["polity_code"]: r["note"] for r in rows}
        assert notes["A-1900-2000"] == "Baseline wins here"
        assert notes["B-1900-2000"] == "Source note fallback"

    def test_common_load_baseline_and_atomic_write_invariants(self, tmp_path: Path):
        assert _common.load_baseline(tmp_path / "does_not_exist.txt") == set()
        bl = _write_text(
            tmp_path / "baseline.txt",
            "\ufeff# header comment\n\n  CODE-1  # inline note\nCODE-2\nCODE-1  # duplicate\n",
        )
        assert _common.load_baseline(bl) == {"CODE-1", "CODE-2"}

        target = tmp_path / "nested" / "sub" / "out.txt"
        _common.atomic_write_text(target, "first\nline\n")
        assert target.read_bytes() == b"first\nline\n"
        _common.atomic_write_text(target, "second\nline\n")
        assert target.read_bytes() == b"second\nline\n"
        # No stray .tmp files left behind
        assert [p.name for p in target.parent.iterdir()] == ["out.txt"]
