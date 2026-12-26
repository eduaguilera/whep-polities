#!/bin/bash
# Fetch Provinces in Republican China (1947-1949) historical boundaries shapefile.
# Source: Virtual Shanghai / Modern China Geospatial Database (MCGD, ENP-China,
# ERC Grant 788476, Christian Henriot, Resource ID 198, CC0 1.0 Universal).
# Used by scripts/sources/constructed/build.py to construct:
#   - CHN-JEH-1945-1955 (Jehol / Rehe Province)
#   - CHN-SIK-1939-1955 (Sikang / Xikang Province)
# (issue #706, whep-normalize batch 5).
set -euo pipefail
OUT_DIR="$(cd "$(dirname -- "$0")/../../.." && pwd)/data/geodata/roc-provinces-1947"
mkdir -p "$OUT_DIR"

TMP_DIR="$(mktemp -d "$OUT_DIR/.fetch-tmp.XXXXXX")"
cleanup() { rm -rf "${TMP_DIR:-}"; }
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

compute_sha256() {
  if command -v sha256sum > /dev/null 2>&1; then
    sha256sum "$1" | awk '{print $1}'
  else
    shasum -a 256 "$1" | awk '{print $1}'
  fi
}

ZIP_FILE="$OUT_DIR/dbData_ID-198_No-05.zip"
SHP_FILE="$OUT_DIR/Prov_1947_1949/1947_1949.shp"
URL="https://www.virtualshanghai.net/Asset/Source/dbData_ID-198_No-05.zip"
EXPECTED_SHA256="31fc07eb58545675ad3b3790e04abf7c5de3d76aac8649fec04aa94789d38b31"

if [ ! -f "$ZIP_FILE" ]; then
  TMP_ZIP="$TMP_DIR/dbData_ID-198_No-05.zip"
  curl -fL -A "whep-polities/1.0" -o "$TMP_ZIP" "$URL"
  ACTUAL_SHA256="$(compute_sha256 "$TMP_ZIP")"
  if [ "$ACTUAL_SHA256" != "$EXPECTED_SHA256" ]; then
    echo "ERROR: SHA256 mismatch for $ZIP_FILE (got $ACTUAL_SHA256, expected $EXPECTED_SHA256)" >&2
    exit 1
  fi
  mv -f "$TMP_ZIP" "$ZIP_FILE"
  echo "Fetched: $ZIP_FILE"
else
  ACTUAL_SHA256="$(compute_sha256 "$ZIP_FILE")"
  if [ "$ACTUAL_SHA256" != "$EXPECTED_SHA256" ]; then
    echo "ERROR: SHA256 mismatch for $ZIP_FILE (got $ACTUAL_SHA256, expected $EXPECTED_SHA256)" >&2
    exit 1
  fi
fi

if [ ! -f "$SHP_FILE" ]; then
  unzip -qo "$ZIP_FILE" "Prov_1947_1949/*" -d "$OUT_DIR"
  if [ ! -s "$SHP_FILE" ]; then
    echo "ERROR: expected $SHP_FILE after extracting $ZIP_FILE" >&2
    exit 1
  fi
  echo "Extracted: $SHP_FILE"
fi
echo "Verified: $SHP_FILE ($ACTUAL_SHA256)"
