#!/usr/bin/env python3
"""
Integrate HistoGIS 1860 Habsburg crownlands into Cisleithania and Transleithania polygons.

Source: HistoGIS (ACDH-CH), Austrian Empire Crownlands 1860
URL: https://histogis.acdh.oeaw.ac.at/shp-samples
License: Open access (Austrian public institution, academic use)

Creates two dissolved polygons:
  - AUT-1800-1918 = Cisleithania (Austrian half of Austria-Hungary)
  - HUN-1800-1918 = Transleithania (Hungarian half of Austria-Hungary)

The 1860 shapefile represents boundaries just before the 1866 loss of Venetia
and the 1867 Ausgleich. Since the Ausgleich was constitutional (not territorial),
the crownland boundaries are valid for both the 1800-1867 Austrian Empire period
and the 1867-1918 Dual Monarchy period, with these exceptions:
  - Venetia (feature 12) excluded: lost to Italy 1866
  - Voivodeship of Serbia/Banat (feature 18): formally abolished 1860, merged
    into Hungary — assigned to Transleithania
  - Military Frontier (feature 19): dissolved 1881, incorporated into Croatia
    (Transleithania) — assigned to Transleithania
"""

import os
import sys
import tempfile
from pathlib import Path
from osgeo import ogr, osr

ogr.UseExceptions()
osr.UseExceptions()

REPO_ROOT = Path(__file__).resolve().parents[3]
SHP = (
    REPO_ROOT
    / "data/geodata/histogis-1860-habsburg/crownlands_1860"
    / "austrian_empire_adm2_crownlands_1860.shp"
)
OUT_GPKG = (
    REPO_ROOT
    / "data/geodata/histogis-1860-habsburg/habsburg_cisleithania_transleithania.gpkg"
)

# Crownland index → half assignment
# 'C' = Cisleithania, 'T' = Transleithania, 'X' = exclude
ASSIGNMENTS = {
    0:  ('C', 'Erzherzogtum Österreich unter der Enns'),   # Lower Austria
    1:  ('C', 'Herzogtum Steiermark'),                      # Styria
    2:  ('C', 'Herzogtum Ober- und Niederschlesien'),       # Silesia
    3:  ('C', 'Königreich Dalmatien'),                      # Dalmatia
    4:  ('C', 'Herzogtum Salzburg'),                        # Salzburg
    5:  ('C', 'Königreich Böhmen'),                         # Bohemia
    6:  ('C', 'Markgrafschaft Mähren'),                     # Moravia
    7:  ('C', 'Herzogtum Kärnten'),                         # Carinthia
    8:  ('C', 'Herzogtum Krain'),                           # Carniola
    9:  ('C', 'Erzherzogtum Österreich ob der Enns'),       # Upper Austria
    10: ('T', 'Königreich Ungarn'),                          # Hungary
    11: ('T', 'Großfürstentum Siebenbürgen'),                # Transylvania (merged 1867)
    12: ('X', 'Königreich Venetien'),                        # Venetia — lost 1866, excluded
    13: ('T', 'Königreich Kroatien und Slawonien'),          # Croatia-Slavonia
    14: ('C', 'Küstenland'),                                 # Gorizia, Trieste, Istria
    15: ('C', 'Königreich Galizien und Lodomerien'),         # Galicia
    16: ('C', 'Herzogtum Bukowina'),                         # Bukovina
    17: ('C', 'Gefürstete Grafschaft Tirol mit dem Lande Vorarlberg'),  # Tyrol+Vorarlberg
    18: ('T', 'Woiwodschaft Serbien und Temeser Banat'),     # Banat — merged into Hungary 1860
    19: ('T', 'Militärgrenze'),                              # Military Frontier — Croatia 1881
}


def _only_polygons(geom: ogr.Geometry) -> ogr.Geometry:
    out = ogr.Geometry(ogr.wkbMultiPolygon)

    def _collect(g: ogr.Geometry) -> None:
        t = ogr.GT_Flatten(g.GetGeometryType())
        if t == ogr.wkbPolygon:
            out.AddGeometry(g)
        elif t in (ogr.wkbMultiPolygon, ogr.wkbGeometryCollection):
            for i in range(g.GetGeometryCount()):
                _collect(g.GetGeometryRef(i))

    _collect(geom)
    return out


def _equal_area_km2(geom_wgs84: ogr.Geometry) -> float:
    src = osr.SpatialReference()
    src.ImportFromEPSG(4326)
    src.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    ea = osr.SpatialReference()
    ea.ImportFromEPSG(6933)
    ea.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    g = geom_wgs84.Clone()
    g.Transform(osr.CoordinateTransformation(src, ea))
    return g.GetArea() / 1e6


def reproject_to_wgs84(geom, src_srs):
    if src_srs is None:
        raise ValueError("Source shapefile has no CRS (.prj missing)")
    # Force traditional GIS axis order (lon, lat) for both source and target.
    # Without this, EPSG:4326 uses authority-compliant (lat, lon) which
    # produces swapped coordinates when read by most GIS tools (including R sf).
    src_srs_trad = src_srs.Clone()
    src_srs_trad.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    tgt_srs = osr.SpatialReference()
    tgt_srs.ImportFromEPSG(4326)
    tgt_srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    transform = osr.CoordinateTransformation(src_srs_trad, tgt_srs)
    geom.Transform(transform)
    return geom


def dissolve(geoms):
    if not geoms:
        raise ValueError("Cannot dissolve an empty geometry list")
    union = geoms[0].Clone()
    if not union.IsValid():
        union = union.MakeValid()
    for g in geoms[1:]:
        part = g if g.IsValid() else g.MakeValid()
        union = union.Union(part)
    poly = _only_polygons(union)
    if poly.IsEmpty():
        raise ValueError("Dissolved geometry is empty")
    return poly


def _cleanup_gpkg_tmp(tmp_path: str) -> None:
    for p in (tmp_path, f"{tmp_path}-wal", f"{tmp_path}-shm"):
        if os.path.exists(p):
            os.unlink(p)


def main():
    shp_path = Path(SHP)
    out_path = Path(OUT_GPKG)
    if not shp_path.exists():
        print(f"ERROR: Cannot open {shp_path}", file=sys.stderr)
        sys.exit(1)

    drv = ogr.GetDriverByName("ESRI Shapefile")
    src_ds = drv.Open(str(shp_path), 0)
    if not src_ds:
        print(f"ERROR: Cannot open {shp_path}", file=sys.stderr)
        sys.exit(1)

    src_layer = src_ds.GetLayer()
    src_srs = src_layer.GetSpatialRef()
    if src_srs is None:
        src_ds = None
        print(f"ERROR: {shp_path} has no spatial reference (.prj missing)", file=sys.stderr)
        sys.exit(1)

    cis_geoms = []
    trans_geoms = []

    for feat in src_layer:
        fid = feat.GetFID()
        if fid not in ASSIGNMENTS:
            src_ds = None
            print(f"ERROR: Unexpected feature FID {fid} in {shp_path}", file=sys.stderr)
            sys.exit(1)
        half, label = ASSIGNMENTS[fid]
        raw = feat.GetGeometryRef()
        if raw is None or raw.IsEmpty():
            src_ds = None
            print(f"ERROR: Feature FID {fid} ({label}) has null or empty geometry", file=sys.stderr)
            sys.exit(1)
        geom = reproject_to_wgs84(raw.Clone(), src_srs)
        if half == 'C':
            cis_geoms.append(geom)
            print(f"  Cisleithania: {label}")
        elif half == 'T':
            trans_geoms.append(geom)
            print(f"  Transleithania: {label}")
        else:
            print(f"  EXCLUDED: {label}")

    src_ds = None
    if not cis_geoms or not trans_geoms:
        print(
            f"ERROR: Missing half geometries (Cisleithania={len(cis_geoms)}, "
            f"Transleithania={len(trans_geoms)})",
            file=sys.stderr,
        )
        sys.exit(1)

    print("\nDissolving Cisleithania...")
    cis_union = dissolve(cis_geoms)
    print("Dissolving Transleithania...")
    trans_union = dissolve(trans_geoms)

    # Write atomically to GeoPackage
    gpkg_drv = ogr.GetDriverByName("GPKG")
    if gpkg_drv is None:
        print("ERROR: GeoPackage driver not available", file=sys.stderr)
        sys.exit(1)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(
        prefix=".habsburg-", suffix=".gpkg", dir=str(out_path.parent)
    )
    os.close(fd)
    os.unlink(tmp_path)

    out_ds = None
    try:
        out_ds = gpkg_drv.CreateDataSource(tmp_path)
        if out_ds is None:
            raise RuntimeError(f"Could not create temporary GeoPackage at {tmp_path}")
        wgs84 = osr.SpatialReference()
        wgs84.ImportFromEPSG(4326)
        wgs84.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)

        layer = out_ds.CreateLayer("habsburg_halves", wgs84, ogr.wkbMultiPolygon)
        layer.CreateField(ogr.FieldDefn("polity_code", ogr.OFTString))
        layer.CreateField(ogr.FieldDefn("polity_name", ogr.OFTString))
        layer.CreateField(ogr.FieldDefn("half", ogr.OFTString))
        layer.CreateField(ogr.FieldDefn("source", ogr.OFTString))
        layer.CreateField(ogr.FieldDefn("source_year", ogr.OFTInteger))
        layer.CreateField(ogr.FieldDefn("notes", ogr.OFTString))

        defn = layer.GetLayerDefn()

        def add_feature(polity_code, polity_name, half, geom, notes=""):
            feat = ogr.Feature(defn)
            feat.SetField("polity_code", polity_code)
            feat.SetField("polity_name", polity_name)
            feat.SetField("half", half)
            feat.SetField("source", "HistoGIS (ACDH-CH) Austrian Empire Crownlands 1860")
            feat.SetField("source_year", 1860)
            feat.SetField("notes", notes)
            feat.SetGeometry(_only_polygons(geom))
            layer.CreateFeature(feat)

        add_feature(
            "AUT-1800-1918",
            "Austria (Cisleithania)",
            "Cisleithania",
            cis_union,
            "Dissolved from 14 crownlands. Venetia excluded (lost 1866). "
            "Valid for 1800-1918 Habsburg Austrian lands. Source year 1860 "
            "(pre-Ausgleich, but Ausgleich was constitutional not territorial)."
        )

        add_feature(
            "HUN-1800-1918",
            "Kingdom of Hungary (Transleithania)",
            "Transleithania",
            trans_union,
            "Dissolved from: Hungary, Transylvania, Croatia-Slavonia, "
            "Banat/Voivodeship (merged 1860), Military Frontier (merged 1881). "
            "Valid for 1800-1918 Habsburg Hungarian lands."
        )

        out_ds = None
        os.replace(tmp_path, str(out_path))
    except BaseException:
        out_ds = None
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        _cleanup_gpkg_tmp(tmp_path)
        raise

    cis_area_km2 = _equal_area_km2(cis_union)
    trans_area_km2 = _equal_area_km2(trans_union)
    print(f"\nResults:")
    print(f"  Cisleithania  (AUT-1800-1918): {cis_area_km2:,.0f} km² (EPSG:6933 equal-area)")
    print(f"  Transleithania (HUN-1800-1918): {trans_area_km2:,.0f} km² (EPSG:6933 equal-area)")
    print(f"\nOutput: {out_path}")
    print("Done.")

if __name__ == "__main__":
    main()
