#!/bin/bash
# Fetch CShapes-Europe (pre-1886 European boundaries extension).
# Source: ETH Zürich ICR.
set -euo pipefail
OUT_DIR="$(cd "$(dirname -- "$0")/../../.." && pwd)/data/geodata/cshapes-europe"
mkdir -p "$OUT_DIR"

TMP_DIR="$(mktemp -d "$OUT_DIR/.fetch-tmp.XXXXXX")"
cleanup() { rm -rf "${TMP_DIR:-}"; }
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

FILE="$OUT_DIR/CShapes-Europe.geojson"
if [ ! -f "$FILE" ]; then
  TMP_FILE="$TMP_DIR/CShapes-Europe.geojson"
  curl -fL -A "Mozilla/5.0" -o "$TMP_FILE" \
    "https://icr.ethz.ch/data/cshapes/CShapes-Europe.geojson" || {
    echo "" >&2
    echo "ERROR: automatic download failed (server may be rate-limiting this IP)." >&2
    echo "Please download the file manually from a browser:" >&2
    echo "  https://icr.ethz.ch/data/cshapes/CShapes-Europe.geojson" >&2
    echo "and place it at: $FILE" >&2
    echo "Then re-run this script." >&2
    exit 1
  }
  if [ ! -s "$TMP_FILE" ]; then
    echo "ERROR: downloaded empty response for CShapes-Europe" >&2
    exit 1
  fi
  mv -f "$TMP_FILE" "$FILE"
fi
echo "Fetched: $FILE"
