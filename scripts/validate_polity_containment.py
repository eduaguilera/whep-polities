#!/usr/bin/env python3
"""Containment edges name real polities, sit inside both spans, and cover every subnational row.

WHY THIS EXISTS (whep#51). `data/final/polity_containment.csv` is the member -> container edge set,
declared on member pages and emitted by `scripts/write_polity_containment.py`. It replaces the
parent-in-the-name-string pattern ("Burundi (within Ruanda-Urundi)"), which no consumer can read.

THE INTERVAL IS ON THE EDGE, and arms B and C are what make that meaningful: an edge that ran outside
either party's span would be asserting containment in a year when one of them did not exist. Two
members already need it -- MAN-1945-1950's container changes twice inside its own span and
SER-1918-1945's three times -- so a `parent` column would have to duplicate those polities to say
the same thing, which is the fabrication this vocabulary is removing.

ARM E IS THE ONE THAT MATTERS FOR THE MIGRATION. Every `subnational` polity must either declare a
container or be named in EXEMPT with a reason. Without that arm the name-string pattern simply
returns: a new subnational row lands with its parent in its title, nothing fails, and the edge set
quietly stops being the answer to "what contains this". The 455-unit subnational plan (whep#1000)
makes that the difference between a vocabulary and a habit.

A CONTAINER CODE IS AN IDENTITY, NOT A BUCKET. This gate checks the code against the polity table,
never against an aggregation vocabulary -- conflating the two is what silently misattributes data.

Six checks:
  A. REAL CODES — every member and container exists in polities_database.csv.
  B. INSIDE THE MEMBER — the edge's years lie within the member's own span.
  C. INSIDE THE CONTAINER — the edge's years lie within the container's span.
  D. NO SELF- OR MUTUAL CONTAINMENT — a polity may not contain itself, and two polities may not
     contain each other over overlapping years.
  E. COVERAGE — every subnational polity declares a container or is exempt with a reason.
  F. LIVE — the edge set is not empty, so A-E cannot pass by having nothing to check.
"""
from __future__ import annotations

import collections
import csv
import os
import sys

from _common import DEAD_STATUS

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EDGES = os.path.join(REPO, "data/final/polity_containment.csv")
DB = os.path.join(REPO, "data/final/polities_database.csv")

# Subnational rows that legitimately have no container edge, each with the reason. Restated here
# rather than read from the pages: an exemption is a decision, and it should be visible in the gate
# that would otherwise fail.
# HYD-1724-1948 WAS HERE AND IS NOT ANY MORE, 2026-09-08. The reason recorded was that Hyderabad
# was a princely state under British SUZERAINTY rather than a province of British India, so an
# HYD ⊂ IND-* edge would be inference from the map rather than a relation the sources state.
#
# That was reversed, and the argument against it was weaker than it looked: the HYD row ALREADY
# asserts the relationship in two other columns -- `polity_type: subnational` and
# `iso3_code: IND` -- so withholding the edge withheld no claim. It only hid the claim from the one
# place a consumer reads it, and WHEP's resolve_polity_label() consequently saw Hyderabad as a rival
# candidate for IND, returned NA, and silently moved India to Rest of World for those years.
#
# The historical distinction survives where it belongs: in each edge's own `basis`, which states
# that the edge asserts CONTAINMENT and not provincial status. That is what putting the interval on
# the edge is for -- the same design that has Alsace-Lorraine inside Germany 1871-1918 and inside
# France otherwise, without either edge claiming permanent sovereignty.
#
# The list is intended to stay a record of live decisions, so a code that gains a container must
# leave it (arm E enforces that). Kept as an empty dict rather than deleted, because the mechanism
# is still the right home for a polity whose parent genuinely is not stated anywhere.
EXEMPT: dict[str, str] = {
    "MYS-15-1907-1946": (
        "Labuan was a Straits settlement 1907-1946, but CShapes' Straits Settlements outline "
        "(STS-1826-1946's polygon) does not draw the island at all (0% of the GADM outline lies "
        "inside it), so a container edge would fail the spatial containment check; the "
        "membership is stated on the page (harmonize audit, 2026-10-01)."),
}


def _detect_temporal_cycles(timed_edges: list[tuple[str, str, int, int]]) -> list[tuple[tuple[str, ...], int, int]]:
    """Find directed cycles among edges active over overlapping [start, end) years."""
    if not timed_edges:
        return []
    points = sorted({s for _, _, s, _ in timed_edges} | {t for _, _, _, t in timed_edges})
    reported: dict[tuple[str, ...], tuple[int, int]] = {}
    for y0, y1 in zip(points, points[1:]):
        adj: dict[str, list[str]] = collections.defaultdict(list)
        for m, c, s, t in timed_edges:
            if s <= y0 and y1 <= t:
                adj[m].append(c)
        colour: dict[str, int] = collections.defaultdict(int)

        def dfs(u: str, stack: list[str]) -> None:
            colour[u] = 1
            stack.append(u)
            for v in adj.get(u, ()):
                if colour[v] == 1:
                    cyc = stack[stack.index(v):]
                    rot_idx = min(range(len(cyc)), key=lambda i: cyc[i])
                    canon = tuple(cyc[rot_idx:] + cyc[:rot_idx])
                    if canon in reported:
                        prev_lo, prev_hi = reported[canon]
                        reported[canon] = (min(prev_lo, y0), max(prev_hi, y1))
                    else:
                        reported[canon] = (y0, y1)
                elif colour[v] == 0:
                    dfs(v, stack)
            stack.pop()
            colour[u] = 2

        for node in list(adj):
            if colour[node] == 0:
                dfs(node, [])
    return [(cyc, lo, hi) for cyc, (lo, hi) in sorted(reported.items())]


def main() -> int:
    if not os.path.exists(EDGES):
        print(f"FAIL: {os.path.relpath(EDGES, REPO)} missing; run "
              f"scripts/write_polity_containment.py")
        return 1
    if not os.path.exists(DB):
        print(f"FAIL: {os.path.relpath(DB, REPO)} missing; run "
              f"scripts/build_database.py")
        return 1
    with open(EDGES, newline="", encoding="utf-8") as fh:
        edges = list(csv.DictReader(fh))
    with open(DB, newline="", encoding="utf-8") as fh:
        db = {r["polity_code"]: r for r in csv.DictReader(fh)}

    def span(code):
        r = db.get(code)
        if not r:
            return None
        try:
            return int(r["start_year"]), int(r["end_year"])
        except (TypeError, ValueError):
            return None

    problems: list[str] = []

    # --- F: live ---
    if not edges:
        problems.append(
            "F: the edge set is EMPTY, so checks A-E have nothing to iterate. That is reported rather "
            "than passed: an empty containment table means no polity states what contains it.")

    timed_edges: list[tuple[str, str, int, int]] = []
    for e in edges:
        m, c = e["member_code"].strip(), e["container_code"].strip()
        try:
            s, t = int(e["start_year"]), int(e["end_year"])
        except (TypeError, ValueError):
            problems.append(f"A: {m} -> {c} has non-integer years")
            continue

        # --- A: real live codes ---
        missing_or_dead = False
        for role, code in (("member", m), ("container", c)):
            if code not in db:
                problems.append(f"A: {m} -> {c}: the {role} code {code!r} is not in "
                                f"polities_database.csv. A containment edge naming a code that "
                                f"does not exist is invisible to every traversal that reads it.")
                missing_or_dead = True
            else:
                status = (db[code].get("wiki_status") or "").strip()
                if status in DEAD_STATUS:
                    problems.append(
                        f"A: {m} -> {c}: the {role} code {code!r} is {status} in "
                        f"polities_database.csv; containment edges must name live polities only."
                    )
                    missing_or_dead = True
        if missing_or_dead:
            continue

        if s >= t:
            problems.append(
                f"B: {m} -> {c} has empty or inverted exclusive interval [{s}, {t}); "
                f"start_year must be strictly less than end_year."
            )
            continue

        # --- D: self / temporal cycles ---
        if m == c:
            problems.append(f"D: {m} contains itself")
        else:
            timed_edges.append((m, c, s, t))

        # --- B: inside the member's own span ---
        m_span = span(m)
        if m_span is None:
            problems.append(f"B: {m} -> {c}: member {m} has non-integer start_year/end_year in "
                            f"polities_database.csv.")
        else:
            ms, mt = m_span
            if not (ms <= s and t <= mt):
                problems.append(f"B: {m} -> {c} covers {s}-{t} but the member's own span is "
                                f"{ms}-{mt}. An edge outside the member's life asserts "
                                f"containment for a polity that did not exist in those years.")

        # --- C: inside the container's span ---
        c_span = span(c)
        if c_span is None:
            problems.append(f"C: {m} -> {c}: container {c} has non-integer start_year/end_year in "
                            f"polities_database.csv.")
        else:
            cs, ct = c_span
            if not (cs <= s and t <= ct):
                problems.append(f"C: {m} -> {c} covers {s}-{t} but the container's span is "
                                f"{cs}-{ct}. Either the interval is wrong or the container is -- "
                                f"this is the check that catches a member attached to the wrong "
                                f"era of its parent.")

    for cyc, lo, hi in _detect_temporal_cycles(timed_edges):
        chain = " -> ".join([*cyc, cyc[0]])
        problems.append(
            f"D: containment cycle {chain} over overlapping years {lo}-{hi}; "
            f"polity_containment.csv must remain a directed acyclic graph"
        )

    # --- E: coverage ---
    declared = {e["member_code"].strip() for e in edges}
    subnational = {
        code
        for code, r in db.items()
        if r.get("polity_type") == "subnational"
        and (r.get("wiki_status") or "").strip() not in DEAD_STATUS
    }
    uncovered = sorted(subnational - declared - set(EXEMPT))
    for code in uncovered:
        problems.append(
            f"E: {code} is a subnational polity that declares no container and is not in EXEMPT. "
            f"Add a `container:` block to wiki/polities/{code.lower()}.md, or list it in EXEMPT "
            f"with the reason. Without this the parent goes back into the name string, where no "
            f"consumer can read it.")
    stale_exempt = sorted(set(EXEMPT) & declared)
    for code in stale_exempt:
        problems.append(f"E: {code} is in EXEMPT but now declares a container; remove the exemption "
                        f"so the list stays a record of live decisions.")

    changing = sorted({m for m in declared
                       if sum(1 for e in edges if e["member_code"].strip() == m) > 1})
    print(f"{len(edges)} containment edge(s) over {len(declared)} member(s); "
          f"{len(subnational)} subnational polit(ies), {len(EXEMPT)} exempt")
    print(f"  members whose container changes within their own span: {len(changing)} "
          f"{changing if changing else ''}")

    if problems:
        print(f"\nFAIL: {len(problems)} problem(s)\n")
        for p in problems:
            print(f"  {p}")
        return 1
    print("\nPASS: every containment edge names real polities, sits inside both spans, and every "
          "subnational polity states what contains it")
    return 0


if __name__ == "__main__":
    sys.exit(main())
