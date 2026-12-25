---
source_slug: eurostat-gisco-countries
title: "Eurostat GISCO Countries 2024 (1:1 million, EPSG:4326)"
author: European Commission, Eurostat (GISCO)
year: 2024
version: "2024-01M"
url: https://gisco-services.ec.europa.eu/distribution/v2/countries/geojson/CNTR_RG_01M_2024_4326.geojson
license: "European Commission reuse policy (aligned with CC BY 4.0; attribution: Eurostat GISCO)"
access_date: 2026-12-23
type: dataset
coverage: Present-day global country and territory boundaries (263 ISO3-coded polygons at 1:1 million scale, EPSG:4326)
---

# Eurostat GISCO Countries 2024 (1:1 million)

## Why it was ingested

Registered to resolve issue #570 small-territory polygon overstatements where `cshapes-europe` (Liechtenstein, 14-vertex outline measuring 177.10 km² vs 160.5 km², +10.3%) or `gadm-4.1-adm0` (British Virgin Islands +9.8%, Seychelles +7.3%, Nauru +4.9%) significantly overstated land area through coarse boundaries, inflated island coastlines, enclosed atoll lagoons, or coastal fringing reefs.

## What it adds

- Single-file global dataset registered as `eurostat-gisco-countries` in `scripts/sources.yaml`, keyed by `ISO3_CODE`, fetched by `scripts/sources/eurostat-gisco-countries/fetch.sh`.
- Polities updated to `eurostat-gisco-countries` in issues #570 and #143:
  - `AND-1800-2025` (Andorra, `ISO3_CODE = AND`): 466.12 km² raw, 460.75 km² shipped vs 468 km² official (467.63 km², -0.32% raw / -1.47% shipped; replaces coarse 13-vertex `cshapes-europe/232` at 498.17 km², +6.53%, issue #143).
  - `LIE-1800-2025` (Liechtenstein, `ISO3_CODE = LIE`): 160.09 km² raw, 161.04 km² shipped vs 160 km² stated (160.5 km² official; +0.65% / +0.33%), also cutting neighbor overlap with `AUT-1919-2025` + `CHE-1800-2025` from 15.61 km² to 9.78 km² (and to 0.00 km² via neighbor carving in issue #143).
  - `VGB-1800-2025` (British Virgin Islands, `ISO3_CODE = VGB`): 153.85 km² raw, 153.75 km² shipped vs 153 km² stated (151–153 km² official; +0.49% / +1.82%).
  - `SYC-1903-2025` (Seychelles, `ISO3_CODE = SYC`): 463.45 km² raw, 463.05 km² shipped vs 455 km² stated (455–459 km² official; +1.77% / +0.88%).
  - `NRU-1888-2025` (Nauru, `ISO3_CODE = NRU`): 20.94 km² raw, 20.93 km² shipped vs 21 km² stated (-0.33%).

## Known limitations

- **Modern 2024 vintage:** like GADM 4.1, GISCO Countries carries present-day borders only; historical spans relying on it require independent evidence that territorial extent was unchanged across the polity's window.
- **1:1 million scale still omits very small features or fills narrow marine sounds:** for Bermuda (`BMU`), GISCO 01M still fills Harrington Sound (`holes=0`, 60.46 km², +12.0% vs 54 km²), so Bermuda uses `geoboundaries-6.0-adm0` instead. For Gibraltar (`GIB`), GISCO 01M measures 5.98 km² (-12.0% vs 6.8 km²), omitting modern western and airport land reclamations, so Gibraltar remains on `gadm-4.1-adm0` (7.15 km², +5.1%).
- **Atoll territories vary:** Tokelau (`TKL`, 213.7 km²) encloses whole atoll lagoons in GISCO 01M and must not be migrated to this source.
