#!/usr/bin/env python3
"""Check that "this area has no polity" is still true of every area that claims it.

`pipelines/faostat-era-matching/state/registry_unmapped.csv` lists FAOSTAT reporting areas the
matcher could not route, each carrying the note "registry area with no polity family
(non-country/aggregate)". That note is a CLAIM ABOUT THE POLITIES DATABASE, and nothing checked it.

WHAT THAT COST, on 2026-08-13. PRs 190, 201 and 210 created sixteen polities for territories that
FAOSTAT reports -- Aruba, the Holy See, Mayotte, the Caymans, Gibraltar, Curacao and the rest --
closing issues 185, 187 and 209. Every one of them stayed listed here as having no polity family,
because creating a polity does not touch this file, and `faostat_area_polity_map.csv` is GENERATED
from a registry that reads it. So all sixteen still resolved downstream to `ROW-1850-2025`, an
aggregate with no territory: the polities existed and the data could not reach them, which is
exactly the failure those three issues were filed about.

A consuming session found it, not this repo. That is the gap being closed.

TWO SIGNALS, both cheap and both zero-noise today:

  A. STALE CLAIM     an area listed here whose iso3 IS carried by a live polity — either in
                     `iso3_code` OR as the `polity_code` prefix (catching polities minted with
                     `iso3: NA`, which slipped past the `iso3_code`-only check for CCK and SJM).
                     The note is then false, and either a map row is missing or the note needs
                     correcting.
  B. LISTED BOTH WAYS an area listed here that ALSO appears in the published map. One file says it
                     could not be routed and the other says where it routes; a consumer reading
                     either alone gets a different answer.

Signal A is the one that fires on the real defect. Signal B is stricter and catches the half-done
fix -- adding the map row while forgetting to remove the row here.

NOT BASELINED, and that is deliberate. Both counts are zero, so a baseline would only be a place
for the next occurrence to hide. The twelve areas that remain listed genuinely have no polity:
British Indian Ocean Territory, Antarctica, Bouvet, Canton and Enderbury, Heard and McDonald,
the Pacific atolls the US administers, the Neutral Zone, and the two accounting residuals `UXY`
"Unspecified" and `OXY` "Others (adjustment)" which are not territories and should never get one.

Usage:
  python3 scripts/validate_registry_unmapped.py
"""
from __future__ import annotations

import csv
import os
import sys

from _common import DEAD_STATUS

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UNMAPPED = os.path.join(REPO, "pipelines/faostat-era-matching/state/registry_unmapped.csv")
MAP = os.path.join(REPO, "data/final/faostat_area_polity_map.csv")
DB = os.path.join(REPO, "data/final/polities_database.csv")


def live_by_key() -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    """Return (iso3 -> live polity codes, polity_code prefix -> live polity codes).

    Dead rows are excluded because a retired polity is not something an area can be routed to, so
    an area whose only same-iso3 polity is superseded really does have nowhere to go. Checking both
    `iso3_code` and the `polity_code` prefix prevents a live polity minted with `iso3: NA` (as
    CCK-1857-2025 and SJM-1930-2025 were) from silently bypassing this gate.
    """
    by_iso: dict[str, list[str]] = {}
    by_prefix: dict[str, list[str]] = {}
    with open(DB, encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if (r.get("wiki_status") or "").strip() in DEAD_STATUS:
                continue
            code = (r.get("polity_code") or "").strip()
            if not code:
                continue
            iso = (r.get("iso3_code") or "").strip().upper()
            if iso and iso not in ("NA", "NAN"):
                by_iso.setdefault(iso, []).append(code)
            prefix = code.split("-", 1)[0].strip().upper()
            if prefix:
                by_prefix.setdefault(prefix, []).append(code)
    return by_iso, by_prefix


def main() -> int:
    for path in (UNMAPPED, MAP, DB):
        if not os.path.exists(path):
            print(f"SKIP: {os.path.relpath(path, REPO)} missing")
            return 0

    with open(UNMAPPED, encoding="utf-8") as fh:
        unmapped = list(csv.DictReader(fh))
    with open(MAP, encoding="utf-8") as fh:
        mapped = {(r.get("area_code") or "").strip() for r in csv.DictReader(fh)}
    by_iso, by_prefix = live_by_key()

    stale, both = [], []
    for u in unmapped:
        area = (u.get("area_code") or "").strip()
        iso = (u.get("iso3") or "").strip().upper()
        if iso and iso not in ("NA", "NAN"):
            matched_codes = sorted(set(by_iso.get(iso, ())) | set(by_prefix.get(iso, ())))
            if matched_codes:
                via = []
                if iso in by_iso:
                    via.append("iso3_code")
                if iso in by_prefix:
                    via.append("polity_code prefix")
                stale.append((
                    area,
                    iso,
                    (u.get("source_label") or "").strip(),
                    matched_codes,
                    " and ".join(via),
                ))
        if area and area in mapped:
            both.append((area, (u.get("source_label") or "").strip()))

    print(f"registry areas listed as having no polity: {len(unmapped)}")
    print(f"published map covers:                      {len(mapped)} areas")
    print(f"A. listed here but their iso3/prefix HAS a live polity: {len(stale)}")
    print(f"B. listed here AND present in the published map:        {len(both)}")

    problems = []
    for area, iso, name, codes, via in sorted(stale, key=lambda t: int(t[0]) if t[0].isdigit() else 0):
        problems.append(
            f"area {area} ({name}) is listed as having no polity family, but {iso} matches "
            f"{', '.join(codes)} via {via}. Creating a polity does not update this file, and the "
            f"FAOSTAT map is generated from a registry that reads it — so this area still resolves "
            f"to ROW-1850-2025. Add its map row and remove it from here"
        )
    for area, name in sorted(both, key=lambda t: int(t[0]) if t[0].isdigit() else 0):
        problems.append(
            f"area {area} ({name}) is in BOTH registry_unmapped.csv and the published map — one "
            f"file says it could not be routed and the other says where it routes. Remove it here"
        )

    if problems:
        print(f"\nFAIL: {len(problems)} inconsistent claim(s)\n")
        for p in problems:
            print(f"  {p}")
        return 1

    print("\nPASS: every area listed as unmapped really has no live polity to map it to")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
