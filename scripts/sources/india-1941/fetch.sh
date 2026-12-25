#!/bin/bash
# Fetch the 1941 Indian State & District historical boundaries GeoParquet.
# Source: India State Stories (FLAME University, https://www.indiastatestory.in/, CC BY 4.0),
# republished in GeoParquet format via ramSeraph/indian_admin_boundaries (CC0 1.0).
# Used by scripts/sources/constructed/build.py to separate Princely States from British
# Provinces across British India (issue #706, whep-normalize batch 4).
set -euo pipefail
OUT_DIR="$(cd "$(dirname "$0")/../../.." && pwd)/data/geodata/india-1941"
mkdir -p "$OUT_DIR"

OUT_FILE="$OUT_DIR/India-State-Districts-1941.parquet"
URL="https://github.com/ramSeraph/indian_admin_boundaries/releases/download/historical/India-State-Districts-1941.parquet"
EXPECTED_SHA256="576ff0cd37e2b4cb63899867e1dd04e3fbe029e5254235956a39708d4f095495"

if [ ! -f "$OUT_FILE" ]; then
  curl -fL -A "Mozilla/5.0" -o "$OUT_FILE.tmp" "$URL"
  mv "$OUT_FILE.tmp" "$OUT_FILE"
  echo "Fetched: $OUT_FILE"
fi

ACTUAL_SHA256="$(sha256sum "$OUT_FILE" | awk '{print $1}')"
if [ "$ACTUAL_SHA256" != "$EXPECTED_SHA256" ]; then
  echo "ERROR: SHA256 mismatch for $OUT_FILE (got $ACTUAL_SHA256, expected $EXPECTED_SHA256)" >&2
  exit 1
fi
echo "Verified: $OUT_FILE ($ACTUAL_SHA256)"
