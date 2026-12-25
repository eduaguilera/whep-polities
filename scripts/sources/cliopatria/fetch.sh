#!/bin/bash
# Fetch Cliopatria (Seshat Global History Databank historical polygons).
# https://github.com/Seshat-Global-History-Databank/cliopatria
set -euo pipefail
OUT_DIR="$(cd "$(dirname -- "$0")/../../.." && pwd)/data/geodata/cliopatria"
mkdir -p "$OUT_DIR"

TMP_DIR="$(mktemp -d "$OUT_DIR/.fetch-tmp.XXXXXX")"
cleanup() { rm -rf "${TMP_DIR:-}"; }
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

ZIP="$OUT_DIR/cliopatria.geojson.zip"
TMP_ZIP="$TMP_DIR/cliopatria.geojson.zip"
OUT_GEOJSON="$OUT_DIR/cliopatria_polities_only.geojson"
curl -fL -o "$TMP_ZIP" \
  "https://github.com/Seshat-Global-History-Databank/cliopatria/raw/main/cliopatria.geojson.zip"
if [ ! -s "$TMP_ZIP" ]; then
  echo "ERROR: downloaded empty archive for Cliopatria" >&2
  exit 1
fi
mv -f "$TMP_ZIP" "$ZIP"
(cd "$OUT_DIR" && unzip -o cliopatria.geojson.zip)
if [ ! -s "$OUT_GEOJSON" ]; then
  echo "ERROR: expected $OUT_GEOJSON after extracting $ZIP" >&2
  exit 1
fi
echo "Fetched: $OUT_GEOJSON"
