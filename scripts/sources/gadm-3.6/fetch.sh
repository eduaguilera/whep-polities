#!/bin/bash
# Fetch GADM 3.6 (discontinued version).
# Source: UC Davis mirror. Follow-up: decide whether to remap the ~216
# subnational entries onto GADM 4.1.
set -euo pipefail
OUT_DIR="$(cd "$(dirname -- "$0")/../../.." && pwd)/data/geodata/gadm-3.6"
mkdir -p "$OUT_DIR"

TMP_DIR="$(mktemp -d "$OUT_DIR/.fetch-tmp.XXXXXX")"
cleanup() { rm -rf "${TMP_DIR:-}"; }
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

ZIP="$OUT_DIR/gadm36_levels_gpkg.zip"
TMP_ZIP="$TMP_DIR/gadm36_levels_gpkg.zip"
curl -fL -o "$TMP_ZIP" \
  "https://biogeo.ucdavis.edu/data/gadm3.6/gadm36_levels_gpkg.zip"
if [ ! -s "$TMP_ZIP" ]; then
  echo "ERROR: downloaded empty archive for GADM 3.6" >&2
  exit 1
fi
mv -f "$TMP_ZIP" "$ZIP"
(cd "$OUT_DIR" && unzip -o gadm36_levels_gpkg.zip)
echo "Fetched: $OUT_DIR/gadm36_levels.gpkg"
