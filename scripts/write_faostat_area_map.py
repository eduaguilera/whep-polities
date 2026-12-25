#!/usr/bin/env python3
"""Publish the FAOSTAT area -> polity mapping as a consumer contract.

Why: the WHEP R package builds its own FAOSTAT area -> polity mapping, by joining
area codes to polity families on an ISO3-shaped prefix. This repository already
knows the answer — `pipelines/faostat-era-matching` resolves it per area and year
range — so there were two authorities for one question and no way to compare
them. Cross-checking them found a real defect: the prefix join could not reach a
colonial-era polity whose prefix differs from the modern one, so 118 area-years
of FAOSTAT data were attributed to a polity that did not exist yet, including 50
years of Sudan routed to the post-2011 row that excludes South Sudan
(eduaguilera/whep#387).

The comparison should not depend on a consumer reading a pipeline's internal
state directory. `pipelines/faostat-era-matching/state/faostat_aliases.csv` is
working state: its columns exist to serve the matcher, it carries verbose `basis`
prose, and nothing promises its shape. This script republishes the resolved
mapping under data/final/ with a stable, documented column set, so consumers have
a contract to read instead of an implementation detail to reach into.

Only `matched` rows are published. An unresolved label is not a mapping, and
emitting it with an empty target invites a consumer to treat the absence as a
polity.

`year_start`/`year_end` are INCLUSIVE while a polity's `end_year` is EXCLUSIVE, so a
consistent row has `end_year == year_end + 1`, and A HANDOVER YEAR BELONGS TO THE
INCOMING POLITY (issue 74). This script does NOT clip year_end to enforce that, and the
choice is deliberate: it is a faithful republisher of pipeline state — silently editing
years here would make the published contract disagree with the matcher that produced it,
and would hide exactly the generator bug that put a year in two places (match.R's registry
branch wrote the exclusive end_year into the inclusive column; 16 rows, fixed 2026-08-11).
Four rows also overshoot legitimately, each a dissolved entity's final REPORTED year, so
a blanket clip would be wrong as well as invisible. The convention is enforced one step
later, where a violation can be named instead of erased: `scripts/validate_map_area_year.py`.

WHAT ERA THIS FILE DESCRIBES, decided 2026-08-14 for issue 200: THE REPORTING ERA ONLY. FAOSTAT
begins in 1961, and this map says which polity an area REPORTS AS; it does not say which polity an
area's back-cast pre-1961 years belong to, and adding rows to make it say so was considered and
rejected — 36 of the 244 areas are first covered after 1961, so there is no anchor row to extend
backwards for them, and a value back-cast on modern borders is not an observation of whoever held
that ground. A consumer needing pre-1961 identities resolves SOURCE LABELS through
`label_alias_map.csv` instead ("Abyssinia" 1800-1889 -> `ETH-1800-1889`).

The 30 pre-1961 rows here are not an exception to that: every one is a `registry` route with
`rows_observed = 0`, a no-data area whose span comes from its polity's period because it has no
observed FAOSTAT years at all. The scope is published machine-readably in
`polities_manifest.json -> faostat_area_map.coverage`, together with the rule that replaces the
consumer's ISO3-prefix guessing, and `scripts/validate_map_era_scope.py` holds both to it.

Usage:
  python3 scripts/write_faostat_area_map.py [--check]

`--check` verifies the committed map matches the pipeline state without writing,
exiting 1 on drift, for CI.
"""
import argparse
import csv
import io
import math
import os
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(
    REPO, "pipelines/faostat-era-matching/state/faostat_aliases.csv"
)
OUT = os.path.join(REPO, "data/final/faostat_area_polity_map.csv")

# The published column set. Deliberately excludes `basis` (multi-line prose
# naming the pins an observation came from — useful to the matcher, noise to a
# consumer) and `source`/`common_name` (constant and redundant respectively).
COLUMNS = (
    "area_code",       # FAOSTAT numeric reporting area
    "year_start",      # first year this area reports as this polity (inclusive)
    "year_end",        # last year (inclusive)
    "polity_code",     # the resolved WHEP polity
    "source_label",    # the label FAOSTAT uses for the area, verbatim
    "iso3",            # ISO3 the source carries, where it has one
    "match_route",     # how it was resolved: iso-equal, registry, manual-*
    "confidence",      # matcher confidence
    "rows_observed",   # data rows behind the assertion, for weighting review
)
REQUIRED_STATE_COLUMNS = (
    "match_status",
    "area_code",
    "year_start",
    "year_end",
    "polity_code",
    "source_label",
)


def _parse_area_code(raw: str) -> int:
    s = raw.strip()
    try:
        return int(s)
    except ValueError:
        pass
    try:
        val = float(s)
    except ValueError as exc:
        raise ValueError(f"non-numeric area_code {raw!r}") from exc
    if not math.isfinite(val) or not val.is_integer():
        raise ValueError(f"non-integer area_code {raw!r}")
    return int(val)


def _year_sort_key(raw: str) -> tuple[int, int, str]:
    s = raw.strip()
    if not s:
        return (0, 0, "")
    try:
        return (1, int(s), s)
    except ValueError:
        return (2, 0, s)


def _write_atomic(dest: str, text: str) -> None:
    parent = os.path.dirname(os.path.abspath(dest))
    os.makedirs(parent, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(
        dir=parent, prefix=f".{os.path.basename(dest)}.", suffix=".tmp"
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            fd = -1
            fh.write(text)
        os.replace(tmp_path, dest)
    except BaseException:
        if fd >= 0:
            os.close(fd)
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def build() -> list[dict]:
    with open(STATE, encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        fields = reader.fieldnames or []
        missing = [c for c in REQUIRED_STATE_COLUMNS if c not in fields]
        if missing:
            raise ValueError(
                f"{os.path.relpath(STATE, REPO)} is missing required column(s): {missing}"
            )
        state = list(reader)

    matched = [
        r for r in state if (r.get("match_status") or "").strip() == "matched"
    ]

    rows = []
    for idx, r in enumerate(matched, start=1):
        area = (r.get("area_code") or "").strip()
        if not area:
            # A matched label with no area code is a polity assertion about a source
            # label, not about a FAOSTAT reporting area, so it is out of scope here.
            continue
        polity_code = (r.get("polity_code") or "").strip()
        if not polity_code:
            continue
        try:
            area_code = _parse_area_code(area)
        except ValueError as exc:
            raise ValueError(f"matched row {idx}: {exc}") from exc
        rows.append(
            {
                "area_code": area_code,
                "year_start": (r.get("year_start") or "").strip(),
                "year_end": (r.get("year_end") or "").strip(),
                "polity_code": polity_code,
                "source_label": (r.get("source_label") or "").strip(),
                "iso3": (r.get("iso3") or "").strip(),
                "match_route": (r.get("match_route") or "").strip(),
                "confidence": (r.get("confidence") or "").strip(),
                # PUBLISHED spelling, deliberately NOT `observed_rows`: the WHEP R package
                # reads this file by column name (issue 95, option 2 — unifying the two
                # published transpositions needs a deprecation release, not a rename).
                "rows_observed": (r.get("observed_rows") or "").strip(),
            }
        )

    # Sorted so the file is a stable diff: an area's segments read in time order.
    rows.sort(
        key=lambda r: (
            r["area_code"],
            _year_sort_key(r["year_start"]),
            r["polity_code"],
            _year_sort_key(r["year_end"]),
            r["source_label"],
        )
    )
    return rows


def render(rows: list[dict]) -> str:
    # Written with csv.writer rather than by hand, so labels containing commas
    # ("Bolivia (Plurinational State of)") are quoted correctly.
    sio = io.StringIO()
    w = csv.DictWriter(sio, fieldnames=list(COLUMNS), lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow(r)
    return sio.getvalue()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--check",
        action="store_true",
        help="verify the committed map matches the pipeline state; exit 1 on drift",
    )
    A = ap.parse_args(argv)

    if not os.path.exists(STATE):
        print(f"pipeline state not found: {STATE}", file=sys.stderr)
        return 2

    try:
        rows = build()
    except ValueError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 2

    new = render(rows)
    areas = sorted({r["area_code"] for r in rows})

    if A.check:
        if not os.path.exists(OUT):
            print(
                f"--check: FAIL — {os.path.relpath(OUT, REPO)} is missing\n"
                "\n  Fix: run scripts/write_faostat_area_map.py and commit data/final/."
            )
            return 1
        with open(OUT, encoding="utf-8", newline="") as fh:
            old = fh.read()
        if old == new:
            print(
                f"--check: PASS — faostat_area_polity_map.csv matches the pipeline "
                f"state ({len(rows)} mappings over {len(areas)} areas)"
            )
            return 0
        print("--check: FAIL — data/final/faostat_area_polity_map.csv is stale")
        if old:
            old_lines = old.splitlines()
            new_lines = new.splitlines()
            old_rows, new_rows = max(len(old_lines) - 1, 0), max(len(new_lines) - 1, 0)
            if old_rows != new_rows:
                print(
                    f"  committed map has {old_rows} mappings; state yields {new_rows}"
                )
            else:
                # Equal counts, different content — say so explicitly and name a
                # differing line. Reporting the counts alone here reads as "the
                # counts are the problem" when they are not, which sends the reader
                # looking in the wrong place.
                print(f"  same number of mappings ({new_rows}), but the content differs")
                found_diff = False
                for k, (o, n) in enumerate(zip(old_lines, new_lines)):
                    if o != n:
                        print(f"  first difference on line {k + 1}:")
                        print(f"    committed: {o}")
                        print(f"    expected:  {n}")
                        found_diff = True
                        break
                if not found_diff:
                    print("  content differs in trailing newline or line endings")
        print("\n  Fix: run scripts/write_faostat_area_map.py and commit data/final/.")
        return 1

    _write_atomic(OUT, new)
    print(
        f"wrote {os.path.relpath(OUT, REPO)}: {len(rows)} mappings over "
        f"{len(areas)} FAOSTAT areas"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
