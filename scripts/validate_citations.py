#!/usr/bin/env python3
"""Validate every wiki source citation resolves to a real source and heading.

The wiki is the database's source of truth, and its authority rests on
citations of the form

    [biger-1995 §ghana](../sources/biger-1995.md#ghana)

A citation pointing at a file that does not exist, or an anchor that no heading
produces, is worse than no citation: it looks like evidence and is not. That
risk is highest when pages are documented at scale — by a person or an agent —
so this check is deterministic and gates CI.

Anchors follow the repo's GitHub+Obsidian rule (wiki/README.md): the anchor is
the heading text lowercased with non-alphanumerics collapsed to hyphens, so a
heading `## Key dates` yields `#key-dates`.

Usage:
  python3 scripts/validate_citations.py [--fix-report]
Exit 1 if any citation is unresolvable.
"""
import argparse
import collections
import glob
import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCES = os.path.join(REPO, "wiki/sources")
POLITIES = os.path.join(REPO, "wiki/polities")

FENCE_OPEN_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
CITE = re.compile(r"\]\(\.\./sources/([^)]*)\)")


def _lines_outside_frontmatter_and_fences(text: str, strip_frontmatter: bool = True):
    """Yield markdown lines outside optional YAML frontmatter and fenced code blocks."""
    lines = text.splitlines()
    idx = 0
    if strip_frontmatter and lines and re.match(r"^---[ \t]*$", lines[0]):
        for j in range(1, len(lines)):
            if re.match(r"^---[ \t]*$", lines[j]):
                idx = j + 1
                break
    fence_char = ""
    fence_len = 0
    for line in lines[idx:]:
        if fence_char:
            if re.match(rf"^ {{0,3}}{re.escape(fence_char)}{{{fence_len},}}[ \t]*$", line):
                fence_char = ""
                fence_len = 0
            continue
        m = FENCE_OPEN_RE.match(line)
        if m:
            marker, info = m.group(1), m.group(2)
            if not (marker[0] == "`" and "`" in info):
                fence_char = marker[0]
                fence_len = len(marker)
                continue
        yield line


def anchors_for(path):
    """Anchors a markdown file's headings produce, per the repo's convention."""
    out = set()
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    for line in _lines_outside_frontmatter_and_fences(text, strip_frontmatter=True):
        m = re.match(r"^#{1,6}\s+(.*?)\s*$", line)
        if not m:
            continue
        heading = m.group(1)
        heading = re.sub(r"[`*_\[\]()]", "", heading)       # strip inline markup
        slug = re.sub(r"[^a-z0-9]+", "-", heading.lower()).strip("-")
        if slug:
            out.add(slug)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fix-report", action="store_true",
                    help="group failures by target so they can be fixed in batches")
    args = ap.parse_args(argv)

    # every registered source file (excluding _template.md placeholders) and its anchors
    source_anchors = {}
    for f in sorted(glob.glob(os.path.join(SOURCES, "*.md"))):
        base = os.path.basename(f)
        if base.startswith("_"):
            continue
        source_anchors[base] = anchors_for(f)

    pages = [f for f in sorted(glob.glob(os.path.join(POLITIES, "*.md")))
             if not os.path.basename(f).startswith("_")]   # _template.md holds deliberate placeholders

    if not source_anchors:
        print(f"FAIL: no source files found under {SOURCES}")
        return 1
    if not pages:
        print(f"FAIL: no polity pages found under {POLITIES}")
        return 1

    bad_file, bad_anchor, total = [], [], 0
    for page in pages:
        with open(page, encoding="utf-8") as fh:
            txt = fh.read()
        rel = os.path.relpath(page, REPO)
        for line in _lines_outside_frontmatter_and_fences(txt, strip_frontmatter=True):
            for m in CITE.finditer(line):
                total += 1
                raw_target = m.group(1).strip()
                has_hash = "#" in raw_target
                if has_hash:
                    fname, anchor = raw_target.split("#", 1)
                else:
                    fname, anchor = raw_target, None
                if not fname or not fname.endswith(".md") or fname not in source_anchors:
                    bad_file.append((rel, fname, anchor))
                elif has_hash and (not anchor or anchor not in source_anchors[fname]):
                    bad_anchor.append((rel, fname, anchor or ""))

    print(f"{len(source_anchors)} source files; {total:,} citations across "
          f"{len(pages)} polity pages")
    print(f"\nUNRESOLVABLE SOURCE FILE: {len(bad_file)}")
    for rel, f, a in bad_file[:25]:
        print(f"   FAIL {rel:44s} -> {f}{'#'+a if a is not None else ''}  (no such source)")
    print(f"\nUNRESOLVABLE ANCHOR: {len(bad_anchor)}")
    if args.fix_report:
        by = collections.Counter((f, a) for _, f, a in bad_anchor)
        for (f, a), n in by.most_common(30):
            print(f"   FAIL {f}#{a}  ({n} page(s))")
    else:
        for rel, f, a in bad_anchor[:25]:
            print(f"   FAIL {rel:44s} -> {f}#{a}  (no heading produces this anchor)")

    fail = bool(bad_file or bad_anchor)
    print(f"\n{'FAIL' if fail else 'PASS'}: {len(bad_file)} missing source(s), "
          f"{len(bad_anchor)} missing anchor(s)")
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
