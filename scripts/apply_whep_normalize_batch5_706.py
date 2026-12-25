#!/usr/bin/env python3
"""Deterministically apply Batch 5 of `whep-normalize` territorial resolutions (#706).

Idempotent, rebase-ready runner that adds 5 new deterministic polities backed by
two reproducibly fetched CC0 historical vector datasets (OpenHistoricalMap via
`scripts/sources/openhistoricalmap/fetch.sh` and Virtual Shanghai / ENP-China
1947-1949 ROC provinces via `scripts/sources/roc-provinces-1947/fetch.sh`) and
5 `whep-normalize`-scoped aliases, resolving 5 of the 9 remaining Table 1
territorial labels / 16 `(year, label)` pairs while keeping all 1,532 existing
polities' WKB geometries bit-identical (0 unintended WKB SHA256 drift) and
changing 0 Layer-B routes:

  1. Kiautschou Bay Leased Territory (3 pairs):
     - `KIA-1898-1922` (OHM relation 2889899 clipped to GADM CHN ADM0 land;
       549.17 vs 552.0 km2 official, -0.51%).
  2. Italian Concession of Tianjin (6 pairs):
     - `TIJ-1901-1943` (OHM way 199889935; 0.45 vs 0.458 km2 official / 0.5 km2
       IIA stated across the exact 6 data years 1911-1932).
  3. Kwangchowan Leased Territory (5 pairs):
     - `KGW-1898-1945` (OHM relation 2889933 clipped to GADM CHN Zhanjiang urban
       district `CHN.6.18.6_1`; proxy reflecting post-1958 coastal reclamation).
  4. Jehol Province (Rehe, 1 pair):
     - `CHN-JEH-1945-1955` (Virtual Shanghai 1947-1949 ROC `Jehol`; 149,531 vs
       179,980 km2 FAO 1952 stated, -16.9%).
  5. Sikang Province (Xikang, 1 pair):
     - `CHN-SIK-1939-1955` (Virtual Shanghai 1947-1949 ROC `Xikang`; 409,999 vs
       451,520 km2 FAO 1952 stated, -9.2%).

Usage:
  python3 scripts/apply_whep_normalize_batch5_706.py [--geodata-dir PATH]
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
SOURCE_REF = "wikipedia-whep-normalize-2026-12-25-batch5"

NEW_POLITIES: list[dict] = [
    {
        "code": "KIA-1898-1922",
        "name": "Kiautschou Bay Leased Territory (1898-1922)",
        "start_year": 1898,
        "end_year": 1922,
        "type": "colonial",
        "continent": "Asia",
        "sources": [SOURCE_REF, "whep-normalize", "gadm-4.1"],
        "polygon_feature_id": "KIA-1898-1922",
        "polygon_status": "assigned",
        "polygon_method": "constructed: build_kia_1898_1922() -- OpenHistoricalMap relation 2889899 (Deutsches Pachtgebiet Kiautschou, CC0) clipped to GADM 4.1 CHN ADM0 land",
        "predecessor": [],
        "successor": [],
        "containers": [
            ("CHN-1895-1913", 1898, 1913, "Kiautschou Bay Leased Territory on the Shandong coast inside Qing China's CShapes 710 polygon (CHN-1895-1913)."),
            ("CHN-1913-1914", 1913, 1914, "Kiautschou Bay Leased Territory inside Republic of China's CShapes 710 polygon (CHN-1913-1914)."),
            ("CHN-1914-1921", 1914, 1921, "Kiautschou Bay Leased Territory (under Japanese occupation 1914-1922 on identical boundaries) inside China's CShapes 710 polygon (CHN-1914-1921)."),
            ("CHN-1921-1932", 1921, 1922, "Kiautschou Bay Leased Territory until retrocession to China on 10 December 1922 under the Shantung Treaty (CHN-1921-1932)."),
        ],
        "anchor": "kiautschou-bay",
        "summary": "The Kiautschou Bay Leased Territory (Deutsches Pachtgebiet Kiautschou, 6 March 1898 – 10 December 1922), leased by Imperial Germany around Jiaozhou Bay (Qingdao/Tsingtau) on the southeastern Shandong Peninsula and occupied by Japan from November 1914 until retrocession under the 1922 Shantung Treaty (unchanged boundaries across 1914, so unsplit per WP-P2).",
        "why": "`german kiautschou bay` (1911..1921, 3 pairs) has no polity in the registry. Created 2026-12-25 under WP-P2/WP-P4/WP-P6/WP-P7 for [whep-normalize](../sources/whep-normalize.md) (issue #706, batch 5).",
        "area_note": "OpenHistoricalMap relation 2889899 clipped to GADM 4.1 `CHN` ADM0 land excludes Jiaozhou Bay water and measures ~549.17 km2 against the official German leased land area of 552.0 km2 (-0.51% agreement; 0.00% overlap with sibling `WEH-1898-1930`).",
        "aliases": [
            ("german kiautschou bay", 1911, 1921, "", "whep-normalize (batch 5, 2026-12-25, #706): Kiautschou Bay Leased Territory (1898-1922; German lease and unchanged-boundary Japanese occupation)."),
        ],
    },
    {
        "code": "TIJ-1901-1943",
        "name": "Italian Concession of Tianjin (1901-1943)",
        "start_year": 1901,
        "end_year": 1943,
        "type": "colonial",
        "continent": "Asia",
        "sources": [SOURCE_REF, "whep-normalize"],
        "polygon_feature_id": "TIJ-1901-1943",
        "polygon_status": "assigned",
        "polygon_method": "constructed: build_tij_1901_1943() -- OpenHistoricalMap way 199889935 (Concessione italiana di Tientsin, CC0)",
        "predecessor": [],
        "successor": [],
        "containers": [
            ("CHN-1895-1913", 1901, 1913, "Italian Concession of Tianjin inside Qing China's CShapes 710 polygon (CHN-1895-1913)."),
            ("CHN-1913-1914", 1913, 1914, "Italian Concession of Tianjin inside Republic of China's CShapes 710 polygon (CHN-1913-1914)."),
            ("CHN-1914-1921", 1914, 1921, "Italian Concession of Tianjin inside Republic of China's CShapes 710 polygon (CHN-1914-1921)."),
            ("CHN-1921-1932", 1921, 1932, "Italian Concession of Tianjin inside Republic of China's CShapes 710 polygon (CHN-1921-1932)."),
            ("CHN-1932-1945", 1932, 1939, "Italian Concession of Tianjin inside Republic of China's CShapes 710 polygon prior to CHN-P22-1939-1953 (CHN-1932-1945)."),
            ("CHN-P22-1939-1953", 1939, 1943, "Italian Concession of Tianjin nested inside China proper (CHN-P22-1939-1953) per WP-P3 until Japanese occupation in September 1943."),
        ],
        "anchor": "italian-concession-tianjin",
        "summary": "The Italian Concession of Tianjin (Concessione italiana di Tientsin, 7 September 1901 – 10 September 1943), a 45.8-hectare (0.46 km2) Italian overseas concession on the left bank of the Hai He in central Tianjin, reported in IIA's 1909–1932 yearbooks as `TIENTSIN` / `TIEN-TSIN` at 0.5 km2 across the exact six data years 1911–1932.",
        "why": "`tianjin foreign concessions` (1911..1932, 6 pairs) maps 1-for-1 to the exact six distinct IIA data years (`1911, 1913, 1921, 1925, 1929, 1932`) of `TIENTSIN` / `TIEN-TSIN` (0.5 km2; dropped-decimal OCR 5.0 in 1929/1932) in `data/final/source_stated_areas.csv`. Created 2026-12-25 under WP-P2/WP-P3/WP-P4/WP-P6/WP-P7 for [whep-normalize](../sources/whep-normalize.md) (issue #706, batch 5).",
        "area_note": "OpenHistoricalMap way 199889935 measures 0.4533 km2 (45.33 ha) against the official 458,000 m2 (45.8 ha = 0.458 km2, -1.0%) and IIA 1909/1925 stated 0.5 km2 (-9.3%; 100.0% contained inside `CHN-*` and `CHN-P22-1939-1953`).",
        "aliases": [
            ("tianjin foreign concessions", 1911, 1932, "", "whep-normalize (batch 5, 2026-12-25, #706): Italian Concession of Tianjin (IIA TIENTSIN 0.5 km2 across exact 6 data years 1911-1932)."),
        ],
    },
    {
        "code": "KGW-1898-1945",
        "name": "Kwangchowan Leased Territory (1898-1945)",
        "start_year": 1898,
        "end_year": 1945,
        "type": "colonial",
        "continent": "Asia",
        "sources": [SOURCE_REF, "whep-normalize", "gadm-4.1"],
        "polygon_feature_id": "KGW-1898-1945",
        "polygon_status": "proxy",
        "polygon_method": "constructed: build_kgw_1898_1945() -- OpenHistoricalMap relation 2889933 (Territoire de Kouang-Tchéou-Wan, CC0) clipped to GADM 4.1 CHN Zhanjiang urban district (CHN.6.18.6_1)",
        "predecessor": [],
        "successor": [],
        "containers": [
            ("CHN-1895-1913", 1898, 1913, "Kwangchowan leased territory on the Leizhou Peninsula inside Qing China's CShapes 710 polygon (CHN-1895-1913)."),
            ("CHN-1913-1914", 1913, 1914, "Kwangchowan leased territory inside Republic of China's CShapes 710 polygon (CHN-1913-1914)."),
            ("CHN-1914-1921", 1914, 1921, "Kwangchowan leased territory inside Republic of China's CShapes 710 polygon (CHN-1914-1921)."),
            ("CHN-1921-1932", 1921, 1932, "Kwangchowan leased territory inside Republic of China's CShapes 710 polygon (CHN-1921-1932)."),
            ("CHN-1932-1945", 1932, 1939, "Kwangchowan leased territory inside Republic of China's CShapes 710 polygon prior to CHN-P22-1939-1953 (CHN-1932-1945)."),
            ("CHN-P22-1939-1953", 1939, 1945, "Kwangchowan leased territory nested inside China proper (CHN-P22-1939-1953) per WP-P3 until retrocession to China on 18 August 1945."),
        ],
        "anchor": "kwangchowan",
        "summary": "The Leased Territory of Kwangchowan (Territoire de Kouang-Tchéou-Wan / Guangzhouwan, May 1898 – 18 August 1945), a French leased enclave around modern Zhanjiang on the northeastern Leizhou Peninsula in Guangdong administered as part of French Indochina until formal retrocession to the Republic of China in August 1945.",
        "why": "`french indochina: guangzhouwan` (1913..1937, 5 pairs) has no polity in the registry. Created 2026-12-25 under WP-P2/WP-P3/WP-P4/WP-P6/WP-P7 for [whep-normalize](../sources/whep-normalize.md) (issue #706, batch 5).",
        "area_note": "OpenHistoricalMap relation 2889933 clipped to GADM 4.1 Zhanjiang urban district (`CHN.6.18.6_1`, excluding Suixi/Leizhou spillover outside the lease) measures ~1,077 km2 — sitting between the 1900 Service géographique de l'Indochine land survey of 842 km2 (IIA 1932–1933 `KUANG-TCHÉOU-OUAN`, +27.9% overshoot reflecting post-1958 Zhanjiang Bay / Donghai Dike coastal land reclamation in modern GADM coastlines, parallel to `MAC-1800-2025`) and the conventional 1,300 km2 (500 sq mi, -17.2%) figure.",
        "aliases": [
            ("french indochina: guangzhouwan", 1913, 1937, "", "whep-normalize (batch 5, 2026-12-25, #706): Kwangchowan (Guangzhouwan) French leased territory in Guangdong (1898-1945)."),
        ],
    },
    {
        "code": "CHN-JEH-1945-1955",
        "name": "Jehol Province (Rehe, 1945-1955)",
        "start_year": 1945,
        "end_year": 1955,
        "type": "subnational",
        "continent": "Asia",
        "sources": [SOURCE_REF, "whep-normalize"],
        "polygon_feature_id": "CHN-JEH-1945-1955",
        "polygon_status": "assigned",
        "polygon_method": "constructed: build_chn_jeh_1945_1955() -- Virtual Shanghai / ENP-China (MCGD, CC0 1.0) 1947-1949 ROC province boundary (p_47_49_na = 'Jehol', s_id = 15)",
        "predecessor": [],
        "successor": [],
        "containers": [
            ("CHN-1945-1947", 1945, 1947, "Jehol (Rehe) Province inside the Republic of China following Manchukuo's dissolution on 18 August 1945 (CHN-1945-1947)."),
            ("CHN-1947-1949", 1947, 1949, "Jehol (Rehe) Province inside the Republic of China's 1947 constitutional period (CHN-1947-1949)."),
            ("CHN-1949-1950", 1949, 1950, "Jehol (Rehe) Province inside the People's Republic of China's first months (CHN-1949-1950)."),
            ("CHN-1950-2025", 1950, 1955, "Jehol (Rehe) Province inside the People's Republic of China until provincial abolition on 30 July 1955 (CHN-1950-2025)."),
        ],
        "anchor": "jehol-province",
        "summary": "Jehol (Rehe) Province (18 August 1945 – 30 July 1955), restored to Chinese provincial administration north of the Great Wall (centred on Chengde, Chaoyang, and Chifeng) after Manchukuo's surrender and retained until its 1955 partition across Hebei, Liaoning, and Inner Mongolia; reported separately from `China 22 provinces` and `China Manchuria` in FAO 1952 (1947).",
        "why": "`china: jehol` (1947, 1 pair; FAO 1952 stated 179,980 km2) has no polity in the registry (also logged as `oq-jehol-sikang` on [chn-p22-1939-1953](chn-p22-1939-1953.md)). Created 2026-12-25 under WP-P2/WP-P4/WP-P6/WP-P7 for [whep-normalize](../sources/whep-normalize.md) (issue #706, batch 5).",
        "area_note": "Virtual Shanghai / ENP-China 1947–1949 ROC province boundary (`Jehol`, `s_id = 15`) measures ~149,531 km2 against FAO 1952's 1947 stated 179,980 km2 (-16.9%, within Check A's 25% threshold; 100.0% inside `CHN-1945-1947` through `CHN-1950-2025`). Cross-source vintage offsets against `MAN-1945-1950` / `MAN-1950-1955` (17.2%, caused by modern GADM Liaoning `CHN.18_1` absorbing Chaoyang/Fuxin in 1955) and `CHN-P22-1939-1953` (3.4%, modern GADM Chengde boundary offset) are pinned as non-nested straddles in `validate_containment_sibling_overlaps.py`.",
        "aliases": [
            ("china: jehol", 1947, 1947, "", "whep-normalize (batch 5, 2026-12-25, #706): Jehol (Rehe) Province of China (1947 FAO/yearbook reporting unit)."),
        ],
    },
    {
        "code": "CHN-SIK-1939-1955",
        "name": "Sikang Province (Xikang, 1939-1955)",
        "start_year": 1939,
        "end_year": 1955,
        "type": "subnational",
        "continent": "Asia",
        "sources": [SOURCE_REF, "whep-normalize"],
        "polygon_feature_id": "CHN-SIK-1939-1955",
        "polygon_status": "assigned",
        "polygon_method": "constructed: build_chn_sik_1939_1955() -- Virtual Shanghai / ENP-China (MCGD, CC0 1.0) 1947-1949 ROC province boundary (p_47_49_na = 'Xikang', s_id = 3)",
        "predecessor": [],
        "successor": [],
        "containers": [
            ("CHNT-1947-1949", 1947, 1949, "Sikang (Xikang) Province (full 1947 ROC extent including western Kham, matching FAO 1952's 451,520 km2) inside CHNT-1947-1949 (98.2% spatially contained)."),
            ("CHN-1950-2025", 1950, 1955, "Sikang (Xikang) Province inside the People's Republic of China until provincial abolition on 30 July 1955 (CHN-1950-2025; 98.2% spatially contained)."),
        ],
        "anchor": "sikang-province",
        "summary": "Sikang (Xikang) Province (1 January 1939 – 30 July 1955), the Republic of China and early PRC province spanning eastern and western Kham between Sichuan and central Tibet, reported separately in FAO 1952 (1947) at 451,520 km2 alongside `China 22 provinces`, `China Manchuria`, `China Sinkiang`, `China Jehol`, and `Tibet` (whose six parts sum to 9,700,330 vs 9,736,290 km2 for `China` whole).",
        "why": "`china: sikang` (1947, 1 pair; FAO 1952 stated 451,520 km2) has no polity in the registry (also logged as `oq-jehol-sikang` on [chn-p22-1939-1953](chn-p22-1939-1953.md)). FAO's 451,520 km2 stated area settles the territorial scope unambiguously as the full 1947 ROC province rather than eastern Kham alone. Created 2026-12-25 under WP-P2/WP-P4/WP-P6/WP-P7 for [whep-normalize](../sources/whep-normalize.md) (issue #706, batch 5).",
        "area_note": "Virtual Shanghai / ENP-China 1947–1949 ROC province boundary (`Xikang`, `s_id = 3`) measures ~409,999 km2 against FAO 1952's 1947 stated 451,520 km2 (-9.2% agreement; 98.2% inside `CHNT-1947-1949` and `CHN-1950-2025`). Inside `CHN-1950-2025`, cross-source vintage overlaps with `CHN-XZ-1951-2025` (60.3%, modern post-1955 TAR absorbing Chamdo) and `CHN-P22-1939-1953` (2.1%, modern GADM Sichuan prefecture offset) are pinned as non-nested straddles in `validate_containment_sibling_overlaps.py`.",
        "aliases": [
            ("china: sikang", 1947, 1947, "", "whep-normalize (batch 5, 2026-12-25, #706): Sikang (Xikang) Province of China (1947 FAO/yearbook reporting unit, 451,520 km2)."),
        ],
    },
]


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def _render_polity_page(spec: dict, measured_km2: float | None) -> str:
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
    lines.extend([
        "---",
        "",
        f"# {spec['name']}",
        "",
        "## Summary",
        "",
        f"{spec['summary']} [{SOURCE_REF} §{spec['anchor']}](../sources/{SOURCE_REF}.md#{spec['anchor']})",
        "",
        "## Why this entry exists",
        "",
        spec["why"],
        "",
        "## Territorial extent",
        "",
        (
            f"**Polygon status: `{spec['polygon_status']}`.** {spec['polygon_method']}."
            + (f" Measured WGS84 geodesic area: **{measured_km2:,.2f} km2**." if measured_km2 is not None else "")
            + f" {spec['area_note']}"
        ),
        "",
        "## Predecessors and successors",
        "",
        "None declared in chain frontmatter; historical boundary transitions and overlapping national polities are described in the summary.",
        "",
        "## Sourced claims",
        "",
        f"- Territorial identity, dates, and reference area verified from [{SOURCE_REF} §{spec['anchor']}](../sources/{SOURCE_REF}.md#{spec['anchor']}).",
        "- Source reporting scope and unresolved label-years documented in [whep-normalize](../sources/whep-normalize.md).",
        "",
        "## Contradictions",
        "",
        "None identified.",
        "",
        "## Data routing",
        "",
        "Routed by `whep-normalize` aliases (layer B unaffected):",
        "",
    ])
    for lbl, ys, ye, disp, _ in spec["aliases"]:
        yr_txt = f"{ys}" if ys == ye else f"{ys}-{ye}"
        disp_txt = f" (`disposition: {disp}`)" if disp else ""
        lines.append(f"- `{lbl}` ({yr_txt}){disp_txt}, source `whep-normalize`.")
    lines.extend([
        "",
        "## Decisions",
        "",
        "- **Created 2026-12-25** in `whep-normalize` batch 5 from reproducibly fetched CC0 historical vector datasets (OpenHistoricalMap and Virtual Shanghai / ENP-China; WP-P2/WP-P3/WP-P4/WP-P6/WP-P7; issue #706). Published `polygon_area_km2` is computed deterministically as WGS84 geodesic area on build (WP-P6b).",
        "",
        "## Open questions",
        "",
        "None.",
        "",
    ])
    return "\n".join(lines)


def _cea_area_km2(wkb: bytes) -> float:
    gs = gpd.GeoSeries([shapely.from_wkb(wkb)], crs="EPSG:4326").to_crs(EQUAL_AREA_CEA)
    return round(float(gs.iloc[0].area / 1e6), 4)


def _finalize_built_geom(raw_ogr: ogr.Geometry, code: str) -> tuple[bytes, float]:
    """Simplify within 2% area budget (keeping micro-polygons unsimplified), densify, s2-repair."""
    if raw_ogr.GetGeometryType() != ogr.wkbMultiPolygon:
        raw_ogr = ogr.ForceToMultiPolygon(raw_ogr)
    raw_wkb = bytes(raw_ogr.ExportToWkb())
    raw_cea = _cea_area_km2(raw_wkb)
    raw_sh = shapely.make_valid(shapely.from_wkb(raw_wkb))
    before_area = raw_sh.area

    # Keep micro-polygons (<10 km2) unsimplified so simplification never distorts small enclaves.
    tols = (0.0,) if raw_cea < 10.0 else (0.01, 0.005, 0.002, 0.001, 0.0005, 0.0)
    chosen_wkb: bytes | None = None
    for eps in (0.0, 1e-4, 5e-4):
        base_sh = raw_sh if eps == 0.0 else shapely.make_valid(raw_sh.buffer(eps).buffer(-eps))
        for tol in tols:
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
    return chosen_wkb, round(raw_cea, 1) if raw_cea >= 10.0 else round(raw_cea, 2)


def _setup_geodata_links(geodata_dir: Path) -> list[Path]:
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

    local_gadm = local_gd / "gadm-4.1"
    local_gadm.mkdir(parents=True, exist_ok=True)
    src_gadm = geodata_dir / "gadm-4.1"
    if src_gadm.exists():
        for f in src_gadm.glob("gadm41_*.gpkg"):
            link_if_missing(local_gadm / f.name, f)
    return created


def _cleanup_links(links: list[Path]) -> None:
    for p in reversed(links):
        if p.is_symlink():
            p.unlink()
    local_gd = REPO / "data" / "geodata"
    for sub in ("gadm-4.1",):
        d = local_gd / sub
        if d.is_dir() and not any(d.iterdir()):
            d.rmdir()


def build_batch5_geometries() -> tuple[dict[str, bytes], dict[str, float]]:
    sys.path.insert(0, str(REPO / "scripts" / "sources" / "constructed"))
    import build as cbuild  # noqa: E402

    builders_by_code = {code: fn for code, _, fn, _ in cbuild.BUILDERS}
    new_wkbs: dict[str, bytes] = {}
    raw_cea_areas: dict[str, float] = {}

    for spec in NEW_POLITIES:
        code = spec["code"]
        raw_og = builders_by_code[code]()
        wkb, raw_cea = _finalize_built_geom(raw_og, code)
        new_wkbs[code] = wkb
        raw_cea_areas[code] = raw_cea
        geo_km2 = bd.geodesic_area_km2(ogr.CreateGeometryFromWkb(wkb))
        print(f"  BUILT {code:20s} raw_cea={raw_cea:,.2f} km2  shipped_geodesic={geo_km2:,.2f} km2")

    return new_wkbs, raw_cea_areas


def update_wiki_pages(measured_areas: dict[str, float]) -> None:
    print("\nStep 2: Writing 5 new polity pages...")
    for spec in NEW_POLITIES:
        code = spec["code"]
        dest = WIKI_DIR / f"{code.lower()}.md"
        content = _render_polity_page(spec, measured_areas.get(code))
        if not dest.exists() or dest.read_text(encoding="utf-8") != content:
            _atomic_write_text(dest, content)
            print(f"  wrote {dest.relative_to(REPO)}")


def update_applied_aliases() -> None:
    print("\nStep 3: Upserting 5 whep-normalize aliases in applied_aliases.csv...")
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
    print("\nStep 5: Upserting 5 new constructed entries in polygon_feature_index.csv...")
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
    args = ap.parse_args()
    geodata_dir = Path(args.geodata_dir)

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

    links = _setup_geodata_links(geodata_dir)
    try:
        print("Step 1: Building 5 new constructed polygons...")
        new_wkbs, raw_cea_areas = build_batch5_geometries()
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

    print("\nDONE: whep-normalize Batch 5 (#706) applied cleanly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
