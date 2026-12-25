#!/usr/bin/env python3
"""Deterministically repair modern microstate and pre-1990 cross-source slivers (issue #143).

Follows the zero-drift surgical GeoPackage update pattern established by
scripts/apply_enclave_topology_197_143.py and scripts/apply_cliopatria_slivers_143.py:

  1. Modern microstates (`AND`, `LIE`):
     - Rebind `AND-1800-2025` from coarse 13-vertex `cshapes-europe/232` (498.17 km2,
       +6.53% vs official 467.63 km2) to `eurostat-gisco-countries/AND` (466.12 km2 raw /
       460.75 km2 shipped, -0.32% / -1.47%).
     - Carve always-foreign `AND-1800-2025` out of CShapes 2.0 neighbors `FRA-1919-2025`,
       `FRA-1871-1919`, and `ESP-1800-2025`, and always-foreign `LIE-1800-2025` out of
       `CHE-1800-2025`, `AUT-1919-2025`, `AUT-1918-1919`, and `AUH-1908-1918` while
       preserving every untouched outer vertex verbatim. Eliminates all four remaining
       modern non-disputed cross-source slivers (`AND/FRA`, `AND/ESP`, `CHE/LIE`,
       `AUT/LIE`) to 0.000 km2.
  2. Pre-1990 mechanical cross-source rebindings:
     - Rebind 9 post-1886 `cshapes-europe` polities (`DEU-1871-1919`, `ROU-1859-1913`,
       `BGR-1885-1913`, `GRC-1881-1913`, `MNE-1878-1913`, `DNK-1864-1920`,
       `SNW-1814-1905`, `SER-1913-1918`, `SER-1918-1945`; IoU 0.968-0.994, area delta
       <= 0.20%) and `SWE-1814-1905` (`gadm-4.1-adm0` proxy) onto `cshapes-2.0`, cutting
       cross-source neighbor slivers by ~4,925 km2 (-95.7%).
     - Rebuild `FID-1887-1954` as CShapes 2.0 union `KHM (811) U LAO (812) U VNM (815)`
       at 1920 (735,872 km2 raw vs IIA 1933/38 stated 740,400 km2, -0.61%), plus direct
       constructed dependent `BURIC-1934-1954`, eliminating 6,950 km2 of Cliopatria
       slivers against China and Thailand and ~1,000 km2 against KGW-1898-1945.
  3. Copy WKB verbatim for every other polity and assert 0 unintended WKB SHA256 drift.
  4. Update `data/final/polygon_feature_index.csv` and re-run all offline publishers plus
     `44_border_stability.py` and `04_territory_basis.py`.

Usage:
  python3 scripts/apply_microstate_slivers_143.py [--geodata-dir PATH] [--gisco-path PATH]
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
from repair_s2_polygons import repair_wkb, s2_failure  # noqa: E402

EQUAL_AREA_ESRI = "ESRI:54034"
EQUAL_AREA_CEA = "+proj=cea +lat_ts=0 +lon_0=0 +units=m"
ALREADY_CLEAN_KM2 = 0.005

CSHAPES_REBINDS: dict[str, tuple[int, int]] = {
    "DEU-1871-1919": (255, 1886),
    "ROU-1859-1913": (360, 1886),
    "BGR-1885-1913": (355, 1886),
    "GRC-1881-1913": (350, 1886),
    "MNE-1878-1913": (341, 1886),
    "DNK-1864-1920": (390, 1886),
    "SNW-1814-1905": (380, 1886),
    "SER-1913-1918": (340, 1916),
    "SER-1918-1945": (340, 1916),
    "SWE-1814-1905": (380, 1906),
}

# (polity_code, microstate_code, builder_name)
CARVED_NEIGHBORS: tuple[tuple[str, str, str], ...] = (
    ("FRA-1919-2025", "AND-1800-2025", "build_fra_1919_2025"),
    ("FRA-1871-1919", "AND-1800-2025", "build_fra_1871_1919"),
    ("ESP-1800-2025", "AND-1800-2025", "build_esp_1800_2025"),
    ("CHE-1800-2025", "LIE-1800-2025", "build_che_1800_2025"),
    ("AUT-1919-2025", "LIE-1800-2025", "build_aut_1919_2025"),
    ("AUT-1918-1919", "LIE-1800-2025", "build_aut_1918_1919"),
    ("AUH-1908-1918", "LIE-1800-2025", "build_auh_1908_1918"),
)

CONSTRUCTED_REBUILDS: tuple[tuple[str, str], ...] = (
    ("FID-1887-1954", "build_fid_1887_1954"),
    ("BURIC-1934-1954", "build_buric_1934_1954"),
)


def _cea_area_km2(raw_ogr: ogr.Geometry) -> float:
    src = osr.SpatialReference()
    src.ImportFromEPSG(4326)
    src.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    tgt = osr.SpatialReference()
    tgt.ImportFromProj4(EQUAL_AREA_CEA)
    gg = raw_ogr.Clone()
    gg.Transform(osr.CoordinateTransformation(src, tgt))
    return round(gg.GetArea() / 1e6, 1)


def _to_ogr_mp(sh_geom) -> ogr.Geometry:
    if sh_geom.geom_type == "GeometryCollection":
        polys = [
            p
            for p in sh_geom.geoms
            if p.geom_type in ("Polygon", "MultiPolygon") and not p.is_empty
        ]
        sh_geom = shapely.unary_union(polys)
    g = ogr.CreateGeometryFromWkb(shapely.to_wkb(sh_geom))
    if g.GetGeometryType() != ogr.wkbMultiPolygon:
        g = ogr.ForceToMultiPolygon(g)
    return g


def _finalize_ogr(og: ogr.Geometry) -> bytes:
    og = bd.densify_planar_edges(og, spherical_edges.DEFAULT_TOLERANCE_DEG)
    if og.GetGeometryType() != ogr.wkbMultiPolygon:
        og = ogr.ForceToMultiPolygon(og)
    fixed = repair_wkb(bytes(og.ExportToWkb()))
    if fixed is not None:
        og = ogr.CreateGeometryFromWkb(fixed)
    if not og.IsValid():
        og = bd._polygonal_only(og.MakeValid())
    if og is None or og.IsEmpty():
        raise ValueError("Finalized geometry is empty")
    if og.GetGeometryType() != ogr.wkbMultiPolygon:
        og = ogr.ForceToMultiPolygon(og)
    wkb = bytes(og.ExportToWkb())
    sh = shapely.from_wkb(wkb)
    if not sh.is_valid:
        raise ValueError("Finalized geometry is GEOS-invalid")
    s2f = s2_failure(sh)
    if s2f is not None:
        raise ValueError(f"Finalized geometry fails s2: {s2f}")
    return wkb


def _finalize_target(raw_ogr: ogr.Geometry, label: str) -> tuple[bytes, float]:
    """Simplify at 0.01 deg (walking down ladder if needed), densify, s2-repair, validate."""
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
        try:
            wkb = _finalize_ogr(og)
        except ValueError:
            continue
        print(f"  {label:20}: tol={tol:g}, raw_cea={raw_cea:,.1f} km2")
        return wkb, raw_cea
    raise RuntimeError(f"{label}: failed to produce valid s2-loadable geometry")


def _eq_overlap_km2(a_sh, b_sh) -> float:
    gs = gpd.GeoSeries([a_sh, b_sh], crs="EPSG:4326").to_crs(EQUAL_AREA_ESRI)
    return float(gs.iloc[0].buffer(0).intersection(gs.iloc[1].buffer(0)).area / 1e6)


def _subtract_if_needed(base_wkb: bytes, sub_wkb: bytes, label: str) -> bytes:
    base_sh = shapely.from_wkb(base_wkb)
    sub_sh = shapely.from_wkb(sub_wkb)
    before = _eq_overlap_km2(base_sh, sub_sh)
    if before <= ALREADY_CLEAN_KM2:
        print(f"  {label:20}: already clean ({before:.5f} km2)")
        return base_wkb
    diff = shapely.make_valid(base_sh.difference(sub_sh))
    wkb = _finalize_ogr(_to_ogr_mp(diff))
    after = _eq_overlap_km2(shapely.from_wkb(wkb), sub_sh)
    if after > ALREADY_CLEAN_KM2:
        raise RuntimeError(f"{label}: residual overlap {after:.5f} km2 after carve")
    print(f"  {label:20}: carved overlap {before:.3f} -> {after:.5f} km2")
    return wkb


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


def _load_gisco_feature(gisco_path: Path, iso3: str) -> tuple[ogr.Geometry, int]:
    ds = ogr.Open(str(gisco_path))
    if ds is None:
        raise FileNotFoundError(f"Cannot open {gisco_path}")
    lyr = ds.GetLayer(0)
    for order, feat in enumerate(lyr):
        if feat.GetField("ISO3_CODE") == iso3:
            return feat.GetGeometryRef().Clone(), order
    raise LookupError(f"GISCO missing ISO3_CODE={iso3}")


def _read_orig_wkbs() -> dict[str, bytes | None]:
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
    return orig_wkb


def _build_targets(
    geodata_dir: Path, gisco_path: Path, orig_wkb: dict[str, bytes | None]
) -> tuple[dict[str, bytes], dict[str, float], tuple[int, float], list[str]]:
    cshapes_shp = geodata_dir / "cshapes-2.0" / "CShapes-2.0.shp"
    if not cshapes_shp.exists():
        raise FileNotFoundError(f"Missing {cshapes_shp}")
    if not gisco_path.exists():
        raise FileNotFoundError(f"Missing {gisco_path}")

    target_wkbs: dict[str, bytes] = {}
    constructed_raw_cea: dict[str, float] = {}

    # 1. Andorra from Eurostat GISCO 2024
    raw_and, and_order = _load_gisco_feature(gisco_path, "AND")
    and_wkb, and_raw_cea = _finalize_target(raw_and, "AND-1800-2025")
    target_wkbs["AND-1800-2025"] = and_wkb
    gisco_and_meta = (and_order, and_raw_cea)

    # 2. Pre-1990 CShapes 2.0 rebindings
    for code, (gw, yr) in CSHAPES_REBINDS.items():
        raw_g = _load_cshapes_feature(cshapes_shp, gw, yr)
        wkb, _ = _finalize_target(raw_g, code)
        target_wkbs[code] = wkb

    # 3. Constructed rebuilds + raw CEA for carved neighbors via constructed/build.py
    created_links: list[Path] = []
    created_dirs: list[Path] = []
    try:
        for slug in ("cshapes-2.0", "cliopatria", "gadm-4.1"):
            dest = REPO / "data" / "geodata" / slug
            src = geodata_dir / slug
            if not dest.exists():
                if not src.exists():
                    raise FileNotFoundError(f"Missing raw geodata subdir {src}")
                dest.parent.mkdir(parents=True, exist_ok=True)
                os.symlink(str(src), str(dest))
                created_links.append(dest)

        gisco_dest = REPO / "data" / "geodata" / "eurostat-gisco-countries" / "countries_2024.geojson"
        if not gisco_dest.exists():
            if not gisco_dest.parent.exists():
                gisco_dest.parent.mkdir(parents=True, exist_ok=True)
                created_dirs.append(gisco_dest.parent)
            os.symlink(str(gisco_path.resolve()), str(gisco_dest))
            created_links.append(gisco_dest)

        sys.path.insert(0, str(REPO / "scripts" / "sources" / "constructed"))
        import build as cbuild  # noqa: E402

        builders_order = [entry[0] for entry in cbuild.BUILDERS]

        # FID-1887-1954 and BURIC-1934-1954
        for code, fn_name in CONSTRUCTED_REBUILDS:
            raw_g = getattr(cbuild, fn_name)()
            wkb, raw_cea = _finalize_target(raw_g, code)
            target_wkbs[code] = wkb
            constructed_raw_cea[code] = raw_cea

        # Carved microstate neighbors: subtract shipped AND / LIE from existing shipped WKB
        # so every unrelated border stays bit-identical, and measure raw CEA from build.py.
        micro_wkbs = {
            "AND-1800-2025": and_wkb,
            "LIE-1800-2025": orig_wkb["LIE-1800-2025"],
        }
        for code, micro_code, fn_name in CARVED_NEIGHBORS:
            raw_g = getattr(cbuild, fn_name)()
            constructed_raw_cea[code] = _cea_area_km2(raw_g)
            base_wkb = orig_wkb[code]
            if base_wkb is None:
                raise RuntimeError(f"Missing existing WKB for {code}")
            target_wkbs[code] = _subtract_if_needed(
                base_wkb, micro_wkbs[micro_code], code
            )
    finally:
        for link in created_links:
            if link.is_symlink():
                os.unlink(link)
        for d in reversed(created_dirs):
            try:
                d.rmdir()
            except OSError:
                pass

    return target_wkbs, constructed_raw_cea, gisco_and_meta, builders_order


def _update_gpkg_and_csv(
    orig_wkb: dict[str, bytes | None], target_wkbs: dict[str, bytes]
) -> dict[str, float]:
    print("\nStep 2: Surgical GeoPackage update (zero drift on untouched polities)...")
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
    constructed_raw_cea: dict[str, float],
    gisco_and_meta: tuple[int, float],
    builders_order: list[str],
) -> None:
    print("\nStep 3: Updating data/final/polygon_feature_index.csv...")
    with open(INDEX_PATH, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        fields = list(reader.fieldnames)
        idx_rows = list(reader)

    # Update/insert constructed entries keyed by exact BUILDERS row_order.
    order_map = {code: idx for idx, code in enumerate(builders_order)}
    by_src: dict[str, list[dict]] = {}
    for r in idx_rows:
        by_src.setdefault(r["source"], []).append(r)

    # Constructed source
    existing_con = {r["feature_id"]: r for r in by_src.get("constructed", [])}
    for code, raw_cea in constructed_raw_cea.items():
        existing_con[code] = {
            "source": "constructed",
            "feature_id": code,
            "row_order": str(order_map[code]),
            "start_year": "",
            "end_year": "",
            "area_km2": str(raw_cea),
            "start_date": "",
            "end_date": "",
        }
    by_src["constructed"] = sorted(
        existing_con.values(), key=lambda r: int(r["row_order"])
    )

    # Eurostat GISCO countries source
    and_order, and_raw_cea = gisco_and_meta
    existing_gisco = {
        r["feature_id"]: r for r in by_src.get("eurostat-gisco-countries", [])
    }
    existing_gisco["AND"] = {
        "source": "eurostat-gisco-countries",
        "feature_id": "AND",
        "row_order": str(and_order),
        "start_year": "",
        "end_year": "",
        "area_km2": str(and_raw_cea),
        "start_date": "",
        "end_date": "",
    }
    by_src["eurostat-gisco-countries"] = sorted(
        existing_gisco.values(), key=lambda r: int(r["row_order"])
    )

    out_rows: list[dict] = []
    for src in sorted(by_src):
        out_rows.extend(by_src[src])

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
    print(
        f"  Updated {len(constructed_raw_cea)} constructed rows + eurostat-gisco-countries/AND "
        f"(row_order={and_order}, area={and_raw_cea}) in {INDEX_PATH.relative_to(REPO)}"
    )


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
    ap.add_argument(
        "--gisco-path",
        default=None,
        help="Path to Eurostat GISCO 2024 countries GeoJSON (defaults under --geodata-dir)",
    )
    args = ap.parse_args()
    geodata_dir = Path(args.geodata_dir)
    gisco_path = (
        Path(args.gisco_path)
        if args.gisco_path
        else geodata_dir / "eurostat-gisco-countries" / "countries_2024.geojson"
    )

    print("Step 1: Building 20 targeted geometries...")
    orig_wkb = _read_orig_wkbs()
    target_wkbs, constructed_raw_cea, gisco_and_meta, builders_order = _build_targets(
        geodata_dir, gisco_path, orig_wkb
    )
    _update_gpkg_and_csv(orig_wkb, target_wkbs)
    _update_feature_index(constructed_raw_cea, gisco_and_meta, builders_order)
    _run_publishers_and_autoimprove(geodata_dir)
    print("\nDONE: Microstate and pre-1990 sliver repairs applied cleanly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
