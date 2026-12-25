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
OUT_DIR="$(cd "$(dirname "$0")/../../.." && pwd)/data/geodata/geoboundaries-6.0"
mkdir -p "$OUT_DIR"

COMMIT="9469f09592ced973a3448cf66b6100b741b64c0d"
COUNTRIES=(
  BMU
)

ADM0="$OUT_DIR/gbopen_adm0.gpkg"
rm -f "$ADM0"

for iso in "${COUNTRIES[@]}"; do
  CFILE="$OUT_DIR/geoBoundaries-${iso}-ADM0.geojson"
  URL="https://github.com/wmgeolab/geoBoundaries/raw/${COMMIT}/releaseData/gbOpen/${iso}/ADM0/geoBoundaries-${iso}-ADM0.geojson"
  if [ ! -f "$CFILE" ]; then
    if curl -fL -A "Mozilla/5.0" -o "$CFILE" "$URL"; then
      echo "Fetched: $CFILE"
    else
      rm -f "$CFILE"
      echo "ERROR: failed to download ${URL}" >&2
      exit 1
    fi
  fi
  if [ ! -f "$ADM0" ]; then
    ogr2ogr -f GPKG -nln polygons -nlt PROMOTE_TO_MULTI "$ADM0" "$CFILE"
  else
    ogr2ogr -f GPKG -update -append -nln polygons -nlt PROMOTE_TO_MULTI "$ADM0" "$CFILE"
  fi
done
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
  if [ ! -f "$CFILE" ]; then
    if curl -fL -A "Mozilla/5.0" -o "$CFILE" "$URL"; then
      echo "Fetched: $CFILE"
    else
      rm -f "$CFILE"
      echo "ERROR: failed to download ${URL}" >&2
      exit 1
    fi
  fi
done
