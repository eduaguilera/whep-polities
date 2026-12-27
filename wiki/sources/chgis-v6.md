---
source_slug: chgis-v6
title: "China Historical Geographic Information System (CHGIS), Version 6"
author: Fairbank Center for Chinese Studies (Harvard University) and Center for Historical Geographical Studies (Fudan University)
publisher: Harvard University and Fudan University (distributed via Harvard Dataverse)
year: 2016
license: Free for academic research (no commercial use, resale, or redistribution permitted; © 2016 CHGIS, Fairbank Center for Chinese Studies, Harvard University and Center for Historical Geographical Studies, Fudan University)
url: https://chgis.fas.harvard.edu/data/chgis/v6/
dataset_url: https://dataverse.harvard.edu/dataverse/chgis_v6
access_date: '2026-12-27'
type: dataset
coverage: Imperial China administrative divisions (provinces, prefectures, counties, and historical placenames), 222 BCE–1911 CE, plus 1820, 1911, and 1990 benchmark time slices
---

# China Historical Geographic Information System (CHGIS), Version 6 (2016)

Sixth version (published **December 2016**) of the China Historical Geographic
Information System (CHGIS), produced jointly by the Fairbank Center for Chinese
Studies of Harvard University and the Center for Historical Geographical
Studies at Fudan University and distributed via Harvard Dataverse. Registered
in `scripts/sources.yaml` as machine polygon source `chgis-v6` (with fetcher
`scripts/sources/chgis-v6/fetch.sh`).

Recommended citation from the official CHGIS Version 6 release page
(`https://chgis.fas.harvard.edu/data/chgis/v6/`):

> CHGIS, Version: 6. © Fairbank Center for Chinese Studies of Harvard
> University and the Center for Historical Geographical Studies at Fudan
> University, 2016.

## Why it was ingested

Qing-era Chinese external and internal provincial/prefectural boundaries prior
to the 1911 Xinhai Revolution — spanning the 1850–1911 WHEP window (including
Qing provinces, Taiwan prior to 1895, Manchuria, Xinjiang, and prefectural
divisions) — fall largely outside modern GADM layers and predate CShapes 2.0's
1886 start; registering CHGIS v6 gives `scripts/sources.yaml`'s `chgis-v6`
entry a first-class readable source record with verified scope, licensing, and
caveats.

## What it adds

### release-layers-and-design

Verified directly from the official CHGIS v6 release page
(`https://chgis.fas.harvard.edu/data/chgis/v6/`) and database design
documentation (`https://chgis.fas.harvard.edu/pages/database`):

- **Time Series Data (222 BCE–1911 CE):** Continuous temporal database tracking
  administrative unit creations, abolitions, boundary changes, name changes,
  and hierarchical parent-child shifts across Chinese dynastic history, with v6
  specifically updating county and prefecture time-series layers.
- **Benchmark Time Slices:** Ready-to-use snapshot shapefiles for **1820**
  (high-Qing baseline, e.g., `v6_1820_pref_pgn_utf.shp` referenced in
  `scripts/sources.yaml` with fields `NAME_PY`, `BEG_YR`, `END_YR`), **1911**
  (late-Qing boundary snapshot at the end of the empire), and **1990** (modern
  PRC comparison slice).
- **Administrative hierarchy and toponymy:** Encodes Chinese administrative
  placenames as separate toponym + feature-type components (provinces,
  prefectures, counties, and lower-level settlements), supporting historical
  gazetteer lookups and hierarchical containment verification across Imperial
  China.

### whep-boundary-relevance

- **1820 and 1911 Qing baselines:** Useful for verifying late-Qing provincial
  extents, prefectural jurisdictions, and the contrast between 1820 imperial
  frontiers (prior to the 1858 Aigun, 1860 Peking, 1881 St. Petersburg, and
  1895 Shimonoseki cessions documented in
  [us-state-ibs064-1978](us-state-ibs064-1978.md)) and the 1911 Qing extent.
- **Subnational China verification:** Provides a primary historical GIS
  reference for distinguishing Imperial provincial jurisdictions from
  post-1911 Republican and PRC provincial reorganizations.

## Known limitations

1. **1911 dynastic cutoff for historical time series.** CHGIS historical time
   series terminate at the fall of the Qing dynasty in 1911 (aside from the
   1990 reference slice); Republican-era (1912–1949) boundaries — including
   Manchukuo (`MAN-1932-1945`), Outer Mongolia (`MNG`), Tibet (`TIB-1913-1950`),
   and wartime partitions — require other sources.
2. **Non-commercial / no-redistribution license.** The official CHGIS v6
   release page states: "free for academic research, no commercial use, resale,
   or redistribution permitted." Raw CHGIS shapefiles must never be committed
   to git and are fetched locally via `scripts/sources/chgis-v6/fetch.sh`.
3. **Outer frontier precision.** Core China proper (provinces, prefectures,
   and counties) is modeled with high historical-gazetteer precision, whereas
   peripheral Qing frontier territories (Tibet, Outer Mongolia, western
   Xinjiang, and tributary borderlands) carry coarser administrative boundary
   representations than demarcated modern international frontiers.
4. **No live polity bindings currently active.** Although `chgis-v6` is
   registered in `scripts/sources.yaml`, zero live rows in
   `data/final/polities_database.csv` currently bind directly to `chgis-v6` as
   of 2026-12-27.

[CHGIS Version 6 Release Page](https://chgis.fas.harvard.edu/data/chgis/v6/) ·
[CHGIS v6 on Harvard Dataverse](https://dataverse.harvard.edu/dataverse/chgis_v6)
