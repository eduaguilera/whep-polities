#!/usr/bin/env python3
"""Consolidate textracted FAO/IIA yearbook and Mitchell footnotes into one table.

Walks the per-source/year/topic/commodity tree of ``footers_*.xlsx`` files and
emits one row per footnote text, with provenance parsed from the path. This is
step 1 of the footnote -> polity-territory pipeline; later steps segment the
text by marker and run LLM structured extraction (see README.md).

Mitchell (*International Historical Statistics*, the Africa/Asia/Oceania and
Americas agriculture volumes) is a third input (issue 689). Its 12
``footers_page<a>-<b>.xlsx`` files sit beside the extracted workbooks under
``sources_original/mitchell/Agriculture without Europe data/page<a>-<b>/`` and
have the same three columns. Their rows are appended AFTER the FAO/IIA rows,
so the row index that ``prepare_batches.py`` uses as the note id is unchanged
for every FAO/IIA note. For Mitchell, ``commodity`` is the workbook stem
(``page51-100``, the layer-B ``source_detail`` without ``.xlsx``) and
``page_number`` / ``table_number`` are workbook-local, the same numbering as
layer B's ``indicator`` (``page_<n>_table_<m>``) in that workbook. Rows that
only say "See p. N for footnotes" (a pointer to a book page whose notes were
not extracted) or are blank carry no note and are counted, not emitted.

Usage:
    python3 consolidate_footnotes.py [INPUT_DIR] [OUTPUT_DIR] [MITCHELL_DIR]

Defaults:
    INPUT_DIR    = ~/Nextcloud/WHEP_ERC 2025/Sources/datasets/textracted_footnotes
    OUTPUT_DIR   = ~/Nextcloud/whep/footnote_territory
    MITCHELL_DIR = ~/Nextcloud/WHEP_ERC 2025/Sources/data_raw/sources_original/mitchell
                   (pass "-" to skip it)
"""

import os
import re
import sys
import csv
import glob
import tempfile

import openpyxl

DEFAULT_IN = os.path.expanduser(
    os.environ.get(
        "WHEP_FOOTNOTES_IN",
        "~/Nextcloud/WHEP_ERC 2025/Sources/datasets/textracted_footnotes",
    )
)
DEFAULT_OUT = os.path.expanduser(
    os.environ.get("WHEP_FOOTNOTES_OUT", "~/Nextcloud/whep/footnote_territory")
)
DEFAULT_MITCHELL = os.path.expanduser(
    os.environ.get(
        "WHEP_MITCHELL_DIR",
        "~/Nextcloud/WHEP_ERC 2025/Sources/data_raw/sources_original/mitchell",
    )
)
# A Mitchell footer row that only points to the book page holding the notes.
POINTER = re.compile(r"^\s*see p\.?\s*\d+\s*for footnotes\.?\s*$", re.I)

TOPICS = ["population", "livestock", "land_use", "land_uses", "land",
          "crops", "trade", "inputs"]
_TOPIC_PATTERNS = [
    (t, re.compile(rf"(?<![a-z]){re.escape(t)}(?![a-z])")) for t in TOPICS
]
_YEAR_RE = r"(?:1[89]\d{2}|20\d{2})"
_YEAR_PAGES_RE = re.compile(rf"_{_YEAR_RE}_(\d+)_(\d+)_(.*)")
_PAGES_RE = re.compile(r"_(\d+)_(\d+)_(.*)")
_ONLY_YEAR_RE = re.compile(rf"^{_YEAR_RE}$")

# High-value, directly-actionable territorial language (EN + FR).
BOUNDARY = re.compile(
    r"(pre-?war|post-?war|present boundar|former boundar|present-day|"
    r"avant-guerre|apr[eè]s-guerre|fronti[eè]res actuelles|"
    r"territoire d|new boundar|nouvelles fronti)", re.I)
NAMED = re.compile(
    r"(included? (under|in|with)|compris (dans|avec)|non compris l|"
    r"excluding |exclud.{0,20}(the )?[A-Z])", re.I)


def _is_temp_xlsx(path):
    base = os.path.basename(path)
    return base.startswith("~$") or base.startswith(".")


def parse_meta(path, base):
    rel = os.path.relpath(path, base)
    parts = rel.split(os.sep)
    top = parts[0]
    top_lower = top.lower()
    source = (
        "fao" if top_lower.startswith("fao")
        else ("iia" if top_lower.startswith("iia") else top)
    )
    ym = re.search(r"_(\d{4})(?!\d)", rel)
    year = ym.group(1) if ym else ""
    rel_lower = rel.lower()
    topic = next((t for t, pat in _TOPIC_PATTERNS if pat.search(rel_lower)), "")
    leaf = os.path.basename(os.path.dirname(path))
    # commodity / page-range live in the leaf dir name, e.g. fao_crops_1961_39_40_barley
    m_yr_pages = _YEAR_PAGES_RE.search(leaf)
    if m_yr_pages:
        page_range = f"{m_yr_pages.group(1)}-{m_yr_pages.group(2)}"
        commodity = m_yr_pages.group(3)
    else:
        m_pages = _PAGES_RE.search(leaf)
        if m_pages and not _ONLY_YEAR_RE.match(m_pages.group(1)):
            page_range = f"{m_pages.group(1)}-{m_pages.group(2)}"
            commodity = m_pages.group(3)
        else:
            page_range = ""
            commodity = leaf
    return source, year, topic, commodity, page_range, leaf, rel


def _sheet_rows(path):
    """Yield (page_number, table_number, text) for each non-header row."""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        for ws in wb.worksheets:
            for r in ws.iter_rows(values_only=True):
                if not r:
                    continue
                d = list(r) + [None] * (3 - len(r))
                if d[2] is not None and str(d[2]).strip().lower() == "footer_text":
                    continue
                yield d[0], d[1], d[2]
    finally:
        wb.close()


def _row(source, year, topic, commodity, page_range, page, table, t, rel):
    return {
        "source": source, "year": year, "topic": topic,
        "commodity": commodity, "page_range": page_range,
        "page_number": page, "table_number": table,
        "footer_text": t,
        "has_boundary_vintage": bool(BOUNDARY.search(t)),
        "has_named_territory": bool(NAMED.search(t)),
        "rel_path": rel,
    }


def _atomic_write_csv(path, cols, rows):
    parent = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(dir=parent, prefix=".footnotes_", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=cols)
            w.writeheader()
            w.writerows(rows)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _atomic_write_parquet(path, cols, rows):
    try:
        import pandas as pd
    except Exception:  # noqa: BLE001
        return
    parent = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(dir=parent, prefix=".footnotes_pq_", suffix=".tmp")
    os.close(fd)
    try:
        pd.DataFrame(rows, columns=cols).to_parquet(tmp, index=False)
        os.replace(tmp, path)
    except Exception:  # noqa: BLE001
        try:
            os.unlink(tmp)
        except OSError:
            pass


def mitchell_rows(mitchell_dir):
    """Footnote rows from Mitchell's ``footers_page*.xlsx`` (issue 689)."""
    files = [
        f for f in sorted(
            glob.glob(os.path.join(mitchell_dir, "**", "footers_*.xlsx"),
                      recursive=True)
        )
        if not _is_temp_xlsx(f)
    ]
    rows, n_pointer, n_blank = [], 0, 0
    for f in files:
        rel = os.path.join("mitchell", os.path.relpath(f, mitchell_dir))
        stem = os.path.basename(os.path.dirname(f))  # e.g. page51-100
        pr = re.search(r"(\d+)-(\d+)", stem) or re.search(
            r"(\d+)-(\d+)", os.path.splitext(os.path.basename(f))[0]
        )
        page_range = f"{pr.group(1)}-{pr.group(2)}" if pr else ""
        try:
            sheet = list(_sheet_rows(f))
        except Exception as e:  # noqa: BLE001 - skip unreadable OCR exports
            print(f"WARN: cannot read {rel}: {e}", file=sys.stderr)
            continue
        for page, table, text in sheet:
            if text is None or not str(text).strip():
                n_blank += 1
                continue
            t = str(text).strip()
            if POINTER.match(t):
                n_pointer += 1
                continue
            rows.append(_row("mitchell", "", "agriculture", stem, page_range,
                             page, table, t, rel))
    return files, rows, n_pointer, n_blank


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    in_dir = os.path.expanduser(args[0]) if len(args) > 0 else DEFAULT_IN
    out_dir = os.path.expanduser(args[1]) if len(args) > 1 else DEFAULT_OUT
    mitchell_dir = (os.path.expanduser(args[2]) if len(args) > 2
                    else DEFAULT_MITCHELL)
    if not os.path.isdir(in_dir):
        print(f"FAIL: input directory not found: {in_dir}", file=sys.stderr)
        return 1
    os.makedirs(out_dir, exist_ok=True)

    files = [
        f for f in sorted(
            glob.glob(os.path.join(in_dir, "**", "*.xlsx"), recursive=True)
        )
        if not _is_temp_xlsx(f)
    ]
    rows = []
    for f in files:
        source, year, topic, commodity, page_range, leaf, rel = parse_meta(f, in_dir)
        try:
            sheet = list(_sheet_rows(f))
        except Exception as e:  # noqa: BLE001 - skip unreadable OCR exports
            print(f"WARN: cannot read {rel}: {e}", file=sys.stderr)
            continue
        for page, table, text in sheet:
            if text is None or not str(text).strip():
                continue
            rows.append(_row(source, year, topic, commodity, page_range,
                             page, table, str(text).strip(), rel))

    # Mitchell goes last so the FAO/IIA row indices (the note ids) stay stable.
    m_files, m_rows, m_pointer, m_blank = [], [], 0, 0
    if mitchell_dir != "-" and os.path.isdir(mitchell_dir):
        m_files, m_rows, m_pointer, m_blank = mitchell_rows(mitchell_dir)
        rows.extend(m_rows)
    elif mitchell_dir != "-":
        print(f"WARN: Mitchell dir not found, skipped: {mitchell_dir}",
              file=sys.stderr)

    out_csv = os.path.join(out_dir, "footnotes_consolidated.csv")
    cols = ["source", "year", "topic", "commodity", "page_range", "page_number",
            "table_number", "footer_text", "has_boundary_vintage",
            "has_named_territory", "rel_path"]
    _atomic_write_csv(out_csv, cols, rows)

    # Optional parquet if pandas+pyarrow are present.
    _atomic_write_parquet(
        os.path.join(out_dir, "footnotes_consolidated.parquet"), cols, rows
    )

    nb = sum(r["has_boundary_vintage"] for r in rows)
    nn = sum(r["has_named_territory"] for r in rows)
    print(f"files: {len(files)}  footnote rows: {len(rows) - len(m_rows)}")
    if m_files:
        print(f"mitchell files: {len(m_files)}  rows: "
              f"{len(m_rows) + m_pointer + m_blank}  notes kept: {len(m_rows)}  "
              f"'See p. N' pointers: {m_pointer}  blank: {m_blank}")
    print(f"boundary-vintage notes: {nb}  named-territory notes: {nn}")
    print(f"wrote: {out_csv}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
