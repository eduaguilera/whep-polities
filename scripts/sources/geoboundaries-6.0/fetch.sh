#!/bin/bash
# Fetch geoBoundaries gbOpen v6.0.0 per-country ADM0 GeoJSONs from the pinned
# GitHub commit and combine them into gbopen_adm0.gpkg keyed by shapeGroup (ISO3).
# Source: William & Mary geoLab geoBoundaries v6.0.0 (Runfola et al. 2020,
# PLOS ONE 15(4): e0231866, doi:10.1371/journal.pone.0231866).
#
# Registered for issue #570 (Bermuda): both GADM 4.1 adm0 (68.06 km2, +26%) and
# Eurostat GISCO 01M (60.46 km2, +12%) fill enclosed marine sounds/harbours
# (notably Harrington Sound) as solid land. geoBoundaries v6.0.0 BMU derives
# land-only island polygons from Sentinel-2 10m land cover excluding water
# (51.83 km2 raw, 51.68 km2 shipped vs 53.2-54 km2 official land area).
set -euo pipefail
OUT_DIR="$(cd "$(dirname -- "$0")/../../.." && pwd)/data/geodata/geoboundaries-6.0"
mkdir -p "$OUT_DIR"

TMP_DIR="$(mktemp -d "$OUT_DIR/.fetch-tmp.XXXXXX")"
cleanup() { rm -rf "${TMP_DIR:-}"; }
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

COMMIT="9469f09592ced973a3448cf66b6100b741b64c0d"
COUNTRIES=(
  BMU
)

fetch_geojson() {
  local target="$1"
  local url="$2"
  local tmp_file="$TMP_DIR/$(basename "$target")"
  if [ -f "$target" ]; then
    return 0
  fi
  rm -f "$tmp_file"
  if curl -fL -A "Mozilla/5.0" -o "$tmp_file" "$url" && [ -s "$tmp_file" ]; then
    mv -f "$tmp_file" "$target"
    echo "Fetched: $target"
    return 0
  fi
  rm -f "$tmp_file"
  echo "ERROR: failed to download ${url}" >&2
  exit 1
}

ADM0="$OUT_DIR/gbopen_adm0.gpkg"
TMP_ADM0="$TMP_DIR/gbopen_adm0.gpkg"

for iso in "${COUNTRIES[@]}"; do
  CFILE="$OUT_DIR/geoBoundaries-${iso}-ADM0.geojson"
  URL="https://github.com/wmgeolab/geoBoundaries/raw/${COMMIT}/releaseData/gbOpen/${iso}/ADM0/geoBoundaries-${iso}-ADM0.geojson"
  fetch_geojson "$CFILE" "$URL"
  if [ ! -f "$TMP_ADM0" ]; then
    ogr2ogr -f GPKG -nln polygons -nlt PROMOTE_TO_MULTI "$TMP_ADM0" "$CFILE"
  else
    ogr2ogr -f GPKG -update -append -nln polygons -nlt PROMOTE_TO_MULTI "$TMP_ADM0" "$CFILE"
  fi
done
mv -f "$TMP_ADM0" "$ADM0"
echo "Wrote: $ADM0"

# Per-country ADM2 GeoJSONs downloaded only for constructed recipes (never appended to
# gbopen_adm0.gpkg). Added 2026-12-25 (whep-normalize batch 4, issue #706): NGA ADM2
# supplies land-only LGA outlines for the Federal Territory of Lagos (NGA-LA-1954-1967),
# avoiding GADM 4.1's 230 km2 Lagos Lagoon water polygon merged into Lagos Island LGA.
ADM2_FETCH_ONLY=(
  NGA
)
for iso in "${ADM2_FETCH_ONLY[@]}"; do
  CFILE="$OUT_DIR/geoBoundaries-${iso}-ADM2.geojson"
  URL="https://github.com/wmgeolab/geoBoundaries/raw/${COMMIT}/releaseData/gbOpen/${iso}/ADM2/geoBoundaries-${iso}-ADM2.geojson"
  fetch_geojson "$CFILE" "$URL"
done
