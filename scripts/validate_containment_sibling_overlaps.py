#!/usr/bin/env python3
"""Two members of one container may not cover the same ground in the same years.

WHY THIS EXISTS. `data/final/polity_containment.csv` says what sits inside what, and the natural
use of it is to SUM a container's members: the regions of Italy add up to Italy. That sum is only
right if the members TILE the container -- if no two of them claim the same ground over the same
years. `validate_polity_containment.py` checks each edge on its own (real codes, inside both spans,
every subnational row covered), and nothing checked the edges against each other.

What that let through, measured on 2026-09-24 against the ESRI:54034 polygons: five reporting
AGGREGATES declared directly under the national row BESIDE their own parts, so a member sum counted
the parts' ground twice --

    ITA-1919-2025  ITA-PVA-1861-2025 (Piemonte with Valle d'Aosta)  with  ITA-21-1970-2025 (99.99%)
                                                                    and   ITA-23-1948-2025 (99.88%)
    ITA-1919-2025  ITA-ABM-1861-2025 (Abruzzi e Molise)             with  ITA-65-1970-2025 (99.86%)
                                                                    and   ITA-67-1963-2025 (99.93%)
    ITA-1919-2025  ITA-32-1919-2025 (Trentino-Alto Adige)          with  ITA-BZ-1919-2025 (99.79%)
                                                                    and   ITA-TN-1919-2025 (99.80%)
    FRA-1919-2025  FRA-20R-1800-2025 (Corsica, whole island)        with  FRA-2A-1975-2025 (99.90%)
    FRA-1919-2025  FRA-SSO-1860-2025 (Seine-et-Oise + suburban Seine) with FRA-91-1968-2025 (99.35%)

(share = the smaller member's area inside the larger). Every one of those parts was re-edged onto
its aggregate for the overlapping years, so the chain is part -> aggregate -> country and the
country's direct members tile it again. That is the fix this gate protects.

Its first run found a ninth, which the audit had not: HYD-1724-1948 and INU-1937-1947 both inside
IND-1937-1947, 100.00% of Hyderabad's 211,298 km2 shared. INU is the future-Union territory on
present boundaries (fao1952's `India`), which includes Hyderabad, and it had been added the same day
beside the Hyderabad edge. Hyderabad now sits inside INU for 1937-1947.

THE CHECK. For every container, every pair of distinct members whose EDGE intervals overlap
(`end_year` exclusive, as everywhere in this repo: the edges [1861,1866) and [1866,1870) share no
year) is intersected, and the intersection is normalised by the SMALLER member's area. A pair above
--max-share fails unless it is listed in BASELINE below with the measured share and the reason.

WHY `polity_composition.csv` DOES NOT EXEMPT SIBLINGS (issue #740 / WP-P3). Earlier versions of
this gate exempted any pair registered in `pipelines/polity-autoimprove/state/polity_composition.csv`
on the mistaken assumption that the registry held non-nested straddlers. In fact every row in
`polity_composition.csv` is `partition` or `nested` (enforced >= 95% contained by
`validate_composition_sums.py`), so that exemption silently bypassed every registered union/part
pair in the database -- letting all 10 Chilean constituent regions sit directly under CHL-1902-2025
beside CHL-BINB, CHL-LLLR, and CHL-OTR (59.55 Mha overlap, fixed in #754). Under WP-P3, union parts
must form a directed `member_code -> union_code -> container_code` hierarchy regardless of
composition registration; only genuine non-nested straddlers (where neither polygon contains the
other, such as SCG-XK / SER) belong in BASELINE.

BASELINE is BIDIRECTIONAL: an entry whose pair no longer overlaps above the threshold fails too, so
the list stays a record of live decisions rather than of past ones.

WHY 2%. After the re-edging the largest sibling overlap anywhere is 0.74% (USA-CT-1800-2025 /
USA-RI-1790-2025, 21 km2 of the smaller state), then AUS-ACT-1911-2025 / AUS-NSW-1901-2025 at 0.71%
and JPN-26-1871-2025 / JPN-27-1871-2025 at 0.61% -- outline resolution along a shared border,
not territory. An aggregate beside its part scores ~99%, and a real straddle scores its straddle
share, so the threshold sits well clear of the noise and far below every defect of this shape.
The Portuguese districts that straddle NUTS II regions (PRT-01-1835-2025 is 63% Centro) do NOT
appear: they are depth-split already -- under PRT-1800-2025 until 1986 and under their NUTS II
region from 1986 -- so a district and a region are never siblings in the same year.

WHAT IT DOES NOT CHECK. Only direct siblings. A grandchild overlapping its parent's sibling is
already a sibling overlap one level up, so it is caught where it is introduced. A member with no
geometry cannot be measured; such pairs are counted and printed, never silently dropped.

Usage:
  python3 scripts/validate_containment_sibling_overlaps.py [--max-share 0.02] [--list]
"""
from __future__ import annotations

import argparse
import csv
import itertools
import math
import os
import sys
from collections import defaultdict

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EDGES = os.path.join(REPO, "data/final/polity_containment.csv")
GPKG = os.path.join(REPO, "data/final/polities_database.gpkg")
EQUAL_AREA = "ESRI:54034"

# Minimum number of measured sibling pairs. The live table yields 24,034 pairs whose intervals
# overlap (2026-09-24); if a refactor stopped reading the edges, the gate would find no overlap and
# PASS by having measured nothing.
MIN_PAIRS_MEASURED = 5000

# (container, member_a, member_b) with a and b sorted -> reason. Empty on 2026-09-24: every pair
# above the threshold was an aggregate declared beside its own part and was fixed by re-edging.
BASELINE: dict[tuple[str, str, str], str] = {
    # Added 2026-10-07 (issue 686), measured 87.77% of the smaller (77,228 km2), 1999-2006.
    # SER-1945-2006 is the Serbian republic WITH Kosovo; SCG-XK-1999-2006 is the reporting area
    # "Serbia and Montenegro excluding Kosovo". Each holds ground the other lacks (Kosovo;
    # Montenegro), so neither can be re-edged onto the other: they are two different ways of
    # cutting SCG-1992-2006, used by different sources, and are never summed together.
    ("SCG-1992-2006", "SCG-XK-1999-2006", "SER-1945-2006"):
        "straddle: Serbia with Kosovo against Serbia and Montenegro without Kosovo (issue 686)",
    # Added 2026-12-25 (whep-normalize batch 4, issue #706): IND-1937-1947 admits two orthogonal
    # cross-cutting partitions used by different statistical series: the pre-1947 constitutional
    # cut (IND-BRP-1937-1947 British Provinces + IND-PST-1886-1947 Princely States, 0.00% overlap
    # with each other) and the 1947 Dominion partition cut (INU-1937-1947 + PAK-1937-1947, 0.00%
    # overlap with each other). Neither cut nests inside the other (exact SCG-1992-2006 straddle
    # shape); IND-JK-1846-1947 now nests inside IND-PST-1886-1947 under WP-P3, retiring the prior
    # IND-JK / PAK cross-source border-offset entry.
    ("IND-1937-1947", "IND-BRP-1937-1947", "INU-1937-1947"):
        "straddle: British Provinces vs future Indian Union (orthogonal constitutional vs 1947 partition cuts, 71.77%; issue 706)",
    ("IND-1937-1947", "IND-BRP-1937-1947", "PAK-1937-1947"):
        "straddle: British Provinces vs future Pakistan (orthogonal constitutional vs 1947 partition cuts, 68.59%; issue 706)",
    ("IND-1937-1947", "IND-PST-1886-1947", "INU-1937-1947"):
        "straddle: Princely States vs future Indian Union (orthogonal constitutional vs 1947 partition cuts, 72.35%; issue 706)",
    ("IND-1937-1947", "IND-PST-1886-1947", "PAK-1937-1947"):
        "straddle: Princely States vs future Pakistan (orthogonal constitutional vs 1947 partition cuts, 31.39%; issue 706)",
    # Added 2026-12-25 (whep-normalize batch 5, issue #706): Virtual Shanghai / ENP-China 1947-1949
    # ROC provincial boundaries (`CHN-JEH-1945-1955` Jehol, `CHN-SIK-1939-1955` Sikang) coexist inside
    # the 1945-1955 China rows beside modern post-1955 GADM 4.1 proxies (`MAN-1945-1950` /
    # `MAN-1950-1955` whose modern Liaoning `CHN.18_1` absorbed Chaoyang/Fuxin after Jehol's 1955
    # abolition; `CHN-XZ-1951-2025` whose modern TAR `CHN.29_1` absorbed Chamdo after Sikang's 1955
    # abolition; and `CHN-P22-1939-1953` whose modern prefecture subtraction differs along Hebei and
    # Sichuan lines). Neither member contains the other; pinning preserves authentic 1947 ROC areas
    # (149.5k vs 180.0k FAO Jehol; 410.0k vs 451.5k FAO Sikang) and zero WKB drift on untouched rows.
    ("CHN-1945-1947", "CHN-JEH-1945-1955", "CHN-P22-1939-1953"):
        "vintage offset: Virtual Shanghai 1947 Jehol vs modern GADM Chengde boundary in CHN-P22 (3.38%; issue 706)",
    ("CHN-1945-1947", "CHN-JEH-1945-1955", "MAN-1945-1950"):
        "vintage straddle: Virtual Shanghai 1947 Jehol vs modern post-1955 Liaoning proxy in MAN-1945-1950 (17.21%; issue 706)",
    ("CHN-1947-1949", "CHN-JEH-1945-1955", "CHN-P22-1939-1953"):
        "vintage offset: Virtual Shanghai 1947 Jehol vs modern GADM Chengde boundary in CHN-P22 (3.38%; issue 706)",
    ("CHN-1947-1949", "CHN-JEH-1945-1955", "MAN-1945-1950"):
        "vintage straddle: Virtual Shanghai 1947 Jehol vs modern post-1955 Liaoning proxy in MAN-1945-1950 (17.21%; issue 706)",
    ("CHN-1949-1950", "CHN-JEH-1945-1955", "CHN-P22-1939-1953"):
        "vintage offset: Virtual Shanghai 1947 Jehol vs modern GADM Chengde boundary in CHN-P22 (3.38%; issue 706)",
    ("CHN-1949-1950", "CHN-JEH-1945-1955", "MAN-1945-1950"):
        "vintage straddle: Virtual Shanghai 1947 Jehol vs modern post-1955 Liaoning proxy in MAN-1945-1950 (17.21%; issue 706)",
    ("CHN-1950-2025", "CHN-JEH-1945-1955", "CHN-P22-1939-1953"):
        "vintage offset: Virtual Shanghai 1947 Jehol vs modern GADM Chengde boundary in CHN-P22 (3.38%; issue 706)",
    ("CHN-1950-2025", "CHN-JEH-1945-1955", "MAN-1950-1955"):
        "vintage straddle: Virtual Shanghai 1947 Jehol vs modern post-1955 Liaoning proxy in MAN-1950-1955 (17.21%; issue 706)",
    ("CHN-1950-2025", "CHN-P22-1939-1953", "CHN-SIK-1939-1955"):
        "vintage offset: Virtual Shanghai 1947 Sikang vs modern GADM Sichuan boundary in CHN-P22 (2.09%; issue 706)",
    ("CHN-1950-2025", "CHN-SIK-1939-1955", "CHN-XZ-1951-2025"):
        "vintage straddle: Virtual Shanghai 1947 Sikang (incl. Chamdo) vs modern post-1955 TAR proxy CHN-XZ (60.29%; issue 706)",
}


def _parse_int(value) -> int:
    fv = float(value)
    if not math.isfinite(fv) or not fv.is_integer():
        raise ValueError(f"not an integer year: {value!r}")
    return int(fv)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-share", type=float, default=0.02,
                    help="largest tolerated intersection as a share of the smaller member")
    ap.add_argument("--list", action="store_true", help="print the largest pairs below the threshold")
    args = ap.parse_args()

    try:
        import geopandas as gpd
    except ImportError as exc:
        print(f"FAIL: geopandas unavailable ({exc})")
        return 2
    for path in (EDGES, GPKG):
        if not os.path.exists(path):
            print(f"FAIL: {os.path.relpath(path, REPO)} missing")
            return 2

    with open(EDGES, newline="", encoding="utf-8") as fh:
        edges = list(csv.DictReader(fh))

    by_container: dict[str, list[tuple[str, int, int]]] = defaultdict(list)
    member_codes: set[str] = set()
    for e in edges:
        member = e["member_code"].strip()
        member_codes.add(member)
        by_container[e["container_code"].strip()].append(
            (member, _parse_int(e["start_year"]), _parse_int(e["end_year"])))

    g = gpd.read_file(GPKG)
    g = g[
        g.polity_code.isin(member_codes)
        & g.geometry.notna()
        & ~g.geometry.is_empty
    ].to_crs(EQUAL_AREA)
    geo = dict(zip(g.polity_code, g.geometry.buffer(0)))

    measured, no_geometry = 0, 0
    over: dict[tuple[str, str, str], tuple[float, float, int, int]] = {}
    below: list[tuple[float, str, str, str, int, int]] = []
    for container, members in sorted(by_container.items()):
        # One member may carry several edges to one container; merge nothing, but measure a pair
        # of MEMBERS once, over the union of the years in which any of their edges overlap.
        pairs: dict[tuple[str, str], list[int]] = {}
        for (a, sa, ta), (b, sb, tb) in itertools.combinations(members, 2):
            if a == b:
                continue
            s, t = max(sa, sb), min(ta, tb)
            if s >= t:
                continue
            key = tuple(sorted((a, b)))
            span = pairs.setdefault(key, [s, t])
            span[0], span[1] = min(span[0], s), max(span[1], t)
        for (a, b), (s, t) in sorted(pairs.items()):
            ga, gb = geo.get(a), geo.get(b)
            if ga is None or gb is None or ga.is_empty or gb.is_empty:
                no_geometry += 1
                continue
            measured += 1
            ax0, ay0, ax1, ay1 = ga.bounds
            bx0, by0, bx1, by1 = gb.bounds
            if ax1 < bx0 or bx1 < ax0 or ay1 < by0 or by1 < ay0:
                continue
            smaller = min(ga.area, gb.area)
            if smaller <= 0 or not ga.intersects(gb):
                continue
            inter = ga.intersection(gb).area
            share = inter / smaller
            if share > args.max_share:
                over[(container, a, b)] = (share, inter / 1e6, s, t)
            elif share > 0:
                below.append((share, container, a, b, s, t))

    problems: list[str] = []
    if measured < MIN_PAIRS_MEASURED:
        problems.append(
            f"LIVE: only {measured} sibling pair(s) were measured (expected >= "
            f"{MIN_PAIRS_MEASURED}); the gate cannot pass by having nothing to compare")

    for key, (share, km2, s, t) in sorted(over.items()):
        container, a, b = key
        if key in BASELINE:
            continue
        problems.append(
            f"OVERLAP: {a} and {b} are both declared inside {container} for {s}-{t} and share "
            f"{km2:,.0f} km2, {share:.2%} of the smaller -- summing {container}'s members counts "
            f"that ground twice. If one contains the other, re-edge the part onto the whole for "
            f"those years (container: block on its wiki page; WP-P3); if neither contains the "
            f"other (a non-nested straddle), pin the pair in BASELINE with its measured share "
            f"and reason.")
    for key, why in sorted(BASELINE.items()):
        if key not in over:
            problems.append(
                f"STALE BASELINE: {key[1]} / {key[2]} in {key[0]} no longer overlaps above "
                f"{args.max_share:.0%}; remove it from BASELINE ({why})")

    print(f"{len(edges)} containment edge(s) over {len(by_container)} container(s); "
          f"{measured} sibling pair(s) with overlapping years measured, {no_geometry} without "
          f"geometry on one side")
    print(f"  above {args.max_share:.0%} of the smaller member: {len(over)} "
          f"({len(set(over) & set(BASELINE))} baselined)")
    top = sorted(below, reverse=True)[: (20 if args.list else 3)]
    if top:
        print("  largest pairs below the threshold (outline resolution along a shared border):")
        for share, container, a, b, s, t in top:
            print(f"    {share:.2%}  {a} / {b} in {container} {s}-{t}")

    if problems:
        print(f"\nFAIL: {len(problems)} problem(s)\n")
        for p in problems:
            print(f"  {p}")
        return 1
    print("\nPASS: no two members of one container cover the same ground in the same years")
    return 0


if __name__ == "__main__":
    sys.exit(main())
