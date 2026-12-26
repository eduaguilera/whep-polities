#!/usr/bin/env python3
"""Pin the column names of every published and intermediate table.

WHY THIS EXISTS. Seven tables in this repository describe the same few things, and they
used to disagree on what to call them. Issue 95 unified the INTERNAL ones; what is left
is what could not be renamed without breaking a consumer:

    the label        polity_name / source_label / country   (was: + original_name,
                                                                    label, area_name)
    the row count    observed_rows / rows_observed          (was: + rows, n_rows)
    the ISO3 code    iso3_code / iso3 / iso3c
    the polity code  polity_code                            (was: + target_polity_code)

`observed_rows` and `rows_observed` are still TRANSPOSITIONS of each other, in two files
that are routinely read together -- but both spellings now live in `data/final/`, which
is a published contract the WHEP R package reads by name, so unifying them needs a
deprecation period rather than a rename (issue 95, option 2; still open). Every
pipeline-internal table now says `source_label`, `observed_rows`, `polity_code`.

`iso3` and `iso3_code` differ by a suffix, same reason: both are published.

The consolidated layer B parquet still has a column literally named `polity_code` that
holds lowercase ISO codes (`fra`, `deu`), because that file is built outside this
repository. It is no longer a live trap HERE: extdata.load_layer_b renames it to
`iso3_lower` on the way in and raises if it ever starts holding real codes. The
parquet's own header is unchanged, so anyone reading it directly still meets the
original name -- which is why it stays documented in EXTERNAL below.

That the rename actually happens at every read is now checked rather than asserted, by
`validate_layer_b_column_guard.py`: it scans for layer-B reads and fails one that keeps the
name. Writing it found that the loader-side guard was inert for two of its three callers
(they passed no `polity_codes`, so the "has it started holding real codes?" check compared
against an empty set) and that the R reader renamed nothing at all.

That is not hypothetical. Four analyses in one session read a wrong column name and got
an answer rather than an error: `year_start` for `year_min` returned an empty result read
as "no problems found"; a join on layer B's `polity_code` returned zero for every row and
was nearly published as evidence of absence; `iso3` for `iso3_code` raised KeyError only
because it was reached at all. A misspelled column in a CSV read is not an error, it is
a `None`, and `None` propagates quietly.

WHAT THIS GATE DOES. It asserts the exact column list of each table. A rename shows up
here, at the contract, instead of as a silently empty analysis downstream. It is a
CONTRACT check, not a quality check: it says nothing about the values.

WHAT IT DELIBERATELY DOES NOT DO. It does not require the names to be consistent. The
remaining inconsistencies are all in PUBLISHED files, where unifying them would break the
WHEP R package, which reads them by name. Pinning them means the inconsistency is written
down in one place and cannot quietly grow another spelling. The published half of the
rename (issue 95, option 2) is still open.

The consolidated layer B parquet is NOT gated: it lives outside the repo
(~/Nextcloud/whep/layer_b/), so CI cannot see it. Its schema is documented here instead,
in the EXTERNAL block, because its `polity_code` column is the most misleading name in
the whole set.

Usage:
  python3 scripts/validate_schema_contract.py
"""
import contextlib
import csv
import json
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Exact column lists, in order. Order is pinned too: consumers that read by position
# (R's read.csv with col.names, awk one-liners in this repo's own docs) break on a
# reorder just as surely as on a rename.
CSV_CONTRACT = {
    "data/final/polities_database.csv": [
        "polity_code", "polity_name", "start_year", "end_year", "polity_type",
        "iso3_code", "cow_code", "continent", "wiki_status", "last_ingest",
        "polygon_source", "polygon_feature_id", "polygon_feature_year",
        "polygon_status", "polygon_area_km2", "predecessor", "successor",
        # Appended (not inserted beside polygon_feature_year) by issue 100 so no
        # position-reading consumer shifts. Load-bearing where set: find_feature
        # narrows a source's candidate steps by DAY, which is the only way to pin a
        # binding whose year is shared by three or more steps.
        "polygon_feature_date",
        # Appended by issue 600 (schema version 2) and clarified in schema version 3 (WP-P6b):
        # `polygon_area_km2` is deterministically computed from the GeoPackage geometry on WGS84
        # with `polygon_area_source = "geodesic_wgs84"`, and independent stated areas live
        # strictly in `stated_area_km2`. Appended so no position-reading consumer shifts.
        "polygon_area_source", "stated_area_km2",
    ],
    "data/final/label_alias_map.csv": [
        "source_label", "source", "year_start", "year_end", "polity_code",
        "common_name", "confidence", "observed_rows",
        # Appended 2026-09-22. EMPTY means the source observed this territory in these years.
        # `back_cast` means it reports them FOR this territory while projecting a later boundary
        # backwards, so the values are a reconstruction: the routing verdict schema has always
        # specified that such data routes to the polity while the polity's own span still begins
        # when the territory did, and nothing in this vocabulary could say so -- 377,822 panel
        # rows resolved to no polity at all. Readers updated with it: validate_aliases.py, whose
        # before-target check must not fire on a range that begins before its target BY DESIGN.
        "disposition",
        # Appended 2026-09-25: an optional scope, BLANK = ANY, limiting a rule to rows whose panel
        # `indicator` equals it (the unit/indicator convention source_label_item_corrections.csv
        # took in #700). A KEY column: a consumer ignoring it would see two rules for one label and
        # years and pick one by file order. Readers updated with it: validate_aliases.py (collision
        # and vocabulary), validate_alias_chain_overlaps.py (chains keyed on it), matchlib (skips
        # scoped rules; layer B carries no panel indicator), derive_aliases.py (coverage).
        "indicator",
    ],
    "data/final/faostat_area_polity_map.csv": [
        "area_code", "year_start", "year_end", "polity_code", "source_label",
        "iso3", "match_route", "confidence", "rows_observed",
    ],
    "data/final/iso3_successor_map.csv": [
        "modern_iso3", "year", "polity_code", "polity_iso3", "polity_name",
        "hop_depth",
    ],
    "data/final/polity_containment.csv": [
        "member_code", "container_code", "start_year", "end_year", "basis",
    ],
    # Added with the table itself (issue 103). `row_order` is load-bearing and easy to
    # mistake for decoration: the defect the binding gate detects is that find_feature
    # returns the FIRST match, so reproducing its choice needs the source's own ordering.
    "data/final/polygon_feature_index.csv": [
        "source", "feature_id", "row_order", "start_year", "end_year", "area_km2",
        # `start_date`/`end_date` appended by issue 100: the full-date span of each
        # candidate, so a `polygon_feature_date` can be verified to fall inside
        # exactly one of them in CI, where data/geodata/** is absent.
        "start_date", "end_date",
    ],
    # Added with the table itself (issue 166). `source` is the STATISTICAL source (iia, fao),
    # not a polygon source -- the same word means the other thing one row above, which is
    # exactly the kind of transposition this gate exists to pin down.
    "data/final/source_stated_area_basis.csv": [
        "polity_code", "polity_name", "source", "stated_area_km2", "statements", "editions",
        "source_labels", "polygon_area_km2", "ratio_polygon_over_stated", "basis_flag", "note",
    ],
    # Added with the table itself (issue 14). Pinned because the whole point of the file is
    # that an AGGREGATION reads it: a consumer excluding entrepôt rows joins on
    # `source`/`label_pattern`/`item_pattern`, and a rename of any of the three makes the
    # anti-join match nothing and silently restore the double count it was added to remove.
    # Added with the table itself (2026-10-02). Pinned because a consumer APPLIES it to data
    # keyed on codes from before a rename: a renamed `old_code`/`new_code` column makes that
    # lookup translate nothing, and the stale codes then match no polity at all.
    "data/final/polity_code_renames.csv": [
        "old_code", "new_code", "renamed_on", "change_ref", "rule_applied", "iso3166_2", "reason",
    ],
    "data/final/source_flow_flags.csv": [
        "source", "label_pattern", "item_pattern", "flow_type", "polity_code",
        "origin_iso3", "wiki_page", "verified",
    ],
    # Added with the table itself (issue 675). Pinned because a consumer APPLIES it: it
    # relabels rows keyed on `source`/`source_label`/`item`/`year_start`/`year_end` before
    # resolving them, and a rename of any key column makes that filter match nothing and
    # silently put Natal's sugar back on the Cape. `polity_code` is where the relabel lands.
    # `unit` and `indicator` added 2026-09-25 (issue 688): optional scope columns, BLANK = ANY, that
    # a consumer must ALSO match on -- a consumer ignoring them applies a unit-scoped rule to every
    # unit (Mitchell's South-only Vietnam AREA onto the North+South aggregate), so they are key
    # columns and are pinned like the others.
    "data/final/source_label_item_corrections.csv": [
        "source", "source_label", "item", "year_start", "year_end", "unit", "indicator",
        "correct_label", "polity_code", "observed_rows", "issue", "evidence",
    ],
    # Added with the table itself (issue 416). Pinned because a consumer APPLIES it: it divides
    # the rows keyed on `source`/`item`/`unit`/`year_start`/`year_end` (minus `exempt_labels`) by
    # `divisor`, and a renamed key column makes that filter match nothing and silently publish the
    # 1934-1945 iia tobacco block at 100x again.
    # `labels` and `volume` appended by issue 424 (single-cell rules); a consumer must also honour
    # `labels`, or it would scale every label's 1933 cell of the item by ten.
    "data/final/source_value_scale_corrections.csv": [
        "source", "item", "unit", "year_start", "year_end", "divisor", "exempt_labels",
        "observed_rows", "issue", "evidence", "labels", "volume",
    ],
    # Added with the table itself (issue 375). Pinned because a consumer APPLIES it: it drops the
    # rows keyed on `source`/`item`/`unit`, and a renamed key column makes that filter match nothing
    # and silently publish iia spelt-and-meslin as wheat again.
    "data/final/source_item_withholds.csv": [
        "source", "item", "unit", "observed_rows", "issue", "evidence",
    ],
    # Added with the table itself (issue 414). Pinned because a consumer APPLIES it: it withholds
    # the rows keyed on `source`/`source_label`/`item`/`unit`/`year`, and a renamed key column makes
    # that filter match nothing and silently publish the false zeros again.
    "data/final/source_value_null_corrections.csv": [
        "source", "source_label", "item", "unit", "year", "printed_value", "evidence_rule",
        "printed_glyph", "evidence_ref", "observed_rows", "issue", "evidence",
    ],
    # Renamed by issue 95: `original_name` -> `source_label`, `target_polity_code` ->
    # `polity_code`, `rows` -> `observed_rows`. These are pipeline-internal registries,
    # not a published contract, so they could be unified now; `data/final/` could not.
    # Added with the table's consumers (issue 446). Pinned because 17_constant_runs.py,
    # 26_edition_conflicts.py and the matcher JOIN it on (source, unit, era) and read `verdict`; a
    # renamed key makes the join match nothing and every value read as having no recorded grid.
    "pipelines/polity-autoimprove/state/source_value_precision.csv": [
        "source", "unit", "era", "n_nonzero", "share_grid_1000", "share_grid_100",
        "share_subunit", "verdict",
    ],
    "pipelines/polity-autoimprove/state/applied_aliases.csv": [
        "source_label", "source", "year_start", "year_end", "common_name",
        "polity_code", "confidence", "basis", "observed_rows",
        # Appended 2026-09-22; see the note on label_alias_map.csv, which this table feeds.
        "disposition",
        # Appended 2026-09-25, likewise (the indicator scope). Rows written before it have no
        # trailing field, which csv.DictReader reads as None and every reader treats as blank.
        "indicator",
    ],
    "pipelines/faostat-era-matching/state/faostat_aliases.csv": [
        "source_label", "source", "year_start", "year_end", "common_name",
        "polity_code", "confidence", "basis", "observed_rows", "area_code",
        "iso3", "match_route", "match_status",
    ],
    # The other four faostat-era-matching state files, pinned by issue 95 along with the
    # rename that gave them these names (`area_name` -> `source_label`, `n_rows` ->
    # `observed_rows`). Pinned because they are written by match.R, which cannot run in
    # CI (it needs the WHEP pins cache), and read by 01_match_and_findings.py and two
    # gates, which can -- so a rename on one side would otherwise surface as an empty
    # findings queue rather than as an error.
    "pipelines/faostat-era-matching/state/ambiguous.csv": [
        "source_label", "source", "year_start", "year_end", "common_name",
        "polity_code", "confidence", "basis", "observed_rows", "area_code",
        "iso3", "match_route", "match_status", "note",
    ],
    "pipelines/faostat-era-matching/state/unmatched.csv": [
        "area_code", "source_label", "iso3", "year_start", "year_end", "note",
        "observed_rows", "pins",
    ],
    "pipelines/faostat-era-matching/state/aggregates.csv": [
        "area_code", "source_label", "year_first", "year_last", "observed_rows",
        "pins", "iso3",
    ],
    "pipelines/faostat-era-matching/state/registry_unmapped.csv": [
        "area_code", "source_label", "iso3", "note",
    ],
}

# Top-level keys of the published manifest, the consumer contract the WHEP R package
# reads through WHEP_POLITIES_MANIFEST.
MANIFEST_KEYS = [
    "_comment", "claims_polygon_status", "counts", "dead_polity_codes",
    "dead_status", "faostat_area_map", "faostat_unmapped_areas",
    "identity_fields", "identity_sha256", "iso3_successor_map", "label_alias_map",
    "label_item_corrections", "live_polity_codes", "local_iso3_codes", "local_iso3_why",
    "polity_code_renames", "polities_schema", "polygon_gap_polity_codes", "source", "source_flow_flags",
    "stated_area_basis", "territory_families", "territory_families_why", "value_precision",
]
# `polities_schema` added 2026-10-07 (issue 600): the explicit VERSION of the polities table's schema, its
# column list, the GeoPackage-only fields and what each area column means. Pinned against
# POLITIES_SCHEMA_VERSION below so the version cannot stay put while the columns move.
# `value_precision` added 2026-10-07 (issue 446): the fingerprint of
# pipelines/polity-autoimprove/state/source_value_precision.csv, the per-(source, unit, era) reporting
# grids behind the harmonized `value_grid` / `source_grid_verdict` columns.
# `polity_code_renames` added 2026-10-02: the fingerprint of data/final/polity_code_renames.csv,
# old -> new for the 304 subnational codes recoded to ISO 3166-2 subunit parts. A consumer
# holding data keyed on an old code finds the new one only through this table.
# `label_item_corrections` added 2026-09-24 (issue 675): the fingerprint of
# data/final/source_label_item_corrections.csv, the rows a source files under the wrong
# territory's label for one item. A consumer resolving labels itself must apply it first.
# `stated_area_basis` added 2026-08-14 (issue 166): the shape of
# data/final/source_stated_area_basis.csv, which says per (polity, source) which territory the
# source's own numbers were collected over. Named here so a consumer reading the manifest can
# find the file at all -- the same reason iso3_successor_map was added.
# `source_flow_flags` added 2026-08-14 (issue 14): the fingerprint of the non-production
# flow table. Listed for the same reason as iso3_successor_map — a published table the
# manifest does not name is one a consumer reading the manifest cannot find.
# `iso3_successor_map`, `territory_families` and `territory_families_why` added 2026-08-13
# (issue 82). The successor-map CSV was published on 2026-08-06 and was the only published
# table the manifest did not name, so a consumer reading the manifest to find out what
# exists could not find the one file that says which families cover one territory.

# The schema version the manifest must declare, and the GeoPackage fields beyond the CSV columns.
# Changing CSV_CONTRACT["data/final/polities_database.csv"] without bumping this fails the gate below,
# and so does bumping it without changing the columns (issue 600).
POLITIES_SCHEMA_VERSION = 3
POLITIES_CSV_COLUMNS_AT_VERSION = {1: 18, 2: 20, 3: 20}
GPKG_EXTRA_FIELDS = ["computed_polygon_area_km2"]

# Not gated -- outside the repo, so CI cannot read it. Documented because its
# `polity_code` column is the trap that cost the most.
EXTERNAL = {
    # GITIGNORED, so CI cannot see it -- a local pipeline diagnostic, not a committed
    # artefact. Pinning it here failed CI on the very commit that added this gate:
    # verified locally, where the file exists, and pushed. That is the same mistake this
    # gate exists to prevent, one level up -- an assumption about a file that holds on
    # one machine and not in CI.
    #
    # Documented rather than dropped, because `year_min` is still not `year_start` and
    # that is one of the four silent wrong answers in the docstring above.
    "pipelines/polity-autoimprove/state/match_confidence.csv": [
        "source_label",   # <- was `label` until issue 95
        "source",
        "polity_code",
        "year_min",       # <- STILL NOT `year_start`, DELIBERATELY: this is the span the
        "year_max",       #    data was OBSERVED over, not the span a rule routes. Reading
                          #    year_start here returns None for every row, and an empty
                          #    result that looks clean. See 03_confidence.py.
        "observed_rows",  # <- was `n_rows` until issue 95
        "method", "iso_ok", "name_ok", "confidence_class", "risk_flags",
    ],
    "~/Nextcloud/whep/layer_b/consolidated_layer_b.parquet": [
        "source", "source_detail", "continent",
        "country",       # <- THE LABEL. Not `source_label`.
        "item", "item_code", "indicator", "year", "period", "value", "unit",
        "iso3c",         # <- not `iso3`, not `iso3_code`
        "polity_code",   # <- HOLDS LOWERCASE ISO CODES ("fra"), NOT POLITY CODES.
                         #    Joining this to polities_database.polity_code matches
                         #    NOTHING and returns zero counts, not an error. Measured
                         #    2026-08-13: 166 distinct values, 0 of them a real polity
                         #    code. Re-measured 2026-08-17, unchanged: 192,670 rows,
                         #    165,581 non-null, 166 distinct, 99.37% exactly lower(iso3c),
                         #    0 real polity codes. This repo's readers never see the name --
                         #    extdata.load_layer_b renames it to `iso3_lower` (issue 95),
                         #    and validate_layer_b_column_guard.py checks that every reader
                         #    does, including the R one.
        "is_aggregate",
    ],
}


def main() -> int:
    problems = []
    checked = 0

    # Every gated path must be COMMITTED, or this gate passes locally and fails in CI --
    # exactly how it failed on the commit that introduced it. Checked here so the mistake
    # cannot be made twice. Skipped silently when git is unavailable, rather than turning
    # a missing binary into a false alarm.
    try:
        import subprocess
        tracked = set(subprocess.run(
            ["git", "-C", REPO, "ls-files"],
            capture_output=True, text=True, timeout=60, check=True,
        ).stdout.splitlines())
        untracked = [rel for rel in CSV_CONTRACT if rel not in tracked]
        if untracked:
            problems.append(
                "pinned but NOT COMMITTED, so CI cannot read them: "
                + str(untracked)
                + " -- move them to EXTERNAL instead of gating them"
            )
    except Exception:
        pass

    for rel, expected in CSV_CONTRACT.items():
        path = os.path.join(REPO, rel)
        if not os.path.exists(path):
            problems.append(f"{rel}: missing")
            continue
        with open(path, newline="", encoding="utf-8") as fh:
            actual = next(csv.reader(fh), [])
        checked += 1
        if actual != expected:
            missing = [c for c in expected if c not in actual]
            added = [c for c in actual if c not in expected]
            if missing or added:
                problems.append(
                    f"{rel}: columns changed"
                    + (f"; GONE: {missing}" if missing else "")
                    + (f"; NEW: {added}" if added else "")
                )
            else:
                problems.append(f"{rel}: columns REORDERED\n"
                                f"      expected {expected}\n"
                                f"      actual   {actual}")

    mpath = os.path.join(REPO, "data/final/polities_manifest.json")
    cols = CSV_CONTRACT["data/final/polities_database.csv"]
    man = None
    if not os.path.exists(mpath):
        problems.append("data/final/polities_manifest.json: missing")
    else:
        try:
            with open(mpath, encoding="utf-8") as fh:
                loaded = json.load(fh)
        except Exception as exc:
            problems.append(f"data/final/polities_manifest.json: unreadable ({exc})")
        else:
            if not isinstance(loaded, dict):
                problems.append(
                    "data/final/polities_manifest.json: expected a JSON object, got "
                    f"{type(loaded).__name__}"
                )
            else:
                man = loaded
                keys = sorted(man.keys())
                checked += 1
                if keys != sorted(MANIFEST_KEYS):
                    missing = [k for k in MANIFEST_KEYS if k not in keys]
                    added = [k for k in keys if k not in MANIFEST_KEYS]
                    problems.append(
                        "polities_manifest.json: top-level keys changed"
                        + (f"; GONE: {missing}" if missing else "")
                        + (f"; NEW: {added}" if added else "")
                    )

    # The explicit schema version (issue 600) and the GeoPackage's field list.
    if man is not None:
        sch = man.get("polities_schema")
        checked += 1
        if not isinstance(sch, dict):
            problems.append("polities_manifest.json: `polities_schema` missing")
        else:
            if sch.get("version") != POLITIES_SCHEMA_VERSION:
                problems.append(
                    f"polities_manifest.json: polities_schema.version is {sch.get('version')!r}, "
                    f"this gate pins {POLITIES_SCHEMA_VERSION} -- bump both together")
            if sch.get("csv_columns") != cols:
                problems.append(
                    "polities_manifest.json: polities_schema.csv_columns differs from the "
                    "pinned column list -- regenerate with scripts/write_manifest.py")
            if sch.get("gpkg_extra_fields") != GPKG_EXTRA_FIELDS:
                problems.append(
                    "polities_manifest.json: polities_schema.gpkg_extra_fields differs "
                    f"from {GPKG_EXTRA_FIELDS}")
    if POLITIES_CSV_COLUMNS_AT_VERSION.get(POLITIES_SCHEMA_VERSION) != len(cols):
        problems.append(
            f"polities_database.csv pins {len(cols)} columns but schema version "
            f"{POLITIES_SCHEMA_VERSION} is recorded with "
            f"{POLITIES_CSV_COLUMNS_AT_VERSION.get(POLITIES_SCHEMA_VERSION)} -- the columns moved "
            f"without a version bump (or the reverse)")
    gp = os.path.join(REPO, "data/final/polities_database.gpkg")
    if not os.path.exists(gp):
        problems.append("data/final/polities_database.gpkg: missing")
    else:
        import sqlite3
        checked += 1
        try:
            with contextlib.closing(sqlite3.connect(f"file:{gp}?mode=ro", uri=True)) as con:
                row = con.execute(
                    "select table_name from gpkg_contents where data_type='features'"
                ).fetchone()
                if row is None:
                    problems.append(
                        "data/final/polities_database.gpkg: no features layer in gpkg_contents"
                    )
                else:
                    tbl = row[0]
                    gcols = [r[1] for r in con.execute(f'pragma table_info("{tbl}")')
                             if r[1] not in ("fid", "geom", "geometry")]
                    want = cols + GPKG_EXTRA_FIELDS
                    if gcols != want:
                        missing = [c for c in want if c not in gcols]
                        added = [c for c in gcols if c not in want]
                        if missing or added:
                            problems.append(
                                "data/final/polities_database.gpkg: attribute fields differ from "
                                f"the CSV contract plus {GPKG_EXTRA_FIELDS}; GONE: {missing}; "
                                f"NEW: {added}"
                            )
                        else:
                            problems.append(
                                "data/final/polities_database.gpkg: attribute fields REORDERED\n"
                                f"      expected {want}\n"
                                f"      actual   {gcols}"
                            )
        except Exception as exc:
            problems.append(f"data/final/polities_database.gpkg: unreadable ({exc})")

    print(f"tables with a pinned column list: {checked}")
    print(f"external tables documented but not gated: {len(EXTERNAL)}")

    if problems:
        print(f"\nFAIL: {len(problems)} contract change(s)\n")
        for p in problems:
            print(f"  {p}")
        print("\n  A renamed column is not an error at the read site -- csv.DictReader\n"
              "  returns None for a name that is not there, and None propagates into an\n"
              "  empty result that reads as 'nothing found'. If the rename is intended,\n"
              "  update the contract above AND every reader; the point of this gate is\n"
              "  that the second half cannot be forgotten.")
        return 1

    print("\nPASS: every table's columns match the pinned contract")
    return 0


if __name__ == "__main__":
    sys.exit(main())
