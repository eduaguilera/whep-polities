# Wiki Log

Chronological record of every non-trivial change to the wiki. Append-only.
Each entry is a dated H2 heading. Newest on top.

Entry format:

```markdown
## <slug>
**Date:** YYYY-MM-DD
**Touched:** polity-code-1, polity-code-2
**Source:** <source-slug or "none">
**Kind:** ingest | decision | contradiction | proposal | lint

<one or two paragraphs of rationale. Link to pages and sources.>
```

Kinds:
- **ingest** — a new source was added and its claims propagated.
- **decision** — a judgment call affecting the CSV (add/remove/split
  polity, change dates, reclassify type). Must name the human who signed off.
- **contradiction** — two sources disagree on a load-bearing fact; logged
  and left open until a human resolves it.
- **proposal** — a change the wiki suggests to the CSV but has not applied.
- **lint** — bulk cleanup from a lint run.

---

## decision-wp-p2-on-demand-684-706-686
**Date:** 2026-12-13
**Touched:** RPM-1934-1952, RYU-1937-1945, RYU-1945-1972, SSM-1914-1945, JPN-1895-1945, KAR-1905-1945, STS-1826-1946, GBM-1895-1946, SGP-1824-1946, SER-1816-1833, SER-1833-1878, SER-1878-1913
**Source:** gadm-4.1, cshapes-2.0, cliopatria-v0.1.3, wikipedia-ryukyu-2026-06-24, wikipedia-nanyo-2026-08-13, wikipedia-serbia-1833-2026-12-13
**Kind:** decision

Resolved four standing WP-P2/WP-P3 territorial registry defects across [issue #684](https://github.com/eduaguilera/whep-polities/issues/684), [issue #706](https://github.com/eduaguilera/whep-polities/issues/706), and [issue #686](https://github.com/eduaguilera/whep-polities/issues/686):

1. **#684 (`Ryukyus Palau and Marianas`).** Created [rpm-1934-1952](polities/rpm-1934-1952.md) (`type: aggregate`, `constructed` union of GADM 4.1 `JPN.32_1` + `PLW` + `MNP`, 3,320.26 km² WGS84 geodesic, `polygon_status: proxy`, excluding Guam) covering 1934–1951 inclusive as one continuous aggregate without splitting across the 1945 status change (WP-P2). Added WP-P3 union containment edges from [ryu-1937-1945](polities/ryu-1937-1945.md) and [ryu-1945-1972](polities/ryu-1945-1972.md) to `RPM-1934-1952` and routed all 5 `fao1952` `Ryukyus Palau and Marianas` phosphate-rock rows (2 pre-war 1934–1938, 3 post-war 1949–1951) to `RPM-1934-1952`.
2. **#706 (`JPN-1895-1945` missing Karafuto).** Added CShapes 2.0 feature `7351` (Southern Sakhalin Island, 1905–1945, 32,107.21 km²) to `build_jpn_1895_1945()` in `scripts/sources/constructed/build.py`, bringing [jpn-1895-1945](polities/jpn-1895-1945.md) from 626,511.70 km² to 658,618.91 km² (+5.12%, matching its documented ~658,000 km² peak extent) and raising [kar-1905-1945](polities/kar-1905-1945.md) spatial containment inside `JPN-1895-1945` from 0.0% to 100.0%.
3. **#706 (`iia` `singapore` and residual `iia` `malaysia`).** Re-routed `iia` `singapore` (1895–1945, 11 observed rows, 100% fingerprinted to raw `british straits settlements`) from [gbm-1895-1946](polities/gbm-1895-1946.md) (132,021.90 km²) to [sts-1826-1946](polities/sts-1826-1946.md) (3,569.34 km²), removing a 37.0× overstatement. Kept the three existing item-scoped `iia` `malaysia` rules (60/116 rows to `FMS-1909-1946` and `GBM-1895-1946`); residual rows mix raw `british borneo` tobacco and low-count rubber and require upstream IIA un-collapsing in `whep`, so no base alias is fabricated.
4. **#686 (`SER-1816-1878` 1833 expansion).** Split `SER-1816-1878` at 1833 (+53.5% expansion from 24,440 km² to 37,511 km² under Palairet 2002, spanned by `federico_tena` `Serbia/Yugoslavia` 1830–1877) into [ser-1816-1833](polities/ser-1816-1833.md) (`polygon_status: unassigned`, no fetched pre-1833 12-nahiya geometry) and [ser-1833-1878](polities/ser-1833-1878.md) (`cliopatria` `"Serbs"` 1860 step, `polygon_status: proxy`, 41,366.68 km² geodesic, +10.28% vs 37,511 km² stated, 0.0 km² overlap with `OTT-1800-1886`). Re-spanned `serbia` and `federico_tena` `Serbia/Yugoslavia` aliases with inclusive `year_end` (1832 / 1877), clearing `serbia -> SER-1816-1878` from `validate_alias_year_baseline.txt`.

---

## fix-nni-sni-1913-end-year
**Date:** 2026-12-13
**Touched:** NNI-1904-1914, SNI-1906-1914, NNI-1899-1904, SNI-1899-1906, NGA-1914-1960
**Source:** cshapes-2.0, biger-1995, whep-normalize
**Kind:** decision

Corrected off-by-one exclusive `end_year` on Northern Nigeria (`NNI-1904-1913` -> [nni-1904-1914](polities/nni-1904-1914.md)) and Southern Nigeria (`SNI-1906-1913` -> [sni-1906-1914](polities/sni-1906-1914.md)) for [issue #706](https://github.com/eduaguilera/whep-polities/issues/706). Both protectorates lasted through `1913-12-31` in CShapes 2.0 until amalgamation into [nga-1914-1960](polities/nga-1914-1960.md) on 1 January 1914. Under half-open `[start_year, end_year)` bounds, `end_year: 1913` excluded year 1913. Recorded both renames in `data/final/polity_code_renames.csv`, updated `whep-normalize` alias `year_end` from `1912` to `1913`, and kept geometries unchanged.

---

## decision-era-splices-rerouted
**Date:** 2026-10-08
**Touched:** SYL-1920-1944, LBN-1920-1944, SYR-1922-1946, IDN-JVM-1800-1949, IDN-1800-1945 (data routing and
page text only; no polity row, date or polygon changed)
**Source:** none
**Kind:** decision

**Some IIA item series are stitched from two raw labels in sequence, and each era now has a recorded
destination.** [Issue 443](https://github.com/eduaguilera/whep-polities/issues/443) found the class inside
`unattributable`. The new `48_era_segments.py` finds it in every iia series, `attributable` ones included. It
attributes cells by identity, cuts each series into runs of one raw label, and finds 59 spliced series with 128
eras (`state/era_segments.csv`). Each era is `routed` (78), `rerouted` (22), `component` (18) or `open` (10).
`rerouted` is read from the corrections table, and most of those eras were already moved by issue 372's rules.

Five new rules move the 28 rows those rules had left. Sesame 1922-1925 under `syrian arab republic` is Lebanon's
and goes to [lbn-1920-1944](polities/lbn-1920-1944.md) (8). Hempseed 1934-1938 and grape area 1930-1933 are the
combined unit and go to [syl-1920-1944](polities/syl-1920-1944.md) (14). `indonesia` cotton seed output
1939-1944 is Java and Madura's and goes to [idn-jvm-1800-1949](polities/idn-jvm-1800-1949.md) (6). Before and
after a re-run of stage 01, exactly 28 rows change polity, and the row count and value total are unchanged.

Signed off by: Claude (Claude Code), issue 443; pending review in its pull request.

## decision-372-item-level-mixtures-routed
**Date:** 2026-10-07
**Touched:** CXR-1888-1946, AUH-1908-1918, SYL-1920-1944, IDN-JVM-1800-1949, AOF-1895-1960, FMS-1909-1946,
GBM-1895-1946, PRI-1800-2025 (data routing and page text only; no polity row, date or polygon changed)
**Source:** none
**Kind:** decision

**Most of the item-level label mixtures in issue 372 now have a polity to land on, so they are routed.**
[Issue 372](https://github.com/eduaguilera/whep-polities/issues/372) named 11 iia labels that are right for
some items and wrong for others. Each label was re-measured cell by cell on current main against the raw IIA
extract. A cell counts when exactly one raw label matches it on product, variable, year and value. 43 new
rules in `data/final/source_label_item_corrections.csv` relabel 413 rows. Every rule lies on an item series
with at least 6 distinct values of the raw label. Within each rule's years, every non-zero cell matches that
raw label, either alone or among round-number collisions, and no cell matches another label alone. After a
re-run of stage 01, exactly 413 rows change polity and the value total is unchanged:

- `australia` `p` to CXR-1888-1946 (17). The `iia/australia/p` flow flag is retired.
- `austria` fertiliser 1909-1916 to AUH-1908-1918 (14).
- `syrian arab republic` to SYL-1920-1944 (170).
- `indonesia` to IDN-JVM-1800-1949 (94).
- `niger` cotton to AOF-1895-1960 (42).
- `malaysia` coffee and tea to FMS-1909-1946 (25) and GBM-1895-1946 (35).
- `united states of america` Puerto-Rico-only coffee cells to PRI-1800-2025 (16).

Left in place, with the reasons recorded on the issue:
- `papua new guinea` cacao and coffee are Dutch New Guinea's, but there is no pre-1949 polity for it.
- `united states of america` `n` is USA plus Canada, and no polity covers that.
- `ghana` cotton and groundnuts come from the `german togoland` column, which is a persistent header after
  1914, so its destination is not settled.
- Several series fall below 6 distinct values.
- The remaining cases are parts of the polity they sit on: Makatea, Kambing, Queensland, Manchuria and the
  Russian regions.

Signed off by: Claude (Claude Code), issue 372; pending review in its pull request.

## decision-polygon-area-provenance
**Date:** 2026-10-07
**Touched:** every page declaring `polygon_area_km2` (255 frontmatter lines gained `polygon_area_source`; no figure changed)
**Source:** none
**Kind:** decision

**`polygon_area_km2` meant two things; the page now says which** ([issue 600](https://github.com/eduaguilera/whep-polities/issues/600),
[195](https://github.com/eduaguilera/whep-polities/issues/195)). Re-measured on main: 246 of 1,285 live rows declare an
area; 239 also carry a polygon; 33 of those disagree with it by over 5%; 106 agree within 0.1%. Each declared figure
now carries `polygon_area_source`: 106 measured-from-polygon, 58 source-stated, 36 official-gazetteer, 4
derived-arithmetic, 51 `unrecorded` (legacy, origin not on the page; a ceiling that may only fall). Labels were assigned mechanically (a figure matching `source_stated_area_basis.csv` within
1% is source-stated; one within 0.1% of its polygon with no source is measured-from-polygon; otherwise a cue in the
page's own prose; otherwise unrecorded), so some are first-pass and should be corrected by whoever reads the page. Check A
now skips measured-from-polygon rows (they cannot disagree) and A2/A2c/A6/A7/A8 test what can be false instead. Schema
version 2 appends `polygon_area_source` and `stated_area_km2` (CSV and GeoPackage) and `computed_polygon_area_km2`
(GeoPackage only); `polygon_area_km2` is unchanged.

## decision-mitchell-footers-java-indochina
**Date:** 2026-10-07
**Touched:** IDN-JVM-1800-1949, IDN-1800-1945, IDN-1945-1949, VNM-1887-1954, FID-1887-1954
**Source:** mitchell
**Kind:** decision

Mitchell's 12 footer workbooks were loaded into the footnote-territory corpus (issue 689). Two notes
there name a territory that the label's routing did not have. C2 note 8 and C4 note 3 make Mitchell's
`indonesia` output Java and Madura only to 1948, so 175 tonnes rows moved to
[idn-jvm-1800-1949](polities/idn-jvm-1800-1949.md). fao1952's own Java and Madura label matches
Mitchell's 1934-1938 means for cassava, sweet potatoes and soya. C2 note 10 makes `indochina` maize to
1926 exclude Laos and Cambodia, so 11 rows moved to [vnm-1887-1954](polities/vnm-1887-1954.md). Both
moves use unit-scoped relabels in `data/final/source_label_item_corrections.csv`. Claude made the
change; it awaits review in the PR.

## decision-karafuto-cells-off-russia
**Date:** 2026-10-07
**Touched:** KAR-1905-1945, F228-1914-1917, F228-1917-1918, F228-1918-1920, F228-1920-1921,
F228-1921-1940, JPN-1895-1945 (data routing and page text only; no polity row, date or polygon changed)
**Source:** none
**Kind:** decision

**Layer B filed IIA's Karafuto Prefecture under `russian federation`, and now Karafuto has a
polity.** [Issue 422](https://github.com/eduaguilera/whep-polities/issues/422) showed that layer-B
iia `russian federation` carries raw `japan: karafuto prefecture` values. In 1918 they are the whole
Russian record: rye reads 7 ha against 9,993,626 in 1917. PR 707 created
[kar-1905-1945](polities/kar-1905-1945.md). Nine rules in `data/final/source_label_item_corrections.csv`
now relabel the 21 cells that are Karafuto's figure alone to it. These are rapeseed 1914, 1917-1918,
1920 and 1922, yarn of true hemp 1916-1918, flax, hemp and rye 1918, and eggs 1931-1935. For those
cells the raw Russian labels have no row. Before and after a re-run of stage 01, exactly 21 rows
change polity (F228-1914-1917 3, F228-1917-1918 3, F228-1918-1920 8, F228-1920-1921 1,
F228-1921-1940 6) and the value total is unchanged. F228-1918-1920 is left with no layer-B rows,
which matches the source.

Karafuto's value is also summed inside 44 more Russian cells. A relabel cannot split those, so they
stay where they are; the largest share is 0.43%, and `data_errors.csv` counts them. The Japanese
Empire's constructed polygon does not contain southern Sakhalin, although its CSV note says it does.
This is recorded on [jpn-1895-1945](polities/jpn-1895-1945.md) and listed as polygon work in issue 422.

Signed off by: Claude (Claude Code), issue 422; pending review in its pull request.

## ingest-harmonize-audit-polities
**Date:** 2026-10-01
**Touched:** MYS-JHR-1909-1946, MYS-KDH-1909-1946, MYS-KTN-1909-1946, MYS-PLS-1909-1946, MYS-TRG-1909-1946, MYS-PRK-1909-1946, MYS-SGR-1909-1946, MYS-NSN-1909-1946, MYS-PHG-1909-1946, MYS-PNG-1826-1946, MYS-MLK-1826-1946, MYS-LBN-1907-1946, COD-LEO-1933-1962, KWA-1905-1945, NGA-N-1914-1961, NGA-S-1914-1967, GNG-1900-1920, GEI-1892-1916, BIH-1878-1918, CZE-CL-1918-1938, CZE-CL-1938-1945, CZE-CL-1945-1993, IDN-JVM-1800-1949, IDN-BLB-1800-1949, CHT-1949-1950, CHT-1950-2025, IDN-JAV-1800-1949, IDN-MAD-1800-1949, IDN-BAL-1800-1949, IDN-LOM-1800-1949
**Source:** wikipedia-harmonize-audit-2026-10-01
**Kind:** ingest

Twenty-six territories a colleague's harmonized IIA/FAO dataset reports on their own got rows (issue
706): the twelve Malay states and Straits settlements, Leopoldville province, the Kwantung Leased
Territory, the Northern and Southern halves of Nigeria after 1914, German New Guinea before the
mandate, the Gilbert and Ellice protectorate, Bosnia-Herzegovina under Austria-Hungary, the Czech
lands before, during and after the 1938-1945 break, Java with Madura and Bali with Lombok before
1949, and China plus Taiwan from 1949. Every polygon comes from a source already used here or a GADM
4.1 per-country file fetched by `scripts/sources/gadm-4.1/fetch.sh` (MYS, COD); the existing
constructed features are byte-identical. IDN-JAV/MAD and IDN-BAL/LOM are re-edged under the new
unions so a sum counts each island once. Details and the moved rows:
[whep-normalize](sources/whep-normalize.md) § New polities (2026-10-01, second step).

---

## proposal-status-change-splits
**Date:** 2026-10-01
**Touched:** GLP-1816-2025, MTQ-1816-2025, GUF-1816-1946, GUF-1946-2025, REU-1816-1946, REU-1946-2025, GRL-1800-2025
(nothing changed; for human review)
**Source:** whep-normalize
**Kind:** proposal

A polity audit of a colleague's harmonized IIA/FAO dataset asked why the database splits French Guiana
and Reunion at the 1946 departmentalisation (law 46-451 of 19 March 1946) but keeps Guadeloupe and
Martinique, which changed status by the same law on the same day, as single rows, and keeps Greenland
whole across its 1953 integration into Denmark. Measured: each of the four 1946 territories has the
same polygon on both sides of 1946 (GUF and REU: 0.0 km2 symmetric difference between the two rows),
so none of them changed territory. Under `decision-whep-polity-definition` ("a new polity row is
created when the territory changes substantially, not when the legal status of the unit changes") the
GLP, MTQ and GRL pages are right and the GUF and REU splits are not. In practice the database splits
at status changes routinely: **148 of 478** chain links where a successor starts in its predecessor's
end year and both rows carry a polygon join two rows whose polygons differ by under 0.5% (Guam 1950,
Surinam 1954, the US territories at statehood, the Rhodesias and Nyasaland in 1953, Libya 1949 and
1951, and so on). Either the rule or the practice has to give way, and the change is registry-wide
(FAOSTAT areas 69, 85, 87, 135 and 182 are mapped to these codes), so neither GUF/REU are merged nor
GLP/MTQ/GRL split here. Where a split exists the year convention is applied consistently: the 1946
splits give 1946 to the incoming row.

---

## decision-chile-presplit-crop-polities
**Date:** 2026-09-25
**Touched:** CHL-BINB-1976-2025 (new), CHL-LLLR-1976-2025 (new), CHL-BI-1976-2025, CHL-LL-1976-2025,
CHL-NB-2018-2025, CHL-LR-2007-2025, CHL-OTR-1976-2025
**Source:** juan-subnational, gadm-4.1
**Kind:** decision

**Applies proposal-indicator-scoped-aliases.** Two constructed polities hold the pre-split regions
whose ground the panel's Chilean crop series report in every year:
[chl-binb-1976-2025](polities/chl-binb-1976-2025.md) (Biobío ∪ Ñuble, GADM `CHL.6_1` + `CHL.13_1`,
37,133 km² as shipped) and [chl-lllr-1976-2025](polities/chl-lllr-1976-2025.md) (Los Lagos ∪ Los
Ríos, `CHL.9_1` + `CHL.10_1`, 66,448 km²), both built in `constructed/build.py`. Every rule for the
two units is split into five indicator-scoped rules: `area`, `production`, `yield` to the new rows,
`landuse` and `livestock_stock` on the post-split regions. 40 scoped rules; 9,573 panel crop rows
move (5,045 `CHL-BI`, 4,528 `CHL-LL`), none of any other indicator or unit. Whole and parts are
registered as partitions with `separate_series`: the indicators are disjoint, and Ñuble and Los Ríos
have no crop row, so nothing is averaged. WHEP must merge eduaguilera/whep#1294 before it re-syncs
past this change. No human has signed off; written by Claude.

## proposal-indicator-scoped-aliases
**Date:** 2026-09-25
**Touched:** CHL-BI-1976-2025, CHL-LL-1976-2025
(mechanism only; no alias, polity row, date or polygon changed)
**Source:** juan-subnational
**Kind:** proposal

**A panel unit's indicators can be two territories.** The subnational panel's `CHL-LL` reports its
crops (area, production, yield) for Los Lagos + Los Ríos in every year and its landuse and livestock
for Los Lagos alone, under one unit id and one name; `CHL-BI` is the same with Ñuble
([chl-ll-1976-2025](polities/chl-ll-1976-2025.md), [chl-bi-1976-2025](polities/chl-bi-1976-2025.md)).
The alias key was (label, source, years), so no rule could route them apart. The registry and the
published alias map now carry an optional `indicator` column, blank = any, the convention
`source_label_item_corrections.csv` uses for its scope.

**Proposed, not applied:** a pre-split polity for each (Biobío ∪ Ñuble, 37,129 km²; Los Lagos ∪ Los
Ríos, 66,431 km², composed from the GADM features already bound) and crop-scoped rules routing the two
units' `area` / `production` / `yield` there. It waits on the composed polygons, which are built into
the shared geodata, and on WHEP's consumer reading the column (eduaguilera/whep#1294). No human has
signed off; written by Claude.

## decision-unit-scoped-label-corrections
**Date:** 2026-09-25
**Touched:** RVN-1954-1975, F237-1954-1975, SYR-1920-1922, SYR-1922-1946, SYL-1920-1944
(data routing only; no polity row, date or polygon changed)
**Source:** none
**Kind:** decision

**Sometimes a label's item carries two territories that only the table separates.** Mitchell
prints Vietnam's 1954-1974 crop OUTPUT (C2) in separate North and South columns, and layer
B's `viet nam` rice and maize tonnes for 1955-1960 are the two summed. The same label's
AREA (C1) is footnoted "South Vietnam only from 1954 to 1974". Mitchell's Syria wheat and
barley OUTPUT is footnoted "Including Lebanon to 1940" (C2 note 17), and its AREA is not.
The item-scoped correction table keyed on (source, label, item, years), and those keys are
the same for the output and area rows. So an item rule would have moved the correct area
rows along with the wrong output rows
([issue 688](https://github.com/eduaguilera/whep-polities/issues/688)).

`data/final/source_label_item_corrections.csv` now has two optional scope columns, `unit`
and `indicator`. **Blank means any**, so the 55 earlier rules select exactly what they did
before. Four new rules are scoped `unit=tonnes`. 12 Vietnam output rows move from
[rvn-1954-1975](polities/rvn-1954-1975.md) to [f237-1954-1975](polities/f237-1954-1975.md).
In the PDF, each of the 12 cells equals North plus South to the digit. 42 Syria output rows
move from [syr-1920-1922](polities/syr-1920-1922.md) (4) and
[syr-1922-1946](polities/syr-1922-1946.md) (38) to
[syl-1920-1944](polities/syl-1920-1944.md). Mitchell's own `lebanon` label is the control:
it has no wheat or barley output, and its wheat area begins in 1941. 54 rows move in all.
The value total by unit is unchanged, and no row gains or loses a polity.

Signed off by: Claude (Claude Code), issue 688; pending review in its pull request.

## decision-item-scoped-label-corrections
**Date:** 2026-09-24
**Touched:** CAP-1800-1895, CAP-1895-1910, NAT-1843-1895, NAT-1895-1910, ZAF-1910-2025,
TNGU-1949-1975, NNG-1949-1963 (data routing only; no polity row, date or polygon changed)
**Source:** none
**Kind:** decision

**Some sources file one item of one territory under another territory's label, and an
alias cannot say so.** An alias maps (label, source, years) to a polity, with no item
dimension. [Issue 675](https://github.com/eduaguilera/whep-polities/issues/675) recorded
three cases where the same label and years carry two territories. Mitchell's pre-Union
`south africa` sugar cane is Natal's crop, on a label that routes every other pre-1910
item to the Cape. Mitchell's 1945-1957 `natal` horses are South Africa's national series.
fao1952's two 1951 `New Guinea` land-use rows filed under ASIA are Netherlands New Guinea's.

The issue named re-labelling the rows upstream as the clean fix, and that is the mechanism
chosen. `data/final/source_label_item_corrections.csv` holds one rule per
(source, source_label, item, inclusive year range) with the `correct_label` to use.
`01_match_and_findings.py` applies it after the OCR spelling corrections and before
matching, so the ordinary alias and year-containment rules route the rows. It follows the
OCR table's precedent (issue 552) rather than naming polities directly. There is then
still one routing authority: the sugar-cane rows reach
[nat-1843-1895](polities/nat-1843-1895.md) before 1895 and
[nat-1895-1910](polities/nat-1895-1910.md) after it because that is where `natal`
resolves. Each rule also records its `polity_code` for consumers that do not run this
matcher. `scripts/validate_label_item_corrections.py` fails if the two ever disagree, if
rules overlap or chain, if a target is dead, or if a rule is redundant. Where layer B is
present, it also fails if a rule's row count drifts or a relabelled row collides with a
cell the corrected label already has.

100 rows move and the value total is unchanged: 67 + 24 Mitchell sugar-cane rows and one
IIA 1909 raw-sugar row leave the Cape for Natal, 6 Mitchell horse rows that were unrouted
now reach [zaf-1910-2025](polities/zaf-1910-2025.md), and 2 fao1952 land-use rows move from
[tngu-1949-1975](polities/tngu-1949-1975.md) to
[nng-1949-1963](polities/nng-1949-1963.md). The evidence for each rule is structural, not
magnitude alone, and travels in the table's `evidence` column. The horse rule rests on an
independent source: fao1952's own `Union of South Africa` horse column reads 778 thousand
at 1937, equal to Mitchell's national figure, and 679 thousand at 1950, equal to the
`natal` label's 1949 value. The 1957 `natal` pig row is not relabelled and stays unrouted.
`validate_stated_areas.py` applies the same rule to the fao1952 `use total` statement, so
its baseline entry explaining the TNGU divergence is removed.

Signed off by: Claude (Claude Code), issue 675; pending review in its pull request.

## convention-period-rows-are-a-second-time-axis
**Date:** 2026-09-01
**Touched:** none (documents an existing convention; no polity row changed)
**Source:** none
**Kind:** convention

**A period row is not a dated row, and reading one as the other has now caused
five separate mistakes.** `iia` publishes 6,163 multi-year averages and
`fao1952` 3,702, as rows with a NULL `year` and a `period` label such as
`1934-1938`. Nothing else in the panel has them.

The trap runs in both directions, which is why it kept recurring. Filtering or
grouping by `year` silently DROPS them — that is how
`iia-tobacco-implausible-magnitudes` recorded "40 of the 607 iia tobacco rows"
when layer B holds 893, and how [issue
414](https://github.com/eduaguilera/whep-polities/issues/414)'s "629 layer-B
zeros" missed 152 more, 146 of them in the very volume that issue is about.
Displaying them beside dated rows silently MERGES them — that is how [issue
443](https://github.com/eduaguilera/whep-polities/issues/443) read
`united states / sugar` as carrying 1938 twice, at 2,153,800 and 361,500, when
the second figure is the `1934-1938` average and the series is an ordinary
dated succession once it is set aside.

Two further instances: [issue
411](https://github.com/eduaguilera/whep-polities/issues/411) describes its
collision at dated 1937 while 84 of the 90 rows carry `period = 1934-1938`, and
[issue 310](https://github.com/eduaguilera/whep-polities/issues/310)'s straddle
count was first published against an inclusive `end_year`.

**A period label also names its yearbook EDITION.** Across the IIA extract's
42,587 multi-year rows there are seven period labels, each printed by exactly
one volume, so `period` attributes a row to its edition with no crosswalk and no
value matching. `1928-1932` covers years entirely before 1934 yet comes from the
late `iia_1938_39`, so a screen keyed on the years in a label attributes those
rows to the wrong volume.

Recorded in `wiki/README.md` under "Period rows: data with no year", beside the
year convention it is most often confused with. Like [issue
131](https://github.com/eduaguilera/whep-polities/issues/131) before it, the
rule was known in individual issues and stated nowhere central.

## decision-faithful-territory-for-reporting-units
**Date:** 2026-08-31
**Touched:** DEU-1800-1866, DEU-1866-1871, DZA-1902-1919, F51-1938-1945,
RWB-1922-1962, AZE-1991-2025, IND-1914-1937, SER-1918-1945 (none edited — this
entry records the rule, not its application)
**Source:** none
**Kind:** decision

**Data attaches to a faithful polity.** [Issue
400](https://github.com/eduaguilera/whep-polities/issues/400) consolidated nine
separately-investigated cases that all ended in the same sentence — the data is
correctly identified and there is no polity to route it to — and asked whether
this database admits polity rows for reporting units that were not sovereign
states. It does. The owner's answer, verbatim:

> the idea is the data is attached to a faithful polity. if the territory is
> clearly different, we need a polity for that territory, thats another basis of
> this project, so write that down. if its not clear, of course small
> approximations make sense, but for the one you mentioned its clear we need a
> separate territory defined.

So the rule, now stated in `wiki/README.md` under *Data attaches to a polity
whose territory the data describes* and as agent rule 8: a polity row exists for
the territory the numbers were collected on. **A reporting unit does not have to
have been a sovereign state to get a row** — a customs union, a colony's civil
zone as distinct from its military territory, an occupation administration, a
constituent republic of a federation, a sub-federal territory inside a trust
territory all qualify if production or trade statistics were collected on them.
Small approximations are acceptable and should be recorded as such
(`polygon_status: proxy`, `polygon_vintage_drift`). A **clear** mismatch is not:
the yearbooks' three Algerian civil departments are 575,511 km² against
`DZA-1902-1919`'s 2,442,844 km² including the Sahara, a 4.2× per-km² error, and
that is the case the answer names as clear. This is the companion to
`decision-whep-polity-definition` (2026-04-11): that rule says a polity is a
territory rather than a legal state, and this one says the *data's* territory is
what a row has to match.

The consequence for the ~840 rows issue 400 counted is that they are no longer
blocked on a definition question. Each of the nine becomes an ordinary
polity-creation task — and therefore a **structural change**, subject to the
eleven-step checklist in `pipelines/polity-autoimprove/README.md`, because
creating these rows silently re-routes the data that currently matches the
larger polity. What is explicitly *not* licensed by this entry is bulk creation:
each row still needs a page with sourced territorial extent, and several of the
nine have a documented area from the source itself (IIA states 575,511 km² for
northern Algeria) that the page should declare and cite rather than read off a
polygon (issue 195). Nothing was created here; this entry is the rule only.

Signed off by: Catalin Covaci. Written up by Claude (Claude Code), issue 400.

## decision-chl-pre-1884-clip-at-24s
**Date:** 2026-08-17
**Touched:** CHL-1810-1884
**Source:** cshapes-2.0
**Kind:** decision

**The polygon this row lacked was its own successor's, clipped at a treaty
parallel — and the parallel was already written on the page.** `CHL-1810-1884`
received 168 layer-B rows with no geometry, the largest block in
[issue 155](https://github.com/eduaguilera/whep-polities/issues/155)'s class, and had
been left empty deliberately: a `Decisions` entry, merged issue #158, and
`validate_data_without_geometry`'s baseline all agreed. All three were arguing about
which SOURCE to attach — #158 rightly declined Cliopatria's 313,424 km² step because
a 2.4× jump at 1884 would encode the CShapes-vs-Cliopatria treatment of Patagonia as
a territorial event — and none noticed that the convention objection is an argument
for STAYING inside CShapes. There is no pre-conquest CShapes *feature*, but there is
a pre-conquest *boundary*: the 1866 Treaty of Mutual Benefits, reaffirmed in 1874,
fixed the Chile–Bolivia border at 24°S, and Tarapacá, the Bolivian Litoral and the
administered Tacna–Arica all lie north of it. So the 1883–1884 annexation is a clip,
not a different source.

Built as `constructed/CHL-1810-1884`: CShapes 155's 1886-1899 step (746,276 km²)
clipped south of 24°S = 600,669 km², less Easter Island (179 km², annexed September
1888) = **600,490 km² published**. Corroborated to 0.03% by independent arithmetic
(modern Chile 756,096 − Tarapacá 42,226 − Antofagasta 126,049 **+ Taltal 20,405**,
scaled onto CShapes' base = 600,325). The 1884 step is now 1.24×, which is the
annexation. Two figures in the trail were wrong and are corrected on the page: it had
asserted ~240,000 km² annexed and estimated the row at ~516,000–520,000, where the
measured territory north of the parallel is 145,607 km²; #158's ~180,000 is too large
for the same reason. `polygon_status: proxy`, for the EASTERN edge — the 1886 step
postdates the 1881 Patagonian boundary treaty, so the polygon understates Chile's
claims for 71 of the row's 74 years, recorded as `oq-pre-1881-patagonian-claims` and
not fixed. See [chl-1810-1884](polities/chl-1810-1884.md).

## gate-coexisting-overlap-tail-pinned
**Date:** 2026-08-17
**Touched:** (none)
**Source:** none
**Kind:** decision

*Recorded by Claude (Claude Code) working the remaining half of issue 143; every figure
re-measured against `data/final/polities_database.gpkg` today. Not human-signed-off. No
polity row, polygon, date, status or alias changed. This entry adds a GATE and decides
nothing about disputed ground.*

**The prior entry (`decision-nested-subpolity-polygons-are-gross`, 2026-08-14) argued that
no tolerance could be written yet.** Its reasoning was that a tolerance has to be wide
enough to swallow class 1 — 267,078 km² of Western Sahara — and then it means nothing. That
holds for a tolerance expressed in km². It does **not** hold for a tolerance expressed as a
share OF THE SMALLER POLITY plus a per-pair enumeration, which is what
`scripts/validate_coexisting_overlaps.py` now does, and the same entry's own measurement is
what makes it work: class 3 tops out at **1.07%** (`MMR-1885-2025`/`THA-1909-2025`), the
Saudi–Yemen frontier is **6.58%** of Yemen, and every disputed or nested pair is **14.1% or
more**. The classes provably do not touch anywhere between ~1.1% and ~6.5%, so a **10%**
threshold separates "two sources disagree about where a border runs" from "two rows claim
the same territory" without anyone deciding which row owns anything.

**Re-measured today, unchanged from the prior entry to within 0.03%:** 188 coexisting live
real pairs overlap by >1 km² in 2015, **331,319 km²** total. Issue 143 said 188 /
331,429 km²; the orchestration note that reopened it said 202 pairs / 331,329 km². The pair
count is **188** on the stated population (live, `polity_type != "aggregate"`, geometry
present, >1 km²); including aggregates gives 297 pairs and 10.86 Mha, which is federation
polygons containing their own members by definition and is not what the issue measures.
`SAU-1924-2025`/`YEM-1990-2025` measures **29,828.3 km²**, not the 29,918 km² the issue
listed — 0.3% out, the only figure of the issue's ten that does not reproduce exactly.

**What the gate asserts**, at 1990, 2000, 2010, 2015 and 2020:

- **13 substantial pairs** (≥10% of the smaller) are each named with a class. Class 1 stays
  **OPEN** and is listed rather than accepted: `disputed` (`ESH`/`MAR` 267,078 km²,
  `ISR`/`PSE` 6,150 km²) and `occupation` (`IDN-1976-2002`/`TLS-1800-2025` 14,951 km², in
  the 1990 and 1995 slices only — Timor-Leste's row runs through the annexation that
  Indonesia's row also covers). Class 2 is the settled gross-polygon convention:
  `ESP`/`ICN`, `CHN`/`HKG`, `CHN`/`MAC` (6 km², 19.2% of Macau), `ITA`/`SMR` (9 km², 14.1%
  of San Marino), `F228-1945-1991` over four Soviet republics, `TTPI-1947-1994` over two
  Pacific successors. An unlisted substantial pair fails the gate; a listed pair that stops
  overlapping substantially also fails, so a resolved pair cannot leave an inert pin behind.
- **5 sliver pairs above 2,000 km²** are pinned by SIZE ±5% (`SAU`/`YEM` 29,828.3,
  `MMR`/`THA` 5,458.7, `CHN`/`MMR` 4,845.5, `IND`/`NPL` 2,529.3, `CHN`/`NPL` 2,332.8), so a
  border drifting further apart is reported even though the pair is already known.
- **The tail** — everything else, ~146–177 pairs, **5,160.5 km² at 2015** — is a per-year
  budget. Growth above 1% fails; shrinking more than 10% fails too, so a reduction must be
  re-pinned rather than silently protected.

**Left open, deliberately.** Class 1 is still undecided and this entry does not decide it:
whether the `ESH`/`MAR`, `ISR`/`PSE` and `IDN`/`TLS` overlaps are netted, split by control,
or left explicit remains a territorial judgement for a human. The cell over-claim itself is
therefore **not** fixed — 544 of 68,549 half-degree cells still claim more than they
contain, 30.73 Mha in excess, and eduaguilera/whep#514's first acceptance criterion stays
unsatisfiable until class 1 is settled. What has changed is that the part which is nobody's
decision can no longer grow unnoticed, and the part which IS a decision is enumerated with
its class instead of hiding inside an aggregate number.

**Pre-1990 years are NOT checked, and that gap is named rather than hidden.** The 1925
slice has 50 substantial pairs totalling 11.46 Mha (`AOF`/`MLI`, `AEF`/`TCD`, `ALK`/`USA`
and so on), every one of them the gross-polygon convention at colonial scale. Enumerating
50 federation/member pairs per year here would restate `validate_spatial_containment.py`'s
container list in a second place, where it would rot. The consequence: a NEW pre-1990
whole-territory mis-binding is not caught by this gate — it is caught by
`validate_shared_polygons` if the polygon is shared, by `validate_composition_sums` if the
pair sits inside a documented federation, and by `validate_polygons` if the area is
recorded.

> **Correction, 2026-08-21.** The figure above is wrong by 100x. The 1925 slice totals 11.46
> **million km2**, i.e. **1,145.68 Mha** — "11.46 Mha" would be 114,600 km2, smaller than the
> single pair `AOF-1895-1960`/`NER-1922-1947` at 1,181,744 km2. The repo's convention is
> km2 x 100 (issue 143's headline reads `331,429 km2 (33.14 Mha)`). The error understated the
> exposure this gate deliberately excludes by two orders of magnitude, making it read as a third
> of issue 143's 2015 figure when it is about 35x larger. The gate's own docstring and the README
> row were corrected; this entry keeps its original wording with the correction appended rather
> than being rewritten.


**The self-test case is a partial overlap on purpose**, because that is the class no
existing gate reaches. Shifting `NPL-1816-2025`'s polygon one degree north puts 54.9% of
Nepal inside China's polygon; measured against a freshly mutated copy,
`validate_shared_polygons` exits 0 without naming NPL (its size filter discards a 65×
mismatch before computing an IOU of 0.0086) and so does `validate_polygons` (a rigid
translation moves the area by 0.1%). The new gate fails and names it.

## ingest-federico-tena-through-00-intake-issue-26
**Date:** 2026-08-17
**Touched:** none
**Source:** federico-tena-2019
**Kind:** ingest

**Federico-Tena is the second independent dataset through `00_intake.py`, and it
routes far worse than layer B — which is the finding, not a failure.** Issue 26
asked for the onboarding and predicted the payoff ("a source with a different
provenance will find different gaps"). It was right. `00_intake.py` needed no
change; the whole cost was
[prepare_federico_tena.py](../pipelines/polity-autoimprove/prepare_federico_tena.py),
which turns the staged xlsx into one row per (polity, series, year) — 48,569 rows,
243 polities, 1800–1940 — plus 167 rows carrying the one magnitude the source has,
the 1913 population.

Measured 2026-08-17: **32,870/48,569 rows routed (67.7%)**, **270 assertions** (240
pending, 30 `banked_legacy` inherited from layer-B label verdicts), **76 labels that
never route at all** (9,822 rows) and **66 that route but observe years their
candidate's chain does not cover** (5,877 rows). Layer B measured the same way the
same day — label only — routes **88.9%** of 192,670 rows. The 76 unrouted labels
split into alias gaps against polities WHEP already has (`Dutch Guayana` →
`SUR-1886-1954`, `Gold Coast` → the GHA chain, `German East Africa` →
`TAN-1891-1920`, `Zanzibar` → `ZNZ-1890-1963`) and territories WHEP has no row for
at all: the six Trucial sheikhdoms that reported separately, the Central Asian
khanates (Bukhara, Khiva, Kokand), Tibet and Sikkim, the Straits Settlements and
Federated Malay States, the Chinese leased territories, the pre-Confederation
Canadian provinces, and the Boer republics (`CAP-1800-1895` exists; Orange Free
State and Transvaal do not).

Also measured while preparing the input, and recorded on the source page:
`data/external/federico_tena/polities.csv` is a **lossy** extract of the xlsx —
`population_end` and `population_estimate` are empty in all 243 rows, and the
sheet's 1913-population and "Trade sample serie included" columns are missing
entirely. The prep script therefore reads the xlsx. Nothing on the page is
withdrawn; the CSV is right where it is present.

**Nothing was applied to the database.** No alias row, no new polity, no re-dating
rests on this source: the 240 pending assertions are unverified, and verification is
agent work through `verify_assertions.workflow.js` + `apply_verdicts.py`. That, and
the judgement of which unrouted reporting units deserve a WHEP row, are named as
open on [federico-tena-2019](sources/federico-tena-2019.md).

## banked-legacy-tier-is-a-live-catch-all-issue-8
**Date:** 2026-08-17
**Touched:** (none)
**Source:** none
**Kind:** decision

**Issue 8 asked for the 155 `banked_legacy` assertions to be re-verified and
described them as "the small-row tail". Re-measuring the tier first says the
premise is wrong on both counts, and the reason it is wrong is the more important
finding.**

Re-running `00_intake.py` over consolidated layer B (190,529 rows after the
aggregate filter, 1,073 assertions) gives **158** assertions in the tier, not 155,
carrying **4,635 rows** across **89 labels** and four sources (`fao1952` 90,
`mitchell` 32, `iia` 27, `juan` 9). None of the 158 keys appears in any
`state/verdicts_*.json` or among the 148 keys in `verdicts_applied.jsonl`, so the
issue is right that none of them was ever verified at assertion level.

But the tier is not a small-row tail. Its largest member is
`serbia|iia|1920-1944` at **573 rows** — larger than most of the chunk-1 legacy
assertions it was supposedly the remainder of — followed by
`canada|fao1952|1949-1951` (274) and `niger|mitchell|1922-1946` (151). The
explanation is in the branch that assigns the status: the ledger lookup falls back
from the full assertion key to the **bare label**, so `banked_legacy` was never a
closed set of pre-assertion-era rows. It is a **live catch-all**. Any assertion
whose full key is absent from the ledger inherits "already reviewed" from a
bare-label row, *including segments that did not exist when the label was
reviewed* — `serbia` was banked at label level on 2026-07-02, and the
`SER-1918-1945` segment this key routes to postdates that review. This is exactly
the mechanism the retired-polity bug hid behind: `ARG-1800-2025`,
`GRC-1919-2025`, `F248-1920-1991` and 18 others absorbed 7,359 rows while every one
of those assertions read as banked.

**Decision.** The branch now yields `reopened` — with a note naming the covering
bare-label ledger row — instead of a terminal `banked_legacy`. The verification
workflow selects on `pending`/`reopened`, so the 158 enter the ordinary backlog by
construction and the catch-all is closed: a future re-span can no longer be
absorbed by a label somebody glanced at in June. Against the ledger at HEAD the
status counts before any verdict were `pending` 778 / `reopened` 176 (the 158 plus
18 ordinary reopens) / `banked` 119.

**Verification, chunk 3: 65 of the 158, at assertion level.**
`state/verdicts_legacy_chunk3.json` records **51 confirms** and **14
`uncertain`**, taking `banked` from 119 to 170 and the tier from 158 to **107** (93
never examined, plus the 14 that were examined and could not be decided). The 51
are two families. Forty-three are exact-territory insular and colonial units whose
borders did not move inside the observed span, corroborated numerically wherever
the bundle allowed it: Alaska's population row of 70 thousand against the 1939
census count of 72,524; the Faroes' 29 thousand, which fixes `Denmark: the Faeroes`
as the islands and not a Denmark-plus-Faroes aggregate; Portuguese India's 624
thousand against 637 thousand in 1950; Portuguese Timor's 456 thousand against the
1950 census 442 thousand; the Falklands' 615 thousand sheep and 2 thousand t of
greasy wool; Bechuanaland's 1,027 thousand cattle; Spanish Guinea's 15 thousand t
of Fernando Poo cacao. The other eight are aggregates confirmed **best_available**
with an explicit double-count note rather than `verified_equal` — `british west
indies`, `british west indies leeward islands`, `gold coast`, `british togoland`,
the two spellings of `gold coast and british togoland`, `french oceania` (which
shares its polity with its own component island `makatea`) and `united states and
dependent territories`. Nothing was confirmed `verified_equal` on a draft wiki page
alone; where a series was implausible the assertion was downgraded rather than
dressed up (`falkland islands|iia`, `british borneo north borneo`, `cape verde
islands`).

**The 14 that could not be decided share one cause, and it is not in the issue.**
A polity can receive **two or more nesting levels of the same territory from the
same source**, so any aggregation over `polity_code` either sums a whole with its
own parts or reads a cell holding two incompatible values. Routing all 189,839
matched layer-B rows through the assertion segments and grouping on
`(polity_code, source, item, indicator, year, unit)` finds **52 such cells holding
110 rows**, and **none of the colliding values are equal** — so this is not
duplicate ingestion but genuinely different series landing on one key. The worst
are PNG-1949-1975 with 18 rows from `papua` + `new guinea` (FAO kept reporting the
two component territories separately after the 1949 union), CHN-1949-1950 with 13
and CHN-1947-1949 with 12 from `china` + `china 22 provinces` + `china manchuria`
— and the land-use rows prove those last two are disjoint, 507,182 against 106,930
thousand ha, i.e. ~5.07M km² of China proper against ~1.07M km² of Manchuria —
FID-1887-1954 with 10, KOR-1948-2025 with 10, DEU-1920-1938 with 9 from `germany` +
`germany western` + `germany berlin` **for 1937 alone**, which leaves the Reich
polity carrying three mutually incompatible 1937 population values including
Berlin's 4,284 thousand against a Reich total near 67 million, JPN-1895-1945 with 8
from `japan` + `palau`, and GBR-1921-2025 with 8 from `united kingdom` + `united
kingdom great britain`, where the narrower label excludes Northern Ireland. Logged
as `layerb-nested-reporting-levels-one-polity` (`pending_audit`) — the generalised,
quantified form of the single-label `united-states-california-double-count` row
already in the file. Each quarantined verdict names the missing segment where one
exists: MAN-1945-1950 already covers 1945-1949 Manchuria; TNGU-1920-1949 and
TPAP-1906-1949 stop at the 1949 union; BRL-1938-1945 and WZO-1938-1949 both start
in 1938, so the 1937 Berlin and western-zone rows have no target at all; and the
Caroline Islands have no polity for the 1914-1920 Japanese occupation
(GCAR-1899-1914 → CAR-1920-1945), which is why Palau's phosphate lands on the whole
Japanese Empire. No polity, polygon or alias is changed here.

Issue 8 therefore stays open for the remaining 93, with its arithmetic corrected,
its tier no longer invisible, and its largest structural obstacle named.

**One blocker for that pass, recorded as a data error, not fixed here.**
`magnitude_continuity` is one of the protocol's checks, and for the tier's 27 `iia`
assertions — the largest among them included — it cannot be applied: `iia`
magnitudes in layer B are not on a common scale. Median wheat production in
`tonnes` across 26,175 `iia` rows reads canada 756,867, denmark 690,589, sweden
497,275, germany 293,228, france 101,145, netherlands 1,103. Denmark and Sweden are
plausible interwar figures; France (~8 Mt), Germany (~4–5 Mt), Canada (~10–14 Mt)
and the Netherlands (~150 kt) are one to two orders low, so no single divisor
explains it. Areas are affected too — 1930-1938 median wheat area is 125,800 ha for
the Russian Federation against 58,000 for Serbia, a ratio of 2.2 where the real one
is ~90 — and the scale flips *within* one series (Serbia wheat area 58,000 ha for
1934, 17,000 ha for the 1934-1938 average). Logged as
`iia-layerb-magnitude-scale-inconsistent` (`pending_audit`) in
`state/data_errors.csv`; it is an ingestion question for the layer-B consolidation
and carries no territorial consequence. Until it is answered, a verifier must not
read `iia` staple magnitudes as evidence of reporting scope.

Signed off by: Catalin Covaci.

## decision-company-era-india-quantified-not-split-issue-11
**Date:** 2026-08-17
**Touched:** IND-1800-1886
**Source:** cliopatria-v0.1.3
**Kind:** decision

**Corrects [decision-split-india-at-1886](log.md#decision-split-india-at-1886) on
one point and closes issue 11 without re-periodising.** That entry, and the page,
said "neither source has an East India Company feature". Cliopatria has one. It is
not under `British Raj` (which does begin in 1859) but under the polity named
**`British Empire`** — the direct-rule member of the `(British Empire)` container —
with features from **1794 to 1858**.

So the back-projection can be measured instead of merely admitted, and it is
large. Clipping both the Company-era features and the polygon
[ind-1800-1886](polities/ind-1800-1886.md) actually publishes to the same box
(66-101°E, 5-37°N, Ceylon envelope removed): **916,568 km² in 1800 against
3,961,111 for the 1880 base — the published polygon is 4.32× too large at the
start of the span**, closing to 52% by 1820, 69% by 1840, 90% by 1850 and 99% at
1859. The issue's description of the defect was right; it just left the size of it
open, and the size is a factor of four.

**The row is nevertheless not split, on three measurements.**

First, **nothing is affected**. WHEP's consolidated layer B starts at 1885; its
earliest India observation is one row for 1885, and that single row is also the
only row in the corpus matched to this polity. No datum touches the 1800-1859
back-projection, and the one that exists sits five years from the polygon's 1880
vintage, inside 1% drift.

Second, **the pre-1859 series does not join the post-1859 one**. Point tests:
`British Empire` @1856 excludes **Hyderabad** (~214,000 km²) and **Delhi** (still
inside Cliopatria's `Mughal Empire`, which runs to 1858); `British Raj` @1859
contains both. WHEP's British India includes the princely states, as the 1880 base
does, so chaining the two would publish a spurious ~590,000 km² step at 1859 that
is a change of source coding, not of territory.

Third, **the features fail this repo's own validity budget**. Summing each
feature's parts against their union, in the same box, leaves **678,017 km² of
self-overlap in 1820 (24.1%)**, 689,303 in 1840 and 512,204 in 1856 — all of it
inside India. Repairing the raw features moves 4.3-23.8% of their area;
`build.py`'s `_valid()` budget is 0.1%, so it refuses them rather than guessing.

The issue's suggested workaround — British India as the subcontinent minus the
still-independent polities, per year — is therefore both unnecessary and worse:
Cliopatria's `Talpur Dynasty` (Sindh) runs to **1863**, twenty years after the
1843 conquest, and its `Sikh Empire` ends in **1841**, eight years before the
Punjab annexation, so the difference would inherit both errors.

`polygon_status` stays `polygon_vintage_drift`, which is what it is. The page now
carries the year-by-year table, the scope discontinuity and the overlap figures,
and names the trigger that reopens the question: **any ingest of India data before
1885**, at which point the approximation stops being free and will need a source
outside Cliopatria. Nothing generated changed — this is a documentation entry.

Signed off by: Catalin Covaci.

## decision-create-gto-1884-1920
**Date:** 2026-08-17
**Touched:** GTO-1884-1920, BTL-1920-1957, FTO-1920-1960
**Source:** biger-1995, wikipedia-french-africa-mandates-2026-08-13, wikipedia-german-empire-2026-04-11, cshapes-2.0
**Kind:** decision

*Recorded by Claude (Claude Code) working issue 171; every figure measured against the repo.
Not human-signed-off.*

**Created [gto-1884-1920](polities/gto-1884-1920.md) — German Togoland, the undivided colony.**
[btl-1920-1957](polities/btl-1920-1957.md) and [fto-1920-1960](polities/fto-1920-1960.md) both
declared `predecessor: GTO-1919-1922`, a code naming no row: two of the nine dead targets
baselined in `validate_chain_integrity` (issue 135), and the reason issue 171 listed TGO among
the families whose earliest row has nowhere to walk back to. The entity is real, and its
polygon was already computable from geometry the repository holds, so the missing-polity
excuse no longer applied.

**The span is 1884-1920, not the 1919-1922 the dead reference named.** Three reasons: a
predecessor here ends exactly where its successors begin, and both mandate rows begin in
**1920**; a 1919-1922 row would **overlap both of its own successors** by two years, which
`validate_period_overlaps` reports; and 1884-1918 would still have had no row, leaving the gap
the issue is about. The transitional years are the last two years of this row instead. The name
is strictly accurate only to 1914 — 1914-1920 was Anglo-French military occupation of the same
undivided territory — which the page states rather than hides.

**Polygon: `constructed/GTO-1884-1920`, `proxy`, 83,724.5 km² measured.** Built as CShapes 2.0
gwcode 461 at 1930 (French Togoland mandate, 57,094 km²) **∪** the existing `BTL-1920-1957`
difference (British Togoland, 26,630 km²); the two are disjoint, so the union is exactly their
sum. It is `proxy`, not `assigned`, because the outline is the **1922 mandate boundary pair**
rather than the 1884-1914 colonial boundary, and it sits **4% below** the ~87,200 km² figure
fto-1920-1960.md records for the German colony. Nothing is missing from the union — both
mandates are in it — the two CShapes outlines are each a little tight, British Togoland alone
being 21% under its ~33,771 km² historical figure, as its own page documents. No source in the
priority stack carries Deutsch-Togoland as a feature: CShapes' Togo coverage starts at the 1922
mandate step and Cliopatria has no Togoland polity.

`iso3_code` is the local code **GTO**, not TGO, following BSS/ITS/BEC: this colony became both
the Togolese Republic and the British Togoland third of Ghana, so calling it TGO would assert
that the German colony was modern Togo, 47% larger than it. Added to
`validate_local_iso_codes_baseline.txt`.

**Measured effect.** Dead chain targets **9 → 7**; broken page links **7 → 6** (both baselines
lowered, with the reason written in). `iso3_successor_map.csv` **5,232 → 5,268 pairs**: TGO goes
**0 → 36** pairs, 1884-1919, all at hop depth 1. TGO 1850-1883 still has no answer, because
nothing models the territory before the German protectorate — that is a genuine chain start,
not a missing edge. The row receives **no data rows**: the pre-1961 input reports "Togo" only
from 1933, inside FTO's span. It exists so the chain is traversable.

**Not done.** `PAK` and `COM`, the other two families
[decision-independence-predecessor-edges-2026-08-13](log.md#decision-independence-predecessor-edges-2026-08-13)
left open, stay open on the same reasoning, re-checked here and unchanged: PAK-1937-1947 is a
sub-territory reported **alongside** IND-1937-1947 (~882k km² against ~4.2M), a containment
relation this schema has no field for, and COM-1946-1975's only candidate is MDG-1882-2025, a
single live row conflating the Madagascar colony with the republic. Nothing new was learned
about either, so nothing was asserted about either.

## morocco-1904-1910-territory-hole
**Date:** 2026-08-17
**Touched:** mor-1904-1911 (new), mor-1800-1904, mar-1911-1958, mor-1904-1956
**Source:** cliopatria-v0.1.3
**Kind:** decision

**Seven years of Morocco were in no live polity row.** `MOR-1800-1904` ends 1904
(exclusive, so it covers through 1903) and `MAR-1911-1958` starts 1911. Nothing
covered **1904-1910**. This entry adds [mor-1904-1911](polities/mor-1904-1911.md)
and re-chains `MOR-1800-1904 -> MOR-1904-1911 -> MAR-1911-1958`.

**Cause, measured.** Not a missing edge: the hole was *opened* by
[morocco-mar-mor-double-count](#morocco-mar-mor-double-count) on 2026-06-24.
`MOR-1904-1956` was superseded as a duplicate of `MAR-1911-1958`, and it was one —
for **1911-1956**. It also held **1904-1910**, which `MAR-1911-1958` does not, and
the supersession retired the row whole. `MOR-1800-1904`'s `successor` was then
pointed straight at `MAR-1911-1958`, which made the chain look continuous while the
spans did not meet.

**Why no gate saw it.** `validate_period_gaps` compares consecutive rows *within a
prefix*, and after the supersession the `MOR` prefix had exactly one live row, so it
had no consecutive pair to compare. The hole falls *between* the `MOR` and `MAR`
families — the cross-family blindness that is the subject of issue 82. It surfaced
in `data/final/iso3_successor_map.csv` instead: modern `MAR` resolved 1850-1903 (54
pairs, all depth 1 via `MOR-1800-1904`) and then nothing until its own rows begin.
Sweeping every non-local ISO3 for that shape — a resolved year, then unresolved
years, then the family's own start — finds **six** codes: `MAR` (1904-1910), `SAU`
(1912-1923), `VAT` (1870-1928), `ZMB` (1905-1910), `BEN` (1894) and `TZA` (1890).
Only `MAR` is fixed here; the other five are not diagnosed and are left open.

**Consequence in the data.** The `French Morocco` alias was clipped from 1904 to
1911 on 2026-08-11 (issue 54) precisely because "NO Moroccan polity covers
1904-1910" — turning an invisible mis-route into a visible gap, on the correct
reasoning that French Morocco did not exist in 1904. That clip stands: its 261
observed rows are **1937-1951** and none of them reach 1904-1910, so no alias
change is needed. What does reach the hole is the lower-case `morocco` label
(992 rows, 1909-1960): **two rows, IIA 1909 and 1910**, both `iso3c = mar`, both
value 0.0 tonnes. Small, but they resolved to nothing and no error was raised.

**Territorial evidence, and the boundary that was not moved.** Cliopatria has a
`Morocco` step **1905-1911** (359,089 km² in ESRI:54009), then no Morocco feature
at all until 1956-1957 — an independent source agreeing that the sovereign
sultanate ends with the protectorate and not in 1904. The step immediately before
it, 1890-1904, measures 359,471 km², so territory is flat to **0.106%** across the
1904 split: 1904 is a diplomatic boundary (the Entente Cordiale), not a territorial
one. The new row binds the 1905-1911 step, which covers six of its seven years.

The row ends at **1911**, not 1912, even though the Treaty of Fez was 30 March 1912
and Cliopatria's step runs through 1911 inclusive. That is deference, not a finding:
`MAR-1911-1958`'s 1911 start is itself unexplained and has carried `oq-1911-start`
since April. Creating a 1911 overlap to satisfy the sources would trade a coverage
hole for the exact cross-family overlap issue 82 complains no gate can see. If
`oq-1911-start` is ever resolved to 1912, both boundaries move together; that is
recorded as `oq-mor-1911-vs-1912` on the new page.

**Deliberately not done.** No change to `MAR-1911-1958`'s span, polygon or matched
rows; no alias edits; no new gate for the cross-family gap shape (the six-code
sweep above is the measurement a future gate would need, but five of the six cases
are undiagnosed and a baseline written now would mostly pin unexplained holes); and
no revisit of the `MOR`/`MAR` prefix duplication, which is the data-model half of
issue 82 and unaffected by this row.

---

## decision-aggregates-are-fixed-lists-issue-48
**Date:** 2026-08-17
**Touched:** ROW-1850-2025, RASI-1850-2025
**Source:** whep-regions
**Kind:** decision

*Recorded by Claude (Claude Code) while working issue 48; every figure was measured
against the repo, not carried over from the issue. Not human-signed-off.*

Issue 48 asked two questions about what a residual aggregate means. **Question 1 — is a
regional "Other" bucket a fixed list or a residual that shrinks? — is answered FIXED.**
The authority is the `polity_code` column of `inst/extdata/harmonization/regions_full.csv`
in eduaguilera/whep, which is what folds CBS and FABIO data into these buckets and still
assigns all eleven of the territories reattributed in issue 39 to one: Faroe Islands to
`REUR`, Cook Islands / Niue / Northern Marianas / Palau to `ROCE`, Bermuda / Guadeloupe /
Martinique to `RLAM`, Réunion to `RAFR`. Their own polity rows exist because FAOSTAT
reports them individually — two reporting systems over one piece of ground. Dropping them
from the unions would leave the polygon describing less ground than the data routed into
it. So no geometry changed, and the consequence is documented instead: consumers must not
allocate aggregate data spatially without deduplicating against the own-data rows.
Measured 2026-08-17, **thirteen** polity rows lie inside ROW's union, not the eight the
issue lists (it missed `FSM-1991-2025`, `MHL-1874-2025`, `MNP-1986-2025`, and the
historical predecessors `BMU-1684-1968` and `REU-1816-1946`), and the overlap is
**9,040 km² of 2,571,894**, against the issue's 7,319 of 2,569,652. Table on
[row-1850-2025](polities/row-1850-2025.md).

**Question 2 — six components claimed by two aggregates each — is one-third fixed.** The
same source table settles `MNP` and `PLW`: it gives `RASI` exactly two members, `IOT` and
`PCI` (Pacific Islands Trust Territory), and files both islands under `ROCE`. Their Asia
Other membership was an artefact of proxying the defunct `PCI` with four islands, two of
which `ROCE` already claimed. Both are removed from `RASI`'s components in
`scripts/sources/reporting-areas/build.py`; the polygon falls 2,128 -> 1,140 km² and the
`PCI` proxy is now `FSM` + `MHL`, about half of the Trust Territory's land area, which is
stated on [rasi-1850-2025](polities/rasi-1850-2025.md) rather than papered over. `ROW` is
unchanged because the islands still enter its union through `ROCE`.
`validate_reporting_areas.py`'s baseline goes **6 -> 4**.

Left open, deliberately: `BES`/`CUW`/`SXM` (`ANT-1961-2010` vs `RLAM-1850-2025`) and `UMI`
(`RNAM` vs `ROCE`). Both need something this builder does not have — the first is a
temporal succession with overlapping spans and would need per-year aggregate geometry; the
second is one indivisible GADM feature that genuinely straddles two regions. Neither is
resolvable by editing a component list, which is why they stay baselined with the argument
written next to them.

## fao1952-population-series-resolved-issue-13
**Date:** 2026-08-14
**Touched:** f248-1920-1947, sac-1935-1947
**Source:** fao1952
**Kind:** contradiction

The FAO-1952 population series was recorded as UNRESOLVED in
`state/source_conventions.csv`: sometimes about a third of true total
population (Yugoslavia "~5.08M", Turkey "~6,086k"), sometimes the total
(Saar 1937 = 821,000), with the Saar's small non-agricultural character
floated as a possible discriminator. Re-measuring against
`consolidated_layer_b.parquet` resolves it, and the discriminator is not
territorial at all. FAO 1952 carries **five distinct population
indicators under one item code** (`r_fao_population_1952_10_18`): total,
agricultural, economically active in agriculture, and the male/female
splits of the last. Layer B separates them in its `indicator` column;
the item code does not, and `00_intake.py` keyed staple medians on the
item code, so the bundle median was taken across incommensurable series.
Yugoslavia 1937 is total 15,722k (1931 census 13.9M, 1948 census
15.77M), agricultural 10,629k, agricultural-active 5,083k — and "5.08M"
is both the agricultural-active row and the median of the five mixed
rows. Turkey's "6,086k" is exactly (5,712+6,459)/2, the midpoint of ten
mixed rows, against actual FAO totals of 16,823k and 20,935k. The Saar's
821,000 is the `population total` indicator, and its agricultural rows
sit under a *separate* label, `France  Saar` — so nothing ever
contradicted anything. Two supporting claims in the old note are false:
the ~⅓ ratio is not uniform (USA 6.5%, Germany 12.4%, Japan 20.2% in
1937) and FAO 1952 has **no** USSR population row (its aggregate reads
`GENERAL TOTAL EXCLUDING THE USSR`). The convention entry is rewritten
as RESOLVED, both pages are corrected, and `00_intake.py` gains an
opt-in `--indicator-col` so a bundle can no longer average unrelated
measures — 80 layer-B item codes carry more than one indicator, so this
was never only about population.

---

## decision-row-boundary-dating
**Date:** 2026-08-14
**Touched:** IDN-1949-1963 (renamed from IDN-1949-1969), IDN-1963-1976 (renamed from IDN-1969-1976), NNG-1949-1963
**Source:** cshapes-2.0, biger-1995
**Kind:** decision

Issue 23 asked for a convention: does a row boundary follow the **source's** date or
the **historical event**? Stated now in
[README §which-date-a-boundary-year-takes](README.md#which-date-a-boundary-year-takes),
in four rules. The short form: the boundary takes the date the territory changed;
between a de facto transfer and its later legal ratification it takes the de facto
one; a change of administering power over unchanged territory is still not a boundary
at all, but absorption of one unit into another *is* one for the receiving unit; and
`polygon_feature_year` is a different field from the row's years and may disagree with
them, which is what makes re-dating affordable without touching geometry.

The convention was not invented for this issue — it was already applied at CAN and
denied at IDN, which is the accident the issue reported. CAN: CShapes dated Canada's
enlargement to the 1948 Newfoundland *referendum*, publishing a 398,094 km² overlap for
calendar 1948; rows re-dated to the 1949 accession (issue 15). IDN: the chain followed
CShapes' `1969-09-17` Act-of-Free-Choice stamp.

**IDN is now re-dated too, and the six-year "source disagreement" turned out not to
exist.** Measured on `data/geodata/cshapes-2.0/CShapes-2.0.shp` in ESRI:54034:

- feature **851** (western New Guinea) has three time-steps — `1949-12-29`,
  `1962-08-15`, **`1963-05-01`** — each **410,361 km²** and **geometrically
  identical** (`shapely.equals` True, symmetric difference 0 km²). CShapes therefore
  *does* date the UNTEA-to-Indonesia hand-over to 1963-05-01, to the day, which is
  Biger's 1963. What 1969-09-16/17 marks is when 851 stops being a separate
  sovereignty unit — a Westphalian fact.
- the polygon a 1963-enlarged Indonesia needs was already in the file: feature 850's
  `1969-09-17` step (**1,877,243.324 km²**) is the **exact union** of its `1949-12-29`
  step (1,466,882 km²) and feature 851 — symmetric difference **0.0 km²**. Three wiki
  pages had asserted that no 1963 polygon existed and that a split was blocked on
  sourcing one. It was not.

So `IDN-1949-1969` → **IDN-1949-1963** (covers 1949-1962, polygon 850@1949 unchanged),
`IDN-1969-1976` → **IDN-1963-1976** (covers 1963-1975, polygon 850@1969 unchanged, now
six years older than its row's start — legitimate under rule 4 and documented on the
page), and `NNG-1949-1963`'s `end_year` goes 1969 → **1963**, which is what its code
said all along. Both old codes are retired with redirects. What moves is 410,361 km²
for 1963-1968: from a row with **zero data rows** in that window (NNG's only data is 3
`fao1952` rows, 1949-1951) to Indonesia, which administered and reported it. Indonesian
data for those years had been sitting on a polygon **21.9%** smaller than Indonesia's
territory.

`validate_code_year_agreement`'s baseline loses its `NNG-1949-1963` entry — the entry
existed *because* this decision was outstanding, and the bidirectional baseline makes
resolving it mandatory rather than optional. `TAN-1922-1964` stays: independence-vs-union
is a different question and this convention does not settle it, since both 1961 and 1964
are dates of real events of different kinds.

Left open, named rather than guessed: whether FAOSTAT's `Indonesia` series reports a
constant modern territory across 1961-2024 (which would leave 1961-1962 mismatched on a
reporting-basis rather than a boundary ground — no FAOSTAT land-area series is committed
here, so it could not be measured), and whether East Timor should likewise move from the
1976 annexation to the December 1975 invasion.

Signed off by: Claude (Claude Code), issue 23.

## decision-nested-subpolity-polygons-are-gross
**Date:** 2026-08-14
**Touched:** esp-1800-2025, icn-1800-2025, chn-1950-2025, hkg-1842-2025, gbr-1800-1921, irl-1800-1921, ind-1947-1949, hyd-1724-1948, esh-1975-2025, mar-1979-2025, isr-1979-2025, pse-1948-2025, sau-1924-2025, yem-1990-2025, srb-2008-2025, kos-2008-2025
**Source:** none
**Kind:** decision

*Recorded by Claude (Claude Code) working issue 143; every figure below was re-measured
against `data/final/polities_database.gpkg`, not carried over from the issue. Not
human-signed-off. No polity row, polygon, date, status or alias changed. Issue 143 asked
for exactly one thing to be decided — the class-2 accounting convention — and argued
against writing a gate before classes 1 and 3 are settled. That is what this entry does.*

**The measurement reproduces.** Live real rows only (`wiki_status` not
retired/superseded, `polity_type != "aggregate"`, geometry present), spans overlapping
2015, pairwise intersection in `ESRI:54034`: **188 pairs overlapping >1 km², 331,319 km²
total** (issue 143 said 188 / 331,429 km²). Against the 0.5° grid: **544 of 68,549
candidate cells claim more territory than they contain, 30.73 Mha in excess, worst ratio
2.0000× at cell (-9.75, 26.25)** in Western Sahara. All four headline figures hold; the
110 km² and 116-cell drifts are 0.03% and 0.17%, from polygon work merged since the issue
was filed. This residual is larger than the 12.72 Mha shared-polygon defect of
eduaguilera/whep#514 and is **not** that defect returning.

**THE DECISION (class 2, nested sub-polity): a polity's polygon is GROSS of the
sub-polities that are themselves rows.** [esp-1800-2025](polities/esp-1800-2025.md) is
Spain *including* the Canaries even though [icn-1800-2025](polities/icn-1800-2025.md) is
its own row; [chn-1950-2025](polities/chn-1950-2025.md) includes Hong Kong even though
[hkg-1842-2025](polities/hkg-1842-2025.md) is its own row; `GBR-1800-1921` includes
Ireland; `IND-1947-1949` includes Hyderabad. This is not a claim about history — the
history is not in doubt — it is an accounting convention, and the one chosen is the one
already in force: `validate_spatial_containment.py` treats these as legitimate
containment and enumerates them. Making polygons net would mean subtracting child
geometry from 103 container rows (the count at `--min-contained 1`, measured today),
silently changing published `polygon_area_km2` across most of the colonial and imperial
rows, and losing the ability to answer "what did this polity administer".

**The consequence a consumer must act on**, because gross polygons are only safe if the
consumer knows they are gross: any area-weighted or per-cell allocation over these
polygons must subtract the coexisting child polygons from each parent first, or it
double-counts the child's territory. The database publishes no net-of-children geometry
and does not intend to. Written into README's "Consuming this database" so it is not
discoverable only from this log.

**Class 2 measured, coexisting in 2015: two pairs, 7,920 km².** `ESP`/`ICN` 7,027 km²
(93.2% of the Canaries) and `CHN`/`HKG` 893 km² (79.2% of Hong Kong). Across all years
the same mechanism covers `GBR-1800-1921`/`IRL-1800-1921` (82,451 km², 97.7%) and
`IND-*`/`HYD-1724-1948` (211,298 km², 100.0% in each of six IND periods).

**Correction — `SRB-2008-2025` / `KOS-2008-2025` is NOT an instance.** Issue 143 lists
it, having taken it from the KNOWN LIMITATION comment in
`validate_spatial_containment.py`. Measured, the two polygons intersect in **0.0 km²**:
CShapes feature 347 for 2008+ already excises Kosovo from Serbia, and `SRB-2008-2025`
does not appear in the container list even at `--min-contained 1`. That comment's own
counts were stale as well — it said 95 / 58 / 33 containers at thresholds 1 / 2 / 3,
measured today they are **103 / 64 / 42**, so the single-swallow blind spot it records is
39 cases and not 37, larger than written. Both corrected in the comment; the gate's
threshold and behaviour are untouched.

**Left open on purpose.**

- **Class 1, disputed ground — 273,228 km² over two pairs, 82% of the whole residual.**
  `ESH-1975-2025`/`MAR-1979-2025` 267,078 km² (99.8% of Western Sahara) and
  `ISR-1979-2025`/`PSE-1948-2025` 6,150 km² (99.1% of Palestine). Both rows in each pair
  are live and both polygons cover the same ground, because this database codes the
  claimant as well as the de facto controller where CShapes codes only the controller
  (recorded in this log under `morocco-mar-mor-double-count`). Whether the overlap is
  netted, split by control, or left explicit is a territorial judgement per pair, and is
  named as open rather than invented here.
- **The Saudi–Yemen frontier — 29,828 km², 6.58% of Yemen.** `SAU-1924-2025`/
  `YEM-1990-2025`, its own class: not a nesting and not a resolution artefact, but two
  sources disagreeing over a frontier that was undefined until the 2000 Treaty of Jeddah.
  Needs a source decision, not a tolerance.
- **Class 3, source-resolution slivers — 183 pairs, 20,342 km².** Everything after the
  four pairs above. **Max 1.07% of the smaller polity** (`MMR-1885-2025`/`THA-1909-2025`,
  5,459 km²); median 0.006%, 75th percentile 0.019%. A tolerance expressed as a fraction
  of the smaller polity therefore separates class 3 from every other class cleanly
  anywhere between ~1.1% and ~6.5% — which is the number a future per-cell gate needs.
  **No gate is added here**, on issue 143's own argument: a tolerance written before
  class 1 is settled has to be wide enough to swallow 267,078 km², and then it means
  nothing.


## close-four-uncovered-territory-years-issue-77
**Date:** 2026-08-13
**Touched:** tcd-1912-1919, tcd-1919-1960 (renamed from tcd-1920-1960), tcd-1960-2025, sen-1854-1886, sen-1886-1960 (renamed from sen-1886-1959), sen-1960-2025, lao-1893-1954 (renamed from lao-1893-1953), lao-1954-2025, civ-1889-1893, civ-1893-1902 (renamed from civ-1893-1900), civ-1902-1932, aef-1910-1960, aof-1895-1960, lby-1949-1951
**Source:** cshapes-2.0
**Kind:** decision

Closed the four territory-years that issue 77 found in no polity: **TCD 1919, SEN 1959,
LAO 1953 and CIV 1900-1901**. Each was fixed by moving ONE boundary of ONE row so the
two spans meet — no new polities, no polygon changes. `validate_period_gaps` went from
15 baselined family gaps to 11, and its four entries were deleted with the measurement
that retired them, per the bidirectional baseline design.

Two of issue 77's claims did not survive re-measurement, and both mattered.

**"They are latent, not live."** Half wrong. `mitchell` in the consolidated layer B has
**14 Senegal observations for 1959** and **2 Lao observations for 1953**, and
`data/compiled/pre1961/matched.csv` shows all 16 already routed to `SEN-1886-1959` and
`LAO-1893-1953` — spans that formally ended in 1958 and 1952. The matcher reads
`end_year` as inclusive, so the fallback the issue warned about was already happening;
it was invisible only because the two candidate polygons are identical in both cases.
The fix makes accidental routing correct routing and moves no published figure. TCD 1919
and CIV 1900-1901 were latent as claimed (no observation before 1953 and 1919
respectively).

**"Each is a real historical question rather than a transcription slip."** Not for Chad
or Côte d'Ivoire. Both were **CShapes 2.0 steps WHEP never transcribed**:

- Chad's step 1919-06-28 -> 1920-03-16, the post-Versailles restoration. The three AEF
  siblings decided the direction unanimously: `GAB-1919-1960`, `CAF-1919-1960` and
  `COG-1919-1960` all start on that same date, and Chad is the only one of the four
  whose CShapes record splits again at 1920-03-17 (separation from Oubangui-Chari). WHEP
  took the second half and dropped the first. Both steps measure 1,271,888 km² in
  ESRI:54034, so `TCD-1920-1960` simply starts a year earlier as `TCD-1919-1960`.
  Extending `TCD-1912-1919` instead would have published the 1911 Neukamerun cession dip
  (1,220,971 km²) for a year in which it had already been reversed, contradicting that
  page's own decision that it is the only row carrying the dip.
- Côte d'Ivoire's step 1900-11-15 -> 1902-03-19, which is a **capital move**, Grand
  Bassam -> Bingerville, at the same 321,307.9 km² as the steps on either side. Absorbed
  into `CIV-1893-1902`, the same identical-area merge rule used for `LAO-1893-1896` +
  `LAO-1896-1953` in April 2026. This also answers `oq-civ-1900-event`, which had
  guessed "a CShapes annual-grid artefact", and corrects a false sentence on
  civ-1902-1932 claiming the intervening step had "a different configuration".

The two live cases were decided on the event date, following `CHL-1810-1884`: Senegal
entered the Mali Federation on 4 April 1959 and Laos became sovereign on 22 October
1953, so in both the earlier row holds the larger part of the year — and in both, every
CShapes step of the family measures the same area (195,995.8 km² and 229,904.6 km²), so
no territorial precision is spent on the choice.

**Left open deliberately:** the **Mali Federation** has no WHEP polity, so
Federation-labelled data for 1959-1960 still has nowhere to go, and French Sudan's side
of those 16 months was not examined — recorded as `oq-sen-mali-federation-entity`. Also
untouched: the eleven remaining baselined gaps, three of which (`CZE`, `BFA`, `ANT`) the
gate itself reports as "source reaches it" and which are cross-family or aggregate cases
belonging to issue 82.
Seventeen citations on eight pages pointed at seven source files that had
never been ingested (whep-polities issue 5); `scripts/validate_citations.py`
had already demoted them to `[uncited — <slug> was never ingested]` markers,
so the claims were surviving with no provenance at all. Rather than delete
the claims or leave the markers, the four Wikipedia clusters were re-fetched
on 2026-08-13 (MediaWiki API, plaintext extracts) and ingested as four
snapshot sources, and the Federico-Tena reference material that has been
staged in `data/external/federico_tena/` for months was registered as
`federico-tena-2019` — the slug `reu-1816-1946` was already using, and
`aof-1895-1960`'s `federico_tena` frontmatter was normalised onto it.

Re-fetching falsified five claims, which is the point of doing it rather
than rubber-stamping them. (1) **Niger:** both Niger pages described the
+77,542 km² CShapes step of 1932-1947 as the Tibesti region. The source has
Tibesti leaving Niger for Chad in **1931**, and the Dori/Fada N'Gourma
cercles of the dissolved Upper Volta arriving in **1932** and returning in
1947 — the other territory, the other direction. Differencing CShapes rows
309 and 307 confirms it: the increment sits at 1.32°W-2.39°E, 10.94°-15.08°N,
while Tibesti is near 16-19°E, 20-22°N, outside Niger's easternmost vertex
(15.997°E) in all six steps. (2) **Saar:** there is no "Saar Statute of
17 January 1947"; the *Saarstatut* is the 1954 WEU plan the 1955 referendum
rejected, and the 1947 event is the constitution of 15 December (in force
17 December). (3) The 1955 referendum was **67.7%** against, not 67.3%
(423,434 / 625,409 = 67.71%). (4) The Saar's "ISO 3166 alpha-3 SAA" is
anachronistic — ISO 3166 dates from 1974 — and is now recorded as an open
question rather than a fact. (5) **Nan'yō-chō** was established in March
1932, not 1922; Koror became the administrative seat in 1921 and the
district civil administrations date from April 1922.

Two further corrections came from the repo's own data: the Azerbaijan SSR
area claim ("~86,600 km²") has no source and was replaced with the measured
polygon (86,014 km², against 87,000 declared), and the 21 "trade with cook
islands" rows on `nzl-1840-2025` are IIA yearbook footnotes
(`pipelines/polity-autoimprove/state/iia_territorial_notes.csv`), not
Federico-Tena, whose staged extract holds no bilateral series at all.

No row was re-dated, split or retired: every correction is documentary. The
source snapshots note where they *disagree* with a row's dates — Togoland's
and Cameroon's League mandates are dated 1922 there against WHEP's 1920
start years — and leave the re-dating question open, since that is a
structural change. The eight Biger-anchor demotions in the same issue are
untouched and remain open.
---

## decision-bind-prose-only-polygons
**Date:** 2026-08-13
**Touched:** tas-1825-1900, tan-1891-1920, tan-1920-1922, brl-1938-1945, brl-1945-1949
**Source:** cshapes-2.0, gadm-4.1-adm1
**Kind:** decision

Five polities were **described** as having a polygon and carried none. Issue 155 counted the
class — polities that receive layer-B data while carrying no geometry — and these five turned
out to share one cause the issue had not identified: in every case the *Territorial extent*
prose named a source and a feature while the frontmatter said `polygon_source: none` (TAS, both
TAN rows) or named a feature the declared source does not contain (`greater-berlin-1920` in
CShapes 2.0, which has no Berlin feature and no city-level units at all). Prose is not a binding;
the build reads the fields, so it attached nothing and 270 layer-B rows were matched to the right
polity with no territory.

Bindings written, each measured in ESRI:54034 before committing:
[tas-1825-1900](polities/tas-1825-1900.md) → CShapes gwcode **906** @1886, 68,137 km², the same
dependency-level series its five sibling colonies already use (NSW 901 … Queensland 905);
[tan-1891-1920](polities/tan-1891-1920.md) → gwcode **510** @1900, 991,096 km², German East Africa
including Ruanda-Urundi, with the 1919-1920 overstatement against
[rwb-1919-1922](polities/rwb-1919-1922.md) documented on the page rather than absorbed;
[tan-1920-1922](polities/tan-1920-1922.md) → gwcode **510** @1921, 938,770 km², the post-separation
step this page's own *Contradictions* section already identified; and both Berlin rows
([brl-1938-1945](polities/brl-1938-1945.md), [brl-1945-1949](polities/brl-1945-1949.md)) → GADM 4.1
adm1 **DEU.3_1**, 891.9 km² against the 892 km² both pages independently attest, because the Land
Berlin perimeter *is* the 1920 Greater Berlin boundary those pages asked to have constructed.

Feature years were chosen for determinism, not convenience: TAN 1921 rather than 1920 because two
CShapes steps contain 1920, and TAN 1900 rather than 1891 for the same reason. Not done, and
recorded as such: nine polities still receive 362 rows with no geometry, now baselined in
`scripts/validate_data_without_geometry.py` with the source checked for each one — Chile
deliberately (see [chl-1810-1884](polities/chl-1810-1884.md)), Trieste, West Berlin, Cochinchina
and the Canal Zone because no fetched source carries the territory, the two Canada rows plus
the Saar because the available recipe was measured *wrong* rather than merely missing (2,735,024 km²
against 1,209,852 declared; 2,571 km² against 1,912), and [aoi-1936-1941](polities/aoi-1936-1941.md)
because a union of Ethiopia + Eritrea + Italian Somaliland is buildable but would contain three
coexisting polities, so it needs a `LEGITIMATE_CONTAINERS` ruling before it can ship.

Issue 155's own table is not the list this entry worked from, and re-enumerating the class from the
data is what made the difference. Eight of its eighteen cases had already been fixed by other PRs
(`SER-1918-1945`, `SAA-1947-1957`, `FTO-1920-1960`, `GCT-1919-1956`, `TRP-1943-1951`,
`BWI-1833-1962`, `FRIN-1816-1954`, `CYR-1949-1951`) against the five it names; two of the five
fixed here — `TAS-1825-1900` at **195 rows, the largest single block in the whole class**, and
`BRL-1938-1945` at 19 — do not appear in it at all; and its per-polity counts run low throughout
(SER 476 filed against 573 measured, FTO 93 against 182).

---

## decision-independence-predecessor-edges-2026-08-13
**Date:** 2026-08-13
**Touched:** LBY-1912-1919, OTT-1908-1912, BFA-1919-1932, BFA-1947-1960
**Source:** none
**Kind:** decision

*Recorded by Claude (Claude Code) while working issue 171; every figure below was
measured against the repo, not carried over from the issue. Not human-signed-off.*

Issue 171 listed eleven families whose earliest row had no `predecessor` and asked
for the missing edges, naming Somalia (118 data rows) and Botswana (85) as the two
biggest wins. **Most of the list was already fixed when it was measured, and not by
adding edges.** `write_iso3_successor_map.py` reads `successor` in reverse as well as
`predecessor`, and BSS-1884-1960, ITS-1908-1960, BEC-1885-1966 and SUD-1934-1956 had
each named their successor all along. Measured 2026-08-13: SOM 76 (iso3, year) pairs
at hop depth 1, BWA 81 at depth 1, SDN 57, ERI 41, RUS 74. The issue's premise came
from a docstring in that same script that still quoted "96 pairs"; the script now
prints 5,169. The docstring has been corrected and says why it was wrong.

Two of the eleven were genuinely missing edges, with opposite shapes:

- [lby-1912-1919](polities/lby-1912-1919.md) gained `predecessor: OTT-1908-1912`, and
  [ott-1908-1912](polities/ott-1908-1912.md) the reverse `successor`. The issue said
  "Ottoman Tripolitania — no row"; that is false. The OTT chain runs 1800–1912 and
  `OTT-1908-1912` ends in exactly the year Italian Libya begins, by the Treaty of Ouchy
  (18 October 1912) — an event both pages already described in prose while asserting it
  in neither chain field. This also closes `oq-lby-ottoman-predecessor`, which had been
  asking for precisely this edge since 2026-04-15. LBY went 0 → 62 map pairs.
- [bfa-1919-1932](polities/bfa-1919-1932.md) and [bfa-1947-1960](polities/bfa-1947-1960.md)
  gained `predecessor: AOF-1895-1960`. Haut-Sénégal-et-Niger has no row, but it was a
  colony of French West Africa, which does, and whose span covers both the 1919 carve-out
  and the 1932–1947 interruption. `NER-1911-1922`, `NER-1922-1947` and `MRT-1920-1960`
  already carry this exact edge. BFA went 0 → 39 pairs.

Left deliberately empty, with reasons on the pages and in the script docstring: `PAK`
(PAK-1937-1947 is a sub-territory reported alongside IND-1937-1947, not after it — a
containment relation, which this schema has no field for), `COM` (the only candidate is
MDG-1882-2025, a live row conflating colony and republic), `TGO` and pre-1912 `LBY`
(missing polities, already baselined), and `RUS`, `HUN`, `ERI-1885-1889` (genuine chain
starts — `HUN-1800-1918` covers 1850 already, so HUN has no gap at all).

The AOF edges are predecessor-only on purpose: AOF ran to 1960 through both BFA events,
so "AOF's successor is BFA-1919-1932" would assert that AOF ended in 1919.
`validate_chain_integrity`'s `predecessor_only` pin therefore goes 81 → 83, with that
argument written into the baseline. The four reverse edges also lower `successor_only`
**193 → 189**; this entry was written against a 191 base, before issue 77's closures and
the F206 work moved it, so the arithmetic was re-measured on rebase rather than carried.
## lint-polygon-backlog-cleared
**Date:** 2026-08-13
**Touched:** can-1866-1870, trs-1947-1954
**Source:** none
**Kind:** lint

Closed out the issue #3 polygon backlog and made the documentation say what the data
already says. Re-measured first, on a fresh `scripts/build_database.py` with
`data/geodata/` present: 767 pages, 735 geometries attached, and
`scripts/validate_polygons.py` check C reports **0 polities declaring a polygon_status
that asserts a polygon while carrying none** (0 baselined, 0 new, 0 stale). All 20 rows
the issue tracked are resolved — 17 carry real geometry (11 via builders in
`scripts/sources/constructed/build.py`: AEF, BTL, FRIN, GBM, GCT, IDN-BLB, IDN-JVM,
IDN-OTH, PTIND, SYL, TTPI; 6 by naming or correcting one source feature id: ALK, GRC, NRH,
RYU-1937-1945, RYU-1945-1972, SER) and 3 were withdrawn to `polygon_status: unassigned`
(CAN-1800-1866, CAN-1866-1870, TRS-1947-1954).

The issue's own figures were stale, and so were four places in the repo that still
described 13 open rows: the header of `scripts/validate_polygons_baseline.txt` (whose
active list has in fact been empty for some time), the reachability comment in
`scripts/validate_polygons.py`, `README.md`'s baseline section, and the queue table in
`pipelines/polity-autoimprove/README.md`. The `build_gct_1919_1956()` docstring still said
"WHY IT IS NOT REGISTERED … the row stays in the polygon backlog" although the builder has
been registered since 2026-08-06 and issue 47 is closed. All corrected. The baseline file
is KEPT, empty, because both the validator and `scripts/write_manifest.py` read it and an
empty list is the invariant now wanted: no polity may claim a polygon it lacks.

Two of the three withdrawn pages still read as if they claimed a polygon, which is the
half of "an honest downgrade with the blocker documented on the page" that had not been
done. `trs-1947-1954` said `polygon_status=estimate` in two places against
`unassigned` in its front matter. `can-1866-1870` was worse: it declared
`polygon_source: gadm-4.1` with `polygon_feature_id: NA` and described an "ESTIMATE
polygon (composed GADM union: Ontario + Quebec + Nova Scotia + New Brunswick) ~500,000
km²". That union measures **2,729,293 km²** in ESRI:54034 — 5.5x the declared figure —
because modern Ontario and Quebec absorbed Rupert's Land, Keewatin and Ungava between
1870 and 1912, which is exactly the territory a row ending at the 1870 transfer must
exclude. The same finding withdrew `can-1800-1866`'s polygon on 2026-08-10. So
`polygon_source` becomes `none` here too and the page now states the blocker; note that
`gadm41_CAN.gpkg` IS present locally, so the blocker is vintage, not missing data. The
unsourced `polygon_area_km2: 500000` is kept per the convention for unassigned rows but
flagged unverified in a new open question — it matches neither the recipe nor any subset
of it. Deciding what it should be is left open.

---

## lint-polygon-status-vocabulary
**Date:** 2026-07-29
**Touched:** ant-1961-2010, blx-1850-1999, rafr-1850-2021, rasi-1850-2021, reur-1850-2021, rlam-1850-2013, rnam-1850-2021, roce-1850-2021, row-1850-2023, hnd-1800-2025, mmr-1885-2025, aoi-1936-1941, fcc-1862-1887, fto-1920-1960, nup-1800-1897, rwb-1919-1922, saa-1947-1957, tan-1891-1920, tan-1920-1922, tas-1825-1900, gco-1884-2025
**Source:** none
**Kind:** lint

Migrated the four legacy `polygon_status` values to the documented vocabulary.
README.md has said since the vocabulary was written that `derived`, `missing`,
`approximate` and `excluded` "are near-synonyms of the above and predate this
vocabulary. Do not use them in new pages." The migration itself was never done, and
21 rows still carried them.

That was not cosmetic. `polygon_status` is what the manifest's
`claims_polygon_status` set is built from, and consumers use it to decide which rows
should have a polygon. Eleven rows — the nine `derived` reporting-area unions plus
the two `approximate` ones — HAVE geometry while their status sat outside that set,
so a consumer was told they do not claim a polygon. That is the same defect as
ade-1839-1963 declaring `unassigned` while carrying CShapes 680, which was corrected
the same day.

Mapping, each chosen from the README's own definitions:

- `derived` -> `assigned` (9). All nine are built by
  scripts/sources/reporting-areas/build.py, which composes them from their members,
  so the polygon IS the territory by construction. All have geometry and none
  records an area, so check A skips them.
- `approximate` -> `proxy` (2). hnd-1800-2025 uses the CShapes 1886 feature for the
  full 1800-2025 span and mmr-1885-2025 a Cliopatria feature likewise: a stand-in
  from another period, which is the README's definition of `proxy`. Both pages
  already used the word.
- `missing` -> `unassigned` (9) and `excluded` -> `unassigned` (1). None has any
  geometry, which is what `unassigned` means.

No geometry changed. `scripts/build_database.py --check` now also refuses any
`polygon_status` outside the documented vocabulary, so the legacy values cannot
return.

---

## decision-merge-idn-1889
**Date:** 2026-07-24
**Touched:** IDN-1800-1889, IDN-1889-1945, IDN-1800-1945, NNG-1949-1963, CAN-1948-2025, NFL-1907-1949, EGYSUD-1934-1956, AUSA-1836-1900, AUWA-1829-1900
**Source:** cshapes-2.0
**Kind:** decision

Three approved changes, plus what the third one uncovered.

**1. Merged `IDN-1800-1889` + `IDN-1889-1945` into
[idn-1800-1945](polities/idn-1800-1945.md).** The 1889 boundary had no
territorial basis: both rows carried the *same* geometry (1,877,243 km²), and the
CShapes break at `1889/06/19 → 1889/06/20` is a Gleditsch-Ward status change, not
a boundary change. The "1889 Anglo-Dutch boundary treaty" the old page cited does
not exist — the Borneo convention was 1891. All 1,208 rows moved to the merged
row. Renamed to **Dutch East Indies**, its actual identity, which cost 23 rows
until an alias was added: the `fao1952` "Indonesia" rows carry **no iso3 code**
and had been resolving by *name*, so renaming the row orphaned them. A neat
illustration of why the alias table exists — the source's label and the polity's
name are different things.

**2. Extended `NNG-1949-1963` to 1969** and renamed it *Netherlands New Guinea /
West Irian*. Biger dates the handover to Indonesia to 1963 (the UNTEA transfer),
but CShapES keeps gwcode 851 distinct until 1969-09-16 and only enlarges
Indonesia's polygon on 1969-09-17 (the Act of Free Choice). Ending at 1963 left
1963-1969 with **no polity holding the territory**. Extending makes the polygons
complementary with no gap and keeps the chain on one source. The 1963
administrative handover is recorded in the page's sourced claims — it is not a
*territorial* change, which is what row boundaries track.

**3. Audited the whole database for the shadowing hazard** that bit three times
today (Alaska outranking the USA, Hyderabad taking India-labelled data, a retired
Argentina row beating its own successors). New
`scripts/audit_family_shadowing.py` flags polities that share an iso3, overlap by
more than a year, tie on the national/not-national preference, and differ ≥3× in
area — cases where **family ordering, not polity_type, decides the match**. Five
found, each a genuine mis-description:

| polity | was | now | why |
|---|---|---|---|
| NFL-1907-1949 | `iso3: CAN` | **`iso3: NFL`** | a separate Dominion until 1949; it was never Canada, and sharing the code let Canada-labelled data reach a 25× smaller territory |
| EGYSUD-1934-1956 | `national` | **`aggregate`** | Egypt *plus* Sudan; at equal rank it competed with Egypt itself for Egypt-labelled data, 3.5× larger |
| AUSA-1836-1900 | `national` | **`colonial`** | a self-governing colony before the 1901 federation |
| AUWA-1829-1900 | `national` | **`colonial`** | likewise |

The audit now passes clean. Fixing Newfoundland then exposed a fourth issue:
with it out of Canada's family, the shared-transition-year convention routed
**calendar-1948** Canadian data to [can-1948-2025](polities/can-1948-2025.md),
which *includes* Newfoundland — but the accession was **31 March 1949**, so 1948
data belongs to the excluded territory. CShapes dates its step to the 22 July
1948 *referendum* instead. Pinned with a year-scoped alias; the underlying fix is
this row's start year, which should arguably be 1949 and would require renaming
the code. Recorded, not done. That page also lists a **predecessor code that does
not exist** (`CAN-1866-1948`), so dangling references deserve their own sweep.

Match count unchanged at 189,694 throughout; 740 polities; all validators green.

Signed off by: Catalin Covaci.


## decision-split-india-at-1886
**Date:** 2026-07-24
**Touched:** IND-1800-1893, IND-1800-1886, IND-1886-1893, HYD-1724-1948
**Source:** cshapes-2.0, cliopatria-v0.1.3
**Kind:** decision

**Corrects and supersedes
[proposal-india-chain-source-conflict](log.md#proposal-india-chain-source-conflict),
which was wrong.** That entry claimed CShapes and Cliopatria disagreed 3.6× about
the Burma annexation. They do not — it compared **two different events**:

- **CShapes 2.0's India coverage begins `1886-01-01`.** Its earliest feature
  (4,652,712 km²) therefore *already includes* Upper Burma, annexed 1 January 1886
  after the Third Anglo-Burmese War.
- **CShapes' step at `1893-11-12`** (+167,089 km²) is the **Durand Line** of 12
  November 1893 — the dates match exactly.
- **Cliopatria's step at 1885** (+606,617 km²) is **Upper Burma**.

Where the two overlap they agree within 3.5%. The real defect was simpler:
**CShapes has no pre-1886 India at all**, so the old row's polygon included Upper
Burma across its entire 1800-1893 span, overstating British India before 1886 by
~440,000 km².

**Split applied at 1886**, where a real territorial change and a source boundary
coincide:

| row | span | source | claimed | measured |
|---|---|---|---|---|
| [ind-1800-1886](polities/ind-1800-1886.md) | 1800-1886 | Cliopatria `British Raj` @1880 | 4,209,917 km² | 4,209,888 |
| [ind-1886-1893](polities/ind-1886-1893.md) | 1886-1893 | CShapes 750 @1890 | 4,652,712 km² | 4,652,138 |

Using Cliopatria for the earlier row is **not** source-mixing: CShapes does not
cover those years, which is what the polygon priority stack exists for. The 1886
junction is a genuine event. `IND-1886-1893` is `assigned` — the CShapes feature's
own span (`1886-01-01`-`1893-11-11`) matches the row exactly. `IND-1800-1886` is
`polygon_vintage_drift`, because Cliopatria's British Raj series itself starts in
**1859** and neither source has an East India Company feature, so 1800-1859 stays
a back-projection and the conquest-era expansions inside it cannot be split on
either source. Stated on the page rather than hidden.

**The split exposed a shadowing hazard.** With the old row superseded, **36 rows
labelled plainly "india" (1885-1892) began routing to
[hyd-1724-1948](polities/hyd-1724-1948.md) — Hyderabad State** — because it shares
`iso3_code: IND`, spans 1724-1948, and was typed `colonial`, tying with the new
rows on type rank so that family ordering decided the winner. Hyderabad was a
**princely state within British India**, so it is now `subnational`, which ranks
below `national` and closes the path. This is the same failure mode as
[alk-1867-1959](polities/alk-1867-1959.md) (Alaska shadowing the United States)
fixed earlier the same day; the new India rows were also re-typed `national` to
match the rest of their chain. All 49 pre-1893 India rows now route correctly
(3 to 1800-1886, 46 to 1886-1893), match count unchanged at 189,694.

Signed off by: Catalin Covaci.


## proposal-india-chain-source-conflict
**Date:** 2026-07-24
**Touched:** IND-1800-1893, IND-1893-1914
**Source:** cshapes-2.0, cliopatria-v0.1.3
**Kind:** contradiction

> **CORRECTED 2026-07-24, same day.** The analysis below is **wrong**: it treats
> CShapes' 1893 step and Cliopatria's 1885 step as competing accounts of the
> Burma annexation. They are **two different events** — CShapes' step is dated
> `1893-11-12`, the **Durand Line**, while Cliopatria's 1885 step is Upper Burma.
> CShapes' India coverage begins `1886-01-01`, so its earliest feature already
> includes Burma and it has no pre-1886 India at all. There is no 3.6×
> contradiction. See
> [decision-split-india-at-1886](log.md#decision-split-india-at-1886) for the
> corrected finding and the split that follows from it. Kept here rather than
> deleted, because the log is append-only and a wrong reading is itself worth
> recording.

Went to split `IND-1800-1893` on the Cliopatria evidence and **stopped
deliberately**: the two sources disagree about the same event badly enough that
picking one is a research decision, not an implementation detail.

| source | step year | before | after | step |
|---|---|---|---|---|
| **CShapes 2.0** (currently bound) | **1893** | 4,652,138 km² | 4,819,227 km² | +167,089 |
| **Cliopatria v0.1.3** | **1885** | 4,209,917 km² | 4,816,534 km² | +606,617 |

They differ **3.6× on the magnitude**, **eight years on the date**, and **9.5% on
the pre-annexation area of British India itself**.

**Cliopatria has the better date.** Upper Burma was annexed 1 January 1886 after
the Third Anglo-Burmese War of November 1885. CShapes places that change at 1893,
eight years late — and a Cliopatria-based chain would additionally make the
existing 1893 boundary nearly redundant, since Cliopatria's 1890-94 figure
(4,823,859 km²) is within **0.06%** of the CShapes figure
[ind-1893-1914](polities/ind-1893-1914.md) already uses.

**Why nothing was applied.** Splitting this row on Cliopatria while its
neighbours remain on CShapes would bind adjacent rows to sources disagreeing by
9.5% about the same territory, **manufacturing a spurious territorial step at the
junction** — an artefact of source-mixing rather than of history. This is a
general lesson worth stating: *a chain cannot be re-split using a different
polygon source than its neighbours without inventing a boundary change.* Doing it
properly means deciding whether the **whole India chain** moves to Cliopatria — a
preference between two references in the same priority tier, affecting every India
assertion already verified.

Also worth noting what Cliopatria does **not** have: no British India or East
India Company feature before **1859**, so the conquest-era expansions inside this
row (Anglo-Maratha 1803-1818, Sugauli 1816, Yandabo 1826, Sindh 1843, Anglo-Sikh
1845-1849) cannot be split on it either. Whatever is decided about Burma, the
1800-1859 portion of this row stays a back-projection.

Left for a human decision, with the measurements recorded so it can be settled on
evidence.


## decision-create-nng-1949-1963
**Date:** 2026-07-24
**Touched:** NNG-1949-1963, IDN-1949-1969, IDN-1800-1889, IND-1800-1893
**Source:** cshapes-2.0, cliopatria-v0.1.3
**Kind:** decision

Acted on the three findings from
[document-13-stub-pages](log.md#document-13-stub-pages).

**Created [nng-1949-1963](polities/nng-1949-1963.md) — Netherlands New Guinea.**
Three independent things pointed at the same missing polity: an **unmatched**
`fao1952` label ("Netherlands New Guinea", 3 rows, 1949-1951); a hole in the
Indonesian chain of exactly **410,361 km²** (CShapes 850 measures 1,877,243 km²
for the Dutch East Indies but 1,466,882 km² for independent Indonesia 1949-1969);
and CShapes carrying that territory as its **own entity**, gwcode **851**, with
time-steps for Dutch administration, the UNTEA interregnum and Indonesian
administration. Bound to that exact historical feature — measured **410,399 km²**
against the stated 410,361 — `type: colonial`, predecessor IDN-1945-1949. The
label now routes here, and total matched rows rose 189,691 → **189,694**.

Recorded [oq-1963-to-1969-attribution](polities/nng-1949-1963.md#oq-1963-to-1969-attribution):
Biger dates the handover to 1963, CShapes only enlarges Indonesia's polygon at
1969 (the Act of Free Choice). This row ends at 1963, so for **1963-1969**
Indonesia administered territory that IDN-1949-1969's polygon excludes — 28% of
that row's area, held by no polity. Needs a decision.

*(Annotated 2026-08-14: decided in
[decision-row-boundary-dating](log.md#decision-row-boundary-dating) — the row ends 1963
and Indonesia takes the territory from 1963, so the `oq-1963-to-1969-attribution` anchor
named above no longer exists on the page.)*

Signed off by: Catalin Covaci.

**Corrected `IDN-1800-1889`: the 1889 split has no territorial basis.** The page
justified it with an "1889 Anglo-Dutch boundary treaty" that does not exist — the
Anglo-Dutch Borneo convention was **1891**. What sits at 1889 is a CShapes
time-step at `1889/06/19 → 1889/06/20` whose geometry is **identical on both
sides** (1,877,243 km²): a Gleditsch-Ward status change, not a boundary change.
Under the territorial-change rule this row and
[idn-1889-1945](polities/idn-1889-1945.md) are therefore redundant — same
territory, same polygon, no event between them. Merging them is the logical
conclusion but would re-route data, so it is recorded for a decision rather than
applied.

**`IND-1800-1893`: a split IS feasible, contrary to the earlier conclusion.**
That assumption rested on CShapes having no intermediate features, which is true
of CShapes but not of the priority stack: **Cliopatria v0.1.3**, already fetched,
carries **British Raj** features at 3-5 year resolution across the span —
4,188,571 km² (1873-76), 4,209,917 (1880-84), **4,816,534 (1885-89)**, 4,823,859
(1890-94). The **+606,617 km²** step at 1885 is the annexation of **Upper Burma**,
so the largest territorial change inside the row is directly observable in a
source we already hold. Doing the split properly is a project — several sub-rows,
each needing a page and binding, plus checking Cliopatria's pre-1873 features
before choosing years for the Anglo-Maratha, Sugauli, Yandabo, Sindh and
Anglo-Sikh expansions — so it is recorded with the evidence rather than
half-done.


## document-13-stub-pages
**Date:** 2026-07-24
**Touched:** IND-1800-1893, IND-1893-1914, IND-1914-1937, IND-1937-1947, IND-1947-1949, IDN-1800-1889, IDN-1889-1945, IDN-1945-1949, IDN-1949-1969, IDN-1969-1976, IDN-1976-2002, CHN-1913-1914, CHN-1914-1921
**Source:** biger-1995, cshapes-2.0, cow-state-system-v2024
**Kind:** ingest

Documented the 13 pages downgraded in
[decision-reviewed-status-audit](log.md#decision-reviewed-status-audit). Each went
from a 1.5-2.9 KB stub with **zero** source citations to an 8-12 KB page with
real ones — **145 citations added**, and `scripts/validate_citations.py` passes,
so none is fabricated. That check mattered: it had already found 17 citations in
the existing wiki pointing at sources never ingested.

**They remain `draft`, deliberately.** They are now *documented*, but `reviewed`
means a human checked the claims, and an agent writing a page does not make that
true. Promoting them would repeat exactly the error the audit corrected.

Four pages report a territorial change **inside** their span — the thing that
decides whether a row should be split, and the reason this pass was worth doing:

**1. `IDN-1949-1969` spans the West New Guinea transfer, and WHEP has no polity
for the territory at all.** The arithmetic is exact: CShapes gwcode 850 measures
1,877,243 km² for the Dutch East Indies and **1,466,882 km²** for independent
Indonesia 1949-1969 — a difference of **410,361 km², precisely the area of
CShapes gwcode 851 (West Irian / Dutch New Guinea)**. CShapes carries that
territory as its own entity with three sub-periods (1949-1962 Dutch, 1962-1963
UNTEA, 1963-1969 Indonesian administration), while Biger 1995 dates the handover
to 1963 and CShapes closes the Indonesian row at 1969 (the Act of Free Choice).
So the sources disagree on the date by six years, and for 1963-1969 Indonesian
data may include a territory this row's polygon excludes.

Concretely actionable: the layer-B data contains a **"Netherlands New Guinea"**
label (3 fao1952 rows, 1949-1951) which is currently **unmatched**, and CShapes
has the exact feature for it. A polity for the Dutch period would close a real
coverage gap. **Proposed, not applied** — a new polity needs sign-off.

**2. `IDN-1800-1889`'s end year may rest on a factual error.** The page's own
successor note justifies the 1889 boundary with an "1889 Anglo-Dutch boundary
treaty", but the Anglo-Dutch Borneo convention was signed in **1891**, and
neither an ingested source nor any CShapes feature year lines up with 1889. If
the 1889 boundary has no event behind it, the split point itself is arbitrary.
Recorded on the page; needs a decision.

**3. `IND-1800-1893` covers the entire British conquest of India with one
polygon.** CShapes confirms a change at 1893 (4,652,712 → 4,819,795 km², the
Durand Line), validating the row's end — but inside the span sit the Anglo-Maratha
Wars (1803-1818), the 1816 Sugauli cession, the 1826 Treaty of Yandabo (Arakan,
Manipur, Assam, Tenasserim), the 1843 conquest of Sindh and the 1845-49
Anglo-Sikh wars. A 93-year row with a single vintage, and CShapes has no
intermediate features to split on. The approximation is now documented rather
than implied.

**4. `IDN-1976-2002`** — the East Timor annexation (1976) and independence (2002)
are already the row's own boundaries, so nothing further is needed. A useful
negative result.


## decision-apply-brazil-acre-split
**Date:** 2026-07-24
**Touched:** BRA-1800-2025, BRA-1800-1903, BRA-1903-1909, BRA-1909-2025
**Source:** cshapes-2.0
**Kind:** decision

**Applied the Brazil split that [bra-1800-2025](polities/bra-1800-2025.md)'s own
body had described but the database never received** (see
[chunk2-verification-page-suspect-fires](log.md#chunk2-verification-page-suspect-fires)
for how the contradiction surfaced).

CShapes 2.0 gwcode 140 supports a **three-way** periodisation, not the two-way
one the old page assumed:

| row | span | polygon | area | step |
|---|---|---|---|---|
| [bra-1800-1903](polities/bra-1800-1903.md) | 1800-1903 | 140 @1890 | 8,311,721 km² | — |
| [bra-1903-1909](polities/bra-1903-1909.md) | 1903-1909 | 140 @1905 | 8,437,289 km² | **+125,568** (Acre) |
| [bra-1909-2025](polities/bra-1909-2025.md) | 1909-2025 | 140 @1930 | 8,472,100 km² | +34,811 (1909 settlements) |

The 1903 boundary is the **Treaty of Petrópolis** (17 November 1903), by which
Bolivia ceded Acre during the rubber boom — Brazil's largest single territorial
acquisition since independence. The 1909 boundary is the settlement of the
remaining Amazonian frontiers. CShapes records identical geometry for 1909-1960
and 1960-2019, so the third row's borders are genuinely constant and its
`polygon_status: assigned` is exact rather than approximate.

`BRA-1800-1903` is deliberately `polygon_vintage_drift` rather than `assigned`:
CShapes coverage begins in 1886, so for 1800-1886 its polygon is a
back-projection, and Brazil's earlier Amazonian frontiers (deriving from the 1750
Madrid and 1777 San Ildefonso lines) were not identical to the 1886 boundary.
That approximation is stated on the page rather than implied.

`BRA-1800-2025` is `superseded`. All 3,484 layer-B rows re-routed cleanly by year
containment — **34 / 36 / 3,414** across the three rows, summing exactly to the
old total, with the overall match count unchanged at 189,691. The STALE guard in
`matchlib` correctly caught the one FAOSTAT alias still pointing at the dead row.

Signed off by: Catalin Covaci.

## decision-reviewed-status-audit
**Date:** 2026-07-24
**Touched:** CHN-1913-1914, CHN-1914-1921, IDN-1800-1889, IDN-1889-1945, IDN-1945-1949, IDN-1949-1969, IDN-1969-1976, IDN-1976-2002, IND-1800-1893, IND-1893-1914, IND-1914-1937, IND-1937-1947, IND-1947-1949
**Source:** none
**Kind:** decision

**Thirteen pages were flagged `wiki_status: reviewed` while carrying no source
citations at all.** All are downgraded to `draft`.

`reviewed` is supposed to mean a human checked the page's claims against sources,
and it is load-bearing: the assertion-verification pipeline was explicitly told
that draft pages are a prior agent's hypothesis while `reviewed` pages are
settled enough to lean on. A reviewed-but-unsourced page therefore invited
unsourced assertions to be treated as verified — the exact circularity that rule
was written to prevent.

Affected: the whole **IND** chain (1800-1893, 1893-1914, 1914-1937, 1937-1947,
1947-1949), the whole **IDN** chain (1800-1889, 1889-1945, 1945-1949, 1949-1969,
1969-1976, 1976-2002), and **CHN-1913-1914** and **CHN-1914-1921**. Nothing about
their data or polygons changed — only the honesty of the label.

The rule is now enforced rather than audited by hand: `scripts/validate_polygons.py`
gained **check D**, which fails when a `reviewed` page has zero source citations
or unfilled "(to be documented)" sections. Encoding it immediately found **three
pages the initial hand audit had missed** (it had used a page-size threshold),
which is why the count is thirteen rather than ten.

To earn `reviewed` back, each page needs **Territorial extent** and **Sourced
claims** filled from real sources — Biger 1995, CShapes 2.0, the COW
state-system list — with inline citations, and the territorial changes inside its
span identified. Until then the verification pipeline treats them as drafts and
corroborates their claims independently, which is also why the evidence bundle
now carries each page's measurable depth rather than just its status label.

Signed off by: Catalin Covaci.


## chunk2-verification-page-suspect-fires
**Date:** 2026-07-24
**Touched:** BRA-1800-2025, JAM-1800-2025, MAR-1911-1958, IND-1914-1937, SYR-1922-1945, ALB-1913-2025, AUT-1919-2025
**Source:** none
**Kind:** proposal

Verified 50 more assertions (chunk 2, the largest remaining pending ones). All
50 confirmed — 37 `verified_equal`, 13 `best_available` — with all 10 blind
spot-reviews agreeing, and every verdict citing `data_magnitudes` so none rests
on the wiki alone. **`page_suspect` fired for the first time, three times, and
all three were genuine.**

**Two pages describe splits the database never received:**

- **[bra-1800-2025](polities/bra-1800-2025.md)** is titled "Brazil (to 1903)",
  asserts the row ends in 1903 and names a successor `BRA-1903-1909` that does
  not exist; the CSV has one row spanning 225 years. The 1903 boundary was not
  arbitrary — the **Treaty of Petrópolis** transferred **Acre (~152,000 km²)**
  from Bolivia that year — so the split was right and simply never executed.
  1,148 layer-B rows are matched to a territory ~152,000 km² too large before
  1903. Recorded as [oq-acre-split-not-applied](polities/bra-1800-2025.md#oq-acre-split-not-applied);
  needs a decision between applying the split and documenting the approximation.
- **[jam-1800-2025](polities/jam-1800-2025.md)** has the same shape (titled "to
  1886", references a nonexistent `JAM-1886-1962`) but **no territorial reason
  to split**: Jamaica's boundary is its coastline, unchanged across the span, and
  the 1886 line was about polygon-source coverage rather than territory.

**One page overstates its own scope:**
[mar-1911-1958](polities/mar-1911-1958.md) describes itself as covering the
French *and* Spanish protectorates, but [smo-1912-1956](polities/smo-1912-1956.md)
exists separately and the attached polygon is the French zone. Measured: 350,268
km² here against 52,792 km² for Spanish Morocco — complementary, not nested. So
summing the two is legitimate and does not double-count, but reading this row
alone as "all of Morocco" understates by ~12%. Prose corrected.

**A systemic finding about `wiki_status`.** Verification of
`india|mitchell|1915-1937` noticed that [ind-1914-1937](polities/ind-1914-1937.md)
is flagged `reviewed` while carrying **zero source citations**. An audit found
**10 of 72 `reviewed` pages** in that state — the whole IND chain, the whole IDN
chain, and CHN-1914-1921. That matters because the anti-circularity rule added
earlier today told agents that `reviewed` pages were safe to lean on directly.
`00_intake.py` now reports each page's measurable depth (bytes, source citations,
to-be-documented markers) in the evidence bundle, and the prompt instructs agents
to judge pages on that rather than on the status label: a page with zero
citations is an assertion by whoever wrote it, whatever its status says.

Smaller territorial notes folded in: the **Sanjak of Alexandretta** (~5,524 km²)
was ceded to Turkey in 1939, inside SYR-1922-1945's span; Italy annexed **Kosovo
and parts of western Macedonia and Montenegro** into Greater Albania in
1941-1943, which ALB-1913-2025 had not recorded; and Austrian crop areas in
`juan` are stable straight through the 1938-1945 Anschluss, confirming that
source reports Austria on its First-Republic basis throughout.


## polygon-backlog-eight-resolved
**Date:** 2026-07-24
**Touched:** IRL-1800-1921, STP-1800-2025, TNGU-1920-1949, MKY-1918-1962, GKM-1884-1912, GKM-1912-1916, ITS-1908-1960, CHN-1932-1945
**Source:** cshapes-2.0, gadm-4.1
**Kind:** ingest

Worked the polygon backlog down from 28 to 20. Every measured area agrees with
the page's stated figure to within 1%.

**Fetched GADM 4.1 for `IRL`, `GBR` and `STP`** (added to
`scripts/sources/gadm-4.1/fetch.sh`), which unblocked two rows:

- **[irl-1800-1921](polities/irl-1800-1921.md)** — the largest polity in the
  backlog at **1,049 layer-B rows**. New `build_irl_1800_1921` composes
  all-Ireland as GADM adm0 `IRL` (26 counties, 70,266 km²) ∪ adm1 `GBR.2_1`
  Northern Ireland (14,167 km²) = **84,433 km²**, matching the ~84,421 km²
  all-island figure the page already documented. Modern borders are sound here:
  the island's coastline is the boundary throughout, and the only internal
  change in the span is the 1921 partition, which the union reverses.
- **[stp-1800-2025](polities/stp-1800-2025.md)** — São Tomé and Príncipe is
  absent from CShapes entirely and had been left `unassigned` earlier today
  because GADM had not been fetched for it. Now bound as a `proxy` (1,002 km²).

**Four more index-vs-Gleditsch-Ward mis-bindings** of the kind found earlier
today, all declaring `assigned` while resolving to no CShapes feature at all:

| polity | was | now | area |
|---|---|---|---|
| TNGU-1920-1949 | 746 | **912** @1930 | 237,536 km² — exactly the page's stated figure |
| MKY-1918-1962 | 679 | **678** @1930 | 136,555 km² |
| GKM-1884-1912 | 295 | **470** @1905 | 510,512 km² (pre-Neukamerun) |
| GKM-1912-1916 | 296 | **470** @1913 | 799,953 km² (with Neukamerun) |

**[its-1908-1960](polities/its-1908-1960.md)** was bound to a non-existent id
782. CShapes has **no pre-1960 feature for Italian Somaliland** — its only
Somali feature (gwcode 520) starts in 1960 at 636,242 km², the whole of
independent Somalia, i.e. Italian Somaliland *plus* British Somaliland after
their 1 July 1960 union. Bound to it as a `proxy`, not `assigned`, with the
**~137,000 km² (≈21%) overstatement documented** on the page for the 103 rows
matched there.

**[chn-1932-1945](polities/chn-1932-1945.md)** was built earlier in the day (see
[chn-1932-1945-polygon-built-hun-irl-blocked](log.md#chn-1932-1945-polygon-built-hun-irl-blocked)).

Match count unchanged at 189,691; zero alias ambiguities; validator green.


## chn-1932-1945-polygon-built-hun-irl-blocked
**Date:** 2026-07-24
**Touched:** CHN-1932-1945, MAN-1932-1945, HUN-1940-1944, IRL-1800-1921
**Source:** cshapes-2.0
**Kind:** ingest

Started on the 28-polity backlog of rows that declared a polygon while carrying
none (see [decision-retire-rsfsr](log.md#decision-retire-rsfsr) for how the
backlog was found). Worked in order of how much data each row actually receives.

**Built: `CHN-1932-1945`** (361 layer-B rows). Added a `_difference` helper and
`build_chn_1932_1945` to `scripts/sources/constructed/build.py`: CShapes gwcode
710's 1921-1945 feature **minus** the existing constructed Manchukuo polygon.
The CShapes feature still includes Manchuria — its drop from the 1914-1921
feature is Outer Mongolia, not the northeast — so without the subtraction this
row and [man-1932-1945](polities/man-1932-1945.md) double-count the three
northeastern provinces. Result measures **6,710,144 km²** against the page's
long-standing claim of 6,710,264 km² (0.002% agreement), and 6,710,144 +
791,708 recovers the full China feature to within 0.07%, confirming the
subtraction is clean. MAN's own measured area (791,708 km²) was recorded, having
been blank.

**Blocked, and downgraded to `unassigned` rather than left claiming a polygon:**

- **`HUN-1940-1944`** (201 rows). Its `polygon_feature_id` held the recipe
  `cshapes-HUN310-1938 + cshapes-ROU360-1920minus1940`, which is not resolvable
  *and* is wrong. Hungary's 1938-1947 feature is 108,785 km² — Trianon plus the
  First Vienna Award, without northern Transylvania — while the Romania
  difference (296,087 − 237,379 ≈ 58,708 km²) is Bessarabia, northern Bukovina
  and southern Dobruja, since the 1940-2019 feature already includes northern
  Transylvania (returned 1947). CShapes never models the 1940-44 Hungarian
  holding, the same gap recorded on [rou-1940-1947](polities/rou-1940-1947.md),
  so this row's ~167,492 km² cannot be composed from it.
- **`IRL-1800-1921`** (**1,049 rows — the largest of any polity without
  geometry**). Recipe `gadm-IRL+GBR-NIR` cannot be executed: the fetched GADM
  4.1 admin-1 file covers only 61 countries and contains neither `GBR` nor
  `IRL`. CShapes cannot substitute either — gwcode 205 (Ireland) starts in 1921
  and covers 26 counties, while gwcode 200 (United Kingdom, 1886-1921) fuses
  Great Britain with all Ireland inseparably. Fixing it needs GADM fetched for
  `IRL` and `GBR` plus a union builder, or a historical source carrying
  pre-partition Ireland.

Backlog now 25, all baselined; the validator gate stays green on new
occurrences. Match count unchanged at 189,691 and zero alias ambiguities.


## decision-retire-rsfsr
**Date:** 2026-07-24
**Touched:** RSFSR-1917-1991, GCT-1919-1956, GHA-1898-1956
**Source:** none
**Kind:** decision

**Retired `RSFSR-1917-1991`.** Three converging reasons, verified before acting:

1. **It received no data.** Zero layer-B rows, zero assertions. Every
   `russian federation` label for 1917-1991 was already routed to the
   [f228-*](polities/f228-1945-1991.md) chain by six finer high-confidence alias
   rules; this row's own rule was a broader, medium-confidence duplicate that
   only ever lost to them on file order.
2. **Its polygon was a different entity.** CShapes gwcode 365 returns the whole
   Soviet Union (~21.8M km²) for these years, not the republic (~17.1M km²) —
   CShapes models the USSR as one state with no constituent-republic features.
3. **It duplicated the F228 chain**, which covers 1917-1991 in seven
   period-accurate rows rather than one 74-year span.

Its redundant alias rule was removed. Routing is byte-identical afterwards
(189,691 matched rows, unchanged per-polity distribution). If a source ever
needs the RSFSR *as distinct from* the USSR, the answer is a new polity with a
composed polygon (the union minus the other fourteen republics), not this row.

Signed off by: Catalin Covaci.

**A silent tie-break was found and fixed while verifying this.** `match_alias`
scored a rule by whether it was year-scoped and source-scoped, with no notion of
range *width* — so two year-scoped rules covering the same year tied and the
winner was decided by position in the CSV. That is how the RSFSR rule sat
unnoticed behind the F228 rules, and it was also silently resolving a real
conflict: `Gold Coast and British Togoland` had rules pointing at both
[gct-1919-1956](polities/gct-1919-1956.md) (the composite, 1919-1956) and
[gha-1898-1957](polities/gha-1898-1957.md) (the Gold Coast colony alone,
1949-1951), and the broader rule won by file order.

`match_alias` now prefers the **narrower year range** among equally-scoped
rules, and `matchlib` reports any remaining equal-specificity overlap with
conflicting targets (one-year overlaps at chain boundaries are excluded — those
are the shared transition year, resolved by the successor convention). 83 raw
overlaps reduce to zero genuine ambiguities after the fix.

The Gold Coast conflict was then settled on the merits: the label names the
**composite** territory, so it routes to GCT-1919-1956; the five rules pointing
at GHA-1898-1956 understated it by the British Togoland share and were removed.
Two label variants existed only in the removed set and gained GCT rules, keeping
the match count whole. GCT now carries 55 rows.

The narrower-range preference also reassigned boundary-year rows across ~40
polities (CHN, ROU, F51, ITA, F228, SER chains) — the intended effect, since a
specific year-ranged rule exists precisely to override the general case.

**`scripts/validate_polygons.py` gained a third test** as a result of this work:
a `polygon_status` of assigned/proxy/estimate asserts a polygon exists, so it
now fails when the build attached none. That caught **28 polities claiming a
polygon they do not have** — mostly composed unions whose `polygon_feature_id`
is prose ("composed-union: cowcode=452 row … UNION cowcode=462 row …"), which
nothing can resolve. GCT-1919-1956 is one of them: it is the correct target for
the Gold Coast composite label and receives 55 rows, but has no geometry. These
are recorded in `scripts/validate_polygons_baseline.txt` as a tracked backlog —
each needs a real builder in `scripts/sources/constructed/build.py` or an honest
downgrade to `unassigned` — so the gate fails on new occurrences rather than
staying permanently red.


## decision-polygon-misbindings-eight-polities
**Date:** 2026-07-24
**Touched:** SMR-1800-2025, IDN-1800-1889, IDN-1889-1945, FCM-1920-1960, STP-1800-2025, TPAP-1906-1949, NNI-1904-1913, GKM-1884-1916
**Source:** cshapes-2.0
**Kind:** decision

**Eight polities were carrying a different country's polygon.** Found by a new
deterministic magnitude screen
(`pipelines/polity-autoimprove/05_magnitude_screen.py`), which flagged FAO 1952
land-use figures for French Cameroun as physically impossible — 44,090,000 ha of
land against a polygon measuring only 11,098,017 ha. The data was right and our
polygon was wrong.

Root cause: `scripts/sources.yaml` resolves CShapes features by **Gleditsch-Ward
code** (`id_column: gwcode`), but these pages recorded `polygon_feature_id` as a
shapefile row index or an adjacent guessed number. Nothing validated the result,
so each silently attached whatever country happened to hold that code.

| polity | should be | was carrying |
|---|---|---|
| SMR-1800-2025 | San Marino, 61 km² | **Albania**, 28,624 km² (470x) |
| IDN-1800-1889 | Dutch East Indies, 1.88M km² | **India**, 4.65M km² |
| IDN-1889-1945 | Dutch East Indies, 1.88M km² | **India**, 4.89M km² |
| FCM-1920-1960 | French Cameroun, 423,069 km² | **Bulgaria**, 110,980 km² |
| STP-1800-2025 | Sao Tome, 964 km² | **Equatorial Guinea**, 26,904 km² |
| TPAP-1906-1949 | Territory of Papua, 224,148 km² | **Japan**, 371,147 km² |
| NNI-1904-1913 | Northern Nigeria, 660,625 km² | **Norway**, 320,136 km² |
| GKM-1884-1916 | German Kamerun, 799,953 km² | id resolved to **Cyprus**; no geometry |

Six are now bound to their correct Gleditsch-Ward codes and verified against the
geometry to within 0.1%: FCM to 471, GKM to 470 (the 1912-1916 feature,
799,953 km², exactly the figure the page already claimed), IDN to 850, NNI to
**4784** and TPAP to **911**. The last two are upgrades rather than repairs:
CShapes carries *exact historical* features for the Northern Nigeria
protectorate (660,625 km² for precisely 1904-1913) and for the Territory of
Papua, so both now rest on period-accurate geometry instead of a proxy.

San Marino is absent from CShapes entirely and is now bound to GADM 4.1 adm0
(`SMR`) as a `proxy` — defensible, since its borders have not moved since 1463.
Sao Tome is absent from both CShapes and the partially-built GADM adm0 file (79
countries), so it is set to `polygon_status: unassigned` with this reason
recorded, per the rule preferring a documented gap over a silent
modern-borders guess.

**A permanent guard was added:** `scripts/validate_polygons.py` measures every
attached geometry in an equal-area projection and fails if it diverges from the
page's own `polygon_area_km2` by more than 25%, plus reports CShapes bindings
whose feature name is unrelated to the polity. This class of error was
undetectable before because nothing ever compared the attached geometry to the
claim.

Signed off by: Catalin Covaci.

**Four further divergences the new validator surfaced, not yet resolved:**

- `RSFSR-1917-1991` claims 17,098,242 km² (correct for the RSFSR) but carries
  the **whole USSR** at 21,824,142 km² — gwcode 365 is the union, not the
  republic. Same scope-error class as the eight above, but the fix needs a
  decision: no CShapes feature exists for the RSFSR *within* the USSR, and the
  F228-* chain already covers the union. Left flagged.
- `ROU-1940-1947` claims 194,000 km², geometry measures 245,035 km². The claim
  is historically right (Romania after ceding Bessarabia, northern Bukovina,
  northern Transylvania and southern Dobruja) but CShapes does not model the
  1940-44 Hungarian occupation, so no exact feature exists.
- `PRY-1870-1932` claims 157,000 km², geometry 293,549 km² — the geometry
  includes Chaco Boreal territory not effectively held before the 1938 award.
- `POL-1919-1920` claims 256,573 km², geometry 177,754 km²; the geometry looks
  period-correct for the pre-Riga transitional window and the claim suspect.


## decision-eth-1936-1941-man-1945-1950
**Date:** 2026-07-24
**Touched:** ETH-1936-1941, MAN-1945-1950, AOI-1936-1941, CHN-1947-1949
**Source:** none
**Kind:** decision

Created two new polities to close the coverage gaps that assertion verification
raised as [oq-ethiopia-proper-1936-1941](polities/aoi-1936-1941.md#oq-ethiopia-proper-1936-1941)
and [oq-manchuria-region-1945-1950](polities/chn-1947-1949.md#oq-manchuria-region-1945-1950).
Both are instances of the same rule: a sub-territory's data must not be matched
up to its parent aggregate.

**[ETH-1936-1941](polities/eth-1936-1941.md)** — Ethiopia (Italian occupation,
proper territory), `type: national` for consistency with its AOI sibling
constituents ERI-1889-1952 and ITS-1908-1960. Predecessor ETH-1907-1936,
successor ETH-1941-1952. Polygon: CShapes 2.0 feature 530 @1907 as a
`period_proxy`, `polygon_confidence: high` — justified by the geometry being
*identical* immediately before and after the occupation (the occupation
administered AOI as a super-structure over existing units rather than redrawing
the Ethiopian highlands boundary), measured area **1,127,533 km²** versus the
AOI aggregate's ~1.7M km². Routing "Ethiopia" here instead of to AOI removes a
~70% territorial overstatement for the `iia` and `fao1952` series.

**[MAN-1945-1950](polities/man-1945-1950.md)** — Manchuria (region),
deliberately `type: subnational` so it cannot compete with the national CHN
chain in the matcher's `pick_by_year` ranking; the data label routes here by an
explicit year-scoped alias instead. Predecessor MAN-1932-1945, successor
CHN-1950-2025. Polygon: the existing `constructed` MAN-1932-1945 feature reused
as a `period_proxy` (Heilongjiang + Jilin + Liaoning), measured area
**791,708 km²**. Its exclusion of Rehe/Jehol is *correct* here rather than
approximate: after Japan's surrender Jehol reverted to Chinese administration
outside the three northeastern provinces.

Verified end to end: `ethiopia|fao1952|1937-1937` and `ethiopia|iia|1938-1938`
(previously quarantined) now route to ETH-1936-1941, and
`china manchuria province of|mitchell|1945-1950` routes to MAN-1945-1950.
Overall match rate unchanged at 99.6%. Mitchell's own "ethiopia" 1936-1940
series still routes to the AOI aggregate and stays pending verification — that
source was never shown to disaggregate, so the fold-up may be correct for it.

Both polygon areas were corrected after creation: `scripts/build_database.py`
copies `polygon_area_km2` from frontmatter rather than computing it, so a
rounded ~1,000,000 km² placeholder on ETH and an empty field on MAN were
replaced with values measured from the attached geometry in an equal-area
projection (ESRI:54034).

Signed off by: Catalin Covaci.

## assertion-verification-probe-findings
**Date:** 2026-07-24
**Touched:** AOI-1936-1941, CHN-1947-1949, BRL-1945-1949, PSE-1948-2025, F51-1945-1947, SAC-1935-1947, SER-1918-1945, TUR-1920-2025
**Source:** none
**Kind:** proposal

Second batch of assertion-verification research folded in, from two adversarial
probes (the `banked_legacy` tier with war/transition spans, and the
evidence-starved single-row tail). Kind is *proposal* because two entries raise
structural questions that need a human decision and are recorded, not applied.

**Two coverage gaps found, both instances of the sub-territory-must-not-fold-up
rule:**

1. **[oq-ethiopia-proper-1936-1941](polities/aoi-1936-1941.md#oq-ethiopia-proper-1936-1941).**
   The AOI page's own magnitude test has now been run against two sources and
   both FAIL it: `iia` keeps *Ethiopie* and *Erythrée* as separate country
   lines 1934-1945 (green coffee continuous across 1936 and 1941: 22,400 →
   19,800 → 14,500 → 16,300 t, no ~70% step), and `fao1952` reports Eritrea and
   Italian Somaliland separately throughout the occupation. So "Ethiopia"
   1936-1941 in these sources means Ethiopia *proper* (~1.0M km²), and routing
   it to the AOI aggregate (~1.7M km²) overstates by ~70%. No polity covers
   Ethiopia proper during the occupation. Proposed remedy: a new polity
   *Ethiopia (Italian occupation, proper territory, 1936-1941)*. Both
   assertions quarantined pending the decision.

2. **[oq-manchuria-region-1945-1950](polities/chn-1947-1949.md#oq-manchuria-region-1945-1950).**
   Mitchell's "China, Manchuria province of" series runs 1928-1952 at regional
   scale (wheat ~300k-1.4M t vs whole-China ~18-20M t) and is routed to
   whichever polity held sovereignty; but for 1945-1949 no Manchuria-region
   polity exists, so it folds up into the national row. Proposed remedy: a
   Manchuria-region polity for 1945-1950, mirroring MAN-1932-1945.

**A registered source convention was CORRECTED by a later probe.** The
FAO-1952 population series was recorded as reading ~⅓ of true totals
(agricultural population). The Saar 1937 figure (821,000) matches the true
total (~812,000 at the 1935 plebiscite), so the series is *not* uniformly one
measure. Both observations, and the fact that the split between them is
uncharacterised, are now in `state/source_conventions.csv` and noted on
[sac-1935-1947](polities/sac-1935-1947.md) and
[f248-1920-1947](polities/f248-1920-1947.md).

Smaller findings: `fao1952`'s "Germany Berlin" label extends into 1949 (widen
the alias range); its residual "Palestine" label means the non-Israel Arab
remainder, confirmed against the separately-reported "Israel" series; Mitchell's
"czech republic" for 1946 is the whole restored Czechoslovak state
(retrospective naming); Mitchell shows no visible 1939 Hatay step in Turkish
crop areas; and SER-1918-1945 shows no reporting-basis discontinuity at the
1929 banovina reorganisation.

## assertion-verification-source-conventions
**Date:** 2026-07-24
**Touched:** FIN-1940-2025, POL-1921-1945, F228-1921-1940, DEU-1949-1990, F248-1920-1947, KOR-1800-1945
**Source:** none
**Kind:** ingest

Folded the first batch of assertion-verification research into the wiki
(`state/wiki_notes_queue.csv`, now cleared). Verification agents establish
things about source reporting conventions that were previously discarded once
the verdict was banked; these are the six findings from the validated runs.

Substantive additions: `oq-continuation-war-territory` on FIN-1940-2025 is now
**partially resolved** — the `juan` sown-area series runs smooth through
1941-1944 and the armistice, so that source reports the post-1940 reduced
territory throughout (the CShapes polygon question stays open). A new open
question `oq-wartime-reporting-basis` on POL-1921-1945 records that the
1939-1945 territorial basis could not be confirmed (whole pre-war Poland vs
General Government), which is why the assertion is banked `best_available`
rather than `verified_equal`. Two new data-quality sections document
anachronistic source labels: IIA "Russian Federation" is whole-USSR (proved
from cotton areas impossible for the RSFSR alone) and IIA "south korea" is the
whole peninsula pre-1945. DEU-1949-1990 gains corroboration that `juan` really
does carry one undifferentiated "germany" label for 1950-1960.

The cross-cutting finding — the FAO 1952 population series is not total
population (~1/3 of true totals, consistent across countries; likely
agricultural population) — is documented on F248-1920-1947 where it surfaced
and, because it affects every fao1952 population row, registered in
`pipelines/polity-autoimprove/state/source_conventions.csv`. The intake step
now attaches matching conventions to assertion evidence bundles (245 of 1,040
bundles carry one), so each verifier starts from what earlier verifiers
established instead of re-deriving it, and verdicts can register new
conventions of their own.

## alk-reclassify-subnational
**Date:** 2026-07-24
**Touched:** ALK-1867-1959
**Source:** none
**Kind:** decision

Reclassified `ALK-1867-1959` (Territory of Alaska) from `type: national` to
`type: subnational`. Alaska 1867-1959 was a non-contiguous US territory
(customs/military district, then organized territory from the 1884/1912
Organic Acts), never an independent polity — the same class as the FAO-1952
island-group units (e.g. `IDN-BLB-1949-1951`). The page was created to absorb
a narrow FAO(1952) "Alaska" reporting row and was typed `national` by mistake.

The mistype had a real routing consequence: sharing `iso3: USA`, the same span
as `USA-1867-1959`, and `national` rank, it shadowed the mainland-USA polity in
the matcher's family re-pick and absorbed ~7,600 layer-B rows of mainland US
data (caught by assertion verification; the matcher-side bug is fixed in
`matchlib.py`, this reclassification removes the remaining tie in
`pick_by_year`'s national-first ordering).

Signed off by: Catalin Covaci.

## polygon-area-km2-frontmatter-normalization
**Date:** 2026-07-24
**Touched:** F248-1920-1947, F248-1947-1991, SAC-1935-1947, SER-1918-1945, AMI-1946-1953, CYR-1949-1951, ITAEG-1912-1947
**Source:** none
**Kind:** lint

Normalized malformed `polygon_area_km2` frontmatter values that crashed the
deterministic territorial-evidence step (`02_territorial_evidence.py` float
coercion). Four pages carried tilde-prefixed approximations (`~255000` twice,
`~88000`, `~1912`) — the tilde was dropped, keeping the numeric value; the
approximate/estimate character of each figure was already documented in the
pages' polygon-decision prose and `polygon_status: estimate`, so no information
was lost. Three pages carried an empty value — set to `null`. The field is now
always numeric or null, as the database build expects. Rebuilt
`polities_database.{csv,gpkg}` from the wiki afterwards.

## peru-iia-no-year-data-error
**Date:** 2026-06-24
**Touched:** PER-1909-1922, PER-1922-1942
**Source:** iia
**Kind:** proposal

Root-cause diagnosis of the 58 null-year Peru IIA rows in the matching pipeline. The IIA agricultural yearbooks (iia_1925, iia_1929, iia_1933, iia_1938, iia_1939) report 5-year period averages rather than single calendar years; the raw IIA normalized data at `iia_data_normalize.xlsx` records these in the 'year' column as period strings: "1909-1913", "1921-1925", "1925-1929", "1928-1932", "1934-1938". During consolidation into `consolidated_layer_b.parquet`, the script runs `pd.to_numeric(full["year"], errors="coerce")` which silently coerces all period strings to NaN, while `period` is set to `None` for the entire core block — discarding the period information entirely.

The matching pipeline's `eff_year()` function (01_match_and_findings.py lines 147–153) can already recover a routing year from the `period` field: end-year extraction would yield 1913 → PER-1909-1922; 1925/1929/1932/1938 → PER-1922-1942. The Peru polity family (PER-1825-1909, PER-1909-1922, PER-1922-1942, PER-1942-2025) is complete and correctly structured; no polity definition change or alias is needed.

**Proposed fix (not yet applied):** in `consolidate_layer_b.py` core block, detect period strings via regex `\d{4}\s*[-–]\s*\d{4}` before numeric coercion; route matched strings into the `period` column and set `year=None` for those rows. This is the same fix diagnosed for Hungary (see `hungary-iia-no-year-data-error-2026-06-24`). The bug affects 6,163 IIA null-year rows across all countries (~23.5% of all IIA rows); the Peru case is one instance of this systemic pipeline defect.

---

## morocco-mar-mor-double-count
**Date:** 2026-06-24
**Touched:** MOR-1904-1956, MAR-1911-1958, MOR-1800-1904
**Source:** cshapes-2.0
**Kind:** decision

MOR-1904-1956 was a duplicate of MAR-1911-1958. Both rows referenced CShapes 2.0 feature 600 (French Protectorate Morocco) and overlapped 1911–1956. MAR-1911-1958 is the canonical polity (CoW code 600, continuous MAR chain, 708 matched rows). MOR-1904-1956 had no independent polygon and was created as a second-order gap fill without recognizing the existing MAR entry.

Resolution: MOR-1904-1956 retired (wiki_status=superseded, successor=MAR-1911-1958). MAR-1911-1958 predecessor set to MOR-1800-1904, resolving the broken chain. MOR-1800-1904 successor updated from MOR-1904-1956 to MAR-1911-1958. The "French Morocco" alias in applied_aliases.csv retargeted from MOR-1904-1956 to MAR-1911-1958 (year-ranged 1904–1956). No polygon change: MAR-1911-1958 retains CShapes 2.0 feature 600 (vintage 1912).

---

## india-iia-null-year-rows
**Date:** 2026-06-24
**Touched:** IND-1893-1914, IND-1914-1937, IND-1937-1947
**Source:** iia
**Kind:** proposal

Root-cause diagnosis of the 60 null-year India IIA rows in the matching pipeline. These rows are IIA publication summary statistics (multi-year period averages printed as reference context alongside annual series), not individual annual observations. Period identity is verified by exact arithmetic: jute area null=1,198,946 ha matches the 1909–1913 annual mean of 1,198,945.6 ha; jute production null=1,528,062.4 t matches the 1909–1913 mean of 1,528,062.4 t exactly; cotton lint area null=9,102,104 ha matches the 1909–1913 mean of 9,102,148 ha (within rounding); sugar raw centrifugal null=2,403,560 t matches the 1909–1913 mean of 2,403,561 t. A second set of null values with larger magnitudes (cotton lint tonnes, cotton seed tonnes, coffee tonnes, groundnuts tonnes, linseed tonnes, fertilizer) likely corresponds to a later reference period (~1923–1927), but insufficient annual IIA coverage for those items prevents exact identification.

This is distinct from the Hungary/Austria/Brazil range-string issue (where IIA year fields carry strings like "1909–1913" that `pd.to_numeric` coerces to NaN). For India, the null rows appear to be true summary averages with no period string in the source — no year field exists that could route them. No alias can fix a null year field; no polity change is needed. The IND polity family (IND-1800-1893 through IND-1949-2025) is correctly structured; the 333 dated IIA rows route correctly to IND-1893-1914, IND-1914-1937, and IND-1937-1947.

**Proposed pipeline action:** before excluding all 60 rows, check `consolidated_layer_b` for a `period` column on these rows. If a period string (e.g. "1909–1913") is present for any, `eff_year()` inference would already recover a routing year and those rows could be matched. Rows confirmed to lack any period string should be flagged `undatable_source` and excluded from the matched dataset. Classification corrected from `coverage_gap` to `data_error/undatable_source` in the pipeline findings.

---

## hungary-iia-no-year-data-error-2026-06-24
**Date:** 2026-06-24
**Touched:** HUN-1800-1918, HUN-1920-1938
**Source:** mitchell-iia (mitchell_juan_iia.csv)
**Kind:** proposal

Root-cause diagnosis of the 94 Hungary IIA rows that appear with null
years in the matching pipeline. The IIA publication uses 5-year period
labels (e.g. 1909–1913, 1925–1929, 1928–1932, 1934–1938) rather than
single calendar years; these range strings are present in
`mitchell_juan_iia.csv` (year column, dtype object). The consolidation
script `layer_b/consolidate_layer_b.py` line 122 runs
`pd.to_numeric(full["year"], errors="coerce")`, which silently coerces
all range strings to NaN. Line 43 sets `period=None` for the entire
core block, discarding the range information entirely. The matching
pipeline's `eff_year()` function (01_match_and_findings.py lines
147–153) can recover a year from the `period` field, but `period` is
never populated for these rows.

**Proposed fix (not yet applied):** in `consolidate_layer_b.py` core
block (lines 33–48), detect range strings via regex
`\d{4}\s*[-–]\s*\d{4}` before numeric coercion; route matched strings
into the `period` column and set `year=None` for those rows, leaving
single-year strings unchanged. With `period` populated, `eff_year()`
yields the range-end year: 1913 → HUN-1800-1918; 1929/1932/1938 →
HUN-1920-1938. No new polity or alias needed. The same bug likely
affects ~23.5% of IIA rows across all countries (6,163 of 26,175 null
years).

---

## lint-2026-04-17
**Date:** 2026-04-17
**Touched:** (audit only; no wiki pages edited)
**Source:** none
**Kind:** lint

First full lint pass against the wiki-driven architecture established
in commits `68fff3e` … `8e1d29b`. Ran all 12 checks from
`wiki/prompts/lint.md` and finished with `bash scripts/rebuild.sh`.

### Summary

- **Pages scanned:** 547
- **Schema conformance (check 1):** all 547 pages have the required
  frontmatter fields and H2 sections. No YAML errors, no duplicate
  `polity_code`s.
- **CSV ↔ wiki parity (check 2):** 547 rows == 547 pages; no
  `only_in_csv` or `only_in_wiki` codes.
- **Obsidian compatibility (check 12):** no `<a id>` HTML anchors, no
  reference-style link definitions.
- **Zero-citation sources (check 7):** 0.
- **Staleness (check 5):** 0 pages with `last_ingest` older than one
  year.
- **Full rebuild (check 10):** master GPKG + site built clean —
  `Rows written: 547 ✓`, `Geometries attached: 505`, no
  `source not fetched` / `unknown source slug` / `feature not found`.

### Must fix — polygon frontmatter vs prose drift (check 11)

4 pages have `polygon_status: missing` + `polygon_source: none` in
frontmatter, but their `## Territorial extent` prose asserts a CShapes
polygon. The CSV and GeoPackage correctly reflect the frontmatter
(no geometry attached); the prose is stale. Either the page should be
re-sourced to a polygon the builder can resolve, or the prose should
drop the CShapes claim. Either change is an *ingest*-kind action
(changes what the page claims), not lint — flagged here for a
follow-up ingest pass.

- [esh-1958-1975](polities/esh-1958-1975.md) (Western Sahara)
- [frs-1884-1977](polities/frs-1884-1977.md) (French Somaliland)
- [mys-1946-1957](polities/mys-1946-1957.md) (Malayan Union / Federation of Malaya)
- [tas-1825-1900](polities/tas-1825-1900.md) (Van Diemen's Land / Tasmania)

All four were in the 42-polity "still missing" cohort from commit
`c41643e` — their `cow_code` values didn't map to a CShapes `gwcode`
in either matching pass. An ingest should attempt one of:
- Match by CShapes `cntry_name` for the relevant period (ESH may
  be "Western Sahara"; MYS may be "Malaya" with `gwcode=820`).
- Assign a proxy from a successor/predecessor row with explicit
  justification in the prose.
- Formally accept `polygon_status: missing` and delete the stale
  CShapes claim from the prose.

### Should review — coverage-gap markers (check 9)

12 pages carry `<!-- TODO: page not yet created -->` dangling
predecessor/successor refs. Each is a concrete gap in the
spatiotemporal coverage chain. No new gaps introduced vs the
previous baseline.

Affected: `ang-1891-1905`, `bec-1885-1966`, `caf-1912-1919`,
`civ-1932-1947`, `cod-1894-1910`, `cog-1912-1919`, `gab-1919-1960`,
`gha-1888-1898`, `ndb-1823-1894`, `omn-1800-1856`, `rwk-1800-1890`,
`tan-1891-1920`.

### Auto-applied

- None beyond running `bash scripts/rebuild.sh`. No wiki pages
  edited.

---

## dangling-refs-audit-2026-04-15
**Date:** 2026-04-15
**Touched:** ANG-1800-1890, ANG-1905-1975, AUSA-1836-1900, AUWA-1829-1900, BKN-1800-1897, BNU-1800-1893, CIV-1893-1900, COD-1885-1891, COG-1900-1906, EGB-1830-1914, FRS-1884-1977, GAB-1839-1912, IBD-1829-1893, IGL-1800-1901, IJB-1800-1892, KEN-1902-1906, LBA-1800-1885, LBY-1943-1949, LCA-1800-1838, LND-1800-1887, MMR-1800-1826, MNE-1913-1918, MOR-1956-1958, MYS-1946-1957, NSW-1800-1900, NUP-1800-1897, PAN-1800-1979, QUE-1859-1900, SMO-1912-1956, SOK-1804-1903, SWK-1800-1894, TAS-1825-1900, TUS-1800-1860, TWO-1800-1860, VCT-1800-1833, VIC-1851-1900, ZUL-1816-1879
**Source:** paine-et-al-2024, wikipedia-australian-colonies-2026-04-15, wikipedia-african-precolonial-2026-04-15, wikipedia-african-colonial-2026-04-15, wikipedia-europe-asia-gaps-2026-04-15, wikipedia-self-ref-chain-2026-04-15
**Kind:** ingest

Created wiki pages for all 37 polity codes that were dangling references in the wiki-built site CSV (cited as predecessor/successor in the 468 existing wiki pages but had no corresponding wiki page of their own). All 37 codes already had CSV rows in `data/final/polities_database.csv` with research-grade notes; the task was to convert that information into wiki-format pages with at least one external-source citation per page (per README rule 1b). Added 6 new source files: `paine-et-al-2024.md` (a source already cited by dozens of existing pages but with no source file), `wikipedia-australian-colonies-2026-04-15.md`, `wikipedia-african-precolonial-2026-04-15.md`, `wikipedia-african-colonial-2026-04-15.md`, `wikipedia-europe-asia-gaps-2026-04-15.md`, `wikipedia-self-ref-chain-2026-04-15.md`. Wiki pages total 468 → 505.

Discovered several candidate CSV fixes during the research (flagged in each page's *Contradictions* or *Open questions* section, and recorded in the top-level audit file `DANGLING_REFS_AUDIT.md`). Not applied in this session — they are too substantial to ship without human review:

- `TWO-1800-1860`: start_year=1800 historically wrong. Kingdom of the Two Sicilies did not exist until 8 December 1816. Either rename the row or split off pre-1816 Naples/Sicily rows.
- `LCA-1800-1838` / `VCT-1800-1833`: WHEP split at emancipation timeline, not a territorial event. Candidate merge into single LCA-1800-2025 / VCT-1800-2025 rows per the territorial-economic-unit rule.
- `SMO-1912-1956`: predecessor `SWA-1884-1912` (Spanish West Africa / Saharan) is factually wrong — Spanish West Africa's successor territory is Western Sahara, not Spanish Morocco.
- `MOR-1956-1958` → `MAR-1979-2025`: 21-year gap in the Morocco chain covering Tarfaya (1958), Ifni (1969), and Western Sahara (1975) territorial acquisitions. Also, inconsistent MOR/MAR code prefix.
- `BNU-1800-1893`: the 1893–1899 Rabih period is not captured by any WHEP row. Candidate RAB-1893-1900 or extend BNU end_year.
- `LND-1800-1887`: successor chain is COD-only, missing the Angolan and Zambian shares of the 1884 colonial partition.
- `EGB-1830-1914`: successor field skips 1914–1960 British Nigeria rows and jumps directly to NGA-1961-2025.
- `MNE-1913-1918`: successor=NA; correct successor is the post-1918 Kingdom of Serbs, Croats and Slovenes (SCS-* or YUG-* row).
- `ZUL-1816-1879` vs `LBA-1800-1885`: end-year choices (legal vs territorial) are debatable.
- `FRS-*` vs `DJI-1886-2025`: pre-existing Djibouti chain overlap flagged in [frs-1977-2025 oq-chain-overlap](polities/frs-1977-2025.md#oq-chain-overlap); not resolved in this session.

Biger 1995 was not available in this session; pages cite Wikipedia snapshots + Paine et al. 2024 + CShapes 2.0 + Cliopatria 0.1.3. Some secondary-source citations would be desirable on the African pre-colonial pages (the CSV notes already reference Paine but finer scholarship exists for many of these polities).

Audit doc: see `/DANGLING_REFS_AUDIT.md` at the project root for the full case-by-case record.

---

## decision-colonial-umbrella-cleanup
**Date:** 2026-04-13
**Touched:** GOL-1843-2025 (deleted), SGN-1858-2025 (deleted), BAS-1884-2025 (deleted), BCG-1885-2025 (deleted), BEA-1895-2025 (deleted), FEA-1910-2025 (deleted), ITL-1911-2025 (deleted), BEC-1885-2025 (renamed BEC-1885-1966, successor→BWA-1966-2025), ITS-1908-2025 (renamed ITS-1908-1960, successor→SOM-1960-2025), BWA-1966-2025 (predecessor→BEC-1885-1966), SOM-1960-2025 (predecessor→ITS-1908-1960)
**Source:** cshapes-2.0
**Kind:** decision

Deleted 7 colonial-era umbrella rows with `end_year=2025` imported
from CShapes `dependencies=TRUE` layer. All were orphaned (no
predecessor/successor links), overlapping proper national chains:
GOL (Gold Coast, covered by GHA chain), SGN (Spanish Guinea, by GNQ),
BAS (Basutoland, by LSO), BCG (Belgian Congo, by COD), BEA (British
East Africa, by KEN), FEA (French Equatorial Africa, by CAF/COG/GAB/
TCD), ITL (Italian Libya, by LBY).

Fixed 2 colonial rows that had no national-chain equivalent:
BEC-1885-2025→BEC-1885-1966 (Bechuanaland, wired as BWA predecessor),
ITS-1908-2025→ITS-1908-1960 (Italian Somaliland, wired as SOM
predecessor). Created wiki pages for both. CSV: 1332→1325.

Note: ITS-1908-1960 may overlap ISM-1889-1924 / ISM-1924-1960
(same Italian Somaliland entity, different code prefix). Flagged
for future review.

## decision-delete-gea
**Date:** 2026-04-13
**Touched:** GEA-1884-2025 (deleted), TAN-1922-1964 (successor→TZA-1961-1964), TZA-1961-1964 (predecessor→TAN-1922-1964)
**Source:** cshapes-2.0
**Kind:** decision

Deleted GEA-1884-2025 (German East Africa, end_year=2025). CShapes has
no separate GEA entity — cowcode 510 (Tanzania/Tanganyika) starting
1891-01-01 IS the German colony including Ruanda-Urundi territory
(area 81.05 sq deg). The GEA row was a fabricated umbrella with no
CShapes backing, overlapping the entire TAN chain. Also fixed the
broken TAN-1922-1964 ↔ TZA-1961-1964 chain link. CSV: 1333→1332.

## decision-merge-7-same-area-pairs
**Date:** 2026-04-13
**Touched:** AFG-1800-1888 (deleted, merged into AFG-1800-1893), AFG-1888-1893 (renamed AFG-1800-1893), LAO-1893-1896 (deleted, merged into LAO-1893-1953), LAO-1896-1953 (renamed LAO-1893-1953), GNQ-1886-1900 (renamed GNQ-1886-1968), GNQ-1900-1968 (deleted), NAM-1920-1966 (renamed NAM-1920-1990), NAM-1966-1990 (deleted), SLE-1889-1895 (renamed SLE-1889-1961), SLE-1895-1961 (deleted), YEM-1990-2000 (renamed YEM-1990-2025), YEM-2000-2025 (deleted), NZL-1840-1907 (renamed NZL-1840-2025), NZL-1907-2025 (deleted)
**Source:** cshapes-2.0
**Kind:** decision

Merged 7 pairs of CSV rows where CShapes shows identical polygon
areas across the split point, meaning no territorial change occurred.
Human reviewed and approved. CSV rows: 1340→1333. Wiki pages: 418→413.

Clear merges (no event at split date): AFG 1888, LAO 1896, NAM 1966,
NZL 1907, SLE 1895. Provisional merges (real treaty at split date but
CShapes shows no area change — could be reversed with better polygon
data): GNQ 1900 (Franco-Spanish Convention), YEM 2000 (Treaty of
Jeddah).

## ingest-dangling-refs-batch
**Date:** 2026-04-13
**Touched:** ASH-1800-1896, BMB-1800-1899, BRG-1800-1897, CAY-1800-1886, DGM-1800-1899, DMG-1800-1899, FTJ-1800-1896, KSJ-1800-1911, KZM-1800-1899, LST-1822-1868, LZI-1800-1890, MOS-1800-1897, PNV-1800-1882, ANG-1891-1905, BEN-1895-1898, CAF-1912-1919, CIV-1933-1947, COD-1894-1910, COG-1912-1919, GAB-1919-1960, GHA-1888-1898, GNQ-1886-1900, LSO-1886-1966, NAM-1886-1915, NAM-1915-1920, NAM-1920-1966, SEN-1886-1959, SLE-1886-1889, SLE-1889-1895, TCD-1920-1960, UGA-1894-1902, UGA-1926-1962, NDB-1823-1894, RWK-1800-1890, TZA-1961-1964, WAD-1800-1912, ZWE-1891-1900, ZWE-1900-1953, MRT-1975-1979, RWB-1922-1962, TAN-1891-1920, RWB-1919-1922, AFG-1888-1893, KHM-1904-1907, LAO-1896-1953, MMR-1852-1885, MYS-1963-1965, NPL-1800-1816, OMN-1800-1856, PAK-1947-1949, SWA-1912-1958, SYR-1946-1967, ISR-1948-1967, TUN-1800-1881, YEM-1990-2000, NZL-1840-1907, NNI-1904-1913, SNI-1906-1913
**Source:** biger-1995, cshapes-2.0, cow-state-system-v2024, cliopatria-v0.1.3
**Kind:** ingest

Bulk ingest of 58 polity pages that were dangling cross-references
from existing wiki pages. All had CSV rows but no wiki pages. Dangling
refs reduced from 84 to 36. Notable audit findings flagged in open
questions: AFG-1888-1893 and LAO-1896-1953 are merge candidates
(identical CShapes areas to predecessors), as are GNQ-1886-1900/
GNQ-1900-1968, NAM-1920-1966/NAM-1966-1990, SLE-1889-1895/
SLE-1895-1961, YEM-1990-2000/YEM-2000-2025, NZL-1840-1907/
NZL-1907-2025. CIV-1933-1947 may need renaming (CShapes says 1932).
NNI cow_code mismatch flagged.

## lint-2026-04-13
**Date:** 2026-04-13
**Touched:** (index, multiple CSV rows)
**Source:** none
**Kind:** lint

Full wiki lint run (11 checks). Key findings:

**Auto-applied:** Fixed `wiki/index.md` — corrected coverage counts
(1354 CSV rows not 1397, 360 pages not 393, 68 reviewed not 71,
255 biger-citing not 234), replaced 33 phantom links to non-existent
split-row files with links to actual merged files, added 21 unlisted
pages, added 3 missing source entries.

**Must review:**
- **Duplicate CSV chains (proposal-level):** LBY/LIB (3 exact duplicate
  row pairs 1912–1934), CMR-1884-1919 vs KAM series, ALG/DZA dual chains,
  CAF/CEN duplicates, ZIM/ZWE and MNE/MON overlaps, RWA/RWB overlaps,
  CZE-1947-1992 vs F51-1947-1993.
- **22 broken back-links + 12 broken forward-links** in predecessor/
  successor chains across the CSV.
- **84 dangling cross-references** in wiki pages to polity pages that
  don't exist yet.
- **1,062 uncited bullets** across 241 pages (70% of all pages). Top
  offenders: f228-1856-1905 (16), lux-1839-2025 (14), alb-1913-2025 (12).
- **5 China pages** are >50% `[database]`-only citations — candidates for
  next ingest.
- **F228-1921-1940** labeled "RSFSR/USSR" before USSR existed (Dec 1922).
- **NYA-1891-2025** has `end_year=2025` but Nyasaland ended 1964.
- **pap-1800-1870** contradiction (Cliopatria polygon overstatement) has
  no formal log entry.
- **994 CSV rows** have no wiki page (expected — wiki covers 360/1354).
- **654 CSV rows** are unreachable from any wiki page's predecessor/
  successor chain.

**No issues found:** Schema conformance (360/360 pass), staleness
(all pages ingested within 2 days), source reachability (all 15 sources
cited), Obsidian compatibility (no HTML anchors or reference-style links),
polygon coverage (1236/1236 rows have geometry), phantom CSV references
(all predecessor/successor codes exist as rows).

## decision-lint-duplicate-chains-and-chain-fixes
**Date:** 2026-04-13
**Touched:** LIB-1912-1919 (deleted), LIB-1919-1925 (deleted), LIB-1925-1934 (deleted), CEN-1906-1912 (deleted), CEN-1912-1919 (deleted), ZIM-1889-1891 (deleted), ZIM-1891-1900 (deleted), ALG-1830-1902 (deleted), ALG-1902-1919 (deleted), CMR-1884-1919 (deleted), MON-1913-1918 (deleted), NYA-1891-2025 (deleted), CZE-1947-1992 (deleted), RWA-1920-1962 (deleted), KAM-1884-1912 (renamed CMR-1884-1912), KAM-1912-1919 (renamed CMR-1912-1919), MNE-1913-1915 (end_year 1915→1918, renamed MNE-1913-1918), MWI-1891-1953 (successor→FRN-1953-1964), RWB-1919-1922 (predecessor→TAN-1891-1920), RWB-1922-1962 (predecessor→RWB-1919-1922, successor→RWA-1962-2025;BDI-1962-2025), RWK-1800-1890 (successor→TAN-1891-1920), BDK-1800-1890 (successor→TAN-1891-1920), RWA-1962-2025 (predecessor→RWB-1922-1962), BDI-1962-2025 (predecessor→RWB-1922-1962), NDB-1823-1894 (successor: removed ZIM-1889-1891 ref), CZE-1993-2025 (predecessor: removed CZE-1947-1992 ref), MNE-1878-1913 (successor→MNE-1913-1918), DZA-1886-1902, GNB-1886-1974, NAM-1886-1915, ZWE-1891-1900, ZAN-1890-1964, SUD-1899-1902, BCA-1919-1961, MYS-1957-1963, SWZ-1894-2025, SAU-1924-2025, SLE-1886-1889, BSO-1884-1960, FWA-1902-1904, GAZ-1948-1967, SAB-1888-1963, LCA-1800-1838, VCT-1800-1833, NGN-1920-1949, GUF-1930-1946
**Source:** cshapes-2.0
**Kind:** decision

Lint found duplicate CSV chains and broken chain links. Human reviewed
and approved all changes.

**14 rows deleted** (duplicate code series for same entity/period):
LIB×3 (duplicate of LBY Libya chain), CEN×2 (duplicate of CAF),
ZIM×2 (duplicate of ZWE), ALG×2 (duplicate of DZA), MON-1913-1918
(duplicate of MNE), NYA-1891-2025 (duplicate of MWI chain, end_year
2025 was nonsensical), CZE-1947-1992 (duplicate of F51 Czechoslovakia
chain, used post-dissolution Czech codes anachronistically),
CMR-1884-1919 (single-row duplicate of KAM split chain),
RWA-1920-1962 (overlap bridge node, replaced by proper RWB chain).

**2 rows renamed** (KAM→CMR prefix to match ISO3, with cow_code=471
added). The 1912 Neukamerun territorial split is real (+57% area per
CShapes) and correctly preserved.

**MNE-1913-1915→MNE-1913-1918**: end_year corrected from 1915 to 1918.
Montenegro's sovereignty ended at the Podgorica Assembly (26 Nov 1918),
not at the start of Austrian occupation (1916). Military occupation
does not end sovereignty under WHEP rules.

**RWA/RWB chain restructured**: Eliminated overlap. New gapless chain:
RWK/BDK (pre-colonial) → TAN-1891-1920 (German East Africa) →
RWB-1919-1922 → RWB-1922-1962 (Belgian mandate) → RWA-1962-2025 +
BDI-1962-2025 (independence).

**MWI chain fixed**: MWI-1891-1953 successor set to FRN-1953-1964.

**19 broken chain links fixed**: 11 missing back-links (predecessor
fields) and 8 missing forward-links (successor fields) across DZA,
GNB, NAM, ZWE, ZAN, SUD, BCA, MYS, SWZ, SAU, SLE, BSO, FWA, GAZ,
SAB, LCA, VCT, NGN, GUF chains.

## decision-egy-phl-jor-esh-chain-restructure
**Date:** 2026-04-13
**Touched:** EGY-1800-1899, EGY-1800-1922 (deleted), EGY-1899-1925, EGY-1922-1925 (deleted), EGY-1925-1967, EGY-1967-1979, EGY-1979-2025, PHL-1800-2025 (renamed PHL-1800-1886), PHL-1886-1898, PHL-1898-1946, PHL-1946-2025 (new), JOR-1918-2025 (renamed JOR-1918-1920), JOR-1920-1923, JOR-1925-1946 (renamed JOR-1923-1946), JOR-1946-2025 (new), ESH-1800-2025 (renamed ESH-1975-2025), ESH-1958-1975 (new page)
**Source:** cshapes-2.0, biger-1995
**Kind:** decision

Wiki-driven chain restructure for Egypt, Philippines, Jordan, and
Western Sahara. Methodology: query CShapes for area time-steps, split
only at real territorial changes, merge same-area splits.

**Egypt (COW 651):** 10 CShapes time-steps with 4 real area changes
(1899, 1925, 1967, 1979). Deleted redundant umbrellas EGY-1800-1922 and
EGY-1922-1925. Fixed chain: EGY-1800-1899 -> EGY-1899-1925 ->
EGY-1925-1967 -> EGY-1967-1979 -> EGY-1979-2025 (5 rows, no overlaps).
Sourced claims from deleted pages merged into EGY-1899-1925.

**Philippines (COW 840):** 5 CShapes time-steps, all same area (24.27 sq
deg). Umbrella PHL-1800-2025 trimmed to PHL-1800-1886 (pre-CShapes).
Created PHL-1946-2025 for independent period. Chain: PHL-1800-1886 ->
PHL-1886-1898 -> PHL-1898-1946 -> PHL-1946-2025.

**Jordan (COW 663):** 6 CShapes time-steps, area doubles at 1923
(4.26 -> 8.45 sq deg). Umbrella JOR-1918-2025 trimmed to JOR-1918-1920.
JOR-1925-1946 extended to JOR-1923-1946 to cover gap. Created
JOR-1946-2025. Chain: JOR-1918-1920 -> JOR-1920-1923 -> JOR-1923-1946
-> JOR-1946-2025.

**Western Sahara (no COW):** Umbrella ESH-1800-2025 trimmed to
ESH-1975-2025 (post-Spanish withdrawal). Created wiki page for existing
ESH-1958-1975 row. Chain: SWA-1912-1958 -> ESH-1958-1975 ->
ESH-1975-2025.

---

## chain-restructure-2026-04-13
**Date:** 2026-04-13
**Touched:** BLZ-1800-1886, BLZ-1886-1970, BLZ-1970-1981, BLZ-1981-2025, CPV-1800-1886, CPV-1886-1975, CPV-1975-2025, GMB-1800-1889, GMB-1889-1965, GMB-1965-2025, GUY-1800-1886, GUY-1886-1966, GUY-1966-2025, JAM-1800-1886, JAM-1886-1962, JAM-1962-2025, LKA-1800-1886, LKA-1886-1948, LKA-1948-2025, MUS-1800-1886, MUS-1886-1968, MUS-1968-2025, TTO-1800-1886, TTO-1886-1962, TTO-1962-2025
**Source:** CShapes 2.0, biger-1995
**Kind:** decision

Restructured 8 polity chains (BLZ, CPV, GMB, GUY, JAM, LKA, MUS, TTO) from umbrella-only
rows into proper 3-row chains (pre-CShapes + colonial + independence). For each:

1. Trimmed the 1800-2025 umbrella row to end where CShapes coverage begins (1886 for most,
   1889 for Gambia), preserving pre-CShapes coverage.
2. Created wiki pages for existing colonial-period CSV sub-rows (which had no wiki pages).
3. Created new post-independence rows and wiki pages.
4. Linked predecessor/successor chains throughout.

All 8 polities have constant territory (CShapes same area across all splits), so the chain
splits track sovereignty changes (colony -> independence) not territorial changes. Fixed
CPV umbrella COW code from 404 (Guinea-Bissau) to 402 (Cape Verde).

**Belize:** 4-row chain: BLZ-1800-1886 -> BLZ-1886-1970 -> BLZ-1970-1981 -> BLZ-1981-2025.
Independence 21 Sep 1981.

**Cabo Verde:** CPV-1800-1886 -> CPV-1886-1975 -> CPV-1975-2025. Independence 5 Jul 1975.

**Gambia:** GMB-1800-1889 -> GMB-1889-1965 -> GMB-1965-2025. Independence 18 Feb 1965.

**Guyana:** GUY-1800-1886 -> GUY-1886-1966 -> GUY-1966-2025. Independence 26 May 1966.

**Jamaica:** JAM-1800-1886 -> JAM-1886-1962 -> JAM-1962-2025. Independence 6 Aug 1962.

**Sri Lanka:** LKA-1800-1886 -> LKA-1886-1948 -> LKA-1948-2025. Independence 4 Feb 1948.

**Mauritius:** MUS-1800-1886 -> MUS-1886-1968 -> MUS-1968-2025. Independence 12 Mar 1968.

**Trinidad and Tobago:** TTO-1800-1886 -> TTO-1886-1962 -> TTO-1962-2025. Independence 31 Aug 1962.

## decision-chain-restructure-dza-gnb-swz-moz
**Date:** 2026-04-13
**Touched:** DZA-1831-2025, DZA-1886-1902, DZA-1902-1919, DZA-1919-1962, DZA-1962-2025, GNB-1879-2025, GNB-1886-1974, GNB-1974-2025, SWZ-1894-2025, SWZ-1895-1968, SWZ-1968-2025, MOZ-1816-2025, MOZ-1800-1891, MOZ-1891-1975, MOZ-1975-2025
**Source:** CShapes 2.0, biger-1995
**Kind:** decision

Restructured four African polity chains to add missing independence rows and merge
colonial sub-rows where CShapes shows no territorial change (same area).

**Algeria (DZA):** Merged DZA-1886-1901 into DZA-1886-1902 (CShapes area 63.52 unchanged
across the 1901 split). Kept DZA-1902-1919 (area 224.74, Sahara annexation) and
DZA-1919-1962 (area 213.51, post-WWI adjustment). Added DZA-1962-2025 (independent,
5 July 1962). Fixed COW code to 615 on umbrella.

**Guinea-Bissau (GNB):** Merged GNB-1886-1942 and GNB-1942-1974 into GNB-1886-1974
(CShapes area 2.76 unchanged throughout colonial period). Deleted GNB-1942-1974.
Added GNB-1974-2025 (independent, 10 September 1974).

**Eswatini (SWZ):** Merged SWZ-1895-1902 and SWZ-1902-1968 into SWZ-1895-1968
(CShapes area 1.55 unchanged; ruler change SAR->Britain is administrative only).
Deleted SWZ-1902-1968. Added SWZ-1968-2025 (independent, 6 September 1968).

**Mozambique (MOZ):** Existing sub-rows MOZ-1800-1891 and MOZ-1891-1975 kept (real
area change 54.21->66.97 at 1891). Added MOZ-1975-2025 (independent, 25 June 1975).
Updated successor chain on MOZ-1891-1975.

---

## decision-swe-mng-tun-restructure
**Date:** 2026-04-13
**Touched:** SWE-1905-2025 (new), SWE-1800-2025 (deleted), SWE-1814-1905 (updated successor), MNG-1921-2025 (new), MNG-1911-2025 (deleted), MNG-1911-1921 (updated successor, new wiki page), TUN-1881-2025 (updated predecessor/notes), TUN-1886-1955 (deleted)
**Source:** cshapes-2.0, biger-1995
**Kind:** decision

Wiki-driven chain restructure for three polities: Sweden, Mongolia, Tunisia.

**Sweden (COW 380).** CShapes shows real territorial change at 1905-06-07:
area drops from ~138.5 to ~78.6 sq deg (Norway independence). Deleted
SWE-1800-2025 umbrella, created SWE-1905-2025 as chain terminus.
Chain: SWE-1800-1809 -> SWE-1809-1814 -> SWE-1814-1905 -> SWE-1905-2025.

**Mongolia (COW 712).** CShapes has single entry starting 1921-03-13. No
area changes. Deleted MNG-1911-2025 umbrella, created MNG-1921-2025.
Chain: MNG-1911-1921 (Bogd Khanate) -> MNG-1921-2025.

**Tunisia (COW 616).** CShapes has three entries 1886-2019, all with
identical area (~15.19 sq deg). The 1956 splits are administrative
(independence), not territorial. Deleted TUN-1886-1955 legacy sub-row
as redundant. Updated TUN-1881-2025 predecessor to TUN-1800-1881.
Chain: TUN-1800-1881 -> TUN-1881-2025.

## decision-eri-chain-restructure
**Date:** 2026-04-13
**Touched:** ERI-1885-1889 (new), ERI-1889-1952 (new), ERI-1993-2025 (new), ERI-1882-2025 (deleted), ERI-1882-1889 (deleted), ERI-1889-1900 (deleted), ERI-1900-1941 (deleted), ERI-1941-1952 (deleted)
**Source:** cshapes-2.0, biger-1995, wikipedia-eritrea-2026-04-13
**Kind:** decision

First wiki-driven chain restructure: built the Eritrea chain from
sources rather than adapting wiki to CSV. Methodology:

1. Queried CShapes for time-steps: 5 entries, area jumps from
   1.59 (coastal) to 10.18 sq deg (inland) at 1889-05-02,
   then gap 1952-09-15 to 1993-05-24 (part of Ethiopia).
2. Cross-referenced Biger §eritrea: colony created 1889, Adwa
   1896, EPLF war, 1993 referendum.
3. Fetched Wikipedia (Eritrea, Italian Eritrea, Federation):
   exact dates for Massawa (1885-02-05), Wuchale (1889-05-02),
   colony proclamation (1890-01-01), British capture
   (1941-05-19), federation (1952-09-15), annexation
   (1962-11-14), independence (1993-05-24).

Result: 5 old CSV rows (umbrella + 4 sub-rows) replaced by 3
sourced rows. The 1900 and 1941 CShapes splits were
administrative (same area), not territorial — merged into
ERI-1889-1952. The 1952-1993 gap is real: Eritrea was an
Ethiopian province, part of the ETH chain.

## lint-2026-04-13c
**Date:** 2026-04-13
**Touched:** index.md, TUR-1913-1914 (CSV predecessor fix)
**Source:** none
**Kind:** lint

Post-restructure lint. 348 pages, 1387 CSV rows (25% coverage).

1. Schema: all 348 pass. 2. Parity: 1039 CSV rows lack pages; 0
orphans. 3. Citations: 0 fully unsupported pages; 75 pages >50%
database-only. 4. Contradictions: 4 substantive, all <3 days. 5.
Staleness: 0. 6. Index: fixed dangling deu-1800-1871 ref. 7.
Sources: all 14 cited. 8. CSV: fixed phantom ref TUR-1800-1912
in TUR-1913-1914 predecessor (now OTT-1908-1912); 101 overlapping
umbrella rows (known pattern, not bugs). 9. Coverage gaps: 0
TODOs, 0 orphans. 11. Obsidian: clean.

## decision-auh-1859-1866-splits
**Date:** 2026-04-13
**Touched:** AUH-1800-1859 (new), AUH-1859-1866 (new), AUH-1866-1908 (new), AUH-1800-1908 (deleted), AUH-1908-1918
**Source:** wikipedia-austria-hungary-2026-04-11, biger-1995
**Kind:** decision

Further split of the AUH chain at 1859 (loss of Lombardy,
~23K km²) and 1866 (loss of Venetia, ~25K km²). Both are
real territorial changes. CShapes has no pre-1886 data to
confirm areas, but the events are well-documented.

AUH chain is now: AUH-1800-1859 → AUH-1859-1866 →
AUH-1866-1908 → AUH-1908-1918 → AUT-1918-1919 → AUT-1919-2025.

## decision-auh-restructure
**Date:** 2026-04-13
**Touched:** AUH-1800-1908 (new, merged), AUH-1800-1867 (deleted), AUH-1867-1908 (deleted), AUH-1908-1918, AUT-1918-1919, AUT-1918-2025, F51-1918-1938, F248-1918-1919, POL-1918-1919
**Source:** wikipedia-austria-hungary-2026-04-11, cshapes-2.0
**Kind:** decision

Resolved `proposal-auh-chain-audit`. Human decided based on
CShapes area data:

1. **Merged AUH-1800-1867 + AUH-1867-1908 → AUH-1800-1908.**
   The 1867 Ausgleich was constitutional, not territorial.
   CShapes shows no polygon change at 1867 (both periods use
   74.7 sq deg). The area difference with Cliopatria (82.4)
   is a source mismatch, not a real change.

2. **Kept 1908 split.** CShapes confirms Bosnia annexation
   added 5.8 sq deg (~50K km²): 74.7 → 80.5. Real territorial
   change.

3. **Fixed AUH-1908-1918 successor list.** Was: AUT-1918-2025,
   HUN-1918-1919, AUT-1918-1919. Now: AUT-1918-1919,
   HUN-1918-1919, F51-1918-1938, F248-1918-1919, POL-1918-1919.

4. **Fixed AUT-1918-1919.** Confirmed legitimate (CShapes shows
   25.5 → 10.0 sq deg at Saint-Germain, 10 Sept 1919). Fixed
   successor → AUT-1918-2025. Fixed AUT-1918-2025 predecessor
   → AUT-1918-1919.

5. **Fixed predecessor fields** on F51-1918-1938, F248-1918-1919,
   POL-1918-1919 to include AUH-1908-1918.

Open questions on auh-1800-1908: 1859 Lombardy loss and 1866
Venetia loss are candidate further split points.

## decision-tur-1800-1912-delete
**Date:** 2026-04-13
**Touched:** TUR-1800-1912 (deleted from CSV)
**Source:** none
**Kind:** decision

Resolved `proposal-tur-1800-1912-duplication`. Human confirmed
deletion. TUR-1800-1912 was a duplicate of the OTT chain
(OTT-1800-1886 → OTT-1886-1908 → OTT-1908-1912) covering the
same entity (COW 640) and time range. The OTT chain has proper
predecessor/successor links and substantive notes; TUR-1800-1912
was an orphan with notes=NA. No wiki page existed for it.

## decision-deu-1866-split
**Date:** 2026-04-13
**Touched:** DEU-1800-1866 (new), DEU-1866-1871 (new), DEU-1800-1871 (deleted), DEU-1871-1919
**Source:** wikipedia-german-empire-2026-04-11
**Kind:** decision

Further split of the German chain at 1866. The Austro-Prussian War
resulted in Prussia annexing ~95,000 km² (Hanover, Hesse-Kassel,
Nassau, Frankfurt, Schleswig-Holstein) and forming the North German
Confederation. This is a major territorial change that warrants a
split under the WHEP territorial-change rule.

German chain is now: DEU-1800-1866 (Prussia) → DEU-1866-1871
(North German Confederation) → DEU-1871-1919 (German Empire) →
DEU-1919-1920 → DEU-1920-1938 → DEU-1938-1945 → F77/F78 →
DEU-1990-2025.

## decision-deu-ger-restructure
**Date:** 2026-04-13
**Touched:** DEU-1800-1871 (new), DEU-1871-1919 (new), DEU-1800-1919 (deleted), GER-1800-2025 (deleted), DEU-1919-1920
**Source:** wikipedia-german-empire-2026-04-11
**Kind:** decision

Resolved `proposal-deu-ger-chain-audit`. Human decided:
- Territorial changes require splits → split DEU-1800-1919 at
  1871 (German unification + Alsace-Lorraine annexation).
- GER-1800-2025 aggregate row is useless → deleted from CSV.
- The German chain is now: DEU-1800-1871 (Prussia) →
  DEU-1871-1919 (German Empire) → DEU-1919-1920 → DEU-1920-1938
  → DEU-1938-1945 → F77/F78 → DEU-1990-2025.

CSV changes: DEU-1800-1919 split into DEU-1800-1871 (COW 255)
and DEU-1871-1919 (COW 255). GER-1800-2025 deleted.
DEU-1919-1920 predecessor updated. Net row change: 0
(+1 split, -1 deleted).

Remaining open question: 1866 Austro-Prussian War is a candidate
further split within DEU-1800-1871 (Prussia annexed ~95K km²).
Filed as oq-1866-split-candidate on deu-1800-1871.

## decision-f228-rename
**Date:** 2026-04-13
**Touched:** F228-1905-1914, F228-1914-1917, F228-1917-1918, F228-1918-1920, F228-1920-1921, F228-1921-1940, F228-1856-1905, F228-1940-1945, F228-1945-1991
**Source:** wikipedia-russian-empire-2026-04-11
**Kind:** decision

Resolved `proposal-f228-ussr-anachronism`. Human signed off on
renaming polity_name (keeping polity_code unchanged). Six wiki
pages renamed:

| Code | Old name | New name |
|---|---|---|
| F228-1905-1914 | USSR (1905-1914) | Russian Empire (1905-1914) |
| F228-1914-1917 | USSR (1914-1917) | Russian Empire (1914-1917) |
| F228-1917-1918 | USSR (1917-1918) | Russia (1917-1918) |
| F228-1918-1920 | USSR (1918-1920) | RSFSR (1918-1920) |
| F228-1920-1921 | USSR (1920-1921) | RSFSR (1920-1921) |
| F228-1921-1940 | USSR (1921-1940) | RSFSR/USSR (1921-1940) |

CSV updated for F228-1921-1940 (the only row where the CSV name
was still wrong). Cross-references from f228-1856-1905,
f228-1940-1945, and f228-1945-1991 updated. Contradictions
sections on all affected pages cleared and pointed to this entry.

## lint-2026-04-13b
**Date:** 2026-04-13
**Touched:** 144 polity pages (citation retrofit), 53 pages (draft→reviewed), index.md
**Source:** none
**Kind:** lint

Full 11-check lint + Tier 1 fixes.

**Lint findings** (345 polity pages, 1386 CSV rows, 25% coverage):
1. Schema: all 345 pass. 2. CSV↔wiki parity: 1041 CSV rows lack
pages; 0 orphans. 3. Citation health: 423 unsupported bullets across
144 pages; 5 China pages >50% database-only. 4. Contradictions: ~10
substantive, all <3 days old. 5. Staleness: zero. 6. Index: 103
pages missing, reviewed count wrong. 7. Sources: all 14 cited.
8. CSV oddities: F228-1921-1940 anachronism, 67 orphan rows.
9. Coverage gaps: auh-1908-1918, f51-1918-1938 predecessor=NA bugs.
10. Polygons: 150 rows lack geometry. 11. Obsidian: clean.

**Tier 1 fixes applied:**
- **Citation retrofit**: added citation tags to 423 unsupported
  bullets across 144 pages. Biger-cited pages got `[biger-1995 §X]`;
  Wikipedia-cited pages got `[wikipedia-* §X]`; CShapes/COW-only
  pages got `[database]`. Post-1994 events on Biger pages tagged
  `[database]` (Biger published 1995).
- **Draft→reviewed**: promoted 53 pages meeting criteria (≥3 ext
  citations, ≥2 sources, 0 unresolved OQs, no contradictions).
  Total reviewed: 71 (was 18).
- **Index refresh**: added 103 missing pages to continent sections;
  updated reviewed count to 71.
- **Predecessor bugs**: auh-1908-1918 and f51-1918-1938 already
  document correct predecessors in wiki text; the bug is in CSV
  `predecessor` column (already logged as proposals).

## lint-2026-04-13
**Date:** 2026-04-13
**Touched:** (index only)
**Source:** none
**Kind:** lint

Post-Biger-final-batch lint. 345 polity pages, 1386 CSV rows (25%
coverage). Schema conformance: all 345 pages pass. Obsidian
compatibility: all pass (no HTML anchors, no reference-style links).
Citation health: 140 pages (41%) have at least one unsupported
bullet — mostly bulk-generated pages from autonomous iterations.
5 China chain pages have >50% database-only citations. 32 pages
have non-empty Contradictions sections, all recent (<3 days old).
No staleness (all last_ingest within last 3 days). No orphan pages,
no unreachable sources. Index coverage numbers updated.

## biger-ingest-final-batch
**Date:** 2026-04-13
**Touched:** BWA-1966-2025, COG-1960-2025, ERI-1882-2025, GAB-1960-2025, GMB-1800-2025, GEO-1991-2025, GNB-1879-2025, LSO-1966-2025, LBR-1847-2025, LIE-1800-2025, MNG-1911-2025, NAM-1884-2025, NER-1960-2025, NOR-1800-2025, PRT-1800-2025, SMR-1800-2025, SLE-1800-2025, SOM-1960-2025, SWE-1800-1809, CHE-1800-2025, TZA-1964-2025, TGO-1960-2025, ZWE-1890-2025, ESH-1800-2025
**Source:** biger-1995
**Kind:** ingest

Final comprehensive sweep of Biger 1995 to extract all remaining
country entries not previously ingested. Added 36 new §-sections to
[biger-1995](sources/biger-1995.md): botswana, congo, eritrea, gabon,
gambia, georgia, guinea-bissau, lesotho, liberia, liechtenstein,
mongolia, namibia, niger, norway, portugal, san-marino, sierra-leone,
somalia, sweden, switzerland, tanzania, togo, zimbabwe, western-sahara,
iceland, fiji, tonga, vatican-city, sao-tome-and-principe,
antigua-and-barbuda, grenada, kiribati, saint-kitts-and-nevis,
saint-lucia, saint-vincent.
Also added 14 dependency/territory sections (anguilla, greenland,
guadeloupe, guam, american-samoa, faeroe-islands, falkland-islands,
christmas-island, cocos-islands, saint-helena, saint-pierre-and-miquelon,
macao, saint-martin, cook-islands) plus island state sections (iceland,
fiji, tonga, vatican-city, sao-tome-and-principe, antigua-and-barbuda,
grenada, kiribati, saint-kitts-and-nevis, saint-lucia, saint-vincent).
Created 6 new polity pages (ERI-1882-2025, GAB-1960-2025, LIE-1800-2025,
MNG-1911-2025, SMR-1800-2025, ESH-1800-2025) and updated 18 existing
pages with Biger citations. Source file now has 203 §-sections.
All mainland countries, island states, and dependencies with entries
fully extracted. Confirmed no entries for: Bahamas, Barbados, Maldives,
Seychelles. Biger 1995 is now fully extracted. Polity page propagation
for island/dependency entries deferred (minimal Biger content).

## biger-ingest-central-america-caribbean
**Date:** 2026-04-12
**Touched:** BLZ-1800-2025, CRI-1800-2025, CUB-1800-2025, DMA-1800-2025, DOM-1800-2025, GTM-1821-2025, HND-1800-2025, HTI-1800-2025, JAM-1800-2025, NIC-1800-2025, PAN-1903-2025, SLV-1821-2025, TTO-1800-2025, GUY-1800-2025, SUR-1975-2025
**Source:** biger-1995
**Kind:** ingest

Created 15 polity pages for Central America, Caribbean, and South America
from Biger 1995 (The Encyclopedia of International Boundaries). Each page
contains sourced claims from the relevant Biger entries with page citations.
Countries covered: Belize, Costa Rica, Cuba, Dominica, Dominican Republic,
Guatemala, Honduras, Haiti, Jamaica, Nicaragua, Panama, El Salvador,
Trinidad and Tobago, Guyana, and Suriname. Also added 15 new sections to
[biger-1995](sources/biger-1995.md) with fair-use quotes and page references.

## autonomous-38-bulk-remaining
**Date:** 2026-04-12
**Touched:** 987 polity pages (bulk)
**Source:** polities_database.csv
**Kind:** ingest

Bulk creation of ALL remaining polity pages from CSV metadata:
486 national multi-row chain rows + 501 subnational/aggregate rows.
Generated programmatically with predecessor/successor inline links
and CSV notes where available.

**Wiki now has 1386 polity pages — 100% CSV coverage.** Every row
in data/final/polities_database.csv has a corresponding wiki page.

Pages created in this bulk pass have minimal content (CSV-derived
only). The ~220 hand-crafted pages from earlier iterations have
richer sourced content from Biger, CShapes, COW, and Wikipedia.
Future ingests should deepen the auto-generated pages with actual
source citations.

---

## autonomous-37-bulk-single-rows
**Date:** 2026-04-12
**Touched:** 179 polity pages (bulk)
**Source:** polities_database.csv
**Kind:** ingest

Bulk creation of 179 single-row continuous polity pages — states
with predecessor=NA, successor=NA, end_year=2025, type=national.
Generated programmatically from CSV metadata. Covers small island
states, micro-states, dependencies, and remaining medium states.
Wiki now has ~399 pages (~29% of CSV).

---

## autonomous-35-world-states
**Date:** 2026-04-12
**Touched:** CAN-1866-1948, CAN-1948-2025, AUS-1901-2025, THA-1800-1893, THA-1893-1904, THA-1904-1907, THA-1907-1909, THA-1909-2025, KOR-1948-2025, TWN-1896-2025, SAU-1932-2000, SAU-2000-2025, SAU-1924-1932
**Source:** database
**Kind:** ingest

Created 12 polity pages across 6 country chains: Canada (2 rows:
Confederation through Newfoundland split), Australia (1 row: federation
to present), Thailand (5 rows: Siam's successive territorial losses to
France and Britain 1893-1909), South Korea (1 row: 1948 to present),
Taiwan (1 row: 1896 to present), Saudi Arabia continuation (2 rows:
1932-2000 kingdom + 2000-2025 post-Yemen border settlement). Also
updated [sau-1924-1932](polities/sau-1924-1932.md) to replace TODO
successor links with proper inline links to the new sau-1932-2000 page.

---

## autonomous-36-africa
**Date:** 2026-04-12
**Touched:** ZAF-1828-2025, DZA-1831-2025, TUN-1881-2025, LBY-1951-2025, MAR-1911-1958, MAR-1958-1975, MAR-1975-1979, MAR-1979-2025, NGA-1914-1961, NGA-1961-2025, GHA-1957-2025, COD-1960-2025, KEN-1963-2025
**Source:** database
**Kind:** ingest

Created 13 polity pages for major African states: South Africa (1 row),
Algeria (1), Tunisia (1, cross-refs Biger), Libya (1), Morocco (4-row
chain split on Western Sahara events), Nigeria (2-row chain split on
1961 Cameroons plebiscite), Ghana (1), DR Congo (1), Kenya (1). All
pages are brief drafts citing [database] for CSV-derived facts. Open
questions flagged: ZAF 1828 start date rationale; DZA missing COW code;
MAR Western Sahara territorial overlap; MAR 1911 vs 1912 start.

---

## autonomous-34-south-america
**Date:** 2026-04-12
**Touched:** ARG-1800-1899, ARG-1899-1902, ARG-1902-2025, CHL-1810-1899, CHL-1899-1902, CHL-1902-2025, COL-1800-1830, COL-1830-1903, COL-1903-1922, COL-1922-2025, PER-1825-1909, PER-1909-1922, PER-1922-1942, PER-1942-2025, BOL-1825-1903, BOL-1903-1909, BOL-1909-1938, BOL-1938-2025, VEN-1821-2025, ECU-1800-1942, ECU-1942-2025, PRY-1811-1938, PRY-1938-2025, URY-1828-2025
**Source:** database
**Kind:** ingest

Created 24 polity pages for 8 South American national chains:
Argentina (3 rows), Chile (3), Colombia (4), Peru (4), Bolivia (4),
Venezuela (1), Ecuador (2), Paraguay (2), Uruguay (1). Colombia
chain has CSV notes for Gran Colombia and post-Gran Colombia periods;
all other rows have notes=NA. Cross-links between chains: Bolivia
1903 split = Treaty of Petropolis (Acre to Brazil, matching
BRA-1800-1903 end); Peru/Ecuador 1942 split = Protocol of Rio de
Janeiro; Bolivia/Paraguay 1938 split = Chaco War settlement.
Venezuela and Uruguay are single continuous rows with stable borders.

---

## autonomous-33-egy-eth
**Date:** 2026-04-12
**Touched:** EGY-1800-1899, EGY-1800-1922, EGY-1899-1925, EGY-1922-1925, EGY-1925-1967, EGY-1967-1979, EGY-1979-2025, ETH-1800-1889, ETH-1889-1897, ETH-1897-1902, ETH-1902-1907, ETH-1907-1952, ETH-1952-1993, ETH-1993-2025
**Source:** database
**Kind:** ingest

Created 14 polity pages: 7 for the Egypt chain and 7 for the Ethiopia
chain. CSV bugs flagged for Egypt: (1) Two overlapping chains --
EGY-1800-1899 and EGY-1800-1922 coexist with the same start year,
similar to the OTT/TUR overlap pattern; EGY-1800-1922 is a dead-end
row (succ=NA); (2) Broken chain link -- EGY-1899-1925 has succ=NA and
EGY-1922-1925 has pred=NA despite contiguous dates and matching
cow/iso3; these should be linked. Ethiopia chain is clean with no
broken links. Italian occupation (1936-1941) within ETH-1907-1952
flagged as an open question regarding CShapes continuity coding.

---

## autonomous-32-ind-idn
**Date:** 2026-04-12
**Touched:** IND-1800-1893, IND-1893-1914, IND-1914-1937, IND-1937-1947, IND-1947-1949, IND-1949-2025, IDN-1800-1889, IDN-1889-1949, IDN-1945-1949, IDN-1949-1969, IDN-1969-1976, IDN-1976-2002, IDN-2002-2025
**Source:** database
**Kind:** ingest

Created 13 polity pages: 6 for the India chain (British India
through Republic of India) and 7 for the Indonesia chain (Dutch
East Indies through modern Indonesia). CSV bugs flagged: (1) IND
chain break — IND-1800-1893 has successor=NA and IND-1893-1914 has
predecessor=NA despite contiguous dates and matching cow/iso3;
(2) cow=750 shared between early Indonesia rows (IDN-1800-1889,
IDN-1889-1949) and all India rows — likely a CSV error (independent
Indonesia uses cow=850); (3) IDN-1889-1949 and IDN-1945-1949 have
overlapping date ranges reflecting the colonial-to-independent
transition.

---

## autonomous-31-jpn-irn
**Date:** 2026-04-12
**Touched:** JPN-1800-1895, JPN-1895-1945, JPN-1945-1952, JPN-1952-2025, IRN-1800-1828, IRN-1828-2025
**Source:** database
**Kind:** ingest

Created 6 polity pages: 4 for the Japan chain (pre-imperial through
modern) and 2 for the Iran/Persia chain (Qajar pre-Turkmenchay and
post-Turkmenchay). All sourced from CSV notes. Japan pages cross-ref
[f228-1856-1905](polities/f228-1856-1905.md) for the Treaty of
Portsmouth (1905). Iran pages cross-ref
[f228-1800-1856](polities/f228-1800-1856.md) for the Russian side of
the Caucasus conquest. Open questions flagged: COW code NA across all 4
JPN rows (likely 740), Gulistan (1813) as mid-row split candidate for
IRN, and Iran's 198-year single row.

---

## autonomous-30-china
**Date:** 2026-04-12
**Touched:** CHN-1800-1895, CHN-1895-1912, CHN-1913-1914, CHN-1914-1921, CHN-1921-1945, CHN-1945-1947, CHN-1947-1949, CHN-1949-1950, CHN-1950-2025
**Source:** cshapes-2.0, cow-state-system-v2024
**Kind:** ingest

Created nine polity pages for the complete China chain (1800-2025). The chain
has two content-rich rows -- CHN-1800-1895 (96-year Qing Dynasty, Opium Wars
through Treaty of Shimonoseki) and CHN-1950-2025 (76-year PRC, Hong Kong and
Macau returns) -- and seven shorter transitional rows corresponding to CShapes
polygon changes from concession areas, Japanese occupation zones, warlord-era
fragmentation, and Civil War territorial shifts. Key open questions flagged:
oq-cow-code-na on CHN-1950-2025 (CSV has cow=NA, should be 710), oq-taiwan-status
(ROC/PRC territorial dispute affecting polygon coverage), oq-opium-war-split-candidate
(1842/1860 treaties as candidate mid-row splits in the 96-year Qing row), and
several oq-*-split-event questions on the transitional rows where the specific
CShapes polygon-change driver is not yet documented. All pages draft status,
inline links only.

## autonomous-29-mex-bra
**Date:** 2026-04-12
**Touched:** MEX-1800-1848, MEX-1848-2025, BRA-1800-1903, BRA-1903-1909, BRA-1909-2025
**Source:** cshapes-2.0, cow-state-system-v2024
**Kind:** ingest

Created five polity pages: two for Mexico (split at 1848 Treaty of Guadalupe
Hidalgo) and three for Brazil (splits at 1903 and 1909). Mexico chain covers
Spanish colonial era through independence (1821), massive territorial loss to
the US (~55% at Guadalupe Hidalgo), Gadsden Purchase (sub-threshold), and
modern stable borders. Brazil chain covers Portuguese colony through
independence (1822), Empire, Republic, Acre acquisition (Treaty of Petropolis
1903), and modern Brazil. Key open questions: the 1909 Brazil split event is
unknown (oq-1909-split-event), and both chains have independence events
mid-row rather than as CSV splits (oq-independence-1821, oq-independence-1822).
All pages draft status, inline links only.

## autonomous-28-usa
**Date:** 2026-04-12
**Touched:** USA-1800-1803, USA-1803-1848, USA-1848-1867, USA-1867-1959, USA-1959-2025
**Source:** cshapes-2.0, cow-state-system-v2024, cliopatria-v0.1.3
**Kind:** ingest

Created 5 polity pages for the complete USA chain (1800-2025).
The chain splits on major territorial acquisitions: Louisiana
Purchase (1803), Treaty of Guadalupe Hidalgo (1848), Alaska
Purchase (1867), and Alaska/Hawaii statehood (1959). CSV notes
are rich and directly cited as [database]. COW code 2 confirmed
from `cow_state_system.csv` (continuous from 1816-01-01). Noted
that only the final row (USA-1959-2025) has `cow_code = 2` in
the CSV; the four predecessor rows have NA — same pipeline
omission as F228 pre-1886 rows. Cross-referenced
[f228-1856-1905](polities/f228-1856-1905.md) for the Russian
side of the 1867 Alaska sale and
[esp-1800-2025](polities/esp-1800-2025.md) for the Spanish side
of the 1898 war.

---

## csv-fix-audit-findings-1-4
**Date:** 2026-04-12
**Touched:** data/final/polities_database.csv
**Source:** wiki audit (proposal-wiki-vs-csv-audit-2026-04-12)
**Kind:** ingest

Applied 36 CSV fixes from the wiki-vs-CSV audit:

**Finding 1 (5 fixes):** Renamed mislabeled F228 rows: "USSR"
→ "Russian Empire" (1905-1917), "Russia" (1917-1918), "RSFSR"
(1918-1921). Per wikipedia-russian-empire-2026-04-11.

**Finding 2 (20 fixes):** Fixed 12 predecessor=NA bugs and 8
successor=NA bugs. Complete chain graphs now exist for:
F51 (Czechoslovakia), F248 (Yugoslavia), POL (Poland), BEL
(Belgium), FIN (Finland), DEU-1938→F77/F78 (Germany WWII→
occupation), SER→F248 (Serbia→Yugoslavia), NLD→BEL+LUX.

**Finding 3 (10 fixes):** Corrected COW codes: DEU 260→255,
F228-pre-1905 NA→365, NLD NA→210, SER/SCG NA→345.

**Finding 4 (1 fix):** GER-1800-2025 polity_type national →
aggregate. Per 6 docs/ files documenting it as trade aggregate.

---

## proposal-wiki-vs-csv-audit-2026-04-12
**Date:** 2026-04-12
**Touched:** (audit only — no files modified)
**Source:** all wiki sources cross-referenced against CSV
**Kind:** proposal

Systematic audit of all 119 wiki pages against the CSV. The wiki
is the primary source of truth (built on Biger, CShapes, COW,
Wikipedia). Every finding is a CSV error per sourced evidence.

### 1. MISLABELED ROWS (5 rows)
F228-1905-1914 through F228-1920-1921 labeled "USSR" but USSR
didn't exist until 30 Dec 1922. Should be "Russian Empire" or
"RSFSR." See proposal-f228-ussr-anachronism.

### 2. MISSING PREDECESSOR/SUCCESSOR LINKS (16 broken)
12 predecessor=NA bugs: F51 chain (3), F248 chain (4), POL,
BEL, FIN, F77, F78. 4 successor=NA bugs: DEU-1938-1945, SER,
F51 chain, NLD-1800-1830 (missing BEL/LUX as successors).

### 3. WRONG COW CODES (10 rows)
DEU-1800-1919 (260→255), F228-1800-1856 (NA→365), F228-1856-1905
(NA→365), NLD-1800-1830 (NA→210), NLD-1830-2025 (NA→210),
SER-1816-1913 (NA→345), SER-1913-1915 (NA→345), SER-1913-1918
(NA→345), SCG-1992-2006 (NA→345), SER-2006-2008 (NA→345).

### 4. POLITY_TYPE ERROR (1 row)
GER-1800-2025: CSV says "national" but 6 docs/ files say
"aggregate." See proposal-deu-ger-chain-audit Finding 1.

### 5. NOTES=NA GAPS
102/119 wiki rows (85%) have notes=NA. Most egregious: DEU,
F228-1905+, F51, F248, POL, BGR, HUN, ROU chains.

### 6. SPLIT DATE INCONSISTENCIES (3 confirmed)
- AUH 1867: constitutional not territorial (Biger: 1866 was the
  real turning point)
- OTT 1886: CShapes temporal floor, not a historical event
- OTT 1912 end: Ottoman Empire continued to 1918

**Priority**: Apply Findings 1-4 to CSV. Finding 5 backfill from
wiki. Finding 6 needs human split-policy decisions.

---

## autonomous-26-final-successors
**Date:** 2026-04-12
**Touched:** SER-2006-2008, SRB-2008-2025, KOS-2008-2025, ARM-1991-2025, AZE-1991-2025, GEO-1991-2025, KAZ-1991-2025, KGZ-1991-2025, TJK-1991-2025, TKM-1991-2025, UZB-1991-2025, SCG-1992-2006, F228-1945-1991
**Source:** cshapes-2.0, cow-state-system-v2024, biger-1995
**Kind:** ingest

Autonomous iteration 26. Creates 11 polity pages for final successor
states and updates 2 existing pages:

**Serbian chain (3 pages):**
- **SER-2006-2008** -- Transitional Serbia (Montenegro independence to
  Kosovo independence). 3-year row.
- **SRB-2008-2025** -- Modern Serbia (~77,474 km², excluding Kosovo).
- **KOS-2008-2025** -- Kosovo (independence 17 February 2008, ~10,887 km²).

**Post-Soviet Caucasus (3 pages):**
- **ARM-1991-2025** -- Armenia. Nagorno-Karabakh conflict, 2020/2023 wars.
- **AZE-1991-2025** -- Azerbaijan. Oil-rich Caspian state, Karabakh recapture.
- **GEO-1991-2025** -- Georgia. Abkhazia/South Ossetia, 2008 war. Biger source.

**Post-Soviet Central Asia (5 pages):**
- **KAZ-1991-2025** -- Kazakhstan (~2.7M km², 9th largest country).
- **KGZ-1991-2025** -- Kyrgyzstan. 2005/2010 revolutions.
- **TJK-1991-2025** -- Tajikistan. Civil War 1992-1997.
- **TKM-1991-2025** -- Turkmenistan. Gas-rich, authoritarian.
- **UZB-1991-2025** -- Uzbekistan. Most populous Central Asian state.

**Updated existing pages:**
- [scg-1992-2006](polities/scg-1992-2006.md): removed TODO from
  SER-2006-2008 successor link (now live). Resolved
  oq-serbia-successor-page.
- [f228-1945-1991](polities/f228-1945-1991.md): linked all 8
  Caucasus/Central Asian successor pages. Resolved
  oq-15-successor-pages (all 15 now have pages).

---

## autonomous-25-post-dissolution
**Date:** 2026-04-12
**Touched:** RUS-1991-2014, RUS-2014-2025, UKR-1991-2014, UKR-2014-2025, BLR-1991-2025, EST-1991-2025, LVA-1991-2025, LTU-1991-2025, MDA-1991-2025, CZE-1993-2025, SVK-1993-2025, F248-1991-1992, SVN-1992-2025, HRV-1992-2025, BIH-1992-2025, MKD-1991-2025, SCG-1992-2006, MNE-2006-2025, F51-1947-1993, F248-1920-1991, F228-1945-1991
**Source:** cshapes-2.0, cow-state-system-v2024
**Kind:** ingest

Autonomous iteration 25. Creates 18 polity pages for modern
post-dissolution states and updates 3 existing pages:

**Post-Soviet European (9 pages + 2 continuations):**
- **RUS-1991-2014** and **RUS-2014-2025** -- Russia split at 2014
  Crimea annexation. Post-Soviet Federation, CIS, Chechen Wars, Putin.
- **UKR-1991-2014** and **UKR-2014-2025** -- Ukraine split at 2014
  Crimea loss. Orange Revolution, Euromaidan, 2022 invasion.
- **BLR-1991-2025** -- Belarus. Lukashenko since 1994.
- **EST-1991-2025**, **LVA-1991-2025**, **LTU-1991-2025** -- Baltic
  states. All EU/NATO 2004.
- **MDA-1991-2025** -- Moldova. Transnistria conflict.

**Czech/Slovak (2 pages):**
- **CZE-1993-2025** and **SVK-1993-2025** -- Velvet Divorce successors.

**Yugoslav successors (7 pages):**
- **F248-1991-1992** -- 2-year transitional dissolution row.
- **SVN-1992-2025**, **HRV-1992-2025**, **BIH-1992-2025** -- Slovenia,
  Croatia, Bosnia.
- **MKD-1991-2025** -- North Macedonia (dual predecessor).
- **SCG-1992-2006** -- Serbia and Montenegro (FRY then State Union).
- **MNE-2006-2025** -- Montenegro (2006 independence).

**Updated existing pages:**
- [f51-1947-1993](polities/f51-1947-1993.md): removed TODO from CZE/SVK
  successor links (now live). Resolved oq-velvet-divorce-successors.
- [f248-1920-1991](polities/f248-1920-1991.md): linked to
  f248-1991-1992 and mkd-1991-2025. Partially resolved
  oq-dissolution-successor-gap.
- [f228-1945-1991](polities/f228-1945-1991.md): linked 9 European
  successor pages. Partially resolved oq-15-successor-pages (6
  Central Asian/Caucasus successors still needed).

---

## autonomous-24-f228-ser
**Date:** 2026-04-12
**Touched:** F228-1945-1991, SER-1913-1915, SER-1913-1918, F228-1940-1945, SER-1816-1913
**Source:** cshapes-2.0, cow-state-system-v2024, wikipedia-russian-empire-2026-04-11, biger-1995
**Kind:** ingest

Autonomous iteration 24. Creates 3 polity pages and updates 2:

- **F228-1945-1991** -- 47-year row. Final row in the F228 chain
  (11 rows, 191 years). Soviet superpower era. Cold War. Gorbachev
  reforms. Dissolved 26 December 1991 into 15 successor republics
  -- the largest dissolution event in the wiki. None of the 15
  successor pages exist yet (massive coverage gap). Biger §russia
  confirms 15 republics and 25 million Russian diaspora.
- **SER-1913-1915** -- 3-year row. Post-Balkan Wars Serbia through
  WWI occupation. Gained Kosovo and Macedonia. Assassination of
  Archduke Franz Ferdinand. Overrun by Central Powers late 1915.
- **SER-1913-1918** -- 6-year row overlapping with SER-1913-1915.
  Dual predecessor (unusual). Represents Serbia's continued legal
  existence including government-in-exile on Corfu. CSV successor=NA
  but historically became core of Yugoslavia (F248) -- reciprocal
  gap with f248-1918-1919's predecessor=NA bug.

Updated [f228-1940-1945](polities/f228-1940-1945.md): removed TODO
from successor link (now live). Updated
[ser-1816-1913](polities/ser-1816-1913.md): removed TODO from
successor links (now live).

---

## autonomous-22-fin-alb-f51-f248
**Date:** 2026-04-12
**Touched:** FIN-1917-1940, FIN-1940-2025, ALB-1913-2025, F51-1938-1945, F51-1945-1947, F51-1947-1993, F248-1920-1991
**Source:** cshapes-2.0, cow-state-system-v2024, biger-1995
**Kind:** ingest

Autonomous iteration 22. Creates 7 polity pages:

- **FIN-1917-1940** -- 24-year row. Finnish independence from Russia
  (1917). Civil War 1918. Treaty of Tartu 1920. Winter War ends with
  Moscow Peace Treaty (1940), ~10% territory lost.
- **FIN-1940-2025** -- 86-year row. Post-Winter-War Finland.
  Continuation War 1941-1944. Paris Peace Treaty 1947. EU 1995. NATO
  2023. ~338,000 km².
- **ALB-1913-2025** -- 113-year continuous row. Independence from Ottoman
  Empire. Treaty of London 1913. Italian occupation 1939-1943. Hoxha
  communist regime 1944-1985. ~28,748 km².
- **F51-1938-1945** -- 8-year row. Munich Agreement, First Vienna Award,
  German occupation. COW gap 1939-1945.
- **F51-1945-1947** -- 3-year row. Restored Czechoslovakia. Benes
  decrees. Ruthenia ceded to USSR.
- **F51-1947-1993** -- 47-year row. Communist Czechoslovakia. Prague
  Spring 1968. Velvet Revolution 1989. Velvet Divorce 1993 into CZE
  and SVK (successor pages TODO).
- **F248-1920-1991** -- 72-year row. Kingdom of Yugoslavia / Tito's
  Yugoslavia. COW gap 1941-1945. Dissolution began 1991. CSV only lists
  MKD as successor (major gap -- 6+ successor states).

Also updated 2 predecessor pages (f51-1918-1938, f248-1918-1919)
replacing plain-text successor references with live inline links.

---

## autonomous-21-close-chains
**Date:** 2026-04-12
**Touched:** POL-1921-1945, POL-1945-2025, HUN-1938-1947, HUN-1947-2025, BGR-1919-1940, BGR-1940-2025, ROU-1919-1920, ROU-1920-1940, ROU-1940-2025
**Source:** cshapes-2.0, cow-state-system-v2024
**Kind:** ingest

Autonomous iteration 21. Creates 9 polity pages closing 4 chains to
2025:

- **POL-1921-1945** -- 25-year row. Interwar Poland (Second Polish
  Republic), borders settled by Treaty of Riga 1921 (~389,000 km²).
  September 1939 invasion. COW gap 1939-1945.
- **POL-1945-2025** -- 81-year row. Post-WWII Poland, borders shifted
  westward (Oder-Neisse line). Communist period, 1989 transition, EU
  2004. ~312,700 km².
- **HUN-1938-1947** -- 10-year row. Vienna Awards expansion then
  contraction. Treaty of Paris (1947) restored Trianon borders.
- **HUN-1947-2025** -- 79-year row. Post-WWII Hungary at Trianon
  borders (~93,000 km²). 1956 Revolution, 1989 transition, EU 2004.
- **BGR-1919-1940** -- 22-year row. Post-Neuilly interwar Bulgaria.
  Treaty of Craiova (1940) returned Southern Dobruja.
- **BGR-1940-2025** -- 86-year row. WWII Axis, communist period, 1989
  transition, EU 2007. ~111,000 km².
- **ROU-1919-1920** -- 2-year transitional row. Treaties of
  Saint-Germain and Trianon formalizing Greater Romania borders.
- **ROU-1920-1940** -- 21-year row. Greater Romania at maximum extent
  (~295,000 km²). Three simultaneous territorial losses in 1940.
- **ROU-1940-2025** -- 86-year row. Reduced Romania, regained northern
  Transylvania (1947) but lost Bessarabia permanently. 1989 Revolution,
  EU 2007. ~238,000 km².

Also updated 4 predecessor pages (pol-1920-1921, hun-1920-1938,
bgr-1918-1919, rou-1918-1919) replacing TODO successor links with live
inline links.

---

## autonomous-17-swe-ser
**Date:** 2026-04-12
**Touched:** SWE-1800-1809, SWE-1809-1814, SWE-1814-1905, SER-1816-1913
**Source:** cshapes-2.0, cow-state-system-v2024, biger-1995, wikipedia-ottoman-2026-04-11
**Kind:** ingest

Autonomous iteration 17. Creates 4 polity pages:

- **SWE-1800-1809** -- 10-year row covering the last years of the
  Swedish-Finnish union (~800,000 km²). Finland had been part of Sweden
  since the 12th century. The Finnish War (1808-1809) ended with the
  Treaty of Fredrikshamn, ceding Finland to Russia (-42% territory).
  Cross-references [f228-1800-1856](polities/f228-1800-1856.md) for the
  Russian acquisition side.
- **SWE-1809-1814** -- 6-year transitional row. Sweden without Finland
  before gaining Norway (~443,000 km²). Revolution of 1809 replaced
  Gustav IV Adolf.
- **SWE-1814-1905** -- 92-year row covering the Sweden-Norway personal
  union. Treaty of Kiel (1814) to dissolution (1905). CShapes polygon
  761,932 km². Key OQs: oq-1905-dissolution-date (7 June vs 26 October),
  oq-swe-aggregate-overlap (SWE-1800-2025 exists alongside split rows).
- **SER-1816-1913** -- 98-year row from Serbian autonomy to Balkan Wars.
  Ottoman vassal gaining independence at Congress of Berlin (1878).
  CShapes cowcode=345 but CSV has cow=NA (oq-cow-code-na). Dual
  successors SER-1913-1918 and SER-1913-1915 (oq-dual-successor).

The three Swedish pages form a complete chain: swe-1800-1809 ->
swe-1809-1814 -> swe-1814-1905 with live cross-links.

---

## autonomous-16-deu-balkans
**Date:** 2026-04-12
**Touched:** DEU-1938-1945, DEU-1990-2025, GRC-1830-1913, ROU-1859-1913, BGR-1878-1913, DEU-1920-1938
**Source:** cshapes-2.0, cow-state-system-v2024, biger-1995, wikipedia-ottoman-2026-04-11
**Kind:** ingest

Autonomous iteration 16. Creates 5 polity pages and updates 1:

- **DEU-1938-1945** -- 8-year row covering Nazi Germany from Anschluss to
  unconditional surrender. CSV has successor=NA, which is a chain gap
  (territory continued through occupation zones to FRG/GDR and eventually
  DEU-1990-2025). Key OQs: oq-successor-chain-gap,
  oq-territorial-expansion-1938-1942.
- **DEU-1990-2025** -- 36-year row covering reunified Germany. Stable
  borders since 1990 (~357,000 km²). Predecessors F78 (West) and F77
  (East) pages not yet created (oq-predecessor-pages-missing).
- **GRC-1830-1913** -- 84-year row from Greek independence to Balkan Wars.
  CSV predecessor=NA but Greece was Ottoman territory (oq-ottoman-predecessor).
  Nearly doubled in area with no mid-row splits (oq-territorial-expansion).
- **ROU-1859-1913** -- 55-year row from Romanian unification to Balkan Wars.
  Congress of Berlin (1878) involved territorial exchange: gained Dobruja,
  lost Bessarabia (oq-1878-congress-of-berlin). Ottoman vassal predecessor
  gap (oq-ottoman-predecessor).
- **BGR-1878-1913** -- 36-year row from Congress of Berlin to Balkan Wars.
  Autonomous principality 1878-1908, independent kingdom 1908-1913. The
  10.28 sq deg CShapes polygon at 1908-10-05 matches the Ottoman area drop
  exactly (cross-ref: autonomous-1-bosnia-double-count). Eastern Rumelia
  unification 1885 is a candidate mid-row split (oq-1885-eastern-rumelia).
- **DEU-1920-1938** updated: successor TODO links replaced with live links
  to [deu-1938-1945](polities/deu-1938-1945.md).

---

## autonomous-14-deu-dnk-sar
**Date:** 2026-04-12
**Touched:** DEU-1919-1920, DNK-1864-1920, SAR-1800-1860, DEU-1800-1919, DNK-1800-1864, ITA-1861-1919
**Source:** wikipedia-german-empire-2026-04-11, cshapes-2.0, cow-state-system-v2024, biger-1995
**Kind:** ingest

Autonomous iteration 14. Creates 3 polity pages:

- **DEU-1919-1920** -- 2-year transitional row covering post-Versailles
  Germany (~65,000 km² metropolitan territory lost). Split date at 1920
  is ambiguous: Treaty of Versailles entered into force 10 January 1920
  is the best candidate (oq-1919-vs-1920-split-date).
- **DNK-1864-1920** -- 57-year row covering reduced Denmark without
  Schleswig-Holstein (~38,496 km²). Biger confirms 40% territory loss
  at 1864 and partial northern Schleswig return after WWI plebiscite.
- **SAR-1800-1860** -- Kingdom of Sardinia, legal continuator of Italian
  unification. COW code 338 shared with PIE-1816-1861 (44-year overlap,
  candidate duplicate: oq-sar-pie-overlap). CSV ends at 1860, Italy
  starts at 1861 (oq-1860-vs-1861).

TODO comments removed from predecessor pages: DEU-1800-1919 (2 links),
DNK-1800-1864 (2 links), ITA-1861-1919 (2 links for SAR only; PAP
TODO remains).

---

## autonomous-13-auh-successors
**Date:** 2026-04-12
**Touched:** AUT-1918-2025, HUN-1918-1919, F51-1918-1938, F248-1918-1919, POL-1918-1919, AUH-1908-1918
**Source:** wikipedia-austria-hungary-2026-04-11 (existing), cshapes-2.0, cow-state-system-v2024
**Kind:** ingest

Autonomous iteration 13. Creates all 5 Austria-Hungary successor
state pages, closing the biggest coverage gap in the wiki. CShapes
data reveals the dramatic territorial reshaping: Austria shrank
from 25.5 to 10.0 sq deg at Saint-Germain; Hungary from 37.6 to
11.0 at Trianon; Czechoslovakia formed at 17.3 sq deg; Yugoslavia
grew from Serbia's 10.0 to 28.7; Poland grew from 17.0 to 50.7.

Three CSV predecessor=NA bugs documented:
- F51-1918-1938 (Czechoslovakia) — should reference AUH
- F248-1918-1919 (Yugoslavia) — should reference AUH + Serbia
- POL-1918-1919 (Poland) — triple-partition predecessor (AUH + F228 + DEU)

TODO comments removed from all 6 successor links on
AUH-1908-1918. Wiki now has 29 polity pages.

---

## autonomous-12-modern-successors
**Date:** 2026-04-12
**Touched:** FRA-1919-2025, GBR-1921-2025, ITA-1919-2025, FRA-1800-1919, GBR-1800-1921, ITA-1861-1919
**Source:** cshapes-2.0, cow-state-system-v2024, biger-1995 (existing)
**Kind:** ingest

Autonomous iteration 12. Creates 3 modern European successor pages
— all stable-border states post-WWI. Closes predecessor→successor
chains on France, UK, and Italy.

- **FRA-1919-2025**: Post-Versailles France. COW gap 1942-1944
  (Vichy). Post-WWII 268 sq mi gained from Italy per Biger.
- **GBR-1921-2025**: Post-Irish-Treaty UK. 1927 name change.
  Northern Ireland opt-out noted.
- **ITA-1919-2025**: Post-Saint-Germain Italy. Post-WWII losses
  (Istria to Yugoslavia, small areas to France) flagged as
  candidate mid-row changes.

TODO comments removed from 3 predecessor pages. Wiki now has
24 polity pages.

---

## autonomous-11-nld-dnk-nor
**Date:** 2026-04-12
**Touched:** NLD-1830-2025, DNK-1800-1864, NOR-1800-2025, NLD-1800-1830
**Source:** cshapes-2.0, cow-state-system-v2024, biger-1995 (existing)
**Kind:** ingest

Autonomous iteration 11. Creates 3 more European polity pages:

- **NLD-1830-2025**: Rump Netherlands after Belgian secession. Closes
  successor gap on NLD-1800-1830 (TODO comment removed). Flags
  cow_code=NA (should be 210).
- **DNK-1800-1864**: Denmark with Schleswig-Holstein. Critical
  connector to the German chain — 1864 Second Schleswig War is
  the split event (Biger: "Denmark lost the whole of Schleswig-
  Holstein representing 40% of its territory"). Flags 1814 Norway
  loss as major untracked mid-row event.
- **NOR-1800-2025**: Norway continuous row. 1814 Treaty of Kiel
  (Danish → Swedish rule) and 1905 independence both within the
  row — neither triggers a WHEP split because metropolitan borders
  unchanged.

Wiki now has 21 polity pages covering 10 European states.

---

## autonomous-10-prt-bel-che
**Date:** 2026-04-12
**Touched:** PRT-1800-2025, BEL-1831-2025, CHE-1800-2025
**Source:** cshapes-2.0, cow-state-system-v2024, biger-1995 (existing §-sections)
**Kind:** ingest

Autonomous iteration 10. Creates 3 new European polity pages in a
single batch — all stable-border states requiring no new sources:

- **PRT-1800-2025**: Portugal, 226-year continuous row. Metropolitan
  borders unchanged since 1297 Treaty of Alcañices. Colonial losses
  (Brazil 1822, Africa 1974-75) tracked as separate rows. 3 OQs.
- **BEL-1831-2025**: Belgium, 195-year row from Belgian Revolution.
  Flags CSV predecessor=NA oddity (should be NLD-1800-1830). COW
  has WWII occupation gap (1940-1945). Eupen-Malmedy gain (1919)
  noted as minor untracked territorial change. 4 OQs.
- **CHE-1800-2025**: Switzerland, 226-year continuous row. Borders
  unchanged since 1815 per Biger. Perpetual neutrality. 2 OQs.

---

## biger-batch-europe-ingest-3
**Date:** 2026-04-12
**Touched:** ESP-1800-2025
**Source:** biger-1995 (1 new §-section: spain)
**Kind:** ingest

Third and final Biger batch ingest for this session. Read PDF
pages 476-477 (SPAIN main entry). Area: 194,934 sq mi. Key quote:
"Spain first lost its European dominions and then, in the
nineteenth century, its American empire." No UK main entry found
in Biger — the book has no standalone UNITED KINGDOM entry (UK
is an island with only the Ireland land boundary, covered under
IRELAND–UNITED KINGDOM at p.312). oq-biger-spain resolved.

Biger ingest summary for this session: 12 new §-sections added
(france, france-germany, france-italy, france-spain, germany,
italy, ireland, netherlands, russia, spain). Total §-sections
now: 19. All 8 oq-biger-* OQs resolved across 8 polity pages.

---

## biger-batch-europe-ingest-2
**Date:** 2026-04-12
**Touched:** ITA-1861-1919, GBR-1800-1921, F228-1856-1905, F228-1800-1856, NLD-1800-1830
**Source:** biger-1995 (5 new §-sections: italy, ireland, netherlands, russia)
**Kind:** ingest

Second Biger batch ingest. Read PDF pages 310-312 (IRELAND),
317-323 (ITALY + ITALY-SLOVENIA), 397-402 (NETHERLANDS), 451-452
(RUSSIA). Added 5 new §-sections to biger-1995.md.

Key findings:
- **ITALY**: "Italian unity... only finally achieved in the 1860s."
  Treaty of Saint-Germain (September 1919): "Italy gained Goriza,
  Trieste and the Istera peninsula populated with over 250,000
  Slavs." London Agreement date: 26 April 1915.
- **IRELAND**: "In 1800 Ireland was annexed to Britain." Partition
  "formed in 1920." Border: 224 miles (360 km). Relevant for
  GBR-1800-1921.
- **NETHERLANDS**: 16,139 sq mi [41,785 sq km]. Covers Dutch Republic
  through Belgian Revolution.
- **RUSSIA**: 6,592,849 sq mi [17,068,886 sq km]. "Rounded off their
  empire by conquering the Caucasus... central Asia and the Russian
  Far East." 1991 dissolution: "25,000,000 Russians found themselves
  living outside Russia."

Resolved: oq-biger-italy, oq-biger-uk, oq-biger-russia (on both
F228 pages), oq-biger-netherlands. 5 OQs resolved.

Still pending: SPAIN, UNITED KINGDOM main entries, and all
bilateral boundary entries for Russia, Italy, Spain.

---

## biger-batch-europe-ingest
**Date:** 2026-04-12
**Touched:** FRA-1800-1919, DEU-1800-1919, ITA-1861-1919
**Source:** biger-1995 (6 new §-sections: france, france-germany, france-italy, france-spain, germany)
**Kind:** ingest

Batch Biger 1995 ingest for major European states. Read PDF pages
222–243 covering FRANCE (main + 4 bilateral entries) and GERMANY
(main entry). Added 6 new §-sections to biger-1995.md source file.

Key findings propagated to polity pages:
- **FRA-1800-1919**: Treaty of Turin exact date (24 March 1860)
  for Nice/Savoy cession. Alsace-Lorraine: Biger confirms "Treaty
  of Versailles of 1919 placed the boundary on the July 1870
  line." France–Spain: boundary unchanged since 1659.
  oq-biger-france resolved.
- **DEU-1800-1919**: Biger confirms Bismarck unification "around
  1870." Post-WWII ethnic German expulsions quantified (10M).
  oq-biger-germany resolved.
- **ITA-1861-1919**: Biger §france-italy confirms Treaty of Turin
  (24 March 1860) and post-WWII 268 sq mi transfer to France.
  Cross-references the existing §austria section for Venetia.

UNITED KINGDOM entry not found under "GREAT BRITAIN" — Biger
uses "UNITED KINGDOM" in the U section. Deferred to next read.

---

## autonomous-9-esp-first-ingest
**Date:** 2026-04-12
**Touched:** ESP-1800-2025
**Source:** wikipedia-spain-2026-04-12 (new), cshapes-2.0, cow-state-system-v2024
**Kind:** ingest

Autonomous iteration 9. Creates the ESP-1800-2025 polity page —
a 226-year continuous row for Spain. Metropolitan borders unchanged
since 1815 despite massive colonial losses (Latin America 1810s–20s,
Cuba/Philippines 1898). CShapes confirms: single static polygon
across entire 1886–2019 coverage. Colonial territories tracked as
separate WHEP rows.

4 open questions (oq-biger-spain, oq-colonial-loss-split-candidates,
oq-civil-war-1936, oq-notes-na).

---

## autonomous-8-nld-1800-1830
**Date:** 2026-04-12
**Touched:** NLD-1800-1830, LUX-1839-2025
**Source:** wikipedia-netherlands-2026-04-12 (new), cow-state-system-v2024
**Kind:** ingest

Autonomous iteration 8. Creates the NLD-1800-1830 polity page —
the United Kingdom of the Netherlands from database floor to the
Belgian Revolution (1830). 68,095 km², 5.6M population. Three-way
dissolution: Netherlands + Belgium + Luxembourg. Closes the
predecessor gap on lux-1839-2025. New source file:
wikipedia-netherlands-2026-04-12.md.

4 open questions (oq-pre-1815-entities, oq-biger-netherlands,
oq-cow-code-na, oq-three-way-succession).

---

## autonomous-7-f228-1800-1856
**Date:** 2026-04-12
**Touched:** F228-1800-1856, F228-1856-1905
**Source:** wikipedia-russian-empire-2026-04-11 (existing), cow-state-system-v2024, cliopatria-v0.1.3
**Kind:** ingest

Autonomous iteration 7. Creates the F228-1800-1856 polity page —
the 57-year Russian Empire pre-Crimean War row. Covers Georgia
(1801), Finland (1809), Bessarabia (1812), Congress Poland (1815),
Caucasus conquests, and the Crimean War (1853-56). Closes the
predecessor gap on F228-1856-1905. No new source file needed — the
existing wikipedia-russian-empire-2026-04-11 covers pre-1856 events.

4 open questions (oq-biger-russia, oq-pre-1801-georgia-date,
oq-finnish-war-1809, oq-caucasus-conquest-timeline).

---

## lint-2026-04-12
**Date:** 2026-04-12
**Touched:** wiki/index.md
**Source:** none
**Kind:** lint

Post-session lint across all 12 polity pages, 12 sources, log,
and index. 10 checks run.

**Auto-applied:** Index OQ count corrected from "~47" to "49
unresolved (54 total, 5 resolved)". Luxembourg OQ count corrected
from "3" to "4 unresolved (1 resolved)".

**Should review (not auto-fixed):**
1. `ott-1886-1908.md` line ~112: uncited sourced claim "1885:
   Bulgarian unification with Eastern Rumelia" — ends with "Not
   captured in the current Wikipedia snapshot" rather than a
   citation. Blocks `reviewed` status (every Sourced claims bullet
   must be cited). Needs an ingest, not a lint fix.
2. 16 dangling `<!-- TODO: page not yet created -->` refs across
   8 files — these are known coverage gaps, not bugs. Highest
   priority: AUH-1908-1918 successors (6 missing pages),
   ITA-1861-1919 predecessors (2 missing).

---

## autonomous-6-ita-first-ingest
**Date:** 2026-04-12
**Touched:** ITA-1861-1919
**Source:** wikipedia-italy-2026-04-12 (new), cshapes-2.0, cow-state-system-v2024, biger-1995 §austria (cross-reference)
**Kind:** ingest

Autonomous iteration 6 (final in this loop). Creates the
ITA-1861-1919 polity page — a 59-year row from Italian
unification (17 March 1861) to the Treaty of Saint-Germain
(10 September 1919). Unlike France and UK, this row starts at a
real historical event. Has 6 predecessor entities in the CSV.

Two major mid-row territorial gains (Venetia 1866, Rome 1870)
are not CSV splits — both flagged as candidate split points,
consistent with the same pattern seen on France (1860, 1871),
Germany (1871), Austria (1866/1867), and Russia (1867, 1878).
The accumulation of these same-pattern questions across 5
separate European empires is now a strong signal that the split-
rule question needs a unified human decision.

CShapes confirms: Italy polygon 31.25 sq degrees to 1919-09-09,
then 33.05 (Trentino/Trieste/Istria gains). The CSV split at
1919 matches CShapes.

New source file: `wikipedia-italy-2026-04-12.md`. 6 open
questions (oq-biger-italy, oq-1866-venetia-split-candidate,
oq-1870-rome-split-candidate, oq-colonial-libya-1911,
oq-cow-325-from-1816, oq-notes-na).

---

## autonomous-5-gbr-first-ingest
**Date:** 2026-04-12
**Touched:** GBR-1800-1921
**Source:** wikipedia-uk-2026-04-12 (new), cshapes-2.0, cow-state-system-v2024
**Kind:** ingest

Autonomous iteration 5. Creates the GBR-1800-1921 polity page —
a 122-year row covering the UK from the database floor to the
Anglo-Irish Treaty (6 December 1921). Metropolitan territory was
remarkably stable throughout the period — the only significant
change is the 1921 Irish partition itself. The 1800 start
precedes the 1801 Act of Union by 1 year (minor label
anachronism, comparable to AUH 1800–1804).

CShapes confirms: UK polygon is 42.95 sq degrees through
1922-12-05, then drops to 33.59 at 1922-12-06 (Irish Free State
constitutional establishment). The CSV's 1921 split matches the
treaty signing date in CShapes.

New source file: `wikipedia-uk-2026-04-12.md`. 5 open questions
(oq-biger-uk, oq-1921-vs-1922-end-date, oq-colonial-empire-scope,
oq-heligoland-1890, oq-notes-na).

---

## autonomous-4-fra-first-ingest
**Date:** 2026-04-12
**Touched:** FRA-1800-1919
**Source:** wikipedia-france-2026-04-12 (new), cshapes-2.0, cow-state-system-v2024, docs/03 cross-reference
**Kind:** ingest

Autonomous iteration 4 (new loop, cap reset to 3). Creates the
FRA-1800-1919 polity page — a 120-year row covering Napoleonic
France through the Treaty of Versailles (1919-06-28). Six regime
changes within the row, none triggering a WHEP split. The sole
split at 1919 is a real territorial event (Alsace-Lorraine
return, +1.92 sq degrees in CShapes).

CSV audit of FRA chain surfaced two candidate split questions:
the 1860 Nice/Savoy gain (8,261 km², docs/03:99) and the 1871
Alsace-Lorraine loss (~14,500 km² estimated). Neither is split
in the CSV; neither has a documented rationale for not splitting.
Both flagged as open questions (Tier X: require human split-
policy decision). Also noted: `notes = NA` on both FRA rows
despite France being a major European state, and
`verification_status = REGION` rather than VERIFIED.

New source file: `wikipedia-france-2026-04-12.md` — snapshot of
*France in the long nineteenth century* and *French colonial
empire* Wikipedia articles.

---

## autonomous-3-cow-russia-dates
**Date:** 2026-04-12
**Touched:** F228-1856-1905
**Source:** cow-state-system-v2024 (statelist2024.csv)
**Kind:** autonomous

**Phase 1 (inventory):** Iteration 3 (final). Two OQs resolved
in iterations 1–2 (oq-bosnia-double-count, oq-cow-auh-dates).
Remaining Tier 1: 2 COW queries.

**Phase 2 (classification):** Unchanged from iteration 2.

**Phase 3 (selection):** `oq-cow-russia-early-empire` on
`f228-1856-1905`. Tier 1, single grep on COW data.

**Phase 4 (execution):** COW `statelist2024.csv` records Russia
(`RUS`, `ccode=365`) with a single continuous tenure from
1816-01-01 to 2024-12-31 — no breaks. The `cow_code = NA` on
F228-1800-1856 and F228-1856-1905 is an omission: later F228
rows (1905+) correctly use `cow_code = 365`. The NA likely arose
because COW codes were populated from CShapes 2.0 (starts 1886)
and not backfilled to Cliopatria-based pre-1886 rows. Updated
the sourced claim and resolved the OQ.

**Outcome:** `oq-cow-russia-early-empire` resolved. F228-1856-1905
goes from 5 to 4 unresolved open questions.

**Stop decision:** stop — iteration cap (3/3) reached.

---

## autonomous-2-cow-auh-dates
**Date:** 2026-04-12
**Touched:** AUH-1800-1867
**Source:** cow-state-system-v2024 (statelist2024.csv)
**Kind:** autonomous

**Phase 1 (inventory):** Iteration 2. State carried forward from
iteration 1; OTT-1886-1908 now at 0 unresolved OQs. Remaining
Tier 1 items: 3 COW queries (oq-cow-auh-dates, oq-cow-russia-
early-empire, oq-cow-code-255-vs-260).

**Phase 2 (classification):** Same tier structure as iteration 1,
minus the resolved oq-bosnia-double-count.

**Phase 3 (selection):** `oq-cow-auh-dates` on `auh-1800-1867`.
Tier 1, single grep on already-committed COW data. Tiebreaker:
AUH chain is the most cross-referenced (3 pages), and resolving
the COW dates here informs all three.

**Phase 4 (execution):** Extracted from
`wiki/sources/data/cow-v2024/statelist2024.csv`: Austria-Hungary
(`AUH`, `ccode=300`) has a single continuous COW tenure from
1816-01-01 to 1918-11-12. No splits at 1867 (Ausgleich) or 1908
(Bosnia). Successor entries: Austria `ccode=305` (1919-09-10 to
1938-03-13; 1955-07-27 onward), Hungary `ccode=310` (1918-11-16
onward). Updated the sourced claim and resolved the OQ.

**Outcome:** `oq-cow-auh-dates` resolved. AUH-1800-1867 goes from
5 to 4 unresolved open questions.

**Stop decision:** continue (iteration 2 of 3)

---

## autonomous-1-bosnia-double-count
**Date:** 2026-04-12
**Touched:** OTT-1886-1908
**Source:** cshapes-2.0 (ogrinfo on cshapes2_full.gpkg)
**Kind:** autonomous

**Phase 1 (inventory):** 9 polity pages, ~38 open questions across
wiki, 4 pending proposals. Focus on European polities per user
instruction.

**Phase 2 (classification):** Tier 1: 4 (COW queries + Bosnia
ogrinfo). Tier 2: 2 (Biger Germany + Russia). Tier 3: 12
(dangling page refs). Tier X: ~18 (split decisions, end-date
precision, proposal-dependent items).

**Phase 3 (selection):** `oq-bosnia-double-count` on
`ott-1886-1908`. Tier 1, single CLI query on gpkg data on disk.
Tiebreaker: this page has only 1 unresolved OQ (the other,
`oq-tunisia-boundary`, was resolved 2026-04-11) — resolving it
brings the page to 0 unresolved OQs, closest to status change.

**Phase 4 (execution):** `ogrinfo` SQL queries on
`data/geodata/cshapes2_full.gpkg` for `cowcode=640` (Ottoman),
`cowcode=3461` (Bosnia), `cowcode=3462` (Herzegovina),
`cowcode=300` (Austria-Hungary), and `cowcode=355` (Bulgaria).
Results: CShapes codes Bosnia and Herzegovina as **separate
polygons** (`status: occupied`, `owner: 300`) — they are NOT part
of the Ottoman sovereign polygon. The Ottoman polygon's 10.28
sq-degree area drop at 1908-10-05 matches Bulgaria's independence
polygon exactly. Austria-Hungary's polygon grows by exactly 5.80
sq degrees at annexation, matching Bosnia (4.68) + Herzegovina
(1.12). No double-counting in WHEP.

**Outcome:** `oq-bosnia-double-count` resolved. 0 unresolved open
questions remain on `ott-1886-1908`. Page updated with CShapes
polygon convention sourced claim and territorial extent
clarification.

**Stop decision:** continue (iteration 1 of 3)

---

## deu-first-ingest
**Date:** 2026-04-11
**Touched:** DEU-1800-1919
**Source:** wikipedia-german-empire-2026-04-11 (new), docs/03 cross-reference
**Kind:** ingest

Iteration 3 of the autonomous European-empires research pass.
Creates one polity page (`deu-1800-1919.md`, the 120-year
Prussia / German Empire row from the database floor to the Treaty
of Versailles) and files a separate proposal entry
(`proposal-deu-ger-chain-audit`) covering the CSV audit findings
that phase 1 surfaced. Biger GERMANY entry deliberately deferred
(context budget); flagged as an open question on the polity page.

**Key audit outcome:** docs/03 explicitly documents GER-1800-2025
as a **trade aggregate** row while the CSV has it as
`polity_type = national`. This is a direct docs-vs-CSV contradiction
that the critical-stance rule is designed to catch. The filed
proposal recommends changing GER-1800-2025.polity_type to match
the docs. docs/03:115 also acknowledges the 1871 German
unification as an event within DEU-1800-1919 but the CSV doesn't
split on it.

New polity page `deu-1800-1919.md` covers Prussia 1800–1871 →
German Empire 1871–1918 → armistice to Versailles 1918–1919 in
one row, per the current CSV structure, but hedges the 1871
unification as a candidate mid-row split under the WHEP
territorial-change rule. All 1866 (Austro-Prussian War), 1871
(unification), 1884-85 (Berlin Conference / colonial empire
acquisition), 1914 (WWI entry), 1918-11-09 (abdication), and
1919-06-28 (Versailles) events are cited to the new Wikipedia
source. Biger's 1866 finding from the Austria entry (1866 was
"the real territorial-political turning point") is
cross-referenced.

## proposal-deu-ger-chain-audit
**Date:** 2026-04-11
**Touched:** DEU-1800-1919, DEU-1919-1920, DEU-1920-1938, DEU-1938-1945, DEU-1990-2025, GER-1800-2025, (missing) PRU-*
**Source:** docs/03_ENTRIES_RATIONALE.md, docs/00_OVERVIEW.md, docs/01_METHODOLOGY.md
**Kind:** proposal

Third proposal filed under the critical-stance rule. Five audit
findings for the DEU / GER chain. Several of them — unlike the
AUH and F228 audits — are **documented in docs/** but contradicted
by the CSV, so the fix is partly a docs-vs-CSV reconciliation.

### Finding 1 (MAJOR, DOCS-VS-CSV CONTRADICTION) — GER-1800-2025 is marked `national` in the CSV but `aggregate` in the docs

**Observed in CSV:**
```
GER-1800-2025,Germany/Zollverein,1800,2025,226,national,Europe,GER,255,...
```

**Observed in docs:**

- `docs/00_OVERVIEW.md:199`: "Use `polity_type = 'aggregate'`
  entries (GER-1800-2025, CHN-1800-2025, etc.) for..."
- `docs/01_METHODOLOGY.md:49`: "`GER-1800-2025` | Germany/Zollverein
  trade aggregate (full history)"
- `docs/01_METHODOLOGY.md:170–172`: "Trade aggregates preserved:
  Entities like 'Germany/Zollverein' (GER-1800-2025)... These
  coexist with period-specific entries (DEU-1800-1919,
  DEU-1919-1920, etc.)."
- `docs/03_ENTRIES_RATIONALE.md:487`: "GER-1800-2025 |
  Germany/Zollverein | FT trade aggregate for all German trade
  1800-2025. Encompasses pre-unification states, Empire, Weimar,
  Nazi, divided, reunified."
- `docs/11_KNOWLEDGE_GRAPH.md:69`: "An aggregate entry (e.g.,
  `GER-1800-2025` for Germany) covers all period-specific
  entries..."
- `docs/06_KNOWN_ISSUES_AND_DECISIONS.md:298`: "Recommendation:
  Use GER-1800-2025 for trade; individual states for geographic
  analysis."

**Six separate docs files** explicitly describe GER-1800-2025 as
an aggregate trade row, but the CSV has
`polity_type = national`. This is a direct contradiction.

**Recommendation:** change the `polity_type` field on row
`GER-1800-2025` from `national` to `aggregate`. This is a
one-column-edit fix that reconciles CSV with docs. No other fields
need to change.

Severity: MAJOR. Docs-vs-CSV contradictions are worse than
docs-vs-nothing gaps because they mean downstream consumers who
read the docs and trust them will get wrong results from the CSV.

### Finding 2 (MEDIUM) — DEU-1938-1945 successor graph is broken forward

**Observed:** `DEU-1938-1945.successor = NA`. Nazi Germany has
no recorded successor.

**Context:** DEU-1990-2025 (reunified Germany) has
`predecessor = "F78-1949-1990; F77-1949-1990"` (West + East
Germany), which is correct for the 1990 reunification. F77 and
F78 themselves have `predecessor` pointing back to... need to
check, but probably to DEU-1938-1945 or to nothing.

**The actual 1945–1949 period** is the Allied occupation of
Germany (4-zone division), which is not represented as a WHEP
polity row. Under the critical-stance rule this is a gap in the
graph: Nazi Germany (DEU-1938-1945) dissolves at the 1945
armistice / Potsdam Conference but the CSV does not record
where it goes.

**Recommendation:** either (a) create a new polity row
DEU-1945-1949 or F-OCC-1945-1949 representing the Allied
occupation, and set DEU-1938-1945.successor to point at it; or
(b) set DEU-1938-1945.successor directly to
"F77-1949-1990; F78-1949-1990" (skipping the 1945-1949 period
as unrepresented); or (c) treat the Nazi Germany → West/East
Germany transition as a genuine end-point with no legal
successor and leave the NA but document the rationale in a
`decision`-kind log entry.

Severity: MEDIUM. Related to the broken-successor-graph class
of issues, similar to the AUH-1908-1918 case. Not as bad
because here the backward graph works (DEU-1990-2025 correctly
links back to F77+F78), only the forward from 1945 is broken.

### Finding 3 (MEDIUM) — No Prussia (PRU) row despite multiple sibling pre-1871 German state rows

**Observed:** the CSV has rows for BAD (Baden), BAV (Bavaria),
HAN (Hanover), HES (Hesse), HHO (Hesse-Homburg), MEK
(Mecklenburg), OLD (Oldenburg), SAX (Saxony), SHL
(Schleswig-Holstein), WUR (Württemberg) — ten pre-1871 German
states plus the Denmark-Schleswig-Holstein row. **No PRU
(Prussia) row.** Prussia was the largest and most important
pre-1871 German state, leading the North German Confederation
from 1867, and was the core around which the 1871 German
Empire was built.

**Possible explanations for the absence:**

- (a) Prussia is implicitly represented by `DEU-1800-1919`,
  which covers 1800–1919 with a continuous border. This would
  treat "Prussia" and "Germany" as the same polity entity
  across the 1871 unification. Problem: DEU has COW code 260
  (modern FRG), not 255 (historical Prussia). COW explicitly
  distinguishes them.
- (b) Prussia is implicitly represented by `GER-1800-2025`
  (COW 255, matching COW's "Germany/Prussia" entry). This
  makes more sense given the COW code alignment. Problem:
  docs describe GER as an aggregate (see Finding 1), not as a
  primary polity row. If GER is the Prussia proxy, it should
  not be an aggregate; if it's an aggregate, Prussia has no
  primary-polity representation.
- (c) Prussia is a gap — nobody has added a PRU row and
  there's no conscious decision documented anywhere.

Under the critical-stance rule, (c) is the default assumption
unless (a) or (b) is supported by documented evidence. Searching
`docs/` and `wiki/log.md` did not turn up a clear rationale for
the absence.

**Recommendation:** add a `PRU-1800-1871` row to the CSV
representing the Kingdom of Prussia from 1800 to the 1871
unification. Alternatively, document the design decision
explicitly in a `decision`-kind log entry saying "Prussia is
intentionally represented as part of DEU-1800-1919 because of
the territorial-economic continuity across the 1871 unification"
or similar.

Severity: MEDIUM. Biggest-missing-state-in-Europe issue.

### Finding 4 (MEDIUM, POLICY) — DEU-1800-1919 has no mid-row split at 1871 despite docs acknowledging the unification as an event within the row

**Observed:** `DEU-1800-1919` is a single row from 1800 to 1919.
`docs/03_ENTRIES_RATIONALE.md:115` explicitly describes the row
as "German states → Empire (1871) → loss of Alsace-Lorraine
(1919)". So docs acknowledge that 1871 is an event *within* the
row. But the CSV does not split there.

**The 1871 unification was:**

- A major territorial-economic consolidation. The Zollverein
  (1834) had already established a Prussian-led customs union,
  but the 1871 Empire added Bavaria, Württemberg, Baden, and
  Hesse-Darmstadt (the four southern German states that had
  stayed outside the 1867 North German Confederation) into a
  single political and economic unit, PLUS the newly-annexed
  Alsace-Lorraine (~14,500 km² transferred from France per
  [wikipedia-german-empire-2026-04-11 §1871-alsace-lorraine]).
- Arguably the largest single-event territorial-economic
  consolidation in 19th-century Europe.
- Proclaimed on **18 January 1871** at the Hall of Mirrors at
  Versailles [wikipedia-german-empire-2026-04-11 §1871-01-18].
- Formalized constitutionally on **16 April 1871**
  [wikipedia-german-empire-2026-04-11 §1871-04-16].

**Under the WHEP polity-definition rule**
[log decision-whep-polity-definition], substantial territorial
change triggers a split. Is 1871 a substantial territorial
change?

- *Yes* — Alsace-Lorraine was annexed (clear territorial gain)
- *Yes* — four southern German states joined a single political
  and trade entity with the Prussian-led north
- *Yes* — the resulting polity has a different shape, name,
  capital (Berlin, formerly also the Prussian capital), and
  legal regime than pre-1871 Prussia
- *Not entirely* — many of the Zollverein customs-union
  relationships predated 1871

The verdict depends on whether a "political unification with
customs-union integration" counts as a single territorial
event. Biger's Austria entry describes 1866 (not 1867) as "the
real territorial-political turning point" [biger-1995 §austria],
and describes the 1871 German unification as the event that
"overwhelmed the remaining opposition to unified Germany"
[wikipedia-german-empire-2026-04-11 §1870-1871]. Both suggest
1866–1871 is a multi-step process with several candidate split
dates.

**Recommendation:** under the strict WHEP rule, DEU-1800-1919
should probably be split at at least 1871-01-18. Candidate
sub-split dates: 1866 (Austro-Prussian War → Peace of Prague),
1867 (North German Confederation), 1871-01-18 (Empire
proclamation). Joint with the 1867 Ausgleich question from
AUH audit Finding 3 — both are "when did a legal-political
reorganization become a territorial event for WHEP purposes?"
questions.

Severity: MEDIUM. Policy question, not a silent error.

### Finding 5 (MINOR) — All DEU/GER rows have `notes = NA`

**Observed:** every row in the DEU + GER chain has
`notes = NA`:

| polity_code | notes |
|---|---|
| DEU-1800-1919 | NA |
| DEU-1919-1920 | NA |
| DEU-1920-1938 | NA |
| DEU-1938-1945 | NA |
| DEU-1990-2025 | NA |
| GER-1800-2025 | NA |

By contrast, the AUH chain and the F228 chain both have
substantive notes (especially F228-1856-1905 which has a 200-word
summary of Central Asian expansion). The DEU chain has none.

**Context:** the docs describe the DEU chain's splits
(`docs/03:115`, `docs/11:198`) so the rationale *exists*, but it
wasn't copied into the CSV notes field. Possible explanations:
automated row creation without notes backfill, or manual row
creation that skipped notes as optional.

**Recommendation:** backfill the `notes` field on all DEU and
GER rows with brief summaries from `docs/03` and from this
proposal. Not critical but improves CSV self-documentation.

Severity: MINOR. The data are correct, just poorly annotated.

### Summary of DEU/GER audit

| Finding | Severity | Action |
|---|---|---|
| 1. GER-1800-2025 docs-vs-CSV contradiction on polity_type | MAJOR | CSV column edit (national → aggregate) |
| 2. DEU-1938-1945 successor graph broken forward | MEDIUM | CSV edit (successor field) or decision entry |
| 3. No Prussia row | MEDIUM | CSV edit (add row) or decision entry |
| 4. 1871 unification not a split | MEDIUM (policy) | Decision entry joint with AUH Finding 3 |
| 5. All DEU/GER rows have notes=NA | MINOR | CSV edit (notes backfill) |

Findings 1, 2, 3, and 5 can be applied without repo-rule changes.
Finding 4 is a policy question joint with the AUH Ausgleich issue
and the F228 ongoing questions. Overall the DEU chain has at
least as many CSV issues as AUH or F228 — about one major finding
per iteration is the pattern emerging from the critical-stance
audits.

---

## russian-empire-first-ingest
**Date:** 2026-04-11
**Touched:** F228-1856-1905
**Source:** wikipedia-russian-empire-2026-04-11 (new), docs/ cross-reference
**Kind:** ingest

Iteration 2 of the autonomous European-empires research pass. Creates
one polity page (`f228-1856-1905.md`, Russian Empire Alexander II/III
era) as a worked example, and files a separate proposal entry
(`proposal-f228-ussr-anachronism` below) covering the CSV audit
findings that the same phase 1 surfaced.

Scope was deliberately narrowed after phase 1 inventory: reading the
full Biger RUSSIA entry in this iteration would have required another
15–20 PDF pages of context, and the main value of the iteration is
the anachronism proposal, not a full set of Russian Empire polity
pages. Future iterations will add pages for F228-1800-1856 (early
Russian Empire), F228-1905-1914 (post-Russo-Japanese-War Empire),
F228-1914-1917 (WWI Empire), and the subsequent Soviet-era chain.

**New source file:** `wikipedia-russian-empire-2026-04-11.md`. One
Wikipedia snapshot covering 1800–1917.

**New Biger section:** deliberately skipped in this iteration — Biger
RUSSIA entry not yet read. Flagged as [oq-biger-russia] on the new
polity page.

**New polity page:** `f228-1856-1905.md` — Russian Empire,
1856 (Treaty of Paris ending Crimean War) to 1905 (Treaty of
Portsmouth ending Russo-Japanese War). Uses the CSV's rich notes
field as a starting point but hedges everywhere the current CSV
labeling conflicts with history under the new critical-stance rule.

**CSV audit findings surfaced during phase 1** (detailed in the
proposal entry below):

1. **MAJOR — Five rows mislabeled "USSR" pre-1922.** The USSR was
   formed 30 December 1922. `F228-1905-1914`, `F228-1914-1917`,
   `F228-1917-1918`, `F228-1918-1920`, and `F228-1920-1921` all
   have `polity_name = "USSR (YYYY-YYYY)"` despite predating the
   USSR's existence by up to 17 years.
2. **MEDIUM — F228 chain refactor history is visible in docs/.**
   docs/03 §411–417 describes an old F228 split structure (1800-1886,
   1886-1919, 1919-1920, 1920-1924, 1924-1926, 1926-1939, 1939-1940)
   that does not match the current CSV (1800-1856, 1856-1905,
   1905-1914, 1914-1917, 1917-1918, 1918-1920, 1920-1921, 1921-1940,
   1940-1945, 1945-1991). Docs/10, docs/11, docs/14 reference
   "F228-1940-1991" as a row that no longer exists. 15 broken
   predecessor references were fixed per docs/14 by repointing from
   F228-1940-1991 to F228-1945-1991.
3. **POSITIVE — F228-1945-1991 successor list is complete.** All 15
   USSR constituent republics are correctly listed. Counter-example
   to AUH-1908-1918 Finding 1.

## proposal-f228-ussr-anachronism
**Date:** 2026-04-11
**Touched:** F228-1905-1914, F228-1914-1917, F228-1917-1918, F228-1918-1920, F228-1920-1921, F228-1921-1940
**Source:** wikipedia-russian-empire-2026-04-11 (for dates), docs/03 cross-reference
**Kind:** proposal

Second proposal filed under the critical-stance rule from
`[log decision-csv-is-evidence-not-authority]`. The canonical
example the rule was named for: five F228 rows are labeled "USSR"
despite predating the USSR's existence, plus a sixth row with a
partial anachronism.

### Finding 1 (MAJOR) — Five F228 rows mislabeled "USSR" pre-1922

**Observed:** the following rows have `polity_name` starting with
"USSR":

| polity_code | polity_name | time range | actual entity |
|---|---|---|---|
| F228-1905-1914 | USSR (1905-1914) | 1905–1914 | **Russian Empire** |
| F228-1914-1917 | USSR (1914-1917) | 1914–1917 | **Russian Empire** (through Feb 1917) |
| F228-1917-1918 | USSR (1917-1918) | 1917–1918 | **Russian Republic** (Feb–Oct 1917) → **RSFSR** (Oct 1917–) |
| F228-1918-1920 | USSR (1918-1920) | 1918–1920 | **RSFSR** + various short-lived Soviet republics during Civil War |
| F228-1920-1921 | USSR (1920-1921) | 1920–1921 | **RSFSR** |
| F228-1921-1940 | USSR (1921-1940) | 1921–1940 | **RSFSR** (1921–1922-12-30) → **USSR** (1922-12-30–) |

**The USSR was formed on 30 December 1922** when the Treaty on the
Creation of the USSR was signed by the RSFSR, Ukrainian SSR,
Byelorussian SSR, and Transcaucasian SFSR. Anything before that date
labeled "USSR" is anachronistic.

Five full rows (F228-1905 through F228-1920-1921) are entirely
anachronistic — all 17 years of their combined coverage predate the
USSR. The sixth row (F228-1921-1940) has a 1.5-year partial
anachronism at its start (1921-01-01 to 1922-12-29 was still RSFSR,
not USSR).

**Historical labeling that WHEP should use** (based on canonical
Wikipedia date boundaries, not yet sourced to Biger or academic
history):

- 1905 → Feb 1917: Russian Empire (ruled by Nicholas II)
- Feb 1917 → Oct 1917: Russian Republic (Provisional Government)
- Oct 1917 → 30 Dec 1922: RSFSR (Russian Soviet Federative Socialist
  Republic), as the dominant but not sole Soviet republic during
  the Civil War period
- 30 Dec 1922 →: USSR (Soviet Union proper)

**Recommendation:** rename the `polity_name` field on the five fully
anachronistic rows:

- `F228-1905-1914`: "USSR (1905-1914)" → "Russian Empire (1905-1914)"
- `F228-1914-1917`: "USSR (1914-1917)" → "Russian Empire (1914-1917)"
- `F228-1917-1918`: "USSR (1917-1918)" → "Russian Republic / RSFSR
  (1917-1918)"
- `F228-1918-1920`: "USSR (1918-1920)" → "RSFSR (1918-1920)"
- `F228-1920-1921`: "USSR (1920-1921)" → "RSFSR (1920-1921)"

The partial-anachronism row `F228-1921-1940` could either be:
- left as is ("USSR (1921-1940)"), accepting a 1.5-year label
  imprecision, or
- renamed "RSFSR / USSR (1921-1940)", or
- split into `F228-1921-1922` ("RSFSR") + `F228-1922-1940` ("USSR
  (1922-1940)"), creating a new split at the 1922-12-30 Union Treaty
  date.

The last option is the cleanest historically but involves creating a
new row and repointing predecessor/successor chains. Recommended
only if the current splits are going to be re-audited anyway.

Severity: MAJOR. This is the canonical critical-stance finding the
meta-rule was named for. The labels are wrong on the face of the
CSV and have been wrong for the entire lifetime of these rows. No
human has caught it because the CSV is big and the label is a free-text
field nobody audits.

### Finding 2 (MEDIUM) — F228 chain refactor history visible in docs/

**Observed:** `docs/03_ENTRIES_RATIONALE.md` §411–417 describes an
**old** F228 split structure that does not match the current CSV:

Docs/03 version (no longer current):
```
F228-1800-1886  Russian Empire pre-CShapes
F228-1886-1919  Russian Empire (CShapes coverage)
F228-1919-1920  Post-WWI border changes
F228-1920-1924  Soviet Russia formation period
F228-1924-1926  Early USSR
F228-1926-1939  Interwar USSR
F228-1939-1940  Molotov-Ribbentrop expansion
```

Current CSV version:
```
F228-1800-1856  Russian Empire (to 1856)
F228-1856-1905  Russian Empire (1856-1905)
F228-1905-1914  USSR (1905-1914)    [anachronism, see Finding 1]
F228-1914-1917  USSR (1914-1917)    [anachronism]
F228-1917-1918  USSR (1917-1918)    [anachronism]
F228-1918-1920  USSR (1918-1920)    [anachronism]
F228-1920-1921  USSR (1920-1921)    [anachronism]
F228-1921-1940  USSR (1921-1940)    [partial anachronism]
F228-1940-1945  USSR (1940-1945)
F228-1945-1991  USSR (1945-1991)
```

**Key divergences:**
- docs/03 splits at 1886 (CShapes floor), 1919 (Versailles), 1920
  (post-Civil-War), 1924 (death of Lenin? or Treaty on Creation of
  USSR?), 1926, 1939 (Molotov-Ribbentrop), 1940. Seven split points.
- Current CSV splits at 1856 (Treaty of Paris), 1905 (Portsmouth),
  1914 (WWI), 1917 (February Revolution? / October Revolution?),
  1918, 1920, 1921 (end of Civil War), 1940 (Molotov-Ribbentrop
  gains), 1945 (post-WWII). Nine split points — a much finer
  structure.
- The docs/03 split structure has much closer alignment to Biger's
  1919 dismemberment narrative for Austria-Hungary; the current CSV
  introduces 1905 as a split point (territorial: South Sakhalin
  loss to Japan via Treaty of Portsmouth) which is defensible but
  represents a different set of editorial choices.
- `docs/10_VALIDATION_SUMMARY.md` line 50 and `docs/14_GAP_ANALYSIS`
  lines 254–255 reference **"F228-1940-1991"** as a row that
  existed when those docs were written — a consolidated USSR row
  that has since been split into `F228-1940-1945 + F228-1945-1991`.
  15 post-Soviet state rows originally had
  `predecessor = F228-1940-1991` and were repointed to
  `F228-1945-1991` per the fix recorded in docs/14.

**Implication:** the F228 chain has been refactored **at least once**
since `docs/03` was written, and docs/03's rationales for the splits
(e.g. "Post-WWI border changes" for F228-1919-1920) do not apply to
the current rows. Under the critical-stance rule, **any polity page
that cites docs/03 for an F228 split rationale is citing stale
documentation.** Polity pages for the F228 chain should cite the
current CSV notes field (if present) or file open questions for
missing rationale, not re-use docs/03 prose.

Severity: MEDIUM. Documentation drift, not a direct CSV error. The
fix is to update `docs/03` to match the current split structure, or
to add a "version notes" header to docs/03 saying it reflects an
earlier CSV vintage.

### Finding 3 (MINOR) — iso3_code inconsistency on F228 chain

**Observed:** `iso3_code` is `RUS` on F228-1800-1856 and
F228-1856-1905 but `NA` on all F228 rows from 1905 onward (through
1991). Then `RUS-1991-2014` and `RUS-2014-2025` use iso3 `RUS`
again.

Possible explanations:
- The FAOSTAT / UN M49 convention treats the USSR as a separate
  entity from the Russian Federation, and the F228-1905 → F228-1991
  rows are meant to represent "USSR as a trade entity", which
  doesn't have an ISO 3166-1 code of its own (historical code `SUN`
  exists but is not in common use). Under that reading, the NA is
  correct for the post-USSR-formation rows.
- But the NA starts at 1905, not 1922. So for F228-1905-1914
  through F228-1921-1940 (pre-USSR Russian Empire / Russian
  Republic / RSFSR), the iso3 NA is also anachronistic — these
  rows represent the Russian Empire or RSFSR, which could
  arguably use iso3 RUS.

**Recommendation:** revisit alongside Finding 1. If those rows are
relabeled to "Russian Empire" / "Russian Republic" / "RSFSR", the
iso3 probably should be RUS for the Russian Empire rows (1905-1917)
and NA for the Civil War / RSFSR rows (1917-1922), and NA for USSR
proper (1922-1991). Or consistently NA for everything between Empire
and Federation. Either way the current split at 1905 makes no sense.

Severity: MINOR. Symptom of Finding 1, not a separate issue.

### Summary of F228 audit

| Finding | Severity | Action |
|---|---|---|
| 1. USSR anachronism on 5+ rows | MAJOR | CSV rename (polity_name field on 5 rows) |
| 2. docs/03 describes old split structure | MEDIUM | docs/03 update or version-note header |
| 3. iso3 inconsistency | MINOR | CSV edit alongside Finding 1 |

All three findings are Tier X (require human action). Finding 1 is
the canonical case the critical-stance rule was named for. The polity
page `f228-1856-1905.md` created in this iteration cites this
proposal by slug and explicitly avoids inheriting any claim from the
mislabeled rows.

---

## auh-first-ingest
**Date:** 2026-04-11
**Touched:** AUH-1800-1867, AUH-1867-1908, AUH-1908-1918
**Source:** biger-1995 (existing, new §austria section), wikipedia-austria-hungary-2026-04-11 (new)
**Kind:** ingest

First pass at the Austrian Empire / Austria-Hungary chain as part
of the autonomous-research extension to European empires
1850–present. Creates three new polity pages and one new source
file, adds a new section to the Biger source file.

**Applied the critical-stance rule from
`[log decision-csv-is-evidence-not-authority]` during phase 1
inventory.** Five CSV audit findings were collected for the AUH
chain **before** any source reads. Those findings are filed in a
separate proposal entry (`proposal-auh-chain-audit` below) and
are cited by the polity pages with explicit hedging. This ingest
is the first to run end-to-end under the new rule.

**New source file:** `wikipedia-austria-hungary-2026-04-11.md`.
Snapshot of the Wikipedia *Austria-Hungary* article covering
1804–1920. Gives exact dates for the 1804-08-11 proclamation of
the Austrian Empire, the 1859 loss of Lombardy, the 1866
Austro-Prussian War and loss of Venetia, the 1867-03-30 Ausgleich,
the 1878 Bosnia occupation, the 1908-10-06 Bosnia formal
annexation, the 1914-06-28 Sarajevo assassination, the
1918-10-31 dissolution, the 1918-11-03 Villa Giusti armistice,
the 1919-09-10 Treaty of Saint-Germain, and the 1920-06-04
Treaty of Trianon. Plus the list of seven successor states.

**New Biger section:** `biger-1995.md#austria`. Compiled from the
AUSTRIA main entry (pp.47–48) and the AUSTRIA–CZECH REPUBLIC,
AUSTRIA–GERMANY, AUSTRIA–HUNGARY, AUSTRIA–ITALY boundary
subsections (pp.48–51). Load-bearing finding from Biger: the
boundary between present-day Austria and the Czech Republic
"originates from the defeat of Austria at Hradec Králové
(Königgrätz) in 1866" (p.50), and **in the Treaty of Versailles
the boundaries of 1866 were restored and Austria was declared an
independent republic**. Biger explicitly treats 1866 as the
territorial turning point and 1867 as a constitutional change
without territory movement — supporting the critical-stance
audit finding that the WHEP 1867 split is a legal, not
territorial, boundary.

**Three new polity pages:**

- `wiki/polities/auh-1800-1867.md` — Austrian Empire, 1800–1867.
  Cites the 1804 Empire proclamation as the "real" start date
  (row has a 4-year anachronistic span 1800–1804); cites the
  real territorial events within the row (1859 Lombardy, 1866
  Venetia + exclusion from German affairs); hedges the 1867
  end-of-row as a constitutional not territorial event per the
  proposal entry.
- `wiki/polities/auh-1867-1908.md` — Austria-Hungary pre-1908.
  Hedges both endpoints (1867 start and 1908 end) as
  constitutional / sovereignty events per the proposal entry.
  Notes that under the strict WHEP polity-definition rule the
  whole AUH 1800–1918 period should arguably be a single row,
  or an explicit exception for fundamental constitutional
  changes should be documented in a decision entry.
- `wiki/polities/auh-1908-1918.md` — Austria-Hungary, 1908–1918.
  The 1918 end date *is* a real territorial event (dissolution
  into seven successor states), which is consistent with the
  WHEP rule. The 1908 start-of-row is hedged per above. Successor
  list is explicitly the seven entities from Wikipedia, NOT the
  two in the current CSV successor field, flagged with the audit
  proposal slug.

All three pages are `status: draft` pending (a) resolution of the
proposal-kind audit findings by a human and (b) additional
academic sourcing. Biger + Wikipedia are sufficient for draft
but the Trianon and Saint-Germain treaty specifics would
strengthen the page significantly.

**Open questions created** across the three AUH pages (not yet
numbered — filed in the pages themselves):

- **auh-1800-1867**: pre-1804 status (4-year anachronism),
  pre-1859 territorial extent (Lombardy + Venetia in, "eight
  times the size" per Biger), 1848 revolutions and their
  territorial impact (temporary only but worth a claim).
- **auh-1867-1908**: whether to split further at 1866 (the real
  turning point) or treat the whole 1800–1908 period as one row.
- **auh-1908-1918**: whether the 1918 end date should be
  refined to a specific day (1918-10-31, 1918-11-03,
  1919-09-10, or 1920-06-04).

## proposal-auh-chain-audit
**Date:** 2026-04-11
**Touched:** AUH-1800-1867, AUH-1867-1908, AUH-1908-1918, AUT-1918-1919, AUT-1918-2025, F51-1918-1938, F248-1918-1919, POL-1918-1919
**Source:** biger-1995 §austria, wikipedia-austria-hungary-2026-04-11
**Kind:** proposal

First ingest to run under the critical-stance rule from
`[log decision-csv-is-evidence-not-authority]`. CSV audit of the
AUH chain surfaced five candidate issues. None are silently
rationalized on polity page prose — this entry documents them for
human review and decides whether the CSV should be changed.

### Finding 1 (MAJOR) — AUH-1908-1918 successor list is catastrophically incomplete

**Observed:** `AUH-1908-1918.successor = "AUT-1918-2025; HUN-1918-1919; AUT-1918-1919"`.

Austria-Hungary dissolved in 1918–1919 into (at least) **seven**
successor entities (verified by
`[wikipedia-austria-hungary-2026-04-11 §successor-states]`):

1. **Republic of German-Austria → First Austrian Republic** — WHEP
   AUT-1918-2025 ✓
2. **First Hungarian Republic** — WHEP HUN-1918-1919 ✓
3. **First Czechoslovak Republic** — WHEP F51-1918-1938 **not
   linked** (current CSV: `predecessor = NA`)
4. **Kingdom of Yugoslavia / SHS** — WHEP F248-1918-1919 **not
   linked** (current CSV: `predecessor = NA`)
5. **Second Polish Republic** (gained Galicia) — WHEP
   POL-1918-1919 **not linked** (current CSV: `predecessor = NA`)
6. **Kingdom of Romania** (gained Transylvania) — WHEP
   ROU-1918-1919 **not linked** (current CSV:
   `predecessor = ROU-1913-1918`, which is correct for Romania's
   own continuity but does not capture the Transylvania transfer
   from A-H)
7. **Kingdom of Italy** (gained Trentino, Trieste, Istria, South
   Tyrol) — WHEP ITA-1919-2025, no 1918–1919 transition row. The
   territorial transfer is not captured anywhere in the
   predecessor/successor graph.

The consequence: **the single most consequential territorial
event in early-20th-century Europe is invisible in the WHEP
predecessor/successor graph**. Any analysis that walks the graph
backward from modern Czechia, Slovakia, Slovenia, Croatia, Bosnia,
or western Poland will hit a `predecessor: NA` wall and never
reach the Austro-Hungarian parent.

**Recommendation:** update `AUH-1908-1918.successor` to list all
seven successor entities, and update the `predecessor` fields of
F51-1918-1938, F248-1918-1919, POL-1918-1919 to include
`AUH-1908-1918`. Decide separately (see the ROU case) whether to
record the Transylvania transfer from A-H to ROU and the
Trentino/Trieste/Istria transfer from A-H to ITA as additional
`successor` links even though those states existed before 1918.

Severity: MAJOR. Wiki cannot silently accept this. Polity pages
for the AUH chain cite this proposal directly.

### Finding 2 (MEDIUM) — AUT-1918-1919 / AUT-1918-2025 overlap

**Observed:** two rows both starting 1918, both with
`cow_code = 305`, both with `predecessor = AUH-1908-1918`, both
with `successor = NA`, and no chain link between them.

```
AUT-1918-2025  Austria            1918-2025  AUH-1908-1918  NA
AUT-1918-1919  Austria (1918-1919) 1918-1919  AUH-1908-1918  NA
```

Both rows claim to represent "Austria starting in 1918". Pattern
matches `TUR-1800-1912` (the Ottoman duplicate flagged in an
earlier proposal). This is a straight duplication.

**Recommendation:** either (a) remove AUT-1918-1919 entirely (it
is a 1-year orphan that duplicates the opening window of the
main Austria row), or (b) keep it as a transition row
representing the "Republic of German-Austria" 1918-11-12 →
1919-10-21 and make AUT-1918-2025 start in 1919-10-22 with
`predecessor = AUT-1918-1919` to establish the chain.

Option (b) is historically more accurate — the Republic of
German-Austria (Deutschösterreich) was a distinct legal entity
from the post-Saint-Germain First Austrian Republic — but option
(a) is simpler and matches the WHEP pattern of treating 1918 as
the Austrian start without sub-1919 precision.

Severity: MEDIUM. Same pattern as `TUR-1800-1912`, which is
still unresolved.

### Finding 3 (MEDIUM — policy question) — The 1867 Ausgleich split is inconsistent with the WHEP polity-definition rule

**Observed:** the CSV splits the AUH chain at 1867 (Ausgleich)
despite the Ausgleich being a constitutional / legal change, not
a territorial change. Biger explicitly treats 1867 as a
constitutional change: "In 1867 the Habsburg Empire became the
dual monarchy of Austria-Hungary" (p.50). Wikipedia's date is
1867-03-30. No territory was added to or removed from the polity
by the Ausgleich itself.

Under the WHEP polity-definition rule as currently written
(`[log decision-whep-polity-definition]`): *"A new polity row is
created when the territory undergoes a substantial territorial
change. The triggering event is the territorial change itself,
not the legal/diplomatic status of the unit before or after."*

By this rule, the Austrian Empire → Austria-Hungary transition
in 1867 is a non-splitting event, exactly like Luxembourg's 1848
"independent in its own right" constitutional settlement (which
is correctly treated as non-splitting on the `lux-1839-2025`
page).

**Two possible resolutions:**

- (a) **Un-split.** Merge AUH-1800-1867 and AUH-1867-1908 (and
  AUH-1908-1918 if Finding 4 below is also resolved by merging)
  into a single row spanning the whole Austrian Empire /
  Austria-Hungary period (1800 or 1804 to 1918).
- (b) **Document an exception to the rule.** Add a new
  `decision`-kind log entry stating that "fundamental
  constitutional changes that alter the polity's internal
  governance of trade and production" are a valid split trigger
  even without territorial change, and cite 1867 Ausgleich as
  the canonical example.

Both are defensible. The wiki does not have the authority to
pick one — this is a repo-rule decision. Tier X per
`wiki/prompts/autonomous-next.md`.

Severity: MEDIUM. The polity pages for the three AUH rows will
hedge explicitly: "The current CSV splits this row at 1867 /
1908, but the split events are constitutional rather than
territorial, which is inconsistent with
`[log decision-whep-polity-definition]`. See
`[log proposal-auh-chain-audit]` for the audit finding."

### Finding 4 (MEDIUM — policy question) — The 1908 Bosnia-annexation split shares Finding 3's issue

**Observed:** the CSV splits AUH at 1908-10-06 (formal annexation
of Bosnia-Herzegovina). From Austria-Hungary's perspective, Bosnia
had been:

- Austro-Hungarian-administered since 1878
  (`[wikipedia-austria-hungary-2026-04-11 §1878]`,
  `[biger-1995 §bosnia]`)
- In the Austro-Hungarian customs union since 1879 (standard
  historical fact, not yet cited to a specific source)

The 1908 event changed de jure sovereignty but not de facto
control, trade regime, or economic integration. Under the strict
WHEP rule, this is not a split trigger.

The Ottoman side of the 1908 event *is* a legitimate split for
the Ottoman chain (`[ott-1886-1908]` → `[ott-1908-1912]`)
because the Ottoman Empire lost legal sovereignty over Bosnia in
1908 (and lost its customs-union foothold for that period, if
Bosnia was in fact in the A-H customs union from 1879). But
**the symmetry is broken**: the Ottoman row splits at 1908
because of a legal loss, while the A-H row splits at 1908
because of... what? Under the critical-stance rule, this
asymmetry is itself a signal that one of the two splits is
unjustified.

**Recommendation:** resolve jointly with Finding 3 — either both
sides un-split at 1908 (the Ottoman row runs 1886–1912 as one
row; the AUH row runs 1867–1918 or 1800–1918 as one row), or an
explicit exception is documented for legal sovereignty transfers
as splitting events.

Severity: MEDIUM. Same class as Finding 3.

### Finding 5 (MINOR) — AUH-1800-1867 label anachronism

**Observed:** `AUH-1800-1867.polity_name = "Austrian Empire
(to 1867)"` for the time range 1800–1867. The Austrian Empire
was proclaimed on 1804-08-11 by Franz II
(`[wikipedia-austria-hungary-2026-04-11 §1804-08-11]`). Pre-1804,
the Habsburg state was the Archduchy of Austria and associated
lands under the (still-existing) Holy Roman Empire.

The 1800–1804 window in this row is therefore pre-Empire, and
labeling it "Austrian Empire" is a 4-year anachronism.

**Recommendation:** either (a) change `start_year` to 1804, or
(b) rename to something like "Habsburg Monarchy / Austrian
Empire" to cover the pre-1804 period. Option (a) is cleaner but
loses 4 years of data (FT trade data etc.); option (b) is more
accurate historically.

Severity: MINOR. Much smaller scale than the USSR-1905 label
issue (which is 17 years of anachronism). The WHEP database
floor is 1800, so pre-1804 content has to be labeled *something*.

### Summary of AUH audit

| Finding | Severity | Requires | Blocks |
|---|---|---|---|
| 1. Successor list incomplete | MAJOR | CSV edit (successor + predecessor fields on ~5 rows) | Graph traversal through the A-H dissolution |
| 2. AUT-1918-1919/AUT-1918-2025 overlap | MEDIUM | CSV edit (row removal or chain fix) | Clean Austria page |
| 3. 1867 Ausgleich split | MEDIUM (policy) | `decision`-kind log entry | The WHEP rule's consistency across the wiki |
| 4. 1908 Bosnia split | MEDIUM (policy) | `decision`-kind log entry (joint with Finding 3) | Rule consistency (Ottoman side affected too) |
| 5. Label anachronism | MINOR | CSV edit (start_year or polity_name) | Nothing load-bearing |

All five are Tier X under the autonomous-next prompt — the wiki
cannot resolve any of them without human action. They are filed
here so a human review can see them together and decide.

---

## decision-csv-is-evidence-not-authority
**Date:** 2026-04-11
**Touched:** wiki/README.md, wiki/prompts/ingest.md, wiki/prompts/lint.md, wiki/prompts/autonomous-next.md
**Source:** none (stated by the project maintainer in conversation)
**Kind:** decision

User feedback interrupted an Austria-Hungary research iteration:
"*dont take any of my decisions as a source of truth. dont just read
my current data and say 'this was a conscious decision'. consider
everything might be wrong. do update prompts to keep that in mind.
you can think autonomously*" (2026-04-11).

This is a **meta-rule** about how the wiki treats existing WHEP state.
The rule is simple: **the CSV is evidence, not authority.** Nothing
in `data/final/polities_database.csv`, the `docs/` tree, the R
pipeline, or prior log entries should be treated as correct by
default. Every artifact was produced by fallible humans and
automated processes, and may contain errors, mislabellings,
orphaned rows, stale decisions, or unreviewed oversights.

The rule existed implicitly in the wiki before this entry — the
very first Ottoman ingest found the `TUR-1800-1912` duplication and
filed a proposal entry for it — but the prompts and README did not
make it explicit, and the agent had drifted into rationalizing
oddities rather than auditing them. Three examples from the
session that prompted this decision:

1. **`F228-1905-1914 USSR (1905-1914)`** — the CSV labels this
   row "USSR" but the USSR did not exist until 30 December 1922.
   Either the label is wrong (should be "Russian Empire") or the
   time range is wrong. Both are possible. The agent earlier this
   session called this "mislabeled" without pressing on which
   side of the mislabeling was at fault.
2. **`DEU-1800-1919` and `GER-1800-2025 Germany/Zollverein`**
   overlap entirely across 1800–1919. The agent earlier this
   session speculated "probably an aggregate row for the trade
   regime" without evidence. Under the new rule, speculation is
   forbidden — either cite evidence or file a proposal.
3. **No `PRU` (Prussia) row in the CSV** despite Prussia being
   the core German state 1815–1871. The agent earlier this
   session called this "a design choice worth surfacing". Under
   the new rule, it is a candidate oversight to be documented as
   a proposal unless `docs/` or `log.md` contains evidence that
   Prussia was deliberately absorbed into `DEU`.

**Applied in this entry:**

- **`wiki/README.md`**: added rules #6 and #7 to the "Rules for
  the agent" section (CSV is evidence, not authority; do not
  attribute intent to state without evidence), plus a new
  top-level section *Critical stance: audit, don't deferentially
  cite* with a typology of CSV oddities (row labels vs time
  range, overlapping rows, missing rows, splits at data-source
  cutoffs, orphan rows, `notes = NA`, wrong polity_type).
- **`wiki/prompts/ingest.md`**: inserted a CSV audit substep
  inside phase 2 (identify affected polity pages). The ingest
  flow now cannot silently proceed past a CSV oddity — the agent
  must either cite documented evidence or file a proposal.
- **`wiki/prompts/lint.md`**: added a new check #8, *CSV oddity
  detection*, that scans for the oddity typology described in
  `wiki/README.md` and recommends proposal entries. Read-only;
  does not auto-fix the CSV.
- **`wiki/prompts/autonomous-next.md`**: added CSV oddity
  detection to the phase 1 inventory checklist, and added "a CSV
  oddity that a single `proposal`-kind log entry can document"
  to the Tier 1 (easy wins) list. The Russian Empire / USSR
  labeling issue is named as the canonical example.

**How this changes polity-page writing style:**

Before: "WHEP carries a separate row for X because Y. The repo's
convention is Z."

After: "The current CSV tracks X as row Y. No rationale for this
is documented in `docs/` or `log.md`; see
[log proposal-...] for the audit finding."

Hedging in the body and flagging in the log is strictly better
than speculation in the body and nothing in the log.

**Not touched:** the existing polity pages (Luxembourg, the three
Ottoman rows). Those will be re-audited opportunistically in
future ingests under the new rule. The Ottoman pages already do a
reasonable job at flagging the 1886 split as polygon-source
artifact; the Luxembourg page uses cleaner sourced-claims
language. No immediate rewrites needed.

**Next action:** resume autonomous research on European empires
1850–present, starting with Austria-Hungary, applying the new
critical stance from iteration 1 forward. Specifically: audit
the AUH chain for CSV oddities during phase 1 before any Biger
reads.

---

## autonomous-next-prompt-added
**Date:** 2026-04-11
**Touched:** wiki/prompts/autonomous-next.md (new), wiki/README.md
**Source:** none
**Kind:** decision

User requested a self-paced autonomous mode for the wiki where the
agent picks its own next task from the current state rather than
waiting for per-step human direction, inspired by Karpathy's
autoresearch pattern ([user question in conversation, 2026-04-11]).

Added `wiki/prompts/autonomous-next.md` as a documentation-only
change. **No loop has been run yet** — the prompt is stage 1 of a
two-stage rollout:

1. **Stage 1 (this entry)** — write the prompt, commit, let the user
   review the priority rules and guardrails before anything executes.
2. **Stage 2 (future)** — kick off `/loop autonomous-next` with a
   deliberately-low `max_iterations` cap (default: 3 on first run),
   review the iterations, raise the cap only after the user has seen
   it behave.

The prompt encodes a four-phase cycle per iteration (state inventory
→ classify open questions into tiers → pick ONE task → execute,
commit, decide whether to continue) and has explicit hard stop
conditions and a never-autonomously guardrail list.

**Hard guardrails** (not priority penalties — absolute prohibitions):

- No edits to `data/final/polities_database.csv`. Only `proposal`
  log entries.
- No `decision`-kind log entries that establish a repo-wide rule.
  The agent may *draft* a decision and surface it in the iteration
  report, but the entry itself is human-owned.
- No `git push`, no force push, no branch deletion, no
  `--no-verify`.
- No edits to `renv.lock`, `.gitignore`, `wiki/README.md`, or
  anything in `wiki/prompts/`.
- No closed-access source acquisition.
- No `draft → reviewed` status change unless schema requirements
  are met (academic corroboration beyond Wikipedia, no unresolved
  Contradictions, every Sourced claims bullet cited).

**Stop conditions** (any one ends the loop):

- Priority exhausted — only Tier X (user-decision / missing source)
  work remains.
- Iteration cap reached.
- Proposal accumulation — if the loop generates 2+ new `proposal`
  entries without the user having reviewed them, stop for review.
- Repeated failure on the same task.
- New contradiction surfaced.
- Commit failure.

**Priority tiers:**

- Tier 1 — Easy wins (single action + already-available source).
  The Biger Ottoman batch is the canonical example of what this
  tier looks like after a fresh ingest opens up source-expansion
  opportunities.
- Tier 2 — Source expansion (fixed-cost-already-paid ingests).
- Tier 3 — New polity page creation for dangling refs or
  frequently-cited missing polities.
- Tier 4 — Deep work (multi-iteration projects).
- Tier X — Cannot be done autonomously. If the highest-priority
  question is Tier X, skip and move on.

Within a tier, ties are broken by: number of polity pages affected,
recency of the blocking source, proximity to a status change.

**Iteration report format:** every iteration emits an H2 entry of
`kind: autonomous` to `wiki/log.md` with a full audit trail
(inventory, classification, selection, execution, outcome, stop
decision). This is the mechanism against drift — the user can read
the log and see which tier was chosen, why, and whether the loop
was gaming the metric.

**Immediately-executable Tier 1 candidates** the loop would pick up
on its first run (listed here for user reference — not yet
resolved):

- `oq-bosnia-double-count` on `ott-1886-1908`: a single `ogrinfo`
  SQL query on `data/geodata/cshapes2_full.gpkg` for `cowcode=640`
  during 1886–1908 vs the `BOS-1878-1908` polygon, compared via
  `st_intersects`.
- The five remaining partially-resolved open questions where Biger
  content already on disk has sections (BULGARIA, GREECE, SERBIA,
  EGYPT) not yet read that could fully resolve `oq-1830-events`
  and related questions.
- Stale `wiki/index.md` counters if any of the recent ingests
  have drifted them.

Not yet wired to `/loop` — the user will trigger stage 2 manually.

---

## biger-ottoman-batch-ingest
**Date:** 2026-04-11
**Touched:** OTT-1800-1886, OTT-1886-1908, OTT-1908-1912; wiki/sources/biger-1995.md
**Source:** biger-1995 (existing)
**Kind:** ingest

Second pass through Biger 1995 after the Luxembourg ingest, this
time targeted at the Ottoman successor states that directly
appear on the three OTT polity pages. Four entries read:

- **ALGERIA** (pp.22–28) — 1830 French conquest, 1847 full
  northern control, 1848 three départements, 1881 integration
  with France, 1902-12-24 Sahara annexation, plus the
  1845-03-18 Morocco–Ottoman treaty and the 1910-05-19
  Franco-Ottoman boundary convention (both rarely-cited
  specific dates for formal Franco-Ottoman territorial
  agreements).
- **BOSNIA AND HERZEGOVINA** (pp.85–87) — 1461–1483 Ottoman
  conquest, 1875–1878 Balkan crisis, 1878 start of
  Austro-Hungarian administration, 1878–1918 as a continuous
  "period of Austro-Hungarian rule". **Biger limitation:** he
  does not distinguish the 1878 de facto occupation from the
  1908 formal annexation — recorded in the source file's
  limitations section and flagged on the polity pages.
- **LIBYA** (pp.359–362) — 1835 Ottoman direct rule restored,
  1890 Sanussi vs Ottoman Turks, 1911 Italian invasion,
  1912 Treaty of Ouchy, 1934 "Libya" as a name, 1951-12-24
  independence.
- **TUNISIA** (pp.28, 361, 494) — **exact treaty date for the
  Treaty of Bardo: 12 May 1881** (ALGERIA–TUNISIA, p.28).
  Corroborated in LIBYA–TUNISIA (p.361) and the TUNISIA main
  entry (p.494). Tunisia was an Ottoman province from 1564
  and semi-autonomous from the 17th century.

**Updated `wiki/sources/biger-1995.md`** with four new sections:
`§algeria`, `§bosnia`, `§libya`, `§tunisia`. The existing
`§luxembourg` section is unchanged. All quotes are
sentence-level fair-use under Biger's strict all-rights-reserved
notice.

**Three Ottoman polity pages updated:**

- `ott-1800-1886.md`:
  - **[oq-1830-events] partially resolved.** Biger directly
    corroborates the 1830 French conquest of Algeria with
    multi-page cross-references. The Greek War of Independence
    date range (1821–1829) is confirmed via the GREECE entry
    snapshot already in Wikipedia. The exact 1830 London
    Protocol date for Greek independence and 1830 Serbian
    autonomy mechanism remain not-verbatim-quoted — would need
    a GREECE or SERBIA focused Biger read or a dedicated source.
  - **[oq-further-splits-1830-1878] substantially
    strengthened.** Biger now provides academic anchor dates
    for both candidate split points (1830 and 1878). The
    historical case for splitting this row is solid; the
    remaining blocker is pipeline cost (extracting more
    Cliopatria time-steps for one polity).
  - New sourced claim: the 1830 Algeria loss quote from Biger
    p.22, replacing the earlier Wikipedia-only framing.

- `ott-1886-1908.md`:
  - **[oq-tunisia-boundary] RESOLVED.** Exact date: Treaty of
    Bardo signed 12 May 1881, five years before this row's
    1886 start. The CShapes Ottoman polygon for 1886 onward
    correctly excludes Tunisia; the issue is in the
    predecessor row.
  - 1878 Berlin Congress claim now has dual corroboration
    (Wikipedia + Biger).

- `ott-1908-1912.md`:
  - **[oq-libya-mid-row-change] partially resolved.** Biger
    gives a clean two-phase 1911/1912 framing: Italy
    "established itself in Libya in 1911" (LIBYA–SUDAN, p.361)
    and "In 1912 Italy captured Libya" (LIBYA main, p.359).
    These are consistent with 1911 = Italian invasion + 5
    November 1911 annexation declaration, 1912 = 18 October
    1912 Treaty of Ouchy. The Libya transfer is confirmed as
    a real, >1.5 million km², rapid territorial change
    *inside* this row's window — far above any plausible
    "substantial change" threshold. The remaining question is
    a repo-wide rule (end-of-row grace period, explicit
    sub-split, or polygon-source override) that a human must
    decide.
  - Bonus finding: the 1910-05-19 Franco-Ottoman boundary
    convention was still being demarcated on the ground by a
    joint commission in 1910–1911, immediately before the
    Italian takeover. This strengthens the case that the
    Libya loss was a real rapid change, not a
    polygon-availability artefact.

**Summary of open questions across OTT pages after this ingest:**

- Resolved: `oq-tunisia-boundary` (full), `oq-1830-events`
  (partial, 1830 Algeria confirmed, Greek/Serbian verbatim
  still needed), `oq-libya-mid-row-change` (partial,
  historical facts confirmed, repo-rule decision still
  needed), `oq-further-splits-1830-1878` (historical case
  solid, pipeline cost unresolved).
- Still fully open: `oq-1886-split-is-polygon-not-territory`
  (repo-rule decision), `oq-bosnia-double-count` (needs
  `ogrinfo` query), `oq-1912-1920-gap` (repo-rule decision),
  `oq-muhammad-ali-egypt-1831` (future EGY-* ingest),
  `oq-arab-revolt-1916` (future SAU-* ingest).

**Biger coverage not yet ingested** (for future passes):
BULGARIA, EGYPT, GREECE, IRAQ, LEBANON, SAUDI ARABIA, SERBIA,
SYRIA, YEMEN. These would be relevant when we create polity
pages for those successor states.

---

## biger-1995-luxembourg-ingest
**Date:** 2026-04-11
**Touched:** LUX-1839-2025
**Source:** biger-1995 (new)
**Kind:** ingest

User added Biger 1995 (*The Encyclopedia of International
Boundaries*, Facts on File, ISBN 0-8160-3233-5) to
`wiki/sources/pdfs/` under institutional / fair-use access.
552-page reference work; alphabetical by present-day state;
"includes only contemporary international land boundaries" with
historical background sections per boundary. Stricter copyright
than all prior wiki sources — full **all rights reserved**
notice on the copyright page — so the source file and polity
page use sentence-level fair-use quotes only, each with page
citation.

Created `wiki/sources/biger-1995.md` as the primary-source file
(copyright discipline documented up front, structure section on
how the book is organized, then a `§luxembourg` subsection
compiling quotes from the relevant cross-referenced entries).

Targeted read of three sections:

- **LUXEMBOURG** (p.365) — summary entry, medieval background,
  Grand Duchy creation in 1815, post-1830 split, Nassau-Weilburg
  succession.
- **BELGIUM** + **BELGIUM—NETHERLANDS** historical background
  (pp.67–70) — the precise 1831-01-20, 1831-11-15, 1838 dates
  and, most importantly, **"The limits of Eastern Duchy of
  Luxembourg (998 sq. miles [2,584 sq. km.] out of 2,700 sq.
  miles [7,000 sq. km.]) were established by the Treaty of 19
  April 1839"** (p.70).
- **GERMANY—LUXEMBOURG** historical background (pp.238–239) —
  1797 French cession, 1815 Vienna Treaty, 1830 revolt, **"The
  area became independent in its own right in 1848"** (p.239,
  new datum not in Wikipedia), 1867 severance of German
  Confederation ties, and the direct territorial-stability
  statement **"Since 1867 no changes in the boundary line were
  made... one of the most peaceful boundaries in the world
  today"** (p.239).

**Two open questions on `lux-1839-2025` resolved:**

1. `oq-academic-corroboration` — Biger (Tel Aviv University +
   Durham International Boundaries Research Unit) provides exact
   dates and area numbers and is the reference-work citation the
   polity page was waiting for. Status moved from `draft` to
   `reviewed`.
2. `oq-territorial-stability` — Biger's direct 1867→1995
   "no changes in the boundary line" statement (p.239) is the
   academic confirmation of territorial continuity the WHEP
   polity-definition rule requires. The 1839–1867 period is
   covered by the 1839 treaty itself. The WWI and WWII
   occupations interrupted sovereignty but did not alter borders,
   which is why the row remains unbroken.

**Three new facts added to the polity page:**

1. **Exact date of the partition: 19 April 1839** (Biger p.70).
   Previously the page had only the year.
2. **Area numbers: 998 / 2,700 sq mi** — Luxembourg retained ~37%
   of its prior territory. Previously the page had only
   Wikipedia's "geographically larger western part".
3. **1848 as "independent in its own right"** (Biger p.239). A
   novel date not in Wikipedia or COW. Biger places Luxembourg's
   full legal independence at the 1848 constitutional settlement,
   distinct from 1839 (territorial partition) and 1867
   (international-boundary status). Under the WHEP polity
   definition this is a regime change, not a territorial change,
   and does not trigger a split — but it is worth citing.

**One loose-dating note to flag:** Biger writes "severance of
the German Confederation in 1867" (p.239), but the German
Confederation was formally dissolved on 23 August 1866 by the
Peace of Prague; the 1867 event was the Treaty of London (the
Luxembourg Crisis resolution) that withdrew the Prussian garrison
and guaranteed neutrality. Biger's year-level claim is close but
slightly loose on mechanism. Recorded on the polity page and in
the Biger source file's known-limitations section so future
citations are cautious with Biger's narrative phrasing.

**Open questions still open:** `oq-polygon-provenance` (pre-1886
polygon source), `oq-cshapes-1893-start` (CShapes package
internals), `oq-bleu-faostat` (FAOSTAT aggregate convention).
Biger does not address any of these directly; they need
different sources (polygon pipeline inspection, cshapes R
package code, FAOSTAT documentation).

**Status change:** `lux-1839-2025` is now the first and only
page in the wiki at `status: reviewed`.

---

## github-clickable-links
**Date:** 2026-04-11
**Touched:** wiki/README.md, wiki/polities/_template.md, wiki/prompts/lint.md
  (prior), all polity pages, all source files, wiki/log.md, wiki/index.md
**Source:** none
**Kind:** decision

User feedback: `[[wikilinks]]`, bare `[oq-slug]`, and backticked
citations like `` `[cshapes-2.0 §scope]` `` do not render as
clickable links on GitHub. The first is Obsidian-specific syntax;
the second is a markdown reference link with no definition
(renders as literal text); the third is a code span that breaks
the link machinery entirely.

**Decision:** the wiki now uses **reference-style** markdown links
throughout. Citation identifiers keep the same `[source-slug
§section]` inline form — so grep-based search and lint still
match them — but each file has a reference-definitions block at
the bottom mapping every label to a real URL. Stable IDs
(log-entry slugs, source-file section anchors) are created with
explicit `<a id="slug"></a>` anchors so the URL targets don't
depend on GitHub's heading slugifier, which mangles em-dashes and
other characters. Open questions are now H3 headings
(`### oq-slug`) because GitHub's auto-generated anchor from clean
kebab-case heading text is already good.

**Applied in this touch-up:**

1. **Schema** (`wiki/README.md`): added a *Cross-reference
   conventions* section describing the reference-style pattern,
   the `<a id>` anchor convention, and the rule that citations
   must never be wrapped in backticks.
2. **Template** (`wiki/polities/_template.md`): rewritten to show
   the new pattern end-to-end, including a reference-definitions
   block at the bottom.
3. **Source files** (5 files): added `<a id="slug"></a>` before
   every `### §section` heading so cross-source and
   polity-to-source links can target them. Wikipedia source files
   (`wikipedia-luxembourg-2026-04-11`, `wikipedia-ottoman-2026-04-11`)
   also got inline `<a id="YEAR"></a>` anchors before each
   `§YEAR` bullet so polity pages can cite `§1878`, `§1908`, etc.
   as clickable fragments. Year-range anchors use ASCII hyphens
   (`1877-1878`) even when the bullet text shows an en-dash
   (`§1877–1878`), because anchor IDs must be ASCII.
4. **Log file** (`wiki/log.md`): added `<a id="slug"></a>` before
   every `## YYYY-MM-DD — slug` entry heading. 12 entries
   anchored.
5. **Polity pages** (4 files, Luxembourg + 3 Ottoman):
   - Removed backticks from inline citations.
   - Converted `[[slug]]` wikilinks to `[slug]` reference form.
   - Normalized log refs `[log YYYY-MM-DD — slug]` →
     `[log slug]` (the date is noise — the slug is stable).
   - Converted *Open questions* section from bullets with bold
     prefixes to H3 subheadings (`### oq-slug`) so GitHub
     auto-generates a clean anchor per question.
   - Appended a reference-definitions block at the bottom of
     each file, sorted, with one line per cited label.
   - Dangling refs (polity pages that don't exist yet:
     `nld-1800-1830`, `tur-1913-1914`, `sau-1924-1932`) are
     defined as clickable links to their future file paths. On
     GitHub these render as clickable 404s, which is better than
     literal `[text]` because the reader can see where the link
     *will* go.
6. **Index** (`wiki/index.md`): every polity and source entry is
   now a proper `[name](path.md)` inline link; source list
   entries include "Cited by:" lists with links to each citing
   polity page.

**Verification:** a script walked every polity and source file,
extracted all `[label]` bracket patterns, and checked each
against the corresponding `[label]: url` definitions. All
reference-style links resolve. The only remaining bracket
patterns with no definition are literal polity codes like
`[BOS-1878-1908]`, which are deliberately not links (they are
CSV identifiers, not wiki references).

**Not converted, intentionally:**

- `log.md` body text still has inline `` `slug` `` backticked
  references to other log entries. These are meta (the log
  talking about itself) and aren't expected to be clickable.
  If they ever need to be, a follow-up pass can add a
  reference-definitions block at the bottom of `log.md`.
- `wiki/prompts/*` and `wiki/README.md` don't use citations
  at all — they describe the system, they don't participate in
  it. No conversion needed.

---

## ottoman-first-ingest
**Date:** 2026-04-11
**Touched:** OTT-1800-1886, OTT-1886-1908, OTT-1908-1912
**Source:** cliopatria-v0.1.3 (new), wikipedia-ottoman-2026-04-11 (new), cshapes-2.0, cow-state-system-v2024
**Kind:** ingest

First Ottoman batch ingest. Creates three polity pages and two new
source files.

**New sources:**

- `wiki/sources/cliopatria-v0.1.3.md` — docs-derived source file for
  Cliopatria v0.1.3 (Seshat Global History Databank), CC BY 4.0,
  ~1,600 polities, 15,690 features, 3400 BCE–2024 CE. Records the
  single-time-step extraction pattern the WHEP pipeline uses
  (`docs/06 §Ottoman entries` literally says "~2% temporal
  coverage"), the ~25–100 km spatial precision, and the list of
  10 WHEP rows that currently use Cliopatria polygons.
- `wiki/sources/wikipedia-ottoman-2026-04-11.md` — combined
  snapshot of two Wikipedia articles:
  `Decline_and_modernization_of_the_Ottoman_Empire` (1800–1908)
  and `Dissolution_of_the_Ottoman_Empire` (1908–1923). Verbatim
  quotes for 1821, 1829, 1831–1833, 1853–1856, 1877–1878, 1878
  (Congress of Berlin), 1908, 1911–1912 (Libya), 1912–1913
  (Balkan Wars), 1913, 1920 (Sèvres), 1922 (sultanate
  abolition). Several 19th-century dates (1830 Greek/Algeria,
  1881 Tunisia, 1882 Egypt, 1885 Eastern Rumelia) could not be
  pinned to verbatim quotes in the current Wikipedia snapshots
  and are listed under the source's *Known limitations* for a
  future ingest.

**New polity pages:**

- `wiki/polities/ott-1800-1886.md` — the anchoring page. Uses
  Cliopatria as polygon source (single 1800 time-step applied
  across 87 years) and CShapes is explicitly outside its
  coverage window. Flags the most important audit finding of
  this ingest: the 1886 split with OTT-1886-1908 is a
  **polygon-source boundary, not a territorial event** — see
  `oq-1886-split-is-polygon-not-territory`. Also flags the
  possibility of further splits at 1830 and 1878 under a strict
  reading of `decision-whep-polity-definition`.
- `wiki/polities/ott-1886-1908.md` — CShapes polygon, captures
  the post-1878 Berlin Congress configuration. Ends at 1908
  (Austro-Hungarian formal annexation of Bosnia + Bulgarian
  independence + Cretan union with Greece — three real events
  on 5 October 1908). Flags `oq-bosnia-double-count`: is Bosnia
  in or out of the Ottoman polygon for 1886–1908, given that a
  separate `BOS-1878-1908` WHEP row also has a polygon?
- `wiki/polities/ott-1908-1912.md` — short four-year terminal
  row. Both endpoints are real events (1908 Bosnia annexation,
  1912 Treaty of Ouchy / Italo-Turkish War end). Flags
  `oq-libya-mid-row-change`: the Libya loss of November 1912
  falls inside the row, which should trigger a split under a
  strict WHEP rule — but the row is short enough that the repo
  apparently chose not to. Also flags `oq-1912-1920-gap`: there
  is no OTT-* row between 1912 and the TUR-* chain; the Balkan
  Wars through WWI to the Republic of Türkiye are all carried
  under TUR codes. The OTT→TUR rename at 1913 is not a
  split-under-the-rule; it should be justified in a separate
  `decision` entry.

**COW finding on this ingest.** COW's `statelist2024.csv` has a
**single continuous tenure row** for `TUR, 640, 1816-01-01 →
2024-12-31`. COW makes no distinction between the Ottoman Empire
and modern Türkiye, and no split at 1886, 1908, 1912, 1922, or
1923. WHEP carries **seven** rows for the same territorial
entity (OTT-1800-1886, OTT-1886-1908, OTT-1908-1912, TUR-1913-1914,
TUR-1914-1918, TUR-1918-1920, TUR-1920-2025) plus a duplicate
`TUR-1800-1912` (see the separate proposal entry). The contrast
is sharp: COW sees one continuous state for 209 years; WHEP sees
seven (eight with the duplicate) in the same window. Under
`decision-whep-polity-definition` the WHEP approach is correct
*in principle* — WHEP's unit of analysis is territorial-economic,
not state-system — but the individual split dates need to be
audited against real territorial change, which this ingest has
now made possible.

Status: all three pages `draft` pending (a) a proper academic
source for the 19th-century events Wikipedia did not give
verbatim quotes for and (b) resolution of the
`oq-1886-split-is-polygon-not-territory` question, which is
bigger than Luxembourg's draft→reviewed blocker because it
affects the split dates themselves, not just the narrative layer.

## proposal-tur-1800-1912-duplication
**Date:** 2026-04-11
**Touched:** TUR-1800-1912 (CSV), OTT-1800-1886, OTT-1886-1908, OTT-1908-1912
**Source:** none
**Kind:** proposal

The CSV contains a row `TUR-1800-1912, Türkiye (to 1912)`
spanning exactly the same entity and time range as the three
`OTT-*` rows that were added when `OTT-1800-1912` was converted
to an aggregate (see `docs/06 §Split Ottoman Empire`). The TUR
row was not removed at that time.

**Observed in the CSV today (`data/final/polities_database.csv`):**

| row | start | end | polity_type | polygon source |
|---|---|---|---|---|
| `OTT-1800-1886` | 1800 | 1886 | national | Cliopatria (1800-1802, 2.66M km²) |
| `OTT-1886-1908` | 1886 | 1908 | national | CShapes 2.0 |
| `OTT-1908-1912` | 1908 | 1912 | national | CShapes 2.0 |
| `TUR-1800-1912` | 1800 | 1912 | national | CShapes 2.0 + CShapes-Europe |

All four rows have `cow=640`. The three OTT rows carry
substantive notes; TUR-1800-1912 has `notes = NA`. The OTT
chain's predecessor/successor links (`NA` → `OTT-1800-1886` →
`OTT-1886-1908` → `OTT-1908-1912` → `TUR-1913-1914;SAU-1924-1932`)
do **not** pass through `TUR-1800-1912` at all — it's a
disconnected node.

**Under the WHEP polity definition**
`[log 2026-04-11 decision-whep-polity-definition]`, the same
territory + same (COW-continuous) entity should be represented
by exactly one polity for any given year. 1800–1912 is currently
represented by **two parallel WHEP polities** — the OTT chain
and the orphan TUR row — which is a direct integrity violation.

**Recommendation (for the user to apply):**

Remove `TUR-1800-1912` from the CSV. The OTT chain is clearly
the live representation (substantive notes, proper
predecessor/successor links, more recent changes). Any references
to `TUR-1800-1912` elsewhere in the CSV or in downstream scripts
need to be repointed at the correct OTT row for the year in
question — a quick grep on `TUR-1800-1912` across `R/`,
`data/whep-source/`, and `data/analysis/` should enumerate them.

The wiki cannot make this change (wiki never edits
`data/final/polities_database.csv` directly per the rules in
`wiki/README.md`). This entry is filed so a human sees it next
time they look at the log.

---

## schema-stable-oq-ids-and-lint-relaxation
**Date:** 2026-04-11
**Touched:** wiki/README.md, wiki/prompts/lint.md, wiki/polities/_template.md
**Source:** none
**Kind:** decision

Two meta-changes to the wiki itself, motivated by findings in the
first lint run (`lint-luxembourg`):

1. **Open questions now use stable slug IDs.** Previously numbered
   (`open question 5`), which broke every cross-reference whenever
   a question was resolved and the list renumbered. New rule (in
   `wiki/README.md §Page schema`): each open question starts with
   `**oq-<short-kebab-case>**` and cross-references anywhere on the
   page must use the slug, e.g. "see [oq-polygon-provenance]".
   Resolved questions are struck through and left in place as
   stable anchors rather than deleted.
2. **Lint rule is now split into allowed/forbidden lists.** The
   previous rule ("do not edit polity page content during a lint
   run, lint fixes frontmatter, the index, and the log — not
   claims") was too coarse: it blocked obvious navigation repairs
   like "see open question 6" pointing at a question that doesn't
   exist, and it blocked typo fixes. New rule (in
   `wiki/prompts/lint.md §What lint is allowed to edit`):
   - **Allowed:** frontmatter, index, log, typos, broken internal
     cross-references (repoint or TODO-comment + flag).
   - **Forbidden:** adding/rewording *Sourced claims*, editing
     *Summary*/*Territorial extent*/*Contradictions*/*Decisions*
     body text, changing `sources:`, editing source files, editing
     README.md or any prompt.
   - The dividing line: lint repairs **navigation, formatting,
     indexing**; only ingest changes **what the page claims**.

Template updated (`wiki/polities/_template.md`) to show the new
open-question format with an example slug. Existing Luxembourg
page will be migrated to the new format in the immediately-following
`lux-post-lint-cleanup` ingest.

## lux-post-lint-cleanup
**Date:** 2026-04-11
**Touched:** LUX-1839-2025
**Source:** none (claim updates draw on sources already ingested)
**Kind:** ingest

Applies the findings of the `lint-luxembourg` run. Everything lint
flagged but was forbidden from touching.

**Navigation / typo fixes** (would now be allowed under the relaxed
lint rule, but bundled here for atomicity):

- Fixed typo `"CShapES"` → `"CShapes"` in *Territorial extent*.
- Migrated *Open questions* from the old 1–5 numbered format to
  stable slug IDs: `oq-polygon-provenance`,
  `oq-territorial-stability`, `oq-academic-corroboration`,
  `oq-cshapes-1893-start`, `oq-bleu-faostat`. Renamed
  "CShapes 1886–1892 gap narrowed" to the less misleading "Why
  CShapes's first Luxembourg row starts 1893-01-01".
- Repointed the two broken cross-references in *Territorial extent*:
  the 1839–1885 polygon note now points at
  `[oq-polygon-provenance]`, and the old "see open question 6"
  pointer is gone entirely (its content is now a sourced-claim
  statement of resolution, not an open question).

**Claim updates** (these are why this is an `ingest`, not a `lint`):

- Rewrote the *CShapes version coding* paragraph in *Territorial
  extent*. The old text said WHEP "does not record which CShapes
  version was loaded" and framed the COW/GW choice as an open
  question. The new text states the resolution: WHEP loads the
  COW variant, confirmed by schema inspection and by bit-equivalent
  regeneration from `cshp(useGW = FALSE, dependencies = TRUE)`,
  with forward references to the two `log.md` entries that
  established it (`decision-cshapes-is-cow-based` and
  `cshapes-reproducibility-verified`).
- Rebuilt the *Decisions* section. Previously a single stub entry
  for the first ingest; now lists all eight `log.md` entries that
  touched this page or established a rule affecting it, newest
  first, with ★ marking the two repo-wide `decision`-kind rules.
  The new rationale for keeping the page at `status: draft` is
  linked to `[oq-academic-corroboration]` — needs at least one
  academic or reference-work source for the 1839 territorial
  event before it can move to `reviewed`.

No changes to `sources:`, frontmatter (other than already-current
`last_ingest`), or any source file. Status stays `draft`.

---

## lint-luxembourg
**Date:** 2026-04-11
**Touched:** LUX-1839-2025 (report only), wiki/index.md (auto-applied)
**Source:** none
**Kind:** lint

First lint run on the wiki, scoped to the single Luxembourg page plus
the shared infrastructure it depends on. Executed `wiki/prompts/lint.md`.

**Summary:**

| check | result |
|---|---|
| Schema conformance | PASS — all 10 required frontmatter fields and all 7 required H2 sections present. |
| CSV ↔ wiki parity | PASS — `LUX-1839-2025` exists in `data/final/polities_database.csv:410`. `F15-1800-1999` (Belgium-Luxembourg aggregate) exists and is correctly flagged on the page as a separate row that must not be conflated. No orphan polity pages. |
| Citation health | PASS — 10 `Sourced claims` bullets, every one cited. 1 pure `[database]` bullet (10%), far below the 50% threshold that would flag the page for re-ingest. |
| Contradiction backlog | PASS — section is empty by design with an explanatory note; nothing sitting >90 days. |
| Staleness | PASS — `last_ingest: 2026-04-11` is today. |
| Index freshness | Auto-fixed (see below). |
| Source reachability | PASS — all 3 sources (`cshapes-2.0`, `cow-state-system-v2024`, `wikipedia-luxembourg-2026-04-11`) are cited by Luxembourg; no zero-citation sources. |

**Must fix (body-text issues, not auto-applied per lint rule):**

1. **Broken internal cross-reference, line 52**: *Territorial extent*
   says "See open question 5" for pre-1886 polygon provenance, but
   that question is now **open question 1** after a renumbering. The
   reference points at the wrong bullet (currently BLEU vs F15).
2. **Broken internal cross-reference, line 76**: *Territorial
   extent* says "see open question 6", but there is no open question
   6 (the list has only 5 entries after the same renumbering).
3. **Typo, line 64**: `"silently absent from CShapES."` — should be
   `"CShapes"`. Inside a lint rule, so grep will find it.

**Should review (claim-level drift, not auto-applied):**

4. **Stale "COW vs GW coding" paragraph, lines 71–76.** The page
   text says "The repo's CSV records COW code 212 for Luxembourg
   but does not record which CShapes version was loaded" and tells
   the reader to see open question 6. Both halves are outdated:
   `log.md 2026-04-11 decision-cshapes-is-cow-based` and
   `cshapes-reproducibility-verified` resolved this definitively
   (COW, bit-equivalent to `cshp(useGW=FALSE, dependencies=TRUE)`),
   and `R/00b_fetch_cshapes.R` now records the convention in code.
   The paragraph should be rewritten to state the resolution
   instead of asking the question.
5. **Decisions section is under-populated.** Currently lists only
   `lux-first-ingest`. Should also reference, in rough order of
   relevance to this page:
   - `log 2026-04-11 — decision-whep-polity-definition` (the rule
     that lets Luxembourg start in 1839)
   - `log 2026-04-11 — decision-cshapes-is-cow-based` (the rule
     behind which CShapes timeline applies)
   - `log 2026-04-11 — cshapes-primary-source-upgrade`
   - `log 2026-04-11 — cshapes-reproducibility-verified`
   - `log 2026-04-11 — cow-state-system-v2024-ingest`
6. **Decisions rationale is stale.** The `lux-first-ingest` entry
   says "Status remains `draft` because the narrative layer rests
   on a single tertiary source." Still true (Wikipedia is the only
   narrative source), but the entry doesn't mention that two more
   ingests happened the same day. A fresh rationale: "Remains
   `draft` pending at least one academic or reference-work source
   (Britannica, national history) to corroborate the 1839
   territorial event — see open question 3."

**Auto-applied:**

- `wiki/index.md` — replaced the placeholder
  `"(run \`wc -l data/final/polities_database.csv\`)"` with the
  real row count `1386 (as of 2026-04-11 lint)` under *Coverage →
  Polities in CSV*.
- This log entry.

**Recommendation.** Issues 1–6 are all on the Luxembourg page body,
which the lint rule forbids editing. Apply them manually, or run a
short touch-up ingest that bundles the six fixes into a single
`ingest`-kind log entry (since fix 4 is a claim update, not just a
cross-reference repair, it's better as a real ingest than as a
lint).

---

## cow-state-system-v2024-ingest
**Date:** 2026-04-11
**Touched:** LUX-1839-2025
**Source:** cow-state-system-v2024 (new)
**Kind:** ingest

Downloaded the Correlates of War State System Membership List v2024
directly from correlatesofwar.org (no authentication needed; public
academic dataset distributed under a citation request, not a
no-redistribute clause). Created `wiki/sources/cow-state-system-v2024.md`
and committed the two core CSVs (`statelist2024.csv`, `system2024.csv`)
under `wiki/sources/data/cow-v2024/` so the wiki is self-contained for
COW claims. Codebook PDF goes to `wiki/sources/pdfs/` which is
gitignored.

Used COW to upgrade three claims on `lux-1839-2025.md`:

1. **Direct citation for Luxembourg's COW state-system dates** (two
   tenure rows, 1920-11-15→1940-05-10 and 1944-09-10→2024-12-31),
   rather than inferring them via CShapes.
2. **Confirms the COW/CShapes alignment** — CShapes's two
   `independent` windows for Luxembourg match COW's two tenure rows
   to the day, which is exactly what the CShapes paper says should
   happen since `useGW=FALSE` loads COW membership as the
   independence criterion.
3. **Narrows (but does not resolve) open question 4** about the
   1893-01-01 CShapes row start. COW does not list Luxembourg until
   1920, so the 1893 row start is NOT a COW membership transition
   (my earlier guess was wrong). It must come from CShapes's
   dependency-tracking sources — the Territorial Change Dataset,
   Biger 1995, or Brownlie & Burns 1979. Full resolution would need
   another source ingest or inspection of the cshapes package
   internals.

Also recorded a small but useful finding for any future COW citation:
COW has revised start dates between vintages (the codebook p.3–4
lists a v2004.1 change moving Brazil's start from 1826-01-01 to
1822-09-07, Afghanistan from 1920 to 1919, Panama from 1920 to 1903).
Any wiki page citing `[cow-state-system-v2024]` is citing v2024
specifically — later COW vintages are a new source file, not an
edit.

---

## cshapes-reproducibility-verified
**Date:** 2026-04-11
**Touched:** (none — verification only)
**Source:** cshapes-2.0
**Kind:** lint

Resolved the provenance gap noted in the earlier
`decision-cshapes-is-cow-based` entry. Installed `cshapes` R package
v2.0 into a scratch library (`/tmp/rlib_cshapes`, not `renv/`) and
ran `cshp(useGW = FALSE, dependencies = TRUE)`, then compared the
output against `data/geodata/cshapes2_full.gpkg`:

- 805 rows in both.
- Identical column set, no `gwcode`.
- All (cowcode, country_name, start, end, status) tuples identical
  after sorting.
- All 805 geometries `st_equals`-identical.

Conclusion: the on-disk gpkg is bit-equivalent in content to the
R package default for `useGW=FALSE, dependencies=TRUE`. This means:

1. The COW finding stands — the R call literally specifies it.
2. The 1893 Luxembourg start is canonical to cshapes 2.0, not a
   local artefact. (Open question 4 on `lux-1839-2025` therefore
   becomes a question about `cshapes` upstream, not about WHEP.)
3. Anyone can regenerate the file deterministically, so lint runs
   do not have to trust the file's provenance.

Recommendation for a future repo change (not applied here — wiki
does not edit pipeline code): add `R/00b_fetch_cshapes.R` with

```r
library(cshapes); library(sf)
cs <- cshp(useGW = FALSE, dependencies = TRUE)
st_write(cs, file.path(geodata_dir, "cshapes2_full.gpkg"),
         delete_dsn = TRUE)
```

and correct `REPRODUCIBILITY.md:162` to point at it. Also add
`cshapes` to `renv.lock`.

## decision-whep-polity-definition
**Date:** 2026-04-11
**Touched:** (repo-wide; the definition of what a WHEP polity is)
**Source:** none (stated by the project maintainer in conversation)
**Kind:** decision

Records the WHEP definition of a polity. This is the most load-bearing
rule in the wiki and should be cited from every polity page whose
start/end year differs from an external source's independence dating.

**Rule.** A WHEP polity is a **territorial-economic unit** with trade
or production data attached, not a Westphalian legal state. Specifically:

1. **Split rule.** A new polity row is created when the territory
   undergoes a *substantial* territorial change. The triggering event
   is the territorial change itself, not the legal/diplomatic status
   of the unit before or after.
2. **Continuity rule.** If the territory remains the same, the polity
   stays a single continuous row across the full window for which
   trade or production data is available, **even across**:
   - regime changes (monarchy → republic, etc.)
   - wartime occupations that do not alter the final borders
   - entry into or exit from personal unions, customs unions, or
     federations, unless those events coincide with a territorial
     change
   - periods when external state-system datasets (COW, GW, CShapes)
     do not list the unit as an independent state
3. **Independence is not the criterion.** If trade or production data
   exists for a territory, it is a WHEP polity regardless of whether
   any external source considers it independent, a dependency, or
   "N/A". Conversely, a legally independent state with no trade data
   attached is not automatically a WHEP polity.

**Why.** WHEP exists to analyze historical trade and production at
the level of stable economic territories. Legal/diplomatic definitions
of statehood (COW's two-major-power rule, population thresholds, etc.)
do not track the right unit for trade analysis: a colony with its own
customs regime and trade statistics is a trade unit even if COW codes
it as a dependency, and a state under military occupation whose
borders did not move is still the same trade unit afterwards.

**How to apply on polity pages.** When the WHEP start/end year differs
from an external source's independence dating, this is not a
contradiction and should NOT be recorded in a page's *Contradictions*
section. Instead:

- Record the WHEP date in *Summary* and cite this decision entry.
- Record the external source's date in *Sourced claims* as a fact
  about that source, with the note that it uses a different
  definition.
- Use *Contradictions* only for disagreements *within the same
  definition*: e.g. two historical atlases giving different dates
  for the same territorial change, or two sources disagreeing on
  whether a transfer of territory actually happened.

**How to apply at ingest time.** Before creating a new polity page
from an ingested source, check whether the source is tracking
state-system membership (COW, GW, Polity V, V-Dem) or territorial
extent (CShapes, Euratlas, Cliopatria, historical atlases). Only the
second category can justify a *split* in a WHEP polity. The first
category can inform *Sourced claims* about regime type and diplomatic
status but must not drive start/end years.

**Open sub-question.** The rule says "substantial" territorial change
without quantifying it. CShapes uses a 100 × 100 km threshold
`[cshapes-2.0 §coding-changes]`; WHEP does not have a written
threshold. A future `decision` entry should pick a WHEP-specific
threshold or explicitly defer to case-by-case judgement. For now,
existing splits in the CSV stand as precedent.

## decision-cshapes-is-cow-based
**Date:** 2026-04-11
**Touched:** (repo-wide; applies to every CShapes-citing polity)
**Source:** cshapes-2.0
**Kind:** decision

Resolves open question #6 on `lux-1839-2025` and establishes a repo-wide
convention: **WHEP uses the COW-based version of CShapes 2.0**.

Evidence (direct inspection of `data/geodata/cshapes2_full.gpkg`):

1. **Schema.** The `cshapes` layer contains `cowcode` but no `gwcode`
   column. The paper notes both columns are typically present
   `[cshapes-2.0 §coding-dependencies]`; the absence of `gwcode` here
   is consistent with the COW-only distribution.
2. **Canada acid test.** The paper explicitly names Canada as the
   case that distinguishes the two versions: COW sets independence
   to 1920, GW to 1867 `[cshapes-2.0 §coding-states]`. Our gpkg has
   three Canada rows with `cowcode=20`: 1886-01-01 to 1920-01-09 as
   `colony`, 1920-01-10 to 1948-07-21 as `independent`, and
   1948-07-22 to 2019-12-31 as `independent`. The 1920-01-10 transition
   matches the COW date exactly; the GW 1867 date does not appear.

Provenance caveat: I could not find the R code that actually *writes*
`cshapes2_full.gpkg`. `REPRODUCIBILITY.md` attributes it to R/01, but
R/01 only reads a pre-existing `cshapes.csv` from `data/whep-source/`
— it does not call `cshapes::cshp()` and does not write any gpkg.
Either the gpkg was built by a one-off script not checked in, by a
prior pipeline version, or was downloaded directly from ETH Zurich.
Worth flagging as a reproducibility gap in a future log entry; the
COW finding stands regardless because it is a property of the data
actually on disk.

**Consequence:** every polity page that cites CShapes implicitly
cites the **COW-based** version. Polity start years derived from
`[cshapes-2.0]` must be read against COW's independence criteria
(diplomatic ties to two major powers, population threshold, etc.),
not GW's. For polities that are well-known as COW/GW edge cases
(Canada, Luxembourg, several Central American states before WWII,
possibly Tibet and Orange Free State which GW includes and COW does
not), the page must either note this in Contradictions or justify
the WHEP start year from a non-CShapes source.

## cshapes-primary-source-upgrade
**Date:** 2026-04-11
**Touched:** LUX-1839-2025
**Source:** cshapes-2.0 (upgraded)
**Kind:** ingest

User downloaded the CShapes 2.0 paper (Schvitz et al. 2022, JCR 66(1))
to `wiki/sources/pdfs/` under institutional access. Rewrote
`wiki/sources/cshapes-2.0.md` from a docs-derived stub (citing
`docs/04` and `docs/06` second-hand) into a primary-source file with
page-anchored verbatim quotes, DOI, and PDF SHA-256 for verification.

Added `wiki/sources/pdfs/` to `.gitignore` with a README explaining
why: PDFs are copyrighted, not redistributable, and the source file
plus hash is sufficient provenance.

Five material facts from the paper that the previous docs-derived
stub did not have:

1. CShapes ships in **two versions** (COW-based and GW-based) that
   differ on pre-1945 independence dates. Canada is 1920 under COW,
   1867 under GW. The repo does not record which version it loaded.
2. Border adjustments smaller than **100 × 100 km** are excluded by
   design. 138 transfers in the Territorial Change Dataset are
   silently dropped, including the 1922 Silesia Plebiscite (9,702 km²)
   and the 1929 Peru-Chile treaty (8,498 km²). Lint rule: any WHEP
   polity hinging on a sub-threshold transfer cannot cite CShapes.
3. Dependencies with population under **250,000** are excluded.
4. **Disputed territories** are assigned to the de facto controller,
   not coded separately. De facto states (Abkhazia, South Ossetia,
   Biafra, RSK) have no CShapes polygon of their own.
5. **Backdated borders** — 152 of 249 units have a single polygon
   copied across 1886–2019. The "1886 polygon" is literally the same
   geometry as the 2019 polygon for those countries.

Corrected a guessed author-list ordering in the previous stub. The
actual byline is Schvitz, Girardin, Rüegger, Weidmann, Cederman,
Gleditsch. The stub had them in a different order — a small reminder
that docs-derived source files can silently carry errors the primary
source would have caught.

Updated `wiki/polities/lux-1839-2025.md` to cite specific CShapes
paper sections (§scope, §coding-states, §coding-changes, §geocoding)
instead of generic `[cshapes-2.0]` tags, and added a sixth open
question about which CShapes version (COW or GW) the repo loads.
Status remains `draft`.

## lux-first-ingest
**Date:** 2026-04-11
**Touched:** LUX-1839-2025
**Source:** cshapes-2.0, wikipedia-luxembourg-2026-04-11
**Kind:** ingest

First real two-source ingest for the wiki. Created `wiki/sources/cshapes-2.0.md`
(polygon/border evidence, derived from `docs/04_POLYGON_SOURCES.md` and
`docs/06_KNOWN_ISSUES_AND_DECISIONS.md` — no external fetch) and
`wiki/sources/wikipedia-luxembourg-2026-04-11.md` (narrative history, verbatim
quotes from the `History_of_Luxembourg` article snapshotted on 2026-04-11).

Rewrote `wiki/polities/lux-1839-2025.md` from skeleton to a fully-cited draft.
Every factual claim now carries an inline citation. Status kept at `draft`
pending academic corroboration (COW / Polity V) — a single tertiary source
is not enough to mark a page `reviewed`.

Five open questions recorded on the page, the most load-bearing being whether
WHEP's general rule for personal unions is consistent with treating Luxembourg
as an independent polity from 1839 despite the personal union with the
Netherlands lasting until 1890. This is a cross-polity question and should
be resolved via a `decision`-kind log entry, not on the Luxembourg page alone.

## wiki-bootstrap
**Date:** 2026-04-11
**Touched:** (none)
**Source:** none
**Kind:** decision

Wiki created. Schema and prompts in place. No polity pages yet beyond the
Luxembourg worked example, which is a skeleton to demonstrate the format,
not a reviewed page.

## subnational-vocabulary-japan-prefectures
**Date:** 2026-09-01
**Touched:** 46 new JPN prefecture pages; scripts/validate_iso_collisions.py;
scripts/validate_coexisting_overlaps.py; scripts/audit_family_shadowing.py;
wiki/sources/juan-subnational.md
**Source:** juan-subnational
**Kind:** decision

Created 46 Japanese prefecture polities (`JPN-<NAME>-1871-2025`), the first batch of
the ~431-unit subnational vocabulary described in whep#1000, under the policy decided
on issue 400: a reporting unit qualifies for a polity row when statistics were
collected on it, whether or not it was a sovereign state.

**SIGN-OFF, RECORDED EXACTLY AS IT HAPPENED.** The structural-change checklist requires
this entry to name the human who signed off, and says it is never an agent's call. What
happened is narrower than a review: the repository maintainer authorised this batch **in
advance**, having been told the automated evidence below, and stated they would not be
available to review the diff. So no human has read the 46 pages or the three gate
changes. This entry is the authorisation, not a review, and the distinction is left
visible rather than smoothed over — a later reader should know the pages are unreviewed.

**Automated evidence.** The checklist's steps 0 and 5-7 were run properly, after the
snapshot was re-taken from `main` (the first attempt snapshotted the post-change tree and
was discarded):

    total matched rows      190,009 -> 190,009    delta +0
    per-polity movement     0 polities changed count (+0 / -0)
    zero-row polities       0
    labels unmatched        0 stopped resolving; 0 newly resolve

So the 46 prefectures capture nothing from the national JPN chain. That measurement is
what settles the hazard the checklist warns about — the India split, where new rows tied
on type rank and Hyderabad took 36 rows. No label resolves to a prefecture at all.

**Territorial check.** The 46 attached GADM 4.1 admin-1 features sum to 370,135 km2
against Japan's ~377,975; the remainder is Okinawa, which the panel does not report, plus
minor islands. Okinawa is therefore NOT created — consistent with the policy, since there
is no data for it.

**Three gates were taught about subnational rows**, each by extending its own stated
principle rather than by growing a baseline:

* `validate_iso_collisions.py` — a subnational row's `iso3_code` names its parent, so it
  was never a candidate for national ISO resolution; and a declared containment edge
  removes the ambiguity the gate exists for. Left alone this demanded 1,265 baseline lines
  for Japan. **Nineteen hand-maintained lines were retired**, because the containment edge
  now states what they stood in for.
* `validate_coexisting_overlaps.py` — the gate already excludes aggregates because "an
  aggregate's polygon is a union of its members BY DEFINITION". A member inside its
  declared container is the mirror image. Keyed on the declaration, not on `polity_type`,
  so the exemption cannot be had by typing a row `subnational` and saying nothing.
* `audit_family_shadowing.py` — two subnational siblings compete for no labels, so family
  ordering never decides between them. 1,109 tied pairs -> 25. A subnational row tying with
  a NATIONAL one still flags, which is the Hyderabad case.

**What is deliberately unresolved.** `polygon_area_km2` is undeclared on all 46: declaring
it would put a self-referential figure in the column check A compares against the geometry
it was read from (issue 195). The measured area and centroid appear in each page's prose
instead, labelled as measurements of the polygon. And the checklist itself needs a
subnational path — two of its steps do not survive 431 units — which is a methodology
change nobody has signed off.


## fishstat-reporting-territories-742
**Date:** 2026-11-03
**Touched:** FSM-1978-2025, PLW-1953-2025, SHN-1834-2025, SHN-RA-1938-2025
**Source:** ttc-1980, micronesian-monthly-1953-02, st-helena-constitution-2009,
faostat-area187-country-area, fishstat-trade-2025-1
**Kind:** proposal

Agent research under the user's standing authorization to implement and open a
reviewable PR; no claim of maintainer scientific adoption. Seven documentary
and official-series fact cards were independently checked by Astra/medium.
The proposed FSM 1978 and Palau 1953 starts replace unsupported 1991 dates;
Saint Helena island continues after 1967, and a distinct 1938 composite carries
ISO SHN. FAOSTAT areas 145 and 180 retain their observed bounds and row counts;
area 187 remains a zero-observed registry route.

The pages distinguish source declarations, estimated trade, modern coastline
proxies, the prospective 1953 announcement and unresolved historical 1952 alias
coverage ([issue 743](https://github.com/eduaguilera/whep-polities/issues/743)).
No WHEP snapshot or pin is published. Validation and exact commit receipts
accompany the PR. Ref [issue 742](https://github.com/eduaguilera/whep-polities/issues/742).

## decision-saudi-yemen-2000-source-periods

**Date:** 2026-11-04
**Touched:** SAU-1924-2025 and YEM-1990-2025 (superseded); four dated replacements.
**Sources:** [Saudi-Yemen treaty](sources/saudi-yemen-boundary-treaty-2000.md),
[cartographic guidance](sources/us-state-saudi-yemen-boundary-2001.md), CShapes 2.0.
**Kind:** proposal

Prepared by Codex under the maintainer's authorized territorial-research
workflow. This entry describes the generated candidate in an unmerged PR;
maintainer review/sign-off remains pending. It does not record a merge or
WHEP adoption. The annual representation convention is explicit.

The earlier `decision-merge-7-same-area-pairs` rationale was wrong for Yemen.
Original CShapes GW 678 changes from 423,785.3 to 453,630.7 km² at 12 June 2000;
GW 670 changes from 1,954,453.8 to 1,924,608.4 km². The previous database combined
pre-2000 Saudi Arabia with post-2000 Yemen, creating about 2.99 million hectares
of overlap. Coherent raw pre-change and post-change pairs each have zero overlap.

Restore the two source periods for both countries, retaining the superseded
broad records as audit records rather than declaring a year-independent rename.
The annual split is 2000; the treaty's legal entry into force was 4 July 2000,
not 1 January. This does not establish the scope of every annual observation
in the transition year. The State Department's 35,000 km² estimate is not a
polygon calibration target and its precision/demarcation caveats remain visible.

Territorial predecessor links describe a partial footprint transfer, not a
license to redistribute every Saudi statistical observation to Yemen. The
existing ISO-successor map is byte-identical after the split (5,359 rows);
source/year routes and downstream resolution are checked separately.

The ordinary producer still creates about 276.34 ha pre-2000 and 429.55 ha
post-2000 overlap by independent simplification; its existing unsimplified mode
has no detected overlap for these pairs. No new tolerance or geographic
priority rule is introduced. These source-period corrections do not certify a
complete global native partition or publish a WHEP snapshot/support pin.
Refs upstream issue 143 and eduaguilera/whep PR 1434.

## decision-wp-p2-issue-688-resolution

**Date:** 2026-12-13
**Touched:** `GKMT-1884-1912`, `GKMT-1912-1916`, `GKMT-1916-1917`, `MMR-LWR-1885-1890` (created); `MMR-LWR-1852-1885`, `RVN-1954-1975`, `VNM-1887-1954`, `GHA-1957-2025`, `FCM-1916-1920` (notes/links updated).
**Sources:** CShapes 2.0, Cliopatria v0.1.3, GADM 4.1, Biger 1995, Mitchell *International Historical Statistics: Africa, Asia and Oceania*.
**Kind:** decision

Resolves the four remaining open items from [issue 688](https://github.com/eduaguilera/whep-polities/issues/688) (36 Mitchell Layer-B rows) under standing policies WP-P2 (on-demand historical polities and >=5% border-split materiality) and WP-P5 (modern-border `back_cast` aliases without inventing anachronistic polities):

1. **Kamerun + Togoland 1900–1916 (17 rows, Mitchell C5 fn 2):** created three contiguous `aggregate` polities in new family `GKMT`: `GKMT-1884-1912` (594,149.48 km², pre-Agadir Kamerun + Togoland, 12 rows 1900–1911), `GKMT-1912-1916` (883,664.24 km², +48.7% post-Agadir Neukamerun expansion, 4 rows 1912–1915), and `GKMT-1916-1917` (594,153.39 km², −32.8% post-surrender Altkamerun + Togoland, 1 row 1916, replacing the interim `BCM-1916-1961` pin).
2. **Lower Burma 1885–1889 (5 rows, Mitchell C1 fn):** created `MMR-LWR-1885-1890` (`subnational` inside `MMR-1885-2025`, 230,188.09 km² constructed from Cliopatria `Burma @1967 − @1865` south of 22.5°N minus GADM `MMR.5_1` Kayah, +1.90% vs the 1881 Census of British India Lower Burma area of 87,220 sq mi = 225,899 km²). Routes `myanmar [mitchell] 1885-1889` here.
3. **South Vietnam pre-1954 (10 rows, Mitchell C4 groundnuts 1948–1953 and rubber 1950–1953):** under WP-P5, no pre-1954 South Vietnam polity is invented; South Vietnam (south of the 17th parallel) did not exist before the July 1954 Geneva partition, and both series continue smoothly across 1953→1954 into `RVN-1954-1975` (168,503.26 km²). Routed via two rules in `source_label_item_corrections.csv` and a `back_cast` alias to `RVN-1954-1975`.
4. **Ghana 1956 (4 rows, Mitchell C1/C2 cassava, maize, millet and sorghum):** `GCT-1919-1956` ends at exclusive 1956, and creating a 1-year `GCT-1956-1957` polity with an identical 239k km² polygon would violate WP-P2's rule against splitting unchanged polygons. Routed via three 1956 item-scoped rules and a `back_cast` alias to `GHA-1957-2025` (238,989.91 km², identical to CShapes 452's post-plebiscite `1956-03-06` polygon).

## wp-p2-border-splits-654

**Date:** 2026-12-13
**Touched:** MAR-1911-1958, NER-1922-1947, MRT-1920-1960, MLI-1890-1960 (superseded); MAR-1911-1956, MAR-1956-1958, NER-1922-1932, NER-1932-1947, MRT-1920-1944, MRT-1944-1960, MLI-1890-1919, MLI-1919-1944, MLI-1944-1960 (new); MOR-1904-1911, MAR-1958-1975, NER-1911-1922, NER-1947-1960, MRT-1960-1975, MLI-1960-2025, FNA-1912-1956, AOF-1895-1960, GUF-1816-1946 (updated).
**Sources:** [cshapes-2.0](sources/cshapes-2.0.md), [biger-1995](sources/biger-1995.md), [wikipedia-french-africa-mandates-2026-08-13](sources/wikipedia-french-africa-mandates-2026-08-13.md), [wikipedia-african-colonial-2026-04-15](sources/wikipedia-african-colonial-2026-04-15.md), [wikipedia-self-ref-chain-2026-04-15](sources/wikipedia-self-ref-chain-2026-04-15.md), `data/final/source_stated_areas.csv`.
**Kind:** proposal

Audited all nine non-Vietnam `>= 5%` rows flagged in issue #654 against standing policy WP-P2 (split only when territorial area shifts by >= 5% AND real data spans both sides of the boundary year) and WP-P4 (match data to the exact territory the source measures).

**Split (4 rows -> 9 era polities, old spanning rows marked `superseded`):**
- `MAR-1911-1958` -> `MAR-1911-1956` (French Morocco, 350,273 km², 1,246 Layer B rows) + `MAR-1956-1958` (reunified Kingdom of Morocco +6.88%, 374,439 km², 36 Mitchell rows 1956–1957).
- `NER-1922-1947` -> `NER-1922-1932` (1,181,830 km², 93 Layer B rows) + `NER-1932-1947` (+6.56% / +77,543 km² Dori and Fada N'Gourma from Upper Volta, 1,259,575 km², 155–195 Layer B rows; IIA stated area jumps 1,179,500 -> 1,250,850 km²).
- `MRT-1920-1960` -> `MRT-1920-1944` (826,249 km², 164 Layer B rows) + `MRT-1944-1960` (+25.67% / +212,115 km² Hodh transfer from French Sudan by decree of 5 July 1944, 1,038,491 km², 48 Layer B rows).
- `MLI-1890-1960` -> `MLI-1890-1919` (1,736,563 km², 3 Layer B rows), `MLI-1919-1944` (-15.68% Upper Volta detachment, 1,464,416 km², 219 Layer B rows), `MLI-1944-1960` (-14.48% Hodh transfer, 1,252,301 km², 145 Layer B rows). Sub-5% Upper Volta northern-cercles changes (1932 +3.32%, 1947 -3.74%) and 1959 Mali Federation (<365d; Mitchell reports Sudanese Republic alone) are not split. Replaces `MLI-1890-1960` and `MRT-1920-1960` in `AOF-1895-1960`'s partition, eliminating the +272,441 km² Upper Volta double count and clearing `validate_composition_sums.py`'s `SUM_BASELINE`.

**Not split (5 rows):**
- `GUF-1816-1946` (CShapes 6.406x at 1930 reflects Territoire de l'Inini administrative separation by decree of 6 June 1930, but IIA explicitly states `GUYANE FRANÇAISE` 88,240 km² in 1932–1933 and `GUYANE FRANÇAISE ET ININI` 90,000 km² in 1937, and FAO 1952 states 90,000 km²; splitting onto coastal-only 13,068 km² would violate WP-P4).
- `AOF-1895-1960` (0 routed Layer B / `whep-normalize` rows before 1902; earliest Layer B row is 1918; CShapes `gwcode=430` ends 1904 with pre-AEF Saharan claims).
- `SLB-1800-2025` (0 observed rows before 1899; earliest observed data is 1909 in `whep-normalize`, 1937 in Layer B, 1947 in `whep_crops`, 1961 in FAOSTAT).
- `IDN-1963-1976` (no real border shift inside 1963–1975; West New Guinea transferred de facto 1 May 1963 and CShapes' 1969 step is de jure Act of Free Choice ratification, already settled under issue #23).
- `LTU-1918-1923` (Lithuania held Vilnius for only ~6 weeks in Aug–Oct 1920; 5 `juan` 1919–1920 rows match Kaunas scale, `whep-normalize` starts 1921, and CShapes 1918 re-includes Klaipėda and overlaps `POL-1920-1921` by 27,970 km²; settled in PR #686).

## whep-normalize-batch-2-2026-12-13

**Date:** 2026-12-13
**Kind:** ingest
**Source:** [wikipedia-whep-normalize-2026-12-13](sources/wikipedia-whep-normalize-2026-12-13.md), [whep-normalize](sources/whep-normalize.md)
**Polities:** 80 new polities (`AUS-XVIC-1901-2025`, `CHNT-1947-1949`, `KEUG-*`, `EGYSYR-1925-1961`, `TCAC-1921-1941`, `KORP-1953-2025`, `KRN-*`, `HIM4-1913-2025`, `TCDCAF-*`, `GABCOG-*`, `AEFXG-1919-1960`, `INDPAK-*`, `UKCD-1800-2025`, `SOMBI-1908-1960`, `CANUSA-1886-1949`, `COM-1886-1946`, `MDGCOM-1886-1960`, `RHOD-1911-1953`, `SYL-1953-1967`, `PYF-MAK-1880-2025`, `KIR-BAN-1900-2025`, `NRUBAN-1900-1952`, `KIR-PHX-1937-2025`, `YEM-PRM-1857-1967`, `YEM-SOC-1886-1967`, `ADCSOC-1886-1967`, `OMN-KM-1854-1967`, `ATF-*`, `ANT-SMSE-1816-2010`, `ANT-SXM-1816-2010`, `BES-SE-1816-2010`, `WIF-1958-1962`, `JAMTCA-1873-1962`, `JAMCYM-1863-1962`, `FWI-1816-2025`, `COKTKL-1926-1965`, `ATGKNA-1937-1960`, `JAMVCT-1937-1962`, `JAMLCA-1937-1962`, `MSRKNA-1937-1960`, `CCKCXR-1888-1958`, `NFL-LAB-1907-1949`, `JHN-1858-2025`, `MDW-1867-2025`, `WKI-1899-2025`, `NZL-CMP-1840-2025`, `PSE-GZ-1948-2025`, `CYR-*`, `TRP-*`, `FEZ-1951-1963`, `LBY-CT-1934-1963`, `LBY-CF-1943-1963`, `ESP-PEN/PENC/XPL-1833-2025`, `DEU-SL/FRZ/BIZ-*`, `BRL-1920-1938`, `GRC-DOD-1947-2025`, `FRA-ALS-*`, `ZAF-CAP-1910-1994`, `MAN-1907-1921`, `DZA-TSD-1902-1957`, `SVB-1900-1925`); re-edged `FRA-67-1919-2025`, `FRA-68-1919-2025`, and `KWA-1905-1945` per WP-P3.

Resolved a second batch of previously unresolved `whep-normalize` territorial pairs (issue #706) using local geodata and exact unions/differences of existing polities, following standing policies WP-P2, WP-P3, WP-P5, and WP-P6b. Added 96 `whep-normalize`-scoped aliases (layer-B routing unchanged).

## whep-normalize-batch-3-2026-12-24

**Date:** 2026-12-24
**Kind:** ingest
**Source:** [wikipedia-whep-normalize-2026-12-24](sources/wikipedia-whep-normalize-2026-12-24.md), [whep-normalize](sources/whep-normalize.md)
**Polities:** 72 new polities (`BCM-N-1916-1961`, `BCM-S-1916-1961`, `NGA-E-1939-1967`, `NGA-W-1939-1963`, `NGNC-1916-1961`, `BFCM-1960-1961`, `GNQ-FPO-1886-1968`, `GNQ-RMU-1886-1968`, `VNM-ANN-1887-1954`, `VNM-COC-1887-1954`, `VNM-TON-1945-1954`, `VNM-CT-1887-1954`, `VNM-AC-1887-1954`, `VNM-AT-1887-1954`, `INDCH-1954-1975`, `BURIC-1934-1954`, `SLV-SS-1824-2025`, `TLS-AT-1859-2025`, `MOZ-NYA-1891-1929`, `MOZ-CMP-1891-1942`, `MOZ-COL-1891-1929`, `MOZ-COL-1929-1942`, `SEN-DK-1924-1946`, `MLT-GZ-1800-2025`, `MUS-RO-1814-2025`, `MUS-XROD-1814-1965`, `MUS-DEP-1814-1965`, `TWN-PEN-1895-1945`, `SYR-ALW-1920-1936`, `PLW-1914-1953`, `PLW-010-1899-2025`, `MNP-1899-1986`, `CAR-1945-1978`, `GMIC-1899-1914`, `ETH-XERI-1952-1993`, `ETH-ERI-1952-1993`, `MAR-FRZ-1956-1975`, `MAR-SPN-1956-1975`, `MAR-TNG-1956-1975`, `SMO-N-1912-1956`, `SMO-S-1912-1958`, `MARSM-1912-1956`, `ESH-RDO-1884-1958`, `MAR-IFN-1934-1969`, `IDN-JVM-1951-1963`, `IDN-OTH-1951-1963`, `IDN-BLB-1951-1963`, `IDN-BO-1951-1963`, `IDN-JO-1951-1963`, `IDN-SUME-1873-1942`, `IDN-JS-1800-1949`, `IDN-JMS-1800-1949`, `IDN-NNG-1828-1949`, `IDNG-1949-1963`, `FMSSG-1909-1946`, `PMS-1909-1946`, `BBRN-1888-1963`, `SGPCXR-1900-1958`, `SGPCC-1903-1956`, `SENMLI-1919-1944`, `CMRAEF-1919-1960`, `BTFTO-1920-1957`, `MARTUN-1911-1956`, `CHNTW-1932-1945`, `CHNMC-1932-1945`, `OTT-TRP-1835-1912`, `FCG-1906-1910`, `SOM-SL-1960-1961`, `MEM-1920-1923`, `RYU-1879-1937`, `GRC-AEG-1913-1947`, `IND-JK-1846-1947`).

Resolved Batch 3 of `whep-normalize` territorial pairs (issue #706) using 10 reproducibly fetched GADM 4.1 per-country files (`NGA GNQ SLV TLS MOZ SEN MLT MUS TWN SYR` added to `FETCH_ONLY` in `scripts/sources/gadm-4.1/fetch.sh`), 53 new `constructed` recipes, and 19 direct bindings under WP-P2, WP-P3, WP-P4, WP-P5, WP-P6b, WP-P7, and WP-P8. Added 82 `whep-normalize`-scoped aliases (77 distinct labels / 615 pairs / 832+ harmonized rows resolved; 3 WP-P5 qualified labels / 12 label-years pinned in `scripts/crosscheck_matchers.py`; 0 Layer-B routing changes; 0/1,443 untouched WKB SHA256 drift). Re-verified all 5 database defects from #706 on `upstream/main` (`NNI/SNI` fixed in PR #751, `JPN-1895-1945` Karafuto & `iia singapore` fixed in PR #761, `iia malaysia` 60/116 rows routed in PR #761 with 56 residual rows awaiting upstream IIA un-collapsing, `matchlib.norm()` fixed in #711) and refreshed `wiki/sources/whep-normalize.md` § Findings about the database.


## whep-normalize-batch4-706

**Date:** 2026-12-25
**Kind:** ingest
**Sources:** [wikipedia-whep-normalize-2026-12-25](sources/wikipedia-whep-normalize-2026-12-25.md), [whep-normalize](sources/whep-normalize.md)
**Polities:** 14 new polities (`IND-PST-1886-1947`, `IND-BRP-1886-1937`, `IND-BRP-1937-1947`, `F228-XFTT-1921-1926`, `MAR-W-1912-1925`, `MAR-E-1912-1925`, `EBL-1949-1990`, `SOM-IS-1960-1961`, `FAOF-1960-1961`, `NGA-LA-1954-1967`, `BCM-AB-1916-1961`, `WEH-1898-1930`, `YEM-SHS-1913-1938`, `FIU-1920-1924`); WP-P3/WP-P7 containment updates on 13 existing pages (`HYD-1724-1948`, `IND-JK-1846-1947`, `IND-SK-1890-2025`, `IND-AN-1868-2025`, `MMR-1885-2025`, `BEN-1960-2025`, `BFA-1960-2025`, `CIV-1960-2025`, `GIN-1958-2025`, `MLI-1960-2025`, `MRT-1960-1975`, `NER-1960-2025`, `SEN-1960-2025`).

Resolved Batch 4 of `whep-normalize` territorial pairs (issue #706) via idempotent runner `scripts/apply_whep_normalize_batch4_706.py`, adding 12 new `constructed` recipes in `scripts/sources/constructed/build.py` (backed by reproducible fetchers for India State Stories 1941 districts, Berlin Senate ALKIS Ortsteile WFS, geoBoundaries v6.0.0 NGA ADM2, and 8 GADM 4.1 `FETCH_ONLY` files `PAK HRV RUS KAZ UZB TKM KGZ TJK`) plus 2 non-overlapping reuses (`ITS-1908-1960` -> `SOM-IS-1960-1961`, `AOF-1895-1960` -> `FAOF-1960-1961`), and 19 `whep-normalize`-scoped aliases. Resolves 18 distinct previously unresolved labels / 109 `(year, label)` pairs / 164+ harmonized value rows across Tables 1–3, clearing 100% of remaining territorial labels in Table 2 (0 left) and Table 3 `QUALIFIED_LABEL_YEARS` (0 territorial `None` entries left), with 0 Layer-B routing changes and 0/1,517 untouched WKB SHA256 drift. Re-confirmed all five §3 database defects from #706 on `e106d404` (`NNI/SNI` fixed in #751, `JPN-1895-1945` Karafuto 100.00% containment & `iia singapore` -> `STS-1826-1946` fixed in #761, `iia malaysia` 60/116 item-routed with 56 mixed rows awaiting upstream IIA un-collapsing, `matchlib.label_key()` fixed in #711).


## fix-cliopatria-slivers-143

**Date:** 2026-12-25
**Kind:** fix
**Sources:** [cshapes-2.0](sources/cshapes-2.0.md), [gadm-4.1](sources/gadm-4.1.md), [cliopatria-v0.1.3](sources/cliopatria-v0.1.3.md)
**Polities:** `MMR-1885-2025`, `NPL-1816-2025`, `NLD-1830-2025`, `OMN-1856-2025`, and direct constructed dependents `MMR-LWR-1885-1890`, `BURIC-1934-1954`, `HIM4-1913-2025`.

Audited all remaining Class A substantial overlaps (24 pairs in `DECIDED_OVERLAPS`, all wired in `polity_containment.csv`: 3 Class 1 disputed/occupation, 21 Class 2 gross nesting), Class B large slivers (4 pairs, 15,166.2 km²), and Class C tail slivers (178 pairs, 5,158.3 km² in 2015) on `91448e13` (issue #143). Found that all four Class B large slivers and six of the top seven cross-source tail slivers (17,746.6 km² = 87.3% of all modern sliver overlap) came from the only four modern (`end_year == 2025`) polities still bound to coarse 53-to-185-vertex Cliopatria post-1886 snapshots (`MMR`, `NPL`, `NLD`, `OMN`) while all 39 other pre-1886-to-2025 continental sovereign states and every neighbor used CShapes 2.0. Rebound all four to CShapes 2.0 (`gwcodes 775, 790, 210, 698`) and aligned their three constructed dependents via `scripts/apply_cliopatria_slivers_143.py` with 0/1,525 unintended WKB SHA256 drift. Cleared `LARGE_SLIVERS` (4 -> 0), tightened `--max-sliver` (2,000 -> 500 km²; worst remaining sliver `ESH/MRT` at 261.7 km²), and cut total 2015 sliver overlap 20,324.5 -> 2,621.5 km² (-87.1%). Remaining 2015 tail decomposes into 2,284.3 km² (172 pairs, incl. 3 `ITA-1947` constructed-CShapes borders) of independent 0.01-degree simplification slivers across raw-disjoint CShapes 2.0 borders (0.000 km² raw) and 337.3 km² (6 pairs) of cross-source boundaries (`ESH/MRT`, `JOR/PSE`, `AND`, `LIE`).

## fishstat-pre1961-aliases

**Date:** 2026-12-25
**Kind:** ingest
**Sources:** [fishstat-production-2026-1](sources/fishstat-production-2026-1.md)
**Polities:** Alias-only update (`0/1,532` polities or geometries modified); routes 16 `fishstat`-scoped aliases to `COD-1910-1960`, `MLI-1944-1960`, `TAN-1922-1964`, `MRT-1944-1960`, `SUD-1934-1956`, `NRH-1911-1953`, `FTO-1920-1960`, `LAO-1893-1954`, `MWI-1891-1953`, `ANT-1816-1961`, `SUR-1886-1954`, `LBY-1949-1951`, `CAR-1945-1978`, `PLW-1914-1953`, `MNP-1899-1986`, and `SWA-1912-1958`.

Audited all 23 pre-independence FAO FishStat Global Production (`GlobalProduction_2026.1.0.zip`, 1950 to 1960, 4.62 Mt live weight, `eduaguilera/whep#1577`) reporting series under WP-P1 through WP-P8 using `Global_production_quantity.csv`, `CL_FI_COUNTRY_GROUPS.csv`, `NOTES_CAPTURE_COUNTRY_En.html`, and `NOTES_AQUACULTURE_COUNTRY_En.html`. Added 16 verified 1-to-1 single-territory `fishstat` aliases (resolving 2.50 Mt of 1950 to 1960 primary-9 catch, lifting coverage from 98.52% to 99.32%, plus 23.0 kt in 1961 to 1985 for `CAR-1945-1978` and `MNP-1899-1986`) and pinned 28 offline matcher probes in `scripts/crosscheck_matchers.py`. Explicitly left 7 Class B / non-territorial series unaliased (`Malaysia`, `Morocco`, `Cameroon`, `Somalia`, `Ethiopia PDR [former]`, `British Indian Ocean Territory [former]`, and `Other NEI`; 2.13 Mt in 1950 to 1960) pending maintainer science decisions rather than misattributing multi-territory aggregates or residuals.

## whep-normalize-batch5-706

**Date:** 2026-12-25
**Kind:** ingest
**Sources:** [wikipedia-whep-normalize-2026-12-25-batch5](sources/wikipedia-whep-normalize-2026-12-25-batch5.md), [whep-normalize](sources/whep-normalize.md)
**Polities:** 5 new polities (`KIA-1898-1922`, `TIJ-1901-1943`, `KGW-1898-1945`, `CHN-JEH-1945-1955`, `CHN-SIK-1939-1955`).

Re-verified all five §3 database defects from issue #706 on `upstream/main` (`8b0e3247`): `NNI-1904-1914`/`SNI-1906-1914` exclusive `end_year = 1914` (fixed in #751), `JPN-1895-1945` Karafuto intersection = 32,098.77 km² = 100.00% of `KAR-1905-1945` and `iia singapore -> STS-1826-1946` (fixed in #761), `matchlib.label_key()` parenthetical qualifiers (fixed in #711), and `iia malaysia` 60/116 item-routed with 56 mixed rows awaiting upstream IIA un-collapsing. Resolved Batch 5 of `whep-normalize` territorial pairs via idempotent runner `scripts/apply_whep_normalize_batch5_706.py`, adding 5 new `constructed` recipes in `scripts/sources/constructed/build.py` backed by two reproducibly fetched CC0 historical vector datasets (`scripts/sources/openhistoricalmap/fetch.sh` and SHA256-pinned `scripts/sources/roc-provinces-1947/fetch.sh`) and 5 `whep-normalize`-scoped aliases. Resolves 5 of the 9 remaining Table 1 territorial labels / 16 `(year, label)` pairs (leaving only 3 blocked/science-decision territorial labels + 10 confirmed slips in Table 1, and 0 territorial labels in Tables 2–3), with 0 Layer-B routing changes and 0/1,532 untouched WKB SHA256 drift. Pinned 10 cross-source vintage straddle pairs (`CHN-JEH` / `CHN-SIK` vs modern post-1955 GADM proxies) in `scripts/validate_containment_sibling_overlaps.py`.

## fix-microstate-and-pre1990-slivers-143

**Date:** 2026-12-25
**Kind:** fix
**Sources:** [eurostat-gisco-countries](sources/eurostat-gisco-countries.md), [cshapes-2.0](sources/cshapes-2.0.md)
**Polities:** `AND-1800-2025`, carved microstate neighbors (`FRA-1919-2025`, `FRA-1871-1919`, `ESP-1800-2025`, `CHE-1800-2025`, `AUT-1919-2025`, `AUT-1918-1919`, `AUH-1908-1918`), 9 post-1886 `cshapes-europe -> cshapes-2.0` rebindings (`DEU-1871-1919`, `ROU-1859-1913`, `BGR-1885-1913`, `GRC-1881-1913`, `MNE-1878-1913`, `DNK-1864-1920`, `SNW-1814-1905`, `SER-1913-1918`, `SER-1918-1945`), `SWE-1814-1905`, `FID-1887-1954`, and `BURIC-1934-1954`.

Audited all remaining cross-source microstate and historical (1850–1985) + modern (1990–2020) border slivers on `050c1146` (issue #143). Rebound `AND-1800-2025` from coarse 13-vertex `cshapes-europe/232` (498.17 km², +6.53% vs official 467.63 km²; 68.42 km² subnational overlap) to `eurostat-gisco-countries/AND` (466.12 km² raw / 460.75 km² shipped, -0.32% / -1.47%; subnational overlap 21.45 km²), carved always-foreign `AND` and `LIE` out of their seven CShapes 2.0 neighbors (eliminating all four remaining modern non-disputed cross-source slivers `AND/FRA`, `AND/ESP`, `CHE/LIE`, `AUT/LIE` from 22.8 km² to <= 0.0004 km², pinned in `RESOLVED_TOPOLOGY_MAX_KM2`), rebound 9 post-1886 `cshapes-europe` rows and `SWE-1814-1905` onto `cshapes-2.0` (IoU 0.968–0.994, cutting cross-source neighbor slivers by ~4,925 km² / -95.7%), and rebuilt `FID-1887-1954` (+ `BURIC-1934-1954`) as the CShapes 2.0 union `KHM ∪ LAO ∪ VNM @1920` (735,850 km² vs IIA 1933/38 740,400 km², -0.61%; slashing 1950 global slivers 11,715.3 -> 4,743.5 km², -59.5%). Verified 0/1,517 unintended WKB SHA256 drift via `scripts/apply_microstate_slivers_143.py`. Left Class 1 disputed borders (`ESH/MAR`, `IDN/TLS`, `ISR/PSE`, `ESH/MRT`, `JOR/PSE`) and historical science decisions (`AUH-1866-1908`, `MOR-1800..1911`, `TIB-1913-1950`, `F248-1920-1947`, `MAN-1932-1945`, `FEZ-1943-1951`) untouched.


## register-saco-diga-polity-sources-2026-12-27

**Date:** 2026-12-27
**Kind:** ingest
**Sources:** [hertslet-africa-1896-v1](sources/hertslet-africa-1896-v1.md), [hertslet-africa-1896-v3](sources/hertslet-africa-1896-v3.md), [aitchison-1929-treaties-vol-xiv](sources/aitchison-1929-treaties-vol-xiv.md), [china-nepal-1961-treaty](sources/china-nepal-1961-treaty.md), [us-state-ibs050-1965](sources/us-state-ibs050-1965.md), [shrestha-2013-nepal-shifting-borders](sources/shrestha-2013-nepal-shifting-borders.md), [fig-publication59](sources/fig-publication59.md)
**Polities:** none (source-record registration only; no polity rows, polygons, aliases, or published `data/final/` tables modified).

Registered seven verified primary and reference boundary sources archived in `dig-a` (`saco:agents/dig-a-online/blobs/`) and `saco:research-sources/polities/` into `wiki/sources/` (`55 -> 62` ingested sources in `wiki/index.md`): Sir Edward Hertslet's *The Map of Africa by Treaty* (2nd rev. ed., 1896, Vols. I and III), C. U. Aitchison's *Treaties, Engagements and Sanads* Vol. XIV (1929), the 5 October 1961 China–Nepal Boundary Treaty, U.S. Department of State International Boundary Study No. 50 (30 May 1965), Buddhi N. Shrestha (2013, *Eurasia Border Review* 4(2), 57–74), and FIG Publication No. 59 (*International Boundary Making*, ed. Haim Srebro, 2013). Every bibliographic field, page range, copyright status, remote URL, byte size, and SHA-256 hash was verified directly from the inspected PDFs; copyrighted works (`shrestha-2013-nepal-shifting-borders`, `fig-publication59`) are summarized strictly by paraphrase with printed page citations.


## register-historical-boundary-sources-batch2-2026-12-27

**Date:** 2026-12-27
**Kind:** ingest
**Sources:** [hertslet-europe-1875-1891](sources/hertslet-europe-1875-1891.md), [hertslet-africa-1896-v2](sources/hertslet-africa-1896-v2.md), [lnts-1920-1946](sources/lnts-1920-1946.md), [unts-1946](sources/unts-1946.md), [us-state-ibs074-1967](sources/us-state-ibs074-1967.md), [us-state-ibs064-1978](sources/us-state-ibs064-1978.md), [us-state-ibs092-1974](sources/us-state-ibs092-1974.md), [us-state-ibs065-1966](sources/us-state-ibs065-1966.md), [cow-territorial-change-v6](sources/cow-territorial-change-v6.md), [cshapes-europe](sources/cshapes-europe.md), [chgis-v6](sources/chgis-v6.md), [newberry-ahcb](sources/newberry-ahcb.md)
**Polities:** none (source-record registration only; no polity rows, polygons, aliases, or published `data/final/` tables modified; `cshapes-europe` cleared from `scripts/validate_declared_sources_baseline.txt`).

Registered a second batch of twelve verified public historical boundary, treaty, and historical GIS reference sources into `wiki/sources/` (`62 -> 74` ingested sources in `wiki/index.md`): Sir Edward Hertslet's *The Map of Europe by Treaty* (Vols. I–IV, 1875–1891) and *The Map of Africa by Treaty* Vol. II (2nd rev. ed., 1896, completing the three-volume set alongside Vols. I and III), the League of Nations Treaty Series (LNTS, 1920–1946, Vols. 1–205), the United Nations Treaty Series (UNTS, 1946–present), four U.S. Department of State *International Boundary Study* reports inspected directly from FSU Law PDFs (IBS No. 74 Finland–U.S.S.R. 1967, IBS No. 64 rev. China–U.S.S.R. 1978, IBS No. 92 rev. Cameroon–Nigeria 1974, and IBS No. 65 Chile–Peru 1966), the Correlates of War Territorial Change Dataset v6 (1816–2018), CShapes-Europe (Cederman et al. 2025 / ETH Zürich ICR, retiring the `cshapes-europe` entry from `scripts/validate_declared_sources_baseline.txt`), Harvard/Fudan CHGIS Version 6 (2016), and the Newberry Library *Atlas of Historical County Boundaries* (AHCB, 1783–2000). Every bibliographic field, document range, SHA-256 hash, and remote URL (23/23 endpoints) was verified live.


## register-historical-boundary-sources-batch3-2026-12-27

**Date:** 2026-12-27
**Kind:** ingest
**Sources:** [us-state-ibs018-1962](sources/us-state-ibs018-1962.md), [us-state-ibs102-1970](sources/us-state-ibs102-1970.md), [us-state-ibs126-1972](sources/us-state-ibs126-1972.md), [us-state-ibs152-1975](sources/us-state-ibs152-1975.md), [us-state-ibs153-1975](sources/us-state-ibs153-1975.md), [us-state-ibs100-1970](sources/us-state-ibs100-1970.md), [us-state-ibs163-1978](sources/us-state-ibs163-1978.md), [us-state-ibs164-1978](sources/us-state-ibs164-1978.md), [us-state-ibs006-1961](sources/us-state-ibs006-1961.md), [us-state-ibs040-1966](sources/us-state-ibs040-1966.md), [us-state-ibs080-1968](sources/us-state-ibs080-1968.md), [aitchison-1933-treaties-vol-xiii](sources/aitchison-1933-treaties-vol-xiii.md), [us-state-ibs101-1970](sources/us-state-ibs101-1970.md), [us-state-ibs165-1978](sources/us-state-ibs165-1978.md), [us-state-ibs172-1980](sources/us-state-ibs172-1980.md)
**Polities:** none (source-record registration only; no polity rows, polygons, aliases, or published `data/final/` tables modified).

Registered a third batch of fifteen verified pre-1961 historical boundary and treaty reference sources spanning Africa, the Middle East, Asia, and Latin America into `wiki/sources/` (`74 -> 89` ingested sources in `wiki/index.md`): fourteen U.S. Department of State *International Boundary Study* reports inspected directly from FSU Law PDFs — Africa: IBS No. 18 Sudan–Egypt (1962), IBS No. 102 Cameroon–Chad (1970), IBS No. 126 Ghana–Togo (1972), IBS No. 152 Ethiopia–Kenya (1975), and IBS No. 153 Ethiopia–Somalia (1975; noting FSU wrapper cover date discrepancy); Middle East: IBS No. 100 Iraq–Syria (1970), IBS No. 163 Syria–Turkey / Hatay (1978), and IBS No. 164 Iran–Iraq (1978); Asia: IBS No. 6 Afghanistan–Iran (1961), IBS No. 40 rev. Cambodia–Thailand (1966), and IBS No. 80 Burma–India (1968); Latin America: IBS No. 101 Argentina–Chile Palena–California (1970), IBS No. 165 Bolivia–Paraguay / Gran Chaco (1978), and IBS No. 172 Ecuador–Peru / Rio Protocol (1980) — plus C. U. Aitchison's *Treaties, Engagements and Sanads*, 5th ed., Vol. XIII: Persia and Afghanistan (Calcutta, 1933; Internet Archive `in.ernet.dli.2015.206818`), supplying primary English texts for the 1893 Durand Line Agreements, 1879 Gandamak, 1895 Pamir, 1919/1921 Anglo-Afghan, and 1813–1913 Persian frontier treaties. Every PDF cover/title page, date, page count, byte size, SHA-256 hash, and remote URL (16/16 unique external URLs) was verified live.



## register-historical-boundary-sources-batch4-2026-12-28

**Date:** 2026-12-28
**Kind:** ingest
**Sources:** [us-state-ibs043-1964](sources/us-state-ibs043-1964.md), [us-state-ibs047-1965](sources/us-state-ibs047-1965.md), [us-state-ibs056-1965](sources/us-state-ibs056-1965.md), [us-state-ibs058-1966](sources/us-state-ibs058-1966.md), [us-state-ibs020-1962](sources/us-state-ibs020-1962.md), [us-state-ibs026-1983](sources/us-state-ibs026-1983.md), [us-state-ibs042-1964](sources/us-state-ibs042-1964.md), [us-state-ibs173-1984](sources/us-state-ibs173-1984.md), [us-state-ibs039-1964](sources/us-state-ibs039-1964.md), [us-state-ibs093-1969](sources/us-state-ibs093-1969.md), [us-state-ibs104-1970](sources/us-state-ibs104-1970.md), [us-state-ibs119-1972](sources/us-state-ibs119-1972.md), [us-state-ibs067-1966](sources/us-state-ibs067-1966.md), [us-state-ibs162-1977](sources/us-state-ibs162-1977.md), [us-state-ibs166-1979](sources/us-state-ibs166-1979.md)
**Polities:** none (source-record registration only; no polity rows, polygons, aliases, or published `data/final/` tables modified).

Registered a fourth batch of fifteen verified pre-1961 U.S. Department of State *International Boundary Study* reports from the FSU College of Law Digital Collections into `wiki/sources/` (`89 -> 104` ingested sources in `wiki/index.md`): Europe (4) — IBS No. 43 Romania–U.S.S.R. (1964; Bessarabia, Northern Bukovina, Hertza), IBS No. 47 Hungary–Romania (1965; Trianon, Second Vienna Award, Paris 1947, with scanned map plate `51296 3-65`), IBS No. 56 Bulgaria–Greece (1965; Balkan Wars 1913, Neuilly 1919 / Western Thrace), and IBS No. 58 rev. Austria–Italy (1966; Vienna 1866, Saint-Germain 1919 / South Tyrol); Asia (4) — IBS No. 20 Laos–Thailand (1962; 1893–1946 Franco-Siamese treaties), IBS No. 26 rev. Afghanistan–U.S.S.R. (1983; 1873 Oxus, 1885–1888 Panjdeh, 1895 Pamir/Wakhan coordinates, 1946/1958/1981 treaties), IBS No. 42 Burma–China (1964; 1886–1941 colonial conventions and verbatim 1960 Treaty), and IBS No. 173 China–Mongolia (1984; 1911–1964 Outer Mongolia, Nomonhan, Baytik, Dariganga); Africa (4) — IBS No. 39 Mozambique–Tanzania (1964; 1886 Declaration, 1894/1919 Kionga Triangle, 1936–1937 Ruvuma notes), IBS No. 93 Niger–Nigeria (1969; 1890–1910 Anglo-French conventions and 148-beacon table), IBS No. 104 Sudan–Uganda (1970; Lado Enclave 1894/1910, 1914 West Nile/Nimule exchange, 1926 Rudolf/Tereteinia transfers), and IBS No. 119 Angola–Zambia (1972; 1891 treaty, 1905 King of Italy Barotseland Award, 1915/1964 demarcations); Latin America (3) — IBS No. 67 Bolivia–Chile (1966; 1866–1874 `24° S` treaties, 1879–1884 War of the Pacific, 1904/1907 settlement), IBS No. 162 Argentina–Bolivia (1977; Tarija, Puna de Atacama 1889/1891, 1925 treaty, 1941 Pilcomayo protocol), and IBS No. 166 Argentina–Paraguay (1979; Triple Alliance, 1876 treaty, 1878 President Hayes Award, 1939/1945 Pilcomayo treaties). Every PDF cover/title page, date, page count, byte size, SHA-256 hash, and remote URL (16/16 unique external URLs) was verified live.


## register-historical-boundary-sources-batch5-2026-12-28

**Date:** 2026-12-28
**Kind:** ingest
**Sources:** [us-state-ibs053-1965](sources/us-state-ibs053-1965.md), [us-state-ibs066-1966](sources/us-state-ibs066-1966.md), [us-state-ibs113-1971](sources/us-state-ibs113-1971.md), [us-state-ibs130-1972](sources/us-state-ibs130-1972.md), [us-state-ibs010-1961](sources/us-state-ibs010-1961.md), [us-state-ibs061-1966](sources/us-state-ibs061-1966.md), [us-state-ibs071-1966](sources/us-state-ibs071-1966.md), [us-state-ibs144-1974](sources/us-state-ibs144-1974.md), [us-state-ibs038-1964](sources/us-state-ibs038-1964.md), [us-state-ibs086-1968](sources/us-state-ibs086-1968.md), [us-state-ibs028-1964](sources/us-state-ibs028-1964.md), [us-state-ibs029-1964](sources/us-state-ibs029-1964.md), [us-state-ibs111-1971](sources/us-state-ibs111-1971.md), [us-state-ibs159-1976](sources/us-state-ibs159-1976.md), [us-state-ibs170-1979](sources/us-state-ibs170-1979.md), [us-state-ibs174-1985](sources/us-state-ibs174-1985.md)
**Polities:** none (source-record registration only; no polity rows, polygons, aliases, or published `data/final/` tables modified).

Registered a fifth batch of sixteen verified pre-1961 U.S. Department of State *International Boundary Study* reports from the FSU College of Law Digital Collections into `wiki/sources/` (`104 -> 120` ingested sources in `wiki/index.md`): Europe (4) — IBS No. 53 Bulgaria–Romania (1965; 1878 Berlin, 1913 Bucharest, 1919 Neuilly, 1940 Craiova Southern Dobruja protocol, 1947 Paris), IBS No. 66 Czechoslovakia–Hungary (1966; 1920 Trianon, 1938 First Vienna Award, 1945 Ruthenia cession, 1947 Paris Bratislava bridgehead), IBS No. 113 Albania–Greece (1971; 1913 London, 1921 Conference of Ambassadors, verbatim 1925 Florence Protocol, 1926 Paris Final Act), and IBS No. 130 Bulgaria–Yugoslavia (1972; 1878 San Stefano/Berlin, 1913 Bucharest, verbatim 1919 Neuilly Art. 27(1) Western Outlands/Strumica cessions, 1947 Paris); Africa (4) — IBS No. 10 Libya–Sudan (1961; 1899/1919 lines, 20 July 1934 Sarra Triangle transfer, unratified 1935 line), IBS No. 61 Libya–Egypt (1966; 1841 firman, 1912 Ouchy, 1919 Milner–Scialoja, 6 December 1925 Jaghbub Accord, 1926/1938 demarcation), IBS No. 71 Kenya–Tanzania (1966; 1886/1890 Heligoland–Zanzibar, 1893 Ras Jimbo, 1900 Jassin/Umba, 1906 64-pillar coordinate schedule), and IBS No. 144 Angola–DRC/Zaire (1974; 1885 Berlin, 1891 Brussels/Lisbon Lunda, 1894 declaration, 1913/1923 protocols, 22 July 1927 São Paulo de Loanda Matadi–Dilolo exchange); Asia (2) — IBS No. 38 China–Vietnam (1964; 1885 Tientsin, verbatim 1887 and 1895 Sino-French Conventions covering Tonkin and China–Laos; noting FSU cover date 1978 discrepancy) and IBS No. 86 India–Pakistan Rann of Kutch Sector (1968; 1913–1914 Sir Creek compromise, 1923–1924 demarcation, 1947 Independence Act, 1968 Tribunal Award; noting FSU inner title 1998 typo); Middle East (3) — IBS No. 28 Iran–Turkey (1964; 1639 Zuhab, 1847 Erzurum, 1878/1880 Qotur, 1913 Constantinople, 1932 Teheran Little Ararat/Qotur/Bajirge exchanges), IBS No. 29 Turkey–U.S.S.R. (1964; 1829 Adrianople, 1878 Berlin, 1918 Brest-Litovsk, 1920 Aleksandropol, 1921 Moscow and Kars Treaties), and IBS No. 111 Iraq–Saudi Arabia (1971; verbatim 5 May 1922 Muhammarah and 2 December 1922 Uqayr Neutral Zone texts); Latin America (3) — IBS No. 159 Guatemala–Mexico (1976; verbatim 27 September 1882 Chiapas/Soconusco treaty, 1895 Río Salinas convention, vertex coordinates), IBS No. 170 Brazil–Uruguay (1979; 1851 Limits, 30 October 1909 Lagoa Mirim/Jaguarão treaty, Rincón de Artigas and Isla Brasilera disputes), and IBS No. 174 Brazil–Colombia (1985; 1851/1859 antecedents, 1891 Spanish Award, 1907 Bogotá, 1922 Colombia–Peru, 1928 Rio de Janeiro, 1930–1937 demarcation). Every PDF cover/title page, date, page count, byte size, SHA-256 hash, and remote URL (17/17 unique external URLs) was verified live.


## register-historical-boundary-sources-batch6-2026-12-28

**Date:** 2026-12-28
**Kind:** ingest
**Sources:** [us-state-ibs004-1961](sources/us-state-ibs004-1961.md), [us-state-ibs041-1964](sources/us-state-ibs041-1964.md), [us-state-ibs077-1967](sources/us-state-ibs077-1967.md), [us-state-ibs081-1968](sources/us-state-ibs081-1968.md), [us-state-ibs001-1961](sources/us-state-ibs001-1961.md), [us-state-ibs112-1971](sources/us-state-ibs112-1971.md), [us-state-ibs125-1972](sources/us-state-ibs125-1972.md), [us-state-ibs138-1973](sources/us-state-ibs138-1973.md), [us-state-ibs085-1968](sources/us-state-ibs085-1968.md), [us-state-ibs155-1976](sources/us-state-ibs155-1976.md), [us-state-ibs025-1978](sources/us-state-ibs025-1978.md), [us-state-ibs094-1969](sources/us-state-ibs094-1969.md), [us-state-ibs098-1970](sources/us-state-ibs098-1970.md), [us-state-ibs068-1975](sources/us-state-ibs068-1975.md), [us-state-ibs168-1979](sources/us-state-ibs168-1979.md), [us-state-ibs175-1985](sources/us-state-ibs175-1985.md)
**Polities:** none (source-record registration only; no polity rows, polygons, aliases, or published `data/final/` tables modified).

Registered a sixth batch of sixteen verified pre-1961 U.S. Department of State *International Boundary Study* reports from the FSU College of Law Digital Collections into `wiki/sources/` (`120 -> 136` ingested sources in `wiki/index.md`): Europe (4) — IBS No. 4 France–Italy (1961; 1860/1861 Treaty of Turin Savoy & Nice, 1947 Italian Peace Treaty 267.7 sq mi Alpine transfers including Tenda–Briga & Mont Cenis, 1948 adjustment), IBS No. 41 Greece–Turkey (1964; 1913 London/Constantinople, 1920 Sèvres, 1922 Mudania, 1923 Lausanne Maritsa & Karaağaç bridgehead, Aegean islands/1947 Dodecanese note, 1926 Protocol; noting corrupted FSU TOC from IBS No. 40), IBS No. 77 Czechoslovakia–U.S.S.R. (1967; 1919–1939 Ruthenia, 29 June 1945 Moscow Agreement ceding Ruthenia and ~150 sq km Chop sector, 1946 Lekart decision; noting Danube/Tisza slip), and IBS No. 81 Denmark–Germany (1968; 1864 Vienna, 1866 Prague, 1919 Versailles, 1920 Schleswig plebiscite & Paris Slesvig Treaty, verbatim 3 September 1921 Demarcation Protocol, 1965 North Sea shelf); Africa (4) — IBS No. 1 Algeria–Libya (1961; 1910 Franco–Ottoman Markers 220–233, 1911 Caillaux & 1923 Fort Saint corridor, 1919 Franco–Italian Arrangement, 1955 Treaty, verbatim 1956 Ghudamis–Ghat Points A–T), IBS No. 112 Malawi–Mozambique (1971; 1891 Anglo–Portuguese Treaty, 1911 Ruo/Shire islands, 1920 Malosa–Lake Nyasa, 18 November 1954 Lake Nyasa median-line & Angonia/Nsanje exchange, 1956 Commission Report & beacon coordinate tables), IBS No. 125 South Africa–Namibia (1972; 1890 Heligoland–Zanzibar Orange River north bank & 20th meridian, 1878/1884 Walvis Bay enclave, 23 May 1911 Prida Arbitration Award; noting 1833 typo for 1883), and IBS No. 138 Côte d'Ivoire–Ghana (1973; 1889–1898 Anglo–French conventions, verbatim 1893 dual-bank lagoon regime, verbatim 11–15 May 1905 52-clause delimitation & 70-item beacon schedule); Asia (2) — IBS No. 85 China–Pakistan (1968; 14 March 1899 MacDonald Line note, verbatim 2 March 1963 Peking Provisional Boundary Agreement Arts. II–III, 1965 Rawalpindi Protocol) and IBS No. 155 Cambodia–Vietnam (1976; 1862–1893 treaties and 13 verbatim translated 1870–1942 conventions and Governor-General decrees including 1873 124-pillar line, 1904 Darlac/Stung Treng transfers, and 31 January 1939 Brévié Line); Middle East (3) — IBS No. 25 rev. Iran–U.S.S.R. (1978; 1813 Gulistan, 1828 Turkmanchai, 1869/1881/1893 Transcaspian treaties, 1921 Moscow, 1954/1957 settlement, 1970 Araks dams; noting FSU index 1963 date), IBS No. 94 Jordan–Syria (1969; 1916 Sykes–Picot, 1920 San Remo & Mandate Convention, verbatim 31 October 1931 Paris Protocol; noting FSU index 12/03/69 discrepancy), and IBS No. 98 Iraq–Jordan (1970; 1920/1922/1928/1931 tripoints, verbatim 1932 Exchange of Letters; noting `Iran - Najd` typo); Latin America (3) — IBS No. 68 rev. Argentina–Uruguay (1975; 1828 Convention, verbatim 7 April 1961 Uruguay River Treaty & Isla Brasilera reservation, verbatim 19 November 1973 Río de la Plata Treaty Arts. 41/44–46/63 including Isla Martín García), IBS No. 168 Argentina–Brazil (1979; 1857, verbatim 5 February 1895 President Cleveland Misiones Award, 1898 Treaty, 1910 Declaratory Articles with island lists & divide coordinates, 1927 Isla Brasilera Convention; noting 1898 Art. II east–west inversion), and IBS No. 175 Brazil–Venezuela (1985; 1777 San Ildefonso, verbatim 1859 Caracas Treaty Art. 2 paras. 2–3, 1891 Spanish Award, 1905/1912/1928 protocols, 1939–1970s demarcation). Every PDF cover/title page, date, page count, byte size, SHA-256 hash, and remote URL (17/17 unique external URLs) was verified live.


## register-historical-boundary-sources-batch7-2026-12-28

**Date:** 2026-12-28
**Kind:** ingest
**Sources:** [us-state-ibs007-1961](sources/us-state-ibs007-1961.md), [us-state-ibs024-1978](sources/us-state-ibs024-1978.md), [us-state-ibs049-1965](sources/us-state-ibs049-1965.md), [us-state-ibs003-1978](sources/us-state-ibs003-1978.md), [us-state-ibs015-1962](sources/us-state-ibs015-1962.md), [us-state-ibs118-1971](sources/us-state-ibs118-1971.md), [us-state-ibs134-1973](sources/us-state-ibs134-1973.md), [us-state-ibs045-1965](sources/us-state-ibs045-1965.md), [us-state-ibs057-1965](sources/us-state-ibs057-1965.md), [us-state-ibs089-1969](sources/us-state-ibs089-1969.md), [us-state-ibs027-1964](sources/us-state-ibs027-1964.md), [us-state-ibs046-1965](sources/us-state-ibs046-1965.md), [us-state-ibs103-1970](sources/us-state-ibs103-1970.md), [us-state-ibs005-1961](sources/us-state-ibs005-1961.md), [us-state-ibs021-1963](sources/us-state-ibs021-1963.md), [us-state-ibs062-1966](sources/us-state-ibs062-1966.md)
**Polities:** none (source-record registration only; no polity rows, polygons, aliases, or published `data/final/` tables modified).

Registered a seventh batch of sixteen verified pre-1961 U.S. Department of State *International Boundary Study* reports from the FSU College of Law Digital Collections into `wiki/sources/` (`136 -> 152` ingested sources in `wiki/index.md`): Europe (3) — IBS No. 7 Belgium–Germany (1961; 1815 Vienna / 1816 Aachen / 1839 London, 1919 Versailles 1,036 sq km Eupen–Malmedy & Moresnet cession, 1922 Aachen Demarcation Report, 1935 rail exchange, 1940–1945 re-annexation, 1949 provisional Allied transfers, verbatim Art. 1 of 24 September 1956 Brussels Rectification Treaty effective 10 September 1958), IBS No. 24 rev. Norway–U.S.S.R. (1978; 1809 Fredrikshamn, 1826 St. Petersburg Convention & 3.6 sq km Boris Gleb enclave, 1896 redemarcation, 1905 dissolution, 1920 Dorpat & 1924 Petsamo conventions, 1944 Moscow Armistice & 1947 Paris Peace Treaty, 1947/1949 Soviet–Norwegian thalweg demarcation, 1957–1970 Pasvik hydropower protocols; noting FSU index 1963 first-edition date), and IBS No. 49 Bulgaria–Turkey (1965; 1878 San Stefano/Berlin, 1913 London Enos–Midia & verbatim Art. I of 29 September 1913 Constantinople, 1915 Sofia Uskudar/Tunca–Maritsa cession, 1919 Neuilly, 1921 Commission, 1923 Lausanne / 1926 Maritsa tripoint, 1947 Paris; noting 10.8 mi / 15.75 km unit mismatch); Africa (4) — IBS No. 3 rev. Chad–Libya (1978; 1898/1899 & 1919 Anglo–French agreements fixing 19°30' N / 24° E, 1902 Franco–Italian notes, 1912 Ouchy, 1931 Tibesti transfer, 1934 Sarra Triangle transfer, unratified 1935 Franco–Italian proposal, 1955 Franco–Libyan Treaty), IBS No. 15 Chad–Sudan (1962; 1898/1899/1919 Wadai–Darfur agreements, 1921–1923 Commission survey, verbatim Sections II(e)–VIII of January 1924 Protocol, 1960–1962 Mare de Tizi CAR tripoint; noting 24 vs 21 Jan 1924 discrepancy), IBS No. 118 Mozambique–Zimbabwe / Southern Rhodesia (1971; verbatim Art. II of 11 June 1891 Anglo–Portuguese Treaty, verbatim 30 January 1897 Vigliani Florence Arbitral Award for Manica, verbatim 1911 Zambezi–Mazoe & 1912 Barue schedules, and 29 October 1940 Honde–Sabi Beacons 1–107 & Limpopo–Sabi Pafuri/Beacons 1–34 coordinates), and IBS No. 134 Kenya–Somalia (1973; 1891 Giuba protocol, verbatim Art. 1 of 15 July 1924 Jubaland Treaty transferring ~36,000 sq mi in 1925, verbatim 1927 Commission Agreement, and verbatim 22 November 1933 Exchange of Notes across Sections 1–5 and Primary Beacons 1–29); Asia (3) — IBS No. 45 Indonesia–Malaysia (1965; Borneo 1824 London, Brooke Sarawak 1842–1905 & North Borneo 1877–1885 origins, 1891 London, 1913/1915 Sabah–Kalimantan, and 1928 Hague Api–Raja treaties; noting Cmd. 6375 / 2671 citation slips), IBS No. 57 Malaysia–Thailand (1965; 1869 Province Wellesley, verbatim Annex 1 of 10 March 1909 Bangkok Treaty transferring Kedah, Perlis, Kelantan, and Terengganu plus Langkawi/Terutau island split, 1925 London confirmation), and IBS No. 89 Afghanistan–China (1969; late-19th-century Wakhan Corridor buffer, full verbatim Arts. 1–5 of 22 November 1963 Peking Boundary Agreement, 1965 Kabul Demarcation Protocol, and southern tripoint offset vs China–Pakistan); Middle East (3) — IBS No. 27 Iraq–Turkey (1964; 1879 Mosul vilayet, 1920 Sèvres, 1923 Lausanne, 1924 Brussels Line, 1925 League Commission & PCIJ Mosul award, 5 June 1926 Treaty of Angora & 1927 demarcation), IBS No. 46 Israel–Egypt Armistice Line (1965; verbatim Art. I of 1 October 1906 Rafah–Taba Turco–Egyptian Agreement, Mandate frontier, verbatim 24 February 1949 Rhodes General Armistice Agreement Arts. V/VI/VIII for Gaza Strip & Al 'Awja DMZ, and verbatim 22 February 1950 Modus Vivendi Zones A–C; noting Jan 28 vs Feb 28 1922 slip), and IBS No. 103 Kuwait–Saudi Arabia (1970; 1899 exclusive agreement, unratified 1913 red semi-circle, verbatim 2 December 1922 Uqair Convention & ~2,500 sq mi Neutral Zone, 1965 Partition Agreement, and verbatim 18 December 1969 Supplementary Agreement with 50 surveyed points G/D-1–D-48/H; noting East Latitude header and D-21/D-43 defects); Latin America (3) — IBS No. 5 Dominican Republic–Haiti (1961; 1697 Ryswick, 1777 treaty, verbatim 1929 Santo Domingo Treaty Arts. 1 & 16, verbatim 1935 five-sector Agreement, verbatim 1936 Port-au-Prince Protocol Revision, 224 vs 171 mi scale comparison), IBS No. 21 Guyana–Venezuela (1963; 1814 London, 1840 Schomburgk Line, 1897 Arbitration Treaty, verbatim 3 October 1899 Paris Arbitral Award, 1900–1905 Mixed Commission & 1931/1932 Mt. Roraima tripoint with Annex 1 table of 27 coordinates), and IBS No. 62 Colombia–Panama (1966; 1718/1739 New Granada, 1855 Law Art. 7, 1903 secession, verbatim 1914 Bogotá Treaty boundary clause, 1924 Boundary Treaty, and verbatim 17 June 1938 Exchange of Notes listing all 14 demarcated marks Cabo Tiburón to Punto Equidistante; noting 1853 vs 1858 Granadine Confederation slip). Every PDF cover/title page, date, page count, byte size, SHA-256 hash, and remote URL (17/17 unique external URLs) was verified live.


## register-historical-boundary-sources-batch8-2026-12-28

**Date:** 2026-12-28
**Kind:** ingest
**Sources:** [us-state-ibs031-1964](sources/us-state-ibs031-1964.md), [us-state-ibs076-1967](sources/us-state-ibs076-1967.md), [us-state-ibs079-1968](sources/us-state-ibs079-1968.md), [us-state-ibs051-1965](sources/us-state-ibs051-1965.md), [us-state-ibs108-1970](sources/us-state-ibs108-1970.md), [us-state-ibs133-1973](sources/us-state-ibs133-1973.md), [us-state-ibs151-1975](sources/us-state-ibs151-1975.md), [us-state-ibs034-1964](sources/us-state-ibs034-1964.md), [us-state-ibs035-1966](sources/us-state-ibs035-1966.md), [us-state-ibs063-1966](sources/us-state-ibs063-1966.md), [us-state-ibs060-1965](sources/us-state-ibs060-1965.md), [us-state-ibs075-1967](sources/us-state-ibs075-1967.md), [us-state-ibs167-1979](sources/us-state-ibs167-1979.md), [us-state-ibs008-1961](sources/us-state-ibs008-1961.md), [us-state-ibs036-1964](sources/us-state-ibs036-1964.md), [us-state-ibs158-1976](sources/us-state-ibs158-1976.md)
**Polities:** none (source-record registration only; no polity rows, polygons, aliases, or published `data/final/` tables modified).

Registered an eighth batch of sixteen verified pre-1961 U.S. Department of State *International Boundary Study* reports from the FSU College of Law Digital Collections into `wiki/sources/` (`152 -> 168` ingested sources in `wiki/index.md`): Europe (3) — IBS No. 31 Germany–Netherlands (1964; 1559 northern status quo, 1815 Vienna / 1816 Aachen / 1824 Meppen / 1839 London, 1949 provisional Allied transfers of 19 parcels totaling 26 sq mi 487 acres including Selfkant/Sittard & Elten, 8 April 1960 Hague Settlement Treaty effective 10 June 1963 across 43 immediate & 4 future adjustments, and Ems–Dollart Cooperation Treaty; noting FSU index `04/16/1964` vs `April 6, 1964`, `335 mi / 570 km` mismatch, and `August 8, 1960` Ems date slip), IBS No. 76 Hungary–U.S.S.R. (1967; 1919 Paris Commission, verbatim Art. 27(4) of 4 June 1920 Treaty of Trianon, 1928 Frontier Statute, 1938 First Vienna Award & 1939 Ruthenia occupation, 29 June 1945 Moscow Agreement ceding 5,500 sq mi of Ruthenia to U.S.S.R., 1947 Peace Treaty; noting TOC +1 pagination shift), and IBS No. 79 Greece–Yugoslavia (1968; 1829–1881 Ottoman contraction, 1912–1913 Balkan Wars, 10 August 1913 Treaty of Bucharest, verbatim 1913 Serbo–Greek Commission demarcation across Lake Prespa, Vardar/Gevgelija, Lake Dojran, and Mt. Beles/Tumba, 1919 Neuilly Strumitsa cession, 1926/1927 final settlements; noting `June 1, 1912` vs `1 June 1913` Salonika Alliance date slip); Africa (4) — IBS No. 51 DRC–Tanzania (1965; 1884–1885 Berlin maps vs 1 August 1885 / 28 December 1894 Lake Tanganyika median-line declarations, verbatim 1894 Cape Akalunga clause, verbatim 11 August 1910 Brussels Convention, verbatim 5 August 1924 Burundi tripoint at ~4°27' S, and unresolved Zambia tripoint; noting `December 1984` century typo), IBS No. 108 DRC–Uganda (1970; 1885/1890, verbatim 12 May 1894 Bahr al Ghazal/Lado Enclave & Mahagi Strip agreement, verbatim 9 May 1906 Lado delimitation, 14 May 1910 Brussels Sabinio/Lake Albert exchange, 1914 West Nile transfer, verbatim Arts. I–III of 3 February 1915 London Agreement; noting `May 4, 1910` typo), IBS No. 133 Mozambique–South Africa (1973; verbatim 29 July 1869 Pretoria Treaty, 1875 MacMahon Delagoa Bay Award, 1891 Lisbon Treaty, verbatim 23 April 1895 Transpongola Proclamation, verbatim 2 October 1897 Lourenço Marques Beacons I–XIII at 26°51'12.96" S to Oro Peak, verbatim 6 October 1927 Singwetsi–Limpopo Beacons I–XIV & Mpundweni tripoint, 1940 Southern Rhodesia tripoint), and IBS No. 151 Mali–Senegal (1975; 1880–1920 AOF decrees, 16 June 1895 AOF creation & 24 December 1895 Falémé–Bambouk *arrêté*, 1915 Guinea tripoint, 1959–1960 Federation of Mali; noting `September 19` vs `22 September 1960` Mali independence slip); Asia (3) — IBS No. 34 China–Laos (1964; 1885 Tientsin, 1887 Tonkin, 20 June 1895 Sino–French Delimitation Convention, 1930 Nanking, 263.8-mile Yunnan Plateau watershed alignment), IBS No. 35 rev. Laos–Vietnam (1966; 1364 Annam–Lan Xang precedent, 1862–1893 French Indochina assembly, full translated verbatim 12 October 1916 Governor-General E. Charles Decree, 1949/1954 partition, 1,324-mile Northern Highlands/Chaîne Annamitique line & 32-mile indefinite Sé Kamane sector; noting `October 2` vs `12 October 1916` and `189G40` slips), and IBS No. 63 Burma–Thailand (1966; 1826 Bangkok, verbatim 1868 Tenasserim Convention & 1892 demarcation, 1889–1894 Trans-Salween/Karenni/Kengtung demarcation & 1894 sealed maps, 1896 Mekong declaration, 1931–1940 Mae Sai/Pakchan thalweg notes, 1946 Peace Agreement; noting FSU index `02/01/1968` error and 1941 vs 1943 Kengtung/Mong Pan treaty conflation); Middle East (3) — IBS No. 60 Jordan–Saudi Arabia (1965; verbatim 2 November 1925 Hadda Agreement, 1927 Jeddah Treaty & verbatim Ma'an–Aqaba notes, 1946 London Treaty, verbatim 9 August 1965 Amman Delimitation Agreement with 6,000/7,000 sq km swap, 19 km Aqaba expansion & 10 turning points; noting `August 10` vs `August 9, 1965` and `31°13' East` slips), IBS No. 75 Israel–Lebanon Armistice Line (1967; 1916 Sykes–Picot, OETA South, 23 December 1920 Paris Convention, verbatim 7 March 1923 Paulet–Newcombe Cairns 1–38 demarcation, 1926/1938 agreements, 23 March 1949 Ras en Naqoura Armistice; noting `S Document 1926/Rev.` vs `S/1296/Rev.1` and Tyre vs Haifa/Acre slips), and IBS No. 167 Iran–Pakistan (1979; verbatim 1/4 September 1871 Anglo–Persian Goldsmid notes, 1874 Kuhak, verbatim 24/26 March 1896 Holdich Pillars 1–11 demarcation, 1905 Mirjaveh, verbatim Arts. I–II of 6 February 1958 Tehran Agreement, 8 December 1959 Final Protocol & B.P. 1–256 across 904 km); Latin America (3) — IBS No. 8 Belize–Guatemala (1961; 1783 Versailles & 1786 London concessions, verbatim Arts. 1, 6, and 7 of 30 April 1859 Wyke–Aycinena Convention, 1861/1929 demarcations, three-segment ~165-mile line), IBS No. 36 Honduras–Nicaragua (1964; 1888 Duyure, 1894 Gámez–Bonilla, verbatim 1900–1901 Actas, 1906 King of Spain Award, 1960 ICJ Judgment, 1961 OAS ~8,700 sq km transfer & Sánchez Gavito Decision, verbatim 1962 Teotecacinte Markers 69–79 coordinates; noting `April 30, 1837` vs `1838` slip), and IBS No. 158 Costa Rica–Nicaragua (1976; verbatim Art. 2 of 15 April 1858 Cañas–Jerez Treaty, 1888 Cleveland Award, verbatim 1897–1900 Alexander Awards, 1965 IAGS coordinates for Pillars 2–20, and intact scanned color map plate `502924 3-76`). Every PDF cover/title page, date, page count, byte size, SHA-256 hash, and remote URL (17/17 unique external URLs) was verified live.


## register-historical-boundary-sources-batch9-2026-12-28

**Date:** 2026-12-28
**Kind:** ingest
**Sources:** [us-state-ibs011-1961](sources/us-state-ibs011-1961.md), [us-state-ibs012-1961](sources/us-state-ibs012-1961.md), [us-state-ibs116-1971](sources/us-state-ibs116-1971.md), [us-state-ibs009-1961](sources/us-state-ibs009-1961.md), [us-state-ibs121-1972](sources/us-state-ibs121-1972.md), [us-state-ibs154-1976](sources/us-state-ibs154-1976.md), [us-state-ibs120-1972](sources/us-state-ibs120-1972.md), [us-state-ibs123-1972](sources/us-state-ibs123-1972.md), [us-state-ibs139-1973](sources/us-state-ibs139-1973.md), [us-state-ibs013-1962](sources/us-state-ibs013-1962.md), [us-state-ibs017-1962](sources/us-state-ibs017-1962.md), [us-state-ibs019-1962](sources/us-state-ibs019-1962.md), [us-state-ibs160-1977](sources/us-state-ibs160-1977.md), [us-state-ibs156-1976](sources/us-state-ibs156-1976.md), [us-state-ibs157-1976](sources/us-state-ibs157-1976.md), [us-state-ibs161-1977](sources/us-state-ibs161-1977.md)
**Polities:** none (source-record registration only; no polity rows, polygons, aliases, or published `data/final/` tables modified).

Registered a ninth batch of sixteen verified pre-1961 U.S. Department of State *International Boundary Study* reports from the FSU College of Law Digital Collections into `wiki/sources/` (`168 -> 184` ingested sources in `wiki/index.md`): Europe (3; completing all remaining European studies in IBS Nos. 1–175) — IBS No. 11 France–Switzerland (1961; 1814 Paris / 1815 Vienna / 1818 Bern / 1824 Neuchâtel, 8 December 1862 Vallée des Dappes 746.5-ha exchange, and 25 February 1953 Geneva Conventions effective 10 September 1957 covering 14 northern modifications and verbatim Arts. 1–2 six-sided Lake Geneva line; noting `May 20` vs `May 30, 1814` date slip), IBS No. 12 Italy–Switzerland (1961; 1559/1752 Varese, 1815 Vienna, 1861 Lugano & 1863 Graubünden, 1895–1911 Simplon, 10 September 1919 St. Germain adding 33.5 mi / 53.5 km to Piz Lad & Campione redemarcation, 1941 Bern Convention, 1949/1952 Val di Lei 1 sq km exchange, and 1951–1958 local infrastructure accords; noting `signed in Reno` for Rome), and IBS No. 116 Albania–Yugoslavia (1971; 1829/1833 Adrianople, 1865 four vilayets, 1878 Berlin, 1913 London & 1921 Conference of Ambassadors, 1922–1925 176-pillar demarcation & 1925 Vermosh/Sveti Naum award, 30 July 1926 Paris Final Act, 1947 restoration; noting `1364`, `1827–29`, and `March 13, 1878` dating slips); North Africa / MENA & Red Sea (3; all strict Middle East IBS studies in 1–175 were already registered through Batch 8) — IBS No. 9 Morocco–Western Sahara (1961; 1885 coastal notification, 1900/1902/1904/1912 Franco–Spanish treaties establishing 27°40' N & 8°40' W, 1956 independence declarations, and 17 April 1958 Spanish Southern Zone / Tarfaya transfer), IBS No. 121 Libya–Tunisia (1972; 1881 French protectorate, 1886/1892 agreements, verbatim Arts. 1–2 of 19 May 1910 Tripoli Franco–Ottoman Convention, 1910–1911 demarcation, 1912 Ouchy, 1951/1956 independence, and 6 January 1970 Algeria tripoint between Pillars 220–221; noting skipped printed `Page 3` and `October 12, 1912` Ouchy date slip), and IBS No. 154 Djibouti–Ethiopia (1976; 1862 Obock & 1884–1885 protectorates, verbatim 20 March 1897 Addis Ababa Convention, 1900/1901 Franco–Italian Doumeira–Daddato protocols, 1900/1908 Ethio–Italian treaties, verbatim 6 May 1953 Commission minutes for Monuments 1–89, and 1954–1955 geodetic coordinates for Monuments 90–100 bis; noting FSU `Ethopia`, `January 7, 1937` vs 1935 Laval–Mussolini, `10°50'` vs `11°50' N`, and duplicate/omitted monument-number glitches); Sub-Saharan Africa (3) — IBS No. 120 Angola–Namibia (1972; verbatim 1886 Lisbon & 1890 Caprivi treaties, 1905 Barotse Award, 1926 Cape Town Kunene agreements, complete 1928/1931 47-pillar table along 17°23'24" S, and 1964 Triune Point fix; noting `December 20, 1886`, `17°13' S`, and `May 20, 1905` slips), IBS No. 123 Namibia–Zambia (1972; verbatim 1886/1890/1891/1893/1905 Caprivi & Barotse instruments, 1931 Kwando 9-pillar sector, 1931/1933 Zambezi thalweg notes allocating all 33 islands [17 SWA / 16 Zambia], and Kazungula quadripoint disclaimer; noting TOC offset and `May 20, 1905` Appendix slip), and IBS No. 139 Kenya–Uganda (1973; 1886/1890 Anglo–German 1° S, 1902 Eastern Province & 1926 Rudolf/Turkana transfers, 1932–1970 Karasuk administrative line, verbatim 1926 Order in Council Schedule, 1927/1933 Sango–Alupe pillars, 1936 Mt. Elgon revision, and complete 1959–1960 182-beacon `UK.1`–`UK.180` table to Mount Zulia); Asia & Oceania (4) — IBS No. 13 China–Hong Kong (1962; 154.6-mile breakdown, verbatim 1842 Nanking, 1860 Peking, and 9 June 1898 99-year New Territories conventions, plus full verbatim 19 March 1899 Northern Frontier Delimitation; noting `March 14` vs `19 March 1899` contradiction), IBS No. 17 China–Korea (1962; original scanned facsimile with intact Location Sketch `36189 4-62`, 1895 Shimonoseki, 1905 Portsmouth, verbatim Art. I of 4 September 1909 Peking Tumen/Shih-i-shui Agreement, 1910 annexation, 1911/1915 bridge accords, and 1961–1962 Pai-t'ou Shan / T'ien Ch'ih ~600 sq mi dispute), IBS No. 19 Vietnam "Demarcation Line" (1962; 47.25-mile 1954 Geneva provisional military demarcation line and 4–6 mi DMZ with bilingual French/English 15 September 1954 Phu-Lo Ruling No. II; noting `122-816` vs `112-816` and `K F Q S` slips), and IBS No. 160 Indonesia–Papua New Guinea (1977; 1828/1848 Dutch claims, 1884/1885 annexations, verbatim Arts. I–IV of 16 May 1895 Hague Convention, 1906–1975 transitions, and verbatim 12 February 1973 Australia–Indonesia Agreement with coordinates for `C1`, `MM1`–`MM14`, `B3`, and Fly River intersections; noting FSU `Papua New Buinea`, North Fly River `141°01'10"` vs `141°00'00"`, and `9°08'0"` vs `9°08'08"` errors); Latin America (3) — IBS No. 156 Costa Rica–Panama (1976; 1900 Loubet & 1914 White awards, verbatim 1 May 1941 San José Treaty, 1944 seven-sector General Act with 19-row monument table, and intact full-color scanned map plate `502970 5-76`; noting broken uppercase FSU link `IBS156.pdf` and `73°37'` vs `76°37'` azimuth discrepancy), IBS No. 157 Guatemala–Honduras (1976; 1930 Washington Arbitration, verbatim 23 January 1933 Chief Justice Hughes Award, 1933–1936 Birdseye 1,028-pillar demarcation, 1936 Cerro Monte Cristo Protocol, and intact two-color scanned map plate `502973 6-76`; noting broken uppercase FSU link `IBS157.pdf`, duplicated 1933 clauses, and `1843` dissolution slip), and IBS No. 161 Belize–Mexico (1977; 1638–1786 concessions, 1826 treaty, verbatim 8 July 1893 Spencer St. John–Mariscal Treaty & 7 April 1897 Art. 3 bis; noting `August 30` vs `30 April 1859`, `September 16, 1810` independence slip, and unnumbered body pages). Every PDF cover/title page, date, page count, byte size, SHA-256 hash, map-plate presence, and remote URL (17/17 unique external URLs) was verified live.
