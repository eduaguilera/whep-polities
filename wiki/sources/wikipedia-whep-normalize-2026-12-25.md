---
source_slug: wikipedia-whep-normalize-2026-12-25
title: Wikipedia articles and historical GIS references for whep-normalize batch 4 territories (accessed 2026-12-25)
author: Wikipedia contributors
year: 2026
url: https://en.wikipedia.org/
access_date: 2026-12-25
type: reference
coverage: British India constitutional partition (India State Stories 1941 + GADM PAK), USSR excl. Far East/Transcaucasia/Turkestan, French Morocco western/eastern zones, East Berlin (Berlin Senate ALKIS), 1960 former Italian Somaliland and former AOF handover aggregates, Federal Territory of Lagos (geoBoundaries NGA ADM2), Northern Cameroons Adamawa/Bornu, British Weihaiwei, Sheikh Said, and Free State of Fiume (issue #706, batch 4)
---

# Wikipedia articles and historical GIS references for whep-normalize batch 4 territories (accessed 2026-12-25)

## Why it was ingested

Resolves a fourth batch of previously unresolved `whep-normalize` territorial pairs (source slug
[whep-normalize](whep-normalize.md), issue #706) using reproducibly fetched open datasets
(India State Stories 1941 districts, Berlin Senate ALKIS Ortsteile WFS, geoBoundaries v6.0.0 NGA
ADM2, and eight GADM 4.1 `FETCH_ONLY` per-country GeoPackages: `PAK HRV RUS KAZ UZB TKM KGZ TJK`)
alongside already-local GADM 4.1, CShapes 2.0, and Cliopatria geometries. Wikipedia intros fetched
verbatim from the English Wikipedia MediaWiki API (`action=query&prop=extracts&exintro=1&explaintext=1`,
2026-12-25).

## What it adds

### british-india-partition

- "A princely state (also called native state) was a nominally sovereign entity of the British Indian Empire that was not directly governed by the British Indian government, but rather by an indigenous ruler under a form of indirect rule, subject to a subsidiary alliance and the suzerainty or paramountcy of the East India Company and subsequently British Crown. The rulers of the princely states were very largely allowed to govern their own territories, but were not allowed relations with states outside the Indian Empire, and were not allowed to fight wars against other princely states.  British pressure on the rulers to modernize their domains increased over the period." ([Princely state](https://en.wikipedia.org/wiki/Princely_state))
- "The provinces of India, earlier presidencies of British India and still earlier, presidency towns, were the administrative divisions of British governance on the Indian subcontinent. Collectively, they have been called British India. In one form or another, they existed between 1757 and 1947, conventionally divided into three historical periods:" ([Presidencies and provinces of British India](https://en.wikipedia.org/wiki/Presidencies_and_provinces_of_British_India))
- Historical 1941 British India provincial and princely-state district boundaries digitized from the *Administrative Atlas of India (1872–2011)* by India State Stories (FLAME University, [indiastatestory.in](https://www.indiastatestory.in/), CC BY 4.0; GeoParquet via `ramSeraph/indian_admin_boundaries`, CC0 1.0); IIA 1925–1938 editions report Princely States at 1,841,539–1,845,361 km2, British Provinces including Burma at 2,825,837–2,830,833 km2, and British Provinces excluding Burma at 2,225,950 km2 (`data/final/source_stated_areas.csv`).

### ussr-xftt

- "The Far Eastern Republic (Russian: Дальневосточная Республика, romanized: Dal'nevostochnaya Respublika, IPA: [dəlʲnʲɪvɐˈstotɕnəjə rʲɪsˈpublʲɪkə]; ДВР, DVR), sometimes called the Chita Republic (Russian: Читинская Республика, romanized: Chitinskaya Respublika, IPA: [tɕɪˈtʲɪnskəjə rʲɪsˈpublʲɪkə]), was a nominally independent state that existed from April 1920 to November 1922 in the easternmost part of the Russian Far East and Transbaikal. Although nominally independent, it largely came under the control of the Russian Soviet Federative Socialist Republic (RSFSR), which envisaged it as a buffer state between the RSFSR and the territories occupied by Japan during the Russian Civil War of 1917–1922. The Far Eastern Republic came to an end in November 1922 when it voluntarily merged with the RSFSR, which became one of founding members of the Soviet Union the following month. Its first president was Alexander Krasnoshchyokov." ([Far Eastern Republic](https://en.wikipedia.org/wiki/Far_Eastern_Republic))
- "Far Eastern Krai (Russian: Дальневосточный край, romanized: Dal'nevostochnyy kray) was a krai of the Russian Socialist Federative Soviet Republic of the Soviet Union from 1926 to 1938. Its capital was Khabarovsk. It was the largest administrative-territorial unit of the Soviet Union after the Yakut Autonomous Soviet Socialist Republic and the Kazakh Soviet Socialist Republic, occupying 12% of its territory.  On October 21, 1938, the Far Eastern Krai was divided into Khabarovsk and Primorsky Krais." ([Far Eastern Krai](https://en.wikipedia.org/wiki/Far_Eastern_Krai))
- "The Turkestan Autonomous Soviet Socialist Republic (TASSR; Russian: Туркестанская Автономная Советская Социалистическая Республика, romanized: Turkestanskaya Avtonomnaya Sovetskaya Sotsialisticheskaya Respublika; Uzbek: Turkiston Avtonom Sovet Sotsialistik Respublikasi), originally called the Turkestan Soviet Federative Republic, was an autonomous republic of the Russian Soviet Federative Socialist Republic located in Soviet Central Asia which existed between 1918 and 1924. Uzbeks were the preeminent nation of the Turkestan ASSR. Tashkent was the capital and largest city in the region." ([Turkestan Autonomous Soviet Socialist Republic](https://en.wikipedia.org/wiki/Turkestan_Autonomous_Soviet_Socialist_Republic))
- Interwar IIA and USDA agricultural yearbooks (1922–1925, with 1909–1913 pre-war averages adjusted to post-war Soviet boundaries) explicitly report USSR totals excluding the Far East, Transcaucasia, and Turkestan.

### french-morocco-zones

- "The French protectorate in Morocco (French: Protectorat français au Maroc; Arabic: الحماية الفرنسية في المغرب), also known as French Morocco (French: Maroc français), was the period of French colonial rule in Morocco that lasted from 1912 to 1956. The protectorate was officially established 30 March 1912, when Sultan Abd al-Hafid signed the Treaty of Fez, though the French military occupation had begun with the invasion of Oujda and the bombardment of Casablanca in 1907." ([French protectorate in Morocco](https://en.wikipedia.org/wiki/French_protectorate_in_Morocco))
- "The Oriental region is one of the twelve regions of Morocco, located in the north-eastern part of the country. With an area of 90,127 km2 and a population of 2,269,378 (2024 census), it is the easternmost region of Morocco." ([Oriental (Morocco)](https://en.wikipedia.org/wiki/Oriental_(Morocco)))
- During 1912–1925 the French Protectorate in Morocco was administered operationally as *Maroc occidental* (Western Zone, centred on Rabat/Casablanca/Fez/Marrakech) and *Maroc oriental* (Eastern Zone, centred on Oujda and the Moulouya basin east of the Taza corridor).

### east-berlin

- "East Berlin (German: Ost-Berlin; pronounced [ˈɔstbɛʁˌliːn] ) was the capital of East Germany (GDR) from 1949 to 1990. From 1945, it was the Soviet occupation sector of Berlin. The American, British, and French sectors were known as West Berlin. From 13 August 1961 until 9 November 1989, East Berlin was separated from West Berlin by the Berlin Wall. The Western Allied powers did not recognize East Berlin as the GDR's capital, nor the GDR's authority to govern East Berlin. For most of its administrative existence, East Berlin was officially known as Berlin, capital of the GDR (German: Berlin, Hauptstadt der DDR) by the GDR government. On 3 October 1990, the day Germany was officially reunified, East and West Berlin formally reunited as the city of Berlin." ([East Berlin](https://en.wikipedia.org/wiki/East_Berlin))
- Berlin Senate Department for Urban Development, Building and Housing (*Senatsverwaltung für Stadtentwicklung, Bauen und Wohnen Berlin*) official ALKIS Ortsteile WFS (`alkis_ortsteile:ortsteile`, `dl-de/zero-2-0`): the 45 former Soviet-sector Ortsteile measure ~405.5 km2 (against the historical 403–409 km2 East Berlin official area) with 0.00 km2 overlap against the 52 West Berlin Ortsteile.

### somaliland-and-aof-1960

- "The Trust Territory of Somaliland, officially the Trust Territory of Somaliland under Italian Administration (Italian: Amministrazione fiduciaria italiana della Somalia), was a United Nations Trust Territory from 1950 to 1960, following the dissolution of the former British Military Administration. It was administered by Italy before gaining independence. It covered most of present-day Somalia and its capital was Mogadishu." ([Trust Territory of Somaliland](https://en.wikipedia.org/wiki/Trust_Territory_of_Somaliland))
- "French West Africa (French: Afrique-Occidentale française, AOF) was a federation of eight French colonial territories in West Africa: Mauritania, Senegal, French Sudan (now Mali), French Guinea (now Guinea), Ivory Coast, Upper Volta (now Burkina Faso), Dahomey (now Benin), and Niger. The federation existed from 1895 until 1958. Its capital was Saint-Louis in Senegal until 1902, and then Dakar until the federation's collapse in 1960." ([French West Africa](https://en.wikipedia.org/wiki/French_West_Africa))
- FAO 1960–1961 yearbooks continued publishing 1960 rows under `italian somaliland (former)` and `french west africa (former)` across the 1960 independence/unification handover year, after `ITS-1908-1960` and `AOF-1895-1960` end exclusively at 1960.

### federal-territory-of-lagos

- "Lagos Colony was a British colonial possession centred on the port of Lagos in what is now southern Nigeria. Lagos was annexed on 6 August 1861 under the threat of force by Commander Beddingfield of HMS Prometheus who was accompanied by the Acting British Consul, William McCoskry. Oba Dosunmu of Lagos (spelled "Docemo" in British documents) resisted the cession for 11 days while facing the threat of violence on Lagos and its people, but capitulated and signed the Lagos Treaty of Cession. Lagos was declared a colony on 5 March 1862." ([Lagos Colony](https://en.wikipedia.org/wiki/Lagos_Colony))
- "Lagos (;  LAY-goss; Yoruba: Èkó [èkó]), or Lagos City, is a large metropolitan port city in southwestern Nigeria. As of November 2025, the size of the city's population has been estimated to be between 17 and 21 million residents, making Lagos the largest city in Nigeria, the most populous urban area on the African continent, and one of the fastest-growing megacities in the world." ([Lagos](https://en.wikipedia.org/wiki/Lagos))
- Under the 1954 Lyttleton Constitution the port municipality of Lagos was separated from the Western Region as the Federal Territory of Lagos (27 sq mi / ~70 km2) until the creation of Lagos State in May 1967.

### northern-cameroons-divisions

- "British Cameroons or British Cameroon was a British mandate territory in British West Africa, formed of the Northern Cameroons and Southern Cameroons. Today, the Northern Cameroons forms parts of the Borno, Adamawa and Taraba states of Nigeria, while the Southern Cameroons forms part of the Northwest and Southwest regions of Cameroon." ([British Cameroons](https://en.wikipedia.org/wiki/British_Cameroons))
- British League of Nations mandate and UN trusteeship reports partition Northern Cameroons (~17,350 sq mi / 44,936 km2) into Bornu Province (Dikwa Division, ~5,149 sq mi), Adamawa Province (Northern and Southern Adamawa trust districts, ~1,740 + 9,225 = 10,965 sq mi; Adamawa + Bornu = 16,114 sq mi = 41,735 km2), and Benue Province (Tigon-Ndoro-Kentu area, ~1,236 sq mi = 3,201 km2).

### british-weihaiwei

- "Weihaiwei or Wei-hai-wei, on the northeastern coast of China, was a leased territory of the United Kingdom from 1898 until 1930. The capital was Port Edward (Huancui District, Weihai). The leased territory covered 288 square miles (750 km2) and included the walled city of Weihaiwei, Port Edward just to the north, Weihaiwei Bay, Liu-kung Island and a mainland area of 72 miles (116 km) of coastline running to a depth of 10 miles (16 km) inland, an area roughly coterminous with the Huancui District of modern Weihai City. Together with Lüshunkou (Port Arthur) it controlled the entrance to the Bohai Sea and, thus, the seaward approaches to Beijing." ([British Weihaiwei](https://en.wikipedia.org/wiki/British_Weihaiwei))
- Under the 1 July 1898 Convention for the Lease of Weihaiwei, the leased mainland belt extended 10 English miles (16.093 km) inland along the coastline of Weihaiwei Bay plus Liugong Island and all islands in the bay; IIA 1909–1929 editions state 738–746 km2 (`data/final/source_stated_areas.csv`).

### sheikh-said

- "Cheikh Saïd (frequently spelled Sheikh Said; Arabic: شيخ سعيد) is a rocky peninsula in Yemen, near the island of Perim on the Bab-el-Mandeb at the entrance to the Red Sea." ([Cheikh Saïd](https://en.wikipedia.org/wiki/Cheikh_Saïd))
- IIA 1929–1938 editions list `Territoire de Cheik Saïd` with a stated area of 1,622 km2 (`data/final/source_stated_areas.csv`), matching modern Dhubab District (`YEM.21.11_1`, 1,540.84 km2, -5.0%) enclosing the Sheikh Said peninsula on the Bab-el-Mandeb coast prior to France's 1936 recognition of Yemeni sovereignty.

### free-state-of-fiume

- "The Free State of Fiume (pronounced [ˈfjuːme]), also called the Free State of Rijeka [rijěːka], was an independent free state that existed from 1920 to 1924. Its territory of 28 km2 (6,900 acres) comprised the city of Fiume (today Rijeka, Croatia) and rural areas to its north, with a corridor to its west connecting it to the Kingdom of Italy." ([Free State of Fiume](https://en.wikipedia.org/wiki/Free_State_of_Fiume))
- Created by the Treaty of Rapallo (12 November 1920) and dissolved by the Treaty of Rome (January/February 1924), covering ~28 km2 west of the Rječina (Fiumara) river while excluding Sušak on the eastern bank (Yugoslavia); IIA 1909/1921 prints 21 km2 for the city proper (`data/final/source_stated_areas.csv`).

## Known limitations

- Wikipedia intro extracts summarize territorial dates and administrative scope; quantitative
  verification rests on `data/final/source_stated_areas.csv` (IIA/FAO published areas) and
  deterministic WGS84 geodesic measurements from the constructed polygons.
