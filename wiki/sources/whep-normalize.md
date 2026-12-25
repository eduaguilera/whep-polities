---
source_slug: whep-normalize
title: "A colleague's normalized IIA/FAO-yearbook country-label list (whep_data_normalize)"
author: WHEP project (in-house normalisation by a colleague)
publisher: Unpublished project working file
year: 2026
license: Project-internal. NOT committed to this repository.
access_date: 2026-09-30
type: dataset
coverage: 14,902 (year or period, label) pairs over 595 distinct labels, 1897-1960, plus multi-year periods (1900-1913, 1909-1913, 1934-1938, 1948-1952 ...)
---

# A colleague's normalized IIA/FAO-yearbook country-label list

## What it is

A two-column working sheet (`whep_data_normalize`, no header): a year or period, and a country label,
**14,902 distinct (year, label) pairs over 595 labels**. It carries no values and no source column.
The labels are a normalized vocabulary over International Institute of Agriculture (IIA) and FAO
yearbook country names:

- a **sovereign prefix** names the territory's ruler in that year: `british burma`, `french dahomey`,
  `japanese karafuto`, `us guam`, `dutch java`, `portuguese kambing`;
- **`country: subunit`** names a part: `british perim: socotra`, `germany: bizone, french`,
  `rhodesia and nyasaland federation: north rhodesia`, `united kingdom: england, wales`;
- **parenthetical qualifiers** mark coverage (`total (excl china, ussr)`, `british india (excl
  burma)`, `french morocco (former)`). They are part of the label: since 2026-10-02 the matcher keys
  a source label WITH its qualifier (`matchlib.label_key`), so such a label routes only by a rule
  written for the full label and never by its base label's rules or name (see "Qualified labels"
  below);
- **aggregates and residuals**: `total ...`, `other countries in ...`, regional totals.

Only 143 of the labels coincide (case-insensitively) with a layer-B `country` string, so it is a
separate normalisation of the same kind of yearbook data, and it is onboarded here as a source of its
own: slug `whep-normalize`. The sheet itself is **not committed**; what this repository stores is the
vocabulary -- alias rows, labels and year spans.

## How it is routed

Every alias row is scoped to `source = whep-normalize`, so no other source's routing moves. Rows were
written only for labels where the existing rules (blank-source aliases, name, token-set and spelling
matches) gave a wrong or no answer in some year; the other labels route through those rules and were
checked. Year spans are compressed into ranges that stay inside the target's own span
(`year_end = end_year - 1`), except `back_cast` rows, which end before their target begins. A period
pair (`1934-1938`) resolves as layer-B period rows do: to the polity covering most of its years.

| | pairs | share |
|---|---:|---:|
| resolved by the pre-existing rules (before this change) | 5,632 | 37.8% |
| ... of which to the wrong polity | 70 | |
| **routed after this change** | **12,929** | **86.8%** |
| ... by a new `whep-normalize` alias | 8,326 | |
| ... by a new `back_cast` alias | 53 | |
| ... by the existing rules, checked | 4,550 | |
| not a territory (documented below) | 558 | 3.7% |
| unresolved: no polity is that territory in that year (below) | 1,415 | 9.5% |

The 70 wrong answers the existing rules gave: `austria-hungary: austria` and `: hungary` (22 pairs)
reached the whole Dual Monarchy by token-set matching; `yemen` (20) reached the Yemen YAR+PDRY
aggregate, which would sum in the separately-listed Aden colony and protectorate; `ethiopia` 1936-1940
(6) reached Italian East Africa through the blank-source `Ethiopia` alias, where iia, fao1952 and
mitchell all route to Ethiopia proper; the rest are transition years a successor now takes.

## New polities

Thirty-three territories the list reports on their own had no row. Each was created from a polygon
source already on hand -- GADM 4.1, CShapes 2.0, or an existing row's feature
([wikipedia-whep-normalize-2026-09-30](wikipedia-whep-normalize-2026-09-30.md) for the facts):

- **parts of states**: Scotland (GBR-SCT-1800-2025), England and Wales (GBR-EW-1800-2025), Northern
  Ireland (GBR-NIR-1921-2025), Madeira (PRT-30-1800-2025), the Azores (PRT-20-1800-2025), mainland
  Portugal (PRT-CON-1800-2025, an aggregate of the districts), Ceuta (ESP-CE-1800-2025), Melilla
  (ESP-ML-1800-2025), the Andaman and Nicobar Islands (IND-AN-1868-2025), Sikkim (IND-SK-1890-2025),
  Tibet within the PRC (CHN-XZ-1951-2025);
- **Crown dependencies and islands**: Jersey (JEY-1800-2025), Guernsey (GGY-1800-2025), the Cocos
  (Keeling) Islands (CCK-1857-2025), Ascension (ASC-1815-2025), Tristan da Cunha (TDC-1816-2025),
  Christmas Island before and after Singapore (CXR-1888-1946, CXR-1958-2025);
- **colonial units**: the Aden Settlement within British India (ADS-1839-1937), Singapore within the
  Straits Settlements (SGP-1824-1946), the Straits Settlements (STS-1826-1946), the Federated and
  Unfederated Malay States (FMS-1909-1946, UMS-1909-1946), Karafuto (KAR-1905-1945), the Free City
  of Danzig (DNZ-1920-1939), and Java, Madura, Sumatra, Bali, Lombok and the Outer Provinces of the
  Dutch East Indies (IDN-JAV/-MAD/-SUM/-BAL/-LOM/-OUT, all 1800-1949);
- **combined reporting units**: Svalbard and Jan Mayen (SJM-1930-2025), Louisiana and Florida
  (USA-FLLA-1845-2025).

IIA's stated areas, which the lexicon could not place before, now reach five of them and agree with
their polygons: the Federated Malay States (polygon/stated 1.003), the Unfederated (0.936), the
Straits Settlements (0.862), Karafuto (0.889) and the Andaman and Nicobar Islands (0.934).

## Not a territory

Totals, regional sums and residual buckets are left unrouted on purpose: a polity code is an
identity, not an aggregation bucket. **558 pairs over 40 labels.**

| label | pairs | years | reason |
|---|---:|---|---|
| `arabian peninsula` | 24 | 1913..1960 | regional aggregate of several sovereign territories |
| `arabian peninsula: other countries` | 7 | 1948-1952..1960 | residual 'other countries/islands' bucket: the complement of listed siblings, not a territory |
| `australian administered territories` | 5 | 1909-1913..1925 | aggregate of Australia's external territories (Papua, New Guinea, Norfolk, Nauru...) taken together |
| `british dependent territories` | 4 | 1938..1948 | aggregate of all British dependent territories |
| `british dependent territories in africa` | 10 | 1934-1938..1954 | aggregate of British dependencies in Africa |
| `british dependent territories in asia` | 10 | 1934-1938..1954 | aggregate of British dependencies in Asia |
| `british dependent territories in oceania` | 8 | 1948-1950..1954 | aggregate of British dependencies in Oceania |
| `british pacific islands: other islands` | 8 | 1911..1937 | residual 'other countries/islands' bucket: the complement of listed siblings, not a territory |
| `british west indies: other islands` | 15 | 1934-1938..1957 | residual 'other countries/islands' bucket: the complement of listed siblings, not a territory |
| `caribbean` | 26 | 1934..1960 | regional aggregate of several sovereign territories |
| `caribbean net` | 5 | 1934-1938..1952 | regional aggregate of several sovereign territories |
| `eastern europe` | 5 | 1934-1938..1954 | regional aggregate of several sovereign territories |
| `latin america` | 26 | 1934..1960 | regional aggregate of several sovereign territories |
| `latin america net` | 5 | 1934-1938..1952 | regional aggregate of several sovereign territories |
| `nam` | 5 | 1934-1938..1954 | unrecognised token 'nam' |
| `north america` | 8 | 1934..1954 | regional aggregate of several sovereign territories |
| `other central american republics` | 7 | 1948-1950..1953 | residual 'other countries/islands' bucket: the complement of listed siblings, not a territory |
| `other countries in africa` | 4 | 1948-1950..1954 | residual 'other countries/islands' bucket: the complement of listed siblings, not a territory |
| `other countries in america: north, central` | 4 | 1948-1950..1954 | residual 'other countries/islands' bucket: the complement of listed siblings, not a territory |
| `other countries in america: south` | 1 | 1952..1952 | residual 'other countries/islands' bucket: the complement of listed siblings, not a territory |
| `other countries in asia (excl china)` | 4 | 1948-1950..1954 | residual 'other countries/islands' bucket: the complement of listed siblings, not a territory |
| `total` | 73 | 1909-1913..1960 | world/regional TOTAL row (sum over reporting countries, with or without the USSR/China/Turkey/Hawaii/Mexico qualifier) |
| `total (excl china)` | 5 | 1925-1929..1933 | world/regional TOTAL row (sum over reporting countries, with or without the USSR/China/Turkey/Hawaii/Mexico qualifier) |
| `total (excl china, incl ussr)` | 5 | 1925-1929..1933 | world/regional TOTAL row (sum over reporting countries, with or without the USSR/China/Turkey/Hawaii/Mexico qualifier) |
| `total (excl china, ussr)` | 22 | 1925-1929..1960 | world/regional TOTAL row (sum over reporting countries, with or without the USSR/China/Turkey/Hawaii/Mexico qualifier) |
| `total (excl hawaii)` | 2 | 1937..1950 | world/regional TOTAL row (sum over reporting countries, with or without the USSR/China/Turkey/Hawaii/Mexico qualifier) |
| `total (excl turkey, ussr)` | 9 | 1909-1913..1948 | world/regional TOTAL row (sum over reporting countries, with or without the USSR/China/Turkey/Hawaii/Mexico qualifier) |
| `total (excl ussr)` | 66 | 1909-1913..1960 | world/regional TOTAL row (sum over reporting countries, with or without the USSR/China/Turkey/Hawaii/Mexico qualifier) |
| `total (excl ussr, incl china)` | 4 | 1948-1952..1957 | world/regional TOTAL row (sum over reporting countries, with or without the USSR/China/Turkey/Hawaii/Mexico qualifier) |
| `total (excl ussr, incl turkey)` | 5 | 1921-1925..1929 | world/regional TOTAL row (sum over reporting countries, with or without the USSR/China/Turkey/Hawaii/Mexico qualifier) |
| `total (incl china, ussr)` | 2 | 1937..1950 | world/regional TOTAL row (sum over reporting countries, with or without the USSR/China/Turkey/Hawaii/Mexico qualifier) |
| `total (incl hawaii)` | 2 | 1937..1950 | world/regional TOTAL row (sum over reporting countries, with or without the USSR/China/Turkey/Hawaii/Mexico qualifier) |
| `total (incl mexico)` | 7 | 1934-1938..1944 | world/regional TOTAL row (sum over reporting countries, with or without the USSR/China/Turkey/Hawaii/Mexico qualifier) |
| `total (incl ussr)` | 51 | 1909-1913..1960 | world/regional TOTAL row (sum over reporting countries, with or without the USSR/China/Turkey/Hawaii/Mexico qualifier) |
| `total net` | 26 | 1921-1925..1952 | world/regional TOTAL row (sum over reporting countries, with or without the USSR/China/Turkey/Hawaii/Mexico qualifier) |
| `total net (excl ussr)` | 23 | 1921-1925..1952 | world/regional TOTAL row (sum over reporting countries, with or without the USSR/China/Turkey/Hawaii/Mexico qualifier) |
| `total net (incl ussr)` | 19 | 1921-1925..1952 | world/regional TOTAL row (sum over reporting countries, with or without the USSR/China/Turkey/Hawaii/Mexico qualifier) |
| `united states: other states` | 30 | 1928-1932..1960 | residual 'other countries/islands' bucket: the complement of listed siblings, not a territory |
| `us dependent territories` | 13 | 1934-1938..1954 | aggregate of US dependencies |
| `west indies federation: other islands` | 3 | 1958..1960 | residual 'other countries/islands' bucket: the complement of listed siblings, not a territory |

## Unresolved territories

**1,415 pairs** at onboarding; labels the harmonize audit (2026-10-01) routed are removed from the table below. Kinds: `subunit` (a part of a polity that has no row of its own), `era` (a
territory whose row does not reach that year), `composite` (a combination of territories no row is),
`ambiguous` (the label cannot be read with confidence) and `dberror` (a polity row's own years are
wrong).

| label | kind | pairs | years | why unresolved |
|---|---|---:|---|---|
| `french southern reunion` | ambiguous | 8 | 1934-1938..1945 | 'southern Reunion' (IIA 'Reunion (Sud)'): a part of Reunion island or its southern dependencies; no polity either way |
| `rhodesia and nyasaland federation: belgian ruanda urundi` | ambiguous | 4 | 1948-1952..1960 | a Belgian mandate filed under the Rhodesian federation (1948-1952..1960); a normalisation slip -- the territory is Ruanda-Urundi, but a label that names the wrong parent cannot be routed with confidence |
| `aegean economic zone` | ambiguous | 3 | 1930..1932 | 'Aegean economic zone' 1930-1932 has no sovereign prefix; the colleague lists Italy's and Greece's Aegean islands separately ('italy: aegean', 'greece: aegean'), so this is most plausibly Turkey's Aegean agricultural region (Ege bolgesi) of the 1930s regional statistics. No subnational Turkish polity exists, and the reading is not certain enough to route |
| `us karafuto` | ambiguous | 2 | 1931..1932 | a US prefix on Japanese Karafuto (1931-1932): a normalisation slip; KAR-1905-1945 exists since PR 707, but `japanese karafuto` already routes there for 1909-1939, so routing this beside it would duplicate (issue 422) |
| `us korea` | ambiguous | 2 | 1931..1932 | a US prefix on Japanese Korea in 1931-1932: a normalisation slip; routing it to KOR-1800-1945 beside 'japanese korea' would duplicate |
| `us kwantung` | ambiguous | 2 | 1931..1932 | a US prefix on Japanese Kwantung (1931-1932): a normalisation slip; KWA-1905-1945 exists since PR 710, but `japanese kwantung` already routes there for 1905-1944, so routing this beside it would duplicate (issue 483) |
| `us manchukuo` | ambiguous | 2 | 1931..1932 | a US prefix on Manchukuo (1931-1932): normalisation slip; routing beside 'japanese manchukuo' would duplicate |
| `us taiwan` | ambiguous | 2 | 1931..1932 | a US prefix on Japanese Taiwan (1931-1932): normalisation slip; routing beside 'japanese taiwan' would duplicate |
| `us pescadores` | ambiguous | 1 | 1932..1932 | a US prefix on the Japanese Pescadores (1932): normalisation slip; no polity |
| `ussr: transcaucasia` | composite | 19 | 1921-1925..1940 | Transcaucasia (Georgia + Armenia + Azerbaijan; the Transcaucasian SFSR 1922-1936): no polity; AZE-SSR-1920-1991 is Azerbaijan alone |
| `libya: cyrenaica, tripolitania` | composite | 10 | 1934-1938..1960 | Cyrenaica plus Tripolitania: no polity |
| `spain: mainland, canary islands` | composite | 10 | 1934-1938..1960 | peninsular Spain plus the Canaries (no Balearics): no polity |
| `spanish north africa` | composite | 8 | 1911..1937 | Spanish North Africa (plazas plus zone?) 1911-1937: no polity whose scope is certain |
| `british protected malay states` | composite | 7 | 1911..1925 | the Malay protected states (FMS + UMS) together: no polity |
| `new zealand: cook islands, tokelau` | composite | 4 | 1947-1951..1954 | Cook Islands plus Tokelau: no polity |
| `spain: mainland, balearic islands, canary islands` | composite | 3 | 1945..1954 | Spain excluding the plazas de soberania: no polity (differs from ESP by ~30 km2 but is not stated to include them) |
| `west indies federation` | composite | 3 | 1958..1960 | the West Indies Federation (1958-1962): no polity (BWI-1833-1962 also includes non-member Bahamas etc.) |
| `french antilles` | composite | 2 | 1911..1913 | Guadeloupe plus Martinique together: no polity |
| `indonesia: bali and lombok, other islands` | composite | 1 | 1952..1952 | Bali+Lombok plus the Outer Islands (1952): no polity |
| `libya: cyrenaica, fezzan` | composite | 1 | 1948-1952..1948-1952 | Cyrenaica plus Fezzan: no polity |
| `west indies federation: cayman islands, jamaica` | composite | 1 | 1960..1960 | Jamaica plus the Cayman Islands: no polity |
| `west indies federation: jamaica, turks and caicos islands` | composite | 1 | 1960..1960 | Jamaica plus Turks and Caicos: no polity |
| `british north nigeria` | dberror (fixed 2026-12-13) | 1 | 1913..1913 | 1913: fixed by renaming NNI-1904-1913 to NNI-1904-1914 (exclusive end_year 1914) and extending alias year_end to 1913 |
| `british south nigeria` | dberror (fixed 2026-12-13) | 1 | 1913..1913 | 1913: fixed by renaming SNI-1906-1913 to SNI-1906-1914 (exclusive end_year 1914) and extending alias year_end to 1913 |
| `eritrea and ethiopia federation: eritrea` | era | 7 | 1952..1960 | Eritrea inside the federation (1952-1960): ERI-1889-1952 ends at federation; a row for Eritrea inside Ethiopia was tried and withdrawn, because the ERI and ETH families would both claim 1952-1993 (validate_period_overlaps) and ERI-1889-1952 would still win 1952 |
| `indonesia: java, madura` | era | 7 | 1951..1957 | Java and Madura after 1951: IDN-JVM-1949-1951 ends |
| `indonesia: other islands` | era | 7 | 1951..1957 | Outer Islands after 1951: IDN-OTH-1949-1951 ends |
| `union of south africa: cape province` | era | 7 | 1928-1932..1937 | Cape Province 1910-1994: no polity (CAP-1895-1910 ends at Union) |
| `british weihaiwei` | era | 5 | 1911..1929 | Weihaiwei leased territory (1898-1930): no polity |
| `french indochina: guangzhouwan` | era | 5 | 1913..1937 | Kwangchowan leased territory (1898-1945): no polity |
| `spanish ifni` | era | 5 | 1948-1952..1960 | Ifni: no polity |
| `saar basin` | era | 4 | 1957..1960 | the Saar after its 1957 return to Germany: SAA-1947-1957 ends and no row covers the Saarland |
| `state of alawis` | era | 4 | 1926..1929 | Alawite State (1920-1936): no polity |
| `china: manchuria` | era | 3 | 1915..1917 | Manchuria region before 1921 has no row (MAN-1921-1932 starts with CHN-1921-1932) |
| `german kiautschou bay` | era | 3 | 1911..1921 | Kiautschou leased territory: no polity |
| `greece: dodecanese` | era | 3 | 1947..1951 | the Dodecanese inside Greece from 1947: ITAEG-1912-1947 ends and no row covers the islands after |
| `libya` | era | 3 | 1909..1911 | Ottoman Tripolitania before the 1912 Italian row: no polity |
| `french comoros` | era | 2 | 1934-1938..1937 | the Comoros before 1946 were administered as part of Madagascar: no polity |
| `german mariana islands` | era | 2 | 1911..1913 | German Northern Mariana Islands: no polity |
| `indonesia: bali and lombok` | era | 2 | 1951..1952 | Bali and Lombok after 1951: IDN-BLB-1949-1951 ends |
| `korea north` | era | 2 | 1946..1947 | the Soviet zone of Korea 1945-1947: no polity (KRS-1945-1948 is the US zone) |
| `morocco: tangier` | era | 2 | 1956..1957 | Tangier inside independent Morocco from 1956: no polity |
| `us johnston island` | era | 2 | 1957..1960 | Johnston Atoll: no polity |
| `us midway islands` | era | 2 | 1957..1960 | Midway: no polity |
| `us wake island` | era | 2 | 1957..1960 | Wake Island: no polity |
| `british somaliland` | era | 1 | 1960..1960 | 1960: the protectorate became the State of Somaliland on 26 June and joined the Somali Republic on 1 July; BSS-1884-1960 ends and SOM-1960-2025 is the whole republic, so no row is the ex-protectorate in 1960 |
| `fiume` | era | 1 | 1921..1921 | Free State of Fiume (1920-1924): no polity |
| `french equatorial africa` | era | 1 | 1909..1909 | 1909: the colony of French Congo before AEF's creation in January 1910: no polity |
| `french morocco: tangier` | era | 1 | 1911..1911 | Tangier 1911 (before the 1912 zone): no polity |
| `french tonkin` | era | 1 | 1953..1953 | Tonkin after 1945: VNM-TON-1887-1945 ends and no row covers it |
| `germany: berlin` | era | 1 | 1937..1937 | Greater Berlin before 1938 (created 1920) has no row: BRL-1938-1945 starts 1938 |
| `italy: aegean` | era | 1 | 1947..1947 | 1947: the islands passed to Greece by the 1947 Paris treaty; ITAEG-1912-1947 ends and no row covers them after |
| `memel territory` | era | 1 | 1921..1921 | Memel Territory (1920-1923): no polity |
| `norway: spitsbergen` | era | 1 | 1913..1913 | Spitsbergen before the 1925 Svalbard Treaty came into force (terra nullius): no polity |
| `ryukyu islands` | era | 1 | 1934..1934 | Okinawa prefecture in 1934: RYU-1937-1945 starts 1937 |
| `british north cameroon` | subunit | 46 | 1909-1913..1960 | Northern Cameroons (the part of the British mandate administered with Northern Nigeria): no polity; BCM-1916-1961 is both parts |
| `british south cameroon` | subunit | 46 | 1909-1913..1960 | Southern Cameroons: no polity; BCM-1916-1961 is both parts |
| `spanish fernando po` | subunit | 44 | 1909-1913..1959 | Fernando Po (Bioko) alone: no polity (GNQ-1886-1968 is all Spanish Guinea) |
| `french oceania: makatea` | subunit | 41 | 1909..1951 | Makatea island alone: no polity |
| `british india: princely states` | subunit | 33 | 1909..1939 | the princely states of British India taken together: no polity (only Hyderabad has a row) |
| `british india: british provinces` | subunit | 32 | 1909..1939 | the British (governors') provinces of British India, excluding princely states: no polity |
| `french cochinchina` | subunit | 30 | 1913..1953 | Cochinchina colony: no polity |
| `french annam` | subunit | 29 | 1913..1944 | Annam protectorate: no polity |
| `ocean island` | subunit | 27 | 1909..1951 | Ocean Island (Banaba) alone, ~6 km2: no polity; iia `banaba island` reaches KIR-1800-2025 in layer B through its iso code |
| `el salvador: san salvador` | subunit | 26 | 1909..1937 | San Salvador department: no polity (name route to all El Salvador was wrong) |
| `british perim` | subunit | 25 | 1909-1913..1947 | Perim island (Aden dependency; part of ADC-1937-1967 from 1937): no polity |
| `portuguese kambing` | subunit | 23 | 1909-1913..1940 | Kambing (Atauro) island: no polity |
| `portuguese mozambique: colony` | subunit | 23 | 1909-1913..1938 | the directly-administered part of Mozambique: no polity |
| `portuguese mozambique: mozambique company` | subunit | 22 | 1909-1913..1938 | Mozambique Company territory (Manica and Sofala): no polity |
| `italian libya: cyrenaica` | subunit | 21 | 1913..1937 | Cyrenaica under Italy (before CYR-1943-1949): no polity |
| `italian libya: tripolitania` | subunit | 20 | 1913..1937 | Tripolitania under Italy (before TRP-1943-1951): no polity |
| `japanese palau` | subunit | 16 | 1921..1940 | Palau alone under the Japanese mandate: no polity (SSM-1914-1945 is the whole mandate; CAR-1920-1945's polygon is the FSM Carolines only) |
| `japanese palau: angaur` | subunit | 15 | 1915..1932 | Angaur island (phosphate): no polity |
| `libya: cyrenaica` | subunit | 15 | 1914..1960 | Cyrenaica outside 1943-1950 (Italian province / Libyan province): no polity |
| `libya: tripolitania` | subunit | 15 | 1914..1960 | Tripolitania outside the 1943-1950 British administration: no polity |
| `french dakar` | subunit | 13 | 1925-1929..1944 | Dakar and dependencies: no polity |
| `dutch sumatra: east` | subunit | 11 | 1909..1919 | East Coast of Sumatra residency: no polity |
| `british gozo` | subunit | 10 | 1937..1957 | Gozo is part of Malta (MLT-1800-2025); no polity for the island alone |
| `british nigeria: east` | subunit | 10 | 1947-1951..1960 | Eastern Region/Provinces of Nigeria: no polity |
| `france: alsace` | subunit | 10 | 1909-1913..1933 | Alsace (Bas-Rhin + Haut-Rhin): no polity for the pair |
| `russia: 9 provinces` | subunit | 10 | 1909..1920 | the nine Siberian governments reported by IIA: no polity |
| `us caroline islands` | subunit | 10 | 1946..1960 | Carolines under the US trust: no polity (TTPI-1947-1994 is the whole trust territory) |
| `us mariana islands` | subunit | 10 | 1946..1960 | Northern Marianas under the US trust: no polity |
| `us palau` | subunit | 10 | 1946..1960 | Palau under the US trust: no polity |
| `british newfoundland: labrador` | subunit | 9 | 1911..1947 | Labrador alone: no polity (NFL-1907-1949 is island plus Labrador) |
| `eritrea and ethiopia federation: ethiopia` | subunit | 9 | 1952..1960 | Ethiopia proper (excluding Eritrea) inside the federation 1952-1960: no polity |
| `germany: bizone` | subunit | 9 | 1926-1936..1949 | the US-British Bizone: no polity (WZO-1938-1949 is all three western zones) |
| `japanese mariana islands` | subunit | 9 | 1921..1940 | Northern Marianas under the Japanese mandate: no polity (SSM-1914-1945 is the whole mandate) |
| `russia: other provinces` | subunit | 9 | 1909..1917 | the remaining Asiatic governments: no polity |
| `spanish rio de oro` | subunit | 9 | 1911..1947 | Rio de Oro: no polity (SWA is all Spanish West Africa) |
| `british nigeria: west` | subunit | 7 | 1947-1951..1959 | Western Region/Provinces of Nigeria: no polity |
| `dutch sint eustatius` | subunit | 7 | 1909-1913..1926 | Sint Eustatius: no polity (part of ANT) |
| `dutch sint maarten` | subunit | 7 | 1909-1913..1926 | Dutch Sint Maarten: no polity (part of ANT) |
| `french morocco: western zone` | subunit | 7 | 1915..1921 | western zone of French Morocco: no polity |
| `german palau: angaur` | subunit | 7 | 1909..1914 | Angaur island (phosphate): no polity |
| `japanese pescadores` | subunit | 7 | 1911..1937 | Pescadores (Penghu): no polity |
| `british socotra` | subunit | 6 | 1911..1933 | Socotra: no polity |
| `germany: french` | subunit | 6 | 1934-1938..1949 | the French occupation zone alone: no polity |
| `libya: fezzan` | subunit | 6 | 1951..1960 | Fezzan as a Libyan province from 1951: no polity |
| `tianjin foreign concessions` | subunit | 6 | 1911..1932 | Tianjin foreign concessions: no polity |
| `british india (excl burma): british provinces` | subunit | 5 | 1932..1936 | the British (governors') provinces of British India, excluding princely states: no polity |
| `sheikh said` | subunit | 5 | 1913..1937 | Sheikh Said peninsula: no polity |
| `spain: mainland` | subunit | 5 | 1934-1938..1954 | peninsular Spain alone: no polity |
| `british mauritius: rodrigues` | subunit | 4 | 1937..1957 | Rodrigues island: no polity |
| `french amsterdam` | subunit | 4 | 1911..1925 | Amsterdam Island alone: no polity (ATF-1800-2025 is all French sub-Antarctic lands) |
| `french guadeloupe: saint vincent, marie galante` | subunit | 4 | 1934-1938..1941 | dependencies of Guadeloupe (Marie-Galante etc.): no polity |
| `french juan de nova` | subunit | 4 | 1926..1929 | Juan de Nova island: no polity |
| `french kerguelen` | subunit | 4 | 1911..1925 | Kerguelen alone: no polity (ATF is all French sub-Antarctic lands) |
| `french saint paul` | subunit | 4 | 1911..1925 | Saint-Paul island alone: no polity |
| `spanish morocco (former)` | subunit | 4 | 1957..1960 | 1957-1960 '(former)': the former Spanish zone inside independent Morocco has no polity after SMO-1912-1956 |
| `spanish rio muni` | subunit | 4 | 1934-1938..1952 | Rio Muni: no polity |
| `british mauritius: other islands` | subunit | 3 | 1937..1954 | the dependencies of Mauritius (Rodrigues, Agalega, Chagos, St Brandon...) other than the main island: no polity |
| `british perim: socotra` | subunit | 3 | 1913..1937 | Socotra: no polity |
| `french morocco (former)` | subunit | 5 | 1956..1960 | 1956-1960 '(former)': the former French zone inside independent Morocco has no polity after MAR-1911-1956 ends (MAR-1956-1958 is reunified Morocco including Northern Spanish Morocco, issue 654) |
| `portuguese mozambique: nyassa company` | subunit | 3 | 1921-1925..1927 | Nyassa Company territory: no polity |
| `british mauritius: other islands (excl rodrigues)` | subunit | 2 | 1937..1957 | the dependencies of Mauritius (Rodrigues, Agalega, Chagos, St Brandon...) other than the main island: no polity |
| `british perim: khuriya muriya` | subunit | 2 | 1937..1947 | Kuria Muria islands: no polity |
| `dutch new guinea` | subunit | 2 | 1934-1938..1937 | western New Guinea before 1949 was a residency of the Dutch East Indies: no polity (the name route to Australian TNGU was wrong) |
| `germany: berlin east` | subunit | 2 | 1957..1960 | East Berlin: no polity (BRL-1949-1990 is the whole city) |
| `greece: aegean` | subunit | 2 | 1913..1925 | Greek Aegean islands: no polity |
| `british india: kashmir` | subunit | 1 | 1938..1938 | Jammu and Kashmir princely state 1938: no polity before KJM-1947-1972 |
| `british kuria` | subunit | 1 | 1947..1947 | Kuria Muria islands (Aden dependency): no polity |
| `british north cameroon: adamawa, bornu` | subunit | 1 | 1934-1938..1934-1938 | Adamawa and Bornu divisions of the Northern Cameroons: no polity |
| `china: jehol` | subunit | 1 | 1947..1947 | Jehol province: no polity |
| `china: sikang` | subunit | 1 | 1947..1947 | Sikang province: no polity |
| `french morocco: eastern zone` | subunit | 1 | 1916..1916 | eastern zone of French Morocco: no polity |
| `new zealand: campbell islands` | subunit | 1 | 1947..1947 | Campbell Island: no polity |
| `nigeria: lagos` | subunit | 1 | 1960..1960 | Lagos: no polity |
| `palestine: gaza strip` | subunit | 1 | 1960..1960 | Gaza Strip alone: no polity (PSE-1948-2025 is West Bank and Gaza) |
| `phoenix islands` | subunit | 1 | 1960..1960 | Phoenix Islands: no polity |
| `spanish morocco: north` | subunit | 1 | 1954..1954 | northern (Rif) zone: no polity |
| `spanish morocco: south` | subunit | 1 | 1953..1953 | southern zone (Tarfaya strip): no polity |

## The harmonized dataset (2026-10-01)

The same colleague's harmonized dataset (`whep_data_harmonize`, **794,782 value rows**; columns
hemisphere, continent, polity, commodity, variable, unit, year, value, notes, yearbook, document;
IIA yearbooks 1921-1945 and FAO yearbooks 1949-1961; not committed) is built on this vocabulary.
Its `polity` column has **620 labels over 14,813 (label, year) pairs** (the year axis mixes dated
years and multi-year periods, as above); 113 of the labels are not in the label list, nearly all of
them compound `A; B` labels joining two or more territories. A polity audit of that column (Claude,
2026-10-01) re-checked how this source resolves every pair, and the routing was corrected where the
resolution was wrong or missing. **No layer-B row moves** -- every rule is scoped to
`source = whep-normalize` (stage 01 re-run: 0 of 190,529 matched rows change code).

| | pairs | value rows |
|---|---:|---:|
| routed before | 12,503 (84.4%) | 669,533 (84.2%) |
| **routed after** | **12,910 (87.2%)** | **680,221 (85.6%)** |
| ... newly routed | 407 | 10,688 |
| ... re-routed | 3 | 14 |

### New routes

Compound labels that name the members of a row that already exists (a combined reporting unit, an
aggregate, or a territory whose polygon holds all the members) route to it; the gaps are years the
harmonized dataset carries that the label list did not (`french reunion` 1946 and 1953-1960, `british
kenya` 1920, `french central african republic` 1959).

| label | polity | years | pairs | rows | was |
|---|---|---|---:|---:|---|
| `french lebanon; french syria` | SYL-1920-1944 | 1921-1925..1939 | 23 | 2,341 | unrouted |
| `british nigeria: north; british nigeria: south` | NGA-1914-1960 | 1914..1959 | 54 | 2,014 | unrouted |
| `british malaya federation; british singapore` | MASG-1946-1963 | 1946..1956 | 13 | 1,420 | unrouted |
| `british malaya federation` | MYS-1946-1957 | 1946..1956 | 14 | 579 | unrouted |
| `british singapore; malaya federation` | MASG-1946-1963 | 1957..1960 | 4 | 568 | unrouted |
| `french reunion` | REU-1946-2025 | 1946..1960 | 9 | 563 | unrouted |
| `british north cameroon; british south cameroon` | BCM-1916-1961 | 1909-1913..1960 | 45 | 533 | unrouted |
| `lebanon; syria` | SYL-1944-1953 | 1946..1952 | 9 | 470 | unrouted |
| `vietnam north; vietnam south` | F237-1954-1975 | 1954..1957 | 4 | 291 | unrouted |
| `korea north; korea south` | KORP-1948-1953 | 1947-1951..1952 | 8 | 227 | unrouted |
| `british gold coast; british togoland` | GCT-1919-1956 | 1934-1938..1954 | 12 | 183 | unrouted |
| `british india; british pakistan` | IND-1937-1947 | 1934-1938..1946 | 2 | 180 | unrouted |
| `portuguese kambing; portuguese timor` | TLS-1800-2025 | 1909-1913..1940 | 23 | 152 | unrouted |
| `japanese korea: south` | KRS-1910-1945 | 1934-1938..1939 | 5 | 117 | unrouted |
| `british north cameroon; british south cameroon; french cameroon` | BFCM-1920-1960 | 1909..1959 | 20 | 103 | unrouted |
| `british aden; british perim` | ADS-1839-1937 | 1909-1913..1936 | 21 | 95 | unrouted |
| `british north nigeria; british south nigeria` | NGA-1886-1914 | 1900-1913..1913 | 7 | 85 | unrouted |
| `british north rhodesia; british nyasaland; british south rhodesia` | FRN-1953-1964 | 1934-1938..1952 | 5 | 85 | unrouted |
| `french annam; french cochinchina; french tonkin` | VNM-1887-1954 | 1934-1938..1938 | 5 | 69 | unrouted |
| `french algeria; french morocco; french tunisia` | FNA-1912-1956 | 1934-1938..1954 | 14 | 64 | unrouted |
| `british nigeria: north; british nigeria: south` | NGA-1960-1961 | 1960 | 1 | 55 | unrouted |
| `french cambodia; french laos; french vietnam` | FID-1887-1954 | 1953 | 1 | 47 | unrouted |
| `british nigeria: north; british nigeria: south; british north cameroon; british south cameroon` | NGBC-1916-1960 | 1934-1938..1954 | 13 | 46 | unrouted |
| `us pacific islands` | SSM-1914-1945 | 1934..1937 | 4 | 40 | unrouted |
| `germany: west; saar basin` | WZO-1938-1949 | 1934-1938..1948 | 6 | 36 | unrouted |
| `korea north; korea south` | KOR-1945-1948 | 1946..1947 | 2 | 33 | unrouted |
| `spain: ceuta; spain: melilla` | CEM-1800-2025 | 1937..1960 | 10 | 33 | unrouted |
| `french central african republic` | CAF-1919-1960 | 1959 | 1 | 28 | unrouted |
| `australian papua; papua and new guinea` | PNG-1949-1975 | 1948-1952..1960 | 8 | 23 | unrouted |
| `british gozo; british malta` | MLT-1800-2025 | 1937..1957 | 10 | 22 | unrouted |
| `japanese caroline islands; japanese mariana islands; japanese marshall islands; japanese palau` | SSM-1914-1945 | 1921..1940 | 9 | 18 | unrouted |
| `british kenya` | KEN-1907-1924 | 1920 | 1 | 17 | unrouted |
| `belgian congo; belgian ruanda-urundi` | CODRU-1922-1960 | 1934-1938..1948 | 4 | 16 | unrouted |
| `british eritrea; ethiopia` | ETH-1952-1993 | 1934-1938..1948-1952 | 4 | 16 | unrouted |
| `british aden; british perim` | ADC-1937-1967 | 1937..1939 | 3 | 14 | unrouted |
| `dutch java; dutch madura` | IDN-JVM-1949-1951 | 1948-1950 | 1 | 13 | unrouted |
| `japan; us ryukyu` | JPN-1945-1952 | 1946..1948 | 3 | 12 | unrouted |
| `dutch bali; dutch lombok` | IDN-BLB-1949-1951 | 1948-1950 | 1 | 11 | unrouted |
| `japanese korea: south` | KRS-1945-1948 | 1945 | 1 | 10 | unrouted |
| `china; taiwan` | CHN-1947-1949 | 1947..1948 | 2 | 10 | TWN-1945-2025 |
| `british nigeria; british north cameroon; british south cameroon` | NGBC-1916-1960 | 1934-1939..1947-1951 | 2 | 7 | unrouted |
| `greece; greece: dodecanese` | GRC-1947-2025 | 1948 | 1 | 7 | unrouted |
| `british aden; british khuriya muriya` | ADC-1937-1967 | 1947 | 1 | 6 | unrouted |
| `british aden; british kuria; british perim` | ADC-1937-1967 | 1947 | 1 | 6 | unrouted |
| `ethiopia; italian eritrea; italian somaliland` | AOI-1936-1941 | 1928-1932..1937 | 6 | 6 | unrouted |
| `british malaya; british singapore` | MASG-1946-1963 | 1947..1948 | 2 | 6 | unrouted |
| `panama; us panama canal` | PAN-1903-1979 | 1934-1938..1954 | 5 | 5 | unrouted |
| `japan; japan: ryukyu` | JPN-1895-1945 | 1938 | 1 | 4 | unrouted |
| `china; taiwan` | CHN-1945-1947 | 1946 | 1 | 4 | TWN-1945-2025 |
| `dutch east indies; dutch new guinea` | IDN-1800-1945 | 1934-1938 | 1 | 4 | unrouted |
| `british burma; british india` | IND-1914-1937 | 1926-1936..1931 | 2 | 3 | unrouted |
| `japanese pescadores; japanese taiwan` | TWN-1895-1945 | 1933..1937 | 2 | 2 | unrouted |
| `french syria; lebanon` | SYL-1944-1953 | 1945 | 1 | 1 | unrouted |
| `french dakar; french senegal` | SEN-1886-1960 | 1929 | 1 | 1 | unrouted |
| `us pacific islands` | TTPI-1947-1994 | 1946 | 1 | 1 | unrouted |

**Every route was checked for two labels landing on one polity in one table cell** (same yearbook,
document, commodity, variable, unit, notes and year), the way a consumer collapsing on (polity, item,
unit, year) would average them: 67 such cells before the change, **67 after**. Four candidate routes
failed that check and are not made -- `dutch east indies: other islands; dutch java; dutch madura`,
`us caroline islands; us mariana islands; us marshall islands; us palau`, `spanish fernando po;
spanish rio muni` and the 1937 row of `british aden; british khuriya muriya` (reasons below).

`china; taiwan` used to reach **TWN-1945-2025, Taiwan alone**, through the blank-source `China,
Taiwan` alias, which put the mainland's figures on 36,000 km2. 1946-1948 now go to the China rows
whose polygons hold Taiwan (CHN-1945-1947, CHN-1947-1949; 0.999 of TWN inside each). From 1949 no
row was the mainland plus Taiwan, and an alias cannot route a label to nothing, so the second step
below adds the combined rows CHT-1949-1950 and CHT-1950-2025 for it (and for `china (incl
manchuria); taiwan` 1953, which shares the key).

### More not-a-territory labels

| label | pairs | rows | years | reason |
|---|---:|---:|---|---|
| `caribbean; latin america` | 26 | 4,595 | 1934..1960 | regional aggregate (the Caribbean plus Latin America), like `caribbean` and `latin america` on their own |
| `caribbean net; latin america net` | 5 | 45 | 1934-1938..1952 | regional aggregate (net trade), like `caribbean net` and `latin america net` |
| `british dependent territories in europe` | 4 | 10 | 1938..1948 | aggregate of the British dependencies in Europe |
| `united states; us dependent territories` | 13 | 120 | 1934-1938..1954 | the United States plus all its dependencies: an aggregate, like `us dependent territories` on its own |

### Compound and other labels left unresolved

Kinds as above. `era` rows are years of an otherwise routed label.

| label | kind | pairs | rows | years | why unresolved |
|---|---|---:|---:|---|---|
| `british kenya; british uganda` | composite | 27 | 1,362 | 1921-1925..1954 | Kenya plus Uganda (the customs union's joint reporting): no row is the pair |
| `egypt; syria` | composite | 11 | 388 | 1947..1960 | Egypt plus Syria, 1947-1960: no row is the pair (the United Arab Republic 1958-1961 has no row either) |
| `british federated malay states; british singapore` | composite | 3 | 320 | 1926-1938..1934-1938 | the Federated Malay States plus Singapore: no row |
| `french senegal; french sudan` | composite | 5 | 174 | 1934..1938 | Senegal plus French Sudan: no row |
| `korea north; korea south` | era | 8 | 132 | 1953..1960 | 1953-1960: KORP-1948-1953 ends and no row is the whole peninsula later |
| `french morocco; spanish morocco` | composite | 12 | 109 | 1909-1913..1955 | the French and Spanish zones together (Morocco without Tangier): no row is the pair |
| `bhutan; china: tibet; nepal; sikkim` | composite | 12 | 97 | 1934-1938..1960 | four Himalayan territories under three sovereigns: no row |
| `french chad; french ubangi shari` | composite | 15 | 74 | 1909-1913..1933 | Chad plus Ubangi-Shari: no row is the pair |
| `cambodia; laos; vietnam north; vietnam south` | composite | 2 | 56 | 1954..1955 | the former Indochina, 1954-1955: FID-1887-1954 ends at the Geneva settlement and no row is the four states |
| `french morocco: west` | subunit | 7 | 54 | 1915..1921 | western zone of French Morocco (1915-1921): no row |
| `british brunei; british north borneo; british sarawak` | composite | 13 | 44 | 1934-1938..1954 | British Borneo (Brunei, North Borneo, Sarawak): no row is the three |
| `british nauru; ocean island` | composite | 20 | 36 | 1915..1951 | Nauru plus Ocean Island (the phosphate islands): no row |
| `british india; british pakistan` | era | 1 | 30 | 1947 | 1947: the two dominions from 15 August have no single row |
| `china; japanese taiwan` | composite | 2 | 28 | 1934-1938..1938 | China with Japanese Taiwan: no row |
| `british somaliland; italian somaliland` | composite | 9 | 25 | 1913..1937 | the two Somalilands, 1913-1937: no row before the 1960 union |
| `british guernsey; british isle of man; british jersey` | composite | 10 | 25 | 1932..1960 | the three Crown dependencies: CHI-1800-2025 is the Channel Islands without Man |
| `india; pakistan` | composite | 4 | 23 | 1948..1950 | the two dominions after partition, 1948-1950: no row is both |
| `british christmas island; british singapore` | composite | 9 | 22 | 1934-1938..1951 | Singapore with Christmas Island: SGP-1946-1963 is Singapore alone |
| `french comoros; french madagascar` | composite | 9 | 18 | 1934-1938..1954 | Madagascar with the Comoros: MDG-1882-2025 is the island alone (COM-1946-1975's polygon is not inside it) |
| `dutch east indies: other islands; dutch java; dutch madura` | ambiguous | 9 | 18 | 1922..1944 | names the whole Dutch East Indies, but in the same IIA tables it is a fraction of 'dutch east indies' (coffee 1934-1938: 8,600 t against 123,600 t; cocoa 1922: 921 t against 1,260 t), so it is a sub-category of the colony's figures, not its territory |
| `canada; united states` | composite | 18 | 18 | 1909..1925 | Canada plus the United States: no row |
| `british christmas island; british cocos islands; british singapore` | composite | 3 | 18 | 1951..1954 | Singapore with Christmas and the Cocos Islands: no row |
| `us caroline islands; us mariana islands; us marshall islands; us palau` | ambiguous | 10 | 17 | 1946..1960 | names the whole US trust, but in the same FAO tables it differs from 'us pacific islands' (land area 1960: 10,000 ha against 178,000 ha; phosphate rock 1949: 211,000 t against 135,000 t), so it is not the territory TTPI-1947-1994 holds |
| `british saint helena; british saint helena: ascension; british tristan da cunha` | composite | 2 | 12 | 1946..1958 | St Helena with Ascension and Tristan: SHN-1834-1967 is the island alone (123 km2) |
| `british antigua; british saint kitts and nevis` | composite | 3 | 12 | 1949..1951 | two Leeward Islands presidencies: no row |
| `british jamaica; british turks and caicos islands` | composite | 9 | 11 | 1911..1937 | Jamaica with its Turks and Caicos dependency: JAM-1800-2025 is Jamaica alone |
| `german nauru; ocean island` | composite | 7 | 8 | 1909..1914 | Nauru plus Ocean Island: no row |
| `dutch java; dutch sumatra` | composite | 4 | 8 | 1922..1925 | Java plus Sumatra: no row |
| `british north cameroon; british south cameroon; french cameroon` | era | 1 | 8 | 1960 | 1960: French Cameroun was independent from 1 January and no row is it plus the British Cameroons |
| `japanese korea: north` | subunit | 4 | 7 | 1934-1938..1938 | Korea north of the 38th parallel under Japan: no row (KRS-1910-1945 is the south) |
| `dutch sint eustatius; dutch sint maarten` | composite | 7 | 7 | 1909-1913..1926 | two of the six Dutch Caribbean islands: no row |
| `indonesia: java, madura; indonesia: other islands` | composite | 3 | 6 | 1955..1957 | Java and Madura plus the Outer Islands after 1951 (= Indonesia without Bali and Lombok): no row |
| `french cochinchina; french tonkin` | composite | 6 | 6 | 1925..1937 | two of Vietnam's three ky: no row |
| `british zanzibar; union of south africa` | ambiguous | 3 | 6 | 1949..1951 | Zanzibar and South Africa in one label: not a territory any row can hold; a normalisation slip |
| `british north rhodesia; british south rhodesia` | composite | 5 | 6 | 1911..1929 | the two Rhodesias, 1911-1929: no row |
| `spanish fernando po; spanish rio muni` | composite | 4 | 5 | 1934-1938..1952 | Fernando Po plus Rio Muni: in the same FAO tables 'spanish guinea' reports the whole (cocoa 1934-1938: 12,300 t against 11,700 t), so routing the pair to GNQ-1886-1968 would put two figures on one cell |
| `french sahara` | subunit | 4 | 5 | 1911..1925 | the Southern Territories of Algeria: no row |
| `french chad; french middle congo; french ubangi shari` | composite | 1 | 5 | 1921-1925 | French Equatorial Africa without Gabon: no row |
| `french annam; french tonkin` | composite | 5 | 5 | 1925..1929 | two of Vietnam's three ky: no row |
| `french annam; french cochinchina` | composite | 5 | 5 | 1925..1929 | two of Vietnam's three ky: no row |
| `china; japanese manchukuo` | composite | 1 | 5 | 1934-1938 | China with Manchukuo, 1934-1938: no row (CHN-1932-1945 excludes Manchukuo) |
| `british east africa; british uganda` | composite | 1 | 5 | 1909-1913 | the East Africa Protectorate plus Uganda: no row |
| `french reunion: amsterdam, kerguelen, saint paul` | subunit | 4 | 4 | 1911..1925 | three of the French sub-Antarctic islands: ATF-1800-2025 is all of them with Crozet and the Scattered Islands |
| `french morocco: east` | subunit | 1 | 4 | 1916 | eastern zone of French Morocco (1916): no row |
| `french cameroon; french equatorial africa` | composite | 3 | 4 | 1934-1938..1954 | French Cameroun plus French Equatorial Africa: no row |
| `egypt; french syria` | composite | 1 | 4 | 1937 | Egypt plus Syria, 1937: no row is the pair |
| `german caroline islands; german mariana islands; german marshall islands; german palau` | composite | 2 | 3 | 1911..1913 | German Micronesia: no row is the four groups |
| `french gabon; french middle congo` | composite | 3 | 3 | 1915..1921-1925 | Gabon plus Middle Congo: no row |
| `british jamaica; british saint vincent` | composite | 3 | 3 | 1949..1951 | Jamaica plus Saint Vincent: no row |
| `british jamaica; british saint lucia` | composite | 3 | 3 | 1949..1951 | Jamaica plus Saint Lucia: no row |
| `british aden; british socotra` | composite | 3 | 3 | 1913..1937 | Aden plus Socotra: no row (Socotra is in the Aden Protectorate) |
| `lebanon; syria` | era | 2 | 2 | 1953..1954 | 1953-1954: SYL-1944-1953 ends and no row is the pair later |
| `dutch java; dutch madura; dutch sumatra` | composite | 1 | 2 | 1948 | Java, Madura and Sumatra: no row |
| `dutch east indies; dutch new guinea` | composite | 1 | 2 | 1948-1950 | 1948-1950: from 1949 Indonesia and Netherlands New Guinea are two rows |
| `burma; french cambodia; french laos; french vietnam` | composite | 2 | 2 | 1948-1950..1952 | Burma plus Indochina: no row |
| `british nigeria: lagos` | subunit | 1 | 2 | 1960 | Lagos alone (1960): no row |
| `british cayman islands; british jamaica` | composite | 2 | 2 | 1937..1948-1952 | Jamaica with its Cayman dependency: JAM-1800-2025 is Jamaica alone |
| `british burma; french indochina` | composite | 1 | 2 | 1934-1938 | Burma plus French Indochina: no row |
| `australian cocos islands; british christmas island` | composite | 1 | 2 | 1947 | the Cocos plus Christmas Island: no row |
| `japanese pescadores; us taiwan` | ambiguous | 1 | 1 | 1932 | a US prefix on Japanese Taiwan inside a compound (1932): the same slip as 'us taiwan' |
| `french reunion; rhodesia and nyasaland federation` | ambiguous | 1 | 1 | 1954 | Reunion and the Rhodesian federation in one label: a normalisation slip |
| `french morocco; french tunisia` | composite | 1 | 1 | 1951 | French Morocco plus Tunisia: no row is the pair |
| `british togoland; french togoland` | composite | 1 | 1 | 1921-1925 | the two Togoland mandates, 1921-1925: no row after GTO-1884-1920 |
| `british nigeria: north; british north cameroon` | composite | 1 | 1 | 1934-1938 | the Northern Provinces plus the Northern Cameroons: no row |
| `british montserrat; british saint kitts and nevis; british virgin islands` | composite | 1 | 1 | 1951 | three Leeward Islands presidencies: no row |
| `british aden; british khuriya muriya` | ambiguous | 1 | 1 | 1937 | 1937 only: IIA's 7,500 ha sits in the same table cell as 'british aden; british perim' (20,700 ha), so it is not the colony; 1947 routes to ADC-1937-1967 |

### New polities (2026-10-01, second step)

Twenty-six territories the harmonized dataset reports on their own got a row, each from a polygon
source already used here or fetched by an existing script (GADM 4.1 MYS and COD per-country files,
`FETCH_ONLY` in `scripts/sources/gadm-4.1/fetch.sh`); facts from
[wikipedia-harmonize-audit-2026-10-01](wikipedia-harmonize-audit-2026-10-01.md). Each page states
its polygon status, the km2 reasoning and why it exists.

| polity | labels | years | pairs | rows |
|---|---|---|---:|---:|
| [IDN-JVM-1800-1949](../polities/idn-jvm-1800-1949.md) | `dutch java; dutch madura` | 1909..1948 | 45 | 2,138 |
| [COD-LEO-1933-1962](../polities/cod-leo-1933-1962.md) | `belgian congo: leopoldville` | 1937..1960 | 11 | 577 |
| [KWA-1905-1945](../polities/kwa-1905-1945.md) | `japanese kwantung` | 1909..1939 | 31 | 498 |
| [MYS-07-1826-1946](../polities/mys-07-1826-1946.md) | `british penang` | 1909..1924 | 17 | 250 |
| [MYS-04-1826-1946](../polities/mys-04-1826-1946.md) | `british malacca` | 1909..1924 | 17 | 240 |
| [MYS-15-1907-1946](../polities/mys-15-1907-1946.md) | `british labuan` | 1909..1921 | 14 | 181 |
| [MYS-01-1909-1946](../polities/mys-01-1909-1946.md) | `british johor` | 1909-1913..1929 | 21 | 155 |
| [MYS-03-1909-1946](../polities/mys-03-1909-1946.md) | `british kelantan` | 1909-1913..1929 | 20 | 141 |
| [MYS-02-1909-1946](../polities/mys-02-1909-1946.md) | `british kedah` | 1909-1913..1929 | 18 | 89 |
| [MYS-11-1909-1946](../polities/mys-11-1909-1946.md) | `british terengganu` | 1909-1913..1945 | 29 | 74 |
| [IDN-BLB-1800-1949](../polities/idn-blb-1800-1949.md) | `dutch bali; dutch lombok` | 1934-1938..1948 | 6 | 70 |
| [NGA-N-1914-1961](../polities/nga-n-1914-1961.md) | `british nigeria: north` | 1932..1960 | 14 | 64 |
| [MYS-09-1909-1946](../polities/mys-09-1909-1946.md) | `british perlis` | 1909-1913..1939 | 26 | 63 |
| [GNG-1900-1920](../polities/gng-1900-1920.md) | `german new guinea` | 1909-1913..1917 | 9 | 36 |
| [NGA-S-1914-1967](../polities/nga-s-1914-1967.md) | `british nigeria: south` | 1932..1939 | 5 | 22 |
| [CHT-1950-2025](../polities/cht-1950-2025.md) | `china (incl manchuria); taiwan`, `china; taiwan` | 1948-1950..1954 | 6 | 21 |
| [CZE-CL-1938-1945](../polities/cze-cl-1938-1945.md) | `czechoslovakia: bohemia, moravia, silesia` | 1939..1944 | 6 | 18 |
| [GEI-1892-1916](../polities/gei-1892-1916.md) | `british gilbert and ellice islands` | 1909-1913..1915 | 4 | 6 |
| [MYS-05-1909-1946](../polities/mys-05-1909-1946.md) | `british negri sembilan` | 1911..1929 | 5 | 6 |
| [MYS-06-1909-1946](../polities/mys-06-1909-1946.md) | `british pahang` | 1911..1929 | 5 | 6 |
| [MYS-08-1909-1946](../polities/mys-08-1909-1946.md) | `british perak` | 1911..1929 | 5 | 6 |
| [MYS-10-1909-1946](../polities/mys-10-1909-1946.md) | `british selangor` | 1911..1929 | 5 | 6 |
| [CZE-CL-1945-1993](../polities/cze-cl-1945-1993.md) | `czechoslovakia: bohemia, moravia, silesia` | 1945 | 1 | 3 |
| [CZE-CL-1918-1938](../polities/cze-cl-1918-1938.md) | `czechoslovakia: bohemia, moravia, silesia` | 1934-1938 | 1 | 3 |
| [BIH-1878-1918](../polities/bih-1878-1918.md) | `bosnia and herzegovina` | 1911..1913 | 2 | 3 |
| [CHT-1949-1950](../polities/cht-1949-1950.md) | `china; taiwan` | 1949 | 1 | 2 |

Harmonized dataset after both steps: **13,227 of 14,813 pairs (89.3%) and
684,876 of 794,782 value rows (86.2%) routed**. The label list: 13,313 of
14,902 pairs route. `china; taiwan` 1949-1954 (and `china (incl manchuria); taiwan` 1953) leave Taiwan alone
(TWN-1945-2025) for the combined rows CHT-1949-1950 and CHT-1950-2025. The same-cell check of the
first step: 65 cells after, against 67 before (the two `china; taiwan` cells that shared TWN with
`taiwan`).

Re-edged so that sums count each part once: IDN-JAV-1800-1949 and IDN-MAD-1800-1949 now sit under
IDN-JVM-1800-1949, IDN-BA-1800-1949 and IDN-LOM-1800-1949 under IDN-BLB-1800-1949.

Not created, and why:

- **German Alsace-Lorraine (1871-1918)**: no row routes there; `france: alsace` is Alsace alone
  (Bas-Rhin and Haut-Rhin), now resolved in Batch 2 below (`FRA-ALS-1871-1919` and
  `FRA-ALS-1919-2025`, with `FRA-67-1919-2025` and `FRA-68-1919-2025` re-edged under
  `FRA-ALS-1919-2025` per WP-P3).
- **The Northern and Southern Cameroons apart, and the Eastern and Western Regions of Nigeria**: no
  fetched polygon draws the line between them (GADM NGA and CMR are not fetched); the harmonized
  dataset carries the Cameroons only together.
- **Kenya with Uganda** (`british kenya; british uganda`, 1,362 rows) and the other compound labels
  listed above: left out of the 2026-10-01 audit brief; resolved from exact local-geodata unions in
  Batch 2 below (2026-12-13, #706).
- **Somaliland under British military administration** and **the US Pacific Islands 1945-1947**:
  see the first step (no change of territory; back_cast respectively).

### Batch 2: local-geodata polities and exact unions (2026-12-13, #706)

Eighty new polities (56 new `constructed` union/difference/island recipes in
`scripts/sources/constructed/build.py` plus 24 direct bindings to already-local GADM 4.1, CShapes
2.0, and existing constructed geometries) and **96 `whep-normalize`-scoped aliases** (including 1
alias on existing [SHN-RA-1938-2025](../polities/shn-ra-1938-2025.md)) resolve **82 previously
unresolved labels / 550 `(year, label)` pairs** (and **2,352+ documented harmonized value rows**)
across all three unresolved tables above, following standing policies WP-P2, WP-P3, WP-P5, and
WP-P6b (facts verified in
[wikipedia-whep-normalize-2026-12-13](wikipedia-whep-normalize-2026-12-13.md)):

| table in this document | before (unresolved) | resolved in batch 2 | after (remaining) |
|---|---:|---:|---:|
| Unresolved territories (label list) | 132 labels, 1,031 pairs | **48 labels, 338 pairs** | 84 labels, 693 pairs |
| Compound & other unresolved (harmonized) | 66 labels, 335 pairs (3,274 rows) | **32 labels, 210 pairs (2,333 rows)** | 34 labels, 125 pairs (941 rows) |
| Qualified unrouted (WP-P5) | 5 labels, 10 pairs (194 rows) | **2 labels, 2 pairs (19 rows)** | 3 labels, 8 pairs (175 rows) |
| **Total batch 2 reduction** | | **82 labels, 550 pairs (2,352+ rows)** | |

Groups added (zero overlap with layer-B routing — every alias is scoped to `source = whep-normalize`):

- **Qualified labels (WP-P5)**: [AUS-XVIC-1901-2025](../polities/aus-xvic-1901-2025.md) (`australia (excl victoria)`), [CHNT-1947-1949](../polities/chnt-1947-1949.md) (`china (incl jehol, manchuria, sikang, sinkiang, taiwan, tibet)`); pinned in `scripts/crosscheck_matchers.py` (`QUALIFIED_LABEL_YEARS`).
- **Major compound unions & eras**: [KEUG-1907-1924](../polities/keug-1907-1924.md) and [KEUG-1924-1962](../polities/keug-1924-1962.md) (Kenya + Uganda, 1,367 rows), [EGYSYR-1925-1961](../polities/egysyr-1925-1961.md) (Egypt + Syria / UAR, 392 rows), [TCAC-1921-1941](../polities/tcac-1921-1941.md) (Transcaucasia), [KORP-1953-2025](../polities/korp-1953-2025.md) (Korean Peninsula post-armistice), [KRN-1910-1945](../polities/krn-1910-1945.md) and [KRN-1945-1948](../polities/krn-1945-1948.md) (Korea north of 38th parallel), [HIM4-1913-2025](../polities/him4-1913-2025.md) (Bhutan + Tibet + Nepal + Sikkim), [TCDCAF-1906-1912](../polities/tcdcaf-1906-1912.md)/[1912-1919](../polities/tcdcaf-1912-1919.md)/[1919-1960](../polities/tcdcaf-1919-1960.md), [GABCOG-1912-1919](../polities/gabcog-1912-1919.md)/[1919-1960](../polities/gabcog-1919-1960.md), [AEFXG-1919-1960](../polities/aefxg-1919-1960.md), [INDPAK-1947-1949](../polities/indpak-1947-1949.md)/[1949-1971](../polities/indpak-1949-1971.md), [UKCD-1800-2025](../polities/ukcd-1800-2025.md), [SOMBI-1908-1960](../polities/sombi-1908-1960.md), [CANUSA-1886-1949](../polities/canusa-1886-1949.md), [COM-1886-1946](../polities/com-1886-1946.md), [MDGCOM-1886-1960](../polities/mdgcom-1886-1960.md), [RHOD-1911-1953](../polities/rhod-1911-1953.md), [SYL-1953-1967](../polities/syl-1953-1967.md), plus [SHN-RA-1938-2025](../polities/shn-ra-1938-2025.md) alias.
- **Exact local-GADM islands, dependencies & Caribbean/Oceania unions**: Makatea ([PYF-MAK-1880-2025](../polities/pyf-mak-1880-2025.md)), Banaba ([KIR-BAN-1900-2025](../polities/kir-ban-1900-2025.md)), Nauru + Banaba ([NRUBAN-1900-1952](../polities/nruban-1900-1952.md)), Phoenix Islands ([KIR-PHX-1937-2025](../polities/kir-phx-1937-2025.md)), Perim ([YEM-PRM-1857-1967](../polities/yem-prm-1857-1967.md)), Socotra ([YEM-SOC-1886-1967](../polities/yem-soc-1886-1967.md)), Aden + Socotra ([ADCSOC-1886-1967](../polities/adcsoc-1886-1967.md)), Kuria Muria ([OMN-KM-1854-1967](../polities/omn-km-1854-1967.md)), French sub-Antarctic WP-P3 tree ([ATF-AKS-1893-2025](../polities/atf-aks-1893-2025.md), [ATF-KER-1893-2025](../polities/atf-ker-1893-2025.md), [ATF-AMS-1892-2025](../polities/atf-ams-1892-2025.md), [ATF-STP-1892-2025](../polities/atf-stp-1892-2025.md), [ATF-JDN-1897-2025](../polities/atf-jdn-1897-2025.md)), Dutch Caribbean WP-P3 tree ([ANT-SMSE-1816-2010](../polities/ant-smse-1816-2010.md), [ANT-SXM-1816-2010](../polities/ant-sxm-1816-2010.md), [BES-SE-1816-2010](../polities/bes-se-1816-2010.md)), [WIF-1958-1962](../polities/wif-1958-1962.md), [JAMTCA-1873-1962](../polities/jamtca-1873-1962.md), [JAMCYM-1863-1962](../polities/jamcym-1863-1962.md), [FWI-1816-2025](../polities/fwi-1816-2025.md), [COKTKL-1926-1965](../polities/coktkl-1926-1965.md), [ATGKNA-1937-1960](../polities/atgkna-1937-1960.md), [JAMVCT-1937-1962](../polities/jamvct-1937-1962.md), [JAMLCA-1937-1962](../polities/jamlca-1937-1962.md), [MSRKNA-1937-1960](../polities/msrkna-1937-1960.md), [CCKCXR-1888-1958](../polities/cckcxr-1888-1958.md), Labrador ([NFL-LAB-1907-1949](../polities/nfl-lab-1907-1949.md)), Johnston/Midway/Wake ([JHN-1858-2025](../polities/jhn-1858-2025.md), [MDW-1867-2025](../polities/mdw-1867-2025.md), [WKI-1899-2025](../polities/wki-1899-2025.md)), Campbell Island ([NZL-CMP-1840-2025](../polities/nzl-cmp-1840-2025.md)), Gaza Strip ([PSE-GZ-1948-2025](../polities/pse-gz-1948-2025.md)).
- **Libya WP-P3 tree**: [CYR-1912-1925](../polities/cyr-1912-1925.md), [CYR-1925-1934](../polities/cyr-1925-1934.md), [CYR-1934-1943](../polities/cyr-1934-1943.md), [CYR-1951-1963](../polities/cyr-1951-1963.md), [TRP-1912-1943](../polities/trp-1912-1943.md), [TRP-1951-1963](../polities/trp-1951-1963.md), [FEZ-1951-1963](../polities/fez-1951-1963.md), [LBY-CT-1934-1963](../polities/lby-ct-1934-1963.md), [LBY-CF-1943-1963](../polities/lby-cf-1943-1963.md).
- **Europe, Africa & Asia eras and subunits**: Peninsular Spain aggregates ([ESP-PEN-1833-2025](../polities/esp-pen-1833-2025.md), [ESP-PENC-1833-2025](../polities/esp-penc-1833-2025.md), [ESP-XPL-1833-2025](../polities/esp-xpl-1833-2025.md)), Saarland post-1957 ([DEU-SL-1957-2025](../polities/deu-sl-1957-2025.md)), French Zone and Bizone ([DEU-FRZ-1945-1950](../polities/deu-frz-1945-1950.md), [DEU-BIZ-1945-1950](../polities/deu-biz-1945-1950.md), with WP-P5 `back_cast` pre-war columns), Greater Berlin 1920-1938 ([BRL-1920-1938](../polities/brl-1920-1938.md)), Greek Dodecanese ([GRC-DOD-1947-2025](../polities/grc-dod-1947-2025.md)), Alsace WP-P3 tree ([FRA-ALS-1871-1919](../polities/fra-als-1871-1919.md), [FRA-ALS-1919-2025](../polities/fra-als-1919-2025.md)), Cape Province 1910-1994 ([ZAF-CAP-1910-1994](../polities/zaf-cap-1910-1994.md)), Manchuria 1907-1921 ([MAN-1907-1921](../polities/man-1907-1921.md), with Kwantung re-edged under it for 1907-1921 per WP-P3), Southern Territories of Algeria ([DZA-TSD-1902-1957](../polities/dza-tsd-1902-1957.md)), and pre-treaty Spitsbergen ([SVB-1900-1925](../polities/svb-1900-1925.md)).

### Batch 3: GADM 4.1 sub-colonial polygons and remaining unambiguous territories (2026-12-24, #706)

Seventy-two new polities (53 new `constructed` recipes in `scripts/sources/constructed/build.py`
— adding 10 reproducible GADM 4.1 per-country extracts `NGA GNQ SLV TLS MOZ SEN MLT MUS TWN SYR`
to `FETCH_ONLY` in `scripts/sources/gadm-4.1/fetch.sh` — plus 19 direct bindings to GADM 4.1,
CShapes 2.0, Cliopatria, and existing constructed polygons) and **82 `whep-normalize`-scoped
aliases** (80 on new polities plus 2 on existing [PLW-1953-2025](../polities/plw-1953-2025.md) and
[TNG-1912-1956](../polities/tng-1912-1956.md)) resolve **77 distinct previously unresolved labels /
615 `(year, label)` pairs** (and **832+ harmonized value rows**) across all three unresolved tables
above under standing policies WP-P2, WP-P3, WP-P4, WP-P5, WP-P6b, WP-P7, and WP-P8 (facts verified
in [wikipedia-whep-normalize-2026-12-24](wikipedia-whep-normalize-2026-12-24.md)):

| table in this document | before batch 3 | resolved in batch 3 | after batch 3 |
|---|---:|---:|---:|
| Unresolved territories (label list) | 82 labels, 693 pairs | **53 labels, 527 pairs** | 29 labels, 166 pairs |
| Compound & other unresolved (harmonized) | 34 labels, 125 pairs (941 rows) | **24 labels, 87 pairs (832 rows)** | 10 labels, 38 pairs (109 rows) |
| Qualified unrouted (WP-P5, `QUALIFIED_LABEL_YEARS`) | 6 territorial labels (`None`) | **3 labels, 12 label-years** (+1 pair beyond T1) | 3 territorial labels + 2 handover-1960 rows |
| **Deduplicated batch 3 reduction** | | **77 labels, 615 pairs (832+ rows)** | |

*(Note: Batch 2's summary table counted 84 remaining labels in Table 1 before PR `#751` cleared the
two `dberror` Nigeria rows `british north nigeria` / `british south nigeria` 1913, leaving 82 live
unresolved labels / 693 pairs at Batch 3 start.)*

Groups added (zero overlap with layer-B routing — every alias is scoped to `source = whep-normalize`,
and 7 polity names were explicitly disambiguated so no `name_after_iso_year_gap` or stated-area
lexicon lookup shifts):

- **Nigeria & British Cameroons**: [BCM-N-1916-1961](../polities/bcm-n-1916-1961.md) and
  [BCM-S-1916-1961](../polities/bcm-s-1916-1961.md) (exact CShapes `472 ∩ 475` and `472 ∩ 471`
  partition, 45,811 & 41,678 km2, 92 pairs), [NGA-E-1939-1967](../polities/nga-e-1939-1967.md) and
  [NGA-W-1939-1963](../polities/nga-w-1939-1963.md) (GADM NGA Eastern & Western Regions inside
  `NGA-S-1914-1967`), [NGNC-1916-1961](../polities/ngnc-1916-1961.md), and
  [BFCM-1960-1961](../polities/bfcm-1960-1961.md).
- **Spanish Guinea**: [GNQ-FPO-1886-1968](../polities/gnq-fpo-1886-1968.md) (Bioko + Annobon, 44
  pairs) and [GNQ-RMU-1886-1968](../polities/gnq-rmu-1886-1968.md) (Rio Muni).
- **French Indochina & Burma**: exact 63-province GADM VNM partition completing Tonkin —
  [VNM-ANN-1887-1954](../polities/vnm-ann-1887-1954.md) (Annam),
  [VNM-COC-1887-1954](../polities/vnm-coc-1887-1954.md) (Cochinchina),
  [VNM-TON-1945-1954](../polities/vnm-ton-1945-1954.md), pairwise aggregates
  [VNM-CT-1887-1954](../polities/vnm-ct-1887-1954.md),
  [VNM-AC-1887-1954](../polities/vnm-ac-1887-1954.md),
  [VNM-AT-1887-1954](../polities/vnm-at-1887-1954.md), post-1954 four-state Indochina
  [INDCH-1954-1975](../polities/indch-1954-1975.md) (56 rows), and
  [BURIC-1934-1954](../polities/buric-1934-1954.md).
- **GADM 4.1 `FETCH_ONLY` colonial subunits**: San Salvador Department
  ([SLV-SS-1824-2025](../polities/slv-ss-1824-2025.md)), Atauro/Kambing
  ([TLS-AT-1859-2025](../polities/tls-at-1859-2025.md)), Portuguese Mozambique three-way partition
  split at 1929 per WP-P2 ([MOZ-NYA-1891-1929](../polities/moz-nya-1891-1929.md),
  [MOZ-CMP-1891-1942](../polities/moz-cmp-1891-1942.md),
  [MOZ-COL-1891-1929](../polities/moz-col-1891-1929.md),
  [MOZ-COL-1929-1942](../polities/moz-col-1929-1942.md)), Dakar
  ([SEN-DK-1924-1946](../polities/sen-dk-1924-1946.md)), Gozo
  ([MLT-GZ-1800-2025](../polities/mlt-gz-1800-2025.md)), Mauritius WP-P3 dependency tree
  ([MUS-RO-1814-2025](../polities/mus-ro-1814-2025.md),
  [MUS-XROD-1814-1965](../polities/mus-xrod-1814-1965.md),
  [MUS-DEP-1814-1965](../polities/mus-dep-1814-1965.md)), Pescadores/Penghu
  ([TWN-PEN-1895-1945](../polities/twn-pen-1895-1945.md)), and Alawite State
  ([SYR-ALW-1920-1936](../polities/syr-alw-1920-1936.md)).
- **Micronesia (WP-P7)**: [PLW-1914-1953](../polities/plw-1914-1953.md) (+ `us palau` 1953-1960 on
  `PLW-1953-2025`), Angaur ([PLW-010-1899-2025](../polities/plw-010-1899-2025.md)),
  [MNP-1899-1986](../polities/mnp-1899-1986.md), [CAR-1945-1978](../polities/car-1945-1978.md),
  and [GMIC-1899-1914](../polities/gmic-1899-1914.md).
- **Eritrea-Ethiopia Federation (WP-P8)**: [ETH-XERI-1952-1993](../polities/eth-xeri-1952-1993.md)
  and [ETH-ERI-1952-1993](../polities/eth-eri-1952-1993.md) (0.03% overlap inside `ETH-1952-1993`,
  `iso3: NA` avoiding collision with the sovereign `ERI` family).
- **Morocco, Ifni & Rio de Oro**: post-1956 disjoint zones inside `MAR-1956-1958`/`MAR-1958-1975`
  ([MAR-FRZ-1956-1975](../polities/mar-frz-1956-1975.md),
  [MAR-SPN-1956-1975](../polities/mar-spn-1956-1975.md),
  [MAR-TNG-1956-1975](../polities/mar-tng-1956-1975.md)), Spanish Morocco North/South
  ([SMO-N-1912-1956](../polities/smo-n-1912-1956.md),
  [SMO-S-1912-1958](../polities/smo-s-1912-1958.md)), combined French+Spanish Morocco
  ([MARSM-1912-1956](../polities/marsm-1912-1956.md), 109 rows), Rio de Oro south of 26 N
  ([ESH-RDO-1884-1958](../polities/esh-rdo-1884-1958.md)), Spanish Ifni
  ([MAR-IFN-1934-1969](../polities/mar-ifn-1934-1969.md), 8 Ait Baamrane communes, 1,600 vs 1,502
  km2), plus 1911 `back_cast` on `TNG-1912-1956`.
- **Indonesia, Malaya/Borneo, West/North Africa, East Asia & clean historical eras**: post-1951
  Indonesia ([IDN-JVM-1951-1963](../polities/idn-jvm-1951-1963.md),
  [IDN-OTH-1951-1963](../polities/idn-oth-1951-1963.md),
  [IDN-BLB-1951-1963](../polities/idn-blb-1951-1963.md),
  [IDN-BO-1951-1963](../polities/idn-bo-1951-1963.md),
  [IDN-JO-1951-1963](../polities/idn-jo-1951-1963.md)), East Coast of Sumatra
  ([IDN-SUME-1873-1942](../polities/idn-sume-1873-1942.md), 94,997 vs 94,583 km2),
  [IDN-JS-1800-1949](../polities/idn-js-1800-1949.md),
  [IDN-JMS-1800-1949](../polities/idn-jms-1800-1949.md),
  [IDN-NNG-1828-1949](../polities/idn-nng-1828-1949.md),
  [IDNG-1949-1963](../polities/idng-1949-1963.md); Malaya/Borneo/Singapore composites
  ([FMSSG-1909-1946](../polities/fmssg-1909-1946.md) 320 rows,
  [PMS-1909-1946](../polities/pms-1909-1946.md), [BBRN-1888-1963](../polities/bbrn-1888-1963.md),
  [SGPCXR-1900-1958](../polities/sgpcxr-1900-1958.md),
  [SGPCC-1903-1956](../polities/sgpcc-1903-1956.md)); West/North Africa & East Asia composites
  ([SENMLI-1919-1944](../polities/senmli-1919-1944.md) 174 rows,
  [CMRAEF-1919-1960](../polities/cmraef-1919-1960.md),
  [BTFTO-1920-1957](../polities/btfto-1920-1957.md),
  [MARTUN-1911-1956](../polities/martun-1911-1956.md),
  [CHNTW-1932-1945](../polities/chntw-1932-1945.md),
  [CHNMC-1932-1945](../polities/chnmc-1932-1945.md)); and Ottoman Tripolitania
  ([OTT-TRP-1835-1912](../polities/ott-trp-1835-1912.md)), French Congo 1906-1910
  ([FCG-1906-1910](../polities/fcg-1906-1910.md)), Former British Somaliland 1960
  ([SOM-SL-1960-1961](../polities/som-sl-1960-1961.md)), Memel Territory
  ([MEM-1920-1923](../polities/mem-1920-1923.md)), pre-1937 Ryukyus
  ([RYU-1879-1937](../polities/ryu-1879-1937.md)), Greek Aegean excluding Dodecanese
  ([GRC-AEG-1913-1947](../polities/grc-aeg-1913-1947.md)), and Jammu & Kashmir princely state
  ([IND-JK-1846-1947](../polities/ind-jk-1846-1947.md)).

**Remaining unresolved after Batch 3 (intentionally not invented):**

- *Normalisation slips & same-cell collisions* (9 labels / 26p in Table 1; 7 labels / 29p / 49r in
  Table 2): `us karafuto/korea/kwantung/manchukuo/taiwan/pescadores`, `french southern reunion`,
  `rhodesia and nyasaland federation: belgian ruanda urundi`, `aegean economic zone`,
  `dutch east indies: other islands; dutch java; dutch madura`,
  `us caroline/mariana/marshall/palau`, `spanish fernando po; spanish rio muni`,
  `british zanzibar; union of south africa`, `japanese pescadores; us taiwan`,
  `french reunion; rhodesia and nyasaland federation`, `british aden; british khuriya muriya` 1937.
- *Historical borders unavailable in GADM/CShapes/Cliopatria* (20 labels / 140p in Table 1; 3
  labels / 9p / 60r in Table 2; 2 qualified Russian remainder labels in Table 3): British India
  Princely States / British Provinces (70p; needs vectorized 1931 Imperial Atlas), Imperial Russia
  9/other provinces & excl Far East/Transcaucasia/Turkestan (19p + 5 qualified pairs; needs
  historical guberniya/oblast shapefile), French Morocco western/eastern zones (8p / 58r), Spanish
  North Africa (8p, ambiguous plazas vs zone), Chinese leased territories/concessions (`british
  weihaiwei`, `french indochina: guangzhouwan`, `german kiautschou bay`, `tianjin foreign
  concessions`: modern GADM ADM3 deviates 46-128% from concession areas), `china: jehol` (overlaps
  sibling `MAN-1945-1950` by 24.4% under `CHN-1947-1949`) & `china: sikang` (disputed de facto vs
  ROC border), `fiume` (GADM Rijeka 41.2 km2 includes Susak vs 28 km2 Free State, +47%), `germany:
  berlin east` (GADM DEU has one unsplit Berlin polygon), `nigeria: lagos` / `british nigeria:
  lagos` (1954-1967 Federal Territory was 70 km2; GADM merges 230 km2 of Lagos Lagoon into Lagos
  Island LGA = 4.7x overstatement), `british north cameroon: adamawa, bornu` (Benue trust strip not
  in GADM ADM1), `sheikh said` (5p), `french guadeloupe: saint vincent, marie galante` (4p, mixed
  British St Vincent / Saintes slip), plus the 2 exclusive-1960 handover rows (`french west africa
  (former)` 1960, `italian somaliland (former)` 1960).

### Batch 4: British India 1941 partition, USSR remainder, Berlin ALKIS, Lagos, and remaining deterministic territories (2026-12-25, #706)

Fourteen new polities (12 new `constructed` recipes in `scripts/sources/constructed/build.py` —
adding reproducible fetchers for India State Stories 1941 districts (`scripts/sources/india-1941/fetch.sh`),
Berlin Senate ALKIS Ortsteile WFS (`scripts/sources/berlin-alkis/fetch.sh`), geoBoundaries v6.0.0 NGA ADM2
(`scripts/sources/geoboundaries-6.0/fetch.sh`), and eight GADM 4.1 `FETCH_ONLY` per-country extracts
`PAK HRV RUS KAZ UZB TKM KGZ TJK` — plus 2 non-overlapping reuses of existing `ITS-1908-1960` and
`AOF-1895-1960` geometries) and **19 `whep-normalize`-scoped aliases** resolve **18 distinct previously
unresolved labels / 109 `(year, label)` pairs** (and **164+ harmonized value rows**) across all three
unresolved tables above under standing policies WP-P2, WP-P3, WP-P4, WP-P5, WP-P6b, and WP-P7 (facts
verified in [wikipedia-whep-normalize-2026-12-25](wikipedia-whep-normalize-2026-12-25.md)):

| table in this document | before batch 4 | resolved in batch 4 | after batch 4 |
|---|---:|---:|---:|
| Unresolved territories (label list) | 29 labels, 166 pairs | **11 labels, 93 pairs** | 18 labels, 73 pairs |
| Compound & other unresolved (harmonized) | 10 labels, 38 pairs (109 rows) | **3 labels, 9 pairs (60 rows)** | 7 labels, 29 pairs (49 rows) |
| Qualified unrouted (WP-P5, `QUALIFIED_LABEL_YEARS`) | 3 territorial labels + 2 handover-1960 rows | **5 labels, 12 label-years** (+7 pairs beyond T1, 104+ rows) | **0 territorial labels** (only `other countries in asia (excl china)` residual) |
| **Deduplicated batch 4 reduction** | | **18 labels, 109 pairs (164+ rows)** | |

Groups added (zero Layer-B routing changes — every alias is scoped to `source = whep-normalize`, and
0/1,517 existing geometries experience any WKB SHA256 drift):

- **British India constitutional partition (70 pairs)**: [IND-PST-1886-1947](../polities/ind-pst-1886-1947.md)
  (Princely States, 1,836,950 vs 1,845,361 km2 IIA stated, -0.46%), [IND-BRP-1886-1937](../polities/ind-brp-1886-1937.md)
  (British Provinces incl. Burma, 3,052,931 vs 2,825,837 km2 IIA, +8.0%), and
  [IND-BRP-1937-1947](../polities/ind-brp-1937-1947.md) (British Provinces excl. Burma, 2,386,238 vs
  2,225,950 km2 IIA, +7.2%, plus WP-P5 `back_cast` for `british india (excl burma): british provinces`
  1932-1936). Under WP-P3, `HYD-1724-1948`, `IND-JK-1846-1947`, and `IND-SK-1890-2025` are re-edged
  inside `IND-PST-1886-1947`, while `IND-AN-1868-2025` and `MMR-1885-2025` are re-edged inside
  `IND-BRP-1886-1937`.
- **USSR / Russia excluding Far East, Transcaucasia, and Turkestan (5 pairs, 104 rows)**:
  [F228-XFTT-1921-1926](../polities/f228-xftt-1921-1926.md) (16,036,125 km2, 0.00% overlap with
  `TCAC-1921-1941` inside `F228-1921-1940`), resolving both `ussr (excl far east, transcaucasia,
  turkestan)` (1922-1925) and WP-P5 `back_cast` `russia (excl far east, transcaucasia, turkestan)`
  (1909-1913).
- **French Morocco Western & Eastern Zones (4 labels, 8 pairs, 58 rows)**:
  [MAR-W-1912-1925](../polities/mar-w-1912-1925.md) (297,920 km2) and
  [MAR-E-1912-1925](../polities/mar-e-1912-1925.md) (52,343 km2), exact 2-way partition of
  `MAR-1911-1956`.
- **East Berlin (2 pairs)**: [EBL-1949-1990](../polities/ebl-1949-1990.md) (407.79 vs 403-409 km2
  official, Berlin Senate ALKIS official 45 Soviet-sector Ortsteile inside `BRL-1949-1990`).
- **1960 handover aggregates (2 pairs, completing 100% of territorial `QUALIFIED_LABEL_YEARS`)**:
  [SOM-IS-1960-1961](../polities/som-is-1960-1961.md) (464,316 km2, exact complement of
  `SOM-SL-1960-1961` inside `SOM-1960-2025`) and [FAOF-1960-1961](../polities/faof-1960-1961.md)
  (4,623,223 km2, wired to its 8 independent 1960 member states under WP-P7).
- **Federal Territory of Lagos, Northern Cameroons divisions, Weihaiwei, Sheikh Said, and Fiume**:
  [NGA-LA-1954-1967](../polities/nga-la-1954-1967.md) (geoBoundaries NGA ADM2 land-only 4 core LGAs
  minus `NGA-W-1939-1963`, 0.00% overlap inside `NGA-S-1914-1967`),
  [BCM-AB-1916-1961](../polities/bcm-ab-1916-1961.md) (41,453 vs 41,735 km2 official, -0.68%),
  [WEH-1898-1930](../polities/weh-1898-1930.md) (1898 treaty 10-mile coastal buffer, 752 vs 738-746
  km2 IIA, +0.85%), [YEM-SHS-1913-1938](../polities/yem-shs-1913-1938.md) (`YEM.21.11_1` Dhubab,
  1,526 vs 1,622 km2 IIA, -5.9%), and [FIU-1920-1924](../polities/fiu-1920-1924.md) (Rijeka west of
  the Rječina river, 26.5 vs 28 km2 official, -5.2%).

**Remaining unresolved after Batch 4 (0 territorial labels in Table 2; 0 territorial labels in
Table 3; 9 genuinely blocked/science-decision territorial labels + 9 slips in Table 1):**

- *Normalisation slips & same-cell collisions* (9 labels / 26p in Table 1; 7 labels / 29p / 49r in
  Table 2): unchanged from Batch 3 (never invent polities for typos or colliding table cells).
- *Blocked / science-decision territorial labels* (9 labels / 47p in Table 1 only):
  `russia: 9 provinces` (10p) & `russia: other provinces` (9p) (require Tsarist guberniya shapefile
  and edition-level IIA reconciliation), `spanish north africa` (8p; IIA states 213 km2 for
  *Posesiones del Norte de África* vs 29.2 km2 `CEM-1800-2025`, and 1937 overlaps `spain: ceuta;
  spain: melilla`), `tianjin foreign concessions` (6p; IIA `TIENTSIN` states 0.5 km2 = Italian
  Concession of Tientsin 46 ha, ambiguous vs all 8 concessions ~15 km2), `french indochina:
  guangzhouwan` (5p, 842 km2) & `german kiautschou bay` (3p, 552 km2) (no treaty-formula or vector
  boundary in GADM ADM3 without arbitrary hand-tuned clipping), `french guadeloupe: saint vincent,
  marie galante` (4p, British St Vincent / Les Saintes normalisation slip), `china: jehol` (1p;
  overlaps untouched sibling `MAN-1945-1950` by 24.4% under `CHN-1947-1949`), and `china: sikang`
  (1p; science decision between 230k km2 de facto ROC east of Jinsha vs 451k km2 de jure claim
  overlapping `TIB-1913-1950`).

### Batch 5: CC0 OpenHistoricalMap leases/concessions and Virtual Shanghai 1947 ROC provinces (2026-12-25, #706)

Five new deterministic polities (5 new `constructed` recipes in `scripts/sources/constructed/build.py`,
backed by two reproducibly fetched CC0 historical vector datasets: OpenHistoricalMap historical
boundaries via `scripts/sources/openhistoricalmap/fetch.sh` and Virtual Shanghai / ENP-China
1947–1949 ROC provincial boundaries via SHA256-pinned `scripts/sources/roc-provinces-1947/fetch.sh`)
and **5 `whep-normalize`-scoped aliases** resolve **5 of the 9 remaining Table 1 territorial labels /
16 `(year, label)` pairs** under standing policies WP-P2, WP-P3, WP-P4, WP-P6b, and WP-P7 (facts
verified in [wikipedia-whep-normalize-2026-12-25-batch5](wikipedia-whep-normalize-2026-12-25-batch5.md)):

| table in this document | before batch 5 | resolved in batch 5 | after batch 5 |
|---|---:|---:|---:|
| Unresolved territories (label list) | 18 labels, 73 pairs | **5 labels, 16 pairs** | 13 labels, 57 pairs (9 slips / 26p + 4 blocked / 31p) |
| Compound & other unresolved (harmonized) | 7 labels, 29 pairs (49 rows) | 0 (0 territorial remained) | 7 labels, 29 pairs (49 rows; 0 territorial) |
| Qualified unrouted (WP-P5, `QUALIFIED_LABEL_YEARS`) | 0 territorial labels | 0 (0 territorial remained) | **0 territorial labels** |
| **Deduplicated batch 5 reduction** | | **5 labels, 16 pairs** | |

Groups added (zero Layer-B routing changes — every alias is scoped to `source = whep-normalize`, and
0/1,532 existing geometries experience any WKB SHA256 drift):

- **Kiautschou Bay Leased Territory (3 pairs)**: [KIA-1898-1922](../polities/kia-1898-1922.md)
  (OpenHistoricalMap `relation 2889899` clipped to GADM 4.1 `CHN` ADM0 land; 541.08 shipped /
  549.20 raw vs 552.0 km2 German official, -0.51% raw / -1.98% shipped; 0.00% overlap with
  `WEH-1898-1930`).
- **Italian Concession of Tianjin (6 pairs)**: [TIJ-1901-1943](../polities/tij-1901-1943.md)
  (OpenHistoricalMap `way 199889935`; 0.45 km2 [45.33 ha] vs 0.458 km2 official / 0.5 km2 IIA
  stated across the exact 6 distinct IIA data years `1911, 1913, 1921, 1925, 1929, 1932` in
  `data/final/source_stated_areas.csv`, matching `tianjin foreign concessions` 1-for-1; nested
  under `CHN-P22-1939-1953` from 1939 per WP-P3).
- **Kwangchowan Leased Territory (5 pairs)**: [KGW-1898-1945](../polities/kgw-1898-1945.md)
  (OpenHistoricalMap `relation 2889933` clipped to GADM 4.1 Zhanjiang urban district
  `CHN.6.18.6_1`; 1,060.71 km2 `proxy` between the 842 km2 1900 land survey and 1,300 km2
  conventional area due to post-1958 Zhanjiang Bay / Donghai Dike coastal reclamation, parallel
  to `MAC-1800-2025`; nested under `CHN-P22-1939-1953` from 1939 per WP-P3).
- **Jehol (Rehe) and Sikang (Xikang) Provinces (2 pairs)**:
  [CHN-JEH-1945-1955](../polities/chn-jeh-1945-1955.md) (149,499.86 vs 179,980 km2 FAO 1952, -16.9%)
  and [CHN-SIK-1939-1955](../polities/chn-sik-1939-1955.md) (410,027.54 vs 451,520 km2 FAO 1952,
  -9.2%), from Virtual Shanghai / ENP-China 1947–1949 ROC provincial boundaries (CC0 1.0). FAO
  1952's 451,520 km2 stated area and 6-part China sum (9,700,330 vs 9,736,290 km2 whole) confirm
  Sikang's full 1947 ROC extent unambiguously; cross-source vintage straddles against modern GADM
  proxies (`MAN-1945-1950`, `MAN-1950-1955`, `CHN-XZ-1951-2025`, `CHN-P22-1939-1953`) are pinned
  in `validate_containment_sibling_overlaps.py`.

**Remaining unresolved after Batch 5 (0 territorial labels in Table 2; 0 territorial labels in
Table 3; 4 genuinely blocked/science-decision labels [31p] + 9 slips [26p] in Table 1):**

- *Normalisation slips & same-cell collisions* (9 labels / 26p in Table 1; 7 labels / 29p / 49r in
  Table 2): unchanged from Batch 3 (plus `french guadeloupe: saint vincent, marie galante`, 4p,
  confirmed via `iia_label_provenance.csv` to be a normalisation slip mixing Saint Vincent with
  Guadeloupe's Marie-Galante).
- *Remaining blocked / science-decision territorial labels* (3 labels / 27p + 1 slip / 4p = 4 labels / 31p in Table 1 only):
  `russia: 9 provinces` (10p) & `russia: other provinces` (9p) (DataverseNL `doi:10.34894/NQOASN`
  provides CC0 1897 Russian Empire guberniya polygons, but exact membership of IIA's 9 Asiatic
  governments — 4 Siberian + 5 Steppe/Central Asian vs 10-government variants — still requires
  primary-source verification against the printed IIA 1909–1921 yearbook footnote), `spanish north
  africa` (8p; `source_stated_areas.csv` confirms all 8 IIA data years `1911..1937` state `213.0`
  km2 beside `MAROC ESPAGNOL`, pointing to the *Plazas de Soberanía* rather than Spanish Morocco,
  but routing onto `CEM-1800-2025` [29.04 km2, 7.3x ratio] collides with `spain: ceuta; spain:
  melilla` in 1937 without access to the private `whep_data_normalize` table for a same-cell check),
  and `french guadeloupe: saint vincent, marie galante` (4p, normalisation slip).

### Conventions the audit questioned, re-checked

- **`british india` 1947 -> IND-1947-1949 stands.** The audit's rule gives a transition year to the
  polity valid for more of its days (British India held 226 of 1947's), but this repository gives a
  handover year to the INCOMING row (`wiki/README.md`, year convention; issue 74), and
  `british pakistan` 1947 goes to PAK-1947-1949 by the same rule. The label's 1947 rows are FAO
  1949-1950 columns, 33 of whose 80 (yearbook, table, variable, year) cells sit beside a separate
  `british pakistan` cell, so they are the Indian Union's territory on either reading. The alias basis
  now says so instead of "the successor convention".
- **`us philippines` 1947-1960 is a normalisation slip**, the class of `us taiwan`/`us karafuto`/`us
  kwantung`: the US prefix outlives independence (4 July 1946). The routing to PHL-1800-2025 stands --
  one row for the islands on both sides of 1946 -- and the alias is split at 1946/1947 so the 1947-1960
  half carries the caveat.
- **Estonia, Latvia and Lithuania switch to their SSR rows in 1940**, the year of the Soviet
  occupation (June) and annexation (August); the handover year belongs to the incoming row, so this
  is the convention applied, not an exception to it.
- **Guadeloupe and Martinique (one row each across the 1946 departmentalisation) against French Guiana
  and Reunion (split at 1946)**, and Greenland (one row across 1953): the year convention is applied
  consistently -- where a row splits, it splits at 1946 -- but whether a status change over the same
  territory makes a row at all is a polity-definition question the database answers both ways. It is
  recorded as a proposal in `wiki/log.md` (`proposal-status-change-splits`), not changed here.
- **Ex-Italian Somaliland under British military administration (1941-1950)** keeps the single row
  ITS-1908-1960. Libya's 1943-1951 rows exist because the country was administered as three
  territories (CYR, TRP, FEZ); Somaliland was administered whole, so it changed administrator, not
  territory, which the polity-definition rule does not split on.
- **`australia (excl victoria)` and `british india (excl burma)` no longer reach the whole
  country.** They used to share their base labels' key, because `matchlib.norm()` dropped
  parentheticals from source labels and the WHEP consumer built the same key. Fixed in both
  repositories at once on 2026-10-02: see "Qualified labels" below.

### Qualified labels (2026-10-02)

The matcher now keys a source label with its bracketed qualifier, and a qualified label may fall
back only to a polity name carrying the same qualifier, so a part or remainder cannot land on its
whole. Measured over all 14,813 pairs, resolved before and after the change with the same rules
(a period pair takes the polity covering most of its years): **37 pairs (972 rows of the harmonized
dataset) changed, all 12 labels carrying a qualifier and nothing else.** New rules re-route the
labels whose qualifier names the same territory as a polity; what is left:

| label | pairs (rows) | before | now |
|---|---:|---|---|
| `british india (excl burma)` 1926-1936 | 5 (19) | IND-1914-1937 (includes Burma, 13.6% of its area) | IND-1937-1947, `back_cast` (differs only by the Aden Settlement, 293 km2) |
| `british india (excl burma)` 1937 | 1 (4) | IND-1937-1947 | IND-1937-1947 |
| `french morocco (former)` 1956-1960 | 5 (365+) | MAR-1911-1958 (1956-57) / unrouted (1958-60) | MAR-FRZ-1956-1975 (added 2026-12-24, #706: former French Zone inside independent Morocco after `MAR-1911-1956` split) |
| `french west africa (former)` 1959 | 1 (22) | AOF-1895-1960 | AOF-1895-1960 |
| `italian somaliland (former)` 1946-1959 | 15 (365) | ITS-1908-1960 | ITS-1908-1960 |
| `ussr (incl dagestan)` 1934, 1939 | 2 (2) | F228-1921-1940 | F228-1921-1940 (Dagestan is in the RSFSR) |
| `china (incl manchuria); taiwan` 1953 | 1 (1) | CHT-1950-2025 | CHT-1950-2025 |
| `australia (excl victoria)` 1934-1938 | 1 (1) | AUS-1901-2025 | AUS-XVIC-1901-2025 (added 2026-12-13, #706: GADM 4.1 Australia minus Victoria) |
| `british mauritius: other islands (excl rodrigues)` 1937, 1957 | 2 | unrouted | MUS-XROD-1814-1965 (added 2026-12-24, #706: Agalega + St Brandon + Chagos inside `MUS-DEP-1814-1965`) |
| `british india (excl burma): british provinces` 1932-1936 | 5 | unrouted | IND-BRP-1937-1947, `back_cast` (added 2026-12-25, #706: British Provinces excl. Burma) |
| `russia (excl far east, transcaucasia, turkestan)` 1909-1913 | 1 (22) | F228-1905-1914 | F228-XFTT-1921-1926, `back_cast` (added 2026-12-25, #706: interwar USSR excl. Far East/Transcaucasia/Turkestan) |
| `ussr (excl far east, transcaucasia, turkestan)` 1922-1925 | 4 (82) | F228-1921-1940 | F228-XFTT-1921-1926 (added 2026-12-25, #706) |
| `china (incl jehol, manchuria, sikang, sinkiang, taiwan, tibet)` 1947 | 1 (18) | CHN-1947-1949 | CHNT-1947-1949 (added 2026-12-13, #706: CShapes 710 1947-1949 union Tibet 711) |
| `spanish morocco (former)` 1956-1960 | 5 | unrouted (SMO-1912-1956 ends exclusively 1956) | MAR-SPN-1956-1975 (added 2026-12-24, #706: former Northern Spanish Zone inside independent Morocco) |
| `french west africa (former)` 1960, `italian somaliland (former)` 1960 | 2 | the outgoing polity, via the bare label's end-year fallback | FAOF-1960-1961 / SOM-IS-1960-1961 (added 2026-12-25, #706: 1960 handover aggregates) |

All territorial qualified labels in `QUALIFIED_LABEL_YEARS` are now resolved; only the intentional
non-territory residual `other countries in asia (excl china)` remains `None`.

**Years only the label list states (fixed 2026-10-02, the same day).** The rules above were written
from the (label, year) pairs of the harmonized dataset, and four `(former)` labels also occur in the
label list (`year_polity.xlsx`) in EARLIER years the dataset does not carry: the later FAO yearbooks
print the label for the colonial unit's own back series (1934-1938 and 1947-1951/1948-1952 averages,
single years to 1955). Those 24 pairs were left unrouted by the first rule set and now have rules of
their own, on the same polity they reached before:

| label | pairs | polity (rule years) |
|---|---:|---|
| `french morocco (former)` 1934-1938, 1936, 1937, 1947-1951, 1948-1952, 1950-1955 | 11 | MAR-1911-1958, the French zone (1934-1955) |
| `spanish morocco (former)` 1934-1938, 1937, 1945, 1947-1951, 1948-1952, 1951-1955 | 10 | SMO-1912-1956, the Spanish zone without Tangier (1934-1955) |
| `french guinea (former)` 1947-1951, 1948-1952 | 2 | GIN-1894-1958 (1947-1952) |
| `french central african republic (former)` 1948-1952 | 1 | CAF-1919-1960 (1948-1952) |

(`french morocco (former)` 1956-1957 were already covered; `spanish morocco (former)` 1956 stays
unrouted as the table above records.) Re-measured over every pair of a bracketed label in either copy
(301 pairs, 30 labels) against the resolver of the commit before the qualifier fix: the only
remaining differences are the intended ones listed above. `scripts/crosscheck_matchers.py` now pins
every year each qualified label occurs in (`QUALIFIED_LABEL_YEARS`, 110 label-years), so a full-label
rule set that misses years of a label fails CI.

## Cross-check against layer B

3,247 (label, year) pairs coincide with a layer-B `country` string (case-insensitively, 136 labels).
Before the fix below, 3,220 resolved to the same polity as layer B and 27 did not; after it, 3,221 and 26:

- **fao1952 pre-war columns (24 pairs)**: `bulgaria`, `canada`, `czechoslovakia`, `finland`,
  `germany`, `japan`, `poland`, `romania` in 1934-1938, 1937, 1938 and 1939. fao1952 states those
  columns on post-war boundaries and layer B back-casts them; this list resolves them to the polity of
  the time, as iia's rows for the same labels and years do. The list has no source column, and its
  1934-1938 set demonstrably mixes IIA-type rows (it carries Estonia, Latvia and Lithuania, which FAO
  1952 does not report) with FAO-type ones (`british pakistan`, `germany: west`). Neither side is
  wrong; which one a pair needs depends on a source the sheet does not record.
- **Transition years (2 pairs)**: fao1952 `Libya` 1949 and `Libya: Cyrenaica` 1951 reach the ending
  polity through aliases whose inclusive `year_end` names that year (baselined by
  validate_alias_year_coverage); a new alias may not do that, so here `libya` 1949 goes to the
  successor LBY-1949-1951 and `libya: cyrenaica` 1951 stays unresolved.
- **iia `poland` 1909-1913 (1 pair, 13 layer-B rows) -- layer B was wrong, and is fixed.** It reached
  Congress Poland (POL-1815-1918, 130,180 km2) by its iso code. Its rye area is 5,087,178 ha against
  5,672,154 ha for 1925-1929; Congress Poland would need 39% of its whole area under rye. It is the
  interwar territory stated backwards, and an `iia` `back_cast` alias now sends it to POL-1921-1945.

## Findings about the database

- **NNI-1904-1913 and SNI-1906-1913 ended a year early (fixed 2026-12-13, PR #751).** Both protectorates lasted until
  amalgamation on 1 January 1914; renamed to `NNI-1904-1914` and `SNI-1906-1914` (exclusive `end_year: 1914`)
  and `whep-normalize` alias `year_end` extended to `1913` so `british north nigeria` 1913 and
  `british south nigeria` 1913 resolve cleanly.
- **`JPN-1895-1945` polygon omitted Karafuto (fixed 2026-12-13, PR #761).** `build_jpn_1895_1945()` now unions
  CShapes `7351` (Karafuto) into `JPN-1895-1945` (626,511.70 -> 658,618.91 km2; Karafuto containment 0% -> 100%).
- **Layer-B iia `singapore` mis-routed to all of British Malaya (fixed 2026-12-13, PR #761).** Re-routed from
  `GBM-1895-1946` (132,040 km2) to `STS-1826-1946` (Straits Settlements, 3,569.34 km2) via `applied_aliases.csv`.
- **Layer-B iia `malaysia` 1909-1944 (116 rows, partially fixed in PR #761).** Sixty rows are now routed via three
  item-scoped rules in `source_label_item_corrections.csv` (`FMS-1909-1946` / `GBM-1895-1946`); the residual 56
  mixed rows (`british borneo` tobacco and low-count rubber) require upstream IIA un-collapsing in `eduaguilera/whep`
  ([log decision-wp-p2-on-demand-684-706-686](../log.md#decision-wp-p2-on-demand-684-706-686)).
- **`matchlib.norm()` dropped parenthetical qualifiers (fixed 2026-10-02, #711).** Replaced with `matchlib.label_key()`
  and `.norm_polity_label()`, pinned by `QUALIFIED_LABEL_YEARS` in `scripts/crosscheck_matchers.py`.
- **Normalisation slips in the list itself**: `us karafuto`, `us korea`, `us kwantung`, `us
  manchukuo`, `us pescadores`, `us taiwan` (1931-1932) put a US prefix on Japanese territories;
  `rhodesia and nyasaland federation: belgian ruanda urundi` files a Belgian mandate under the
  Rhodesian federation; `us virgin islands` 1909-1916 names the Danish West Indies by their later
  sovereign (routed to DWI-1800-1917, as iia does). The US-prefixed Japanese labels are left
  unresolved rather than routed beside their `japanese ...` twins.
- **Remaining territories the database lacks after Batches 1–5**: 3 blocked/science-decision
  territorial labels (`russia: 9 provinces`, `russia: other provinces`, `spanish north africa`; 27
  pairs) plus 1 confirmed normalisation slip (`french guadeloupe: saint vincent, marie galante`; 4
  pairs) and the 9 original normalisation slips (26 pairs) in Table 1; 0 territorial labels remain
  in Tables 2 and 3.
