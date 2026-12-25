#!/bin/bash
# Fetch CHGIS v6 (China Historical GIS). Harvard Dataverse.
# https://dataverse.harvard.edu/dataverse/chgis
set -euo pipefail
OUT_DIR="$(cd "$(dirname -- "$0")/../../.." && pwd)/data/geodata/chgis-v6"
mkdir -p "$OUT_DIR"

TMP_DIR="$(mktemp -d "$OUT_DIR/.fetch-tmp.XXXXXX")"
cleanup() { rm -rf "${TMP_DIR:-}"; }
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

ZIP="$OUT_DIR/chgis_v6.zip"
TMP_ZIP="$TMP_DIR/chgis_v6.zip"
# Confirm DOI at https://dataverse.harvard.edu/dataverse/chgis
curl -fL -o "$TMP_ZIP" \
  "https://dataverse.harvard.edu/api/access/dataset/:persistentId/?persistentId=doi:10.7910/DVN/FYWHEE" \
  || { echo "FAIL — confirm DOI at https://dataverse.harvard.edu/dataverse/chgis" >&2; exit 1; }
if [ ! -s "$TMP_ZIP" ]; then
  echo "ERROR: downloaded empty archive for CHGIS v6" >&2
  exit 1
fi
mv -f "$TMP_ZIP" "$ZIP"
(cd "$OUT_DIR" && unzip -o chgis_v6.zip)
echo "Fetched CHGIS v6 into $OUT_DIR/"
