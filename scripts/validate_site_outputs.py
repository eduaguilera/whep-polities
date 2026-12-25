#!/usr/bin/env python3
"""Check that generated site/ outputs stay untracked and build cleanly from the database.

Under standing policy WP-P6, `site/polities.csv`, `site/polities.geojson`, and `site/wiki/`
are NOT committed to git: `.github/workflows/pages.yml` builds them on deploy by running
`bash site/build_wiki.sh` against the committed master GeoPackage, CSV, and wiki. Hand-authored
assets (`site/index.html`, `site/data/catalog.json`, `site/build_wiki.sh`, `site/vendor/`) and
the local-R `site/pre1961/` export remain tracked.

WHAT THIS GATE PREVENTS:
  - Re-committing 17+ MiB of derived `site/` copies into git (WP-P6).
  - A broken or regressed `site/build_wiki.sh` (or a non-polygonal live geometry in the master
    GeoPackage) silently dropping live polities, drawing retired/superseded rows over their
    replacements (issue 146), or shipping stale/missing wiki copies (issue 554, issue 569).
  - Dead polity codes lingering in the tracked `site/pre1961/` export.

THE CONTRACT, verified by building into a scratch directory with `site/build_wiki.sh`:

    0. site/polities.csv, site/polities.geojson, and site/wiki/ are NOT tracked in git
    A. built polities.csv is byte-identical to data/final/polities_database.csv
    B. built polities.geojson holds EXACTLY the live rows carrying polygonal geometry
    C. no feature in built polities.geojson is retired or superseded
    D. built wiki/{README.md,log.md,polities/*.md,sources/*.md} match wiki/ verbatim
    E. tracked site/pre1961/ is non-empty and names no retired/superseded polity

B is an equality, not a subset in either direction, so it catches both dropped live geometries
and unexpected/withdrawn features. Geometry coordinates are deliberately not compared because
`build_wiki.sh` simplifies rings to 80 points, drops parts under 0.1 square degrees, and splits
antimeridian polygons for web display.

Usage:
  python3 scripts/validate_site_outputs.py
"""
from __future__ import annotations

import csv
import json
import os
import re
import subprocess
import tempfile

from _common import DEAD_STATUS as DEAD

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_CSV = os.path.join(REPO, "data/final/polities_database.csv")
GPKG = os.path.join(REPO, "data/final/polities_database.gpkg")
BUILD_SCRIPT = os.path.join(REPO, "site/build_wiki.sh")
SITE_PRE1961 = os.path.join(REPO, "site/pre1961")
GENERATED_SITE_PATHS = (
    "site/polities.csv",
    "site/polities.geojson",
    "site/wiki",
)
REBUILD = "  rebuild: bash site/build_wiki.sh"


def tracked_generated_outputs() -> list[str]:
    """Arm 0: verify generated site outputs are not tracked in git (WP-P6)."""
    top = subprocess.run(
        ["git", "-C", REPO, "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
        check=False,
    )
    if top.returncode != 0 or os.path.realpath(top.stdout.strip()) != os.path.realpath(REPO):
        return []
    ls = subprocess.run(
        ["git", "-C", REPO, "ls-files", "--", *GENERATED_SITE_PATHS],
        capture_output=True,
        text=True,
        check=False,
    )
    if ls.returncode != 0:
        return []
    tracked = [line.strip() for line in ls.stdout.splitlines() if line.strip()]
    print(f"tracked generated site outputs:  {len(tracked)}")
    if not tracked:
        return []
    sample = ", ".join(tracked[:5])
    return [
        f"{len(tracked)} generated site output(s) are tracked in git, e.g. {sample} -- "
        f"under WP-P6 these are built on deploy by .github/workflows/pages.yml via "
        f"`bash site/build_wiki.sh` and must remain untracked (`git rm --cached ...`)"
    ]


def live_with_geometry() -> set[str]:
    """Codes the site is expected to draw: live rows whose GeoPackage geometry is polygonal."""
    import warnings

    warnings.filterwarnings("ignore")
    import geopandas as gpd

    g = gpd.read_file(GPKG)
    g = g[g.geometry.notna() & ~g.geometry.is_empty]
    g = g[~g.wiki_status.astype(str).str.strip().isin(DEAD)]
    return set(g.polity_code)


def dead_codes_in_pre1961() -> list[str]:
    """Arm E: site/pre1961/** is tracked and deployed from gitignored data/compiled/pre1961.

    Verify the deployed set is complete and attributes no pre-1961 data to retired or
    superseded polity codes.
    """
    if not os.path.isdir(SITE_PRE1961):
        return []
    out = []
    for name in ("summary_by_polity.json", "by_item_index.json"):
        if not os.path.exists(os.path.join(SITE_PRE1961, name)):
            out.append(
                f"site/pre1961/{name} is missing while the directory exists. build_wiki.sh "
                f"deletes this directory before copying and ignores copy failures, so an empty "
                f"or partial data/compiled/pre1961 silently empties the deployed set. "
                f"Regenerate it (Rscript pipelines/pre1961-matching/match.R) before rebuilding"
            )
    by_item = os.path.join(SITE_PRE1961, "by_item")
    if not os.path.isdir(by_item):
        out.append(
            "site/pre1961/by_item directory is missing while site/pre1961 exists — the deployed "
            "per-item files were removed without being replaced (same cause as above)"
        )
    elif not [f for f in os.listdir(by_item) if f.endswith(".json")]:
        out.append(
            "site/pre1961/by_item is empty while the directory exists — the deployed per-item "
            "files were removed without being replaced (same cause as above)"
        )

    dead = set()
    with open(DB_CSV, encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            code = (r.get("polity_code") or "").strip()
            if code and (r.get("wiki_status") or "").strip() in DEAD:
                dead.add(code)
    if not dead:
        return out

    dead_pat = re.compile(
        r"(?<![A-Za-z0-9_-])(?:"
        + "|".join(re.escape(c) for c in sorted(dead, key=len, reverse=True))
        + r")(?![A-Za-z0-9_-])"
    )
    found: dict[str, set[str]] = {}
    for root, _dirs, files in os.walk(SITE_PRE1961):
        for name in files:
            path = os.path.join(root, name)
            try:
                with open(path, encoding="utf-8") as fh:
                    text = fh.read()
            except (OSError, UnicodeDecodeError):
                continue
            for m in dead_pat.finditer(text):
                found.setdefault(m.group(0), set()).add(name)

    for code in sorted(found):
        files = found[code]
        out.append(
            f"site/pre1961 attributes data to {code}, which is retired or superseded — "
            f"{len(files)} file(s), e.g. {sorted(files)[0]}. The compiled directory it is "
            f"copied from is gitignored, so regenerate it "
            f"(Rscript pipelines/pre1961-matching/match.R) and rerun site/build_wiki.sh"
        )
    return out


def check_built_site(build_dir: str) -> list[str]:
    """Verify Arms A, B, C, and D on a fresh `site/build_wiki.sh` output directory."""
    problems: list[str] = []
    site_csv = os.path.join(build_dir, "polities.csv")
    site_geojson = os.path.join(build_dir, "polities.geojson")
    site_wiki = os.path.join(build_dir, "wiki")

    # A ------------------------------------------------------------------------------------
    if not os.path.exists(site_csv):
        problems.append("site/polities.csv was not produced by site/build_wiki.sh")
    else:
        with open(DB_CSV, encoding="utf-8") as fh:
            master = fh.read()
        with open(site_csv, encoding="utf-8") as fh:
            shipped = fh.read()
        if master.replace("\r\n", "\n") != shipped.replace("\r\n", "\n"):
            m, s = len(master.splitlines()), len(shipped.splitlines())
            problems.append(
                f"site/polities.csv differs from the master CSV ({s} lines vs {m}) -- it is a "
                f"straight copy, so any difference means site/build_wiki.sh altered or skipped it"
            )

    # B and C -----------------------------------------------------------------------------
    if not os.path.exists(site_geojson):
        problems.append("site/polities.geojson was not produced by site/build_wiki.sh")
    else:
        with open(site_geojson, encoding="utf-8") as fh:
            geo = json.load(fh)
        feats = geo.get("features", [])
        shown, duplicates, withdrawn, missing_code = set(), [], [], 0
        for f in feats:
            props = f.get("properties") or {}
            code = props.get("polity_code")
            if code:
                if code in shown:
                    duplicates.append(code)
                else:
                    shown.add(code)
            else:
                missing_code += 1
            if (props.get("wiki_status") or "").strip() in DEAD:
                withdrawn.append(code)

        expected = live_with_geometry()
        missing = sorted(expected - shown)
        extra = sorted(shown - expected)

        print(f"site/polities.geojson features: {len(feats)}")
        print(f"live polities with geometry:     {len(expected)}")
        print(f"missing from the site:           {len(missing)}")
        print(f"present but not expected:        {len(extra)}")
        print(f"retired/superseded drawn:        {len(withdrawn)}")

        if duplicates:
            dup_unique = sorted(set(duplicates))
            problems.append(
                f"{len(duplicates)} duplicate feature(s) in site/polities.geojson, e.g. "
                f"{', '.join(dup_unique[:5])} -- each live polity may appear only once"
            )
        if missing_code:
            problems.append(
                f"{missing_code} feature(s) in site/polities.geojson have no polity_code"
            )

        if missing:
            problems.append(
                f"{len(missing)} live polities with geometry are not in site/polities.geojson, "
                f"e.g. {', '.join(missing[:5])} -- site/build_wiki.sh dropped live geometries"
            )
        if extra:
            problems.append(
                f"{len(extra)} features are not live polities with geometry, e.g. "
                f"{', '.join(extra[:5])} -- site/build_wiki.sh emitted unexpected features"
            )
        if withdrawn:
            problems.append(
                f"{len(withdrawn)} retired/superseded polities are drawn on the map, e.g. "
                f"{', '.join(sorted(c for c in withdrawn if c)[:5])} -- index.html colours by "
                f"wiki_status but does not filter on it, so each one is rendered over the rows "
                f"that replaced it"
            )

    # D ------------------------------------------------------------------------------------
    top_copies = {
        "README.md": "documents the schema every other page is written against, so a stale copy "
                     "misdescribes all of them at once",
        "log.md": "is the record of what changed and why, so a stale copy attributes the current "
                  "data to the wrong decisions",
    }
    for name, why in top_copies.items():
        src = os.path.join(REPO, "wiki", name)
        dst = os.path.join(site_wiki, name)
        if not os.path.exists(src):
            continue
        if not os.path.exists(dst):
            problems.append(f"site/wiki/{name} is missing from build_wiki.sh output")
            continue
        with open(src, "rb") as fh_a, open(dst, "rb") as fh_b:
            same = fh_a.read() == fh_b.read()
        print(f"site/wiki/{name}: {'matches' if same else 'STALE'}")
        if not same:
            problems.append(f"site/wiki/{name} differs from wiki/{name}. It {why}" + REBUILD)

    for sub in ("polities", "sources"):
        src_dir = os.path.join(REPO, "wiki", sub)
        dst_dir = os.path.join(site_wiki, sub)
        if not os.path.isdir(src_dir):
            continue
        if not os.path.isdir(dst_dir):
            problems.append(f"site/wiki/{sub}/ is missing from build_wiki.sh output")
            continue
        src = {n for n in os.listdir(src_dir) if n.endswith(".md")}
        dst = {n for n in os.listdir(dst_dir) if n.endswith(".md")}
        for n in sorted(src - dst):
            problems.append(f"wiki/{sub}/{n} has no copy in site/wiki/{sub}/")
        for n in sorted(dst - src):
            problems.append(f"site/wiki/{sub}/{n} has no source page in wiki/{sub}/")
        stale = []
        for n in sorted(src & dst):
            with open(os.path.join(src_dir, n), encoding="utf-8") as fh:
                a = fh.read().replace("\r\n", "\n")
            with open(os.path.join(dst_dir, n), encoding="utf-8") as fh:
                b = fh.read().replace("\r\n", "\n")
            if a != b:
                stale.append(n)
        if stale:
            problems.append(
                f"{len(stale)} page(s) in site/wiki/{sub}/ differ from wiki/{sub}/, e.g. "
                f"{', '.join(stale[:5])} -- the copies are `cp`d verbatim, so any difference "
                f"means the published page is not the one in the repository"
            )
        print(
            f"site/wiki/{sub}: {len(src & dst)} copies compared, {len(stale)} stale, "
            f"{len(src - dst)} missing, {len(dst - src)} orphaned"
        )

    return problems


def main() -> int:
    for path in (DB_CSV, GPKG, BUILD_SCRIPT):
        if not os.path.exists(path):
            print(f"FAIL: {os.path.relpath(path, REPO)} missing")
            return 2

    problems: list[str] = []
    problems.extend(tracked_generated_outputs())
    problems.extend(dead_codes_in_pre1961())

    with tempfile.TemporaryDirectory(prefix="whep-site-check-") as build_dir:
        proc = subprocess.run(
            ["bash", BUILD_SCRIPT, build_dir],
            cwd=REPO,
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            detail = (proc.stdout + proc.stderr).strip()
            problems.append(f"site/build_wiki.sh exited {proc.returncode}: {detail}")
        else:
            problems.extend(check_built_site(build_dir))

    if problems:
        print(f"\nFAIL: {len(problems)} problem(s)\n")
        for p in problems:
            print(f"  {p}")
        print(f"\n{REBUILD}")
        return 1

    print("\nPASS: site/ build is clean, untracked, and shows exactly the live polities with geometry")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
