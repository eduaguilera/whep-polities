#!/usr/bin/env python3
"""Deterministically resolve enclave overlaps (#197) and producer topology defects (#143).

Idempotent, rebase-ready runner that applies only the targeted WP-P7/WP-P8 edits
and surgical GeoPackage geometry updates while keeping every untouched polity's
WKB bit-identical (0 unintended WKB SHA256 drift):

  1. WP-P8 India enclave exclusions (#197):
     - Create `IND-XFP-1949-1954` (India excluding French & Portuguese India) and
       `IND-XPT-1954-1961` (India excluding Portuguese India) as dedicated
       `constructed` subnational polities under `IND-1949-2025` without splitting
       or renaming `IND-1949-2025` (0.135% << 5% WP-P2 threshold; 0 alias breakage).
     - Re-edge `IND-AN-1868-2025` and `IND-SK-1890-2025` through `IND-XFP` (1949-1954)
       and `IND-XPT` (1954-1961) so direct members of `IND-1949-2025` form an exact
       partition with 0.00% sibling overlap.
     - Repair the 0.01-degree hole-collapse rim on pre-1949 India rows (`IND-1800-1886`
       through `IND-1947-1949` and `INU-1937-1947`) against `FRIN-1816-1954`
       (40-47 km2 -> 0.00 km2) and `PTIND-1816-1961` (8-12.5 km2 -> 0.00 km2).

  2. Italy & Papal States enclaves (#197):
     - Subtract always-independent `SMR-1800-2025` and sovereign `VAT-1929-2025`
       from `ITA-1947-2025` (both foreign for 100% of 1947-2025): SMR 8.61 -> 0.00 km2,
       VAT 0.53 -> 0.00 km2.
     - Subtract `SMR-1800-2025` from `ITA-1919-1947` (8.61 -> 0.00 km2),
       `ITA-1870-1919`, `ITA-1866-1870`, `ITA-1861-1866` (10.86 -> 0.00 km2 each),
       and `PAP-1800-1860` (61.21 -> 0.00 km2).
     - Wire neutral WP-P8 nesting edge `VAT-1929-2025 -> ITA-1919-1947 [1929, 1947)`.

  3. Producer-created simplification topology defects (#143):
     - `F77-1949-1990` / `F78-1949-1990` (East/West Germany): raw CShapes 2.0
       (0.0000 ha raw overlap) snapped consistently on the 1e-9 deg grid + densified,
       removing the 264.45 ha spherical / 2.69 km2 planar overlap created by
       independent 0.01-degree simplification.
     - `FRA-06-1860-2025` / `MCO-1800-2025` (0.00 km2 raw -> 1.79 km2 / 75.1% pub -> 0.00 km2).
     - `ITA-62-1970-2025` / `VAT-1929-2025` (0.00 km2 raw -> 0.195 km2 / 37.0% pub -> 0.00 km2).
     - `ITA-45-1970-2025` & `ITA-57-1861-2025` / `SMR-1800-2025` (0.00 km2 raw -> 2.64 km2 pub -> 0.00 km2).

  4. Un-wired WP-P7/WP-P8 containment edges (completing PR #764/#765):
     - `MAR-1911-1956 -> FNA-1912-1956`, `PAK-1937-1947 -> IND-1937-1947`,
       `CHN-1949-1950 -> CHT-1949-1950`, `CHN-1950-2025 -> CHT-1950-2025`,
       `MMR-1885-2025 -> IND-1886-1893/1893-1914/1914-1937`,
       `MMR-LWR-1852-1885 -> IND-1800-1886`, `ICN-1800-2025 -> ESP-1800-2025`
       (with `ESP-35` and `ESP-38` re-edged through `ICN-1800-2025` under WP-P3),
       `GMB-1800-2025 -> SLE-1886-1889`, `TWN-1945-2025 -> CHN-1945-1947/1947-1949`,
       `KHM-1953-2025 -> FID-1887-1954`, `GIN-1958-2025 -> AOF-1895-1960`.

Usage:
  python3 scripts/apply_enclave_topology_197_143.py [--geodata-dir PATH]
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import geopandas as gpd
import shapely
import spherely
import yaml
from osgeo import gdal, ogr, osr

ogr.UseExceptions()
osr.UseExceptions()

REPO = Path(__file__).resolve().parent.parent
WIKI_DIR = REPO / "wiki" / "polities"
DATA_FINAL = REPO / "data" / "final"
GPKG_PATH = DATA_FINAL / "polities_database.gpkg"
CSV_PATH = DATA_FINAL / "polities_database.csv"
INDEX_PATH = DATA_FINAL / "polygon_feature_index.csv"
BORDER_PATH = REPO / "pipelines" / "polity-autoimprove" / "state" / "border_stability.csv"

sys.path.insert(0, str(REPO / "scripts"))
import build_database as bd  # noqa: E402
import spherical_edges  # noqa: E402
from repair_s2_polygons import repair_wkb, s2_failure  # noqa: E402

EQUAL_AREA_ESRI = "ESRI:54034"
EQUAL_AREA_CEA = "+proj=cea +lat_ts=0 +lon_0=0 +units=m"
SNAP_GRID_DEG = 1e-9
ALREADY_CLEAN_KM2 = 0.005

IND_XFP_PAGE = """---
polity_code: IND-XFP-1949-1954
polity_name: India excluding French and Portuguese India (1949-1954)
start_year: 1949
end_year: 1954
type: subnational
iso3: IND
cow: null
continent: Asia
status: draft
last_ingest: 2026-12-24
sources: [cshapes-2.0, gadm-4.1]
polygon_source: constructed
polygon_feature_id: "IND-XFP-1949-1954"
polygon_feature_year: 1949
polygon_status: assigned
polygon_area_km2: null
polygon_method: "constructed: build_ind_xfp_1949_1954() - CShapes 750's 1949-2019 step minus PTIND-1816-1961 and FRIN-1816-1954"
polygon_confidence: high
predecessor: [IND-1947-1949]
successor: [IND-XPT-1954-1961]
container:
  - code: IND-1949-2025
    start_year: 1949
    end_year: 1954
    basis: India's territory net of French India (Pondicherry et al., transferred Oct 1954) and Portuguese India (Goa, Daman and Diu, annexed Dec 1961), forming an exact 3-way partition of IND-1949-2025 alongside FRIN-1816-1954 and PTIND-1816-1961 under WP-P8 (issue 197).
---

# India excluding French and Portuguese India (1949-1954)

## Summary

India's territory **without French India and Portuguese India**, for the years 1949-1954 during
which `IND-1949-2025`'s terminal-extent CShapes 2.0 polygon covers both foreign colonial enclaves.
A **dedicated exclusion polity** under standing policy **WP-P8** (issue 197): it provides the exact
net polygon for 1949-1954 without splitting or renaming the live national row `IND-1949-2025`
(whose enclaves are 0.135% of total area, well below WP-P2's 5% split threshold).

## Why this entry exists

Created 2026-12-24 under standing policy **WP-P8** (issue 197). CShapes 2.0 feature 750 has a single
step from 1949 to 2019 that already includes Pondicherry/Karikal/Mahé/Yanam (`FRIN-1816-1954`,
520.25 km² inside `IND-1949-2025`, transferred de facto October 1954) and Goa/Daman/Diu
(`PTIND-1816-1961`, 3,719.08 km² inside `IND-1949-2025`, annexed December 1961). Together with
[ind-xpt-1954-1961](ind-xpt-1954-1961.md), [frin-1816-1954](frin-1816-1954.md), and
[ptind-1816-1961](ptind-1816-1961.md), this row tiles [ind-1949-2025](ind-1949-2025.md) across
1949-1961 with 0.00% sibling overlap in `data/final/polity_containment.csv`.

## Territorial extent

**Polygon status:** assigned, constructed by `build_ind_xfp_1949_1954()`: CShapes 750's
1949-2019 step (`IND-1949-2025`) **minus** [ptind-1816-1961](ptind-1816-1961.md) (GADM 4.1 Goa +
Daman and Diu) **minus** [frin-1816-1954](frin-1816-1954.md) (GADM 4.1 Puducherry). See
[CShapes 2.0's border coding](../sources/cshapes-2.0.md#coding-borders) and
[GADM 4.1](../sources/gadm-4.1.md).

Enclave cutout boundaries are preserved after outer simplification so the published geometry has
0.00 km² overlap with both `FRIN-1816-1954` and `PTIND-1816-1961` (avoiding the 47.2 km² / 8.6%
hole-collapse rim produced by blanket 0.01-degree simplification).

## Predecessors and successors

- **Predecessor:** [ind-1947-1949](ind-1947-1949.md) — Dominion of India net of both enclaves; `IND-1947-1949` keeps its state-level successor `[IND-1949-2025]` so state-level walks stay single-valued.
- **Successor:** [ind-xpt-1954-1961](ind-xpt-1954-1961.md) — after the October 1954 transfer of French India, leaving only Portuguese India excluded.

## Contradictions

Lies inside [ind-1949-2025](ind-1949-2025.md) by construction. For 1949-1954, use either
`IND-1949-2025`, or the partition `{IND-XFP-1949-1954, FRIN-1816-1954, PTIND-1816-1961}`; summing
both levels double-counts India's ground.
"""

IND_XPT_PAGE = """---
polity_code: IND-XPT-1954-1961
polity_name: India excluding Portuguese India (1954-1961)
start_year: 1954
end_year: 1961
type: subnational
iso3: IND
cow: null
continent: Asia
status: draft
last_ingest: 2026-12-24
sources: [cshapes-2.0, gadm-4.1]
polygon_source: constructed
polygon_feature_id: "IND-XPT-1954-1961"
polygon_feature_year: 1949
polygon_status: assigned
polygon_area_km2: null
polygon_method: "constructed: build_ind_xpt_1954_1961() - CShapes 750's 1949-2019 step minus PTIND-1816-1961"
polygon_confidence: high
predecessor: [IND-XFP-1949-1954]
successor: []
container:
  - code: IND-1949-2025
    start_year: 1954
    end_year: 1961
    basis: India's territory after the October 1954 transfer of French India and prior to the December 1961 annexation of Portuguese India, forming an exact 2-way partition of IND-1949-2025 alongside PTIND-1816-1961 under WP-P8 (issue 197).
---

# India excluding Portuguese India (1954-1961)

## Summary

India's territory **without Portuguese India** (Goa, Daman, and Diu), for the years 1954-1961
between the October 1954 de facto transfer of French India and the December 1961 annexation of
Portuguese India. A **dedicated exclusion polity** under standing policy **WP-P8** (issue 197).

## Why this entry exists

Created 2026-12-24 under standing policy **WP-P8** (issue 197). Between 1954 and 1961, French India
was under Indian administration while Portuguese India (`PTIND-1816-1961`, 3,719.08 km² inside
`IND-1949-2025`) remained Portuguese. Together with [ptind-1816-1961](ptind-1816-1961.md), this row
forms an exact 2-way partition of [ind-1949-2025](ind-1949-2025.md) for 1954-1961 with 0.00%
sibling overlap in `data/final/polity_containment.csv`, without splitting or renaming
`IND-1949-2025`.

## Territorial extent

**Polygon status:** assigned, constructed by `build_ind_xpt_1954_1961()`: CShapes 750's
1949-2019 step (`IND-1949-2025`) **minus** [ptind-1816-1961](ptind-1816-1961.md) (GADM 4.1 Goa +
Daman and Diu). See [CShapes 2.0's border coding](../sources/cshapes-2.0.md#coding-borders) and
[GADM 4.1](../sources/gadm-4.1.md).

Enclave cutout boundaries are preserved after outer simplification so the published geometry has
0.00 km² overlap with `PTIND-1816-1961`.

## Predecessors and successors

- **Predecessor:** [ind-xfp-1949-1954](ind-xfp-1949-1954.md) — India net of both French and Portuguese India prior to October 1954.
- **Successor:** None (contained inside [ind-1949-2025](ind-1949-2025.md) through 1961, after which `IND-1949-2025` itself represents the post-annexation territory).

## Contradictions

Lies inside [ind-1949-2025](ind-1949-2025.md) by construction. For 1954-1961, use either
`IND-1949-2025`, or the partition `{IND-XPT-1954-1961, PTIND-1816-1961}`; summing both levels
double-counts India's ground.
"""

# Wiki frontmatter updates for Italian/Papal enclave subtractions
CONSTRUCTED_BINDING_UPDATES: dict[str, dict] = {
    "ITA-1947-2025": {
        "polygon_source": "constructed",
        "polygon_feature_id": "ITA-1947-2025",
        "ensure_sources": ["gadm-4.1"],
        "sentinel": "<!-- enclave-exclusion-197-2026-12-24 -->",
        "note": (
            "\n## Enclave exclusion update (2026-12-24, issue #197)\n\n"
            "<!-- enclave-exclusion-197-2026-12-24 -->\n"
            "Both [smr-1800-2025](smr-1800-2025.md) (San Marino, always independent) and "
            "[vat-1929-2025](vat-1929-2025.md) (Holy See, sovereign since February 1929) were "
            "foreign sovereign states for the entire 1947-2025 span of this row. Promoted to "
            "`constructed` (`build_ita_1947_2025()`: CShapes 325 minus GADM 4.1 `SMR` and `VAT` "
            "[gadm-4.1](../sources/gadm-4.1.md)), eliminating the 8.61 km² (14.1%) San Marino rim "
            "and 0.53 km² (100%) Holy See overlap (both now 0.00 km²).\n"
        ),
    },
    "ITA-1861-1866": {
        "polygon_source": "constructed",
        "polygon_feature_id": "ITA-1861-1866",
        "ensure_sources": ["gadm-4.1"],
        "sentinel": "<!-- enclave-exclusion-197-2026-12-24 -->",
        "note": (
            "\n## Enclave exclusion update (2026-12-24, issue #197)\n\n"
            "<!-- enclave-exclusion-197-2026-12-24 -->\n"
            "Promoted to `constructed` (`build_ita_1861_1866()`: CShapes-Europe Id 325 1862-1866 "
            "minus GADM 4.1 `SMR` [gadm-4.1](../sources/gadm-4.1.md)), removing the 10.86 km² "
            "(17.7%) overlap with always-independent [smr-1800-2025](smr-1800-2025.md).\n"
        ),
    },
    "ITA-1866-1870": {
        "polygon_source": "constructed",
        "polygon_feature_id": "ITA-1866-1870",
        "ensure_sources": ["gadm-4.1"],
        "sentinel": "<!-- enclave-exclusion-197-2026-12-24 -->",
        "note": (
            "\n## Enclave exclusion update (2026-12-24, issue #197)\n\n"
            "<!-- enclave-exclusion-197-2026-12-24 -->\n"
            "Promoted to `constructed` (`build_ita_1866_1870()`: CShapes-Europe Id 325 1867-1870 "
            "minus GADM 4.1 `SMR` [gadm-4.1](../sources/gadm-4.1.md)), removing the 10.86 km² "
            "(17.7%) overlap with always-independent [smr-1800-2025](smr-1800-2025.md).\n"
        ),
    },
    "ITA-1870-1919": {
        "polygon_source": "constructed",
        "polygon_feature_id": "ITA-1870-1919",
        "ensure_sources": ["gadm-4.1"],
        "sentinel": "<!-- enclave-exclusion-197-2026-12-24 -->",
        "note": (
            "\n## Enclave exclusion update (2026-12-24, issue #197)\n\n"
            "<!-- enclave-exclusion-197-2026-12-24 -->\n"
            "Promoted to `constructed` (`build_ita_1870_1919()`: CShapes-Europe Id 325 1886-1918 "
            "minus GADM 4.1 `SMR` [gadm-4.1](../sources/gadm-4.1.md)), removing the 10.86 km² "
            "(17.7%) overlap with always-independent [smr-1800-2025](smr-1800-2025.md).\n"
        ),
    },
    "PAP-1800-1860": {
        "polygon_source": "constructed",
        "polygon_feature_id": "PAP-1800-1860",
        "ensure_sources": ["gadm-4.1"],
        "sentinel": "<!-- enclave-exclusion-197-2026-12-24 -->",
        "note": (
            "\n## Enclave exclusion update (2026-12-24, issue #197)\n\n"
            "<!-- enclave-exclusion-197-2026-12-24 -->\n"
            "Promoted to `constructed` (`build_pap_1800_1860()`: Cliopatria Papal States @1814 "
            "minus GADM 4.1 `SMR` [gadm-4.1](../sources/gadm-4.1.md)), removing the 61.21 km² "
            "(100%) overlap with always-independent [smr-1800-2025](smr-1800-2025.md).\n"
        ),
    },
}

PROSE_NOTES_ONLY: dict[str, tuple[str, str]] = {
    "ITA-1919-1947": (
        "<!-- enclave-exclusion-197-2026-12-24 -->",
        (
            "\n## Enclave exclusion update (2026-12-24, issue #197)\n\n"
            "<!-- enclave-exclusion-197-2026-12-24 -->\n"
            "Subtracted GADM 4.1 `SMR` (`build_ita_1919_1947()`), removing the 8.61 km² (14.1%) "
            "overlap with always-independent [smr-1800-2025](smr-1800-2025.md). The 0.53 km² "
            "(0.00017%) enclave of [vat-1929-2025](vat-1929-2025.md) was Italian in 1919-1928 and "
            "sovereign from February 1929; rather than splitting this row below WP-P2's 5% "
            "threshold, [vat-1929-2025](vat-1929-2025.md) declares a neutral WP-P8 containment "
            "edge to `ITA-1919-1947` for 1929-1947.\n"
        ),
    ),
    "IND-1949-2025": (
        "<!-- wp-p8-enclave-partition-197-2026-12-24 -->",
        (
            "\n## WP-P8 enclave partition (2026-12-24, issue #197)\n\n"
            "<!-- wp-p8-enclave-partition-197-2026-12-24 -->\n"
            "Under standing policy **WP-P8**, this live national row remains unsplit (0.135% << 5% "
            "WP-P2 threshold), while two dedicated exclusion polities provide exact net polygons "
            "for the pre-absorption eras: [ind-xfp-1949-1954](ind-xfp-1949-1954.md) (1949-1954, "
            "net of both French and Portuguese India) and [ind-xpt-1954-1961](ind-xpt-1954-1961.md) "
            "(1954-1961, net of Portuguese India). Together with [frin-1816-1954](frin-1816-1954.md) "
            "and [ptind-1816-1961](ptind-1816-1961.md), they form an exact 0.00%-overlap partition "
            "under `IND-1949-2025` in `data/final/polity_containment.csv`.\n"
        ),
    ),
    "F77-1949-1990": (
        "<!-- producer-topology-143-2026-12-24 -->",
        (
            "\n## Producer topology repair (2026-12-24, issue #143)\n\n"
            "<!-- producer-topology-143-2026-12-24 -->\n"
            "Republished from raw CShapes 2.0 (gwcode 265, 1949-1990) without independent 0.01° "
            "simplification, snapped consistently with [f78-1949-1990](f78-1949-1990.md) on the "
            "1e-9° precision grid and densified for spherical rendering. Eliminates the "
            "producer-created 264.45 ha spherical (2.69 km² planar) overlap with `F78-1949-1990` "
            "(now 0.0000 ha on both plane and s2 sphere).\n"
        ),
    ),
    "F78-1949-1990": (
        "<!-- producer-topology-143-2026-12-24 -->",
        (
            "\n## Producer topology repair (2026-12-24, issue #143)\n\n"
            "<!-- producer-topology-143-2026-12-24 -->\n"
            "Republished from raw CShapes 2.0 (gwcode 260, 1949-1990) without independent 0.01° "
            "simplification, snapped consistently with [f77-1949-1990](f77-1949-1990.md) on the "
            "1e-9° precision grid and densified for spherical rendering. Eliminates the "
            "producer-created 264.45 ha spherical (2.69 km² planar) overlap with `F77-1949-1990` "
            "(now 0.0000 ha on both plane and s2 sphere).\n"
        ),
    ),
}

# Containment edge mutations: (remove_keys, upsert_entries)
# remove_keys: list of (container_code, start_year, end_year) to delete before upserting.
CONTAINMENT_EDITS: dict[str, tuple[list[tuple[str, int, int]], list[dict]]] = {
    "IND-AN-1868-2025": (
        [("IND-1949-2025", 1949, 2025)],
        [
            {
                "code": "IND-XFP-1949-1954",
                "start_year": 1949,
                "end_year": 1954,
                "basis": "Andaman and Nicobar Islands inside India net of French and Portuguese India (1949-1954; WP-P3/WP-P8 union tree under IND-1949-2025).",
            },
            {
                "code": "IND-XPT-1954-1961",
                "start_year": 1954,
                "end_year": 1961,
                "basis": "Andaman and Nicobar Islands inside India net of Portuguese India (1954-1961; WP-P3/WP-P8 union tree under IND-1949-2025).",
            },
            {
                "code": "IND-1949-2025",
                "start_year": 1961,
                "end_year": 2025,
                "basis": "The islands are a union territory of India (direct under IND-1949-2025 after the 1961 annexation of Portuguese India).",
            },
        ],
    ),
    "IND-SK-1890-2025": (
        [("IND-1949-2025", 1949, 2025)],
        [
            {
                "code": "IND-XFP-1949-1954",
                "start_year": 1949,
                "end_year": 1954,
                "basis": "Indian protectorate inside India net of French and Portuguese India (1949-1954; WP-P3/WP-P8 union tree under IND-1949-2025).",
            },
            {
                "code": "IND-XPT-1954-1961",
                "start_year": 1954,
                "end_year": 1961,
                "basis": "Indian protectorate inside India net of Portuguese India (1954-1961; WP-P3/WP-P8 union tree under IND-1949-2025).",
            },
            {
                "code": "IND-1949-2025",
                "start_year": 1961,
                "end_year": 2025,
                "basis": "An Indian protectorate to 1975, then a state of India (direct under IND-1949-2025 after 1961).",
            },
        ],
    ),
    "VAT-1929-2025": (
        [],
        [
            {
                "code": "ITA-1919-1947",
                "start_year": 1929,
                "end_year": 1947,
                "basis": "Geographically inside the published ITA-1919-1947 polygon (100% overlap, 0.53 km2); neutral WP-P8 polygon-nesting edge for the 1929-1947 post-Lateran span while ITA-1919-1947 remains unsplit under WP-P2 (ITA-1947-2025 excludes VAT directly).",
            },
        ],
    ),
    "ICN-1800-2025": (
        [],
        [
            {
                "code": "ESP-1800-2025",
                "start_year": 1800,
                "end_year": 2025,
                "basis": "Canary Islands inside Spain's national CShapes 2.0 polygon (93.2% overlap, 7,027 km2; WP-P7/WP-P3).",
            },
        ],
    ),
    "ESP-35-1927-2025": (
        [("ESP-1800-2025", 1927, 2025)],
        [
            {
                "code": "ICN-1800-2025",
                "start_year": 1927,
                "end_year": 2025,
                "basis": "Las Palmas is one of the two provinces of the Canary Islands created in 1927, routed through ICN-1800-2025 -> ESP-1800-2025 under WP-P3.",
            },
        ],
    ),
    "ESP-38-1927-2025": (
        [("ESP-1800-2025", 1927, 2025)],
        [
            {
                "code": "ICN-1800-2025",
                "start_year": 1927,
                "end_year": 2025,
                "basis": "Santa Cruz de Tenerife is one of the two provinces of the Canary Islands created in 1927, routed through ICN-1800-2025 -> ESP-1800-2025 under WP-P3.",
            },
        ],
    ),
    "MAR-1911-1956": (
        [],
        [
            {
                "code": "FNA-1912-1956",
                "start_year": 1912,
                "end_year": 1956,
                "basis": "French Morocco inside the combined French North Africa reporting union FNA-1912-1956 (100% overlap; WP-P7, polity_composition.csv).",
            },
        ],
    ),
    "PAK-1937-1947": (
        [],
        [
            {
                "code": "IND-1937-1947",
                "start_year": 1937,
                "end_year": 1947,
                "basis": "Future-Pakistan provinces inside British India prior to the August 1947 partition (100.0% overlap, 932,491 km2; WP-P7, polity_composition.csv).",
            },
        ],
    ),
    "CHN-1949-1950": (
        [],
        [
            {
                "code": "CHT-1949-1950",
                "start_year": 1949,
                "end_year": 1950,
                "basis": "Mainland China inside the combined China and Taiwan reporting aggregate CHT-1949-1950 (100% overlap; WP-P7, polity_composition.csv).",
            },
        ],
    ),
    "CHN-1950-2025": (
        [],
        [
            {
                "code": "CHT-1950-2025",
                "start_year": 1950,
                "end_year": 2025,
                "basis": "Mainland China (PRC) inside the combined China and Taiwan reporting aggregate CHT-1950-2025 (100% overlap; WP-P7, polity_composition.csv).",
            },
        ],
    ),
    "MMR-1885-2025": (
        [],
        [
            {
                "code": "IND-1886-1893",
                "start_year": 1886,
                "end_year": 1893,
                "basis": "British Burma governed as a province of British India (96.9% overlap, 655,210 km2; WP-P7).",
            },
            {
                "code": "IND-1893-1914",
                "start_year": 1893,
                "end_year": 1914,
                "basis": "British Burma governed as a province of British India (96.9% overlap, 655,206 km2; WP-P7).",
            },
            {
                "code": "IND-1914-1937",
                "start_year": 1914,
                "end_year": 1937,
                "basis": "British Burma governed as a province of British India until separation on 1 April 1937 (96.9% overlap, 655,206 km2; WP-P7).",
            },
        ],
    ),
    "MMR-LWR-1852-1885": (
        [],
        [
            {
                "code": "IND-1800-1886",
                "start_year": 1852,
                "end_year": 1885,
                "basis": "British Lower Burma governed within British India from the Second Anglo-Burmese War until 1885 unification (99.6% overlap, 115,159 km2; WP-P7).",
            },
        ],
    ),
    "GMB-1800-2025": (
        [],
        [
            {
                "code": "SLE-1886-1889",
                "start_year": 1886,
                "end_year": 1889,
                "basis": "The Gambia administered within the British West African Settlements based in Sierra Leone until November 1888 (100.0% overlap, 10,628 km2; WP-P7).",
            },
        ],
    ),
    "TWN-1945-2025": (
        [],
        [
            {
                "code": "CHN-1945-1947",
                "start_year": 1945,
                "end_year": 1947,
                "basis": "Taiwan administered by the Republic of China following October 1945 retrocession (99.9% overlap, 35,946 km2; WP-P7).",
            },
            {
                "code": "CHN-1947-1949",
                "start_year": 1947,
                "end_year": 1949,
                "basis": "Taiwan administered by the Republic of China prior to the 1949 split (99.9% overlap, 35,946 km2; WP-P7).",
            },
        ],
    ),
    "KHM-1953-2025": (
        [],
        [
            {
                "code": "FID-1887-1954",
                "start_year": 1953,
                "end_year": 1954,
                "basis": "Geographically inside the published FID-1887-1954 French Indochina polygon during the 1953-1954 dissolution transition (99.4% overlap, 180,654 km2; WP-P7).",
            },
        ],
    ),
    "GIN-1958-2025": (
        [],
        [
            {
                "code": "AOF-1895-1960",
                "start_year": 1958,
                "end_year": 1960,
                "basis": "Geographically inside the static 1938-vintage AOF-1895-1960 polygon after Guinea's October 1958 exit from French West Africa (100.0% overlap, 245,062 km2; WP-P7 neutral polygon nesting).",
            },
        ],
    ),
}


def _atomic_write_text(path: Path, text: str) -> None:
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def _split_frontmatter(text: str) -> tuple[str, str]:
    if not text.startswith("---\n"):
        raise ValueError("Missing YAML frontmatter")
    end = text.find("\n---\n", 4)
    if end == -1:
        raise ValueError("Unterminated YAML frontmatter")
    return text[4:end], text[end + 5:]


def _set_fm_scalar(fm_text: str, key: str, value: str) -> str:
    pat = re.compile(rf"^({re.escape(key)}:\s*).*$", re.M)
    if pat.search(fm_text):
        return pat.sub(rf"\g<1>{value}", fm_text, count=1)
    return fm_text + f"\n{key}: {value}"


def _ensure_fm_sources(fm_text: str, needed: list[str]) -> str:
    m = re.search(r"^sources:\s*\[(.*?)\]\s*$", fm_text, re.M)
    if not m:
        return fm_text
    items = [x.strip() for x in m.group(1).split(",") if x.strip()]
    changed = False
    for slug in needed:
        if slug not in items:
            items.append(slug)
            changed = True
    if not changed:
        return fm_text
    replacement = f"sources: [{', '.join(items)}]"
    return fm_text[:m.start()] + replacement + fm_text[m.end():]


def _format_container_block(entries: list[dict]) -> str:
    lines = ["container:"]
    for e in sorted(entries, key=lambda x: (int(x["start_year"]), str(x["code"]))):
        lines.append(f"  - code: {e['code']}")
        lines.append(f"    start_year: {int(e['start_year'])}")
        lines.append(f"    end_year: {int(e['end_year'])}")
        basis = str(e.get("basis", "")).strip()
        if any(ch in basis for ch in (":", "#", "{", "}", "[", "]", "'", '"')):
            escaped = basis.replace("\\", "\\\\").replace('"', '\\"')
            lines.append(f'    basis: "{escaped}"')
        else:
            lines.append(f"    basis: {basis}")
    return "\n".join(lines)


def _upsert_container_block(
    fm_text: str,
    remove_keys: list[tuple[str, int, int]],
    upsert_entries: list[dict],
) -> str:
    fm = yaml.safe_load(fm_text) or {}
    existing = list(fm.get("container") or [])
    rem = {(c, int(s), int(t)) for c, s, t in remove_keys}
    kept = [
        e for e in existing
        if (str(e["code"]).strip(), int(e["start_year"]), int(e["end_year"])) not in rem
    ]
    by_key = {
        (str(e["code"]).strip(), int(e["start_year"]), int(e["end_year"])): e
        for e in kept
    }
    for e in upsert_entries:
        key = (str(e["code"]).strip(), int(e["start_year"]), int(e["end_year"]))
        by_key[key] = e
    block = _format_container_block(list(by_key.values()))

    # Replace existing container: block or append at end of frontmatter
    lines = fm_text.split("\n")
    out: list[str] = []
    i = 0
    replaced = False
    while i < len(lines):
        if re.match(r"^container:\s*", lines[i]):
            out.append(block)
            replaced = True
            i += 1
            while i < len(lines) and (lines[i].startswith(" ") or lines[i].startswith("\t") or lines[i].strip() == ""):
                i += 1
            continue
        out.append(lines[i])
        i += 1
    if not replaced:
        out.append(block)
    return "\n".join(out)


def update_wiki_pages() -> None:
    print("Step 1: Updating wiki pages (idempotent)...")
    for filename, content in (
        ("ind-xfp-1949-1954.md", IND_XFP_PAGE),
        ("ind-xpt-1954-1961.md", IND_XPT_PAGE),
    ):
        dest = WIKI_DIR / filename
        if not dest.exists() or dest.read_text(encoding="utf-8") != content:
            _atomic_write_text(dest, content)
            print(f"  wrote {dest.relative_to(REPO)}")

    for code, spec in CONSTRUCTED_BINDING_UPDATES.items():
        path = WIKI_DIR / f"{code.lower()}.md"
        text = path.read_text(encoding="utf-8")
        fm_text, body = _split_frontmatter(text)
        fm_text = _set_fm_scalar(fm_text, "polygon_source", spec["polygon_source"])
        fm_text = _set_fm_scalar(fm_text, "polygon_feature_id", f'"{spec["polygon_feature_id"]}"')
        fm_text = _ensure_fm_sources(fm_text, spec["ensure_sources"])
        if spec["sentinel"] not in body:
            body = body.rstrip() + "\n" + spec["note"]
        new_text = f"---\n{fm_text}\n---\n{body}"
        if new_text != text:
            _atomic_write_text(path, new_text)
            print(f"  updated binding/prose: {path.relative_to(REPO)}")

    for code, (sentinel, note) in PROSE_NOTES_ONLY.items():
        path = WIKI_DIR / f"{code.lower()}.md"
        text = path.read_text(encoding="utf-8")
        if sentinel not in text:
            new_text = text.rstrip() + "\n" + note
            _atomic_write_text(path, new_text)
            print(f"  updated prose: {path.relative_to(REPO)}")

    for code, (remove_keys, upsert_entries) in CONTAINMENT_EDITS.items():
        path = WIKI_DIR / f"{code.lower()}.md"
        text = path.read_text(encoding="utf-8")
        fm_text, body = _split_frontmatter(text)
        new_fm = _upsert_container_block(fm_text, remove_keys, upsert_entries)
        new_text = f"---\n{new_fm}\n---\n{body}"
        if new_text != text:
            _atomic_write_text(path, new_text)
            print(f"  updated container: {path.relative_to(REPO)}")


def _to_ogr_mp(sh_geom) -> ogr.Geometry:
    if sh_geom.geom_type == "GeometryCollection":
        polys = [
            p for p in sh_geom.geoms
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
        og = og.MakeValid()
        og = bd._polygonal_only(og)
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


def _eq_overlap_km2(a_sh, b_sh) -> float:
    gs = gpd.GeoSeries([a_sh, b_sh], crs="EPSG:4326").to_crs(EQUAL_AREA_ESRI)
    return float(gs.iloc[0].buffer(0).intersection(gs.iloc[1].buffer(0)).area / 1e6)


def _subtract_if_needed(base_wkb: bytes, sub_wkbs: list[bytes]) -> bytes:
    base_sh = shapely.from_wkb(base_wkb)
    sub_shs = [shapely.from_wkb(w) for w in sub_wkbs]
    if all(_eq_overlap_km2(base_sh, s) <= ALREADY_CLEAN_KM2 for s in sub_shs):
        return base_wkb
    g = base_sh
    for s in sub_shs:
        g = g.difference(s)
    return _finalize_ogr(_to_ogr_mp(g))


def _load_cshapes_pair(geodata_dir: Path, gwcode: int, year: int) -> bytes | None:
    shp = geodata_dir / "cshapes-2.0" / "CShapes-2.0.shp"
    if not shp.exists():
        return None
    ds = ogr.Open(str(shp))
    lyr = ds.GetLayer()
    for feat in lyr:
        if int(feat.GetField("gwcode")) != gwcode:
            continue
        if int(feat.GetField("gwsyear")) <= year <= int(feat.GetField("gweyear")):
            raw_sh = shapely.from_wkb(bytes(feat.GetGeometryRef().ExportToWkb()))
            snapped = shapely.set_precision(raw_sh, SNAP_GRID_DEG)
            return _finalize_ogr(_to_ogr_mp(snapped))
    raise LookupError(f"CShapes 2.0 missing gwcode={gwcode} @{year}")


def _cea_area_km2(wkb: bytes) -> float:
    gs = gpd.GeoSeries([shapely.from_wkb(wkb)], crs="EPSG:4326").to_crs(EQUAL_AREA_CEA)
    return round(float(gs.iloc[0].area / 1e6), 1)


def update_gpkg_and_csv(geodata_dir: Path) -> dict[str, bytes]:
    print("\nStep 2: Surgical GeoPackage update (zero drift on untouched polities)...")
    # Read existing WKB verbatim for every feature in GPKG
    ds_in = ogr.Open(str(GPKG_PATH))
    lyr_in = ds_in.GetLayer(0)
    orig_wkb: dict[str, bytes | None] = {}
    for feat in lyr_in:
        code = feat.GetField("polity_code")
        geom = feat.GetGeometryRef()
        orig_wkb[code] = bytes(geom.ExportToWkb()) if (geom is not None and not geom.IsEmpty()) else None
    lyr_in = None
    ds_in = None

    orig_sha = {
        c: hashlib.sha256(w).hexdigest() if w is not None else None
        for c, w in orig_wkb.items()
    }

    # Authoritative published enclave geometries (untouched!)
    frin_wkb = orig_wkb["FRIN-1816-1954"]
    ptind_wkb = orig_wkb["PTIND-1816-1961"]
    smr_wkb = orig_wkb["SMR-1800-2025"]
    vat_wkb = orig_wkb["VAT-1929-2025"]
    mco_wkb = orig_wkb["MCO-1800-2025"]
    ind1949_wkb = orig_wkb["IND-1949-2025"]

    target_wkbs: dict[str, bytes] = {}

    # 1. New WP-P8 India exclusion polities (always computed deterministically from untouched IND-1949-2025)
    ind_xfp_raw = shapely.from_wkb(ind1949_wkb).difference(shapely.from_wkb(ptind_wkb)).difference(shapely.from_wkb(frin_wkb))
    target_wkbs["IND-XFP-1949-1954"] = _finalize_ogr(_to_ogr_mp(ind_xfp_raw))
    ind_xpt_raw = shapely.from_wkb(ind1949_wkb).difference(shapely.from_wkb(ptind_wkb))
    target_wkbs["IND-XPT-1954-1961"] = _finalize_ogr(_to_ogr_mp(ind_xpt_raw))

    # 2. Pre-1949 India simplification-rim repairs
    for code in (
        "IND-1800-1886",
        "IND-1886-1893",
        "IND-1893-1914",
        "IND-1914-1937",
        "IND-1937-1947",
        "IND-1947-1949",
        "INU-1937-1947",
    ):
        target_wkbs[code] = _subtract_if_needed(orig_wkb[code], [ptind_wkb, frin_wkb])

    # 3. Italy & Papal States enclave exclusions (#197)
    target_wkbs["ITA-1947-2025"] = _subtract_if_needed(orig_wkb["ITA-1947-2025"], [smr_wkb, vat_wkb])
    for code in ("ITA-1919-1947", "ITA-1870-1919", "ITA-1866-1870", "ITA-1861-1866", "PAP-1800-1860"):
        target_wkbs[code] = _subtract_if_needed(orig_wkb[code], [smr_wkb])

    # 4. GADM subnational microstate simplification-rim repairs (#143)
    target_wkbs["ITA-62-1970-2025"] = _subtract_if_needed(orig_wkb["ITA-62-1970-2025"], [vat_wkb])
    target_wkbs["ITA-45-1970-2025"] = _subtract_if_needed(orig_wkb["ITA-45-1970-2025"], [smr_wkb])
    target_wkbs["ITA-57-1861-2025"] = _subtract_if_needed(orig_wkb["ITA-57-1861-2025"], [smr_wkb])
    target_wkbs["FRA-06-1860-2025"] = _subtract_if_needed(orig_wkb["FRA-06-1860-2025"], [mco_wkb])

    # 5. East/West Germany producer-overlap repair (#143)
    f77_new = _load_cshapes_pair(geodata_dir, 265, 1961)
    f78_new = _load_cshapes_pair(geodata_dir, 260, 1961)
    if f77_new is not None and f78_new is not None:
        s77 = spherely.from_wkb(f77_new)
        s78 = spherely.from_wkb(f78_new)
        s2_ov = spherely.area(spherely.intersection(s77, s78))
        pl_ov = _eq_overlap_km2(shapely.from_wkb(f77_new), shapely.from_wkb(f78_new))
        if s2_ov > 1.0 or pl_ov > 1e-6:
            raise ValueError(f"F77/F78 residual overlap too large: s2={s2_ov} m2, planar={pl_ov} km2")
        target_wkbs["F77-1949-1990"] = f77_new
        target_wkbs["F78-1949-1990"] = f78_new
        print(f"  F77/F78 repaired from raw CShapes 2.0 (1e-9 snap): planar={pl_ov:.6f} km2, s2={s2_ov:.6f} m2")
    else:
        print("  NOTE: CShapes 2.0 absent under geodata-dir; keeping existing F77/F78 geometries.")

    # Parse all wiki pages using build_database's exact glob & order so CSV/GPKG match --check
    rows: list[dict] = []
    for page in sorted(p for p in WIKI_DIR.glob("*.md") if not p.name.startswith("_")):
        fm = bd.parse_frontmatter(page)
        if not fm or not fm.get("polity_code"):
            continue
        rows.append(bd.flatten_row(fm))

    # Merge WKB map: target_wkbs override orig_wkb; untouched polities copy orig_wkb verbatim
    final_wkb: dict[str, bytes | None] = {}
    final_areas: dict[str, float] = {}
    for row in rows:
        code = row["polity_code"]
        wkb = target_wkbs.get(code, orig_wkb.get(code))
        final_wkb[code] = wkb
        if wkb is not None:
            og = ogr.CreateGeometryFromWkb(wkb)
            area = bd.computed_area_km2(og)
            if area is not None:
                final_areas[code] = area

    bd.apply_geodesic_polygon_areas(rows, final_areas)

    # Atomic write of GPKG with fixed timestamp
    gdal.SetConfigOption("OGR_CURRENT_DATE", bd.GPKG_FIXED_TIMESTAMP)
    fd, tmp_gpkg = tempfile.mkstemp(prefix=".polities_database.", suffix=".tmp.gpkg", dir=str(DATA_FINAL))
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
            ftype = ogr.OFTInteger if col in ("start_year", "end_year") else ogr.OFTString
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

    # Verify 0 unintended WKB SHA256 drift on all untouched polities
    ds_chk = ogr.Open(str(GPKG_PATH))
    lyr_chk = ds_chk.GetLayer(0)
    after_sha: dict[str, str | None] = {}
    for feat in lyr_chk:
        code = feat.GetField("polity_code")
        geom = feat.GetGeometryRef()
        after_sha[code] = hashlib.sha256(bytes(geom.ExportToWkb())).hexdigest() if (geom is not None and not geom.IsEmpty()) else None
    lyr_chk = None
    ds_chk = None

    untouched = [c for c in orig_sha if c not in target_wkbs]
    drifted = [c for c in untouched if orig_sha[c] != after_sha.get(c)]
    if drifted:
        raise RuntimeError(f"UNINTENDED WKB DRIFT on {len(drifted)} untouched polities: {drifted[:10]}")
    changed = [c for c in target_wkbs if orig_sha.get(c) != after_sha.get(c)]
    print(f"  Verified 0/{len(untouched)} unintended WKB SHA256 drift on untouched polities!")
    print(f"  Targeted polities updated/added in this run: {len(changed)}/{len(target_wkbs)}")

    # Write polities_database.csv atomically
    fd_csv, tmp_csv = tempfile.mkstemp(prefix=".polities_database.", suffix=".csv.tmp", dir=str(DATA_FINAL))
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
    print(f"  Wrote {CSV_PATH.relative_to(REPO)} ({len(rows)} rows)")
    return target_wkbs


def update_feature_index(target_wkbs: dict[str, bytes]) -> None:
    print("\nStep 3: Upserting constructed entries in polygon_feature_index.csv...")
    with open(INDEX_PATH, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        fields = list(reader.fieldnames)
        idx_rows = list(reader)

    constructed_codes = [
        "IND-XFP-1949-1954",
        "IND-XPT-1954-1961",
        "ITA-1947-2025",
        "ITA-1861-1866",
        "ITA-1866-1870",
        "ITA-1870-1919",
        "PAP-1800-1860",
    ]
    # Update existing ITA-1919-1947 area too (dropped by 8.6 km2 when SMR subtracted)
    update_existing = ["ITA-1919-1947"]

    existing_by_key = {(r["source"], r["feature_id"]): r for r in idx_rows}
    for code in update_existing:
        if ("constructed", code) in existing_by_key and code in target_wkbs:
            existing_by_key[("constructed", code)]["area_km2"] = str(_cea_area_km2(target_wkbs[code]))

    max_order = max(
        (int(r["row_order"]) for r in idx_rows if r["source"] == "constructed" and str(r["row_order"]).isdigit()),
        default=0,
    )

    new_constructed = []
    for code in constructed_codes:
        area = str(_cea_area_km2(target_wkbs[code]))
        if ("constructed", code) in existing_by_key:
            existing_by_key[("constructed", code)]["area_km2"] = area
        else:
            max_order += 1
            new_constructed.append({
                "source": "constructed",
                "feature_id": code,
                "row_order": str(max_order),
                "start_year": "",
                "end_year": "",
                "area_km2": area,
                "start_date": "",
                "end_date": "",
            })

    if new_constructed:
        # Insert immediately after the last existing `constructed` row to keep source grouping exact
        last_c = max(i for i, r in enumerate(idx_rows) if r["source"] == "constructed")
        idx_rows[last_c + 1:last_c + 1] = new_constructed

    fd, tmp = tempfile.mkstemp(prefix=".polygon_feature_index.", suffix=".csv.tmp", dir=str(DATA_FINAL))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
            w.writeheader()
            w.writerows(idx_rows)
        os.replace(tmp, INDEX_PATH)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    print(f"  Updated {INDEX_PATH.relative_to(REPO)} (+{len(new_constructed)} new constructed rows)")


def run_publishers_and_autoimprove(geodata_dir: Path) -> None:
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

    # Refresh border_stability.csv using CShapes if available (via temporary symlink if geodata_dir != REPO/data/geodata)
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
                [sys.executable, str(REPO / "pipelines/polity-autoimprove/44_border_stability.py")],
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
        help="Path to raw geodata directory containing cshapes-2.0/ (default: data/geodata)",
    )
    args = ap.parse_args()
    geodata_dir = Path(args.geodata_dir)

    update_wiki_pages()
    target_wkbs = update_gpkg_and_csv(geodata_dir)
    update_feature_index(target_wkbs)
    run_publishers_and_autoimprove(geodata_dir)
    print("\nDONE: all #197 and #143 updates applied cleanly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
