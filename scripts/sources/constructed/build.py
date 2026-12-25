#!/usr/bin/env python3
"""
Build data/geodata/constructed/constructed.gpkg from other fetched sources.

Some WHEP polities have no single external-source polygon that matches their
territorial extent. This script derives those polygons from other raw
sources already under data/geodata/ and writes them keyed by polity_code.

Current entries:
  DEU-1945-1949  Allied-occupied Germany = CShapes 2.0 gwcode 260 ∪ 265
                 (both 1945-1949 time-steps, i.e. the three Western and
                 one Soviet occupation zones before the 1949 formal
                 division into FRG/GDR).

Add new entries by appending to the BUILDERS list below, with a function
that returns an ogr.Geometry in WGS84 (lon,lat axis order).

IMPORTANT — this script REWRITES constructed.gpkg from scratch every run
(it unlinks the file, then writes exactly the features in BUILDERS). So:
  * EVERY polity whose wiki page sets `polygon_source: constructed` MUST have
    an entry in BUILDERS here. If it doesn't, a re-run silently drops its
    polygon and `scripts/build_database.py` then logs it as feature-not-found.
  * NEVER hand-edit constructed.gpkg directly — those edits are lost on the
    next run. The BUILDERS list is the single source of truth; this file is a
    derived artifact (gitignored). Add the recipe here instead.
"""
from __future__ import annotations
import os
import sys
import tempfile
from pathlib import Path
from osgeo import ogr, osr

ogr.UseExceptions()
osr.UseExceptions()

REPO_ROOT = Path(__file__).resolve().parents[3]
CSHAPES2 = REPO_ROOT / "data/geodata/cshapes-2.0/CShapes-2.0.shp"
CSHAPES_EU = REPO_ROOT / "data/geodata/cshapes-europe/CShapes-Europe.geojson"
GADM41_ADM1 = REPO_ROOT / "data/geodata/gadm-4.1/gadm41_adm1.gpkg"
GADM41_ADM0 = REPO_ROOT / "data/geodata/gadm-4.1/gadm41_adm0.gpkg"
# Built for a short explicit country list only -- see ADM2_COUNTRIES in the fetch script.
GADM41_ADM2 = REPO_ROOT / "data/geodata/gadm-4.1/gadm41_adm2.gpkg"
EUROSTAT_GISCO_COUNTRIES = (
    REPO_ROOT / "data/geodata/eurostat-gisco-countries/countries_2024.geojson"
)
CLIOPATRIA = REPO_ROOT / "data/geodata/cliopatria/cliopatria_polities_only.geojson"
CROWNLANDS = (
    REPO_ROOT
    / "data/geodata/histogis-1860-habsburg/crownlands_1860"
    / "austrian_empire_adm2_crownlands_1860.shp"
)
# GeoPackage, not GeoJSON. GeoJSON carries a per-object size limit
# (OGR_GEOJSON_MAX_OBJ_SIZE, default 200 MB of coordinates per feature) and adding
# IDN-OTH-1949-1951 -- Indonesia minus Java minus Bali, tens of thousands of islands --
# crossed it. The failure mode is the dangerous kind: ogr.Open() rejects the WHOLE
# FILE, so every constructed polygon silently stops attaching, not just the large one.
# A GeoPackage has no such limit and is what every other polygon source here uses.
OUT = REPO_ROOT / "data/geodata/constructed/constructed.gpkg"
# Natural Earth 10m rivers + lake centrelines, as distributed INSIDE the Paine et al. 2024
# replication package (data/geodata/paine-2024). It is not a separately registered WHEP source.
# It was first used for exactly one feature: the two line parts named "Panama Canal", which are
# the only canal centreline in any fetched file. Since 2026-09-24 it also supplies the upper
# Mississippi (the 1783 line inside Minnesota, USA-1800-1803) and the Arkansas (the Adams-Onis line,
# USA-1803-1848): no modern boundary follows either river there, and no fetched file has any other
# centreline for them. Named at the top rather than inside the builders so that a future fetch
# reorganising paine-2024 breaks in one place.
NE10M_RIVERS = (
    REPO_ROOT
    / "data/geodata/paine-2024/AfricanBordersReplication/Shapefiles/Rivers"
    / "ne_10m_rivers_lake_centerlines.shp"
)


def wgs84_lonlat() -> osr.SpatialReference:
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(4326)
    srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return srs


def _cshapes2_feature(gwcode: int, year: int) -> ogr.Geometry:
    """Return the geometry of the CShapes 2.0 feature matching (gwcode, year)."""
    if not CSHAPES2.exists():
        raise FileNotFoundError(
            f"{CSHAPES2} missing — run scripts/sources/cshapes-2.0/fetch.sh first."
        )
    ds = ogr.Open(str(CSHAPES2))
    lyr = ds.GetLayer()
    for f in lyr:
        if int(f.GetField("gwcode")) != gwcode:
            continue
        if f.GetField("gwsyear") <= year <= f.GetField("gweyear"):
            return f.GetGeometryRef().Clone()
    raise LookupError(f"CShapes 2.0 has no feature for gwcode={gwcode}, year={year}")


def _cshapes2_step(gwcode: int, start_year: int, end_year: int) -> ogr.Geometry:
    """Return the CShapes 2.0 step matching (gwcode, gwsyear, gweyear) EXACTLY.

    `_cshapes2_feature(gwcode, year)` selects by containment, which cannot express a step whose
    years are shared with another step. CShapes 640 has BOTH `1913-1913` (1,912,569 km2) and
    `1913-1914` (1,784,488) because the Ottoman border moved during 1913, so:

        polygon_feature_year: 1913   ties -- both steps start in 1913, and find_feature's
                                     exact-start preference leaves the winner to shapefile row
                                     order, which validate_polygon_binding_determinism exists
                                     to forbid
        polygon_feature_year: 1914   resolves DETERMINISTICALLY to `1914-1918`, a step that
                                     begins after the row ends

    There is no year that names the intended step, so it has to be named by its bounds.
    """
    if not CSHAPES2.exists():
        raise FileNotFoundError(
            f"{CSHAPES2} missing - run scripts/sources/cshapes-2.0/fetch.sh first."
        )
    ds = ogr.Open(str(CSHAPES2))
    lyr = ds.GetLayer()
    hits = []
    for f in lyr:
        if int(f.GetField("gwcode")) != gwcode:
            continue
        if int(f.GetField("gwsyear")) == start_year and int(f.GetField("gweyear")) == end_year:
            hits.append(f.GetGeometryRef().Clone())
    if not hits:
        raise LookupError(
            f"CShapes 2.0 has no gwcode={gwcode} step exactly {start_year}-{end_year}"
        )
    if len(hits) > 1:
        raise LookupError(
            f"CShapes 2.0 has {len(hits)} gwcode={gwcode} steps at {start_year}-{end_year}; "
            f"naming a step by its bounds is supposed to be unique"
        )
    return hits[0]


def _cshapes_europe_feature(feature_id: int, year: int) -> ogr.Geometry:
    """Return the CShapes-Europe feature matching (Id, From <= year <= To)."""
    if not CSHAPES_EU.exists():
        raise FileNotFoundError(
            f"{CSHAPES_EU} missing — run scripts/sources/cshapes-europe/fetch.sh first."
        )
    ds = ogr.Open(str(CSHAPES_EU))
    lyr = ds.GetLayer()
    hits = []
    for f in lyr:
        if int(f.GetField("Id")) != feature_id:
            continue
        if int(f.GetField("From")) <= year <= int(f.GetField("To")):
            hits.append(f.GetGeometryRef().Clone())
    if not hits:
        raise LookupError(f"CShapes-Europe has no Id={feature_id} step covering {year}")
    if len(hits) > 1:
        raise LookupError(f"CShapes-Europe has {len(hits)} Id={feature_id} steps covering {year}")
    return hits[0]


def _gadm_adm1(gid_1: str) -> ogr.Geometry:
    """Return the geometry of the GADM 4.1 admin-1 feature with the given GID_1."""
    if not GADM41_ADM1.exists():
        raise FileNotFoundError(
            f"{GADM41_ADM1} missing — run scripts/sources/gadm-4.1/fetch.sh first."
        )
    ds = ogr.Open(str(GADM41_ADM1))
    lyr = ds.GetLayer()
    for f in lyr:
        if f.GetField("GID_1") == gid_1:
            return f.GetGeometryRef().Clone()
    raise LookupError(f"GADM 4.1 adm1 has no feature with GID_1={gid_1!r}")


def _gadm_adm0(gid_0: str) -> ogr.Geometry:
    """Return the geometry of the GADM 4.1 country feature with the given GID_0."""
    if not GADM41_ADM0.exists():
        raise FileNotFoundError(
            f"{GADM41_ADM0} missing — run scripts/sources/gadm-4.1/fetch.sh first."
        )
    ds = ogr.Open(str(GADM41_ADM0))
    lyr = ds.GetLayer()
    for f in lyr:
        if f.GetField("GID_0") == gid_0:
            return f.GetGeometryRef().Clone()
    raise LookupError(f"GADM 4.1 adm0 has no feature with GID_0={gid_0!r}")


def _cliopatria_feature(name: str, year: int) -> ogr.Geometry:
    """Return the Cliopatria feature called `name` whose [FromYear, ToYear] contains `year`.

    Cliopatria steps are inclusive on both ends, unlike this repo's exclusive end_year, so the
    containment test here is deliberately `<= year <=`. Raises if the year is covered by more
    than one step, because a silent first-match would reintroduce exactly the order-dependence
    that validate_polygon_binding_determinism exists to prevent.
    """
    if not CLIOPATRIA.exists():
        raise FileNotFoundError(
            f"{CLIOPATRIA} missing - run scripts/sources/cliopatria/fetch.sh first."
        )
    ds = ogr.Open(str(CLIOPATRIA))
    lyr = ds.GetLayer()
    hits = []
    for f in lyr:
        if f.GetField("Name") != name:
            continue
        if int(f.GetField("FromYear")) <= year <= int(f.GetField("ToYear")):
            hits.append(f.GetGeometryRef().Clone())
    if not hits:
        raise LookupError(f"Cliopatria has no {name!r} step covering {year}")
    if len(hits) > 1:
        raise LookupError(f"Cliopatria has {len(hits)} {name!r} steps covering {year}")
    return hits[0]


def _keep_parts_within(geom: ogr.Geometry, lon_min: float, lat_min: float,
                       lon_max: float, lat_max: float) -> ogr.Geometry:
    """Drop the parts of a multipolygon that do not touch the given lon/lat envelope.

    Written for one specific defect and deliberately narrow. Some Cliopatria "polities" are
    records of an empire's whole possession list rather than of one territory, so the feature
    named "French Indochina" also carries New Caledonia, Reunion, Kerguelen, the Loyalty
    Islands and the French concession at Tianjin. Selecting a different step cannot help --
    all 35 steps carry them.

    Dropping by envelope rather than by named exclusion because the parts have no attributes
    to name them by; the envelope is stated at the call site and the kept/dropped areas are
    asserted there, so the operation is checkable rather than merely plausible.
    """
    env = ogr.CreateGeometryFromWkt(
        f"POLYGON(({lon_min} {lat_min},{lon_max} {lat_min},{lon_max} {lat_max},"
        f"{lon_min} {lat_max},{lon_min} {lat_min}))"
    )
    if ogr.GT_Flatten(geom.GetGeometryType()) != ogr.wkbMultiPolygon:
        if geom.Intersects(env):
            return _only_polygons(geom.Clone())
        return ogr.Geometry(ogr.wkbMultiPolygon)
    out = ogr.Geometry(ogr.wkbMultiPolygon)
    for i in range(geom.GetGeometryCount()):
        part = geom.GetGeometryRef(i)
        if part.Intersects(env):
            out.AddGeometry(part)
    return out



def _gadm_adm2(gid_2: str) -> ogr.Geometry:
    """Return the GADM 4.1 admin-2 feature with the given GID_2.

    The adm2 extract covers only the countries in the fetch script's ADM2_COUNTRIES, because a
    global one is far larger than anything here needs. A missing country raises rather than
    returning nothing.
    """
    if not GADM41_ADM2.exists():
        raise FileNotFoundError(
            f"{GADM41_ADM2} missing - run scripts/sources/gadm-4.1/fetch.sh first."
        )
    ds = ogr.Open(str(GADM41_ADM2))
    lyr = ds.GetLayer()
    for f in lyr:
        if f.GetField("GID_2") == gid_2:
            return f.GetGeometryRef().Clone()
    raise LookupError(
        f"GADM 4.1 adm2 has no feature with GID_2={gid_2!r}. If its country is not in the fetch "
        f"script's ADM2_COUNTRIES list, add it there."
    )


def _crownland(feature_id: str) -> ogr.Geometry:
    """Return the geometry of the Histogis 1860 Habsburg crownland with `id`,
    reprojected to WGS84 (the source shapefile is EPSG:3857 Web Mercator)."""
    if not CROWNLANDS.exists():
        raise FileNotFoundError(
            f"{CROWNLANDS} missing — fetch the Histogis crownlands shapefile first."
        )
    ds = ogr.Open(str(CROWNLANDS))
    lyr = ds.GetLayer()
    src_srs = lyr.GetSpatialRef()
    transform = None
    if src_srs is not None:
        src_trad = src_srs.Clone()
        src_trad.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        transform = osr.CoordinateTransformation(src_trad, wgs84_lonlat())
    for f in lyr:
        if str(f.GetField("id")) == str(feature_id):
            raw = f.GetGeometryRef()
            if raw is None or raw.IsEmpty():
                raise ValueError(f"crownlands feature id={feature_id!r} has null/empty geometry")
            g = raw.Clone()
            if transform is not None:
                g.Transform(transform)
            return g
    raise LookupError(f"crownlands shapefile has no feature id={feature_id!r}")


def _ne10m_river(name: str) -> ogr.Geometry:
    """Union of the Natural Earth 10m river/lake-centreline parts whose `name` matches exactly.

    Returns a LINE geometry in WGS84, not a polygon: the only caller buffers it. NE splits the
    Panama Canal into two parts with different `featurecla` ("Lake Centerline" through Gatun Lake,
    "River" for the cut sections), so a single-feature lookup would silently return half a canal.
    """
    if not NE10M_RIVERS.exists():
        raise FileNotFoundError(
            f"{NE10M_RIVERS} missing - run scripts/sources/paine-2024/fetch.sh first."
        )
    ds = ogr.Open(str(NE10M_RIVERS))
    lyr = ds.GetLayer()
    acc = None
    n = 0
    for f in lyr:
        if f.GetField("name") != name:
            continue
        g = f.GetGeometryRef().Clone()
        acc = g if acc is None else acc.Union(g)
        n += 1
    if acc is None:
        raise LookupError(f"Natural Earth 10m rivers has no feature named {name!r}")
    print(f"    NE 10m {name!r}: {n} part(s)")
    return acc


def _buffer_metres(geom: ogr.Geometry, metres: float, epsg: int) -> ogr.Geometry:
    """Buffer a WGS84 geometry by a distance in METRES, via the projected CRS `epsg`.

    Buffering in degrees is not a distance at all, and buffering in a global equal-area CRS is a
    distance that varies with latitude, so the projection is named by the caller for the one place
    the polygon actually is. The round trip is WGS84 -> epsg -> buffer -> WGS84.
    """
    src = wgs84_lonlat()
    dst = osr.SpatialReference()
    dst.ImportFromEPSG(epsg)
    dst.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    g = geom.Clone()
    g.Transform(osr.CoordinateTransformation(src, dst))
    b = g.Buffer(metres)
    b.Transform(osr.CoordinateTransformation(dst, src))
    if b.GetGeometryType() != ogr.wkbMultiPolygon:
        b = ogr.ForceToMultiPolygon(b)
    return b


def _envelope_of(g: ogr.Geometry) -> ogr.Geometry:
    """The axis-aligned bounding box of `g`, as a polygon.

    For clipping an ISLAND out of a coarser containing feature. Subtracting the island's own
    outline is not enough when the two sources disagree about where its coast is: Cliopatria's
    Ceylon is about 8,000 km2 larger than CShapes 780's, so `British Raj MINUS CShapes 780` left
    12 fragments totalling 7,995 km2, every one of them ON Sri Lanka (79.9-81.9E, 6.6-9.7N) and
    still attributed to British India.
    
    Subtracting the ENVELOPE removes the island and any coastal disagreement in one operation.
    It is only safe where the box holds nothing else, so the caller must have checked: Ceylon's
    box is lon 79.70-81.89, lat 5.92-9.82, India's nearest land is 0.443 degrees away, and no
    other live polity in the database has any land inside it.
    """
    x0, x1, y0, y1 = g.GetEnvelope()
    ring = ogr.Geometry(ogr.wkbLinearRing)
    for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)):
        ring.AddPoint_2D(x, y)
    poly = ogr.Geometry(ogr.wkbPolygon)
    poly.AddGeometry(ring)
    return poly


MAX_REPAIR_COST = 0.001  # 0.1% of area; a repair costing more than this is a judgement, not a fix


def _valid(g: ogr.Geometry, label: str) -> ogr.Geometry:
    """Repair a source geometry enough for set operations, refusing an expensive repair.

    SOURCE FEATURES ARE NOT ALWAYS VALID, and GEOS set operations abort on them rather than
    returning something wrong -- which is the good failure mode, but it means a builder cannot
    just call Difference() on whatever the source hands back. Cliopatria's "British Raj" @1880
    self-intersects in Balochistan (63.83E, 29.47N), so subtracting Ceylon from it died with
    "side location conflict at 71.33 20.80".

    build_database repairs invalid geometry on write, under its own 0.5% budget, so this only
    matters for geometry consumed by a BUILDER before it ever reaches that step.

    The cost is checked rather than assumed: repairing British Raj moves 0.0009% of its area.
    A repair that moves more than 0.1% is refused, because at that point it is changing the
    territory rather than fixing the encoding, and the builder should say so instead of
    silently publishing the difference.
    """
    if g is None or g.IsEmpty():
        raise ValueError(f"{label}: source geometry is null or empty")
    if g.IsValid():
        return g
    fixed = g.MakeValid()
    if fixed is None or fixed.IsEmpty() or not fixed.IsValid():
        raise ValueError(f"{label}: MakeValid produced nothing usable")
    before = g.GetArea()
    if before > 0:
        cost = abs(fixed.GetArea() - before) / before
        if cost > MAX_REPAIR_COST:
            raise ValueError(
                f"{label}: repairing the source moves {cost:.3%} of its area, above the "
                f"{MAX_REPAIR_COST:.1%} budget - decide it explicitly rather than here"
            )
    return fixed


def _difference(base: ogr.Geometry, *subtract: ogr.Geometry) -> ogr.Geometry:
    """base minus each of `subtract` — for polities defined as a parent territory
    with a breakaway/occupied region removed (e.g. China without Manchukuo)."""
    acc = base.Clone()
    for g in subtract:
        acc = acc.Difference(g)
    return _only_polygons(acc)


def _union(*geoms: ogr.Geometry) -> ogr.Geometry:
    if not geoms:
        raise ValueError("_union requires at least one geometry")
    acc = geoms[0].Clone()
    for g in geoms[1:]:
        acc = acc.Union(g)
    return _only_polygons(acc)


def _eurostat_gisco_country(iso3: str) -> ogr.Geometry:
    """Return the Eurostat GISCO 2024 1:1M country polygon for ISO3_CODE."""
    if not EUROSTAT_GISCO_COUNTRIES.exists():
        raise FileNotFoundError(
            f"{EUROSTAT_GISCO_COUNTRIES} missing — run "
            "scripts/sources/eurostat-gisco-countries/fetch.sh first."
        )
    ds = ogr.Open(str(EUROSTAT_GISCO_COUNTRIES))
    lyr = ds.GetLayer(0)
    for f in lyr:
        if f.GetField("ISO3_CODE") == iso3:
            return f.GetGeometryRef().Clone()
    raise LookupError(f"Eurostat GISCO countries missing ISO3_CODE={iso3}")


def build_fid_1887_1954() -> ogr.Geometry:
    """French Indochina 1887-1954 = CShapes 2.0 union of Cambodia (811), Laos (812),
    and Vietnam (815) at 1920 (issue #143).

    Replaced Cliopatria's coarse clipped 'French Indochina' @1920 (753,034 km2), which
    overlapped CShapes 2.0 China by 3,495 km2 (including an oversized 2,193 km2
    Guangzhouwan blob vs 842 km2 official / KGW-1898-1945's dedicated polity) and
    Thailand by 3,487 km2 while leaving 7,178 km2 of Laos (LAO-1893-1954) outside the
    federation outline. The CShapes 2.0 union measures 735,872 km2 (-0.61% vs IIA
    1933/38 stated 740,400 km2; -0.28% vs IIA 1929 stated 737,942 km2), sits 0.00 km2
    raw from China and Thailand, and contains KHM/LAO/VNM at 99.98-100.0%.
    """
    return _union(
        _cshapes2_feature(811, 1920),
        _cshapes2_feature(812, 1920),
        _cshapes2_feature(815, 1920),
    )


def build_papng_1920_1949() -> ogr.Geometry:
    """Papua + New Guinea as a single reporting unit = CShapes gwcode 911 (Territory of Papua)
    union gwcode 912 (Territory of New Guinea), both at their 1920-1949 step.

    INDEPENDENTLY VALIDATED, the same way build_gct_1919_1956()'s recipe was. CShapes codes the
    post-1949 combined Territory of Papua and New Guinea as its own feature, gwcode 910:

        gw911 1920-1949   224,148 km2      Papua
        gw912 1920-1949   237,536 km2      New Guinea
        union             461,684 km2
        gw910 1949-1975   461,689 km2      the combined territory, coded separately
        difference              5 km2      0.001%

    The two constituents also intersect in ZERO area, so the union double-counts nothing.

    1930 rather than 1920 for the lookup year: 1920 is the boundary between gw912's 1914-1920
    step (228,080 km2) and its 1920-1949 step (237,536), and a boundary year is exactly where
    find_feature's tie-break stops discriminating. 1930 is interior to both features' steps.
    """
    return _union(_cshapes2_feature(911, 1930), _cshapes2_feature(912, 1930))


def build_deu_1945_1949() -> ogr.Geometry:
    """Allied-occupied Germany = West (gwcode 260) ∪ East (gwcode 265)
    for 1945-1949."""
    return _union(_cshapes2_feature(260, 1945),
                  _cshapes2_feature(265, 1945))


def build_deu_1949_1990() -> ogr.Geometry:
    """Divided Germany 1949-1990 = FRG (gwcode 260) ∪ GDR (gwcode 265),
    using the post-1949 time-step polygons. Used for input data that
    reports 'Germany' as a single undifferentiated aggregate for the
    divided-state period (as all 1949-1961 rows in the WHEP pre-1961
    dataset do)."""
    return _union(_cshapes2_feature(260, 1949),
                  _cshapes2_feature(265, 1949))


def build_jpn_1895_1945() -> ogr.Geometry:
    """Japanese Empire 1895-1945 = Japan metropole ∪ Taiwan ∪ Korea peninsula
    ∪ Southern Sakhalin (Karafuto).
    CShapes 2.0 has no pre-1945 Korea feature, so we approximate with the
    post-1945 North Korea (gwcode 731) + South Korea (gwcode 732) polygons
    which together cover the peninsula, plus CShapes 2.0 gwcode 7351
    (Southern Sakhalin Island, 1905-1945; issue 706). Does NOT include
    Manchukuo (tracked separately as MAN-1932-1945)."""
    return _union(
        _cshapes2_feature(740, 1895),   # Japan metropole
        _cshapes2_feature(713, 1895),   # Taiwan
        _cshapes2_feature(731, 1945),   # North Korea (post-liberation polygon)
        _cshapes2_feature(732, 1945),   # South Korea
        _cshapes2_feature(7351, 1920),  # Southern Sakhalin / Karafuto (1905-1945)
    )


def build_kor_1800_1945() -> ogr.Geometry:
    """Korea before independence 1800-1945 = North Korea (gwcode 731)
    ∪ South Korea (gwcode 732), post-1945 polygons. Same territorial
    extent as the unified Korean peninsula throughout 1800-1945 (Korean
    Empire then Japanese colony Chōsen)."""
    return _union(_cshapes2_feature(731, 1945),
                  _cshapes2_feature(732, 1945))


def build_man_1932_1945() -> ogr.Geometry:
    """Manchukuo 1932-1945 ≈ union of modern Chinese provinces
    Heilongjiang, Jilin, and Liaoning (GADM 4.1 adm-1). Historical
    Manchukuo also included parts of Inner Mongolia (Rehe/Jehol); the
    3-province approximation captures ~90% of territory and the bulk of
    the population base."""
    return _union(_gadm_adm1("CHN.11_1"),   # Heilongjiang
                  _gadm_adm1("CHN.17_1"),   # Jilin
                  _gadm_adm1("CHN.18_1"))   # Liaoning


def build_egysud_1934_1956() -> ogr.Geometry:
    """Egypt + Anglo-Egyptian Sudan = CShapes Egypt (651) ∪ Sudan (625).
    The Anglo-Egyptian condominium (1899-1956); FAO/IIA agricultural series
    are frequently reported for Egypt with Sudan folded in (e.g. livestock
    'cattle received from Anglo-Egyptian Sudan'). Holds data reported under a
    combined Egypt-incl-Sudan label."""
    return _union(_cshapes2_feature(651, 1950), _cshapes2_feature(625, 1950))


def build_codru_1922_1960() -> ogr.Geometry:
    """Belgian Congo + Ruanda-Urundi = CShapes Congo/Zaire (490) ∪
    Ruanda-Urundi (515). Belgium administered Ruanda-Urundi as a League/UN
    mandate alongside the Congo; colonial agricultural returns commonly
    combine the two."""
    return _union(_cshapes2_feature(490, 1950), _cshapes2_feature(515, 1950))


def build_blx_1921_1999() -> ogr.Geometry:
    """Belgium-Luxembourg Economic Union (BLEU, from 1921) = CShapes Belgium
    (211) ∪ Luxembourg (212). Many interwar/post-war trade and production
    series report the two as a single customs unit."""
    return _union(_cshapes2_feature(211, 1950), _cshapes2_feature(212, 1950))


def build_masg_1946_1963() -> ogr.Geometry:
    """Malaya + Singapore = CShapes Malaya/Malaysia (820) ∪ Singapore (830).
    FAO footnotes report the Federation of Malaya figure as including
    Singapore for 1949-1960; this union holds that combined-label data."""
    return _union(_cshapes2_feature(820, 1953), _cshapes2_feature(830, 1953))


def build_aof_1895_1960() -> ogr.Geometry:
    """French West Africa (AOF) 1895-1960 ≈ union of CShapes 2.0 constituent
    colonies at vintage 1938: gwcodes 432 (French Sudan/Mali), 433 (Senegal),
    434 (Dahomey/Benin), 435 (Mauritania), 436 (Niger), 437 (Cote d'Ivoire),
    438 (Guinea). CShapes drops the federation-level aggregate (gwcode 430)
    after 1904; the 1938 vintage excludes Upper Volta (dissolved 1932,
    reconstituted 1947). See wiki/polities/aof-1895-1960.md for the drift note."""
    return _union(*[
        _cshapes2_feature(gw, 1938)
        for gw in (432, 433, 434, 435, 436, 437, 438)
    ])


def build_cze_1804_1918() -> ogr.Geometry:
    """Czech Lands 1804-1918 = Bohemia (id 7) ∪ Moravia (id 15) ∪ Austrian
    Silesia (id 5) from the Histogis 1860 Habsburg crownlands shapefile. The
    three crownlands' borders were administratively stable across the period;
    see wiki/polities/cze-1804-1918.md."""
    return _union(_crownland("7"), _crownland("15"), _crownland("5"))


def build_irl_1800_1921() -> ogr.Geometry:
    """All-Ireland (32 counties), 1800-1921 = GADM 4.1 Ireland (GID_0 IRL, the
    26 counties) union Northern Ireland (GID_1 GBR.2_1).

    Neither CShapes nor a single GADM feature can supply pre-partition Ireland:
    CShapes gwcode 205 begins in 1921 at 26 counties, and gwcode 200 (United
    Kingdom, 1886-1921) fuses Great Britain with all Ireland inseparably. Modern
    borders are an acceptable proxy here because the island's coastline is the
    boundary and the internal 1921 partition line is exactly what the union
    dissolves."""
    return _union(_gadm_adm0("IRL"), _gadm_adm1("GBR.2_1"))


def build_chn_1932_1945() -> ogr.Geometry:
    """China excluding Manchukuo, 1932-1945 = CShapes 2.0 gwcode 710 (the
    1921-1945 feature, i.e. post-Mongolian-independence China, which still
    INCLUDES Manchuria) minus the Manchukuo polygon built above.

    Without this subtraction, data labelled as China proper for 1932-1945 is
    matched to a territory that includes the three northeastern provinces,
    which Manchukuo held and which MAN-1932-1945 already covers — so the two
    rows would double-count that area."""
    return _difference(_cshapes2_feature(710, 1932), build_man_1932_1945())



def build_its_1908_1960() -> ogr.Geometry:
    """Italian Somaliland 1908-1960 = CShapes 2.0 gwcode 520 (Somalia, the
    1960-2019 feature) MINUS gwcode 521 (British Somaliland, 1897-1960).

    CShapes 2.0 as distributed here (the sovereign-state shapefile) cannot
    supply this territory directly: its only Somali polygon is gwcode 520,
    which starts on 1960-07-01 and is therefore the whole of *independent
    Somalia* — Italian Somaliland PLUS British Somaliland, which united on
    that date. Binding this row to 520 as a proxy overstated it by the British
    share (636,242 -> 464,743 km2, ~21%).

    Because British Somaliland is itself a separate CShapes feature (gwcode
    521, entirely contained in 520 — the intersection equals 521 exactly), the
    subtraction recovers the colonial boundary rather than approximating it.
    Verified: the result is bit-identical (symmetric difference 0.0 km2) to
    CShapes 2.0's own `Italian Somaliland` dependency feature (cowcode 5200,
    time-steps from 1924-07-01 onward, 464,743 km2), which lives only in the
    dependencies=TRUE distribution that is not one of the registered polygon
    sources. So this is the CShapes colonial polygon, reconstructed from the
    sovereign-only distribution.

    Caveat: 464,743 km2 is the POST-1924 extent, i.e. after the Jubaland /
    Oltre Giuba transfer from British Kenya (Treaty of London, 1924). The
    1889-1924 extent was 370,338 km2. This row spans 1908-1960, so the polygon
    overstates its first 16 years by ~94,400 km2; see oq-its-1924-split in
    wiki/polities/its-1908-1960.md. The row's data is 1924-1959.
    """
    return _difference(_cshapes2_feature(520, 1960), _cshapes2_feature(521, 1960))


def build_aoi_1936_1941() -> ogr.Geometry:
    """Italian East Africa 1936-1941 = Ethiopia union Eritrea union Italian Somaliland.

    The recipe is not invented here. wiki/polities/aoi-1936-1941.md has carried it as
    `oq-aoi-polygon-construction` since the row was created -- "union of CShapes 530
    (1907) + 531 (1900) + 5200 (1924)" -- and the row has declared
    `polygon_source: constructed` all along with nothing built, which is exactly the
    failure mode the constructed-source docstring warns about: a declaration with no
    BUILDERS entry ships no geometry.

    Two of the three ids resolve directly. The third does NOT, and that is why this is
    written against `build_its_1908_1960` rather than against 5200: cowcode 5200 is a
    DEPENDENCY feature, and the CShapes distribution registered here is the
    sovereign-state one, which has no Italian Somaliland at all -- its only Somali
    polygon is gwcode 520, independent Somalia from 1960, i.e. Italian PLUS British
    Somaliland. `build_its_1908_1960` already reconstructs the colonial boundary as
    520 MINUS 521 and is documented there as bit-identical (symmetric difference
    0.0 km2) to 5200 itself, so reusing it satisfies the page's recipe rather than
    substituting for it.

    The two CShapes members are named by their step bounds, not by a year, because
    both families have steps that share a start year with a neighbour and
    `_cshapes2_feature` would leave the winner to shapefile row order:
      530  1907-1952  Ethiopia after the 1907 Anglo-Italian-Ethiopian boundary
                      settlement, 1,127,556 km2. Note this is the pre-1952 extent,
                      i.e. WITHOUT Eritrea, which is supplied separately -- CShapes'
                      1952-1993 step (1,248,452) is federated Ethiopia-with-Eritrea
                      and using it would have double-counted Eritrea.
      531  1900-1941  Eritrea in its final colonial boundary, 120,897 km2. The step
                      ends in 1941, the year AOI did.

    MEASURED, all three members reprojected to ESRI:54034:
        Ethiopia            1,127,556 km2
        Eritrea               120,897
        Italian Somaliland    464,743
        union               1,713,196      = the arithmetic sum, because all three
                                             pairwise intersections are 0.000 km2

    1,713,196 against the page's declared 1,700,000 is +0.78%, and against the
    1,725,330 km2 usually quoted for AOI it is -0.70%. So the union is not a proxy
    for the territory; it is the territory, on the boundaries of its own three parts.

    CONSEQUENCE, stated rather than discovered later: this polygon necessarily
    contains ETH-1907-1936, ERI-1889-1952 and ITS-1908-1960, all three of which
    overlap 1936-1941, so it becomes a container under
    validate_spatial_containment and is listed there. That is the same relationship
    AOF/AEF/MASG already have with their members and is not a defect. What it does
    NOT settle is whether a consumer summing AOI together with its members
    double-counts the Horn -- see oq-aoi-member-double-count on the page. Nothing in
    this repo sums them, and the page's own verification concluded that the sources
    checked report the members separately, so the geometry is attached and the
    aggregation question is left named.
    """
    return _union(
        _cshapes2_step(530, 1907, 1952),
        _cshapes2_step(531, 1900, 1941),
        build_its_1908_1960(),
    )


def build_can_1800_1866() -> ogr.Geometry:
    """Canada pre-Confederation, 1800-1866 = the union of the five colonies that
    became the Dominion, on GADM 4.1 adm1 boundaries.

    The page recorded the recipe symbolically as `gadm-ON+QC+NB+NS+PE` against an
    unregistered `gadm-composed-union` slug, so nothing built it. Resolved against
    the fetched extract: Ontario CAN.9_1, Quebec CAN.11_1, New Brunswick CAN.4_1,
    Nova Scotia CAN.7_1, Prince Edward Island CAN.10_1.

    NOT REGISTERED in BUILDERS, on measurement. Modern provincial boundaries give
    2,735,024 km2 against the page's 1,209,852 -- 126% over, because Ontario and
    Quebec reach Hudson Bay while the 1866 Province of Canada stopped at the
    Hudson's Bay Company's Rupert's Land. That is not a proxy, it is a different
    territory. The recipe is kept for anyone who fetches a pre-Confederation
    source; it should not ship against GADM.
    """
    return _union(
        _gadm_adm1("CAN.9_1"),
        _gadm_adm1("CAN.11_1"),
        _gadm_adm1("CAN.4_1"),
        _gadm_adm1("CAN.7_1"),
        _gadm_adm1("CAN.10_1"),
    )


# The Second Vienna Award holding, 1940-1944, as eight modern Romanian counties.
# CShapes CANNOT supply this territory and the difference recipe HUN-1940-1944 declared
# does not either: `ROU360 1920-1940 MINUS ROU360 1940-2019` is 58,707 km2 on Romania's
# EASTERN edge (lon 24.67..30.51) -- Bessarabia, Northern Bukovina and Southern Dobruja,
# ceded to the USSR and Bulgaria. Northern Transylvania is on the WESTERN edge and cancels
# out of that difference entirely, because post-war Romania kept it and it is interior to
# both operands. See issue 106; the recipe's area happened to match its declared figure
# exactly (108,785 + 58,707 = 167,492), so no area check would have objected.
NTR_1940_COUNTIES = (
    "ROU.34_1",   # Satu Mare        4,418 km2
    "ROU.27_1",   # Maramures        6,304
    "ROU.33_1",   # Salaj            3,864
    "ROU.6_1",    # Bistrita-Nasaud  5,354
    "ROU.14_1",   # Cluj             6,673
    "ROU.29_1",   # Mures            6,713
    "ROU.22_1",   # Harghita         6,650
    "ROU.16_1",   # Covasna          3,709
)


def _northern_transylvania_1940() -> ogr.Geometry:
    """The 1940-44 Hungarian holding, approximated by eight modern Romanian counties.

    A PROXY with a measured error, not an exact boundary. The union measures 43,685 km2
    against the Second Vienna Award's 43,104 -- +1.3%. Two offsetting inaccuracies:
    the award also took the northern part of BIHOR (not included here, since Bihor is one
    modern county of 7,548 km2 and including it whole would overshoot by 24%), while these
    county boundaries over-cover slightly elsewhere. The residual is smaller than either
    error alone, which is luck rather than design and is why the figure is stated.
    """
    return _union(*(_gadm_adm1(gid) for gid in NTR_1940_COUNTIES))


def build_hun_1940_1944() -> ogr.Geometry:
    """Hungary at peak expansion, 1940-1944 = Hungary 1938 union Northern Transylvania.

    `_cshapes2_feature(310, 1939)` rather than 1938: the helper returns the FIRST feature
    whose span contains the year, and gwcode 310 has both a 1920-1938 and a 1938-1947 step,
    so 1938 is ambiguous while 1939 selects the post-First-Vienna-Award polygon uniquely.
    The same class of defect as issue 99.

    Understates the peak by 11.5% for TWO reasons, not one (re-measured for issue 106):
    the April 1941 Backa and Baranya strips (~10,000 km2) are not included, because CShapes
    retains Yugoslavia's full pre-war footprint through the occupation and GADM cannot
    isolate them either; and neither is Subcarpathian Ruthenia (annexed March 1939,
    ~12,000 km2), which the page long claimed was already inside this CShapes feature.
    It is not -- the feature has 0 km2 inside modern Ukraine, and decomposes as Trianon
    Hungary (92,991) plus 15,795 km2 inside modern Slovakia (the First Vienna Award slice),
    which is the whole 108,785. The page records the peak as ~172,277 km2 against this
    construction's 152,423; restoring both missing components gives ~174,500.
    """
    return _union(_cshapes2_feature(310, 1939), _northern_transylvania_1940())


def build_rou_1940_1947() -> ogr.Geometry:
    """Romania after the 1940 losses = post-war Romania minus Northern Transylvania.

    `_cshapes2_feature(360, 1941)` selects the 1940-2019 step (237,379 km2): post-war
    Romania, already without Bessarabia, Northern Bukovina and Southern Dobruja but WITH
    Northern Transylvania, which this subtracts. 1941 rather than 1940 because three steps
    contain 1940 and two of them start in it -- the row is the one case in issue 100 that
    no polygon_feature_year can disambiguate.

    Expected ~193,700 km2 against the page's declared 194,000.
    """
    return _difference(_cshapes2_feature(360, 1941), _northern_transylvania_1940())


def build_ptind_1816_1961() -> ogr.Geometry:
    """Portuguese India, 1816-1961 = Goa union Daman and Diu, on GADM 4.1 adm1.

    The page names the components in `polygon_method` as
    `composed-union-goa-daman-diu` and carries no `polygon_feature_id`, which is
    why an earlier pass mistook it for having no recipe at all. Resolved: Goa
    IND.10_1, and Daman and Diu IND.9_1 -- GADM carries those two as ONE feature,
    so the union is of two features rather than three.

    Excludes Dadra and Nagar Haveli (IND.8_1), which Portugal also held until 1954
    but which the page does not name. Left out deliberately rather than added
    silently.
    """
    return _union(_gadm_adm1("IND.10_1"), _gadm_adm1("IND.9_1"))


def build_idn_blb_1949_1951() -> ogr.Geometry:
    """Bali and Lombok, 1949-1951 = Bali (adm1) union the five Lombok districts (adm2).

    TWO SEPARATE ERRORS IN THE PAGE'S DECLARED RECIPE, `IDN.1_1+IDN.20_1`:

      IDN.1_1 is ACEH, on northern Sumatra, some 3,000 km from Bali. Bali is IDN.2_1.
      IDN.20_1 is Nusa Tenggara Barat, which is Lombok PLUS SUMBAWA.

    The second is why this builder sat unregistered: at adm1 the union measured 25,261 km2 against
    the page's declared 10,505, 140% over, because Sumbawa is four times Lombok's size. Separating
    them needs adm2, which the fetch script now builds for IDN.

        Lombok Barat    IDN.20.4_1     924
        Lombok Tengah   IDN.20.5_1   1,167
        Lombok Timur    IDN.20.6_1   1,607
        Lombok Utara    IDN.20.7_1     812
        Mataram         IDN.20.8_1      60   the city, on Lombok
        Lombok total               4,570 km2   against a published ~4,725
        + Bali IDN.2_1             5,591
        union                     10,160 km2   against the declared 10,505 -> 3.3%

    Mataram is included because it is a kota carved out of Lombok Barat, not a separate island;
    omitting it would leave a hole in the middle of the polygon.
    """
    return _union(
        _gadm_adm1("IDN.2_1"),      # Bali
        _gadm_adm2("IDN.20.4_1"),   # Lombok Barat
        _gadm_adm2("IDN.20.5_1"),   # Lombok Tengah
        _gadm_adm2("IDN.20.6_1"),   # Lombok Timur
        _gadm_adm2("IDN.20.7_1"),   # Lombok Utara
        _gadm_adm2("IDN.20.8_1"),   # Mataram
    )


# OCCUPIED LIBYA 1943-1951 WAS THREE SEPARATELY ADMINISTERED TERRITORIES, and the database
# could represent the whole but none of the parts (issue 156). Tripolitania and Cyrenaica were
# under British military administration, Fezzan under French; 39 data rows route to them.
#
# NO SOURCE IN THIS REPO DRAWS THEM. Checked directly: CShapes has only gwcode 620 (Libya
# entire) for every step 1912-2019, and Cliopatria's nearest features are "Ottoman
# Tripolitania" (1840-1911) and an ANCIENT "Cyrenaica" (-331 to -92). So the three have to be
# composed from modern GADM 4.1 adm1 shabiyat, and the assignment of those shabiyat is the
# judgement this comment exists to justify.
#
# THE HISTORICAL BOUNDARIES DO NOT FOLLOW THE MODERN SHABIYAT, and the disagreement is
# concentrated in exactly two units: Surt (78,659 km2, the Sirte basin, historically the
# Tripolitania/Cyrenaica frontier) and Al Jufrah (111,245 km2, the Jufra oases, between
# Tripolitania's southern reach and Fezzan's northern one). The other 20 units are unambiguous
# by geography. All four possible placements were measured against FAO 1952's own areas for the
# three reporting units -- Tripolitania 353,000, Cyrenaica 855,400, Fezzan 551,100, summing to
# exactly its Libya of 1,759,500:
#
#     placement                        TRP        CYR        FEZ      worst
#     Surt->CYR, Jufrah->TRP      -10.9%      -2.0%     -15.9%     -15.9%   <- chosen
#     Surt->CYR, Jufrah->FEZ      -42.4%      -2.0%      +4.3%     -42.4%
#     Surt->TRP, Jufrah->FEZ      -20.1%     -11.2%      +4.3%     -20.1%
#     Surt->TRP, Jufrah->TRP      +11.4%     -11.2%     -15.9%     -15.9%
#
# The first was chosen for a reason stronger than "smallest worst error": GADM's Libya measures
# 1,616,058 km2 against the accepted 1,759,540, apparently 8.2% SHORT, so if the whole is under
# FAO then EVERY PART SHOULD BE UNDER TOO -- which only the first placement achieved.
#
# THAT ARGUMENT IS WITHDRAWN (issue 196). GADM is not short. Three independent products agree on
# Libya to 0.5%: GADM 1,616,058, CShapes 2.0 1,617,537, Natural Earth 10m 1,623,761. The outlier
# is 1,759,540, an Italian 1930s figure for a LARGER Libya: it first appears in IIA 1938, while
# the 1933 edition gives Tripolitania 900,000 + Cyrenaica 738,000 = 1,638,000 for the same country,
# matching modern GIS to +0.9%..+1.4% (1925 and 1929 give 1,500,000; 1932 has only Tripolitania). In between, the January 1935 Laval-Mussolini treaty put Libya's
# southern boundary on the Aouzou line -- 114,000 km2, 79% of the 143,482 km2 gap -- never
# ratified and awarded to Chad by the ICJ in 1994. All three products draw the 1899/1919 line
# instead, confirmed from Chad's own vertices at 15.985E/23.4447N (Tropic of Cancer at 16E) and
# 19.4961N at 23.9813E (19 deg 30' N at 24E). So the gap is territory OUTSIDE the polygon, not area
# missing from inside it, and FAO's three territorial figures -- which sum to exactly its
# 1,759,500 -- carry the same over-count. Against a strip-corrected 353,000 / 792,377 / 500,123
# (the strip split 55.3/44.7 CYR/FEZ by MEASURED length of Chad frontage: Al Kufrah and Murzuq are
# the only two shabiyat on that boundary, which measures 1,051.5 km -- 581.3 on Al Kufrah, 470.2 on
# Murzuq):
#
#     placement                        TRP        CYR        FEZ      worst
#     Surt->CYR, Jufrah->TRP      -10.9%      +5.7%      -7.3%     -10.9%   <- still chosen
#     Surt->CYR, Jufrah->FEZ      -42.4%      +5.7%     +14.9%     -42.4%
#     Surt->TRP, Jufrah->FEZ      -20.1%      -4.2%     +14.9%     -20.1%
#     Surt->TRP, Jufrah->TRP      +11.4%      -4.2%      -7.3%     +11.4%
#
# NO placement now puts every part under FAO, and the first leads the fourth 10.9% to 11.4%.
#
# WHAT IS STILL A GUESS, AND NOW MORE OPEN THAN BEFORE: whether the 1943-1951 administrators drew
# Sirte into Cyrenaica. The 1934 Italian provinces put Sirte in Misurata, i.e. Tripolitania, which
# argues for the third or fourth placement, and the consistency test that refused them is gone.
# The assignment is left UNCHANGED -- issue 196 answered the area question, not the placement one,
# and 55.3/44.7 is a frontage estimate, not a measured strip. Recorded as
# oq-fez-shabiya-placement-consistency-withdrawn on fez-1943-1951 for all three pages.
#
# THE PARTITION IS THE DELIVERABLE. The three unions are exhaustive over GADM's 22 Libyan
# shabiyat and pairwise disjoint by construction, so per-territory data sums to the national
# total -- which is what makes TRP + CYR + FEZ usable alongside LBY at all.
_TRP_ADM1 = (
    "LBY.20_1",  # Tripoli
    "LBY.4_1",   # Al Jifarah
    "LBY.11_1",  # Az Zawiyah
    "LBY.10_1",  # An Nuqat al Khams
    "LBY.8_1",   # Al Marqab
    "LBY.15_1",  # Misratah
    "LBY.3_1",   # Al Jabal al Gharbi
    "LBY.17_1",  # Nalut
    "LBY.5_1",   # Al Jufrah -- the judgement; see above
)
_CYR_ADM1 = (
    "LBY.1_1",   # Al Butnan
    "LBY.13_1",  # Darnah
    "LBY.2_1",   # Al Jabal al Akhdar
    "LBY.7_1",   # Al Marj
    "LBY.12_1",  # Benghazi
    "LBY.9_1",   # Al Wahat
    "LBY.6_1",   # Al Kufrah
    "LBY.19_1",  # Surt -- the judgement; see above
)
_FEZ_ADM1 = (
    "LBY.16_1",  # Murzuq
    "LBY.18_1",  # Sabha
    "LBY.21_1",  # Wadi al Hayat
    "LBY.22_1",  # Wadi ash Shati'
    "LBY.14_1",  # Ghat
)


def build_trp_1943_1951() -> ogr.Geometry:
    """Tripolitania under British military administration = 9 GADM adm1 shabiyat, 314,598 km2
    against FAO 1952's 353,000 (-10.9%). See the partition note above for why Al Jufrah is here
    and Surt is not."""
    return _union(*(_gadm_adm1(g) for g in _TRP_ADM1))


def build_cyr_1949_1951() -> ogr.Geometry:
    """Cyrenaica = 8 GADM adm1 shabiyat, 837,876 km2 against FAO 1952's 855,400 (-2.0%).

    TWO POLITY ROWS SHARE THIS ONE FEATURE, and that is the point: CYR-1949-1951 (the Emirate of
    Cyrenaica, proclaimed 1 June 1949) and CYR-1943-1949 (the British Military Administration
    before it, added for issue 198) both declare polygon_feature_id `CYR-1949-1951`. The TERRITORY
    is the same one Britain administered from 1943; only the polity changed in 1949, so the
    geometry carries no vintage question and no second builder was written for it. Successive
    periods of one territory sharing a feature is the normal case -- validate_shared_polygons
    reports sharing only for rows that COEXIST, and these two do not, because end_year is
    exclusive. MAN-1945-1950 reuses MAN-1932-1945's feature the same way.

    This docstring previously ended "leaves Cyrenaican data for 1943-1949 with no destination --
    not something this geometry can fix", which was right about the geometry and wrong about the
    remedy: the fix was a row, not a polygon.
    """
    return _union(*(_gadm_adm1(g) for g in _CYR_ADM1))


def build_fez_1943_1951() -> ogr.Geometry:
    """Fezzan under French military administration = 5 GADM adm1 shabiyat, 463,596 km2 against
    FAO 1952's 551,100 (-15.9%), the largest of the three deviations.

    Fezzan is where GADM's 8.2% Libya-wide shortfall concentrates: it is the emptiest quarter of
    the country, so a coarse desert boundary costs proportionally most here. The deviation is
    stated rather than corrected -- scaling a polygon to hit a stated area would make the check
    that compares them circular.
    """
    return _union(*(_gadm_adm1(g) for g in _FEZ_ADM1))


def build_mmr_lwr_1852_1885() -> ogr.Geometry:
    """British Lower Burma 1852-1885 = Cliopatria's Burma BEFORE the Second Anglo-Burmese War
    minus Burma AFTER it. The territory Britain took in 1852 is the difference between the two
    steps that bracket the war, so the source defines it without anyone having to enumerate
    provinces:

        Burma 1842-1852    552,405 km2    before
        Burma 1853-1858    437,084 km2    Upper Burma after annexation
        difference         115,321 km2    page declares 116,000 -> 0.6%

    Years 1850 and 1855 are each inside exactly ONE step, which _cliopatria_feature requires --
    the same care build_btl_1920_1957 documents, and that builder is the model here: British
    Togoland is likewise "Ghana after incorporation minus the Gold Coast before it".

    THE PAGE'S OWN RECIPE WAS WRONG IN TWO WAYS, and neither could have been caught by area alone
    because the row carried no geometry at all. It read `MMR.2_1+MMR.13_1+MMR.15_1`:

      * MMR.13_1 is SHAN -- 155,756 km2 of the northeastern plateau, annexed with UPPER Burma in
        1885-87, i.e. after this row ends. The page's own component table names Ayeyarwady in that
        slot, which is MMR.1_1: a GID transposition swapped the Irrawaddy delta for a highland
        state that was never in Lower Burma.
      * It listed three GIDs where the table lists FOUR components, omitting Tenasserim.

        as written (Bago+Shan+Yangon)         203,832 km2   +76%
        as apparently intended (Bago+Ayeyarwady+Yangon)  81,839 km2   -29%
        adding Tanintharyi                   123,140 km2    +6%
        adding Mon as well                   134,689 km2   +16%
        adding Rakhine as well               170,183 km2   +47%

    Every GADM reading needs a judgement about how much of Tenasserim and whether Arakan counts.
    The Cliopatria difference needs none: it is what the source says changed hands in 1852, and it
    lands within 0.6% of the page's independently-derived figure. So the GADM recipe is abandoned
    rather than repaired.
    """
    return _difference(
        _valid(_cliopatria_feature("Burma", 1850), "Cliopatria Burma @1850"),
        _valid(_cliopatria_feature("Burma", 1855), "Cliopatria Burma @1855"),
    )


def build_fcc_1862_1887() -> ogr.Geometry:
    """French Cochinchina = Cliopatria's Vietnam BEFORE the French conquest of the south minus
    Vietnam AFTER it. Exactly the MMR-LWR-1852-1885 pattern: the territory that changed hands is
    the difference between the two steps that bracket the war, so the source defines it without
    anyone enumerating provinces -- and here nobody could have, because GADM 4.1's fetched set has
    no VNM file at all (re-measured 2026-08-17: adm0 99 countries, adm1 80, adm2 Indonesia only).

        Vietnam 1834-1858    300,525 km2    before the Cochinchina campaign
        Vietnam 1859-1867    234,392 km2    after
        difference            66,277 km2    in 4 parts

    THE OBVIOUS CANDIDATE WAS THE WRONG SHAPE, which is why this row sat unbuilt: Cliopatria's
    "French Indochina" is the whole federation at 753,049 km2, 11x this row's territory, and its
    own successor FID-1887-1954 already uses it. The difference is a different question put to the
    same source.

    Three of the four parts are boundary jitter between the two steps, not territory: 49.6 km2 at
    107.5-107.6E/12.37-12.44N, 84.9 km2 at 109.4E/13.0N and 152.6 km2 at 109.3E/13.5-14.0N -- the
    last two on the central coast around Nha Trang and Qui Nhon, 150-300 km from Cochinchina and
    on the wrong side of the 1862 line. `_keep_parts_within` drops the two coastal ones by
    envelope (104-108.5E, 8-12.5N):

        kept       66,039 km2   the Mekong delta and Saigon, 104.4-108.0E, 8.5-12.4N
        dropped       238 km2   0.36%

    66,039 km2 against the ~65,000 km2 usually stated for Cochinchina, +1.6%. The page declares no
    area at all, so there is no in-repo figure to check against and the external one is what there
    is; `polygon_area_km2` is set to the measured 66,039 with that stated externally, NOT the other
    way round.

    VINTAGE CAVEAT, stated because it is real. France took the three eastern provinces in 1862 and
    the three western ones in 1867, but Cliopatria models the whole loss at its 1859 step break --
    the campaign began in 1858. So this polygon is the SIX-province Cochinchina for the row's whole
    1862-1887 span, and overstates 1862-1867, when France held only the east. The row spans 25
    years of which 20 are six-province, and no source here can split the two halves: the 1868-1869
    step is 234,478 km2, i.e. Cliopatria records no further reduction in 1867. `proxy`, for that
    reason, rather than `assigned`.
    """
    before = _valid(_cliopatria_feature("Vietnam", 1855), "Cliopatria Vietnam @1855")
    after = _valid(_cliopatria_feature("Vietnam", 1860), "Cliopatria Vietnam @1860")
    ceded = _difference(before, after)
    kept = _keep_parts_within(ceded, 104.0, 8.0, 108.5, 12.5)
    if kept is None or kept.IsEmpty():
        raise ValueError("build_fcc_1862_1887: the Cochinchina envelope kept nothing")
    return kept


# The Chile-Bolivia boundary fixed by the Treaty of Mutual Benefits (10 August 1866) and
# reaffirmed by the 1874 Treaty of Sucre: the 24th parallel south. Everything Chile gained in
# 1883-1884 -- Tarapaca from Peru, the Bolivian Litoral, and the Tacna-Arica provinces it
# administered from 1883 -- lies north of it, so ONE number defines the whole northern edge of
# pre-war Chile. See build_chl_1810_1884.
CHL_1866_PARALLEL = -24.0


def build_chl_1810_1884() -> ogr.Geometry:
    """Pre-War-of-the-Pacific Chile = CShapes' Chile SOUTH OF THE 24TH PARALLEL.

    THE CZN-1903-1979 PATTERN, not a proxy: the row's northern boundary is not estimated, it is
    a treaty line. The 1866 Treaty of Mutual Benefits fixed the Chile-Bolivia border at 24 deg S
    and the 1874 Treaty of Sucre reaffirmed it, and every acre Chile acquired in 1883-1884 lies
    north of that parallel. So the only ingredient needed is a Chile polygon in the SAME mapping
    convention as this family's other three rows, which CShapes supplies:

        CShapes 155, 1886-1899 step        746,276 km2   ESRI:54034
        clipped south of 24 deg S          600,669 km2
        removed north of it                145,607 km2
        less Easter Island (see below)     -    179 km2
        PUBLISHED                          600,490 km2

    WHY IT SAT EMPTY, and why the previous answer was right about the source it tested and wrong
    about the conclusion. Issue 158 declined Cliopatria's "Republic of Chile" (313,424 km2 at
    1866-1879) because attaching it would have encoded a 2.4x step at 1883 that is mostly the
    difference between two mapping conventions -- CShapes carries Patagonia as CLAIMED, Cliopatria
    excludes it as not effectively controlled -- rather than territory. That reasoning holds and is
    not overturned here. What did not follow is "therefore this row cannot have a polygon": the
    convention mismatch is an argument for STAYING INSIDE CShapes, and inside CShapes the
    annexation is expressible as a clip. The resulting step is 746,276 / 600,490 = 1.24x, and the
    24.2% is the annexation itself rather than a change of source.

    THE PAGE'S OWN ARITHMETIC WAS WRONG BY 62%, which is why the clip was worth measuring rather
    than assuming. The page said the 1886 polygon "already incorporates ~240,000 km2 of territory
    annexed in 1883-1884" and estimated the row at "~516,000-520,000 km2". Measured, the territory
    north of 24 deg S in that polygon is 145,607 km2, so the estimate was ~85,000 km2 too small.
    Issue 158's own figure (~180,000) is also too large. Independent arithmetic agrees with the
    measurement, not with either estimate: modern Chile 756,096 km2 minus Tarapaca region 42,226
    minus Antofagasta region 126,049 PLUS Taltal province 20,405 -- Taltal is Antofagasta's
    southernmost province and was Chilean before the war -- is 608,226, which scaled onto CShapes'
    slightly smaller base (746,276/756,096) is 600,325 against the measured 600,490: 0.03%.

    ONE PART IS DROPPED, by envelope (lon -85 to -60, lat -60 to -24): Easter Island, 179 km2 at
    109.4W/27.1S, which Chile annexed in September 1888 and therefore did not hold during this
    row. That is 0.03% of the clip and the only part outside the South American envelope; the 123
    kept parts span 75.7W-66.4W and 55.9S-24.0S, i.e. the mainland plus Tierra del Fuego and the
    Patagonian archipelago. Neither Juan Fernandez nor the Desventuradas appears in the CShapes
    step at all, so nothing there had to be judged.

    `proxy`, for a reason on the OTHER boundary. The eastern limit is the post-1881 one: the
    Boundary Treaty of 23 July 1881 settled Patagonia with Argentina, and before it Chile claimed
    far more of it than CShapes' 1886 polygon shows. So this polygon UNDERSTATES Chile's claimed
    extent for 1810-1881 -- 71 of the row's 74 years -- by an amount no fetched source measures,
    and the direction is opposite to the one the annexation clip corrects. Both facts are on the
    page. The 1899-1902 CShapes step (698,984 km2) is not used and is a separate oddity belonging
    to CHL-1899-1902.
    """
    chile = _valid(_cshapes2_step(155, 1886, 1899), "CShapes 155 @1886-1899")
    north_of_parallel = ogr.CreateGeometryFromWkt(
        f"POLYGON((-120 {CHL_1866_PARALLEL},-30 {CHL_1866_PARALLEL},-30 -5,"
        f"-120 -5,-120 {CHL_1866_PARALLEL}))"
    )
    south = _difference(chile, north_of_parallel)
    kept = _keep_parts_within(south, -85.0, -60.0, -60.0, CHL_1866_PARALLEL)
    if kept is None or kept.IsEmpty():
        raise ValueError("build_chl_1810_1884: the South American envelope kept nothing")
    return kept


def build_tur_1913_1914() -> ogr.Geometry:
    """The Ottoman Empire during 1913 = CShapes 640's `1913-1914` step, named by its bounds.

    THE ROW WAS PUBLISHING A STEP THAT BEGINS AFTER IT ENDS. It covered 1913 (end_year exclusive)
    with `polygon_feature_year: 1914`, and 1914 sits in two steps -- `1913-1914` and `1914-1918`.
    find_feature prefers the step whose start_year equals the queried year, so it took
    `1914-1918`: the row published 1,705,971 km2 while DECLARING 1,785,218, a 4.5% disagreement
    between a page and its own geometry that check A could not see, because 200 km2 of that gap
    is simplification and the rest is a different step entirely.

    It also made TUR-1913-1914 and TUR-1914-1918 publish IDENTICAL geometry, which is why the
    period-fit gate carried both an A entry and a B pair for this row.

    WHY THE `1913-1914` STEP AND NOT `1913-1913`. CShapes splits 1913 in two because the Ottoman
    border moved during it -- the Treaty of London in May, Bucharest in August, and the
    Ottoman-Bulgarian treaty in September that returned Edirne:

        1913-1913   1,912,569 km2   the earlier extent
        1913-1914   1,784,488 km2   the extent that carried into 1914

    The page declares 1,785,218, a 0.04% match to the second, so the second is what this row has
    always intended. For a row covering a full year the settled end-of-year extent is also the
    more useful one.

    Neither step can be selected by `polygon_feature_year` at all -- see _cshapes2_step.
    """
    return _cshapes2_step(640, 1913, 1914)


def build_pol_1919_1920() -> ogr.Geometry:
    """Poland after the Treaty of Saint-Germain = CShapes 290's `1919-1920` step, by its bounds.

    THE ROW WAS PUBLISHING THE POLYGON ITS OWN PAGE REJECTS BY NAME. CShapes gives gwcode 290
    three steps containing 1919:

        1918-11-11 / 1919-06-27   130,205 km2   post-independence, pre-Versailles
        1919-06-28 / 1919-09-09   177,762 km2   post-Versailles, EXCLUDES Galicia
        1919-09-10 / 1920-10-06   256,575 km2   post-Saint-Germain, Galicia incorporated

    Two of them start in 1919, so `polygon_feature_year: 1919` left find_feature's exact-start
    preference tied and the winner was decided by shapefile row order (issue 100's mechanism). Row
    order handed back the middle one -- 177,762 km2 -- while the page names the Saint-Germain step
    four times as "the polygon for this row" and rejects the middle one explicitly because it
    "excludes Galicia" and "would understate the actual territorial extent by ~44%".

    The error was invisible to validate_polygons check A because `polygon_area_km2: 177754` had
    been back-filled FROM the attached geometry (a 2026-07-24 caveat on the page records that
    edit), so the check compared the wrong polygon against its own area and passed.

    WHY A CONSTRUCTED FEATURE AND NOT A `polygon_feature_year` FIX. No year names the wanted step:
    1919 is shared by three candidates, and 1920 resolves deterministically to the NEXT step
    (1920-10-07 / 1921-03-17, 284,599 km2), which begins after this row's period and which the
    page assigns to the successor POL-1920-1921. The page also carried
    `polygon_feature_date: 1919-09-10`, an attempt to pin the step that nothing in the pipeline
    reads. Naming the step by its bounds is the same remedy TUR-1913-1914 got -- see
    _cshapes2_step -- and `1919-1920` is unique among gwcode 290's steps.

    This does not touch the row's residual `polygon_vintage_drift`: the Saint-Germain extent still
    understates October-December 1920 by ~11%, which is the page's own open question.
    """
    return _cshapes2_step(290, 1919, 1920)


def build_f206_2011_2025() -> ogr.Geometry:
    """Sudan and South Sudan as one reporting unit, 2011 onward = CShapes 625 union 626.

    Built from the SAME features the two members bind -- SDN-2011-2025 uses gwcode 625 and
    SSD-2011-2025 uses 626 -- so the aggregate cannot drift from its parts. Measured, the union is
    2,486,805 km2 against SUD-1956-2011's 2,486,812: a ratio of 1.0000, which is the check that
    matters, because this entity exists to describe exactly the territory unified Sudan had.

    The 8.9 km2 the two members intersect is sliver along their shared boundary from simplifying
    each independently, the same artefact documented for TRP/CYR in issue 156; the union absorbs it.
    """
    return _union(_cshapes2_feature(625, 2015), _cshapes2_feature(626, 2015))


# ---- FAOSTAT reporting-area polities (2026-09-24) -------------------------------------------
# Seven FAOSTAT areas report a territory that is not the territory of the polity period covering
# their years (see manual_territory_routes in pipelines/faostat-era-matching/match.R). Each
# builder below composes the reporting area from the SAME features its container and siblings
# bind, so the part cannot drift from the whole it sits in.


def build_pak_wp_1949_1971() -> ogr.Geometry:
    """West Pakistan, 1949-1971 = CShapes 770's 1967-1971 step (the whole of Pakistan, both
    wings) MINUS CShapes 771 (Bangladesh), i.e. PAK-1949-1971's ground net of East Pakistan.

    Measured, the difference is identical to CShapes 770's own post-1971 step (symmetric
    difference 0.0 km2), so it is the same ground PAK-1971-2025 binds.
    """
    return _difference(_cshapes2_feature(770, 1968), _cshapes2_feature(771, 1980))


def build_idn_xtl_1976_2002() -> ogr.Geometry:
    """Indonesia net of East Timor, 1976-2002 = CShapes 850's 1976-2002 step MINUS CShapes 860
    (East Timor, 2002 onward). Symmetric difference against CShapes 850's 2002 step: 0.9 km2."""
    return _difference(_cshapes2_feature(850, 1990), _cshapes2_feature(860, 2010))


def build_isr_ra_1967_2025() -> ogr.Geometry:
    """Israel's national-statistics reporting area from 1967 = CShapes 666's 1979-2019 step
    MINUS GADM 4.1's Palestine (West Bank and Gaza Strip).

    Keeps the 1949 armistice-line territory and the Golan Heights (1,112 km2 outside the
    1948-1967 step). GADM's West Bank includes East Jerusalem, so this polygon does NOT carry
    East Jerusalem (~70 km2) although the statistics it stands for do: the one known gap, stated
    on the page. Sinai is outside by construction (it is not in the 1979 step).
    """
    return _difference(_cshapes2_feature(666, 1990), _gadm_adm0("PSE"))


def build_cyp_ra_1975_2025() -> ogr.Geometry:
    """Cyprus, area under the effective control of the Government of the Republic of Cyprus,
    from 1975 = CShapes 352 (the whole island, the outline CYP-1879-2025 binds) INTERSECTED with
    Cliopatria's "Republic of Cyprus" 1976-2023 step, whose northern edge is the ceasefire line.

    Intersection rather than Cliopatria alone because Cliopatria's coast is coarse (its 1961-1975
    whole-island step measures 11,437 km2 against CShapes' 9,128): the outline comes from the
    container, only the line comes from Cliopatria. Result 5,952 km2; the area outside it is
    3,176 km2, centred at 33.48 E 35.25 N.
    """
    acc = _cshapes2_feature(352, 1990).Intersection(
        _cliopatria_feature("Republic of Cyprus", 1990)
    )
    return ogr.ForceToMultiPolygon(acc)


def build_scg_xk_1999_2006() -> ogr.Geometry:
    """Serbia and Montenegro net of Kosovo, 1999-2006 = CShapes 345's 1992-2006 step MINUS
    CShapes 347 (Kosovo, the feature KOS-2008-2025 binds)."""
    return _difference(_cshapes2_feature(345, 2000), _cshapes2_feature(347, 2010))


def build_srb_xk_2006_2008() -> ogr.Geometry:
    """Serbia net of Kosovo, 2006-2008 = CShapes 340's 2006-2008 step MINUS CShapes 347 (Kosovo).
    Symmetric difference against CShapes 340's 2008 step (SRB-2008-2025): 0.0 km2."""
    return _difference(_cshapes2_feature(340, 2007), _cshapes2_feature(347, 2010))


def build_mar_xesh_1975_2025() -> ogr.Geometry:
    """Morocco net of Western Sahara, 1975-2025 = CShapes 600's 1958-1975 step MINUS GADM 4.1's
    Western Sahara (ESH).

    Starting from CShapes 600's 1958-1975 step (403,128 km2, 100.00% inside both MAR-1975-1979 and
    MAR-1979-2025) rather than the 1979-2019 step avoids 215 disconnected CShapes-vs-GADM slivers
    totalling 2,570 km2 south of 27.66N, while subtracting GADM ESH removes the 402 km2 rim along
    the 27d40'N parallel so the result (402,726 km2 geodesic) has 0.00 km2 overlap with
    ESH-1975-2025.
    """
    return _difference(_cshapes2_feature(600, 1970), _gadm_adm0("ESH"))


def build_f215_1961_1964() -> ogr.Geometry:
    """Tanganyika and Zanzibar as one reporting unit, 1961-1964 = CShapes 510's 1961-1964 step
    (Tanganyika, the feature TZA-1961-1964 binds) UNION CShapes 511's 1895-1963 step (Zanzibar,
    the feature ZNZ-1890-1963 binds). The two do not intersect; the union equals CShapes 510's
    post-1964 step (TZA-1964-2025) to within 0.00003 km2."""
    return _union(_cshapes2_feature(510, 1962), _cshapes2_feature(511, 1950))


def build_bwi_1833_1962() -> ogr.Geometry:
    """British West Indies colonial aggregate = the eleven territories the page enumerates.

    The recipe was written in `polygon_feature_id` as the string
    `gadm-union-JAM+TTO+BRB+BHS+ATG+GRD+VCT+DMA+LCA+KNA+MSR` with no builder, and the extract had
    no Jamaica or Trinidad and Tobago, so 24 rows of FAO "British West Indies" data landed on a
    polity with no territory. Both countries were fetched on 2026-08-10; the other nine were
    already present.

        JAM 11,000.0   BHS 13,388.1   TTO 5,159.1   DMA  754.2   LCA  614.4
        BRB    434.6   ATG    435.8   VCT   397.9   GRD  359.5   KNA  267.1   MSR 100.6
        union 32,912 km2    page declares 34,766 -> -5.3%

    FAO CANNOT SETTLE THE 5.3%, and it is worth saying why rather than implying the union is
    5% short of something known. FAO 1952's stated-area table has NO British West Indies
    aggregate -- only per-member rows (`British West Indies Jamaica`, `... Bahamas`, `...
    Cayman Islands`, `... Turks and Caicos`) plus separate `Leeward Islands` and `Windward
    Islands` groups. And two of those members are unusable:

        British West Indies Bahamas   1,400 km2   the Bahamas are 13,880
        British West Indies Jamaica   1,420 km2   Jamaica is 10,991

    roughly a factor of ten out, where the same table gives Cape Verde 4,030 against an actual
    4,033 and the Channel Islands 190 against 194. So those two rows are a units or OCR defect
    in the source extraction, not a disagreement about territory -- the class issue 111
    describes. Reported there.

    The page also excludes VGB, CYM and TCA "pending creation of those polity entries", and
    their combined ~1,300 km2 is most of the 1,854 km2 gap, which is the likeliest explanation
    for the declared figure being higher than the eleven-member union.
    """
    return _union(*(_gadm_adm0(c) for c in (
        "JAM", "TTO", "BRB", "BHS", "ATG", "GRD", "VCT", "DMA", "LCA", "KNA", "MSR")))


def build_bli_1833_1960() -> ogr.Geometry:
    """British Leeward Islands Colony 1833-1960 = the five modern territories it federated.

    The page carried the recipe in its `polygon_feature_id` as the string
    `gadm-union-ATG+KNA+MSR+DMA+VGB` and no builder, so the build logged
    "feature not found" and 24 rows of FAO Leeward Islands data landed on a polity with no
    territory (issues 3 and 155). The recipe is right; it just had nowhere to run.

        Antigua and Barbuda    435.8 km2
        Saint Kitts and Nevis  267.1
        Montserrat             100.6
        Dominica               754.2
        British Virgin Islands 169.4
        union                1,727.1 km2   page declares 1,716 -> 0.6%

    Dominica is included because it WAS a Leeward Island for most of this span: transferred
    from the Leeward Islands to the Windward Islands group in 1940, seventeen years before the
    colony was dissolved in 1956 and twenty before this row ends. So the union overstates the
    1940-1960 tail by Dominica's 754 km2 -- 44% of the total -- which is recorded on the page as
    an open question rather than smoothed away by dropping an island that belonged here for 107
    of the row's 127 years.
    """
    return _union(*(_gadm_adm0(c) for c in ("ATG", "KNA", "MSR", "DMA", "VGB")))


def build_win_1833_1960() -> ogr.Geometry:
    """British Windward Islands Colony 1833-1960 = the four islands it grouped in 1940-1960.

    The Leeward half of the British Caribbean got a polity (BLI-1833-1960, issues 3 and 155);
    the Windward half did not, so three FAO 1952 label variants carrying 13 rows had nowhere
    to route (issue 18). The only alternatives were BWI-1833-1962 at ~34,766 km2 -- 16x this
    colony -- or a single island, which understates it 3-6x.

        Grenada                359.5 km2
        Saint Lucia            614.4
        Saint Vincent          397.9
        Dominica               754.2
        union                2,126.1 km2

    THE COMPOSITION IS MEASURED, NOT ASSUMED, because the source prints the parent and the
    parts in the same column. FAO 1952's 1950 land-use table gives `Windward Islands` a total
    of 215.0 thousand ha = 2,150 km2, which the four-island union matches to 1.1%. The three
    island sub-entries in that same table -- Grenada 34.0, St Lucia 62.0, St Vincent 34.0
    thousand ha -- sum to only 1,300 km2, and Dominica's 754 is the difference. So Dominica is
    IN (transferred from the Leeward Islands in 1940) and Barbados is OUT (434.6 km2, left the
    Windward Islands government in 1885) -- both of which the administrative history says
    independently.

    This is therefore the POST-1940 composition, held for the whole 1833-1960 span, because it
    is the composition the data measures: the group population totals (247 thousand in 1937,
    279 in 1951) also fit the four-island unit throughout. Same choice and same reason as
    build_bli_1833_1960 above, and the two rows consequently BOTH claim Dominica for the years
    they share -- 754 km2 of deliberate, documented overlap, on both pages.
    """
    return _union(*(_gadm_adm0(c) for c in ("GRD", "LCA", "VCT", "DMA")))


def build_ind_1800_1886() -> ogr.Geometry:
    """British India 1800-1886 = Cliopatria's "British Raj" at 1880, MINUS Ceylon and the
    European enclaves that were never British.

    CEYLON IS THE WHOLE POINT, and it is 65,600 km2. Cliopatria's "British Raj" feature
    includes it, so this row -- the only IND period bound to Cliopatria rather than to CShapes
    750 -- geometrically contained LKA-1800-2025 at 99.5% of Ceylon. Ceylon was a separate
    Crown Colony from 1802, administered from Colombo and answering to the Colonial Office
    rather than to the India Office. It was never part of British India, and every CShapes-bound
    IND period correctly contains 0 km2 of it. Measured:

        IND-1800-1886 n LKA-1800-2025    65,600 km2
        every other IND period n LKA          0 km2

    THE DECLARED AREA AGREED WITH THE GEOMETRY BECAUSE BOTH INCLUDED CEYLON. The page declared
    4,209,917 and the polygon measured 4,209,869 -- a 0.001% match that looked like confirmation
    and was two errors cancelling, the same shape as IDN-OTH-1949-1951's West Papua (PR 182).

    The two European enclaves are subtracted as well, and for this span that is unambiguous:
    Portuguese India was Portuguese until December 1961 and French India French until October
    1954, so both were foreign for the whole of 1800-1886. They are small -- 1,299 and 311 km2
    inside this feature -- but they cost nothing to remove and leaving them would keep a known
    double claim in a row being rebuilt anyway.

    Each subtrahend is the SAME geometry the other row publishes, not a re-derivation, so the
    pairs cannot drift apart: CShapes 780 at 1948 is what LKA-1800-2025 binds, and the two
    enclave builders are the ones PTIND-1816-1961 and FRIN-1816-1954 use.

    WHAT THIS DOES NOT FIX -- REVISED 2026-08-13, and the earlier text overstated the blocker.
    It said the CShapes-bound periods "cannot be subtracted the same way, because IND-1949-2025
    spans both sides of 1954 and 1961". That is true of IND-1949-2025 ALONE. The five periods
    IND-1886-1893 .. IND-1947-1949 all end in or before 1949, five years before Pondicherry and
    twelve before Goa, so for them the subtraction is as unambiguous as it is here -- and they
    now do it, via _british_india_minus_enclaves(). Only IND-1949-2025 remains, and it does need
    a periodisation decision (issue 84).
    """
    return _difference(
        _valid(_cliopatria_feature("British Raj", 1880), "Cliopatria British Raj @1880"),
        _envelope_of(_cshapes2_feature(780, 1948)),
        build_ptind_1816_1961(),
        build_frin_1816_1954(),
    )


def _british_india_minus_enclaves(gwsyear: int, gweyear: int) -> ogr.Geometry:
    """A CShapes 750 step MINUS Portuguese India MINUS French India.

    THE ENCLAVES WERE NEVER BRITISH AND THE DOUBLE-COUNT WAS CONTINUOUS. Measured on the built
    GeoPackage before this change, every CShapes-bound British India period contained both:

        each IND period n PTIND-1816-1961    3,719 km2   98.4% of Portuguese India
        each IND period n FRIN-1816-1954       520 km2   95.2% of French India

    Portuguese India (Goa, Daman, Diu) was Portuguese until December 1961 and French India
    (Pondicherry, Karikal, Mahe, Yanam) French until October 1954, so for every period ending in
    or before 1949 both were foreign for the whole span and the subtraction needs no judgement.
    That is what makes this safe here and unsafe for IND-1949-2025, which straddles both
    annexation dates -- see the BUILDERS note and issue 84.

    THE SUBTRACTION ITSELF LEAVES NO RIM, AND THE PUBLISHED POLYGON STILL DOES. Both were
    measured, because they disagree and the difference is build_database.py rather than this
    recipe:

        this builder's own geometry n PTIND     0.00 km2      n FRIN     0.00 km2
        the published GeoPackage    n PTIND    13.60 km2      n FRIN    47.20 km2

    CShapes' India covers both GADM enclaves completely, so the raw difference removes them
    outright -- unlike Cliopatria's British Raj, whose coastline disagrees with GADM's and leaves
    build_ind_1800_1886() with 8.3 km2 of Goa and 40.2 km2 of Puducherry. What puts a rim back is
    write_gpkg()'s Douglas-Peucker simplification: it moves every boundary by up to the tolerance,
    including the freshly cut enclave holes, and the same step is why these rows publish ~0.011%
    less area than the builder computes. So the double-count falls 3,719 -> 13.6 km2 (99.6% gone)
    and 520 -> 47.2 (90.9% gone) rather than to zero, and the remainder is a property of the
    published simplification, not of the recipe. Recorded rather than rounded to "fixed".

    THE STEP IS NAMED BY ITS BOUNDS rather than by a year, because two of these rows would
    otherwise pick the wrong geometry: `polygon_feature_year: 1914` on IND-1914-1937 matches BOTH
    the 1899-1914 step (4,819,795 km2) and the 1914-1931 one (4,894,456), and only
    find_feature's exact-start preference separates them. Each wrapper below passes the bounds of
    the step its row was already bound to, so this change subtracts the enclaves and moves
    nothing else.

    Each subtrahend is the SAME geometry PTIND-1816-1961 and FRIN-1816-1954 publish, not a
    re-derivation, so the pairs cannot drift apart.
    """
    return _difference(
        _cshapes2_step(750, gwsyear, gweyear),
        build_ptind_1816_1961(),
        build_frin_1816_1954(),
    )


def build_ind_1886_1893() -> ogr.Geometry:
    """British India 1886-1893 = CShapes 750's `1886-1893` step minus the two enclaves.

    4,652,712 km2 measured on the step, 4,648,466 after the cut, 4,647,939 published -- the last
    gap being write_gpkg's simplification."""
    return _british_india_minus_enclaves(1886, 1893)


def build_ind_1893_1914() -> ogr.Geometry:
    """British India 1893-1914 = CShapes 750's `1899-1914` step minus the two enclaves.

    The row spans 1893-1913 and CShapes splits it in two -- `1893-1898` and `1899-1914` -- at
    identical area (4,819,795 km2 both). The row was bound to the later step via
    `polygon_feature_year: 1899`; that binding is preserved so this change is the subtraction
    only. 4,815,549 after the cut, 4,815,028 published."""
    return _british_india_minus_enclaves(1899, 1914)


def build_ind_1914_1937() -> ogr.Geometry:
    """British India 1914-1937 = CShapes 750's `1914-1931` step minus the two enclaves.

    CShapes also has a `1931-1937` step at bit-identical area (4,894,456 km2) whose only changed
    field is `capname`, Calcutta to New Delhi -- the row's page already establishes that this is
    not a territorial change. 4,890,210 after the cut, 4,889,739 published."""
    return _british_india_minus_enclaves(1914, 1931)


def build_ind_1937_1947() -> ogr.Geometry:
    """British India 1937-1947 = CShapes 750's `1937-1947` step minus the two enclaves.

    Burma is already out of this step. 4,227,508 km2 measured on it, 4,223,262 after the cut,
    4,223,063 published."""
    return _british_india_minus_enclaves(1937, 1947)


def build_ind_1947_1949() -> ogr.Geometry:
    """India 1947-1949 = CShapes 750's `1947-1949` step minus the two enclaves.

    Post-partition India, and the last period that can be cut without a periodisation decision:
    it ends on 1949-01-04, five years before France ceded Pondicherry and twelve before India
    annexed Goa. 3,046,196 km2 in CShapes, 3,041,950 after the cut, 3,041,829 published."""
    return _british_india_minus_enclaves(1947, 1949)


def build_ind_xfp_1949_1954() -> ogr.Geometry:
    """India excluding French and Portuguese India, 1949-1954 (WP-P8, issue #197).

    CShapes 750's `1949-2019` terminal-extent step MINUS Portuguese India (`PTIND-1816-1961`)
    MINUS French India (`FRIN-1816-1954`). Forms an exact 3-way partition of `IND-1949-2025`
    alongside `FRIN-1816-1954` and `PTIND-1816-1961` for 1949-1954 without splitting the live
    national row `IND-1949-2025`.
    """
    return _british_india_minus_enclaves(1949, 2019)


def build_ind_xpt_1954_1961() -> ogr.Geometry:
    """India excluding Portuguese India, 1954-1961 (WP-P8, issue #197).

    CShapes 750's `1949-2019` terminal-extent step MINUS Portuguese India (`PTIND-1816-1961`).
    Covers the interval between the de facto transfer of French India (October 1954) and the
    annexation of Portuguese India (December 1961), forming an exact 2-way partition of
    `IND-1949-2025` alongside `PTIND-1816-1961`.
    """
    return _difference(_cshapes2_step(750, 1949, 2019), build_ptind_1816_1961())


def build_frin_1816_1954() -> ogr.Geometry:
    """French India 1816-1954 = the modern Puducherry union territory, GADM adm1 IND.27_1.

    Puducherry UT is the four southern establishments -- Pondicherry, Karikal, Mahe and Yanam --
    as six disjoint parts, which is why one adm1 feature covers all four.

        IND.27_1 Puducherry     547 km2
        the page declares       510 km2   -> +7.3%

    CHANDERNAGORE IS NOT INCLUDED, and the direction of the error is worth reading carefully.
    Chandernagore (~19 km2) was ceded in 1952 and merged into West Bengal, so it is not separable
    above adm3. Omitting it should make this polygon SMALLER than the declared 510, and instead it
    is 7% LARGER -- so modern Puducherry UT is about 13% bigger than the four historical enclaves
    it descends from. Both effects are inside the 25% tolerance and the row is `estimate`, which is
    what that status is for.

    Compare build_ptind_1816_1961(), Portuguese India, which needed two adm1 features for Goa and
    Daman-and-Diu.
    """
    return _gadm_adm1("IND.27_1")

def build_idn_jvm_1949_1951() -> ogr.Geometry:
    """Java and Madura, 1949-1951 = the six modern provinces of Java island.

    CORRECTS the page's `polygon_feature_id`, which read
    `IDN.7_1+IDN.10_1+IDN.11_1+IDN.29_1`. Three of those are Java (Jakarta Raya,
    Jawa Tengah, Jawa Timur) but IDN.29_1 is SULAWESI UTARA, a different island
    entirely; and the list omitted half of Java.

    Java island is Banten IDN.4_1, Jakarta Raya IDN.7_1, Jawa Barat IDN.9_1, Jawa
    Tengah IDN.10_1, Yogyakarta IDN.33_1 and Jawa Timur IDN.11_1. Madura needs no
    separate feature: it is part of Jawa Timur.

    Banten and Yogyakarta are included because the unit is named for the ISLAND.
    Banten was part of West Java until 2000 and Yogyakarta was a Special Region,
    so neither existed as a separate province in 1949-1951, but both are on Java
    and their territory was inside the reporting unit.

    VERIFIED: 132,720 km2 against the page's own 132,000 -- 0.5%, which is what
    confirms this province set rather than the four the page listed.

    NOT REGISTERED in BUILDERS, and not because the polygon is wrong. Attaching it
    makes audit_family_shadowing fail against NNG-1949-1963 at a 3.1x ratio, on a
    TIED type rank, because NNG carries iso3 IDN although it was Dutch until 1963.
    Java and West Papua are geographically disjoint, so that is a false positive
    driven by NNG's iso3, not a territorial error here. It is entangled with the
    IDN-OTH question -- see the issue -- so all three 1949-1951 rows want settling
    together rather than one at a time.
    """
    return _union(
        _gadm_adm1("IDN.4_1"),
        _gadm_adm1("IDN.7_1"),
        _gadm_adm1("IDN.9_1"),
        _gadm_adm1("IDN.10_1"),
        _gadm_adm1("IDN.33_1"),
        _gadm_adm1("IDN.11_1"),
    )


def build_idn_oth_1949_1951() -> ogr.Geometry:
    """Other islands of Indonesia, 1949-1951 = Indonesia minus Java-and-Madura
    minus Bali-and-Lombok, which is what the page's `IDN-complement-JVM-BLB` says.

    Built as a complement so the three 1949-1951 rows partition Indonesia exactly:
    any area not in the other two lands here, with no gap and no double count. That
    property is why it must be derived rather than enumerated -- listing the other
    27 provinces by hand would break the partition the moment GADM re-splits one.

    WEST PAPUA IS SUBTRACTED TOO, and the source is what settles it. Modern
    Indonesia includes Papua, but Netherlands New Guinea stayed Dutch until 1962, so
    subtracting only Java and Bali left 405,513 km2 of Dutch territory inside a
    1949-1951 Indonesian row -- 98.8% of NNG-1949-1963, which is the overlap
    whep#514 reported.

    The page's own polygon_area_km2 of 1,757,495 included Papua, so the recorded
    figure had to be settled against the territory rather than assumed correct. FAO's
    1952 yearbook lists the two as SEPARATE REPORTING UNITS:

        Indonesia (ASIA)     1947    1,904,350 km2
        New Guinea (ASIA)    1951      412,780 km2

    NNG-1949-1963 declares 410,361, a 0.6% match to FAO's New Guinea. The 1,904,350
    figure is a PRE-INDEPENDENCE 1947 total for the whole Dutch East Indies, which is
    how the anachronism entered the page: 1,757,495 is that total less Java and Bali.
    The Netherlands held West Papua until 1962 -- which is the entire reason
    NNG-1949-1963 exists as a row at all.

    PAPUA IS SUBTRACTED AS GADM PROVINCES, NOT AS NNG'S OWN CShapes FEATURE, and the
    reason is measured. Subtracting `_cshapes2_feature(851, 1955)` -- the feature
    NNG-1949-1963 binds to -- is the obvious choice, since cutting both rows from one
    source ought to keep them from drifting. It does not survive publication:

        minus CShapes 851             1,341,857 km2   n published NNG   341 km2
        minus GADM Papua provinces    1,335,103 km2   n published NNG     0 km2

    GADM's Papua coastline does not follow CShapes', so `_gadm_adm0("IDN")` minus 851
    leaves a hairline coastal RIM of GADM Papua behind -- 1,031 fragments, 6,140 km2,
    largest 268 km2. Every fragment is outside 851 by construction, so the unsimplified
    intersection really is zero; then build_database simplifies the two rows
    INDEPENDENTLY at 0.01 degrees (~1.1 km), the rim's edges wobble back across the
    boundary, and 341 km2 of double claim reappears in the published GeoPackage. Cutting
    GADM with GADM leaves no rim to wobble.

    It also fits the source better. FAO 1952 gives New Guinea 412,780 km2:

        GADM Papua + Papua Barat   412,305 km2   0.1%
        CShapes 851                410,361 km2   0.6%

    THE RESIDUAL IS NOW A GAP, NOT AN OVERLAP, and that is the intended direction.
    GADM Papua is ~1,900 km2 larger than CShapes 851, so that much coastal fringe is
    subtracted here while NNG-1949-1963 (still CShapes-bound) does not cover it, and it
    belongs to no polity. A gap of 1,900 km2 is strictly preferable to a double count of
    405,513: unassigned territory is visible and honest, whereas doubly-claimed territory
    silently inflates any area-weighted aggregate over it.
    """
    return _difference(
        _gadm_adm0("IDN"),
        build_idn_jvm_1949_1951(),
        build_idn_blb_1949_1951(),
        _gadm_adm1("IDN.22_1"),   # Papua Barat
        _gadm_adm1("IDN.23_1"),   # Papua
    )


# (polity_code, polity_name, builder-callable, provenance note)
def build_btl_1920_1957() -> ogr.Geometry:
    """British Togoland 1920-1957 = Ghana AFTER the 1956 incorporation MINUS the
    Gold Coast before it.

    CShapes gwcode 452 steps from 212,416 km2 (1898-1956, the Gold Coast) to
    239,046 km2 (1956 onward, once British Togoland was incorporated following the
    1956 plebiscite). The difference is the mandate territory itself.

    Years are chosen to be UNAMBIGUOUS. 1956 is contained by both the 1898-1956 and
    1956-1957 steps, and `_cshapes2_feature` returns whichever comes first in the
    shapefile, so 1950 and 1960 are used instead: each is inside exactly one step.
    (The 1956-1957 and 1957-2019 steps both measure 239,046 km2, so 1960 is
    equivalent to 1956 for this purpose.)
    """
    return _difference(_cshapes2_feature(452, 1960), _cshapes2_feature(452, 1950))


def build_gto_1884_1920() -> ogr.Geometry:
    """German Togoland 1884-1920 = the two mandates it was partitioned into, re-joined.

    French Togoland (CShapes gwcode 461, the 1922-1960 mandate step, 57,094 km2)
    UNION British Togoland (build_btl_1920_1957, 26,630 km2) = the whole of the
    former German colony as the 1919-1922 partition divided it.

    This is a PROXY, and the direction of its error is known: the union measures
    ~83.7k km2 against the ~87.2k km2 usually published for Deutsch-Togoland, i.e.
    4% low. The gap is not a missing piece -- both mandates are present -- it is
    that CShapes' generalised mandate outlines are individually a little tight
    (BTL alone is 21% below the ~33,771 km2 historical figure for the British
    portion, which its own page documents). No source in the priority stack
    carries the German colony as a feature of its own: CShapes 2.0 begins its Togo
    coverage with the 1922 mandate step, and Cliopatria has no Togoland polity.
    """
    return _union(_cshapes2_feature(461, 1930), build_btl_1920_1957())


def build_ttpi_1947_1994() -> ogr.Geometry:
    """Trust Territory of the Pacific Islands = the four successor states'
    modern coastlines: Micronesia, Marshall Islands, Northern Marianas, Palau.

    Guam is deliberately excluded: it was a US possession from 1898 and never part
    of the Trust Territory.

    Modern coastlines are the only available proxy — no historical source in the
    priority stack carries the Trust Territory as one feature — and the internal
    boundaries have not changed, so the union is the same extent the mandate had.
    """
    return _union(
        _gadm_adm0("FSM"),
        _gadm_adm0("MHL"),
        _gadm_adm0("MNP"),
        _gadm_adm0("PLW"),
    )


def build_aef_1910_1960() -> ogr.Geometry:
    """French Equatorial Africa (AEF) 1910-1960 = union of its four constituent
    colonies: Gabon (481), Ubangi-Shari / CAR (482), Chad (483), Middle Congo (484).

    1950 is used as the sampling year because it sits inside every one of the four
    CShapes steps — Chad's colonial status was only confirmed in 1920, so its step
    starts later than the others' 1919 — and none of the four changes borders again
    before independence in 1960.

    The composition is not inferred: this polity's page names all four territories
    WITH their gwcodes and per-territory areas, and those areas sum to the 2,495,219
    km2 the page records. The union measures 2,495,221, which is that sum to within
    rounding.
    """
    return _union(
        _cshapes2_feature(481, 1950),
        _cshapes2_feature(482, 1950),
        _cshapes2_feature(483, 1950),
        _cshapes2_feature(484, 1950),
    )


def build_gbm_1895_1946() -> ogr.Geometry:
    """British Malaya 1895-1946 = Straits Settlements (827) + Federated Malay
    States (821) + Unfederated Malay States (822).

    Sampled at 1930, inside every one of the three CShapes steps. The union measures
    132,040 km2, which is EXACTLY the total this polity's page tabulates from the
    same three components (3,601 + 71,415 + 57,024).
    """
    return _union(
        _cshapes2_feature(827, 1930),
        _cshapes2_feature(821, 1930),
        _cshapes2_feature(822, 1930),
    )


def build_gct_1919_1956() -> ogr.Geometry:
    """Gold Coast and British Togoland 1919-1956 = Gold Coast (452) + the British
    Togoland mandate (462's 1922-1955 step).

    Sampled at 1930, inside both steps. 212,416 + 26,630 = 239,046 km2 against the
    240,056 the page records from historical sources — 0.4%.

    Worth noting as corroboration: the 26,630 km2 Togoland component here is the same
    figure `build_btl_1920_1957()` derives by an entirely different route, as the
    difference between Ghana before and after the 1956 incorporation. Two independent
    computations agreeing to the km2 is strong evidence that CShapes gwcode 462 does
    carry the BRITISH mandate for 1922-1955, which is what this page asserts and which
    is not obvious — 462 is the Republic of Togo (the French mandate) after 1960.

    WHY IT WAS NOT REGISTERED UNTIL 2026-08-06 (history; it IS registered now, see the
    BUILDERS entry). Attaching this polygon made
    scripts/audit_family_shadowing.py fail: GCT and BTL-1920-1957 then both carry
    iso3 GHA, both are typed `colonial`, and they overlap 1920-1956 at a 9x area
    ratio — so which one GHA-labelled data reaches would be decided by family
    ordering rather than by type. That is the Alaska-absorbing-mainland-US failure
    the audit exists to prevent.
    
    The risk is not created by the polygon; it exists because both rows carry iso3
    GHA. The polygon only made it MEASURABLE, since the audit needs areas. Resolving
    it means deciding how a composite reporting unit should be typed, and the
    database is currently inconsistent about that — BLX is `aggregate`, SYL is
    `statistical`, AOF and AEF are `national`, GCT is `colonial`. That is a modelling
    decision, so the recipe was kept here, verified and ready, while the row stayed in
    the polygon backlog until the typing question was settled. Issue 47 settled it: the
    row is typed `aggregate` (the MASG/PAPNG pattern for a combined reporting unit), the
    shadowing audit passes, and this builder was registered on 2026-08-06.
    """
    return _union(_cshapes2_feature(452, 1930), _cshapes2_feature(462, 1930))


def build_syl_1944_1953() -> ogr.Geometry:
    """Syria and Lebanon as one statistical unit = Syria (652) + Lebanon (660).

    NOT Sylhet — the prefix is misleading. This row exists to route FAO 1952 tobacco
    data published under the joint label "Syria and Lebanon", an artifact of the
    French Mandate joint administration and the customs union that ran to March 1950.

    Sampled at 1950, inside both steps: 188,004 + 10,209 = 198,213 km2 against the
    195,632 the page records (1.3%). The page's figures come from the vintages it
    names, ~185,180 for Syria and ~10,452 for Lebanon.
    """
    return _union(_cshapes2_feature(652, 1950), _cshapes2_feature(660, 1950))


def build_syl_1920_1944() -> ogr.Geometry:
    """Syria and Lebanon under the French Mandate, 1920-1944, as one reporting unit
    = Syria (652) + Lebanon (660), both sampled at 1930.

    The mandate-era predecessor of SYL-1944-1953, for Mitchell's `syrian arab republic` series
    whose footnotes say they include Lebanon (issue 688). 1930 sits inside Syria's 1922-1945 step
    and Lebanon's 1920-1944 step. The union is the same ground as build_syl_1944_1953's, because
    CShapes draws neither country's border as moving between 1922 and 1953: 188,004 + 10,209 =
    198,213 km2. CShapes keeps the Sanjak of Alexandretta (Hatay, ceded to Turkey in 1939) outside
    Syria for the whole 1922-1945 step, and so does this union; SYR-1922-1946 has the same
    convention.
    """
    return _union(_cshapes2_feature(652, 1930), _cshapes2_feature(660, 1930))


def build_bfcm_1920_1960() -> ogr.Geometry:
    """French Cameroun + British Cameroons as one reporting unit = CShapes 471 + 472 at 1930.

    The IIA reports several Cameroon crops under one `british-french cameroon` heading (issue 687).
    Sampled at 1930, inside 471's 1922-1959 step and 472's 1922-1961 step: 423,069 + 87,444 =
    510,513 km2, which is German Kamerun's pre-1911 extent (CShapes 470, 510,512) to 1 km2 -- the
    two mandates divided exactly the Altkamerun that Germany held before the 1911 Neukamerun
    cession, and Neukamerun went back to French Equatorial Africa in 1916.
    """
    return _union(_cshapes2_feature(471, 1930), _cshapes2_feature(472, 1930))


def build_ngbc_1916_1960() -> ogr.Geometry:
    """Nigeria + British Cameroons as one reporting unit = CShapes 475 + 472 at 1930.

    Mitchell's `nigeria` cacao 1945-1959 and livestock to 1950 are footnoted as including British
    Cameroons (issue 688); the mandate was administered from Lagos as part of Nigeria. 862,547 +
    87,444 = 949,991 km2. 1930 is inside 475's 1914-1960 step and 472's 1922-1961 step.
    """
    return _union(_cshapes2_feature(475, 1930), _cshapes2_feature(472, 1930))


# The Japanese mandate districts' modern successors. Guam, a US possession from 1898, was never
# in the mandate and is excluded.
SSM_MEMBERS = ("FSM", "MHL", "MNP", "PLW")


def build_ssm_1914_1945() -> ogr.Geometry:
    """Japan's South Seas Islands (Nan'yo Gunto), 1914-1945 = the four successor territories'
    modern coastlines: the Carolines (FSM), the Marshalls (MHL), the Northern Marianas (MNP) and
    Palau (PLW).

    Occupied by the Japanese navy in October 1914 and held under a League Class C mandate from
    1920; the island groups were the same throughout, and the same four make up the Trust
    Territory that followed (TTPI-1947-1994, built from the same members). The IIA's `japanese
    south pacific` totals are this territory (issue 687); CAR-1920-1945 is the Carolines only.
    Modern coastlines are the only source that separates these islands at all.
    """
    return _union(*(_gadm_adm0(g) for g in SSM_MEMBERS))


# French Tonkin (Bac Ky) in modern GADM provinces: everything north of Thanh Hoa, which belonged to
# Annam. The Sip Song Chau Tai (modern Dien Bien and Lai Chau), occupied by France in 1888-1889,
# was administered from Tonkin, so it is included; the list is the modern Northern Midlands and
# Mountains plus the Red River Delta regions.
TONKIN_GID1 = (
    "VNM.26_1",  # Ha Giang
    "VNM.14_1",  # Cao Bang
    "VNM.38_1",  # Lao Cai
    "VNM.36_1",  # Lai Chau
    "VNM.4_1",   # Bac Kan
    "VNM.60_1",  # Tuyen Quang
    "VNM.35_1",  # Lang Son
    "VNM.63_1",  # Yen Bai
    "VNM.20_1",  # Dien Bien
    "VNM.56_1",  # Thai Nguyen
    "VNM.62_1",  # Vinh Phuc
    "VNM.3_1",   # Bac Giang
    "VNM.44_1",  # Phu Tho
    "VNM.49_1",  # Quang Ninh
    "VNM.52_1",  # Son La
    "VNM.5_1",   # Bac Ninh
    "VNM.27_1",  # Ha Noi
    "VNM.22_1",  # Hai Duong
    "VNM.31_1",  # Hung Yen
    "VNM.23_1",  # Hai Phong
    "VNM.30_1",  # Hoa Binh
    "VNM.28_1",  # Ha Nam
    "VNM.55_1",  # Thai Binh
    "VNM.40_1",  # Nam Dinh
    "VNM.42_1",  # Ninh Binh
)


def build_vnm_ton_1887_1945() -> ogr.Geometry:
    """French Tonkin 1887-1945 = the 25 modern Vietnamese provinces north of Thanh Hoa (GADM 4.1).

    The union measures 115,912 km2 (ESRI:54034). The figure usually quoted for Tonkin in French
    colonial statistics is about 115,700 km2 (not re-checked against a scan here). The Tonkin-Annam line ran along the Ninh Binh / Thanh Hoa
    boundary, which the modern provinces still follow. `proxy` because the provinces are modern:
    the northern frontier with China is the 1887-1895 convention line, which the modern border
    follows with small later adjustments.
    """
    return _union(*(_gadm_adm1(g) for g in TONKIN_GID1))


def build_krs_1945_1948() -> ogr.Geometry:
    """Korea south of the 38th parallel, 1945-1948 = CShapes' whole peninsula (730, 1910-1945 step)
    clipped to latitudes below 38 N.

    The US and Soviet zones were defined BY the parallel, so the clip is the territory's own
    definition, not a proxy. CShapes' Republic of Korea (732) cannot be used for these years: it
    draws the 1953 armistice line from 1945 on, which puts 5,644 km2 north of the parallel inside
    the south (the east-coast salient) and 2,443 km2 south of it (Ongjin, Kaesong) in the north.
    `_box` is defined further down the module; it is looked up when this runs, not when it is read.
    """
    return _union(_cshapes2_feature(730, 1930).Intersection(_box(123.0, 32.0, 133.0, 38.0)))


# Chile's six regions that the LatAm panel does NOT name, north and south: Arica y Parinacota,
# Tarapaca, Antofagasta, Atacama (the Norte Grande and Norte Chico) and Aysen, Magallanes (the far
# south). In every one of the panel's 3,132 `Otras Regiones` cells the named units are the same nine
# (CO VS RM LI ML BI AR LL plus this residual), and Nuble and Los Rios are NOT in the residual: their
# crops are inside Biobio and Los Lagos throughout (Biobio's wheat does not step down in 2018, and
# the residual's wheat is 40-60 ha a year after 2006 against tens of thousands for either region).
CHL_OTR_GID1 = (
    "CHL.4_1",   # Arica y Parinacota
    "CHL.15_1",  # Tarapaca
    "CHL.2_1",   # Antofagasta
    "CHL.5_1",   # Atacama
    "CHL.1_1",   # Aysen
    "CHL.11_1",  # Magallanes y Antartica Chilena
)


def _drop_holes_below(geom: ogr.Geometry, max_deg2: float) -> ogr.Geometry:
    """Remove interior rings smaller than `max_deg2` square degrees from a (multi)polygon.

    Written for one measured defect. GADM's Aysen and Magallanes each carry one pin-hole ring
    (together 0.00028 km2, at 71.7 W 46.5 S and 71.7 W 52.0 S). In the union of the two, the
    build's simplifier moves the shell across a pin-hole at EVERY tolerance on its ladder (0.01 down
    to 0.00005 degrees), s2 rejects the result ("Loop 1072 edge ... crosses loop 1074"), and the
    union was published unsimplified -- 2.1 million vertices, doubling the GeoPackage. Without the
    two rings, the 0.01-degree step loads in s2. The area moved is the rings' own, 0.00028 km2.
    """
    out = ogr.Geometry(ogr.wkbMultiPolygon)
    parts = (
        [geom]
        if ogr.GT_Flatten(geom.GetGeometryType()) == ogr.wkbPolygon
        else [geom.GetGeometryRef(i) for i in range(geom.GetGeometryCount())]
    )
    for part in parts:
        if part is None or part.GetGeometryCount() == 0:
            continue
        poly = ogr.Geometry(ogr.wkbPolygon)
        poly.AddGeometry(part.GetGeometryRef(0).Clone())
        for j in range(1, part.GetGeometryCount()):
            ring = part.GetGeometryRef(j)
            hole = ogr.Geometry(ogr.wkbPolygon)
            hole.AddGeometry(ring.Clone())
            if hole.GetArea() >= max_deg2:
                poly.AddGeometry(ring.Clone())
        out.AddGeometry(poly)
    return out


def build_chl_otr_1976_2025() -> ogr.Geometry:
    """Chile's `Otras Regiones` = the six regions the LatAm subnational panel does not name
    (GADM 4.1 adm1, the same features the six regions' own rows carry).

    A fixed complement, not a catch-all: the named set is constant over all 1935-2023 cells, so
    the residual is always the same ground (see CHL_OTR_GID1). Arica y Parinacota and Tarapaca are
    both inside it, so their 2007 split does not change the union. The two GADM pin-hole rings are
    dropped (see _drop_holes_below) so that the union can be simplified at all.
    """
    return _drop_holes_below(_union(*(_gadm_adm1(g) for g in CHL_OTR_GID1)), 1e-6)


def build_chl_binb_1976_2025() -> ogr.Geometry:
    """Biobio as it was until 2018 = GADM 4.1 adm1 Biobio (CHL.6_1) + Nuble (CHL.13_1).

    The same two features CHL-BI-1976-2025 and CHL-NB-2018-2025 carry, so the whole and its parts
    are drawn from one source and tile exactly. Nuble was Biobio's northern province until it became a region
    (operative September 2018). The LatAm subnational panel's `CHL-BI` crop rows (area, production,
    yield) cover this whole in every year 1935-2023: the panel's Nuble unit has no crop row, and
    Biobio's share of Chile's crop area does not step at the split (0.248 in 2017, 0.247 in 2018).
    Its landuse and livestock rows are modern Biobio alone and stay on CHL-BI-1976-2025.
    """
    return _union(_gadm_adm1("CHL.6_1"), _gadm_adm1("CHL.13_1"))


def build_chl_lllr_1976_2025() -> ogr.Geometry:
    """Los Lagos as it was until 2007 = GADM 4.1 adm1 Los Lagos (CHL.9_1) + Los Rios (CHL.10_1).

    The same two features CHL-LL-1976-2025 and CHL-LR-2007-2025 carry. Los Rios (Valdivia and Ranco
    provinces) was split from Los Lagos, created December 2006 and dated 2007. The panel's `CHL-LL`
    crop rows cover this whole in every year 1935-2023: the panel's Los Rios unit has no crop row, and
    Los Lagos' share of Chile's crop area does not step at the split (0.098, 0.095, 0.105 in
    2006-2008). Its landuse and livestock rows are modern Los Lagos alone and stay on CHL-LL-1976-2025.
    """
    return _union(_gadm_adm1("CHL.9_1"), _gadm_adm1("CHL.10_1"))


def build_korp_1948_1953() -> ogr.Geometry:
    """The whole Korean peninsula while divided = CShapes 731 (DPRK) + 732 (ROK), both at 1950.

    FAO 1952 reports `Korea` for 1949-1951 as one unit (its 1949 nitrogen, 108.9 thousand t, is
    South 98.9 + North 10.0). Both CShapes features are single steps from 1948 to 2019, so the
    union is the same ground in every year: 122,203 + 97,195 = 219,398 km2.
    """
    return _union(_cshapes2_feature(731, 1950), _cshapes2_feature(732, 1950))


def build_fna_1912_1956() -> ogr.Geometry:
    """French North Africa = Algeria (615) + the French protectorate of Morocco (600) + Tunisia
    (616), all at 1930.

    600 at 1930 is the French zone only (350,331 km2): CShapes' 1912-1956 Morocco step excludes the
    Spanish zone and Tangier, which is the French protectorate FAO means. 615 at 1930 is Algeria
    with its Saharan territories (2,317,513). FAO 1952's 1950 nitrogen for the whole, 12.2
    thousand t, is Algeria 9.0 + Morocco 1.4 + Tunisia 1.8.
    """
    return _union(_cshapes2_feature(615, 1930), _cshapes2_feature(600, 1930),
                  _cshapes2_feature(616, 1930))


GB_GID1 = ("GBR.1_1", "GBR.3_1", "GBR.4_1")  # England (NAME_1 is "NA" in GADM 4.1), Scotland, Wales


def build_gbr_gb_1800_2025() -> ogr.Geometry:
    """Great Britain = England + Scotland + Wales (GADM 4.1 adm1); the United Kingdom without
    Northern Ireland (GBR.2_1) and, before 1922, without Ireland."""
    return _union(*(_gadm_adm1(g) for g in GB_GID1))


def build_gei_1916_1976() -> ogr.Geometry:
    """The Gilbert and Ellice Islands Colony = GADM 4.1 adm0 KIR + TUV (1,054 km2).

    Modern Kiribati includes the Phoenix Islands (in the colony from 1937) and the Line Islands
    (Fanning and Washington from 1916, Christmas from 1919), and Tokelau was in the colony until
    1926 and is not included, so the outline is the colony's later extent. FAO 1952 states 970 km2.
    """
    return _union(_gadm_adm0("KIR"), _gadm_adm0("TUV"))


def build_nzi_1926_1965() -> ogr.Geometry:
    """New Zealand's island territories = GADM 4.1 adm0 COK + NIU + TKL (566 km2): Cook Islands,
    Niue and Tokelau, together under New Zealand administration from Tokelau's transfer in 1926 to
    Cook Islands self-government in 1965. FAO 1952 reports them as one unit and states 530 km2."""
    return _union(_gadm_adm0("COK"), _gadm_adm0("NIU"), _gadm_adm0("TKL"))


def build_chi_1800_2025() -> ogr.Geometry:
    """The Channel Islands = GADM 4.1 adm0 JEY (Bailiwick of Jersey) + GGY (Bailiwick of Guernsey,
    with Alderney and Sark), 214 km2. FAO 1952 states 190 km2."""
    return _union(_gadm_adm0("JEY"), _gadm_adm0("GGY"))


def build_ker_1887_2025() -> ogr.Geometry:
    """The Kermadec Islands = the parts of GADM 4.1 NZL.10_1 ("Northern Islands") east of the
    antimeridian.

    NZL.10_1 also carries the Three Kings Islands off Cape Reinga (172.1 E, 34.2 S), which are
    part of Northland and lie just outside CShapes' New Zealand; the envelope keeps Raoul, Macauley,
    Curtis and L'Esperance (177.8-179.0 W, 29.2-31.4 S) and drops them.
    """
    return _keep_parts_within(_gadm_adm1("NZL.10_1"), -179.5, -31.7, -177.5, -29.0)


# whep-normalize (2026-09-30): the subunits a colleague's normalized IIA/FAO-yearbook label list
# reports on their own ('united kingdom: england, wales', 'portugal: mainland', 'spain: ceuta',
# 'spain: melilla'). Each is a union or a split of GADM 4.1 adm1 features already used above.
GBR_EW_GID1 = ("GBR.1_1", "GBR.4_1")  # England (NAME_1 is NA in GADM 4.1), Wales


def build_gbr_ew_1800_2025() -> ogr.Geometry:
    """England and Wales, the single legal jurisdiction = GADM 4.1 adm1 England + Wales; Great
    Britain (GBR-GB-1800-2025) without Scotland."""
    return _union(*(_gadm_adm1(g) for g in GBR_EW_GID1))


def build_prt_con_1800_2025() -> ogr.Geometry:
    """Mainland (continental) Portugal = the 18 GADM 4.1 adm1 districts, i.e. every PRT adm1
    feature except the Azores (PRT.2_1) and Madeira (PRT.13_1)."""
    return _union(*(_gadm_adm1(f"PRT.{i}_1") for i in range(1, 21)
                    if f"PRT.{i}_1" not in PRT_AZM_GID1))


def build_esp_ce_1800_2025() -> ogr.Geometry:
    """Ceuta = the western part of GADM 4.1 adm1 ESP.7_1 ('Ceuta y Melilla', one feature for both
    plazas): the parts inside 5.40-5.25 W, 35.85-35.94 N, 20.76 km2 (ESRI:54034). The envelope
    stops east of 5.40 W so that Perejil islet (5.42 W, 0.17 km2), which GADM files in the same
    feature but which is not part of the city, stays out; so do the plazas menores (Velez,
    Alhucemas, Chafarinas), which lie outside both envelopes."""
    return _keep_parts_within(_gadm_adm1("ESP.7_1"), -5.40, 35.85, -5.25, 35.94)


def build_esp_ml_1800_2025() -> ogr.Geometry:
    """Melilla = the eastern part of GADM 4.1 adm1 ESP.7_1: the parts inside 3.00-2.90 W,
    35.25-35.33 N (the two plazas are 215 km apart, so the envelopes cannot overlap), 7.56 km2
    (ESRI:54034) -- GADM draws the city smaller than its stated 12.3 km2."""
    return _keep_parts_within(_gadm_adm1("ESP.7_1"), -3.00, 35.25, -2.90, 35.33)


# whep-normalize batch 2 (2026-09-30): Dutch East Indies islands the label list reports one by one
# ('dutch java', 'dutch madura', 'dutch sumatra', 'dutch bali', 'dutch lombok', 'dutch east indies:
# other islands'), and the combined reporting units 'norway: svalbard and jan mayen' and
# 'united states: florida, louisiana'.
IDN_JAVA_GID1 = ("IDN.4_1", "IDN.7_1", "IDN.9_1", "IDN.10_1", "IDN.33_1")  # Banten, Jakarta, W/C Java, Yogyakarta
IDN_MADURA_GID2 = ("IDN.11.1_1", "IDN.11.31_1", "IDN.11.27_1", "IDN.11.34_1")  # Bangkalan, Sampang, Pamekasan, Sumenep
IDN_LOMBOK_GID2 = ("IDN.20.4_1", "IDN.20.5_1", "IDN.20.6_1", "IDN.20.7_1", "IDN.20.8_1")  # Lombok B/T/T/U, Mataram
IDN_SUMATRA_GID1 = ("IDN.1_1", "IDN.32_1", "IDN.30_1", "IDN.24_1", "IDN.8_1", "IDN.31_1", "IDN.5_1", "IDN.17_1")


def _idn_east_java_without_madura() -> ogr.Geometry:
    parts = [f"IDN.11.{i}_1" for i in range(1, 39)]
    return _union(*(_gadm_adm2(g) for g in parts if g not in IDN_MADURA_GID2))


def build_idn_jav_1800_1949() -> ogr.Geometry:
    """Java island = GADM 4.1 adm1 Banten, Jakarta Raya, Jawa Barat, Jawa Tengah, Yogyakarta, and
    Jawa Timur without the four Madura regencies (adm2 Bangkalan, Sampang, Pamekasan, Sumenep)."""
    return _union(*(_gadm_adm1(g) for g in IDN_JAVA_GID1), _idn_east_java_without_madura())


def build_idn_mad_1800_1949() -> ogr.Geometry:
    """Madura = GADM 4.1 adm2 Bangkalan, Sampang, Pamekasan and Sumenep (with Sumenep's islands)."""
    return _union(*(_gadm_adm2(g) for g in IDN_MADURA_GID2))


def build_idn_sum_1800_1949() -> ogr.Geometry:
    """Sumatra = the eight GADM 4.1 adm1 provinces on the island (Aceh, North, West and South
    Sumatra, Riau, Jambi, Bengkulu, Lampung); the Riau Islands and Bangka-Belitung, separate
    residencies in the Dutch period, are left out."""
    return _union(*(_gadm_adm1(g) for g in IDN_SUMATRA_GID1))


def build_idn_lom_1800_1949() -> ogr.Geometry:
    """Lombok = the GADM 4.1 adm2 units of Nusa Tenggara Barat on the island (Lombok Barat,
    Tengah, Timur, Utara and Kota Mataram)."""
    return _union(*(_gadm_adm2(g) for g in IDN_LOMBOK_GID2))


def build_idn_out_1800_1949() -> ogr.Geometry:
    """The Outer Provinces (Buitengewesten) = every GADM 4.1 adm1 province of Indonesia except the
    six on Java island (Madura included), i.e. the archipelago outside Java and Madura, western New
    Guinea included (the Dutch kept it in 1949)."""
    java_madura = set(IDN_JAVA_GID1) | {"IDN.11_1"}
    gids = [f"IDN.{i}_1" for i in range(1, 36) if f"IDN.{i}_1" not in java_madura and i != 15]
    return _union(*(_gadm_adm1(g) for g in gids))


def build_sjm_1930_2025() -> ogr.Geometry:
    """Svalbard and Jan Mayen together = GADM 4.1 adm1 SJM.2_1 + SJM.1_1, the features of
    SVB-1925-2025 and JMY-1930-2025."""
    return _union(_gadm_adm1("SJM.2_1"), _gadm_adm1("SJM.1_1"))


def build_usa_flla_1845_2025() -> ogr.Geometry:
    """Louisiana and Florida together = GADM 4.1 adm1 USA.19_1 + USA.10_1, the features of
    USA-LA-1812-2025 and USA-FL-1845-2025."""
    return _union(_gadm_adm1("USA.19_1"), _gadm_adm1("USA.10_1"))



# Harmonize audit (2026-10-01, issue 706): territories a colleague's harmonized IIA/FAO dataset
# reports on their own, each drawn from a polygon source already used above or from a GADM 4.1
# per-country file fetched FETCH_ONLY (MYS, COD; scripts/sources/gadm-4.1/fetch.sh).
MYS_STATE_GID1 = {
    "MYS-JHR-1909-1946": ("MYS.1_1",),                        # Johor
    "MYS-KDH-1909-1946": ("MYS.2_1",),                        # Kedah
    "MYS-KTN-1909-1946": ("MYS.3_1",),                        # Kelantan
    "MYS-PLS-1909-1946": ("MYS.10_1",),                       # Perlis
    "MYS-TRG-1909-1946": ("MYS.16_1",),                       # Terengganu ("Trengganu")
    "MYS-PRK-1909-1946": ("MYS.9_1",),                        # Perak
    "MYS-SGR-1909-1946": ("MYS.15_1", "MYS.4_1", "MYS.12_1"),  # Selangor + Kuala Lumpur (1974) + Putrajaya (2001)
    "MYS-NSN-1909-1946": ("MYS.7_1",),                        # Negeri Sembilan
    "MYS-PHG-1909-1946": ("MYS.8_1",),                        # Pahang
    "MYS-PNG-1826-1946": ("MYS.11_1",),                       # Pulau Pinang (island + Province Wellesley)
    "MYS-MLK-1826-1946": ("MYS.6_1",),                        # Melaka
    "MYS-LBN-1907-1946": ("MYS.5_1",),                        # Labuan
}


def _mys_state(code: str) -> ogr.Geometry:
    return _union(*(_gadm_country("MYS", 1, g) for g in MYS_STATE_GID1[code]))


COD_LEOPOLDVILLE_GID1 = ("COD.10_1", "COD.11_1", "COD.12_1", "COD.13_1", "COD.16_1")


def build_cod_leo_1933_1962() -> ogr.Geometry:
    """Leopoldville province = GADM 4.1 adm1 Kinshasa, Kongo-Central, Kwango, Kwilu and Mai-Ndombe
    (362,284 km2, ESRI:54034): the capital and the colonial districts of Bas-Congo, Kwango, Kwilu and
    Lac Leopold II that formed the province until the 1962 provincettes."""
    return _union(*(_gadm_country("COD", 1, g) for g in COD_LEOPOLDVILLE_GID1))


KWANTUNG_WHOLE_GID3 = ("CHN.18.4.1_1", "CHN.18.4.2_1", "CHN.18.4.3_1", "CHN.18.4.4_1")  # Changhai, Dalian, Jinzhou, Lushunkou
KWANTUNG_SPLIT_GID3 = ("CHN.18.4.5_1", "CHN.18.4.6_1")  # Wafangdian, Xinjin (Pulandian): south of 39.45 N only
KWANTUNG_NORTH_LAT = 39.45


def build_kwa_1905_1945() -> ogr.Geometry:
    """The Kwantung Leased Territory = GADM 4.1 adm3 Dalian (urban), Lushunkou, Jinzhou and the
    Changhai islands, plus Wafangdian and Xinjin (Pulandian) south of 39.45 N, a straight stand-in
    for the 1898 line from the head of Adams (Pulandian) Bay to Pitzuwo (Pikou) Bay: 3,327 km2
    (ESRI:54034) against the stated 3,462 km2."""
    whole = [_gadm_country("CHN", 3, g) for g in KWANTUNG_WHOLE_GID3]
    south = _box(115.0, 35.0, 125.0, KWANTUNG_NORTH_LAT)
    split = [_gadm_country("CHN", 3, g).Intersection(south) for g in KWANTUNG_SPLIT_GID3]
    return _union(*whole, *split)


def build_idn_jvm_1800_1949() -> ogr.Geometry:
    """Java and Madura together = the IDN-JAV-1800-1949 and IDN-MAD-1800-1949 recipes."""
    return _union(build_idn_jav_1800_1949(), build_idn_mad_1800_1949())


def build_idn_blb_1800_1949() -> ogr.Geometry:
    """Bali and Lombok together = GADM 4.1 adm1 IDN.2_1 (Bali, IDN-BAL-1800-1949's feature) and the
    IDN-LOM-1800-1949 recipe."""
    return _union(_gadm_adm1("IDN.2_1"), build_idn_lom_1800_1949())


def build_gei_1892_1916() -> ogr.Geometry:
    """The Gilbert and Ellice Islands Protectorate = the parts of GADM 4.1 adm0 KIR inside
    169-178 E (the Gilbert Islands and Banaba/Ocean Island, annexed 1900) plus adm0 TUV (the Ellice
    Islands); the Line and Phoenix Islands, added to the colony from 1916, lie east of 180 and are
    left out."""
    return _union(_keep_parts_within(_gadm_adm0("KIR"), 169.0, -3.0, 178.0, 4.0), _gadm_adm0("TUV"))


def build_cze_cl_1938_1945() -> ogr.Geometry:
    """The Czech lands after Munich (the rump Czech lands of the Second Republic, then the
    Protectorate of Bohemia and Moravia) = CShapes 2.0 316 (Czech Republic, 1993) intersected with
    CShapes 315's 1938-1945 step (Czecho-Slovakia after the Munich and Vienna cessions)."""
    acc = _cshapes2_feature(316, 1993).Intersection(_cshapes2_step(315, 1938, 1945))
    return ogr.ForceToMultiPolygon(acc) if acc.GetGeometryType() != ogr.wkbMultiPolygon else acc


def build_cht_1949_1950() -> ogr.Geometry:
    """China and Taiwan together, 1949 = CShapes 2.0 710's 1949-1950 step (CHN-1949-1950's) + 713
    (Taiwan, 1949). Named by its bounds: by containment 1949 also matches the 1947-1949 step, which
    already holds Taiwan."""
    return _union(_cshapes2_step(710, 1949, 1950), _cshapes2_feature(713, 1949))


def build_cht_1950_2025() -> ogr.Geometry:
    """China and Taiwan together from 1950 = CShapes 2.0 710's 1950-2019 step (CHN-1950-2025's) + 713
    (Taiwan, 1949). Named by its bounds: by containment 1950 also matches the 1949-1950 step."""
    return _union(_cshapes2_step(710, 1950, 2019), _cshapes2_feature(713, 1949))


PRT_AZM_GID1 = ("PRT.2_1", "PRT.13_1")  # Azores, Madeira


def build_prt_azm_1800_2025() -> ogr.Geometry:
    """Portugal's Atlantic islands = GADM 4.1 adm1 Azores + Madeira (3,122 km2). FAO 1952 states
    3,100 km2 for `Portugal: Azores and Madeira`."""
    return _union(*(_gadm_adm1(g) for g in PRT_AZM_GID1))


# The Republic of China's 22 provinces of China proper (FAO 1952 `China 22 provinces`, stated
# 5,071,820 km2): Jiangsu, Zhejiang, Anhui, Jiangxi, Hubei, Hunan, Sichuan, Hebei, Shandong, Shanxi,
# Henan, Shaanxi, Gansu, Qinghai, Fujian, Guangdong, Guangxi, Yunnan, Guizhou, Chahar, Suiyuan and
# Ningxia. That is the Republic's 35 provinces minus the nine north-eastern ones (Manchuria), Jehol,
# Sikang, Sinkiang and Taiwan -- each of which FAO reports on its own. Drawn from modern units:
CHN_P22_GID1 = (
    "CHN.1_1",   # Anhui
    "CHN.2_1",   # Beijing (Hebei)
    "CHN.3_1",   # Chongqing (Sichuan)
    "CHN.4_1",   # Fujian
    "CHN.5_1",   # Gansu
    "CHN.6_1",   # Guangdong
    "CHN.7_1",   # Guangxi
    "CHN.8_1",   # Guizhou
    "CHN.9_1",   # Hainan (Guangdong)
    "CHN.10_1",  # Hebei (Chengde removed below: it was Jehol)
    "CHN.12_1",  # Henan
    "CHN.13_1",  # Hubei
    "CHN.14_1",  # Hunan
    "CHN.15_1",  # Jiangsu
    "CHN.16_1",  # Jiangxi
    "CHN.20_1",  # Ningxia (the Republic's Ningxia also held Alxa, added below)
    "CHN.21_1",  # Qinghai
    "CHN.22_1",  # Shaanxi
    "CHN.23_1",  # Shandong
    "CHN.24_1",  # Shanghai (Jiangsu)
    "CHN.25_1",  # Shanxi
    "CHN.26_1",  # Sichuan (the Sikang prefectures removed below)
    "CHN.27_1",  # Tianjin (Hebei)
    "CHN.30_1",  # Yunnan
    "CHN.31_1",  # Zhejiang
)
# Removed: Sikang's eastern prefectures (the province was cut from Sichuan in 1939) and Jehol's
# Chengde. Added: the Inner Mongolian leagues that were Chahar (Xilingol, Ulanqab), Suiyuan (Hohhot,
# Baotou, Ordos, Bayannur, Wuhai) and the Alxa banners of Ningxia. Hulunbuir, Xing'an and Tongliao
# were Manchurian and Chifeng was Jehol, so they stay out.
CHN_P22_MINUS_GID2 = (
    "CHN.26.5_1",   # Garze (Sikang)
    "CHN.26.19_1",  # Ya'an (Sikang)
    "CHN.26.9_1",   # Liangshan (Sikang's Ningyuan)
    "CHN.26.17_1",  # Panzhihua (Sikang's Ningyuan)
    "CHN.10.3_1",   # Chengde (Jehol)
)
CHN_P22_PLUS_GID2 = (
    "CHN.19.11_1",  # Xilin Gol (Chahar)
    "CHN.19.9_1",   # Ulaan Chab (Chahar / Suiyuan)
    "CHN.19.5_1",   # Hohhot (Suiyuan)
    "CHN.19.2_1",   # Baotou (Suiyuan)
    "CHN.19.7_1",   # Ordos (Suiyuan)
    "CHN.19.3_1",   # Bayannur (Suiyuan)
    "CHN.19.10_1",  # Wuhai (Suiyuan)
    "CHN.19.1_1",   # Alxa (Ningxia)
)


def build_chn_p22_1939_1953() -> ogr.Geometry:
    """China proper, the Republic's 22 provinces, from GADM 4.1 modern provinces and prefectures.

    25 modern adm1 units, minus five adm2 prefectures (Sikang's four and Jehol's Chengde), plus the
    eight Inner Mongolian adm2 units that were Chahar, Suiyuan and western Ningxia. Measured with
    ESRI:54034 before the build's own simplification this is about 5.11 million km2, 0.8% above
    FAO 1952's stated 5,071,820. `proxy`: the outline is modern (the 1947 provincial lines followed
    the same county boundaries only approximately).
    """
    base = _union(*(_gadm_adm1(g) for g in CHN_P22_GID1))
    base = _difference(base, *(_gadm_adm2(g) for g in CHN_P22_MINUS_GID2))
    return _union(base, *(_gadm_adm2(g) for g in CHN_P22_PLUS_GID2))


# ---------- geodata batch 3 (2026-09-25): Tangier, Aden Colony, the Dodecanese ----------
#
# These read GADM 4.1 PER-COUNTRY files (gadm41_<ISO>.gpkg, fetched by the gadm-4.1 fetch script's
# FETCH_ONLY list) at the level they need, instead of the combined adm0/adm1/adm2 extracts: the
# territories are communes, districts and municipalities (adm2-adm4), and adding the countries to the
# combined files would move nothing into them that any row reads.
GADM41_DIR = REPO_ROOT / "data/geodata/gadm-4.1"


def _gadm_country(iso: str, level: int, gid: str) -> ogr.Geometry:
    """The GADM 4.1 feature `gid` (GID_<level>) from the per-country file gadm41_<iso>.gpkg."""
    path = GADM41_DIR / f"gadm41_{iso}.gpkg"
    if not path.exists():
        raise FileNotFoundError(f"{path} missing - run scripts/sources/gadm-4.1/fetch.sh first.")
    ds = ogr.Open(str(path))
    lyr = ds.GetLayerByName(f"ADM_ADM_{level}")
    if lyr is None:
        raise LookupError(f"{path.name} has no ADM_ADM_{level} layer")
    for f in lyr:
        if f.GetField(f"GID_{level}") == gid:
            return f.GetGeometryRef().Clone()
    raise LookupError(f"{path.name} ADM_ADM_{level} has no feature with GID_{level}={gid!r}")


def _minus_zone(base: ogr.Geometry, zone: ogr.Geometry, land: ogr.Geometry,
                envelope: ogr.Geometry | None = None) -> ogr.Geometry:
    """`base` minus `zone`, also dropping what `base` draws as land where `land` has SEA inside the
    zone's bounding box.

    Written for a coarse CShapes outline losing a small coastal territory drawn from GADM. Subtracting
    the GADM outline alone leaves CShapes' coastal overhang (land in CShapes, sea in GADM) behind as
    slivers that would still be attributed to `base`. Inside the zone's envelope, everything that is
    not GADM land is removed too; `base`'s real land in that box is untouched, because it is GADM land
    and only the non-land part of the box is subtracted. `envelope` replaces the zone's own bounding
    box where the zone has a far-off part (Aden's Perim) whose box would reach along a long coast.
    """
    sea_in_box = (envelope or _envelope_of(zone)).Difference(land)
    return _difference(base, zone, sea_in_box)


# Tangier. Article 7 of the Franco-Spanish convention of 27 November 1912 set Tangier and its
# surroundings apart from the Spanish zone with a special regime and defined their limits; the
# international administration under the 1923 Paris Convention began on 1 June 1925. Cliopatria
# draws the zone from 1912 (275 km2) but on a coast so coarse that it leaves 38 of the 47 km2 of the
# city commune itself (GADM `Tanger`) outside, so the city's three urban communes are added.
TNG_URBAN_GID4 = (
    "MAR.14.4.5.1_1",  # Tanger (the city)               46.7 km2, 8.6 inside Cliopatria's zone
    "MAR.14.4.4.1_1",  # Charf (southern Tangier)          35.2 km2, 26.0 inside
    "MAR.14.2.2.1_1",  # Bni Makada (eastern Tangier)      17.4 km2, 17.4 inside
)


def build_tng_1912_1956() -> ogr.Geometry:
    """The Tangier Zone = Cliopatria's "Tangier International Zone" (its 1912-1955 step) union the
    GADM 4.1 communes of Tangier city, clipped to GADM Morocco's land.

    About 322 km2 against the 382 usually quoted and FAO 1952's 35 thousand ha (1947 land total);
    `proxy`, because Cliopatria's inland line is its own reconstruction and the coast is GADM's.
    """
    zone = _union(_cliopatria_feature("Tangier International Zone", 1930),
                  *(_gadm_country("MAR", 4, g) for g in TNG_URBAN_GID4))
    return _union(zone.Intersection(_gadm_country("MAR", 0, "MAR")))


def build_smo_1912_1956() -> ogr.Geometry:
    """Spanish Morocco = CShapes 602 (its single 1912-1956 step) MINUS the Tangier Zone.

    CShapes draws the zone inside the Spanish protectorate (GADM's Tanger, Charf and Boukhalef
    communes are 39.5 of 46.7, 34.7 of 35.2 and 192.1 of 193.8 km2 inside it), although the 1912
    convention that created the protectorate excluded Tangier. The Spanish occupation of 1940-1945 is
    the one period Tangier was run from Tetuan; neither row has data in those years (the page says so).
    """
    return _minus_zone(_cshapes2_feature(602, 1930), build_tng_1912_1956(),
                       _gadm_country("MAR", 0, "MAR"))


# Aden Colony (a Crown colony from 1 April 1937; the Aden Settlement of British India before it):
# the town (Crater, Tawahi, Ma'alla), Khormaksar, Sheikh Othman and Mansura, Little Aden, and the
# islands administered with it. GADM puts Perim inside Al Mualla (7.5 km2 of mainland + 12.8 of
# island), so Perim comes with that district. Dar Saad (65.7 km2, north of Sheikh Othman) was Lahej
# territory and stays in the protectorate.
ADEN_COLONY_GID2 = (
    "YEM.1.6_1",  # Crater                        11.0 km2
    "YEM.1.5_1",  # Tawahi                        10.8
    "YEM.1.3_1",  # Al Mualla (with Perim)        20.3
    "YEM.1.8_1",  # Khormaksar                    51.6
    "YEM.1.4_1",  # Sheikh Othman                 27.5
    "YEM.1.2_1",  # Al Mansura                    32.8
)
# Little Aden is the Jebel Ihsan peninsula at the south of GADM's Al Buraiqeh (506 km2, most of it the
# inland Aqrabi and Lahej ground of the protectorate); the part south of 12.78 N is 61.7 km2.
LITTLE_ADEN_BOX = (44.60, 12.60, 44.95, 12.78)
# The sea removed with the colony is taken from Aden's own bay only (Little Aden to Khormaksar), not
# from the box that Perim, 150 km west, would stretch along the protectorate's coast.
ADEN_SEA_BOX = (44.60, 12.60, 45.20, 13.00)
KURIA_MURIA_GID2 = "OMN.9.1_1"  # Al Halaniyat Islands, Dhofar (80.2 km2); ceded to Muscat in 1967


def _aden_colony_mainland() -> ogr.Geometry:
    little_aden = _gadm_country("YEM", 2, "YEM.1.1_1").Intersection(_box(*LITTLE_ADEN_BOX))
    return _union(*(_gadm_country("YEM", 2, g) for g in ADEN_COLONY_GID2), little_aden)


def build_adc_1937_1967() -> ogr.Geometry:
    """Aden Colony = the six GADM 4.1 YEM districts above + Little Aden + the Kuria Muria Islands
    (GADM 4.1 OMN Al Halaniyat), about 296 km2. FAO 1952 states 21 thousand ha for `Aden Colony
    including Perim and Kuria` (1947)."""
    return _union(_aden_colony_mainland(), _gadm_country("OMN", 2, KURIA_MURIA_GID2))


def build_ade_1839_1967() -> ogr.Geometry:
    """The Aden Protectorate = CShapes 680 (South Yemen, 1967-1990) MINUS Aden Colony's mainland.

    CShapes 680 is the successor state and holds the Colony's inland districts (Sheikh Othman 27.5 of
    27.5 km2, Khormaksar 47.7 of 51.6, Mansura 31.9 of 32.8); FAO 1952 reports the Colony and the
    Protectorate as separate units in the same tables, so the Protectorate's outline must not hold it.
    """
    return _minus_zone(_cshapes2_feature(680, 1970), _aden_colony_mainland(),
                       _gadm_country("YEM", 0, "YEM"), _box(*ADEN_SEA_BOX))


# The Dodecanese: the fifteen GADM 4.1 GRC municipalities (adm3) of the South Aegean that were the
# Italian Islands of the Aegean. Kastellorizo (Megisti) was French-occupied 1915-1921 and Italian
# from 1921; it is 13.2 km2 and is kept in for the whole span.
DODECANESE_GID3 = (
    "GRC.1.2.1_1",   # Agathonisi      16.0 km2
    "GRC.1.2.6_1",   # Astypalaia     122.0
    "GRC.1.2.7_1",   # Chalki          38.0
    "GRC.1.2.10_1",  # Kalymnos       140.6
    "GRC.1.2.11_1",  # Karpathos      335.7
    "GRC.1.2.12_1",  # Kasos           73.3
    "GRC.1.2.15_1",  # Kos            288.7
    "GRC.1.2.17_1",  # Leipsoi         18.5
    "GRC.1.2.18_1",  # Leros           81.2
    "GRC.1.2.19_1",  # Megisti         13.2
    "GRC.1.2.23_1",  # Nisyros         51.5
    "GRC.1.2.25_1",  # Patmos          47.1
    "GRC.1.2.26_1",  # Rhodos        1406.9
    "GRC.1.2.30_1",  # Symi            67.7
    "GRC.1.2.33_1",  # Tilos           66.2
)
DODECANESE_MARGIN_M = 3000   # CShapes-vs-GADM coastline disagreement around the islands
GRC_UTM = 32635              # UTM zone 35N; the islands sit at 26.2-29.6 E


def build_itaeg_1912_1947() -> ogr.Geometry:
    """The Italian Islands of the Aegean = the fifteen Dodecanese municipalities, 2,767 km2 at source
    against the usual 2,714."""
    return _union(*(_gadm_country("GRC", 3, g) for g in DODECANESE_GID3))


def _greece_without_dodecanese(start: int, end: int) -> ogr.Geometry:
    """CShapes 350's step (start, end) MINUS the Dodecanese widened by DODECANESE_MARGIN_M.

    The margin removes CShapes' own coarser outline of each island (which the GADM outline alone
    would leave behind as rings of coast) and cannot touch other Greek land: the nearest Greek island
    outside the group, Ikaria/Fourni to Patmos and Amorgos to Astypalaia, is over 15 km away.
    """
    margin = _buffer_metres(build_itaeg_1912_1947(), DODECANESE_MARGIN_M, GRC_UTM)
    return _difference(_cshapes2_step(350, start, end), margin)


def build_grc_1913_1919() -> ogr.Geometry:
    """Greece 1913-1919 = CShapes 350's 1913-1919 step without the Dodecanese (Italian from 1912)."""
    return _greece_without_dodecanese(1913, 1919)


# The Austrian Empire before 1859 in Italy was Lombardy-Venetia (with Trentino and the Littoral), which
# stopped at the Ticino and the Po. Cliopatria's "Austrian Empire" also draws Tuscany as Austrian (it
# has no separate Tuscany polity in 1820), and a strip south of the Po and west of the Ticino: at its
# 1820-1827 step, 19,677 km2 of GADM's Toscana, 2,485 of Emilia-Romagna, 1,319 of Piemonte, 763 of
# Umbria, 388 of Lazio and 288 of Marche lie inside it. The Grand Duchy of Tuscany, Parma, Modena, the
# Papal States and Sardinia-Piedmont were separate states; none of these six modern regions was
# Austrian between 1815 and 1859.
AUH_NOT_AUSTRIAN_GID1 = (
    "ITA.16_1",  # Toscana
    "ITA.6_1",   # Emilia-Romagna
    "ITA.13_1",  # Piemonte
    "ITA.18_1",  # Umbria
    "ITA.8_1",   # Lazio
    "ITA.11_1",  # Marche
)


AUH_AUSTRIAN_ITALY_GID1 = (
    "ITA.10_1",  # Lombardia
    "ITA.20_1",  # Veneto
    "ITA.7_1",   # Friuli-Venezia Giulia
    "ITA.17_1",  # Trentino-Alto Adige
)
AUH_MARGIN_M = 20_000
ITALY_UTM = 32632  # UTM zone 32N


def build_auh_1800_1859() -> ogr.Geometry:
    """The Austrian Empire to 1859 = Cliopatria's "Austrian Empire" at 1820 MINUS the six modern
    Italian regions it wrongly includes (AUH_NOT_AUSTRIAN_GID1)."""
    ae = _valid(_cliopatria_feature("Austrian Empire", 1820), "Cliopatria Austrian Empire 1820")
    removed = _union(*(_gadm_adm1(g) for g in AUH_NOT_AUSTRIAN_GID1))
    # Cliopatria's Tuscan coast and islands do not follow GADM's (its Elba is 233 km2 that GADM's
    # Toscana does not cover), so the removed regions are widened by AUH_MARGIN_M, and the Austrian
    # regions they border are cut back out of the widening, so no Austrian ground is lost to it.
    kept = _union(*(_gadm_adm1(g) for g in AUH_AUSTRIAN_ITALY_GID1))
    margin = _buffer_metres(removed, AUH_MARGIN_M, ITALY_UTM).Difference(kept)
    return _difference(ae, removed, margin)


def build_grc_1919_1947() -> ogr.Geometry:
    """Greece 1919-1947 = CShapes 350's 1919-2019 step without the Dodecanese, which CShapes draws as
    Greek from 1919 although they were ceded by Italy only in the 1947 Treaty of Paris."""
    return _greece_without_dodecanese(1919, 2019)


STATUTE_MILE_M = 1609.344
CZN_HALF_WIDTH_M = 5 * STATUTE_MILE_M  # 8,046.72 m -- the treaty's five miles each side
CZN_UTM = 32617                        # UTM zone 17N; the canal sits at 79.6-79.9W, 8.96-9.30N


def build_czn_1903_1979() -> ogr.Geometry:
    """Panama Canal Zone = the canal centreline buffered by five statute miles each side.

    THE RECIPE IS THE TREATY, not an approximation of it. Article II of the Hay-Bunau-Varilla
    Treaty (1903-11-18) grants the United States "a zone of land and land under water ... of the
    width of ten miles extending to the distance of five miles on each side of the center line of
    the route of the Canal". So the Zone is DEFINED as a 5-mile buffer of the canal centreline,
    and the only thing this builder needs from a source is that centreline.

    The centreline was believed unavailable here. The page's oq-polygon-construction said a
    faithful polygon "could be constructed from the historical treaty description (16 km wide strip
    centred on the canal centreline)" but that no source in data/geodata carried it, and the four
    sources it had queried (CShapes, Cliopatria, Paine's PCS, GADM adm1) indeed do not. It is in a
    FIFTH file nobody queried: Natural Earth 10m rivers/lake centrelines, shipped inside the
    Paine 2024 replication package, carries the "Panama Canal" as two line parts.

    MEASURED, and the deviation is one-directional and explained:

        NE centreline length            60.65 km
        5-mile buffer                1,175.9 km2   ESRI:54034
        conventionally stated        1,432    km2   (553 sq mi)
        deviation                      -17.9%

    The shortfall is NOT buffer distance; it is the two things the Zone held BEYOND the strip:
      * Gatun Lake. The Zone included the whole lake (~425 km2), much of which lies more than
        five miles from the centreline. The commonly quoted 553 sq mi is land AND water; the
        Zone's LAND area is usually given near 553-185 = 368 sq mi (~953 km2), which this
        1,176 km2 land-plus-water strip sits above, as it should.
      * The sea approaches, three marine miles out from each coast. NE's line stops at the
        coast: it ends at 9.304N against Cristobal's ~9.35N and 8.960N against Balboa's ~8.93N,
        so about 9 km of centreline, ~145 km2 of buffer, is missing at the ends.
    Nothing here is scaled to hit 1,432. Extending the line to invented termini, or widening the
    buffer until the area matched, would make the area check circular -- the FEZ-1943-1951 rule.

    NOT SUBTRACTED, and this is the known overstatement in the other direction: the treaty
    excludes "the cities of Panama and Colon", which sit at the two ends inside the strip. No
    fetched source has either city's 1903 limits (GADM has no PAN file at all), so they stay in.
    Both cities were small in 1903 and the two errors partly cancel; the net is still -17.9%.

    Reveals a false claim on a NEIGHBOUR's page, which is why it is recorded here as well as
    there: pan-1903-1979.md says its CShapes feature 95 covers Panama "excluding the
    US-administered Canal Zone strip". Measured, 95.9% of this Zone polygon (1,127 of 1,176 km2)
    is INSIDE CShapes 95 -- the feature does not exclude the Zone, and the 4.1% outside is the
    sea approaches, not an excluded enclave. So PAN-1903-1979 and CZN-1903-1979 overlap almost
    completely, and any area-weighted consumer summing both double-counts the Zone.
    """
    return _buffer_metres(_ne10m_river("Panama Canal"), CZN_HALF_WIDTH_M, CZN_UTM)


# FRA-SSO: the six post-1968 departements that were Seine-et-Oise plus the suburban (non-Paris)
# part of Seine. GADM 4.1 adm2 inside Ile-de-France (FRA.8_1), Paris (FRA.8.3_1) and
# Seine-et-Marne (FRA.8.4_1) deliberately left out.
SSO_GADM_ADM2 = (
    "FRA.8.8_1",  # Yvelines          (78)
    "FRA.8.1_1",  # Essonne           (91)
    "FRA.8.2_1",  # Hauts-de-Seine    (92)
    "FRA.8.5_1",  # Seine-Saint-Denis (93)
    "FRA.8.7_1",  # Val-de-Marne      (94)
    "FRA.8.6_1",  # Val-d'Oise        (95)
)


def build_fra_sso_1860_2025() -> ogr.Geometry:
    """Seine-et-Oise with suburban Seine = the union of six GADM 4.1 adm2 departements.

    WHY THIS TERRITORY. The Mediterranean subnational panel labels a unit `FR104`, which in every
    NUTS vintage is Essonne (1,819 km2). Its own landuse block says otherwise: the per-year sum of
    its land classes is a constant 6,036.57 km2 in all 141 landuse years, 3.3x Essonne. Measured
    in ESRI:54034 against the same GADM features:

        78+91+92+93+94+95  (this union)           6,035 km2   +0.03%
        75+78+91+92+93+94+95  (with Paris)         6,140 km2   -1.7%
        Essonne alone                              1,819 km2

    The other eight French units of the same panel sit between -1.0% and +0.1% of their own GADM
    feature (Seine-et-Marne, FR102, is 5,928.17 against 5,928.1), so the with-Paris reading is
    outside the band and the without-Paris reading is inside it. Paris itself (105 km2) carries
    essentially no agricultural land, so the choice moves area, not values.
    """
    return _union(*(_gadm_adm2(g) for g in SSO_GADM_ADM2))


def build_ita_abm_1861_2025() -> ogr.Geometry:
    """Abruzzi e Molise = GADM 4.1 adm1 Abruzzo (ITA.1_1) union Molise (ITA.12_1).

    The same two features ITA-ABR-1970-2025 and ITA-MOL-1963-2025 bind, so the union cannot drift
    from its parts. The panel's ITF1 landuse total is a constant 15,234.96 km2; Abruzzo alone is
    10,784 and the union 15,216 (+0.12%).
    """
    return _union(_gadm_adm1("ITA.1_1"), _gadm_adm1("ITA.12_1"))


def build_ita_pva_1861_2025() -> ogr.Geometry:
    """Piemonte with Valle d'Aosta = GADM 4.1 adm1 Piemonte (ITA.13_1) union Valle d'Aosta
    (ITA.19_1), the features ITA-PIE-1970-2025 and ITA-VDA-1948-2025 bind.

    The panel's ITC1 landuse total is a constant 28,653.28 km2; Piemonte alone is 25,290 and the
    union 28,538 (+0.4%). Modern boundaries throughout, so the 1947 cessions to France (Tende,
    La Brigue and the Alpine crest adjustments) are NOT in the pre-1947 extent -- stated on the page.
    """
    return _union(_gadm_adm1("ITA.13_1"), _gadm_adm1("ITA.19_1"))



# ---------- United States before 1848: the contiguous US MINUS what it had not yet acquired ----------
#
# Every pre-1848 US row is built by SUBTRACTION from one feature, CShapes gwcode 2's 1886-1959 step
# (the 48 contiguous states, Great Lakes water included), rather than by uniting GADM states. That
# keeps the US share of the Great Lakes, which every CShapes US row carries and GADM does not, so the
# family's successive rows differ by territory and not by a water convention; and it makes the rows
# nest exactly, USA-1800-1803 inside USA-1803-1848 inside the contiguous US, because each removal is
# a superset of the next one's. The removed ground is described with GADM 4.1 state and county
# outlines wherever a historical line follows a modern boundary (the Sabine and Red rivers ARE the
# Texas outline, the 31st parallel IS the Alabama-Florida line), with parallels and meridians where
# the treaty used one, and with the Natural Earth 10m centreline for the two rivers no modern
# boundary follows (the upper Mississippi inside Minnesota, and the Arkansas).
US_CONTIGUOUS_STEP = (2, 1886, 1959)
US_ALBERS = 5070  # NAD83 / Conus Albers, the projection the removal margin is measured in
# Removed land is widened by this margin before subtraction, then the KEPT land is cut back out of the
# widened shape. The margin absorbs CShapes-vs-GADM coastline disagreement (bays, sounds, coastal
# slivers GADM leaves as sea) on the removed side only; kept land is never touched, because it is
# subtracted from the margin before the margin is applied.
US_REMOVAL_MARGIN_M = 25_000
# GADM 4.1 ships each country's own file with its admin-2 layer. The combined adm2 extract above is
# built for three countries only, so US counties are read from the per-country download of the SAME
# registered source (scripts/sources/gadm-4.1/fetch.sh writes it).
GADM41_USA = REPO_ROOT / "data/geodata/gadm-4.1/gadm41_USA.gpkg"

# States wholly EAST of the Mississippi and north of Spanish Florida, i.e. inside the 1783 Treaty of
# Paris line as fixed at 31 N by Pinckney's Treaty (1795). Alabama and Mississippi are added north of
# 31 N only; Minnesota east of the river only.
US_1783_STATES = (
    "Connecticut", "Delaware", "District of Columbia", "Georgia", "Illinois", "Indiana", "Kentucky",
    "Maine", "Maryland", "Massachusetts", "Michigan", "New Hampshire", "New Jersey", "New York",
    "North Carolina", "Ohio", "Pennsylvania", "Rhode Island", "South Carolina", "Tennessee",
    "Vermont", "Virginia", "West Virginia", "Wisconsin",
)
# Oregon Country's US half (1846): everything north of 42 N and west of the continental divide.
# Washington, Oregon and Idaho lie wholly inside it; in Montana and Wyoming the divide is taken as the
# county line nearest to it, whole counties on the Pacific side. Every Montana county listed drains to
# the Clark Fork or Kootenai; every Wyoming one to the Snake or the Green. Counties the divide cuts
# (Glacier, Lewis and Clark, Beaverhead, Park) stay on the Atlantic side, Louisiana.
OREGON_COUNTRY_STATES = ("Washington", "Oregon", "Idaho")
OREGON_COUNTRY_COUNTIES = {
    "Montana": ("Lincoln", "Sanders", "Mineral", "Flathead", "Lake", "Missoula", "Ravalli",
                "Granite", "Powell", "Deer Lodge", "Silver Bow"),
    # Lincoln County reaches below 42 N; the part south of it was Mexican, not Oregon, and is removed
    # with the Mexican ground either way.
    "Wyoming": ("Teton", "Sublette", "Lincoln"),
}
# Adams-Onis (1819, in force 1821): Sabine, 32 N, Red River to 100 W, due north to the Arkansas, the
# Arkansas to its source, due north to 42 N, west along 42 N to the Pacific.
ADAMS_ONIS_MERIDIAN = -100.0
ADAMS_ONIS_PARALLEL = 42.0
# Wholly on the Spanish/Mexican side: Texas (bounded by the Sabine and the Red), and the five states
# that lie entirely south of 42 N and west of 100 W, south of the Arkansas or west of its source's
# meridian. The line cuts four more.
ADAMS_ONIS_WHOLE_STATES = ("Texas", "California", "Nevada", "Utah", "Arizona", "New Mexico")
ADAMS_ONIS_CUT_STATES = ("Colorado", "Wyoming", "Kansas", "Oklahoma")


def _gadm_us_states(names) -> ogr.Geometry:
    """Union of GADM 4.1 adm1 United States states, by NAME_1 (not by GID, which says nothing)."""
    if not GADM41_ADM1.exists():
        raise FileNotFoundError(f"{GADM41_ADM1} missing - run scripts/sources/gadm-4.1/fetch.sh first.")
    want = set(names)
    ds = ogr.Open(str(GADM41_ADM1))
    lyr = ds.GetLayer()
    lyr.SetAttributeFilter("GID_0 = 'USA'")
    found = {}
    for f in lyr:
        n = f.GetField("NAME_1")
        if n in want:
            found[n] = _valid(f.GetGeometryRef().Clone(), f"GADM {n}")
    missing = want - set(found)
    if missing:
        raise LookupError(f"GADM 4.1 adm1 has no US state named {sorted(missing)}")
    return _union(*(found[n] for n in sorted(found)))


def _gadm_us_counties(state: str, names) -> ogr.Geometry:
    """Union of GADM 4.1 US admin-2 counties of one state, by NAME_2."""
    if not GADM41_USA.exists():
        raise FileNotFoundError(f"{GADM41_USA} missing - run scripts/sources/gadm-4.1/fetch.sh first.")
    want = set(names)
    ds = ogr.Open(str(GADM41_USA))
    lyr = ds.GetLayerByName("ADM_ADM_2")
    lyr.SetAttributeFilter(f"NAME_1 = '{state}'")
    found = {}
    for f in lyr:
        n = f.GetField("NAME_2")
        if n in want:
            if n in found:
                raise LookupError(f"GADM 4.1 has two {state} counties named {n!r}")
            found[n] = _valid(f.GetGeometryRef().Clone(), f"GADM {state}/{n}")
    missing = want - set(found)
    if missing:
        raise LookupError(f"GADM 4.1 has no {state} county named {sorted(missing)}")
    return _union(*(found[n] for n in sorted(found)))


def _box(lon0: float, lat0: float, lon1: float, lat1: float) -> ogr.Geometry:
    return ogr.CreateGeometryFromWkt(
        f"POLYGON(({lon0} {lat0},{lon1} {lat0},{lon1} {lat1},{lon0} {lat1},{lon0} {lat0}))"
    )


def _ne10m_river_path(name: str) -> list[tuple[float, float]]:
    """The Natural Earth 10m centreline of river `name` as ONE ordered list of (lon, lat), source first.

    NE splits a river at every lake it crosses and closes small loops around islands, so the parts are
    chained from the upstream end: start at the only part whose first vertex no other part ends at,
    and at each junction continue along the longest part that starts there. Closed loops are skipped.
    """
    from shapely import wkb as _wkb
    from shapely.ops import linemerge

    merged = linemerge(_wkb.loads(bytes(_ne10m_river(name).ExportToWkb())))
    parts = [list(g.coords) for g in getattr(merged, "geoms", [merged])
             if g.coords[0] != g.coords[-1]]
    ends = {p[-1] for p in parts}
    heads = [p for p in parts if p[0] not in ends]
    heads.sort(key=len, reverse=True)
    if not heads:
        raise LookupError(f"NE 10m {name!r}: no upstream end")
    path = list(heads[0])
    parts.remove(heads[0])
    while True:
        nxt = [p for p in parts if p[0] == path[-1]]
        if not nxt:
            break
        best = max(nxt, key=len)
        parts.remove(best)
        path.extend(best[1:])
    return [(c[0], c[1]) for c in path]


def _polygon_from(coords) -> ogr.Geometry:
    ring = ogr.Geometry(ogr.wkbLinearRing)
    for x, y in coords:
        ring.AddPoint_2D(x, y)
    ring.CloseRings()
    poly = ogr.Geometry(ogr.wkbPolygon)
    poly.AddGeometry(ring)
    return _valid(poly, "hand-closed polygon")


def _west_of_upper_mississippi() -> ogr.Geometry:
    """The half-plane WEST of the upper Mississippi, closed due north from its source.

    The 1783 line ran "through the Lake of the Woods ... and from thence on a due west course to the
    river Mississippi", which is impossible (the source lies south of the lake); the reading taken
    here is the meridian of the source up to the northern boundary, then the river. Below Prescott the
    river IS the Minnesota-Wisconsin line, so the half-plane only has to reach the Iowa line (43.5 N)
    and is closed along 43 N, where nothing Minnesotan lies.
    """
    path = _ne10m_river_path("Mississippi")
    src_lon, _ = path[0]
    cut = next(i for i, (_, y) in enumerate(path) if y < 43.4)
    upper = path[:cut]
    end_lon, _ = upper[-1]
    return _polygon_from([(src_lon, 50.0)] + upper + [(end_lon, 43.0), (-105.0, 43.0), (-105.0, 50.0)])


def _mexico_under_adams_onis() -> ogr.Geometry:
    """Spain's (from 1821 Mexico's) side of the Adams-Onis line WEST of 100 W: south of the Arkansas
    between 100 W and the river's source, and everywhere south of 42 N west of the source's meridian.
    East of 100 W the line is the Sabine and the Red, which is the Texas outline, so Texas is added by
    the caller from GADM rather than approximated here.
    """
    path = _ne10m_river_path("Arkansas")
    src_lon, _ = path[0]
    idx = next(i for i, (x, _) in enumerate(path) if x > ADAMS_ONIS_MERIDIAN)
    (x0, y0), (x1, y1) = path[idx - 1], path[idx]
    y_cross = y0 + (y1 - y0) * (ADAMS_ONIS_MERIDIAN - x0) / (x1 - x0)
    river = path[:idx] + [(ADAMS_ONIS_MERIDIAN, y_cross)]
    return _polygon_from([(src_lon, ADAMS_ONIS_PARALLEL)] + river
                         + [(ADAMS_ONIS_MERIDIAN, 24.0), (-126.0, 24.0), (-126.0, ADAMS_ONIS_PARALLEL)])


def _us_states_land() -> ogr.Geometry:
    """GADM 4.1 adm1 for the 48 contiguous states and DC, united: land (and GADM's inland water)."""
    ds = ogr.Open(str(GADM41_ADM1))
    lyr = ds.GetLayer()
    lyr.SetAttributeFilter("GID_0 = 'USA' AND NAME_1 NOT IN ('Alaska', 'Hawaii')")
    return _union(*(_valid(f.GetGeometryRef().Clone(), f.GetField("NAME_1")) for f in lyr))


def _us_contiguous_minus(removed_land: ogr.Geometry, kept_land: ogr.Geometry) -> ogr.Geometry:
    """CShapes' contiguous US minus `removed_land`, the removal widened only where nothing is kept.

    removal = buffer(removed_land, margin) MINUS kept_land. Widening absorbs every piece of CShapes
    coast, bay or lake that GADM leaves out on the REMOVED side; subtracting kept_land from the widened
    shape guarantees no kept GADM ground is lost to the margin. Water shared by both sides (Sabine
    Lake, Mobile Bay's eastern shore) goes with the removed side within the margin.
    """
    base = _valid(_cshapes2_step(*US_CONTIGUOUS_STEP), "CShapes gwcode 2 1886-1959")
    removal = _buffer_metres(removed_land, US_REMOVAL_MARGIN_M, US_ALBERS).Difference(kept_land)
    return _difference(base, removal)


def _us_1821_1845_removed(land: ogr.Geometry) -> ogr.Geometry:
    """Contiguous-US land that was NOT American between Adams-Onis (1821) and Texas (1845): Texas and
    the Mexican north (the Adams-Onis side), and Oregon Country (joint occupation with Britain from
    1818, US sovereign only from 1846)."""
    # Whole states wherever a state lies wholly on one side, so that the seams between the Mexican and
    # the Oregon ground are GADM's own shared borders and leave no slivers; the treaty lines are drawn
    # only through the four states they actually cut.
    mexico = _union(
        _gadm_us_states(ADAMS_ONIS_WHOLE_STATES),
        _mexico_under_adams_onis().Intersection(_gadm_us_states(ADAMS_ONIS_CUT_STATES)),
    )
    oregon = _union(
        _gadm_us_states(OREGON_COUNTRY_STATES),
        *(_gadm_us_counties(s, c).Intersection(_box(-126.0, ADAMS_ONIS_PARALLEL, -100.0, 50.0))
          for s, c in OREGON_COUNTRY_COUNTIES.items()),
    )
    return _union(mexico, oregon)


def _us_1795_1803_kept() -> ogr.Geometry:
    """Contiguous-US land that WAS American between Pinckney's Treaty (1795) and Louisiana (1803)."""
    north_of_31 = _gadm_us_states(["Alabama", "Mississippi"]).Intersection(_box(-95.0, 31.0, -84.0, 36.0))
    mn_east = _gadm_us_states(["Minnesota"]).Difference(_west_of_upper_mississippi())
    return _union(_gadm_us_states(US_1783_STATES), north_of_31, mn_east)


def build_usa_1803_1848() -> ogr.Geometry:
    """United States 1803-1848 = the ADAMS-ONIS configuration (1821-1845): the contiguous US minus
    Texas, the Mexican north and Oregon Country.

    Replaces Cliopatria's 1815 step (1,586,289 km2), which draws the settled frontier and leaves out
    nearly all of the Louisiana Purchase -- the event that opens the row. One configuration has to
    stand for 45 years of acquisitions, and this one holds for 24 of them (1821-1845), is what the
    1820, 1830 and 1840 censuses measured, and is the configuration Historical Statistics of the
    United States (series J 1-2) gives for all three: 1,788,006 sq mi = 4,630,914 km2.

    MEASURED (EPSG:6933): 4,761,396 km2, of which 156,912 is the US share of the Great Lakes (GADM's
    lake water bodies) = 4,604,484 km2 without lakes against the census 4,630,914 (-0.57%, the same
    -0.57% by which the untouched CShapes contiguous US undershoots the census 1860 figure, so the
    construction adds nothing measurable). The two removed pieces check against the census
    acquisitions separately: Texas + Mexican Cession + Gadsden 2,445,912 against 2,457,381 (-0.47%),
    Oregon 738,247 against 739,649 (-0.19%).

    Stated approximations: 1803-1821 it overstates (Florida, the West Florida strips of 1810-1813, the
    Red River basin of 1818); 1845-1848 it understates (Texas 1845, Oregon 1846, about 1.75M km2,
    three years of the row). The Oregon/Louisiana line north of 42 N is the county line nearest the
    continental divide, and Sweetwater County's strip north of 42 N (Great Divide Basin) is left on
    the Louisiana side.
    """
    land = _us_states_land()
    removed = _us_1821_1845_removed(land)
    return _us_contiguous_minus(removed, land.Difference(removed))


def build_usa_1800_1803() -> ogr.Geometry:
    """United States 1800-1803 = the 1783 Treaty of Paris territory as fixed at 31 N by Pinckney's
    Treaty (1795): everything east of the Mississippi and north of Spanish Florida.

    Replaces Cliopatria's 1800-1802 step (1,184,595 km2), which stops at the settled frontier and
    omits most of the Northwest and Mississippi Territories. The row's territory did not change
    between 1795 and 1803, so this is the whole row's extent, not a proxy for part of it.

    MEASURED (EPSG:6933): 2,322,628 km2, of which 156,912 is Great Lakes water = 2,165,716 km2
    without lakes. The census figure for 1790-1800 (HSUS J 1-2: 888,811 sq mi = 2,302,010 km2)
    includes the Red River of the North basin south of 49 N (its footnote; the public-domain table
    J 3-7 gives the basin as 29,602 thousand acres = 119,795 km2), which this row leaves out because
    it was Hudson's Bay Company land until the 1818 Convention. Against 2,302,010 - 119,795 =
    2,182,215 the polygon is -0.76%, of which -0.57% is the offset CShapes carries for the whole
    contiguous US, leaving about -0.2% for the Minnesota line and the 31 N strip.

    Minnesota east of the Mississippi (83,330 of the state's 225,350 km2) is the one piece that
    depends on the Natural Earth centreline; everywhere else the 1783/1795 line is a GADM state line.
    """
    land = _us_states_land()
    kept = _us_1795_1803_kept()
    return _us_contiguous_minus(land.Difference(kept), kept)


# ---------------------------------------------------------------------------------------------
# Issue 686: rows that ran one polygon across a documented border change, split into eras.
# Every recipe below composes features already fetched under data/geodata; none draws a line.
# ---------------------------------------------------------------------------------------------


def _parts_where(geom: ogr.Geometry, keep) -> ogr.Geometry:
    """The parts of a (multi)polygon whose centroid (lon, lat) satisfies `keep`."""
    out = ogr.Geometry(ogr.wkbMultiPolygon)
    parts = ([geom.GetGeometryRef(i) for i in range(geom.GetGeometryCount())]
             if geom.GetGeometryType() in (ogr.wkbMultiPolygon, ogr.wkbMultiPolygon25D) else [geom])
    for p in parts:
        c = p.Centroid()
        if keep(c.GetX(), c.GetY()):
            out.AddGeometry(p)
    return out


def _petsamo() -> ogr.Geometry:
    """Petsamo (Pechenga) = the part of CShapes 375's 1917-1940 step that its 1940-2019 step lacks,
    north of 68 N. CShapes draws Petsamo as Finnish from 1917 and as Soviet from 1940, which is the
    1944 cession put four years early. The other two parts of that difference are the 1940 cessions
    (the Karelian Isthmus and Ladoga Karelia, 34,689 km2; Salla-Kuusamo, 7,937 km2), both south of
    67.7 N. Measured (Mollweide): 10,837 km2, against the ~10,500 km2 usually quoted."""
    d = _cshapes2_step(375, 1917, 1940).Difference(_cshapes2_step(375, 1940, 2019))
    return _parts_where(d, lambda x, y: y > 68.0)


def build_fin_1917_1920() -> ogr.Geometry:
    """Finland 1917-1920 = CShapes 375's 1917-1940 step WITHOUT Petsamo, which the Treaty of Tartu
    (14 October 1920) ceded to Finland."""
    return _difference(_cshapes2_step(375, 1917, 1940), _petsamo())


def build_fin_1940_1944() -> ogr.Geometry:
    """Finland 1940-1944 = CShapes 375's 1940-2019 step WITH Petsamo, which Finland kept under the
    Moscow Peace Treaty of 1940 and lost by the Moscow Armistice of 19 September 1944."""
    return _union(_cshapes2_step(375, 1940, 2019), _petsamo())


def _memel_territory() -> ogr.Geometry:
    """The Klaipeda (Memel) Territory = Cliopatria's "Kingdom of Lithuania" at 1924 minus the same
    polity at 1920. Cliopatria is the only fetched source that draws the territory at all: CShapes 2.0
    and CShapes-Europe both put it inside Lithuania from 1918 and inside no German step. Measured
    (Mollweide): 2,398 km2, against the 2,848 km2 usually quoted (Cliopatria's coast is coarse)."""
    d = _cliopatria_feature("Kingdom of Lithuania", 1924).Difference(
        _cliopatria_feature("Kingdom of Lithuania", 1920))
    return _parts_where(d, lambda x, y: x < 22.6)


def _shifted_south(geom: ogr.Geometry, dlat: float) -> ogr.Geometry:
    """`geom` moved `dlat` degrees south (a copy)."""
    g = geom.Clone()

    def _shift(part: ogr.Geometry) -> None:
        if part.GetGeometryCount() == 0:
            for k in range(part.GetPointCount()):
                x, y = part.GetX(k), part.GetY(k)
                part.SetPoint_2D(k, x, y - dlat)
        else:
            for i in range(part.GetGeometryCount()):
                _shift(part.GetGeometryRef(i))

    _shift(g)
    return g


# Cliopatria's territory stops short of the Neman, which is where CShapes' Lithuanian-German
# border runs, leaving a strip of the territory between them. Sweeping the territory south by up
# to 0.4 degrees fills that strip; south of the Neman between 21.2 and 22.6 E lies East Prussia,
# which is not in the CShapes Lithuania step, so the sweep cannot take Lithuanian ground there.
MEMEL_SWEEP_STEPS = 8
MEMEL_SWEEP_STEP_DEG = 0.05
SLIVER_KM2 = 10.0


def build_ltu_1918_1923() -> ogr.Geometry:
    """Lithuania 1918-1923 = CShapes 368's 1922-1939 step WITHOUT the Klaipeda (Memel) Territory,
    which was under Allied administration until the January 1923 revolt and the 1924 Klaipeda
    Convention. Measured (Mollweide): 53,511 km2, against about 52,822 km2 stated (55,670 with the
    territory, less its 2,848); the territory removed measures 2,211 km2, because Cliopatria's
    northern edge of it runs south of the treaty line."""
    memel = _memel_territory()
    sweep = _union(memel, *(_shifted_south(memel, k * MEMEL_SWEEP_STEP_DEG)
                            for k in range(1, MEMEL_SWEEP_STEPS + 1)))
    rest = _difference(_cshapes2_step(368, 1922, 1939), sweep)
    # The tip of the Curonian Spit (3 km2) is left as a separate piece; it is part of the territory.
    deg2_per_km2 = 1.0 / (111.32 * 111.32 * 0.57)  # cos(55.3 N) ~= 0.57
    out = ogr.Geometry(ogr.wkbMultiPolygon)
    for i in range(rest.GetGeometryCount()):
        p = rest.GetGeometryRef(i)
        if p.GetArea() > SLIVER_KM2 * deg2_per_km2:
            out.AddGeometry(p)
    return out


# Krk (Veglia) was in the Austrian Littoral but went to the Kingdom of Serbs, Croats and Slovenes
# under the Treaty of Rapallo (1920); its part of the HistoGIS crownland is the one centred near
# 14.6 E, 45.07 N.
KRK_CENTROID_BOX = (14.45, 44.95, 14.80, 45.25)


def build_ita_1919_1947() -> ogr.Geometry:
    """Italy 1919-1947 = CShapes 325's 1919-2019 step (the post-1947 border; CShapes has no 1947
    step) plus what the 1947 Treaty of Paris took away, MINUS San Marino (`SMR`, always
    independent; issue #197):

      * Venezia Giulia: the HistoGIS 1860 Austrian Littoral (Kuestenland, id 17) without Krk.
        Measured 6,887 km2 beyond CShapes' Italy. It omits the Carniolan districts Italy also held
        (Idrija, Postojna, Ilirska Bistrica), Fiume (1924), Zara and Lagosta, for which no fetched
        source draws an outline.
      * Tende and La Brigue: GADM 4.1 FRA communes, 262 km2 beyond CShapes' Italy.
      * Minus GADM 4.1 `SMR`: removes the 8.6 km2 CShapes-vs-GADM boundary rim over always-
        independent San Marino. Vatican City (`VAT`, 0.53 km2, Italian until Feb 1929) remains
        inside the interwar polygon and is declared via a WP-P8 containment edge for 1929-1947.

    Measured (Mollweide) about 307,400 km2 against 310,196 km2 stated for 1936, -0.9%."""
    littoral = _crownland("17")
    x0, y0, x1, y1 = KRK_CENTROID_BOX
    littoral = _parts_where(littoral, lambda x, y: not (x0 < x < x1 and y0 < y < y1))
    tende = _union(_gadm_country("FRA", 5, "FRA.13.2.2.20.2_1"),   # Tende
                   _gadm_country("FRA", 5, "FRA.13.2.2.20.1_1"))   # La Brigue
    return _difference(
        _union(_cshapes2_step(325, 1919, 2019), littoral, tende),
        _gadm_adm0("SMR"),
    )


def build_ita_1947_2025() -> ogr.Geometry:
    """Italy 1947-2025 = CShapes 325's `1919-2019` step MINUS San Marino (`SMR`) MINUS
    Holy See (`VAT`) (issue #197).

    Both San Marino (always independent) and Vatican City (sovereign since the February 1929
    Lateran Treaty) were foreign sovereign states for the entire 1947-2025 span. Removing both
    eliminates the 8.61 km2 (14.1% of SMR) border rim and 0.53 km2 (100% of VAT) double claim.
    """
    return _difference(_cshapes2_step(325, 1919, 2019), _gadm_adm0("SMR"), _gadm_adm0("VAT"))


def build_ita_1861_1866() -> ogr.Geometry:
    """Italy 1861-1866 = CShapes-Europe Id 325 (`1862-1866`) MINUS San Marino (`SMR`)."""
    return _difference(_cshapes_europe_feature(325, 1862), _gadm_adm0("SMR"))


def build_ita_1866_1870() -> ogr.Geometry:
    """Italy 1866-1870 = CShapes-Europe Id 325 (`1867-1870`) MINUS San Marino (`SMR`)."""
    return _difference(_cshapes_europe_feature(325, 1867), _gadm_adm0("SMR"))


def build_ita_1870_1919() -> ogr.Geometry:
    """Italy 1870-1919 = CShapes-Europe Id 325 (`1886-1918`) MINUS San Marino (`SMR`)."""
    return _difference(_cshapes_europe_feature(325, 1886), _gadm_adm0("SMR"))


def build_pap_1800_1860() -> ogr.Geometry:
    """Papal States to 1860 = Cliopatria `Papal States` @1814 MINUS San Marino (`SMR`).

    San Marino was never part of the Papal States; Cliopatria's polygon swallowed all 61.21 km2
    (100%) of the enclave.
    """
    return _difference(
        _valid(_cliopatria_feature("Papal States", 1814), "Cliopatria Papal States @1814"),
        _gadm_adm0("SMR"),
    )


def build_fra_1919_2025() -> ogr.Geometry:
    """France 1919-2025 = CShapes 220's `1919-2019` step MINUS Andorra (`AND`, Eurostat GISCO 2024; issue #143)."""
    return _difference(_cshapes2_step(220, 1919, 2019), _eurostat_gisco_country("AND"))


def build_fra_1871_1919() -> ogr.Geometry:
    """France 1871-1919 = CShapes 220's `1886-1919` step MINUS Andorra (`AND`, Eurostat GISCO 2024; issue #143)."""
    return _difference(_cshapes2_step(220, 1886, 1919), _eurostat_gisco_country("AND"))


def build_esp_1800_2025() -> ogr.Geometry:
    """Spain 1800-2025 = CShapes 230's `1886-2019` step MINUS Andorra (`AND`, Eurostat GISCO 2024; issue #143)."""
    return _difference(_cshapes2_step(230, 1886, 2019), _eurostat_gisco_country("AND"))


def build_che_1800_2025() -> ogr.Geometry:
    """Switzerland 1800-2025 = CShapes 225's `1886-2019` step MINUS Liechtenstein (`LIE`, Eurostat GISCO 2024; issue #143)."""
    return _difference(_cshapes2_step(225, 1886, 2019), _eurostat_gisco_country("LIE"))


def build_aut_1919_2025() -> ogr.Geometry:
    """Austria 1919-2025 = CShapes 305's `1919-2019` step MINUS Liechtenstein (`LIE`, Eurostat GISCO 2024; issue #143)."""
    return _difference(_cshapes2_step(305, 1919, 2019), _eurostat_gisco_country("LIE"))


def build_aut_1918_1919() -> ogr.Geometry:
    """Austria 1918-1919 = CShapes 305's `1918-1919` step MINUS Liechtenstein (`LIE`, Eurostat GISCO 2024; issue #143)."""
    return _difference(_cshapes2_step(305, 1918, 1919), _eurostat_gisco_country("LIE"))


def build_auh_1908_1918() -> ogr.Geometry:
    """Austria-Hungary 1908-1918 = CShapes 300's `1908-1918` step MINUS Liechtenstein (`LIE`, Eurostat GISCO 2024; issue #143)."""
    return _difference(_cshapes2_step(300, 1908, 1918), _eurostat_gisco_country("LIE"))


def build_chn_1800_1860() -> ogr.Geometry:
    """Qing China to 1860 = CShapes 710's 1886-1895 step plus Outer Manchuria, the land north of
    the Amur and east of the Ussuri that the treaties of Aigun (1858) and Peking (1860) gave Russia.

    Outer Manchuria = CShapes 365's 1886 step (Russia) intersected with Cliopatria's "Qing Dynasty"
    at 1857, keeping only the part east of 119 E. Cliopatria moves the whole of it at once, between
    its 1859 and 1860 steps, so Aigun's two years (1858-1859) cannot be drawn separately from any
    fetched source. The intersection also returns 40,067 km2 around Lake Zaysan and three small
    pieces on the Mongolian border (the 1864 Tarbagatai cessions); those belong to another era and
    are dropped. Measured 896,569 km2 of Outer Manchuria."""
    om = _valid(_cshapes2_feature(365, 1886), "CShapes 365 1886").Intersection(
        _valid(_cliopatria_feature("Qing Dynasty", 1857), "Cliopatria Qing 1857"))
    om = _parts_where(om, lambda x, y: x > 119.0)
    return _union(_cshapes2_feature(710, 1886), om)


HKG_ISLAND_GID2 = ("HKG.1_1", "HKG.15_1", "HKG.2_1", "HKG.11_1")  # Central and Western, Wan Chai,
#                                                                   Eastern, Southern
HKG_KOWLOON_GID2 = ("HKG.17_1", "HKG.10_1", "HKG.4_1")  # Yau Tsim Mong, Sham Shui Po, Kowloon City
# Southern District also holds the Po Toi islands (22.17 N), leased only in 1898.
HKG_ISLAND_MIN_LAT = 22.19
# Boundary Street, the 1860 line across the peninsula, runs at about 22.3245 N.
HKG_BOUNDARY_STREET_LAT = 22.3245


def _hkg_box(lat_min: float, lat_max: float) -> ogr.Geometry:
    return ogr.CreateGeometryFromWkt(
        f"POLYGON((113.8 {lat_min},114.5 {lat_min},114.5 {lat_max},113.8 {lat_max},"
        f"113.8 {lat_min}))")


def build_hkg_1842_1860() -> ogr.Geometry:
    """Hong Kong 1842-1860 = Hong Kong Island and its islets (Treaty of Nanking): the four GADM 4.1
    districts on the island, without the Po Toi group south of 22.19 N."""
    island = _union(*(_gadm_country("CHN", 2, g) for g in HKG_ISLAND_GID2))
    return _union(island.Intersection(_hkg_box(HKG_ISLAND_MIN_LAT, 22.30)))


def build_hkg_1860_1898() -> ogr.Geometry:
    """Hong Kong 1860-1898 = the island plus Kowloon south of Boundary Street and Stonecutters
    Island (Convention of Peking, 1860): GADM's three Kowloon districts cut at 22.3245 N."""
    kowloon = _union(*(_gadm_country("CHN", 2, g) for g in HKG_KOWLOON_GID2))
    return _union(build_hkg_1842_1860(),
                  kowloon.Intersection(_hkg_box(22.25, HKG_BOUNDARY_STREET_LAT)))


def build_fra_83_1790_1860() -> ogr.Geometry:
    """Var before 1860 = GADM 4.1 Var plus the arrondissement of Grasse (now Alpes-Maritimes), which
    was detached from Var on 23 June 1860 to form Alpes-Maritimes with the annexed County of Nice."""
    return _union(_gadm_country("FRA", 2, "FRA.13.5_1"), _gadm_country("FRA", 3, "FRA.13.2.1_1"))


def build_gkmt_1884_1912() -> ogr.Geometry:
    """German Kamerun and Togoland (1884-1912) = pre-Agadir German Kamerun (CShapes 470, 1901-1912
    step, 510,559 km2) union German Togoland (build_gto_1884_1920, 83,725 km2) = 594,283 km2.

    Mitchell C5 note 2 reports Togoland cocoa combined with Cameroon through 1916 (issue 688).
    Pre-1912 Altkamerun and Togoland are disjoint (0.000 km2 overlap). Split at 1912 under WP-P2
    because the Agadir / Morocco-Congo Convention (Neukamerun) shifted combined area by +48.7%
    with data on both sides (12 rows 1900-1911, 5 rows 1912-1916)."""
    return _union(_cshapes2_step(470, 1901, 1912), build_gto_1884_1920())


def build_gkmt_1912_1916() -> ogr.Geometry:
    """German Kamerun and Togoland (1912-1916) = post-Agadir German Kamerun including Neukamerun
    (CShapes 470, 1912-1916 step, 799,999 km2) union German Togoland (build_gto_1884_1920,
    83,725 km2) = 883,724 km2 (0.000 km2 overlap).

    Covers 1912-1915 of Mitchell's combined Cameroon+Togoland cocoa series (issue 688), after the
    30 March 1912 Neukamerun transfer (+48.7% vs GKMT-1884-1912) and before the February 1916
    German surrender in Kamerun returned Neukamerun to French Equatorial Africa."""
    return _union(_cshapes2_step(470, 1912, 1916), build_gto_1884_1920())


def build_gkmt_1916_1917() -> ogr.Geometry:
    """Occupied Kamerun and Togoland (1916-1917) = French-occupied Cameroon (CShapes 471, 1919-1922
    step, 423,069 km2) union British Cameroons (CShapes 472, 1919-1922 step, 87,489 km2) union
    German Togoland (build_gto_1884_1920, 83,725 km2) = 594,283 km2.

    Covers the 1916 row of Mitchell's combined Cameroon+Togoland cocoa series (issue 688). After
    German Kamerun's surrender in February 1916, Neukamerun reverted to French Equatorial Africa
    (-32.8% area shift vs GKMT-1912-1916), leaving Altkamerun under Anglo-French occupation
    together with occupied Togoland."""
    return _union(
        _cshapes2_step(471, 1919, 1922),
        _cshapes2_step(472, 1919, 1922),
        build_gto_1884_1920(),
    )


def build_mmr_lwr_1885_1890() -> ogr.Geometry:
    """Lower Burma (1885-1890) = full British Lower Burma (Arakan, Pegu, Irrawaddy, and Tenasserim
    Divisions), constructed as CShapes 2.0 gwcode 775 (Myanmar 1948-2005 step, matching
    MMR-1885-2025) minus Cliopatria 'Burma' @1865 (Konbaung Upper Burma 1859-1884) minus Kayah
    (GADM 4.1 MMR.5_1, the tributary Karenni States outside Lower Burma proper), keeping only the
    Lower Burma mainland and Arakan/Mergui coastal island parts (centroid lon 92.0..99.7, lat
    9.5..22.0, excluding northern/Shan cross-source border slivers east of 97.8 E north of 19.2 N).

    Measured area: ~222,992 km2 vs the 1881 Census of British India official Lower Burma area of
    87,220 sq mi (225,899 km2, -1.29%). Lies 100.0% inside MMR-1885-2025 by construction and 99.8%
    inside CShapes British India (IND-1886-1893). Covers the five post-annexation Mitchell rice-area
    rows (1885-1889) footnoted 'Lower Burma only to 1890 (1st line)' (issues 688, 143)."""
    full = _valid(_cshapes2_step(775, 1948, 2005), "CShapes 775 Myanmar 1948-2005")
    upper = _valid(_cliopatria_feature("Burma", 1865), "Cliopatria Burma @1865")
    kayah = _valid(_gadm_adm1("MMR.5_1"), "GADM MMR.5_1 Kayah")
    raw = _difference(full, upper, kayah)
    if raw is None or raw.IsEmpty():
        raise ValueError("build_mmr_lwr_1885_1890: differencing Upper Burma and Kayah left nothing")
    out = ogr.Geometry(ogr.wkbMultiPolygon)
    parts = (
        [raw.GetGeometryRef(i) for i in range(raw.GetGeometryCount())]
        if ogr.GT_Flatten(raw.GetGeometryType()) in (ogr.wkbMultiPolygon, ogr.wkbGeometryCollection)
        else [raw]
    )
    for part in parts:
        if ogr.GT_Flatten(part.GetGeometryType()) != ogr.wkbPolygon or part.IsEmpty():
            continue
        c = part.Centroid()
        cx, cy = c.GetX(), c.GetY()
        if 92.0 <= cx <= 99.7 and 9.5 <= cy <= 22.0 and not (cx > 97.8 and cy > 19.2):
            out.AddGeometry(part)
    if out.IsEmpty():
        raise ValueError("build_mmr_lwr_1885_1890: Lower Burma filter kept nothing")
    return out


def build_rpm_1934_1952() -> ogr.Geometry:
    """Ryukyus, Palau, and Northern Mariana Islands (1934-1952) =
    GADM 4.1 adm1 Okinawa Prefecture (JPN.32_1) unioned with adm0 Palau (PLW)
    and adm0 Northern Mariana Islands (MNP).
    FAO 1952 phosphate-rock reporting aggregate covering Daito/Ryukyus,
    Angaur/Palau, and Saipan/Tinian/Rota Northern Marianas mines; excludes Guam
    (issue 684, WP-P2)."""
    return _union(
        _gadm_adm1("JPN.32_1"),
        _gadm_adm0("PLW"),
        _gadm_adm0("MNP"),
    )


# ---------------------------------------------------------------------------
# whep-normalize batch 2 (issue #706, 2026-12-13)
# ---------------------------------------------------------------------------
MAPSPAIN = REPO_ROOT / "data/geodata/mapspain-ign/provinces.gpkg"

_DEU_FRZ_BW_GID2 = (
    "DEU.1.2_1", "DEU.1.31_1", "DEU.1.28_1", "DEU.1.9_1", "DEU.1.12_1",
    "DEU.1.7_1", "DEU.1.23_1", "DEU.1.44_1", "DEU.1.22_1", "DEU.1.38_1",
    "DEU.1.13_1", "DEU.1.8_1", "DEU.1.36_1", "DEU.1.42_1", "DEU.1.45_1",
    "DEU.1.41_1", "DEU.1.34_1", "DEU.1.39_1", "DEU.1.3_1", "DEU.1.32_1",
    "DEU.1.6_1", "DEU.1.5_1",
)

_WIF_ADM0 = (
    "ATG", "BRB", "DMA", "GRD", "JAM", "CYM", "TCA", "MSR",
    "KNA", "AIA", "LCA", "VCT", "TTO",
)


def _mapspain_union(exclude_cpros: set[str]) -> ogr.Geometry:
    if not MAPSPAIN.exists():
        raise FileNotFoundError(
            f"{MAPSPAIN} missing — run scripts/sources/mapspain-ign/fetch.sh first."
        )
    ds = ogr.Open(str(MAPSPAIN))
    lyr = ds.GetLayer(0)
    geoms = []
    for f in lyr:
        cpro = str(f.GetField("cpro"))
        if cpro not in exclude_cpros:
            geoms.append(_valid(f.GetGeometryRef().Clone(), f"mapspain {cpro}"))
    return _union(*geoms)


def build_aus_xvic_1901_2025() -> ogr.Geometry:
    """Australia excluding Victoria: union of all GADM 4.1 AUS ADM1 units except AUS.10_1."""
    ds = ogr.Open(str(GADM41_DIR / "gadm41_AUS.gpkg"))
    geoms = [
        f.GetGeometryRef().Clone()
        for f in ds.GetLayerByName("ADM_ADM_1")
        if f.GetField("GID_1") != "AUS.10_1"
    ]
    return _union(*geoms)


def build_chnt_1947_1949() -> ogr.Geometry:
    """Republic of China (1947-1949) plus Tibet: CShapes 710 (1947-1949) union 711 (1914-1950)."""
    return _union(_cshapes2_step(710, 1947, 1949), _cshapes2_step(711, 1914, 1950))


def build_keug_1907_1924() -> ogr.Geometry:
    """British East Africa / Kenya and Uganda (1907-1924): CShapes 501 (1920-1924) union 500 (1914-1926)."""
    return _union(_cshapes2_step(501, 1920, 1924), _cshapes2_step(500, 1914, 1926))


def build_keug_1924_1962() -> ogr.Geometry:
    """Kenya and Uganda (1924-1962, post-Jubaland cession): CShapes 501 (1926-1963) union 500 (1926-1962)."""
    return _union(_cshapes2_step(501, 1926, 1963), _cshapes2_step(500, 1926, 1962))


def build_egysyr_1925_1961() -> ogr.Geometry:
    """Egypt and Syria combined reporting unit / UAR: CShapes 651 (1925-1967) union 652 (1946-1967)."""
    return _union(_cshapes2_step(651, 1925, 1967), _cshapes2_step(652, 1946, 1967))


def build_tcac_1921_1941() -> ogr.Geometry:
    """Transcaucasia (Armenia + Georgia + Azerbaijan): union of CShapes 371, 372, 373 (1995)."""
    return _union(
        _cshapes2_feature(371, 1995),
        _cshapes2_feature(372, 1995),
        _cshapes2_feature(373, 1995),
    )


def build_krn_1945_1948() -> ogr.Geometry:
    """Korea north of the 38th parallel (1910-1948): CShapes 730 (1930) clipped north of 38 N."""
    return _union(_cshapes2_feature(730, 1930).Intersection(_box(123.0, 38.0, 133.0, 44.0)))


def build_him4_1913_2025() -> ogr.Geometry:
    """Bhutan, Tibet, Nepal, and Sikkim combined reporting unit."""
    return _union(
        _cshapes2_step(760, 1886, 1947),
        _gadm_adm1("CHN.29_1"),
        _cshapes2_step(790, 1886, 2019),
        _gadm_adm1("IND.30_1"),
    )


def build_tcdcaf_1906_1912() -> ogr.Geometry:
    """French Chad and Ubangi-Shari (1906-1912): CShapes 483 (1900-1912) union 482 (1906-1912)."""
    return _union(_cshapes2_step(483, 1900, 1912), _cshapes2_step(482, 1906, 1912))


def build_tcdcaf_1912_1919() -> ogr.Geometry:
    """French Chad and Ubangi-Shari (1912-1919, post-Neukamerun): CShapes 483 union 482 (1912-1919)."""
    return _union(_cshapes2_step(483, 1912, 1919), _cshapes2_step(482, 1912, 1919))


def build_tcdcaf_1919_1960() -> ogr.Geometry:
    """French Chad and Ubangi-Shari (1919-1960): CShapes 483 (1920-1960) union 482 (1919-1960)."""
    return _union(_cshapes2_step(483, 1920, 1960), _cshapes2_step(482, 1919, 1960))


def build_gabcog_1912_1919() -> ogr.Geometry:
    """French Gabon and Middle Congo (1912-1919): CShapes 481 union 484 (1912-1919)."""
    return _union(_cshapes2_step(481, 1912, 1919), _cshapes2_step(484, 1912, 1919))


def build_gabcog_1919_1960() -> ogr.Geometry:
    """French Gabon and Middle Congo (1919-1960): CShapes 481 union 484 (1919-1960)."""
    return _union(_cshapes2_step(481, 1919, 1960), _cshapes2_step(484, 1919, 1960))


def build_aefxg_1919_1960() -> ogr.Geometry:
    """French Equatorial Africa excluding Gabon (Chad + Middle Congo + Ubangi-Shari, 1919-1960)."""
    return _union(
        _cshapes2_step(483, 1920, 1960),
        _cshapes2_step(484, 1919, 1960),
        _cshapes2_step(482, 1919, 1960),
    )


def build_indpak_1947_1949() -> ogr.Geometry:
    """India and Pakistan (1947-1949, pre-Kashmir cease-fire): IND-1947-1949 union CShapes 770 (1947-1949)."""
    return _union(build_ind_1947_1949(), _cshapes2_step(770, 1947, 1949))


def build_indpak_1949_1971() -> ogr.Geometry:
    """India and Pakistan (1949-1971): CShapes 750 (1949-2019) union 770 (1949-1959)."""
    return _union(_cshapes2_step(750, 1949, 2019), _cshapes2_step(770, 1949, 1959))


def build_ukcd_1800_2025() -> ogr.Geometry:
    """British Crown Dependencies (Guernsey + Jersey + Isle of Man): union of GADM 4.1 ADM0."""
    return _union(_gadm_adm0("GGY"), _gadm_adm0("JEY"), _gadm_adm0("IMN"))


def build_canusa_1886_1949() -> ogr.Geometry:
    """Canada and the United States (1886-1949, pre-Newfoundland): CShapes 20 (1886-1948) union 2 (1959)."""
    return _union(_cshapes2_step(20, 1886, 1948), _cshapes2_step(2, 1959, 1959))


def build_mdgcom_1886_1960() -> ogr.Geometry:
    """French Madagascar and Comoros (1886-1960): CShapes 580 (1912-1946) union 581 (1946-1975)."""
    return _union(_cshapes2_step(580, 1912, 1946), _cshapes2_step(581, 1946, 1975))


def build_rhod_1911_1953() -> ogr.Geometry:
    """Northern and Southern Rhodesia combined (1911-1953): CShapes 551 (1911-1953) union 552 (1900-1953)."""
    return _union(_cshapes2_step(551, 1911, 1953), _cshapes2_step(552, 1900, 1953))


def build_pyf_mak_1880_2025() -> ogr.Geometry:
    """Makatea island (Tuamotu-Gambier, French Polynesia): GADM 4.1 PYF.5_1 parts in Makatea bbox."""
    return _keep_parts_within(_gadm_country("PYF", 1, "PYF.5_1"), -148.5, -16.0, -148.0, -15.6)


def build_kir_ban_1900_2025() -> ogr.Geometry:
    """Banaba (Ocean Island): GADM 4.1 KIR ADM0 parts in Banaba bbox."""
    return _keep_parts_within(_gadm_adm0("KIR"), 169.3, -1.1, 169.8, -0.6)


def build_nruban_1900_1952() -> ogr.Geometry:
    """Nauru and Ocean Island (Banaba) combined phosphate reporting unit."""
    return _union(_gadm_adm0("NRU"), build_kir_ban_1900_2025())


def build_kir_phx_1937_2025() -> ogr.Geometry:
    """Phoenix Islands (Kiribati): GADM 4.1 KIR ADM0 parts in Phoenix Islands bbox."""
    return _keep_parts_within(_gadm_adm0("KIR"), -175.0, -5.0, -170.0, -2.0)


def build_yem_prm_1857_1967() -> ogr.Geometry:
    """Perim Island (Mayyun): GADM 4.1 YEM.1.3_1 parts in Perim bbox."""
    return _keep_parts_within(_gadm_country("YEM", 2, "YEM.1.3_1"), 43.35, 12.60, 43.48, 12.70)


def build_yem_soc_1886_1967() -> ogr.Geometry:
    """Socotra Archipelago: GADM 4.1 YEM ADM0 parts in Socotra bbox."""
    return _keep_parts_within(_gadm_country("YEM", 0, "YEM"), 52.0, 12.0, 55.0, 13.0)


def build_adcsoc_1886_1967() -> ogr.Geometry:
    """British Aden and Socotra combined reporting unit: ADC-1937-1967 union Socotra."""
    return _union(build_adc_1937_1967(), build_yem_soc_1886_1967())


def build_omn_km_1854_1967() -> ogr.Geometry:
    """Kuria Muria Islands (Al Halaniyat): GADM 4.1 OMN ADM2 KURIA_MURIA_GID2."""
    return _union(_gadm_country("OMN", 2, KURIA_MURIA_GID2))


def build_atf_aks_1893_2025() -> ogr.Geometry:
    """Amsterdam, Kerguelen, and Saint-Paul islands: GADM 4.1 ATF.3_1 union ATF.4_1."""
    return _union(_gadm_adm1("ATF.3_1"), _gadm_adm1("ATF.4_1"))


def build_atf_ams_1892_2025() -> ogr.Geometry:
    """Amsterdam Island: GADM 4.1 ATF.3_1 northern polygon."""
    return _keep_parts_within(_gadm_adm1("ATF.3_1"), 77.0, -38.1, 78.0, -37.5)


def build_atf_stp_1892_2025() -> ogr.Geometry:
    """Saint-Paul Island: GADM 4.1 ATF.3_1 southern polygon."""
    return _keep_parts_within(_gadm_adm1("ATF.3_1"), 77.0, -39.0, 78.0, -38.4)


def build_atf_jdn_1897_2025() -> ogr.Geometry:
    """Juan de Nova Island: GADM 4.1 ATF.2_1 parts in Juan de Nova bbox."""
    return _keep_parts_within(_gadm_adm1("ATF.2_1"), 42.5, -17.3, 43.0, -16.8)


def build_ant_smse_1816_2010() -> ogr.Geometry:
    """Dutch Sint Maarten and Sint Eustatius: GADM 4.1 ADM0 SXM union ADM1 BES.3_1."""
    return _union(_gadm_adm0("SXM"), _gadm_adm1("BES.3_1"))


def build_wif_1958_1962() -> ogr.Geometry:
    """West Indies Federation (1958-1962): union of GADM 4.1 ADM0 for all 10 member units (13 codes)."""
    return _union(*(_gadm_adm0(cc) for cc in _WIF_ADM0))


def build_jamtca_1873_1962() -> ogr.Geometry:
    """Jamaica and Turks and Caicos Islands: CShapes 51 (1886-1962) union GADM 4.1 ADM0 TCA."""
    return _union(_cshapes2_step(51, 1886, 1962), _gadm_adm0("TCA"))


def build_jamcym_1863_1962() -> ogr.Geometry:
    """Jamaica and Cayman Islands: CShapes 51 (1886-1962) union GADM 4.1 ADM0 CYM."""
    return _union(_cshapes2_step(51, 1886, 1962), _gadm_adm0("CYM"))


def build_fwi_1816_2025() -> ogr.Geometry:
    """French Antilles (Guadeloupe and Martinique): CShapes 65 union 66 (1886-2019)."""
    return _union(_cshapes2_step(65, 1886, 2019), _cshapes2_step(66, 1886, 2019))


def build_coktkl_1926_1965() -> ogr.Geometry:
    """Cook Islands and Tokelau: GADM 4.1 ADM0 COK union TKL."""
    return _union(_gadm_adm0("COK"), _gadm_adm0("TKL"))


def build_atgkna_1937_1960() -> ogr.Geometry:
    """Antigua and Saint Kitts-Nevis-Anguilla combined reporting unit: GADM 4.1 ADM0 ATG union KNA."""
    return _union(_gadm_adm0("ATG"), _gadm_adm0("KNA"))


def build_jamvct_1937_1962() -> ogr.Geometry:
    """Jamaica and Saint Vincent combined reporting unit: CShapes 51 union GADM 4.1 ADM0 VCT."""
    return _union(_cshapes2_step(51, 1886, 1962), _gadm_adm0("VCT"))


def build_jamlca_1937_1962() -> ogr.Geometry:
    """Jamaica and Saint Lucia combined reporting unit: CShapes 51 union GADM 4.1 ADM0 LCA."""
    return _union(_cshapes2_step(51, 1886, 1962), _gadm_adm0("LCA"))


def build_msrkna_1937_1960() -> ogr.Geometry:
    """Montserrat, Saint Kitts-Nevis, and British Virgin Islands: GADM 4.1 ADM0 MSR union KNA union VGB."""
    return _union(_gadm_adm0("MSR"), _gadm_adm0("KNA"), _gadm_adm0("VGB"))


def build_cckcxr_1888_1958() -> ogr.Geometry:
    """Cocos (Keeling) Islands and Christmas Island combined reporting unit: GADM 4.1 ADM0 CCK union CXR."""
    return _union(_gadm_adm0("CCK"), _gadm_adm0("CXR"))


def build_nfl_lab_1907_1949() -> ogr.Geometry:
    """Labrador (Newfoundland dependency): GADM 4.1 CAN ADM2 Division No. 10 and Division No. 11."""
    return _union(
        _gadm_country("CAN", 2, "CAN.5.1_1"),
        _gadm_country("CAN", 2, "CAN.5.2_1"),
    )


def build_nzl_cmp_1840_2025() -> ogr.Geometry:
    """Campbell Island (New Zealand Subantarctic): GADM 4.1 NZL.13_1 parts in Campbell bbox."""
    return _keep_parts_within(_gadm_adm1("NZL.13_1"), 168.8, -52.8, 169.5, -52.3)


def build_cyr_1912_1925() -> ogr.Geometry:
    """Italian Cyrenaica (1912-1925, pre-Jaghbub/Kufra): CYR-1949-1951 intersected with CShapes 620 (1912-1919)."""
    return _union(
        _valid(build_cyr_1949_1951(), "CYR").Intersection(
            _valid(_cshapes2_step(620, 1912, 1919), "LBY 1912")
        )
    )


def build_cyr_1925_1934() -> ogr.Geometry:
    """Italian Cyrenaica (1925-1934, pre-Sarra Triangle): CYR-1949-1951 intersected with CShapes 620 (1925-1934)."""
    return _union(
        _valid(build_cyr_1949_1951(), "CYR").Intersection(
            _valid(_cshapes2_step(620, 1925, 1934), "LBY 1925")
        )
    )


def build_lby_ct_1934_1963() -> ogr.Geometry:
    """Cyrenaica and Tripolitania combined (1934-1963): CYR-1949-1951 union TRP-1943-1951."""
    return _union(build_cyr_1949_1951(), build_trp_1943_1951())


def build_lby_cf_1943_1963() -> ogr.Geometry:
    """Cyrenaica and Fezzan combined (1943-1963): CYR-1949-1951 union FEZ-1943-1951."""
    return _union(build_cyr_1949_1951(), build_fez_1943_1951())


def build_esp_pen_1833_2025() -> ogr.Geometry:
    """Peninsular Spain: MapSpain IGN provinces excluding Balearics (07), Canaries (35, 38), Ceuta (51), Melilla (52)."""
    return _mapspain_union({"07", "35", "38", "51", "52"})


def build_esp_penc_1833_2025() -> ogr.Geometry:
    """Peninsular Spain and Canary Islands: MapSpain IGN provinces excluding Balearics (07), Ceuta (51), Melilla (52)."""
    return _mapspain_union({"07", "51", "52"})


def build_esp_xpl_1833_2025() -> ogr.Geometry:
    """Spain excluding Ceuta and Melilla: MapSpain IGN provinces excluding 51 and 52."""
    return _mapspain_union({"51", "52"})


def build_deu_frz_1945_1950() -> ogr.Geometry:
    """French Occupation Zone in Germany (excl. Saar): Rhineland-Palatinate + Lindau + South Baden + Wurttemberg-Hohenzollern."""
    return _union(
        _gadm_country("DEU", 1, "DEU.11_1"),
        _gadm_country("DEU", 2, "DEU.2.53_1"),
        *(_gadm_country("DEU", 2, g) for g in _DEU_FRZ_BW_GID2),
    )


def build_deu_biz_1945_1950() -> ogr.Geometry:
    """Bizone (British and US Occupation Zones in Germany): CShapes 260 (1945-1949) minus French Zone and Saarland."""
    fr_and_saar = _union(build_deu_frz_1945_1950(), _gadm_country("DEU", 1, "DEU.12_1"))
    return _difference(_cshapes2_step(260, 1945, 1949), fr_and_saar)


def build_fra_als_1871_1919() -> ogr.Geometry:
    """Alsace (Bas-Rhin and Haut-Rhin): GADM 4.1 FRA ADM2 FRA.6.3_1 union FRA.6.4_1."""
    return _union(_gadm_adm2("FRA.6.3_1"), _gadm_adm2("FRA.6.4_1"))


def build_dza_tsd_1902_1957() -> ogr.Geometry:
    """Southern Territories of Algeria (Territoires du Sud, 1902-1957): CShapes 615 (1902-1919) minus (1886-1901)."""
    return _difference(
        _valid(_cshapes2_step(615, 1902, 1919), "DZA 1902"),
        _valid(_cshapes2_step(615, 1886, 1901), "DZA 1886"),
    )


# ---------- whep-normalize batch 3 (issue #706, 2026-12-24) ----------
# Sub-colonial polygons from 10 newly added GADM 4.1 FETCH_ONLY per-country files
# (NGA, GNQ, SLV, TLS, MOZ, SEN, MLT, MUS, TWN, SYR) plus exact unions/differences
# from local GADM 4.1, CShapes 2.0, and Cliopatria geometries.


def _gadm_country_union(iso: str, level: int, gids: tuple[str, ...]) -> ogr.Geometry:
    """Union multiple GID_<level> features from a single per-country gadm41_<iso>.gpkg."""
    path = GADM41_DIR / f"gadm41_{iso}.gpkg"
    if not path.exists():
        raise FileNotFoundError(f"{path} missing - run scripts/sources/gadm-4.1/fetch.sh first.")
    ds = ogr.Open(str(path))
    lyr = ds.GetLayerByName(f"ADM_ADM_{level}")
    if lyr is None:
        raise LookupError(f"{path.name} has no ADM_ADM_{level} layer")
    wanted = set(gids)
    found: dict[str, ogr.Geometry] = {}
    for f in lyr:
        gid = f.GetField(f"GID_{level}")
        if gid in wanted:
            found[gid] = f.GetGeometryRef().Clone()
    missing = wanted - set(found)
    if missing:
        raise LookupError(f"{path.name} ADM_ADM_{level} missing GIDs: {sorted(missing)}")
    return _union(*(found[g] for g in gids))


_NGA_EAST_GID1 = (
    "NGA.1_1",   # Abia
    "NGA.3_1",   # Akwa Ibom
    "NGA.4_1",   # Anambra
    "NGA.6_1",   # Bayelsa
    "NGA.9_1",   # Cross River
    "NGA.11_1",  # Ebonyi
    "NGA.14_1",  # Enugu
    "NGA.17_1",  # Imo
    "NGA.33_1",  # Rivers
)

_NGA_WEST_GID1 = (
    "NGA.10_1",  # Delta
    "NGA.12_1",  # Edo
    "NGA.13_1",  # Ekiti
    "NGA.28_1",  # Ogun
    "NGA.29_1",  # Ondo
    "NGA.30_1",  # Osun
    "NGA.31_1",  # Oyo
)

# Colony Province hinterland LGAs transferred to Western Region under the 1954 constitution
# (all of Lagos State except the 4 Federal Territory municipal LGAs: Apapa, Lagos Island,
# Mainland, Surulere).
_NGA_WEST_LAGOS_COLONY_GID2 = (
    "NGA.25.1_1",   # Agege
    "NGA.25.2_1",   # Ajeromi/Ifelodun
    "NGA.25.3_1",   # Alimosho
    "NGA.25.4_1",   # Amuwo Odofin
    "NGA.25.6_1",   # Badagry
    "NGA.25.7_1",   # Epe
    "NGA.25.8_1",   # Eti-Osa
    "NGA.25.9_1",   # Ibeju-Lekki
    "NGA.25.10_1",  # Ifako/Ijaye
    "NGA.25.11_1",  # Ikeja
    "NGA.25.12_1",  # Ikorodu
    "NGA.25.13_1",  # Kosofe
    "NGA.25.16_1",  # Mushin
    "NGA.25.17_1",  # Ojo
    "NGA.25.18_1",  # Oshodi/Isolo
    "NGA.25.19_1",  # Shomolu
)

_VNM_ANNAM_GID1 = (
    "VNM.8_1",   # Binh Dinh
    "VNM.11_1",  # Binh Thuan
    "VNM.15_1",  # Dak Lak
    "VNM.16_1",  # Dak Nong
    "VNM.19_1",  # Da Nang
    "VNM.21_1",  # Gia Lai
    "VNM.29_1",  # Ha Tinh
    "VNM.32_1",  # Khanh Hoa
    "VNM.34_1",  # Kon Tum
    "VNM.37_1",  # Lam Dong
    "VNM.41_1",  # Nghe An
    "VNM.43_1",  # Ninh Thuan
    "VNM.45_1",  # Phu Yen
    "VNM.46_1",  # Quang Binh
    "VNM.47_1",  # Quang Nam
    "VNM.48_1",  # Quang Ngai
    "VNM.50_1",  # Quang Tri
    "VNM.54_1",  # Thua Thien Hue
    "VNM.57_1",  # Thanh Hoa
)

_VNM_COCHINCHINA_GID1 = (
    "VNM.1_1",   # An Giang
    "VNM.2_1",   # Bac Lieu
    "VNM.6_1",   # Ben Tre
    "VNM.7_1",   # Ba Ria - Vung Tau
    "VNM.9_1",   # Binh Duong
    "VNM.10_1",  # Binh Phuoc
    "VNM.12_1",  # Can Tho
    "VNM.13_1",  # Ca Mau
    "VNM.17_1",  # Dong Nai
    "VNM.18_1",  # Dong Thap
    "VNM.24_1",  # Hau Giang
    "VNM.25_1",  # Ho Chi Minh
    "VNM.33_1",  # Kien Giang
    "VNM.39_1",  # Long An
    "VNM.51_1",  # Soc Trang
    "VNM.53_1",  # Tay Ninh
    "VNM.58_1",  # Tien Giang
    "VNM.59_1",  # Tra Vinh
    "VNM.61_1",  # Vinh Long
)

_MOZ_COL_PRE29_GID1 = (
    "MOZ.2_1",   # Gaza
    "MOZ.3_1",   # Inhambane
    "MOZ.5_1",   # Maputo City
    "MOZ.6_1",   # Maputo
    "MOZ.7_1",   # Nampula
    "MOZ.10_1",  # Tete
    "MOZ.11_1",  # Zambezia
)

# East Coast of Sumatra Residency (Oostkust van Sumatra, 1873-1942): the 15 eastern North
# Sumatra regencies/cities (Langkat, Deli-Serdang, Karo, Simalungun, Asahan, Labuhanbatu)
# plus the 9 Riau regencies of Afdeling Bengkalis (Bengkalis, Siak, Rokan, Kampar, Pelalawan,
# Dumai, Meranti, Pekanbaru). Measures 94,997 km2 vs 1930 census 94,583 km2 (+0.4%).
_IDN_SUME_GID2 = (
    "IDN.32.1_1", "IDN.32.2_1", "IDN.32.4_1", "IDN.32.7_1", "IDN.32.8_1", "IDN.32.9_1",
    "IDN.32.10_1", "IDN.32.11_1", "IDN.32.12_1", "IDN.32.13_1", "IDN.32.15_1",
    "IDN.32.25_1", "IDN.32.27_1", "IDN.32.29_1", "IDN.32.33_1",
    "IDN.24.1_1", "IDN.24.2_1", "IDN.24.5_1", "IDN.24.6_1", "IDN.24.8_1", "IDN.24.9_1",
    "IDN.24.10_1", "IDN.24.11_1", "IDN.24.12_1",
)

# Spanish Ifni (1934-1969): the 8 Ait Baamrane communes of Cercle d'Ifni plus Sidi Ifni
# south of Oued Bou Sedra (excluding French-zone Mirleft MAR.12.6.2.4_1). Measures
# ~1,600 km2 vs official 1,502 km2 (+6.5%).
_MAR_IFNI_GID4 = (
    "MAR.12.6.2.1_1",  # Arbaa Ait Abdallah
    "MAR.12.6.2.2_1",  # Imi N'Fast
    "MAR.12.6.2.3_1",  # Mesti
    "MAR.12.6.2.5_1",  # Sbouya
    "MAR.12.6.2.6_1",  # Tangarfa
    "MAR.12.6.2.7_1",  # Tioughza
    "MAR.12.6.2.8_1",  # Tnine Amellou
    "MAR.12.6.5.1_1",  # Sidi Ifni
)


def _only_polygons(geom: ogr.Geometry) -> ogr.Geometry:
    """Extract only polygonal components from a GeometryCollection / Polygon / MultiPolygon."""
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


def build_bcm_n_1916_1961() -> ogr.Geometry:
    """Northern Cameroons (1916-1961): CShapes 472 (British Cameroons) intersected with CShapes 475 (post-1961 Nigeria)."""
    return _only_polygons(
        _valid(_cshapes2_step(472, 1922, 1961), "BCM").Intersection(
            _valid(_cshapes2_step(475, 1961, 2019), "NGA 1961")
        )
    )


def build_bcm_s_1916_1961() -> ogr.Geometry:
    """Southern Cameroons (1916-1961): CShapes 472 (British Cameroons) intersected with CShapes 471 (post-1961 Cameroon)."""
    return _only_polygons(
        _valid(_cshapes2_step(472, 1922, 1961), "BCM").Intersection(
            _valid(_cshapes2_step(471, 1961, 2019), "CMR 1961")
        )
    )


def build_nga_e_1939_1967() -> ogr.Geometry:
    """Eastern Region of Nigeria (1939-1967): 9 GADM 4.1 NGA ADM1 states."""
    return _gadm_country_union("NGA", 1, _NGA_EAST_GID1)


def build_nga_w_1939_1963() -> ogr.Geometry:
    """Western Region of Nigeria (1939-1963): 7 GADM 4.1 NGA ADM1 states plus 16 Colony Province LGAs."""
    return _union(
        _gadm_country_union("NGA", 1, _NGA_WEST_GID1),
        _gadm_country_union("NGA", 2, _NGA_WEST_LAGOS_COLONY_GID2),
    )


def build_ngnc_1916_1961() -> ogr.Geometry:
    """Northern Nigeria and Northern Cameroons combined: CShapes 4784 (1904-1913) union BCM-N-1916-1961."""
    return _union(_cshapes2_step(4784, 1904, 1913), build_bcm_n_1916_1961())


def build_gnq_fpo_1886_1968() -> ogr.Geometry:
    """Fernando Po (Bioko and Annobon, Spanish Guinea): GADM 4.1 GNQ ADM1 GNQ.1_1, GNQ.2_1, GNQ.3_1."""
    return _gadm_country_union("GNQ", 1, ("GNQ.1_1", "GNQ.2_1", "GNQ.3_1"))


def build_gnq_rmu_1886_1968() -> ogr.Geometry:
    """Rio Muni (continental Spanish Guinea): GADM 4.1 GNQ ADM1 GNQ.4_1..GNQ.7_1."""
    return _gadm_country_union("GNQ", 1, ("GNQ.4_1", "GNQ.5_1", "GNQ.6_1", "GNQ.7_1"))


def build_vnm_ann_1887_1954() -> ogr.Geometry:
    """French Annam (1887-1954): 19 central Vietnamese provinces in GADM 4.1 ADM1."""
    return _gadm_country_union("VNM", 1, _VNM_ANNAM_GID1)


def build_vnm_coc_1887_1954() -> ogr.Geometry:
    """French Cochinchina (1887-1954): 19 southern Vietnamese provinces in GADM 4.1 ADM1."""
    return _gadm_country_union("VNM", 1, _VNM_COCHINCHINA_GID1)


def build_vnm_ct_1887_1954() -> ogr.Geometry:
    """Cochinchina and Tonkin combined reporting unit."""
    return _union(build_vnm_coc_1887_1954(), build_vnm_ton_1887_1945())


def build_vnm_ac_1887_1954() -> ogr.Geometry:
    """Annam and Cochinchina combined reporting unit."""
    return _union(build_vnm_ann_1887_1954(), build_vnm_coc_1887_1954())


def build_vnm_at_1887_1954() -> ogr.Geometry:
    """Annam and Tonkin combined reporting unit."""
    return _union(build_vnm_ann_1887_1954(), build_vnm_ton_1887_1945())


def build_buric_1934_1954() -> ogr.Geometry:
    """Burma and French Indochina combined: CShapes 775 (Myanmar 1948-2005) union FID-1887-1954."""
    return _union(_cshapes2_step(775, 1948, 2005), build_fid_1887_1954())


def build_slv_ss_1824_2025() -> ogr.Geometry:
    """San Salvador Department (El Salvador): GADM 4.1 SLV ADM1 SLV.10_1."""
    return _union(_gadm_country("SLV", 1, "SLV.10_1"))


def build_tls_at_1859_2025() -> ogr.Geometry:
    """Atauro Island (Kambing, Timor-Leste): GADM 4.1 TLS ADM2 TLS.7.1_1."""
    return _union(_gadm_country("TLS", 2, "TLS.7.1_1"))


def build_moz_nya_1891_1929() -> ogr.Geometry:
    """Nyassa Company territory (1891-1929): GADM 4.1 MOZ ADM1 Cabo Delgado and Niassa."""
    return _gadm_country_union("MOZ", 1, ("MOZ.1_1", "MOZ.8_1"))


def build_moz_cmp_1891_1942() -> ogr.Geometry:
    """Mozambique Company territory (1891-1942): GADM 4.1 MOZ ADM1 Manica and Sofala."""
    return _gadm_country_union("MOZ", 1, ("MOZ.4_1", "MOZ.9_1"))


def build_moz_col_1891_1929() -> ogr.Geometry:
    """Colony of Mozambique directly administered (1891-1929): 7 GADM 4.1 MOZ ADM1 provinces."""
    return _gadm_country_union("MOZ", 1, _MOZ_COL_PRE29_GID1)


def build_moz_col_1929_1942() -> ogr.Geometry:
    """Colony of Mozambique directly administered (1929-1942): 9 GADM 4.1 MOZ ADM1 provinces post-Nyassa expiry."""
    return _union(build_moz_col_1891_1929(), build_moz_nya_1891_1929())


def build_sen_dk_1924_1946() -> ogr.Geometry:
    """Dakar and Dependencies (1924-1946): GADM 4.1 SEN ADM1 SEN.1_1."""
    return _union(_gadm_country("SEN", 1, "SEN.1_1"))


def build_mlt_gz_1800_2025() -> ogr.Geometry:
    """Gozo (Malta): GADM 4.1 MLT ADM1 MLT.2_1 (Ghawdex)."""
    return _union(_gadm_country("MLT", 1, "MLT.2_1"))


def build_mus_ro_1814_2025() -> ogr.Geometry:
    """Rodrigues Island (Mauritius): GADM 4.1 MUS ADM1 MUS.10_1."""
    return _union(_gadm_country("MUS", 1, "MUS.10_1"))


def build_mus_xrod_1814_1965() -> ogr.Geometry:
    """Dependencies of Mauritius excluding Rodrigues (Agalega, St Brandon, Chagos)."""
    return _union(
        _gadm_country_union("MUS", 1, ("MUS.1_1", "MUS.11_1")),
        _gadm_adm0("IOT"),
    )


def build_mus_dep_1814_1965() -> ogr.Geometry:
    """Dependencies of Mauritius (Rodrigues, Agalega, St Brandon, Chagos, 1814-1965)."""
    return _union(build_mus_ro_1814_2025(), build_mus_xrod_1814_1965())


def build_twn_pen_1895_1945() -> ogr.Geometry:
    """Pescadores Islands (Penghu, Japanese Taiwan): GADM 4.1 TWN ADM2 TWN.7.10_1."""
    return _union(_gadm_country("TWN", 2, "TWN.7.10_1"))


def build_syr_alw_1920_1936() -> ogr.Geometry:
    """Alawite State (1920-1936): GADM 4.1 SYR Lattakia, Tartus, Masyaf, Talkalakh, As-Suqaylabiyah."""
    return _union(
        _gadm_country_union("SYR", 1, ("SYR.11_1", "SYR.14_1")),
        _gadm_country_union("SYR", 2, ("SYR.8.3_1", "SYR.9.6_1", "SYR.8.1_1")),
    )


def build_eth_xeri_1952_1993() -> ogr.Geometry:
    """Ethiopia excluding Eritrea (1952-1993): CShapes 2.0 gwcode 530 (1907-1952 step)."""
    return _union(_cshapes2_step(530, 1907, 1952))


def build_mar_frz_1956_1975() -> ogr.Geometry:
    """Former French Zone of Morocco (1956-1975): CShapes 2.0 gwcode 600 (1912-1956 step)."""
    return _union(_cshapes2_step(600, 1912, 1956))


def build_smo_n_1912_1956() -> ogr.Geometry:
    """Northern Zone of Spanish Morocco (Rif Protectorate): SMO-1912-1956 north of 32 N."""
    return _keep_parts_within(build_smo_1912_1956(), -10.0, 32.0, 0.0, 37.0)


def build_smo_s_1912_1958() -> ogr.Geometry:
    """Southern Zone of Spanish Morocco (Cape Juby / Tarfaya Strip): SMO-1912-1956 south of 32 N."""
    return _keep_parts_within(build_smo_1912_1956(), -15.0, 26.0, -7.0, 32.0)


def build_marsm_1912_1956() -> ogr.Geometry:
    """French and Spanish Morocco combined (1912-1956): CShapes 600 (1912-1956) union SMO-1912-1956."""
    return _union(_cshapes2_step(600, 1912, 1956), build_smo_1912_1956())


def build_esh_rdo_1884_1958() -> ogr.Geometry:
    """Rio de Oro (Southern Spanish Sahara, south of 26 N): GADM 4.1 ESH clipped south of 26 N."""
    return _union(_valid(_gadm_adm0("ESH"), "ESH").Intersection(_box(-20.0, 20.0, -8.0, 26.0)))


def build_mar_ifn_1934_1969() -> ogr.Geometry:
    """Spanish Ifni (1934-1969): 8 GADM 4.1 MAR ADM4 communes south of Oued Bou Sedra."""
    return _gadm_country_union("MAR", 4, _MAR_IFNI_GID4)


def build_idn_bo_1951_1963() -> ogr.Geometry:
    """Bali, Lombok, and Other Islands (Indonesia excl. Java and Madura, 1951-1963)."""
    return _union(build_idn_blb_1949_1951(), build_idn_oth_1949_1951())


def build_idn_jo_1951_1963() -> ogr.Geometry:
    """Java, Madura, and Other Islands (Indonesia excl. Bali and Lombok, 1951-1963)."""
    return _union(build_idn_jvm_1949_1951(), build_idn_oth_1949_1951())


def build_idn_sume_1873_1942() -> ogr.Geometry:
    """East Coast of Sumatra Residency (Oostkust van Sumatra, 1873-1942): 24 GADM 4.1 IDN ADM2 regencies."""
    return _gadm_country_union("IDN", 2, _IDN_SUME_GID2)


def build_idn_js_1800_1949() -> ogr.Geometry:
    """Java and Sumatra combined reporting unit (Dutch East Indies)."""
    return _union(build_idn_jav_1800_1949(), build_idn_sum_1800_1949())


def build_idn_jms_1800_1949() -> ogr.Geometry:
    """Java, Madura, and Sumatra combined reporting unit (Dutch East Indies)."""
    return _union(build_idn_jvm_1800_1949(), build_idn_sum_1800_1949())


def build_idng_1949_1963() -> ogr.Geometry:
    """Indonesia and Netherlands New Guinea combined (1949-1963): CShapes 850 (1949-1969) union 851 (1949-1962)."""
    return _union(_cshapes2_step(850, 1949, 1969), _cshapes2_step(851, 1949, 1962))


def build_fmssg_1909_1946() -> ogr.Geometry:
    """Federated Malay States and Singapore combined: CShapes 821 (1909-1946) union 830 (1946-1962)."""
    return _union(_cshapes2_step(821, 1909, 1946), _cshapes2_step(830, 1946, 1962))


def build_pms_1909_1946() -> ogr.Geometry:
    """British Protected Malay States (FMS + UMS): CShapes 821 (1909-1946) union 822 (1909-1946)."""
    return _union(_cshapes2_step(821, 1909, 1946), _cshapes2_step(822, 1909, 1946))


def build_bbrn_1888_1963() -> ogr.Geometry:
    """British Borneo (Brunei, North Borneo, Sarawak): CShapes 835 union 823 union 824."""
    return _union(
        _cshapes2_step(835, 1888, 1983),
        _cshapes2_step(823, 1889, 1946),
        _cshapes2_step(824, 1889, 1946),
    )


def build_sgpcxr_1900_1958() -> ogr.Geometry:
    """Singapore and Christmas Island combined: CShapes 830 (1946-1962) union GADM 4.1 CXR."""
    return _union(_cshapes2_step(830, 1946, 1962), _gadm_adm0("CXR"))


def build_sgpcc_1903_1956() -> ogr.Geometry:
    """Singapore, Christmas Island, and Cocos (Keeling) Islands combined."""
    return _union(_cshapes2_step(830, 1946, 1962), _gadm_adm0("CXR"), _gadm_adm0("CCK"))


def build_senmli_1919_1944() -> ogr.Geometry:
    """French Senegal and French Sudan combined (1919-1944): CShapes 433 union 432 (1919-1932)."""
    return _union(_cshapes2_step(433, 1886, 1959), _cshapes2_step(432, 1919, 1932))


def build_cmraef_1919_1960() -> ogr.Geometry:
    """French Cameroun and French Equatorial Africa combined: CShapes 471 (1922-1959) union AEF-1910-1960."""
    return _union(_cshapes2_step(471, 1922, 1959), build_aef_1910_1960())


def build_btfto_1920_1957() -> ogr.Geometry:
    """British and French Togoland combined: BTL-1920-1957 union CShapes 461 (1922-1960)."""
    return _union(build_btl_1920_1957(), _cshapes2_step(461, 1922, 1960))


def build_martun_1911_1956() -> ogr.Geometry:
    """French Morocco and French Tunisia combined: CShapes 600 (1912-1956) union 616 (1886-1955)."""
    return _union(_cshapes2_step(600, 1912, 1956), _cshapes2_step(616, 1886, 1955))


def build_chntw_1932_1945() -> ogr.Geometry:
    """China and Japanese Taiwan combined (1932-1945): CHN-1932-1945 union CShapes 713 (1949-2019)."""
    return _union(build_chn_1932_1945(), _cshapes2_step(713, 1949, 2019))


def build_chnmc_1932_1945() -> ogr.Geometry:
    """China and Manchukuo combined (1932-1945): CHN-1932-1945 union MAN-1932-1945."""
    return _union(build_chn_1932_1945(), build_man_1932_1945())


def build_mem_1920_1923() -> ogr.Geometry:
    """Memel (Klaipeda) Territory (1920-1923): CShapes 368 (1922-1939) minus LTU-1918-1923."""
    return _difference(_cshapes2_step(368, 1922, 1939), build_ltu_1918_1923())


def build_grc_aeg_1913_1947() -> ogr.Geometry:
    """Greek Aegean Islands excluding Italian Dodecanese (1913-1947): GADM 4.1 GRC.1_1 minus ITAEG-1912-1947."""
    dod = _buffer_metres(build_itaeg_1912_1947(), 3000, 32635)
    return _difference(_gadm_country("GRC", 1, "GRC.1_1"), dod)


def build_ind_jk_1846_1947() -> ogr.Geometry:
    """Jammu and Kashmir Princely State (1846-1947): Cliopatria 'Kashmir and Jammu' 1947 step."""
    return _union(_cliopatria_feature("Kashmir and Jammu", 1947))


# ---------------------------------------------------------------------------
# whep-normalize Batch 4 builders (2026-12-25, issue #706)
# ---------------------------------------------------------------------------

INDIA_1941_PARQUET = REPO_ROOT / "data/geodata/india-1941/India-State-Districts-1941.parquet"
BERLIN_ALKIS_GEOJSON = REPO_ROOT / "data/geodata/berlin-alkis/berlin_ortsteile.geojson"
GEOBOUNDARIES_NGA_ADM2 = REPO_ROOT / "data/geodata/geoboundaries-6.0/geoBoundaries-NGA-ADM2.geojson"

_PAK_PRINCELY_GID2 = (
    "PAK.2.1_1",   # Kalat Division (Kalat, Kharan, Las Bela)
    "PAK.2.2_1",   # Makran Division
    "PAK.7.1_1",   # Bahawalpur Division
    "PAK.5.6_1",   # Malakand Division (Chitral, Dir, Swat frontier states)
)

_RUS_FAR_EAST_1922_GID1 = (
    "RUS.3_1",     # Amur
    "RUS.12_1",    # Chukotka (Kamchatka Governorate)
    "RUS.24_1",    # Kamchatka
    "RUS.28_1",    # Khabarovsk
    "RUS.40_1",    # Magadan (Kamchatka/Okhotsk littoral)
    "RUS.56_1",    # Primor'ye (Maritime)
    "RUS.61_1",    # Sakhalin (Northern Sakhalin)
    "RUS.82_1",    # Yevrey (Jewish AO, Amur/Khabarovsk)
    "RUS.83_1",    # Zabaykal'ye (Transbaikal)
)

_KAZ_TURKESTAN_1922_GID1 = (
    "KAZ.1_1",     # Almaty (Semirechye)
    "KAZ.11_1",    # Qyzylorda (Syr-Darya)
    "KAZ.12_1",    # South Kazakhstan / Turkistan (Syr-Darya)
    "KAZ.14_1",    # Zhambyl (Syr-Darya / Semirechye)
)

_WEIHAI_CHN_GID3 = (
    "CHN.23.14.1_1",  # Rongcheng (Rencheng)
    "CHN.23.14.2_1",  # Rushan
    "CHN.23.14.3_1",  # Weihai urban (Huancui + Liugong Island)
    "CHN.23.14.4_1",  # Wendeng
)

_FIUME_WEST_OF_RJECINA = (
    (14.20, 45.25),
    (14.4485, 45.25),
    (14.4485, 45.3230),
    (14.4478, 45.3270),
    (14.4495, 45.3320),
    (14.4515, 45.3380),
    (14.4495, 45.3460),
    (14.4530, 45.3550),
    (14.4420, 45.3700),
    (14.4350, 45.4000),
    (14.20, 45.4000),
    (14.20, 45.25),
)


def _ogr_to_shapely(geom: ogr.Geometry):
    import shapely
    from shapely import make_valid
    return make_valid(shapely.from_wkb(bytes(geom.ExportToWkb())))


def _shapely_to_ogr(geom) -> ogr.Geometry:
    from shapely import make_valid
    g = make_valid(geom)
    og = ogr.CreateGeometryFromWkb(g.wkb)
    return _only_polygons(og)


def build_ind_pst_1886_1947() -> ogr.Geometry:
    """Princely States of British India (1886-1947): India State Stories 1941 Princely States/Districts
    union Pakistan Princely States (GADM 4.1 PAK Kalat/Makran/Bahawalpur/Malakand/Khairpur) union
    existing HYD-1724-1948, IND-JK-1846-1947, IND-SK-1890-2025, clipped to IND-1937-1947."""
    import geopandas as gpd
    from shapely import make_valid
    from shapely.ops import unary_union

    if not INDIA_1941_PARQUET.exists():
        raise FileNotFoundError(
            f"{INDIA_1941_PARQUET} missing - run scripts/sources/india-1941/fetch.sh first."
        )
    ind41 = gpd.read_parquet(INDIA_1941_PARQUET)
    ps_types = {
        "Princely states",
        "Princely districts",
        "Boundaries not demarcated for minor states",
    }
    ind_ps = unary_union([make_valid(g) for g in ind41.loc[ind41["Type"].isin(ps_types), "geometry"]])
    pak_ps = _ogr_to_shapely(
        _union(
            _gadm_country_union("PAK", 2, _PAK_PRINCELY_GID2),
            _gadm_country("PAK", 3, "PAK.8.6.2_1"),  # Khairpur
        )
    )
    hyd = _ogr_to_shapely(_cliopatria_feature("Hyderabad State", 1947))
    ijk = _ogr_to_shapely(build_ind_jk_1846_1947())
    isk = _ogr_to_shapely(_gadm_adm1("IND.30_1"))
    ind37 = _ogr_to_shapely(build_ind_1937_1947())
    pst = make_valid(unary_union([ind_ps, pak_ps, hyd, ijk, isk]).intersection(ind37))
    # Close sub-10m inter-district digitization pinches (<0.001% area change) so s2 loops stay valid.
    pst = make_valid(pst.buffer(1e-4).buffer(-1e-4).intersection(ind37))
    return _shapely_to_ogr(pst)


def build_ind_brp_1886_1937() -> ogr.Geometry:
    """British Provinces of British India including Burma (1886-1937): IND-1914-1937 minus IND-PST-1886-1947."""
    ind14 = _ogr_to_shapely(build_ind_1914_1937())
    pst = _ogr_to_shapely(build_ind_pst_1886_1947())
    return _shapely_to_ogr(ind14.difference(pst))


def build_ind_brp_1937_1947() -> ogr.Geometry:
    """British Provinces of British India excluding Burma (1937-1947): IND-1937-1947 minus IND-PST-1886-1947."""
    ind37 = _ogr_to_shapely(build_ind_1937_1947())
    pst = _ogr_to_shapely(build_ind_pst_1886_1947())
    return _shapely_to_ogr(ind37.difference(pst))


def build_f228_xftt_1921_1926() -> ogr.Geometry:
    """USSR excluding Far East, Transcaucasia, and Turkestan (1921-1926): CShapes 365 (1921) minus
    TCAC-1921-1941, Far Eastern Oblast (9 GADM RUS ADM1), and Turkestan (GADM UZB/TKM/KGZ/TJK + 4 S. KAZ ADM1)."""
    import shapely
    from shapely import make_valid
    from shapely.geometry import box
    from shapely.ops import unary_union

    ussr = _ogr_to_shapely(_cshapes2_feature(365, 1921))
    tcac = _ogr_to_shapely(build_tcac_1921_1941())
    fe = _ogr_to_shapely(_gadm_country_union("RUS", 1, _RUS_FAR_EAST_1922_GID1))
    turk = _ogr_to_shapely(
        _union(
            _gadm_country("UZB", 0, "UZB"),
            _gadm_country("TKM", 0, "TKM"),
            _gadm_country("KGZ", 0, "KGZ"),
            _gadm_country("TJK", 0, "TJK"),
            _gadm_country_union("KAZ", 1, _KAZ_TURKESTAN_1922_GID1),
        )
    )
    diff = make_valid(ussr.difference(unary_union([tcac, fe, turk])))
    # Drop CShapes-vs-GADM coastal slivers along the excluded Far East (including antimeridian
    # Chukotka fragments east of Yakutia's 163E boundary) and Central Asian desert margins (<0.17% area).
    clipped = make_valid(diff.intersection(box(18.0, 38.0, 163.0, 83.0)))
    parts = list(clipped.geoms) if hasattr(clipped, "geoms") else [clipped]
    kept = [p for p in parts if p.geom_type in ("Polygon", "MultiPolygon") and p.area >= 0.05]
    clean = make_valid(unary_union(kept).buffer(1e-3).buffer(-1e-3).difference(tcac))
    return _shapely_to_ogr(clean)


def build_mar_w_1912_1925() -> ogr.Geometry:
    """Western Zone of French Morocco (Maroc occidental, 1912-1925): CShapes 600 (1912) minus GADM MAR.10_1 (Oriental)."""
    mar_fr = _ogr_to_shapely(_cshapes2_feature(600, 1912))
    oriental = _ogr_to_shapely(_gadm_country("MAR", 1, "MAR.10_1"))
    return _shapely_to_ogr(mar_fr.difference(oriental))


def build_mar_e_1912_1925() -> ogr.Geometry:
    """Eastern Zone of French Morocco (Maroc oriental, 1912-1925): CShapes 600 (1912) intersected with GADM MAR.10_1 (Oriental)."""
    mar_fr = _ogr_to_shapely(_cshapes2_feature(600, 1912))
    oriental = _ogr_to_shapely(_gadm_country("MAR", 1, "MAR.10_1"))
    return _shapely_to_ogr(mar_fr.intersection(oriental))


def build_ebl_1949_1990() -> ogr.Geometry:
    """East Berlin (Soviet Sector, 1949-1990): Berlin Senate ALKIS official Ortsteile WFS (45 Soviet-sector
    Ortsteile) clipped to Greater Berlin (GADM 4.1 DEU.3_1)."""
    import geopandas as gpd
    from shapely import make_valid
    from shapely.ops import unary_union

    if not BERLIN_ALKIS_GEOJSON.exists():
        raise FileNotFoundError(
            f"{BERLIN_ALKIS_GEOJSON} missing - run scripts/sources/berlin-alkis/fetch.sh first."
        )
    ber = gpd.read_file(BERLIN_ALKIS_GEOJSON)
    bez = ber["sch"].astype(str).str[6:8]
    east_mask = bez.isin(["03", "09", "10", "11"]) | ber["nam"].isin(["Mitte", "Friedrichshain"])
    east = unary_union([make_valid(g) for g in ber.loc[east_mask, "geometry"]])
    brl = _ogr_to_shapely(_gadm_adm1("DEU.3_1"))
    return _shapely_to_ogr(east.intersection(brl))


def build_nga_la_1954_1967() -> ogr.Geometry:
    """Federal Territory of Lagos (1954-1967): geoBoundaries v6.0.0 NGA ADM2 land-only 4 core Lagos LGAs
    (Lagos Island, Lagos Mainland, Apapa, Surulere in Lagos State) minus NGA-W-1939-1963."""
    import geopandas as gpd
    from shapely import make_valid
    from shapely.geometry import box
    from shapely.ops import unary_union

    if not GEOBOUNDARIES_NGA_ADM2.exists():
        raise FileNotFoundError(
            f"{GEOBOUNDARIES_NGA_ADM2} missing - run scripts/sources/geoboundaries-6.0/fetch.sh first."
        )
    nga = gpd.read_file(GEOBOUNDARIES_NGA_ADM2)
    lag_box = box(3.2, 6.35, 3.6, 6.65)
    lag = nga[nga.geometry.intersects(lag_box)]
    core_names = {"Lagos Island", "Lagos Mainland", "Apapa", "Surulere"}
    core = unary_union([make_valid(g) for g in lag.loc[lag["shapeName"].isin(core_names), "geometry"]])
    nga_w = _ogr_to_shapely(build_nga_w_1939_1963())
    return _shapely_to_ogr(core.difference(nga_w))


def build_bcm_ab_1916_1961() -> ogr.Geometry:
    """Northern Cameroons: Adamawa and Bornu Divisions (1916-1961): BCM-N-1916-1961 minus Kurmi LGA
    (GADM 4.1 NGA.35.9_1, Benue Province Tigon-Ndoro-Kentu trust strip)."""
    bcm_n = _ogr_to_shapely(build_bcm_n_1916_1961())
    kurmi = _ogr_to_shapely(_gadm_country("NGA", 2, "NGA.35.9_1"))
    return _shapely_to_ogr(bcm_n.difference(kurmi))


def build_weh_1898_1930() -> ogr.Geometry:
    """British Weihaiwei (1898-1930): 1898 Convention of Peking 10-English-mile (16,093.44 m) buffer
    of Weihaiwei Bay clipped to GADM 4.1 CHN Weihai ADM3 land."""
    wh_land = _gadm_country_union("CHN", 3, _WEIHAI_CHN_GID3)
    bay_water = _difference(_box(122.08, 37.41, 122.28, 37.56), wh_land)
    ten_miles = _buffer_metres(bay_water, 16093.44, 32651)
    return _only_polygons(_valid(ten_miles, "WEH 10mi").Intersection(_valid(wh_land, "Weihai land")))


def build_yem_shs_1913_1938() -> ogr.Geometry:
    """Sheikh Said Territory (Cheikh Saïd, 1913-1938): GADM 4.1 YEM ADM2 Dhubab District (YEM.21.11_1)."""
    return _union(_gadm_country("YEM", 2, "YEM.21.11_1"))


def build_fiu_1920_1924() -> ogr.Geometry:
    """Free State of Fiume (1920-1924): GADM 4.1 HRV ADM2 Rijeka (HRV.13.34_1) clipped west of the
    Rječina (Fiumara) river boundary (excluding Sušak on the east bank)."""
    rij = _ogr_to_shapely(_gadm_country("HRV", 2, "HRV.13.34_1"))
    west = _ogr_to_shapely(_polygon_from(_FIUME_WEST_OF_RJECINA))
    return _shapely_to_ogr(rij.intersection(west))


def build_shn_asc_1922_2025() -> ogr.Geometry:
    """Saint Helena and Ascension = GADM 4.1 adm1 Saint Helena (SHN.2_1) union Ascension (SHN.1_1).

    The same two features SHN-1834-2025 and ASC-1815-2025 bind, excluding Tristan da Cunha
    (SHN.3_1). Supports FAO 1952 Table 3 `St. Helena & Dependencies` (1937, 1951), sourced from
    UN Statistical Office series covering Saint Helena and Ascension only (UN DYB 1949-52 fn 29/
    31/34; FAO 1958 Table 3 fn 52; issue #743).
    """
    return _union(_gadm_adm1("SHN.2_1"), _gadm_adm1("SHN.1_1"))


# ---------- whep-normalize batch 5 (2026-12-25, issue #706) ----------
# Reproducibly fetched CC0 historical vector datasets:
#   - OpenHistoricalMap Overpass JSON extracts (scripts/sources/openhistoricalmap/fetch.sh)
#   - Virtual Shanghai / ENP-China 1947-1949 ROC provinces (scripts/sources/roc-provinces-1947/fetch.sh)
OHM_DIR = REPO_ROOT / "data/geodata/openhistoricalmap"
ROC_1947_SHP = REPO_ROOT / "data/geodata/roc-provinces-1947/Prov_1947_1949/1947_1949.shp"


def _ohm_json_to_shapely(fname: str):
    """Build a valid shapely polygonal geometry from an OHM Overpass `out geom;` JSON file."""
    import json
    from shapely.geometry import LineString, Polygon
    from shapely.ops import polygonize, unary_union
    import shapely

    path = OHM_DIR / fname
    if not path.exists():
        raise FileNotFoundError(f"{path} missing - run scripts/sources/openhistoricalmap/fetch.sh first.")
    data = json.loads(path.read_text(encoding="utf-8"))
    elements = data.get("elements") or []
    if not elements:
        raise LookupError(f"{path.name} has no elements")
    el = elements[0]
    if el.get("type") == "way":
        coords = [(p["lon"], p["lat"]) for p in el["geometry"]]
        return shapely.make_valid(Polygon(coords))
    outer_lines, inner_lines = [], []
    for m in el.get("members", []):
        if m.get("type") == "way" and "geometry" in m:
            coords = [(p["lon"], p["lat"]) for p in m["geometry"]]
            if len(coords) >= 2:
                ls = LineString(coords)
                if m.get("role") == "inner":
                    inner_lines.append(ls)
                else:
                    outer_lines.append(ls)
    geom = unary_union(list(polygonize(outer_lines)))
    if inner_lines:
        inners = list(polygonize(inner_lines))
        if inners:
            geom = geom.difference(unary_union(inners))
    return shapely.make_valid(geom)


def _roc_1947_province(name: str) -> ogr.Geometry:
    """Read a named province (`p_47_49_na`) from Virtual Shanghai 1947-1949 ROC shapefile in WGS84."""
    import geopandas as gpd
    import shapely

    if not ROC_1947_SHP.exists():
        raise FileNotFoundError(
            f"{ROC_1947_SHP} missing - run scripts/sources/roc-provinces-1947/fetch.sh first."
        )
    gdf = gpd.read_file(ROC_1947_SHP).to_crs("EPSG:4326")
    sub = gdf[gdf["p_47_49_na"] == name]
    if sub.empty:
        raise LookupError(f"{ROC_1947_SHP.name} has no p_47_49_na={name!r}")
    return _shapely_to_ogr(shapely.make_valid(sub.geometry.union_all()))


def build_kia_1898_1922() -> ogr.Geometry:
    """Kiautschou Bay Leased Territory (1898-1922): OpenHistoricalMap relation 2889899
    (Deutsches Pachtgebiet Kiautschou, CC0) clipped to GADM 4.1 CHN ADM0 land (~549.2 vs 552 km2)."""
    ohm = _ohm_json_to_shapely("kiautschou_2889899.json")
    chn_land = _ogr_to_shapely(_gadm_country("CHN", 0, "CHN"))
    return _shapely_to_ogr(ohm.intersection(chn_land))


def build_tij_1901_1943() -> ogr.Geometry:
    """Italian Concession of Tianjin (1901-1943): OpenHistoricalMap way 199889935
    (Concessione italiana di Tientsin, CC0; 0.453 vs 0.458 km2 official / 0.5 km2 IIA stated)."""
    return _shapely_to_ogr(_ohm_json_to_shapely("tianjin_italian_199889935.json"))


def build_kgw_1898_1945() -> ogr.Geometry:
    """Kwangchowan Leased Territory (1898-1945): OpenHistoricalMap relation 2889933
    (Territoire de Kouang-Tchéou-Wan, CC0) clipped to GADM 4.1 CHN Zhanjiang urban district
    (CHN.6.18.6_1, excluding Suixi/Leizhou spillover; ~1,077 km2 vs 842 km2 1900 survey / 1,300 km2 conventional)."""
    ohm = _ohm_json_to_shapely("kwangchowan_2889933.json")
    zj = _ogr_to_shapely(_gadm_country("CHN", 3, "CHN.6.18.6_1"))
    return _shapely_to_ogr(ohm.intersection(zj))


def build_chn_jeh_1945_1955() -> ogr.Geometry:
    """Jehol Province (Rehe, 1945-1955): Virtual Shanghai / ENP-China 1947-1949 ROC province
    boundary (`p_47_49_na = 'Jehol'`, s_id=15, CC0; 149,531 vs 179,980 km2 FAO 1952 stated)."""
    return _roc_1947_province("Jehol")


def build_chn_sik_1939_1955() -> ogr.Geometry:
    """Sikang Province (Xikang, 1939-1955): Virtual Shanghai / ENP-China 1947-1949 ROC province
    boundary (`p_47_49_na = 'Xikang'`, s_id=3, CC0; 409,999 vs 451,520 km2 FAO 1952 stated)."""
    return _roc_1947_province("Xikang")


BUILDERS = [
    (
        "CZN-1903-1979",
        "Panama Canal Zone (US-administered)",
        build_czn_1903_1979,
        "Natural Earth 10m's 'Panama Canal' centreline buffered by five statute miles each side, "
        "which is the Hay-Bunau-Varilla Treaty's own definition of the Zone rather than a proxy "
        "for it = 1,175.9 km2 against the conventionally stated 1,432 (-17.9%). The shortfall is "
        "Gatun Lake beyond the five-mile strip plus the three-marine-mile sea approaches, both of "
        "which the Zone held and a centreline buffer cannot reach; Panama City and Colon, which "
        "the treaty excludes, are not subtracted because no fetched source has their limits. "
        "Unblocks 5 layer-B rows that were matched but spatially unusable (issue 155).",
    ),
    (
        "CHL-1810-1884",
        "Chile (to 1884)",
        build_chl_1810_1884,
        "CShapes 155's 1886-1899 step (746,276 km2) clipped SOUTH OF THE 24TH PARALLEL = "
        "600,669 km2, less Easter Island = 600,490 published. The 24 deg S line is not an estimate: "
        "it is the Chile-Bolivia border fixed "
        "by the 1866 Treaty of Mutual Benefits and reaffirmed in 1874, and everything Chile gained "
        "in 1883-1884 (Tarapaca, the Bolivian Litoral, the administered Tacna-Arica) lies north of "
        "it -- 145,607 km2 removed. Staying inside CShapes is the point: issue 158 declined "
        "Cliopatria's 313,424 km2 step because it would have encoded a 2.4x convention difference "
        "as an 1883 event, and this clip makes the step 1.24x, which is the annexation. Corroborated "
        "to 0.06% by modern-Chile arithmetic (756,096 - Tarapaca 42,226 - Antofagasta 126,049 + "
        "Taltal 20,405, scaled onto CShapes' base = 600,325, 0.03% off). The page's own estimate of "
        "~516,000-520,000 was 85,000 too small and its ~240,000 annexation figure 62% too large. "
        "Easter Island (179 km2, annexed 1888) is dropped by envelope. `proxy` because the EASTERN "
        "limit is the post-1881 Patagonian one, so the polygon understates Chile's claims for "
        "1810-1881. Unblocks 168 layer-B rows, the largest remaining block in issue 155.",
    ),
    (
        "FCC-1862-1887",
        "French Cochinchina",
        build_fcc_1862_1887,
        "Cliopatria's Vietnam at 1855 (300,525 km2) MINUS Vietnam at 1860 (234,392), clipped to the "
        "Mekong-delta envelope (104-108.5E, 8-12.5N) = 66,039 km2 against the ~65,000 usually "
        "stated for Cochinchina (+1.6%). The MMR-LWR-1852-1885 pattern: what changed hands is the "
        "difference between the two steps bracketing the conquest. GADM cannot do it -- there is no "
        "VNM file in the fetched set -- and Cliopatria's 'French Indochina' is the whole federation "
        "at 11x this territory. Drops 238 km2 (0.36%) of step-boundary jitter on the central coast. "
        "Overstates 1862-1867, when France held only the three eastern provinces; Cliopatria puts "
        "the whole loss at its 1859 break. Unblocks 20 layer-B rows (issue 155).",
    ),
    (
        "IDN-BLB-1949-1951",
        "Bali and Lombok (within Indonesia, 1949-1951)",
        build_idn_blb_1949_1951,
        "Bali (adm1) union the five Lombok districts (adm2) = 10,160 km2 against a declared 10,505 "
        "(3.3%). The page's ids were IDN.1_1 (ACEH, 3,000 km away) plus Nusa Tenggara Barat, which "
        "is Lombok PLUS SUMBAWA -- 25,261 km2, 140% over, which is why this sat unregistered until "
        "the fetch script gained a targeted adm2 extract.",
    ),
    (
        "IDN-OTH-1949-1951",
        "Other islands (within Indonesia, 1949-1951)",
        build_idn_oth_1949_1951,
        "Indonesia minus Java, Bali/Lombok AND West Papua. FAO 1952 lists Netherlands New Guinea "
        "as its own reporting unit at 412,780 km2, and NNG-1949-1963 declares 410,361 (0.6%), so "
        "the source did not count West Papua inside Indonesia for 1949-1951 -- the Netherlands held "
        "it until 1962. Including it (PR 178) overlapped NNG by 405,513 km2, 98.8% of NNG, claiming "
        "every West Papuan cell twice.",
    ),
    (
        "FRIN-1816-1954",
        "French India (Etablissements francais dans l'Inde)",
        build_frin_1816_1954,
        "GADM adm1 IND.27_1, the modern Puducherry union territory = 547 km2 against a declared "
        "510 (+7.3%). Covers Pondicherry, Karikal, Mahe and Yanam as six disjoint parts. "
        "Chandernagore (~19 km2, merged into West Bengal in 1952) is not separable above adm3 and "
        "is excluded -- yet the polygon is still 7% LARGER than declared, so modern Puducherry UT "
        "is ~13% bigger than the historical enclaves.",
    ),
    (
        "IDN-JVM-1949-1951",
        "Java and Madura (within Indonesia, 1949-1951)",
        build_idn_jvm_1949_1951,
        "Union of the six GADM adm1 Java provinces = 132,674 km2 against the page's declared "
        "132,000 (0.5%). The feature ids the page declared are NOT used: IDN.29_1 is Sulawesi "
        "Utara, a different island, and three Java provinces were missing, so those four ids sum "
        "to 97,594. Declared area right, declared recipe wrong -- the SER-1918-1945 shape.",
    ),
    (
        "GCT-1919-1956",
        "Gold Coast and British Togoland (1919-1956)",
        build_gct_1919_1956,
        "CShapes gwcode 452 (Gold Coast, 1898-1956 step) union gwcode 462 (the British Togoland "
        "mandate, 1922-1955) = 239,046 km2 with ZERO overlap. Registered 2026-08-06 after issue 47's "
        "blocker was resolved by retyping this row `aggregate`, the MASG/PAPNG pattern for a "
        "combined reporting unit -- it and BTL-1920-1957 both being `colonial` on iso3 GHA is what "
        "made audit_family_shadowing fail. Corroborated three ways: CShapes' own post-plebiscite "
        "Gold Coast step is 239,046 to 0.000%, FAO states 237,880 for 'Gold Coast and Br Togoland' "
        "(0.49%), and the page derives 240,056 from historical sources (0.42%).",
    ),
    (
        "PAPNG-1920-1949",
        "Papua and New Guinea (combined reporting unit)",
        build_papng_1920_1949,
        "CShapes gwcode 911 (Papua) union 912 (New Guinea) at their 1920-1949 steps = "
        "461,684 km2, against CShapes' own separately-coded combined territory gwcode 910 at "
        "461,689 -- a 5 km2 / 0.001% match, and the constituents intersect in zero area. "
        "Created so 23 Mitchell rows labelled `papua new guinea` for 1922-1940 stop landing on "
        "TNGU-1920-1949, New Guinea alone, which silently dropped Papua's 224,148 km2.",
    ),
    (
        "FID-1887-1954",
        "French Indochina",
        build_fid_1887_1954,
        "CShapes 2.0 union of Cambodia (811), Laos (812), and Vietnam (815) at 1920 "
        "(735,872 km2 vs IIA 1933/38 stated 740,400 km2, -0.61%; eliminates 6,950 km2 of "
        "Cliopatria cross-source border slivers vs CHN/THA and aligns KHM/LAO/VNM containment "
        "to 99.98-100.0%; issue #143).",
    ),
    (
        "HUN-1940-1944",
        "Hungary (1940-1944)",
        build_hun_1940_1944,
        "CShapes gwcode 310 at 1939 (108,785 km2, post-First Vienna Award) union the "
        "eight-county Northern Transylvania proxy (43,685). REPLACES the recipe the page "
        "declared, which added Romania's EASTERN losses instead -- Bessarabia and Southern "
        "Dobruja, ceded to the USSR and Bulgaria, on the wrong side of the country "
        "(issue 106). Understates the ~172,277 km2 peak because the 1941 Backa and Baranya "
        "strips cannot be isolated from CShapes or GADM.",
    ),
    (
        "ROU-1940-1947",
        "Romania (1940-1947)",
        build_rou_1940_1947,
        "CShapes gwcode 360 at 1941 (237,379 km2, post-war Romania) MINUS the same "
        "Northern Transylvania proxy. Its declared 194,000 km2 was unreachable from "
        "CShapes alone: no feature offers it, and the step it was bound to spans exactly "
        "{1940} while both neighbours also contain 1940, so no polygon_feature_year could "
        "select it (issues 100, 12).",
    ),
    (
        "GBM-1895-1946",
        "British Malaya (1895-1946)",
        build_gbm_1895_1946,
        "Union of CShapes 2.0 gwcodes 827 Straits Settlements (3,601 km2), 821 "
        "Federated Malay States (71,415) and 822 Unfederated Malay States (57,024) "
        "at 1930 = 132,040 km2, exactly the union total the page tabulates.",
    ),
    (
        "SYL-1944-1953",
        "Syria and Lebanon (combined statistical unit)",
        build_syl_1944_1953,
        "Union of CShapes 2.0 gwcodes 652 Syria (188,004 km2) and 660 Lebanon "
        "(10,209) at 1950 = 198,213 against 195,632 recorded (1.3%). Despite the "
        "prefix this is NOT Sylhet: it is the joint 'Syria and Lebanon' reporting "
        "unit the FAO 1952 yearbook uses.",
    ),

    (
        "AEF-1910-1960",
        "French Equatorial Africa (AEF)",
        build_aef_1910_1960,
        "Union of CShapes 2.0 gwcodes 481 Gabon (260,681 km2), 482 Ubangi-Shari "
        "(618,630), 483 Chad (1,271,888) and 484 Middle Congo (344,022) at 1950 = "
        "2,495,221 km2, matching the 2,495,219 the page records as the sum of its "
        "own constituent-territory table. The previous feature id, "
        "'cshapes-idx-366+370+375+382', gave shapefile ROW INDICES rather than "
        "gwcodes, which nothing could resolve; the page's table supplies both, and "
        "the gwcodes are what the builder uses.",
    ),

    (
        "BTL-1920-1957",
        "British Togoland (1920-1957)",
        build_btl_1920_1957,
        "CShapes 2.0 gwcode 452 at 1960 (239,046 km2, Ghana including the "
        "incorporated mandate) MINUS gwcode 452 at 1950 (212,416 km2, the Gold "
        "Coast alone) = 26,630 km2. That matches the figure this polity's page "
        "already recorded from the same computation, and sits 21% below the "
        "~33,771 km2 historical figure — a gap the page documents and attributes "
        "to CShapes generalisation, which is why the row is `assigned` on the "
        "geodesic value rather than the historical one.",
    ),
    (
        "GTO-1884-1920",
        "German Togoland (1884-1920)",
        build_gto_1884_1920,
        "Union of CShapes 2.0 gwcode 461 at 1930 (French Togoland mandate, 57,094 "
        "km2) and the BTL-1920-1957 difference above (British Togoland, 26,630) = "
        "83,724 km2, against the ~87,200 km2 usually published for the German "
        "colony (4% low). The two mandates ARE the partition of German Togoland, so "
        "re-joining them is the only composition available: CShapes' Togo coverage "
        "starts at the 1922 mandate step and no other source in the stack carries "
        "Deutsch-Togoland as a feature. Recorded `proxy`, not `assigned`, because "
        "the outline is the 1922 mandate boundary pair rather than the 1884-1914 "
        "colonial boundary.",
    ),
    (
        "TTPI-1947-1994",
        "Trust Territory of the Pacific Islands (1947-1994)",
        build_ttpi_1947_1994,
        "Union of GADM 4.1 adm0 FSM, MHL, MNP and PLW = ~2,063 km2 against the "
        "~1,791 km2 the page records; GADM's coastlines include reef and lagoon "
        "area that land-area figures exclude, which is why the row is `proxy` "
        "rather than `assigned`. Guam is excluded deliberately: a US possession "
        "from 1898, never part of the Trust Territory.",
    ),

    (
        "IRL-1800-1921",
        "Ireland (all-island, 1800-1921)",
        build_irl_1800_1921,
        "Union of GADM 4.1 adm0 IRL (26 counties, 70,266 km2) and adm1 "
        "GBR.2_1 Northern Ireland (14,167 km2) = 84,433 km2, matching the "
        "~84,421 km2 all-island figure. Used because no historical source in "
        "the priority stack carries pre-partition Ireland as one feature: "
        "CShapes gwcode 205 starts in 1921 at 26 counties and gwcode 200 "
        "fuses Great Britain with all Ireland. Modern coastline is a sound "
        "proxy; the only internal change is the 1921 partition, which this "
        "union reverses.",
    ),
    (
        "CHN-1932-1945",
        "China (excluding Manchukuo, 1932-1945)",
        build_chn_1932_1945,
        "CShapes 2.0 gwcode 710 (1921-1945 feature) MINUS the constructed "
        "MAN-1932-1945 Manchukuo polygon. The CShapes feature still includes "
        "Manchuria, so subtracting Manchukuo is what prevents this row and "
        "MAN-1932-1945 from double-counting the three northeastern provinces.",
    ),
    (
        "DEU-1945-1949",
        "Allied-occupied Germany",
        build_deu_1945_1949,
        "Union of CShapes 2.0 gwcode 260 (West Germany / Trizone) and "
        "gwcode 265 (Soviet zone / GDR) for 1945-1949. CShapes records "
        "the two zones as separate features; the WHEP row refers to the "
        "combined Allied-occupied territory.",
    ),
    (
        "DEU-1949-1990",
        "Germany (divided, 1949-1990)",
        build_deu_1949_1990,
        "Union of CShapes 2.0 gwcode 260 (FRG / West Germany) and gwcode "
        "265 (GDR / East Germany) for 1949-1990. The companion rows "
        "F77-1949-1990 and F78-1949-1990 carry the two halves separately "
        "for datasets that distinguish them; this combined row holds "
        "data reported under a single undifferentiated 'Germany' label.",
    ),
    (
        "JPN-1895-1945",
        "Japanese Empire",
        build_jpn_1895_1945,
        "Union of CShapes 2.0 features: Japan metropole (740), "
        "Taiwan (713, 1895-1945), the combined Korean peninsula using "
        "post-1945 North Korea (731) + South Korea (732) as a proxy for "
        "colonial-era Chōsen, and Southern Sakhalin / Karafuto (7351, "
        "1905-1945; issue 706). Excludes Manchukuo (MAN-1932-1945).",
    ),
    (
        "KOR-1800-1945",
        "Korea (to 1945)",
        build_kor_1800_1945,
        "Union of CShapes 2.0 gwcode 731 (North Korea) and 732 (South "
        "Korea) using the 1945-onward polygons as a proxy for the unified "
        "Korean peninsula under the Korean Empire (1800-1910) and Japanese "
        "colonial rule (1910-1945). The peninsula's boundaries were "
        "effectively unchanged across this whole period.",
    ),
    (
        "MAN-1932-1945",
        "Manchukuo (1932-1945)",
        build_man_1932_1945,
        "Union of GADM 4.1 Chinese provinces Heilongjiang (CHN.11_1), "
        "Jilin (CHN.17_1), and Liaoning (CHN.18_1) — a close approximation "
        "of the Japanese puppet state Manchukuo's territory. Historical "
        "Manchukuo also annexed Rehe/Jehol from Inner Mongolia (1933); "
        "the 3-province polygon captures ~90% of the state's area.",
    ),
    (
        "EGYSUD-1934-1956",
        "Egypt and Anglo-Egyptian Sudan",
        build_egysud_1934_1956,
        "Union of CShapes 2.0 Egypt (gwcode 651) and Sudan (gwcode 625). "
        "Composed-union row for FAO/IIA series reported under Egypt with "
        "Anglo-Egyptian Sudan folded in; the constituents EGY-1925-1967 and "
        "SUD-1934-1956 carry the two separately.",
    ),
    (
        "CODRU-1922-1960",
        "Belgian Congo and Ruanda-Urundi",
        build_codru_1922_1960,
        "Union of CShapes 2.0 Belgian Congo (gwcode 490) and Ruanda-Urundi "
        "(gwcode 515). Composed-union row for colonial returns combining the "
        "two; constituents COD-1910-1960 and RWB-1922-1962 carry them apart.",
    ),
    (
        "BLX-1921-1999",
        "Belgium-Luxembourg Economic Union",
        build_blx_1921_1999,
        "Union of CShapes 2.0 Belgium (gwcode 211) and Luxembourg (gwcode "
        "212). BLEU customs union (1921-1999); composed-union row for series "
        "reporting the two as one unit. Constituents BEL-1831-2025 and "
        "LUX-1839-2025 carry them apart.",
    ),
    (
        "MASG-1946-1963",
        "Malaya and Singapore",
        build_masg_1946_1963,
        "Union of CShapes 2.0 Malaya/Malaysia (gwcode 820) and Singapore "
        "(gwcode 830). Composed-union row for FAO series reporting the "
        "Federation of Malaya figure as including Singapore (1949-1960); "
        "constituents MYS-1946-1957/MYS-1957-1963 and SGP-1946-1963 carry "
        "them apart.",
    ),
    (
        "AOF-1895-1960",
        "French West Africa (AOF)",
        build_aof_1895_1960,
        "Union of CShapes 2.0 constituent colonies at vintage 1938 (gwcodes "
        "432, 433, 434, 435, 436, 437, 438). CShapes drops the federation "
        "aggregate (gwcode 430) after 1904; 1938 excludes Upper Volta "
        "(dissolved 1932-1947). See wiki/polities/aof-1895-1960.md.",
    ),
    (
        "CZE-1804-1918",
        "Czech Lands (Crownlands of Bohemia, 1804-1918)",
        build_cze_1804_1918,
        "Union of Histogis 1860 Habsburg crownlands Bohemia (id 7), Moravia "
        "(id 15), and Austrian Silesia (id 5). The only vector source with "
        "individual crownland polygons for this sub-imperial unit. See "
        "wiki/polities/cze-1804-1918.md.",
    ),
    (
        "ITS-1908-1960",
        "Italian Somaliland (1908-1960)",
        build_its_1908_1960,
        "CShapes 2.0 gwcode 520 (Somalia, 1960-2019, 636,242 km2) MINUS gwcode "
        "521 (British Somaliland, 1897-1960, 171,499 km2) = 464,743 km2. The "
        "only Somali feature in the sovereign-state distribution starts at the "
        "1960-07-01 union, so it covers BOTH Somalilands; subtracting the "
        "British protectorate recovers the Italian colony. Verified identical "
        "(symmetric difference 0.0 km2) to CShapes 2.0's own Italian "
        "Somaliland dependency feature (cowcode 5200, 1924-07-01 onward), "
        "which is absent from the registered source. Post-1924 (post-Jubaland) "
        "extent; overstates 1908-1924 by ~94,400 km2 — see "
        "wiki/polities/its-1908-1960.md.",
    ),
    (
        "AOI-1936-1941",
        "Italian East Africa (1936-1941)",
        build_aoi_1936_1941,
        "CShapes step 530/1907-1952 (Ethiopia without Eritrea, 1,127,556 km2) union "
        "531/1900-1941 (Eritrea, 120,897) union ITS-1908-1960 (Italian Somaliland, "
        "464,743) = 1,713,196 km2, the exact arithmetic sum because all three pairwise "
        "intersections are 0.000 km2. Against the page's declared 1,700,000 that is "
        "+0.78%, and against the 1,725,330 usually quoted for AOI, -0.70%. The recipe is "
        "the page's own oq-aoi-polygon-construction, unbuilt since the row was created "
        "while the row declared `constructed` — so it shipped with no geometry and "
        "received 10 layer-B rows with no territory (issue 155). The page's third id, "
        "cowcode 5200, is a DEPENDENCY feature absent from the registered "
        "sovereign-state distribution, which is why the Somali member comes from "
        "ITS-1908-1960's 520-minus-521 reconstruction — documented there as "
        "bit-identical to 5200.",
    ),
    (
        "TUR-1913-1914",
        "Turkiye (1913-1914)",
        build_tur_1913_1914,
        "CShapes 640's 1913-1914 step (1,784,488 km2) named by its bounds. The row previously "
        "used polygon_feature_year 1914, which resolves to the 1914-1918 step -- one that begins "
        "after the row ends -- publishing 1,705,971 against a declared 1,785,218 and making this "
        "row identical to TUR-1914-1918. No feature_year can name either 1913 step: both start in "
        "1913, so 1913 is an order-dependent tie. Issue 123.",
    ),
    (
        "POL-1919-1920",
        "Poland (1919-1920)",
        build_pol_1919_1920,
        "CShapes 290's 1919-1920 step (256,575 km2, gwsdate 1919-09-10, Treaty of Saint-Germain) "
        "named by its bounds. The row previously used polygon_feature_year 1919, which ties three "
        "candidates -- two of them starting in 1919 -- so shapefile row order picked the "
        "177,762 km2 post-Versailles step that the page rejects BY NAME for excluding Galicia: a "
        "live 44% shortfall, hidden from check A because polygon_area_km2 had been back-filled "
        "from the wrong geometry. No feature_year can name the wanted step (1919 is shared, 1920 "
        "resolves to the 1920-10-07 step, which begins after the row ends). Issue 100.",
    ),
    (
        "F206-2011-2025",
        "Sudan and South Sudan (combined reporting)",
        build_f206_2011_2025,
        "Union of CShapes 625 (Sudan) and 626 (South Sudan), the features the two members "
        "themselves bind, so the aggregate cannot drift from its parts: 2,486,805 km2 against "
        "SUD-1956-2011's 2,486,812, ratio 1.0000. Issue 139.",
    ),
    (
        "BWI-1833-1962",
        "British West Indies (colonial aggregate)",
        build_bwi_1833_1962,
        "Union of 11 GADM 4.1 adm0 territories as the page enumerates them: 32,912 km2 against "
        "34,766 declared (-5.3%, most of it the VGB/CYM/TCA the page excludes). JAM and TTO were "
        "fetched for this. Issues 3 and 155.",
    ),
    (
        "MMR-LWR-1852-1885",
        "British Lower Burma (1852-1885)",
        build_mmr_lwr_1852_1885,
        "Cliopatria 'Burma' @1850 (552,405 km2, before the Second Anglo-Burmese War) MINUS "
        "'Burma' @1855 (437,084 km2, Upper Burma after it) = 115,321 km2, within 0.6% of the "
        "page's declared 116,000. Replaces a GADM recipe that named Shan -- upper Burma, "
        "annexed 1885-87 -- in the slot its own table gives to Ayeyarwady. Issues 3 and 155.",
    ),
    (
        "BLI-1833-1960",
        "British Leeward Islands Colony",
        build_bli_1833_1960,
        "Union of GADM 4.1 adm0 Antigua and Barbuda, Saint Kitts and Nevis, Montserrat, "
        "Dominica and the British Virgin Islands: 1,727 km2 against 1,716 declared (0.6%). "
        "The recipe was already written in the page's polygon_feature_id with no builder to "
        "run it. Issues 3 and 155.",
    ),
    (
        "WIN-1833-1960",
        "British Windward Islands Colony",
        build_win_1833_1960,
        "Union of GADM 4.1 adm0 Grenada, Saint Lucia, Saint Vincent and Dominica: 2,126 km2 "
        "against FAO 1952's own 1950 group land-use total of 215.0 thousand ha = 2,150 km2 "
        "(1.1%). The composition is fixed by that measurement, not assumed -- the same table "
        "prints the three island sub-entries, which sum to 1,300 km2, and Dominica's 754 is "
        "the difference. The Leeward sibling BLI-1833-1960 existed and this one did not, so "
        "13 FAO rows had nowhere to route. Issue 18.",
    ),
    (
        "TRP-1943-1951",
        "British Military Administration of Tripolitania",
        build_trp_1943_1951,
        "Union of 9 GADM 4.1 adm1 shabiyat: Tripoli, Al Jifarah, Az Zawiyah, An Nuqat al "
        "Khams, Al Marqab, Misratah, Al Jabal al Gharbi, Nalut and Al Jufrah. 314,598 km2 "
        "against FAO 1952's 353,000 (-10.9%). Issue 156.",
    ),
    (
        "CYR-1949-1951",
        "Emirate of Cyrenaica",
        build_cyr_1949_1951,
        "Union of 8 GADM 4.1 adm1 shabiyat: Al Butnan, Darnah, Al Jabal al Akhdar, Al Marj, "
        "Benghazi, Al Wahat, Al Kufrah and Surt. 837,876 km2 against FAO 1952's 855,400 "
        "(-2.0%). Issue 156.",
    ),
    (
        "FEZ-1943-1951",
        "French Military Administration of Fezzan",
        build_fez_1943_1951,
        "Union of 5 GADM 4.1 adm1 shabiyat: Murzuq, Sabha, Wadi al Hayat, Wadi ash Shati' "
        "and Ghat. 463,596 km2 against FAO 1952's 551,100 (-15.9%), the largest deviation of "
        "the three and where GADM's Libya-wide 8.2% shortfall concentrates. Issue 156.",
    ),
    (
        "IND-1800-1886",
        "British India (to 1886)",
        build_ind_1800_1886,
        "Cliopatria 'British Raj' @1880 MINUS Ceylon (CShapes 780 @1948), Portuguese "
        "India and French India. The Cliopatria feature includes Ceylon, which was a "
        "separate Crown Colony from 1802 and never part of British India: 65,600 km2 "
        "claimed by both this row and LKA-1800-2025. Every CShapes-bound IND period "
        "correctly contains 0 km2 of Ceylon. Issue 84.",
    ),
    # The five CShapes-bound British India periods that end before the enclaves became Indian,
    # registered 2026-08-13 (issue 84). Each is the SAME CShapes 750 step the row was already
    # bound to, MINUS Portuguese India and French India -- 3,719 + 520 km2 that every one of them
    # claimed alongside PTIND-1816-1961 and FRIN-1816-1954. The cut itself leaves 0.00 km2 of
    # either enclave -- CShapes' India covers both GADM outlines completely -- but the PUBLISHED
    # polygons keep 13.6 and 47.2 km2, because write_gpkg() simplifies every boundary including
    # the new holes. 3,719 -> 13.6 and 520 -> 47.2, not to zero; see the helper's docstring.
    #
    # IND-1949-2025 IS DELIBERATELY ABSENT and keeps both enclaves. It spans 1949-2025, which
    # contains October 1954 (Pondicherry) and December 1961 (Goa): for part of that row the
    # enclaves really were Indian territory, so subtracting them for the whole span would trade
    # a 1949-1961 double claim for a 1961-2025 hole. Fixing it needs the row split at those
    # dates, and THAT SPLIT WAS CONSIDERED AND DECLINED on 2026-08-13 (issue 84): it renames the
    # modern-India polity code, which is referenced outside this repository (whep's
    # tests/testthat/test_build_cbs.R) and by two aliases that span the cut, for a 0.13%
    # correction -- while Sikkim, 6,988 km2 and wrong for 27 years, sits in the same CShapes step
    # untouched because no WHEP polity claims it. CShapes 750 has ONE step for 1949-2019 and it
    # encodes neither the 1961 nor the 1975 acquisition, so both halves of a split would need
    # constructed polygons and the later one would be the unchanged step. The 3,719 + 520 km2
    # overstatement is recorded on wiki/polities/ind-1949-2025.md and on both enclave pages.
    (
        "IND-1886-1893",
        "British India (1886-1893)",
        build_ind_1886_1893,
        "CShapes 750's 1886-1893 step MINUS Portuguese India and French India = 4,648,466 km2 "
        "from 4,652,712. The step's own span matches this row's exactly, so the only change is "
        "the enclaves.",
    ),
    (
        "IND-1893-1914",
        "India (1893-1914)",
        build_ind_1893_1914,
        "CShapes 750's 1899-1914 step MINUS the two enclaves = 4,815,549 km2 from 4,819,795. "
        "CShapes splits 1893-1914 into two steps of identical area; the row's existing binding "
        "to the later one is preserved.",
    ),
    (
        "IND-1914-1937",
        "India (1914-1937)",
        build_ind_1914_1937,
        "CShapes 750's 1914-1931 step MINUS the two enclaves = 4,890,210 km2 from 4,894,456. "
        "Named by its bounds because `polygon_feature_year: 1914` matches the 1899-1914 step "
        "too, and only exact-start preference separated them.",
    ),
    (
        "IND-1937-1947",
        "India (1937-1947)",
        build_ind_1937_1947,
        "CShapes 750's 1937-1947 step MINUS the two enclaves = 4,223,262 km2 from 4,227,508. "
        "Burma is already out of this step -- the 1937 separation is in CShapes, not in this "
        "recipe.",
    ),
    (
        "IND-1947-1949",
        "India (1947-1949)",
        build_ind_1947_1949,
        "CShapes 750's 1947-1949 step MINUS the two enclaves = 3,041,950 km2 from 3,046,196. "
        "The last period that ends before either annexation: 1949-01-04, five years before "
        "Pondicherry and twelve before Goa.",
    ),
    (
        "PTIND-1816-1961",
        "Portuguese India (Estado da India Portuguesa)",
        build_ptind_1816_1961,
        "Union of GADM 4.1 adm1 Goa IND.10_1 and Daman and Diu IND.9_1, which GADM "
        "carries as one feature. Components named by the page's polygon_method "
        "composed-union-goa-daman-diu; it had no polygon_feature_id, which is why "
        "an earlier pass read it as having no recipe. Excludes Dadra and Nagar "
        "Haveli, held until 1954 but not named by the page.",
    ),
    (
        "FRA-SSO-1860-2025",
        "Seine-et-Oise with suburban Seine",
        build_fra_sso_1860_2025,
        "Union of GADM 4.1 adm2 Yvelines, Essonne, Hauts-de-Seine, Seine-Saint-Denis, "
        "Val-de-Marne and Val-d'Oise = 6,035 km2 (ESRI:54034) against the panel unit FR104's "
        "constant landuse total of 6,036.57 (+0.03%). Paris and Seine-et-Marne excluded: with "
        "Paris the union is 6,140 (-1.7%), outside the -1.0..+0.1% band the panel's other French "
        "units show against their own GADM features.",
    ),
    (
        "ITA-ABM-1861-2025",
        "Abruzzi e Molise",
        build_ita_abm_1861_2025,
        "Union of GADM 4.1 adm1 Abruzzo ITA.1_1 and Molise ITA.12_1, the features the two "
        "member rows bind = 15,216 km2 against the panel unit ITF1's constant landuse total of "
        "15,234.96 (+0.12%).",
    ),
    (
        "ITA-PVA-1861-2025",
        "Piemonte with Valle d'Aosta",
        build_ita_pva_1861_2025,
        "Union of GADM 4.1 adm1 Piemonte ITA.13_1 and Valle d'Aosta ITA.19_1, the features the "
        "two member rows bind = 28,538 km2 against the panel unit ITC1's constant landuse total "
        "of 28,653.28 (+0.4%). Modern extent: the 1947 cessions to France are not added back.",
    ),
    (
        "USA-1800-1803",
        "United States (original)",
        build_usa_1800_1803,
        "CShapes gwcode 2's 1886-1959 step (the contiguous US, Great Lakes water included) MINUS all "
        "land west of the Mississippi, Florida, and Alabama/Mississippi south of 31 N = 2,322,628 km2 "
        "(EPSG:6933), 2,165,716 without the 156,912 km2 of US Great Lakes water. The 1783 Treaty of "
        "Paris line as fixed at 31 N by Pinckney's Treaty (1795): removed ground is GADM 4.1 state "
        "outlines, except inside Minnesota, where the line is the Natural Earth 10m Mississippi "
        "centreline closed due north from its source. Census (HSUS J 1-2) 1790-1800: 888,811 sq mi = "
        "2,302,010 km2 including the Red River basin (119,795 km2), which this row excludes as Hudson's "
        "Bay Company land until 1818; against the remainder -0.76%, of which -0.57% is CShapes' own "
        "offset for the contiguous US. Replaces Cliopatria's frontier-extent 1800 step (1,184,595).",
    ),
    (
        "USA-1803-1848",
        "United States (1803-1848)",
        build_usa_1803_1848,
        "CShapes gwcode 2's 1886-1959 step MINUS Texas and the Mexican north (the Adams-Onis side: "
        "Texas, CA, NV, UT, AZ, NM whole, and CO/WY/KS/OK south of the Arkansas west of 100 W or south "
        "of 42 N west of the Arkansas source) and MINUS Oregon Country (WA, OR, ID and the Pacific-slope "
        "counties of MT and WY) = 4,761,396 km2 (EPSG:6933), 4,604,484 without Great Lakes water, "
        "against the census 1820-1840 figure 1,788,006 sq mi = 4,630,914 km2 (-0.57%, exactly CShapes' "
        "offset). Removed pieces vs the census acquisitions: Texas+Mexican Cession+Gadsden 2,445,912 "
        "vs 2,457,381 (-0.47%); Oregon 738,247 vs 739,649 (-0.19%). The 1821-1845 configuration, "
        "standing for the whole row: overstates 1803-1821 (Florida, Red River basin), understates "
        "1845-1848 (Texas, Oregon). `proxy`. Replaces Cliopatria's 1815 step (1,586,289).",
    ),
    (
        "PAK-WP-1949-1971",
        "West Pakistan (1949-1971)",
        build_pak_wp_1949_1971,
        "CShapes 770's 1967-1971 step MINUS CShapes 771 (Bangladesh) = 876,534 km2 (ESRI:54034), "
        "identical to CShapes 770's post-1971 step. FAOSTAT area 165 Pakistan 1961-1970 reports "
        "this wing only; East Pakistan reports as area 16.",
    ),
    (
        "IDN-XTL-1976-2002",
        "Indonesia excluding East Timor (1976-2002)",
        build_idn_xtl_1976_2002,
        "CShapes 850's 1976-2002 step MINUS CShapes 860 (East Timor) = 1,877,244 km2 (ESRI:54034), "
        "0.9 km2 from CShapes 850's 2002 step. FAOSTAT area 101 Indonesia 1976-2001; East Timor "
        "reports as area 176 throughout.",
    ),
    (
        "ISR-RA-1967-2025",
        "Israeli national statistics area (1967-2025)",
        build_isr_ra_1967_2025,
        "CShapes 666's 1979-2019 step MINUS GADM 4.1 Palestine (West Bank, Gaza) = 21,898 km2 "
        "(ESRI:54034) against Israel CBS's 22,072 (-0.8%). Includes the Golan Heights (1,112 km2); "
        "excludes East Jerusalem (~70 km2), which GADM draws inside the West Bank. `proxy`.",
    ),
    (
        "CYP-RA-1975-2025",
        "Republic of Cyprus government-controlled area (1975-2025)",
        build_cyp_ra_1975_2025,
        "CShapes 352 (whole island) INTERSECTED with Cliopatria's 'Republic of Cyprus' 1976-2023 step = "
        "5,952 km2 (ESRI:54034) against 5,896 (island 9,251 less the ~3,355 km2 north), +1.0%. "
        "Outline from CShapes, ceasefire line from Cliopatria; the buffer zone and the Dhekelia "
        "base area are not separated. `proxy`.",
    ),
    (
        "SCG-XK-1999-2006",
        "Serbia and Montenegro excluding Kosovo (1999-2006)",
        build_scg_xk_1999_2006,
        "CShapes 345's 1992-2006 step MINUS CShapes 347 (Kosovo) = 91,193 km2 (ESRI:54034) against "
        "Serbia excluding Kosovo 77,474 plus Montenegro 13,812 = 91,286 (-0.1%).",
    ),
    (
        "SRB-XK-2006-2008",
        "Serbia excluding Kosovo (2006-2008)",
        build_srb_xk_2006_2008,
        "CShapes 340's 2006-2008 step MINUS CShapes 347 (Kosovo) = 77,183 km2 (ESRI:54034), "
        "identical to CShapes 340's 2008 step (SRB-2008-2025).",
    ),
    (
        "MAR-XESH-1975-2025",
        "Morocco excluding Western Sahara (1975-2025)",
        build_mar_xesh_1975_2025,
        "CShapes 600's 1958-1975 step MINUS GADM 4.1 Western Sahara (ESH) = 402,726 km2 geodesic "
        "against official 446,550 (-9.8%, inherited from CShapes 600). 100.00% inside both "
        "MAR-1975-1979 and MAR-1979-2025, 0.00 km2 overlap with ESH-1975-2025, and zero slivers "
        "south of 27.66N. FAOSTAT area 143 Morocco 1975-2024 (WP-P8, issue 143).",
    ),
    (
        "F215-1961-1964",
        "Tanganyika and Zanzibar (combined reporting)",
        build_f215_1961_1964,
        "CShapes 510's 1961-1964 step (Tanganyika) UNION CShapes 511's 1895-1963 step (Zanzibar) = "
        "941,361 km2 (ESRI:54034), equal to CShapes 510's post-1964 step. FAOSTAT area 215 "
        "1961-1963 reports both before the 1964 union.",
    ),
    (
        "SSM-1914-1945",
        "South Seas Islands under Japan (Nan'yo Gunto)",
        build_ssm_1914_1945,
        "Union of GADM 4.1 adm0 FSM, MHL, MNP and PLW = 2,063 km2 (ESRI:54034), the same members "
        "as TTPI-1947-1994: the Japanese mandate and the US trust territory held the same island "
        "groups. Guam excluded. `proxy`: modern coastlines include reef and lagoon area that land "
        "figures leave out. Receives the iia `japanese south pacific` totals filed under "
        "`micronesia (federated states of)` and Angaur's phosphate under `palau` (issue 687).",
    ),
    (
        "VNM-TON-1887-1945",
        "Tonkin (within French Indochina)",
        build_vnm_ton_1887_1945,
        "Union of the 25 GADM 4.1 adm1 provinces of Vietnam north of Thanh Hoa = 115,912 km2 "
        "(ESRI:54034); the Tonkin-Annam line is the Ninh Binh / Thanh Hoa boundary. `proxy` because "
        "the provinces are modern. Receives the iia `viet nam` series that are raw `french tonkin` "
        "(issue 687).",
    ),
    (
        "BFCM-1920-1960",
        "British and French Cameroons (combined reporting unit)",
        build_bfcm_1920_1960,
        "CShapes 471 (French Cameroun) UNION CShapes 472 (British Cameroons), both at 1930 = "
        "510,512 km2 (ESRI:54034), German Kamerun's pre-1911 extent (CShapes 470, 510,512) to the "
        "km2. Receives the iia `cameroon` series that are raw `british-french cameroon` (issue 687).",
    ),
    (
        "NGBC-1916-1960",
        "Nigeria and British Cameroons (combined reporting unit)",
        build_ngbc_1916_1960,
        "CShapes 475 (Nigeria) UNION CShapes 472 (British Cameroons), both at 1930 = 949,991 km2 "
        "(ESRI:54034). Receives Mitchell's `nigeria` series footnoted as including British "
        "Cameroons (issue 688).",
    ),
    (
        "SYL-1920-1944",
        "Syria and Lebanon (French Mandate, combined reporting unit)",
        build_syl_1920_1944,
        "CShapes 652 (Syria) UNION CShapes 660 (Lebanon), both at 1930 = 198,213 km2 (ESRI:54034), "
        "the same ground as SYL-1944-1953. Receives Mitchell's `syrian arab republic` series "
        "footnoted as including Lebanon (issue 688).",
    ),
    (
        "KRS-1945-1948",
        "Korea south of the 38th parallel (US Army Military Government)",
        build_krs_1945_1948,
        "CShapes 730 (Korea, 1910-1945 step) clipped to latitudes below 38 N: the US zone's own "
        "definition. CShapes 732 draws the 1953 armistice line from 1945, 5,644 km2 north and "
        "2,443 km2 south of the parallel on the wrong side. Receives Mitchell's `korea` and "
        "`south korea` 1945-1947, footnoted South Korea only (issue 688).",
    ),
    (
        "CHL-OTR-1976-2025",
        "Chile: other regions (Arica y Parinacota, Tarapaca, Antofagasta, Atacama, Aysen, Magallanes)",
        build_chl_otr_1976_2025,
        "Union of GADM 4.1 adm1 CHL.4_1, CHL.15_1, CHL.2_1, CHL.5_1, CHL.1_1, CHL.11_1: the six "
        "regions the LatAm subnational panel does not name. Receives the panel's `Otras Regiones` "
        "(CHL-RESID), a fixed complement of the nine named units in every cell.",
    ),
    (
        "KORP-1948-1953",
        "Korea (whole peninsula, North and South)",
        build_korp_1948_1953,
        "CShapes 731 (DPRK) UNION CShapes 732 (ROK), both at 1950 = 219,398 km2 (ESRI:54034). "
        "Receives FAO 1952's `Korea` 1949-1951, the divided peninsula as one unit.",
    ),
    (
        "FNA-1912-1956",
        "French North Africa (Algeria, French Morocco, Tunisia)",
        build_fna_1912_1956,
        "CShapes 615 (Algeria) UNION 600 (French Morocco, the 1912-1956 step without the Spanish "
        "zone and Tangier) UNION 616 (Tunisia), all at 1930. Receives FAO 1952's `French North "
        "Africa` fertilizer totals.",
    ),
    (
        "GBR-GB-1800-2025",
        "Great Britain (England, Scotland and Wales)",
        build_gbr_gb_1800_2025,
        "Union of GADM 4.1 adm1 GBR.1_1 (England), GBR.3_1 (Scotland), GBR.4_1 (Wales): the United "
        "Kingdom without Northern Ireland. Receives FAO 1952's `United Kingdom Great Britain`.",
    ),
    (
        "GEI-1916-1976",
        "Gilbert and Ellice Islands Colony",
        build_gei_1916_1976,
        "Union of GADM 4.1 adm0 KIR and TUV = 1,054 km2 (ESRI:54034); FAO 1952 states 970. "
        "Receives FAO 1952's `Gilbert and Ellice Islands` labels.",
    ),
    (
        "NZI-1926-1965",
        "New Zealand island territories (Cook Islands, Niue, Tokelau)",
        build_nzi_1926_1965,
        "Union of GADM 4.1 adm0 COK, NIU and TKL = 566 km2 (ESRI:54034); FAO 1952 states 530. "
        "Receives FAO 1952's `Cook Niue and Tokelau Islands`.",
    ),
    (
        "CHI-1800-2025",
        "Channel Islands (Bailiwicks of Jersey and Guernsey)",
        build_chi_1800_2025,
        "Union of GADM 4.1 adm0 JEY and GGY = 214 km2 (ESRI:54034); FAO 1952 states 190. Crown "
        "dependencies outside CShapes' United Kingdom. Receives `United Kingdom Channel Islands`.",
    ),
    (
        "KER-1887-2025",
        "Kermadec Islands (New Zealand)",
        build_ker_1887_2025,
        "GADM 4.1 adm1 NZL.10_1 (Northern Islands) kept inside 179.5-177.5 W, 31.7-29.0 S, which "
        "drops the Three Kings Islands. Outside CShapes' New Zealand. Receives `New Zealand "
        "Kermadec Islands`.",
    ),
    (
        "PRT-AZM-1800-2025",
        "Azores and Madeira (Portuguese Atlantic islands)",
        build_prt_azm_1800_2025,
        "Union of GADM 4.1 adm1 PRT.2_1 (Azores) and PRT.13_1 (Madeira) = 3,122 km2 (ESRI:54034); "
        "FAO 1952 states 3,100. Receives `Portugal Azores and Madeira`.",
    ),
    (
        "CHN-P22-1939-1953",
        "China proper (the 22 provinces)",
        build_chn_p22_1939_1953,
        "25 GADM 4.1 CHN adm1 units, minus the adm2 prefectures Garze, Ya'an, Liangshan and "
        "Panzhihua (Sikang) and Chengde (Jehol), plus the Inner Mongolian adm2 units that were "
        "Chahar, Suiyuan and Ningxia's Alxa. About 5.11 million km2 against FAO 1952's stated "
        "5,071,820. Receives `China 22 provinces` (issue 449).",
    ),
    (
        "TNG-1912-1956",
        "Tangier Zone (International Zone from 1925)",
        build_tng_1912_1956,
        "Cliopatria 'Tangier International Zone' (1912-1955 step) UNION GADM 4.1 MAR communes Tanger, "
        "Charf and Bni Makada, clipped to GADM Morocco = about 323 km2 (ESRI:54034) against the 382 "
        "usually quoted. `proxy`. Receives FAO 1952's `Tangier`.",
    ),
    (
        "SMO-1912-1956",
        "Spanish Morocco (1912-1956)",
        build_smo_1912_1956,
        "CShapes 602 (1912-1956) MINUS the Tangier Zone (TNG-1912-1956) and the sea in its bounding "
        "box = 52,576 km2 (ESRI:54034), 329 less than CShapes, which draws the zone inside the "
        "protectorate that the 1912 convention excluded it from.",
    ),
    (
        "ADC-1937-1967",
        "Aden Colony (State of Aden from 1963)",
        build_adc_1937_1967,
        "Union of GADM 4.1 YEM adm2 Crater, Tawahi, Al Mualla (with Perim), Khormaksar, Sheikh Othman "
        "and Al Mansura, Al Buraiqeh south of 12.78 N (Little Aden), and GADM 4.1 OMN Al Halaniyat "
        "Islands (Kuria Muria) = about 296 km2 (ESRI:54034). Receives FAO 1952's `Aden Colony` labels.",
    ),
    (
        "ADE-1839-1967",
        "Aden Protectorate (1839-1967)",
        build_ade_1839_1967,
        "CShapes 680 (South Yemen, 1967-1990) MINUS Aden Colony's mainland (ADC-1937-1967) and the sea "
        "in Aden's bay = 286,906 km2 (ESRI:54034). `proxy`: the successor state's outline.",
    ),
    (
        "ITAEG-1912-1947",
        "Italian Islands of the Aegean (Dodecanese)",
        build_itaeg_1912_1947,
        "Union of the fifteen GADM 4.1 GRC adm3 municipalities of the Dodecanese = 2,767 km2 "
        "(ESRI:54034) against the usual 2,714. Receives FAO 1952's `Dodecanese` and IIA's Italian "
        "Aegean rows.",
    ),
    (
        "GRC-1913-1919",
        "Greece (1913-1919)",
        build_grc_1913_1919,
        "CShapes 350's 1913-1919 step MINUS the Dodecanese widened by 3 km = 119,369 km2 (ESRI:54034), "
        "2,328 less than CShapes, which draws the Italian-held islands as Greek.",
    ),
    (
        "GRC-1919-1947",
        "Greece (1919-1947)",
        build_grc_1919_1947,
        "CShapes 350's 1919-2019 step MINUS the Dodecanese widened by 3 km = 127,585 km2 (ESRI:54034); "
        "the islands were Italian until the 1947 Treaty of Paris.",
    ),
    (
        "AUH-1800-1859",
        "Austrian Empire (to 1859)",
        build_auh_1800_1859,
        "Cliopatria 'Austrian Empire' (1820-1827 step) MINUS GADM 4.1 Toscana, Emilia-Romagna, "
        "Piemonte, Umbria, Lazio and Marche (widened 20 km, the bordering Austrian regions cut back out) "
        "= 666,434 km2 (ESRI:54034), 25,307 less than Cliopatria, which draws Tuscany as Austrian.",
    ),
    (
        "CHL-BINB-1976-2025",
        "Biobio and Nuble (Biobio region before the 2018 split)",
        build_chl_binb_1976_2025,
        "Union of GADM 4.1 adm1 CHL.6_1 (Biobio) and CHL.13_1 (Nuble), the features of CHL-BI-1976-2025 "
        "and CHL-NB-2018-2025. Receives the LatAm panel's CHL-BI crop rows (area, production, yield), "
        "which are Biobio + Nuble in every year; its landuse and livestock stay on CHL-BI-1976-2025.",
    ),
    (
        "CHL-LLLR-1976-2025",
        "Los Lagos and Los Rios (Los Lagos region before the 2007 split)",
        build_chl_lllr_1976_2025,
        "Union of GADM 4.1 adm1 CHL.9_1 (Los Lagos) and CHL.10_1 (Los Rios), the features of "
        "CHL-LL-1976-2025 and CHL-LR-2007-2025. Receives the LatAm panel's CHL-LL crop rows (area, "
        "production, yield), which are Los Lagos + Los Rios in every year; its landuse and livestock "
        "stay on CHL-LL-1976-2025.",
    ),
    (
        "GBR-EW-1800-2025",
        "England and Wales",
        build_gbr_ew_1800_2025,
        "Union of GADM 4.1 adm1 GBR.1_1 (England) and GBR.4_1 (Wales): Great Britain without Scotland. "
        "whep-normalize 'united kingdom: england, wales'.",
    ),
    (
        "PRT-CON-1800-2025",
        "Mainland Portugal",
        build_prt_con_1800_2025,
        "Union of the 18 GADM 4.1 adm1 districts of Portugal (every PRT adm1 feature but the Azores and "
        "Madeira). whep-normalize 'portugal: mainland'.",
    ),
    (
        "ESP-CE-1800-2025",
        "Ceuta",
        build_esp_ce_1800_2025,
        "The Ceuta parts of GADM 4.1 adm1 ESP.7_1 ('Ceuta y Melilla'). whep-normalize 'spain: ceuta'.",
    ),
    (
        "ESP-ML-1800-2025",
        "Melilla",
        build_esp_ml_1800_2025,
        "The Melilla parts of GADM 4.1 adm1 ESP.7_1 ('Ceuta y Melilla'). whep-normalize 'spain: melilla'.",
    ),
    (
        "IDN-JAV-1800-1949",
        "Java",
        build_idn_jav_1800_1949,
        "Java island: GADM 4.1 adm1 Banten, Jakarta Raya, Jawa Barat, Jawa Tengah, Yogyakarta and Jawa Timur less the four Madura regencies (adm2). whep-normalize 'dutch java'.",
    ),
    (
        "IDN-MAD-1800-1949",
        "Madura",
        build_idn_mad_1800_1949,
        "Madura: GADM 4.1 adm2 Bangkalan, Sampang, Pamekasan, Sumenep. whep-normalize 'dutch madura'.",
    ),
    (
        "IDN-SUM-1800-1949",
        "Sumatra",
        build_idn_sum_1800_1949,
        "Sumatra: eight GADM 4.1 adm1 provinces on the island (Riau Islands and Bangka-Belitung excluded). whep-normalize 'dutch sumatra'.",
    ),
    (
        "IDN-LOM-1800-1949",
        "Lombok",
        build_idn_lom_1800_1949,
        "Lombok: GADM 4.1 adm2 Lombok Barat, Tengah, Timur, Utara and Mataram. whep-normalize 'dutch lombok'.",
    ),
    (
        "IDN-OUT-1800-1949",
        "Outer Provinces of the Dutch East Indies",
        build_idn_out_1800_1949,
        "Indonesia outside Java and Madura: every GADM 4.1 adm1 province but the six on Java. whep-normalize 'dutch east indies: other islands'.",
    ),
    (
        "SJM-1930-2025",
        "Svalbard and Jan Mayen (combined reporting unit)",
        build_sjm_1930_2025,
        "Union of GADM 4.1 adm1 SJM.2_1 (Svalbard) and SJM.1_1 (Jan Mayen). whep-normalize 'norway: svalbard and jan mayen'.",
    ),
    (
        "USA-FLLA-1845-2025",
        "Louisiana and Florida (combined reporting unit)",
        build_usa_flla_1845_2025,
        "Union of GADM 4.1 adm1 USA.19_1 (Louisiana) and USA.10_1 (Florida). whep-normalize 'united states: florida, louisiana'.",
    ),    (
        "MYS-JHR-1909-1946",
        "Johor",
        lambda code="MYS-JHR-1909-1946": _mys_state(code),
        "GADM 4.1 MYS adm1 Johor (per-country file, FETCH_ONLY). Harmonize audit 'british johor'.",
    ),
    (
        "MYS-KDH-1909-1946",
        "Kedah",
        lambda code="MYS-KDH-1909-1946": _mys_state(code),
        "GADM 4.1 MYS adm1 Kedah (per-country file, FETCH_ONLY). Harmonize audit 'british kedah'.",
    ),
    (
        "MYS-KTN-1909-1946",
        "Kelantan",
        lambda code="MYS-KTN-1909-1946": _mys_state(code),
        "GADM 4.1 MYS adm1 Kelantan (per-country file, FETCH_ONLY). Harmonize audit 'british kelantan'.",
    ),
    (
        "MYS-PLS-1909-1946",
        "Perlis",
        lambda code="MYS-PLS-1909-1946": _mys_state(code),
        "GADM 4.1 MYS adm1 Perlis (per-country file, FETCH_ONLY). Harmonize audit 'british perlis'.",
    ),
    (
        "MYS-TRG-1909-1946",
        "Terengganu",
        lambda code="MYS-TRG-1909-1946": _mys_state(code),
        "GADM 4.1 MYS adm1 Terengganu (per-country file, FETCH_ONLY). Harmonize audit 'british terengganu'.",
    ),
    (
        "MYS-PRK-1909-1946",
        "Perak",
        lambda code="MYS-PRK-1909-1946": _mys_state(code),
        "GADM 4.1 MYS adm1 Perak (per-country file, FETCH_ONLY). Harmonize audit 'british perak'.",
    ),
    (
        "MYS-SGR-1909-1946",
        "Selangor",
        lambda code="MYS-SGR-1909-1946": _mys_state(code),
        "GADM 4.1 MYS adm1 Selangor (per-country file, FETCH_ONLY). Harmonize audit 'british selangor'.",
    ),
    (
        "MYS-NSN-1909-1946",
        "Negeri Sembilan",
        lambda code="MYS-NSN-1909-1946": _mys_state(code),
        "GADM 4.1 MYS adm1 Negeri Sembilan (per-country file, FETCH_ONLY). Harmonize audit 'british negeri sembilan'.",
    ),
    (
        "MYS-PHG-1909-1946",
        "Pahang",
        lambda code="MYS-PHG-1909-1946": _mys_state(code),
        "GADM 4.1 MYS adm1 Pahang (per-country file, FETCH_ONLY). Harmonize audit 'british pahang'.",
    ),
    (
        "MYS-PNG-1826-1946",
        "Penang",
        lambda code="MYS-PNG-1826-1946": _mys_state(code),
        "GADM 4.1 MYS adm1 Penang (per-country file, FETCH_ONLY). Harmonize audit 'british penang'.",
    ),
    (
        "MYS-MLK-1826-1946",
        "Malacca",
        lambda code="MYS-MLK-1826-1946": _mys_state(code),
        "GADM 4.1 MYS adm1 Malacca (per-country file, FETCH_ONLY). Harmonize audit 'british malacca'.",
    ),
    (
        "MYS-LBN-1907-1946",
        "Labuan",
        lambda code="MYS-LBN-1907-1946": _mys_state(code),
        "GADM 4.1 MYS adm1 Labuan (per-country file, FETCH_ONLY). Harmonize audit 'british labuan'.",
    ),
    (
        "COD-LEO-1933-1962",
        "Leopoldville Province",
        build_cod_leo_1933_1962,
        "Union of GADM 4.1 COD adm1 Kinshasa, Kongo-Central, Kwango, Kwilu, Mai-Ndombe. Harmonize audit 'belgian congo: leopoldville'.",
    ),
    (
        "KWA-1905-1945",
        "Kwantung Leased Territory",
        build_kwa_1905_1945,
        "GADM 4.1 CHN adm3 Dalian, Lushunkou, Jinzhou, Changhai plus Wafangdian and Xinjin south of 39.45 N. whep-normalize 'japanese kwantung'.",
    ),
    (
        "IDN-JVM-1800-1949",
        "Java and Madura (Dutch East Indies)",
        build_idn_jvm_1800_1949,
        "Union of the IDN-JAV-1800-1949 and IDN-MAD-1800-1949 recipes. Harmonize audit 'dutch java; dutch madura'.",
    ),
    (
        "IDN-BLB-1800-1949",
        "Bali and Lombok (Dutch East Indies)",
        build_idn_blb_1800_1949,
        "Union of GADM 4.1 adm1 IDN.2_1 (Bali) and the IDN-LOM-1800-1949 recipe. Harmonize audit 'dutch bali; dutch lombok'.",
    ),
    (
        "GEI-1892-1916",
        "Gilbert and Ellice Islands Protectorate",
        build_gei_1892_1916,
        "GADM 4.1 adm0 KIR parts inside 169-178 E (Gilberts, Banaba) plus adm0 TUV. whep-normalize 'british gilbert and ellice islands'.",
    ),
    (
        "CZE-CL-1938-1945",
        "Czech lands after Munich / Protectorate of Bohemia and Moravia",
        build_cze_cl_1938_1945,
        "CShapes 2.0 316 (1993) intersected with CShapes 315's 1938-1945 step. whep-normalize 'czechoslovakia: bohemia, moravia, silesia' 1939-1944.",
    ),
    (
        "CHT-1949-1950",
        "China and Taiwan (combined reporting unit, 1949)",
        build_cht_1949_1950,
        "Union of CShapes 2.0 710 (1949 step) and 713 (1949). Harmonize audit 'china; taiwan' 1949.",
    ),
    (
        "CHT-1950-2025",
        "China and Taiwan (combined reporting unit)",
        build_cht_1950_2025,
        "Union of CShapes 2.0 710 (1950 step) and 713 (1949). Harmonize audit 'china; taiwan' 1950-1954.",
    ),
    (
        "FIN-1917-1920",
        "Finland (1917-1920)",
        build_fin_1917_1920,
        "CShapes 2.0 375 1917-1940 step minus Petsamo (that step minus the 1940-2019 step, north of 68 N). Issue 686.",
    ),
    (
        "FIN-1940-1944",
        "Finland (1940-1944)",
        build_fin_1940_1944,
        "CShapes 2.0 375 1940-2019 step plus Petsamo (the 1917-1940 step minus the 1940-2019 step, north of 68 N). Issue 686.",
    ),
    (
        "LTU-1918-1923",
        "Lithuania (1918-1923)",
        build_ltu_1918_1923,
        "CShapes 2.0 368 1922-1939 step minus the Klaipeda Territory (Cliopatria Kingdom of Lithuania 1924 minus 1920, swept south to the Neman). Issue 686.",
    ),
    (
        "ITA-1919-1947",
        "Italy (1919-1947)",
        build_ita_1919_1947,
        "CShapes 2.0 325 1919-2019 step plus the HistoGIS 1860 Austrian Littoral without Krk plus GADM 4.1 communes Tende and La Brigue. Issue 686.",
    ),
    (
        "CHN-1800-1860",
        "China (to 1860)",
        build_chn_1800_1860,
        "CShapes 2.0 710 1886 step plus Outer Manchuria (CShapes 365 1886 step intersected with Cliopatria Qing Dynasty 1857, east of 119 E). Issue 686.",
    ),
    (
        "HKG-1842-1860",
        "Hong Kong (Hong Kong Island, 1842-1860)",
        build_hkg_1842_1860,
        "GADM 4.1 HKG districts Central and Western, Wan Chai, Eastern, Southern, north of 22.19 N. Issue 686.",
    ),
    (
        "HKG-1860-1898",
        "Hong Kong (with Kowloon, 1860-1898)",
        build_hkg_1860_1898,
        "HKG-1842-1860 plus GADM 4.1 Yau Tsim Mong, Sham Shui Po and Kowloon City south of Boundary Street (22.3245 N). Issue 686.",
    ),
    (
        "FRA-83-1790-1860",
        "Var (departement, before 1860)",
        build_fra_83_1790_1860,
        "GADM 4.1 FRA adm2 Var plus adm3 arrondissement of Grasse. Issue 686.",
    ),
    (
        "GKMT-1884-1912",
        "German Kamerun and Togoland (combined reporting unit, 1884-1912)",
        build_gkmt_1884_1912,
        "CShapes 2.0 gwcode 470 (1901-1912 pre-Agadir Kamerun) union GTO-1884-1920 (German Togoland). Issue 688.",
    ),
    (
        "GKMT-1912-1916",
        "German Kamerun and Togoland (combined reporting unit, 1912-1916)",
        build_gkmt_1912_1916,
        "CShapes 2.0 gwcode 470 (1912-1916 post-Agadir Kamerun incl. Neukamerun) union GTO-1884-1920 (German Togoland). Issue 688.",
    ),
    (
        "GKMT-1916-1917",
        "Occupied Kamerun and Togoland (combined reporting unit, 1916-1917)",
        build_gkmt_1916_1917,
        "CShapes 2.0 gwcode 471 (1919-1922) union 472 (1919-1922) union GTO-1884-1920 (Altkamerun ex-Neukamerun plus Togoland). Issue 688.",
    ),
    (
        "MMR-LWR-1885-1890",
        "Lower Burma (1885-1890)",
        build_mmr_lwr_1885_1890,
        "CShapes 2.0 775 (Myanmar 1948-2005) minus Cliopatria Burma @1865 minus GADM 4.1 MMR.5_1 (Kayah), Lower Burma parts: Arakan, Pegu, Irrawaddy, and Tenasserim Divisions (~223k km2 vs 1881 Census 87,220 sq mi = 225,899 km2, -1.3%). Issues 688, 143.",
    ),
    (
        "RPM-1934-1952",
        "Ryukyus, Palau, and Northern Mariana Islands (combined reporting unit)",
        build_rpm_1934_1952,
        "GADM 4.1 adm1 Okinawa Prefecture (JPN.32_1) unioned with adm0 Palau (PLW) and Northern Mariana Islands (MNP); excludes Guam. Issue 684.",
    ),
    # whep-normalize batch 2 (issue #706, 2026-12-13)
    (
        "AUS-XVIC-1901-2025",
        "Australia (excluding Victoria)",
        build_aus_xvic_1901_2025,
        "GADM 4.1 AUS ADM1 excluding Victoria (AUS.10_1). whep-normalize 'australia (excl victoria)' (issue #706).",
    ),
    (
        "CHNT-1947-1949",
        "China (including Tibet, 1947-1949)",
        build_chnt_1947_1949,
        "CShapes 2.0 710 (1947-1949) union 711 (Tibet, 1914-1950). whep-normalize qualified China 1947 (issue #706).",
    ),
    (
        "KEUG-1907-1924",
        "Kenya and Uganda (1907-1924)",
        build_keug_1907_1924,
        "CShapes 2.0 501 (1920-1924) union 500 (1914-1926). whep-normalize 'british east africa; british uganda' and 'british kenya; british uganda' (issue #706).",
    ),
    (
        "KEUG-1924-1962",
        "Kenya and Uganda (1924-1962)",
        build_keug_1924_1962,
        "CShapes 2.0 501 (1926-1963) union 500 (1926-1962), post-Jubaland cession. whep-normalize 'british kenya; british uganda' (issue #706).",
    ),
    (
        "EGYSYR-1925-1961",
        "Egypt and Syria (combined reporting unit / UAR)",
        build_egysyr_1925_1961,
        "CShapes 2.0 651 (1925-1967) union 652 (1946-1967). whep-normalize 'egypt; syria' and 'egypt; french syria' (issue #706).",
    ),
    (
        "TCAC-1921-1941",
        "Transcaucasia (Transcaucasian SFSR / republics)",
        build_tcac_1921_1941,
        "CShapes 2.0 371 (Armenia), 372 (Georgia), 373 (Azerbaijan) union. whep-normalize 'ussr: transcaucasia' (issue #706).",
    ),
    (
        "KRN-1945-1948",
        "Korea North of 38th Parallel (Soviet Zone / Japanese North Korea)",
        build_krn_1945_1948,
        "CShapes 2.0 730 (1930) clipped north of 38 N. whep-normalize 'korea north' 1946-1947 and 'japanese korea: north' (issue #706).",
    ),
    (
        "HIM4-1913-2025",
        "Bhutan, Tibet, Nepal, and Sikkim (combined reporting unit)",
        build_him4_1913_2025,
        "CShapes 2.0 760 (Bhutan) union GADM CHN.29_1 (Tibet) union CShapes 2.0 790 (Nepal) union GADM IND.30_1 (Sikkim). whep-normalize (issues #706, #143).",
    ),
    (
        "TCDCAF-1906-1912",
        "French Chad and Ubangi-Shari (1906-1912)",
        build_tcdcaf_1906_1912,
        "CShapes 2.0 483 (1900-1912) union 482 (1906-1912). whep-normalize 'french chad; french ubangi shari' (issue #706).",
    ),
    (
        "TCDCAF-1912-1919",
        "French Chad and Ubangi-Shari (1912-1919)",
        build_tcdcaf_1912_1919,
        "CShapes 2.0 483 (1912-1919) union 482 (1912-1919), post-Neukamerun. whep-normalize 'french chad; french ubangi shari' (issue #706).",
    ),
    (
        "TCDCAF-1919-1960",
        "French Chad and Ubangi-Shari (1919-1960)",
        build_tcdcaf_1919_1960,
        "CShapes 2.0 483 (1920-1960) union 482 (1919-1960). whep-normalize 'french chad; french ubangi shari' (issue #706).",
    ),
    (
        "GABCOG-1912-1919",
        "French Gabon and Middle Congo (1912-1919)",
        build_gabcog_1912_1919,
        "CShapes 2.0 481 (1912-1919) union 484 (1912-1919). whep-normalize 'french gabon; french middle congo' (issue #706).",
    ),
    (
        "GABCOG-1919-1960",
        "French Gabon and Middle Congo (1919-1960)",
        build_gabcog_1919_1960,
        "CShapes 2.0 481 (1919-1960) union 484 (1919-1960). whep-normalize 'french gabon; french middle congo' (issue #706).",
    ),
    (
        "AEFXG-1919-1960",
        "French Equatorial Africa (excluding Gabon, 1919-1960)",
        build_aefxg_1919_1960,
        "CShapes 2.0 483 (1920-1960) union 484 (1919-1960) union 482 (1919-1960). whep-normalize 'french chad; french middle congo; french ubangi shari' (issue #706).",
    ),
    (
        "INDPAK-1947-1949",
        "India and Pakistan (combined reporting unit, 1947-1949)",
        build_indpak_1947_1949,
        "IND-1947-1949 union CShapes 2.0 770 (1947-1949). whep-normalize 'british india; british pakistan' 1947 and 'india; pakistan' 1948 (issue #706).",
    ),
    (
        "INDPAK-1949-1971",
        "India and Pakistan (combined reporting unit, 1949-1971)",
        build_indpak_1949_1971,
        "CShapes 2.0 750 (1949-2019) union 770 (1949-1959). whep-normalize 'india; pakistan' 1949-1950 (issue #706).",
    ),
    (
        "UKCD-1800-2025",
        "British Crown Dependencies (Guernsey, Jersey, Isle of Man)",
        build_ukcd_1800_2025,
        "GADM 4.1 ADM0 GGY union JEY union IMN. whep-normalize 'british guernsey; british isle of man; british jersey' (issue #706).",
    ),
    (
        "CANUSA-1886-1949",
        "Canada and the United States (1886-1949)",
        build_canusa_1886_1949,
        "CShapes 2.0 20 (1886-1948) union 2 (1959). whep-normalize 'canada; united states' 1909-1925 (issue #706).",
    ),
    (
        "MDGCOM-1886-1960",
        "French Madagascar and Comoros (1886-1960)",
        build_mdgcom_1886_1960,
        "CShapes 2.0 580 (1912-1946) union 581 (1946-1975). whep-normalize 'french comoros; french madagascar' (issue #706).",
    ),
    (
        "RHOD-1911-1953",
        "Northern and Southern Rhodesia (combined reporting unit, 1911-1953)",
        build_rhod_1911_1953,
        "CShapes 2.0 551 (1911-1953) union 552 (1900-1953). whep-normalize 'british north rhodesia; british south rhodesia' (issue #706).",
    ),
    (
        "PYF-MAK-1880-2025",
        "Makatea Island",
        build_pyf_mak_1880_2025,
        "GADM 4.1 PYF.5_1 parts in Makatea bbox (-148.5..-148.0, -16.0..-15.6). whep-normalize 'french oceania: makatea' (issue #706).",
    ),
    (
        "KIR-BAN-1900-2025",
        "Banaba (Ocean Island)",
        build_kir_ban_1900_2025,
        "GADM 4.1 ADM0 KIR parts in Banaba bbox (169.3..169.8, -1.1..-0.6). whep-normalize 'ocean island' (issue #706).",
    ),
    (
        "NRUBAN-1900-1952",
        "Nauru and Ocean Island (Banaba)",
        build_nruban_1900_1952,
        "GADM 4.1 ADM0 NRU union KIR-BAN-1900-2025. whep-normalize 'german nauru; ocean island' and 'british nauru; ocean island' (issue #706).",
    ),
    (
        "KIR-PHX-1937-2025",
        "Phoenix Islands",
        build_kir_phx_1937_2025,
        "GADM 4.1 ADM0 KIR parts in Phoenix Islands bbox (-175..-170, -5..-2). whep-normalize 'phoenix islands' (issue #706).",
    ),
    (
        "YEM-PRM-1857-1967",
        "Perim Island (Mayyun)",
        build_yem_prm_1857_1967,
        "GADM 4.1 YEM.1.3_1 parts in Perim bbox (43.35..43.48, 12.60..12.70). whep-normalize 'british perim' (issue #706).",
    ),
    (
        "YEM-SOC-1886-1967",
        "Socotra Archipelago",
        build_yem_soc_1886_1967,
        "GADM 4.1 ADM0 YEM parts in Socotra bbox (52..55, 12..13). whep-normalize 'british socotra' and 'british perim: socotra' (issue #706).",
    ),
    (
        "ADCSOC-1886-1967",
        "British Aden and Socotra (combined reporting unit)",
        build_adcsoc_1886_1967,
        "ADC-1937-1967 union YEM-SOC-1886-1967. whep-normalize 'british aden; british socotra' (issue #706).",
    ),
    (
        "OMN-KM-1854-1967",
        "Kuria Muria Islands (Al Halaniyat)",
        build_omn_km_1854_1967,
        "GADM 4.1 OMN ADM2 OMN.9.1_1 (Al Halaniyat). whep-normalize 'british perim: khuriya muriya' and 'british kuria' (issue #706).",
    ),
    (
        "ATF-AKS-1893-2025",
        "Amsterdam, Kerguelen, and Saint-Paul Islands",
        build_atf_aks_1893_2025,
        "GADM 4.1 ATF.3_1 union ATF.4_1. whep-normalize 'french reunion: amsterdam, kerguelen, saint paul' (issue #706).",
    ),
    (
        "ATF-AMS-1892-2025",
        "Amsterdam Island",
        build_atf_ams_1892_2025,
        "GADM 4.1 ATF.3_1 northern polygon (lat -38.1..-37.5). whep-normalize 'french amsterdam' (issue #706).",
    ),
    (
        "ATF-STP-1892-2025",
        "Saint-Paul Island",
        build_atf_stp_1892_2025,
        "GADM 4.1 ATF.3_1 southern polygon (lat -39.0..-38.4). whep-normalize 'french saint paul' (issue #706).",
    ),
    (
        "ATF-JDN-1897-2025",
        "Juan de Nova Island",
        build_atf_jdn_1897_2025,
        "GADM 4.1 ATF.2_1 polygon in Juan de Nova bbox (42.5..43.0, -17.3..-16.8). whep-normalize 'french juan de nova' (issue #706).",
    ),
    (
        "ANT-SMSE-1816-2010",
        "Dutch Sint Maarten and Sint Eustatius",
        build_ant_smse_1816_2010,
        "GADM 4.1 ADM0 SXM union ADM1 BES.3_1. whep-normalize 'dutch sint eustatius; dutch sint maarten' (issue #706).",
    ),
    (
        "WIF-1958-1962",
        "West Indies Federation",
        build_wif_1958_1962,
        "GADM 4.1 ADM0 union of all 10 member units (ATG, BRB, DMA, GRD, JAM, CYM, TCA, MSR, KNA, AIA, LCA, VCT, TTO). whep-normalize 'west indies federation' (issue #706).",
    ),
    (
        "JAMTCA-1873-1962",
        "Jamaica and Turks and Caicos Islands",
        build_jamtca_1873_1962,
        "CShapes 2.0 51 (1886-1962) union GADM 4.1 ADM0 TCA. whep-normalize Jamaica + Turks and Caicos (issue #706).",
    ),
    (
        "JAMCYM-1863-1962",
        "Jamaica and Cayman Islands",
        build_jamcym_1863_1962,
        "CShapes 2.0 51 (1886-1962) union GADM 4.1 ADM0 CYM. whep-normalize Jamaica + Cayman Islands (issue #706).",
    ),
    (
        "FWI-1816-2025",
        "French Antilles (Guadeloupe and Martinique)",
        build_fwi_1816_2025,
        "CShapes 2.0 65 (Guadeloupe) union 66 (Martinique). whep-normalize 'french antilles' (issue #706).",
    ),
    (
        "COKTKL-1926-1965",
        "Cook Islands and Tokelau",
        build_coktkl_1926_1965,
        "GADM 4.1 ADM0 COK union TKL. whep-normalize 'new zealand: cook islands, tokelau' (issue #706).",
    ),
    (
        "ATGKNA-1937-1960",
        "Antigua and Saint Kitts-Nevis-Anguilla",
        build_atgkna_1937_1960,
        "GADM 4.1 ADM0 ATG union KNA. whep-normalize 'british antigua; british saint kitts and nevis' (issue #706).",
    ),
    (
        "JAMVCT-1937-1962",
        "Jamaica and Saint Vincent",
        build_jamvct_1937_1962,
        "CShapes 2.0 51 (1886-1962) union GADM 4.1 ADM0 VCT. whep-normalize 'british jamaica; british saint vincent' (issue #706).",
    ),
    (
        "JAMLCA-1937-1962",
        "Jamaica and Saint Lucia",
        build_jamlca_1937_1962,
        "CShapes 2.0 51 (1886-1962) union GADM 4.1 ADM0 LCA. whep-normalize 'british jamaica; british saint lucia' (issue #706).",
    ),
    (
        "MSRKNA-1937-1960",
        "Montserrat, Saint Kitts-Nevis, and British Virgin Islands",
        build_msrkna_1937_1960,
        "GADM 4.1 ADM0 MSR union KNA union VGB. whep-normalize 'british montserrat; british saint kitts and nevis; british virgin islands' (issue #706).",
    ),
    (
        "CCKCXR-1888-1958",
        "Cocos (Keeling) Islands and Christmas Island",
        build_cckcxr_1888_1958,
        "GADM 4.1 ADM0 CCK union CXR. whep-normalize 'australian cocos islands; british christmas island' (issue #706).",
    ),
    (
        "NFL-LAB-1907-1949",
        "Labrador (Newfoundland Dependency)",
        build_nfl_lab_1907_1949,
        "GADM 4.1 CAN ADM2 Division No. 10 (CAN.5.1_1) union Division No. 11 (CAN.5.2_1). whep-normalize 'british newfoundland: labrador' (issue #706).",
    ),
    (
        "NZL-CMP-1840-2025",
        "Campbell Island (New Zealand)",
        build_nzl_cmp_1840_2025,
        "GADM 4.1 NZL.13_1 parts in Campbell Island bbox (168.8..169.5, -52.8..-52.3). whep-normalize 'new zealand: campbell islands' (issue #706).",
    ),
    (
        "CYR-1912-1925",
        "Italian Cyrenaica (1912-1925)",
        build_cyr_1912_1925,
        "CYR-1949-1951 intersected with CShapes 2.0 620 (1912-1919). whep-normalize Cyrenaica 1913-1924 (issue #706).",
    ),
    (
        "CYR-1925-1934",
        "Italian Cyrenaica (1925-1934)",
        build_cyr_1925_1934,
        "CYR-1949-1951 intersected with CShapes 2.0 620 (1925-1934). whep-normalize Cyrenaica 1925-1933 (issue #706).",
    ),
    (
        "LBY-CT-1934-1963",
        "Cyrenaica and Tripolitania (combined reporting unit)",
        build_lby_ct_1934_1963,
        "CYR-1949-1951 union TRP-1943-1951. whep-normalize 'libya: cyrenaica, tripolitania' (issue #706).",
    ),
    (
        "LBY-CF-1943-1963",
        "Cyrenaica and Fezzan (combined reporting unit)",
        build_lby_cf_1943_1963,
        "CYR-1949-1951 union FEZ-1943-1951. whep-normalize 'libya: cyrenaica, fezzan' (issue #706).",
    ),
    (
        "ESP-PEN-1833-2025",
        "Peninsular Spain",
        build_esp_pen_1833_2025,
        "MapSpain IGN provinces excluding 07, 35, 38, 51, 52. whep-normalize 'spain: mainland' (issue #706).",
    ),
    (
        "ESP-PENC-1833-2025",
        "Peninsular Spain and Canary Islands",
        build_esp_penc_1833_2025,
        "MapSpain IGN provinces excluding 07, 51, 52. whep-normalize 'spain: mainland, canary islands' (issue #706).",
    ),
    (
        "ESP-XPL-1833-2025",
        "Spain (excluding Ceuta and Melilla)",
        build_esp_xpl_1833_2025,
        "MapSpain IGN provinces excluding 51, 52. whep-normalize 'spain: mainland, balearic islands, canary islands' (issue #706).",
    ),
    (
        "DEU-FRZ-1945-1950",
        "French Occupation Zone in Germany (excluding Saar)",
        build_deu_frz_1945_1950,
        "GADM 4.1 DEU.11_1 union DEU.2.53_1 union South Baden and Wurttemberg-Hohenzollern ADM2s. whep-normalize 'germany: french' (issue #706).",
    ),
    (
        "DEU-BIZ-1945-1950",
        "Bizone (British and US Occupation Zones in Germany)",
        build_deu_biz_1945_1950,
        "CShapes 2.0 260 (1945-1949) minus DEU-FRZ-1945-1950 and Saarland (DEU.12_1). whep-normalize 'germany: bizone' (issue #706).",
    ),
    (
        "FRA-ALS-1871-1919",
        "Alsace (Bas-Rhin and Haut-Rhin)",
        build_fra_als_1871_1919,
        "GADM 4.1 FRA ADM2 Bas-Rhin (FRA.6.3_1) union Haut-Rhin (FRA.6.4_1). whep-normalize 'france: alsace' (issue #706).",
    ),
    (
        "DZA-TSD-1902-1957",
        "Southern Territories of Algeria (Territoires du Sud)",
        build_dza_tsd_1902_1957,
        "CShapes 2.0 615 (1902-1919) minus CShapes 615 (1886-1901). whep-normalize 'french sahara' (issue #706).",
    ),
    # whep-normalize batch 3 (issue #706, 2026-12-24)
    (
        "BCM-N-1916-1961",
        "Northern Cameroons (British Mandate/Trust Territory)",
        build_bcm_n_1916_1961,
        "CShapes 2.0 472 (British Cameroons) intersected with 475 (post-1961 Nigeria). whep-normalize 'british north cameroon' (issue #706).",
    ),
    (
        "BCM-S-1916-1961",
        "Southern Cameroons (British Mandate/Trust Territory)",
        build_bcm_s_1916_1961,
        "CShapes 2.0 472 (British Cameroons) intersected with 471 (post-1961 Cameroon). whep-normalize 'british south cameroon' (issue #706).",
    ),
    (
        "NGA-E-1939-1967",
        "Eastern Region of Nigeria (Eastern Provinces)",
        build_nga_e_1939_1967,
        "GADM 4.1 NGA ADM1 9 Eastern Region states (Abia, Akwa Ibom, Anambra, Bayelsa, Cross River, Ebonyi, Enugu, Imo, Rivers). whep-normalize 'british nigeria: east' (issue #706).",
    ),
    (
        "NGA-W-1939-1963",
        "Western Region of Nigeria (Western Provinces)",
        build_nga_w_1939_1963,
        "GADM 4.1 NGA ADM1 7 Western states (Delta, Edo, Ekiti, Ogun, Ondo, Osun, Oyo) union 16 Colony Province LGAs in Lagos State. whep-normalize 'british nigeria: west' (issue #706).",
    ),
    (
        "NGNC-1916-1961",
        "Northern Nigeria and Northern Cameroons (combined reporting unit)",
        build_ngnc_1916_1961,
        "CShapes 2.0 4784 (Northern Nigeria) union BCM-N-1916-1961. whep-normalize 'british nigeria: north; british north cameroon' (issue #706).",
    ),
    (
        "GNQ-FPO-1886-1968",
        "Fernando Po (Bioko and Annobon, Spanish Guinea)",
        build_gnq_fpo_1886_1968,
        "GADM 4.1 GNQ ADM1 Bioko Norte, Bioko Sur, and Annobon. whep-normalize 'spanish fernando po' (issue #706).",
    ),
    (
        "GNQ-RMU-1886-1968",
        "Rio Muni (Continental Spanish Guinea)",
        build_gnq_rmu_1886_1968,
        "GADM 4.1 GNQ ADM1 Centro Sur, Kie-Ntem, Litoral, and Wele-Nzas. whep-normalize 'spanish rio muni' (issue #706).",
    ),
    (
        "VNM-ANN-1887-1954",
        "Annam (within French Indochina)",
        build_vnm_ann_1887_1954,
        "GADM 4.1 VNM ADM1 19 central provinces (Thanh Hoa through Binh Thuan and Central Highlands). whep-normalize 'french annam' (issue #706).",
    ),
    (
        "VNM-COC-1887-1954",
        "Cochinchina (within French Indochina)",
        build_vnm_coc_1887_1954,
        "GADM 4.1 VNM ADM1 19 southern provinces (Southeast and Mekong Delta). whep-normalize 'french cochinchina' (issue #706).",
    ),
    (
        "VNM-CT-1887-1954",
        "Cochinchina and Tonkin (combined reporting unit)",
        build_vnm_ct_1887_1954,
        "Union of VNM-COC-1887-1954 and VNM-TON-1887-1945. whep-normalize 'french cochinchina; french tonkin' (issue #706).",
    ),
    (
        "VNM-AC-1887-1954",
        "Annam and Cochinchina (combined reporting unit)",
        build_vnm_ac_1887_1954,
        "Union of VNM-ANN-1887-1954 and VNM-COC-1887-1954. whep-normalize 'french annam; french cochinchina' (issue #706).",
    ),
    (
        "VNM-AT-1887-1954",
        "Annam and Tonkin (combined reporting unit)",
        build_vnm_at_1887_1954,
        "Union of VNM-ANN-1887-1954 and VNM-TON-1887-1945. whep-normalize 'french annam; french tonkin' (issue #706).",
    ),
    (
        "BURIC-1934-1954",
        "Burma and French Indochina (combined reporting unit)",
        build_buric_1934_1954,
        "CShapes 2.0 775 (Myanmar 1948-2005) union FID-1887-1954. whep-normalize Burma + Indochina compounds (issues #706, #143).",
    ),
    (
        "SLV-SS-1824-2025",
        "San Salvador Department (El Salvador)",
        build_slv_ss_1824_2025,
        "GADM 4.1 SLV ADM1 SLV.10_1 (San Salvador). whep-normalize 'el salvador: san salvador' (issue #706).",
    ),
    (
        "TLS-AT-1859-2025",
        "Atauro Island (Kambing, Timor-Leste)",
        build_tls_at_1859_2025,
        "GADM 4.1 TLS ADM2 TLS.7.1_1 (Atauro). whep-normalize 'portuguese kambing' (issue #706).",
    ),
    (
        "MOZ-NYA-1891-1929",
        "Nyassa Company Territory (Companhia do Niassa)",
        build_moz_nya_1891_1929,
        "GADM 4.1 MOZ ADM1 Cabo Delgado and Niassa. whep-normalize 'portuguese mozambique: nyassa company' (issue #706).",
    ),
    (
        "MOZ-CMP-1891-1942",
        "Mozambique Company Territory (Companhia de Mocambique)",
        build_moz_cmp_1891_1942,
        "GADM 4.1 MOZ ADM1 Manica and Sofala. whep-normalize 'portuguese mozambique: mozambique company' (issue #706).",
    ),
    (
        "MOZ-COL-1891-1929",
        "Colony of Mozambique (directly administered, 1891-1929)",
        build_moz_col_1891_1929,
        "GADM 4.1 MOZ ADM1 7 directly-administered provinces excluding Nyassa and Mozambique Company concessions. whep-normalize 'portuguese mozambique: colony' (issue #706).",
    ),
    (
        "MOZ-COL-1929-1942",
        "Colony of Mozambique (directly administered, 1929-1942)",
        build_moz_col_1929_1942,
        "GADM 4.1 MOZ ADM1 9 directly-administered provinces after Nyassa Company charter expiry (Oct 1929). whep-normalize 'portuguese mozambique: colony' (issue #706).",
    ),
    (
        "SEN-DK-1924-1946",
        "Dakar and Dependencies (Circonscription de Dakar)",
        build_sen_dk_1924_1946,
        "GADM 4.1 SEN ADM1 SEN.1_1 (Dakar). whep-normalize 'french dakar' (issue #706).",
    ),
    (
        "MLT-GZ-1800-2025",
        "Gozo (Malta)",
        build_mlt_gz_1800_2025,
        "GADM 4.1 MLT ADM1 MLT.2_1 (Ghawdex). whep-normalize 'british gozo' (issue #706).",
    ),
    (
        "MUS-RO-1814-2025",
        "Rodrigues Island (Mauritius)",
        build_mus_ro_1814_2025,
        "GADM 4.1 MUS ADM1 MUS.10_1 (Rodriguez). whep-normalize 'british mauritius: rodrigues' (issue #706).",
    ),
    (
        "MUS-XROD-1814-1965",
        "Dependencies of Mauritius excluding Rodrigues",
        build_mus_xrod_1814_1965,
        "GADM 4.1 MUS ADM1 Agalega and St Brandon union GADM 4.1 ADM0 IOT (Chagos). whep-normalize 'british mauritius: other islands (excl rodrigues)' (issue #706).",
    ),
    (
        "MUS-DEP-1814-1965",
        "Dependencies of Mauritius (Rodrigues, Agalega, St Brandon, Chagos)",
        build_mus_dep_1814_1965,
        "Union of MUS-RO-1814-2025 and MUS-XROD-1814-1965. whep-normalize 'british mauritius: other islands' (issue #706).",
    ),
    (
        "TWN-PEN-1895-1945",
        "Pescadores Islands (Penghu, Japanese Taiwan)",
        build_twn_pen_1895_1945,
        "GADM 4.1 TWN ADM2 TWN.7.10_1 (Penghu). whep-normalize 'japanese pescadores' (issue #706).",
    ),
    (
        "SYR-ALW-1920-1936",
        "Alawite State (State of Latakia, 1920-1936)",
        build_syr_alw_1920_1936,
        "GADM 4.1 SYR ADM1 Lattakia and Tartus union ADM2 Masyaf, Talkalakh, and As-Suqaylabiyah. whep-normalize 'state of alawis' (issue #706).",
    ),
    (
        "ETH-XERI-1952-1993",
        "Ethiopia excluding Eritrea (1952-1993)",
        build_eth_xeri_1952_1993,
        "CShapes 2.0 530 (1907-1952 step, pre-federation Ethiopia). whep-normalize 'eritrea and ethiopia federation: ethiopia' (issue #706).",
    ),
    (
        "MAR-FRZ-1956-1975",
        "Former French Zone of Morocco (1956-1975)",
        build_mar_frz_1956_1975,
        "CShapes 2.0 600 (1912-1956 step, former French Protectorate). whep-normalize 'french morocco (former)' 1956-1960 (issue #706).",
    ),
    (
        "SMO-N-1912-1956",
        "Northern Zone of Spanish Morocco (Rif Protectorate)",
        build_smo_n_1912_1956,
        "Northern (Rif) polygon of SMO-1912-1956 north of 32 N. whep-normalize 'spanish morocco: north' and 'spanish morocco (former)' (issue #706).",
    ),
    (
        "SMO-S-1912-1958",
        "Southern Zone of Spanish Morocco (Cape Juby / Tarfaya Strip)",
        build_smo_s_1912_1958,
        "Southern (Cape Juby / Tarfaya) polygon of SMO-1912-1956 south of 32 N. whep-normalize 'spanish morocco: south' (issue #706).",
    ),
    (
        "MARSM-1912-1956",
        "French and Spanish Morocco (combined reporting unit)",
        build_marsm_1912_1956,
        "CShapes 2.0 600 (1912-1956) union SMO-1912-1956. whep-normalize 'french morocco; spanish morocco' (issue #706).",
    ),
    (
        "ESH-RDO-1884-1958",
        "Rio de Oro (Southern Spanish Sahara, south of 26 N)",
        build_esh_rdo_1884_1958,
        "GADM 4.1 ADM0 ESH clipped south of the 1904/1912 treaty 26 N parallel. whep-normalize 'spanish rio de oro' (issue #706).",
    ),
    (
        "MAR-IFN-1934-1969",
        "Spanish Ifni (1934-1969)",
        build_mar_ifn_1934_1969,
        "GADM 4.1 MAR ADM4 8 Ait Baamrane communes of Cercle d'Ifni plus Sidi Ifni south of Oued Bou Sedra. whep-normalize 'spanish ifni' (issue #706).",
    ),
    (
        "IDN-BO-1951-1963",
        "Bali, Lombok, and Other Islands (Indonesia excl. Java and Madura)",
        build_idn_bo_1951_1963,
        "Union of IDN-BLB-1949-1951 and IDN-OTH-1949-1951. whep-normalize 'indonesia: bali and lombok, other islands' (issue #706).",
    ),
    (
        "IDN-JO-1951-1963",
        "Java, Madura, and Other Islands (Indonesia excl. Bali and Lombok)",
        build_idn_jo_1951_1963,
        "Union of IDN-JVM-1949-1951 and IDN-OTH-1949-1951. whep-normalize 'indonesia: java, madura; indonesia: other islands' (issue #706).",
    ),
    (
        "IDN-SUME-1873-1942",
        "East Coast of Sumatra Residency (Oostkust van Sumatra)",
        build_idn_sume_1873_1942,
        "24 GADM 4.1 IDN ADM2 regencies across eastern North Sumatra and Riau Afdeling Bengkalis. whep-normalize 'dutch sumatra: east' (issue #706).",
    ),
    (
        "IDN-JS-1800-1949",
        "Java and Sumatra (Dutch East Indies)",
        build_idn_js_1800_1949,
        "Union of IDN-JAV-1800-1949 and IDN-SUM-1800-1949. whep-normalize 'dutch java; dutch sumatra' (issue #706).",
    ),
    (
        "IDN-JMS-1800-1949",
        "Java, Madura, and Sumatra (Dutch East Indies)",
        build_idn_jms_1800_1949,
        "Union of IDN-JVM-1800-1949 and IDN-SUM-1800-1949. whep-normalize 'dutch java; dutch madura; dutch sumatra' (issue #706).",
    ),
    (
        "IDNG-1949-1963",
        "Indonesia and Netherlands New Guinea (1949-1963)",
        build_idng_1949_1963,
        "CShapes 2.0 850 (1949-1969) union 851 (1949-1962). whep-normalize 'dutch east indies; dutch new guinea' 1948-1950 (issue #706).",
    ),
    (
        "FMSSG-1909-1946",
        "Federated Malay States and Singapore (combined reporting unit)",
        build_fmssg_1909_1946,
        "CShapes 2.0 821 (FMS 1909-1946) union 830 (Singapore 1946-1962). whep-normalize 'british federated malay states; british singapore' (issue #706).",
    ),
    (
        "PMS-1909-1946",
        "British Protected Malay States (FMS and UMS)",
        build_pms_1909_1946,
        "CShapes 2.0 821 (FMS 1909-1946) union 822 (UMS 1909-1946). whep-normalize 'british protected malay states' (issue #706).",
    ),
    (
        "BBRN-1888-1963",
        "British Borneo (Brunei, North Borneo, and Sarawak)",
        build_bbrn_1888_1963,
        "CShapes 2.0 835 (Brunei) union 823 (North Borneo) union 824 (Sarawak). whep-normalize 'british brunei; british north borneo; british sarawak' (issue #706).",
    ),
    (
        "SGPCXR-1900-1958",
        "Singapore and Christmas Island (combined reporting unit)",
        build_sgpcxr_1900_1958,
        "CShapes 2.0 830 (Singapore) union GADM 4.1 ADM0 CXR. whep-normalize 'british christmas island; british singapore' (issue #706).",
    ),
    (
        "SGPCC-1903-1956",
        "Singapore, Christmas Island, and Cocos (Keeling) Islands",
        build_sgpcc_1903_1956,
        "CShapes 2.0 830 (Singapore) union GADM 4.1 ADM0 CXR union CCK. whep-normalize 'british christmas island; british cocos islands; british singapore' (issue #706).",
    ),
    (
        "SENMLI-1919-1944",
        "French Senegal and French Sudan (combined reporting unit)",
        build_senmli_1919_1944,
        "CShapes 2.0 433 (Senegal) union 432 (French Sudan 1919-1932). whep-normalize 'french senegal; french sudan' (issue #706).",
    ),
    (
        "CMRAEF-1919-1960",
        "French Cameroun and French Equatorial Africa (combined reporting unit)",
        build_cmraef_1919_1960,
        "CShapes 2.0 471 (French Cameroun 1922-1959) union AEF-1910-1960. whep-normalize 'french cameroon; french equatorial africa' (issue #706).",
    ),
    (
        "BTFTO-1920-1957",
        "British and French Togoland (combined reporting unit)",
        build_btfto_1920_1957,
        "BTL-1920-1957 union CShapes 2.0 461 (French Togoland 1922-1960). whep-normalize 'british togoland; french togoland' (issue #706).",
    ),
    (
        "MARTUN-1911-1956",
        "French Morocco and French Tunisia (combined reporting unit)",
        build_martun_1911_1956,
        "CShapes 2.0 600 (French Morocco 1912-1956) union 616 (Tunisia). whep-normalize 'french morocco; french tunisia' (issue #706).",
    ),
    (
        "CHNTW-1932-1945",
        "China and Japanese Taiwan (combined reporting unit)",
        build_chntw_1932_1945,
        "CHN-1932-1945 union CShapes 2.0 713 (Taiwan). whep-normalize 'china; japanese taiwan' (issue #706).",
    ),
    (
        "CHNMC-1932-1945",
        "China and Manchukuo (combined reporting unit)",
        build_chnmc_1932_1945,
        "CHN-1932-1945 union MAN-1932-1945. whep-normalize 'china; japanese manchukuo' (issue #706).",
    ),
    (
        "MEM-1920-1923",
        "Memel Territory (Klaipeda Territory, 1920-1923)",
        build_mem_1920_1923,
        "CShapes 2.0 368 (1922-1939) minus LTU-1918-1923. whep-normalize 'memel territory' (issue #706).",
    ),
    (
        "GRC-AEG-1913-1947",
        "Greek Aegean Islands (excluding Italian Dodecanese, 1913-1947)",
        build_grc_aeg_1913_1947,
        "GADM 4.1 GRC ADM1 Aegean (GRC.1_1) minus ITAEG-1912-1947 (Dodecanese buffered 3 km). whep-normalize 'greece: aegean' (issue #706).",
    ),
    (
        "IND-JK-1846-1947",
        "Jammu and Kashmir Princely State (1846-1947)",
        build_ind_jk_1846_1947,
        "Cliopatria 'Kashmir and Jammu' 1947 step. whep-normalize 'british india: kashmir' (issue #706).",
    ),
    # Enclave exclusions and always-independent enclave subtractions (issues #197, #143)
    (
        "IND-XFP-1949-1954",
        "India excluding French and Portuguese India (1949-1954)",
        build_ind_xfp_1949_1954,
        "CShapes 2.0 750 (1949-2019) minus PTIND-1816-1961 and FRIN-1816-1954 (WP-P8, issue #197).",
    ),
    (
        "IND-XPT-1954-1961",
        "India excluding Portuguese India (1954-1961)",
        build_ind_xpt_1954_1961,
        "CShapes 2.0 750 (1949-2019) minus PTIND-1816-1961 (WP-P8, issue #197).",
    ),
    (
        "ITA-1947-2025",
        "Italy (1947-2025)",
        build_ita_1947_2025,
        "CShapes 2.0 325 (1919-2019) minus GADM 4.1 SMR and VAT (issue #197).",
    ),
    (
        "ITA-1861-1866",
        "Italy (1861-1866)",
        build_ita_1861_1866,
        "CShapes-Europe 325 (1862-1866) minus GADM 4.1 SMR (issue #197).",
    ),
    (
        "ITA-1866-1870",
        "Italy (1866-1870)",
        build_ita_1866_1870,
        "CShapes-Europe 325 (1867-1870) minus GADM 4.1 SMR (issue #197).",
    ),
    (
        "ITA-1870-1919",
        "Italy (1870-1919)",
        build_ita_1870_1919,
        "CShapes-Europe 325 (1886-1918) minus GADM 4.1 SMR (issue #197).",
    ),
    (
        "PAP-1800-1860",
        "Papal States (to 1860)",
        build_pap_1800_1860,
        "Cliopatria Papal States @1814 minus GADM 4.1 SMR (issue #197).",
    ),
    # whep-normalize Batch 4 builders (2026-12-25, issue #706)
    (
        "IND-PST-1886-1947",
        "Princely States of British India (1886-1947)",
        build_ind_pst_1886_1947,
        "India State Stories 1941 Princely States/Districts union GADM 4.1 PAK princely states "
        "(Kalat, Makran, Bahawalpur, Malakand, Khairpur) union HYD/IND-JK/IND-SK, clipped to IND-1937-1947 "
        "(1,836,974 vs 1,845,361 km2 IIA stated, -0.45%; issue #706 batch 4).",
    ),
    (
        "IND-BRP-1886-1937",
        "British Provinces of British India (including Burma, 1886-1937)",
        build_ind_brp_1886_1937,
        "IND-1914-1937 minus IND-PST-1886-1947 (3,052,708 vs 2,825,837 km2 IIA stated, +8.0%; "
        "exact complement of Princely States inside IND-1914-1937; issue #706 batch 4).",
    ),
    (
        "IND-BRP-1937-1947",
        "British Provinces of British India (excluding Burma, 1937-1947)",
        build_ind_brp_1937_1947,
        "IND-1937-1947 minus IND-PST-1886-1947 (2,386,032 vs 2,225,950 km2 IIA stated, +7.2%; "
        "exact complement of Princely States inside IND-1937-1947; issue #706 batch 4).",
    ),
    (
        "F228-XFTT-1921-1926",
        "USSR excluding Far East, Transcaucasia, and Turkestan (1921-1926)",
        build_f228_xftt_1921_1926,
        "CShapes 365 (1921) minus TCAC-1921-1941, Far Eastern Oblast (9 GADM RUS ADM1), and "
        "Turkestan (GADM UZB/TKM/KGZ/TJK + 4 S. KAZ ADM1) = ~15.96M km2 (issue #706 batch 4).",
    ),
    (
        "MAR-W-1912-1925",
        "Western Zone of French Morocco (Maroc occidental, 1912-1925)",
        build_mar_w_1912_1925,
        "CShapes 600 (1912) minus GADM 4.1 MAR.10_1 (Oriental) = ~297,880 km2 (issue #706 batch 4).",
    ),
    (
        "MAR-E-1912-1925",
        "Eastern Zone of French Morocco (Maroc oriental, 1912-1925)",
        build_mar_e_1912_1925,
        "CShapes 600 (1912) intersected with GADM 4.1 MAR.10_1 (Oriental) = ~52,396 km2 (issue #706 batch 4).",
    ),
    (
        "EBL-1949-1990",
        "East Berlin (Soviet Sector, 1949-1990)",
        build_ebl_1949_1990,
        "Berlin Senate ALKIS official Ortsteile WFS (45 Soviet-sector Ortsteile) clipped to GADM DEU.3_1 "
        "(~405 vs 403-409 km2 official; issue #706 batch 4).",
    ),
    (
        "NGA-LA-1954-1967",
        "Federal Territory of Lagos (1954-1967)",
        build_nga_la_1954_1967,
        "geoBoundaries v6.0.0 NGA ADM2 land-only 4 Lagos core LGAs minus NGA-W-1939-1963 "
        "(75.4 vs 70 km2 official, +7.7%; issue #706 batch 4).",
    ),
    (
        "BCM-AB-1916-1961",
        "Northern Cameroons: Adamawa and Bornu Divisions (1916-1961)",
        build_bcm_ab_1916_1961,
        "BCM-N-1916-1961 minus GADM 4.1 NGA.35.9_1 (Kurmi LGA, Benue Province trust strip) "
        "(~41,416 vs 41,735 km2 official, -0.76%; issue #706 batch 4).",
    ),
    (
        "WEH-1898-1930",
        "British Weihaiwei (1898-1930)",
        build_weh_1898_1930,
        "1898 Convention of Peking 10-English-mile (16,093.44 m) buffer of Weihaiwei Bay clipped to "
        "GADM 4.1 CHN Weihai ADM3 land (754 vs 738-746 km2 IIA stated, +1.1% to +2.2%; issue #706 batch 4).",
    ),
    (
        "YEM-SHS-1913-1938",
        "Sheikh Said Territory (Cheikh Saïd, 1913-1938)",
        build_yem_shs_1913_1938,
        "GADM 4.1 YEM ADM2 Dhubab District (YEM.21.11_1) enclosing Sheikh Said peninsula "
        "(1,541 vs 1,622 km2 IIA stated, -5.0%; issue #706 batch 4).",
    ),
    (
        "FIU-1920-1924",
        "Free State of Fiume (1920-1924)",
        build_fiu_1920_1924,
        "GADM 4.1 HRV ADM2 Rijeka (HRV.13.34_1) clipped west of the Rječina (Fiumara) river boundary "
        "(26.3 vs 28 km2 official Free State, -6.0%; issue #706 batch 4).",
    ),
    (
        "SHN-ASC-1922-2025",
        "Saint Helena and Ascension",
        build_shn_asc_1922_2025,
        "GADM 4.1 ADM1 Saint Helena (SHN.2_1) union Ascension (SHN.1_1), excluding Tristan da Cunha "
        "(SHN.3_1); ~222.3 km2 vs UN Demographic Yearbook 1949-52 stated 210 km2 (+5.9%; issue #743).",
    ),
    (
        "KIA-1898-1922",
        "Kiautschou Bay Leased Territory (1898-1922)",
        build_kia_1898_1922,
        "OpenHistoricalMap relation 2889899 (Deutsches Pachtgebiet Kiautschou, CC0) clipped to "
        "GADM 4.1 CHN ADM0 land (~549.2 vs 552.0 km2 German official, -0.51%; issue #706 batch 5).",
    ),
    (
        "TIJ-1901-1943",
        "Italian Concession of Tianjin (1901-1943)",
        build_tij_1901_1943,
        "OpenHistoricalMap way 199889935 (Concessione italiana di Tientsin, CC0; 0.453 vs 0.458 km2 "
        "official / 0.5 km2 IIA 1909-1925 stated across all 6 data years 1911-1932; issue #706 batch 5).",
    ),
    (
        "KGW-1898-1945",
        "Kwangchowan Leased Territory (1898-1945)",
        build_kgw_1898_1945,
        "OpenHistoricalMap relation 2889933 (Territoire de Kouang-Tchéou-Wan, CC0) clipped to GADM 4.1 "
        "CHN Zhanjiang urban district (CHN.6.18.6_1; ~1,077 km2 vs 842 km2 1900 land survey and 1,300 km2 "
        "conventional area, proxy reflecting post-1958 coastal reclamation; issue #706 batch 5).",
    ),
    (
        "CHN-JEH-1945-1955",
        "Jehol Province (Rehe, 1945-1955)",
        build_chn_jeh_1945_1955,
        "Virtual Shanghai / Modern China Geospatial Database (ENP-China, CC0 1.0) 1947-1949 ROC province "
        "boundary (`Jehol`, s_id=15; ~149,531 vs 179,980 km2 FAO 1952 stated, -16.9%; issue #706 batch 5).",
    ),
    (
        "CHN-SIK-1939-1955",
        "Sikang Province (Xikang, 1939-1955)",
        build_chn_sik_1939_1955,
        "Virtual Shanghai / Modern China Geospatial Database (ENP-China, CC0 1.0) 1947-1949 ROC province "
        "boundary (`Xikang`, s_id=3; ~409,999 vs 451,520 km2 FAO 1952 stated, -9.2%; issue #706 batch 5).",
    ),
    (
        "FRA-1919-2025",
        "France",
        build_fra_1919_2025,
        "CShapes 2.0 220 (1919-2019) minus Eurostat GISCO 2024 AND (issue #143).",
    ),
    (
        "FRA-1871-1919",
        "France (without Alsace-Lorraine, 1871-1919)",
        build_fra_1871_1919,
        "CShapes 2.0 220 (1886-1919) minus Eurostat GISCO 2024 AND (issue #143).",
    ),
    (
        "ESP-1800-2025",
        "Spain",
        build_esp_1800_2025,
        "CShapes 2.0 230 (1886-2019) minus Eurostat GISCO 2024 AND (issue #143).",
    ),
    (
        "CHE-1800-2025",
        "Switzerland",
        build_che_1800_2025,
        "CShapes 2.0 225 (1886-2019) minus Eurostat GISCO 2024 LIE (issue #143).",
    ),
    (
        "AUT-1919-2025",
        "Austria",
        build_aut_1919_2025,
        "CShapes 2.0 305 (1919-2019) minus Eurostat GISCO 2024 LIE (issue #143).",
    ),
    (
        "AUT-1918-1919",
        "Austria (1918-1919)",
        build_aut_1918_1919,
        "CShapes 2.0 305 (1918-1919) minus Eurostat GISCO 2024 LIE (issue #143).",
    ),
    (
        "AUH-1908-1918",
        "Austria-Hungary (1908-1918)",
        build_auh_1908_1918,
        "CShapes 2.0 300 (1908-1918) minus Eurostat GISCO 2024 LIE (issue #143).",
    ),
]


def _cleanup_gpkg_tmp(tmp_path: str) -> None:
    for p in (tmp_path, f"{tmp_path}-wal", f"{tmp_path}-shm"):
        if os.path.exists(p):
            os.unlink(p)


def main() -> int:
    seen_codes: set[str] = set()
    duplicates: list[str] = []
    for code, _name, _builder, _provenance in BUILDERS:
        if code in seen_codes:
            duplicates.append(code)
        seen_codes.add(code)
    if duplicates:
        print(
            f"FAIL: duplicate polity_code entries in BUILDERS: {sorted(set(duplicates))}",
            file=sys.stderr,
        )
        return 1

    OUT.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".constructed-", suffix=".gpkg", dir=str(OUT.parent))
    os.close(fd)
    os.unlink(tmp_path)

    ds = None
    failures: list[str] = []
    try:
        drv = ogr.GetDriverByName("GPKG")
        ds = drv.CreateDataSource(tmp_path)
        if ds is None:
            raise RuntimeError(f"Could not create temporary GeoPackage at {tmp_path}")
        srs = wgs84_lonlat()
        layer = ds.CreateLayer("constructed", srs, ogr.wkbMultiPolygon)
        layer.CreateField(ogr.FieldDefn("polity_code", ogr.OFTString))
        layer.CreateField(ogr.FieldDefn("polity_name", ogr.OFTString))
        layer.CreateField(ogr.FieldDefn("provenance", ogr.OFTString))

        defn = layer.GetLayerDefn()
        for code, name, builder, provenance in BUILDERS:
            try:
                geom = builder()
            except Exception as e:
                print(f"  FAIL {code}: {e}", file=sys.stderr)
                failures.append(code)
                continue
            if geom is None or geom.IsEmpty():
                print(f"  FAIL {code}: builder returned null or empty geometry", file=sys.stderr)
                failures.append(code)
                continue
            geom = _only_polygons(geom)
            if geom.IsEmpty():
                print(f"  FAIL {code}: builder produced no polygonal geometry", file=sys.stderr)
                failures.append(code)
                continue
            feat = ogr.Feature(defn)
            feat.SetField("polity_code", code)
            feat.SetField("polity_name", name)
            feat.SetField("provenance", provenance)
            feat.SetGeometry(geom)
            layer.CreateFeature(feat)
            print(f"  OK   {code}: {name}")

        ds = None
        if failures:
            _cleanup_gpkg_tmp(tmp_path)
            print(
                f"FAIL: {len(failures)} builder(s) failed ({', '.join(failures[:10])}); "
                f"{OUT} left unchanged",
                file=sys.stderr,
            )
            return 1
        os.replace(tmp_path, str(OUT))
    except BaseException:
        ds = None
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        _cleanup_gpkg_tmp(tmp_path)
        raise

    print(f"Wrote: {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
