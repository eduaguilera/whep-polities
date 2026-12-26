#!/usr/bin/env python3
"""Split consolidated footnotes into per-batch JSON files for LLM extraction.

Step 2 input prep: reads ``footnotes_consolidated.csv`` and writes
``batch_NNN.json`` files (a list of ``{id, source, year, topic, commodity,
text}``) that the extraction agents (step 3) consume one batch each. ``id`` is
the consolidated-table row index, so extracted claims join back to provenance.

Usage:
    python3 prepare_batches.py [CONSOLIDATED_CSV] [OUT_DIR] [BATCH_SIZE]

Defaults:
    CONSOLIDATED_CSV = ~/Nextcloud/whep/footnote_territory/footnotes_consolidated.csv
    OUT_DIR          = ~/Nextcloud/whep/footnote_territory/batches
    BATCH_SIZE       = 22
"""

import glob
import os
import sys
import csv
import json
import tempfile

DEFAULT_CSV = os.path.expanduser(
    os.environ.get(
        "WHEP_FOOTNOTES_CSV",
        "~/Nextcloud/whep/footnote_territory/footnotes_consolidated.csv",
    )
)
DEFAULT_OUT = os.path.expanduser(
    os.environ.get(
        "WHEP_FOOTNOTES_BATCHES",
        "~/Nextcloud/whep/footnote_territory/batches",
    )
)
REQUIRED_COLS = ("source", "year", "topic", "commodity", "footer_text")


def _atomic_write_json(path, payload):
    parent = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(dir=parent, prefix=".batch_", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    src = os.path.expanduser(args[0]) if len(args) > 0 else DEFAULT_CSV
    out = os.path.expanduser(args[1]) if len(args) > 1 else DEFAULT_OUT
    if len(args) > 2:
        try:
            bs = int(args[2])
        except ValueError:
            print(f"FAIL: BATCH_SIZE must be a positive integer, got {args[2]!r}",
                  file=sys.stderr)
            return 1
    else:
        bs = 22
    if bs <= 0:
        print(f"FAIL: BATCH_SIZE must be >= 1, got {bs}", file=sys.stderr)
        return 1
    if not os.path.isfile(src):
        print(f"FAIL: input CSV not found: {src}", file=sys.stderr)
        return 1

    with open(src, encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        fields = set(reader.fieldnames or [])
        missing = [c for c in REQUIRED_COLS if c not in fields]
        if missing:
            print(f"FAIL: input CSV missing required column(s): {', '.join(missing)}",
                  file=sys.stderr)
            return 1
        rows = list(reader)

    os.makedirs(out, exist_ok=True)
    notes = [{
        "id": i,
        "source": r.get("source") or "",
        "year": r.get("year") or "",
        "topic": r.get("topic") or "",
        "commodity": r.get("commodity") or "",
        "text": r.get("footer_text") or "",
    } for i, r in enumerate(rows)]
    batches = [notes[i:i + bs] for i in range(0, len(notes), bs)]
    written = set()
    for b, chunk in enumerate(batches):
        name = f"batch_{b:03d}.json"
        _atomic_write_json(os.path.join(out, name), chunk)
        written.add(name)

    for stale in sorted(glob.glob(os.path.join(out, "batch_*.json"))):
        if os.path.basename(stale) not in written:
            os.unlink(stale)

    print(f"notes={len(notes)} batches={len(batches)} (size {bs}) -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
