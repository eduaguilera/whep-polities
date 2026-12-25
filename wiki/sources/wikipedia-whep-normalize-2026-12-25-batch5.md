---
source_slug: wikipedia-whep-normalize-2026-12-25-batch5
title: Wikipedia articles and CC0 historical GIS references for whep-normalize batch 5 territories (accessed 2026-12-25)
author: Wikipedia contributors, OpenHistoricalMap contributors, and Christian Henriot (ENP-China / Virtual Shanghai)
year: 2026
url: https://en.wikipedia.org/
access_date: 2026-12-25
type: reference
coverage: Kiautschou Bay Leased Territory, Italian Concession of Tianjin, Kwangchowan Leased Territory, and Republic of China 1947 Jehol (Rehe) and Sikang (Xikang) provinces (issue #706, batch 5)
---

# Wikipedia articles and CC0 historical GIS references for whep-normalize batch 5 territories (accessed 2026-12-25)

## Why it was ingested

Resolves a fifth batch of previously unresolved `whep-normalize` territorial pairs (source slug
[whep-normalize](whep-normalize.md), issue #706) using two reproducibly fetched CC0 historical
vector sources — OpenHistoricalMap historical lease/concession boundaries
(`scripts/sources/openhistoricalmap/fetch.sh`, CC0 1.0 Public Domain) and Virtual Shanghai /
Modern China Geospatial Database 1947–1949 Republic of China provincial boundaries
(`scripts/sources/roc-provinces-1947/fetch.sh`, ENP-China ERC Grant 788476, Christian Henriot,
Resource ID 198, CC0 1.0 Universal) — clipped where needed to GADM 4.1 `CHN` land coastlines.
Wikipedia extracts fetched verbatim via the English, French, Italian, and Chinese MediaWiki APIs
(`action=query&prop=extracts&explaintext=1`, 2026-12-25).

## What it adds

### kiautschou-bay

- "The Kiautschou Bay Leased Territory (German: Deutsches Pachtgebiet Kiautschou), also known as the Jiaozhou, Kiaochau, Kiaochow, Kiauchau, and Kiao-chau Bay Concession, was a German leased territory in Imperial and Early Republican China from 1898 to 1914. Covering an area of 552 km2 (213 sq mi), it centered on Jiaozhou Bay (Kiautschou-Bucht) on the southeastern coast of the Shandong Peninsula. The administrative center was at Qingdao (Tsingtau). It was operated by the East Asia Squadron of the Imperial German Navy. The Russian Empire resented the German move as an infringement on Russian ambitions in the region." ([Kiautschou Bay Leased Territory](https://en.wikipedia.org/wiki/Kiautschou_Bay_Leased_Territory))
- Established by the Sino-German Lease Convention of 6 March 1898; occupied by Japan on 7 November 1914 under identical territorial bounds (`OpenHistoricalMap relation 2971055` shares the exact boundary of `relation 2889899`, so no border split is warranted under WP-P2) and returned to the Republic of China on 10 December 1922 under the Shantung Treaty.
- OpenHistoricalMap `relation 2889899` (*Deutsches Pachtgebiet Kiautschou*, `wikidata: Q675321`, CC0 1.0) clipped to GADM 4.1 `CHN` ADM0 land measures ~549.17 km2 against the official 552.0 km2 land area (-0.51%).

### italian-concession-tianjin

- "The Italian concession of Tianjin (Chinese: 天津意租界; pinyin: Tiānjīn Yì Zūjiè, Italian: Concessione italiana di Tientsin) was a small territory (concession) in central Tianjin (formerly romanized as Tientsin), China, controlled by the Kingdom of Italy between 1901 and 1943, officially ceded to China in 1947." ([Italian concession of Tianjin](https://en.wikipedia.org/wiki/Italian_concession_of_Tianjin))
- "On 7 September 1901, Italy was granted a concession of 46 hectares (114 acres) in Tientsin from the Chinese government. On 7 June 1902, the Italians took control of the concession, which was to be administered by an Italian consul." (Italian Wikipedia *Concessione italiana di Tientsin*: exact granted surface 458,000 m2 = 45.8 ha; Austria-Hungary's and Germany's concessions became Chinese Special Areas in 1917, not Italian territory.)
- `data/final/source_stated_areas.csv` records IIA `TIENTSIN` / `TIEN-TSIN` for the exact six distinct data years `1911, 1913, 1921, 1925, 1929, 1932` matching `whep-normalize`'s 6 pairs (`1911..1932`) 1-for-1: 0.5 km2 in IIA 1909 (`1911, 1921`) and IIA 1925 (`1913, 1925`), and dropped-decimal OCR `5.0` in IIA 1929 (`1913, 1929`) and IIA 1932 (`1932`), vanishing in IIA 1933/1938.
- OpenHistoricalMap `way 199889935` (*Concessione italiana di Tientsin*, `wikidata: Q961423`, CC0 1.0) measures 0.4533 km2 (45.33 ha), within -1.0% of the official 45.8 ha (0.458 km2) and -9.3% of IIA's rounded 0.5 km2.

### kwangchowan

- "The Leased Territory of Guangzhouwan, officially the Territoire de Kouang-Tchéou-Wan and historically known in English as Kwangchowan or Kwangchow Wan, was a coastal territory in the Guangdong province of China, leased to France and administered by French Indochina. The territory was held from 1898 to 1945, when France returned the territory to the Republic of China. The capital of the territory was Fort Bayard. Guangzhouwan is now the Chinese city Zhanjiang in Guangdong Province." ([Guangzhouwan](https://en.wikipedia.org/wiki/Guangzhouwan))
- "The limits of the territory inland were fixed in November 1899; on the left bank of the Ma-the, France gained from Gaozhou prefecture (Kow Chow Fu) a strip of territory 18 kilometers (11 mi) by 10 kilometers (6.2 mi), and on the right bank a strip 24 kilometers (15 mi) by 18 kilometers (11 mi) from Leizhou prefecture (Luichowfu). Its total land area consisted of 1,300 km2 (500 sq mi)." (Chinese Wikipedia `廣州灣` notes that the leased territory lay strictly within modern Zhanjiang's four urban districts — Xiashan, Chikan, Potou, Mazhang — and excluded Suixi and Leizhou counties.)
- IIA 1932 and 1933 editions (`data/final/source_stated_areas.csv`, `KUANG-TCHÉOU-OUAN`) and the 1931 colonial census density (206,000 / 245 per km2 = 841 km2) state 842.0 km2 (325 sq mi) for the 1900 Service géographique de l'Indochine land survey, while EN/FR/ZH Wikipedia report ~1,300 km2 (500 sq mi) including estuarine waters/islands. OpenHistoricalMap `relation 2889933` (*Territoire de Kouang-Tchéou-Wan*, `wikidata: Q1506615`, CC0 1.0) clipped to GADM 4.1 Zhanjiang urban district (`CHN.6.18.6_1`, excluding Suixi and Leizhou spillover) measures ~1,076.85 km2 (+27.9% over 842 km2 due to post-1958 Zhanjiang Bay / Donghai Dike coastal land reclamation; -17.2% below 1,300 km2).

### jehol-province

- "Rehe, previously romanized as Jehol, was a former Chinese special administrative region and province centered on the city of Rehe, now known as Chengde." "Rehe was north of the Great Wall of China and east of Mongolia in southwestern Manchuria. Its capital and largest city was Chengde. The second largest city was Chaoyang, followed by Chifeng. The province covered 114,000 square kilometers." ([Rehe Province](https://en.wikipedia.org/wiki/Rehe_Province))
- Restored to Republic of China provincial administration upon Manchukuo's dissolution on 18 August 1945 and abolished by the PRC on 30 July 1955 (partitioned across Hebei, Liaoning, and Inner Mongolia).
- FAO 1952 (`data/final/source_stated_areas.csv`, `China Jehol`, 1947) states 179,980 km2 alongside `China 22 provinces` (5,071,820), `China Manchuria` (1,069,300), `China Sinkiang` (1,711,930), `China Sikang` (451,520), and `Tibet` (1,215,780) — summing to 9,700,330 km2 vs `China` whole 9,736,290 km2.
- Virtual Shanghai / Modern China Geospatial Database (ENP-China, ERC Grant 788476, Christian Henriot, Resource ID 198, CC0 1.0 Universal) `Prov_1947_1949/1947_1949.shp` (`p_47_49_na = 'Jehol'`, `s_id = 15`) measures ~149,531 km2 (-16.9% vs FAO 1952 stated 179,980 km2).

### sikang-province

- "Xikang (formerly romanized as Sikang or Hsikang, lit. 'Kham-in-the-West' or 'Kham to the west [of Sichuan]') was a nominal province formed by the Republic of China in 1939 on the initiative of prominent Sichuan warlord Liu Wenhui and retained by the early People's Republic of China. The former territory of Xikang is now divided between the Tibet Autonomous Region (TAR) and Sichuan province." ([Xikang](https://en.wikipedia.org/wiki/Xikang))
- Formally established as an ROC province on 1 January 1939 and abolished by the PRC on 30 July 1955 (eastern Kham merged into Sichuan; western Kham / Chamdo assigned to Tibet).
- FAO 1952 (`data/final/source_stated_areas.csv`, `China Sikang`, 1947) explicitly states 451,520 km2 — proving the statistical reporting scope is the full 1947 ROC provincial extent (both eastern and western Kham), not the ~230,000 km2 eastern half alone.
- Virtual Shanghai / Modern China Geospatial Database (ENP-China, Resource ID 198, CC0 1.0 Universal) `Prov_1947_1949/1947_1949.shp` (`p_47_49_na = 'Xikang'`, `s_id = 3`) measures ~409,999 km2 (-9.2% vs FAO 1952 stated 451,520 km2).

## Known limitations

- Wikipedia extracts summarize dates and administrative scope; quantitative verification rests on
  `data/final/source_stated_areas.csv` (IIA/FAO published areas) and deterministic WGS84 geodesic
  measurements from the CC0 OpenHistoricalMap and Virtual Shanghai vector polygons.
