---
source_slug: fishstat-production-2026-1
title: FAO FishStat Global Fisheries and Aquaculture Production, release 2026.1.0
author: Food and Agriculture Organization
publisher: Food and Agriculture Organization
year: 2026
type: dataset
coverage: Global, 1950-2024 (249 countries and territories)
access_date: '2026-12-25'
url: https://www.fao.org/fishery/static/Data/GlobalProduction_2026.1.0.zip
---

# FAO FishStat Global Fisheries and Aquaculture Production, release 2026.1.0

## Why it was ingested

Primary documentary source for the 23 pre-independence FAO FishStat Global Production reporting series (1950 to 1960, 4.62 Mt live weight) surfaced by `eduaguilera/whep#1577`.

## What it adds

Archive `GlobalProduction_2026.1.0.zip` (published 2026-03-30; MD5 `201e6f8ba6a996741a9171b8c4b31d5c`, SHA256 `90aee535410b3e6c7e9456073564d08c6ca5e2e204632d922e571de29c5e3045`) carries `Global_production_quantity.csv` (1,159,616 rows; 1,132,117 live-weight mass rows `MEASURE = Q_tlw`), `CL_FI_COUNTRY_GROUPS.csv`, `NOTES_CAPTURE_COUNTRY_En.html`, `NOTES_AQUACULTURE_COUNTRY_En.html`, and `META_GLOBAL_PRODUCTION_EN.pdf`.

Country-scope definitions verified directly from `NOTES_CAPTURE_COUNTRY_En.html`, `NOTES_AQUACULTURE_COUNTRY_En.html`, and `Global_production_quantity.csv` include the following territories.

### tanzania-mainland

Both `NOTES_CAPTURE_COUNTRY_En.html` and `NOTES_AQUACULTURE_COUNTRY_En.html` state for `UNITED REPUBLIC OF TANZANIA` (UN code 834) that data refer only to mainland Tanzania and exclude Zanzibar Island, which is reported separately under UN code 836 (`UNITED REPUBLIC OF TANZANIA, ZANZIBAR`). Measured capture totals confirm zero drop in mainland marine catches when Zanzibar capture begins in 2000 (54,750 t in 1999 vs 56,264 t in 2000 alongside 17,922 t for Zanzibar), corroborating Jacquet and Zeller (2007) and Jacquet et al. (2010). For 1950 to 1960, UN code 834 matches mainland Tanganyika (`TAN-1922-1964`) exclusively.

### single-territory-colonial-predecessors

In `Global_production_quantity.csv`, neighboring and constituent territories are reported as separate series from 1950 onward, establishing 1-to-1 territorial scope for the following pre-transition colonial predecessors.

- `Democratic Republic of the Congo` (UN 180, 1950 to 1959, 55 `Q_tlw` rows, 858,100 t) maps to `COD-1910-1960` because Rwanda (UN 646) and Burundi (UN 108) report separately from 1950.
- `Mali` (UN 466, 1950 to 1959, 80 `Q_tlw` rows, 680,000 t) maps to `MLI-1944-1960` (100% inland Area 01; Senegal UN 686 and all other AOF territories report separately from 1950, including 1959).
- `Mauritania` (UN 478, 1950 to 1959, 90 `Q_tlw` rows, 118,000 t) maps to `MRT-1944-1960` (post-1944 Hodh boundary; all other AOF territories report separately from 1950).
- `Sudan [former]` (UN 736, 1950 to 1955, 18 `Q_tlw` rows, 74,100 t) maps to `SUD-1934-1956` (Egypt UN 818 reports separately from 1950; South Sudan UN 728 starts 2012).
- `Zambia` (UN 894, 1950 to 1952, 3 `Q_tlw` rows, 35,000 t) maps to `NRH-1911-1953` (Zimbabwe UN 716 and Malawi UN 454 report separately from 1950).
- `Togo` (UN 768, 1950 to 1959, 120 `Q_tlw` rows, 33,400 t) maps to `FTO-1920-1960` (Ghana UN 288 reports separately from 1950; French Togoland shares the exact footprint of `TGO-1960-2025`).
- `Lao People's Democratic Republic` (UN 418, 1950 to 1953, 4 `Q_tlw` rows, 32,000 t) maps to `LAO-1893-1954` (Cambodia UN 116 and Viet Nam UN 704 report separately from 1950).
- `Malawi` (UN 454, 1950 to 1952, 9 `Q_tlw` rows, 30,000 t) maps to `MWI-1891-1953` (Zambia UN 894 and Zimbabwe UN 716 report separately from 1950).
- `Netherlands Antilles [former]` (UN 530, 1950 to 1960, 23 `Q_tlw` rows, 5,900 t) maps to `ANT-1816-1961` (Aruba UN 533 reports separately from 1950; `ANT-1816-1961` excludes Aruba and matches `ANT-1961-2010`).
- `Suriname` (UN 740, 1950 to 1953, 9 `Q_tlw` rows, 5,180 t) maps to `SUR-1886-1954` (identical footprint to `SUR-1954-1975`).
- `Libya` (UN 434, 1950, 9 `Q_tlw` rows, 2,313 t) maps to `LBY-1949-1951` (no separate Cyrenaica, Tripolitania, or Fezzan reporters; identical footprint to `LBY-1951-2025`).
- `Micronesia (Federated States of)` (UN 583, 1950 to 1977, 268 `Q_tlw` rows, 20,403 t total, 1,700 t in 1950 to 1960) maps to `CAR-1945-1978` (`NOTES_CAPTURE_COUNTRY_En.html` states Yap, Truk, Pohnpei, and Kosrae; Palau UN 585, Marshall Islands UN 584, and Northern Mariana Islands UN 580 report separately; UN 582 TTPI carries zero rows).
- `Palau` (UN 585, 1950 to 1952, 9 `Q_tlw` rows, 900 t) maps to `PLW-1914-1953` (prior to the April 1953 Woleai district transfer to `PLW-1953-2025`; UN 582 TTPI carries zero rows).
- `Northern Mariana Islands` (UN 580, 1950 to 1985, 281 `Q_tlw` rows, 4,710 t total, 400 t in 1950 to 1960) maps to `MNP-1899-1986` (`NOTES_CAPTURE_COUNTRY_En.html` states Marianas Islands except Guam UN 316; UN 582 TTPI carries zero rows).
- `Western Sahara` (UN 732, 1950 to 1957, 24 `Q_tlw` rows, 0 t) maps to `SWA-1912-1958` (Rio de Oro and Saguia el-Hamra, direct predecessor of `ESH-1958-1975`).

### unaliased-aggregates-and-residuals

Seven pre-1961 unresolved series are deliberately retained unaliased under WP-P1 through WP-P5 because they represent multi-territory colonial aggregates, non-existent polities, or non-territorial residuals.

- `Malaysia` (UN 458, 1950 to 1956, 889,128 t) explicitly includes Peninsular Malaysia, Sabah, and Sarawak per `NOTES_CAPTURE_COUNTRY_En.html` (2.50x `MYS-1946-1957`).
- `Morocco` (UN 504, 1950 to 1955, 772,800 t) includes continuous Area 37 Mediterranean landings (5,000 to 8,700 t/yr) from Northern Spanish Morocco and Tangier, exceeding `MAR-1911-1956`.
- `Cameroon` (UN 120, 1950 to 1959, 383,900 t) lacks source documentation disambiguating French Cameroon (`FCM-1920-1960`) from Southern Cameroons (`CMR-1961-2025` scope) or `BFCM-1920-1960`.
- `Somalia` (UN 706, 1950 to 1959, 73,200 t) lacks source documentation disambiguating Italian Somaliland (`ITS-1908-1960`) from combined British and Italian Somaliland (`SOMBI-1908-1960`).
- `Ethiopia PDR [former]` (UN 230, 1950 to 1951, 6,000 t) reports exclusively Area 51 Red Sea marine landings while `ETH-1941-1952` was landlocked prior to the September 1952 federation with Eritrea (`ERI-1889-1952`).
- `British Indian Ocean Territory [former]` (UN 086, 1950 to 1960, 0 t; 382 t in 2002 to 2018) had no distinct territory before November 1965 and has no `IOT-*` polity row; Mauritius (UN 480) and Seychelles (UN 690) report separately from 1950.
- `Other NEI` (UN 896, 1950 to 1960, 0 t; 5.46 Mt in 1963 to 2024) is a non-territorial residual for unidentified flag states.

## Known limitations

Early 1950s figures often reflect rounded administrative or FAO estimates and retrospective consolidation under modern UN M49 country names. Source labels document declared territorial scope and do not independently verify catch completeness.

[Original source](https://www.fao.org/fishery/static/Data/GlobalProduction_2026.1.0.zip)
