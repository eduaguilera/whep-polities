#!/usr/bin/env python3
"""Publish a manifest of the polities database for downstream consumers.

Why: the WHEP R package embeds a copy of this database (`data/polities.rda`,
built by its `data-raw/table_mappings.R`). That copy silently drifted to **603
rows against 740 here** — 144 polities missing, 7 that no longer existed, and
**24 that were retired or superseded**, so real FAOSTAT area codes were being
routed to withdrawn rows. Nothing detected it because checking meant comparing
whole tables across two repositories.

A manifest makes the check cheap and unambiguous: a consumer compares one small
JSON file — row count, a content hash, and the set of live polity codes — and
knows immediately whether its copy is current. It also states which rows are
**not for routing**, so a consumer cannot repeat the dead-polity mistake by
omission.

The hash covers only the fields a consumer resolves against (code, name, span,
type, iso3, cow, status), NOT polygon geometry or areas: a re-measured polygon
should not invalidate every downstream copy, whereas a changed date or status
must.

Usage:
  python3 scripts/write_manifest.py [--check]

`--check` verifies the committed manifest matches the database without writing,
exiting 1 on drift, for CI.
"""
import argparse, csv, hashlib, io, json, math, os, sys

from _common import CLAIMS_POLYGON, DEAD_STATUS, REPO, atomic_write_text, load_baseline

CSV_PATH = os.path.join(REPO, "data/final/polities_database.csv")
MANIFEST = os.path.join(REPO, "data/final/polities_manifest.json")

# Fields a consumer resolves against. Deliberately excludes polygon_* — a
# re-measured area must not invalidate every downstream copy.
# Duplicated from pipelines/faostat-era-matching/match.R, which acts on them. Kept in step by
# scripts/validate_constants.py — the same treatment DEAD_STATUS gets, and for the same reason: a
# constant that lives in two places will drift unless something compares them.
FAOSTAT_GROUP_CODE_MIN = 5000
FAOSTAT_AGGREGATE_CODES = (351,)

# FAOSTAT AGGREGATES that sit BELOW group_code_min. The >= 5000 rule covers the main
# regional groups (World 5000, the continents, the income bands) but is not exhaustive:
# several domains carry aggregates in the country range.
#
#   261  European Union (12) (excluding intra-trade)
#   265  China (excluding intra-trade)
#   266  European Union (15) (excluding intra-trade)
#   268  European Union (25) (excluding intra-trade)
#   269  European Union (27) (excluding Croatia) (excluding intra-trade)
#   420  Sub-Saharan Africa
#
# Two kinds, deliberately in one list because a consumer treats them identically: 420 is
# a regional group, and the five "(excluding intra-trade)" codes are multi-territory
# trade totals. Neither is a territory.
#
# Found by running real consumer builds, one code at a time -- 420 in a production build
# from faostat-emissions-livestock, 265 in a CBS build from faostat-trade-totals -- and
# then enumerated properly by sweeping every readable pin for unmapped codes below the
# threshold, which found exactly these six across nine pins. Discovering them one per
# smoke run would have taken as many runs as there are codes.
#
# Published separately from deliberate_area_codes because the two are different facts.
# 351 China is a deliberate NON-MAPPING: it is reported alongside its own components and
# routing it anywhere would double-count. 420 is simply a regional group whose code
# happens to be low. A consumer should report the first as a decision and the second as
# a group, and it cannot tell them apart from the numbers alone.
FAOSTAT_SUBTHRESHOLD_GROUP_CODES = (261, 265, 266, 268, 269, 420)

IDENTITY_FIELDS = ("polity_code", "polity_name", "start_year", "end_year",
                   "polity_type", "iso3_code", "cow_code", "wiki_status")

# The FAOSTAT area -> polity map published alongside this manifest, fingerprinted
# so a consumer can pin both with one comparison. Only the digest and shape are
# recorded, not the mapping itself: the map is 281 rows and belongs in its own
# file, while what a consumer needs from the manifest is whether the copy it
# holds is the current one.
REPORTING_ERA_FIRST_YEAR = 1961

POLITIES_SCHEMA_VERSION = 3


class _ManifestInputError(Exception):
    def __init__(self, message: str, exit_code: int = 2):
        super().__init__(message)
        self.exit_code = exit_code


# The local (non-ISO) iso3_code values, read from the gate's baseline rather than restated.
# scripts/validate_local_iso_codes.py already owns and CI-gates that list; a second copy here
# would be a second thing to drift. Missing baseline -> empty field rather than a wrong one.
def _local_iso3_codes(repo: str = REPO):
    path = os.path.join(repo, "scripts/validate_local_iso_codes_baseline.txt")
    if not os.path.exists(path):
        return []
    out = set()
    with open(path, encoding="utf-8-sig") as fh:
        for line in fh:
            code, _, comment = line.partition("#")
            code = code.strip()
            if code and "local" in comment:
                out.add(code)
    return sorted(out)


LOCAL_ISO3_CODES = _local_iso3_codes()


def _read_csv_with_sha256(path: str):
    """Read a CSV file once as raw bytes, returning (sha256_hex, fieldnames, rows)."""
    with open(path, "rb") as fh:
        raw = fh.read()
    digest = hashlib.sha256(raw).hexdigest()
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8"), newline=""))
    return digest, reader.fieldnames, list(reader)


def _cell(row: dict, key: str) -> str:
    val = row.get(key)
    return "" if val is None else val


def area_map_coverage(map_rows):
    """The map's declared era, measured from the map itself, plus the rule for years outside it.

    Every number here is derived, never typed: a scope statement that is maintained by hand goes
    stale the first time the matcher moves, and a stale scope is worse than none because a consumer
    trusts it. `scripts/validate_map_era_scope.py` asserts the map keeps obeying it.
    """
    def year(row, field):
        raw = row.get(field)
        if raw is None or isinstance(raw, bool):
            return None
        try:
            val = float(raw)
        except (TypeError, ValueError):
            return None
        if not math.isfinite(val):
            return None
        return int(val)

    anchors = {}
    starts = []
    ends = []
    covers_1961 = set()
    pre_reporting_rows = 0
    for r in map_rows:
        ys = year(r, "year_start")
        ye = year(r, "year_end")
        if ys is not None:
            starts.append(ys)
            if ys < REPORTING_ERA_FIRST_YEAR:
                pre_reporting_rows += 1
        if ye is not None:
            ends.append(ye)
        area = _cell(r, "area_code").strip()
        if not area:
            continue
        if ys is not None:
            anchors[area] = min(anchors.get(area, ys), ys)
        if ys is not None and ye is not None and ys <= REPORTING_ERA_FIRST_YEAR <= ye:
            covers_1961.add(area)
    return {
        "reporting_era_first_year": REPORTING_ERA_FIRST_YEAR,
        "earliest_year_start": min(starts) if starts else None,
        "latest_year_end": max(ends) if ends else None,
        "pre_reporting_era": "out-of-scope",
        "areas_with_a_row_covering_the_era_start": len(covers_1961),
        "areas_first_covered_after_the_era_start": sum(
            1 for y in anchors.values() if y > REPORTING_ERA_FIRST_YEAR
        ),
        "pre_reporting_rows": pre_reporting_rows,
        "pre_reporting_rows_are": (
            "no-data registry areas only (rows_observed = 0), whose span comes from the polity's "
            "own period because the area has no observed FAOSTAT years at all"
        ),
        "pre_coverage_rule": (
            "For a year before an area's earliest row, this map states nothing. Do NOT infer a "
            "polity by matching the area's ISO3 as a prefix of a polity code: the stems differ "
            "across a colonial handover (TUR before 1913 is OTT, PAK before 1947 is IND), so a "
            "prefix rule cannot reach the right answer and reaches a wrong one silently. A "
            "back-cast value (grown from the reporting-era anchor by a present-day-ISO3 land "
            "series) should carry that area's ANCHOR row -- its earliest, which is unique per "
            "area -- and be labelled a reconstruction on that polity's boundary, not an "
            "observation of it in that year. A value that is a genuine pre-1961 OBSERVATION "
            "belongs on the other key: resolve its source label through label_alias_map.csv, "
            "which names real historical polities (Abyssinia 1800-1889 -> ETH-1800-1889)."
        ),
        "why": (
            "The map is built from what FAOSTAT reports, and FAOSTAT begins in 1961. Stating a "
            "pre-1961 polity per area_code is not merely unsupported but undefined for a third of "
            "the file: the areas first covered after the era's start have no anchor at 1961 to "
            "extend backwards (Armenia 1992, Czechia 1993, Palau 2000, South Sudan 2012), and a "
            "back-cast built on modern borders is not an observation of whoever held that ground."
        ),
    }


def build_manifest(repo: str = REPO):
    """Build the manifest dictionary and summary stats from files under `repo`."""
    csv_path = os.path.join(repo, "data/final/polities_database.csv")
    if not os.path.exists(csv_path):
        raise _ManifestInputError(
            f"FAIL: {csv_path} missing; run scripts/build_database.py first",
            exit_code=2,
        )
    with open(csv_path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        csv_header = list(reader.fieldnames) if reader.fieldnames else None
        rows = list(reader)
    if not csv_header:
        raise _ManifestInputError(
            f"FAIL: {csv_path} is empty (no CSV header)", exit_code=2
        )
    if "polity_code" not in csv_header:
        raise _ManifestInputError(
            f"FAIL: {csv_path} is missing required column 'polity_code'", exit_code=2
        )

    seen_codes = set()
    dup_codes = set()
    for r in rows:
        code = _cell(r, "polity_code")
        if code in seen_codes:
            dup_codes.add(code)
        seen_codes.add(code)
    if dup_codes:
        raise _ManifestInputError(
            f"FAIL: duplicate polity_code(s) in {csv_path}: {sorted(dup_codes)[:10]}",
            exit_code=1,
        )

    live = [r for r in rows if _cell(r, "wiki_status").strip().lower() not in DEAD_STATUS]
    dead = [r for r in rows if _cell(r, "wiki_status").strip().lower() in DEAD_STATUS]

    # Polities whose status asserts a polygon the GeoPackage does not carry. Read
    # from the baseline the polygon validator maintains, which is the authoritative
    # record of the tracked backlog (see scripts/validate_polygons_baseline.txt and
    # issue #3), so the manifest cannot disagree with the gate.
    baseline_path = os.path.join(repo, "scripts/validate_polygons_baseline.txt")
    polygon_gaps = sorted(load_baseline(baseline_path))

    payload = [[_cell(r, f) for f in IDENTITY_FIELDS]
               for r in sorted(rows, key=lambda r: _cell(r, "polity_code"))]
    identity_hash = hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    area_map_path = os.path.join(repo, "data/final/faostat_area_polity_map.csv")
    area_map_info = None
    if os.path.exists(area_map_path):
        digest, _hdr, map_rows = _read_csv_with_sha256(area_map_path)
        area_map_info = {
            "path": "data/final/faostat_area_polity_map.csv",
            "sha256": digest,
            "mappings": len(map_rows),
            "areas": len({_cell(r, "area_code") for r in map_rows if _cell(r, "area_code")}),
            # WHERE THE MAP STOPS, and what a consumer should do past that point (issue 200).
            # It never said, so a consumer holding data for 1850 could not tell "no row because
            # out of scope" from "no row because the polity is missing", and manufactured 262
            # crosswalk rows by ISO3-PREFIX match instead -- a rule that cannot express
            # `TUR < 1913 -> OTT`, because the stems differ. Enforced by
            # scripts/validate_map_era_scope.py, which reads these very fields.
            "coverage": area_map_coverage(map_rows),
        }

    # The source-label -> polity alias map, fingerprinted the same way. A consumer
    # holding data labelled "Cape Verde" or "ZAR" resolves it through this rather than
    # building its own lookup — which is how the FAOSTAT mapping acquired a second
    # authority and misattributed 118 area-years.
    alias_map_path = os.path.join(repo, "data/final/label_alias_map.csv")
    alias_map_info = None
    if os.path.exists(alias_map_path):
        digest, _hdr, alias_rows = _read_csv_with_sha256(alias_map_path)
        alias_map_info = {
            "path": "data/final/label_alias_map.csv",
            "sha256": digest,
            "aliases": len(alias_rows),
            "labels": len({_cell(r, "source_label") for r in alias_rows}),
            "sources": sorted({_cell(r, "source") for r in alias_rows if _cell(r, "source")}),
            # Rows carrying the optional `indicator` scope (2026-09-25). Published so a consumer can
            # refuse a map it cannot read correctly: while this is 0 a reader that ignores the column
            # resolves exactly as before; once it is not, such a reader meets two rules for one label
            # and years and picks one by file order.
            "indicator_scoped_aliases": sum(
                1 for r in alias_rows if _cell(r, "indicator").strip()
            ),
            # How a row's label meets `source_label` (2026-10-02). Stated because the consumer must
            # build the same key, and for two years both sides dropped bracketed text, which put
            # `australia (excl victoria)` on all of Australia.
            "label_key_why": (
                "Compare a row's label with `source_label` on a folded key: lowercase, accents to "
                "ASCII, a leading 'the' dropped, every other non-alphanumeric character (brackets "
                "included) to a space, whitespace squashed (matchlib.label_key). BRACKETED TEXT IS "
                "KEPT: it is part of the territory the label names, so 'british india (excl burma)' "
                "and 'british india' are different labels and neither resolves by the other's rules. "
                "A consumer that also matches labels to polity NAMES may drop a polity name's own "
                "qualifier ('Santa Cruz (department of Bolivia)' answers to 'santa cruz'), but must "
                "not let a label that carries a qualifier fall back to a name without that qualifier."
            ),
            "indicator_scope_why": (
                "`indicator` is an optional scope on a rule, BLANK = ANY: a non-blank value limits the "
                "rule to rows whose panel `indicator` (area, production, yield, livestock_stock, "
                "landuse) equals it exactly -- the convention of source_label_item_corrections.csv's "
                "unit/indicator scope. It exists for a panel unit whose indicators are two "
                "territories under one id and name (CHL-LL: crops for Los Lagos + Los Rios, landuse "
                "and livestock for Los Lagos alone). A row's candidate rules are those matching "
                "label, source and year whose indicator is blank or equals the row's. Published "
                "rules never let a blank and a scoped rule, or two rules with one scope, claim the "
                "same label, source and year (validate_aliases.py), so at most one candidate remains "
                "and no precedence is needed. A consumer that cannot supply a row's indicator must "
                "treat a label/year that only scoped rules cover as unresolved, not pick one of them."
            ),
        }

    # The cross-family TERRITORY link, and the reason this block exists at all.
    #
    # iso3_code answers "which ISO code is this polity", never "which other families cover the same
    # ground". A consumer asking who held Czech territory in 1950 and matching on iso3_code finds
    # nothing: the Czech family carries CZE and Czechoslovakia carries CSK. Same for MNE against YUG
    # and MAR against MOR -- 57 of the codes are local, and wherever one sits beside its ISO
    # counterpart the two families are invisible to each other (issue 82).
    #
    # THE ANSWER WAS ALREADY DERIVED AND PUBLISHED, JUST NOT IN THE CONTRACT. iso3_successor_map.csv
    # (scripts/write_iso3_successor_map.py) walks the database's own predecessor/successor edges and
    # resolves (modern iso3, year) -> the polity that actually held the territory. It was the one
    # published table the manifest did not name, so a consumer reading the manifest to learn what
    # exists could not learn that the link exists.
    #
    # Two things are published here, and they are different facts:
    #   iso3_successor_map   path + digest + shape, like faostat_area_map and label_alias_map, so a
    #                        consumer pins all three with one comparison.
    #   territory_families   the FAMILY-level collapse of the depth-1 rows: which other family holds
    #                        a modern code's territory, and over which years. Depth 1 only, because
    #                        that is where the database ASSERTS the relation with an edge; depth 2+
    #                        is a traversal inference and belongs in the year-resolved file where a
    #                        consumer can see the depth it is trusting.
    #
    # THE DEPTH-1 FILTER UNDERSTATES A FAMILY THAT CHAINS INTERNALLY, and the fix for issue 82's gap
    # half made that visible rather than hypothetical. MAR/MOR used to read 1850-1903 -- every year
    # resolved to MOR-1800-1904 at depth 1. Inserting MOR-1904-1911 to cover 1904-1910 put
    # MOR-1800-1904 one hop further out, so the same relation now reads 1904-1910: the years did not
    # stop being MOR's, the edge chain into MAR got longer. Widening this to any depth was rejected --
    # it would publish traversal inferences (DDR reaching AUT-1919-2025) as assertions, which is the
    # one thing the depth-1 rule exists to prevent -- so the narrowing is documented in
    # territory_families_why instead, and iso3_successor_map remains the per-year authority.
    successor_map_path = os.path.join(repo, "data/final/iso3_successor_map.csv")
    successor_map_info = None
    territory_families = {}
    if os.path.exists(successor_map_path):
        digest, _hdr, smap_rows = _read_csv_with_sha256(successor_map_path)
        successor_map_info = {
            "path": "data/final/iso3_successor_map.csv",
            "sha256": digest,
            "relations": len(smap_rows),
            "modern_iso3": len(
                {_cell(r, "modern_iso3") for r in smap_rows if _cell(r, "modern_iso3")}
            ),
        }
        spans = {}
        for r in smap_rows:
            try:
                if int(_cell(r, "hop_depth")) != 1:
                    continue
                year = int(_cell(r, "year"))
            except (TypeError, ValueError):
                continue
            code = _cell(r, "polity_code").strip()
            iso3 = _cell(r, "modern_iso3").strip()
            if not code or not iso3:
                continue
            family = code.rsplit("-", 2)[0]
            lo, hi = spans.get((iso3, family), (year, year))
            spans[(iso3, family)] = (min(lo, year), max(hi, year))
        for (iso3, family), (lo, hi) in sorted(spans.items()):
            territory_families.setdefault(iso3, []).append(
                {"family": family, "year_min": lo, "year_max": hi}
            )

    # WHICH TERRITORY EACH SOURCE'S NUMBERS WERE COLLECTED OVER (issue 166), so a consumer dividing
    # a source's production by a polygon can tell whether the two describe the same ground. IIA's
    # Algeria is the three civil departments (575,511 km2); ours is the colony including the Southern
    # Territories (2,442,683). Both are right, the join is right, and a yield built from them is out
    # by 4.2x with nothing to flag it.
    #
    # NOT FINGERPRINTED BY sha256, unlike the three maps above, and the difference is deliberate:
    # this table's areas are PROJ geodesy, whose last digits move between PROJ releases. A digest
    # would make this manifest's --check fail on a dependency bump rather than on a data change.
    # Shape and the review count are stable facts, so those are what is published.
    basis_map_path = os.path.join(repo, "data/final/source_stated_area_basis.csv")
    stated_area_basis = None
    if os.path.exists(basis_map_path):
        with open(basis_map_path, newline="", encoding="utf-8") as fh:
            basis_rows = list(csv.DictReader(fh))
        stated_area_basis = {
            "path": "data/final/source_stated_area_basis.csv",
            "bases": len(basis_rows),
            "polities": len(
                {_cell(r, "polity_code") for r in basis_rows if _cell(r, "polity_code")}
            ),
            "sources": sorted({_cell(r, "source") for r in basis_rows if _cell(r, "source")}),
            "review_flagged": sum(
                1 for r in basis_rows if _cell(r, "basis_flag") == "review"
            ),
            "why": (
                "Per (polity, source), the area the SOURCE stated for its own reporting unit beside "
                "the area of our polygon. A `review` basis_flag means the two differ by 1.5x or more "
                "and are BOTH defensible -- a per-km2 denominator has to choose which territory the "
                "numerator was collected over. An empty `note` on such a row means no reason has been "
                "recorded for THAT source, not that the divergence is understood."
            ),
        }

    # NON-PRODUCTION FLOWS, fingerprinted like the three maps above (issue 14).
    #
    # A source can report, under a territory's own label, a quantity the territory did not
    # produce: the IIA's green coffee under `djibouti` is Ethiopian beans in transit through the
    # port, at a median 14,114 t/yr for a territory that grows none. Routing it to
    # FRS-1884-1977 is CORRECT -- that is the label the source wrote -- so no alias, no polity
    # and no polygon is wrong, and nothing in this manifest could tell a consumer that summing
    # the series beside Ethiopia's own production counts the same coffee twice.
    #
    # Named here for the reason iso3_successor_map was: a published table the manifest does not
    # mention is a table a consumer reading the manifest cannot discover. The digest and shape
    # only -- the flags themselves are few and belong in their own file.
    flow_flags_path = os.path.join(repo, "data/final/source_flow_flags.csv")
    flow_flags_info = None
    if os.path.exists(flow_flags_path):
        digest, _hdr, flow_rows = _read_csv_with_sha256(flow_flags_path)
        flow_flags_info = {
            "path": "data/final/source_flow_flags.csv",
            "sha256": digest,
            "flows": len(flow_rows),
            "flow_types": sorted(
                {_cell(r, "flow_type") for r in flow_rows if _cell(r, "flow_type")}
            ),
            "why": (
                "Rows a source reports under a territory's label that are NOT that "
                "territory's production -- entrepot/transit volumes above all. Exclude them "
                "from any production aggregate, or reattribute them to `origin_iso3`; do not "
                "sum them beside the origin's own series. Match on source + label_pattern + "
                "item_pattern, where * means every label or item. ABSENCE IS NOT A "
                "GUARANTEE: this lists the cases verified so far, not every entrepot in the "
                "data."
            ),
        }

    # ITEM-SCOPED LABEL CORRECTIONS, fingerprinted like the tables above (issue 675).
    #
    # `label_alias_map` answers "which polity does this LABEL mean in this source and year", and for
    # a handful of rows that answer is wrong for one ITEM only: Mitchell files Natal's pre-Union sugar
    # cane under `south africa` (the Cape, for every other item) and South Africa's 1945-1957 horses
    # under `natal`. This repository relabels those rows before matching; a consumer that resolves
    # labels with the alias map alone would put them back, so the table is named here.
    lic_path = os.path.join(repo, "data/final/source_label_item_corrections.csv")
    label_item_info = None
    if os.path.exists(lic_path):
        digest, _hdr, lic_rows = _read_csv_with_sha256(lic_path)
        label_item_info = {
            "path": "data/final/source_label_item_corrections.csv",
            "sha256": digest,
            "rules": len(lic_rows),
            "observed_rows": sum(int(_cell(r, "observed_rows")) for r in lic_rows),
            # Rules carrying a unit/indicator scope (2026-09-25, issue 688). A consumer that reads
            # an older table shape and ignores the scope columns would apply these to every unit.
            "scoped_rules": sum(
                1 for r in lic_rows
                if _cell(r, "unit").strip() or _cell(r, "indicator").strip()
            ),
            "why": (
                "Rows a source files under ANOTHER territory's label for one item. Before resolving "
                "a row's label with label_alias_map, replace it with `correct_label` when source, "
                "source_label and item match exactly and the row's year lies in "
                "[year_start, year_end] (inclusive; a period-average row with no year is corrected "
                "only when BOTH ends of its period lie in that range), AND, where the rule's `unit` "
                "or `indicator` is non-blank, the row's own unit / indicator equals it exactly (blank "
                "= any unit / indicator; a consumer that cannot supply the row's unit must not apply "
                "a unit-scoped rule). `polity_code` is where the "
                "corrected label then resolves, possibly as a `back_cast` before the polity begins. "
                "`polity_code` = `UNROUTED` means the rows belong to NO polity (a wrong territory with "
                "no right one to land on): drop them rather than resolving `correct_label`. "
                "Rules do not chain: test each against the ORIGINAL label."
            ),
        }

    # POLITY CODE RENAMES (2026-10-02). Subnational codes were standardised to ISO 3166-2
    # suffixes (INE province numbers for Spain), e.g. ARG-MENDOZA-1853-2025 -> ARG-M-1853-2025.
    # A consumer holding data keyed on an old code cannot discover the new one from the database,
    # which only carries live codes, so the old -> new table is published and fingerprinted here.
    # It is append-only, and validate_subunit_codes.py guarantees no old code is ever reissued.
    renames_path = os.path.join(repo, "data/final/polity_code_renames.csv")
    renames_info = None
    if os.path.exists(renames_path):
        digest, _hdr, ren_rows = _read_csv_with_sha256(renames_path)
        renames_info = {
            "path": "data/final/polity_code_renames.csv",
            "sha256": digest,
            "renames": len(ren_rows),
            "why": (
                "Codes that were renamed without any change of territory, years or data. Map "
                "`old_code` to `new_code` in any data keyed on polity codes from before "
                "`renamed_on`. The mapping is one-to-one, does not chain, and no `old_code` is "
                "ever reused for a different polity. Data keyed on source labels needs nothing: "
                "label_alias_map already resolves to the new codes."
            ),
        }

    # The published schema of polities_database.{csv,gpkg}, versioned EXPLICITLY (issue 600). The column
    # lists were pinned by validate_schema_contract.py but a consumer had no way to ask "which schema is
    # this?" short of diffing headers, and the contract gains columns by appending, which is invisible to
    # a reader that selects by name. Bump `version` whenever a column is added, removed, renamed or
    # changes meaning; validate_schema_contract.py pins this number to the column list, so the two
    # cannot move apart.
    polities_schema = {
        "version": POLITIES_SCHEMA_VERSION,
        "csv_columns": csv_header,
        "gpkg_extra_fields": ["computed_polygon_area_km2"],
        "history": {
            "1": "17 columns ending predecessor/successor, then polygon_feature_date (issue 100).",
            "2": (
                "Appends polygon_area_source and stated_area_km2 to the CSV and the GeoPackage, and "
                "computed_polygon_area_km2 (GeoPackage only) after the CSV columns (issue 600). No "
                "column was removed, renamed or reordered, and no existing value changed: a reader "
                "that selects columns by name is unaffected."
            ),
            "3": (
                "Deterministically computes polygon_area_km2 (and computed_polygon_area_km2) on the "
                "WGS84 ellipsoid (pyproj.Geod(ellps='WGS84'), km2 rounded to 0.01) directly from the "
                "shipped GeoPackage geometry for every polygonal row with polygon_area_source = "
                "'geodesic_wgs84' (blank for geometry-less/unassigned rows), while keeping independent "
                "published/stated areas strictly in stated_area_km2 (issue 600, WP-P6b). Same 20 CSV "
                "columns and GeoPackage extra field; no column added, removed, or reordered."
            ),
        },
        "area_fields": {
            "polygon_area_km2": (
                "Deterministic WGS84 ellipsoidal geodesic area of the shipped GeoPackage geometry in "
                "km2, rounded to 0.01; empty on rows without geometry (unassigned). Computed by "
                "build_database.py via pyproj.Geod(ellps='WGS84'), never hand-written."
            ),
            "polygon_area_source": (
                "'geodesic_wgs84' on every row with polygonal geometry; empty when the row carries no "
                "geometry."
            ),
            "stated_area_km2": (
                "Independent published/stated territory area (from wiki frontmatter stated_area_km2 "
                "or legacy independent source-stated / official-gazetteer / derived-arithmetic "
                "declarations), else empty. Kept strictly separate from polygon_area_km2."
            ),
            "computed_polygon_area_km2": (
                "GeoPackage only. Numeric (REAL) mirror of polygon_area_km2: WGS84 ellipsoidal "
                "geodesic area of the shipped geometry in km2, rounded to 0.01; NULL when geometry "
                "is absent. Checked by validate_polygons.py check A8."
            ),
        },
    }

    # VALUE PRECISION (issue 446). Layer B prints a number and nothing about how coarsely it was printed:
    # 47% of the panel's non-zero values sit on a 1000-grid and read as exact points. The reporting grids
    # are measured per (source, unit, era) in state/source_value_precision.csv, and the matcher derives
    # four per-row columns from them (matchlib.value_precision) that the harmonized build carries as
    # `value_grid` and `source_grid_verdict`. Named here for the reason every table above is: a consumer
    # reading the manifest cannot otherwise learn that the numbers have a precision at all.
    vp_path = os.path.join(repo, "pipelines/polity-autoimprove/state/source_value_precision.csv")
    value_precision_info = None
    if os.path.exists(vp_path):
        digest, _hdr, vp_rows = _read_csv_with_sha256(vp_path)
        verdicts = {}
        for r in vp_rows:
            verdict = _cell(r, "verdict")
            verdicts[verdict] = verdicts.get(verdict, 0) + 1
        value_precision_info = {
            "path": "pipelines/polity-autoimprove/state/source_value_precision.csv",
            "sha256": digest,
            "groups": len(vp_rows),
            "verdicts": dict(sorted(verdicts.items())),
            "matched_rows_columns": ["series_grid", "series_grid_n", "source_grid_verdict", "value_grid"],
            "harmonized_columns": ["value_grid", "source_grid_verdict"],
            "why": (
                "How coarsely each value was PRINTED. `value_grid` is the step a value cannot be assumed "
                "finer than, in the output unit of the row (a +/-value_grid/2 interval around `value`, "
                "never a shift of it): the coarser of (a) the largest power of ten that every non-zero "
                "value of the row's own series is a multiple of (series needs 5 non-zero values; floor "
                "0.001) and (b) the grid of the source's verdict. `source_grid_verdict` is that "
                "(source, unit, era) verdict from this table: coarse_1000 (about +/-500 in the printed "
                "unit), coarse_100 (+/-50), mixed (both coarse and fine values appear; inspect per "
                "value) or fine. NULL `value_grid` means UNKNOWN, not exact. Only iia is split by era "
                "(1934, an undated period row takes its end year). A grid is a fact about a series or a "
                "source, not proof that one value was rounded; and where a harmonized row averages "
                "several source rows it carries the COARSEST of their grids and verdicts. A published "
                "ZERO in a series on a coarse grid may be a value below half a step "
                "(state/grid_ambiguous_zeros.csv). Join `path` on (source, unit, era) for the measured "
                "shares behind a verdict."
            ),
        }

    manifest = {
        "_comment": (
            "Contract for consumers of the WHEP polities database. Compare "
            "`identity_sha256` against your embedded copy to detect drift; exclude "
            "`dead_status` rows from any resolution of data to polities; and treat "
            "`polygon_gap_polity_codes` as the known set of rows whose status "
            "asserts a polygon the GeoPackage does not carry, so you can assert no "
            "NEW gap appears without asserting an invariant we do not yet meet. "
            "`faostat_area_map` fingerprints the FAOSTAT area -> polity mapping "
            "published beside this file, which is the authority for which polity a "
            "reporting area's data belongs to in a given year, and "
            "`label_alias_map` the mapping from a source's own country LABEL to a "
            "polity — prefer both over rebuilding those mappings yourself. "
            "`label_item_corrections` lists the rows a source files under another territory's "
            "label for one item; apply it BEFORE resolving labels with the alias map. "
            "`source_flow_flags` names the (source, label, item) combinations whose figures "
            "are NOT the labelled territory's production — entrepot/transit volumes — which "
            "no aggregate should sum beside the producing territory's own series. "
            "`territory_families` and `iso3_successor_map` say which OTHER families cover "
            "one territory, which iso3_code cannot: do not infer that link from the code. "
            "`polity_code_renames` maps codes renamed without any territorial change "
            "(old_code -> new_code); apply it to data keyed on codes from before the rename. "
            "`polities_schema.version` names the schema of polities_database.{csv,gpkg}; it "
            "changes whenever a column is added, removed, renamed or changes meaning, and "
            "`polities_schema.area_fields` says which of the area columns to read for what. "
            "`value_precision` fingerprints the per-(source, unit, era) reporting-grid table behind the "
            "`value_grid` / `source_grid_verdict` columns of the harmonized historical production: a "
            "value on a coarse grid is an interval, not a point, and a NULL grid is unknown, not exact. "
            "Regenerate with scripts/write_manifest.py."
        ),
        "polities_schema": polities_schema,
        "source": "data/final/polities_database.csv",
        "identity_fields": list(IDENTITY_FIELDS),
        "identity_sha256": identity_hash,
        "counts": {
            "total": len(rows),
            "live": len(live),
            "dead": len(dead),
        },
        "dead_status": list(DEAD_STATUS),
        "dead_polity_codes": sorted(_cell(r, "polity_code") for r in dead),
        "claims_polygon_status": list(CLAIMS_POLYGON),
        "polygon_gap_polity_codes": polygon_gaps,
        # What the consumer otherwise has to infer or re-derive.
        #
        # pipelines/faostat-era-matching/match.R states both of these in a comment and acts on them, but
        # neither was published, so eduaguilera/whep re-derived them independently: it inferred
        # "deliberately unmapped" from crosswalk membership, and it measured the 5000 threshold against
        # real FAOSTAT production (34 of 34 unmapped codes are >= 5000). Two repositories holding the
        # same fact with no link between them is what this file exists to prevent.
        #
        # Inference is also weaker than the fact. An area can be absent from the crosswalk for reasons
        # other than a deliberate decision, and a consumer inferring intent from absence cannot tell the
        # difference — which is exactly the mistake that made a downstream warning call FAOSTAT 351
        # "China" an unknown area code.
        # WHICH iso3_code values a consumer cannot join against ISO-keyed data.
        #
        # iso3_code is not ISO-conformant and cannot be: there is no ISO 3166 code for
        # Austria-Hungary, so this database invents AUH. Sound, but it makes the column two things
        # at once, and a consumer joining against an ISO-keyed dataset silently matches nothing for
        # the local ones. That is what stops four dissolved federations reaching WHEP's LUH2 land
        # series, and they carry 11.88% of production value at 1961.
        #
        # Published as a FACT rather than left to inference, for the same reason
        # faostat_unmapped_areas is: a consumer cannot tell a local code from an ISO one by looking,
        # and discovering it by getting no match is how that gap went unexplained.
        #
        # Descriptive only. It does NOT decide how dissolved states should be coded -- three
        # approaches coexist in the data today, which is issue 55.
        "local_iso3_codes": _local_iso3_codes(repo),
        "local_iso3_why": (
            "iso3_code holds real ISO 3166-1 codes for entities that have them and LOCAL "
            "identifiers for entities that do not (historical states, this project's own "
            "aggregates). A consumer joining iso3_code against an ISO-keyed dataset will not match "
            "any code listed here. The convention is the polity family's prefix, e.g. "
            "AUH-1800-1859 carries AUH. See issue 55 for how dissolved states SHOULD be coded; "
            "this field only reports which codes are local today."
        ),
        "faostat_unmapped_areas": {
            "group_code_min": FAOSTAT_GROUP_CODE_MIN,
            "deliberate_area_codes": sorted(FAOSTAT_AGGREGATE_CODES),
            "subthreshold_group_codes": sorted(FAOSTAT_SUBTHRESHOLD_GROUP_CODES),
            "why": (
                "Area codes at or above group_code_min are FAOSTAT's own regional groups "
                "(World, continents, income groups), never territories. The codes in "
                "deliberate_area_codes are statistical aggregates reported ALONGSIDE their own "
                "components, so routing them to a polity would double-count: 351 'China' is "
                "mainland + Hong Kong + Macao + Taiwan. subthreshold_group_codes are regional "
                "groups whose code falls BELOW group_code_min, so the threshold alone misses them: "
                "420 'Sub-Saharan Africa' appears in the emissions domains, and the "
                "'(excluding intra-trade)' codes are multi-territory trade totals. None of the three kinds "
                "is a gap in this database."
            ),
        },
        "faostat_area_map": area_map_info,
        "label_alias_map": alias_map_info,
        "label_item_corrections": label_item_info,
        "iso3_successor_map": successor_map_info,
        "stated_area_basis": stated_area_basis,
        "source_flow_flags": flow_flags_info,
        "polity_code_renames": renames_info,
        "value_precision": value_precision_info,
        "territory_families": territory_families,
        "territory_families_why": (
            "WHICH OTHER FAMILIES COVER ONE TERRITORY. iso3_code identifies a polity; it does not "
            "link the families that hold the same ground at different times, and a consumer matching "
            "on it alone gets no answer for the years before a modern code's own rows begin. Czech "
            "territory in 1950 is held by CSK (Czechoslovakia), Montenegrin by YUG, Moroccan before "
            "1911 by the local code MOR -- none of which equals the code being asked about. Each "
            "entry names a family that held this modern code's territory and the years over which "
            "the database asserts it with a predecessor or successor EDGE (hop_depth 1). It is "
            "derived from those edges, not hand-written, so it cannot drift from the database. For "
            "per-year resolution, including the deeper traversals this field omits, read "
            "iso3_successor_map. ABSENCE IS NOT COVERAGE: a year with no entry may be held by a "
            "polity whose edge is missing, or by no row at all -- SAU has no holder for 1912-1923, "
            "which is the second kind: SAU-1924-2000 names OTT-1908-1912 and nothing models the "
            "Hejaz or Nejd between them. This sentence read 'MAR has no holder for 1904-1910' "
            "until 2026-08-17, when MOR-1904-1911 was added and that hole was closed (issue 82). "
            "A NARROW YEAR RANGE IS ALSO NOT A HOLE: this field takes hop_depth 1 only, so a "
            "family that reaches the modern code through a chain of its OWN rows is reported over "
            "the last link's years alone -- MAR/MOR reads 1904-1910, not 1850-1910, because "
            "MOR-1800-1904 now sits behind MOR-1904-1911. Read iso3_successor_map for the rest."
        ),
        "live_polity_codes": sorted(_cell(r, "polity_code") for r in live),
    }

    stats = {
        "total": len(rows),
        "live": len(live),
        "dead": len(dead),
        "identity_hash": identity_hash,
    }
    return manifest, stats


def _print_manifest_diff(old_text: str, manifest: dict, stats: dict) -> None:
    try:
        o = json.loads(old_text)
    except json.JSONDecodeError as exc:
        print(f"  (existing manifest is unparseable: {exc})")
        return
    if not isinstance(o, dict):
        print(f"  (existing manifest is not a JSON object: {type(o).__name__})")
        return

    detailed_keys = {
        "counts",
        "identity_sha256",
        "faostat_area_map",
        "label_alias_map",
        "dead_polity_codes",
        "live_polity_codes",
        "polygon_gap_polity_codes",
    }
    # Report only what actually differs. Printing the counts unconditionally read as
    # "the counts are wrong" even when they matched and the drift was elsewhere.
    o_counts = o.get("counts") if isinstance(o.get("counts"), dict) else {}
    if (
        o_counts.get("total"),
        o_counts.get("live"),
        o_counts.get("dead"),
    ) != (stats["total"], stats["live"], stats["dead"]):
        print(
            f"  manifest says {o_counts.get('total')} polities "
            f"({o_counts.get('live')} live, {o_counts.get('dead')} dead); "
            f"database has {stats['total']} ({stats['live']} live, {stats['dead']} dead)"
        )
    if o.get("identity_sha256") != stats["identity_hash"]:
        print(
            f"  identity hash {str(o.get('identity_sha256', ''))[:16]}… "
            f"-> {stats['identity_hash'][:16]}…"
        )
    if o.get("faostat_area_map") != manifest["faostat_area_map"]:
        print(
            f"  faostat_area_map changed: {o.get('faostat_area_map')} "
            f"-> {manifest['faostat_area_map']}"
        )
    if o.get("label_alias_map") != manifest["label_alias_map"]:
        # Name the subfield that actually differs, for the same reason the counts
        # above are conditional.
        was = o.get("label_alias_map") if isinstance(o.get("label_alias_map"), dict) else {}
        now = manifest["label_alias_map"] or {}
        for key in sorted(set(was) | set(now)):
            if was.get(key) != now.get(key):
                a, b = was.get(key), now.get(key)
                if key.endswith("sha256"):
                    a = f"{str(a)[:16]}…"
                    b = f"{str(b)[:16]}…"
                print(f"  label_alias_map.{key}: {a} -> {b}")
    for key in ("dead_polity_codes", "live_polity_codes", "polygon_gap_polity_codes"):
        o_val = o.get(key)
        was = set(o_val) if isinstance(o_val, list) else set()
        now = set(manifest[key])
        if was != now:
            added, removed = sorted(now - was), sorted(was - now)
            print(
                f"  {key}: +{len(added)} -{len(removed)}"
                + (f" added {added[:5]}" if added else "")
                + (f" removed {removed[:5]}" if removed else "")
            )
    for key in sorted((set(o) | set(manifest)) - detailed_keys):
        if o.get(key) != manifest.get(key):
            print(f"  {key} changed")


def main(argv: list[str] | None = None, repo: str = REPO) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true",
                    help="verify the committed manifest matches the database; exit 1 on drift")
    args = ap.parse_args(argv)

    try:
        manifest, stats = build_manifest(repo=repo)
    except _ManifestInputError as exc:
        print(str(exc), file=sys.stderr)
        return exc.exit_code

    new = json.dumps(manifest, indent=1, ensure_ascii=False) + "\n"
    manifest_path = os.path.join(repo, "data/final/polities_manifest.json")

    if args.check:
        if os.path.exists(manifest_path):
            with open(manifest_path, encoding="utf-8") as fh:
                old = fh.read()
        else:
            old = ""
        if old == new:
            print(
                f"--check: PASS — manifest matches the database "
                f"({stats['total']} polities, {stats['live']} live, {stats['dead']} dead)"
            )
            return 0
        print("--check: FAIL — data/final/polities_manifest.json is stale")
        if old:
            _print_manifest_diff(old, manifest, stats)
        print("\n  Fix: run scripts/write_manifest.py and commit data/final/.")
        return 1

    atomic_write_text(manifest_path, new)
    print(
        f"wrote {os.path.relpath(manifest_path, repo)}: {stats['total']} polities "
        f"({stats['live']} live, {stats['dead']} dead), identity {stats['identity_hash'][:16]}…"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
