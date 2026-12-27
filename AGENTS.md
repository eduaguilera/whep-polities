# AGENTS.md for whep-polities

`whep-polities` is the territorial registry for the WHEP agro-environmental project. It defines historical and modern polities, their geometries, temporal lineage, spatial containment, FAOSTAT area mappings, and source-label routing tables consumed by `eduaguilera/whep`.

Read this file and `wiki/README.md` before changing data, scripts, or schema.

## Standing methodological policies

The maintainer locked eight standing policies (WP-P1 through WP-P6 on 2026-12-13; WP-P7 and WP-P8 on 2026-12-14). Follow them across all polity additions, geometry updates, containment edits, and issue triage without reopening settled policy forks.

### WP-P1. Repo scope

`whep-polities` is strictly a territorial registry. Its scope covers polity identity, polygon geometry, temporal lineage (`predecessor` and `successor`), spatial containment (`data/final/polity_containment.csv`), FAOSTAT area mappings, and source label or item-territory routing.

Historical agricultural data-value QA belongs in `eduaguilera/whep`, not in `whep-polities`. Do not add new value-level QA tables, validators, or pipeline steps here for yield checks, raw OCR text cleaning, fertilizer material checks, constant-run checks, value scale or null corrections, or trade-mirror checks (`pipelines/polity-autoimprove/`).

The consumer contract that `whep` reads (`data-raw/table_mappings.R`) consists of eight files in `data/final/`:

- `polities_database.gpkg`
- `polities_manifest.json`
- `faostat_area_polity_map.csv`
- `label_alias_map.csv`
- `iso3_successor_map.csv`
- `polity_containment.csv`
- `polity_code_renames.csv`
- `source_label_item_corrections.csv`

### WP-P2. On-demand polity creation and border-split materiality

Create a polity on demand whenever real data rows require a territory that no live row represents.

Always try to source or construct an accurate historical polygon first without unnecessary simplifications (`polygon_status = assigned`). If no accurate historical polygon is available yet, fall back to a proxy union within 10% of the true territory (`polygon_status = proxy`) or set `polygon_status = unassigned` with the reason documented on the wiki page. Never block data routing solely because an exact historical polygon has not been fetched yet.

Split an existing polity across a border change only when both conditions hold:

1. Territorial area shifts by at least 5%.
2. Real data spans both sides of the boundary year.

Never split a polity for a pure political or constitutional status change whose polygon is unchanged.

### WP-P3. Multi-unit unions via the containment graph

Represent multi-region unions strictly through directed `member_code -> union_code -> container_code` edges in `data/final/polity_containment.csv`. Match the existing pattern used by `ITA-ABM-1861-2025`, `ITA-PVA-1861-2025`, `FRA-SSO-1860-2025`, and `PRT-AZM-1800-2025`, where each constituent unit declares the union as its container for the overlapping years and the union declares the national polity as its container.

Do not add a `relation_role` column to `polity_containment.csv`.

Sibling nodes under a shared container must not silently overlap in territory without a union edge expressing that one polity is the union of the others. `scripts/validate_containment_sibling_overlaps.py` enforces a 2% boundary-noise ceiling across direct siblings.

### WP-P4. Source-driven territorial scope for dependent territories

Match every data row to a polity representing the exact territory its source measures.

Do not apply a uniform political sovereign-fold rule, and do not add a `sovereign_polity_code` column (`#598`). Dependent territories differ in statistical reporting scope across sources. For example, FAOSTAT includes Åland inside Finland while excluding Jersey, Guernsey, and the Isle of Man from the United Kingdom and excluding Sint Maarten from the Netherlands. When one source includes a territory inside a sovereign reporting area while another reports the sovereign proper and the territory separately, represent those distinct territorial scopes cleanly instead of folding all dependencies onto their political sovereign.

### WP-P5. Semantic parenthetical normalization and modern-border back-casts

Preserve semantic parenthetical qualifiers such as `excl`, `incl`, `former`, and geographic qualifiers during source-label normalization in both `whep-polities` (`label_key()` in `pipelines/polity-autoimprove/matchlib.py`) and `whep` (`.norm_polity_label()`). Never key a source label on the qualifier-stripping polity-name key (`matchlib.norm()`).

Never invent anachronistic historical polities for tables that back-cast modern borders onto earlier years, such as `fao1952` pre-war columns on post-war boundaries or pre-1927 reconstructed Canary Islands provincial tables. Route those series directly to the polity whose geography they measure using `disposition = back_cast` aliases in `pipelines/polity-autoimprove/state/applied_aliases.csv` and `data/final/label_alias_map.csv`, and record the reconstruction evidence in the alias `basis` note.

### WP-P6. Lean repository and deterministic geodesic `polygon_area_km2`

Do not commit generated `site/` outputs (`site/polities.csv`, `site/polities.geojson`, `site/wiki/`, `site/whep/`, or future web-map exports) to git. Build generated site artifacts in GitHub Pages CI (`.github/workflows/pages.yml` via `bash site/build_wiki.sh`) rather than tracking derived assets on `main`; only hand-authored assets, vendored libraries, and the local-R `site/pre1961/` export remain tracked.

Compute `polygon_area_km2` deterministically as geodesic square kilometers from `data/final/polities_database.gpkg` on build, and keep independent published reference areas strictly in `data/final/source_stated_areas.csv` (`#600`).

### WP-P7. Graph-driven nesting; `polity_type` descriptive only

Territorial nesting is declared exclusively in `data/final/polity_containment.csv` as a multi-hop directed acyclic graph (`member_code -> container_code` with exclusive `[start_year, end_year)` edge intervals, authored via `container:` blocks in `wiki/polities/*.md`).

`polity_type` (`national`, `subnational`, `aggregate`, `colonial`, `territory`, `city-territory`, `disputed`) is descriptive metadata only and must not be relied upon to decide nesting or spatial partition membership. Every overlapping federation, union, empire, or reporting umbrella (including historical rows typed `national` such as `DEU-1949-1990`, `FRN-1953-1964`, `AOF-1895-1960`, `AEF-1910-1960`, `AUS-1800-1901`, `SNW-1814-1905`, `PAK-1949-1971`, `F228-1945-1991`, `FID-1887-1954`, `OTT-*`, and `AUH-*`) declares its constituent members through `polity_containment.csv` edges.

### WP-P8. Dedicated polities for disputed and enclave exclusions

Whenever a data source reports a country excluding a disputed territory or enclave (for example FAOSTAT Morocco excluding Western Sahara, Israel excluding Palestine, or India excluding Goa and Pondicherry), `whep-polities` carries a dedicated polity with the exact polygon for that reported territory rather than routing the series onto a gross polygon.

Any gross territory row relates to both parts (the exclusion polity and the excluded territory) via `data/final/polity_containment.csv` edges so consumers can traverse and reconcile both levels without double counting.

## Schema and data conventions

Author territorial metadata in `wiki/polities/*.md` and source notes in `wiki/sources/*.md`. See `wiki/README.md` for frontmatter fields, slug rules, and citation formatting. Regenerate all derived tables with `bash scripts/rebuild.sh` after any wiki or alias edit.

Follow these load-bearing invariants:

- **Year boundaries.** `end_year` is exclusive (`[start_year, end_year)`) on polity rows and in `data/final/polity_containment.csv`. `year_start` and `year_end` in `data/final/label_alias_map.csv` and `data/final/faostat_area_polity_map.csv` are inclusive.
- **Live versus dead rows.** `wiki_status` values `retired` and `superseded` mark dead rows (`DEAD_STATUS` in `scripts/_common.py`). Never route new aliases, FAOSTAT mappings, or containment edges to a dead row.
- **Polygon status vocabulary.** `polygon_status` accepts only `assigned`, `proxy`, `estimate`, `polygon_vintage_drift`, or `unassigned`.
- **Polity code renames.** Whenever you rename an existing `polity_code`, record the mapping in `data/final/polity_code_renames.csv` so downstream consumers can translate legacy keys.
- **Pinned column contracts.** `scripts/validate_schema_contract.py` pins exact column names and column order for every published CSV, `polities_manifest.json`, and `polities_database.gpkg`. Never rename or reorder published columns without updating all consumers and bumping `POLITIES_SCHEMA_VERSION`.
- **No hardcoded local paths or shared `/tmp` files.** Never hardcode personal filesystem paths or fixed `/tmp/...` paths in scripts. Use repo-relative paths, environment overrides, or `mktemp` with cleanup traps.

## Verification and CI

Run the relevant validators locally before opening a pull request. Do not predict check outcomes.

```bash
bash scripts/rebuild.sh --check
python3 scripts/validate_schema_contract.py
python3 scripts/validate_containment_sibling_overlaps.py
python3 scripts/selftest_gates.py
```

`.github/workflows/validate.yml` runs four parallel shards (`selftest`, `geometry-validators`, `registry-and-wiki-validators`, and `autoimprove-validators`) aggregated by the `validate` status check. Any new validator script in `scripts/` must be invoked in `.github/workflows/validate.yml`, named in `README.md`, and given a mutation test case in `scripts/selftest_gates.py`.

## Evidence and change classification

Before starting work on an issue, search recent PRs and re-measure the premise directly against current `main`. Issue counts go stale quickly after batch merges. If an issue is already resolved on `main`, cite the live rows and close it instead of duplicating work.

Classify every PR in its description:

- **Mechanical.** Objectively correct fixes with no defensible alternative, such as an off-by-one exclusive `end_year`, a broken join, a stale baseline, or a CI workflow fix.
- **Science decision.** Changes where defensible alternatives exist and territorial assignments or areas differ, such as a historical border split, a reporting-unit scope choice, or a conflicting source claim not already settled by WP-P1 through WP-P8. State the alternatives and the affected rows explicitly.

Never guess or invent historical border dates, areas, references, or polygon bindings. Verify each claim against primary or published sources and cite it on the polity page.

## Unified research sources wiki

Before searching the web for a historical territorial source, statistical yearbook, or archive—or adding a new scan to `dig-a`—check the unified WHEP research sources catalog, which indexes `whep-polities` (`wiki/sources/`), `eduaguilera/whep` pins, `dig-a` books, `saco:whep-extract/`, and `saco:research-sources/`:

- **Git repo (private).** `lbm364dl/whep-wiki` (local checkout: `~/whep-wiki`).
- **Unified SACO hub.** `saco:agents/dig-a-online/` (`sources.jsonl`, `sources.csv`, `summary.json`, `index.md`, and `manifest_wiki.json` sit beside `dig-a`'s `manifest.json`, `blobs/`, `books/`, `runs/`, and `exports.tar.gz`).
- **Shared raw scan blobs (`dig-a` compatible).** `saco:agents/dig-a-online/blobs/<sha256>.<ext>`.

Quick commands (from `~/whep-wiki`):

```bash
# Search across all indexed WHEP sources
python3 -m scripts.query --text "..." --polity ESP --year 1932

# Propose a new source (and optionally upload a raw PDF to shared blobs)
python3 -m scripts.propose --title "..." --kind candidate --url "..."

# Refresh when dig-a pushes new work
python3 -m scripts.harvest_all --if-diga-changed --log && python3 -m scripts.validate && python3 -m scripts.sync_saco
```
