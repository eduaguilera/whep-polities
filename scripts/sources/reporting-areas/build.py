#!/usr/bin/env python3
"""
Build WHEP reporting-area aggregate polygons.

These are not sovereign-country rows. They are spatial reporting units used by
WHEP harmonization tables (for example Belgium-Luxembourg, Africa Other, and
RoW). The geometries are reproducible unions of current GADM 4.1 country /
territory polygons keyed by `polity_code`.

END YEARS MOVED TO 2025 on 2026-08-05 (issue 50). These are statistical reporting buckets,
not historical states: their previous end years of 2013, 2021 and 2023 were artefacts of
when each row was written, not facts about any territory. FAOSTAT still reports every one of
these areas through 2024, so the buckets stopped before the data did and 72 area-years
resolved to nothing. 220 live rows already end at 2025, which is the convention for a row
that covers through 2024.

THE COMPONENT LISTS ARE FIXED, NOT RESIDUAL (issue 48, decided 2026-08-17). A regional
"Other" bucket here is the fixed membership WHEP's own harmonization table assigns it, not
a residual that shrinks whenever a territory acquires a polity row of its own. The
authority is the `polity_code` column of `inst/extdata/harmonization/regions_full.csv` in
eduaguilera/whep, which still routes Faroe Islands to REUR; Cook Islands, Niue, Northern
Marianas and Palau to ROCE; Bermuda, Guadeloupe and Martinique to RLAM; and Reunion to
RAFR. That is the table the R package folds CBS and FABIO data with, so dropping those
territories from the unions here would leave the polygon describing less ground than the
data routed into it. Thirteen polity rows therefore lie inside ROW's union
(9,040 km2 of its 2,571,894 km2, measured 2026-08-17) and that overlap is INTENDED:
aggregate data must not be spatially allocated without first deduplicating against the
own-data rows. See wiki/polities/row-1850-2025.md for the measured table.
"""
from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile

import geopandas as gpd
import pandas as pd
from shapely.geometry import MultiPolygon, Polygon
from shapely.ops import unary_union

try:
    from shapely.validation import make_valid
except ImportError:  # pragma: no cover - Shapely < 2 fallback.
    def make_valid(geom):
        return geom.buffer(0)


REPO_ROOT = Path(__file__).resolve().parents[3]
GADM41_ADM0 = REPO_ROOT / "data/geodata/gadm-4.1/gadm41_adm0.gpkg"
OUT = REPO_ROOT / "data/geodata/reporting-areas/reporting_areas.gpkg"


REPORTING_AREAS = {
    "BLX-1850-1999": {
        "name": "Belgium-Luxembourg",
        "components": ["BEL", "LUX"],
        "note": "Union of Belgium and Luxembourg current GADM 4.1 adm0 polygons.",
    },
    "ANT-1961-2010": {
        "name": "Netherlands Antilles",
        "components": ["BES", "CUW", "SXM"],
        "note": "Proxy union of Bonaire/Sint Eustatius/Saba, Curacao, and Sint Maarten current GADM 4.1 adm0 polygons.",
    },
    "RAFR-1850-2025": {
        "name": "Africa Other",
        "components": ["ESH", "MYT", "REU", "SHN"],
        "note": "Union of WHEP Africa Other component territories from regions_full.csv.",
    },
    "RASI-1850-2025": {
        "name": "Asia Other",
        "components": ["FSM", "IOT", "MHL"],
        "note": "Union of WHEP Asia Other component territories; Pacific Islands Trust Territory is proxied by FSM and MHL only, because ROCE (Oceania Other) claims MNP and PLW as members in their own right.",
    },
    "REUR-1850-2025": {
        "name": "Europe Other",
        "components": ["AND", "FRO", "GIB", "GRL", "LIE", "MCO", "SJM", "SMR", "VAT"],
        "note": "Union of WHEP Europe Other component territories from regions_full.csv.",
    },
    "RLAM-1850-2025": {
        "name": "Latin America Other",
        "components": [
            "ABW", "AIA", "BES", "BMU", "BVT", "CUW", "CYM", "FLK",
            "GLP", "MAF", "MSR", "MTQ", "SGS", "SXM", "TCA", "VGB", "VIR",
        ],
        "note": "Union of WHEP Latin America Other component territories from regions_full.csv; Netherlands Antilles is represented by its current successor island polygons.",
    },
    "RNAM-1850-2025": {
        "name": "North America Other",
        "components": ["SPM", "UMI"],
        "note": "Union of WHEP North America Other component territories from regions_full.csv.",
    },
    "ROCE-1850-2025": {
        "name": "Oceania Other",
        "components": [
            "ASM", "ATF", "CCK", "COK", "CXR", "GUM", "HMD", "KIR",
            "MNP", "NCL", "NFK", "NIU", "PCN", "PLW", "TKL", "UMI", "WLF",
        ],
        "note": "Union of WHEP Oceania Other component territories; Canton/Enderbury is proxied by Kiribati and Johnston/Midway/Wake by US Minor Outlying Islands.",
    },
}


ROW_COMPONENTS = [
    code for code in REPORTING_AREAS
    if code not in {"ROW-1850-2025"}
]


def _only_polygonal(geom):
    """Extract only polygonal parts from a shapely geometry, raising on null/empty."""
    if geom is None or geom.is_empty:
        raise ValueError("Polygonal geometry is null or empty")
    polys: list[Polygon] = []

    def _collect(g) -> None:
        if g is None or g.is_empty:
            return
        if isinstance(g, Polygon):
            polys.append(g)
        elif hasattr(g, "geoms"):
            for part in g.geoms:
                _collect(part)

    _collect(geom)
    if not polys:
        raise ValueError(f"Geometry of type {geom.geom_type} contains no polygonal parts")
    return polys[0] if len(polys) == 1 else MultiPolygon(polys)


def _cleanup_gpkg_tmp(tmp_path: str) -> None:
    for p in (tmp_path, f"{tmp_path}-wal", f"{tmp_path}-shm"):
        if os.path.exists(p):
            os.unlink(p)


def load_gadm() -> gpd.GeoDataFrame:
    if not GADM41_ADM0.exists():
        raise FileNotFoundError(
            f"{GADM41_ADM0} missing; run scripts/sources/gadm-4.1/fetch.sh first."
        )
    gadm = gpd.read_file(GADM41_ADM0, layer="polygons")
    if "GID_0" not in gadm.columns:
        raise LookupError(f"{GADM41_ADM0} is missing required column 'GID_0'")
    if gadm.crs is not None and gadm.crs.to_epsg() != 4326:
        gadm = gadm.to_crs("EPSG:4326")
    gadm = gadm[["GID_0", "geometry"]].copy()
    gadm["geometry"] = gadm.geometry.map(lambda g: None if g is None else make_valid(g))
    return gadm


def union_components(gadm: gpd.GeoDataFrame, components: list[str]):
    if not components:
        raise ValueError("Reporting area components list must not be empty")
    matched = gadm[gadm["GID_0"].isin(components)]
    found = set(matched["GID_0"])
    missing = sorted(set(components) - found)
    if missing:
        raise LookupError(f"Missing GADM adm0 component(s): {', '.join(missing)}")
    bad = matched[matched.geometry.isna() | matched.geometry.is_empty]
    if not bad.empty:
        bad_ids = sorted(set(bad["GID_0"]))
        raise ValueError(f"Null or empty geometry for GADM adm0 component(s): {', '.join(bad_ids)}")
    return _only_polygonal(make_valid(unary_union(list(matched.geometry))))


def main() -> int:
    gadm = load_gadm()
    rows = []
    geometries = {}

    for code, spec in REPORTING_AREAS.items():
        geom = union_components(gadm, spec["components"])
        geometries[code] = geom
        rows.append({
            "polity_code": code,
            "polity_name": spec["name"],
            "components": ";".join(spec["components"]),
            "provenance": spec["note"],
            "geometry": geom,
        })
        print(f"  OK   {code}: {spec['name']}")

    row_geom = _only_polygonal(make_valid(unary_union([geometries[code] for code in ROW_COMPONENTS])))
    rows.append({
        "polity_code": "ROW-1850-2025",
        "polity_name": "Rest of World",
        "components": ";".join(ROW_COMPONENTS),
        "provenance": "Union of WHEP aggregate reporting-area polygons BLX, ANT, RAFR, RASI, REUR, RLAM, RNAM, and ROCE.",
        "geometry": row_geom,
    })
    print("  OK   ROW-1850-2025: Rest of World")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    gdf = gpd.GeoDataFrame(pd.DataFrame(rows), geometry="geometry", crs="EPSG:4326")
    fd, tmp_path = tempfile.mkstemp(
        prefix=".reporting_areas-", suffix=".gpkg", dir=str(OUT.parent)
    )
    os.close(fd)
    os.unlink(tmp_path)
    try:
        gdf.to_file(tmp_path, layer="reporting_areas", driver="GPKG")
        os.replace(tmp_path, str(OUT))
    except BaseException:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        _cleanup_gpkg_tmp(tmp_path)
        raise
    print(f"Wrote: {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
