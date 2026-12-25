#!/bin/bash
# Fetch GADM 4.1 per-country GeoPackages, then build two combined files:
#   gadm41_adm0.gpkg  — country-level features keyed by GID_0
#   gadm41_adm1.gpkg  — admin-1 features keyed by GID_1
# These correspond to the two source slugs `gadm-4.1-adm0` and `gadm-4.1-adm1`
# in scripts/sources.yaml.
set -euo pipefail
OUT_DIR="$(cd "$(dirname -- "$0")/../../.." && pwd)/data/geodata/gadm-4.1"
mkdir -p "$OUT_DIR"

TMP_DIR="$(mktemp -d "$OUT_DIR/.fetch-tmp.XXXXXX")"
cleanup() { rm -rf "${TMP_DIR:-}"; }
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# Countries and territories currently cited by the wiki or by derived
# reporting-area polygons. Extend as more polities use GADM.
COUNTRIES=(
  ABW AIA AND ASM ATF ATG BEL BES BHS BMU BRB BVT CCK CHN COK CUW CYM CXR
  GBR IRL STP
  # Added 2026-08-04: ALK-1867-1959 needs USA.2_1 (Alaska) and both RYU rows need
  # JPN.38_1 (Okinawa). Their polygon_source and polygon_feature_id were already
  # correct; the features were simply absent from this extract, so the build logged
  # 'feature not found' and attached nothing. See issue 59.
  USA JPN
  # Added 2026-09-09 for the subnational vocabulary: 166 admin-1 rows across these
  # countries cited gadm-4.1-adm1 and the build logged 'feature not found', because this
  # extract had never included them. France 35, Colombia 30, Mexico 23, Argentina 22,
  # Chile 13, Italy 12, Portugal 11, Bolivia 8.
  FRA ITA PRT ARG BOL BRA CHL COL MEX AUS
  # Added 2026-08-05: the remaining polygon gaps in issue 59 are GADM unions or a
  # complement over these three. CAN-1800-1866 needs Ontario/Quebec/New Brunswick/
  # Nova Scotia/PEI; PTIND-1816-1961 needs Goa/Daman/Diu and FRIN-1816-1954 needs
  # Puducherry/Karikal/Mahe/Yanam; the three IDN-* rows need Java, Madura, Bali and
  # Lombok. None of them can be built while the extract lacks the country.
  CAN IND IDN
  # Added 2026-08-05 for issue 56: MDV-1800-2025's CShapes polygon measures 24 km2
  # against an official ~300, because CShapes captures only part of the atoll chain.
  MDV
  # Added 2026-08-05 for issues 155 and 156. LBY: occupied Libya 1943-1951 was THREE separately
  # administered territories and the database has a polygon for none of them -- TRP-1943-1951 and
  # CYR-1949-1951 carry polygon_source `none`, and Fezzan has no row at all. FAO 1952 states the
  # partition exactly (Cyrenaica 855,400 + Fezzan 551,100 + Tripolitania 353,000 = 1,759,500 =
  # Libya), so adm1 regions can be unioned to each territory and asserted against those figures.
  # DEU: the Saar. SAA-1947-1957 and SAC-1935-1947 receive 133 layer-B rows between them with no
  # geometry, and neither cshapes-europe nor cliopatria carries a Saar feature -- checked, both
  # return zero matches. GADM adm1 is the only remaining route.
  LBY DEU
  DMA ESH ESP FJI FLK FRO FSM GIB GLP GRD GRL GUF GUM HMD IOT KIR KNA LCA
  LIE LUX MAF MCO MHL MNP MSR MTQ MYT NCL NFK NIU NRU PCN PLW PRI PSE PYF
  REU SGS SHN SJM SLB SMR SPM SWE SYC SXM TCA TKL TON TUV UMI VAT VCT VGB
  VIR VUT WLF WSM
  # Added 2026-08-05: the 1940-44 Northern Transylvania holding is built from eight
  # Romanian adm1 counties (issues 12, 106). CShapes cannot supply it -- the territory
  # is interior to both of its Romanian steps, because post-war Romania kept it.
  ROU
  # Added 2026-08-10 for issues 3 and 155, the last two data-blocked polygon gaps.
  #
  # JAM TTO: BWI-1833-1962's recipe is a union of eleven British West Indian territories and nine
  # were already here -- Jamaica and Trinidad and Tobago were the two missing, so the union could
  # not be built and 24 rows of FAO "British West Indies" data landed on a polity with no
  # territory. Every other member (BRB BHS ATG GRD VCT DMA LCA KNA MSR) was already fetched.
  #
  # MMR: MMR-LWR-1852-1885 (British Lower Burma) declares gadm-4.1 MMR.2_1+MMR.13_1+MMR.15_1 --
  # Bago, Ayeyarwady and Yangon -- and the extract had no Myanmar at all, so the build logged
  # 'feature not found'. The recipe names the three lower-delta regions annexed after the Second
  # Anglo-Burmese War, which is what this row covers.
  JAM TTO MMR
  # Added 2026-09-25 for issue 687: VNM-TON-1887-1945 (French Tonkin) is a union of the Vietnamese
  # provinces north of Thanh Hoa, and no fetched source carries anything finer than all of Vietnam.
  # Appended LAST so every feature already in the combined files keeps its position.
  VNM
  # Added 2026-09-25 (geodata batch 2), appended last for the same reason. Each is the only source
  # of an outline for a territory that no fetched polygon covers at all: JEY GGY (the Channel
  # Islands) and IMN (the Isle of Man) are Crown dependencies outside CShapes' United Kingdom; NZL
  # adm1 carries the Kermadec Islands ("Northern Islands"), which lie outside CShapes' New Zealand;
  # ECU adm1 separates the Galapagos, which FAO 1952 reports on their own.
  JEY GGY IMN NZL ECU
)

ADM0="$OUT_DIR/gadm41_adm0.gpkg"
ADM1="$OUT_DIR/gadm41_adm1.gpkg"
ADM2="$OUT_DIR/gadm41_adm2.gpkg"
TMP_ADM0="$TMP_DIR/gadm41_adm0.gpkg"
TMP_ADM1="$TMP_DIR/gadm41_adm1.gpkg"
TMP_ADM2="$TMP_DIR/gadm41_adm2.gpkg"

fetch_country() {
  local iso="$1"
  local target="$OUT_DIR/gadm41_${iso}.gpkg"
  local tmp_file="$TMP_DIR/gadm41_${iso}.gpkg"
  if [ -f "$target" ]; then
    return 0
  fi
  rm -f "$tmp_file"
  if curl -fL -o "$tmp_file" "https://geodata.ucdavis.edu/gadm/gadm4.1/gpkg/gadm41_${iso}.gpkg" && [ -s "$tmp_file" ]; then
    mv -f "$tmp_file" "$target"
    echo "Fetched: $target"
    return 0
  fi
  rm -f "$tmp_file"
  echo "WARN: GADM 4.1 has no fetchable file for ${iso}; skipping." >&2
  return 1
}

append_layer() {
  local dst="$1"
  local src="$2"
  local layer="$3"
  if [ ! -f "$dst" ]; then
    ogr2ogr -f GPKG -nln polygons "$dst" "$src" "$layer"
  else
    ogr2ogr -f GPKG -update -append -nln polygons "$dst" "$src" "$layer"
  fi
}

# Level 2 is built for a SHORT EXPLICIT LIST, not for every country, because a global adm2 extract
# is far larger than anything here needs and the per-country files already on disk can be re-read
# at any time. Extend this list, not the COUNTRIES loop.
#
# IDN added 2026-08-07: IDN-BLB-1949-1951 is Bali and LOMBOK, and adm1 cannot separate Lombok from
# Sumbawa -- Nusa Tenggara Barat contains both, so the adm1 union measured 25,261 km2 against the
# page's declared 10,505 (140% over) and the builder was left unregistered for it. At adm2 Lombok
# is five districts (Lombok Barat/Tengah/Timur/Utara plus Mataram) totalling 4,570 km2, and
# Bali + Lombok = 10,160, which is 3.3% of the declared figure. IDN-OTH-1949-1951 is the
# complement of Java and Bali/Lombok, so it was blocked behind the same thing.
# FRA added 2026-09-09: France's 89 subnational rows are DEPARTEMENTS, and GADM's adm1 for
# France is its 13 regions -- so every one logged 'feature not found' against adm1. The
# departements are adm2.
# ITA added 2026-09-09: ITA-ITH1 is the PROVINCE of Bolzano/South Tyrol, which is adm2;
# GADM's adm1 for Italy is its 20 regions, where Bolzano sits inside Trentino-Alto Adige.
ADM2_COUNTRIES=(IDN FRA ITA)

for iso in "${COUNTRIES[@]}"; do
  CFILE="$OUT_DIR/gadm41_${iso}.gpkg"
  if ! fetch_country "$iso"; then
    continue
  fi
  LAYERS="$(ogrinfo -q "$CFILE" 2>/dev/null || true)"
  # Level 0 (country outline)
  case "$LAYERS" in
    *ADM_ADM_0*)
      append_layer "$TMP_ADM0" "$CFILE" ADM_ADM_0
      ;;
  esac
  # Level 2 (admin-2 / districts) -- only for the countries named in ADM2_COUNTRIES
  for want in "${ADM2_COUNTRIES[@]}"; do
    if [ "$iso" = "$want" ]; then
      case "$LAYERS" in
        *ADM_ADM_2*)
          append_layer "$TMP_ADM2" "$CFILE" ADM_ADM_2
          ;;
      esac
    fi
  done
  # Level 1 (admin-1 / provinces)
  case "$LAYERS" in
    *ADM_ADM_1*)
      append_layer "$TMP_ADM1" "$CFILE" ADM_ADM_1
      ;;
  esac
done

# Level 2 for countries whose per-country file is fetched EARLY in COUNTRIES, appended AFTER the loop
# so every adm2 feature already in the combined file keeps its position (adding one to
# ADM2_COUNTRIES would insert it ahead of IDN).
#
# CHN added 2026-09-25 (geodata batch 2, issue 449): FAO 1952's `China 22 provinces` is the
# Republic's 22 provinces of China proper, which modern adm1 cannot draw -- Chahar, Suiyuan and the
# Alxa banners of old Ningxia are inside modern Inner Mongolia, western Sichuan was Sikang, and
# Chengde was Jehol. The prefectures (adm2) separate all of them.
ADM2_LATE=(CHN)
for iso in "${ADM2_LATE[@]}"; do
  CFILE="$OUT_DIR/gadm41_${iso}.gpkg"
  if [ -f "$CFILE" ]; then
    LAYERS="$(ogrinfo -q "$CFILE" 2>/dev/null || true)"
    case "$LAYERS" in
      *ADM_ADM_2*)
        append_layer "$TMP_ADM2" "$CFILE" ADM_ADM_2
        ;;
    esac
  fi
done
# Per-country files that are DOWNLOADED ONLY, never appended to the combined adm0/adm1/adm2 files, so
# every feature already in those keeps its position and bytes. The constructed builders read them at
# the level they need (scripts/sources/constructed/build.py `_gadm_country`).
#
# Added 2026-09-25 (geodata batch 3): MAR adm4 communes draw the Tangier Zone (TNG-1912-1956) and so
# Spanish Morocco without it; YEM adm2 districts draw Aden Colony (ADC-1937-1967) and the Aden
# Protectorate without it; OMN adm2 has the Kuria Muria Islands (Al Halaniyat), administered from Aden
# until 1967; GRC adm3 municipalities draw the Dodecanese (ITAEG-1912-1947) and Greece 1913-1947
# without them.
#
# Added 2026-10-01 (harmonize audit, issue 706): MYS adm1 draws the individual Malay states and the
# Straits Settlements of Penang, Malacca and Labuan, which the IIA reports one by one; COD adm1 draws
# the colonial Leopoldville province (Kinshasa, Kongo-Central, Kwango, Kwilu, Mai-Ndombe).
#
# Added 2026-12-24 (whep-normalize batch 3, issue 706): per-country extracts for unambiguous
# sub-colonial administrative units and islands — NGA adm1/adm2 (Eastern and Western Regions of
# Nigeria), GNQ adm1 (Fernando Po / Bioko+Annobon and Rio Muni), SLV adm1 (San Salvador Department),
# TLS adm2 (Atauro / Kambing Island), MOZ adm1 (Nyassa Company, Mozambique Company, and directly
# administered Colony of Mozambique), SEN adm1 (Dakar and Dependencies), MLT adm1 (Gozo), MUS adm1
# (Rodrigues, Agalega, St Brandon), TWN adm2 (Penghu / Pescadores), and SYR adm1/adm2 (Alawite State).
#
# Added 2026-12-25 (whep-normalize batch 4, issue 706): PAK adm2/adm3 (Bahawalpur, Khairpur,
# Kalat, Makran, Malakand princely states completing British India's Princely States partition),
# HRV adm2 (Rijeka west of the Rječina river for the Free State of Fiume), and RUS/KAZ/UZB/TKM/
# KGZ/TJK adm0/adm1 (Far Eastern Oblast and Turkestan subtraction for USSR excl. Far East,
# Transcaucasia, and Turkestan, F228-XFTT-1921-1926).
FETCH_ONLY=(MAR YEM OMN GRC MYS COD NGA GNQ SLV TLS MOZ SEN MLT MUS TWN SYR PAK HRV RUS KAZ UZB TKM KGZ TJK)
for iso in "${FETCH_ONLY[@]}"; do
  fetch_country "$iso" || true
done

if [ ! -f "$TMP_ADM0" ]; then
  echo "ERROR: no GADM 4.1 ADM_ADM_0 layers were built." >&2
  exit 1
fi
mv -f "$TMP_ADM0" "$ADM0"
echo "Wrote: $ADM0"
if [ -f "$TMP_ADM1" ]; then
  mv -f "$TMP_ADM1" "$ADM1"
  echo "Wrote: $ADM1"
fi
if [ -f "$TMP_ADM2" ]; then
  mv -f "$TMP_ADM2" "$ADM2"
  echo "Wrote: $ADM2 (countries: ${ADM2_COUNTRIES[*]} ${ADM2_LATE[*]})"
fi
