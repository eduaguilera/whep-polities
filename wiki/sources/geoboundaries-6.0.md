---
source_slug: geoboundaries-6.0
title: "geoBoundaries Global Database of Political Administrative Boundaries (gbOpen v6.0.0)"
author: "Daniel Runfola, Austin Anderson, Heather Baier, Matt Crittenden, Elizabeth Dowker, Sydney Fuhrig, et al. (William & Mary geoLab)"
year: 2020
version: "gbOpen v6.0.0"
url: https://www.geoboundaries.org/
doi: 10.1371/journal.pone.0231866
license: "CC BY 4.0 (Bermuda ADM0 feature; underlying Sentinel-2 10m land cover processing by IMB)"
access_date: 2026-12-23
type: dataset
coverage: Present-day open-license national administrative boundaries (ADM0), fetched per ISO3 country from pinned v6.0.0 commit 9469f09592ced973a3448cf66b6100b741b64c0d
---

# geoBoundaries (gbOpen v6.0.0)

## Why it was ingested

Registered to resolve Bermuda's +25.6% area overstatement in issue #570 (`BMU-1684-1968` and `BMU-1968-2025`). Both GADM 4.1 adm0 (68.06 km², +26.0%) and Eurostat GISCO 01M 2024 (60.46 km², +12.0%) fill Bermuda's enclosed marine sounds and harbours — notably Harrington Sound (+5.32 km² as solid land with zero interior holes), Somerset/Sandys bays, Hamilton Harbour inlets, and St. George's Harbour — as dry land.

## What it adds

- Per-country ADM0 extract registered as `geoboundaries-6.0-adm0` in `scripts/sources.yaml`, keyed by `shapeGroup` (ISO3), fetched and packaged into `data/geodata/geoboundaries-6.0/gbopen_adm0.gpkg` by `scripts/sources/geoboundaries-6.0/fetch.sh` from immutable `wmgeolab/geoBoundaries` commit `9469f09592ced973a3448cf66b6100b741b64c0d` (v6.0.0).
- Polities updated to `geoboundaries-6.0-adm0` in issue #570:
  - `BMU-1684-1968` (British Crown Colony of Bermuda, `shapeGroup = BMU`): 51.83 km² raw, 51.68 km² shipped vs 54 km² stated (53.2 km² official land area; -4.3% / -2.9%).
  - `BMU-1968-2025` (Bermuda, `shapeGroup = BMU`): same land-only polygon (51.68 km² shipped, down from 67.83 km²; removes 16.15 km² of enclosed marine water).
- Primary reference: Runfola et al. (2020), "geoBoundaries: A global database of political administrative boundaries", *PLOS ONE* 15(4): e0231866, doi:10.1371/journal.pone.0231866.

## Known limitations

- **Modern 2021 land-cover vintage:** Bermuda's `gbOpen` v6.0.0 ADM0 polygon is derived from 2021 Sentinel-2 10m land cover excluding water (`gridcode = 1`), so historical spans (`BMU-1684-1968`) remain `polygon_status: proxy`.
- **Small inland ponds excluded:** excluding all 10m water pixels removes ~1.5–2.3 km² of small inland marshes/ponds and narrow coastal edges relative to the 53.2–54 km² gazetteer figure (-2.8% to -4.3%), and on other territories (e.g., `VGB` Flamingo Pond on Anegada, 142.3 km² vs 151–153 km²; `GIB` 6.30 km² vs 6.8 km²) this under-measures relative to GISCO or GADM. Therefore each territory is evaluated individually rather than migrated wholesale.
