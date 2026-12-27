---
source_slug: cow-territorial-change-v6
title: "Correlates of War Territorial Change Dataset, 1816–2018 (Version 6)"
author: Jaroslav Tir, Philip Schafer, Paul F. Diehl, and Gary Goertz (hosted by Steven V. Miller, Correlates of War Project, Clemson University)
journal: "Article of record: Conflict Management and Peace Science 16(1), 89–97 (1998)"
year: 2019
license: Free for academic and non-commercial research use (Correlates of War Project data distribution; cite version 6 and Tir et al. 1998)
url: https://correlatesofwar.org/data-sets/territorial-change/
dataset_url: https://correlatesofwar.org/wp-content/uploads/terr-changes-v6.zip
zip_sha256: 849341106d5536d0ded0c83a0fedf76e107161fd4d6e84b58c3e02a00729600e
zip_bytes: 261434
access_date: '2026-12-27'
type: dataset
coverage: Global peaceful and violent territorial transfers involving at least one COW nation-state, 1816–2018 (842 coded events in tc2018.csv; 581 events in 1850–1960)
---

# Correlates of War Territorial Change Dataset, 1816–2018 (v6)

Sixth release (published **25 March 2019**) of the Correlates of War (COW)
Territorial Change Dataset, originally documented in Jaroslav Tir, Philip
Schafer, Paul F. Diehl, and Gary Goertz (1998), "Territorial Changes,
1816–1996: Procedures and Data," *Conflict Management and Peace Science* 16:
89–97 (building on Goertz and Diehl 1992), and hosted by Steven V. Miller
(Clemson University) under the COW Data Hosting Program. Inspected directly
from the official release archive (`terr-changes-v6.zip`, 261,434 bytes,
SHA-256 `849341106d5536d0ded0c83a0fedf76e107161fd4d6e84b58c3e02a00729600e`).

## Why it was ingested

The COW Territorial Change Dataset is the canonical quantitative event list of
post-1816 interstate and colonial territorial transfers — and one of the
primary upstream inputs cited by [cshapes-2.0](cshapes-2.0.md#coding-changes)
(which explicitly dropped 138 sub-100 × 100 km events recorded here).
Registering v6 lets WHEP polity pages audit transfer dates, procedures, and
transferred areas (especially sub-10,000 km² border adjustments and pre-1886
transfers absent from CShapes 2.0) against an independent structured ledger.

## What it adds

### archive-contents-and-schema

Verified directly from `terr-changes-v6.zip`:

- **`tc2018.csv` (50,174 bytes) and `tc2018.xls` (160,768 bytes):** **842
  coded territorial change rows** spanning event years **1816–2015** within
  the 1816–2018 release window, including **581 events during 1850–1960**.
  Columns: `year`, `month`, `gainer`, `gaintype`, `procedur`, `entity`,
  `contgain`, `area`, `pop`, `portion`, `loser`, `losetype`, `contlose`,
  `entry`, `exit`, `number`, `indep`, `conflict`, `version`.
- **`tcmanual.pdf` (113,741 bytes):** Official coding manual defining inclusion
  criteria, variable codes, missing-value sentinel (`-9`), and version update
  appendices (v3.0 in 2000, v4.0 in January 2010, v4.01 in April 2010).
- **`Entities.pdf` (131,688 bytes):** Master list of coded political entities
  (states, colonies, dependencies, and possessions) using COW entity numbers.

### coding-rules-and-procedures

Verified directly from `tcmanual.pdf`:

- **Six territorial-change procedures (`procedur`):** (1) **Conquest** (armed
  force as primary agent, or total forced cession), (2) **Annexation**
  (unilateral extension of sovereignty), (3) **Cession** (partial transfer via
  treaty, plebiscite, purchase, compensation, or postwar settlement), (4)
  **Secession** (dissolution or breakaway), (5) **Unification** (merger of two
  or more entities into a new polity), and (6) **Mandated territory** (entity
  placed under another power's mandate administration).
- **Area and population fields:** Records `area` in square kilometers for every
  territorial change (with `1` entered for very small transfers; `pop` carries
  `-9` when unavailable) and `portion` (`1` if the entire entity transferred,
  `0` if partial), allowing direct materiality screening against WHEP's 5%
  border-split rule (WP-P2).
- **Wartime rule:** Transient conquests during ongoing wars are excluded unless
  formalized permanently after hostilities end, matching CShapes 2.0's postwar
  convention.

## Known limitations

1. **COW nation-state participation requirement.** As `tcmanual.pdf` (p. 1)
   states, the spatial domain is restricted to territorial transfers involving
   at least one **COW state-system member** (see
   [cow-state-system-v2024](cow-state-system-v2024.md)). Changes entirely
   outside the COW system (such as the secession of the United Provinces of
   Central America from Mexico, or transfers solely between precolonial polities
   or non-COW entities) are excluded.
2. **Polar regions excluded.** `tcmanual.pdf` (p. 1) explicitly excludes areas
   north of the Arctic Circle and south of the Antarctic Circle.
3. **Tabular event catalog, not polygon geometry.** The dataset supplies
   attributes (gainer, loser, date, procedure, area, population) without GIS
   boundaries; spatial validation still requires historical polygons or primary
   delimitation maps.
4. **Manual text lags v6 data.** `tcmanual.pdf` inside the v6 zip retains v4.01
   header text ("1816–2008"), even though `tc2018.csv` extends through the
   1816–2018 v6 release window.
5. **Missing values coded `-9`.** Unrecorded months, populations, or
   inapplicable fields use `-9` rather than `NA`; treat negative values as
   missing sentinels when screening rows.

[COW Territorial Change Dataset (v6)](https://correlatesofwar.org/data-sets/territorial-change/) ·
[Official v6 Release ZIP](https://correlatesofwar.org/wp-content/uploads/terr-changes-v6.zip)
