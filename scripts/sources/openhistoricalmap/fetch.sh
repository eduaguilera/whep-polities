#!/bin/bash
# Fetch CC0 historical leased-territory and concession boundaries from OpenHistoricalMap
# (Overpass API, https://openhistoricalmap.org/, CC0 1.0 Public Domain).
# Used by scripts/sources/constructed/build.py to construct:
#   - KIA-1898-1922 (Kiautschou Bay Leased Territory, OHM relation 2889899)
#   - KGW-1898-1945 (Kwangchowan Leased Territory, OHM relation 2889933)
#   - TIJ-1901-1943 (Italian Concession of Tianjin, OHM way 199889935)
# (issue #706, whep-normalize batch 5).
set -euo pipefail
OUT_DIR="$(cd "$(dirname -- "$0")/../../.." && pwd)/data/geodata/openhistoricalmap"
mkdir -p "$OUT_DIR"

TMP_DIR="$(mktemp -d "$OUT_DIR/.fetch-tmp.XXXXXX")"
cleanup() { rm -rf "${TMP_DIR:-}"; }
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

OVERPASS_URL="https://overpass-api.openhistoricalmap.org/api/interpreter"

fetch_ohm() {
  local fname="$1"
  local query="$2"
  local out="$OUT_DIR/$fname"
  local tmp_file="$TMP_DIR/$fname"
  if [ ! -f "$out" ]; then
    rm -f "$tmp_file"
    curl -fL -sS -A "whep-polities/1.0" \
      --data-urlencode "data=$query" \
      -o "$tmp_file" "$OVERPASS_URL"
    if [ ! -s "$tmp_file" ]; then
      echo "ERROR: downloaded empty response for $fname" >&2
      exit 1
    fi
    mv -f "$tmp_file" "$out"
    echo "Fetched: $out"
  fi
}

fetch_ohm "kiautschou_2889899.json" "[out:json][timeout:60];relation(2889899);out geom;"
fetch_ohm "kwangchowan_2889933.json" "[out:json][timeout:60];relation(2889933);out geom;"
fetch_ohm "tianjin_italian_199889935.json" "[out:json][timeout:60];way(199889935);out geom;"

echo "Ready: $OUT_DIR"
