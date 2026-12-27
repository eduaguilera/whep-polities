---
source_slug: newberry-ahcb
title: "Atlas of Historical County Boundaries (AHCB)"
author: John H. Long (editor and historical compiler), Peggy Tuck Sinko (associate editor and historical compiler), Gordon DenBoer, Emily R. Kelley, Laura Rico-Beck, et al. (Dr. William M. Scholl Center for American History and Culture / Hermon Dunlap Smith Center for the History of Cartography, The Newberry Library)
publisher: The Newberry Library, Chicago, Illinois
year: 2012
license: Creative Commons CC0 1.0 Universal (Public Domain Dedication)
url: https://publications.newberry.org/ahcb/
access_date: '2026-12-27'
type: dataset
coverage: United States (all 50 states, historical territories, and District of Columbia), colonial era through 2000 (national historical states and territories GIS files span 1783–2000)
---

# Atlas of Historical County Boundaries (Newberry Library, 1783–2000)

Authoritative digital historical GIS and statutory chronology documenting every
creation, boundary adjustment, renaming, attachment, and extinction of U.S.
counties, states, and territories across all 50 states and the District of
Columbia from the colonial era through 2000, compiled at The Newberry Library
in Chicago (supported by the National Endowment for the Humanities; all 50
states completed in **2010**, national data files contributed in **2012**,
and web platform rebuilt in summer 2025). The AHCB is also the underlying
spatial data source redistributed by the rOpenSci `USAboundaries` R package
(registered as polygon source `usaboundaries-newberry` in
`scripts/sources.yaml`).

## Why it was ingested

Nineteenth-century U.S. territorial reorganizations — including the creation
and reshaping of western territories and states across 1850–1912 (Kansas,
Nebraska, Dakota, Colorado, Montana, Idaho, Wyoming, Utah, New Mexico,
Arizona, Washington, Oklahoma, Alaska, and Hawaii) — cannot be accurately
represented by modern GADM state polygons alone. Several U.S. territorial
polity pages (e.g., `USA-CO-1861-1876`, `USA-ID-1868-1890`,
`USA-MT-1864-1889`, `USA-NE-1863-1867`, `USA-NM-1863-1912`,
`USA-UT-1868-1896`, `USA-WA-1863-1889`, `USA-WY-1868-1890`) already point to
the Newberry Atlas (`usaboundaries-newberry`) as the year-stamped reference;
registering this source record documents its statutory methodology, CC0
licensing, and download structure.

## What it adds

### data-scope-and-methodology

Verified directly from the official Newberry Library AHCB pages
(`/ahcb/about` and `/ahcb/download`):

- **Primary evidentiary basis:** Built directly from official colonial,
  territorial, and state **session laws** rather than secondary summary maps,
  recording exact statutory effective dates for each boundary change.
- **Historical units tracked:** Every county in the 50 U.S. states and the
  District of Columbia, plus non-county areas, temporary attachments of
  unorganized regions to organized counties, unsuccessful authorizations, and
  **U.S. Historical States & Territories (1783–2000)**.
- **Deliverables per state and nationally:** Dated boundary-change GIS
  shapefiles (full ungeneralized resolution plus generalized versions at
  `0.0001°` [~1:25,000], `0.001°`, `0.01°`, and `0.05°` tolerances), KMZ
  files, chronological text narratives citing session-law chapters/dates, and
  FGDC-compliant metadata.
- **Open licensing:** Released under **Creative Commons CC0 1.0 Universal
  (Public Domain Dedication)**, permitting unrestricted academic, commercial,
  and derivative reuse without permission requirements.

### whep-boundary-relevance

- **Territorial-era state boundaries (1850–1912):** Supplies day-exact U.S.
  state and territory polygons needed to distinguish shifting territorial
  footprints (such as pre-1868 Dakota/Wyoming/Nebraska/Utah adjustments and
  the 1882 Niobrara/Keya Paha transfer to Nebraska) from modern state borders.
- **National acquisitions and statehood dates:** Tracks national expansion
  from 1783 through the admissions of Alaska and Hawaii (1959), providing
  direct statutory verification for U.S. national and subnational WHEP polity
  chains (`USA-*`, `ALK-*`).

## Known limitations

1. **Project closed at 2000 (national release 2012).** The Newberry Library
   states on `/ahcb/about` that the Atlas project is closed and receives no
   further boundary updates or error corrections; post-2000 U.S. county or
   census-area changes require IPUMS NHGIS or U.S. Census TIGER/Line.
2. **United States only (50 states + D.C.).** Overseas U.S. insular
   possessions (Puerto Rico, U.S. Virgin Islands, Guam, American Samoa,
   Philippines 1898–1946, Trust Territory of the Pacific Islands) are outside
   the Atlas's 50-state + D.C. scope.
3. **Statutory vs. surveyed line discrepancies.** Because polygons follow
   enacted session laws, minor historical surveying errors or interstate
   boundary disputes later settled by U.S. Supreme Court decrees may differ
   slightly from contemporaneous de facto local administration.
4. **No live direct bindings yet via `usaboundaries-newberry`.** Although
   `scripts/sources.yaml` and `scripts/sources/usaboundaries-newberry/fetch.R`
   register the `USAboundaries` wrapper, zero live rows in
   `data/final/polities_database.csv` currently bind directly to
   `usaboundaries-newberry` as of 2026-12-27.

[Atlas of Historical County Boundaries Portal](https://publications.newberry.org/ahcb/) ·
[About the Atlas & CC0 License](https://publications.newberry.org/ahcb/about) ·
[National & State GIS Downloads](https://publications.newberry.org/ahcb/download)
