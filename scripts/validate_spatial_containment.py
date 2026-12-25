#!/usr/bin/env python3
"""Two spatial checks that need no reference data and no hand-entered value.

  CONTAINMENT   a polygon that geometrically swallows other contemporaneous
                polities, which double-counts their territory
  CONTINUITY    successive periods of one family whose polygons do not overlap,
                which means one of them is bound to the wrong feature

Why this is a distinct check: `validate_polygons.py` compares a polygon against
its recorded `polygon_area_km2`, so it is opt-in via a hand-entered field. Roughly
590 of 740 rows carry no area and are therefore never compared, and the worst
polygon error in the database sits in that blind spot:

  RUS-1991-2014 uses CShapes feature 365 — the same feature as every F228 (Russian
  Empire / USSR) row — and measures 21,824,142 km2 against Russia's 17,098,242. It
  geometrically contains Kazakhstan, Ukraine, Uzbekistan, Turkmenistan, the
  Baltics, Georgia and Azerbaijan. It has no recorded area, so nothing compared it
  to anything (issue 45).

This check needs no reference data and no hand-entered value. It asks only whether
two polities that COEXIST in time overlap in space, which for two separate
territories is a contradiction the geometry itself reveals.

Containment is frequently legitimate, so the check reports CONTAINERS rather than
pairs: a polity whose polygon holds three or more contemporaneous polities of other
families. Empires and federations do exactly that — and `polity_type` cannot
distinguish them, since French West Africa and its member colonies are all
`national` — so the legitimate ones are enumerated below rather than inferred.

Usage:
  python3 scripts/validate_spatial_containment.py [--min-contained 3]
"""
import argparse
import os
import sys
from collections import defaultdict

import geopandas as gpd
import pandas as pd

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GPKG = os.path.join(REPO, "data/final/polities_database.gpkg")
EQUAL_AREA = "ESRI:54034"
from _common import DEAD_STATUS

# Polities that legitimately contain others, because they WERE the larger entity:
# empires containing their possessions, colonial federations containing their
# member colonies, and the statistical aggregates that exist to hold small
# territories. Enumerated because the database cannot express it — AOF-1895-1960
# and every colony inside it are all typed `national`.
LEGITIMATE_CONTAINERS = frozenset({
    # Statistical / reporting aggregates
    "ROW-1850-2025", "RAFR-1850-2025", "RASI-1850-2025", "REUR-1850-2025",
    "RLAM-1850-2025", "ROCE-1850-2025",
    # Empires
    "F228-1800-1856", "F228-1856-1905", "F228-1905-1914", "F228-1914-1917",
    "F228-1917-1918", "F228-1940-1945", "F228-1945-1991",
    # F228-1940-1945 ADDED and F228-1918-1920 REMOVED, both on 2026-08-13 (issue 100), and
    # both are consequences of pinning those two rows' order-dependent bindings rather than
    # of any new geometry:
    #   F228-1940-1945  polygon_feature_year 1940 -> 1941 moves it from a 82-day step
    #                   (1940-03-12, 21,606,391 km2) to the wartime extent (1940-06-28,
    #                   21,828,529). That extent DOES contain the Baltic states, which the
    #                   USSR annexed in 1940, so it now holds EST-1940-1991, LTU-1940-1991,
    #                   LVA-1940-1991 and AZE-SSR-1920-1991. Legitimate: this is the union
    #                   containing its own republics, exactly like F228-1945-1991 below.
    #   F228-1918-1920  polygon_feature_year 1918 -> 1919 moves it from a 15-day February
    #                   1918 step to the post-armistice one (1918-11-11, 21,405,134 km2),
    #                   which is 271,988 km2 smaller and drops below the >=3 threshold. It
    #                   did not stop being an empire; it stopped swallowing three others.
    "AUH-1800-1859", "AUH-1859-1866", "AUH-1866-1908", "AUH-1908-1918",
    "OTT-1800-1886", "JPN-1895-1945",
    # Colonial federations and their groupings
    "AOF-1895-1960", "AEF-1910-1960", "CODRU-1922-1960", "FRN-1953-1964",
    "MASG-1946-1963",
    # GBM-1895-1946 added 2026-09-30 (whep-normalize): British Malaya is DEFINED as the union of the
    # Straits Settlements, the Federated and the Unfederated Malay States (CShapes 827 + 821 + 822),
    # which now have rows of their own (STS-1826-1946, FMS-1909-1946, UMS-1909-1946), and Singapore
    # (SGP-1824-1946) sits inside the first. The union is exact: 3,601 + 71,415 + 57,024 = 132,040 km2.
    "GBM-1895-1946",
    # Added 2026-10-01 (harmonize audit, issue 706). Each is DEFINED as a union of rows that now
    # exist on their own: the Federated (Perak, Selangor, Negeri Sembilan, Pahang) and Unfederated
    # (Johor, Kedah, Kelantan, Perlis, Terengganu) Malay States; Nigeria plus the British Cameroons
    # (NGBC-1916-1960 holds NGA-1914-1960 and, through it, the new Northern and Southern halves);
    # and China plus Taiwan (CHT-*), which holds the PRC/ROC row, Taiwan and the PRC's own regional
    # rows. Containment is the definition, not a swallowing error.
    "FMS-1909-1946", "UMS-1909-1946", "NGBC-1916-1960", "CHT-1949-1950", "CHT-1950-2025",
    # AOI-1936-1941 added 2026-08-17, when its polygon was first built (issue 155). Italian
    # East Africa is DEFINED as the union of Ethiopia, Eritrea and Italian Somaliland, so the
    # polygon necessarily contains ETH-1907-1936, ERI-1889-1952 and ITS-1908-1960, all three of
    # which overlap 1936-1941. Measured: the three members' pairwise intersections are 0.000
    # km2 and their union is 1,713,196 km2, so the containment is exact rather than approximate.
    # Same relationship AOF/AEF/MASG have with their members. The fourth newly built polygon
    # this check has made justify itself.
    "AOI-1936-1941",
    # SEN-1886-1959 renamed SEN-1886-1960 on 2026-08-13 (issue 77): its exclusive end_year
    # moved 1959 -> 1960 so that the year 1959, which belonged to no Senegalese polity while
    # 14 mitchell observations were being routed into it, is covered. Same polygon, same
    # containment relationships; only the code changed.
    # MLI-1890-1960 removed 2026-12-13 (issue 654): split into MLI-1890-1919, MLI-1919-1944, and
    # MLI-1944-1960 under WP-P2; none of the era-accurate polygons contains >=3 contemporaneous
    # polities of other families.
    "SEN-1854-1886", "SEN-1886-1960", "KEN-1891-1894",
    "NGA-1886-1914", "ZWE-1891-1900",
    # AEF-1910-1960 added when its polygon was first built: French Equatorial Africa
    # is the union of Gabon, Ubangi-Shari, Chad and Middle Congo, so it necessarily
    # contains the 13 period-polities of those four families. Flagged as a NEW
    # container the moment the builder landed, which is the third time this check has
    # made a newly built polygon justify itself.
    # A federation over its pre-1901 colonies
    "AUS-1800-1901",
    # TTPI-1947-1994 WAS HERE AND IS NOT ANY MORE, which is worth explaining rather than
    # silently deleting: it did not stop containing anything, the measurement got sharper.
    #
    # It was added on 2026-07-29 as a UN trust territory over the four territories that became
    # its successors — the union of GADM FSM, MHL, MNP and PLW necessarily contains those
    # polities, whose spans overlap TTPI's 1947-1994.
    #
    # On 2026-08-10 build_database gained a per-feature simplification budget, so archipelagos
    # are no longer thinned at 1.1 km. Re-measured against TTPI's 2,026 km2:
    #
    #     PLW-1991-2025   480.5 km2   100.0% inside
    #     FSM-1991-2025   762.8 km2    99.3% inside
    #     MHL-1874-2025   300.0 km2    85.6% inside   <-- below the 90% --overlap threshold
    #
    # Two contained rows, not three, so TTPI no longer meets this gate's >=3 definition of a
    # container. Both remaining containments are as real as they ever were.
    #
    # MHL's 85.6% is the finding hiding in here, and it is NOT a simplification artefact: about
    # 43 km2 of the Marshall Islands sits outside the polygon of the trust territory that
    # administered them, because TTPI is a union of modern GADM outlines and MHL's own GADM
    # outline reaches atolls the union does not. Coarse simplification had blurred both until
    # they agreed. Left recorded rather than fixed -- it is a question about TTPI's recipe in
    # scripts/sources/constructed/build.py, not about the simplification change.
    # TTPI-1947-1994 RETURNS on 2026-08-13, having been removed on 2026-08-10. It now holds
    # FSM-1991-2025, PLW-1991-2025 and the new MNP-1986-2025 -- three again, where finer
    # simplification had pushed the Marshall Islands to 85.6% and dropped it to two.
    #
    # The containment is the trust territory's own definition: TTPI is the union of GADM FSM, MHL,
    # MNP and PLW, so it contains those polities by construction. The trusteeship also dissolved in
    # STAGES -- terminated for the Marianas, Marshalls and FSM in 1986, for Palau only in 1994 --
    # so TTPI necessarily coexists with members that had already left, and MNP-1986-2025 overlaps
    # it for 1986-1993 as real history rather than as a modelling error.
    "TTPI-1947-1994",
    # French Indochina over Vietnam, Cambodia and Laos -- it held all three as
    # constituent protectorates, so containment is the historical fact.
    #
    # WORTH READING BEFORE TRUSTING THIS GATE'S SILENCE ELSEWHERE: this container appeared
    # only on 2026-08-05, when FID-1887-1954's polygon was rebuilt. Not because the polygon
    # moved into Indochina -- the previous one already covered Hanoi and Saigon -- but because
    # the previous one was INVALID, and `contains` on an invalid geometry is unreliable. A
    # containment relationship involving six polities was invisible for as long as the
    # geometry was broken, and nothing reported that this check was degraded. That is the
    # concrete harm validate_polygon_validity exists to bound.
    #
    # The double-count risk here is REAL and not hypothetical: in 22 years (1930-1951) layer B
    # carries data against both the whole and its parts, because Mitchell publishes an
    # Indochina aggregate alongside per-territory series. Both are kept -- dropping either
    # would discard published data -- so any spatial or area-weighted use must pick one level.
    # Fixing the routing found 99 rows labelled `Indochina Viet Nam` that were landing on the
    # WHOLE rather than on Vietnam, which would have summed a part into its own aggregate.
    "FID-1887-1954",
    # Independent India over the European enclaves and Kashmir. Added 2026-08-07 when
    # FRIN-1816-1954's polygon was attached; IND-1947-1949 was REMOVED on 2026-08-13 (issue 84)
    # because its polygon no longer holds the enclaves at all -- it is now CShapes 750's
    # 1947-1949 step MINUS both, so it holds only HYD-1724-1948 and falls below the >=3
    # threshold. Measured: 3 contents before, 1 after.
    #
    # IND-1949-2025 STAYS, AND ONE OF ITS THREE CONTENTS IS STILL A DOUBLE-COUNT. It holds
    # KJM-1947-1972 legitimately (CShapes assigns Kashmir by de facto control), but also
    # PTIND-1816-1961 (3,719 km2) and FRIN-1816-1954 (520 km2) -- and this row spans 1949-2025,
    # which straddles October 1954 (Pondicherry ceded) and December 1961 (Goa annexed). So it is
    # a real double claim for 1949-1954/1961 and correct thereafter, and subtracting the enclaves
    # for the whole span would swap it for a 1961-2025 hole. That needs the row split at those
    # dates, and the split was CONSIDERED AND DECLINED on 2026-08-13 (issue 84) -- it renames the
    # modern-India polity code, which is referenced outside this repository, for a 0.13%
    # correction, while Sikkim (6,988 km2, wrong for 27 years) sits in the same CShapes step
    # untouched. So this exemption knowingly covers two illegitimate contents; the overstatement
    # is quantified on wiki/polities/ind-1949-2025.md and on both enclave pages. Expressing it
    # properly needs pair-level exemptions, which remain unbuilt because every other such pair is
    # a single swallow and below this gate's >=3 threshold regardless.
    "IND-1949-2025",
    # Occupied and divided Germany over its occupation zones AND the Saar. Both became
    # containers on 2026-08-05 only because SAA-1947-1957's polygon was attached, which pushed
    # each from two contained polities to three -- the zones were already inside them.
    #
    # The zone containment is by construction: build_deu_1945_1949() and build_deu_1949_1990()
    # are unions of exactly those territories.
    #
    # THE SAAR IS DIFFERENT AND THE DOUBLE-COUNT IS REAL. Between 1947 and 1957 the Saar was
    # detached from Germany -- a French protectorate with its own currency and customs frontier --
    # so it sits geographically inside these polygons while being administratively outside them.
    # Any spatial or area-weighted use that sums Germany and the Saar for those years
    # double-counts 2,571 km2. That is 0.7% of Germany, so it is small rather than negligible,
    # and it is a property of the history rather than of the polygons: the Saar really was inside
    # Germany's outline and outside its administration.
    "DEU-1945-1949",
    "DEU-1949-1990",
    # Nazi Germany over Greater Berlin and the two zone rows that begin inside its span, added
    # 2026-08-13 (issue 155) when brl-1938-1945 was bound to GADM's Land Berlin. Exactly the
    # 2026-08-05 pattern above: SBZ-1938-1949 and WZO-1938-1949 were already inside this polygon
    # and attaching a third pushed it over the >=3 threshold.
    #
    # A CITY INSIDE ITS OWN COUNTRY IS NOT A SWALLOW, and unlike the Saar it is not a hidden
    # double-count either: BRL-1938-1945 exists because FAO 1952 reports "Germany Berlin" as a
    # unit distinct from Germany, so the two series are levels of one hierarchy and a consumer
    # summing both is double-counting by its own choice, not by a wrong binding. The magnitude is
    # 892 km2 against ~600,000 -- 0.15% of Germany.
    "DEU-1938-1945",
    # Occupied Libya over its three territories, added 2026-08-10 with their polygons (issue
    # 156). This is the most literal container in the list: TRP + CYR + FEZ are built as unions of
    # disjoint GADM shabiyat whose union reproduces GADM's Libya to 0.0000 km2, so LBY-1949-1951
    # containing all three is the partition property itself, not a swallow.
    #
    # THE DOUBLE-COUNT RISK IS REAL AND IS THE REASON THE PARTS EXIST. FAO 1952 publishes an
    # all-Libya series AND per-territory series for the same years, and both are kept -- dropping
    # either would discard published data -- so any spatial or area-weighted use must pick one
    # level. That is the same shape as FID-1887-1954 over Indochina above.
    #
    # LBY-1943-1949 JOINED THIS LIST ON 2026-08-13, and the note it replaces explains why it was
    # ever absent: "it holds only TRP and FEZ, because CYR-1949-1951 is the EMIRATE of Cyrenaica
    # and starts in 1949. The British military administration of Cyrenaica, 1943-1949, has no row
    # at all -- so this container sits one below the >=3 threshold for a coverage gap rather than
    # for a territorial reason." Issue 198 created CYR-1943-1949, so it now holds three and the
    # container is reported for the territorial reason the other one always was.
    #
    # This is the clearest illustration of this gate's single-swallow blind spot in the wild: a
    # missing row, not a boundary, kept a container invisible.
    "LBY-1943-1949",
    "LBY-1949-1951",
    # The British Leeward Islands Colony over its member islands, added 2026-08-10 when its
    # polygon was finally built (issues 3 and 155). It holds ATG, DMA, KNA and MSR, which is what
    # a federation of those islands is -- the union is composed FROM their GADM outlines, so
    # containment is by construction. BVI is the fifth member and has no separate live row here.
    #
    # The double-count risk is real for 24 rows of FAO "Leeward Islands" data: those are reported
    # against the colony while the member islands also report separately, so a spatial use must
    # pick one level. Same shape as FID-1887-1954 over Indochina.
    "BLI-1833-1960",
    # The British Windward Islands Colony over its member islands, added 2026-08-14 with the row
    # itself (issue 18). It holds DMA, GRD, LCA-1800-1838, LCA-1838-2025 and VCT -- five, because
    # Saint Lucia is split into two period-polities at 1838 and both fall inside the same union.
    # Containment is by construction: the polygon IS the union of those islands' GADM outlines.
    #
    # This is the Windward half of the shape the BWI note below already describes. FAO 1952
    # publishes "British West Indies", "Windward Islands" and the individual islands as separate
    # rows over the same ground, so the double-count risk is real for 13 rows of Windward Islands
    # data and a spatial use must pick one level. Dominica is additionally inside BLI-1833-1960
    # above, because the island was a Leeward Island until 1940 and a Windward Island after, and
    # both rows span the transfer -- documented on both pages.
    "WIN-1833-1960",
    # The British West Indies colonial aggregate over its members, added 2026-08-10 when its
    # polygon was built (issues 3 and 155). It holds 13 rows because the aggregate is composed
    # from their GADM outlines AND because BLI-1833-1960 -- itself an aggregate of five Leeward
    # islands -- sits inside it, so this is an aggregate containing an aggregate containing
    # members. Containment is by construction at both levels.
    #
    # The double-count risk is real and layered: FAO 1952 reports "British West Indies", "Leeward
    # Islands", "Windward Islands" AND individual islands, so three nested levels of the same
    # ground are published. Any spatial or area-weighted use must pick one.
    "BWI-1833-1962",
    # A joint reporting unit over the two states it combines. Added when its polygon
    # was first built: SYL-1944-1953 is Syria + Lebanon, so it necessarily contains
    # the SYR and LBN period-polities.
    "SYL-1944-1953",
    # Its mandate-era predecessor, added 2026-09-24 (issue 688): the same union at 1930, so it contains
    # LBN-1920-1944 and the SYR-1920-1922 / SYR-1922-1946 rows by construction.
    "SYL-1920-1944",
    # French North Africa, added 2026-09-25 (geodata batch 2): FAO 1952's fertilizer total for
    # Algeria + French Morocco + Tunisia, built as the union of CShapes 615, 600 and 616 at 1930, so
    # it contains DZA-1919-1962, MAR-1911-1958 and TUN-1881-2025 by construction, and DZA-1902-1919
    # (the larger pre-1919 Algeria step) for the 1912-1918 years the two coexist. Registered as a
    # partition in polity_composition.csv with fao1952 as the source that feeds both levels.
    "FNA-1912-1956",
    # Kamerun and Togoland (Allied occupation, 1916-1917), added 2026-12-13 (issue 688, WP-P2):
    # Mitchell C5 reports Cameroon cacao including Togoland through 1916. Built as the exact union
    # of CShapes gwcode 471 (FCM-1916-1920), gwcode 472 (BCM-1916-1961), and GTO-1884-1920 =
    # 594,153 km2, so it contains all three coexisting territories by construction. Registered as
    # an exact partition in polity_composition.csv (ratio 1.0001).
    "GKMT-1916-1917",
    # BRITISH INDIA 1886-1947: ALL FOUR ENTRIES REMOVED ON 2026-08-13 (issue 84), and the reason
    # is a correction to what this list used to claim. They were added on 2026-08-04 with a note
    # arguing that their contents -- Hyderabad, Burma-as-a-province, the territory that became
    # Pakistan -- were genuine history, and they are. But the note also recorded that
    # PTIND-1816-1961 was NOT legitimate and that a container-level exemption necessarily hid it.
    #
    # Issue 84's fix removes the illegitimate contents instead: each period is now CShapes 750's
    # own step MINUS Portuguese India MINUS French India, dropping the 3,719 + 520 km2 that both
    # this row and the enclaves' own rows claimed to 13.6 + 47.2 km2 of simplification rim (the
    # cut is exact; write_gpkg's Douglas-Peucker step puts the rim back). Well below this gate's
    # 90%-of-the-smaller test either way. Every one of the four then falls BELOW the >=3
    # threshold -- 4 contents before, 2 after -- so the exemption has nothing left to exempt:
    #
    #   IND-1886-1893   FRIN, HYD, MMR, PTIND  ->  HYD-1724-1948, MMR-1885-2025
    #   IND-1893-1914   FRIN, HYD, MMR, PTIND  ->  HYD-1724-1948, MMR-1885-2025
    #   IND-1914-1937   FRIN, HYD, MMR, PTIND  ->  HYD-1724-1948, MMR-1885-2025
    #   IND-1937-1947   FRIN, HYD, PAK, PTIND  ->  HYD-1724-1948, PAK-1937-1947
    #
    # WHICH MEANS THE LEGITIMATE CONTENTS NEVER CROSSED THE THRESHOLD ON THEIR OWN. These four
    # were reportable only because of the two enclaves they should not have contained, so the
    # exemption was created by the defect it was silencing. The legitimate containment survives
    # and is now invisible to this gate at --min-contained 3, which is the documented
    # double-swallow blind spot rather than a new one: it is still visible at --min-contained 2,
    # and IND-1937-1947 still does NOT contain Burma while the three earlier periods do, which is
    # the evidence that the Burma separation is encoded in the polygons rather than assumed.
    #
    # IND-1937-1947 IS BACK, 2026-09-24, and this time for its legitimate contents only:
    # HYD-1724-1948, PAK-1937-1947 and the new INU-1937-1947. INU is the future-Union territory
    # that fao1952 `India` reports on present boundaries, the mirror of PAK-1937-1947, so the two
    # halves of FAO's partition sit INSIDE British India by construction (both registered as
    # `nested` in polity_composition.csv, which also names the sources that feed both levels).
    # Hyderabad is inside INU as well (100% of its area), so any area-weighted use of these rows
    # must pick one level -- the same trade-off as the AOF and FID entries above.
    "IND-1937-1947",
    # IND-1800-1886 and IND-1886-1893, added 2026-12-13 (issue 688, WP-P2), for legitimate
    # historical contents only: creating MMR-LWR-1885-1890 (Lower Burma inside unified British
    # Burma, which was a province of British India until 1937) pushed both periods from 2 to 3
    # legitimate contents:
    #   IND-1800-1886   HYD-1724-1948, MMR-LWR-1852-1885, MMR-LWR-1885-1890
    #   IND-1886-1893   HYD-1724-1948, MMR-1885-2025, MMR-LWR-1885-1890
    # Same pattern as IND-1937-1947 above; both periods already exclude Portuguese and French India.
    "IND-1800-1886",
    "IND-1886-1893",
    # Added 2026-12-13 (whep-normalize batch 2, issue #706, WP-P2/WP-P3). Two classes:
    # (1) Combined reporting unions defined as the exact union of their constituent polities:
    #     ADCSOC-1886-1967 (Aden + Socotra), AEFXG-1919-1960 (Chad + Middle Congo + Ubangi-Shari),
    #     CANUSA-1886-1949 (Canada + USA incl. states), CHNT-1947-1949 (ROC + Tibet),
    #     EGYSYR-1925-1961 (Egypt + Syria/UAR), HIM4-1913-2025 (Bhutan + Tibet + Nepal + Sikkim),
    #     INDPAK-1947-1949 / INDPAK-1949-1971 (India + Pakistan), JAMLCA / JAMTCA / JAMVCT (Jamaica
    #     plus Caribbean dependencies; Jamaica alone is >94% of each pair), KEUG-1907-1924 /
    #     KEUG-1924-1962 (Kenya + Uganda), LBY-CF-1943-1963 / LBY-CT-1934-1963 (Libyan provincial
    #     combinations), MDGCOM-1886-1960 (Madagascar + Comoros), MSRKNA-1937-1960 (Montserrat +
    #     St Kitts-Nevis + BVI), TCDCAF-1906-1912 (Chad + Ubangi-Shari + Wadai), UKCD-1800-2025
    #     (Guernsey + Jersey + Isle of Man + CHI), WIF-1958-1962 (West Indies Federation, 10 units).
    # (2) Existing national/colonial parents pushed to >=3 legitimate children by the new subnational
    #     rows added in batch 2: CHN-1895-1913 / CHN-1913-1914 / CHN-1914-1921 (+ MAN-1907-1921),
    #     F249-1918-1990 (+ ADCSOC/YEM-SOC), F78-1949-1990 / WZO-1938-1949 (+ DEU-BIZ/FRZ/SL),
    #     GEI-1916-1976 (+ KIR-BAN/PHX), LBY-1951-2025 (+ CYR/FEZ/TRP 1951-1963), NZI-1926-1965
    #     (+ COKTKL-1926-1965).
    "ADCSOC-1886-1967", "AEFXG-1919-1960", "CANUSA-1886-1949",
    "CHN-1895-1913", "CHN-1913-1914", "CHN-1914-1921", "CHNT-1947-1949",
    "EGYSYR-1925-1961", "F249-1918-1990", "F78-1949-1990", "GEI-1916-1976",
    "HIM4-1913-2025", "INDPAK-1947-1949", "INDPAK-1949-1971",
    "JAMLCA-1937-1962", "JAMTCA-1873-1962", "JAMVCT-1937-1962",
    "KEUG-1907-1924", "KEUG-1924-1962",
    "LBY-1951-2025", "LBY-CF-1943-1963", "LBY-CT-1934-1963",
    "MDGCOM-1886-1960", "MSRKNA-1937-1960", "NZI-1926-1965",
    "TCDCAF-1906-1912", "UKCD-1800-2025", "WIF-1958-1962", "WZO-1938-1949",
    # Added 2026-12-24 (whep-normalize batch 3, issue #706, WP-P2/WP-P3/WP-P7). Two classes:
    # (1) New combined reporting unions/federations defined as the exact union of their members:
    #     BBRN-1888-1963 (Brunei + North Borneo + Sarawak), BFCM-1960-1961 (Cameroon + British
    #     Cameroons), BURIC-1934-1954 (Burma + French Indochina), CHNMC-1932-1945 (China +
    #     Manchukuo), CHNTW-1932-1945 (China + Taiwan), CMRAEF-1919-1960 (French Cameroun + AEF),
    #     FCG-1906-1910 (French Congo four-colony federation preceding AEF), FMSSG-1909-1946
    #     (FMS + Singapore), GMIC-1899-1914 (German Micronesia), IDNG-1949-1963 (Indonesia +
    #     Netherlands New Guinea), INDCH-1954-1975 (former French Indochina four states),
    #     MARSM-1912-1956 (French + Spanish Morocco), MARTUN-1911-1956 (French Morocco + Tunisia),
    #     PMS-1909-1946 (Federated + Unfederated Malay States), SENMLI-1919-1944 (Senegal + French
    #     Sudan), SGPCC-1903-1956 (Singapore + Christmas + Cocos), SGPCXR-1900-1958 (Singapore +
    #     Christmas Island).
    # (2) Existing reporting unions/mandates pushed to >=3 legitimate children by the new batch 3
    #     sub-colonial members: BFCM-1920-1960 (+ BCM-N/BCM-S), RPM-1934-1952 (+ MNP/PLW/PLW-010/
    #     RYU-1879-1937), SSM-1914-1945 (+ MNP/PLW/PLW-010).
    "BBRN-1888-1963", "BFCM-1920-1960", "BFCM-1960-1961", "BURIC-1934-1954",
    "CHNMC-1932-1945", "CHNTW-1932-1945", "CMRAEF-1919-1960", "FCG-1906-1910",
    "FMSSG-1909-1946", "GMIC-1899-1914", "IDNG-1949-1963", "INDCH-1954-1975",
    "MARSM-1912-1956", "MARTUN-1911-1956", "PMS-1909-1946", "RPM-1934-1952",
    "SENMLI-1919-1944", "SGPCC-1903-1956", "SGPCXR-1900-1958", "SSM-1914-1945",
    # Added 2026-12-25 (whep-normalize batch 4, issue #706, WP-P2/WP-P3/WP-P7):
    # - FAOF-1960-1961: 1960 Former French West Africa aggregate holding the 8 successor states.
    # - CHN-1921-1932: pushed from 2 to 3 legitimate sub-polities by British Weihaiwei (WEH-1898-1930)
    #   alongside KWA-1905-1945 and MAN-1921-1932.
    # - NGNC-1916-1961: pushed from 2 to 3 by BCM-AB-1916-1961 (Adamawa/Bornu divisions inside BCM-N).
    # - F248-1920-1947: Kingdom of Yugoslavia CShapes 345 polygon does not carve out the 26 km2
    #   Free State of Fiume (FIU-1920-1924), pushing it from 2 (SER-1918-1945, SER-1945-2006) to 3.
    "CHN-1921-1932", "F248-1920-1947", "FAOF-1960-1961", "NGNC-1916-1961",
})

ap = argparse.ArgumentParser()
# KNOWN LIMITATION, measured 2026-07-29. The default of 3 was chosen to keep the
# baseline reviewable — at >=1 there are 95 containers, at >=2 there are 58, at >=3
# there are 33 — but it means a polygon that swallows exactly ONE coexisting polity is
# never reported, and that is arguably the commonest real error: a polygon one neighbour
# too large.
#
# The instance that used to be cited here is FIXED (issue 21, closed 2026-08-05):
# ITS-1908-1960 used CShapes 520, all of Somalia at 635,888 km2, and contained
# BSS-1884-1960 (British Somaliland, 171,633 km2) at 100%. It is now a `constructed`
# 520 MINUS 521 at 464,286 km2 and the two no longer intersect at all.
#
# THE LIMITATION IS UNCHANGED, which is why this note stays. That pair was found by
# reading the data, not by this check -- a single swallow is invisible at the default
# threshold however wrong it is, and the fix removed the instance rather than the blind
# spot. Another single-swallow error of the same shape would be equally unreported.
#
# Lowering the default to 1 would require judging all 39 single-swallow cases, and most
# ARE legitimate history — GBR-1800-1921 contains IRL-1800-1921, ESP-1800-2025 contains
# ICN-1800-2025, IND-1947-1949 contains HYD-1724-1948, and SLE-1886-1889 contains
# GMB-1800-2025 because CShapes 451 for 1886-1889 is the British West African
# Settlements, which included Gambia until 1888.
# Enumerating those as legitimate without verifying each would be the guessing this
# check exists to prevent, so the threshold is left at 3 and the gap recorded here
# rather than papered over.
#
# CORRECTED 2026-08-14 (issue 143). This note used to cite "SRB-2008-2025 contains
# KOS-2008-2025" as a fourth example, and issue 143 repeated it from here. It is false:
# measured in ESRI:54034 those two polygons intersect in 0.0 km2 — CShapes feature 347
# for 2008+ already excises Kosovo from Serbia — and SRB-2008-2025 does not appear as a
# container even at --min-contained 1. The counts above were stale too; re-measured the
# same day they are 103 / 64 / 42 at thresholds 1 / 2 / 3, so the single-swallow blind
# spot this note records is 103-64 = 39 cases, not 37 — LARGER than written, not smaller.
# The accounting convention these examples illustrate — a parent's polygon is GROSS of
# the sub-polities that are themselves rows — is now decided and recorded in wiki/log.md
# under `decision-nested-subpolity-polygons-are-gross`. The threshold and this gate's
# behaviour are unchanged.
ap.add_argument("--min-contained", type=int, default=3,
                help="report a polity that contains at least this many others; see the "
                     "KNOWN LIMITATION note above about single-swallow cases")
ap.add_argument("--overlap", type=float, default=0.90,
                help="fraction of the smaller polity that must lie inside")
ap.add_argument("--continuity", type=float, default=0.50,
                help="minimum overlap between consecutive periods of one family")
A = ap.parse_args()

g = gpd.read_file(GPKG)
g = g[g.geometry.notna() & ~g.geometry.is_empty]
g = g[~g["wiki_status"].isin(DEAD_STATUS)].copy()
for col in ("start_year", "end_year"):
    g[col] = pd.to_numeric(g[col], errors="coerce")

eq = g.to_crs(EQUAL_AREA).reset_index(drop=True).copy()
# buffer(0) heals self-intersections that would otherwise make .area unreliable.
eq["geometry"] = eq.geometry.buffer(0)
eq["area_km2"] = eq.geometry.area / 1e6

pairs = gpd.sjoin(
    eq[["polity_code", "geometry"]], eq[["polity_code", "geometry"]],
    how="inner", predicate="intersects",
)
pairs = pairs[pairs.polity_code_left != pairs.polity_code_right]

starts = eq["start_year"].to_numpy()
ends = eq["end_year"].to_numpy()
areas_arr = eq["area_km2"].to_numpy()
geos_arr = eq["geometry"].to_numpy()

contains = defaultdict(set)
for i_out, i_in, outer, inner in zip(
    pairs.index, pairs["index_right"], pairs.polity_code_left, pairs.polity_code_right
):
    # Same prefix = successive periods of one territory, not two places.
    if outer.split("-")[0] == inner.split("-")[0]:
        continue
    # A shared transition year (one ends where the other starts) is not coexistence.
    if not (starts[i_out] < ends[i_in] and starts[i_in] < ends[i_out]):
        continue
    if areas_arr[i_in] <= 0 or areas_arr[i_in] >= areas_arr[i_out]:
        continue
    if geos_arr[i_in].intersection(geos_arr[i_out]).area / geos_arr[i_in].area > A.overlap:
        contains[outer].add(inner)

observed = {k for k, v in contains.items() if len(v) >= A.min_contained}
print(f"{len(eq)} live polities with geometry")
print(f"containers holding >={A.min_contained} contemporaneous polities of other "
      f"families: {len(observed)}")

problems = []
for code in sorted(observed - LEGITIMATE_CONTAINERS):
    inside = sorted(contains[code])
    problems.append(
        f"NEW container {code} holds {len(inside)} contemporaneous polities of "
        f"other families: {', '.join(inside[:6])}"
        + (" ..." if len(inside) > 6 else "")
    )
for code in sorted(LEGITIMATE_CONTAINERS - observed):
    problems.append(
        f"{code} is listed as a container but no longer contains "
        f">={A.min_contained} others — remove it from the list"
    )

# ---------- CONTINUITY ----------
# A family's consecutive periods describe the same territory at different times, so
# their polygons must overlap heavily. When they do not, one is bound to the wrong
# feature. This is the only check that finds a mis-binding of PLAUSIBLE SIZE:
# IRN-1800-1828 carries Cliopatria's "United States of America" (its
# polygon_feature_id says so literally) and sits in North America, but the USA in
# 1815 measured ~1,586,287 km2 against Iran's ~1,621,564 — a ratio of 0.98, so
# every area-based check passes it. Magnitude cannot detect position.
# rsplit, not split: a prefix can contain hyphens (MMR-LWR, IDN-BLB).
eq["prefix"] = eq.polity_code.str.rsplit("-", n=2).str[0]
discontinuous = []
for _prefix, fam in eq.groupby("prefix"):
    if len(fam) < 2:
        continue
    # Sort on (start_year, polity_code), NOT start_year alone. A tie makes the order arbitrary,
    # and arbitrary order changes which rows are ADJACENT -- so the pairs this check reports differ
    # between machines and any baseline of them is unpinnable. That is not hypothetical: the three
    # IDN-*-1949-1951 rows all start in 1949, and on 2026-08-07 this gate passed locally while
    # failing in CI with the SAME data, reporting IDN-JVM/IDN-BLB and IDN-BLB/IDN-OTH where the
    # local run had reported IDN-BLB/IDN-JVM and IDN-JVM/IDN-OTH. Same three rows, two pairings.
    fam = fam.sort_values(["start_year", "polity_code"])
    codes, geos, areas = list(fam.polity_code), list(fam.geometry), list(fam.area_km2)
    for i in range(len(fam) - 1):
        smaller = min(areas[i], areas[i + 1])
        larger = max(areas[i], areas[i + 1])
        if larger <= 0:
            continue
        frac = (
            geos[i].intersection(geos[i + 1]).area / (smaller * 1e6)
            if smaller > 0
            else 0.0
        )
        if frac < A.continuity:
            discontinuous.append((codes[i], codes[i + 1], frac))

print(f"\nconsecutive same-family periods overlapping <{A.continuity:.0%}: "
      f"{len(discontinuous)}")
for a, b, frac in sorted(discontinuous, key=lambda r: (r[2], r[0], r[1])):
    pair = f"{a} / {b}"
    problems.append(
        f"NEW discontinuity {pair}: consecutive periods of one family overlap "
        f"only {frac:.0%} — one polygon is probably bound to the wrong feature"
    )

if problems:
    print(f"\nFAIL: {len(problems)} change(s)\n")
    for p in problems:
        print(f"  {p}")
    print("\n  A polygon that swallows a coexisting polity double-counts its "
          "territory in any spatial or area-weighted use.")
    sys.exit(1)

print("\nPASS: every container is either documented history or a tracked defect")
