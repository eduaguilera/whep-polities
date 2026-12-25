#!/usr/bin/env python3
"""Hold the repo to ONE canonical area convention, and keep spherical s2 measurable (issue 569, #600).

Published `polygon_area_km2` (and `computed_polygon_area_km2`) is deterministically computed on the
WGS84 ellipsoid via `pyproj.Geod(ellps="WGS84")` (schema version 3, WP-P6b), which agrees with
WGS84 equal-area projection `ESRI:54034` to ~0.001% median while avoiding cylindrical projection
straight-line distortion.

Meanwhile spherical s2 (`repair_s2_polygons.geodesic_area_km2`, sphere R=6,371,010 m) differs
monotonically with latitude (-0.43% at the equator to +0.60% above 60 deg) because of WGS84
ellipsoidal flattening relative to the s2 sphere.

This gate holds both invariants:
  A & B. Both WGS84 ellipsoidal and spherical s2 areas remain measurable and retain their
         documented latitude signature.
  C.     Published `polygon_area_km2` tracks the canonical WGS84 ellipsoidal geodesic convention
         and refuses to silently drift onto the spherical s2 convention.
"""
from __future__ import annotations

import math
import os
import statistics
import sys
import warnings

warnings.filterwarnings("ignore")

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GPKG = os.path.join(REPO, "data/final/polities_database.gpkg")

# Arm A. Measured over WGS84 ellipsoidal (ESRI:54034) vs spherical s2: median ~0.999, spread ~0.013.
MEDIAN_LO, MEDIAN_HI = 0.9950, 1.0000
MAX_SPREAD = 0.020

# Arm C. Published `polygon_area_km2` follows the canonical WGS84 ellipsoidal geodesic convention
# (`geodesic_wgs84`): median deviation from WGS84 geodesic is ~0.00000 vs ~0.00284 from spherical s2.
MAX_WGS84_MEDIAN_DEV = 0.0005
MIN_CONVENTION_MARGIN = 2.0

LAT_BANDS = [(0, 10), (10, 20), (20, 30), (30, 40), (40, 50), (50, 60), (60, 90)]


def _wgs84_geodesic_km2(geom, geod) -> float:
    if geom is None or geom.is_empty:
        return 0.0
    gtype = geom.geom_type
    if gtype == "Polygon":
        ext_lons, ext_lats = geom.exterior.xy
        ext = abs(geod.polygon_area_perimeter(ext_lons, ext_lats)[0]) if len(ext_lons) >= 3 else 0.0
        holes = sum(
            abs(geod.polygon_area_perimeter(*r.xy)[0])
            for r in geom.interiors
            if len(r.coords) >= 3
        )
        return max(ext - holes, 0.0) / 1e6
    if gtype in ("MultiPolygon", "GeometryCollection"):
        return sum(_wgs84_geodesic_km2(part, geod) for part in geom.geoms)
    return 0.0


def main() -> int:
    try:
        import geopandas as gpd
        import pyproj
    except ImportError as exc:
        print(f"FAIL: geopandas/pyproj unavailable ({exc})")
        return 1
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    try:
        from repair_s2_polygons import geodesic_area_km2 as s2_area_km2
    except ImportError as exc:
        print(f"FAIL: the spherical s2 side is unreachable ({exc}). Both conventions must be "
              "measurable here, or this gate cannot tell which one the published figures follow")
        return 1

    if not os.path.exists(GPKG):
        print(f"FAIL: {os.path.relpath(GPKG, REPO)} missing; run scripts/build_database.py first")
        return 1

    geod = pyproj.Geod(ellps="WGS84")
    frame = gpd.read_file(GPKG)
    frame = frame[frame.geometry.notna() & ~frame.geometry.is_empty].copy()
    projected = frame.to_crs("ESRI:54034").geometry.area / 1e6
    lat = frame.geometry.centroid.y.abs()

    rows = []
    for idx, r in frame.iterrows():
        p = float(projected.loc[idx])
        w = float(_wgs84_geodesic_km2(r.geometry, geod))
        try:
            g = float(s2_area_km2(r.geometry))
        except Exception:
            continue
        if (
            math.isfinite(p)
            and math.isfinite(w)
            and math.isfinite(g)
            and p > 0
            and w > 0
            and g > 0
        ):
            rows.append((float(lat.loc[idx]), p / g, r["polity_code"], p, w, g))
    if not rows:
        print("FAIL: no polygon could be measured both ways")
        return 1

    problems = []
    ratios = [x[1] for x in rows]
    med, lo, hi = statistics.median(ratios), min(ratios), max(ratios)
    print(f"{len(rows)} polygons measured both ways")
    print(f"A. projected/s2 median {med:.5f} (envelope {MEDIAN_LO}-{MEDIAN_HI}), "
          f"spread {lo:.5f}-{hi:.5f}")
    if not MEDIAN_LO <= med <= MEDIAN_HI:
        problems.append(
            f"projected/s2 median is {med:.5f}, outside {MEDIAN_LO}-{MEDIAN_HI}. One of the two "
            f"measurements has changed what it computes -- the gap between the conventions is about "
            f"0.4% and this envelope is wider than any polygon edit should move it")
    if hi - lo > MAX_SPREAD:
        problems.append(f"the two conventions now span {hi - lo:.4f}, above {MAX_SPREAD}")

    print("B. by |centroid latitude| -- the WGS84-ellipsoid-versus-s2-sphere signature:")
    medians = []
    for b0, b1 in LAT_BANDS:
        v = [
            x[1]
            for x in rows
            if (b0 <= x[0] <= b1 if b1 == 90 else b0 <= x[0] < b1)
        ]
        if len(v) < 5:
            continue
        m = statistics.median(v)
        medians.append(((b0, b1), m, len(v)))
        print(f"     {b0:2}-{b1:2} deg  n={len(v):4}  median {m:.5f}")
    if len(medians) < 2:
        problems.append(
            f"only {len(medians)} latitude band(s) have >= 5 polygons, so monotonicity across "
            "latitude bands could not be verified"
        )
    breaks = [f"{a[0][0]}-{a[0][1]} ({a[1]:.5f}) > {b[0][0]}-{b[0][1]} ({b[1]:.5f})"
              for a, b in zip(medians, medians[1:]) if a[1] > b[1]]
    if breaks:
        problems.append(
            "the ratio no longer rises monotonically with latitude, which is the signature that "
            "identifies the ellipsoidal-versus-spherical difference rather than a bug in "
            "either method: " + "; ".join(breaks[:3]))

    # PUBLISHED AREAS COME FROM THE GEOPACKAGE, not the CSV, so both numbers come from one artefact.
    published = {}
    for _, r in frame.iterrows():
        try:
            v = float(r.get("polygon_area_km2"))
        except (TypeError, ValueError):
            continue
        if math.isfinite(v) and v > 0:
            published[r["polity_code"]] = v
    dw = [abs(published[c] / w - 1) for _, _, c, _, w, _ in rows if c in published]
    dg = [abs(published[c] / g - 1) for _, _, c, _, _, g in rows if c in published]
    if not dw:
        problems.append("no polity publishes polygon_area_km2, so which convention they follow cannot be read")
    else:
        mw, mg = statistics.median(dw), statistics.median(dg)
        near_w = sum(1 for x in dw if x <= 0.001)
        near_g = sum(1 for x in dg if x <= 0.001)
        print(f"C. {len(dw)} published polygon_area_km2 values: median deviation {mw:.5f} from "
              f"WGS84_GEODESIC, {mg:.5f} from spherical s2; within 0.1% {near_w} vs {near_g}")
        if mw > MAX_WGS84_MEDIAN_DEV or mg / max(mw, 1e-9) < MIN_CONVENTION_MARGIN:
            problems.append(
                f"published polygon_area_km2 values no longer track the WGS84 geodesic convention "
                f"by a clear margin ({mg:.5f} s2 sphere vs {mw:.5f} WGS84 geodesic, ratio "
                f"{mg / max(mw, 1e-9):.2f}x, needs {MIN_CONVENTION_MARGIN}x and mw <= "
                f"{MAX_WGS84_MEDIAN_DEV}). Either the published figures were recomputed on "
                f"spherical s2 or the convention drifted")

    if problems:
        print(f"\nFAIL: {len(problems)} problem(s)\n")
        for p in problems:
            print("  " + p)
        return 1
    print("\nPASS: both conventions measurable, their difference is the documented latitude "
          "signature, and published polygon_area_km2 follows the WGS84 geodesic convention")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
