#!/bin/bash
# Fetch Paine, Qiu & Ricart-Huguet (2024) pre-colonial African states.
# Harvard Dataverse: doi:10.7910/DVN/9QJVJ1
set -euo pipefail
OUT_DIR="$(cd "$(dirname -- "$0")/../../.." && pwd)/data/geodata/paine-2024"
mkdir -p "$OUT_DIR"

TMP_DIR="$(mktemp -d "$OUT_DIR/.fetch-tmp.XXXXXX")"
cleanup() { rm -rf "${TMP_DIR:-}"; }
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# Dataverse serves the full replication archive as a ZIP via the dataset's
# access endpoint. The PCS shapefile is under Shapefiles/Precolonial states/.
ZIP="$OUT_DIR/dataverse_files.zip"
TMP_ZIP="$TMP_DIR/dataverse_files.zip"
curl -fL -o "$TMP_ZIP" \
  "https://dataverse.harvard.edu/api/access/dataset/:persistentId/?persistentId=doi:10.7910/DVN/9QJVJ1"
if [ ! -s "$TMP_ZIP" ]; then
  echo "ERROR: downloaded empty archive for Paine et al. (2024)" >&2
  exit 1
fi
mv -f "$TMP_ZIP" "$ZIP"
(cd "$OUT_DIR" && unzip -o dataverse_files.zip)
# Normalize: copy PCS.* up to data/geodata/paine-2024/ so the config's
# `file: data/geodata/paine-2024/PCS.shp` holds.
find "$OUT_DIR" -mindepth 2 -not -path "$TMP_DIR/*" -name 'PCS.*' -exec cp -f {} "$OUT_DIR/" \;
if [ ! -s "$OUT_DIR/PCS.shp" ]; then
  echo "ERROR: expected $OUT_DIR/PCS.shp after extracting $ZIP" >&2
  exit 1
fi
echo "Fetched. PCS shapefile at: $OUT_DIR/PCS.shp"
