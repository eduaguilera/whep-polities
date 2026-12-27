#!/usr/bin/env python3
"""Check that the predecessor/successor graph is a coherent chronology.

Seven signals, each of which caught something real that every other gate in
this repo structurally could not see. The existing chain check,
`validate_succession_geography.py`, asks whether two linked territories TOUCH. That is a
question about space. Nothing asked whether the link makes sense in TIME, points at a row
that EXISTS, or forms a coherent graph — so a link could name a nonexistent code, run
backwards, or close a cycle, and stay green forever.

    A. DEAD TARGET      — a predecessor/successor naming a code that is not in the database
    B. IMPOSSIBLE ORDER — a successor whose span ENDS at or before the row's span STARTS
    C. CYCLE            — a cycle in the successor, predecessor, or combined chronology graph
    D. LIVE CEILING     — a LIVE row ending at the 2025 ceiling that declares a successor
    E. BROKEN PAGE LINK — a wiki page linking to a `slug.md` that does not exist
    F. ASYMMETRY        — A says `successor: B` while B does not say `predecessor: A`, or vice versa
    G. SELF-REPLACING   — a page whose prose says it replaced or superseded ITS OWN code

What each found first time out:

  B found ONE edge and it was the whole point of writing the check. `TCD-1920-1960` listed
  `WAD-1800-1912` (Wadai) as a SUCCESSOR — a polity that ended eight years BEFORE Chad's
  colonial row begins. The page's own prose called it a predecessor in the same breath,
  citing "the CSV" as its authority, while the CSV is generated from that very frontmatter.
  Fixing the direction also closed a cycle that C had independently flagged.

  C found two cycles, both since resolved. The second, `GRL <-> ISL`, exposed a SCHEMA
  problem rather than a data typo: Greenland and Iceland each named the other, plus three
  Denmark periods, as successors. None was a successor. The field was being used to mean
  "related to" — specifically sovereignty, which this schema has no field for. Clearing the
  two lists also deleted 8 entries from validate_succession_geography's baseline, where they
  had been accepted as "overseas relationships need not touch". True, and beside the point:
  they were never successions at all. A geometry gate cannot tell you that; it can only
  measure the distance between two things it has been told are related.

  D distinguishes two populations that look identical. Three of the five rows it flags are
  RETIRED or SUPERSEDED and point at the finer rows that replaced them — supersession
  written into `successor:`. That is an overloaded field but a deliberate convention, so
  it is baselined. The other two were LIVE and are now fixed. Only the live ones can mislead
  a consumer, which is why this signal filters on wiki_status.

  E found 26 broken links, and FOUR OF THEM PREDATED the edit that made me look —
  `validate_references` checks citation markers, not inter-page links, so a rename could
  silently orphan every cross-reference to the renamed page. Two were `zaf-1828-2025`, a
  code that never existed; the correct `zaf-1910-2025` was one directory listing away.

  F was added on 2026-08-06 after the ISO3 successor map (PR 170) came out half-empty. THE GRAPH
  IS ONLY 55% SYMMETRIC:

      edges asserted as A.successor = B        539
      edges asserted as B.predecessor = A     430
      asserted BOTH ways                      345
      successor-only  (no reverse predecessor) 194 -> 191 on 2026-08-10, 193 on 2026-08-13
      predecessor-only (no reverse successor)   85 -> 83 -> 80 on 2026-08-10, 81 on 2026-08-13

  Lowered twice on 2026-08-10. The second time (issue 188) was three HAND-OVERS where the
  successor named its predecessor and the predecessor named nothing back -- ANG-1905-1975 ->
  AGO-1975-2025, BMU-1684-1968 -> BMU-1968-2025, REU-1816-1946 -> REU-1946-2025, each pair
  exactly adjacent so the predecessor is unambiguously over. That is the cheapest possible
  asymmetry to fix: the relation is already asserted, just from one side only.

  The first was when occupied Libya's three territories got their polygons (issue 156). TRP, CYR and
  FEZ each declared a predecessor and a successor while LBY-1934-1943, LBY-1943-1949 and
  LBY-1951-2025 named none of them back, so the family was asymmetric on six edges. Adding the
  reverse edges fixed five and this pin came down with them -- which is the point of failing on
  an improvement rather than passing quietly.

  Every per-edge check here reads both fields, so none of them noticed. What breaks is any
  TRAVERSAL: a walk that follows `predecessor` sees 430 of 539 relations and silently misses the
  rest. SOM-1960-2025 is the clean example -- BSS-1884-1960 and ITS-1908-1960 both declare
  `successor: SOM-1960-2025`, and SOM declares no predecessor at all, so walking backwards from
  Somalia found nothing while the relation was sitting there in the other field.

  I was about to hand-patch five rows before measuring. Reading both fields in the map fixed 194
  relations at once and took its whep_crops coverage from 96 pairs to 255. This signal exists so
  the asymmetry shrinks rather than growing, since a consumer writing their own traversal will not
  know to read both.

  RAISED ONCE, on 2026-08-13, and the reason matters more than the number. F206-2011-2025 (Sudan
  and South Sudan as one reporting unit) declares `predecessor: SUD-1956-2011`, and SUD deliberately
  does NOT name it back. Of the six reporting aggregates here -- SYL, F237, F249, ROW, RLAM, MASG --
  NOT ONE is named as a successor by any page. An aggregate may declare a predecessor, but nothing
  declares an aggregate as its successor, because an aggregate is not what a territory BECAME;
  putting one there overloads the field to mean "related to", the error PR 135 removed from
  Greenland and Iceland.

  The reverse edge was briefly added and it broke a downstream invariant: whep's
  .bucket_is_predecessor() compares a polity's successor set to a bucket's members by EXACT
  equality, so a third successor flipped all 14 of bucket 206's year-rows from `predecessor` to
  `partial` -- the class that exists to catch a bucket labelled with a polity covering only some of
  what it sums. Symmetry is the goal, but not at the price of asserting a succession that did not
  happen.

  RAISED AGAIN the same day, by two, for the mirror image of that reason -- see the comment on
  BASELINE_ASYMMETRY["predecessor_only"]. Issue 171 asked for the missing independence edges and
  most of them turned out to be already reachable; the two that were not, BFA-1919-1932 and
  BFA-1947-1960, take French West Africa as a predecessor while AOF ran on past both events, so the
  reverse successor would be a false claim about when AOF ended. Not every asymmetry is a defect;
  what the pin buys is that each one had to be argued for in writing.

  The counts are PINNED rather than the edges enumerated -- 279 entries would be unreadable, and
  what matters is the direction of travel.

  G was added on 2026-08-07 and found SEVEN pages at once — every reporting bucket. Each note
  read "End year moved 2021 -> 2025 (issue 50), replacing `RAFR-1850-2025`": its own code, not
  the retired `RAFR-1850-2021` it superseded. So the live page named no predecessor and the
  retired page pointed nowhere forward, leaving the rename undocumented from both ends.

  It survived every other gate BY CONSTRUCTION. Signal E only asks whether a linked page
  EXISTS, and a self-link always exists. The frontmatter was correct throughout — the defect
  was purely a claim in prose, which is where the REASON for a rename lives, and nothing else
  in this repo reads prose for meaning. There is no baseline: seven were found and seven were
  fixed, so the correct count is zero.

Bidirectional, like the other baselines here: a new entry fails, and a baselined entry that
stops reproducing must be deleted.
"""
from __future__ import annotations

import collections
import csv
import os
import pathlib
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSV_PATH = os.path.join(REPO, "data/final/polities_database.csv")
WIKI_DIR = os.path.join(REPO, "wiki/polities")

CEILING = 2025
from _common import DEAD_STATUS

# --- D: rows at the ceiling that declare a successor ---------------------------------------
# Only LIVE rows are reported. These three are dead rows using `successor:` for SUPERSESSION
# -- "the finer rows that replaced me" -- which is a real convention in this database even
# though it overloads the field. Left as-is deliberately: rewriting them would need a new
# field, and the rows are unreachable by any consumer.
BASELINE_CEILING = {
    "BLZ-1800-2025": "superseded; lists the four finer BLZ periods that replaced it",
    "IRQ-1921-2025": "superseded; lists the two finer IRQ periods that replaced it",
    "CAN-1948-2025": "retired; points at CAN-1949-2025, the corrected span",
}

# --- E: page links whose target file does not exist ----------------------------------------
# Deliberate forward references to pages that have not been written. `bbc-1885-1895` even
# carries an explicit `<!-- TODO: page not yet created -->` marker at the link site. The rest
# are the A-baseline entities above, referenced from prose as well as frontmatter.
# Signal F. Pinned counts, not enumerated edges: 279 lines would be unreadable and the useful
# property is that these only go down. Lower them when they do -- the check insists.
#
#  RAISED A SECOND TIME, on 2026-08-13, by TWO edges, for the same reason as the first raise and
#  from the other end of the relation. BLX-1850-1999 (Belgium-Luxembourg, FAOSTAT reporting area
#  15) was the only combined-union row in the database declaring NEITHER a predecessor nor a
#  successor, so a consumer walking `successor` could not tell "this union has no successors" from
#  "its successors were never recorded" (issue 138). It now declares
#  `successor: [BEL-1831-2025, LUX-1839-2025]`, matching the convention the other unions already
#  use -- SYL-1944-1953 -> SYR/LBN, F249-1918-1990 -> YEM-1990-2025, F237-1954-1975 -> VNM-1975-2025.
#
#  Belgium and Luxembourg do NOT name it back, deliberately: both declare NLD-1800-1830, the actual
#  state succession, and per the F206 note above nothing here declares an aggregate as its
#  successor. So the fix necessarily adds two successor-only edges. SYL is asymmetric in exactly
#  the same way; symmetry is the goal, but not by asserting that Belgium's territory BECAME a
#  reporting union's.
BASELINE_ASYMMETRY = {
    # LOWERED 193 -> 189 on 2026-08-13 (issue 171), by recording four reverse edges that the
    # database already asserted from the other side and three pages denied in prose:
    #     SOM-1960-2025 <- BSS-1884-1960, ITS-1908-1960   (both colonies already named SOM)
    #     BWA-1966-2025 <- BEC-1885-1966                  (BEC already named BWA)
    #     SUD-1956-2011 <- SUD-1934-1956                  (SUD-1934-1956 already named SUD)
    # No new historical claim was made: each edge is the reverse of one the database states, and
    # the pages had said "no dedicated WHEP row identified" about rows that exist. The ISO3 map is
    # byte-identical before and after (5,169 pairs), because its walk already read both fields --
    # what changed is that a consumer reading `predecessor` alone now sees these four.
    # LOWERED 189 -> 188 on 2026-08-14 (issue 23). NNG-1949-1963's successor edge became
    # symmetric: its target used to be IDN-1949-1969, which named only IDN-1945-1949 back,
    # and is now IDN-1963-1976, whose territory IS the union of IDN-1949-1963 and NNG so it
    # names both as predecessors. Again no new historical claim -- the reverse of an edge the
    # database already stated.
    #
    # RAISED 188 -> 192 on 2026-08-14 (issue 18). WIN-1833-1960, the British Windward Islands
    # Colony, declares `successor: [GRD-1800-2025, LCA-1838-2025, VCT-1833-2025, DMA-1800-2025]`
    # and none of the four names it back. That is the SAME shape its Leeward sibling
    # BLI-1833-1960 already has -- five successor-only edges, inside the 189 -- and for the same
    # reason: all four island rows START IN 1800/1833/1838 and run to 2025, so they span the
    # colonial grouping entirely rather than following it. `predecessor: WIN-1833-1960` on
    # GRD-1800-2025 would assert that Grenada's territory was the colony's BEFORE 1800, which is
    # false, and it would point a predecessor edge at a row that begins 33 years later. The
    # forward direction is the true one: the colony dissolved INTO these four in 1960.
    # 192 -> 191 on 2026-08-24 (issue 554): CUW-2010-2025 gained the reverse of the successor
    # edge ANT-1961-2010 already asserted, so one successor-only edge became symmetric. No new
    # historical claim -- the forward edge is stated on the federation's page and the polygon
    # was already composed from CUW/SXM/BES by scripts/sources/reporting-areas/build.py.
    # LOWERED 191 -> 188 on 2026-09-11.
    # The three new post-independence state rows -- AUS-VIC-1901-2025, AUS-QLD-1901-2025 and USA-AK-1959-2025 -- now name the colony or territory they succeeded, which is the reverse of an edge the counterpart already asserted.
    # No new historical claim: VIC-1851-1900, QUE-1859-1900 and ALK-1867-1959 each already named a successor, and each named the whole COUNTRY, which is what was corrected.
    # LOWERED 188 -> 165 on 2026-09-24 (fix/wiki-dates-and-links): chain links into retired or
    # superseded rows repointed at their live replacements (the five pre-unification Italian states,
    # F248, GKM, CHN, IND, IDN, MNE, ANG/KSJ), historically wrong links corrected (F77, PAN, VNM,
    # ETH, GCAR/CAR/TTPI/FSM, ZWE/SRH, BGD, SYR, POL, SER, SWE, DEU/AUT, BLX) and COL-1800-1830 now
    # naming VEN/ECU, which begin in 1830. Most edges became symmetric by stating the reverse of an
    # edge one side already asserted. It is 165, not 164, because SER-1918-1945 -> SRB-2006-2008
    # was removed and then restored as a known stopgap: the ISO3 successor map reaches the whole
    # Serbian chain through it (see that page and issue 686). Three historically correct edges
    # (KSJ -> ANG-1905-1975, TRS -> F248-1947-1991, BRL-1945-1949 -> F77-1949-1990) were left
    # out of the frontmatter because they made that map's first-found walk misattribute Angola,
    # the Yugoslav states and East Germany. Each page says so.
    # LOWERED 165 -> 164 on 2026-09-24 (fix/geodata-polygon-batch): KRS-1910-1945 -> KOR-1948-2025 became
    # KRS-1910-1945 -> KRS-1945-1948 -> KOR-1948-2025, both halves stated on both sides, when the US-zone
    # row was created (issue 688).
    # LOWERED 164 -> 162 on 2026-10-07 (issue 686): the stopgap SER-1918-1945 -> SRB-2006-2008 above is
    # gone. SER-1945-2006 (Serbia within Yugoslavia and the FRY) now sits between them and both of its
    # edges are stated on both sides; the eras split out of FIN, BGR, PAP, LTU, ITA, CHN, HKG and EST
    # are linked both ways as well.
    # LOWERED 162 -> 161 (issue 742): FSM and Palau are concurrent
    # TTPI components; explicit containment replaces chronology edges.
    # LOWERED 161 -> 158 on 2026-12-13 (issue 654): WP-P2 border splits of MAR-1911-1958,
    # NER-1922-1947, MRT-1920-1960, and MLI-1890-1960 added symmetric predecessor/successor edges
    # across each split chain and its adjacent polities (e.g. MOR-1904-1911 <-> MAR-1911-1956,
    # NER-1911-1922 <-> NER-1922-1932, NER-1932-1947 <-> NER-1947-1960).
    # LOWERED 158 -> 157 on 2026-12-27 (issue 790): removed leftover MHL-1874-2025 successor
    # edge on TTPI-1947-1994 (already represented in data/final/polity_containment.csv).
    "successor_only": 157,
    # RAISED 81 -> 83 on 2026-08-13 (issue 171). BFA-1919-1932 and BFA-1947-1960 each gained
    # `predecessor: AOF-1895-1960` and the federation names neither back, deliberately. Upper Volta
    # was carved OUT of French West Africa in 1919 and reconstituted inside it in 1947; AOF ran to
    # 1960 through both events, so "AOF's successor is BFA-1919-1932" would assert that AOF ended in
    # 1919, which is false. The predecessor direction is the true one -- the territory was AOF's
    # before it was a separate colony -- and it is the direction the ISO3 map walks. This is the same
    # asymmetry the F206 entry above describes, mirrored: an aggregate may BE a predecessor without
    # anything being its successor. NER-1911-1922, NER-1922-1947 and MRT-1920-1960 already carry
    # exactly this edge, predecessor-only, which is why 83 is consistency rather than drift.
    # RAISED 83 -> 88 on 2026-09-11, and this one is a real increase rather than a correction.
    # The subnational vocabulary added pages that name a predecessor whose counterpart does not reciprocate, because the counterpart is a pre-existing row whose own successor field points elsewhere.
    # The authoring-time reciprocity check refuses these when it can see the conflict; these five predate it or name a counterpart it could not repoint.
    # LOWERED 88 -> 72 on 2026-09-24, same change as successor_only above.
    # LOWERED 72 -> 70 on 2026-10-07 (issue 686), same change as successor_only above.
    # RAISED 70 -> 76 (issue 740): six FAOSTAT manual-territory reporting-area/aggregate polities
    # now declare their predecessor (SCG-XK-1999-2006 <- SCG-1992-2006, PAK-WP-1949-1971 <-
    # PAK-1947-1949, IDN-XTL-1976-2002 <- IDN-1963-1976, F215-1961-1964 <- TAN-1922-1964,
    # ISR-RA-1967-2025 <- ISR-1948-1967, CYP-RA-1975-2025 <- CYP-1879-2025). The predecessors
    # deliberately do NOT name these reporting areas/aggregates back in `successor:`, matching the
    # F206/SUD and BFA/AOF rule above: state-level successor sets must stay exact for downstream
    # conservation checks (.bucket_is_predecessor) and live ceiling rows (CYP-1879-2025) cannot
    # declare a successor. All forward successor edges added for issue 740 are symmetric.
    # RAISED 76 -> 77 on 2026-12-14 (WP-P8, issue 143): MAR-XESH-1975-2025 <- MAR-1958-1975
    # follows the exact same reporting-area rule; MAR-1958-1975 keeps state-level successor
    # [MAR-1975-1979].
    # RAISED 77 -> 78 on 2026-12-24 (WP-P8, issue 197): IND-XFP-1949-1954 <- IND-1947-1949
    # follows the exact same reporting-area rule; IND-1947-1949 keeps state-level successor
    # [IND-1949-2025], while IND-XFP-1949-1954 <-> IND-XPT-1954-1961 is symmetric.
    # LOWERED 78 -> 77 on 2026-12-27 (issue 790): removed leftover MHL-1874-2025 predecessor
    # edge on TTPI-1947-1994 (already represented in data/final/polity_containment.csv).
    "predecessor_only": 77,
}

BASELINE_LINKS = {
    ("bec-1885-1966.md", "bbc-1885-1895"): "British Bechuanaland Crown Colony; the link site carries an explicit 'page not yet created' TODO",
    ("fcm-1920-1960.md", "bca-1919-1961"): "British Cameroon; page not yet created",
    # REMOVED 2026-08-17 (issue 171): fto-1920-1960.md's link to gto-1919-1922 is gone; the page
    # now links gto-1884-1920.md, which exists. Broken page links 7 -> 6.
}


def links(v: str) -> list:
    """Split a chain field.

    On BOTH ';' and ',': build_database.py joins multiple values with '; ', and a parser
    that split on ',' alone hid 13.8% of this graph until PR 132 -- including a link between
    two polities 3,467 km apart. Do not narrow this again.
    """
    return [x.strip() for x in re.split(r"[;,]", (v or "").strip("[]")) if x.strip()]


def span(code: str):
    m = re.search(r"-(\d{4})-(\d{4})$", code or "")
    return (int(m.group(1)), int(m.group(2))) if m else None


def row_span(row: dict):
    try:
        return int(row["start_year"]), int(row["end_year"])
    except (KeyError, TypeError, ValueError):
        return span(row.get("polity_code") or "")


def main() -> int:
    if not os.path.exists(CSV_PATH):
        print(f"FAIL: {CSV_PATH} missing; run scripts/build_database.py first")
        return 2

    with open(CSV_PATH, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    by = {r["polity_code"]: r for r in rows}

    def is_live(code):
        r = by.get(code)
        return bool(r) and (r.get("wiki_status") or "").strip() not in DEAD_STATUS

    problems = []
    stale = []

    # A -------------------------------------------------------------------------------------
    dead = {
        (r["polity_code"], f, t)
        for r in rows
        for f in ("predecessor", "successor")
        for t in links(r.get(f))
        if t not in by
    }
    for key in sorted(dead):
        problems.append(f"DEAD TARGET: {key[0]} {key[1]} -> {key[2]} names no row in the database")

    # B -------------------------------------------------------------------------------------
    for r in rows:
        a = r["polity_code"]
        ya = row_span(r)
        if not ya:
            continue
        for t in links(r.get("successor")):
            yt = row_span(by[t]) if t in by else span(t)
            if yt and yt[1] <= ya[0]:
                problems.append(
                    f"IMPOSSIBLE ORDER: {a} {ya[0]}-{ya[1]} declares successor {t} "
                    f"{yt[0]}-{yt[1]}, which ends {ya[0] - yt[1]}y BEFORE it starts "
                    f"(is it a predecessor?)"
                )
        for t in links(r.get("predecessor")):
            yt = row_span(by[t]) if t in by else span(t)
            if yt and ya[1] <= yt[0]:
                problems.append(
                    f"IMPOSSIBLE ORDER: {a} {ya[0]}-{ya[1]} declares predecessor {t} "
                    f"{yt[0]}-{yt[1]}, which starts {yt[0] - ya[1]}y AFTER it ends "
                    f"(is it a successor?)"
                )

    # C -------------------------------------------------------------------------------------
    adj = {r["polity_code"]: [t for t in links(r.get("successor")) if t in by] for r in rows}
    pred_adj = {
        r["polity_code"]: [t for t in links(r.get("predecessor")) if t in by] for r in rows
    }
    combined_adj = {r["polity_code"]: [] for r in rows}
    for code, targets in adj.items():
        for t in targets:
            if t not in combined_adj[code]:
                combined_adj[code].append(t)
    for code, targets in pred_adj.items():
        for t in targets:
            if code not in combined_adj[t]:
                combined_adj[t].append(code)

    cycles = []
    sys.setrecursionlimit(10000)

    def find_cycles(graph, label):
        colour = collections.defaultdict(int)

        def walk(n, stack):
            colour[n] = 1
            stack.append(n)
            for m in graph.get(n, ()):
                if colour[m] == 1:
                    cycle = stack[stack.index(m):] + [m]
                    if label == "combined":
                        in_adj = all(v in adj.get(u, ()) for u, v in zip(cycle, cycle[1:]))
                        in_pred = all(u in pred_adj.get(v, ()) for u, v in zip(cycle, cycle[1:]))
                        if in_adj or in_pred:
                            continue
                    cycles.append((label, cycle))
                elif colour[m] == 0:
                    walk(m, stack)
            stack.pop()
            colour[n] = 2

        for n in graph:
            if colour[n] == 0:
                walk(n, [])

    find_cycles(adj, "successor")
    find_cycles(pred_adj, "predecessor")
    find_cycles(combined_adj, "combined")
    for label, c in cycles:
        if label == "successor":
            problems.append("CYCLE: " + " -> ".join(c))
        elif label == "predecessor":
            problems.append("CYCLE (predecessor): " + " <- ".join(c))
        else:
            problems.append("CYCLE (combined): " + " -> ".join(c))

    # D -------------------------------------------------------------------------------------
    ceiling = set()
    for r in rows:
        y = row_span(r)
        if y and y[1] >= CEILING and links(r.get("successor")):
            ceiling.add(r["polity_code"])
    for code in sorted(ceiling):
        if code in BASELINE_CEILING:
            continue
        if not is_live(code):
            problems.append(
                f"LIVE CEILING: {code} is dead but not baselined; if it uses successor for "
                f"supersession add it to BASELINE_CEILING with that reason"
            )
            continue
        problems.append(
            f"LIVE CEILING: {code} is live and runs to {CEILING} yet declares successor "
            f"{links(by[code].get('successor'))} -- a live entity has nothing after it"
        )
    for code in sorted(set(BASELINE_CEILING) - ceiling):
        stale.append(f"BASELINE_CEILING {code!r} no longer declares a successor -- remove it")

    # E -------------------------------------------------------------------------------------
    pages = sorted(pathlib.Path(WIKI_DIR).glob("*.md"))
    slugs = {p.stem for p in pages}
    broken = set()
    for p in pages:
        for m in re.finditer(
            r"\(([a-z0-9]+(?:-[a-z0-9]+)*-\d{4}-\d{4})\.md\)",
            p.read_text(encoding="utf-8"),
        ):
            if m.group(1) not in slugs:
                broken.add((p.name, m.group(1)))
    for key in sorted(broken - set(BASELINE_LINKS)):
        problems.append(f"BROKEN PAGE LINK: {key[0]} links to {key[1]}.md, which does not exist")
    for key in sorted(set(BASELINE_LINKS) - broken):
        stale.append(f"BASELINE_LINKS {key} no longer broken -- remove it")

    # F -------------------------------------------------------------------------------------
    # LIVE rows only, deliberately. The other signals use every row, because a dead row is still a
    # real target and a dangling reference to one is still dangling. Asymmetry is different: it
    # matters because it breaks TRAVERSAL, and every consumer -- matchlib included -- drops
    # retired and superseded rows before traversing anything. Counting them would pin a number
    # nobody's walk can reach. (Measured both ways: 225/94 over all rows, 194/85 over live.)
    walkable = {c: r for c, r in by.items() if is_live(c)}
    forward = {
        (code, target)
        for code, row in walkable.items()
        for target in links(row.get("successor"))
        if target in walkable
    }
    backward = {
        (target, code)
        for code, row in walkable.items()
        for target in links(row.get("predecessor"))
        if target in walkable
    }
    succ_only = len(forward - backward)
    pred_only = len(backward - forward)
    for name, actual in (("successor_only", succ_only), ("predecessor_only", pred_only)):
        pinned = BASELINE_ASYMMETRY[name]
        if actual > pinned:
            problems.append(
                f"ASYMMETRY: {actual} {name.replace('_', '-')} chain edges, up from {pinned}. "
                f"An edge asserted in one field only is invisible to any traversal that reads the "
                f"other, which is how the ISO3 successor map came out half-empty (PR 170)."
            )
        elif actual < pinned:
            problems.append(
                f"ASYMMETRY: {actual} {name.replace('_', '-')} chain edges, DOWN from {pinned} -- "
                f"lower the pinned count so the improvement is locked in"
            )

    # G -------------------------------------------------------------------------------------
    # A PAGE THAT SAYS IT REPLACED ITSELF NAMES ITS PREDECESSOR NOWHERE.
    #
    # All SEVEN reporting-bucket pages carried this on 2026-08-07. Each had a note reading
    # "End year moved 2021 -> 2025 (issue 50), replacing `RAFR-1850-2025`" -- its own code, not
    # the retired `RAFR-1850-2021` it superseded. So a reader arriving at the live page could
    # not learn which code went away, and a reader arriving at the retired page had nothing
    # pointing forward either.
    #
    # It survived every other gate by construction. Signal E only checks that a linked page
    # EXISTS, and a self-link always exists. The frontmatter was correct throughout -- this is
    # purely a claim in prose, and prose is where the reason for a rename lives. Nothing else
    # reads it.
    #
    # Deliberately narrow: only the "replac*/supersed*" verbs, and only a code matching the
    # page's own. A page may mention its own code freely for any other purpose.
    self_replacing = set()
    for p in pages:
        text = p.read_text(encoding="utf-8")
        m = re.search(r"^polity_code:\s*([A-Z0-9]+(?:-[A-Z0-9]+)*-\d{4}-\d{4})", text, re.M)
        if not m:
            continue
        own = m.group(1)
        for vm in re.finditer(
            r"(replac\w*|supersed\w*)\s+`([A-Z0-9]+(?:-[A-Z0-9]+)*-\d{4}-\d{4})`",
            text,
            re.I,
        ):
            if vm.group(2) == own:
                self_replacing.add((p.name, vm.group(1).lower()))
    for name, verb in sorted(self_replacing):
        problems.append(
            f"SELF-REPLACING PAGE: {name} says it {verb} its own polity_code -- name the code "
            f"it actually superseded, or the retired row is documented nowhere"
        )

    print(f"rows: {len(rows)}")
    print(f"pages claiming to replace themselves: {len(self_replacing)}")
    print(f"chain edges: {sum(len(links(r.get(f))) for r in rows for f in ('predecessor', 'successor')):,}")
    print(f"dead targets: {len(dead)}")
    print(f"cycles: {len(cycles)}")
    print(f"ceiling rows declaring a successor: {len(ceiling)} ({len(BASELINE_CEILING)} baselined, all dead)")
    print(f"broken page links: {len(broken)} ({len(BASELINE_LINKS)} baselined)")
    print(f"one-directional chain edges: {succ_only} successor-only, {pred_only} predecessor-only "
          f"(graph is {len(forward & backward) / max(len(forward | backward), 1):.0%} symmetric)")

    if problems or stale:
        print(f"\nFAIL: {len(problems) + len(stale)} problem(s)\n")
        for p in problems + stale:
            print(f"  {p}")
        print(
            "\n  A chain link is a claim about chronology. It has to name a row that exists,\n"
            "  point forwards in time, and not loop. Where a link expresses something else --\n"
            "  sovereignty, supersession -- say so explicitly rather than borrowing this field."
        )
        return 1

    print("\nPASS: the succession graph is a coherent chronology")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
