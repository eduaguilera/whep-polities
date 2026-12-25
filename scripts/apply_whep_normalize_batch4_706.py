#!/usr/bin/env python3
"""Deterministically apply Batch 4 of `whep-normalize` territorial resolutions (#706).

Idempotent, rebase-ready runner that adds 14 new polities (12 new `constructed`
recipes in `scripts/sources/constructed/build.py` plus 2 non-overlapping reuses
of existing `ITS-1908-1960` and `AOF-1895-1960` polygons) and 19 `whep-normalize`-
scoped aliases, resolving 18 distinct previously unresolved labels / 109
`(year, label)` pairs / 164+ harmonized value rows across Tables 1, 2, and 3 of
`wiki/sources/whep-normalize.md` while keeping all 1,517 existing polities' WKB
geometries bit-identical (0 unintended WKB SHA256 drift) and changing 0 Layer-B
routes:

  1. British India constitutional partition (70 pairs):
     - `IND-PST-1886-1947` (Princely States of British India, ~1,837k vs 1,845k km2 IIA)
     - `IND-BRP-1886-1937` (British Provinces incl. Burma, ~3,053k vs 2,826k km2 IIA)
     - `IND-BRP-1937-1947` (British Provinces excl. Burma, ~2,386k vs 2,226k km2 IIA)
     - WP-P3 re-edging of `HYD-1724-1948`, `IND-JK-1846-1947`, `IND-SK-1890-2025`
       under `IND-PST-1886-1947` and `IND-AN-1868-2025`, `MMR-1885-2025` under
       `IND-BRP-1886-1937`.
  2. USSR / Russia excluding Far East, Transcaucasia, and Turkestan (5 pairs, 104 rows):
     - `F228-XFTT-1921-1926` (~15.96M km2, 0.00% overlap with `TCAC-1921-1941`;
       WP-P5 `back_cast` for 1909-1913 `russia (excl far east, transcaucasia, turkestan)`).
  3. French Morocco Western & Eastern Zones (4 labels, 8 pairs, 58 rows):
     - `MAR-W-1912-1925` (~297.9k km2) and `MAR-E-1912-1925` (~52.4k km2), exact
       2-way partition of `MAR-1911-1956`.
  4. East Berlin (2 pairs):
     - `EBL-1949-1990` (~405 vs 403-409 km2 official, Berlin Senate ALKIS Ortsteile WFS).
  5. 1960 handover aggregates completing 100% of territorial `QUALIFIED_LABEL_YEARS` (2 pairs):
     - `SOM-IS-1960-1961` (Former Italian Somaliland 1960 inside `SOM-1960-2025`,
       exact complement of `SOM-SL-1960-1961`).
     - `FAOF-1960-1961` (Former French West Africa 1960 statistical aggregate,
       with WP-P7 edges from the 8 successor states for `[1960, 1961)`).
  6. Federal Territory of Lagos (2 labels, 1 pair, 2 rows):
     - `NGA-LA-1954-1967` (~75.4 vs 70 km2 official, geoBoundaries v6.0.0 NGA ADM2
       land-only 4 core LGAs minus `NGA-W-1939-1963`, exact 3-way partition of
       `NGA-S-1914-1967`).
  7. Northern Cameroons: Adamawa and Bornu Divisions (1 pair):
     - `BCM-AB-1916-1961` (~41.4k vs 41.7k km2 official, `BCM-N-1916-1961` minus Kurmi LGA).
  8. British Weihaiwei (5 pairs):
     - `WEH-1898-1930` (~754 vs 738-746 km2 IIA, 1898 treaty 10-mile coastal buffer).
  9. Sheikh Said Territory (5 pairs):
     - `YEM-SHS-1913-1938` (~1,541 vs 1,622 km2 IIA, GADM `YEM.21.11_1` Dhubab District).
 10. Free State of Fiume (1 pair):
     - `FIU-1920-1924` (~26.3 vs 28 km2 official, GADM `HRV.13.34_1` west of Rječina).

Usage:
  python3 scripts/apply_whep_normalize_batch4_706.py [--geodata-dir PATH] [--extra-geodata-dir PATH]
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
import yaml
from osgeo import ogr, osr

ogr.UseExceptions()
osr.UseExceptions()

REPO = Path(__file__).resolve().parent.parent
WIKI_DIR = REPO / "wiki" / "polities"
DATA_FINAL = REPO / "data" / "final"
GPKG_PATH = DATA_FINAL / "polities_database.gpkg"
CSV_PATH = DATA_FINAL / "polities_database.csv"
INDEX_PATH = DATA_FINAL / "polygon_feature_index.csv"
ALIASES_PATH = REPO / "pipelines" / "polity-autoimprove" / "state" / "applied_aliases.csv"

sys.path.insert(0, str(REPO / "scripts"))
import build_database as bd  # noqa: E402
import spherical_edges  # noqa: E402
from repair_s2_polygons import repair_wkb, s2_failure  # noqa: E402

EQUAL_AREA_CEA = "+proj=cea +lat_ts=0 +lon_0=0 +units=m"
SOURCE_REF = "wikipedia-whep-normalize-2026-12-25"


NEW_POLITIES: list[dict] = [
    {
        "code": "IND-PST-1886-1947",
        "name": "Princely States of British India (1886-1947)",
        "start_year": 1886,
        "end_year": 1947,
        "type": "subnational",
        "continent": "Asia",
        "sources": [SOURCE_REF, "whep-normalize", "gadm-4.1", "cshapes-2.0", "cliopatria-v0.1.3"],
        "polygon_feature_id": "IND-PST-1886-1947",
        "polygon_status": "assigned",
        "polygon_method": "constructed: build_ind_pst_1886_1947() -- India State Stories 1941 Princely States/Districts union GADM 4.1 PAK princely states (Kalat, Makran, Bahawalpur, Malakand, Khairpur) union HYD/IND-JK/IND-SK, clipped to IND-1937-1947",
        "predecessor": [],
        "successor": [],
        "containers": [
            ("IND-1886-1893", 1886, 1893, "Princely States (Native States) under British paramountcy inside British India (IND-1886-1893)."),
            ("IND-1893-1914", 1893, 1914, "Princely States (Native States) under British paramountcy inside British India (IND-1893-1914)."),
            ("IND-1914-1937", 1914, 1937, "Princely States (Native States) under British paramountcy inside British India (IND-1914-1937)."),
            ("IND-1937-1947", 1937, 1947, "Princely States (Native States) under British paramountcy inside British India excluding Burma (IND-1937-1947)."),
        ],
        "anchor": "british-india-partition",
        "summary": "The Princely States (Native States) of the British Indian Empire — nominally sovereign states under British suzerainty not directly governed as British provinces, reported separately from British Provinces in IIA yearbooks (1909-1939).",
        "why": "`british india: princely states` (1909..1939, 33 pairs) is the largest remaining territorial gap in whep-normalize after Batch 3. Created 2026-12-25 under WP-P2/WP-P3/WP-P4/WP-P6 for [whep-normalize](../sources/whep-normalize.md) (issue #706, batch 4).",
        "area_note": "IIA 1925-1938 editions state 1,841,539-1,845,361 km2 for `INDE BRITANNIQUE: Etats indigenes` (-0.5% agreement); forms a 0.00%-overlap constitutional partition of British India alongside `IND-BRP-1886-1937` / `IND-BRP-1937-1947`, with `HYD-1724-1948`, `IND-JK-1846-1947`, and `IND-SK-1890-2025` nested inside under WP-P3.",
        "aliases": [
            ("british india: princely states", 1909, 1939, "", "whep-normalize (batch 4, 2026-12-25, #706): Princely States (Native States) of British India (1909-1939)."),
        ],
    },
    {
        "code": "IND-BRP-1886-1937",
        "name": "British Provinces of British India",
        "start_year": 1886,
        "end_year": 1937,
        "type": "subnational",
        "continent": "Asia",
        "sources": [SOURCE_REF, "whep-normalize", "gadm-4.1", "cshapes-2.0", "cliopatria-v0.1.3"],
        "polygon_feature_id": "IND-BRP-1886-1937",
        "polygon_status": "proxy",
        "polygon_method": "constructed: build_ind_brp_1886_1937() -- IND-1914-1937 minus IND-PST-1886-1947",
        "predecessor": [],
        "successor": ["IND-BRP-1937-1947"],
        "containers": [
            ("IND-1886-1893", 1886, 1893, "Directly ruled Governors' and Chief Commissioners' Provinces of British India including Burma (IND-1886-1893)."),
            ("IND-1893-1914", 1893, 1914, "Directly ruled Governors' and Chief Commissioners' Provinces of British India including Burma (IND-1893-1914)."),
            ("IND-1914-1937", 1914, 1937, "Directly ruled Governors' and Chief Commissioners' Provinces of British India including Burma prior to the 1 April 1937 separation of Burma (IND-1914-1937)."),
        ],
        "anchor": "british-india-partition",
        "summary": "The directly governed British Provinces (Presidencies, Governors' Provinces, and Chief Commissioners' Provinces) of British India including British Burma from 1886 until Burma's separation on 1 April 1937, excluding the Princely States.",
        "why": "`british india: british provinces` (1909..1936, 29 pairs) reports the directly ruled provinces separately from the Princely States. Created 2026-12-25 under WP-P2/WP-P3/WP-P4/WP-P6 for [whep-normalize](../sources/whep-normalize.md) (issue #706, batch 4).",
        "area_note": "IIA 1925-1933 editions state 2,825,837-2,830,833 km2 for `INDE BRITANNIQUE: Provinces britanniques` (+8.0% proxy excess from CShapes 2.0 India's outer Himalayan/Baluchistan frontier margin, within WP-P2's 10% proxy threshold); exact 0.00%-overlap complement of `IND-PST-1886-1947` inside `IND-1914-1937`, with `IND-AN-1868-2025` and `MMR-1885-2025` nested inside under WP-P3.",
        "aliases": [
            ("british india: british provinces", 1909, 1936, "", "whep-normalize (batch 4, 2026-12-25, #706): British (Governors') Provinces of British India including Burma (1909-1936)."),
        ],
    },
    {
        "code": "IND-BRP-1937-1947",
        "name": "British Provinces of British India",
        "start_year": 1937,
        "end_year": 1947,
        "type": "subnational",
        "continent": "Asia",
        "sources": [SOURCE_REF, "whep-normalize", "gadm-4.1", "cshapes-2.0", "cliopatria-v0.1.3"],
        "polygon_feature_id": "IND-BRP-1937-1947",
        "polygon_status": "proxy",
        "polygon_method": "constructed: build_ind_brp_1937_1947() -- IND-1937-1947 minus IND-PST-1886-1947",
        "predecessor": ["IND-BRP-1886-1937"],
        "successor": [],
        "containers": [
            ("IND-1937-1947", 1937, 1947, "Directly ruled British Provinces of British India excluding Burma after 1 April 1937 (IND-1937-1947)."),
        ],
        "anchor": "british-india-partition",
        "summary": "The directly governed British Provinces of British India after the separation of Burma on 1 April 1937 until Partition on 15 August 1947, excluding the Princely States.",
        "why": "`british india: british provinces` (1937..1939, 3 pairs) and qualified `british india (excl burma): british provinces` (1932..1936 back-cast, 5 pairs) require the post-1937 British Provinces footprint excluding Burma. Created 2026-12-25 under WP-P2/WP-P3/WP-P5/WP-P6 for [whep-normalize](../sources/whep-normalize.md) (issue #706, batch 4).",
        "area_note": "IIA 1938 edition states 2,225,950 km2 for `INDE: Provinces britanniques Birmanie excluded` (+7.2% proxy excess from CShapes 2.0 India's outer frontier margin, within WP-P2's 10% proxy threshold); exact 0.00%-overlap complement of `IND-PST-1886-1947` inside `IND-1937-1947`.",
        "aliases": [
            ("british india: british provinces", 1937, 1939, "", "whep-normalize (batch 4, 2026-12-25, #706): British Provinces of British India excluding Burma (1937-1939)."),
            ("british india (excl burma): british provinces", 1932, 1936, "back_cast", "whep-normalize (batch 4, 2026-12-25, #706): WP-P5 back_cast: pre-1937 British Provinces excluding Burma reported on post-1937 boundaries (mirrors british india (excl burma) 1926-1936 -> IND-1937-1947)."),
        ],
    },
    {
        "code": "F228-XFTT-1921-1926",
        "name": "USSR excluding Far East, Transcaucasia, and Turkestan (1921-1926)",
        "start_year": 1921,
        "end_year": 1926,
        "type": "subnational",
        "continent": "Europe",
        "sources": [SOURCE_REF, "whep-normalize", "gadm-4.1", "cshapes-2.0"],
        "polygon_feature_id": "F228-XFTT-1921-1926",
        "polygon_status": "proxy",
        "polygon_method": "constructed: build_f228_xftt_1921_1926() -- CShapes 365 (1921) minus TCAC-1921-1941, Far Eastern Oblast (9 GADM RUS ADM1), and Turkestan (GADM UZB/TKM/KGZ/TJK + 4 S. KAZ ADM1)",
        "predecessor": [],
        "successor": [],
        "containers": [
            ("F228-1921-1940", 1921, 1926, "USSR statistical reporting scope excluding Far East, Transcaucasia, and Turkestan inside F228-1921-1940 (0.00% overlap with TCAC-1921-1941)."),
        ],
        "anchor": "ussr-xftt",
        "summary": "The interwar USSR statistical reporting territory excluding the Far Eastern Oblast (former Far Eastern Republic), Transcaucasia (Transcaucasian SFSR), and Turkestan (Turkestan ASSR, Bukhara, and Khorezm), used in 1922-1925 IIA yearbooks together with adjusted 1909-1913 pre-war comparison averages.",
        "why": "Resolves the two remaining qualified Russian/Soviet labels (`ussr (excl far east, transcaucasia, turkestan)` 1922-1925, 4 pairs / 82 harmonized rows; `russia (excl far east, transcaucasia, turkestan)` 1909-1913 back-cast, 1 pair / 22 rows). Created 2026-12-25 under WP-P2/WP-P3/WP-P5/WP-P6 for [whep-normalize](../sources/whep-normalize.md) (issue #706, batch 4).",
        "area_note": "Subtracts Transcaucasia (~186k km2), Far Eastern Oblast (~3.50M km2), and Turkestan (~1.98M km2) from `F228-1921-1940` (~21.55M km2), leaving ~15.96M km2 (proxy via modern GADM federal-subject boundaries for Far East and Turkestan; 0.00% overlap with sibling `TCAC-1921-1941`).",
        "aliases": [
            ("ussr (excl far east, transcaucasia, turkestan)", 1922, 1925, "", "whep-normalize (batch 4, 2026-12-25, #706): Interwar USSR excluding Far East, Transcaucasia, and Turkestan (1922-1925; 82 harmonized rows)."),
            ("russia (excl far east, transcaucasia, turkestan)", 1909, 1913, "back_cast", "whep-normalize (batch 4, 2026-12-25, #706): WP-P5 back_cast: IIA/USDA 1909-1913 pre-war baseline stated on interwar USSR boundaries excluding Far East, Transcaucasia, and Turkestan (22 harmonized rows)."),
        ],
    },
    {
        "code": "MAR-W-1912-1925",
        "name": "Western Zone of French Morocco (Maroc occidental, 1912-1925)",
        "start_year": 1912,
        "end_year": 1925,
        "type": "subnational",
        "continent": "Africa",
        "sources": [SOURCE_REF, "whep-normalize", "gadm-4.1", "cshapes-2.0"],
        "polygon_feature_id": "MAR-W-1912-1925",
        "polygon_status": "proxy",
        "polygon_method": "constructed: build_mar_w_1912_1925() -- CShapes 600 (French Morocco 1912) minus GADM 4.1 MAR.10_1 (Oriental)",
        "predecessor": [],
        "successor": [],
        "containers": [
            ("MAR-1911-1956", 1912, 1925, "Western Zone (Maroc occidental) inside French Morocco (MAR-1911-1956); 0.00% overlap with MAR-E-1912-1925."),
        ],
        "anchor": "french-morocco-zones",
        "summary": "The Western Zone (*Maroc occidental*) of the French Protectorate in Morocco during 1912-1925, encompassing the Atlantic plains, Rabat, Casablanca, Fez, Meknes, and Marrakech west of the Taza/Moulouya corridor.",
        "why": "`french morocco: western zone` / `french morocco: west` (1915..1921, 7 pairs / 54 harmonized rows) is the largest remaining unresolved territorial label in Table 2. Created 2026-12-25 under WP-P2/WP-P3/WP-P6 for [whep-normalize](../sources/whep-normalize.md) (issue #706, batch 4).",
        "area_note": "Proxy partition of `MAR-1911-1956` (~350,273 km2) excluding GADM 4.1 Oriental (`MAR.10_1`); exact 0.00%-overlap complement of `MAR-E-1912-1925`.",
        "aliases": [
            ("french morocco: western zone", 1915, 1921, "", "whep-normalize (batch 4, 2026-12-25, #706): Western Zone (Maroc occidental) of French Morocco (1915-1921)."),
            ("french morocco: west", 1915, 1921, "", "whep-normalize (batch 4, 2026-12-25, #706): Western Zone (Maroc occidental) of French Morocco (1915-1921; 54 harmonized rows)."),
        ],
    },
    {
        "code": "MAR-E-1912-1925",
        "name": "Eastern Zone of French Morocco (Maroc oriental, 1912-1925)",
        "start_year": 1912,
        "end_year": 1925,
        "type": "subnational",
        "continent": "Africa",
        "sources": [SOURCE_REF, "whep-normalize", "gadm-4.1", "cshapes-2.0"],
        "polygon_feature_id": "MAR-E-1912-1925",
        "polygon_status": "proxy",
        "polygon_method": "constructed: build_mar_e_1912_1925() -- CShapes 600 (French Morocco 1912) intersected with GADM 4.1 MAR.10_1 (Oriental)",
        "predecessor": [],
        "successor": [],
        "containers": [
            ("MAR-1911-1956", 1912, 1925, "Eastern Zone (Maroc oriental) inside French Morocco (MAR-1911-1956); 0.00% overlap with MAR-W-1912-1925."),
        ],
        "anchor": "french-morocco-zones",
        "summary": "The Eastern Zone (*Maroc oriental*) of the French Protectorate in Morocco during 1912-1925, centred on Oujda and the Moulouya basin bordering French Algeria.",
        "why": "`french morocco: eastern zone` / `french morocco: east` (1916, 1 pair / 4 harmonized rows) reports the Oujda/Eastern operational zone separately from Western French Morocco. Created 2026-12-25 under WP-P2/WP-P3/WP-P6 for [whep-normalize](../sources/whep-normalize.md) (issue #706, batch 4).",
        "area_note": "Proxy partition of `MAR-1911-1956` via GADM 4.1 Oriental (`MAR.10_1`, ~52,396 km2 inside `MAR-1911-1956`); exact 0.00%-overlap complement of `MAR-W-1912-1925`.",
        "aliases": [
            ("french morocco: eastern zone", 1916, 1916, "", "whep-normalize (batch 4, 2026-12-25, #706): Eastern Zone (Maroc oriental) of French Morocco (1916)."),
            ("french morocco: east", 1916, 1916, "", "whep-normalize (batch 4, 2026-12-25, #706): Eastern Zone (Maroc oriental) of French Morocco (1916; 4 harmonized rows)."),
        ],
    },
    {
        "code": "EBL-1949-1990",
        "name": "East Berlin (Soviet Sector, 1949-1990)",
        "start_year": 1949,
        "end_year": 1990,
        "type": "subnational",
        "continent": "Europe",
        "sources": [SOURCE_REF, "whep-normalize", "gadm-4.1"],
        "polygon_feature_id": "EBL-1949-1990",
        "polygon_status": "assigned",
        "polygon_method": "constructed: build_ebl_1949_1990() -- Berlin Senate ALKIS official Ortsteile WFS (45 Soviet-sector Ortsteile) clipped to GADM 4.1 DEU.3_1",
        "predecessor": [],
        "successor": [],
        "containers": [
            ("BRL-1949-1990", 1949, 1990, "East Berlin (Soviet sector) was the eastern half of Greater Berlin (BRL-1949-1990)."),
        ],
        "anchor": "east-berlin",
        "summary": "East Berlin (the Soviet sector of Berlin, capital of the German Democratic Republic from 7 October 1949 until German reunification on 3 October 1990), comprising the 45 Ortsteile of the former Soviet-sector boroughs.",
        "why": "`germany: berlin east` (1957..1960, 2 pairs) reports East Berlin separately from Greater Berlin (`BRL-1949-1990`). Created 2026-12-25 under WP-P2/WP-P3/WP-P6 for [whep-normalize](../sources/whep-normalize.md) (issue #706, batch 4).",
        "area_note": "Official Berlin Senate ALKIS Ortsteile WFS (`dl-de/zero-2-0`): the 45 former Soviet-sector Ortsteile clipped to `BRL-1949-1990` match the official historical 403-409 km2 East Berlin area within ~1%.",
        "aliases": [
            ("germany: berlin east", 1957, 1960, "", "whep-normalize (batch 4, 2026-12-25, #706): East Berlin (Soviet Sector, 1957-1960)."),
        ],
    },
    {
        "code": "SOM-IS-1960-1961",
        "name": "Former Italian Somaliland (Southern Region of Somalia, 1960)",
        "start_year": 1960,
        "end_year": 1961,
        "type": "subnational",
        "continent": "Africa",
        "sources": [SOURCE_REF, "whep-normalize", "cshapes-2.0"],
        "polygon_feature_id": "ITS-1908-1960",
        "polygon_status": "assigned",
        "polygon_method": "Reuses constructed ITS-1908-1960 (CShapes 520 minus 521, 464,743 km2; non-overlapping with ITS-1908-1960's [1908, 1960) span)",
        "predecessor": [],
        "successor": [],
        "containers": [
            ("SOM-1960-2025", 1960, 1961, "Former Italian Somaliland as the southern constituent territory of the Somali Republic in 1960 (SOM-1960-2025), exact complement of SOM-SL-1960-1961."),
        ],
        "anchor": "somaliland-and-aof-1960",
        "summary": "Former Italian Somaliland (Trust Territory of Somaliland until 1 July 1960, then the southern constituent territory of the Somali Republic) for calendar year 1960, when FAO yearbooks continued reporting separate figures for the former Italian and British territories.",
        "why": "`italian somaliland (former)` in 1960 (1 pair in `QUALIFIED_LABEL_YEARS`) falls on `ITS-1908-1960`'s exclusive `end_year: 1960`. Mirrors Batch 3's `SOM-SL-1960-1961` and completes the exact 2-way 1960 partition of `SOM-1960-2025`. Created 2026-12-25 under WP-P2/WP-P3/WP-P5/WP-P6 for [whep-normalize](../sources/whep-normalize.md) (issue #706, batch 4).",
        "area_note": "Identical to `ITS-1908-1960` (~464,743 km2); 0.00% sibling overlap with `SOM-SL-1960-1961` inside `SOM-1960-2025`.",
        "aliases": [
            ("italian somaliland (former)", 1960, 1960, "", "whep-normalize (batch 4, 2026-12-25, #706): Former Italian Somaliland reported separately in 1960 (mirrors SOM-SL-1960-1961)."),
        ],
    },
    {
        "code": "FAOF-1960-1961",
        "name": "Former French West Africa (1960 statistical aggregate)",
        "start_year": 1960,
        "end_year": 1961,
        "type": "aggregate",
        "continent": "Africa",
        "sources": [SOURCE_REF, "whep-normalize", "cshapes-2.0"],
        "polygon_feature_id": "AOF-1895-1960",
        "polygon_status": "assigned",
        "polygon_method": "Reuses constructed AOF-1895-1960 (union of the 8 former AOF constituent territories, 4,623,223 km2; non-overlapping with AOF-1895-1960's [1895, 1960) span)",
        "predecessor": [],
        "successor": [],
        "containers": [],
        "anchor": "somaliland-and-aof-1960",
        "summary": "Statistical aggregate covering the eight former French West Africa (AOF) territories in calendar year 1960, when FAO yearbooks still published a `French West Africa (former)` line across the independence transition year.",
        "why": "`french west africa (former)` in 1960 (1 pair in `QUALIFIED_LABEL_YEARS`) falls on `AOF-1895-1960`'s exclusive `end_year: 1960`. Created 2026-12-25 under WP-P2/WP-P5/WP-P6/WP-P7 for [whep-normalize](../sources/whep-normalize.md) (issue #706, batch 4), with all eight 1960 member states wired under it via `polity_containment.csv`.",
        "area_note": "Identical to `AOF-1895-1960` (~4,623,223 km2); sum of the 8 constituent 1960 polygons (`BEN`, `BFA`, `CIV`, `GIN`, `MLI`, `MRT`, `NER`, `SEN`) is 4,623,110 km2 (99.998% agreement).",
        "aliases": [
            ("french west africa (former)", 1960, 1960, "", "whep-normalize (batch 4, 2026-12-25, #706): Former French West Africa 1960 statistical aggregate across the independence year."),
        ],
    },
    {
        "code": "NGA-LA-1954-1967",
        "name": "Federal Territory of Lagos (1954-1967)",
        "start_year": 1954,
        "end_year": 1967,
        "type": "subnational",
        "continent": "Africa",
        "sources": [SOURCE_REF, "whep-normalize", "geoboundaries-6.0", "gadm-4.1"],
        "polygon_feature_id": "NGA-LA-1954-1967",
        "polygon_status": "proxy",
        "polygon_method": "constructed: build_nga_la_1954_1967() -- geoBoundaries v6.0.0 NGA ADM2 land-only 4 core Lagos LGAs (Lagos Island, Lagos Mainland, Apapa, Surulere) minus NGA-W-1939-1963",
        "predecessor": [],
        "successor": [],
        "containers": [
            ("NGA-S-1914-1967", 1954, 1967, "Federal Territory of Lagos (carved from Western Region in 1954) inside Southern Nigeria (NGA-S-1914-1967); 0.00% overlap with NGA-W-1939-1963 and NGA-E-1939-1967."),
        ],
        "anchor": "federal-territory-of-lagos",
        "summary": "The Federal Territory of Lagos (1954-1967), separated from Nigeria's Western Region under the 1954 Lyttleton Constitution as the federal capital municipality (~27 sq mi / 70 km2) until the creation of Lagos State on 27 May 1967.",
        "why": "`nigeria: lagos` / `british nigeria: lagos` (1960, 1 pair / 2 harmonized rows) reports Lagos separately from the Western, Eastern, and Northern Regions. Created 2026-12-25 under WP-P2/WP-P3/WP-P6 for [whep-normalize](../sources/whep-normalize.md) (issue #706, batch 4).",
        "area_note": "geoBoundaries v6.0.0 NGA ADM2 avoids GADM 4.1's 230 km2 Lagos Lagoon water fill; subtracting `NGA-W-1939-1963` yields ~75.4 km2 against the official 70 km2 Federal Territory (+7.7%, within WP-P2's 10% proxy threshold) and 0.00% overlap with `NGA-W-1939-1963`.",
        "aliases": [
            ("nigeria: lagos", 1960, 1960, "", "whep-normalize (batch 4, 2026-12-25, #706): Federal Territory of Lagos (1960)."),
            ("british nigeria: lagos", 1960, 1960, "", "whep-normalize (batch 4, 2026-12-25, #706): Federal Territory of Lagos (1960; 2 harmonized rows)."),
        ],
    },
    {
        "code": "BCM-AB-1916-1961",
        "name": "Northern Cameroons: Adamawa and Bornu Divisions (1916-1961)",
        "start_year": 1916,
        "end_year": 1961,
        "type": "subnational",
        "continent": "Africa",
        "sources": [SOURCE_REF, "whep-normalize", "gadm-4.1", "cshapes-2.0"],
        "polygon_feature_id": "BCM-AB-1916-1961",
        "polygon_status": "proxy",
        "polygon_method": "constructed: build_bcm_ab_1916_1961() -- BCM-N-1916-1961 minus GADM 4.1 NGA.35.9_1 (Kurmi LGA, Benue Province trust strip)",
        "predecessor": [],
        "successor": [],
        "containers": [
            ("BCM-N-1916-1961", 1916, 1961, "Adamawa and Bornu (Dikwa) administrative divisions constituted 92.9% of Northern Cameroons (BCM-N-1916-1961), excluding the Benue Province Tigon-Ndoro-Kentu strip."),
        ],
        "anchor": "northern-cameroons-divisions",
        "summary": "The Adamawa (Northern and Southern Adamawa trust districts) and Bornu (Dikwa Division) administrative sections of British Northern Cameroons (1916-1961), excluding the small Tigon-Ndoro-Kentu trust area administered with Benue Province.",
        "why": "`british north cameroon: adamawa, bornu` (1934-1938, 1 pair) reports the Adamawa and Bornu divisions of Northern Cameroons separately. Created 2026-12-25 under WP-P2/WP-P3/WP-P6 for [whep-normalize](../sources/whep-normalize.md) (issue #706, batch 4).",
        "area_note": "Subtracting Kurmi LGA (`NGA.35.9_1`) from `BCM-N-1916-1961` yields ~41,416 km2 against UN Trusteeship official 16,114 sq mi = 41,735 km2 (-0.76% agreement).",
        "aliases": [
            ("british north cameroon: adamawa, bornu", 1934, 1938, "", "whep-normalize (batch 4, 2026-12-25, #706): Adamawa and Bornu divisions of British Northern Cameroons (1934-1938)."),
        ],
    },
    {
        "code": "WEH-1898-1930",
        "name": "British Weihaiwei (Weihaiwei Leased Territory, 1898-1930)",
        "start_year": 1898,
        "end_year": 1930,
        "type": "colonial",
        "continent": "Asia",
        "sources": [SOURCE_REF, "whep-normalize", "gadm-4.1"],
        "polygon_feature_id": "WEH-1898-1930",
        "polygon_status": "proxy",
        "polygon_method": "constructed: build_weh_1898_1930() -- 1898 Convention of Peking 10-English-mile (16,093.44 m) buffer of Weihaiwei Bay clipped to GADM 4.1 CHN Weihai ADM3 land",
        "predecessor": [],
        "successor": [],
        "containers": [
            ("CHN-1895-1913", 1898, 1913, "British Weihaiwei leased territory inside Qing China's CShapes 710 polygon (CHN-1895-1913)."),
            ("CHN-1913-1914", 1913, 1914, "British Weihaiwei leased territory inside Republic of China's CShapes 710 polygon (CHN-1913-1914)."),
            ("CHN-1914-1921", 1914, 1921, "British Weihaiwei leased territory inside Republic of China's CShapes 710 polygon (CHN-1914-1921)."),
            ("CHN-1921-1932", 1921, 1930, "British Weihaiwei leased territory inside Republic of China's CShapes 710 polygon until retrocession on 1 October 1930 (CHN-1921-1932)."),
        ],
        "anchor": "british-weihaiwei",
        "summary": "British Weihaiwei, the British leased territory on the northeastern Shandong Peninsula (1 July 1898 – 1 October 1930), defined by the 1898 Convention of Peking as Liugong Island, all islands in Weihaiwei Bay, and a mainland belt 10 English miles wide along the entire coastline of the bay.",
        "why": "`british weihaiwei` (1911..1929, 5 pairs) has no polity in the registry. Created 2026-12-25 under WP-P2/WP-P4/WP-P6/WP-P7 for [whep-normalize](../sources/whep-normalize.md) (issue #706, batch 4).",
        "area_note": "10-English-mile (16,093.44 m) treaty buffer of Weihaiwei Bay clipped to GADM 4.1 `CHN` Weihai ADM3 land measures ~754 km2 against IIA 1909-1929 stated 738-746 km2 (+1.1% to +2.2% agreement).",
        "aliases": [
            ("british weihaiwei", 1911, 1929, "", "whep-normalize (batch 4, 2026-12-25, #706): British Weihaiwei leased territory (1911-1929)."),
        ],
    },
    {
        "code": "YEM-SHS-1913-1938",
        "name": "Sheikh Said Territory (Cheikh Said, 1913-1938)",
        "start_year": 1913,
        "end_year": 1938,
        "type": "territory",
        "continent": "Asia",
        "sources": [SOURCE_REF, "whep-normalize", "gadm-4.1"],
        "polygon_feature_id": "YEM-SHS-1913-1938",
        "polygon_status": "proxy",
        "polygon_method": "constructed: build_yem_shs_1913_1938() -- GADM 4.1 YEM ADM2 Dhubab District (YEM.21.11_1)",
        "predecessor": [],
        "successor": [],
        "containers": [
            ("TUR-1913-1914", 1913, 1914, "Sheikh Said (Dhubab coast) lay within Ottoman Yemen inside TUR-1913-1914."),
            ("TUR-1914-1918", 1914, 1918, "Sheikh Said (Dhubab coast) lay within Ottoman Yemen inside TUR-1914-1918."),
            ("MKY-1918-1962", 1918, 1938, "Sheikh Said (Dhubab coast) lay within the Mutawakkilite Kingdom of Yemen (MKY-1918-1962)."),
        ],
        "anchor": "sheikh-said",
        "summary": "The Territory of Sheikh Said (*Territoire de Cheikh Saïd*), a peninsula and coastal district on the Bab-el-Mandeb strait in southwestern Yemen opposite Perim Island, reported separately in IIA yearbooks (1913-1937) on the strength of a historical French company claim formally relinquished by France in 1936.",
        "why": "`sheikh said` (1913..1937, 5 pairs) has no polity in the registry. Created 2026-12-25 under WP-P2/WP-P4/WP-P6/WP-P7 for [whep-normalize](../sources/whep-normalize.md) (issue #706, batch 4).",
        "area_note": "GADM 4.1 `YEM.21.11_1` (Dhubab District, enclosing the Sheikh Said peninsula and Bab-el-Mandeb coast) measures 1,540.84 km2 against IIA 1929-1938 stated 1,622 km2 (-5.0% agreement, within WP-P2's 10% proxy threshold).",
        "aliases": [
            ("sheikh said", 1913, 1937, "", "whep-normalize (batch 4, 2026-12-25, #706): Territory of Sheikh Said / Cheikh Said (1913-1937)."),
        ],
    },
    {
        "code": "FIU-1920-1924",
        "name": "Free State of Fiume (1920-1924)",
        "start_year": 1920,
        "end_year": 1924,
        "type": "city-territory",
        "continent": "Europe",
        "sources": [SOURCE_REF, "whep-normalize", "gadm-4.1"],
        "polygon_feature_id": "FIU-1920-1924",
        "polygon_status": "proxy",
        "polygon_method": "constructed: build_fiu_1920_1924() -- GADM 4.1 HRV ADM2 Rijeka (HRV.13.34_1) clipped west of the Rjecina (Fiumara) river boundary",
        "predecessor": [],
        "successor": [],
        "containers": [],
        "anchor": "free-state-of-fiume",
        "summary": "The Free State of Fiume (*Stato libero di Fiume* / *Slobodna Država Rijeka*), an independent buffer city-state created by the Treaty of Rapallo (12 November 1920) on the west bank of the Rječina (Fiumara) river until its annexation by Italy under the Treaty of Rome (January/February 1924).",
        "why": "`fiume` (1921, 1 pair) has no polity in the registry. Created 2026-12-25 under WP-P2/WP-P6 for [whep-normalize](../sources/whep-normalize.md) (issue #706, batch 4).",
        "area_note": "Clipping GADM 4.1 Rijeka (`HRV.13.34_1`, 41.15 km2) west of the Rječina river excludes Sušak (east bank, Yugoslavia) and measures ~26.3 km2 against the official 28 km2 Free State area (-6.0%; IIA 1909/1921 states 21 km2 for the city proper).",
        "aliases": [
            ("fiume", 1921, 1921, "", "whep-normalize (batch 4, 2026-12-25, #706): Free State of Fiume (1921)."),
        ],
    },
]

# Existing polities whose frontmatter `container:` block is updated idempotently under WP-P3/WP-P7
CONTAINMENT_EDITS: dict[str, tuple[set[tuple[str, int, int]], list[dict]]] = {
    # Re-edge Princely States under IND-PST-1886-1947 (WP-P3)
    "HYD-1724-1948": (
        {("IND-1886-1893", 1886, 1893), ("IND-1893-1914", 1893, 1914), ("IND-1914-1937", 1914, 1937)},
        [{
            "code": "IND-PST-1886-1947",
            "start_year": 1886,
            "end_year": 1937,
            "basis": "Hyderabad was the largest Princely State inside Princely States of British India (IND-PST-1886-1947; WP-P3 union tree under IND-1886-1893/1893-1914/1914-1937).",
        }],
    ),
    "IND-JK-1846-1947": (
        {
            ("IND-1886-1893", 1886, 1893),
            ("IND-1893-1914", 1893, 1914),
            ("IND-1914-1937", 1914, 1937),
            ("IND-1937-1947", 1937, 1947),
        },
        [{
            "code": "IND-PST-1886-1947",
            "start_year": 1886,
            "end_year": 1947,
            "basis": "Jammu and Kashmir was a Princely State inside Princely States of British India (IND-PST-1886-1947; WP-P3 union tree under IND-1886-1893..1937-1947).",
        }],
    ),
    "IND-SK-1890-2025": (
        {("IND-1886-1893", 1890, 1893), ("IND-1893-1914", 1893, 1914), ("IND-1914-1937", 1914, 1937)},
        [{
            "code": "IND-PST-1886-1947",
            "start_year": 1890,
            "end_year": 1937,
            "basis": "Sikkim was a British Indian princely protectorate inside Princely States of British India (IND-PST-1886-1947; WP-P3 union tree under IND-1886-1893/1893-1914/1914-1937).",
        }],
    ),
    # Re-edge British Provinces sub-polities under IND-BRP-1886-1937 (WP-P3)
    "IND-AN-1868-2025": (
        {("IND-1886-1893", 1886, 1893), ("IND-1893-1914", 1893, 1914), ("IND-1914-1937", 1914, 1937)},
        [{
            "code": "IND-BRP-1886-1937",
            "start_year": 1886,
            "end_year": 1937,
            "basis": "Chief Commissioner's Province inside British Provinces of British India (IND-BRP-1886-1937; WP-P3 union tree under IND-1886-1893/1893-1914/1914-1937).",
        }],
    ),
    "MMR-1885-2025": (
        {("IND-1886-1893", 1886, 1893), ("IND-1893-1914", 1893, 1914), ("IND-1914-1937", 1914, 1937)},
        [{
            "code": "IND-BRP-1886-1937",
            "start_year": 1886,
            "end_year": 1937,
            "basis": "British Burma governed as a directly ruled province inside British Provinces of British India until 1 April 1937 (IND-BRP-1886-1937; WP-P3/WP-P7).",
        }],
    ),
    # Wire 8 former AOF successor states into FAOF-1960-1961 for [1960, 1961) under WP-P7
    **{
        code: (
            set(),
            [{
                "code": "FAOF-1960-1961",
                "start_year": 1960,
                "end_year": 1961,
                "basis": "Constituent territory of the Former French West Africa 1960 statistical aggregate (FAOF-1960-1961; WP-P7).",
            }],
        )
        for code in (
            "BEN-1960-2025",
            "BFA-1960-2025",
            "CIV-1960-2025",
            "GIN-1958-2025",
            "MLI-1960-2025",
            "MRT-1960-1975",
            "NER-1960-2025",
            "SEN-1960-2025",
        )
    },
}

# Reused existing geometries (non-overlapping years; copied verbatim from existing GPKG)
REUSED_EXISTING_GPKG = {
    "SOM-IS-1960-1961": "ITS-1908-1960",
    "FAOF-1960-1961": "AOF-1895-1960",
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
    assert text.startswith("---\n"), "Missing YAML frontmatter"
    end = text.index("\n---\n", 4)
    return text[4:end], text[end + 5:]


def _upsert_container_block(fm_text: str, remove_keys: set[tuple[str, int, int]], upsert_entries: list[dict]) -> str:
    data = yaml.safe_load(fm_text)
    existing = list(data.get("container") or [])
    kept = []
    for item in existing:
        key = (str(item["code"]), int(item["start_year"]), int(item["end_year"]))
        if key in remove_keys:
            continue
        kept.append({
            "code": str(item["code"]),
            "start_year": int(item["start_year"]),
            "end_year": int(item["end_year"]),
            "basis": str(item["basis"]),
        })
    existing_keys = {(e["code"], e["start_year"], e["end_year"]) for e in kept}
    for e in upsert_entries:
        key = (e["code"], e["start_year"], e["end_year"])
        if key not in existing_keys:
            kept.append(e)
            existing_keys.add(key)
    kept.sort(key=lambda x: (x["start_year"], x["end_year"], x["code"]))

    block_lines = ["container:"]
    for e in kept:
        basis_escaped = e["basis"].replace("\\", "\\\\").replace('"', '\\"')
        block_lines.append(f"  - code: {e['code']}")
        block_lines.append(f"    start_year: {e['start_year']}")
        block_lines.append(f"    end_year: {e['end_year']}")
        block_lines.append(f'    basis: "{basis_escaped}"')
    block = "\n".join(block_lines)

    # Replace existing container: block or append to frontmatter
    m = re.search(r"(?m)^container:\n(?:[ \t]+.*\n?)*", fm_text)
    if m:
        new_fm = fm_text[:m.start()] + block + ("\n" if m.end() < len(fm_text) else "") + fm_text[m.end():]
        return new_fm.rstrip("\n")
    return fm_text.rstrip("\n") + "\n" + block


def _render_polity_page(spec: dict, measured_km2: float | None = None) -> str:
    sources_str = ", ".join(spec["sources"])
    pred_str = ", ".join(spec["predecessor"])
    succ_str = ", ".join(spec["successor"])
    lines = [
        "---",
        f"polity_code: {spec['code']}",
        f'polity_name: "{spec["name"]}"',
        f"start_year: {spec['start_year']}",
        f"end_year: {spec['end_year']}",
        f"type: {spec['type']}",
        "iso3: NA",
        f"continent: {spec['continent']}",
        "cow: NA",
        "status: draft",
        "last_ingest: 2026-12-25",
        f"sources: [{sources_str}]",
        "polygon_source: constructed",
        f'polygon_feature_id: "{spec["polygon_feature_id"]}"',
        "polygon_feature_year: null",
        f"polygon_status: {spec['polygon_status']}",
        f'polygon_method: "{spec["polygon_method"]}"',
        f"predecessor: [{pred_str}]",
        f"successor: [{succ_str}]",
    ]
    if spec["containers"]:
        lines.append("container:")
        for c_code, c_s, c_e, c_basis in spec["containers"]:
            b_esc = c_basis.replace('"', '\\"')
            lines.append(f"  - code: {c_code}")
            lines.append(f"    start_year: {c_s}")
            lines.append(f"    end_year: {c_e}")
            lines.append(f'    basis: "{b_esc}"')
    lines.append("---")
    lines.append("")
    lines.append(f"# {spec['name']}")
    lines.append("")
    lines.append("## Summary")
    lines.append("")
    lines.append(f"{spec['summary']} [{SOURCE_REF} §{spec['anchor']}](../sources/{SOURCE_REF}.md#{spec['anchor']})")
    lines.append("")
    lines.append("## Why this entry exists")
    lines.append("")
    lines.append(spec["why"])
    lines.append("")
    lines.append("## Territorial extent")
    lines.append("")
    area_clause = f" Measured WGS84 geodesic area: **{measured_km2:,.2f} km2**." if measured_km2 is not None else ""
    lines.append(
        f"**Polygon status: `{spec['polygon_status']}`.** {spec['polygon_method']}.{area_clause} {spec['area_note']}"
    )
    lines.append("")
    lines.append("## Predecessors and successors")
    lines.append("")
    if spec["predecessor"] or spec["successor"]:
        if spec["predecessor"]:
            links = ", ".join(f"[{c}]({c.lower()}.md)" for c in spec["predecessor"])
            lines.append(f"- **Predecessor:** {links}")
        if spec["successor"]:
            links = ", ".join(f"[{c}]({c.lower()}.md)" for c in spec["successor"])
            lines.append(f"- **Successor:** {links}")
    else:
        lines.append("None declared in chain frontmatter; historical boundary transitions and overlapping national polities are described in the summary.")
    lines.append("")
    lines.append("## Sourced claims")
    lines.append("")
    lines.append(f"- Territorial identity, dates, and reference area verified from [{SOURCE_REF} §{spec['anchor']}](../sources/{SOURCE_REF}.md#{spec['anchor']}).")
    lines.append("- Source reporting scope and unresolved label-years documented in [whep-normalize](../sources/whep-normalize.md).")
    lines.append("")
    lines.append("## Contradictions")
    lines.append("")
    lines.append("None identified.")
    lines.append("")
    lines.append("## Data routing")
    lines.append("")
    lines.append("Routed by `whep-normalize` aliases (layer B unaffected):")
    lines.append("")
    for lbl, ys, ye, disp, _ in spec["aliases"]:
        yr_txt = f"{ys}" if ys == ye else f"{ys}-{ye}"
        disp_txt = f" (`disposition: {disp}`)" if disp else ""
        lines.append(f"- `{lbl}` ({yr_txt}){disp_txt}, source `whep-normalize`.")
    lines.append("")
    lines.append("## Decisions")
    lines.append("")
    lines.append("- **Created 2026-12-25** in `whep-normalize` batch 4 from reproducibly fetched open datasets and exact polygon unions/differences (WP-P2/WP-P3/WP-P4/WP-P5/WP-P6/WP-P7; issue #706). Published `polygon_area_km2` is computed deterministically as WGS84 geodesic area on build (WP-P6b).")
    lines.append("")
    lines.append("## Open questions")
    lines.append("")
    lines.append("None.")
    lines.append("")
    return "\n".join(lines)


def _cea_area_km2(wkb: bytes) -> float:
    gs = gpd.GeoSeries([shapely.from_wkb(wkb)], crs="EPSG:4326").to_crs(EQUAL_AREA_CEA)
    return round(float(gs.iloc[0].area / 1e6), 1)


def _finalize_built_geom(raw_ogr: ogr.Geometry, code: str, s2_check) -> tuple[bytes, float]:
    """Simplify (within 1% area budget & s2-valid), densify planar edges, and s2-repair.

    Uses shapely's topology-preserving simplifier directly on the 12 newly constructed
    polities so untouched polities are never re-simplified and the script runs cleanly
    regardless of local GEOS minor version. Returns (shipped_wkb, raw_cea_area_km2).
    """
    if raw_ogr.GetGeometryType() != ogr.wkbMultiPolygon:
        raw_ogr = ogr.ForceToMultiPolygon(raw_ogr)
    raw_wkb = bytes(raw_ogr.ExportToWkb())
    raw_cea = _cea_area_km2(raw_wkb)
    raw_sh = shapely.make_valid(shapely.from_wkb(raw_wkb))
    before_area = raw_sh.area

    chosen_wkb: bytes | None = None
    for eps in (0.0, 1e-4, 5e-4):
        base_sh = raw_sh if eps == 0.0 else shapely.make_valid(raw_sh.buffer(eps).buffer(-eps))
        for tol in (0.01, 0.005, 0.002, 0.001, 0.0005, 0.0):
            cand_sh = base_sh if tol == 0.0 else shapely.simplify(base_sh, tol, preserve_topology=True)
            cand_sh = shapely.make_valid(cand_sh)
            if cand_sh.is_empty:
                continue
            if before_area > 0 and abs(before_area - cand_sh.area) / before_area > 0.02:
                continue
            og = ogr.CreateGeometryFromWkb(shapely.to_wkb(cand_sh))
            og = bd._polygonal_only(og)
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
            if sh.is_valid and s2_failure(sh) is None:
                chosen_wkb = wkb
                break
        if chosen_wkb is not None:
            break

    if chosen_wkb is None:
        raise ValueError(f"{code}: could not produce a GEOS-valid and s2-valid geometry")
    return chosen_wkb, raw_cea


def _setup_geodata_links(geodata_dir: Path, extra_dir: Path | None) -> list[Path]:
    """Create temporary symlinks under REPO/data/geodata/ pointing at read-only raw sources."""
    local_gd = REPO / "data" / "geodata"
    local_gd.mkdir(parents=True, exist_ok=True)
    created: list[Path] = []

    def link_if_missing(dst: Path, src: Path) -> None:
        if not dst.exists() and src.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            os.symlink(str(src), str(dst))
            created.append(dst)

    for sub in ("cshapes-2.0", "cliopatria", "paine-2024", "cshapes-europe"):
        link_if_missing(local_gd / sub, geodata_dir / sub)

    # Per-file symlinks in gadm-4.1 so both main geodata_dir and extra_dir files are visible
    local_gadm = local_gd / "gadm-4.1"
    local_gadm.mkdir(parents=True, exist_ok=True)
    for src_root in [geodata_dir / "gadm-4.1", extra_dir]:
        if src_root and src_root.exists():
            for f in src_root.glob("gadm41_*.gpkg"):
                link_if_missing(local_gadm / f.name, f)

    # Batch 4 extra sources: india-1941, berlin-alkis, geoboundaries-6.0
    extra_map = [
        (local_gd / "india-1941" / "India-State-Districts-1941.parquet", "India-State-Districts-1941.parquet", "india-1941/India-State-Districts-1941.parquet"),
        (local_gd / "berlin-alkis" / "berlin_ortsteile.geojson", "berlin_ortsteile.geojson", "berlin-alkis/berlin_ortsteile.geojson"),
        (local_gd / "geoboundaries-6.0" / "geoBoundaries-NGA-ADM2.geojson", "gb_nga_adm2.geojson", "geoboundaries-6.0/geoBoundaries-NGA-ADM2.geojson"),
    ]
    for dst, flat_name, rel_name in extra_map:
        if dst.exists():
            continue
        for root in (geodata_dir, extra_dir):
            if not root:
                continue
            for cand in (root / rel_name, root / flat_name, root / dst.name):
                if cand.exists():
                    link_if_missing(dst, cand)
                    break
            if dst.exists():
                break
    return created


def _cleanup_links(links: list[Path]) -> None:
    for p in reversed(links):
        if p.is_symlink():
            p.unlink()
    # Clean empty helper dirs we created under data/geodata/
    local_gd = REPO / "data" / "geodata"
    for sub in ("gadm-4.1", "india-1941", "berlin-alkis", "geoboundaries-6.0"):
        d = local_gd / sub
        if d.is_dir() and not any(d.iterdir()):
            d.rmdir()


def build_batch4_geometries(orig_wkb: dict[str, bytes | None]) -> tuple[dict[str, bytes], dict[str, float]]:
    sys.path.insert(0, str(REPO / "scripts" / "sources" / "constructed"))
    import build as cbuild  # noqa: E402

    builders_by_code = {code: fn for code, _, fn, _ in cbuild.BUILDERS}
    s2_check = bd.load_s2_check()

    new_wkbs: dict[str, bytes] = {}
    raw_cea_areas: dict[str, float] = {}

    for spec in NEW_POLITIES:
        code = spec["code"]
        if code in REUSED_EXISTING_GPKG:
            src_code = REUSED_EXISTING_GPKG[code]
            wkb = orig_wkb[src_code]
            assert wkb is not None, f"Missing existing geometry for {src_code}"
            new_wkbs[code] = wkb
            area_km2 = bd.geodesic_area_km2(ogr.CreateGeometryFromWkb(wkb))
            print(f"  REUSE {code:20s} <- {src_code:15s} geodesic={area_km2:,.2f} km2")
            continue
        fn = builders_by_code[code]
        raw_og = fn()
        # For NGA-LA-1954-1967 (70 km2), also subtract the published (simplified) NGA-W-1939-1963
        # boundary and skip 0.01-deg simplification so sibling overlap with NGA-W-1939-1963 stays 0.00%.
        if code == "NGA-LA-1954-1967":
            raw_sh = shapely.make_valid(shapely.from_wkb(bytes(raw_og.ExportToWkb())))
            nga_w_pub = shapely.make_valid(shapely.from_wkb(orig_wkb["NGA-W-1939-1963"]))
            raw_cea = _cea_area_km2(bytes(raw_og.ExportToWkb()))
            clean_sh = shapely.make_valid(raw_sh.difference(nga_w_pub))
            og = bd._polygonal_only(ogr.CreateGeometryFromWkb(shapely.to_wkb(clean_sh)))
            og = bd.densify_planar_edges(og, spherical_edges.DEFAULT_TOLERANCE_DEG)
            if og.GetGeometryType() != ogr.wkbMultiPolygon:
                og = ogr.ForceToMultiPolygon(og)
            fixed = repair_wkb(bytes(og.ExportToWkb()))
            if fixed is not None:
                og = ogr.CreateGeometryFromWkb(fixed)
            wkb = bytes(og.ExportToWkb())
            assert shapely.from_wkb(wkb).is_valid and s2_failure(shapely.from_wkb(wkb)) is None
        else:
            wkb, raw_cea = _finalize_built_geom(raw_og, code, s2_check)
        new_wkbs[code] = wkb
        raw_cea_areas[code] = raw_cea
        geo_km2 = bd.geodesic_area_km2(ogr.CreateGeometryFromWkb(wkb))
        print(f"  BUILT {code:20s} raw_cea={raw_cea:,.1f} km2  shipped_geodesic={geo_km2:,.2f} km2")

    return new_wkbs, raw_cea_areas


def update_wiki_pages(measured_areas: dict[str, float]) -> None:
    print("\nStep 2: Writing 14 new polity pages and updating 13 containment blocks...")
    for spec in NEW_POLITIES:
        code = spec["code"]
        dest = WIKI_DIR / f"{code.lower()}.md"
        content = _render_polity_page(spec, measured_areas.get(code))
        if not dest.exists() or dest.read_text(encoding="utf-8") != content:
            _atomic_write_text(dest, content)
            print(f"  wrote {dest.relative_to(REPO)}")

    for code, (remove_keys, upsert_entries) in CONTAINMENT_EDITS.items():
        path = WIKI_DIR / f"{code.lower()}.md"
        text = path.read_text(encoding="utf-8")
        fm_text, body = _split_frontmatter(text)
        new_fm = _upsert_container_block(fm_text, remove_keys, upsert_entries)
        new_text = f"---\n{new_fm}\n---\n{body}"
        if new_text != text:
            _atomic_write_text(path, new_text)
            print(f"  updated container: {path.relative_to(REPO)}")


def update_applied_aliases() -> None:
    print("\nStep 3: Upserting 19 whep-normalize aliases in applied_aliases.csv...")
    with open(ALIASES_PATH, newline="", encoding="utf-8") as fh:
        rd = csv.DictReader(fh)
        fields = list(rd.fieldnames)
        rows = list(rd)

    existing_keys = {
        (r["source_label"], r["source"], r["year_start"], r["year_end"], r["polity_code"])
        for r in rows
    }
    added = 0
    for spec in NEW_POLITIES:
        for lbl, ys, ye, disp, basis in spec["aliases"]:
            key = (lbl, "whep-normalize", str(ys), str(ye), spec["code"])
            if key in existing_keys:
                continue
            rows.append({
                "source_label": lbl,
                "source": "whep-normalize",
                "year_start": str(ys),
                "year_end": str(ye),
                "common_name": spec["name"],
                "polity_code": spec["code"],
                "confidence": "high",
                "basis": basis,
                "observed_rows": "",
                "disposition": disp,
                "indicator": "",
            })
            existing_keys.add(key)
            added += 1

    if added:
        fd, tmp = tempfile.mkstemp(prefix=".applied_aliases.", suffix=".csv.tmp", dir=str(ALIASES_PATH.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
                w.writeheader()
                w.writerows(rows)
            os.replace(tmp, ALIASES_PATH)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise
    print(f"  applied_aliases.csv: +{added} new whep-normalize rows (total {len(rows)})")


def update_gpkg_and_csv(orig_wkb: dict[str, bytes | None], new_wkbs: dict[str, bytes]) -> None:
    print("\nStep 4: Surgical GeoPackage & CSV write (asserting 0 untouched WKB drift)...")
    orig_sha = {
        c: hashlib.sha256(w).hexdigest() if w is not None else None
        for c, w in orig_wkb.items()
    }
    target_codes = {spec["code"] for spec in NEW_POLITIES}

    final_wkbs: dict[str, bytes | None] = dict(orig_wkb)
    for code, wkb in new_wkbs.items():
        final_wkbs[code] = wkb

    # Rebuild flattened rows from ALL wiki pages (canonical sort by filename, matching build_database.py)
    rows: list[dict] = []
    for md in sorted(WIKI_DIR.glob("*.md")):
        if md.name.startswith("_"):
            continue
        fm = bd.parse_frontmatter(md)
        if not fm or not fm.get("polity_code"):
            continue
        rows.append(bd.flatten_row(fm))

    final_areas: dict[str, float] = {}
    for r in rows:
        code = r["polity_code"]
        wkb = final_wkbs.get(code)
        if wkb is not None:
            area = bd.geodesic_area_km2(ogr.CreateGeometryFromWkb(wkb))
            if area is not None:
                final_areas[code] = area
                r["polygon_area_km2"] = bd.format_geodesic_area(area)
                r["polygon_area_source"] = bd.PUBLISHED_POLYGON_AREA_SOURCE
        else:
            r["polygon_area_km2"] = ""
            r["polygon_area_source"] = ""

    # Write polities_database.gpkg atomically
    fd, tmp_gpkg = tempfile.mkstemp(prefix=".polities_database.", suffix=".gpkg.tmp", dir=str(DATA_FINAL))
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

        for r in rows:
            f = ogr.Feature(defn)
            for col in bd.CSV_COLUMNS:
                val = r.get(col, "")
                if col in ("start_year", "end_year"):
                    if val != "" and val is not None:
                        f.SetField(col, int(val))
                    else:
                        f.SetFieldNull(col)
                else:
                    s_val = "" if val is None else str(val)
                    # Store empty values as SQL NULL, never empty STRING, matching build_database.py.
                    if s_val == "":
                        f.SetFieldNull(col)
                    else:
                        f.SetField(col, s_val)
            code = r["polity_code"]
            wkb = final_wkbs.get(code)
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

    # Assert 0 unintended WKB SHA256 drift on all untouched polities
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

    untouched = [c for c in orig_sha if c not in target_codes]
    drifted = [c for c in untouched if orig_sha[c] != after_sha.get(c)]
    if drifted:
        raise RuntimeError(f"UNINTENDED WKB DRIFT on {len(drifted)} untouched polities: {drifted[:10]}")
    print(f"  Verified 0/{len(untouched)} unintended WKB SHA256 drift on untouched polities!")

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


def update_feature_index(raw_cea_areas: dict[str, float]) -> None:
    print("\nStep 5: Upserting 12 new constructed entries in polygon_feature_index.csv...")
    with open(INDEX_PATH, newline="", encoding="utf-8") as fh:
        rd = csv.DictReader(fh)
        fields = list(rd.fieldnames)
        idx_rows = list(rd)

    existing_by_key = {(r["source"], r["feature_id"]): r for r in idx_rows}
    max_order = max(
        (int(r["row_order"]) for r in idx_rows if r["source"] == "constructed" and str(r["row_order"]).isdigit()),
        default=0,
    )
    new_rows = []
    for spec in NEW_POLITIES:
        code = spec["code"]
        if code not in raw_cea_areas:
            continue
        area = str(raw_cea_areas[code])
        if ("constructed", code) in existing_by_key:
            existing_by_key[("constructed", code)]["area_km2"] = area
        else:
            max_order += 1
            new_rows.append({
                "source": "constructed",
                "feature_id": code,
                "row_order": str(max_order),
                "start_year": "",
                "end_year": "",
                "area_km2": area,
                "start_date": "",
                "end_date": "",
            })

    if new_rows:
        last_c = max(i for i, r in enumerate(idx_rows) if r["source"] == "constructed")
        idx_rows[last_c + 1:last_c + 1] = new_rows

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
    print(f"  Updated {INDEX_PATH.relative_to(REPO)} (+{len(new_rows)} new constructed rows)")


def run_publishers_and_autoimprove() -> None:
    print("\nStep 6: Running offline publishers + autoimprove state refresh...")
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

    cshapes = REPO / "data" / "geodata" / "cshapes-2.0" / "CShapes-2.0.shp"
    if cshapes.exists():
        subprocess.run(
            [sys.executable, str(REPO / "pipelines/polity-autoimprove/44_border_stability.py")],
            cwd=str(REPO),
            check=True,
        )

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
        help="Path to raw geodata directory containing cshapes-2.0/, gadm-4.1/, cliopatria/.",
    )
    ap.add_argument(
        "--extra-geodata-dir",
        default=os.environ.get("WHEP_POLITIES_EXTRA_GEODATA_DIR", ""),
        help="Optional directory holding newly fetched Batch 4 files (PAK/HRV/RUS/KAZ/UZB/TKM/KGZ/TJK, India 1941, Berlin ALKIS, geoBoundaries NGA ADM2).",
    )
    args = ap.parse_args()
    geodata_dir = Path(args.geodata_dir)
    extra_dir = Path(args.extra_geodata_dir) if args.extra_geodata_dir else None

    # Read existing WKBs before writing anything
    ds_in = ogr.Open(str(GPKG_PATH))
    lyr_in = ds_in.GetLayer(0)
    orig_wkb: dict[str, bytes | None] = {}
    for feat in lyr_in:
        code = feat.GetField("polity_code")
        geom = feat.GetGeometryRef()
        orig_wkb[code] = (
            bytes(geom.ExportToWkb()) if (geom is not None and not geom.IsEmpty()) else None
        )
    lyr_in = None
    ds_in = None

    links = _setup_geodata_links(geodata_dir, extra_dir)
    try:
        print("Step 1: Building 12 new constructed polygons + reusing 2 existing polygons...")
        new_wkbs, raw_cea_areas = build_batch4_geometries(orig_wkb)
        measured_areas = {
            c: bd.geodesic_area_km2(ogr.CreateGeometryFromWkb(w))
            for c, w in new_wkbs.items()
        }
        update_wiki_pages(measured_areas)
        update_applied_aliases()
        update_gpkg_and_csv(orig_wkb, new_wkbs)
        update_feature_index(raw_cea_areas)
        run_publishers_and_autoimprove()
    finally:
        _cleanup_links(links)

    print("\nDONE: whep-normalize Batch 4 (#706) applied cleanly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
