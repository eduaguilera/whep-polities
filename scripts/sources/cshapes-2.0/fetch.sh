#!/bin/bash
# Fetch CShapes 2.0. Source: ETH Zürich ICR.
# https://icr.ethz.ch/data/cshapes/
#
# ICR publishes CShapes in Shapefile, GeoJSON, CSV, SQL, and R-package
# formats (not GeoPackage). We grab the Shapefile.
set -euo pipefail
OUT_DIR="$(cd "$(dirname -- "$0")/../../.." && pwd)/data/geodata/cshapes-2.0"
mkdir -p "$OUT_DIR"

TMP_DIR="$(mktemp -d "$OUT_DIR/.fetch-tmp.XXXXXX")"
cleanup() { rm -rf "${TMP_DIR:-}"; }
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

ZIP="$OUT_DIR/CShapes-2.0.zip"
if [ ! -f "$ZIP" ]; then
  TMP_ZIP="$TMP_DIR/CShapes-2.0.zip"
  curl -fL -A "Mozilla/5.0" -o "$TMP_ZIP" "https://icr.ethz.ch/data/cshapes/CShapes-2.0.zip" || {
    echo "" >&2
    echo "ERROR: automatic download failed (server may be rate-limiting this IP)." >&2
    echo "Please download the file manually from a browser:" >&2
    echo "  https://icr.ethz.ch/data/cshapes/CShapes-2.0.zip" >&2
    echo "and place it at: $ZIP" >&2
    echo "Then re-run this script." >&2
    exit 1
  }
  if [ ! -s "$TMP_ZIP" ]; then
    echo "ERROR: downloaded empty archive for CShapes 2.0" >&2
    exit 1
  fi
  mv -f "$TMP_ZIP" "$ZIP"
fi
(cd "$OUT_DIR" && unzip -o CShapes-2.0.zip)
echo "Fetched CShapes 2.0 shapefile into $OUT_DIR/"
