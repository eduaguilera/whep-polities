#!/usr/bin/env python3
"""Which registered whole/part pairs actually receive data on BOTH sides, by any routing?

`validate_composition_sums.py` check C forbids an undeclared double count, and it reads the ALIAS MAP
to find them. That misses most of the routing. Of the 832 label->polity routings the matcher actually
made, only 205 came from an alias; the other 627 (75%) resolved by `iso`, `name` or `tokenset`, and a
part reached that way is invisible to the check -- so a whole and its own part can both receive data
with nothing recorded.

Measured on the run that added this: 13 such pairs, none of them declared. Not edge cases:

    AOI-1936-1941  <- ERI-1889-1952      fao1952, iia   'Africa Orientale Italiana' + 'eritrea'
    IDN-1949-1963  <- IDN-JVM/BLB/OTH    fao1952        'indonesia' + its three island groups
    JPN-1895-1945  <- RYU-1937-1945      iia, mitchell  'japan' + 'Ryukyu Islands'
    MASG-1946-1963 <- SGP-1946-1963      fao1952        'Malaya ... and Singapore' + 'singapore'
    SYL-1944-1953  <- LBN-1944-2025      fao1952        'Syria and Lebanon' + 'lebanon'
    AEF-1910-1960  <- GAB/CAF/TCD        iia, mitchell  'congo' (the FEA total) + each territory

The Syria/Lebanon pair is issue 315's Levant double count arriving from a completely different
direction, and the Indonesia pairs are issue 312's.

WHY A TRACKED TABLE. The routings live in `state/match_confidence.csv`, which is GITIGNORED because it
is derived from the layer-B panel, itself gitignored and absent in CI. So this script writes what it
finds to `state/composition_overlaps.csv`, that file is committed, and the gate reads it -- the same
arrangement as `16_source_splices.py`, `17_constant_runs.py` and `18_isolated_spikes.py`.

THE DISPOSITION IS DERIVED, NOT ASSERTED. `separate_series` versus `sum_risk` turns on whether the two
sides carry the same items, so this counts the (item, unit, year) cells present on BOTH sides from the
panel. Zero shared cells means the source really does report them separately; anything above zero means
a sum double-counts, and the count says by how much. That is the one part of check C that previously
had to be taken on trust.

WHAT THIS DOES NOT DECIDE. Which side to keep. A whole-plus-parts publication is a real editorial
choice by the source, and the fix differs per case -- drop the whole, drop the parts, or keep both and
never sum them. This records that the choice exists and has not been made.

Usage:
  python3 pipelines/polity-autoimprove/19_composition_overlaps.py            # report only
  python3 pipelines/polity-autoimprove/19_composition_overlaps.py --write    # refresh the table
  python3 pipelines/polity-autoimprove/19_composition_overlaps.py --check-keys  # CI: alias-derivable keys
"""
from __future__ import annotations

import argparse
import csv
import math
import os
import re
import sys
import tempfile
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
STATE = os.path.join(HERE, "state")
OUT = os.path.join(STATE, "composition_overlaps.csv")
REGISTRY = os.path.join(STATE, "polity_composition.csv")
ALIASES = os.path.join(STATE, "applied_aliases.csv")
ROUTINGS = os.path.join(STATE, "match_confidence.csv")
POLITIES = os.path.join(REPO, "data/final/polities_database.csv")
DEAD_STATUS = ("retired", "superseded")
if os.path.dirname(os.path.abspath(__file__)) not in sys.path:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import extdata

DEFAULT_PANEL = extdata.LAYER_B


def norm(s) -> str:
    if s is None or (isinstance(s, float) and math.isnan(s)):
        return ""
    return re.sub(r"[^a-z0-9]+", " ", str(s).lower()).strip()


def year(v):
    if isinstance(v, bool):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(f):
        return None
    return int(f)


def polity_spans() -> dict[str, tuple[int, int]]:
    """{polity_code: (start_year, end_year - 1)} for live polities with valid spans.

    Polity `end_year` is exclusive (`[start_year, end_year)`), while alias bounds are
    inclusive (`[year_start, year_end]`). Blank alias bounds inherit the target polity's
    inclusive coverage `[start_year, end_year - 1]`, matching matchlib.py.
    """
    spans = {}
    with open(POLITIES, newline="", encoding="utf-8-sig") as fh:
        for r in csv.DictReader(fh):
            code = (r.get("polity_code") or "").strip()
            if not code or (r.get("wiki_status") or "").strip() in DEAD_STATUS:
                continue
            s, e = year(r.get("start_year")), year(r.get("end_year"))
            if s is not None and e is not None and s < e:
                spans[code] = (s, e - 1)
    return spans


def _resolve_alias_bounds(row, spans):
    """Resolve inclusive `(year_start, year_end)`, filling blank bounds from `spans`."""
    code = (row.get("polity_code") or "").strip()
    if not code:
        return None, None
    raw_y0 = (row.get("year_start") or "").strip()
    raw_y1 = (row.get("year_end") or "").strip()
    span = spans.get(code)
    y0 = (span[0] if span is not None else None) if raw_y0 == "" else year(raw_y0)
    y1 = (span[1] if span is not None else None) if raw_y1 == "" else year(raw_y1)
    if y0 is None or y1 is None or y0 > y1:
        return None, None
    return y0, y1


def routing_table(include_matcher=True):
    """(source, y0, y1, label, method) per polity, from the alias map AND the matcher's own output.

    A BLANK alias `source` is a wildcard, matching any source -- the same reading the matchers use.
    Blank `year_start` / `year_end` inherit the target polity's `[start_year, end_year - 1]` span,
    matching matchlib.py. `include_matcher=False` reads the tracked alias map only: that is the
    part CI can recompute.
    """
    spans = polity_spans()
    out = defaultdict(list)
    with open(ALIASES, newline="", encoding="utf-8") as fh:
        for a in csv.DictReader(fh):
            code = (a.get("polity_code") or "").strip()
            y0, y1 = _resolve_alias_bounds(a, spans)
            if code and y0 is not None and y1 is not None:
                out[code].append(
                    ((a.get("source") or "").strip(), y0, y1, a.get("source_label") or "", "alias"))
    if include_matcher and os.path.exists(ROUTINGS):
        with open(ROUTINGS, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                code = (r.get("polity_code") or "").strip()
                y0, y1 = year(r.get("year_min")), year(r.get("year_max"))
                if code and y0 is not None and y1 is not None and y0 <= y1:
                    out[code].append(
                        ((r.get("source") or "").strip(), y0, y1, r.get("source_label") or "",
                         r.get("method") or "?"))
    return out


def shared_cells(panel, source, whole_labels, part_labels):
    """(item, unit, year) cells present under BOTH sides' labels in one source.

    This is what separates `separate_series` from `sum_risk`, and it is the reason to read the panel
    rather than only the registry.
    """
    if panel is None:
        return None, None
    d = panel[panel["source"] == source]
    w_norm = {norm(x) for x in whole_labels if norm(x)}
    p_norm = {norm(x) for x in part_labels if norm(x)}
    w = d[d["country"].map(norm).isin(w_norm)]
    p = d[d["country"].map(norm).isin(p_norm)]

    def _keys(g):
        cells = set()
        for r in g.dropna(subset=["year"]).itertuples():
            yr = year(r.year)
            if yr is not None:
                cells.add((norm(r.item), str(r.unit), yr))
        return cells

    kw, kp = _keys(w), _keys(p)
    items_w = {(i, u) for i, u, _y in kw}
    items_p = {(i, u) for i, u, _y in kp}
    return len(kw & kp), len(items_w & items_p)


def overlap_keys(routes, registry):
    """{(whole, part, source): (y0, y1)} for every registered pair both of whose sides `routes` reach.

    The same pairing rule as main() -- a blank source is a wildcard, years must intersect -- but
    without labels, methods or panel counts, so it can run where only the tracked files exist.
    """
    out = {}
    for r in registry:
        whole = (r.get("whole_code") or "").strip()
        part = (r.get("part_code") or "").strip()
        if not whole or not part:
            continue
        for wsrc, wy0, wy1, _wl, _wm in routes.get(whole, []):
            for psrc, py0, py1, _pl, _pm in routes.get(part, []):
                if wsrc and psrc and wsrc != psrc:
                    continue
                lo, hi = max(wy0, py0), min(wy1, py1)
                if lo > hi:
                    continue
                k = (whole, part, wsrc or psrc or "(any)")
                y0, y1 = out.get(k, (lo, hi))
                out[k] = (min(y0, lo), max(y1, hi))
    return out


def check_keys(registry) -> int:
    """The CI-computable half of --check: the alias-derivable KEYS of the table.

    `--check` needs the gitignored matcher output and the layer-B panel, so in CI it cannot run, and
    until this mode existed the CI step ran the script in report mode, which cannot fail: the table
    went stale (the Manchuria reroute added CHN/MAN pairs nobody regenerated). What CI CAN recompute
    is the alias map's contribution. Every (whole, part, source) key that aliases alone produce must
    be in the committed table, marked alias_visible=yes, with a year span covering the alias span
    (matcher routings can only widen it). And every committed row must still name a registered
    whole/part pair. Labels, methods and cell counts need the panel and are not compared.
    """
    if not os.path.exists(OUT):
        print(f"MISSING {os.path.relpath(OUT, REPO)}", file=sys.stderr)
        return 1
    with open(OUT, newline="", encoding="utf-8") as fh:
        have = list(csv.DictReader(fh))
    registered = {
        ((r.get("whole_code") or "").strip(), (r.get("part_code") or "").strip())
        for r in registry
        if (r.get("whole_code") or "").strip() and (r.get("part_code") or "").strip()
    }
    problems = []
    committed = {}
    for r in have:
        k = (r["whole_code"], r["part_code"], r["source"])
        if k in committed:
            problems.append(f"{k[0]} <- {k[1]} {k[2]}: duplicate row in {os.path.relpath(OUT, REPO)}")
            continue
        committed[k] = r
    want = overlap_keys(routing_table(include_matcher=False), registry)
    for k, (y0, y1) in sorted(want.items()):
        r = committed.get(k)
        if r is None:
            problems.append(f"alias map routes both sides of {k[0]} <- {k[1]} in {k[2]} over "
                            f"{y0}-{y1}, but the table has no such row")
            continue
        if r.get("alias_visible") != "yes":
            problems.append(f"{k[0]} <- {k[1]} {k[2]}: aliases route both sides, but the table "
                            f"says alias_visible={r.get('alias_visible')!r}")
        ry0, ry1 = year(r.get("year_first")), year(r.get("year_last"))
        if ry0 is None or ry1 is None or ry0 > y0 or ry1 < y1:
            problems.append(f"{k[0]} <- {k[1]} {k[2]}: aliases alone overlap {y0}-{y1}, the table "
                            f"records {r.get('year_first')}-{r.get('year_last')}")
    for k, r in sorted(committed.items()):
        if (k[0], k[1]) not in registered:
            problems.append(f"{k[0]} <- {k[1]} {k[2]}: row names a pair polity_composition.csv "
                            f"no longer registers")
        elif r.get("alias_visible") == "yes" and k not in want:
            problems.append(f"{k[0]} <- {k[1]} {k[2]}: table says alias_visible='yes', but no "
                            f"overlapping alias pair produces this key")
    if problems:
        print(f"STALE KEYS {os.path.relpath(OUT, REPO)}: {len(problems)} problem(s); rerun "
              f"with --write on layer B", file=sys.stderr)
        for p in problems:
            print(f"  {p}", file=sys.stderr)
        return 1
    print(f"table keys are current: {len(want)} alias-derivable key(s) present, "
          f"{len(have)} row(s) all on registered pairs")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--layer-b", default=DEFAULT_PANEL)
    # Every tool from 25 up carries --check; these eight did not, so their tracked tables could drift
    # undetected. That is not hypothetical: 04's --check caught territory_basis.csv drifting after a
    # routing fix, and 23's absence let verdict_carryover.csv go stale (issues 308, 472). Safe here
    # because all eight were verified to regenerate byte-identically with default arguments -- the
    # precondition 15_label_provenance did NOT meet, where a check would have invited data loss.
    ap.add_argument("--check", action="store_true",
                    help="exit 1 if the tracked table is not what this run produces")
    ap.add_argument("--check-keys", action="store_true",
                    help="exit 1 if the table's alias-derivable keys (whole, part, source, years) "
                         "are stale; needs only tracked files, so CI runs this")
    ap.add_argument("--write", action="store_true", help=f"refresh {os.path.relpath(OUT, REPO)}")
    args = ap.parse_args(argv)

    if args.check_keys:
        with open(REGISTRY, newline="", encoding="utf-8") as fh:
            return check_keys(list(csv.DictReader(fh)))

    panel = None
    if os.path.exists(args.layer_b):
        import pandas as pd
        panel = pd.read_parquet(args.layer_b)
        if "is_aggregate" in panel.columns:
            panel = panel[~panel["is_aggregate"].eq(True).fillna(False)]
        panel = panel.dropna(subset=["value"])
    else:
        print(f"NOTE: panel absent at {args.layer_b}; shared-cell counts will be blank")

    routes = routing_table()
    with open(REGISTRY, newline="", encoding="utf-8") as fh:
        registry = list(csv.DictReader(fh))

    rows = []
    seen_pairs = set()
    for r in registry:
        whole = (r.get("whole_code") or "").strip()
        part = (r.get("part_code") or "").strip()
        if not whole or not part or (whole, part) in seen_pairs:
            continue
        seen_pairs.add((whole, part))
        pairs = defaultdict(lambda: {"y0": None, "y1": None, "w": set(), "p": set(),
                                     "wm": set(), "pm": set(), "alias_pair": False})
        for wsrc, wy0, wy1, wlab, wm in routes.get(whole, []):
            for psrc, py0, py1, plab, pm in routes.get(part, []):
                if wsrc and psrc and wsrc != psrc:
                    continue
                lo, hi = max(wy0, py0), min(wy1, py1)
                if lo > hi:
                    continue
                e = pairs[wsrc or psrc or "(any)"]
                e["y0"] = lo if e["y0"] is None else min(e["y0"], lo)
                e["y1"] = hi if e["y1"] is None else max(e["y1"], hi)
                e["w"].add(wlab); e["p"].add(plab)
                e["wm"].add(wm); e["pm"].add(pm)
                if wm == "alias" and pm == "alias":
                    e["alias_pair"] = True
        for src, e in sorted(pairs.items()):
            cells, items = (None, None)
            if src != "(any)":
                cells, items = shared_cells(panel, src, e["w"], e["p"])
            rows.append({
                "whole_code": whole, "part_code": part, "source": src,
                "year_first": e["y0"], "year_last": e["y1"],
                "whole_labels": ";".join(sorted(e["w"])[:4]),
                "part_labels": ";".join(sorted(e["p"])[:4]),
                "whole_method": ";".join(sorted(e["wm"])),
                "part_method": ";".join(sorted(e["pm"])),
                "shared_item_units": "" if items is None else items,
                "shared_cells": "" if cells is None else cells,
                "alias_visible": "yes" if e["alias_pair"] else "no",
            })

    rows.sort(key=lambda r: (r["alias_visible"], r["whole_code"], r["part_code"], r["source"]))
    hidden = [r for r in rows if r["alias_visible"] == "no"]
    print(f"registered pairs with a part: {len(seen_pairs)}")
    print(f"(pair, source) overlaps found: {len(rows)}")
    print(f"  reachable through an alias on BOTH sides (the CI gate can see these): "
          f"{len(rows) - len(hidden)}")
    print(f"  needing at least one non-alias routing (INVISIBLE to the CI gate today): {len(hidden)}")
    print(f"\n{'whole':17} {'part':19} {'source':9} {'years':11} {'cells':>6} "
          f"{'items':>6}  whole via / part via")
    for r in hidden:
        print(f"  {r['whole_code'][:16]:17} {r['part_code'][:18]:19} {r['source']:9} "
              f"{str(r['year_first'])+'-'+str(r['year_last']):11} "
              f"{str(r['shared_cells']):>6} {str(r['shared_item_units']):>6}  "
              f"{r['whole_method']} / {r['part_method']}")

    if args.write or args.check:
        cols = ["whole_code", "part_code", "source", "year_first", "year_last", "whole_labels",
                "part_labels", "whole_method", "part_method", "shared_item_units", "shared_cells",
                "alias_visible"]
        if args.check:
            if not os.path.exists(OUT):
                print(f"MISSING {os.path.relpath(OUT, REPO)}", file=sys.stderr)
                return 1
            with open(OUT, newline="", encoding="utf-8") as fh:
                have = list(csv.DictReader(fh))
            want = [{k: ("" if v is None else str(v)) for k, v in dict(r).items()} for r in rows]
            if [{k: r.get(k, "") for k in cols} for r in have] != \
                    [{k: r.get(k, "") for k in cols} for r in want]:
                print(f"STALE {os.path.relpath(OUT, REPO)}: committed {len(have)} row(s), this run "
                      f"produces {len(want)}; rerun with --write", file=sys.stderr)
                return 1
            print(f"table is current ({len(have)} rows)")
            return 0
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(OUT)), suffix=".tmp")
        # The unlink matters: a DictWriter raises on an unexpected key, and without this the
        # half-written .tmp is left behind in a TRACKED state directory where `git add -A`
        # can commit it. That happened on 2026-08-20 when a column was added to the rows but
        # not to the fieldnames.
        try:
            with os.fdopen(fd, "w", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(fh, fieldnames=cols, lineterminator="\n")
                w.writeheader()
                w.writerows(rows)
            os.replace(tmp, OUT)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise
        print(f"\nwrote {len(rows)} overlaps to {os.path.relpath(OUT, REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
