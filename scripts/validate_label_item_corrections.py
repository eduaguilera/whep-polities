#!/usr/bin/env python3
"""Guard `data/final/source_label_item_corrections.csv` (issue 675).

WHAT THE TABLE IS. A source sometimes files ONE item of one territory under ANOTHER territory's
label. Mitchell prints Natal's pre-Union sugar cane under `south africa` -- the label every other
pre-1910 item routes to the Cape through -- and South Africa's national 1945-1957 horse count under
`natal`; fao1952 files two 1951 Netherlands New Guinea land-use rows under `New Guinea`. An alias
maps (label, source, years) to a polity and has no item dimension, so no alias can fix these: the
same label and years carry both territories. Each rule here re-labels the rows matching
(source, source_label, item, dated year in [year_start, year_end], or a period average lying wholly
inside it) to `correct_label` BEFORE
matching (01_match_and_findings.py, via matchlib.apply_label_item_corrections), and the ordinary
machinery routes them. `polity_code` records where that lands, for a consumer that does not run
this repository's matcher.

UNIT / INDICATOR SCOPE (2026-09-25, issue 688). Two optional columns, `unit` and `indicator`,
narrow a rule to rows whose layer-B `unit` / `indicator` equal the value exactly; BLANK MEANS ANY,
so a rule without them selects what it always did. They exist because some sources file one
item's rows under two territories that only the TABLE separates: Mitchell's `viet nam` 1955-1960
rice and maize output (tonnes) is North plus South, the same label's area (ha) South only.

WHAT THIS GATE CHECKS, and which arms run where.

  Everywhere (CI included -- none of it needs layer B):
    A  shape: the exact header, every key field filled, a bounded ordered year range, a
       positive `observed_rows`, a non-empty `issue` and `evidence`. Evidence is required
       because the whole point of a rule is a judgement the alias table could not record.
    B  no overlap: two rules on one (source, source_label, item) whose years intersect would
       be decided by file order, and a rule whose `correct_label` is another overlapping
       rule's `source_label` would mean different things to a consumer applying them in
       sequence than to the matcher, which never chains. Both are refused. Two rules whose
       unit/indicator scopes are DISJOINT (a column set on both, to different values) select
       no common row and do not overlap; a scoped and an unscoped rule on one key still do.
       A scope value must be a known layer-B unit (SCOPE_UNITS below), so a typo that would
       select nothing fails here, in CI, and not only where layer B is present.
    C' unrouting: a rule whose `polity_code` is the sentinel `UNROUTED`
       (matchlib.LABEL_ITEM_UNROUTED, added 2026-09-24) takes its rows OFF the panel -- for a
       row that is the wrong territory with no right one to land on (iia `jamaica` cotton
       1934-1945, the doubled British West Indies total). Its `correct_label` must resolve to
       NO polity in every year of the rule, and its `source_label` must still resolve to one
       (else the rule is redundant); arm F then requires every such row to be unrouted.
    C  targets live and agree: `polity_code` is a LIVE polity whose period covers every year
       of the rule (or, for a year before it begins, is reached through a `back_cast` alias), `correct_label` actually resolves to it in every one of those years, and
       `source_label` does NOT (a rule whose label already routes there is redundant and would
       hide whatever changed underneath it).
    D  ceiling: the number of rules and the rows they cover are pinned, bidirectionally. A
       deleted rule silently puts its rows back on the wrong territory, and nothing else in
       the repository would count that. So is the number of SCOPED rules: blanking a scope
       leaves every count above unchanged in CI while widening the rule onto the rows the scope
       exists to leave alone (Vietnam's South-only area onto the North+South aggregate).
    G  offline end-to-end probes: builds a small layer-B-shaped DataFrame carrying realistic
       `iso3c` codes (`RUS`, `CHN`, `IDN`) and runs `matchlib.apply_label_item_corrections()`
       followed by `matcher.assign()` on published IIA cases (#422 Karafuto, #483 Kwantung
       unit-scoped 1933/34 seams and 1934-1938 period row, #312/#372/#443 Indonesia Java+Madura
       and additive/unit-scoped exclusions). Arms E/F skip in CI when layer B is absent, so
       this arm ensures `apply_label_item_corrections()` -- including `iso3c` clearing, unit
       scoping, and period coverage -- actually executes in CI.

  Where layer B is present (a maintainer's machine; SKIPped by name in CI):
    E  scope: each rule selects exactly `observed_rows` non-aggregate rows, so a rebuild of
       layer B cannot quietly widen or narrow what was adjudicated; and the relabelled rows
       collide with no row the corrected label already carries in that source at the same
       (item, unit, year) -- a collision would be a double count, not a correction.
    F  routing: where state/matched_rows.parquet exists, every row it marks as relabelled
       (`country` differs from `source_label_raw` under a rule's key) sits on the rule's
       `polity_code`. And the file stays row-aligned with layer B, which the harmonized build
       (pipelines/historical-production-harmonized/build.R) requires and stops on, but which
       nothing in CI runs: `source`, `year`, `item` and `unit` equal layer B row for row,
       `source_label_raw` equals layer B's `country`, and `iso3c` equals layer B's on every row
       whose label was NOT corrected (the corrections clear it on the rows they relabel).

Usage:
  python3 scripts/validate_label_item_corrections.py
"""
from __future__ import annotations

import csv
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TABLE = os.path.join(REPO, "data/final/source_label_item_corrections.csv")
POLDB = os.path.join(REPO, "data/final/polities_database.csv")
ALIASES = os.path.join(REPO, "pipelines/polity-autoimprove/state/applied_aliases.csv")
MATCHED = os.path.join(REPO, "pipelines/polity-autoimprove/state/matched_rows.parquet")

# Bidirectional. Raise deliberately, with the new rule's evidence in its row; a fall means a rule
# was deleted and its rows went back to the territory the source misfiled them under.
# 6/100 -> 8/106 on 2026-09-24: fao1952 `USSR` rye (2 period rows) and 1937 population (4 rows) are
# on post-war boundaries while the label's other pre-war items are not (source_conventions.csv).
# 8/106 -> 15/155 on 2026-09-24 (issue 687, the iia raw-extract fingerprint audit): iia `france` eggs
# that are Saint-Pierre-et-Miquelon's (2 rules, 9 rows), `greece` grapes that are the Dodecanese's
# (2 rules, 4 rows), `egypt` dry beans that are the Sudan's (1 rule, 4 rows), and the first two
# UNROUTED rules -- `jamaica` cotton lint and seed 1934-1945, the doubled British West Indies total
# (16 rows each).
# 15/155 -> 23/205 on 2026-09-24 (issue 688, Mitchell footnotes): mitchell `ghana` livestock 1939-1952 (21 rows)
# and crop area/output 1919-1955 (22) are Gold Coast plus British Togoland by Mitchell's own notes, and mitchell
# `syrian arab republic` tobacco 1945-1951 (7) includes Lebanon; the label's other tables do not.
# 23/205 -> 49/785 on 2026-09-24 (issues 687 and 688, the polities those two issues asked for): iia `viet nam`
# items that are raw `french tonkin` (10 rules, 258 rows -> VNM-TON-1887-1945), iia `cameroon` items that are raw
# `british-french cameroon` (6 rules, 124 -> BFCM-1920-1960), Mitchell `nigeria` cacao 1945-1959 and livestock to
# 1950, footnoted as including British Cameroons (7 rules, 148 -> NGBC-1916-1960), and Mitchell `syrian arab
# republic` olive oil, sheep and goats footnoted as including Lebanon (3 rules, 50 -> SYL-1920-1944).
# 49/785 -> 55/838 on 2026-09-25 (cross-source routing audit): iia `india` sesame, groundnuts, eggs, cotton
# lint 1934-1945 and cotton seed 1937-1945 are French India's (5 rules, 51 rows, issue 372), and fao1952
# `USSR` oats 1934-1938 closes on post-war boundaries as rye does (1 rule, 2 rows, issue 681).
# 55/838 -> 59/892 on 2026-09-25 (issue 688, the unit scope): mitchell `viet nam` rice and maize OUTPUT
# 1955-1960 (tonnes, 12 rows -> F237-1954-1975; C2 prints North and South apart, layer B holds the sum) and
# mitchell `syrian arab republic` wheat and barley OUTPUT 1920-1940 (tonnes, 42 rows -> SYL-1920-1944; C2
# note 17 'Including Lebanon to 1940'). All four are scoped `unit=tonnes`: the same keys' area rows stay.
# 59/892 -> 60/900 on 2026-09-25 (unrouted-rows audit, Claude): fao1952 `French Morocco & Br Gold Coast` dry
# peas 1934-1951 (8 rows) are French Morocco's; the label carries nothing else and the Gold Coast grows no dry
# peas. Unscoped (unit and indicator blank), so BASELINE_SCOPED_RULES is unchanged.
# 60/900 -> 65/927 on 2026-10-07 (issue 483, Claude): iia `china, mainland` cells that are raw
# `japan: kwantung leased territory` alone, now that KWA-1905-1945 exists (PR 710): all 9 egg cells, groundnut
# area 1909-1933 (10), groundnut output 1909-1913 and 1928-1932 (1 + 1) and sesame area 1925-1933 (6). Four of
# the five are scoped (ha / tonnes) because the same key's other unit holds China + Kwantung SUMS, which stay
# (data_errors.csv iia-china-mainland-kwantung-summed-cells); BASELINE_SCOPED_RULES 4 -> 8.
# 65/927 -> 74/948 on 2026-10-07 (issue 422, Claude): iia `russian federation` cells that are raw `japan:
# karafuto prefecture` alone -- rapeseed 1914/1917-1918/1920/1922, yarn of true hemp 1916-1918, flax, hemp and
# rye 1918, eggs 1931-1935 (9 rules, 21 rows -> KAR-1905-1945). Unscoped, so BASELINE_SCOPED_RULES is unchanged.
# 74/948 -> 81/1134 on 2026-10-07 (issue 689, Mitchell's footers loaded into the footnote-territory corpus):
# mitchell `indonesia` OUTPUT (C2 rice to 1945, maize/cassava/sweet potatoes to 1948; C4 groundnuts and soya to
# 1948) is Java and Madura only by its notes 8 and 3 (6 rules, 175 rows -> IDN-JVM-1800-1949), and mitchell
# `indochina` maize to 1926 excludes Laos and Cambodia by note 10 (1 rule, 11 rows -> VNM-1887-1954). All seven
# are scoped `unit=tonnes` (8 -> 15): the same labels' area rows carry no extracted note and stay.
# 81/1134 -> 124/1547 on 2026-10-07 (issue 372, Claude): the item-level mixtures that issue named, re-measured
# cell by cell against the raw extract on current main and moved where a target polity exists -- iia `australia`
# `p` to Christmas Island (1 rule, 17 rows -> CXR-1888-1946), `austria` p and mixed fertiliser 1909-1916 to the dual
# monarchy (2, 14 -> AUH-1908-1918), `syrian arab republic` cotton, tobacco, grapes, oranges, olives, eggs, sesame
# and vaccinium-class fruit to Syria+Lebanon (17, 170 -> SYL-1920-1944), `indonesia` sugar, groundnuts, soybeans,
# cacao and tobacco to Java and Madura (10, 94 -> IDN-JVM-1800-1949), `niger` cotton 1918-1919/1934-1945 to the
# federation (3, 42 -> AOF-1895-1960), `malaysia` coffee and tea to the Federated Malay States / British Malaya
# (3, 60 -> FMS-1909-1946, GBM-1895-1946) and `united states of america` Puerto-Rico-only coffee cells (7, 16 ->
# PRI-1800-2025). Ten are unit-scoped (where the other unit of the same years is a different territory, or a
# 1909-1913 average is the Dutch East Indies whole): BASELINE_SCOPED_RULES 15 -> 25.
# 124/1547 -> 129/1575 on 2026-10-08 (issue 443, Claude): the ERA SPLICES 48_era_segments.py finds that issue
# 372's rules left behind. iia `syrian arab republic` sesame 1922-1925 is raw `french lebanon` (-> LBN-1920-1944, 8),
# hempseed 1934-1938 and grape AREA 1930-1933 are the combined unit (-> SYL-1920-1944, 10 + 4; split at 1937|1938 like
# 372's so the `1934-1938` period row stays), and `indonesia` cotton seed OUTPUT 1939-1944 is raw `dutch java and
# madura` (-> IDN-JVM-1800-1949, 6). The grape and cotton-seed rules are unit-scoped: 25 -> 27.
# 129/1575 -> 134/1589 on 2026-12-13 (issue 688, WP-P5): mitchell `viet nam` pre-partition groundnuts 1948-1953 (6)
# and natural rubber 1950-1953 (4) routed back_cast to RVN-1954-1975; mitchell `ghana` 1956 footnoted arable crops
# (`cassava, fresh` 2, `maize` 1, `millet and sorghum` 1) routed back_cast to GHA-1957-2025. All five are unscoped
# (unit and indicator blank), so BASELINE_SCOPED_RULES stays 27.
# 134/1589 -> 138/1645 on 2026-12-24 (issues 315, 372): IIA item-level mixtures unlocked by the 2026-12-13 #763
# polities -- `united states of america` `n` 1909-1921 (13 rows -> CANUSA-1886-1949, raw `usa and canada` calcium
# cyanamide), `french polynesia` `p` 1909-1933 (17 -> PYF-MAK-1880-2025, raw Makatea phosphate), `libya` tobacco
# 1925-1937 (17 -> TRP-1912-1943, raw Tripolitania) and `libya` vaccinium/blackberries 1925-1933 (9 -> CYR-1925-1934,
# raw Cyrenaica). All four are unscoped (unit and indicator blank), so BASELINE_SCOPED_RULES stays 27.
# 138/1645 -> 142/1649 on 2026-12-25 (issue 743): fao1952 `St Helena` 1946 land-use rows (`use total`, `use land`,
# `use agricultural area arable land orchards`, `use builton wasteland`, 1 row each -> SHN-RA-1938-2025), proven
# three-territory composite (33 thousand ha = 330 km2, explicitly expanded to `St. Helena, Ascension, Tristan da Cunha`
# on the same 1946 survey in FAO 1955/1958 Table 1 p. 7). Unscoped, so BASELINE_SCOPED_RULES stays 27.
# 142/1649 -> 159/1793 on 2026-12-28 (issues 315, 372, 706): Part A unambiguous IIA item-level mixtures verified
# cell by cell against original IIA tables and cleaning_geography.xlsx -- `papua new guinea` cacao/coffee/rubber
# 1909-1940 (4 rules, 41 rows -> GNG-1900-1920 [11], TNGU-1920-1949 [30]), `ghana` post-1920 cotton/groundnuts
# (3 rules, 54 rows -> FTO-1920-1960), `malaysia` rubber ha/tonnes and 1939-1940 tobacco ha (3 unit-scoped rules,
# 13 rows -> BSW-1841-1963 [10], GBM-1895-1946 [3]), `congo` cacao 1925-1929 and 1930-1932 (2 rules, 7 rows ->
# COG-1919-1960, preserving 1928-1932 on AEF-1910-1960), `mozambique` cotton lint 1930-1936 and eggs 1930-1937
# (2 rules, 21 rows -> MOZ-CMP-1891-1942), `united states of america` cacao 1909-1938 (1 rule, 5 rows ->
# PRI-1800-2025) and Hawaii-only coffee ha 1924/1944-1945 (2 unit-scoped rules, 3 rows -> HAWI-1898-1959). Five of
# the 17 new rules are unit-scoped: BASELINE_SCOPED_RULES 27 -> 32.
BASELINE_RULES = 159
BASELINE_ROWS = 1793
BASELINE_SCOPED_RULES = 32

# Units a scope may name, per source: layer B's own `unit` vocabulary, measured 2026-09-25 over
# consolidated_layer_b.parquet (every non-null value of the column, by source). A scope outside it
# selects nothing, and a rule that selects nothing leaves its rows on the wrong territory, so it is
# refused here where CI can see it. Arm E re-measures the vocabulary where layer B is present, so a
# rebuild that adds or renames a unit fails there rather than leaving this list quietly stale.
SCOPE_UNITS = {
    "fao1952": {"1000 tonnes", "1000 hectares", "1000 heads", "kilograms", "number", "tonnes",
                "hectoliters", "1000000 hectares", "1000 people"},
    "iia": {"ha", "tonnes"},
    "juan": {"tonnes", "ha", "heads"},
    "mitchell": {"ha", "heads", "tonnes", "tons"},
    "sa_colonial": {"Bushels", "Tons", "Gallons"},
}

# Offline end-to-end routing probes (arm G): exercise `matchlib.apply_label_item_corrections()`
# and `Matcher.assign()` together in CI, where layer B is absent and arms E/F skip.
# (source, country, iso3c, item, unit, indicator, year, period, expected_code, expect_hit, note)
OFFLINE_PROBES = (
    ("iia", "russian federation", "RUS", "rye", "ha", None, 1918, None,
     "KAR-1905-1945", True, "issue 422: 1918 rye area is Karafuto"),
    ("iia", "russian federation", "RUS", "rye", "ha", None, 1917, None,
     "F228-1917-1918", False, "issue 422: 1917 rye area stays on Russia"),
    ("iia", "russian federation", "RUS", "eggs, hen, in shell", "tonnes", None, 1931, None,
     "KAR-1905-1945", True, "issue 422: 1931-1935 egg run routes to Karafuto"),
    ("iia", "russian federation", "RUS", "eggs, hen, in shell", "tonnes", None, 1930, None,
     "F228-1921-1940", False, "issue 422: 1930 eggs stay on USSR"),
    ("iia", "china, mainland", "CHN", "groundnuts, with shell", "ha", None, 1933, None,
     "KWA-1905-1945", True, "issue 483: 1933 groundnut area routes to Kwantung"),
    ("iia", "china, mainland", "CHN", "groundnuts, with shell", "ha", None, 1934, None,
     "CHN-1932-1945", False, "issue 483: 1934 groundnut area stays on China"),
    ("iia", "china, mainland", "CHN", "groundnuts, with shell", "tonnes", None, 1933, None,
     "CHN-1932-1945", False, "issue 483: 1933 groundnut tonnes stays on China (unit=ha scope)"),
    ("iia", "china, mainland", "CHN", "sesame seed", "ha", None, 1933, None,
     "KWA-1905-1945", True, "issue 483: 1933 sesame area routes to Kwantung"),
    ("iia", "china, mainland", "CHN", "sesame seed", "ha", None, 1934, None,
     "CHN-1932-1945", False, "issue 483: 1934 sesame area stays on China"),
    ("iia", "china, mainland", "CHN", "eggs, hen, in shell", "tonnes", None, None, "1934-1938",
     "KWA-1905-1945", True, "issue 483: 1934-1938 period average for eggs routes to Kwantung"),
    ("iia", "indonesia", "IDN", "sugar raw centrifugal", "tonnes", None, 1913, None,
     "IDN-JVM-1800-1949", True, "issue 312/372: sugar routes to Java+Madura (iso3c cleared)"),
    ("iia", "indonesia", "IDN", "soybeans", "tonnes", None, 1937, None,
     "IDN-JVM-1800-1949", True, "issue 312/372: 1937 soybeans routes to Java+Madura"),
    ("iia", "indonesia", "IDN", "soybeans", "tonnes", None, 1939, None,
     "IDN-1800-1945", False, "issue 312/372: 1939 soybeans sum stays on Dutch East Indies"),
    ("iia", "indonesia", "IDN", "cacao, beans", "tonnes", None, 1919, None,
     "IDN-JVM-1800-1949", True, "issue 312/372: 1919 cacao tonnes routes to Java+Madura"),
    ("iia", "indonesia", "IDN", "cacao, beans", "tonnes", None, 1925, None,
     "IDN-1800-1945", False, "issue 312/372: 1925 cacao tonnes stays on Dutch East Indies"),
    ("iia", "indonesia", "IDN", "cotton seed", "tonnes", None, 1939, None,
     "IDN-JVM-1800-1949", True, "issue 312/443: 1939 cotton seed tonnes routes to Java+Madura"),
    ("iia", "indonesia", "IDN", "cotton seed", "ha", None, 1939, None,
     "IDN-1800-1945", False, "issue 312/443: 1939 cotton seed ha stays on DEI (unit=tonnes scope)"),
    ("iia", "united states of america", "USA", "n", "tonnes", None, 1915, None,
     "CANUSA-1886-1949", True, "issue 372: 1909-1921 n calcium cyanamide routes to CANUSA-1886-1949"),
    ("iia", "united states of america", "USA", "n", "tonnes", None, 1922, None,
     "USA-1867-1959", False, "issue 372: 1922+ n stays on USA-1867-1959"),
    ("iia", "french polynesia", "PYF", "p", "tonnes", None, 1920, None,
     "PYF-MAK-1880-2025", True, "issue 372: 1909-1933 p phosphate rock routes to Makatea Island"),
    ("iia", "libya", "LBY", "tobacco, unmanufactured", "ha", None, 1935, None,
     "TRP-1912-1943", True, "issue 315: 1925-1937 tobacco routes to Italian Tripolitania"),
    ("iia", "libya", "LBY", "tobacco, unmanufactured", "ha", None, None, "1934-1938",
     "LBY-1934-1943", False, "issue 315: 1934-1938 tobacco average is whole Italian Libya"),
    ("iia", "libya", "LBY", "other berries and fruits of the genus vaccinium n.e.c.", "tonnes", None, 1932, None,
     "CYR-1925-1934", True, "issue 315: 1925-1933 vaccinium routes to Italian Cyrenaica"),
    ("fao1952", "St Helena", "SHN", "use total", "1000 hectares", "land:area", 1946, None,
     "SHN-RA-1938-2025", True, "issue 743: 1946 land use (330 km2) routes to three-territory composite"),
    ("fao1952", "St Helena", "SHN", "use land", "1000 hectares", "land:area", 1946, None,
     "SHN-RA-1938-2025", True, "issue 743: 1946 use land routes to three-territory composite"),
    ("fao1952", "St Helena", "SHN", "use agricultural area arable land orchards", "1000 hectares", "land:area", 1946, None,
     "SHN-RA-1938-2025", True, "issue 743: 1946 arable land routes to three-territory composite"),
    ("fao1952", "St Helena", "SHN", "use builton wasteland", "1000 hectares", "land:area", 1946, None,
     "SHN-RA-1938-2025", True, "issue 743: 1946 built-on/wasteland routes to three-territory composite"),
    ("fao1952", "St Helena", "SHN", "other hard fibers", "1000 tonnes", "crops:production", 1951, None,
     "SHN-1834-2025", False, "issue 743: Phormium tenax hard fibers stay on Saint Helena island"),
    ("fao1952", "St Helena", "SHN", "cattle", "1000 heads", "livestock:livestock", 1951, None,
     "SHN-1834-2025", False, "issue 743: livestock stays on Saint Helena island"),
    ("fao1952", "St Helena & Dependencies", "SHN", "r_fao_population_1952_10_18", "1000 people", "population:population total", 1937, None,
     "SHN-ASC-1922-2025", False, "issue 743: 1937 total population routes to Saint Helena and Ascension"),
    ("fao1952", "St Helena & Dependencies", "SHN", "r_fao_population_1952_10_18", "1000 people", "population:population total", 1951, None,
     "SHN-ASC-1922-2025", False, "issue 743: 1951 total population routes to Saint Helena and Ascension"),
    ("iia", "papua new guinea", "PNG", "cacao, beans", "ha", None, 1912, None,
     "GNG-1900-1920", True, "issues 315/372: 1909-1914 cacao routes to German New Guinea"),
    ("iia", "papua new guinea", "PNG", "coffee, green", "ha", None, 1913, None,
     "GNG-1900-1920", True, "issues 315/372: 1910-1914 coffee routes to German New Guinea"),
    ("iia", "papua new guinea", "PNG", "cacao, beans", "tonnes", None, None, "1934-1938",
     "TNGU-1920-1949", True, "issues 315/372: 1922-1938 cacao routes to Territory of New Guinea"),
    ("iia", "papua new guinea", "PNG", "rubber, natural", "ha", None, 1939, None,
     "TNGU-1920-1949", True, "issues 315/372: 1934-1940 rubber routes to Territory of New Guinea"),
    ("iia", "papua new guinea", "PNG", "tobacco, unmanufactured", "ha", None, 1914, None,
     "TPAP-1906-1949", False, "issues 315/372: tobacco stays on Territory of Papua"),
    ("iia", "ghana", "GHA", "cotton lint", "tonnes", None, 1924, None,
     "FTO-1920-1960", True, "issues 315/372: post-1920 cotton lint routes to French Togoland"),
    ("iia", "ghana", "GHA", "cotton seed", "ha", None, None, "1934-1938",
     "FTO-1920-1960", True, "issues 315/372: post-1920 cotton seed routes to French Togoland"),
    ("iia", "ghana", "GHA", "groundnuts, with shell", "tonnes", None, 1935, None,
     "FTO-1920-1960", True, "issues 315/372: 1922-1937 groundnuts route to French Togoland"),
    ("iia", "ghana", "GHA", "cotton lint", "ha", None, 1915, None,
     "GHA-1898-1957", False, "issues 315/372: pre-1920 cotton lint left untouched for PI decision"),
    ("iia", "malaysia", "MYS", "rubber, natural", "ha", None, 1935, None,
     "BSW-1841-1963", True, "issues 315/372/706: rubber ha routes to Sarawak"),
    ("iia", "malaysia", "MYS", "rubber, natural", "tonnes", None, None, "1934-1938",
     "GBM-1895-1946", True, "issues 315/372/706: 1934-1938 rubber tonnes routes to British Malaya"),
    ("iia", "malaysia", "MYS", "tobacco, unmanufactured", "ha", None, 1939, None,
     "GBM-1895-1946", True, "issues 315/372/706: 1939-1940 tobacco ha routes to British Malaya"),
    ("iia", "malaysia", "MYS", "tobacco, unmanufactured", "ha", None, 1935, None,
     "BNB-1881-1963", False, "issues 315/372/706: 1909-1937 tobacco stays on British North Borneo"),
    ("iia", "congo", "COG", "cacao, beans", "tonnes", None, None, "1925-1929",
     "COG-1919-1960", True, "issues 315/372: 1925-1929 cacao routes to French Middle Congo"),
    ("iia", "congo", "COG", "cacao, beans", "ha", None, 1931, None,
     "COG-1919-1960", True, "issues 315/372: 1930-1932 cacao routes to French Middle Congo"),
    ("iia", "congo", "COG", "cacao, beans", "ha", None, None, "1928-1932",
     "AEF-1910-1960", False, "issues 315/372: 1928-1932 federation cacao stays on AEF-1910-1960"),
    ("iia", "mozambique", "MOZ", "cotton lint", "ha", None, 1933, None,
     "MOZ-CMP-1891-1942", True, "issues 315/372: 1930-1936 cotton lint routes to Mozambique Company"),
    ("iia", "mozambique", "MOZ", "eggs, hen, in shell", "tonnes", None, 1935, None,
     "MOZ-CMP-1891-1942", True, "issues 315/372: 1930-1937 eggs route to Mozambique Company"),
    ("iia", "mozambique", "MOZ", "cotton lint", "ha", None, None, "1934-1938",
     "MOZ-1891-1975", False, "issues 315/372: 1934-1938 cotton lint sum stays on Mozambique"),
    ("iia", "united states of america", "USA", "cacao, beans", "tonnes", None, 1922, None,
     "PRI-1800-2025", True, "issues 315/372: 1909-1938 cacao routes to Puerto Rico"),
    ("iia", "united states of america", "USA", "coffee, green", "ha", None, 1924, None,
     "HAWI-1898-1959", True, "issues 315/372: 1924 coffee ha routes to Hawaii"),
    ("iia", "united states of america", "USA", "coffee, green", "tonnes", None, 1924, None,
     "USA-1867-1959", False, "issues 315/372: 1924 coffee tonnes stays untouched (unit=ha scope)"),
    ("iia", "united states of america", "USA", "coffee, green", "ha", None, 1945, None,
     "HAWI-1898-1959", True, "issues 315/372: 1944-1945 coffee ha routes to Hawaii"),
    ("iia", "united states of america", "USA", "coffee, green", "tonnes", None, 1945, None,
     "USA-1867-1959", False, "issues 315/372: 1945 coffee tonnes stays untouched (unit=ha scope)"),
)


def _check_offline_probes(matchlib, rules, matcher):
    """Run OFFLINE_PROBES through apply_label_item_corrections() and Matcher.assign()."""
    import pandas as pd

    if not OFFLINE_PROBES:
        print("  offline end-to-end probes: 0/0 passed")
        return []

    df = pd.DataFrame([
        {"source": s, "country": c, "iso3c": iso, "item": it, "unit": u,
         "indicator": ind, "year": y, "period": p}
        for s, c, iso, it, u, ind, y, p, *_ in OFFLINE_PROBES
    ])
    try:
        relabelled, hit, _ = matchlib.apply_label_item_corrections(df, rules)
    except ValueError as exc:
        return [f"offline probe skipped because apply_label_item_corrections failed: {exc}"]

    out = []
    for i, probe in enumerate(OFFLINE_PROBES):
        _, country, _, item, unit, _, year, period, exp_code, exp_hit, note = probe
        row = relabelled.iloc[i]
        iso = None if pd.isna(row["iso3c"]) else row["iso3c"]
        if pd.isna(row["year"]) and pd.notna(row["period"]):
            got, _, how = matcher.assign_period(row["country"], iso, row["source"], row["period"])
        else:
            ey = matchlib.eff_year(row["year"], row["period"])
            got, _, how = matcher.assign(row["country"], iso, row["source"], int(ey))
        got_hit = bool(hit.iloc[i])
        when = year if year is not None else period
        if got_hit != exp_hit or got != exp_code:
            out.append(
                f"offline probe ({country!r}, {item!r}, {unit!r}, {when}): "
                f"got {got} ({how}, hit={got_hit}), expected {exp_code} (hit={exp_hit}) -- {note}"
            )
    print(f"  offline end-to-end probes: {len(OFFLINE_PROBES) - len(out)}/{len(OFFLINE_PROBES)} passed")
    return out


def main() -> int:
    sys.path.insert(0, os.path.join(REPO, "pipelines/polity-autoimprove"))
    import matchlib

    problems = []
    try:
        rules = matchlib.load_label_item_corrections(TABLE)
    except (FileNotFoundError, ValueError) as exc:
        print(f"FAIL: {exc}")
        return 1

    # --- A: shape -------------------------------------------------------------------------
    for i, r in enumerate(rules, start=2):
        where = f"row {i} {(r['source'], r['source_label'], r['item'])}"
        n = (r.get("observed_rows") or "").strip()
        if not n.isdigit() or int(n) <= 0:
            problems.append(f"{where}: observed_rows {n!r} is not a positive count")
        for col in ("issue", "evidence"):
            if not (r.get(col) or "").strip():
                problems.append(f"{where}: empty `{col}` -- a rule is a judgement the alias "
                                "table could not record, so the reasoning must travel with it")
        unit = r.get("unit") or ""
        if unit and unit not in SCOPE_UNITS.get(r["source"], set()):
            problems.append(f"{where}: unit scope {unit!r} is not a layer-B unit of "
                            f"{r['source']} ({sorted(SCOPE_UNITS.get(r['source'], set()))}) -- the "
                            "rule would select no row")

    # --- B: no overlap, no chains ---------------------------------------------------------
    def intersects(a, b):
        return a["y0"] <= b["y1"] and b["y0"] <= a["y1"]

    for i, a in enumerate(rules):
        for b in rules[i + 1:]:
            if a["source"] != b["source"] or a["item"] != b["item"] or not intersects(a, b):
                continue
            if matchlib.label_item_scopes_disjoint(a, b):
                continue   # e.g. tonnes vs ha: no row can satisfy both, so neither can decide it
            if a["source_label"] == b["source_label"]:
                problems.append(
                    f"overlapping rules on {(a['source'], a['source_label'], a['item'])}: "
                    f"{a['y0']}-{a['y1']} and {b['y0']}-{b['y1']} -- file order would decide")
            if a["correct_label"] == b["source_label"] or b["correct_label"] == a["source_label"]:
                problems.append(
                    f"chained rules on {(a['source'], a['item'])}: "
                    f"{a['source_label']!r}->{a['correct_label']!r} and "
                    f"{b['source_label']!r}->{b['correct_label']!r} overlap in years; the matcher "
                    "never chains, a consumer applying them in order would")

    # --- C: targets live, relabel lands on the recorded polity ----------------------------
    matcher = matchlib.Matcher(POLDB, ALIASES, verbose=False)
    span = {}
    with open(POLDB, newline="", encoding="utf-8") as fh:
        for p in csv.DictReader(fh):
            try:
                span[p["polity_code"]] = (int(p["start_year"]), int(p["end_year"]))
            except (KeyError, TypeError, ValueError):
                continue
    for r in rules:
        key = (r["source"], r["source_label"], r["item"], r["y0"], r["y1"])
        code = r["polity_code"]
        if code == matchlib.LABEL_ITEM_UNROUTED:
            for y in range(r["y0"], r["y1"] + 1):
                got = matcher.assign(r["correct_label"], None, r["source"], y)[0]
                if got is not None:
                    problems.append(
                        f"{key}: an UNROUTED rule's `{r['correct_label']}` resolves to {got} at "
                        f"{y} -- the rows would land there instead of leaving the panel")
                    break
                if matcher.assign(r["source_label"], None, r["source"], y)[0] is None:
                    problems.append(
                        f"{key}: `{r['source_label']}` already resolves to nothing at {y}, so "
                        "the UNROUTED rule is redundant")
                    break
            continue
        if code not in span:
            problems.append(f"{key}: polity_code {code} is not in the database")
            continue
        if code in matcher.dead_codes:
            problems.append(f"{key}: polity_code {code} is retired/superseded and receives no data")
            continue
        s, e = span[code]
        for y in range(r["y0"], r["y1"] + 1):
            got, _, how = matcher.assign(r["correct_label"], None, r["source"], y)
            # A year before the target begins is allowed ONLY when the corrected label reaches the
            # target through a `back_cast` alias -- the source reconstructs those years onto a
            # boundary drawn later (fao1952's USSR rye and 1937 population, 2026-09-24). Any other
            # uncovered year is still refused.
            if not matchlib.covers(s, e, y) and not (
                    got == code and how == "applied_alias_back_cast" and y < s):
                problems.append(f"{key}: {code} ({s}-{e}) does not cover {y}")
                break
            if got != code:
                problems.append(
                    f"{key}: `{r['correct_label']}` resolves to {got} at {y}, not the recorded "
                    f"{code} -- the relabel and the published polity_code disagree")
                break
            if matcher.assign(r["source_label"], None, r["source"], y)[0] == code:
                problems.append(
                    f"{key}: `{r['source_label']}` already resolves to {code} at {y}, so the rule "
                    "is redundant and hides whatever now routes the label there")
                break

    # --- D: ceiling -----------------------------------------------------------------------
    total = sum(
        int(str(r["observed_rows"]).strip())
        for r in rules
        if str(r.get("observed_rows") or "").strip().isdigit()
    )
    print(f"item-scoped label corrections: {len(rules)} rule(s) over {total} row(s) "
          f"(pinned {BASELINE_RULES} / {BASELINE_ROWS})")
    if len(rules) != BASELINE_RULES:
        problems.append(
            f"{len(rules)} rules against the pinned {BASELINE_RULES} -- "
            + ("a rule was deleted and its rows went back to the misfiled territory"
               if len(rules) < BASELINE_RULES else
               "raise BASELINE_RULES deliberately, with the new rule's evidence in its row"))
    if total != BASELINE_ROWS:
        problems.append(f"the rules cover {total} rows against the pinned {BASELINE_ROWS}; "
                        "update BASELINE_ROWS in the same change that moves them")
    scoped = sum(1 for r in rules if matchlib.label_item_rule_scope(r))
    print(f"  of which scoped on unit/indicator: {scoped} (pinned {BASELINE_SCOPED_RULES})")
    if scoped != BASELINE_SCOPED_RULES:
        problems.append(
            f"{scoped} unit/indicator-scoped rules against the pinned {BASELINE_SCOPED_RULES} -- "
            + ("a scope was blanked, so its rule now also relabels the rows the scope left alone "
               "(the rule and row counts cannot see this in CI)" if scoped < BASELINE_SCOPED_RULES
               else "raise BASELINE_SCOPED_RULES deliberately, with the scope's reason in `evidence`"))

    # --- G: offline end-to-end probes (runs in CI where layer B is absent) -----------------
    problems.extend(_check_offline_probes(matchlib, rules, matcher))

    # --- E/F: against layer B and the matcher's output, where present ----------------------
    import extdata
    if not os.path.exists(extdata.LAYER_B):
        print(f"SKIP arms E/F: layer B absent ({extdata.LAYER_B}); scope and routing are "
              "checked on a maintainer's machine, not here")
    else:
        import pandas as pd
        lb = extdata.load_layer_b()
        # Vocabulary over EVERY row, aggregates included (fao1952's `1000000 hectares` is on
        # aggregate rows only), since that is the whole set a scope could ever be compared with.
        for src in sorted({r["source"] for r in rules}):
            got = set(lb.loc[lb["source"] == src, "unit"].dropna())
            if got != SCOPE_UNITS.get(src, set()):
                problems.append(
                    f"layer B's `unit` vocabulary for {src} is {sorted(got)}, SCOPE_UNITS pins "
                    f"{sorted(SCOPE_UNITS.get(src, set()))} -- re-measure it")
        lb = lb[~lb["is_aggregate"]]
        try:
            _, hit, per_rule = matchlib.apply_label_item_corrections(lb, rules)
        except ValueError as exc:
            # The matcher refuses overlapping rules too; arm B has already named them, so report
            # and stop here rather than letting the refusal hide the rest of the findings.
            problems.append(f"arms E/F not run: the matcher refuses the table ({exc})")
            hit = None
    if os.path.exists(extdata.LAYER_B) and hit is not None:
        for k, r in enumerate(rules):
            key = (r["source"], r["source_label"], r["item"], r["y0"], r["y1"])
            obs_s = str(r.get("observed_rows") or "").strip()
            if obs_s.isdigit() and per_rule[k] != int(obs_s):
                problems.append(f"{key}: selects {per_rule[k]} layer-B row(s), the table records "
                                f"{r['observed_rows']} -- re-verify against the rebuilt panel")
        moved = lb[hit]
        for k, r in enumerate(rules):
            mine = moved[(moved["source"] == r["source"]) & (moved["country"] == r["source_label"])
                         & (moved["item"] == r["item"])]
            for col, val in matchlib.label_item_rule_scope(r).items():
                mine = mine[mine[col] == val]
            if not mine.empty:
                periods = mine["period"] if "period" in mine.columns else pd.Series(None, index=mine.index)
                mine = mine[pd.Series([
                    matchlib.label_item_rule_covers(r, y, pp)
                    for y, pp in zip(pd.to_numeric(mine["year"], errors="coerce"), periods)
                ], index=mine.index, dtype=bool)]
            if mine.empty:
                continue
            there = lb[(lb["source"] == r["source"]) & (lb["country"] == r["correct_label"])
                       & (lb["item"] == r["item"]) & ~hit]
            # `period` is part of the cell: a 1934-1938 average and a dated row are different cells
            # (pandas matches NaN to NaN on a merge key, so two dated rows still pair on year alone).
            clash = mine.merge(there, on=["unit", "year", "period"], how="inner")
            if len(clash):
                problems.append(
                    f"{(r['source'], r['source_label'], r['item'])}: {len(clash)} relabelled row(s) "
                    f"land on a (unit, year) cell `{r['correct_label']}` already carries, e.g. "
                    f"{clash[['unit', 'year']].iloc[0].tolist()} -- a double count")
        if os.path.exists(MATCHED):
            m = pd.read_parquet(MATCHED)
            if "source_label_raw" not in m.columns:
                problems.append("matched_rows.parquet has no `source_label_raw`; re-run "
                                "01_match_and_findings.py")
            else:
                routed = 0
                for r in rules:
                    sel = m[(m["source"] == r["source"]) & (m["source_label_raw"] == r["source_label"])
                            & (m["item"] == r["item"]) & (m["country"] == r["correct_label"])]
                    for col, val in matchlib.label_item_rule_scope(r).items():
                        sel = sel[sel[col] == val]
                    # A boolean SERIES, not a list: an empty list would select no COLUMNS.
                    sel = sel[pd.Series([matchlib.label_item_rule_covers(r, y, pp) for y, pp in
                                         zip(pd.to_numeric(sel["year"], errors="coerce"),
                                             sel["period"])], index=sel.index, dtype=bool)]
                    routed += len(sel)
                    if r["polity_code"] == matchlib.LABEL_ITEM_UNROUTED:
                        wrong = sel[sel["whep_code"].notna()]
                    else:
                        wrong = sel[sel["whep_code"] != r["polity_code"]]
                    if len(wrong):
                        problems.append(
                            f"{(r['source'], r['source_label'], r['item'])}: {len(wrong)} relabelled "
                            f"row(s) in matched_rows.parquet sit on "
                            f"{sorted(wrong['whep_code'].fillna('(none)').unique())}, not {r['polity_code']}")
                print(f"  matched_rows.parquet: {routed} relabelled row(s) found")
                if routed != total:
                    problems.append(f"matched_rows.parquet carries {routed} relabelled rows, the "
                                    f"table {total} -- stale; re-run 01_match_and_findings.py")
                problems.extend(check_layer_b_alignment(lb, m))

    if problems:
        print(f"\nFAIL: {len(problems)} problem(s)\n")
        for p in problems:
            print("  " + p)
        return 1
    print("\nPASS: every item-scoped relabel is unambiguous, lands on a live polity, and is needed")
    return 0


def _same(a, b):
    """Row-wise equality with missing == missing (build.R's same_or_both_na)."""
    a = a.astype(object).reset_index(drop=True)
    b = b.astype(object).reset_index(drop=True)
    an, bn = a.isna(), b.isna()
    return (an & bn) | (~an & ~bn & (a.map(str) == b.map(str)))


def check_layer_b_alignment(lb, m):
    """Arm F, alignment: what build.R's validate_alignment() checks, so it fails here first."""
    if len(lb) != len(m):
        return [f"matched_rows.parquet has {len(m)} rows, layer B {len(lb)} non-aggregate -- the "
                "harmonized build cannot align them"]
    out = []
    relabelled = ~_same(m["country"], m["source_label_raw"])
    pairs = [(c, c, None) for c in ("source", "year", "item", "unit")]
    pairs += [("country", "source_label_raw", None), ("iso3c", "iso3c", ~relabelled)]
    for theirs, mine, keep in pairs:
        bad = ~_same(lb[theirs], m[mine])
        if keep is not None:
            bad &= keep.values
        if int(bad.sum()):
            out.append(f"matched_rows.parquet `{mine}` differs from layer B `{theirs}` on "
                       f"{int(bad.sum())} row(s) -- the harmonized build would stop (or join values "
                       "to the wrong rows)")
    print(f"  matched_rows.parquet: {'aligned with' if not out else 'MISALIGNED against'} layer B "
          f"({int(relabelled.sum())} relabelled row(s), iso3c compared on the rest)")
    return out


if __name__ == "__main__":
    raise SystemExit(main())
