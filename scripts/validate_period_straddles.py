#!/usr/bin/env python3
"""Guard `pipelines/polity-autoimprove/state/period_straddles.csv` (issue #310).

WHY THIS EXISTS. Multi-year yearbook averages (`1934-1938`, `1909-1913`, null `year` with a
populated `period`) are routed by `matchlib.Matcher.assign_period()` to whichever candidate polity
covers the most years of the period, and any straddle across a polity's exclusive `[start_year,
end_year)` span is published in `pipelines/polity-autoimprove/state/period_straddles.csv`.

Until this gate existed, nothing validated that tracked table in CI: `MAR-1911-1958` remained in
`period_straddles.csv` after being superseded in #762, and nothing verified that zero-coverage
straddles (`years_covered == 0`) were intentional WP-P5 `back_cast` aliases rather than period
averages accidentally routed completely outside a polity's lifetime.

Four checks, all offline:
  A. LIVE POLITIES & SPAN AGREEMENT — every `polity_code` exists in `polities_database.csv`, is
     live (not in `DEAD_STATUS`), and its `start_year`/`end_year` match the database.
  B. EXCLUSIVE `end_year` ARITHMETIC — every row's `period`, `period_first`, `period_last`,
     `period_years`, `years_before_start`, `years_after_end`, `years_covered`, `direction`, and
     `end_year_boundary_only` agree with `matchlib.period_straddle()` and
     `matchlib.period_years_covered()` (exclusive `end_year`), every row actually straddles,
     `observed_rows > 0`, and `(polity_code, period)` keys are unique.
  C. ZERO-COVERAGE REQUIRES `back_cast` (WP-P5 / #310) — any row with `years_covered == 0` must be
     backed by at least one `disposition = back_cast` alias in `applied_aliases.csv` targeting
     that `polity_code` over years intersecting `[period_first, period_last]`. A non-`back_cast`
     period row landing completely outside its polity's span fails.
  D. LIVE TABLE — the table exists and is non-empty, so A-C cannot pass vacuously.

Usage:
  python3 scripts/validate_period_straddles.py
"""
from __future__ import annotations

import csv
import os
import sys

from _common import DEAD_STATUS

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TABLE = os.path.join(REPO, "pipelines/polity-autoimprove/state/period_straddles.csv")
POLITIES = os.path.join(REPO, "data/final/polities_database.csv")
ALIASES = os.path.join(REPO, "pipelines/polity-autoimprove/state/applied_aliases.csv")

EXPECTED_COLS = (
    "polity_code", "start_year", "end_year", "period", "period_first", "period_last",
    "years_before_start", "years_after_end", "direction", "years_covered", "period_years",
    "end_year_boundary_only", "observed_rows", "sources", "n_sources",
)


def _int(val):
    try:
        return int(str(val).strip())
    except (TypeError, ValueError):
        return None


def _opt_int(val):
    raw = str(val or "").strip()
    if not raw:
        return True, None
    try:
        return True, int(raw)
    except ValueError:
        return False, None


def main() -> int:
    sys.path.insert(0, os.path.join(REPO, "pipelines/polity-autoimprove"))
    import matchlib

    for path in (TABLE, POLITIES, ALIASES):
        if not os.path.exists(path):
            print(f"FAIL: {os.path.relpath(path, REPO)} missing", file=sys.stderr)
            return 1

    with open(TABLE, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        header = tuple(reader.fieldnames or ())
        rows = list(reader)

    if header != EXPECTED_COLS:
        print(
            f"FAIL: {os.path.relpath(TABLE, REPO)} header {list(header)} != {list(EXPECTED_COLS)}",
            file=sys.stderr,
        )
        return 1

    with open(POLITIES, newline="", encoding="utf-8") as fh:
        polities = {r["polity_code"].strip(): r for r in csv.DictReader(fh)}

    back_cast_by_polity: dict[str, list[tuple[int | None, int | None]]] = {}
    with open(ALIASES, newline="", encoding="utf-8") as fh:
        for a in csv.DictReader(fh):
            if (a.get("disposition") or "").strip() != "back_cast":
                continue
            code = (a.get("polity_code") or "").strip()
            ok0, y0 = _opt_int(a.get("year_start"))
            ok1, y1 = _opt_int(a.get("year_end"))
            if not (ok0 and ok1):
                continue
            if y0 is not None and y1 is not None and y0 > y1:
                continue
            back_cast_by_polity.setdefault(code, []).append((y0, y1))

    problems: list[str] = []

    if not rows:
        problems.append(
            f"D: {os.path.relpath(TABLE, REPO)} is empty — checks A-C cannot run on zero rows"
        )

    seen_keys: set[tuple[str, str]] = set()
    zero_cov_count = 0
    end_only_count = 0
    total_obs = 0

    for i, r in enumerate(rows, start=2):
        code = (r.get("polity_code") or "").strip()
        period = (r.get("period") or "").strip()
        tag = f"row {i} ({code} / {period})"

        if (code, period) in seen_keys:
            problems.append(f"B {tag}: duplicate (polity_code, period) key")
        seen_keys.add((code, period))

        pol = polities.get(code)
        if pol is None:
            problems.append(f"A {tag}: {code} is not a polity in polities_database.csv")
            continue
        status = (pol.get("wiki_status") or "").strip()
        if status in DEAD_STATUS:
            problems.append(
                f"A {tag}: {code} is {status} in polities_database.csv — regenerate "
                f"period_straddles.csv so dead polities do not linger in the worklist"
            )
            continue

        db_s, db_e = _int(pol.get("start_year")), _int(pol.get("end_year"))
        if db_s is None or db_e is None or db_s >= db_e:
            problems.append(
                f"A {tag}: {code} has invalid span {pol.get('start_year')!r}-{pol.get('end_year')!r} "
                f"in polities_database.csv"
            )
            continue
        s, e = _int(r.get("start_year")), _int(r.get("end_year"))
        if (s, e) != (db_s, db_e):
            problems.append(
                f"A {tag}: recorded span {s}-{e} disagrees with polities_database.csv "
                f"{db_s}-{db_e}"
            )
            continue

        parsed = matchlib.period_span(period)
        if parsed is None:
            problems.append(f"B {tag}: unparseable period label {period!r}")
            continue
        first, last = parsed
        want_before, want_after = matchlib.period_straddle(db_s, db_e, period)
        want_cov = matchlib.period_years_covered(db_s, db_e, period)
        want_len = last - first + 1
        want_dir = "both" if (want_before and want_after) else (
            "before" if want_before else "after"
        )
        want_end_only = "yes" if (want_before == 0 and want_after == 1 and last == db_e) else "no"

        if want_before == 0 and want_after == 0:
            problems.append(
                f"B {tag}: period {period} fits wholly inside [{db_s}, {db_e}) and does not straddle"
            )
        if (_int(r.get("period_first")), _int(r.get("period_last"))) != (first, last):
            problems.append(
                f"B {tag}: period bounds {r.get('period_first')}-{r.get('period_last')} != "
                f"{first}-{last}"
            )
        if (_int(r.get("years_before_start")), _int(r.get("years_after_end"))) != (
            want_before, want_after
        ):
            problems.append(
                f"B {tag}: overhang ({r.get('years_before_start')}, {r.get('years_after_end')}) "
                f"!= exclusive-end expected ({want_before}, {want_after})"
            )
        if _int(r.get("years_covered")) != want_cov or _int(r.get("period_years")) != want_len:
            problems.append(
                f"B {tag}: coverage {r.get('years_covered')}/{r.get('period_years')} != "
                f"expected {want_cov}/{want_len}"
            )
        if (r.get("direction") or "").strip() != want_dir:
            problems.append(
                f"B {tag}: direction {r.get('direction')!r} != expected {want_dir!r}"
            )
        if (r.get("end_year_boundary_only") or "").strip() != want_end_only:
            problems.append(
                f"B {tag}: end_year_boundary_only {r.get('end_year_boundary_only')!r} != "
                f"expected {want_end_only!r}"
            )
        obs = _int(r.get("observed_rows"))
        if obs is None or obs <= 0:
            problems.append(f"B {tag}: observed_rows must be a positive integer, got {r.get('observed_rows')!r}")
        else:
            total_obs += obs
        srcs = [x for x in (r.get("sources") or "").split(";") if x.strip()]
        if _int(r.get("n_sources")) != len(srcs) or not srcs:
            problems.append(
                f"B {tag}: sources {r.get('sources')!r} disagrees with n_sources={r.get('n_sources')!r}"
            )

        if want_end_only == "yes":
            end_only_count += 1
        if want_cov == 0:
            zero_cov_count += 1
            ranges = back_cast_by_polity.get(code, [])
            backed = any(
                (y0 is None or y0 <= last) and (y1 is None or y1 >= first)
                for y0, y1 in ranges
            )
            if not backed:
                problems.append(
                    f"C {tag}: period {period} covers 0 years of [{db_s}, {db_e}) and has no "
                    f"disposition=back_cast alias in applied_aliases.csv covering those years"
                )

    print(
        f"period straddles: {len(rows)} pair(s), {total_obs:,} row(s) "
        f"({end_only_count} end_year_boundary_only, {zero_cov_count} back_cast zero-coverage)"
    )

    if problems:
        for p in problems:
            print(f"FAIL: {p}", file=sys.stderr)
        return 1

    print(
        "PASS: every period straddle names a live polity, obeys exclusive end_year arithmetic, "
        "and backs zero-coverage straddles with explicit back_cast aliases"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
