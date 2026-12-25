#!/bin/bash
# Fetch Berlin's official ALKIS Ortsteile (97 localities) GeoJSON in WGS84 from the
# Berlin Senate Department for Urban Development, Building and Housing WFS
# (Senatsverwaltung für Stadtentwicklung, Bauen und Wohnen Berlin, dl-de/zero-2-0).
# Used by scripts/sources/constructed/build.py to construct East Berlin (EBL-1949-1990)
# as the exact union of the 45 Soviet-sector Ortsteile (issue #706, whep-normalize batch 4).
set -euo pipefail
OUT_DIR="$(cd "$(dirname -- "$0")/../../.." && pwd)/data/geodata/berlin-alkis"
mkdir -p "$OUT_DIR"

TMP_DIR="$(mktemp -d "$OUT_DIR/.fetch-tmp.XXXXXX")"
cleanup() { rm -rf "${TMP_DIR:-}"; }
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

OUT_FILE="$OUT_DIR/berlin_ortsteile.geojson"
URL="https://gdi.berlin.de/services/wfs/alkis_ortsteile?SERVICE=WFS&VERSION=2.0.0&REQUEST=GetFeature&TYPENAMES=alkis_ortsteile:ortsteile&OUTPUTFORMAT=application/json&SRSNAME=EPSG:4326"

if [ ! -f "$OUT_FILE" ]; then
  TMP_FILE="$TMP_DIR/berlin_ortsteile.geojson"
  curl -fL -A "whep-polities/1.0" -o "$TMP_FILE" "$URL"
  if [ ! -s "$TMP_FILE" ]; then
    echo "ERROR: downloaded empty response from $URL" >&2
    exit 1
  fi
  mv -f "$TMP_FILE" "$OUT_FILE"
  echo "Fetched: $OUT_FILE"
fi
echo "Ready: $OUT_FILE"
