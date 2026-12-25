#!/bin/bash
# Fetch Provinces in Republican China (1947-1949) historical boundaries shapefile.
# Source: Virtual Shanghai / Modern China Geospatial Database (MCGD, ENP-China,
# ERC Grant 788476, Christian Henriot, Resource ID 198, CC0 1.0 Universal).
# Used by scripts/sources/constructed/build.py to construct:
#   - CHN-JEH-1945-1955 (Jehol / Rehe Province)
#   - CHN-SIK-1939-1955 (Sikang / Xikang Province)
# (issue #706, whep-normalize batch 5).
set -euo pipefail
OUT_DIR="$(cd "$(dirname "$0")/../../.." && pwd)/data/geodata/roc-provinces-1947"
mkdir -p "$OUT_DIR"

ZIP_FILE="$OUT_DIR/dbData_ID-198_No-05.zip"
SHP_FILE="$OUT_DIR/Prov_1947_1949/1947_1949.shp"
URL="https://www.virtualshanghai.net/Asset/Source/dbData_ID-198_No-05.zip"
EXPECTED_SHA256="31fc07eb58545675ad3b3790e04abf7c5de3d76aac8649fec04aa94789d38b31"

if [ ! -f "$ZIP_FILE" ]; then
  curl -fL -A "whep-polities/1.0" -o "$ZIP_FILE.tmp" "$URL"
  mv "$ZIP_FILE.tmp" "$ZIP_FILE"
  echo "Fetched: $ZIP_FILE"
fi

ACTUAL_SHA256="$(sha256sum "$ZIP_FILE" | awk '{print $1}')"
if [ "$ACTUAL_SHA256" != "$EXPECTED_SHA256" ]; then
  echo "ERROR: SHA256 mismatch for $ZIP_FILE (got $ACTUAL_SHA256, expected $EXPECTED_SHA256)" >&2
  exit 1
fi

if [ ! -f "$SHP_FILE" ]; then
  unzip -qo "$ZIP_FILE" "Prov_1947_1949/*" -d "$OUT_DIR"
  echo "Extracted: $SHP_FILE"
fi
echo "Verified: $SHP_FILE ($ACTUAL_SHA256)"
