#!/usr/bin/env python3
"""Do two labels of ONE source land on ONE polity and disagree about the same cell?

`validate_composition_sums.py` check C forbids an undeclared double count between a registered
whole and part. It needs TWO polity codes to do that, and `polity_composition.csv` is keyed on
`(whole_code, part_code)`, so the case where **both labels route to the same code** has no pair to
register and no check to catch it. Issue 355 raised it and proposed a second registry.

`pipelines/polity-autoimprove/25_same_polity_overlaps.py` derives them from the matcher's actual
routings and writes `state/same_polity_overlaps.csv`. The panel is gitignored and absent in CI, so
this gate reads the committed table -- the same arrangement as `validate_isolated_spikes.py`,
`validate_constant_runs.py` and `validate_source_splices.py`.

WHY THE DERIVED VERSION REPLACED THE STRING TEST. Issue 355 found its four by asking whether one
label was a prefix-extension of another. That matched 39 polities of which 4 were real: `'Lao'`
extends to `"Lao People's Democratic Republic"`, and eight spellings of `'Trieste UK-US'` extend to
each other. Label shape cannot distinguish a parent from a longer synonym; a shared (item, unit,
year) cell can, because a parent and its part disagree there and two synonyms do not.

WHAT THE FIRST RUN MEASURED: 37 pairs share at least one cell, 13 of them with enough cells to
support any verdict at all.

    containment           4    `Germany` over `Germany Western` (25 cells) and over `Germany Berlin`
                               (8); `Germany Berlin` over `Germany Western` (9); mitchell
                               `china, mainland` over `china, manchuria province of` (8)
    identical             1    mitchell `cape natal` equals `south africa` in all 12 shared cattle
                               cells, 1946-1957, over 12 distinct values -- a province carrying the
                               national series
    disagreement          2    fao1952 `New Guinea` / `Papua`, 9 cells running both directions; and
                               `Korea` / `Korea South`, 5 cells, see the KOR note below
    identical_indistinct  3    equal, but on one cell, which proves nothing
    undetermined         14    too few shared cells to say anything

    (Counts as of the fao1952 `indicator` key, issue 451. Before it: 37 pairs, with 5 containment,
    3 orthographic_variant and 24 undetermined. `orthographic_variant` is now empty and
    `United Kingdom`/`United Kingdom Great Britain` fell from containment to undetermined at 4 cells,
    below the floor -- both because their extra "shared" cells were population-indicator artefacts.)

ONE OF ISSUE 355'S FOUR NOW SURVIVES AS A SUPPORTED FINDING, and three still do not.
`indochina viet nam` no longer routes to FID-1887-1954 at all; RWB's `rwanda`/`rwanda and burundi`
share no cells; GBM's two labels are disjoint in year. KOR's `Korea`/`Korea South` DOES survive since
the fao1952 `indicator` key (issue 451): it has 5 shared cells rather than 4, exactly at the floor
where direction means anything, and classifies as `disagreement`. Before the key it sat one cell below
that floor -- so the string test issue 355 used happened to name a real pair, but only the cell
evidence can say which, and it could only say so once the indicator stopped merging cells.
The other real overlaps are different pairs, which a string test could not have found.

Two signals:
  A. COUNT CEILING   pairs sharing cells may not grow. Bidirectional: reroute some and the ceiling
                     must come down with a note, so the table cannot quietly refill.
  B. EVERY SUPPORTED PAIR is pinned by identity, including its relation, so a pair cannot silently
     change verdict -- a `containment` becoming a `disagreement` means a routing moved.

Usage:
  python3 scripts/validate_same_polity_overlaps.py
"""
from __future__ import annotations

import csv
import os
import sys

from _common import DEAD_STATUS

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TABLE = os.path.join(REPO, "pipelines/polity-autoimprove/state/same_polity_overlaps.csv")
POLITIES = os.path.join(REPO, "data/final/polities_database.csv")

# Measured 2026-12-24 on upstream/main (de76436a + #315/#355/#372 routing refresh). BIDIRECTIONAL:
# rerouting a label must lower this, with a note saying which pair was resolved, so a later
# regression cannot hide inside the old headroom.
#
# LOWERED 37 -> 24 on 2026-08-19 when the generator began keying fao1952 on `indicator` (issue 451).
# LOWERED 24 -> 7 on 2026-12-24 (issue #355 audit): 17 pairs resolved by dedicated polities and
# WP-P5/WP-P7 routing landed since August 2026:
#   - KOR-1948-2025 (`Korea` / `Korea South`, #355's last surviving pair): `Korea` 1948-1952 now
#     routes to KORP-1948-1953 (whole peninsula, with KOR/PRK -> KORP in polity_containment.csv).
#   - DEU-1920-1938 (4 pairs: `Germany`, `Germany Western`, `Germany  Western`, `Germany Berlin`):
#     separated onto DEU-1945-1949/DEU-1949-1990, WZO-1938-1949/F78-1949-1990, and BRL-*.
#   - CHN-1921-1932 / CHN-1947-1949 / CHN-1949-1950 / CHN-1950-2025 (8 pairs): `China 22 provinces`
#     routed to CHN-P22-1939-1953 and Manchuria labels routed to MAN-*.
#   - PNG-1949-1975 (`New Guinea` / `Papua`): separated onto TNGU-* and TPAP-*.
#   - GBR-1921-2025 (`United Kingdom` / `United Kingdom Great Britain`): GB routed to GBR-GB-1800-2025.
#   - JPN-1895-1945 (`japan` / `palau`): `palau` routed to GCAR-1899-1914 / SSM-1914-1945.
#   - ZAF-1910-2025 (`natal` / `south africa`): `natal` routed to NAT-* and 1945-1957 horses
#     relabelled in source_label_item_corrections.csv (#675).
# ZERO `containment` and ZERO `disagreement` pairs remain; all 4 surviving supported pairs are
# identical-value duplicates (3 ETH `identical_indistinct` + 1 ZAF `cape natal` `identical`).
BASELINE_PAIRS = 7

# The floor 25_same_polity_overlaps.py needs before it will call a direction; restated here so the
# gate does not depend on the generator's constant to know what `undetermined` means.
MIN_DIRECTIONAL = 5

RELATIONS = frozenset({"containment", "identical", "identical_indistinct", "disagreement",
             "orthographic_variant", "undetermined"})

# Every pair with a supported verdict on current main. GENERATED FROM THE TABLE, never hand-typed.
BASELINE_SUPPORTED = frozenset({
    ('ETH-1907-1936', 'iia', 'ethiopia', 'ethiopia pdr', 'identical_indistinct'),
    ('ETH-1936-1941', 'iia', 'ethiopia', 'ethiopia pdr', 'identical_indistinct'),
    ('ETH-1941-1952', 'iia', 'ethiopia', 'ethiopia pdr', 'identical_indistinct'),
    ('ZAF-1910-2025', 'mitchell', 'cape natal', 'south africa', 'identical'),
})


def key(r):
    return (r["whep_code"], r["source"], r["label_a"], r["label_b"], r["relation"])


def main() -> int:
    if not os.path.exists(TABLE):
        print(f"FAIL: {os.path.relpath(TABLE, REPO)} missing — run 25_same_polity_overlaps.py --write",
              file=sys.stderr)
        return 1
    with open(TABLE, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))

    supported = [r for r in rows if r["relation"] != "undetermined"]
    print(f"same-polity label overlaps: {len(rows)} sharing cells "
          f"(ceiling {BASELINE_PAIRS}), {len(supported)} supported (pinned {len(BASELINE_SUPPORTED)})")

    problems = []
    if len(rows) > BASELINE_PAIRS:
        problems.append(
            f"{len(rows)} label pairs share a cell on one polity, above the ceiling of "
            f"{BASELINE_PAIRS}. Two labels of one source describing one polity-item-year hold two "
            f"numbers for it, and nothing downstream can choose between them")
    elif len(rows) < BASELINE_PAIRS:
        problems.append(
            f"only {len(rows)} pairs remain, below the pinned ceiling of {BASELINE_PAIRS} — lower the "
            f"baseline and say which routing was fixed")

    seen = {key(r) for r in supported}
    for k in sorted(seen - BASELINE_SUPPORTED):
        problems.append(
            f"NEW {k[4]}: {k[0]} receives {k[2]!r} and {k[3]!r} from {k[1]}, and they collide on "
            f"cells this database cannot reconcile — reroute one label or record why both belong")
    for k in sorted(BASELINE_SUPPORTED - seen):
        problems.append(
            f"{k[0]} {k[2]!r}/{k[3]!r} is pinned as {k[4]} but the table no longer says so — remove "
            f"its entry, saying what changed, or restore the routing")

    # A relation the generator cannot emit means the table and this gate disagree about the
    # vocabulary, and every pinned key above would be comparing against nothing.
    seen_pairs = set()
    for r in rows:
        pair_key = (
            (r.get("whep_code") or "").strip(),
            (r.get("source") or "").strip(),
            (r.get("label_a") or "").strip(),
            (r.get("label_b") or "").strip(),
        )
        if pair_key in seen_pairs:
            problems.append(
                f"duplicate overlap row for {pair_key[0]} [{pair_key[1]}] "
                f"{pair_key[2]!r}/{pair_key[3]!r}"
            )
        seen_pairs.add(pair_key)
        if r.get("relation") not in RELATIONS:
            problems.append(f"unknown relation {r.get('relation')!r} for {pair_key[0]} — "
                            f"generator and gate disagree about the vocabulary")
        try:
            n = int(r["shared_cells"])
            n_eq = int(r["n_equal"])
            n_gt = int(r["n_a_gt_b"])
            n_lt = int(r["n_b_gt_a"])
        except (KeyError, TypeError, ValueError):
            problems.append(
                f"{pair_key[0]} {pair_key[2]!r}/{pair_key[3]!r}: non-integer cell count(s) "
                f"(shared_cells={r.get('shared_cells')!r}, n_equal={r.get('n_equal')!r}, "
                f"n_a_gt_b={r.get('n_a_gt_b')!r}, n_b_gt_a={r.get('n_b_gt_a')!r})"
            )
            continue
        if n <= 0 or n_eq < 0 or n_gt < 0 or n_lt < 0:
            problems.append(
                f"{pair_key[0]} {pair_key[2]!r}/{pair_key[3]!r}: cell counts must be positive "
                f"shared_cells ({n}) and non-negative components ({n_eq}, {n_gt}, {n_lt})"
            )
        elif n != n_eq + n_gt + n_lt:
            problems.append(
                f"{pair_key[0]} {pair_key[2]!r}/{pair_key[3]!r}: equal+greater+lesser does not "
                f"add to {n} shared cells — the table is internally inconsistent"
            )
        if r.get("relation") in ("containment", "disagreement") and n < MIN_DIRECTIONAL:
            problems.append(
                f"{pair_key[0]} {pair_key[2]!r}/{pair_key[3]!r} claims {r['relation']} on {n} "
                f"cells, under the floor of {MIN_DIRECTIONAL} where direction is a coin flip"
            )

    # Every code must be a real polity, or the pins above refer to nothing. NOT conditional on the
    # file existing: this check shipped pointing at `data/final/polities.csv`, which is not the name
    # of anything in this repo, so `os.path.exists` was False and the whole arm silently no-opped --
    # the exact failure this gate's own docstring cites from issue 387. An absent input is a FAILURE.
    if not os.path.exists(POLITIES):
        problems.append(f"{os.path.relpath(POLITIES, REPO)} is missing, so no code here can be "
                        f"checked against a real polity")
    else:
        with open(POLITIES, encoding="utf-8") as fh:
            pol_rows = {(r.get("polity_code") or "").strip(): (r.get("wiki_status") or "").strip()
                        for r in csv.DictReader(fh)}
        for code in sorted({(r.get("whep_code") or "").strip() for r in rows}):
            if code not in pol_rows:
                problems.append(
                    f"{code} is not a polity in {os.path.relpath(POLITIES, REPO)} — every pinned pair "
                    f"above refers to it, so the pin is checking against nothing")
            elif pol_rows[code] in DEAD_STATUS:
                problems.append(
                    f"{code} is {pol_rows[code]} in {os.path.relpath(POLITIES, REPO)} — regenerate "
                    f"same_polity_overlaps.csv so dead polities cannot sit in the tracked table")

    for p in problems:
        print(f"FAIL: {p}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
