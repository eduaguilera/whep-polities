#!/usr/bin/env python3
"""Deterministically rebind the 4 modern Cliopatria polities to CShapes 2.0 (issue #143).

Out of 257 live non-aggregate non-subnational polities in 2015 (and 43 pre-1886-to-2025
continental sovereign states), 168 sovereign states (39/43 pre-1886-to-2025 continental
states) bind CShapes 2.0 while exactly four — MMR-1885-2025, NPL-1816-2025, NLD-1830-2025,
and OMN-1856-2025 — remained on coarse 53-to-185-vertex Cliopatria snapshots (1929-1973),
creating all four Class B LARGE_SLIVERS (15,166.2 km2) and six of the top seven cross-source
Class C tail slivers (2,580.4 km2; 17,746.6 km2 = 87.3% of all modern sliver overlap).

This idempotent, zero-drift runner:
  1. Builds ONLY the 7 targeted geometries (the 4 CShapes 2.0 national rebindings plus their
     3 direct constructed dependents MMR-LWR-1885-1890, BURIC-1934-1954, and HIM4-1913-2025)
     via standard 0.01-degree topology-preserving simplification, spherical-edge
     densification, and s2/GEOS validity checks.
  2. Copies WKB verbatim for every other polity in data/final/polities_database.gpkg and
     asserts 0 unintended WKB SHA256 drift on all untouched polities.
  3. Updates data/final/polygon_feature_index.csv with the exact CShapes 2.0 feature rows
     (gwcodes 775, 790, 210, 698 in shapefile row_order) and updated raw CEA areas for the
     3 constructed dependents.
  4. Re-runs all offline publishers and refreshes border_stability.csv / territory_basis.csv.

Usage:
  python3 scripts/apply_cliopatria_slivers_143.py [--geodata-dir PATH]
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import geopandas as gpd
import shapely
from osgeo import gdal, ogr, osr

ogr.UseExceptions()
osr.UseExceptions()

REPO = Path(__file__).resolve().parent.parent
WIKI_DIR = REPO / "wiki" / "polities"
DATA_FINAL = REPO / "data" / "final"
GPKG_PATH = DATA_FINAL / "polities_database.gpkg"
CSV_PATH = DATA_FINAL / "polities_database.csv"
INDEX_PATH = DATA_FINAL / "polygon_feature_index.csv"

sys.path.insert(0, str(REPO / "scripts"))
import build_database as bd  # noqa: E402
import spherical_edges  # noqa: E402
import write_feature_index as wfi  # noqa: E402
from repair_s2_polygons import repair_wkb, s2_failure  # noqa: E402

EQUAL_AREA_CEA = "+proj=cea +lat_ts=0 +lon_0=0 +units=m"

CSHAPES_REBINDS: dict[str, tuple[int, int]] = {
    "MMR-1885-2025": (775, 1967),
    "NPL-1816-2025": (790, 1929),
    "NLD-1830-2025": (210, 1950),
    "OMN-1856-2025": (698, 1973),
}
CONSTRUCTED_DEPENDENTS = ("MMR-LWR-1885-1890", "BURIC-1934-1954", "HIM4-1913-2025")


def _cea_area_km2(raw_ogr: ogr.Geometry) -> float:
    src = osr.SpatialReference()
    src.ImportFromEPSG(4326)
    src.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    tgt = osr.SpatialReference()
    tgt.ImportFromProj4(EQUAL_AREA_CEA)
    gg = raw_ogr.Clone()
    gg.Transform(osr.CoordinateTransformation(src, tgt))
    return round(gg.GetArea() / 1e6, 1)


def _finalize_target(raw_ogr: ogr.Geometry, label: str) -> tuple[bytes, float]:
    """Simplify at 0.01 deg (falling down ladder if needed), densify, s2-repair, validate."""
    if raw_ogr.GetGeometryType() != ogr.wkbMultiPolygon:
        raw_ogr = ogr.ForceToMultiPolygon(raw_ogr)
    raw_cea = _cea_area_km2(raw_ogr)
    raw_sh = shapely.make_valid(shapely.from_wkb(bytes(raw_ogr.ExportToWkb())))
    before_area = raw_sh.area

    for tol in (0.01, 0.005, 0.001, 0.0005, 0.0):
        cand_sh = (
            raw_sh
            if tol == 0.0
            else shapely.simplify(raw_sh, tol, preserve_topology=True)
        )
        cand_sh = shapely.make_valid(cand_sh)
        if cand_sh.is_empty:
            continue
        if before_area > 0 and abs(before_area - cand_sh.area) / before_area > 0.02:
            continue
        og = ogr.CreateGeometryFromWkb(shapely.to_wkb(cand_sh))
        og = bd._polygonal_only(og)
        if og is None or og.IsEmpty():
            continue
        og = bd.densify_planar_edges(og, spherical_edges.DEFAULT_TOLERANCE_DEG)
        if og.GetGeometryType() != ogr.wkbMultiPolygon:
            og = ogr.ForceToMultiPolygon(og)
        fixed = repair_wkb(bytes(og.ExportToWkb()))
        if fixed is not None:
            og = ogr.CreateGeometryFromWkb(fixed)
        if not og.IsValid():
            og = bd._polygonal_only(og.MakeValid())
        if og is None or og.IsEmpty():
            continue
        if og.GetGeometryType() != ogr.wkbMultiPolygon:
            og = ogr.ForceToMultiPolygon(og)
        wkb = bytes(og.ExportToWkb())
        sh = shapely.from_wkb(wkb)
        if sh.is_valid and s2_failure(sh) is None:
            print(f"  {label:20}: tol={tol:g}, raw_cea={raw_cea:,.1f} km2")
            return wkb, raw_cea
    raise RuntimeError(f"{label}: failed to produce valid s2-loadable geometry")


def _load_cshapes_feature(shp_path: Path, gwcode: int, year: int) -> ogr.Geometry:
    ds = ogr.Open(str(shp_path))
    if ds is None:
        raise FileNotFoundError(f"Cannot open {shp_path}")
    lyr = ds.GetLayer()
    hits = []
    for feat in lyr:
        if int(feat.GetField("gwcode")) != gwcode:
            continue
        sy, ey = int(feat.GetField("gwsyear")), int(feat.GetField("gweyear"))
        if sy <= year <= ey:
            hits.append(feat.GetGeometryRef().Clone())
    if len(hits) != 1:
        raise LookupError(
            f"CShapes 2.0 expected 1 match for gwcode={gwcode} @{year}, found {len(hits)}"
        )
    return hits[0]


def _build_targets(geodata_dir: Path) -> tuple[dict[str, bytes], dict[str, float]]:
    cshapes_shp = geodata_dir / "cshapes-2.0" / "CShapes-2.0.shp"
    if not cshapes_shp.exists():
        raise FileNotFoundError(f"Missing {cshapes_shp}")

    target_wkbs: dict[str, bytes] = {}
    constructed_raw_cea: dict[str, float] = {}

    for code, (gw, yr) in CSHAPES_REBINDS.items():
        raw_g = _load_cshapes_feature(cshapes_shp, gw, yr)
        wkb, _ = _finalize_target(raw_g, code)
        target_wkbs[code] = wkb

    # Temporarily symlink needed raw geodata subdirs under REPO/data/geodata so
    # scripts/sources/constructed/build.py runs its real builder functions directly.
    needed = ("cshapes-2.0", "cliopatria", "gadm-4.1")
    created_links: list[Path] = []
    try:
        for slug in needed:
            dest = REPO / "data" / "geodata" / slug
            src = geodata_dir / slug
            if not dest.exists():
                if not src.exists():
                    raise FileNotFoundError(f"Missing raw geodata subdir {src}")
                dest.parent.mkdir(parents=True, exist_ok=True)
                os.symlink(str(src), str(dest))
                created_links.append(dest)

        sys.path.insert(0, str(REPO / "scripts" / "sources" / "constructed"))
        import build as cbuild  # noqa: E402

        builders = {
            "MMR-LWR-1885-1890": cbuild.build_mmr_lwr_1885_1890,
            "BURIC-1934-1954": cbuild.build_buric_1934_1954,
            "HIM4-1913-2025": cbuild.build_him4_1913_2025,
        }
        for code in CONSTRUCTED_DEPENDENTS:
            raw_g = builders[code]()
            wkb, raw_cea = _finalize_target(raw_g, code)
            target_wkbs[code] = wkb
            constructed_raw_cea[code] = raw_cea
    finally:
        for link in created_links:
            if link.is_symlink():
                os.unlink(link)

    return target_wkbs, constructed_raw_cea


def _update_gpkg_and_csv(target_wkbs: dict[str, bytes]) -> dict[str, float]:
    print("\nStep 2: Surgical GeoPackage update (zero drift on untouched polities)...")
    ds_in = ogr.Open(str(GPKG_PATH))
    lyr_in = ds_in.GetLayer(0)
    orig_wkb: dict[str, bytes | None] = {}
    for feat in lyr_in:
        code = feat.GetField("polity_code")
        geom = feat.GetGeometryRef()
        orig_wkb[code] = (
            bytes(geom.ExportToWkb())
            if (geom is not None and not geom.IsEmpty())
            else None
        )
    lyr_in = None
    ds_in = None

    orig_sha = {
        c: hashlib.sha256(w).hexdigest() if w is not None else None
        for c, w in orig_wkb.items()
    }

    rows: list[dict] = []
    for page in sorted(p for p in WIKI_DIR.glob("*.md") if not p.name.startswith("_")):
        fm = bd.parse_frontmatter(page)
        if not fm or not fm.get("polity_code"):
            continue
        rows.append(bd.flatten_row(fm))

    final_wkb: dict[str, bytes | None] = {}
    final_areas: dict[str, float] = {}
    for row in rows:
        code = row["polity_code"]
        wkb = target_wkbs.get(code, orig_wkb.get(code))
        final_wkb[code] = wkb
        if wkb is not None:
            area = bd.computed_area_km2(ogr.CreateGeometryFromWkb(wkb))
            if area is not None:
                final_areas[code] = area

    bd.apply_geodesic_polygon_areas(rows, final_areas)

    gdal.SetConfigOption("OGR_CURRENT_DATE", bd.GPKG_FIXED_TIMESTAMP)
    fd, tmp_gpkg = tempfile.mkstemp(
        prefix=".polities_database.", suffix=".tmp.gpkg", dir=str(DATA_FINAL)
    )
    os.close(fd)
    os.unlink(tmp_gpkg)
    try:
        drv = ogr.GetDriverByName("GPKG")
        ds_out = drv.CreateDataSource(tmp_gpkg)
        srs = osr.SpatialReference()
        srs.ImportFromEPSG(4326)
        srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        lyr = ds_out.CreateLayer("polities", srs, ogr.wkbMultiPolygon)
        for col in bd.CSV_COLUMNS:
            ftype = (
                ogr.OFTInteger if col in ("start_year", "end_year") else ogr.OFTString
            )
            lyr.CreateField(ogr.FieldDefn(col, ftype))
        lyr.CreateField(ogr.FieldDefn(bd.COMPUTED_AREA_FIELD, ogr.OFTReal))
        defn = lyr.GetLayerDefn()

        for row in rows:
            code = row["polity_code"]
            f = ogr.Feature(defn)
            for col in bd.CSV_COLUMNS:
                val = row[col]
                if val == "" or val is None:
                    continue
                if col in ("start_year", "end_year"):
                    try:
                        f.SetField(col, int(val))
                    except (ValueError, TypeError):
                        pass
                else:
                    f.SetField(col, str(val))
            wkb = final_wkb.get(code)
            if wkb is not None:
                f.SetGeometry(ogr.CreateGeometryFromWkb(wkb))
                if code in final_areas:
                    f.SetField(bd.COMPUTED_AREA_FIELD, final_areas[code])
            lyr.CreateFeature(f)
        lyr = None
        ds_out = None
        os.replace(tmp_gpkg, GPKG_PATH)
    except BaseException:
        if os.path.exists(tmp_gpkg):
            os.unlink(tmp_gpkg)
        raise

    ds_chk = ogr.Open(str(GPKG_PATH))
    lyr_chk = ds_chk.GetLayer(0)
    after_sha: dict[str, str | None] = {}
    for feat in lyr_chk:
        code = feat.GetField("polity_code")
        geom = feat.GetGeometryRef()
        after_sha[code] = (
            hashlib.sha256(bytes(geom.ExportToWkb())).hexdigest()
            if (geom is not None and not geom.IsEmpty())
            else None
        )
    lyr_chk = None
    ds_chk = None

    untouched = [c for c in orig_sha if c not in target_wkbs]
    drifted = [c for c in untouched if orig_sha[c] != after_sha.get(c)]
    if drifted:
        raise RuntimeError(
            f"UNINTENDED WKB DRIFT on {len(drifted)} untouched polities: {drifted[:10]}"
        )
    print(
        f"  Verified 0/{len(untouched)} unintended WKB SHA256 drift on untouched polities."
    )
    for c in sorted(target_wkbs):
        print(f"  {c:20}: published WGS84 geodesic area = {final_areas[c]:,.2f} km2")

    fd_csv, tmp_csv = tempfile.mkstemp(
        prefix=".polities_database.", suffix=".csv.tmp", dir=str(DATA_FINAL)
    )
    try:
        with os.fdopen(fd_csv, "w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=bd.CSV_COLUMNS, lineterminator="\n")
            w.writeheader()
            for r in rows:
                w.writerow(r)
        os.replace(tmp_csv, CSV_PATH)
    except BaseException:
        if os.path.exists(tmp_csv):
            os.unlink(tmp_csv)
        raise
    return final_areas


def _update_feature_index(
    geodata_dir: Path, constructed_raw_cea: dict[str, float]
) -> None:
    print("\nStep 3: Updating data/final/polygon_feature_index.csv...")
    with open(INDEX_PATH, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        fields = list(reader.fieldnames)
        idx_rows = list(reader)

    # Update raw CEA area for the 3 constructed dependents in place.
    for r in idx_rows:
        if r["source"] == "constructed" and r["feature_id"] in constructed_raw_cea:
            r["area_km2"] = str(constructed_raw_cea[r["feature_id"]])

    # Scan CShapes-2.0.shp in exact shapefile order for gwcodes 775, 790, 210, 698.
    wanted_gws = {str(gw) for gw, _ in CSHAPES_REBINDS.values()}
    shp = geodata_dir / "cshapes-2.0" / "CShapes-2.0.shp"
    ds = ogr.Open(str(shp))
    lyr = ds.GetLayer()
    src_ref = lyr.GetSpatialRef()
    tgt = osr.SpatialReference()
    tgt.ImportFromProj4(EQUAL_AREA_CEA)
    tr = osr.CoordinateTransformation(src_ref, tgt)

    new_cs_rows = []
    for order, feat in enumerate(lyr):
        gw = str(int(feat.GetField("gwcode")))
        if gw not in wanted_gws:
            continue
        gg = feat.GetGeometryRef().Clone()
        gg.Transform(tr)
        new_cs_rows.append(
            {
                "source": "cshapes-2.0",
                "feature_id": gw,
                "row_order": str(order),
                "start_year": str(int(feat.GetField("gwsyear"))),
                "end_year": str(int(feat.GetField("gweyear"))),
                "area_km2": str(round(gg.GetArea() / 1e6, 1)),
                "start_date": wfi._iso_date(feat.GetField("gwsdate")),
                "end_date": wfi._iso_date(feat.GetField("gwedate")),
            }
        )
    lyr = None
    ds = None

    # Replace any existing entries for those 4 gwcodes and keep cshapes-2.0 sorted by row_order.
    before_cs = [r for r in idx_rows if r["source"] < "cshapes-2.0"]
    existing_cs = [
        r
        for r in idx_rows
        if r["source"] == "cshapes-2.0" and r["feature_id"] not in wanted_gws
    ]
    after_cs = [r for r in idx_rows if r["source"] > "cshapes-2.0"]
    merged_cs = sorted(existing_cs + new_cs_rows, key=lambda r: int(r["row_order"]))
    out_rows = before_cs + merged_cs + after_cs

    fd, tmp = tempfile.mkstemp(
        prefix=".polygon_feature_index.", suffix=".csv.tmp", dir=str(DATA_FINAL)
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
            w.writeheader()
            w.writerows(out_rows)
        os.replace(tmp, INDEX_PATH)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    print(f"  Merged {len(new_cs_rows)} cshapes-2.0 rows into {INDEX_PATH.relative_to(REPO)}")


def _run_publishers_and_autoimprove(geodata_dir: Path) -> None:
    print("\nStep 4: Running offline publishers + autoimprove state refresh...")
    publishers = [
        "scripts/write_faostat_area_map.py",
        "scripts/write_label_alias_map.py",
        "scripts/write_iso3_successor_map.py",
        "scripts/write_polity_containment.py",
        "scripts/write_source_flow_flags.py",
        "scripts/write_stated_area_basis.py",
        "scripts/update_wiki_index.py",
        "scripts/write_manifest.py",
    ]
    for pub in publishers:
        subprocess.run([sys.executable, str(REPO / pub)], cwd=str(REPO), check=True)

    cshapes_src = geodata_dir / "cshapes-2.0"
    local_cshapes = REPO / "data" / "geodata" / "cshapes-2.0"
    created_link = False
    try:
        if not local_cshapes.exists() and cshapes_src.exists():
            local_cshapes.parent.mkdir(parents=True, exist_ok=True)
            os.symlink(str(cshapes_src), str(local_cshapes))
            created_link = True
        if local_cshapes.exists():
            subprocess.run(
                [
                    sys.executable,
                    str(REPO / "pipelines/polity-autoimprove/44_border_stability.py"),
                ],
                cwd=str(REPO),
                check=True,
            )
    finally:
        if created_link and local_cshapes.is_symlink():
            os.unlink(local_cshapes)

    subprocess.run(
        [
            sys.executable,
            str(REPO / "pipelines/polity-autoimprove/04_territory_basis.py"),
            "--splice",
            "--allow-collapsed-columns",
        ],
        cwd=str(REPO),
        check=True,
    )


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--geodata-dir",
        default=os.environ.get("WHEP_POLITIES_GEODATA_DIR", str(REPO / "data" / "geodata")),
        help="Path to raw geodata directory containing cshapes-2.0/, cliopatria/, gadm-4.1/",
    )
    args = ap.parse_args()
    geodata_dir = Path(args.geodata_dir)

    print("Step 1: Building 7 targeted geometries...")
    target_wkbs, constructed_raw_cea = _build_targets(geodata_dir)
    _update_gpkg_and_csv(target_wkbs)
    _update_feature_index(geodata_dir, constructed_raw_cea)
    _run_publishers_and_autoimprove(geodata_dir)
    print("\nDONE: Cliopatria-to-CShapes rebinding applied cleanly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
