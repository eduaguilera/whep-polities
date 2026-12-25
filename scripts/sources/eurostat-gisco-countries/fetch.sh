#!/bin/bash
# Fetch Eurostat GISCO Countries 2024 boundaries (EPSG:4326, 1:1 million).
# Source: European Commission, Eurostat GISCO (CNTR_RG_01M_2024_4326).
#
# Registered for issue #570 small-territory polygon repairs where CShapes-Europe
# or GADM 4.1 adm0 overstates land area by 5-11% (coarse boundary in LIE;
# inflated island coastlines, bays, atoll lagoons, or fringing reefs in VGB, SYC,
# and NRU). The single 1:1M GeoJSON carries all 263 ISO3-keyed country/territory
# features worldwide under EU open-data reuse terms (CC BY 4.0 aligned).
set -euo pipefail
OUT_DIR="$(cd "$(dirname -- "$0")/../../.." && pwd)/data/geodata/eurostat-gisco-countries"
mkdir -p "$OUT_DIR"

TMP_DIR="$(mktemp -d "$OUT_DIR/.fetch-tmp.XXXXXX")"
cleanup() { rm -rf "${TMP_DIR:-}"; }
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

FILE="$OUT_DIR/countries_2024.geojson"
URL="https://gisco-services.ec.europa.eu/distribution/v2/countries/geojson/CNTR_RG_01M_2024_4326.geojson"
if [ ! -f "$FILE" ]; then
  TMP_FILE="$TMP_DIR/countries_2024.geojson"
  curl -fL -A "Mozilla/5.0" -o "$TMP_FILE" "$URL" || {
    echo "" >&2
    echo "ERROR: automatic download failed." >&2
    echo "Please download the file manually from a browser:" >&2
    echo "  $URL" >&2
    echo "and place it at: $FILE" >&2
    echo "Then re-run this script." >&2
    exit 1
  }
  if [ ! -s "$TMP_FILE" ]; then
    echo "ERROR: downloaded empty response from $URL" >&2
    exit 1
  fi
  mv -f "$TMP_FILE" "$FILE"
fi
echo "Fetched: $FILE"
