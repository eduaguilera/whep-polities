#!/usr/bin/env python3
"""Check that a succession link joins two territories that actually touch.

`predecessor` and `successor` say one polity became another. Issue 34's checks catch links
that dangle or point at a dead row, but a link can name a REAL, LIVE polity and still be
wrong — and nothing noticed, because a wrong code looks exactly like a right one.

Comparing the two polygons catches it. NWR-1900-1905, Northwestern Rhodesia, listed its
successor as NNI-1904-1913 — Northern NIGERIA, roughly 4,000 km away on the other side of
Africa. Northwestern Rhodesia merged with Northeastern Rhodesia to form Northern Rhodesia,
which exists here as NRH-1911-1953. Almost certainly a confusion between two codes that both
begin "Northern". Corrected, and it is the reason this script exists.

Non-intersection is a SCREEN, not a verdict. Eight links legitimately join territories that
do not touch, because succession here also covers colonial and administrative transfer
rather than only contiguous partition:

  CAR/GCAR with JPN and DEU   the Caroline Islands passed from German to Japanese rule; a
                              Pacific archipelago never touches either metropole
  CXR with GBM                Christmas Island was administered from Singapore
  SYC with MUS                the Seychelles were administered from Mauritius until 1903
  SMO with SWA                Spanish Morocco and Spanish West Africa were a shared
                              administration, not adjacent ground
  NNG with IDN                Netherlands New Guinea joined Indonesia in 1963, after the
                              span of the IDN row it points at

  IJB with SNI                looked wrong and is not. The Ijebu Kingdom was in
                              south-western Nigeria and Southern Nigeria surrounded it, so
                              these two ought to intersect — but IJB's polygon comes from
                              `paine-2024`, a precolonial polity atlas, and SNI's from
                              `cshapes-2.0`, a colonial-state dataset. The two footprints
                              simply do not align. Both polygons are individually correct:
                              IJB is 6,041 km2 centred at (4.08E, 6.89N), which is Ijebu,
                              and SNI is 130,457 km2 centred at (7.21E, 5.97N), which is
                              southern Nigeria.

SIX of the eight pairs are cross-source like that, so the report prints each link's polygon
SOURCES alongside it: a disjointness between two different datasets is weak evidence, while
one within a SINGLE dataset means that dataset itself says the territories do not touch.
Only three pairs are same-source (NNG/IDN, SMO/SWA, TAS/NSW, all cshapes-2.0), and all three
reflect real geography — West Papua outside Indonesia's 1949 extent, Spanish Morocco against
Spanish West Africa, and Tasmania across Bass Strait from the colony it was separated from in
1825.

A third same-source pair, HAWI/USA, was on that list until 2026-08-13 and was explained the
same way ("Hawaii against the continental USA"). It was not real geography: USA-1959-2025
was bound to CShapes' 49-state step by shapefile row order and did not contain Hawaii at
all. A same-source disjointness deserves the treatment the paragraph above promises — it
means the dataset says these do not touch, which is a claim about a POLYGON as much as about
a link. See issue 100.

Worth noting separately, found while triaging this and not a link problem: SNI-1899-1906 and
SNI-1906-1913 bind to the SAME CShapes feature 4783, so they have identical geometry. 1906 is
when Lagos Colony merged into Southern Nigeria, so the later row should be the larger of the
two. That is a polygon-binding question rather than a succession one.

Baselined bidirectionally: a NEW non-intersecting link fails, and a baselined one that comes
to intersect fails until it leaves the list.

Reads the COMMITTED data/final/polities_database.gpkg, so this runs in CI alongside every other
gate. It was initially left out of the workflow on the assumption that it needed the raw geodata
sources under data/geodata — it does not, and the GeoPackage is tracked. Exits non-zero rather
than passing quietly if geopandas is unavailable: a check that silently does nothing is how this
repo has been bitten before.

Usage:
  python3 scripts/validate_succession_geography.py
"""
import ast
import csv
import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POLITIES_CSV = os.path.join(REPO, "data/final/polities_database.csv")
POLITIES_GPKG = os.path.join(REPO, "data/final/polities_database.gpkg")
from _common import DEAD_STATUS

BASELINE = frozenset({
    # Alaska, purchased from Russia in 1867. The seller and an overseas possession need
    # not touch: ALK and the Russian Empire are separated by the Bering Strait, and
    # CShapes' 1856-1905 Russian Empire polygon post-dates the sale, so it does not
    # include Russian America. Same shape as HAWI/USA below. Flagged when ALK-1867-1959
    # was reclassified subnational (2026-08-04), which is the check working -- a new
    # link has to justify itself.
    ("ALK-1867-1959", "predecessor", "F228-1856-1905"),
    # Quindio was carved out of Caldas by Law 2 of 1966, so the link is historically right -- but
    # RISARALDA now lies between them, having itself been separated from Caldas the year before.
    # The 1905-2025 Caldas row carries the MODERN Caldas polygon, which is the residue after both
    # separations, so the two shapes are 9.7 km apart. GADM's own features do not touch either, and
    # the areas match published figures (Quindio 1,942 km2 against ~1,845; Caldas 7,418 against
    # ~7,888), so neither binding is wrong -- what is anachronistic is using one modern extent for
    # a span during which the territory lost two departments. Recorded rather than fixed by
    # deleting a correct link; territory_basis.csv already classes rows of this shape
    # `assumed_constant`.
    ("COL-QUI-1966-2025", "predecessor", "COL-CAL-1905-2025"),
    # The GRL/ISL cluster that appeared here on 2026-08-05, when the parser fix made 145
    # previously-invisible links checkable, is GONE -- and the way it went is the point.
    #
    # I baselined 8 of them with the reason "non-touching is expected across open ocean", which
    # was true and was the wrong question. The links were not overseas SUCCESSIONS at all:
    # Greenland and Iceland each named the other, plus three Denmark periods, in `successor:` to
    # express SOVEREIGNTY -- a relation this schema has no field for. Both rows span 1800-2025, so
    # neither has a temporal successor, and Denmark is if anything Iceland's predecessor.
    #
    # A geometry gate cannot detect that. It can only measure the distance between two things it
    # has been told are related, so it will happily confirm that a nonexistent relationship spans
    # a plausible distance. validate_chain_integrity.py asks the prior question -- does this link
    # make sense as chronology at all -- and the 8 entries dissolved rather than being explained.
    # 2026-09-24: the two JPN-1895-1945 entries for the Carolines are gone because the links are:
    # GCAR-1899-1914 -> CAR-1920-1945 is the real succession (German Carolines -> Japanese mandate),
    # and it replaced the detour through the Japanese Empire row. The new pair is disjoint for a
    # PROXY reason, not a historical one: GCAR borrows the GADM Palau polygon (the western
    # Carolines) and CAR borrows the GADM Micronesia polygon (the central and eastern Carolines).
    # Both rows are the whole archipelago, and neither proxy is.
    ("CAR-1920-1945", "predecessor", "GCAR-1899-1914"),
    ("CXR-1946-1958", "predecessor", "GBM-1895-1946"),
    ("GCAR-1899-1914", "predecessor", "DEU-1871-1919"),
    ("GCAR-1899-1914", "successor", "CAR-1920-1945"),
    # ("HAWI-1898-1959", "successor", "USA-1959-2025") REMOVED 2026-08-13 (issue 100).
    # The pair now INTERSECTS, and the reason is instructive: this entry was never about
    # Pacific distance, it was recording a wrong polygon. USA-1959-2025's binding was
    # decided by shapefile row order and had taken CShapes' 49-state step (Alaska admitted
    # 1959-01-03, Hawaii not until 1959-08-21), so the United States polygon did not
    # contain Hawaii at all. Pinning polygon_feature_year to 1960 selects the 50-state step
    # and Hawaii's successor link resolves geometrically, as it always should have.
    ("IJB-1800-1892", "successor", "SNI-1899-1906"),
    # ("NNG-1949-1963", "successor", "IDN-1949-1969") REMOVED 2026-08-14 (issue 23).
    # The pair was disjoint because NNG's successor was the Indonesia row whose polygon
    # EXCLUDES western New Guinea -- i.e. the entry was recording the row-dating defect
    # this repo has now fixed, not a geographic fact. NNG's successor is IDN-1963-1976,
    # whose polygon is the exact union of the old Indonesia step and NNG's own feature
    # (symmetric difference 0.0 km2), so the pair intersects and needs no entry.
    ("SMO-1912-1956", "predecessor", "SWA-1884-1912"),
    ("SYC-1903-2025", "predecessor", "MUS-1800-2025"),
    # Van Diemen's Land against the colony it was separated FROM, added 2026-08-13 when
    # TAS-1825-1900 was finally bound to CShapes 906 (issue 155). Same shape as HAWI/USA and
    # SMO/SWA above, and same-source rather than cross-source: CShapes itself says these two
    # do not touch, and it is right — Tasmania is an island and Bass Strait is ~240 km wide.
    # The link is nonetheless the correct one and is not the sovereignty confusion the GRL/ISL
    # cluster turned out to be: Governor Darling proclaimed the island a colony separate from
    # New South Wales on 3 December 1825, so NSW is its predecessor as chronology, by the same
    # reasoning `validate_chain_integrity` applies. A separation across water cannot produce
    # touching polygons.
    # Re-coded 2026-09-17 from -1900 to -1901 (federation 1 January 1901). Unchanged in
    # substance: Tasmania is an island and its parent colony is on the mainland, so the two
    # polygons cannot touch however the span is dated.
    ("TAS-1825-1901", "predecessor", "NSW-1800-1901"),
})


def parse_links(value: str) -> list:
    v = (value or "").strip()
    if not v or v in ("[]", "NA"):
        return []
    try:
        if v.startswith("["):
            parsed = ast.literal_eval(v)
            if isinstance(parsed, (list, tuple)):
                return [
                    str(x).strip()
                    for x in parsed
                    if x is not None and str(x).strip() not in ("", "NA")
                ]
    except (ValueError, SyntaxError):
        pass
    # SPLIT ON BOTH ';' AND ','. build_database.py writes multi-valued chain fields joined
    # with "; ", so splitting on ',' alone turned a whole field into ONE unresolvable token
    # -- and the loop below skipped unresolvable tokens silently, so this check FAILED OPEN
    # on every multi-valued field. 86 fields contain ';', hiding 145 of 1,054 links (13.8%),
    # including the case this script's own docstring says it was written to catch:
    # NNI-1904-1913's predecessor is 'NNI-1899-1904; NWR-1900-1905', and the NWR half was
    # invisible. Found 2026-08-05 by two independent sweeps that isolated the same line.
    return [
        tok
        for raw in re.split(r"[;,]", v.strip("[]"))
        if (tok := raw.strip().strip("'\"")) and tok != "NA"
    ]


def main() -> int:
    try:
        import geopandas as gpd
        from shapely.validation import make_valid
    except ImportError as exc:
        print(f"FAIL: geopandas/shapely unavailable ({exc}); cannot compare polygons")
        return 2
    for path in (POLITIES_GPKG, POLITIES_CSV):
        if not os.path.exists(path):
            print(f"FAIL: {path} missing; run scripts/build_database.py first")
            return 2

    with open(POLITIES_CSV, encoding="utf-8") as fh:
        all_rows = list(csv.DictReader(fh))
    rows = [
        r for r in all_rows if (r.get("wiki_status") or "").strip() not in DEAD_STATUS
    ]
    known = {r["polity_code"] for r in rows}
    source = {r["polity_code"]: (r.get("polygon_source") or "?") for r in rows}

    frame = gpd.read_file(POLITIES_GPKG)
    frame = frame[~frame.geometry.isna() & ~frame.geometry.is_empty]
    # make_valid because several source polygons are self-intersecting, and an invalid
    # geometry makes `intersects` raise rather than answer.
    geom = {c: make_valid(g) for c, g in zip(frame["polity_code"], frame.geometry)}

    observed = set()
    checked = 0
    unresolvable = []
    for r in rows:
        src = r["polity_code"]
        for field in ("predecessor", "successor"):
            for target in parse_links(r.get(field)):
                if target not in known or src not in geom or target not in geom:
                    unresolvable.append(f"{src} {field} -> {target!r}")
                    continue
                checked += 1
                if not geom[src].intersects(geom[target]):
                    observed.add((src, field, target))

    print(f"succession links with geometry on both sides: {checked}")
    print(f"whose polygons do not intersect: {len(observed)}")
    # Print the polygon SOURCES too: a disjointness across two datasets is weak
    # evidence about history, one within a single dataset is much stronger.
    for src, field, target in sorted(observed):
        sa, sb = source.get(src, "?"), source.get(target, "?")
        kind = "same-source" if sa == sb else "cross-source"
        print(
            f"   {src:<18} {field:<12} -> {target:<18} "
            f"[{sa} + {sb}] {kind}"
        )

    problems = []
    for src, field, target in sorted(observed - BASELINE):
        problems.append(
            f"NEW disjoint link: {src} {field} {target} — the two polygons do not touch, "
            f"so either the link names the wrong polity or a polygon is wrong"
        )
    for src, field, target in sorted(BASELINE - observed):
        problems.append(
            f"{src} {field} {target} now intersects — remove it from the baseline"
        )

    if problems:
        print(f"\nFAIL: {len(problems)} change(s) against the baseline\n")
        for p in problems:
            print(f"  {p}")
        return 1

    print("\nPASS: disjoint succession links match the baseline exactly")
    return 0


if __name__ == "__main__":
    sys.exit(main())
