#!/usr/bin/env python3
"""Two coexisting polities may overlap only by a pinned amount of ground.

WHAT THIS IS FOR. Intersect the live polity set for one year against a grid and each
cell is handed to every polity whose polygon covers it. Where two coexisting polygons
cover the SAME ground, the cell is claimed twice, so a per-hectare rate applied to
claimed territory delivers that cell's quantity twice. `validate_shared_polygons.py`
forbids the extreme case -- two live rows on ONE polygon -- and cannot see partial
overlap, which is where nearly all of the remaining over-claim lives: measured on the
2015 slice, 544 of 68,549 half-degree cells claim more than they contain, 30.73 Mha in
excess (issue 143).

THE ISSUE THIS CLOSES HALF OF. Issue 143 separated that residual into three classes and
argued that a tolerance written before the largest class is decided has to be wide enough
to swallow 267,078 km2 of Western Sahara, at which point it means nothing. PR 247 decided
class 2 -- a polity's polygon is GROSS of the sub-polities that are themselves rows, see
`wiki/log.md` under `decision-nested-subpolity-polygons-are-gross` -- and left class 1
(disputed sovereignty) explicitly open, because netting, splitting or leaving the ESH/MAR
and ISR/PSE overlaps explicit is a territorial judgement this database will not invent.
This gate is the OTHER half: it pins the long tail so it cannot grow, and it does so
WITHOUT deciding class 1, by naming every substantial overlap individually with the class
it belongs to.

THE SEPARATION THAT MAKES THAT POSSIBLE, measured rather than assumed. Expressed as a
share OF THE SMALLER polity, the classes do not touch: before rebinding the four modern
Cliopatria rows to CShapes 2.0 (2026-12-25, issue 143), the sliver tail reached 1.07%
(`MMR-1885-2025`/`THA-1909-2025`) and the Saudi-Yemen frontier was 6.58% of Yemen; after
all mechanical repairs (including Andorra's GISCO rebinding and microstate carving against
France, Spain, Switzerland, and Austria), the largest remaining sliver is 261.7 km2
(`ESH-1975-2025`/`MRT-1979-2025`, 0.10%) and the largest share is 0.85%
(`JOR-1946-2025`/`PSE-1948-2025`, 52.8 km2), while every disputed or nested pair is 19.2%
or more -- most of them above 79%. Anything around 10% therefore splits "two sources
disagreeing about where a border runs" from "two rows claiming the same territory on
purpose". This gate uses 10%: above it, a pair must be NAMED and CLASSIFIED below; at or
below it, the pair is a resolution artefact and only its size is gated.

  A  SUBSTANTIAL   a coexisting pair overlapping >= --substantive of the smaller polity
                   must appear in DECIDED_OVERLAPS with its class. A new one is a real
                   finding -- either a mis-binding of a whole territory (the class
                   `validate_shared_polygons` catches only when the polygon is literally
                   shared) or a new coding of contested ground that needs a decision.
                   Bidirectional: an entry that stops overlapping substantially in every
                   checked year is reported too, so a resolved pair cannot leave a pin
                   behind that quietly protects nothing.
  B  LARGE SLIVER  a sub-threshold pair above --max-sliver km2 must be pinned with its
                   measured size (+-5%). Zero remain after Saudi/Yemen and the four
                   Cliopatria-to-CShapes rebindings (MMR, NPL, NLD, OMN; issue 143), so
                   any new >500 km2 border disagreement fails immediately.
  C  TAIL BUDGET   the total of every remaining sliver pair, per checked year, must not
                   exceed its pinned budget. This is the "tolerance for the long tail"
                   issue 143 asked for, and it is a BUDGET rather than a per-pair
                   tolerance on purpose: ~148-178 pairs of ~0.01% each are individually
                   small and collectively ~2,621 km2 (2015) that a consumer double-counts.

WHY YEARS >= 1990 ONLY. The checked years are 1990, 2000, 2010, 2015 and 2020. Earlier
slices are dominated by the class-2 convention at colonial scale -- measured, 1925 has ~50
substantial pairs totalling 11.46 MILLION KM2, which is 1,145.68 Mha (`AOF`/`MLI`,
`AEF`/`TCD`, `ALK`/`USA` and so on), every one of them the gross-polygon decision working as
decided -- and enumerating 50 federation/member pairs per year here would restate
`validate_spatial_containment.py`'s container list in a second place, where it would rot.
THE UNIT MATTERS AND THIS LINE HAD IT WRONG BY 100x: it read "11.46 Mha", which is 114,600
km2 -- smaller than the single pair `AOF-1895-1960`/`NER-1922-1947` at 1,181,744 km2. The
repo's convention is km2 x 100 (issue 143's headline: `331,429 km2 (33.14 Mha)`), so the
figure understated the excluded exposure by two orders of magnitude and made the gap read as
a third of issue 143's 33.14 Mha at 2015 when it is about 35x larger. Re-measured per slice
(live real rows, ESRI:54034, >1 km2, substantial = >=10% of the smaller):

    1900  229 pairs  11,656,352 km2   70 substantial      1950  279  13,931,690  68
    1910  237        12,803,414       69                  1960  215   2,243,354  33
    1925  236        11,488,670       55                  1975  173     916,741  15
    1938  243        11,879,720       59

The exclusion itself stands on its stated reason -- these are the convention working as
decided -- and not on the size, which is why correcting the size changes no behaviour here.

The consequence is a real gap and it is named rather than hidden: a NEW pre-1990
whole-territory mis-binding is not caught by this gate. The fallback below is also narrower
than it looks: `validate_spatial_containment` reports a CONTAINER only where a polygon holds
THREE OR MORE contemporaneous rows of other families, so a parent nesting one or two
children is invisible to it by construction. Measured across the seven slices above, of 158
substantial pre-1990 pairs, 101 are covered by LEGITIMATE_CONTAINERS and 2 by
polity_composition.csv, leaving 55 pairs and 8,482,403 km2 in neither registry --
`IND-1937-1947`/`PAK-1937-1947`, `OTT`/`TUR`, `IND`/`MMR` (Burma inside British India),
`SNW`/`SWE`, `F248`/`SER`, `KOR`/`KRS`. Those are unwatched rather than wrong, and
`HYD`/`IND` shows the drift is real: it was a documented container until a geometry change
left it holding one row (issue 143). It is caught by `validate_shared_polygons` if the polygon is shared, by
`validate_composition_sums` if the pair sits inside a documented federation, and by
`validate_polygons` if the area is recorded.

WHAT IS NOT ASSERTED. That no cell over-claims. It still does, by 30.73 Mha, and the
first acceptance criterion of eduaguilera/whep#514 is not satisfiable until class 1 is
decided. What is asserted is that the part of the over-claim which is nobody's decision
cannot grow silently, and that the part which IS a decision is enumerated with its class.

Usage:
  python3 scripts/validate_coexisting_overlaps.py [--substantive 0.10] [--max-sliver 500]
"""
import argparse
import csv
import math
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSV = os.path.join(REPO, "data/final/polities_database.csv")
GPKG = os.path.join(REPO, "data/final/polities_database.gpkg")
EQUAL_AREA = "ESRI:54034"
from _common import DEAD_STATUS
MIN_OVERLAP_KM2 = 1.0

# ENCLAVE PAIRS THAT COEXIST BEFORE 1990 (issue 197). The YEARS grid below starts at 1990
# for the reason in the docstring, which leaves three gross national-row enclave overlaps
# unwatched: each national row keeps its gross footprint under WP-P2/WP-P8 while the
# corresponding net exclusion rows (`IND-XFP-1949-1954`, `IND-XPT-1954-1961`) and
# containment edges (`data/final/polity_containment.csv`) resolve the overlap structurally.
#
# Measured in ESRI:54034, each at a year inside the overlap:
#
#     IND-1949-2025 / PTIND-1816-1961   3,719.08 km2   98% of Portuguese India (gross row)
#     IND-1949-2025 / FRIN-1816-1954      520.25 km2   95% of French India (gross row)
#     ITA-1919-1947 / VAT-1929-2025         0.53 km2  100% of the Holy See (1919-1928 Italian;
#                                                      contained edge declared for [1929, 1947))
#
# Post-1947 `ITA-1947-2025` no longer overlaps `VAT-1929-2025` or `SMR-1800-2025` (both were
# foreign across its entire 1947-2025 span and are now subtracted by `build_ita_1947_2025()`;
# locked at <= 0.01 km2 in RESOLVED_TOPOLOGY_MAX_KM2 below).
ENCLAVE_PINS = {
    ("IND-1949-2025", "PTIND-1816-1961", 1955): 3719.08,
    ("IND-1949-2025", "FRIN-1816-1954", 1950): 520.25,
    ("ITA-1919-1947", "VAT-1929-2025", 1935): 0.53,
}
ENCLAVE_TOLERANCE = 0.02      # 2%: simplification and CRS noise, not a territorial change

# RESOLVED PRODUCER-TOPOLOGY AND ENCLAVE PAIRS (issues 143 and 197).
# Each pair below was either a producer-created overlap (independent simplification of a shared
# border or simplification collapse of enclave holes) or an always-foreign enclave overlap, and
# has been repaired to <= 0.002 km2. Pinning an explicit <= 0.01 km2 (1 ha) ceiling guards both
# pre-1990 pairs and subnational pairs that sit outside the modern national YEARS grid.
RESOLVED_TOPOLOGY_MAX_KM2 = {
    # Shared CShapes 2.0 inner-German border (was 2.685 km2 planar / 264.45 ha spherical, now 0.0000)
    ("F77-1949-1990", "F78-1949-1990"): 0.01,
    # Always-independent enclaves subtracted from Italy / Papal States (issues 197, 143)
    ("ITA-1947-2025", "SMR-1800-2025"): 0.01,
    ("ITA-1947-2025", "VAT-1929-2025"): 0.01,
    ("ITA-1919-1947", "SMR-1800-2025"): 0.01,
    ("ITA-1870-1919", "SMR-1800-2025"): 0.01,
    ("ITA-1866-1870", "SMR-1800-2025"): 0.01,
    ("ITA-1861-1866", "SMR-1800-2025"): 0.01,
    ("PAP-1800-1860", "SMR-1800-2025"): 0.01,
    # Subnational GADM microstate overlaps created by independent 0.01-deg simplification (issue 143)
    ("FRA-06-1860-2025", "MCO-1800-2025"): 0.01,
    ("ITA-62-1970-2025", "VAT-1929-2025"): 0.01,
    ("ITA-45-1970-2025", "SMR-1800-2025"): 0.01,
    ("ITA-57-1861-2025", "SMR-1800-2025"): 0.01,
    # WP-P8 India exclusion polities (issue 197) and pre-1949 India enclave hole preservation (issue 143)
    ("IND-XFP-1949-1954", "FRIN-1816-1954"): 0.01,
    ("IND-XFP-1949-1954", "PTIND-1816-1961"): 0.01,
    ("IND-XPT-1954-1961", "PTIND-1816-1961"): 0.01,
    ("IND-1947-1949", "FRIN-1816-1954"): 0.01,
    ("IND-1947-1949", "PTIND-1816-1961"): 0.01,
    ("INU-1937-1947", "FRIN-1816-1954"): 0.01,
    ("IND-1937-1947", "FRIN-1816-1954"): 0.01,
    ("IND-1914-1937", "FRIN-1816-1954"): 0.01,
    ("IND-1893-1914", "FRIN-1816-1954"): 0.01,
    ("IND-1886-1893", "FRIN-1816-1954"): 0.01,
    ("IND-1800-1886", "FRIN-1816-1954"): 0.01,
    # Always-foreign European microstates (AND, LIE; Eurostat GISCO 2024) carved from
    # CShapes 2.0 neighbors (issue 143): eliminates all four remaining modern non-disputed
    # cross-source overlaps (AND/FRA 10.12, CHE/LIE 7.46, AND/ESP 3.62, AUT/LIE 1.59 km2)
    # plus pre-1919 CShapes neighbors to <= 0.0004 km2 while preserving official microstate areas.
    ("AND-1800-2025", "FRA-1919-2025"): 0.01,
    ("AND-1800-2025", "FRA-1871-1919"): 0.01,
    ("AND-1800-2025", "ESP-1800-2025"): 0.01,
    ("CHE-1800-2025", "LIE-1800-2025"): 0.01,
    ("AUT-1919-2025", "LIE-1800-2025"): 0.01,
    ("AUT-1918-1919", "LIE-1800-2025"): 0.01,
    ("AUH-1908-1918", "LIE-1800-2025"): 0.01,
}


# The years measured. Modern slices only, for the reason in the docstring. 2015 is the
# year issue 143 and eduaguilera/whep#514 both measured, so it is kept even though 2010
# and 2020 bracket it; 2025 is deliberately absent because `end_year` is EXCLUSIVE and
# every open-ended row ends AT 2025, so the 2025 slice is empty and would pin nothing.
YEARS = (1990, 2000, 2010, 2015, 2020)

# Signal A. Every coexisting pair overlapping >= 10% of the smaller polity, in at least
# one checked year, with the class it belongs to. Measured 2026-08-17 against
# data/final/polities_database.gpkg. `disputed` and `occupation` are class 1 of issue 143
# and are OPEN -- listed here so the gate can stay quiet about them without pretending
# they are resolved. `nested` is class 2, decided in wiki/log.md under
# `decision-nested-subpolity-polygons-are-gross`: the parent's polygon is gross of its
# sub-polities, so the overlap is the convention rather than a defect.
DECIDED_OVERLAPS = {
    # ---- class 1, disputed sovereignty: UNDECIDED, see wiki/log.md and issue 143 ----
    # 267,078 km2, 99.8% of Western Sahara. Both rows live, both polygons the same ground:
    # this database codes the claimant as well as the de facto controller where CShapes
    # codes only the controller. 81% of the whole residual on its own.
    ("ESH-1975-2025", "MAR-1979-2025"): "disputed",
    # 6,150 km2, 99.1% of Palestine. Same shape of problem, different territory.
    ("ISR-1979-2025", "PSE-1948-2025"): "disputed",
    # 14,951 km2, 99.8% of Timor-Leste, and only in the 1990/1995 slices: TLS-1800-2025
    # runs through the Indonesian annexation, which IDN-1976-2002 also covers. An
    # occupation coded from both sides, so class 1 rather than class 2.
    ("IDN-1976-2002", "TLS-1800-2025"): "occupation",
    # ---- class 2, nested sub-polity: DECIDED, polygons are gross ----
    # 7,027 km2, 93.2% of the Canaries, inside Spain's polygon.
    ("ESP-1800-2025", "ICN-1800-2025"): "nested",
    # whep-normalize (2026-09-30): the two plazas and the two bailiwicks, each drawn from the same
    # GADM feature as its joint row, sit inside it by construction (nested, declared as container
    # edges on the part's page).
    ("CEM-1800-2025", "ESP-CE-1800-2025"): "nested",
    ("CEM-1800-2025", "ESP-ML-1800-2025"): "nested",
    ("CHI-1800-2025", "GGY-1800-2025"): "nested",
    ("CHI-1800-2025", "JEY-1800-2025"): "nested",
    # 893 km2, 79.2% of Hong Kong, inside China's.
    ("CHN-1950-2025", "HKG-1898-2025"): "nested",
    # 6 km2, 19.2% of Macau, inside China's. Small in area, large in share, which is why
    # the threshold is a share and not a size.
    ("CHN-1950-2025", "MAC-1800-2025"): "nested",
    # REMOVED 2026-12-24 (issues 197, 143): ITA-1947-2025 / SMR-1800-2025 dropped 8.605 -> 0.000 km2
    # when build_ita_1947_2025() subtracted always-independent San Marino and Holy See; locked in
    # RESOLVED_TOPOLOGY_MAX_KM2 above.
    # ---- class 2 in the 1990 slice only: the USSR and the Pacific trust territory ----
    # F228-1945-1991 is the Soviet Union; its polygon is gross of the republics that are
    # rows in their own right. 86,011 km2 (Azerbaijan SSR), 65,965 (Latvia), 55,886
    # (Lithuania), 49,289 (Estonia), each 100.0% of the republic.
    ("AZE-SSR-1920-1991", "F228-1945-1991"): "nested",
    ("F228-1945-1991", "LVA-1940-1991"): "nested",
    ("F228-1945-1991", "LTU-1940-1991"): "nested",
    ("EST-1945-1991", "F228-1945-1991"): "nested",
    # TTPI-1947-1994 is the Trust Territory of the Pacific Islands, gross of the entities
    # that emerged from it: 503 km2 (99.9% of the Northern Marianas), 257 km2 (85.6% of
    # the Marshall Islands).
    ("MNP-1986-2025", "TTPI-1947-1994"): "nested",
    ("MHL-1874-2025", "TTPI-1947-1994"): "nested",
    # Issue 742: geographic components of the gross TTPI footprint, not a claim
    # of continued trusteeship. Order 3027 groups the four FSM states; the 1980
    # Trust Territory Code records Palau's post-1953 island bounds.
    ("FSM-1978-2025", "TTPI-1947-1994"): "nested",
    ("PLW-1953-2025", "TTPI-1947-1994"): "nested",
    # Issue 742 & 743: SI 2009/1751 preamble (d), (e), (j) records Ascension joining in 1922
    # and the Tristan group in 1938. SHN-ASC-1922-2025 (Saint Helena + Ascension, UN DYB 1949-52
    # / FAO 1952 Table 3 / FAO 1958 Table 3 fn 52) nests inside SHN-RA-1938-2025 from 1938, and
    # SHN-1834-2025 / ASC-1815-2025 nest inside SHN-ASC-1922-2025 from 1922 (WP-P3, WP-P7).
    ("ASC-1815-2025", "SHN-ASC-1922-2025"): "nested",
    ("ASC-1815-2025", "SHN-RA-1938-2025"): "nested",
    ("SHN-1834-2025", "SHN-ASC-1922-2025"): "nested",
    ("SHN-1834-2025", "SHN-RA-1938-2025"): "nested",
    ("SHN-ASC-1922-2025", "SHN-RA-1938-2025"): "nested",
    ("SHN-RA-1938-2025", "TDC-1816-2025"): "nested",
}

# Signal B. Sliver pairs above --max-sliver km2. Each is below the 10% share threshold, so
# none is a territory coded twice; they are two polygon sources disagreeing about where one
# border runs. Now empty: all five historical pins were source-vintage mismatches resolved
# onto coherent CShapes 2.0 footprints, and --max-sliver is tightened from 2,000 to 500 km2
# (largest remaining sliver is ESH-1975-2025 / MRT-1979-2025 at 261.7 km2).
LARGE_SLIVERS = {
    # Saudi/Yemen's former 29,828 km2 exception was a pre/post-2000
    # source-vintage mismatch, not an unresolved modern frontier (issue 143).
    # Coherent dated footprints remove it; no replacement tolerance is added.
    # REMOVED 2026-12-25 (issue 143): MMR-1885-2025/THA-1909-2025 (5,458.7 -> 0.0 km2),
    # CHN-1950-2025/MMR-1885-2025 (4,845.5 -> 25.8 km2), IND-1949-2025/NPL-1816-2025
    # (2,529.3 -> 3.7 km2), and CHN-1950-2025/NPL-1816-2025 (2,332.8 -> 5.7 km2) were all
    # caused by coarse Cliopatria snapshots (53-185 verts) bordering CShapes 2.0 neighbours.
    # Rebinding MMR, NPL, NLD, and OMN to CShapes 2.0 (gwcodes 775, 790, 210, 698) eliminated
    # all four large slivers (0.00 km2 raw) and halved the Class C tail budget below.
}
SLIVER_PIN_TOLERANCE = 0.05

# Signal C. The total of every sliver pair NOT in LARGE_SLIVERS, per year, in km2,
# re-measured 2026-12-25 after rebinding AND-1800-2025 to Eurostat GISCO 2024 and carving
# always-foreign AND/LIE out of their CShapes 2.0 neighbors (issue 143). Around 144-174
# pairs per year, consisting solely of 2,284.3 km2 (172 pairs) of independent 0.01-degree
# simplification slivers across raw-disjoint CShapes 2.0 borders plus 314.5 km2 (2 pairs)
# of Class 1 disputed cross-source borders (ESH/MRT 261.7, JOR/PSE 52.8 km2). Zero
# non-disputed cross-source slivers remain in 1990-2020.
#
# BIDIRECTIONAL, like every baseline here. Growth above 1% fails: adding a polity whose
# polygon disagrees with its neighbours' is legitimate work, and the pin's job is to make
# that show up as a number to re-record rather than as nothing at all. Falling more than
# 10% below fails too, because a tail that has been reduced must be re-pinned at its new
# size or the gate goes on protecting territory that is no longer there.
TAIL_BUDGET_KM2 = {
    1990: 2308.7,
    2000: 2543.2,
    2010: 2572.9,
    2015: 2598.7,
    2020: 2598.7,
}
TAIL_GROWTH_TOLERANCE = 0.01
TAIL_SHRINK_TOLERANCE = 0.10


_CONTAINMENT = os.path.join(os.path.dirname(CSV), "polity_containment.csv")


def _parse_int(value):
    try:
        fv = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(fv) or not fv.is_integer():
        return None
    return int(fv)


def _declares_container() -> dict[str, list[tuple[int, int]]]:
    """Container edge intervals per member_code. Read from the published table, so the gate
    checks what ships rather than what a writer intends; absent file means no exemptions."""
    cache = getattr(_declares_container, "_cache", None)
    if not isinstance(cache, dict) or cache.get("_path") != _CONTAINMENT:
        spans: dict[str, list[tuple[int, int]]] = {}
        if os.path.exists(_CONTAINMENT):
            with open(_CONTAINMENT, newline="", encoding="utf-8") as fh:
                for e in csv.DictReader(fh):
                    code = (e.get("member_code") or "").strip()
                    s = _parse_int(e.get("start_year"))
                    t = _parse_int(e.get("end_year"))
                    if code and s is not None and t is not None and s < t:
                        spans.setdefault(code, []).append((s, t))
        cache = {"_path": _CONTAINMENT, "spans": spans}
        _declares_container._cache = cache
    return cache["spans"]


def _subnational_codes() -> set[str]:
    out = set()
    with open(CSV, encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if (r.get("wiki_status") or "").strip() in DEAD_STATUS:
                continue
            if (r.get("polity_type") or "").strip() == "subnational":
                out.add(r["polity_code"])
    return out


def read_live() -> dict:
    """Live REAL polities and their spans. Aggregates are excluded because an aggregate's
    polygon is a union of its members BY DEFINITION -- reporting it as an overlap would be
    reporting the definition. Retired and superseded rows are excluded because they can
    never receive data, so ground they claim is claimed by nobody."""
    live = {}
    with open(CSV, encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if (r.get("wiki_status") or "").strip() in DEAD_STATUS:
                continue
            if (r.get("polity_type") or "").strip() == "aggregate":
                continue
            s = _parse_int(r.get("start_year"))
            e = _parse_int(r.get("end_year"))
            if s is None or e is None:
                continue
            live[r["polity_code"]] = (s, e)
    return live


def all_codes() -> set:
    with open(CSV, encoding="utf-8") as fh:
        return {r["polity_code"] for r in csv.DictReader(fh)}


def overlaps_by_year(live: dict) -> dict:
    """{year: [(km2, code_a, code_b, share_of_smaller), ...]} for every coexisting pair
    overlapping more than MIN_OVERLAP_KM2, measured in an equal-area projection.

    buffer(0) heals self-intersections before any area is taken, as in
    validate_spatial_containment and validate_shared_polygons: on an invalid ring
    `.area` is not trustworthy and the whole gate is areas."""
    import geopandas as gpd

    subnational = _subnational_codes()
    container_spans = _declares_container()

    def _exempt_in_year(code: str, yr: int) -> bool:
        if code not in subnational:
            return False
        return any(s <= yr < t for s, t in container_spans.get(code, ()))

    active_any = {
        c
        for c, (s, e) in live.items()
        if any(s <= yr < e and not _exempt_in_year(c, yr) for yr in YEARS)
    }
    g = gpd.read_file(GPKG)
    g = g[~g.geometry.isna() & ~g.geometry.is_empty]
    g = g[g.polity_code.isin(active_any)]
    if g.empty:
        return {year: [] for year in YEARS}
    g = g.to_crs(EQUAL_AREA).copy()
    g["geometry"] = g.geometry.buffer(0)

    out = {}
    for year in YEARS:
        sel = g[
            [
                live[c][0] <= year < live[c][1] and not _exempt_in_year(c, year)
                for c in g.polity_code
            ]
        ]
        if len(sel) < 2:
            out[year] = []
            continue
        geo = dict(zip(sel.polity_code, sel.geometry))
        area = {c: v.area / 1e6 for c, v in geo.items()}
        hits = gpd.sjoin(
            sel[["polity_code", "geometry"]],
            sel[["polity_code", "geometry"]],
            how="inner",
            predicate="intersects",
        )
        found = []
        seen = set()
        for a, b in zip(hits.polity_code_left, hits.polity_code_right):
            if a >= b or (a, b) in seen:
                continue
            seen.add((a, b))
            km2 = geo[a].intersection(geo[b]).area / 1e6
            if km2 <= MIN_OVERLAP_KM2:
                continue
            smaller = min(area[a], area[b])
            found.append((km2, a, b, km2 / smaller if smaller > 0 else 1.0))
        found.sort(reverse=True)
        out[year] = found
    return out


def enclave_pin_problems(live: dict) -> list:
    """Check the pre-1990 enclave pins and resolved producer-topology ceilings (issues 197, 143).

    Independent of the YEARS grid on purpose: adding a pre-1990 slice there would pull in the
    whole colonial-era gross-polygon class (the 1925 slice alone has ~50 substantial pairs over
    11.46 MILLION KM2 = 1,145.68 Mha), which needs the convention decision this gate
    deliberately does not make. The unit is spelled out because the module docstring above
    records that this very figure was wrong by 100x, and this copy still carried the old form.
    Same CRS and the same buffer(0) as overlaps_by_year, so the numbers are comparable.
    """
    import geopandas as gpd

    out = []
    g = gpd.read_file(GPKG)
    g = g[~g.geometry.isna() & ~g.geometry.is_empty].to_crs(EQUAL_AREA).copy()
    g["geometry"] = g.geometry.buffer(0)
    geo = dict(zip(g.polity_code, g.geometry))
    for (outer, inner, year), pinned in sorted(ENCLAVE_PINS.items()):
        for code in (outer, inner):
            if code not in geo:
                out.append(
                    f"ENCLAVE PIN {outer} / {inner} cannot be measured: {code} carries no "
                    f"geometry. If the row was re-spanned or retired, update the pin"
                )
                break
        else:
            for code in (outer, inner):
                s, e = live.get(code, (None, None))
                if s is None or not (s <= year < e):
                    out.append(
                        f"ENCLAVE PIN {outer} / {inner} is pinned at {year}, which is outside "
                        f"{code}'s span {s}-{e} — issue 197's window moved, so re-measure and "
                        f"re-pin rather than deleting"
                    )
                    break
            else:
                km2 = geo[outer].intersection(geo[inner]).area / 1e6
                if pinned > 0:
                    rel = (km2 - pinned) / pinned
                    drift = abs(rel)
                else:
                    rel = float("inf") if km2 > 0 else 0.0
                    drift = rel
                print(f"   enclave pin {outer} / {inner} @{year}: {km2:,.2f} km2 "
                      f"(pinned {pinned:,.2f}, {rel:+.1%})")
                if drift > ENCLAVE_TOLERANCE:
                    out.append(
                        f"ENCLAVE PIN {outer} / {inner} @{year} now measures {km2:,.2f} km2 "
                        f"against a pinned {pinned:,.2f} ({drift:.1%} drift, tolerance "
                        f"{ENCLAVE_TOLERANCE:.0%}). A national row's overlap with an enclave it "
                        f"later absorbed has CHANGED — either a polygon moved or the row was "
                        f"re-spanned. Issue 197 decides what to do about the overlap; this only "
                        f"says it must not drift while that is open"
                    )

    for (a, b), max_km2 in sorted(RESOLVED_TOPOLOGY_MAX_KM2.items()):
        missing = [c for c in (a, b) if c not in geo]
        if missing:
            out.append(
                f"RESOLVED TOPOLOGY {a} / {b} cannot be measured: {', '.join(missing)} "
                f"carries no geometry"
            )
            continue
        km2 = geo[a].intersection(geo[b]).area / 1e6
        if km2 > max_km2:
            out.append(
                f"RESOLVED TOPOLOGY {a} / {b} now overlaps {km2:,.4f} km2 "
                f"(ceiling {max_km2:,.2f} km2) — a repaired enclave or producer-topology "
                f"overlap regressed (issues 143, 197)"
            )
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--substantive",
        type=float,
        default=0.10,
        help="share of the SMALLER polity above which an overlap must be named and classified",
    )
    ap.add_argument(
        "--max-sliver",
        type=float,
        default=500.0,
        help="a sub-threshold pair above this many km2 must be pinned by size",
    )
    args = ap.parse_args()

    if not os.path.exists(GPKG):
        print(f"FAIL: {GPKG} is missing, so no overlap can be measured")
        return 1
    try:
        import geopandas  # noqa: F401
    except ImportError as exc:
        print(f"SKIP: geopandas unavailable ({exc}); signal A/B/C need geometry")
        return 0

    live = read_live()
    per_year = overlaps_by_year(live)
    codes = all_codes()
    problems = []

    # Every pinned pair must still refer to rows that exist, so a pin cannot go inert by
    # naming a row that was renamed away.
    for pair in sorted(DECIDED_OVERLAPS) + sorted(LARGE_SLIVERS):
        for code in pair:
            if code not in codes:
                problems.append(
                    f"PIN NAMES A MISSING ROW {code} (in pin {pair[0]} / {pair[1]}) — the "
                    f"row was renamed or removed, so the pin protects nothing; update it"
                )

    seen_substantial = set()
    seen_large_sliver = {}

    for year in YEARS:
        pairs = per_year[year]
        substantial = [p for p in pairs if p[3] >= args.substantive]
        slivers = [p for p in pairs if p[3] < args.substantive]
        big = [p for p in slivers if (p[1], p[2]) in LARGE_SLIVERS]
        tail = [p for p in slivers if (p[1], p[2]) not in LARGE_SLIVERS]
        tail_total = sum(p[0] for p in tail)

        print(
            f"{year}: {len(pairs)} coexisting pair(s) overlapping >{MIN_OVERLAP_KM2:g} km2, "
            f"{sum(p[0] for p in pairs):,.0f} km2 total — {len(substantial)} substantial, "
            f"{len(big)} pinned sliver(s), {len(tail)} tail pair(s) {tail_total:,.1f} km2"
        )

        for km2, a, b, share in substantial:
            key = (a, b)
            seen_substantial.add(key)
            cls = DECIDED_OVERLAPS.get(key)
            if cls is None:
                problems.append(
                    f"UNCLASSIFIED SUBSTANTIAL OVERLAP {a} / {b} at {year}: {km2:,.0f} km2, "
                    f"{share:.1%} of the smaller — two coexisting live rows claim the same "
                    f"territory. Either one is bound to the wrong polygon, or this is "
                    f"contested ground that needs a class in DECIDED_OVERLAPS "
                    f"(disputed / occupation / nested; see wiki/log.md "
                    f"`decision-nested-subpolity-polygons-are-gross`)"
                )
            else:
                print(f"  {cls.upper():10} {a} / {b}: {km2:,.0f} km2, {share:.1%} of the smaller")

        for km2, a, b, share in slivers:
            key = (a, b)
            if key in LARGE_SLIVERS:
                pin = LARGE_SLIVERS[key]
                seen_large_sliver[key] = max(seen_large_sliver.get(key, 0.0), km2)
                if abs(km2 - pin) > pin * SLIVER_PIN_TOLERANCE:
                    pct = f"{(km2 / pin - 1):+.1%}" if pin > 0 else "+inf%"
                    problems.append(
                        f"PINNED SLIVER MOVED {a} / {b} at {year}: {km2:,.1f} km2 against a "
                        f"pin of {pin:,.1f} km2 ({pct}, tolerance "
                        f"{SLIVER_PIN_TOLERANCE:.0%}) — the two sources now place this border "
                        f"differently; re-measure and re-pin"
                    )
            elif km2 > args.max_sliver:
                problems.append(
                    f"NEW LARGE SLIVER {a} / {b} at {year}: {km2:,.1f} km2, {share:.2%} of the "
                    f"smaller — below the substantial-overlap share, so it is a border "
                    f"disagreement rather than a doubled territory, but larger than "
                    f"{args.max_sliver:,.0f} km2; pin it in LARGE_SLIVERS with its measured size"
                )

        budget = TAIL_BUDGET_KM2.get(year)
        if budget is None:
            problems.append(
                f"NO TAIL BUDGET for {year}, which YEARS asks to be checked — add the measured "
                f"total {tail_total:,.1f} km2 to TAIL_BUDGET_KM2"
            )
            continue
        if tail_total > budget * (1 + TAIL_GROWTH_TOLERANCE):
            worst = ", ".join(f"{a}/{b} {km2:,.0f}" for km2, a, b, _s in tail[:5])
            pct = f"{(tail_total / budget - 1):+.1%}" if budget > 0 else "+inf%"
            problems.append(
                f"TAIL GREW at {year}: {tail_total:,.1f} km2 across {len(tail)} pair(s) against "
                f"a budget of {budget:,.1f} km2 ({pct}, tolerance "
                f"{TAIL_GROWTH_TOLERANCE:.0%}) — more ground is claimed twice than when this "
                f"was pinned. Largest: {worst}. If the growth is a polity legitimately added, "
                f"re-pin TAIL_BUDGET_KM2[{year}] at the measured total and say so"
            )
        elif budget > 0 and tail_total < budget * (1 - TAIL_SHRINK_TOLERANCE):
            problems.append(
                f"TAIL SHRANK at {year}: {tail_total:,.1f} km2 against a budget of "
                f"{budget:,.1f} km2 ({(tail_total / budget - 1):+.1%}) — the double-claimed "
                f"ground was reduced, which is the outcome this pin exists to protect. Re-pin "
                f"TAIL_BUDGET_KM2[{year}] at the new total so the gate guards the improvement"
            )

    # Bidirectional: a pin that no longer describes anything.
    for pair, cls in sorted(DECIDED_OVERLAPS.items()):
        if pair not in seen_substantial:
            problems.append(
                f"STALE PIN {pair[0]} / {pair[1]} is recorded as {cls} but overlaps below "
                f"{args.substantive:.0%} of the smaller in every checked year — if the overlap "
                f"was resolved, delete the entry and record what changed"
            )
    for pair in sorted(LARGE_SLIVERS):
        if pair not in seen_large_sliver:
            problems.append(
                f"STALE SLIVER PIN {pair[0]} / {pair[1]} no longer overlaps above "
                f"{MIN_OVERLAP_KM2:g} km2 as a sliver in any checked year — delete the entry "
                f"and record what changed"
            )

    problems.extend(enclave_pin_problems(live))

    if problems:
        print(f"\nFAIL: {len(problems)} problem(s)")
        for p in problems:
            print(f"  - {p}")
        return 1
    print(
        f"\nPASS: {len(DECIDED_OVERLAPS)} substantial overlap(s) classified, "
        f"{len(LARGE_SLIVERS)} sliver(s) pinned by size, {len(ENCLAVE_PINS)} pre-1990 "
        f"enclave pin(s) steady, {len(RESOLVED_TOPOLOGY_MAX_KM2)} resolved topology pair(s) "
        f"<= ceiling, tail within budget in all {len(YEARS)} checked year(s)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
