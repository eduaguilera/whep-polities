#!/usr/bin/env python3
"""Prove the gates can fail.

Twenty-four validators guard this database and every one of them passes. That is
the intended state and it is also indistinguishable, from the outside, from
twenty-four validators that cannot fail. A gate whose criteria no real row can
satisfy prints PASS forever and protects nothing.

The distinction is not decidable by reading the code -- I tried, and reasoned
myself into two wrong conclusions in a row. It is decidable by mutation: inject a
defect of exactly the shape a gate claims to catch, and require that gate to
FAIL. That is what this script does.

It matters because the sibling repository has already paid for an assertion that
never executed. A bidirectional baseline there sat twelve fixes out of date while
its test skipped on every run, local and CI, because the file it reads lives on
an unmerged branch. The test was correct and simply not running. Nothing in a
green summary line distinguishes "passed" from "did not execute", so the only
defence is to demand a failure on demand.

Each case below stages a scratch repo whose scripts/ is a copy and whose
data/final/ holds a MUTATED input, then runs one gate against it and requires a
non-zero exit AND that the output names the injected defect. The real data is
never written to.

Fifteen cases, each mutating one input: the GeoPackage for the geometry gates, a CSV
or the alias registry for the contract gates, a WIKI PAGE -- the source of truth every
other artefact derives from -- for build_database, and a BUILDER SCRIPT's own literal
for the reporting-area aggregates. The counts in this paragraph are prose and have gone
stale before — as of 2026-08-13 there are 26 cases against 37 gate scripts, and `main()`
prints both, which is the checkable version. Chosen by what it would cost if the gate were
inert rather than by what is easy to mutate -- case 6 guards the invariant that a
retired polity never receives data, which is not otherwise detectable, because a
retired duplicate carries the same name, iso3 and often a valid geometry as its live
successor. The last two were added after their own gates were, which is the
wrong order -- both were mutation-tested by hand when written, and a hand test
proves the gate worked once on one machine. This file is what makes it a standing
claim.

WHAT MUTATION TESTING ESTABLISHED, beyond that the gates fire:

  The containment check normalises overlap by the SMALLER polygon, so a successor
  bound to a wrong feature strictly inside the right territory scores ~1.0 and
  passes. That looks like a hole, and symmetrising it -- also normalising by the
  larger -- was the obvious fix. Measuring first showed the fix would be a
  mistake: 26 consecutive pairs pass the smaller-normalised metric and fail a
  larger-normalised one, and they are overwhelmingly REAL HISTORY. USA-1848-1867
  -> USA-1867-1959 is the Alaska purchase (3.5M -> 8.9M km2); ISR-1948-1967 ->
  ISR-1967-1979 is the Six-Day War; HUN-1918-1919 -> HUN-1920-1938 is the Treaty
  of Trianon; the remainder is colonial expansion into the hinterland. The
  smaller-normalised metric is invariant to legitimate expansion and contraction,
  which is precisely why it is the right one, and 26 historical facts would have
  been baselined as defects to "close" a hole.

  The hole is closed by a different instrument. validate_family_areas measures
  the same shrink at 222x its family median and names polygon_feature_id as the
  thing to check. Position and magnitude are covered by two gates, each blind to
  what the other sees. Case 3 pins that, so a future change to either cannot
  quietly leave the shrink case uncovered.

  Case 8 nearly passed for the wrong reason twice, which is the argument for this
  script requiring that a gate NAME the defect and not merely exit non-zero. Staged
  without sources.yaml it died with a FileNotFoundError; staged without the wiki it
  would have found nothing to compare. Both exit 1. Only the name check separated
  "detected the mutation" from "crashed before reaching it".

  crosscheck_matchers.py WAS DELIBERATELY NOT COVERED HERE, and the history is worth
  keeping because the stated reason was right and the conclusion was wrong. It compares
  two independent matchers against each other, so producing a disagreement means changing
  what ONE of them computes -- and both read the same applied_aliases.csv, so mutating the
  registry moves both identically and they still agree. An attempt that repointed a
  faostat Kenya alias made the gate pass, which reads as "the gate cannot fail" and was
  not: staged on its own it reported 281 mappings, 276 agreements and the 3 baselined
  differences, so it worked. The mutation was the wrong shape, like the REMOVED_ prefix
  that could not hide a substring. The note then concluded that covering it needed a
  surgical edit to matchlib's resolution logic, "brittle to write".
  Issue 16 made it easy instead of brittle, by changing what the gate asserts rather than
  how it is mutated: the gate now also pins a golden FIXTURE of routing decisions to
  expected polity codes, and a fixture has no second party to move in step with it. The
  last case in this file empties matchlib's DEAD_STATUS -- one token -- and the fixture
  reports ARG-1800-2025 by name. The lesson is that "this gate cannot be mutated" was
  really "this gate compares two things that move together"; giving it one absolute
  assertion was the fix.

  Case 5 exists because its gate shipped with a blind spot. The alias-chain check
  skipped rows with empty year bounds, so it missed "turkey", where an UNRANGED
  alias sits alongside a ranged one and therefore overlaps it at every year. That
  was found by reconciling the gate's count against the consumer's -- 24 against
  25 -- not by mutation, which is a reminder that a self-test proves a gate fires
  on the defect you thought of.

Usage:
  python3 scripts/selftest_gates.py            # all cases
  python3 scripts/selftest_gates.py --case 2   # one case, by number
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
import importlib.util
import json
import math
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GPKG = os.path.join(REPO, "data/final/polities_database.gpkg")
CSV = os.path.join(REPO, "data/final/polities_database.csv")


def fingerprint_real_data() -> str:
    """Snapshot the repository's working-tree state, so a leaking mutation is visible.

    A case that writes a file it did not declare in WRITABLE writes through `stage()`'s
    symlink and straight into the repository. That has happened TWICE here -- once
    renaming a polity, once rewriting an iso3_code -- and both times the only thing that
    caught it was a human reading `git status` afterwards. A comment at the WRITABLE entry
    did not prevent the second, so the harness checks instead of asking.

    Uses `git status --porcelain` rather than hashing a hand-listed set of files, because
    the first version of this did hash a list -- and that list missed `wiki/polities`,
    which the `build_database.py` case declares writable. A guard that covers only the
    files I thought of is the same class of mistake it exists to catch.
    """
    proc = subprocess.run(
        ["git", "-C", REPO, "status", "--porcelain"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return ""  # not a git checkout; the guard simply does not apply
    return proc.stdout


def stage(gate: str, extra: tuple = (), writable: tuple = ()) -> str:
    """A scratch repo holding one gate, its baseline, and a writable data/final."""
    root = tempfile.mkdtemp(prefix="selftest-gates-")
    os.makedirs(os.path.join(root, "scripts"))
    os.makedirs(os.path.join(root, "data/final"))
    common_src = os.path.join(REPO, "scripts", "_common.py")
    if os.path.exists(common_src):
        shutil.copy(common_src, os.path.join(root, "scripts", "_common.py"))
    for name in (gate, *extra):
        # A name with a slash is a repo-relative tool outside scripts/ -- a pipelines/ tool's
        # --check mode -- staged at the same relative path so its own HERE/REPO resolve inside
        # the scratch root.
        if "/" in name:
            dest = os.path.join(root, name)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            src = os.path.join(REPO, name)
        else:
            dest = os.path.join(root, "scripts", name)
            src = os.path.join(REPO, "scripts", name)
        if os.path.exists(src):
            shutil.copy(src, dest)
    baseline = gate.replace(".py", "_baseline.txt")
    src = os.path.join(REPO, "scripts", baseline)
    if os.path.exists(src):
        shutil.copy(src, os.path.join(root, "scripts", baseline))
    # The CSV is only read for wiki_status by the geometry gates, so a symlink is safe
    # there; the GeoPackage is what those mutate, so it is always a real copy. The
    # CSV-level gates below mutate the CSV or the alias map instead, so those cases ask
    # for a real copy via `writable`.
    if "polities_database.csv" in writable:
        shutil.copy(CSV, os.path.join(root, "data/final/polities_database.csv"))
    else:
        os.symlink(CSV, os.path.join(root, "data/final/polities_database.csv"))
    for name in writable:
        if name == "polities_database.csv":
            continue
        # A name containing a slash is repo-relative, for inputs that do not live under
        # data/final -- the alias registry is under pipelines/.
        if "/" in name:
            dest = os.path.join(root, name)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            src = os.path.join(REPO, name)
        else:
            dest = os.path.join(root, "data/final", name)
            src = os.path.join(REPO, "data/final", name)
        if os.path.isdir(src):
            shutil.copytree(src, dest, dirs_exist_ok=True)
        elif os.path.exists(src):
            shutil.copy(src, dest)
    # Any staged pipelines/polity-autoimprove/*.py tool may import extdata.py for
    # canonical LAYER_B / COMMON_NAMES paths; stage it automatically unless already present.
    staged_names = (gate, *extra, *writable)
    if any(
        n.startswith("pipelines/polity-autoimprove/") and n.endswith(".py")
        for n in staged_names
    ):
        ext_dest = os.path.join(root, "pipelines/polity-autoimprove/extdata.py")
        ext_src = os.path.join(REPO, "pipelines/polity-autoimprove/extdata.py")
        if not os.path.exists(ext_dest) and os.path.exists(ext_src):
            os.makedirs(os.path.dirname(ext_dest), exist_ok=True)
            shutil.copy(ext_src, ext_dest)
    return root


def gate_path(root: str, gate: str) -> str:
    """Where a gate lives under `root`: scripts/<gate>, or the repo-relative path it is named by."""
    return os.path.join(root, gate) if "/" in gate else os.path.join(root, "scripts", gate)


# A mutator that needs the gate to see a different ENVIRONMENT (validate_ci_skips.py reads the CI
# skip log from $WHEP_CI_SKIP_LOG) writes {name: value} here; run() applies it to that case only,
# so no case can leak an environment variable into the next.
ENV_OVERRIDES = ".selftest-env.json"


def _gate_env() -> dict:
    """os.environ minus the CI skip log: a gate run BY THIS HARNESS must not append to (or be judged
    by) the log validate.yml's own steps write -- validate_ci_skips.py reads it last."""
    return {k: v for k, v in os.environ.items() if k != "WHEP_CI_SKIP_LOG"}


def run(root: str, gate: str) -> tuple:
    env = _gate_env()
    overrides = os.path.join(root, ENV_OVERRIDES)
    if os.path.exists(overrides):
        with open(overrides, encoding="utf-8") as fh:
            env.update(json.load(fh))
    p = subprocess.run(
        [sys.executable, gate_path(root, gate), *ARGS.get(gate, ())],
        capture_output=True,
        text=True,
        timeout=600,
        env=env,
    )
    return p.returncode, (p.stdout or "") + (p.stderr or "")


_UNMUTATED: dict = {}


def run_unmutated(gate: str) -> tuple:
    """The gate's output on the REAL repository, once per gate: the passing output a case's
    `expect` string must be absent from.

    A case passes when the mutated run exits non-zero AND its output contains `expect`. If `expect`
    is also printed by the gate on clean data -- a polity code the PASS summary lists, a word in a
    header line -- the name check cannot tell "detected the injected defect" from "printed its usual
    report, then died for another reason". The 2026-09-24 audit found 11 such cases; the
    `names ... in the passing output` arm of main() is what keeps it at zero.
    """
    if gate not in _UNMUTATED:
        p = subprocess.run(
            [sys.executable, gate_path(REPO, gate), *ARGS.get(gate, ())],
            capture_output=True,
            text=True,
            timeout=600,
            cwd=REPO,
            env=_gate_env(),
        )
        _UNMUTATED[gate] = (p.returncode, (p.stdout or "") + (p.stderr or ""))
    return _UNMUTATED[gate]


# --- the mutations ------------------------------------------------------------
# Each returns a one-line description of what it did, having written the mutated
# GeoPackage into `root`.


def mutate_pinned_disjoint_overlap(root, gpd, make_valid, affinity):
    """Put West Papua back inside IDN-OTH-1949-1951, which is the defect
    audit_family_shadowing's PINNED_DISJOINT exists to catch.

    THE PROSE BASELINE ALREADY "COVERED" THIS PAIR AND THE GATE STILL PASSED. For a
    day, BASELINE carried the entry `NNG-1949-1963 / IDN-OTH-1949-1951` with the string
    "REAL OVERLAP: 405,513 km2" in it, and every run reported PASS -- because a pair
    named in the baseline is an accepted pair, whatever the prose beside it says. That is
    what this case really tests: not that a number can be recomputed, but that describing
    a defect in a baseline no longer counts as handling it.
    """
    g = gpd.read_file(GPKG)
    i = g.index[g.polity_code == "IDN-OTH-1949-1951"][0]
    nng = g[g.polity_code == "NNG-1949-1963"].iloc[0].geometry
    g.loc[i, "geometry"] = make_valid(g.loc[i, "geometry"].union(nng))
    g.to_file(os.path.join(root, "data/final/polities_database.gpkg"), driver="GPKG")
    return "unioned NNG-1949-1963 back into IDN-OTH-1949-1951, restoring the double claim"


def mutate_shadowing_twin(root, gpd, make_valid, affinity):
    """A same-iso3, time-overlapping, same-type twin far smaller than its family
    peer: the exact conjunction audit_family_shadowing says it looks for."""
    import pandas as pd

    g = gpd.read_file(GPKG)
    base = g[g.polity_code == "FRA-1800-1860"].iloc[0].copy()
    twin = base.copy()
    twin["polity_code"] = "FRA-1820-1860"
    twin["start_year"], twin["end_year"] = 1820, 1860
    twin["geometry"] = base.geometry.centroid.buffer(0.5)
    out = gpd.GeoDataFrame(
        pd.concat([g, gpd.GeoDataFrame([twin], crs=g.crs)], ignore_index=True),
        crs=g.crs,
    )
    out.to_file(os.path.join(root, "data/final/polities_database.gpkg"), driver="GPKG")
    return "added FRA-1820-1860, a small same-type twin overlapping FRA-1800-1860"


def mutate_disjoint_successor(root, gpd, make_valid, affinity):
    """A period moved off its own territory -- the mis-binding of PLAUSIBLE SIZE
    that no area-based check can see, which is the stated reason the containment
    gate exists."""
    g = gpd.read_file(GPKG)
    i = g.index[g.polity_code == "FRA-1871-1919"][0]
    g.loc[i, "geometry"] = affinity.translate(
        g.loc[i, "geometry"], xoff=-150.0, yoff=-20.0
    )
    g.to_file(os.path.join(root, "data/final/polities_database.gpkg"), driver="GPKG")
    return "translated FRA-1871-1919 into the Pacific, disjoint from its neighbours"


def mutate_shrunk_successor(root, gpd, make_valid, affinity):
    """A period bound to a much smaller feature INSIDE the right territory. The
    containment gate cannot see this by construction; the area gate must."""
    g = gpd.read_file(GPKG)
    src = g.loc[g.polity_code == "FRA-1800-1860", "geometry"].iloc[0]
    i = g.index[g.polity_code == "FRA-1871-1919"][0]
    g.loc[i, "geometry"] = src.centroid.buffer(0.3)
    g.to_file(os.path.join(root, "data/final/polities_database.gpkg"), driver="GPKG")
    return "shrank FRA-1871-1919 to a disc inside FRA-1800-1860"


def mutate_collapsed_planar_border(root, gpd, make_valid, affinity):
    """Re-simplify the USA polygon at 0.01 degrees, which is how the defect was MADE.

    Not a synthetic mutation: this is the exact operation `build_database.py` used to
    perform last, and it is what turned CShapes' 124-vertex 49th-parallel border into a
    single 27.6-degree chord. Douglas-Peucker measures deviation from the chord in PLANAR
    degrees, so every vertex sitting on the parallel is the first thing it deletes -- and
    under s2 the surviving chord renders as a great circle reaching latitude 49.83, 92 km
    into Canada, booking 12.33 Mha of Canadian prairie to the United States.

    This case is the reason the gate exists rather than a nice-to-have, because the defect
    is invisible to every other gate here BY CONSTRUCTION. Planar area is unchanged to the
    bit, so the area gates cannot move; USA + CAN still sums to exactly 1.0000 in every
    cell, so nothing conservation-based can object. A gate that only fires on
    non-conservation would pass this mutation, which is precisely what the real database
    did for as long as it shipped."""
    from shapely import simplify

    g = gpd.read_file(GPKG)
    i = g.index[g.polity_code == "USA-1959-2025"][0]
    g.loc[i, "geometry"] = simplify(g.loc[i, "geometry"], 0.01, preserve_topology=True)
    g.to_file(os.path.join(root, "data/final/polities_database.gpkg"), driver="GPKG")
    return (
        "re-ran SimplifyPreserveTopology(0.01) on USA-1959-2025, collapsing its "
        "49th-parallel border back to a single chord"
    )


def mutate_spelled_out_subunit_code(root, gpd, make_valid, affinity):
    """Give Mendoza back the spelled-out code a source panel's unit id once minted for it.
    The rename of 2026-10-02 retired ARG-MENDOZA-1853-2025 for ARG-M-1853-2025, so this row
    is both a non-standard subunit part AND a retired code reused -- the two things
    validate_subunit_codes.py exists to refuse."""
    path = os.path.join(root, "data/final/polities_database.csv")
    with open(path, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = rows[0].keys()
    hit = 0
    for r in rows:
        if r["polity_code"] == "ARG-M-1853-2025":
            r["polity_code"] = "ARG-MENDOZA-1853-2025"
            hit += 1
    assert hit == 1, f"expected one ARG-M-1853-2025 row, found {hit}"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(fields))
        w.writeheader()
        w.writerows(rows)
    return "recoded ARG-M-1853-2025 back to the retired ARG-MENDOZA-1853-2025"


def mutate_code_year_disagreement(root, gpd, make_valid, affinity):
    """Make one polity's start_year disagree with the years in its own code. A consumer
    reading the span off the identifier then gets a different answer from one reading the
    columns, which is how two aliases came to resolve 1962-1964 to a polity its columns
    say had ended."""
    path = os.path.join(root, "data/final/polities_database.csv")
    with open(path, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = rows[0].keys()
    hit = 0
    for r in rows:
        if r["polity_code"] == "FRA-1800-1860":
            r["start_year"] = "1799"
            hit += 1
    assert hit == 1, f"expected one FRA-1800-1860 row, found {hit}"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(fields))
        w.writeheader()
        w.writerows(rows)
    return "set FRA-1800-1860's start_year to 1799, contradicting its own code"


def mutate_cross_family_overlap(root, gpd, make_valid, affinity):
    """Re-create issue 82's Morocco defect: two LIVE polities in DIFFERENT families
    claiming Moroccan territory for the same years.

    The original was MOR-1956-1958 against MAR-1911-1958, retired by PR 83. This injects
    the same shape from the other end -- MAR-1911-1958 backdated to 1900, so it collides
    with MOR-1800-1904, whose family the successor map names as the previous holder of
    MAR's territory. Backdating rather than adding a row keeps the mutation inside the one
    file the case rewrites.

    The point of the case is that the SAME-family half of this gate provably cannot fire
    instead: MAR-* and MOR-* are different prefixes, which is exactly why the issue said
    no gate catches it.
    """
    path = os.path.join(root, "data/final/polities_database.csv")
    with open(path, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = rows[0].keys()
    hit = 0
    for r in rows:
        if r["polity_code"] == "MAR-1911-1956":
            r["start_year"] = "1900"
            hit += 1
    assert hit == 1, f"expected one MAR-1911-1956 row, found {hit}"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(fields))
        w.writeheader()
        w.writerows(rows)
    return (
        "backdated MAR-1911-1956 to 1900 so it claims Moroccan territory that "
        "MOR-1800-1904, a different family, already claims"
    )


def mutate_new_iso_code(root, gpd, make_valid, affinity):
    """Give a polity an iso3_code the baseline has never seen. A consumer joins on that
    vocabulary, so a new value silently changes which rows an ISO-keyed join matches --
    and if the value is a local invention rather than a real ISO code, it matches nothing
    at all, which is how four dissolved federations came to be unable to reach WHEP's
    LUH2 land series. Injected as a plausible-looking three-letter code rather than
    obvious junk, since the gate must catch the plausible case."""
    path = os.path.join(root, "data/final/polities_database.csv")
    with open(path, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = rows[0].keys()
    victim = next((r for r in rows if (r.get("iso3_code") or "").strip()), None)
    assert victim is not None, "no row carrying an iso3_code"
    victim["iso3_code"] = "ZZQ"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(fields))
        w.writeheader()
        w.writerows(rows)
    return "ZZQ"


def mutate_dissolved_iso_blanked(root, gpd, make_valid, affinity):
    """Blank the iso3_code of a dissolved state that carries its own ISO 3166-3 code.

    This is the exact defect issue 55 was filed for: the USSR's three rows carried nothing,
    so they belonged to no ISO family and a consumer holding `SUN` -- which WHEP's own
    `regions_full` and `polity_area_crosswalk` both reference -- resolved to nothing while
    the polity plainly existed. Blanking is chosen over corrupting the value because a blank
    is the version that hides: it looks like "this entity has no code" rather than an error,
    which is precisely how it survived long enough to reach a consumer.

    Yugoslavia is the victim rather than the USSR so the case does not merely re-test the row
    that motivated the gate.
    """
    path = os.path.join(root, "data/final/polities_database.csv")
    with open(path, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = rows[0].keys()
    victim = next((r for r in rows if r["polity_code"] == "F248-1947-1991"), None)
    assert victim is not None, "F248-1947-1991 (Yugoslavia) not in the database"
    assert (victim.get("iso3_code") or "").strip() == "YUG", "victim no longer carries YUG"
    victim["iso3_code"] = ""
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(fields))
        w.writeheader()
        w.writerows(rows)
    return "F248-1947-1991"


def mutate_name_collision(root, gpd, make_valid, affinity):
    """Rename a live polity to a name a DIFFERENT live polity already holds over the same
    years. WHEP's resolve_polity_label() then cannot pick between them and returns NA for
    that label — indistinguishable, on the consumer's side, from a label nobody has
    mapped. Denmark is renamed to Norway here because both are live across the same span,
    which is exactly the condition the gate looks for."""
    path = os.path.join(root, "data/final/polities_database.csv")
    with open(path, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = rows[0].keys()
    victim = next(
        (r for r in rows if r["polity_code"].startswith("DNK-")
         and (r.get("wiki_status") or "") != "retired"),
        None,
    )
    assert victim is not None, "no live DNK row to rename"
    target = next(
        (r for r in rows if r["polity_code"].startswith("NOR-")
         and (r.get("wiki_status") or "") != "retired"
         and int(r["start_year"]) < int(victim["end_year"])
         and int(victim["start_year"]) < int(r["end_year"])),
        None,
    )
    assert target is not None, "no live NOR row overlapping the DNK row"
    victim["polity_name"] = target["polity_name"]
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(fields))
        w.writeheader()
        w.writerows(rows)
    return (
        f"renamed {victim['polity_code']} to {target['polity_name']!r}, which "
        f"{target['polity_code']} already holds over the same years"
    )


def mutate_touching_alias_chain(root, gpd, make_valid, affinity):
    """Extend one alias's year_end so it collides with the next row in its chain. The
    boundary year then resolves by whichever row the matcher reaches first."""
    path = os.path.join(root, "data/final/label_alias_map.csv")
    with open(path, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = rows[0].keys()
    # A chain the baseline does not already contain, so the mutation is what fails.
    target = None
    for r in rows:
        if r.get("source_label") == "Kenya" and r.get("year_end"):
            target = r
            break
    assert target is not None, "no Kenya alias to mutate"
    target["year_end"] = str(int(target["year_end"]) + 40)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(fields))
        w.writeheader()
        w.writerows(rows)
    return "extended a Kenya alias's year_end by 40 years into the next row's range"


def mutate_alias_past_the_ceiling(root, gpd, make_valid, affinity):
    """Push the "Andorra" alias's year_end one year past the 2025 ceiling.

    This exists because of what issue 79 changed. validate_alias_year_coverage now SKIPS an
    alias whose target's exclusive end_year is 2025, since a live polity has no real last
    year for the alias to overclaim -- 67 of the 201 rows it was flagging were that and
    nothing else. The risk of an exclusion is that it swallows the real thing too, so the
    skip is conditioned on `year_end <= CEILING` and this case is the proof: AND-1800-2025
    is exactly such a ceiling polity, and an alias reaching 2026 against it claims a year
    that is past coverage on any reading. If the guard were dropped the gate would go quiet
    on it, and no other gate compares an alias's year_end against its target's span."""
    path = os.path.join(root, "data/final/label_alias_map.csv")
    with open(path, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = rows[0].keys()
    target = None
    for r in rows:
        if r.get("source_label") == "Andorra" and r.get("polity_code") == "AND-1800-2025":
            target = r
            break
    assert target is not None, "no Andorra alias on AND-1800-2025 to mutate"
    target["year_end"] = "2026"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(fields))
        w.writeheader()
        w.writerows(rows)
    return "set the Andorra alias's year_end to 2026, one year past the ceiling"


def mutate_alias_to_dead_polity(root, gpd, make_valid, affinity):
    """Point one alias at a RETIRED polity. This is the invariant the whole dead_status
    mechanism exists for: a retired row must never receive data, and it is not otherwise
    distinguishable -- retired duplicates carry the same name, iso3 and often a valid
    geometry as their live successor. If this gate were inert, data would route to a
    withdrawn row and nothing downstream would object."""
    polities = os.path.join(root, "data/final/polities_database.csv")
    with open(polities, encoding="utf-8") as fh:
        dead = [
            r["polity_code"]
            for r in csv.DictReader(fh)
            if (r.get("wiki_status") or "") in ("retired", "superseded")
        ]
    assert dead, "no dead polity to aim an alias at"
    target = sorted(dead)[0]

    path = os.path.join(root, "pipelines/polity-autoimprove/state/applied_aliases.csv")
    with open(path, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0].keys())
    rows[0]["polity_code"] = target
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return f"aimed the first alias at {target}, which is retired or superseded"


def mutate_polity_without_regenerating_manifest(root, gpd, make_valid, affinity):
    """Change a polity's identity in the CSV and leave the manifest as it was. The
    manifest's `identity_sha256` is what a consumer compares against its embedded copy to
    detect drift in one step -- so if `--check` were inert, a stale contract would ship
    while claiming to be current, and every consumer's drift detection would be reading a
    hash of the wrong thing."""
    path = os.path.join(root, "data/final/polities_database.csv")
    with open(path, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0].keys())
    hit = 0
    for r in rows:
        if r["polity_code"] == "FRA-1919-2025":
            r["polity_name"] = "France (mutated)"
            hit += 1
    assert hit == 1, f"expected one FRA-1919-2025 row, found {hit}"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return "renamed FRA-1919-2025 in the CSV without regenerating the manifest"


def mutate_wiki_without_rebuilding(root, gpd, make_valid, affinity):
    """Edit a wiki page's frontmatter and leave the derived CSV alone. The wiki is the
    SOURCE OF TRUTH here and every other artefact is derived from it, so this gate is the
    only thing standing between an edit and a database that silently disagrees with it.
    Its documented first catch was exactly this: a wiki edit that never propagated."""
    page = os.path.join(root, "wiki/polities/fra-1919-2025.md")
    assert os.path.exists(page), f"missing wiki page: {page}"
    with open(page, encoding="utf-8") as fh:
        text = fh.read()
    marker = "\ncow: "
    assert marker in text, "no cow field to edit in the France page"
    head, rest = text.split(marker, 1)
    _old, tail = rest.split("\n", 1)
    with open(page, "w", encoding="utf-8") as fh:
        fh.write(head + marker + "999" + "\n" + tail)
    return "set the France page's cow code to 999 without rebuilding the CSV"


def write_gpkg(gdf, root):
    """Write a mutated GeoDataFrame over the staged GeoPackage, replacing it.

    USE THIS RATHER THAN gdf.to_file(...) WHENEVER THE GEOPACKAGE IS IN THIS GATE'S `WRITABLE`.
    `to_file` on a path that ALREADY EXISTS appends a new layer named after the file stem instead
    of overwriting the existing one, and `read_file` returns the FIRST layer -- so the mutation is
    written, reported, and completely invisible to the gate:

        layers after to_file over existing:  ['polities', 'polities_database']
        value re-read from dest:             the ORIGINAL, unmutated

    Measured on 2026-08-10 while adding the check-A2 case. The existing gpkg-mutating cases escape
    this only because their gates do not list the GeoPackage in WRITABLE, so stage() never creates
    it and their write lands on a fresh path. Any future case that stages it would silently pass --
    which is the one failure mode this harness exists to prevent, occurring inside the harness.
    """
    dest = os.path.join(root, "data/final/polities_database.gpkg")
    if os.path.exists(dest):
        os.unlink(dest)
    gdf.to_file(dest, driver="GPKG", layer="polities")


def mutate_unmapped_area_that_has_a_polity(root, gpd, make_valid, affinity):
    """List an area as having no polity family when its polity exists.

    THIS IS THE DEFECT THAT ACTUALLY HAPPENED, reproduced. Sixteen territories got
    polities in PRs 190, 201 and 210 and every one stayed on this list, so the FAOSTAT
    map -- generated from a registry that reads it -- never gained a row and all sixteen
    still resolved to ROW-1850-2025. A consuming session found it, not this repo.

    Mayotte is used because its polity is unambiguous and its area code appears in the
    published map, so both of the gate's signals fire on one edit.
    """
    import csv

    path = os.path.join(root, "pipelines/faostat-era-matching/state/registry_unmapped.csv")
    with open(path, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0].keys())
    rows.append({
        "area_code": "270", "source_label": "Mayotte", "iso3": "MYT",
        "note": "registry area with no polity family (non-country/aggregate)",
    })
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return "listed area 270 Mayotte as having no polity, while MYT-1800-2025 exists"


def mutate_data_receiving_polity_without_geometry(root, gpd, make_valid, affinity):
    """Strip the geometry from a polity that receives data, leaving the row in place.

    This is issue 155's defect exactly, and it is invisible to every other gate here by
    construction. `validate_polygons` check C fails a row that DECLARES a polygon and has
    none; this mutation leaves `polygon_status`/`polygon_source` untouched in the CSV, so C
    sees a declaration and — reading only the GeoPackage rows that HAVE geometry — simply
    stops considering it. The completeness harness meanwhile still counts its 195 layer-B
    rows as matched, because they are.

    TAS-1825-1901 is used deliberately: it is the largest of the bindings the PR that added
    this gate attached, so the mutation restores the precise state the gate was written to
    forbid rather than inventing a synthetic one.
    """
    g = gpd.read_file(GPKG)
    i = g.index[g.polity_code == "TAS-1825-1901"][0]
    g.loc[i, "geometry"] = None
    write_gpkg(g, root)
    return "dropped TAS-1825-1901's geometry while it still receives 195 layer-B rows"


def mutate_map_year_end_past_coverage(root, gpd, make_valid, affinity):
    """Raise a FAOSTAT map row's inclusive year_end past its polity's exclusive coverage.

    This is the convention collision of issue 131 as it appears IN DATA: end_year is
    exclusive here, the map's year_end is inclusive, so a consistent row has
    `end_year == year_end + 1`. A row at 0 claims a reporting year the polity does not
    cover, and a consumer joining on year containment either drops it or resolves it to
    an entity that had already dissolved.

    The row is chosen for having a CLOSED period -- an open-ended polity sits at the 2025
    ceiling, where year_end == end_year is the ceiling showing through rather than an
    overshoot, and 13 registry rows sat there harmlessly before match.R was fixed.
    """
    import csv

    db = os.path.join(root, "data/final/polities_database.csv")
    with open(db, encoding="utf-8") as fh:
        spans = {r["polity_code"]: r for r in csv.DictReader(fh)}
    path = os.path.join(root, "data/final/faostat_area_polity_map.csv")
    with open(path, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0].keys())
    hit = None
    for r in rows:
        p = spans.get(r.get("polity_code", ""))
        if not p:
            continue
        try:
            end_year, year_end = int(p["end_year"]), int(r["year_end"])
        except (TypeError, ValueError, KeyError):
            continue
        if end_year < 2025 and end_year - year_end == 1:      # currently consistent
            r["year_end"] = str(end_year)                      # now one past coverage
            hit = (r["area_code"], r["polity_code"])
            break
    assert hit, "no consistent closed-period row to push over"
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return f"pushed area {hit[0]} -> {hit[1]}'s year_end one past the polity's coverage"


def mutate_map_handover_year_claimed_by_nobody(root, gpd, make_valid, affinity):
    """Clip an outgoing map row a year short, so the handover year has NO answer.

    The convention decided for issue 74 is that a transfer year belongs to the INCOMING
    polity, which makes an outgoing row consistent exactly when its inclusive `year_end`
    is its polity's exclusive `end_year - 1` and its successor starts the year after.

    Pulling year_end DOWN by one breaks that in the direction the other two arms are blind
    to. It is not an ambiguity -- one fewer polity claims the year, not one more -- and it
    is not `year_end past coverage`, which only looks at year_end too HIGH. The year simply
    stops resolving: FAOSTAT data for it lands on no polity at all.
    """
    import csv
    from collections import defaultdict

    path = os.path.join(root, "data/final/faostat_area_polity_map.csv")
    with open(path, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0].keys())
    by_area = defaultdict(list)
    for r in rows:
        by_area[r["area_code"]].append(r)
    hit = None
    for area, group in sorted(by_area.items()):
        if len(group) < 2:
            continue
        group.sort(key=lambda r: int(r["year_start"]))
        outgoing = group[0]
        year = int(outgoing["year_end"])
        outgoing["year_end"] = str(year - 1)
        hit = (area, outgoing["polity_code"], year)
        break
    assert hit, "no multi-row area to clip a handover in"
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (
        f"clipped area {hit[0]} -> {hit[1]} to end {hit[2] - 1}, leaving {hit[2]} claimed "
        f"by neither it nor its successor"
    )


def mutate_observed_area_backdated_before_the_reporting_era(root, gpd, make_valid, affinity):
    """Widen an OBSERVED FAOSTAT area's span back past 1961, which is issue 200's option (a).

    The map states the reporting era only, and FAOSTAT reports from 1961. Backdating a row that
    carries observed data makes the file assert which polity an area was in years the source never
    reported — the assertion the consumer was making for itself with 262 ISO3-prefix rows, arriving
    upstream instead and therefore no longer visible as a guess.

    The row is chosen for having a polity that ALREADY covered the earlier year, so the mutation
    trips arm A alone: a backdate past the polity's own `start_year` would also trip arm C, and a
    case that fires two arms cannot show which one is alive. `max(start_year, 1850)` is the same
    floor the legitimate `registry`/no-data rows use, so the mutated row is exactly what a widened
    observed span would look like.
    """
    import csv

    db = os.path.join(root, "data/final/polities_database.csv")
    with open(db, encoding="utf-8") as fh:
        spans = {r["polity_code"]: r for r in csv.DictReader(fh)}
    path = os.path.join(root, "data/final/faostat_area_polity_map.csv")
    with open(path, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0].keys())
    hit = None
    for r in rows:
        p = spans.get(r.get("polity_code", ""))
        if not p:
            continue
        try:
            obs = int(float(r["rows_observed"] or 0))
            start = int(float(p["start_year"]))
            year_start = int(float(r["year_start"]))
        except (TypeError, ValueError, KeyError):
            continue
        if obs > 0 and year_start == 1961 and start < 1961:
            r["year_start"] = str(max(start, 1850))
            hit = (r["area_code"], r["polity_code"], r["year_start"], obs)
            break
    assert hit, "no observed row starting at 1961 whose polity predates it"
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (
        f"backdated area {hit[0]} -> {hit[1]} to {hit[2]}, so {hit[3]} observed rows now claim a "
        f"territorial identity for years FAOSTAT does not report"
    )


def mutate_declared_areas_switch_to_geodesic(root, gpd, make_valid, affinity):
    """Recompute every declared area on the OTHER convention, the way a maintainer plausibly would.

    Two area conventions coexist here (issue 569): planar `.area` in ESRI:54034, which ~20 scripts and
    every published ratio use, and s2/geodesic in `repair_s2_polygons.py`. Both are spherical; they
    disagree monotonically with latitude because one joins vertices with straight lines in the plane
    and the other with great circles.

    Nothing about a switch looks wrong. Each individual figure stays plausible -- the gap is 0.4% in
    the median and never more than 0.8% -- so check A's 25% tolerance, the self-referential arm, and
    every stated-area verdict all stay exactly where they were. What changes is that hundreds of
    published `polygon_area_km2` and `ratio_polygon_over_stated` values silently move onto a different
    definition of "the polygon's area". Only a check that measures BOTH can see it.

    Rewrites the geopackage, which is where the gate reads BOTH the declared area and the geometry.
    That mattered: the gate's first version read declared areas from the CSV and this case passed
    against it, which is how the split was found.
    """
    import sys as _sys
    _sys.path.insert(0, os.path.join(root, "scripts"))
    from repair_s2_polygons import geodesic_area_km2

    g = gpd.read_file(GPKG)
    live = g[g.geometry.notna() & ~g.geometry.is_empty]
    n = 0
    for idx, r in live.iterrows():
        try:
            dec = float(r["polygon_area_km2"])
        except (TypeError, ValueError):
            continue
        if dec <= 0:
            continue
        try:
            geo = float(geodesic_area_km2(r.geometry))
        except Exception:
            continue
        if geo > 0:
            # STRING, not float: the column's dtype is str, and newer pandas raises on a numeric
            # assignment while older pandas accepts it -- the trap a neighbouring mutator records.
            g.loc[g.polity_code == r["polity_code"], "polygon_area_km2"] = str(round(geo, 1))
            n += 1
    assert n > 50, f"only {n} declared areas rewritten -- too few to move the median"
    write_gpkg(g, root)
    return (f"recomputed {n} declared areas on the geodesic convention instead of the projected one, "
            f"which moves no figure by more than 0.8% and changes what they all mean")


def mutate_subfloor_assigned_area_diverges(root, gpd, make_valid, affinity):
    """Claim `assigned` on a tiny polygon whose own independent `stated_area_km2` contradicts it.

    Below check A's 200 km2 floor nothing compares a stated area against its geometry.
    Flips only the STATUS of a row that already diverges far past tolerance and honestly says so.
    `estimate` is the correct label for a polygon that is not exactly the territory; `assigned` claims
    it IS. Written against the GEOPACKAGE, which is where validate_polygons reads both `stated_area_km2`
    and `polygon_status`.
    """
    g = gpd.read_file(GPKG)
    live = g[g.geometry.notna() & ~g.geometry.is_empty].copy()
    live["km2"] = live.to_crs("ESRI:54034").geometry.area / 1e6
    hit = None
    for r in live.itertuples():
        try:
            dec = float(r.stated_area_km2)
        except (TypeError, ValueError):
            continue
        # both sides under the floor, so check A cannot see it; and far enough out that the
        # divergence is a contradiction rather than projection noise
        if 0 < dec < 200 and r.km2 < 200 and abs(r.km2 / dec - 1) > 0.25 \
                and str(r.polygon_status) != "assigned":
            hit, dev = r.polity_code, abs(r.km2 / dec - 1)
            break
    assert hit, "no sub-floor row diverging >25% with a non-assigned status"
    g.loc[g.polity_code == hit, "polygon_status"] = "assigned"
    write_gpkg(g, root)
    return (f"flipped {hit} to polygon_status=assigned while its stated area and its polygon "
            f"disagree by {dev*100:.0f}%, in the size band where check A never compares them")


def mutate_area_read_off_its_own_polygon(root, gpd, make_valid, affinity):
    """Rewrite an independent `stated_area_km2` to exactly what its own polygon measures, which is
    the tautology check A2c catches.

    THIS MUTATION MAKES CHECK A PASS, and that is the point. The row it targets is chosen for
    having a genuine divergence: overwriting `stated_area_km2` with the polygon's geodesic area
    silences check A's disagreement while triggering A2c.
    """
    g = gpd.read_file(GPKG)
    live = g[g.geometry.notna() & ~g.geometry.is_empty].copy()
    hit = None
    for r in live.itertuples():
        try:
            dec = float(r.stated_area_km2)
            poly_km2 = float(r.polygon_area_km2)
        except (TypeError, ValueError):
            continue
        if dec > 0 and poly_km2 >= 1000 and abs(poly_km2 / dec - 1) > 0.05:
            hit, newval = r.polity_code, r.polygon_area_km2
            break
    assert hit, "no row over 1000 km2 with a >5% stated-area divergence to overwrite"
    g.loc[g.polity_code == hit, "stated_area_km2"] = str(newval)
    write_gpkg(g, root)
    return f"rewrote {hit}'s stated_area_km2 to {newval}, exactly what its polygon measures"


def mutate_declared_area_loses_its_provenance(root, gpd, make_valid, affinity):
    """Blank `polygon_area_source` on a polygonal row carrying `polygon_area_km2` (issue 600).

    Every polygonal row must carry `polygon_area_source = 'geodesic_wgs84'`. Written to the
    GeoPackage, which is where validate_polygons reads it.
    """
    g = gpd.read_file(GPKG)
    hit = g.index[(g.polygon_area_source == "geodesic_wgs84")
                  & g.geometry.notna() & ~g.geometry.is_empty][0]
    code = g.loc[hit, "polity_code"]
    g.loc[hit, "polygon_area_source"] = ""
    write_gpkg(g, root)
    return f"blanked polygon_area_source on {code}, which still carries {g.loc[hit, 'polygon_area_km2']} km2"


def mutate_measured_area_goes_stale(root, gpd, make_valid, affinity):
    """Move a published geodesic `polygon_area_km2` 10% off its polygon (issue 600).

    `polygon_area_km2` must equal the shipped geometry's deterministic WGS84 geodesic area; check A6
    catches any stale or hand-edited value.
    """
    g = gpd.read_file(GPKG)
    live = g[g.geometry.notna() & ~g.geometry.is_empty & (g.polygon_area_source == "geodesic_wgs84")]
    hit = live.index[0]
    new = float(g.loc[hit, "polygon_area_km2"]) * 1.10
    g.loc[hit, "polygon_area_km2"] = f"{new:.2f}"
    write_gpkg(g, root)
    return f"made {g.loc[hit, 'polity_code']}'s polygon_area_km2 10% larger than its polygon"


def mutate_copied_area_relabelled_independent(root, gpd, make_valid, affinity):
    """Copy a row's own polygon geodesic area into `stated_area_km2` (issue 600).

    A2c catches any `stated_area_km2` within 0.1% of its own polygon that has no corroborating
    source figure in source_stated_area_basis.csv.
    """
    import pandas as _pd
    basis = _pd.read_csv(os.path.join(os.path.dirname(GPKG), "source_stated_area_basis.csv"))
    covered = set(basis.polity_code)
    g = gpd.read_file(GPKG)
    ok = g[
        g.geometry.notna() & ~g.geometry.is_empty
        & (g.polygon_area_source == "geodesic_wgs84")
        & g.stated_area_km2.isna()
        & ~g.polity_code.isin(covered)
        & ~g.wiki_status.isin(("retired", "superseded"))
    ]
    assert len(ok) > 0, "no polygonal row without stated_area_km2 or basis figure"
    hit = ok.index[0]
    code = g.loc[hit, "polity_code"]
    g.loc[hit, "stated_area_km2"] = str(g.loc[hit, "polygon_area_km2"])
    write_gpkg(g, root)
    return f"copied {code}'s polygon_area_km2 into stated_area_km2 with no corroborating source"


def mutate_unassigned_row_carries_polygon_area(root, gpd, make_valid, affinity):
    """Put a non-blank `polygon_area_km2` on a geometry-less (`unassigned`) row (issue 600).

    Only polygonal rows may carry `polygon_area_km2` and `polygon_area_source`; geometry-less rows
    must remain blank so downstream consumers never mistake a missing geometry for a measured one.
    """
    g = gpd.read_file(GPKG)
    empty = g[g.geometry.isna() | g.geometry.is_empty]
    assert len(empty) > 0, "no geometry-less row to mutate"
    hit = empty.index[0]
    code = g.loc[hit, "polity_code"]
    g.loc[hit, "polygon_area_km2"] = "12345.00"
    g.loc[hit, "polygon_area_source"] = "geodesic_wgs84"
    write_gpkg(g, root)
    return f"populated polygon_area_km2 on geometry-less row {code}"


def mutate_oversimplified_archipelago(root, gpd, make_valid, affinity):
    """Thin an archipelago's polygon at the build's own default tolerance, which is the
    defect issue 71 describes, reproduced exactly rather than modelled.

    `SimplifyPreserveTopology(0.01)` -- 0.01 degrees, about 1.1 km at the equator -- is
    what `build_database.py` applied unconditionally until the area budget landed on
    2026-08-10. On the Maldives, 791 atolls almost all smaller than that, it deleted 42% of
    the country: 299.68 km2 at source, 172.62 km2 shipped. The page could then declare the
    truth and fail check A on a correct polygon, or declare the rendering and understate
    the country by 42%.

    NO OTHER GATE HERE CAN SEE IT, and that is why the case exists. The loss is planar and
    internally consistent: the polygon stays valid, stays inside its neighbours, stays
    s2-loadable, keeps its binding and its feature year, and overlaps nothing new. Check A
    is the one gate that compares an area to anything, and it cannot fail here for two
    independent reasons -- MDV declares `estimate`, and check A fails only on `assigned`;
    and for the smaller members of the same class (VAT 0.53 km2, TKL 15.7, NRU 22, TUV 42)
    the --min-km2 200 filter exempts the row outright, which is every polity small enough
    for 1.1 km of thinning to matter, by construction. NOT ASSUMED: run against a freshly
    mutated copy, `validate_polygons.py` prints PASS and exits 0 on exactly this mutation.

    The mutation is milder than the original defect (shapely/GEOS `simplify` leaves 245
    km2 where GDAL's left 172) and is left that way deliberately: a case that only fires on
    the worst instance of a class proves less than one that fires on a mild one.
    """
    g = gpd.read_file(GPKG)
    target = "MDV-1800-2025"
    hit = g.polity_code == target
    assert hit.any(), f"{target} absent from the GeoPackage"
    g.loc[hit, "geometry"] = g.loc[hit, "geometry"].simplify(0.01, preserve_topology=True)
    write_gpkg(g, root)
    return (f"thinned {target}'s 791 atolls at the build's default 0.01 degrees, deleting "
            f"a fifth of the country while its source area stays on record")


def mutate_partial_territory_claimed_twice(root, gpd, make_valid, affinity):
    """Shift Nepal's polygon one degree north, so more than half of Nepal falls inside
    China's polygon while every per-row property of both stays fine.

    PARTIAL overlap, deliberately, because that is the half of the doubled-ground problem no
    existing gate reaches. Measured on a freshly mutated copy: the overlap becomes 80,681
    km2, 54.9% of Nepal, and

      validate_shared_polygons  PASSES, exit 0, and does not mention NPL. Signal A compares
                                `(polygon_source, feature_id, feature_year)`, untouched here.
                                Signal B needs intersection-over-union above 0.9999 between
                                two polygons within 1% of each other's SIZE, and China is 65x
                                Nepal, so the pair is discarded before the IOU is computed --
                                which is 0.0086 in any case.
      validate_polygons         PASSES, exit 0, and does not mention NPL. A rigid translation
                                changes the AREA by 0.1% (147,181 -> 147,006 km2), so the
                                declared-vs-measured check has nothing to see.

    A pure offset is also the realistic version of this defect: it is what a wrong datum, a
    wrong vintage of a moving frontier, or a hand-built polygon assembled from the wrong
    reference produces -- ground that is the right SHAPE and the right SIZE in the wrong
    PLACE, overlapping a neighbour that has every right to it.

    NPL is chosen because its real overlaps with IND and CHN are tiny (<6 km2 CShapes
    simplification slivers after the 2026-12-25 CShapes 2.0 rebinding; previously pinned in
    LARGE_SLIVERS), so the mutation converts a sub-threshold border pair into a doubled
    territory (~55% of Nepal inside China) -- which is exactly the transition the share
    threshold exists to detect. A pair that was merely new would prove less about the
    classification.
    """
    g = gpd.read_file(GPKG)
    i = g.index[g.polity_code == "NPL-1816-2025"][0]
    g.loc[i, "geometry"] = make_valid(affinity.translate(g.loc[i, "geometry"], yoff=1.0))
    write_gpkg(g, root)
    return (
        "shifted NPL-1816-2025's polygon 1 degree north, so 54.9% of Nepal sits inside "
        "CHN-1950-2025's polygon while its own area moves by 0.1%"
    )


def mutate_site_readme_copy_drifts(root, gpd, make_valid, affinity):
    """Make site/build_wiki.sh emit a drifted site/wiki/README.md copy.

    `site/build_wiki.sh` copies `wiki/README.md` alongside the two page directories when
    Pages CI builds the site, and `validate_site_outputs.py` runs `build_wiki.sh` into a
    scratch directory to assert that every generated wiki copy matches `wiki/` verbatim.
    This proves arm D catches a drifted top-level `README.md` copy (issue 569).
    """
    path = os.path.join(root, "site/build_wiki.sh")
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    needle = '[ -f "$PROJ_ROOT/wiki/README.md" ] && cp "$PROJ_ROOT/wiki/README.md" "$SITE_DIR/wiki/"'
    assert needle in text, "README copy line missing from site/build_wiki.sh"
    mutated = (
        needle
        + '\nprintf "\\n<!-- selftest: drifted README copy -->\\n" >> "$SITE_DIR/wiki/README.md"'
    )
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text.replace(needle, mutated, 1))
    return ("mutated site/build_wiki.sh so generated site/wiki/README.md appends an extra line "
            "and no longer matches wiki/README.md")


def mutate_site_page_copy_drifts(root, gpd, make_valid, affinity):
    """Make site/build_wiki.sh alter a generated polity page copy so it diverges from wiki/.

    `site/build_wiki.sh` `cp`s `wiki/polities/*.md` into the built `wiki/polities/` tree
    deployed by `pages.yml`. Appending a comment leaves the page parseable and citation-valid,
    so only arm D's verbatim comparison catches the drift (issue 554).
    """
    path = os.path.join(root, "site/build_wiki.sh")
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    needle = 'cp "$WIKI_DIR"/*.md "$SITE_DIR/wiki/polities/" 2>/dev/null || true'
    assert needle in text, "polities copy line missing from site/build_wiki.sh"
    mutated = (
        needle
        + '\nprintf "\\n<!-- selftest: drifted page copy -->\\n" >> "$SITE_DIR/wiki/polities/atg-1800-2025.md"'
    )
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text.replace(needle, mutated, 1))
    return ("mutated site/build_wiki.sh so generated site/wiki/polities/atg-1800-2025.md "
            "no longer matches wiki/polities/atg-1800-2025.md")


def mutate_site_shows_withdrawn(root, gpd, make_valid, affinity):
    """Drop the retired/superseded filter in site/build_wiki.sh, which is how the site
    drew Argentina twice.

    THE DATABASE IS UNTOUCHED HERE, and that is the point. Both the CSV and the
    GeoPackage were correct the whole time this defect shipped -- the master carries
    geometry for dead rows on purpose -- and the defect was in what the site converter
    chose to keep (issue 146).
    """
    path = os.path.join(root, "site/build_wiki.sh")
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    needle = "DEAD = ('retired', 'superseded')"
    assert needle in text, "DEAD filter line missing from site/build_wiki.sh"
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text.replace(needle, "DEAD = ()", 1))
    return "emptied DEAD filter in site/build_wiki.sh so superseded ARG-1800-2025 is drawn"


def mutate_site_tracks_generated_output(root, gpd, make_valid, affinity):
    """Stage a generated site output back into git, violating WP-P6.

    `site/polities.csv`, `site/polities.geojson`, and `site/wiki/` are gitignored and built
    on deploy by `.github/workflows/pages.yml`. `git add -f` bypasses `.gitignore`, so arm 0
    queries `git ls-files` directly.
    """
    subprocess.run(["git", "-C", root, "init", "-q"], check=True)
    dst = os.path.join(root, "site/polities.csv")
    shutil.copy(os.path.join(root, "data/final/polities_database.csv"), dst)
    subprocess.run(["git", "-C", root, "add", "-f", "site/polities.csv"], check=True)
    return "staged generated site/polities.csv into git via `git add -f`"


def mutate_self_replacing_page(root, gpd, make_valid, affinity):
    """A page whose prose says it replaced ITS OWN code, so the retired predecessor
    it superseded is named nowhere.

    All seven reporting-bucket pages carried this at once. It is invisible to every
    other gate BY CONSTRUCTION: the chain gate's broken-link signal only asks whether
    a linked page exists, and a self-link always exists; the frontmatter is correct
    throughout. The claim lives in prose, which is where the REASON for a rename lives
    and which nothing else in this repo reads for meaning.
    """
    page = os.path.join(root, "wiki/polities/rafr-1850-2025.md")
    with open(page, encoding="utf-8") as fh:
        text = fh.read()
    assert "replacing `RAFR-1850-2021`" in text, "fixture page no longer names its predecessor"
    with open(page, "w", encoding="utf-8") as fh:
        fh.write(text.replace("replacing `RAFR-1850-2021`", "replacing `RAFR-1850-2025`", 1))
    return "made rafr-1850-2025.md claim it replaced its own code"


def mutate_title_period_contradiction(root, gpd, make_valid, affinity):
    """Retitle a page so its heading claims a period its row does not cover.

    This is the defect issue #25 reports, in the one shape check 4 cannot see: a title
    can contradict the database while naming NO code at all, so the "asserted code does
    not exist" signal has nothing to catch. `blz-1800-2025` — a superseded 1800-2025
    umbrella — was headed "Belize (to 1886)", the name of the separate BLZ-1800-1886 row,
    and every code on the page resolved.

    France is used rather than one of the fixed pages so the case cannot pass by
    re-detecting a defect a later cleanup removes.
    """
    page = os.path.join(root, "wiki/polities/fra-1919-2025.md")
    with open(page, encoding="utf-8") as fh:
        text = fh.read()
    heading = next((ln for ln in text.split("\n") if ln.startswith("# ")), None)
    assert heading, "no h1 in the France page"
    with open(page, "w", encoding="utf-8") as fh:
        fh.write(text.replace(heading, "# France (to 1940)", 1))
    return "headed fra-1919-2025.md 'France (to 1940)' on a 1919-2025 row"


def mutate_live_link_into_superseded_row(root, gpd, make_valid, affinity):
    """Point a live page's chain at a superseded row, saying nothing about it.

    This is check 4b's defect: FRA-1800-1919 was split into FRA-1800-1871 and FRA-1871-1919,
    its page still exists (so check 4's broken-link test is satisfied), and a reader who follows
    the link lands on a row the database no longer uses. Before 2026-09-24, 57 such lines sat on
    live pages. fra-1919-2025 is used because its real predecessor is the live FRA-1871-1919, so
    the mutation is exactly the stale-chain shape and nothing else.
    """
    page = os.path.join(root, "wiki/polities/fra-1919-2025.md")
    with open(page, encoding="utf-8") as fh:
        text = fh.read()
    marker = "\n## Territorial extent"
    assert marker in text, "no Territorial extent section in the France page"
    line = "\nPredecessor: [fra-1800-1919](fra-1800-1919.md) -- France before Versailles.\n"
    with open(page, "w", encoding="utf-8") as fh:
        fh.write(text.replace(marker, line + marker, 1))
    return "gave fra-1919-2025.md a Predecessor: line linking the superseded fra-1800-1919.md"


def mutate_polygon_headline_denies_its_binding(root, gpd, make_valid, affinity):
    """Open a bound page's Territorial extent with the template's 'Not yet assigned'.

    The defect the 2026-09-09 bulk bindings left on ~320 pages: the frontmatter gained a polygon
    and the prose headline kept saying there was none. fra-1919-2025 ships a CShapes polygon
    (`polygon_status: assigned`), so a headline saying otherwise is a contradiction by
    construction.
    """
    page = os.path.join(root, "wiki/polities/fra-1919-2025.md")
    with open(page, encoding="utf-8") as fh:
        text = fh.read()
    marker = "## Territorial extent\n"
    assert marker in text, "no Territorial extent section in the France page"
    stale = ("**Polygon status:** Not yet assigned. No polygon is available in the GeoPackage "
             "for this period.\n\n")
    with open(page, "w", encoding="utf-8") as fh:
        fh.write(text.replace(marker, marker + "\n" + stale, 1))
    return "opened fra-1919-2025.md's Territorial extent with 'Polygon status: Not yet assigned'"


def mutate_page_back_to_a_stub(root, gpd, make_valid, affinity):
    """Gut a documented, data-receiving page back to the CSV-derived stub it started as.

    This is the regression issue 19 describes rather than a hypothetical: 987 pages were
    generated programmatically from CSV metadata by one autonomous pass, and a page in that
    state is not neutral -- the verification pipeline reads pages as evidence, so an empty
    one makes an agent cite an earlier agent's hypothesis. The gate's whole job is that the
    accepted set of such pages can only shrink, and a gate that only reads a baseline file
    would pass this mutation without noticing.

    France is gutted rather than one of the pages already in the baseline, for the same
    reason the title case uses it: a case that re-detects a baselined defect would still
    pass once that page is documented, and would then be proving nothing. FRA-1919-2025
    receives 4,101 layer-B rows, so it is unambiguously in the gate's population.

    The frontmatter is KEPT. Truncating it too would break every other gate staged beside
    this one and, worse, would make this case pass for the wrong reason -- a page the CSV
    cannot be rebuilt from is a different defect, owned by build_database. What is removed
    is only the documentation: the prose and the `../sources/` citations.
    """
    page = os.path.join(root, "wiki/polities/fra-1919-2025.md")
    with open(page, encoding="utf-8") as fh:
        text = fh.read()
    end = text.find("---", 3)
    assert end > 0, "no closing frontmatter fence in the France page"
    front = text[: end + 3]
    with open(page, "w", encoding="utf-8") as fh:
        fh.write(front + "\n\n# France (1919-2025)\n\n"
                 "Draft WHEP row for France, added to cover FAOSTAT reporting code FRA.\n")
    return "gutted fra-1919-2025.md back to a CSV-derived stub"


def mutate_polygon_source_names_a_status(root, gpd, make_valid, affinity):
    """Put a STATUS word in the field documented to take a source slug.

    `wiki/README.md` says `polygon_source` is the "slug of a source registered in
    scripts/sources.yaml", and `write_feature_index.py` has always MEASURED the violations -- and
    only printed them. `pry-1811-1870` carried `polygon_source: ESTIMATE` under exactly that gap: a
    status word duplicating what its own `polygon_status: unassigned` already said, naming no source
    at all, on a page whose prose confirms none exists.

    Nothing else can see it. The value is non-empty so no missing-field check fires, it is not a
    slug so no unregistered-slug arm reaches it (those read `sources:`, not this field), and the row
    declares no polygon so every geometry arm skips it entirely.

    Targets whichever page currently declares `none`, rather than a fixed page, because which rows
    have no polygon changes as sources are added.
    """
    import glob as _glob
    import re as _re
    hit = None
    for page in sorted(_glob.glob(os.path.join(root, "wiki/polities/*.md"))):
        if os.path.basename(page).startswith("_"):
            continue
        text = open(page, encoding="utf-8").read()
        if _re.search(r"^polygon_source: none$", text, _re.M):
            hit = (page, text)
            break
    assert hit, "no page declares `polygon_source: none` -- this case is obsolete"
    page, text = hit
    with open(page, "w", encoding="utf-8") as fh:
        fh.write(_re.sub(r"^polygon_source: none$", "polygon_source: ESTIMATE", text, count=1,
                         flags=_re.M))
    return (f"wrote `polygon_source: ESTIMATE` on {os.path.basename(page)} -- a status word in the "
            f"field that must name a registered source slug or `none`")


def mutate_unregistered_declared_source(root, gpd, make_valid, affinity):
    """Add a source slug to a page's `sources:` frontmatter that resolves to no record.

    This is the defect class measured on main, not a hypothetical: 146 of 775 pages declared
    one of 38 slugs with no file under wiki/sources/ (issue 19's follow-up), because nothing
    in the repo read the key -- `validate_references.py` merely permits it, and
    `validate_citations.py` reads inline links only. `biger-1996` is chosen as the injected
    slug because it is the realistic form: a one-character drift off the registered
    `biger-1995`, which the wiki cites 1,473 times. It looks like the most-used source in the
    database and opens nothing.

    France is used rather than one of the pages already naming a baselined slug, for the same
    reason the stub case uses it: a case that re-detects a baselined defect would pass for
    free the day that slug is registered, and would then be proving nothing. The existing
    slugs are KEPT -- removing them would turn this into the arm-B defect (a page naming no
    source at all) and the case would pass on the wrong signal.
    """
    page = os.path.join(root, "wiki/polities/fra-1919-2025.md")
    with open(page, encoding="utf-8") as fh:
        text = fh.read()
    assert "sources: [cshapes-2.0" in text, "the France page no longer declares cshapes-2.0"
    text = text.replace("sources: [cshapes-2.0", "sources: [biger-1996, cshapes-2.0", 1)
    with open(page, "w", encoding="utf-8") as fh:
        fh.write(text)
    return "declared the unregistered slug biger-1996 in fra-1919-2025.md"


def mutate_succession_cycle(root, gpd, make_valid, affinity):
    """Make two rows whose spans OVERLAP name each other as successors, closing a cycle in
    the chronology.

    The overlap is the whole design of this case, not incidental. A cycle among
    NON-overlapping spans is necessarily caught by the same gate's impossible-order signal
    instead -- going round a loop has to run backwards in time somewhere -- so a cycle case
    built from consecutive periods would prove the wrong signal and read as success. Two rows
    that overlap can point at each other with neither edge running backwards, which is the
    only shape where cycle detection is the sole thing standing between the defect and a
    green run.

    That is not hypothetical: it is precisely what GRL-1800-2025 and ISL-1800-2025 did before
    2026-08-05, each naming the other as successor across identical 1800-2025 spans, to
    express a sovereignty relation the schema has no field for.
    """
    path = os.path.join(root, "data/final/polities_database.csv")
    with open(path, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = rows[0].keys()
    live = [
        r for r in rows
        if (r.get("wiki_status") or "").strip() not in ("retired", "superseded")
    ]
    pair = None
    for a in live:
        for b in live:
            if a is b:
                continue
            # overlapping spans, so neither successor edge can trip the order signal
            if int(a["start_year"]) < int(b["end_year"]) and int(b["start_year"]) < int(a["end_year"]):
                pair = (a, b)
                break
        if pair:
            break
    assert pair is not None, "no overlapping live pair to build a cycle from"
    a, b = pair
    a["successor"] = b["polity_code"]
    b["successor"] = a["polity_code"]
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(fields))
        writer.writeheader()
        writer.writerows(rows)
    return a["polity_code"]


def mutate_combined_chronology_cycle(root, gpd, make_valid, affinity):
    """Put MHL-1874-2025 back in both predecessor and successor of TTPI-1947-1994 (#790).

    Neither the successor graph alone nor the predecessor graph alone has a cycle here,
    and the overlapping spans (1947-1994 vs 1874-2025) prevent Signal B (impossible order)
    from firing. Only the combined chronological graph (successor union reversed
    predecessor) closes the 2-cycle TTPI-1947-1994 -> MHL-1874-2025 -> TTPI-1947-1994.
    """
    path = os.path.join(root, "data/final/polities_database.csv")
    with open(path, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = rows[0].keys()
    hit = 0
    for r in rows:
        if r["polity_code"] == "TTPI-1947-1994":
            preds = [x.strip() for x in re.split(r"[;,]", r["predecessor"]) if x.strip()]
            succs = [x.strip() for x in re.split(r"[;,]", r["successor"]) if x.strip()]
            if "MHL-1874-2025" not in preds:
                preds.append("MHL-1874-2025")
            if "MHL-1874-2025" not in succs:
                succs.append("MHL-1874-2025")
            r["predecessor"] = "; ".join(preds)
            r["successor"] = "; ".join(succs)
            hit += 1
    assert hit == 1, f"expected one TTPI-1947-1994 row, found {hit}"
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(fields))
        writer.writeheader()
        writer.writerows(rows)
    return "restored MHL-1874-2025 in both predecessor and successor of TTPI-1947-1994"


def mutate_untyped_national(root, gpd, make_valid, affinity):
    """Retype the single `national` member of an overlapping ISO family, so the tie-break that
    was deciding the route stops discriminating and family ORDER decides instead.

    This is the exact shape of issue 44 in reverse. That issue was closed by typing
    MYS-1957-1963 `national`, which made 1961 determinate -- and a retype is therefore all it
    takes to undo it silently, with no error anywhere, because falling back to list position is
    a documented branch of pick_by_year rather than a failure. The route simply becomes whatever
    the CSV's row order happens to say.
    """
    path = os.path.join(root, "data/final/polities_database.csv")
    with open(path, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = rows[0].keys()
    live = [r for r in rows
            if (r.get("wiki_status") or "").strip() not in ("retired", "superseded")]
    victim = None
    for a in live:
        if (a.get("polity_type") or "") != "national" or not a.get("iso3_code"):
            continue
        # needs a same-iso overlapping partner, or removing the type changes nothing observable
        for b in live:
            if b is a or b.get("iso3_code") != a["iso3_code"]:
                continue
            if int(a["start_year"]) < int(b["end_year"]) and int(b["start_year"]) < int(a["end_year"]):
                victim = a
                break
        if victim:
            break
    assert victim is not None, "no national row with an overlapping same-iso partner"
    victim["polity_type"] = "colonial"
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(fields))
        writer.writeheader()
        writer.writerows(rows)
    return victim["polity_code"]


def mutate_double_claimed_component(root, gpd, make_valid, affinity):
    """Add a GADM component to a second aggregate, so two aggregates claim the same
    territory. Its documented first catch was exactly this -- six territories claimed
    twice, with Palau and the Northern Marianas sitting in both Asia Other and Oceania
    Other (those two were removed from Asia Other on 2026-08-17, issue 48; four claims
    remain baselined) -- and it was HIDDEN because the rest-of-world union deduplicates, so the
    double claim never showed up as a duplicated row anywhere downstream. If this gate
    were inert those claims would return silently and double-count the territory."""
    path = os.path.join(root, "scripts/sources/reporting-areas/build.py")
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    # The components live in a nested dict under a "components" key, not in a bare list
    # -- checked rather than guessed on the second attempt. Claim FRO, which belongs to
    # Europe Other, for Asia Other as well.
    marker = '"RASI-1850-2025": {'
    assert marker in text, "no RASI aggregate to extend"
    i = text.index(marker)
    j = text.index('"components": [', i) + len('"components": [')
    text = text[:j] + '"FRO", ' + text[j:]
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return "claimed FRO for RASI-1850-2025 as well as Europe Other"


def mutate_renamed_column(root, gpd, make_valid, affinity):
    """Rename `observed_rows` to `rows_observed` in the published alias map.

    Not an invented name: `rows_observed` is the REAL name of the same field in
    faostat_area_polity_map.csv, so this is exactly the transposition those two files
    invite. It is the right mutation for this gate because a renamed column is not an
    error at any read site -- csv.DictReader hands back None for a name that is not
    there, and None propagates into an empty result that reads as "nothing found".
    Four analyses in one session were wrong this way."""
    path = os.path.join(root, "data/final/label_alias_map.csv")
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text.replace("observed_rows", "rows_observed", 1))
    return "observed_rows"


def mutate_successor_map_renamed_column(root, gpd, make_valid, affinity):
    """Rename `hop_depth` to `depth` in data/final/iso3_successor_map.csv."""
    path = os.path.join(root, "data/final/iso3_successor_map.csv")
    with open(path, encoding="utf-8", newline="") as fh:
        header, sep, rest = fh.read().partition("\n")
    assert "hop_depth" in header, "expected hop_depth in iso3_successor_map.csv header"
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(header.replace("hop_depth", "depth", 1) + sep + rest)
    return "renamed hop_depth to depth in data/final/iso3_successor_map.csv"


def mutate_containment_renamed_column(root, gpd, make_valid, affinity):
    """Rename `container_code` to `parent_code` in data/final/polity_containment.csv."""
    path = os.path.join(root, "data/final/polity_containment.csv")
    with open(path, encoding="utf-8", newline="") as fh:
        header, sep, rest = fh.read().partition("\n")
    assert "container_code" in header, "expected container_code in polity_containment.csv header"
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(header.replace("container_code", "parent_code", 1) + sep + rest)
    return "renamed container_code to parent_code in data/final/polity_containment.csv"


def mutate_unrenamed_layer_b_column(root, gpd, make_valid, affinity):
    """Drop the layer-B rename from the R reader, leaving `polity_code` as the parquet spells it.

    Not an invented defect: this is exactly the state build.R was in until issue 95's option 4
    was finished. Layer B's column NAMED `polity_code` holds LOWERCASE ISO CODES -- 166 distinct
    values, 0 of them a real polity code -- so a frame that keeps the name invites
    `merge(..., on="polity_code")`, which returns an EMPTY frame and raises nothing. The
    mutation is a DELETION rather than a wrong value because that is how this defect appears:
    nobody writes the bad join, they simply omit the rename that makes it unwritable."""
    path = os.path.join(root, "pipelines/historical-production-harmonized/build.R")
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    needle = 'layer_b <- dplyr::rename(layer_b, iso3_lower = "polity_code")'
    assert needle in text, "build.R no longer renames layer B's polity_code at the read"
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text.replace(needle, "layer_b <- layer_b", 1))
    return "build.R"


def mutate_retargeted_map_to_dead_polity(root, gpd, make_valid, affinity):
    """Retarget one published FAOSTAT mapping row to a RETIRED polity, as a re-span leaves it.

    Not an invented defect and not an invented code: `CAN-1886-1948` is a real row of this
    database, superseded by `CAN-1886-1949`, and it is one of the five codes that carried 799
    orphaned rows in issue 243 -- the matchers' outputs pointed at the old span for as long as
    they were not re-run. That is precisely how this defect arrives: nobody writes a wrong
    code, the code simply STOPS BEING THE RIGHT ONE when the database moves underneath a
    crosswalk that is not regenerated.

    A DEAD code rather than an absent one, deliberately, because dead is the harder half. An
    absent code at least fails a `code in database` test; a retired one exists, resolves, has
    a name and a polygon, and is only forbidden by policy -- and measured 2026-08-17, a row
    retargeted this way passes nine of the ten gates that read this file, because the one that
    joins on the code (`validate_map_area_year`) drops rows whose code is not live rather than
    complaining about them. The tenth, `crosscheck_matchers.py`, does catch it.
    """
    import csv as _csv

    path = os.path.join(root, "data/final/faostat_area_polity_map.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))
        fields = list(rows[0].keys())
    hit = 0
    for r in rows:
        if r.get("polity_code", "").startswith("CAN-"):
            r["polity_code"] = "CAN-1886-1948"
            hit += 1
    assert hit, "no Canadian row in the published FAOSTAT map to retarget"
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = _csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"retargeted {hit} published FAOSTAT mapping row(s) from the live Canadian polity "
            f"to CAN-1886-1948, the span issue 243 retired, as an un-regenerated crosswalk does")


def mutate_overlap_cells_raised(root, gpd, make_valid, affinity):
    """Raise a `separate_series` pair's shared-cell count above zero, leaving the disposition alone.

    `separate_series` versus `sum_risk` used to rest on trust: the docstring said disjointness needed
    layer B, which CI does not have. 19_composition_overlaps.py now counts the (item, unit, year)
    cells present on BOTH sides and commits them, so the gate can DERIVE the disposition instead of
    accepting it. This checks that derivation, in the only direction that is unsafe -- a pair whose
    real overlap grew while its registry row still promises a sum is safe.

    That is a live regression path, not a hypothetical: the counts come from the panel, so a
    regeneration against changed data can raise one while polity_composition.csv stays put.

    It picks a pair currently measuring zero and declaring `separate_series`, so the mutation cannot
    be caught by the count-declaration arm instead -- the source stays declared and only the derived
    disposition contradicts the table.
    """
    reg = os.path.join(root, "pipelines/polity-autoimprove/state/polity_composition.csv")
    tbl = os.path.join(root, "pipelines/polity-autoimprove/state/composition_overlaps.csv")
    with open(reg, newline="", encoding="utf-8") as fh:
        sep = {(r["whole_code"], r["part_code"]) for r in csv.DictReader(fh)
               if (r.get("disposition") or "").strip() == "separate_series"}
    with open(tbl, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    target = next(r for r in rows
                  if (r["whole_code"], r["part_code"]) in sep and r["shared_cells"] == "0")
    target["shared_cells"] = "7"
    with open(tbl, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"raised the measured shared-cell count for {target['whole_code']} <- "
            f"{target['part_code']} ({target['source']}) from 0 to 7, while its registry row still "
            f"declares `separate_series` and promises that a sum is safe")


def mutate_overlap_code_not_a_polity(root, gpd, make_valid, affinity):
    """Point an overlap row at a polity code that does not exist.

    This exists because the arm it tests SHIPPED DEAD. `validate_same_polity_overlaps.py` guarded its
    polity-existence check with `if os.path.exists(POLITIES)` and pointed POLITIES at
    `data/final/polities.csv` -- a filename this repo does not have; the table is
    `polities_database.csv`. So the guard was always False, the arm never ran, and the gate passed
    green while checking nothing. That is issue 387's failure verbatim, in a gate whose own docstring
    cites issue 387.

    It mutates an `undetermined` row, not a supported one, so the identity pins stay quiet -- they
    only cover rows with a supported verdict. The row count, the arithmetic and the directional floor
    are all untouched. ONLY the polity-existence arm can catch it, which is the point: a case that
    tripped some other signal would have passed against the dead version too.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/same_polity_overlaps.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    victim = next(r for r in rows if r["relation"] == "undetermined")
    before = victim["whep_code"]
    victim["whep_code"] = "ZZZ-1800-1900"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"repointed an undetermined overlap from {before} to ZZZ-1800-1900, a code no polity "
            f"has, leaving the row count, the arithmetic, the floor and every identity pin intact")


def mutate_ledger_write_untruncated_to_atomic(root, gpd, make_valid, affinity):
    """Inject a truncating `to_csv` write targeting `applied_aliases.csv`.

    Written as a `to_csv(PA, ...)` rather than an `open(..., "w")` on purpose: the detector must
    parse the AST and resolve module-level constants (`PA` -> `applied_aliases.csv`) rather than
    grepping for `open`.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/01_match_and_findings.py")
    with open(path, encoding="utf-8") as fh:
        src = fh.read()
    anchor = 'PA = os.path.join(OUT, "applied_aliases.csv")'
    if anchor not in src:
        raise AssertionError("01_match_and_findings.py no longer declares PA for applied_aliases.csv")
    src = src.replace(anchor, anchor + "\npd.DataFrame().to_csv(PA, index=False)", 1)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(src)
    return ("injected a truncating `to_csv(PA)` write targeting applied_aliases.csv in "
            "01_match_and_findings.py")


def mutate_overlap_shrunk_below_floor(root, gpd, make_valid, affinity):
    """Inject a sub-floor containment claim (3 shared cells) on an existing overlap row.

    The floor (`MIN_DIRECTIONAL = 5`) is the load-bearing constant that demoted 18 of 26
    first-run containment verdicts to `undetermined`. Since all 4 original containment rows
    were resolved on main (24 -> 7 pairs), this promotes an existing `undetermined` row to
    `containment` with 3 directional cells (internally consistent arithmetic, row count
    unchanged) so the floor check must refuse it with `under the floor of`.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/same_polity_overlaps.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    victim = next(
        (r for r in rows if r["relation"] == "containment"),
        next(r for r in rows if r["relation"] == "undetermined"),
    )
    before = victim["shared_cells"]
    victim["relation"] = "containment"
    victim["shared_cells"] = "3"
    victim["n_equal"] = "0"
    victim["n_a_gt_b"], victim["n_b_gt_a"] = "3", "0"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"set {victim['whep_code']} {victim['label_a']!r}/{victim['label_b']!r} to "
            f"containment on 3 shared cells (was {before}), keeping its arithmetic consistent, "
            f"so a parent/child claim rests below MIN_DIRECTIONAL")


def mutate_period_straddle_dead_polity(root, gpd, make_valid, affinity):
    """Point a period_straddles.csv row at a superseded polity (the #762 MAR-1911-1958 shape)."""
    path = os.path.join(root, "pipelines/polity-autoimprove/state/period_straddles.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    victim = rows[0]
    before = victim["polity_code"]
    victim["polity_code"] = "MAR-1911-1958"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"repointed a period_straddles row from live {before} to superseded MAR-1911-1958, "
            f"reproducing the #762 stale-worklist defect")


def mutate_period_straddle_unbacked_zero_coverage(root, gpd, make_valid, affinity):
    """Shift a non-back_cast polity's period completely before its start_year with exact arithmetic."""
    path = os.path.join(root, "pipelines/polity-autoimprove/state/period_straddles.csv")
    al_path = os.path.join(root, "pipelines/polity-autoimprove/state/applied_aliases.csv")
    with open(al_path, newline="", encoding="utf-8") as fh:
        back_cast = {
            (r.get("polity_code") or "").strip()
            for r in csv.DictReader(fh)
            if (r.get("disposition") or "").strip() == "back_cast"
        }
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    victim = next(r for r in rows if r["polity_code"] not in back_cast)
    s = int(victim["start_year"])
    f, l = s - 5, s - 1
    victim["period"] = f"{f}-{l}"
    victim["period_first"] = str(f)
    victim["period_last"] = str(l)
    victim["years_before_start"] = "5"
    victim["years_after_end"] = "0"
    victim["direction"] = "before"
    victim["years_covered"] = "0"
    victim["period_years"] = "5"
    victim["end_year_boundary_only"] = "no"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"shifted {victim['polity_code']} period to {f}-{l} (0 years covered, exact exclusive "
            f"arithmetic, no back_cast alias) so only arm C catches the unbacked zero-coverage row")


def mutate_short_period_gap(root, gpd, make_valid, affinity):
    """Shorten a family's earlier period by one year, leaving a year covered by nothing.

    This is the exact shape of every short gap this gate has ever recorded -- "a boundary written as
    if `end_year` were inclusive". `end_year` is EXCLUSIVE, so renaming AFG-1800-1893 to
    AFG-1800-1892 leaves 1892 in no AFG period at all, while AFG-1893-1919 still starts at 1893.

    A hole is worse than an overlap, which is the gate's own point: an overlap produces a wrong
    attribution someone may eventually query, a hole produces a dropped row -- or a fallback to a
    neighbouring period, attributing a figure to a polity that did not hold the territory that year.

    A gap of two years or less FAILS whatever the baseline says, and there are zero today, so this
    needs no baseline interaction: the six baselined gaps are 11 years or longer and none is in the
    AFG family. The gate derives its years from `polity_code` alone, so the rename is the whole
    mutation -- but `end_year` is moved too, so the row stays internally consistent and the mutation
    reads as the real defect rather than a corrupt row.
    """
    import csv as _csv
    path = os.path.join(root, "data/final/polities_database.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))
        fields = list(rows[0].keys())
    hit = [r for r in rows if r["polity_code"] == "AFG-1800-1893"]
    nxt = [r for r in rows if r["polity_code"] == "AFG-1893-1919"]
    assert hit and nxt, "the AFG-1800-1893 / AFG-1893-1919 pair is gone -- pick another family"
    hit[0]["polity_code"] = "AFG-1800-1892"
    if "end_year" in fields:
        hit[0]["end_year"] = "1892"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return ("renamed AFG-1800-1893 to AFG-1800-1892 (end_year is EXCLUSIVE), so 1892 falls in no "
            "AFG period while AFG-1893-1919 still begins at 1893")


def mutate_matcher_dead_status_drifts(root, gpd, make_valid, affinity):
    """Drop `superseded` from the MATCHER's copy of DEAD_STATUS, leaving five other copies intact.

    This is the failure the gate's docstring names: "If the matcher's copy drifted from the
    manifest's, the matcher would route data to a row the published contract calls dead -- the exact
    failure the contract exists to prevent, arriving through the back door." DEAD_STATUS is defined
    six times because the scripts and the matcher are independent programs with no shared module, so
    a one-file edit is all it takes and nothing else in the repo compares them.

    The expected string is `DEAD_STATUS disagrees` rather than a filename, deliberately: this gate
    PRINTS every definition and its file on a passing run too, so asserting on `matchlib.py` would
    be satisfied whether or not the mutation bit.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/matchlib.py")
    with open(path, encoding="utf-8") as fh:
        txt = fh.read()
    old = 'DEAD_STATUS = ("retired", "superseded")'
    assert old in txt, "matchlib's DEAD_STATUS literal moved -- re-read it before trusting this"
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(txt.replace(old, 'DEAD_STATUS = ("retired",)', 1))
    return ("dropped `superseded` from matchlib.Matcher.DEAD_STATUS, so the matcher would route data "
            "to rows the other five definitions call dead")


def mutate_citation_anchor_no_heading_produces(root, gpd, make_valid, affinity):
    """Repoint a wiki citation at an anchor no heading produces.

    The gate's argument is that this is WORSE than no citation: it looks like evidence and is not,
    and the risk is highest when pages are written at scale by a person or an agent -- which is
    exactly what has been happening in this repo. Nothing else can see it, because the markdown is
    still well-formed and the target file still exists; only the anchor is dead.

    `#argentine-republic` is chosen over an obviously-broken string because the realistic failure is
    a RENAMED heading: `biger-1995.md` offers `#argentina`, and a plausible alternative name for the
    same section resolves to nothing. `arg-1899-1902.md` carries exactly one anchored citation, so
    the mutation cannot be masked by a second failure on the same page.
    """
    path = os.path.join(root, "wiki/polities/arg-1899-1902.md")
    with open(path, encoding="utf-8") as fh:
        txt = fh.read()
    old = "](../sources/biger-1995.md#argentina)"
    assert old in txt, "the arg-1899-1902 citation moved -- re-read the page before trusting this"
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(txt.replace(old, "](../sources/biger-1995.md#argentine-republic)", 1))
    return ("repointed arg-1899-1902.md's only anchored citation from biger-1995.md#argentina to "
            "#argentine-republic, which no heading in that source produces")


def mutate_succession_link_crosses_a_continent(root, gpd, make_valid, affinity):
    """Re-inject the exact defect this gate was written to catch.

    `NWR-1900-1905` (Northwestern Rhodesia) once listed its successor as `NNI-1904-1913` -- Northern
    NIGERIA, roughly 4,000 km away on the other side of Africa -- almost certainly a confusion
    between two codes that both begin "Northern". It is corrected in the database (`NRH-1911-1953`,
    Northern Rhodesia) and the gate's docstring names it as its reason for existing, so restoring it
    is the truest possible mutation: a link that names a REAL, LIVE polity and is still wrong, which
    is the case the dangling-link checks of issue 34 cannot see.

    Non-intersection is a SCREEN rather than a verdict here -- nine links legitimately join
    territories that never touched, because succession also covers colonial transfer -- so what the
    gate holds is the baselined SET, and this adds one member to it without removing any.
    """
    import csv as _csv
    path = os.path.join(root, "data/final/polities_database.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))
        fields = list(rows[0].keys())
    hit = [r for r in rows if r["polity_code"] == "NWR-1900-1905"]
    assert hit, "NWR-1900-1905 is gone -- pick another link whose polygons do not touch"
    was = hit[0]["successor"]
    assert "NNI" not in was, f"NWR already points at Northern Nigeria ({was!r}) -- the bug is back"
    hit[0]["successor"] = "NNI-1904-1914"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"pointed NWR-1900-1905's successor from {was!r} back at NNI-1904-1914 -- Northern "
            f"Nigeria rather than Northern Rhodesia, ~4,000 km away and not touching")


def mutate_self_intersecting_polygon(root, gpd, make_valid, affinity):
    """Replace one polity's geometry with a self-intersecting bow-tie.

    Both of this gate's baselines are EMPTY -- zero invalid polygons, down from 44 -- so any invalid
    geometry is a new one. The reason that matters beyond tidiness is in the gate's own docstring:
    `validate_spatial_containment` and `validate_family_areas` read these same geometries, and an
    invalid polygon makes `contains`, `intersects` and `area` unreliable rather than raising. So it
    weakens two OTHER gates silently, which is exactly the failure a mutation harness should be able
    to demonstrate.

    A bow-tie is used rather than a subtler defect because `is_valid` is the predicate under test:
    the ring crosses itself, so GEOS reports `Self-intersection` -- the second-largest category in
    the 44 this gate cleared.
    """
    from shapely.geometry import Polygon
    g = gpd.read_file(GPKG)
    idx = g.index[g.polity_code == "ABW-1800-2025"]
    assert len(idx), "ABW-1800-2025 has no geometry -- pick another polity with a polygon"
    i = idx[0]
    minx, miny, maxx, maxy = g.loc[i, "geometry"].bounds
    # a ring that crosses itself inside the polity's own bounding box, so nothing else moves
    bowtie = Polygon([(minx, miny), (maxx, maxy), (minx, maxy), (maxx, miny), (minx, miny)])
    assert not bowtie.is_valid, "the bow-tie is valid -- GEOS would not flag it"
    g.loc[i, "geometry"] = bowtie
    g.to_file(os.path.join(root, "data/final/polities_database.gpkg"), driver="GPKG")
    return ("replaced ABW-1800-2025's polygon with a self-intersecting bow-tie inside its own "
            "bounding box, so `is_valid` fails while no other polity's geometry moves")


def mutate_cross_family_name_duplicate(root, gpd, make_valid, affinity):
    """Rename one French federation to the other, so two prefixes claim one name over shared years.

    AEF-1910-1960 (French Equatorial Africa) and AOF-1895-1960 (French West Africa) are different
    federations, adjacent, both French, and overlapping 1910-1960 -- confusing one for the other is
    a plausible entry error, and it is invisible to `validate_period_overlaps`, which only compares
    within a prefix. That is the whole reason this gate exists.

    THE FIRST VERSION OF THIS MUTATION WAS INERT and the harness caught it, which is worth recording
    because both reasons are traps. I renamed ANG-1800-1890 (`Angola (to 1890)`) to AGO-1816-2025's
    `Angola`, expecting the era suffix to be what kept them apart. It is not: `normalise()` already
    strips a parenthetical, so the two names were ALREADY equal -- and AGO-1816-2025 is `retired`, so
    the gate excludes it anyway. A mutation has to be checked against the gate's OWN normaliser and
    status filter, not against the raw strings.

    No realistic same-territory duplicate survives among live rows, which is the point: the gate's
    baseline is down to a single pair (TAN/TZA) because the real ones were repaired.
    """
    import csv as _csv
    path = os.path.join(root, "data/final/polities_database.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))
        fields = list(rows[0].keys())
    hit = [r for r in rows if r["polity_code"] == "AEF-1910-1960"]
    twin = [r for r in rows if r["polity_code"] == "AOF-1895-1960"]
    assert hit and twin, "the AEF/AOF pair is gone -- pick another live overlapping cross-family pair"
    was = hit[0]["polity_name"]
    hit[0]["polity_name"] = twin[0]["polity_name"]
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"renamed AEF-1910-1960 from {was!r} to {twin[0]['polity_name']!r}, which AOF-1895-1960 "
            f"carries over the overlapping years 1910-1960, so two prefixes claim one name")


def mutate_new_iso_collision(root, gpd, make_valid, affinity):
    """Give a historical polity the ISO code of the modern country whose territory it was, where
    the spans OVERLAP.

    This is the gate's own worked risk, not an invented one. Its docstring records three `iso3`
    fields corrected on the principle that the field names the TERRITORY rather than the era, and
    warns that the same pattern "could introduce ambiguity if applied to a pair whose spans
    OVERLAP". The Amami Islands were Japanese territory under US administration 1946-1953, so `JPN`
    is the answer that principle gives -- and AMI-1946-1953 overlaps both JPN-1945-1952 and
    JPN-1952-2025, so it adds TWO pairs to a set the matcher already has to tie-break, and removes
    none.

    AMI carries no iso3_code today and its span ends before 1974, so `validate_iso_codes` has
    nothing to say about it either way.
    """
    import csv as _csv
    path = os.path.join(root, "data/final/polities_database.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))
        fields = list(rows[0].keys())
    hit = [r for r in rows if r["polity_code"] == "AMI-1946-1953"]
    assert hit, "AMI-1946-1953 is gone -- pick another pre-1974 row with no iso3_code"
    assert not (hit[0].get("iso3_code") or "").strip(), "AMI now HAS an iso3_code -- pick another row"
    hit[0]["iso3_code"] = "JPN"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return ("gave AMI-1946-1953 iso3_code JPN, which JPN-1945-1952 and JPN-1952-2025 both carry over "
            "overlapping years, adding two pairs the matcher must tie-break between")


def mutate_alias_loses_its_upper_bound(root, gpd, make_valid, affinity):
    """Blank an alias's `year_end` so it can still fire after its target polity stopped existing.

    What matters to this gate is the UPPER bound alone -- a blank `year_start` is a separate arm --
    so the mutation clears `year_end` on an `Abyssinia` row targeting ETH-1800-1889 and leaves
    `year_start` at 1800. The alias then resolves every year after 1889 to a polity that ended then,
    which is the shape that put 46 `Turkey` rows on TUR-1920-2025 for years 1880-1919.

    `('Abyssinia', '')` is deliberately NOT one of the 10 baselined pairs, so the mutation adds an
    entry rather than perturbing an accepted one.
    """
    import csv as _csv
    path = os.path.join(root, "data/final/label_alias_map.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))
        fields = list(rows[0].keys())
    hit = [r for r in rows
           if (r.get("source_label") or "").strip() == "Abyssinia"
           and r["polity_code"] == "ETH-1800-1889"]
    assert hit, "the Abyssinia/ETH-1800-1889 alias is gone -- pick another non-baselined row"
    was = hit[0]["year_end"]
    hit[0]["year_end"] = ""
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"cleared the `Abyssinia` -> ETH-1800-1889 alias's year_end (was {was!r}), so it is "
            f"unbounded above and resolves years after the polity ended")


def mutate_live_polity_advertises_a_non_iso_code(root, gpd, make_valid, affinity):
    """Set a live polity's `iso3_code` to a string that is not an ISO 3166-1 alpha-3 code.

    `iso3_code` is what a consumer holding a country code joins on, so a non-ISO value makes the
    polity unreachable by that route SILENTLY -- there is nothing to fail. That is the failure this
    gate exists for, and it has happened twice for real (FRS-1977-2025 carrying `FRS`, and
    SUD-1956-2011 carrying `SUD` while a consumer held SDN).

    ABW-1800-2025 is chosen because it is live, is not in the gate's EXEMPT set, and is not an
    aggregate prefix, so exactly one arm can fire.
    """
    import csv as _csv
    path = os.path.join(root, "data/final/polities_database.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))
        fields = list(rows[0].keys())
    hit = [r for r in rows if r["polity_code"] == "ABW-1800-2025"]
    assert hit, "ABW-1800-2025 is gone -- pick another live, non-exempt row"
    was = hit[0]["iso3_code"]
    hit[0]["iso3_code"] = "ZZZ"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"set ABW-1800-2025's iso3_code from {was!r} to 'ZZZ', which is not an ISO 3166-1 "
            f"alpha-3 code, so a consumer joining on ABW reaches nothing")


def mutate_new_cow_code_collision(root, gpd, make_valid, affinity):
    """Give a polity a COW code already held by a polity whose years it overlaps.

    A mis-typed COW code looks EXACTLY like one of the 29 deliberate metropole/colony shares, which
    is why this gate baselines the set rather than forbidding it. AMI-1946-1953 currently carries no
    code and its span overlaps only AFG-1919-2025 among the three cow-700 rows (the AFG spans are
    consecutive, so they do not overlap each other), so this adds exactly ONE pair and removes none
    -- the `NEW collision` arm fires and the `no longer share` arm stays quiet.
    """
    import csv as _csv
    path = os.path.join(root, "data/final/polities_database.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))
        fields = list(rows[0].keys())
    hit = [r for r in rows if r["polity_code"] == "AMI-1946-1953"]
    assert hit, "AMI-1946-1953 is gone -- pick another live row with no cow_code"
    assert not (hit[0].get("cow_code") or "").strip(), "AMI now HAS a cow_code -- pick another row"
    hit[0]["cow_code"] = "700"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return ("gave AMI-1946-1953 cow_code 700, which is Afghanistan's and is held by AFG-1919-2025 "
            "over overlapping years, so one new collision appears and no baselined pair leaves")


def mutate_cow_code_of_another_country(root, gpd, make_valid, affinity):
    """Give a polity another country's COW code, on a row the collision check does not see.

    This is the defect of issue 653: IDN-1800-1889 carried 750 (India's). Reverting it reproduces
    the original failure exactly -- the row is superseded, so the collision arm skips it -- which
    is why the iso3 arm exists. Only the `carries cow 750` arm should fire.
    """
    import csv as _csv
    path = os.path.join(root, "data/final/polities_database.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))
        fields = list(rows[0].keys())
    hit = [r for r in rows if r["polity_code"] == "IDN-1800-1889"]
    assert hit and hit[0]["cow_code"] == "850", "IDN-1800-1889 no longer carries 850 -- pick another"
    assert hit[0]["wiki_status"] in ("retired", "superseded"), "row is live now: collision arm fires too"
    hit[0]["cow_code"] = "750"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return ("set superseded IDN-1800-1889's cow_code back to 750, which is India's, so the row's "
            "iso3 IDN disagrees with the iso3 COW files 750 under and the collision check is blind")


def mutate_lexicon_year_ranges_overlap(root, gpd, make_valid, affinity):
    """Give one lexicon form two dated entries whose ranges overlap on different targets.

    The lexicon became year-aware for issue 581, so a form may carry several dated rows -- `finlande`
    resolves to `Grand Duchy of Finland` for 1800-1917 and to `Finland` otherwise. That only works
    while the dated ranges are disjoint: two overlapping rows make the answer depend on which row the
    reader happens to hit first, i.e. on file order, and BOTH answers look correct in isolation.

    Nothing else can see it. The entry is well-formed, points at a real polity, resolves for every
    year it claims, and changes no count -- forms, inert targets and colliding forms all stay put,
    because the overlapping row targets a polity the form already reaches for a neighbouring year.
    """
    import csv as _csv
    path = os.path.join(root, "data/final/source_label_lexicon.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))
        fields = list(rows[0].keys())
    assert "year_start" in fields, "the lexicon is no longer year-aware -- this case is obsolete"
    hit = [r for r in rows if r["normalised_form"] == "finlande" and r["year_start"]]
    assert hit, "the dated `finlande` row moved -- pick another ranged form"
    assert hit[0]["year_end"] == "1917", "unexpected range"
    rows.append({"normalised_form": "finlande", "year_start": "1900", "year_end": "1940",
                 "english_label": "Finland (1917-1940)",
                 "note": "selftest: overlaps the 1800-1917 row"})
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return ("added a second dated `finlande` entry covering 1900-1940 against the existing 1800-1917 "
            "one, so 1900-1917 resolves by file order rather than by year")


def mutate_lexicon_entry_on_a_colliding_form(root, gpd, make_valid, affinity):
    """Add the `guiana` lexicon entry, which merges two different colonies.

    `normalise_label` strips a nationality qualifier -- deliberately, since that is what collapses
    `TUNISIE french` onto `tunisie` -- so `British Guiana` (215,000 km2) and `French Guiana` (90,000)
    both normalise to `guiana`. An entry keyed there routes both to one polity.

    This is not an invented hazard. Clearing unrouted FAO labels, `British Guiana` was on my candidate
    list and `guiana -> Guyana` is the obvious entry to write; arm F is what stopped it. So the
    mutation IS the mistake, and every other figure the gate prints is unchanged by it -- the entry is
    well-formed, points at a real polity, and only the collision check can see the problem.
    """
    import csv as _csv
    path = os.path.join(root, "data/final/source_label_lexicon.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))
        fields = list(rows[0].keys())
    assert not any(r["normalised_form"] == "guiana" for r in rows), "`guiana` is already mapped"
    rows.append({"normalised_form": "guiana", "english_label": "Guyana",
                 "note": "selftest: merges British and French Guiana"})
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return ("added a lexicon entry for `guiana`, the normalised form shared by British Guiana "
            "(215,000 km2) and French Guiana (90,000), so both would route to one polity")


def mutate_source_files_two_territories_as_one(root, gpd, make_valid, affinity):
    """File a second, territorially different label under a polity a source already covers.

    This is the whole-and-parts shape arm G exists for, and it is not invented: FAO-1952 states
    `China` (9,736,290 km2) beside its own `China 22 provinces` (5,071,820) and `China Manchuria`
    (1,069,300), and all three route to CHN-1947-1949 -- so the published basis for that pair is the
    MEDIAN of a whole and two of its parts, 5,071,820, while the polygon actually agrees with the
    whole (0.78x).

    The mutation adds one statement, on a label the matcher already resolves, to a source group that
    has nine of them. That is deliberate: with nine editions behind it the source's consensus barely
    moves, so the divergence arm stays quiet and NO other figure this gate prints changes. Only the
    spread ceiling can see it -- which is the point, since a source quietly filing two territories
    under one polity is invisible to every per-polity total.
    """
    import csv as _csv
    path = os.path.join(root, "data/final/source_stated_areas.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))
        fields = list(rows[0].keys())
    donor = [r for r in rows if r["source"] == "iia" and r["label"].strip().lower() == "congo belge"]
    assert donor, "no `congo belge` statement to vary -- the fixture moved"
    assert not any(r["label"] == "Congo Belge" for r in rows), "`Congo Belge` already present"
    new = dict(donor[0])
    # a THIRD verbatim spelling, resolving to the same polity, carrying a plainly smaller territory
    new["label"] = "Congo Belge"
    new["stated_area_km2"] = "200000"
    rows.append(new)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return ("filed `Congo Belge` at 200,000 km2 alongside the existing `CONGO BELGE`/`congo belge` "
            "statements of about 2,385,120, so one polity's iia basis now spans two territories")


def _rewrite_label_item_corrections(root, edit):
    """Load the staged item-scoped correction table, let `edit` change its rows, write it back."""
    import csv as _csv
    path = os.path.join(root, "data/final/source_label_item_corrections.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        reader = _csv.DictReader(fh)
        fields = list(reader.fieldnames)
        rows = list(reader)
    rows = edit(rows)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def mutate_label_item_correction_wrong_polity(root, gpd, make_valid, affinity):
    """Record the wrong `polity_code` on the fao1952 `New Guinea` use-total rule (issue 675).

    The table carries BOTH a relabel (`correct_label`) and where it lands (`polity_code`), and
    the two are read by different parties: the matcher follows the label, a consumer that does
    not run the matcher reads the code. A code that no longer agrees with the label is a
    silently different answer on each side -- every field still well-formed, the target still a
    live polity -- so only a check that re-resolves the label can see it.
    """
    # TNGU-1949-1975 on purpose: it is LIVE and covers 1951, so the dead-target and span arms stay
    # quiet and only the re-resolution arm can fire -- it is also where the row sat before the fix.
    def edit(rows):
        hit = [r for r in rows if r["source_label"] == "New Guinea" and r["item"] == "use total"]
        assert hit, "the `New Guinea` use-total rule moved -- pick another rule"
        assert hit[0]["polity_code"] == "NNG-1949-1963", "unexpected target"
        hit[0]["polity_code"] = "TNGU-1949-1975"
        return rows
    _rewrite_label_item_corrections(root, edit)
    return ("recorded TNGU-1949-1975 as the target of the fao1952 `New Guinea` use-total 1951 rule, "
            "whose `Netherlands New Guinea` relabel resolves to NNG-1949-1963")


def mutate_label_item_correction_overlap(root, gpd, make_valid, affinity):
    """Stretch the pre-1895 sugar-cane rule over the post-1895 one's years.

    Two rules on one (source, label, item) whose years intersect are decided by FILE ORDER, in
    the matcher and in any consumer: the 1895-1909 rows would land on whichever rule comes first.
    Nothing else is wrong -- both targets are live, both relabels resolve -- so the overlap arm is
    the only thing that can refuse it.
    """
    def edit(rows):
        hit = [r for r in rows if r["source_label"] == "south africa" and r["item"] == "sugar cane"
               and r["year_end"] == "1894"]
        assert hit, "the pre-1895 sugar-cane rule moved -- pick another rule"
        hit[0]["year_end"] = "1900"
        return rows
    _rewrite_label_item_corrections(root, edit)
    return ("widened the mitchell `south africa` sugar-cane 1859-1894 rule to 1900, over the "
            "1895-1909 rule's years")


def mutate_panel_unit_island_beside_province(root, gpd, make_valid, affinity):
    """Route a second Canary island unit onto the Santa Cruz de Tenerife province.

    ESP-ES707 is La Palma's NUTS code. A ledger row sending it to ESP-38-1927-2025 beside the
    province's own units is the part-beside-its-whole shape: every cell both report would be
    averaged by WHEP's mean over (polity, item, unit, year), and each row on its own is well formed
    and lands on a live polity. Only the cross-unit registry can refuse it.
    """
    import csv as _csv
    path = os.path.join(root, "pipelines/agent-harness/state/routing_verdicts.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        reader = _csv.DictReader(fh)
        fields = list(reader.fieldnames)
        rows = list(reader)
    src = [r for r in rows if r["unit_id"] == "ESP-ES709"]
    assert src, "ESP-ES709 left the ledger -- pick another unit"
    clone = dict(src[0], unit_id="ESP-ES707", admin_name="ES707")
    rows.append(clone)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return "routed ESP-ES707 (La Palma island) onto ESP-38-1927-2025 beside the province's own units"


def _vnm_rice_output_rule(rows):
    hit = [r for r in rows if r["source"] == "mitchell" and r["source_label"] == "viet nam"
           and r["item"] == "rice, paddy" and r.get("unit") == "tonnes"]
    assert len(hit) == 1, "the unit-scoped Vietnam rice-output rule moved -- pick another rule"
    return hit[0]


def mutate_label_item_correction_scope_blanked(root, gpd, make_valid, affinity):
    """Blank the `unit` scope of the mitchell `viet nam` rice-output rule (issue 688).

    The scope is the whole point of that rule: the same label, item and years carry North+South
    OUTPUT (tonnes) and South-only AREA (ha). Blanked, the rule relabels the area rows onto the
    combined polity too -- and in CI, where layer B is absent, the rule count, the row count and
    every target check are unchanged, so only the pinned number of scoped rules can see it.
    """
    def edit(rows):
        _vnm_rice_output_rule(rows)["unit"] = ""
        return rows
    _rewrite_label_item_corrections(root, edit)
    return ("blanked the `unit=tonnes` scope of the mitchell `viet nam` rice-output 1955-1960 rule, "
            "so it would also move the South-only area rows")


def mutate_label_item_correction_scope_typo(root, gpd, make_valid, affinity):
    """Scope the Vietnam rice-output rule on `tonne` instead of `tonnes`.

    Scopes compare exactly, so the misspelt rule selects no row and the 6 summed rows go back to
    RVN-1954-1975. In CI nothing counts rows, so only the unit-vocabulary check refuses it.
    """
    def edit(rows):
        _vnm_rice_output_rule(rows)["unit"] = "tonne"
        return rows
    _rewrite_label_item_corrections(root, edit)
    return "misspelt the Vietnam rice-output rule's unit scope as `tonne`, which no row carries"


def mutate_label_item_correction_scoped_overlaps_unscoped(root, gpd, make_valid, affinity):
    """Add an UNSCOPED twin of the unit-scoped Vietnam rice-output rule.

    Disjoint scopes (tonnes vs ha) are allowed to share a key and years, so the overlap arm must
    skip them -- but a blank scope means ANY unit, and a twin with none selects every tonnes row the
    scoped rule does. If the disjointness test read a blank as "different", this would pass and
    file order would decide the 6 rows.
    """
    def edit(rows):
        twin = dict(_vnm_rice_output_rule(rows))
        twin["unit"] = ""
        twin["correct_label"] = "viet nam south"
        rows.append(twin)
        return rows
    _rewrite_label_item_corrections(root, edit)
    return ("added an unscoped mitchell `viet nam` rice 1955-1960 rule beside the `unit=tonnes` one, "
            "so both claim the tonnes rows")


def mutate_label_item_correction_keeps_iso3c(root, gpd, make_valid, affinity):
    """Stop clearing `iso3c` inside `matchlib.apply_label_item_corrections` (#422, #483, #312).

    Arm C resolves `correct_label` with `iso=None`, and arms E/F skip in CI because layer B is
    absent. Without offline end-to-end probes (arm G), keeping the original `iso3c` (`CHN`, `IDN`)
    on relabelled rows passes every CI check while silently routing Kwantung (#483) and Java+Madura
    (#312/#372/#443) straight back onto China and the Dutch East Indies via ISO matching.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/matchlib.py")
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    target = "        if iso_col in out.columns:\n            out.loc[m, iso_col] = None"
    assert target in text, "iso3c-clearing block in matchlib.py moved -- update mutation"
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text.replace(target, "        if False and iso_col in out.columns:\n            out.loc[m, iso_col] = None", 1))
    return ("disabled `iso3c` clearing in matchlib.apply_label_item_corrections, so relabelled "
            "rows carrying CHN/IDN iso codes fall back onto China and the Dutch East Indies")


def mutate_lexicon_entry_routes_nowhere(root, gpd, make_valid, affinity):
    """Add a lexicon entry whose English target names no polity, pushing the inert count past its
    ceiling.

    The lexicon's only purpose is to turn a source's own label into something the matcher can route,
    so an entry that resolves to nothing is inert by construction -- it cannot contribute a
    resolution, and every other number this gate prints is unchanged by it. That is what makes the
    ceiling the only thing that can notice: statements stay at 2,225, resolved pairs stay put, and no
    polygon moves.
    """
    import csv as _csv
    path = os.path.join(root, "data/final/source_label_lexicon.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))
        fields = list(rows[0].keys())
    # Reuse a label the statements actually carry, so the entry is exercised rather than ignored.
    #
    # REWRITTEN IN PLACE, not appended (2026-08-25, issue 581). This case used to APPEND a second
    # `groenland` row, which worked only because `load_lexicon` was a dict comprehension where the
    # last row silently won. Once the lexicon became year-aware, `lexicon_target` began preferring a
    # dated row and then the FIRST undated one -- so the appended row never resolved, the inert count
    # never moved, and the case failed with "does not name resolve to no polity" while a NEW arm
    # (duplicate undated entries) fired instead. The gate was right both times; the mutation had
    # stopped testing what it claimed. Overwriting keeps the entry count fixed so only the inert
    # ceiling can move.
    hit = [r for r in rows if r["normalised_form"] == "groenland"]
    assert hit, "the `groenland` entry moved -- pick another form the statements carry"
    assert hit[0]["english_label"] == "Greenland", "unexpected `groenland` target"
    hit[0]["english_label"] = "Erewhon Crown Colony"
    hit[0]["note"] = "selftest: target names no polity"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return ("retargeted the `groenland` lexicon entry to `Erewhon Crown Colony`, a target no polity "
            "carries, so the entry can never contribute a resolution")


def mutate_pre1961_site_names_dead_polity(root, gpd, make_valid, affinity):
    """Put a retired polity back into the deployed pre-1961 summary.

    NOT a synthetic hazard: it is the exact state of the repository until 2026-08-18. The R
    matcher gained its dead-status filter in issue 16, but site/pre1961/** is TRACKED and
    copied from data/compiled/pre1961, which is GITIGNORED -- so nothing regenerated it and
    the deployed files kept attributing pre-1961 production to 23 retired or superseded
    codes across 138 files (ARG-1800-2025 in 76 of them, BRA-1800-2025 in 67).

    Every gate that knows about dead rows was looking at site/polities.geojson, which is
    built from a different path and was clean the whole time.
    """
    import json
    path = os.path.join(root, "site/pre1961/summary_by_polity.json")
    if not os.path.exists(path):
        raise AssertionError("site/pre1961/summary_by_polity.json missing from the scratch repo")
    with open(path, encoding="utf-8") as fh:
        d = json.load(fh)
    if isinstance(d, dict):
        d["ARG-1800-2025"] = next(iter(d.values()))
    else:
        first = dict(d[0])
        for k, v in first.items():
            if "polity" in k.lower() and isinstance(v, str):
                first[k] = "ARG-1800-2025"
                break
        d[0] = first
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(d, fh)
    return ("put ARG-1800-2025, retired, back into the deployed pre-1961 summary, the state "
            "the site shipped in until the compiled directory was regenerated")


def mutate_enclave_overlap_grown(root, gpd, make_valid, affinity):
    """Grow Portuguese India by 3 km, so its pre-1990 overlap with India drifts past tolerance.

    Issue 197's three enclave pairs coexist only before 1990, and validate_coexisting_overlaps'
    YEARS grid starts at 1990 -- its own docstring says a new pre-1990 mis-binding is not caught.
    The ENCLAVE_PINS arm exists for exactly that window, and this proves it watches: buffering
    PTIND-1816-1961 takes the 1955 intersection 3,719.08 -> 4,580.22 km2, +23.2%.

    Nothing else objects. PTIND declares no area, so check A has nothing to compare; the polygon
    stays valid and s2-loadable; and the pair is invisible to the 1990+ slices because
    PTIND-1816-1961 ended in 1961.
    """
    g = gpd.read_file(GPKG)
    i = g.index[g.polity_code == "PTIND-1816-1961"]
    assert len(i) == 1, f"expected one PTIND-1816-1961 row, found {len(i)}"
    i = i[0]
    eq = g.to_crs("ESRI:54034")
    eq.loc[i, "geometry"] = make_valid(eq.loc[i, "geometry"].buffer(3000))
    write_gpkg(eq.to_crs(g.crs), root)
    return ("buffered PTIND-1816-1961 by 3 km, so its 1955 overlap with IND-1949-2025 grows "
            "23% past the pinned figure")


def mutate_resolved_topology_overlap_regressed(root, gpd, make_valid, affinity):
    """Buffer East Germany (F77-1949-1990) by 1 km so its repaired border with F78 overlaps again.

    F77 and F78 both end at 1990 (exclusive), so they are invisible to the YEARS = (1990..2020)
    grid in validate_coexisting_overlaps.py. The RESOLVED_TOPOLOGY_MAX_KM2 arm exists to guard
    repaired pre-1990 and subnational producer-topology pairs (issues 143 and 197) against
    regression; this mutation proves it fires when the inner-German border drifts back apart.
    """
    g = gpd.read_file(GPKG)
    i = g.index[g.polity_code == "F77-1949-1990"]
    assert len(i) == 1, f"expected one F77-1949-1990 row, found {len(i)}"
    i = i[0]
    eq = g.to_crs("ESRI:54034")
    eq.loc[i, "geometry"] = make_valid(eq.loc[i, "geometry"].buffer(1000))
    write_gpkg(eq.to_crs(g.crs), root)
    return ("buffered F77-1949-1990 by 1 km, re-introducing an inner-German border overlap "
            "with F78-1949-1990 outside the 1990+ slice window")


def mutate_avoidable_self_referential_area(root, gpd, make_valid, affinity):
    """Give a row with a PUBLISHED stated figure its own polygon's area as `stated_area_km2`.

    This is issue 195's tautology injected into `stated_area_km2`: BEC-1885-1966 has blank
    `stated_area_km2` and a published source_stated_area_basis.csv figure of 712,000 km2 (23%
    above its 578,417 km2 polygon). Copying its polygon's area into `stated_area_km2` makes check A
    compare the polygon with itself; check A2c catches it because no source corroborates that value.
    """
    g = gpd.read_file(GPKG)
    i = g.index[g.polity_code == "BEC-1885-1966"]
    assert len(i) == 1, f"expected one BEC-1885-1966 row, found {len(i)}"
    i = i[0]
    cur = g.loc[i, "stated_area_km2"]
    assert cur is None or str(cur).strip() in ("", "nan", "None"), (
        f"BEC-1885-1966 now declares stated_area_km2={cur!r}; pick another row"
    )
    g.loc[i, "stated_area_km2"] = str(g.loc[i, "polygon_area_km2"])
    write_gpkg(g, root)
    return ("gave BEC-1885-1966 its own polygon's area as stated_area_km2, so check A can only "
            "compare it against itself while an independent stated figure is already published")


def mutate_duplicate_candidate_area_drift(root, gpd, make_valid, affinity):
    """Change ONE of MWI-1964-2025's two duplicate CShapes steps in the feature index.

    This is the drift the determinism baseline predicts in prose and nothing measured:
    nine of its entries are accepted because "candidates are IDENTICAL in area, so
    order-dependence is harmless today", and each names the figure. CShapes 553 gives
    Malawi two steps containing 1964 -- 1964-1964 and 1964-2019 -- both 118,483.7 km2, so
    whichever the shapefile lists first is the same polygon either way.

    Widening one of them by 5% makes row order DECIDE the geometry. Every per-row gate
    stays quiet: the row still declares a polygon and has one, the area it declares still
    matches whichever step was picked, containment and s2 are untouched. Only the
    identical-area claim can see it, which is the point of check B.

    Not a synthetic hazard: the baseline's own note says "an upstream re-fetch that changes
    one of the duplicate steps would make them differ, silently and without a code change".
    """
    path = os.path.join(root, "data/final/polygon_feature_index.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    head = rows[0]
    cs, cf = head.index("source"), head.index("feature_id")
    c0, c1, ca = head.index("start_year"), head.index("end_year"), head.index("area_km2")
    hit = 0
    for r in rows[1:]:
        if len(r) <= ca or r[cs] != "cshapes-2.0" or str(r[cf]) != "553":
            continue
        if int(float(r[c0])) <= 1964 <= int(float(r[c1])) and hit == 0:
            r[ca] = f"{float(r[ca]) * 1.05:.2f}"
            hit += 1
    assert hit == 1, (
        f"expected one cshapes-2.0 feature 553 candidate spanning 1964, found {hit}; "
        f"pick another duplicate pair from the identical-area baseline"
    )
    with open(path, "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows(rows)
    return ("widened one of MWI-1964-2025's two duplicate 118,484 km2 steps by 5%, so which "
            "one row order picks now decides the geometry")


def mutate_order_dependent_binding(root, gpd, make_valid, affinity):
    """Set VNM-1887-1954's polygon_feature_year back to 1893, the value it shipped with.

    CShapes gwcode 815 has three steps containing 1893 and TWO of them start in 1893, so
    find_feature's tie-break cannot single one out and returns whichever the shapefile
    lists first -- a 379,848 km2 pre-Laos-transfer step, against the 326,024 recorded on
    the row. Not an invented mutation: it is the exact state of the repository before
    issue 99, and the third instance of this bug class after issues 45 and 92."""
    path = os.path.join(root, "data/final/polities_database.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    head = rows[0]
    ci, cy = head.index("polity_code"), head.index("polygon_feature_year")
    for r in rows:
        if len(r) > cy and r[ci] == "VNM-1887-1954":
            r[cy] = "1893"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows(rows)
    return "set VNM-1887-1954's polygon_feature_year to 1893, which matches three steps"


def mutate_dropped_feature_date(root, gpd, make_valid, affinity):
    """Blank F228-1920-1921's polygon_feature_date, the row's ONLY tie-breaker.

    This is the exact state of the repository before issue 100's last fix. CShapes cuts
    gwcode 365's 1920 into four steps the row can match and THREE of them start in 1920,
    so no polygon_feature_year can single one out and find_feature falls back to shapefile
    row order. The row therefore depends on `polygon_feature_date: 1920-02-02` and on
    nothing else.

    Every other gate stays quiet: the row still declares a polygon and has one, it declares
    no polygon_area_km2 for check A to compare, and the four candidates lie within 1.01x of
    each other so no magnitude or containment check would notice a swap either. That
    narrowness is the hazard, not a mitigation -- a re-fetch changes the geometry silently.

    It also proves the new mechanism is load-bearing rather than decorative: if the gate
    ignored polygon_feature_date, removing it would change nothing and this case would
    pass.
    """
    path = os.path.join(root, "data/final/polities_database.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    head = rows[0]
    ci, cd = head.index("polity_code"), head.index("polygon_feature_date")
    hit = 0
    for r in rows[1:]:
        if len(r) > cd and r[ci] == "F228-1920-1921":
            assert r[cd].strip(), "F228-1920-1921 already carries no polygon_feature_date"
            r[cd] = ""
            hit += 1
    assert hit == 1, f"expected one F228-1920-1921 row, found {hit}"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows(rows)
    return ("blanked F228-1920-1921's polygon_feature_date, leaving four CShapes steps that "
            "contain 1920 and only shapefile row order to choose between them")


def mutate_period_mismatched_binding(root, gpd, make_valid, affinity):
    """Put COG-1906-1912 back on its predecessor's CShapes step.

    The exact state of the repository before issue 124: polygon_feature_year 1900 on a row
    covering 1906-1911, selecting French Equatorial Africa's 2,234,540 km2 for a territory
    that should be 344,022 -- a 6.5x overstatement. Chosen over a synthetic mutation because
    it is what the data actually looked like, and because the row declares no
    polygon_area_km2, so no area check would object to it."""
    path = os.path.join(root, "data/final/polities_database.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    head = rows[0]
    ci, cy = head.index("polity_code"), head.index("polygon_feature_year")
    for r in rows:
        if len(r) > cy and r[ci] == "COG-1906-1912":
            r[cy] = "1900"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows(rows)
    return "set COG-1906-1912's polygon_feature_year to its predecessor's, 1900"


def mutate_spherically_degenerate_ring(root, gpd, make_valid, affinity):
    """Give one polity a ring that is VALID in the plane and self-crossing on the sphere.

    The four vertices are the REAL ones from DEU-1871-1919's ring 3, the defect issue 515
    was filed for: a quad on CShapes Europe's 0.02-degree grid whose edges 0 and 2 pass
    3.576e-15 degrees -- 4e-10 m, about one ULP -- apart. GEOS reads that as no
    intersection and calls the ring valid; s2 rounds each lon/lat onto a unit vector
    first, and after the rounding the edges cross.

    Synthetic alternatives were tried first and DO NOT WORK, which is why the real
    coordinates are used: a deliberately thin high-latitude sliver spanning 40 degrees of
    longitude is accepted by s2 at every latitude from 0 to 80. The failure is not about
    geodesic sag, so a mutation built on that theory would have passed the gate and read
    as "this gate cannot fail".

    It is also the one mutation in this file that NO OTHER GATE HERE COULD CATCH, since
    every other geometry check reasons in the plane and this geometry is planar-valid.
    """
    from shapely.geometry import MultiPolygon, Polygon

    g = gpd.read_file(GPKG)
    victim = "SWE-1800-1809"
    idx = g.index[g.polity_code == victim]
    assert len(idx) == 1, f"expected one {victim} row, found {len(idx)}"
    ring = Polygon([(10.9, 53.96), (10.86, 53.92), (10.82, 53.9), (10.9, 53.94)])
    assert ring.is_valid, "the injected ring must be GEOS-valid or it proves nothing"
    g.loc[idx[0], "geometry"] = MultiPolygon([ring])
    g.to_file(os.path.join(root, "data/final/polities_database.gpkg"), driver="GPKG")
    return (
        f"replaced {victim}'s geometry with a GEOS-valid ring whose edges 0 and 2 are "
        f"4e-10 m apart, which s2 reads as a self-crossing"
    )
def mutate_shared_polygon(root, gpd, make_valid, affinity):
    """Bind STP-1800-2025 back to CShapes 2.0 feature 411, which is Equatorial Guinea.

    Not a synthetic mutation: it is the exact state the row shipped in, and still the
    state of WHEP's embedded copy at 603 rows. Sao Tome and Principe is two islands
    250 km offshore; feature 411 is mainland Rio Muni plus Bioko. Both rows were
    therefore handed one polygon, and cell (10.25, 1.75) claimed 2.0000x its own area
    (whep#514).

    `polygon_area_km2` is blanked as well, and that is the load-bearing part. With an
    area recorded, validate_polygons check A compares 1,002 km2 against ~28,000 and
    catches it; without one it cannot compare at all, which is the 76% blind spot that
    gate's own docstring names. The defect shipped in the blind spot, so the mutation
    has to as well.

    The GeoPackage is written FRESH into `root` rather than into a staged copy. A copy
    would already contain a layer named `polities`, and `to_file` without an explicit
    layer writes one named after the FILE -- so the gate would read layer 0, see
    unmutated data, pass, and this harness would report a working gate as one that
    cannot fail. Cost half an hour to find; recorded so the next geometry case does not
    repeat it.
    """
    path = os.path.join(root, "data/final/polities_database.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    head = rows[0]
    idx = {name: head.index(name) for name in (
        "polity_code", "polygon_source", "polygon_feature_id",
        "polygon_feature_year", "polygon_status", "polygon_area_km2")}
    hit = 0
    for r in rows:
        if len(r) > max(idx.values()) and r[idx["polity_code"]] == "STP-1800-2025":
            r[idx["polygon_source"]] = "cshapes-2.0"
            r[idx["polygon_feature_id"]] = "411"
            r[idx["polygon_feature_year"]] = "1900"
            r[idx["polygon_status"]] = "assigned"
            r[idx["polygon_area_km2"]] = ""
            hit += 1
    assert hit == 1, f"expected one STP-1800-2025 row, found {hit}"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows(rows)

    g = gpd.read_file(GPKG)
    src = g.loc[g.polity_code == "GNQ-1968-2025", "geometry"].iloc[0]
    i = g.index[g.polity_code == "STP-1800-2025"][0]
    g.loc[i, "geometry"] = src
    g.to_file(os.path.join(root, "data/final/polities_database.gpkg"), driver="GPKG")
    return "gave STP-1800-2025 Equatorial Guinea's CShapes feature 411 and blanked its area"


def mutate_undocumented_source_change(root, gpd, make_valid, affinity):
    """Rebind one period of a family to a different polygon source across a large area step.

    The gate's claim is that a source change AND a big ratio together must be accounted for,
    so the injected defect is exactly that: `ISR-1948-1967` -> `ISR-1967-1979` already steps
    4.27x (20,786 -> 88,667 km2) with BOTH rows on cshapes-2.0, which the gate ignores because
    no source changes. Declaring the later row as GADM-sourced makes the same step qualify,
    with nothing in the baseline saying why.

    ONLY THE DECLARED SOURCE IS CHANGED, not the geometry -- which is the point rather than a
    shortcut. This gate reads `polygon_source` from the CSV and the areas from the GeoPackage,
    so a label-only edit is precisely the operation that turns an unexamined step into a
    published convention difference, and it is how the TUN defect was written in the first
    place: the frontmatter named one source while the page's prose described another.

    The Six-Day War is real history, so a maintainer facing this failure would answer it with
    an `EVENT:` baseline entry rather than a repair. That is the correct behaviour and does not
    weaken the case: what is being tested is that the step cannot pass UNANSWERED.
    """
    import csv

    path = os.path.join(root, "data/final/polities_database.csv")
    with open(path, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0].keys())
    hit = 0
    for r in rows:
        if r["polity_code"] == "ISR-1967-1979":
            assert r["polygon_source"] == "cshapes-2.0", (
                f"ISR-1967-1979 no longer reads cshapes-2.0 but {r['polygon_source']!r}; "
                f"pick another same-source pair with a >=1.3x step"
            )
            r["polygon_source"] = "gadm-4.1-adm0"
            hit += 1
    assert hit == 1, f"expected one ISR-1967-1979 row, found {hit}"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return "declared ISR-1967-1979 as GADM-sourced, so the 4.27x step at 1967 now crosses a source change"
def mutate_inclusive_end_year(root, gpd, make_valid, affinity):
    """Put matchlib back to reading `end_year` INCLUSIVELY, which is issue #131.

    Not a synthetic mutation either: it is the state the matcher shipped in until
    that issue. `pick_by_year` tested `start <= year <= end`, so at a transition
    year the ENDED period was a candidate and, in any family with a third
    overlapping row, it won on list position. The empty `expired` list restores
    exactly that — the candidate gather is already inclusive, and the narrowing
    step is what makes the declared convention real.

    What makes this case worth having is that NOTHING ELSE CATCHES IT. The
    mutation raises no exception, changes no schema, moves no polygon and leaves
    every count identical; both readings return a real, live, plausibly-dated
    polity, so the only observable difference is WHICH one.

    "NOTHING ELSE CATCHES IT" was measured when crosscheck_matchers compared the
    two matchers at each area's MIDPOINT year alone and therefore never asked
    about a boundary. Since issue 16 that gate probes each mapping's FIRST and
    LAST year too, and it does now catch this mutation: 52 disagreements against
    the 9 baselined, plus 5 fixture failures. This case is kept anyway, aimed at
    validate_year_semantics, because that gate names the convention itself while
    crosscheck reports the symptom -- and the second reading of a defect is worth
    having when the first is a baselined comparison that a future entry could
    absorb.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/matchlib.py")
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    target = "expired = [r for r in cands if not covers(r[3], r[4], year) and r[3] != year]"
    assert target in text, "matchlib.pick_by_year no longer narrows by expiry"
    text = text.replace(target, "expired = []")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return (
        "made matchlib.pick_by_year read end_year inclusively again, so a period "
        "that has ended still competes for its own boundary year"
    )


def mutate_inclusive_alias_end_year(root, gpd, make_valid, affinity):
    """Put matchlib's ALIAS path back to reading the target's `end_year` inclusively.

    The other half of issue #131, and the half that survived the first fix.
    `assign()` tested `rec[3] <= year <= rec[4]` — the INCLUSIVE reading of the
    exclusive field — for EVERY alias, including blanket ones that carry no year
    bound at all. Where an alias writes `year_end` down, honouring it is a
    deliberate deference to a human decision; where it does not, there is no
    decision and the exclusive convention simply leaks in through the alias path.

    Measured on the registry: 219 of 903 rules can reach their target's
    `end_year`; 200 declare it and 19 do not. This mutation restores the state in
    which all 219 were honoured alike.

    Like the polity-side case, nothing else catches it: the mutation raises no
    exception, moves no polygon, changes no count, and returns a real live polity
    — just the one that ended that year instead of the one that started it.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/matchlib.py")
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    target = (
        "                    and (covers(rec[3], rec[4], year)\n"
        "                         or (ALIAS_YEAR_END_INCLUSIVE\n"
        "                             and year == rec[4] and alias_rule[\"y1\"] == year)):"
    )
    assert target in text, "matchlib.assign no longer guards the alias boundary year"
    text = text.replace(target, "                    and rec[3] <= year <= rec[4]:")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return (
        "made matchlib.assign honour every alias at its target's end_year, "
        "including blanket aliases that never claimed that year"
    )


def mutate_entrepot_flag_dropped(root, gpd, make_valid, affinity):
    """Demote the one recorded entrepôt flow back to `production` in state, and leave the
    published file as it was.

    This is the pre-issue-14 world exactly: the IIA's green coffee under `djibouti` sits in
    the data as if French Somaliland grew 14,114 t/yr of it, and every production aggregate
    sums it beside Ethiopia's own crop. Nothing else in this repository can see it — the
    alias is right, the polity is right, the polygon is right, the row counts are unchanged.
    The ONLY thing that distinguishes a transit volume from an output is this flag, so the
    mutation removes it in the direction that matters: a flag DISAPPEARING is a double count
    coming back, which is why the check reports removals by name rather than just "stale".

    Direction matters for a second reason: the writer regenerates on demand, so if the case
    mutated the published file instead, a reader could dismiss it as "just rerun the
    writer". Mutating STATE makes the published file the thing that is wrong.
    """
    import csv as _csv

    path = os.path.join(
        root, "pipelines/polity-autoimprove/state/source_conventions.csv"
    )
    with open(path, encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))
        fields = list(rows[0].keys())
    hit = 0
    for r in rows:
        if r.get("flow_type") and r["flow_type"] != "production":
            r["flow_type"] = "production"
            r["origin_iso3"] = ""
            hit += 1
    assert hit, "no non-production flow left in source_conventions.csv to demote"
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = _csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (
        f"demoted {hit} recorded non-production flow(s) to `production` in state without "
        f"republishing, so the published flags claim an exclusion state no longer recorded"
    )


def mutate_member_bound_to_a_siblings_polygon(root, gpd, make_valid, affinity):
    """Give one AEF constituent a SIBLING constituent's polygon, so the four parts no
    longer sum to the federation they compose.

    This is the defect class `composed_union` recipes keep producing here, reproduced in the
    one place a sum can see it. IDN-JVM-1949-1951 declared four GADM ids of which one was
    North Sulawesi, 1,500 km away, while three Java provinces were missing; SER-1918-1945 and
    CAN-1800-1866 had the same shape. Every per-row gate passed on all three: the geometry is
    valid, s2-loadable, inside its continent, the right SIZE ORDER for its family, and its
    row declares a polygon and has one. What contradicted them was the OTHER number the page
    carried -- the total -- which only a sum against the enumerated members can use.

    Chad is swapped in for Middle Congo rather than something absurd because it must stay
    inside AEF: that keeps containment (check B) quiet and leaves the sum as the only signal,
    which is the point of the case. 343,962 km2 becomes 1,271,822, so the four parts reach
    1.372x the federation polygon.
    """
    g = gpd.read_file(GPKG)
    i = g.index[g.polity_code == "COG-1919-1960"][0]
    tcd = g[g.polity_code == "TCD-1919-1960"].iloc[0].geometry
    g.loc[i, "geometry"] = make_valid(tcd)
    write_gpkg(g, root)
    return (
        "bound COG-1919-1960 to TCD-1919-1960's polygon, so AEF's four constituents sum to "
        "1.372x the federation while every one of them stays inside it"
    )


def mutate_dead_status_exclusion_dropped(root, gpd, make_valid, affinity):
    """Empty matchlib's DEAD_STATUS, so retired and superseded polities compete for data.

    THIS CASE EXISTS BECAUSE THE FILE ABOVE SAID IT COULD NOT. The prose recorded
    crosscheck_matchers as honestly uncovered, on the reasoning that both matchers read
    the same alias registry so mutating the registry moves both identically. That
    reasoning is sound and still is; what it missed is that the gate does not only
    compare the two matchers against each other. Since issue 16 it also pins a golden
    FIXTURE of routing decisions to expected polity codes, and a fixture has no second
    party to move in step with it.

    The mutation is one token — `DEAD_STATUS = ()` — and it is the state matchlib shipped
    in before the exclusion was added. Its effect is not subtle and is not local:
    ARG-1800-2025 (retired) and BRA-1800-2025 (superseded) each span 1800-2025 as
    `national`, so restored to their families they outrank every live successor at every
    year. Measured on the 874-probe FAOSTAT set the mutation raises disagreements from
    the 9 baselined to 49 -- 40 new, across 10 areas (7, 9, 21, 23, 33, 72, 84, 101, 103,
    248) -- and breaks 2 of the 19 fixture cases: 'Argentina' 1900 answers ARG-1800-2025,
    the retired row, and 'Hungary' 1938 answers HUN-1920-1938 because a dead row rejoining
    the HUN family changes which candidate the tie-break reaches.

    The R side is why this invariant needs a guard at all. faostat-era-matching/match.R
    and matchlib both filtered dead rows; pre1961-matching/match.R did not, and routed
    15,526 of 124,508 rows onto 24 dead polities before issue 16.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/matchlib.py")
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    target = '    DEAD_STATUS = ("retired", "superseded")'
    assert target in text, "matchlib no longer declares DEAD_STATUS"
    text = text.replace(target, "    DEAD_STATUS = ()")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return (
        "emptied matchlib.Matcher.DEAD_STATUS, so retired and superseded polities are "
        "matchable again and their all-years `national` rows outrank live successors"
    )


def mutate_half_open_alias_bound(root, gpd, make_valid, affinity):
    """Put back the defect where an alias bounded only ABOVE matched every year.

    `match_alias_rule` decides whether a rule carries a year bound at all before it tests
    the year. That test used to read `ru["y0"] is not None` — the LOWER bound alone — so a
    rule with a blank `year_start` and a real `year_end` was classified as blanket and
    skipped the year check entirely. One published alias is
    `italy | iia | (blank) | 1860 -> SAR-1800-1860`, which meant IIA data labelled "italy"
    resolved to the Kingdom of Sardinia in the year 2000.

    THIS IS THE CASE THAT ARGUES FOR THE NEW GATE, because it was measured against the old
    one: with this exact mutation applied, `crosscheck_matchers.py` PASSES — agreement
    matches its baseline exactly and all 19 of its golden routes still resolve — while
    validate_matcher_fixture fails and names SAR-1960-2025, the later period its synthetic
    family carries precisely so the regression cannot hide behind the fall-through.

    The mutation is one clause, and the fixture is what makes it visible: the fixture's
    `old kingdom` rule is bounded above at 1860, and asked about the year 2000 a correct
    matcher must refuse rather than answer from a family it was never routed to.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/matchlib.py")
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    target = '            bounded = ru["y0"] is not None or ru["y1"] is not None'
    assert target in text, "matchlib.match_alias_rule no longer classifies rules by bound"
    text = text.replace(target, '            bounded = ru["y0"] is not None', 1)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return (
        "keyed matchlib's alias `bounded` test on year_start alone, so a rule bounded only "
        "above skips the year check and matches every year"
    )


def mutate_pre1961_crosswalk_claims_transition_year(root, gpd, make_valid, affinity):
    """Let the pre-1961 matcher's crosswalk keep Canada one year past CAN-1886-1949's end.

    THIS CASE COVERS THE THIRD MATCHER, which until issue 16's second half was checked
    only by grepping its source for two status words. `pipelines/pre1961-matching/match.R`
    cannot run in CI -- no R toolchain, an 18 MB input under data/external and a GITIGNORED
    19 MB output -- so crosscheck_matchers reads its decisions from the committed crosswalk
    `write_r_crosswalk.py` publishes, one row per run of years over which R's answer is
    constant.

    The mutation is the defect that shape exists to catch, and it is the same off-by-one
    the FAOSTAT arm baselines four times: a run's INCLUSIVE `year_end` set equal to its
    target's EXCLUSIVE `end_year`, so it claims the transition year its own target
    excludes. Canada's run ends 1948 against CAN-1886-1949; pushing it to 1949 makes the
    crosswalk answer CAN-1886-1949 for a year matchlib gives to CAN-1949-2025.

    It also proves the boundary probing is real and not decorative. The gate probes
    {first, midpoint, last} of every run: only the LAST-year probe can see this, and
    before the boundary years were added (the first half of issue 16) the midpoint reading
    would have compared 1917 and reported agreement.
    """
    path = os.path.join(root, "pipelines/pre1961-matching/state/r_crosswalk.csv")
    with open(path, encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    header, body = rows[0], rows[1:]
    col = {name: i for i, name in enumerate(header)}
    hits = [
        r for r in body
        if r[col["polity_code"]] == "CAN-1886-1949" and r[col["year_end"]] == "1948"
    ]
    assert hits, "the pre-1961 crosswalk no longer carries Canada's 1886-1948 run"
    for r in hits:
        r[col["year_end"]] = "1949"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh, lineterminator="\n").writerows([header, *body])
    return (
        "extended the pre-1961 crosswalk's Canada run to 1949, the transition year "
        "CAN-1886-1949's exclusive end_year hands to CAN-1949-2025"
    )


def mutate_arearevision_second_coincidental_agreement(root, gpd, make_valid, affinity):
    """Give a SECOND polity both verdicts, so one of its agreements is coincidental.

    DZA-1919-1962 is the live case and is understood: `ALGERIE` 1921->1932 spans it while `algerie`
    1913->1929 "agrees" with it -- one scope change seen through two edition year-pairs, where the
    1919 boundary explains neither. That pairing is the only signal in this table distinguishing a
    boundary that EXPLAINS a revision from one that merely sits inside the interval.

    The mutation moves `roumanie`'s year_before from 1913 to 1921, putting both its years inside
    ROU-1920-1940, and sets the verdict the span now implies. Every other arm stays quiet by
    construction: the areas and step_pct are untouched (arm A), the new verdict is exactly the one
    the span requires (arm B), the years still ascend, and the (label, footnote, source, years) key
    stays unique (arm D). Only the both-verdicts pairing changes.
    """
    import csv as _csv
    path = os.path.join(root, "pipelines/polity-autoimprove/state/area_revision_boundaries.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))
        fields = list(rows[0].keys())
    hit = [r for r in rows if r["label"] == "roumanie"]
    assert hit, "the `roumanie` row moved -- pick another ROU row"
    assert hit[0]["verdict"] == "our_boundary_falls_between", "unexpected starting verdict"
    assert hit[0]["polity_code"] == "ROU-1920-1940", "unexpected polity"
    hit[0]["year_before"] = "1921"
    hit[0]["verdict"] = "one_polity_spans_the_revision"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return ("moved `roumanie` inside ROU-1920-1940 so that polity now carries BOTH verdicts, making "
            "its surviving agreement corroborate by accident rather than by explaining the revision")


def mutate_arearevision_verdict_contradicts_span(root, gpd, make_valid, affinity):
    """Flip a revision's verdict so it contradicts its own polity span.

    `area_revision_boundaries.csv` has two halves and the verdict IS the finding (issue 503): either our
    period boundary falls between the source's two figures, which corroborates the periodisation from
    data rather than from historical reading, or one polity spans the revision and is asserting a
    constant territory the source contradicts in its own area column.

    Because the verdict is a written field beside the span it describes, nothing but a gate stops the two
    disagreeing -- and a row claiming `our_boundary_falls_between` while one polity covers both figures
    would hide exactly the case the table exists to surface. The mutation takes an agreeing row and
    relabels it as spanning, leaving the years, the areas, the step and the polity bounds untouched, so
    only the arm deriving the verdict from the span can see it.

    It picks the agreeing row with the largest step, so the case does not depend on which labels happen
    to resolve when the lexicon changes.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/area_revision_boundaries.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    cands = [r for r in rows if r["verdict"] == "our_boundary_falls_between"]
    if not cands:
        raise AssertionError("no revision currently agrees with a period boundary, so there is nothing "
                             "to relabel and the case would pass vacuously")
    hit = max(cands, key=lambda r: float(r["step_pct"]))
    hit["verdict"] = "one_polity_spans_the_revision"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"{hit['label']} relabelled as spanning, though {hit['polity_code']} "
            f"({hit['polity_start']}-{hit['polity_end']}) has a boundary inside "
            f"{hit['year_before']}-{hit['year_after']}")


def mutate_atomicwrite_mkstemp_loses_cleanup(root, gpd, make_valid, affinity):
    """Strip the unlink handler from an atomic writer, leaving it able to leak its temp file.

    An atomic writer that raises between `mkstemp` and `os.replace` loses nothing -- the destination is
    untouched -- so this is easy to dismiss. What it leaves behind is a half-written `.tmp` in
    `pipelines/polity-autoimprove/state/`, which is TRACKED, one `git add -A` from being committed as
    though it were a state table.

    Nine tools were in that shape until 2026-08-20, and the trigger is mundane: `csv.DictWriter` raises
    on a key absent from `fieldnames`, so adding a column to the rows and forgetting the field list both
    loses the write and leaks the file. That is how it was found -- 17_constant_runs.py gained two
    columns, DictWriter raised, and the orphan surfaced in `git status` while staging an unrelated
    commit (issue 503).

    The mutation removes only the `if os.path.exists(tmp): os.unlink(tmp)` body, leaving the `try` and
    the `raise` in place, so the file still parses and still re-raises -- the failure is invisible to
    every other arm and to any test that only checks the happy path.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/25_same_polity_overlaps.py")
    with open(path, encoding="utf-8") as fh:
        src = fh.read()
    needle = ("    except BaseException:\n"
              "        if os.path.exists(tmp):\n"
              "            os.unlink(tmp)\n"
              "        raise")
    if needle not in src:
        raise AssertionError("25_same_polity_overlaps.py no longer carries the unlink handler in the expected "
                             "shape, so this mutation would silently do nothing")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(src.replace(needle, "    except BaseException:\n        raise", 1))
    return "25_same_polity_overlaps.py's atomic writer can now leak its temp file on any write error"


def mutate_arearevision_footnote_split_collapsed(root, gpd, make_valid, affinity):
    """Add a second row for the same label and years, differing only by footnote.

    A label string does not always identify a reporting unit. `INDE BRITANNIQUE:` carries 2,646,259 km2
    footnoted `british` and 2,012,967 footnoted `india indigenous states` at the SAME data year -- the
    directly administered provinces and the princely states, summing exactly to the 4,659,226 total.
    Keyed on the label alone they read as two estimates of one territory and the 31% gap between them as
    a revision, reported against whatever polity the label routes to (issue 503).

    That label is the only same-year collision in the file today and its spread is under the screen's
    50% floor, so nothing false was ever published -- the protection was a threshold coincidence rather
    than a design, which is why the generator keys on the footnote and this arm exists.

    The mutation duplicates a row with a different footnote, which is exactly the shape the generator
    would produce if it went back to keying on the label. Every other field is a copy, so the
    arithmetic, verdict, exclusion and corroboration arms all stay quiet.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/area_revision_boundaries.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    if "footnote" not in fields:
        raise AssertionError("the table has no footnote column, so the unit cannot be keyed on it and "
                             "this case would pass vacuously")
    dup = dict(rows[0])
    dup["footnote"] = "british"
    rows.append(dup)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"added a second {rows[0]['label']} row differing only by footnote, as keying on the label "
            f"alone would produce")

def mutate_territorybasis_write_guard_removed(root, gpd, make_valid, affinity):
    """Strip 04_territory_basis.py's refusal, restoring the silent destructive write of issue 573.

    Two of that script's inputs are untracked, and when one is absent the column it feeds does not
    go missing -- it COLLAPSES to a constant. Writing then publishes the collapse over real values
    and exits 0. Measured 2026-09-01: `priority_review` 116 True -> 27 True, 89 flags deleted, and
    `pipelines/footnote-territory-extraction/validate_proposals.py` reads that column.

    The tool's own `--check` cannot see it. The same absent input makes the check SKIP the column,
    so it is green exactly where it cannot look -- which is why the protection has to be a refusal
    at the write and why removing it must fail something.

    The mutation deletes only the guard block, leaving the write, the `_VOLATILE` map and every
    other line intact, so the module still parses and still runs. Nothing else in the harness can
    see it: no data file changes, and the tool exits 0 either way -- the difference is only whether
    it exits 0 having written a collapse or refused to.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/04_territory_basis.py")
    with open(path, encoding="utf-8") as fh:
        src = fh.read()
    start = "if _missing and os.path.exists(_DEST)"
    end = "out.to_csv(_DEST, index=False)"
    if start not in src or end not in src:
        raise AssertionError("04_territory_basis.py no longer carries the write guard and the write "
                             "in the expected shape, so this mutation would silently do nothing")
    i, j = src.index(start), src.index(end)
    if i > j:
        raise AssertionError("the guard already follows the write, which is the defect itself")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(src[:i] + src[j:])
    return "04_territory_basis.py can now overwrite priority_review with its collapsed value, exit 0"


def mutate_layerb_panel_env_split(root, gpd, make_valid, affinity):
    """Make one tool read only one spelling of the panel's environment variable.

    The panel is located by an environment variable, and there were TWO of them: WHEP_LAYERB in
    01_match_and_findings.py and extdata.py, WHEP_LAYER_B in the other 17 tools. Neither name
    redirected the whole pipeline, so pointing it at a different panel left stage 01 -- which
    produces the matched_rows.parquet everything downstream consumes -- matching against one panel
    while the analysis stages measured another. Silent whenever both paths exist (issue 629).

    The mutation drops the second spelling from extdata.py, leaving valid Python that still
    resolves a panel path -- `os.environ.get(NAME)` with one argument simply returns None and falls
    through to the default. So nothing errors, nothing else in the harness changes, and the tool
    keeps working on any machine that sets neither variable, which is every CI machine. It is
    visible only to an arm that asks whether the readers AGREE about where the panel is.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/extdata.py")
    with open(path, encoding="utf-8") as fh:
        src = fh.read()
    needle = '    os.environ.get("WHEP_LAYER_B")\n    or os.environ.get("WHEP_LAYERB")\n'
    if needle not in src:
        raise AssertionError("extdata.py no longer resolves the panel from both spellings in the "
                             "expected shape, so this mutation would silently do nothing")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(src.replace(needle, '    os.environ.get("WHEP_LAYERB")\n', 1))
    return "extdata.py now reads only WHEP_LAYERB, so WHEP_LAYER_B redirects the pipeline past it"


def mutate_containment_edge_dropped(root, gpd, make_valid, affinity):
    """Drop one subnational polity's containment edge, restoring the parent-in-the-name pattern.

    The edge set (whep#51) replaces parents encoded in name strings -- "Burundi (within
    Ruanda-Urundi)" -- which no consumer can read. What makes that a vocabulary rather than a habit
    is coverage: every subnational polity must state what contains it. Without that arm a new
    subnational row lands with its parent in its title and nothing fails.

    The mutation removes one member's edge from the emitted table. The file stays valid CSV, every
    remaining edge still names real polities and still sits inside both spans, and the interval
    checks stay quiet -- so arms A-D and F pass and only the coverage arm can see it. That is the
    shape of the failure it exists for: the table looks well-formed and has quietly stopped being
    the answer to "what contains this".
    """
    import csv as _csv

    path = os.path.join(root, "data/final/polity_containment.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))
    if not rows:
        raise AssertionError("polity_containment.csv is empty, so this mutation would trip the "
                             "liveness arm instead of the coverage arm")
    db_path = os.path.join(root, "data/final/polities_database.csv")
    with open(db_path, newline="", encoding="utf-8") as fh:
        subnational = {
            r["polity_code"]
            for r in _csv.DictReader(fh)
            if r.get("polity_type") == "subnational"
        }
    victim = next(
        (r["member_code"] for r in rows if r["member_code"] in subnational),
        None,
    )
    if victim is None:
        raise AssertionError("no subnational member found in polity_containment.csv")
    kept = [r for r in rows if r["member_code"] != victim]
    if len(kept) == len(rows):
        raise AssertionError("no row matched the victim member; the mutation would do nothing")
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=list(rows[0].keys()), lineterminator="\n")
        w.writeheader(); w.writerows(kept)
    return f"{victim} no longer states what contains it, with the table otherwise well-formed"


def mutate_part_edged_beside_its_aggregate(root, gpd, make_valid, affinity):
    """Put Piemonte back directly under Italy, beside the Piemonte-with-Valle-d'Aosta aggregate.

    This is the defect that was in the table until 2026-09-24, reproduced: ITA-21-1970-2025 was
    declared inside ITA-1919-2025 next to ITA-PVA-1861-2025, which already holds 99.99% of it, so
    summing Italy's members counted 25,271 km2 twice. Every edge is individually valid -- real codes,
    inside both spans, every subnational row covered -- so validate_polity_containment passes it,
    and only a check that compares edges AGAINST EACH OTHER can see it.
    """
    import csv as _csv

    path = os.path.join(root, "data/final/polity_containment.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))
    hit = [r for r in rows
           if r["member_code"] == "ITA-21-1970-2025" and r["container_code"] == "ITA-PVA-1861-2025"]
    if len(hit) != 1:
        raise AssertionError("ITA-21-1970-2025 -> ITA-PVA-1861-2025 edge not found once; the "
                             "mutation would do nothing")
    hit[0]["container_code"] = "ITA-1947-2025"
    tmp = path + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=list(rows[0].keys()), lineterminator="\n")
        w.writeheader(); w.writerows(rows)
    os.replace(tmp, path)
    return ("re-edged ITA-21-1970-2025 onto ITA-1947-2025, beside ITA-PVA-1861-2025 which "
            "contains it")

def mutate_routed_unit_loses_its_alias(root, gpd, make_valid, affinity):
    """Narrow one routed unit's alias so part of its routed span resolves to nothing.

    Routing has two halves written by different tools: the harness picks the polity and writes the
    page, apply_verdicts appends the alias that actually sends the source's rows there. Neither
    checks the other, so a unit can carry a verdict, a page and a live polity while its label
    resolves to nothing -- which is how USA-CALIFORNIA lost 34,452 valued rows, and how Braganca
    lost 109 data years when seven sibling districts were re-spanned and it was not.

    The mutation pushes one alias's `year_start` forward. The file stays valid CSV, the rule still
    names a real polity, still sits inside its span and still carries a plausible range, so every
    other alias check stays quiet -- and the years it stopped covering are years the ledger still
    says belong to that polity. That is the shape of the failure: nothing is malformed, and the
    data simply stops arriving.
    """
    import csv as _csv
    import json as _json

    _csv.field_size_limit(sys.maxsize)
    ledger = os.path.join(root, "pipelines/agent-harness/state/routing_verdicts.csv")
    path = os.path.join(root, "data/final/label_alias_map.csv")

    # the polities the ledger says carry a routed segment, and the label each unit reports under
    targets = {}
    with open(ledger, newline="", encoding="utf-8") as fh:
        for r in _csv.DictReader(fh):
            raw = (r.get("coverage_json") or "").strip()
            if not raw:
                continue
            try:
                parsed = _json.loads(raw)
            except ValueError:
                continue
            segs = parsed.get("segments", []) if isinstance(parsed, dict) else parsed
            if not any(x.get("disposition") in ("matched", "proposed") for x in segs):
                continue
            code = (r.get("page_polity_code") or r.get("matched_polity_code") or "").strip()
            if code:
                targets.setdefault(code, set()).update({r["unit_id"], r.get("admin_name") or ""})

    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))

    victim = None
    for r in sorted(rows, key=lambda x: (x["source_label"], x["source"])):
        if r["polity_code"] not in targets or r["source_label"] not in targets[r["polity_code"]]:
            continue
        try:
            lo, hi = int(r["year_start"]), int(r["year_end"])
        except ValueError:
            continue
        if hi - lo >= 20:
            victim = r
            break
    if victim is None:
        raise AssertionError("no routed unit has an alias wide enough to narrow; the mutation "
                             "would do nothing and the case would pass for the wrong reason")

    was = victim["year_start"]
    victim["year_start"] = str(int(was) + 20)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=list(rows[0].keys()), lineterminator="\n")
        w.writeheader(); w.writerows(rows)
    return (f"{victim['source_label']!r} -> {victim['polity_code']} now starts at "
            f"{victim['year_start']} instead of {was}, so 20 routed years resolve to nothing")

def mutate_coverage_target_never_minted(root, gpd, make_valid, affinity):
    """Point one coverage segment at a polity code that was never minted.

    Each segment in the harness ledger may name the polity its years route to, and for
    `back_cast` the schema requires it. Nothing resolved that field, so 43 segments named codes
    that do not exist -- an agent writing the reporting unit's own id ('BRA-TOCANTINS'), or
    minting a plausible code from a territory name ('FRA-BASRHIN-1919-2025', where the real row
    is FRA-67-1919-2025). Neither is a typo a reader would catch, and every downstream report
    keys on the polity table, where they simply do not appear.

    The mutation rewrites one segment's target to a well-formed code that is absent from the
    table. The ledger stays valid CSV, the coverage still tiles the unit's span, every
    disposition is still legal and the years are untouched -- so only a check that resolves the
    field against the polity table can see it.
    """
    import csv as _csv
    import json as _json

    _csv.field_size_limit(sys.maxsize)
    path = os.path.join(root, "pipelines/agent-harness/state/routing_verdicts.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))

    victim = None
    for r in rows:
        raw = (r.get("coverage_json") or "").strip()
        if not raw:
            continue
        try:
            parsed = _json.loads(raw)
        except ValueError:
            continue
        segs = parsed.get("segments", []) if isinstance(parsed, dict) else parsed
        for s in segs:
            if (s.get("polity_code") or "").strip():
                s["polity_code"] = "NEVERMINTED-1900-2000"
                r["coverage_json"] = _json.dumps(segs, ensure_ascii=False)
                victim = r["unit_id"]
                break
        if victim:
            break
    if victim is None:
        raise AssertionError("no coverage segment names a polity, so the mutation would do "
                             "nothing and the case would pass for the wrong reason")

    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=list(rows[0].keys()), lineterminator="\n")
        w.writeheader(); w.writerows(rows)
    return (f"{victim}'s coverage now routes to 'NEVERMINTED-1900-2000', a well-formed code "
            f"absent from the polity table, with the ledger otherwise intact")

def mutate_matched_segment_points_at_container(root, gpd, make_valid, affinity):
    """Re-point one subnational unit's `matched` segment at its own container.

    `matched` asserts the source OBSERVED that territory. Point it at the container and the
    assertion is false, with a consequence that is not cosmetic: the data lands on the container,
    which already receives its own national labels. ITA-1919-2025 carries 'italy', 'Italy' from
    faostat and 'ltaly' from fao1952, and five Italian NUTS regions each hold a `matched` segment
    naming it -- so executing those as aliases would put five regions and the country on one
    polity, which the WHEP R package then collapses with mean(value).

    The mutation takes a segment already matched to a same-territory polity and re-points it at a
    much larger one. Every disposition stays legal, the coverage still tiles the span, the target
    is still a live polity, and the years are untouched -- so only a check that compares the two
    territories' AREAS can see it. polity_type cannot: NSW-1800-1901 is typed `national` and is
    exactly New South Wales.
    """
    import csv as _csv
    import json as _json

    _csv.field_size_limit(sys.maxsize)
    path = os.path.join(root, "pipelines/agent-harness/state/routing_verdicts.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))

    g = gpd.read_file(GPKG)
    area = {}
    for _, r in g.to_crs("ESRI:54034").iterrows():
        if r.geometry is not None and not r.geometry.is_empty:
            area[r["polity_code"]] = r.geometry.area / 1e6
    biggest = max(area, key=area.get)

    victim = None
    for r in rows:
        raw = (r.get("coverage_json") or "").strip()
        if not raw:
            continue
        try:
            parsed = _json.loads(raw)
        except ValueError:
            continue
        segs = parsed.get("segments", []) if isinstance(parsed, dict) else parsed
        page = (r.get("page_polity_code") or "").strip()
        if page not in area:
            continue
        for s in segs:
            if s.get("disposition") != "matched":
                continue
            if area[biggest] / area[page] <= 3.0:
                continue
            # ONLY re-point a segment that currently PASSES. Re-pointing one of the 25 already
            # baselined as container matches makes its baseline key go stale, so the gate fails
            # on the wrong arm -- "baseline no longer matches" rather than "names a polity far
            # larger" -- and the case then reports the right exit code for the wrong reason.
            current = (s.get("polity_code") or "").strip()
            if current not in area or area[current] / area[page] > 3.0:
                continue
            s["polity_code"] = biggest
            r["coverage_json"] = _json.dumps(segs, ensure_ascii=False)
            victim = (r["unit_id"], page)
            break
        if victim:
            break
    if victim is None:
        raise AssertionError("no matched segment could be re-pointed at a larger polity, so the "
                             "mutation would do nothing and the case would pass for the wrong "
                             "reason")

    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=list(rows[0].keys()), lineterminator="\n")
        w.writeheader(); w.writerows(rows)
    return (f"{victim[0]}'s matched segment now names {biggest} instead of a polity the size of "
            f"{victim[1]}, with every disposition still legal")

def _read_ledger(root):
    import csv as _csv
    _csv.field_size_limit(sys.maxsize)
    path = os.path.join(root, "pipelines/agent-harness/state/routing_verdicts.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        return path, list(_csv.DictReader(fh))


def _write_rows(path, rows):
    import csv as _csv
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=list(rows[0].keys()), lineterminator="\n")
        w.writeheader(); w.writerows(rows)


def mutate_back_cast_segment_points_at_container(root, gpd, make_valid, affinity):
    """Re-point one subnational unit's `back_cast` segment at a container.

    The gate measured only `matched` until 2026-09-24, and 12 `back_cast` segments over five units
    (CHL-AP, CHL-AR, COL-AMAZONAS, COL-GUAINIA, ITA-ITF6) sat in the ledger naming the national row
    at 10-44x the unit's area. A back_cast is a reconstruction FOR the unit's territory, so its
    target is that territory's polity. The mutation takes a back_cast segment that currently names
    the unit's own polity and re-points it at the largest polygon: the disposition stays legal, the
    target is live, the years are untouched -- only the area ratio can see it.
    """
    import json as _json
    path, rows = _read_ledger(root)
    g = gpd.read_file(GPKG).to_crs("ESRI:54034")
    area = {r["polity_code"]: r.geometry.area / 1e6 for _, r in g.iterrows()
            if r.geometry is not None and not r.geometry.is_empty}
    biggest = max(area, key=area.get)
    victim = None
    for r in rows:
        page = (r.get("page_polity_code") or "").strip()
        raw = (r.get("coverage_json") or "").strip()
        if page not in area or not raw:
            continue
        segs = _json.loads(raw)
        for sg in segs:
            if sg.get("disposition") == "back_cast" and sg.get("polity_code") == page:
                sg["polity_code"] = biggest
                r["coverage_json"] = _json.dumps(segs, sort_keys=True)
                victim = r["unit_id"]
                break
        if victim:
            break
    if victim is None:
        raise AssertionError("no back_cast segment names its unit's own polity; the mutation "
                             "would do nothing and the case would pass for the wrong reason")
    _write_rows(path, rows)
    return f"{victim}'s back_cast segment now names {biggest} instead of the unit's own polity"


def mutate_ledger_coverage_unparseable(root, gpd, make_valid, affinity):
    """Truncate one subnational unit's coverage_json so it no longer parses.

    The gate used to `continue` past a coverage it could not parse, so a corrupted ledger row was
    simply not measured and the gate still printed PASS. It now counts each kind of skip and pins
    the counts, and this is the cheapest skip to cause.
    """
    import csv as _csv
    path, rows = _read_ledger(root)
    with open(CSV, newline="", encoding="utf-8") as fh:
        sub_codes = {r["polity_code"] for r in _csv.DictReader(fh)
                     if r.get("polity_type") == "subnational"}
    for r in rows:
        if (r.get("page_polity_code") or "").strip() in sub_codes and r.get("coverage_json"):
            r["coverage_json"] = r["coverage_json"][: len(r["coverage_json"]) // 2]
            _write_rows(path, rows)
            return f"{r['unit_id']}'s coverage_json truncated to half, so it no longer parses"
    raise AssertionError("no subnational ledger row carries a coverage_json")


def mutate_routing_ledger_removed(root, gpd, make_valid, affinity):
    """Delete the committed routing ledger from the scratch checkout.

    The gate used to print `SKIP: ... absent` and exit 0, so a checkout that lost the file it
    measures passed. The ledger is committed; its absence is a broken checkout.
    """
    os.remove(os.path.join(root, "pipelines/agent-harness/state/routing_verdicts.csv"))
    return "pipelines/agent-harness/state/routing_verdicts.csv deleted from the checkout"


def mutate_composition_overlap_key_dropped(root, gpd, make_valid, affinity):
    """Drop one alias-derivable row from the committed composition_overlaps.csv.

    CI used to run 19_composition_overlaps.py in REPORT mode, which exits 0 whatever it finds, and
    the table went stale when the Manchuria reroute added 12 CHN/MAN keys nobody regenerated. The
    `--check-keys` mode recomputes the pairs the alias map alone produces; a row reached only by an
    alias on both sides -- source `(any)`, two wildcard rules -- is one it must find.
    """
    import csv as _csv
    path = os.path.join(root, "pipelines/polity-autoimprove/state/composition_overlaps.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))
    for i, r in enumerate(rows):
        if r["source"] == "(any)":
            del rows[i]
            _write_rows(path, rows)
            return f"row {r['whole_code']} <- {r['part_code']} (any) removed from the table"
    raise AssertionError("no `(any)` row in composition_overlaps.csv to drop")


def mutate_back_cast_onto_era_container(root, gpd, make_valid, affinity):
    """Re-point one `back_cast` segment at the era's national row, which spans its years.

    derive_aliases.py reported such a segment as `back_cast_inside` and still passed --check, so 12
    of them sat in the ledger naming a container the registry does not route. It now blocks.
    """
    import csv as _csv
    import json as _json
    path, rows = _read_ledger(root)
    with open(CSV, newline="", encoding="utf-8") as fh:
        pols = [r for r in _csv.DictReader(fh)
                if r["wiki_status"] not in ("retired", "superseded")]
    by_code = {r["polity_code"]: r for r in pols}
    for r in rows:
        raw = (r.get("coverage_json") or "").strip()
        if not raw:
            continue
        segs = _json.loads(raw)
        for sg in segs:
            t = by_code.get((sg.get("polity_code") or "").strip())
            if sg.get("disposition") != "back_cast" or t is None:
                continue
            lo, hi = int(sg["start_year"]), int(sg["end_year"])
            nat = sorted(p["polity_code"] for p in pols
                         if p["iso3_code"] == t["iso3_code"] and p["polity_type"] == "national"
                         and int(p["start_year"]) <= lo and hi < int(p["end_year"]))
            if nat:
                sg["polity_code"] = nat[0]
                r["coverage_json"] = _json.dumps(segs, sort_keys=True)
                _write_rows(path, rows)
                return (f"{r['unit_id']} back_cast {lo}-{hi} now names {nat[0]}, the national "
                        f"row that already spans those years")
    raise AssertionError("no back_cast segment has a national row spanning its years")


def mutate_back_cast_alias_reaches_into_target(root, gpd, make_valid, affinity):
    """Extend one `back_cast` alias row to end in its target's first year.

    A back_cast row is exempt from the before-target check because every year it routes predates
    the polity. That exemption is sound only if the row ENDS before the target begins, which held
    for every row but nothing pinned.
    """
    import csv as _csv
    path = os.path.join(root, "pipelines/polity-autoimprove/state/applied_aliases.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))
    with open(CSV, newline="", encoding="utf-8") as fh:
        start = {r["polity_code"]: r["start_year"] for r in _csv.DictReader(fh)}
    for r in rows:
        if (r.get("disposition") or "").strip() == "back_cast" and r["polity_code"] in start:
            r["year_end"] = start[r["polity_code"]]
            with open(path, "w", newline="", encoding="utf-8") as fh:
                w = _csv.DictWriter(fh, fieldnames=list(rows[0].keys()), lineterminator="\r\n")
                w.writeheader(); w.writerows(rows)
            return (f"back_cast alias {r['source_label']!r} now ends {r['year_end']}, the year "
                    f"{r['polity_code']} begins")
    raise AssertionError("no back_cast alias row to extend")


# --- the alias `indicator` scope (2026-09-25) -------------------------------------------------
# The registry row the first cases below edit: the panel's CHL-LL under its unit id, 1976-2023, the
# unit the scope was added for (crops on Los Lagos + Los Rios, landuse and livestock on Los Lagos).
# Since 2026-09-25 that key IS split (five scoped rules), so the cases take its `area` rule and the
# mutations are the mistakes an edit of a real split could make. The unannounced-split case needs a
# key that is NOT yet split, and uses CHL-LR's.
_SCOPE_FIELDS_NOTE = "registry rows written before `indicator` existed lack the field"


def _rewrite_registry(root, edit):
    import csv as _csv
    path = os.path.join(root, "pipelines/polity-autoimprove/state/applied_aliases.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rdr = _csv.DictReader(fh)
        fields = list(rdr.fieldnames)
        rows = list(rdr)
    assert "indicator" in fields, "the registry has no `indicator` column -- " + _SCOPE_FIELDS_NOTE
    rows = edit(rows)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=fields, lineterminator="\r\n")
        w.writeheader()
        w.writerows({f: (r.get(f) or "") for f in fields} for r in rows)


def _chl_ll_row(rows):
    hit = [r for r in rows if r["source_label"] == "CHL-LL" and r["source"] == "whep-lab-latam"
           and r["year_start"] == "1976" and (r.get("indicator") or "") == "area"]
    assert len(hit) == 1, "the CHL-LL whep-lab-latam 1976 `area` alias moved -- pick another row"
    return hit[0]


def mutate_alias_scope_beside_unscoped(root, gpd, make_valid, affinity):
    """Add an UNSCOPED twin of CHL-LL's `area`-scoped 1976-2023 rule.

    The tempting reading is "the blank rule is the default and the scoped one the exception", and
    a consumer implementing no precedence would then meet two rules for every crop row and take
    whichever it reached first. Blank means ANY indicator, so the two claim the same rows.
    """
    def edit(rows):
        twin = dict(_chl_ll_row(rows))
        twin["indicator"] = ""
        rows.append(twin)
        return rows
    _rewrite_registry(root, edit)
    return "added an unscoped twin beside CHL-LL's `area`-scoped whep-lab-latam 1976-2023 rule"


def mutate_alias_scope_typo(root, gpd, make_valid, affinity):
    """Scope CHL-LL's rule on `crops`, which is not a panel indicator.

    Scopes compare exactly, so the rule selects no row and CHL-LL routes nowhere for 1976-2023. In
    CI the panel is absent and nothing counts rows, so only the pinned vocabulary refuses it.
    """
    def edit(rows):
        _chl_ll_row(rows)["indicator"] = "crops"
        return rows
    _rewrite_registry(root, edit)
    return "scoped CHL-LL's whep-lab-latam 1976-2023 `area` rule on `crops`, which no panel row carries"


def mutate_alias_scope_on_layer_b_slug(root, gpd, make_valid, affinity):
    """Scope a fao1952 rule on `area`.

    Layer B's `indicator` is a table id, not a panel indicator, and matchlib skips every scoped
    rule -- so the rule would stop routing its label in layer B while reading as a narrowing.
    """
    def edit(rows):
        hit = [r for r in rows if r["source"] == "fao1952"]
        assert hit, "no fao1952 alias to scope"
        hit[0]["indicator"] = "area"
        return rows
    _rewrite_registry(root, edit)
    return "scoped the first fao1952 alias on `area`, a source with no panel indicator"


def mutate_alias_scope_split_unannounced(root, gpd, make_valid, affinity):
    """Replace CHL-LR's unscoped 2007-2023 rule by five DISJOINT scoped rules, one per indicator.

    This is the correct shape of a split, so checks 7 and 8 pass it: no two of the rules can claim
    one row. What must still fail is the pin -- a split the count does not announce reaches a WHEP
    consumer that was only told about the pinned ones. Only the count can see that. (CHL-LL was the
    target until its own split was published on 2026-09-25; CHL-LR's key is not split.)
    """
    def edit(rows):
        hit = [r for r in rows if r["source_label"] == "CHL-LR" and r["source"] == "whep-lab-latam"
               and r["year_start"] == "2007" and not (r.get("indicator") or "")]
        assert len(hit) == 1, "the CHL-LR whep-lab-latam 2007 alias moved -- pick another row"
        base = hit[0]
        rows.remove(base)
        for ind in ("area", "production", "yield", "livestock_stock", "landuse"):
            r = dict(base)
            r["indicator"] = ind
            rows.append(r)
        return rows
    _rewrite_registry(root, edit)
    return "split CHL-LR's whep-lab-latam 2007-2023 rule into five disjoint indicator-scoped rules"


def mutate_stale_iso_exempt(root, gpd, make_valid, affinity):
    """Retire an EXEMPT polity (ICN-1800-2025) so its exemption becomes stale."""
    import csv as _csv
    path = os.path.join(root, "data/final/polities_database.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))
        fields = list(rows[0].keys())
    hit = [r for r in rows if r["polity_code"] == "ICN-1800-2025"]
    assert hit, "ICN-1800-2025 is gone -- pick another EXEMPT row"
    hit[0]["wiki_status"] = "retired"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return "retired EXEMPT polity ICN-1800-2025 so its validate_iso_codes EXEMPT entry is stale"


def mutate_duplicate_alias_row(root, gpd, make_valid, affinity):
    """Duplicate an existing alias row in applied_aliases.csv."""
    def edit(rows):
        rows.append(dict(rows[0]))
        return rows
    _rewrite_registry(root, edit)
    return "duplicated row 1 in applied_aliases.csv"


def _write_ci_skip_log(root, names):
    log = os.path.join(root, "ci-skips.log")
    with open(log, "w", encoding="utf-8") as fh:
        fh.write("".join(f"{n}\n" for n in names))
    with open(os.path.join(root, ENV_OVERRIDES), "w", encoding="utf-8") as fh:
        json.dump({"WHEP_CI_SKIP_LOG": log}, fh)


_CI_SKIP_ALLOWLIST = ("write_feature_index.py", "44_border_stability.py",
                      "08_source_stated_areas.py")


def mutate_unlisted_ci_skip(root, gpd, make_valid, affinity):
    """A fourth tool logs a CI skip. Its step is green; it verified nothing."""
    _write_ci_skip_log(root, _CI_SKIP_ALLOWLIST + ("new_tool.py",))
    return "the CI skip log records new_tool.py beside the three allowlisted tools"


def mutate_allowlisted_ci_skip_went_silent(root, gpd, make_valid, affinity):
    """One allowlisted tool no longer logs its skip -- it lost the token, or its input reached CI."""
    _write_ci_skip_log(root, _CI_SKIP_ALLOWLIST[1:])
    return f"the CI skip log no longer records {_CI_SKIP_ALLOWLIST[0]}"


def mutate_tool_declares_ci_skip(root, gpd, make_valid, affinity):
    """A new tool prints the CI-skip token without being allowlisted (the static arm)."""
    token = "SKIP-IN" + "-CI:"   # split so this file's source does not carry the token
    with open(os.path.join(root, "scripts", "write_new_thing.py"), "w", encoding="utf-8") as fh:
        fh.write(f'print("{token} inputs absent")\n')
    return "scripts/write_new_thing.py prints the CI-skip token and is not allowlisted"


def mutate_blank_alias_routes_panel_unit_abroad(root, gpd, make_valid, affinity):
    """Key one BLANK-source alias on a panel unit's name and point it at another country.

    'Formosa' (any source) -> TWN-1895-1945 was written for Federico-Tena's 'Formosa (Taiwan)'
    and, having no source, also routed Argentina's ARG-FORMOSA (11,284 valued panel rows,
    1900-1945) to Japanese Taiwan, until 2026-09-24. The name is carried by one panel country
    only, so validate_name_labels_single_country.py cannot see the shape. The mutation re-creates
    it generically: the first unit name in the names table, aliased with no source to a live
    national polity of a different iso3 than the unit's.
    """
    import csv as _csv

    names = os.path.join(root, "pipelines/agent-harness/state/panel_unit_names.csv")
    path = os.path.join(root, "data/final/label_alias_map.csv")
    with open(names, newline="", encoding="utf-8") as fh:
        unit = next(_csv.DictReader(fh))
    iso = unit["unit_id"].split("-")[0]
    with open(CSV, newline="", encoding="utf-8") as fh:
        pols = [r for r in _csv.DictReader(fh)
                if r["polity_type"] == "national" and r["iso3_code"]
                and r["iso3_code"] != iso and not r["successor"]
                and r["wiki_status"] not in ("retired", "superseded")]
    target = sorted(pols, key=lambda r: r["polity_code"])[0]["polity_code"]

    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))
    new = {k: "" for k in rows[0]}
    new.update(source_label=unit["admin_name"], source="", year_start="1960",
               year_end="1970", polity_code=target, confidence="high")
    rows.append(new)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=list(rows[0].keys()), lineterminator="\n")
        w.writeheader(); w.writerows(rows)
    return (f"{unit['admin_name']!r} (any source) now routes to {target}, while it is the name "
            f"of panel unit {unit['unit_id']} in {iso}")


def mutate_name_label_shared_across_countries(root, gpd, make_valid, affinity):
    """Key one alias on a unit NAME that reporting units in two countries share.

    Routing resolves a panel unit by its id OR its name, so a rule keyed on a bare name applies
    to every unit carrying that name. 'Santa Cruz' -> ARG-SANTACRUZ-* also caught Bolivia's
    BOL-SANTACRUZ (7,164 valued rows) until 2026-09-24. The mutation re-creates that shape
    generically: it takes a name the ledger records for units in two countries and aliases it
    to one of them. The row is well-formed, names a live polity inside its span, and the unit
    it was written for still resolves correctly -- so no per-label check can see it.
    """
    import collections as _collections
    import csv as _csv

    _csv.field_size_limit(sys.maxsize)
    ledger = os.path.join(root, "pipelines/agent-harness/state/routing_verdicts.csv")
    path = os.path.join(root, "data/final/label_alias_map.csv")

    by_name = _collections.defaultdict(dict)
    with open(ledger, newline="", encoding="utf-8") as fh:
        for r in _csv.DictReader(fh):
            code = (r.get("page_polity_code") or r.get("matched_polity_code") or "").strip()
            if r.get("admin_name") and code:
                by_name[r["admin_name"]].setdefault(r["country"], code)
    shared = sorted(n for n, c in by_name.items() if len(c) > 1)
    if not shared:
        raise AssertionError("the ledger records no name shared across countries; the mutation "
                             "would do nothing and the case would pass for the wrong reason")
    name = shared[0]
    country, code = sorted(by_name[name].items())[0]

    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))
    new = {k: "" for k in rows[0]}
    new.update(source_label=name, source="juan-subnational", year_start="1960",
               year_end="1970", polity_code=code, confidence="high")
    rows.append(new)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=list(rows[0].keys()), lineterminator="\n")
        w.writeheader(); w.writerows(rows)
    return (f"{name!r} (juan-subnational) now routes to {code}, the {country} unit, while "
            f"units in {len(by_name[name])} countries carry that name")


def mutate_registered_union_part_edged_beside_union(root, gpd, make_valid, affinity):
    """Put Chile's Biobio region back directly under Chile, beside its registered union CHL-BINB.

    Reproduces issue #740: CHL-BI-1976-2025 and CHL-BINB-1976-2025 are registered as a partition
    pair in polity_composition.csv, so the old polity_composition.csv exemption in
    validate_containment_sibling_overlaps.py silently let all 10 Chilean union/part pairs
    (59.55 Mha overlap) sit side by side under CHL-1902-2025 while the ITA-21/ITA-PVA case (not in
    polity_composition.csv) stayed green. Under WP-P3, union parts must edge member -> union ->
    container even when registered in polity_composition.csv.
    """
    import csv as _csv

    path = os.path.join(root, "data/final/polity_containment.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))
    hit = [
        r
        for r in rows
        if r["member_code"] == "CHL-BI-1976-2025"
        and r["container_code"] == "CHL-BINB-1976-2025"
    ]
    if len(hit) != 1:
        raise AssertionError(
            "CHL-BI-1976-2025 -> CHL-BINB-1976-2025 edge not found once; the mutation would do "
            "nothing"
        )
    hit[0]["container_code"] = "CHL-1902-2025"
    tmp = path + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=list(rows[0].keys()), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, path)
    return (
        "re-edged CHL-BI-1976-2025 onto CHL-1902-2025, beside its registered union "
        "CHL-BINB-1976-2025 (#740)"
    )


CASES = (
    (
        "validate_composition_sums.py",
        mutate_member_bound_to_a_siblings_polygon,
        'A AEF-1910-1960: its 4 declared parts sum to',
        "a member bound to a sibling's polygon, which no per-row check can see because "
        "every property of the geometry is fine — only the parts-sum-to-the-whole identity "
        "contradicts it",
    ),
    (
        "validate_source_change_steps.py",
        mutate_undocumented_source_change,
        "ISR-1948-1967 -> ISR-1967-1979",
        "an area step at a boundary where the polygon SOURCE also changes and nothing says "
        "which of the two produced it — the shape of the 3.55x Tunisia artefact",
    ),
    (
        "validate_polygon_period_fit.py",
        mutate_period_mismatched_binding,
        "COG-1906-1912",
        "a polygon bound to a step from outside the period its row covers",
    ),
    (
        "validate_schema_contract.py",
        mutate_renamed_column,
        "observed_rows",
        "a renamed column, which every reader sees as None rather than as an error",
    ),
    (
        "validate_layer_b_column_guard.py",
        mutate_unrenamed_layer_b_column,
        'build.R: reads layer B',
        "a layer-B read that keeps the column named `polity_code`, which holds lowercase ISO "
        "codes, so the obvious join returns zero rows and no error",
    ),
    (
        "validate_matcher_orphan_guard.py",
        mutate_retargeted_map_to_dead_polity,
        "CAN-1886-1948",
        "a matcher crosswalk still pointing at the polity code a re-span retired, which every "
        "consumer resolves by lookup and therefore routes NOWHERE without raising",
    ),
    (
        "validate_polygon_binding_determinism.py",
        mutate_order_dependent_binding,
        "VNM-1887-1954",
        "a polygon binding whose feature is chosen by shapefile row order",
    ),
    (
        "validate_polygon_binding_determinism.py",
        mutate_dropped_feature_date,
        "F228-1920-1921",
        "a binding whose only tie-breaker is a full DATE -- three CShapes steps start in its "
        "single year -- with that date removed, so row order decides again",
    ),
    (
        "validate_atomic_state_writes.py",
        mutate_atomicwrite_mkstemp_loses_cleanup,
        "no try/except that unlinks",
        "an atomic writer stripped of its unlink handler, so a DictWriter error leaves a half-written "
        ".tmp in a tracked state directory -- the try and the raise are left in place, so the module "
        "still parses and still re-raises and only the mkstemp arm can see it",
    ),
    (
        "validate_area_revision_boundaries.py",
        mutate_arearevision_footnote_split_collapsed,
        "differing only by footnote",
        "two rows for one label and year pair separated only by footnote -- the shape a generator keyed "
        "on the label alone produces, where the princely states and the directly administered provinces "
        "read as two estimates of one territory",
    ),
    (
        "validate_area_revision_boundaries.py",
        mutate_arearevision_second_coincidental_agreement,
        "corroborating by accident",
        "a second polity carrying both verdicts — the same revision seen through two edition "
        "year-pairs, where the agreeing row corroborates by accident of which years its edition "
        "tabulates rather than because the boundary explains the step",
    ),
    (
        "validate_area_revision_boundaries.py",
        mutate_arearevision_verdict_contradicts_span,
        "must follow from the span",
        "a revision whose verdict claims one polity spans it while that polity's own bounds put a "
        "boundary between the source's two figures -- hiding the case the table exists to surface, "
        "with the years, areas, step and bounds all left intact",
    ),
    (
        "validate_atomic_state_writes.py",
        mutate_ledger_write_untruncated_to_atomic,
        "truncates applied_aliases.csv",
        "a truncating `to_csv` write targeting `applied_aliases.csv` through a constant binding -- "
        "so only an AST-based sweep resolving module constants catches it",
    ),
    (
        "validate_same_polity_overlaps.py",
        mutate_overlap_code_not_a_polity,
        "is not a polity in",
        "an overlap row pointing at a code no polity has — the arm that catches this shipped DEAD, "
        "guarded on a filename this repo does not contain, so the gate ran green while checking "
        "nothing; the mutation leaves every other signal quiet so only that arm can see it",
    ),
    (
        "validate_same_polity_overlaps.py",
        mutate_overlap_shrunk_below_floor,
        "under the floor of",
        "a parent/child claim on three shared cells, keeping its direction and arithmetic intact, "
        "so only the floor that makes direction meaningful stands between the table and issue "
        "355's refuted string test",
    ),
    (
        "validate_period_straddles.py",
        mutate_period_straddle_dead_polity,
        "regenerate period_straddles.csv",
        "a superseded polity code (MAR-1911-1958) left in period_straddles.csv after a border "
        "split — the exact staleness that slipped past CI after #762",
    ),
    (
        "validate_period_straddles.py",
        mutate_period_straddle_unbacked_zero_coverage,
        "no disposition=back_cast alias",
        "a period average covering 0 years of its polity with internally consistent arithmetic and "
        "no WP-P5 back_cast alias backing it (issue #310)",
    ),
    (
        "validate_composition_sums.py",
        mutate_overlap_cells_raised,
        "cells are present on BOTH sides",
        "a pair declared `separate_series` whose measured shared-cell count has risen above zero, "
        "so a real double count sits behind a disposition that says a sum is safe",
    ),
    (
        "validate_period_gaps.py",
        mutate_short_period_gap,
        "AFG-1800-1892",
        "a year covered by no period of its family — a matcher gets NO answer and either drops the "
        "row or falls back to a neighbour that did not hold the territory",
    ),
    (
        "validate_constants.py",
        mutate_matcher_dead_status_drifts,
        "DEAD_STATUS disagrees",
        "one of six copies of a load-bearing constant drifting — the scripts and the matcher are "
        "independent programs with no shared module, so nothing else compares them",
    ),
    (
        "validate_citations.py",
        mutate_citation_anchor_no_heading_produces,
        "arg-1899-1902",
        "a citation whose anchor no heading produces — the markdown is well-formed and the source "
        "file exists, so it reads as evidence while pointing at nothing",
    ),
    (
        "validate_succession_geography.py",
        mutate_succession_link_crosses_a_continent,
        "NWR-1900-1905",
        "a succession link naming a real, live polity on the wrong continent — indistinguishable "
        "from a correct link to every check that only asks whether the target exists",
    ),
    (
        "validate_polygon_validity.py",
        mutate_self_intersecting_polygon,
        "ABW-1800-2025",
        "an invalid geometry, which does not raise but makes `contains`, `intersects` and `area` "
        "unreliable — so it silently weakens validate_spatial_containment and validate_family_areas",
    ),
    (
        "validate_cross_family_names.py",
        mutate_cross_family_name_duplicate,
        "AEF-1910-1960",
        "one territory under two prefixes sharing a name over overlapping years — invisible to "
        "validate_period_overlaps, which only compares within a prefix",
    ),
    (
        "validate_iso_collisions.py",
        mutate_new_iso_collision,
        "AMI-1946-1953",
        "a historical polity newly sharing its modern country's ISO code over overlapping years — "
        "by design for 59 existing pairs, so only growth of the set distinguishes a mistake",
    ),
    (
        "validate_unranged_aliases.py",
        mutate_alias_loses_its_upper_bound,
        "Abyssinia",
        "an alias that can still fire after its target polity ended — structural, so it is caught "
        "whether or not data happens to fall in the exposed years",
    ),
    (
        "validate_iso_codes.py",
        mutate_live_polity_advertises_a_non_iso_code,
        "ABW-1800-2025",
        "a live polity advertising a non-ISO value in the field consumers join on — reachable by "
        "polity code but not by country code, and nothing else in the repo notices",
    ),
    (
        "validate_cow_codes.py",
        mutate_new_cow_code_collision,
        "AMI-1946-1953",
        "a mis-typed COW code, which is indistinguishable from the 29 deliberate metropole/colony "
        "shares except by being NEW — so only a baselined set can tell them apart",
    ),
    (
        "validate_cow_codes.py",
        mutate_cow_code_of_another_country,
        "IDN-1800-1889",
        "a polity carrying another country's COW code on a superseded row -- the collision check "
        "skips dead rows and the polygon pipeline never reads the column (issue 653)",
    ),
    (
        "validate_stated_areas.py",
        mutate_lexicon_year_ranges_overlap,
        "OVERLAPPING year ranges",
        "two dated lexicon rows for one form whose ranges overlap on different targets — both are "
        "well-formed and both resolve, so which one wins depends on file order",
    ),
    (
        "validate_stated_areas.py",
        mutate_lexicon_entry_on_a_colliding_form,
        "routes both to one polity",
        "a lexicon entry on a normalised form that merges two different colonies — well-formed, "
        "pointing at a real polity, and invisible to every other figure the gate prints",
    ),
    (
        "validate_panel_units_shared_polity.py",
        mutate_panel_unit_island_beside_province,
        "both route to ESP-38-1927-2025",
        "an island unit routed onto its province beside the province's own unit -- each row well "
        "formed and live, every shared cell averaged across two territories",
    ),
    (
        "validate_label_item_corrections.py",
        mutate_label_item_correction_wrong_polity,
        "the relabel and the published polity_code disagree",
        "an item-scoped correction whose recorded polity no longer matches where its relabel "
        "resolves — the matcher and a consumer reading the code would route the rows differently",
    ),
    (
        "validate_label_item_corrections.py",
        mutate_label_item_correction_overlap,
        "file order would decide",
        "two item-scoped corrections on one label and item whose years overlap, so file order and "
        "not a rule decides where the shared years land",
    ),
    (
        "validate_label_item_corrections.py",
        mutate_label_item_correction_scope_blanked,
        "a scope was blanked",
        "a unit-scoped correction whose scope is blanked, so it also relabels the rows the scope "
        "exists to leave alone -- every rule and row count unchanged in CI",
    ),
    (
        "validate_label_item_corrections.py",
        mutate_label_item_correction_scope_typo,
        "the rule would select no row",
        "a unit scope misspelt so that it matches no layer-B row, sending the rule's rows back to "
        "the territory it moves them off",
    ),
    (
        "validate_label_item_corrections.py",
        mutate_label_item_correction_scoped_overlaps_unscoped,
        "file order would decide",
        "a scoped and an unscoped correction on one key and years: a blank scope means any unit, "
        "so the two claim the same rows",
    ),
    (
        "validate_label_item_corrections.py",
        mutate_label_item_correction_keeps_iso3c,
        "offline probe",
        "apply_label_item_corrections stopped clearing iso3c on relabelled rows, so Kwantung "
        "(#483) and Indonesia Java+Madura (#312) silently route back onto CHN/IDN via ISO",
    ),
    (
        "validate_stated_areas.py",
        mutate_source_files_two_territories_as_one,
        "collapse raw labels whose stated areas differ",
        "a source filing two territorially different labels under one polity — the published basis "
        "then picks one value out of a whole and its parts, and no per-polity total can show it",
    ),
    (
        "validate_stated_areas.py",
        mutate_lexicon_entry_routes_nowhere,
        "resolve to no polity",
        "a lexicon entry whose target routes nowhere — inert by construction, and invisible in every "
        "other figure this gate prints, so only the ceiling on inert targets can catch it",
    ),
    (
        "validate_site_outputs.py",
        mutate_pre1961_site_names_dead_polity,
        "ARG-1800-2025",
        "deployed pre-1961 data attributed to a retired polity, in the tracked directory that "
        "is copied from a gitignored one and so does not heal when the matcher is fixed",
    ),
    (
        "validate_coexisting_overlaps.py",
        mutate_enclave_overlap_grown,
        'ENCLAVE PIN IND-1949-2025 / PTIND-1816-1961 @1955 now measures',
        "a pre-1990 enclave double claim that grew, in the window this gate's year grid does "
        "not reach and where the enclave declares no area for check A to notice",
    ),
    (
        "validate_coexisting_overlaps.py",
        mutate_resolved_topology_overlap_regressed,
        'RESOLVED TOPOLOGY F77-1949-1990 / F78-1949-1990 now overlaps',
        "a repaired pre-1990 producer-topology border overlap (F77/F78) regressing outside "
        "the 1990+ year grid, guarded by RESOLVED_TOPOLOGY_MAX_KM2 (issues 143 and 197)",
    ),
    (
        "validate_area_convention.py",
        mutate_declared_areas_switch_to_geodesic,
        "no longer track the WGS84 geodesic convention",
        "published polygon_area_km2 recomputed on spherical s2 instead of WGS84 geodesic — each "
        "figure stays plausible while every published value silently shifts onto the sphere",
    ),
    (
        "validate_polygons.py",
        mutate_subfloor_assigned_area_diverges,
        "the claim is untested rather than true",
        "an `assigned` claim on a polygon under check A's size floor that the row's own stated "
        "area contradicts — the band issue 570 measured the bias in, where nothing compares them",
    ),
    (
        "validate_polygons.py",
        mutate_avoidable_self_referential_area,
        "BEC-1885-1966",
        "a stated area copied from the row's own geometry where an independent source figure was "
        "available, so check A is reduced to comparing the polygon with itself",
    ),
    (
        "validate_polygon_binding_determinism.py",
        mutate_duplicate_candidate_area_drift,
        "MWI-1964-2025",
        "a baselined duplicate pair that has stopped being duplicate, so an entry accepted "
        "as harmless now hides a binding that row order decides",
    ),
    (
        "audit_family_shadowing.py",
        mutate_pinned_disjoint_overlap,
        'FAIL  IDN-OTH-1949-1951 / NNG-1949-1963: intersect',
        "two live rows claiming the same ground, the defect eduaguilera/whep#514 reports",
    ),
    (
        "audit_family_shadowing.py",
        mutate_shadowing_twin,
        "FRA-1820-1860",
        "family ordering, not polity_type, would decide which polity a label matches",
    ),
    (
        "validate_spatial_containment.py",
        mutate_disjoint_successor,
        "FRA-1871-1919",
        "a polygon bound to the wrong feature, detectable only by position",
    ),
    (
        "validate_family_areas.py",
        mutate_shrunk_successor,
        "FRA-1871-1919",
        "a polygon bound to a smaller feature inside the right territory",
    ),
    (
        "validate_spherical_edges.py",
        mutate_collapsed_planar_border,
        "USA-1959-2025's rendering of the 49th parallel",
        "a straight treaty border stored sparsely, which a spherical consumer "
        "renders 92 km off line while every conservation check still passes",
    ),
    (
        "validate_references.py",
        mutate_title_period_contradiction,
        "fra-1919-2025",
        "a page heading claiming a period its row does not cover, which contradicts "
        "the database while naming no code at all",
    ),
    (
        "validate_references.py",
        mutate_live_link_into_superseded_row,
        "fra-1800-1919.md",
        "a live Predecessor: line linking a superseded row's page -- the page exists, so the "
        "broken-link check is satisfied, and a reader following the chain lands on a row the "
        "database no longer uses",
    ),
    (
        "validate_polygon_status_prose.py",
        mutate_polygon_headline_denies_its_binding,
        "fra-1919-2025",
        "a polygon-status headline saying 'Not yet assigned' on a page whose frontmatter binds a "
        "polygon -- the shape ~320 pages were left in when bulk commits changed only frontmatter",
    ),
    (
        "validate_code_year_agreement.py",
        mutate_code_year_disagreement,
        "FRA-1800-1860",
        "a code whose embedded years contradict its own columns",
    ),
    (
        "validate_subunit_codes.py",
        mutate_spelled_out_subunit_code,
        "ARG-MENDOZA-1853-2025",
        "a subnational code spelled out from a panel unit id, which also reuses a code the "
        "published rename table says is retired",
    ),
    (
        "validate_alias_year_coverage.py",
        mutate_alias_past_the_ceiling,
        "Andorra",
        "an alias claiming a year past its target's span, in the one place the gate's "
        "open-ended exclusion could have hidden it",
    ),
    (
        "validate_alias_chain_overlaps.py",
        mutate_touching_alias_chain,
        "kenya",
        "consecutive aliases for one label both covering a year",
    ),
    (
        "validate_live_name_ambiguity.py",
        mutate_name_collision,
        "norway",
        "two live polities sharing a name and a year, so the name resolves to neither",
    ),
    (
        "validate_dissolved_iso_codes.py",
        mutate_dissolved_iso_blanked,
        "F248-1947-1991",
        "a dissolved state left with no iso3_code, so it belongs to no ISO family and a "
        "consumer holding its 3166-3 code reaches nothing",
    ),
    (
        "validate_local_iso_codes.py",
        mutate_new_iso_code,
        "ZZQ",
        "an unreviewed iso3_code value, which changes what an ISO-keyed join matches",
    ),
    (
        "validate_page_depth.py",
        mutate_page_back_to_a_stub,
        "FRA-1919-2025",
        "a data-receiving polity documented only by a CSV-derived stub, which the "
        "verification pipeline would then read as evidence",
    ),
    (
        "validate_declared_sources.py",
        mutate_polygon_source_names_a_status,
        "names no source in scripts/sources.yaml",
        "a status word written into `polygon_source` — non-empty so no missing-field check fires, "
        "not a `sources:` slug so no registration arm reaches it, and the row declares no polygon "
        "so every geometry arm skips it",
    ),
    (
        "validate_declared_sources.py",
        mutate_unregistered_declared_source,
        "biger-1996",
        "a page declaring a source slug that resolves to no record, which reads as the "
        "most-cited source in the database and opens nothing",
    ),
    (
        "validate_aliases.py",
        mutate_alias_to_dead_polity,
        "AGO-1816-2025",
        "an alias routing data to a polity that must never receive it",
    ),
    (
        "write_manifest.py",
        mutate_polity_without_regenerating_manifest,
        "stale",
        "a published contract that no longer matches the database it describes",
    ),
    (
        "write_source_flow_flags.py",
        mutate_entrepot_flag_dropped,
        "iia|djibouti|coffee, green",
        "an entrepôt series silently readmitted as production, which double-counts "
        "Ethiopia's coffee and is invisible to every other check",
    ),
    (
        "build_database.py",
        mutate_wiki_without_rebuilding,
        "FRA-1919-2025",
        "a wiki edit that never reached the database derived from it",
    ),
    (
        "validate_reporting_areas.py",
        mutate_double_claimed_component,
        "FRO",
        "one territory claimed by two aggregates, which double-counts it",
    ),
    (
        "validate_order_decided_families.py",
        mutate_untyped_national,
        "ORDER DECIDES",
        "an overlapping ISO family losing its only `national` member, so list position "
        "silently becomes the route",
    ),
    (
        "validate_registry_unmapped.py",
        mutate_unmapped_area_that_has_a_polity,
        "area 270",
        "an area listed as having no polity while its polity exists, so its data keeps resolving to ROW",
    ),
    (
        "validate_map_area_year.py",
        mutate_map_year_end_past_coverage,
        "year_end past coverage",
        "a map row claiming a reporting year its polity does not cover, which the exclusive/inclusive collision makes easy to write",
    ),
    (
        "validate_map_area_year.py",
        mutate_map_handover_year_claimed_by_nobody,
        'handover in area 101: IDN-1949-1963 maps through 1961',
        "a handover year claimed by NEITHER polity, the direction the ambiguity and "
        "past-coverage arms are both blind to — one answer too few looks like nothing at all",
    ),
    (
        "validate_map_era_scope.py",
        mutate_observed_area_backdated_before_the_reporting_era,
        '-> AFG-1919-2025 starts 1919, before the reporting era',
        "an observed area backdated past 1961, so the map asserts a polity for years FAOSTAT "
        "never reported — the guess the consumer was making with ISO3 prefixes, moved upstream "
        "where it stops looking like a guess",
    ),
    (
        "validate_polygons.py",
        mutate_area_read_off_its_own_polygon,
        'is above the pinned ceiling of',
        "an independent stated_area_km2 overwritten with its own polygon's measurement, which silences check A",
    ),
    (
        "validate_polygons.py",
        mutate_declared_area_loses_its_provenance,
        "(expected 'geodesic_wgs84')",
        "a polygonal row whose polygon_area_source is blank instead of 'geodesic_wgs84'",
    ),
    (
        "validate_polygons.py",
        mutate_measured_area_goes_stale,
        "-- run scripts/build_database.py --sync-attributes",
        "a published geodesic polygon_area_km2 that no longer matches its geometry",
    ),
    (
        "validate_polygons.py",
        mutate_copied_area_relabelled_independent,
        "A figure within 0.1% of its own polygon is not evidence",
        "a polygon-copied area written into stated_area_km2 with no corroborating source",
    ),
    (
        "validate_polygons.py",
        mutate_unassigned_row_carries_polygon_area,
        "(expected blank)",
        "a geometry-less (unassigned) row carrying a non-blank polygon_area_km2",
    ),
    (
        "validate_simplification_loss.py",
        mutate_oversimplified_archipelago,
        "MDV-1800-2025",
        "an archipelago thinned by the build's own simplification pass, which makes "
        "`polygon_area_km2` unfillable and which check A skips by construction",
    ),
    (
        "validate_site_outputs.py",
        mutate_site_readme_copy_drifts,
        "site/wiki/README.md differs",
        "the built copy of the schema README diverging from wiki/README.md — it documents what every "
        "polity page means, and no page, count or geometry changes when it drifts",
    ),
    (
        "validate_site_outputs.py",
        mutate_site_page_copy_drifts,
        "differ from",
        "a built wiki page copy that no longer matches its source — the page still parses and "
        "still passes the citation gate, so only a byte comparison against the repository sees it",
    ),
    (
        "validate_site_outputs.py",
        mutate_site_shows_withdrawn,
        "ARG-1800-2025",
        "a withdrawn polity drawn on the built map when site/build_wiki.sh drops its DEAD filter",
    ),
    (
        "validate_site_outputs.py",
        mutate_site_tracks_generated_output,
        "tracked in git, e.g. site/polities.csv",
        "a generated site output force-added back into git in violation of WP-P6",
    ),
    (
        "validate_chain_integrity.py",
        mutate_self_replacing_page,
        "rafr-1850-2025.md",
        "a page documenting a rename by naming itself, leaving the retired code documented nowhere",
    ),
    (
        "validate_chain_integrity.py",
        mutate_succession_cycle,
        "CYCLE",
        "a chronology that loops, between two rows whose spans overlap so that the "
        "impossible-order signal provably cannot fire instead",
    ),
    (
        "validate_s2_polygons.py",
        mutate_spherically_degenerate_ring,
        "SWE-1800-1809",
        "a polygon GEOS calls valid that s2 cannot load, so every geodesic area and "
        "every grid intersection over it aborts",
    ),
    (
        "validate_period_overlaps.py",
        mutate_cross_family_overlap,
        "MAR-1911-1956",
        "two families the database says hold one territory both claiming the same "
        "years, which no same-prefix comparison can see",
    ),
    (
        "validate_shared_polygons.py",
        mutate_shared_polygon,
        'SHARED BINDING GNQ-1886-1968 / STP-1800-2025',
        "two coexisting live polities on one polygon, which claims the ground twice",
    ),
    (
        "validate_year_semantics.py",
        mutate_inclusive_end_year,
        "USA-1848-1867",
        "a matcher reading end_year the opposite way from the database, which returns "
        "an ended polity for its own boundary year and errors on nothing",
    ),
    (
        "validate_year_semantics.py",
        mutate_inclusive_alias_end_year,
        "COD-1910-1960",
        "the SAME misreading arriving through the alias path, where a blanket alias "
        "that claims no year at all is still honoured at its target's end_year",
    ),
    # APPENDED, not inserted: the prose above refers to cases by NUMBER ("case 6 guards the
    # invariant that a retired polity never receives data"), so putting a new case anywhere
    # but the end silently renumbers those references.
    (
        "validate_data_without_geometry.py",
        mutate_data_receiving_polity_without_geometry,
        "TAS-1825-1901",
        "a polity that receives data and carries no territory, so every area-weighted "
        "consumer drops its rows silently",
    ),
    (
        "crosscheck_matchers.py",
        mutate_dead_status_exclusion_dropped,
        "ARG-1800-2025",
        "a matcher that can route data to a withdrawn polity, whose collapsed all-years "
        "row then outranks the live successors it was split into",
    ),
    (
        "crosscheck_matchers.py",
        mutate_pre1961_crosswalk_claims_transition_year,
        "CAN-1886-1949",
        "the third matcher -- pipelines/pre1961-matching/match.R, which no gate could read "
        "before issue 16 -- claiming a transition year its own target's exclusive end_year "
        "gives to the successor, visible only at a run's LAST-year probe",
    ),
    (
        "validate_matcher_fixture.py",
        mutate_half_open_alias_bound,
        "SAR-1960-2025",
        "an alias bounded only ABOVE matching every year, so a rule written for the era "
        "before 1860 routes 20th-century data — a rules regression crosscheck_matchers "
        "passes, measured, because its every assertion also depends on the real database",
    ),
    (
        "validate_coexisting_overlaps.py",
        mutate_partial_territory_claimed_twice,
        "NPL-1816-2025",
        "half a territory claimed by two coexisting live rows whose bindings, areas and "
        "validity are all fine — a rigid offset, which validate_shared_polygons and "
        "validate_polygons both provably pass on (verified, exit 0, NPL unnamed)",
    ),
    (
        "validate_territory_basis_write_guard.py",
        mutate_territorybasis_write_guard_removed,
        "no module-level guard",
        "a pipeline tool whose write-path refusal has been removed, so running it while an "
        "untracked input is absent republishes a collapsed column over 89 real flags and exits 0 "
        "-- invisible to the tool's own --check, which skips that column for the same reason",
    ),
    (
        "validate_layer_b_column_guard.py",
        mutate_layerb_panel_env_split,
        "reads only WHEP_LAYERB",
        "one tool reading a different environment variable for the panel than its neighbours, so "
        "redirecting the pipeline at a new panel moves some stages and not others -- valid Python "
        "that works on any machine setting neither variable, which is every CI machine",
    ),
    (
        "validate_polity_containment.py",
        mutate_containment_edge_dropped,
        "declares no container",
        "a subnational polity whose containment edge has been dropped, so its parent exists only in "
        "its name string where no consumer can read it -- the table stays valid CSV and every "
        "remaining edge still checks out, so only the coverage arm can see it",
    ),
    (
        "validate_containment_sibling_overlaps.py",
        mutate_part_edged_beside_its_aggregate,
        "ITA-21-1970-2025",
        "a part declared directly under the country beside the reporting aggregate that already "
        "contains it, so summing the country's members counts that ground twice -- every edge is "
        "individually valid, so only a sibling-against-sibling comparison can see it",
    ),
    (
        "validate_routed_units_are_aliased.py",
        mutate_routed_unit_loses_its_alias,
        "no alias",
        "a reporting unit routed to a polity that its data cannot reach, because the alias was "
        "never written or was narrowed away -- the verdict, the page and the polity all exist, "
        "every alias check stays quiet, and any report keyed on the polity still looks complete",
    ),
    (
        "validate_name_labels_single_country.py",
        mutate_name_label_shared_across_countries,
        "more than one country",
        "an alias keyed on a unit name that another country's unit also carries, so that unit's "
        "data is routed to a foreign polity -- the row is well-formed, its own unit still "
        "resolves, and every per-label check passes",
    ),
    (
        "validate_alias_labels_cross_country.py",
        mutate_blank_alias_routes_panel_unit_abroad,
        "alias rule(s) route a panel unit's label to another country",
        "a source-agnostic alias keyed on a name that is also a panel unit's, pointing at a "
        "territory elsewhere, so every reader that does not pass the panel's own source routes "
        "that unit's rows abroad -- the row names a live polity inside its span, the name is "
        "carried by one country only, and the panel's own source-scoped rules still win for it",
    ),
    (
        "validate_coverage_targets.py",
        mutate_coverage_target_never_minted,
        "not a live polity",
        "a coverage segment routing its years to a polity code that was never minted -- the "
        "ledger stays valid, the coverage still tiles the span, and nothing else in the repo "
        "resolves that field, so the years route to a territory that does not exist",
    ),
    (
        "validate_matched_target_territory.py",
        mutate_matched_segment_points_at_container,
        "far larger than the territory",
        "a `matched` segment naming the reporting unit's container rather than its own territory, "
        "so the data would be attributed to a polity that already receives its own national "
        "labels -- legal in every field, and visible only by comparing the two areas",
    ),
    (
        "validate_matched_target_territory.py",
        mutate_back_cast_segment_points_at_container,
        "`back_cast` segment(s) name a polity far larger",
        "a `back_cast` segment naming a container rather than the unit's own polity -- 12 such "
        "segments sat unmeasured while the gate read only `matched`",
    ),
    (
        "validate_matched_target_territory.py",
        mutate_ledger_coverage_unparseable,
        "coverage_json does not parse: 1, pinned 0",
        "a ledger row the gate cannot parse, which it used to skip silently and still print PASS",
    ),
    (
        "validate_matched_target_territory.py",
        mutate_routing_ledger_removed,
        "absent -- it is committed",
        "the committed ledger missing from the checkout, which the gate used to SKIP with exit 0",
    ),
    (
        "pipelines/polity-autoimprove/19_composition_overlaps.py",
        mutate_composition_overlap_key_dropped,
        "but the table has no such row",
        "a composition-overlap pair the alias map alone produces missing from the committed table "
        "-- the staleness CI's old report-mode step could not fail on",
    ),
    (
        "pipelines/agent-harness/derive_aliases.py",
        mutate_back_cast_onto_era_container,
        "disagree (back_cast_inside)",
        "a back_cast segment naming the era's national row inside its own span, which the "
        "registry does not route -- reported but non-blocking until 2026-09-24",
    ),
    (
        "validate_aliases.py",
        mutate_back_cast_alias_reaches_into_target,
        "back_cast row ends",
        "a back_cast alias reaching into its target's own span, where the before-target exemption "
        "it enjoys no longer holds",
    ),
    (
        "validate_aliases.py",
        mutate_alias_scope_beside_unscoped,
        "so file order would decide",
        "an indicator-scoped alias beside an unscoped one on the same label and years: a blank "
        "scope means any indicator, so the two claim the same rows",
    ),
    (
        "validate_aliases.py",
        mutate_alias_scope_typo,
        "is not a panel indicator",
        "an indicator scope no panel row carries, so the rule selects nothing and the unit routes "
        "nowhere -- invisible in CI, where the panel is absent",
    ),
    (
        "validate_aliases.py",
        mutate_alias_scope_on_layer_b_slug,
        "no panel indicator vocabulary",
        "an indicator scope on a layer-B slug, which matchlib skips, so the label stops routing",
    ),
    (
        "validate_aliases.py",
        mutate_alias_scope_split_unannounced,
        "indicator-scoped alias rows against the pinned",
        "a correctly disjoint indicator split published before the consumer matches the column, "
        "which it would read as five rules for one label and years",
    ),
    (
        "validate_ci_skips.py",
        mutate_unlisted_ci_skip,
        "new_tool.py skipped in CI but is not allowlisted",
        "a CI step that newly SKIPS -- green in the summary, verifying nothing",
    ),
    (
        "validate_ci_skips.py",
        mutate_allowlisted_ci_skip_went_silent,
        "is allowlisted to skip but did not log a skip",
        "an allowlisted tool whose skip is no longer recorded, so it skips silently again",
    ),
    (
        "validate_ci_skips.py",
        mutate_tool_declares_ci_skip,
        "but is not in the allowlist",
        "a tool that prints the CI-skip token without an allowlist entry, caught statically",
    ),
    (
        "validate_iso_codes.py",
        mutate_stale_iso_exempt,
        "STALE EXEMPT: ICN-1800-2025",
        "a retired or fixed polity left inside validate_iso_codes.py EXEMPT",
    ),
    (
        "validate_aliases.py",
        mutate_duplicate_alias_row,
        "duplicate alias row",
        "an exact duplicate row in applied_aliases.csv republished twice in label_alias_map.csv",
    ),
    (
        "validate_containment_sibling_overlaps.py",
        mutate_registered_union_part_edged_beside_union,
        "CHL-BI-1976-2025 and CHL-BINB-1976-2025",
        "a union member registered in polity_composition.csv declared directly under the country "
        "beside its own reporting union (#740 / WP-P3), which the old polity_composition.csv "
        "exemption silently passed while leaving non-registered pairs like ITA-21/ITA-PVA caught",
    ),
    (
        "validate_schema_contract.py",
        mutate_successor_map_renamed_column,
        "data/final/iso3_successor_map.csv: columns changed",
        "a renamed column in data/final/iso3_successor_map.csv, part of the WP-P1 consumer contract (#791)",
    ),
    (
        "validate_schema_contract.py",
        mutate_containment_renamed_column,
        "data/final/polity_containment.csv: columns changed",
        "a renamed column in data/final/polity_containment.csv, part of the WP-P1 consumer contract (#791)",
    ),
    (
        "validate_chain_integrity.py",
        mutate_combined_chronology_cycle,
        "CYCLE (combined):",
        "a mixed predecessor/successor chronology cycle (#790) that neither the successor "
        "graph nor the predecessor graph alone detects",
    ),
)

# Gates that need an argument to run in check mode rather than write mode. Verified, not
# assumed: against a freshly mutated copy, write_manifest.py with no arguments regenerates
# the manifest from the mutated CSV and exits 0, absorbing the defect, while --check exits
# 1 and says to rerun and commit. Without this mapping the case would pass while proving
# nothing.
#
# Verifying it took two attempts. The first harness ran write mode and then --check against
# the SAME directory, so write mode regenerated the manifest and --check compared two
# consistent files and passed -- which read as "the gate cannot detect this" when in fact
# the harness had repaired the defect before measuring it. Each mode needs its own fresh
# copy.
ARGS = {
    "write_manifest.py": ("--check",),
    "build_database.py": ("--check",),
    # Same trap as write_manifest: run with no arguments this script REGENERATES the
    # published flags from the mutated state and exits 0, absorbing the defect.
    "write_source_flow_flags.py": ("--check",),
    # Report mode exits 0 whatever it finds; --check-keys is the CI-computable mode.
    "pipelines/polity-autoimprove/19_composition_overlaps.py": ("--check-keys",),
    # Neither mode is the default: with no argument argparse exits 2 on every run.
    "pipelines/agent-harness/derive_aliases.py": ("--check", "--quiet"),
}

# Non-script files under scripts/ that a gate reads before doing anything. build_database
# loads sources.yaml before parsing a single page, so without it the gate dies with a
# FileNotFoundError -- exit 1 for entirely the wrong reason. The "must name the defect"
# half of this script is what caught that; exit-code alone would have passed it.
EXTRA_SCRIPTS = {
    # Arm D reads the source registry to decide whether a `polygon_source` value names anything.
    # Without it staged the gate raises on a missing file, which still exits non-zero -- so the case
    # would look like it passed while testing nothing but the traceback.
    "validate_declared_sources.py": ("sources.yaml",),
    # This gate reads NINE files to compare constants defined in more than one place. The five
    # `validate_*`/`write_*` scripts come in through EXTRA_SCRIPTS; matchlib, match.R and the wiki
    # README are repo-relative and come in through WRITABLE, because the mutation edits matchlib.
    "validate_constants.py": (
        "write_manifest.py",
        "validate_polygons.py",
        "validate_aliases.py",
        "validate_spatial_containment.py",
        "validate_shared_polygons.py",
        "build_database.py",
    ),
    "validate_polygon_binding_determinism.py": ("sources.yaml",),
    # The s2 gate imports s2_failure()/geodesic_area_km2() from the repair script, so the two
    # cannot disagree about what "s2 can measure this" means. Staged without it the gate dies on
    # the import -- exit 2, no defect named, and the "must name the defect" arm of this harness is
    # what would report that as the wrong kind of failure.
    "validate_s2_polygons.py": ("repair_s2_polygons.py",),
    # spherical_edges.py is a LIBRARY, not a gate: it holds the great-circle maths that
    # build_database.py and validate_spherical_edges.py share, so neither can be staged without
    # it. It deliberately does not start with validate_/audit_/crosscheck_, so
    # check_every_gate_runs_in_ci does not demand a workflow step for it.
    #
    # Adding it to build_database.py's list was not optional and was not foreseen: the import sits
    # at module level, so a scratch repo without it made the build_database case die with an
    # ImportError -- exit 1 for entirely the wrong reason. The case still "fired", and only the
    # requirement that a gate NAME the defect separated a detected mutation from a crash before
    # reaching it. That is the third time that requirement has earned its keep in this file.
    "build_database.py": ("sources.yaml", "spherical_edges.py"),
    "validate_spherical_edges.py": ("spherical_edges.py",),
    # This gate derives the legal frontmatter key set by READING build_database.py's source,
    # so a scratch repo without it exits 2 before any check runs.
    "validate_references.py": ("build_database.py",),
}

# Which data files each case needs to be a real, writable copy rather than a symlink.
WRITABLE = {
    # The case rewrites area_revision_boundaries.csv in place (it flips one verdict).
    "validate_area_revision_boundaries.py": (
        "pipelines/polity-autoimprove/state/area_revision_boundaries.csv",
        # arm C reads the published note column here, so the scratch tree needs it materialised
        "data/final/source_stated_area_basis.csv",
    ),
    # The case rewrites a PIPELINE MODULE rather than a state table (it restores a truncating write),
    # so the module itself must be materialised as a real copy in the scratch tree.
    "validate_atomic_state_writes.py": (
        "pipelines/polity-autoimprove/01_match_and_findings.py",
        # the arm-D case strips this module's unlink handler, so it needs a real copy
        "pipelines/polity-autoimprove/25_same_polity_overlaps.py",
    ),
    # The case rewrites same_polity_overlaps.csv in place, so a real copy rather than a symlink.
    "validate_same_polity_overlaps.py": (
        "pipelines/polity-autoimprove/state/same_polity_overlaps.csv",
    ),
    "validate_period_straddles.py": (
        "pipelines/polity-autoimprove/matchlib.py",
        "pipelines/polity-autoimprove/state/period_straddles.csv",
        "pipelines/polity-autoimprove/state/applied_aliases.csv",
    ),
    "validate_period_gaps.py": (
        "polities_database.csv",
        "iso3_successor_map.csv",
        "label_alias_map.csv",
    ),
    "validate_constants.py": (
        "pipelines/polity-autoimprove/matchlib.py",
        "pipelines/faostat-era-matching/match.R",
        "wiki/README.md",
    ),
    "validate_citations.py": ("wiki/polities", "wiki/sources"),
    "validate_succession_geography.py": ("polities_database.csv", "polities_database.gpkg"),
    "validate_cross_family_names.py": ("polities_database.csv",),
    "validate_iso_collisions.py": ("polities_database.csv",),
    "validate_unranged_aliases.py": ("label_alias_map.csv",),
    "validate_iso_codes.py": ("polities_database.csv",),
    "validate_cow_codes.py": ("polities_database.csv", "data/external/cow_state_system.csv"),
    # The gate reads only the routing ledger, which the case appends a unit to.
    "validate_panel_units_shared_polity.py": (
        "pipelines/agent-harness/state/routing_verdicts.csv",
    ),
    "validate_label_item_corrections.py": (
        "polities_database.csv",
        "source_label_item_corrections.csv",
        "pipelines/polity-autoimprove/matchlib.py",
        "pipelines/polity-autoimprove/extdata.py",
        "pipelines/polity-autoimprove/state/applied_aliases.csv",
    ),
    # source_label_item_corrections.csv since issue 675: the gate relabels the fao1952 `use total`
    # statements with it and RAISES if it is absent, so without it every case below would die before
    # reaching its own defect.
    "validate_stated_areas.py": (
        "polities_database.csv",
        "polities_database.gpkg",
        "source_stated_areas.csv",
        "source_label_lexicon.csv",
        "source_label_item_corrections.csv",
        "pipelines/polity-autoimprove/matchlib.py",
        "pipelines/polity-autoimprove/state/applied_aliases.csv",
    ),
    "crosscheck_matchers.py": (
        "pipelines/polity-autoimprove/matchlib.py",
        "pipelines/polity-autoimprove/state/applied_aliases.csv",
        "pipelines/pre1961-matching/match.R",
        "pipelines/faostat-era-matching/match.R",
        "faostat_area_polity_map.csv",
        # The pre-1961 matcher's committed crosswalk: the only way a Python gate in CI can
        # see the THIRD implementation at all, since match.R needs R and its 19 MB output is
        # gitignored. A real copy, not a symlink, because the transition-year case rewrites
        # one field of it -- through a symlink that would edit the committed table.
        "pipelines/pre1961-matching/state/r_crosswalk.csv",
    ),
    # The GeoPackage is what this case mutates, so it must be a real copy — and it MUST be
    # written with write_gpkg(), not to_file(), for the reason that helper documents.
    # territory_basis.csv is staged not because the case writes it but because the gate
    # READS it for the row counts: without it the gate exits 1 saying the file is missing,
    # which is a failure for entirely the wrong reason and would have looked like a pass.
    "validate_data_without_geometry.py": (
        "polities_database.gpkg",
        "pipelines/polity-autoimprove/state/territory_basis.csv",
    ),
    # Signal A reads the CSV and the feature index; signal B also needs the GeoPackage for
    # geometry equality. All three must be REAL COPIES: the case rewrites the CSV, and with
    # only stage()'s default symlink in place the mutation wrote straight through into the
    # committed database -- which this harness detected and named, for the third time.
    "validate_polygon_period_fit.py": (
        "polities_database.csv",
        "polygon_feature_index.csv",
        "polities_database.gpkg",
    ),
    # This gate reads SEVEN tables, so all of them must be staged or it fails for the
    # wrong reason -- "file missing" rather than "column renamed". Listing them here is
    # itself the point of the gate: these are every table a consumer reads by name.
    "validate_schema_contract.py": (
        "label_alias_map.csv",
        "faostat_area_polity_map.csv",
        "iso3_successor_map.csv",
        "polity_containment.csv",
        "polities_manifest.json",
        "pipelines/polity-autoimprove/state/applied_aliases.csv",
        "pipelines/faostat-era-matching/state/faostat_aliases.csv",
        # Pinned by issue 95 along with the rename that unified their column names.
        "pipelines/faostat-era-matching/state/ambiguous.csv",
        "pipelines/faostat-era-matching/state/unmatched.csv",
        "pipelines/faostat-era-matching/state/aggregates.csv",
        "pipelines/faostat-era-matching/state/registry_unmapped.csv",
    ),
    # A SOURCE-scanning gate, so what it needs staged is source files, not data. All three
    # layer-B readers are staged, not just the one the case mutates: the gate fails when it
    # can find NO reader at all -- a scan that has stopped matching anything must not read as
    # a pass -- so staging only build.R would have made this case fire for the wrong reason.
    # extdata.py is staged because the gate also checks that the rename and its reverse guard
    # are still declared there.
    "validate_layer_b_column_guard.py": (
        "pipelines/historical-production-harmonized/build.R",
        "pipelines/polity-autoimprove/extdata.py",
        "pipelines/polity-autoimprove/01_match_and_findings.py",
    ),
    # Half data, half source, because the gate is half of each. The published map is the file
    # the case mutates, so it must be a real copy; the other two crosswalks are staged because
    # the gate reports "missing -- this gate has stopped checking it" for an absent one, which
    # would make the case fire for the wrong reason. The four guarded WRITERS and the two guard
    # declarations are source files, and stage() copies only the gate itself from scripts/ --
    # without them check B reports four vanished writers and two missing declarations, and a
    # failure naming six things that are all fine is not a self-test of anything.
    "validate_matcher_orphan_guard.py": (
        "faostat_area_polity_map.csv",
        "pipelines/faostat-era-matching/state/faostat_aliases.csv",
        "pipelines/polity-autoimprove/state/applied_aliases.csv",
        "pipelines/polity-autoimprove/01_match_and_findings.py",
        "pipelines/polity-autoimprove/04_territory_basis.py",
        "pipelines/faostat-era-matching/match.R",
        "pipelines/pre1961-matching/match.R",
        "pipelines/polity-autoimprove/extdata.py",
        "pipelines/lib/orphan_guard.R",
    ),
    # matchlib.py is the file this case rewrites, so it must be a real copy and not
    # stage()'s symlink -- otherwise the mutation writes the alias-bound defect straight
    # into the committed matcher. The fixture DIRECTORY is the gate's entire input (a
    # synthetic polities table, a synthetic alias registry, an intake input); without it the
    # gate exits 2 saying a fixture is missing, which names no defect and would have read as
    # the wrong kind of failure.
    #
    # Check C runs 00_intake.py as a subprocess, which needs the pipeline's own module
    # neighbours: protocol.py, and the workflow .js file protocol.py PARSES the version out
    # of -- absent, it raises SystemExit before the intake begins. The state tables
    # (applied_aliases, review_ledger, source_conventions) are optional to 00_intake by
    # construction, and are staged anyway so the scratch run exercises the same ledger and
    # conventions code paths CI does.
    "validate_matcher_fixture.py": (
        "pipelines/polity-autoimprove/matchlib.py",
        "pipelines/polity-autoimprove/00_intake.py",
        "pipelines/polity-autoimprove/protocol.py",
        "pipelines/polity-autoimprove/verify_assertions.workflow.js",
        "pipelines/polity-autoimprove/state/applied_aliases.csv",
        "pipelines/polity-autoimprove/state/source_conventions.csv",
        "tests/fixtures/matcher",
    ),
    # Needs the SOURCE shapefile, not just the CSV: the gate compares each declared
    # binding against the features it could have matched. Without it the gate sees no
    # bindings at all and fails for the wrong reason, which is how this list was found.
    # The .zip in that directory is deliberately not staged (12 MB, unread).
    # Reads the COMMITTED feature index, not the 19 MB shapefile it was first staged with
    # (issue 103). That is what made this case possible at all: the shapefile is gitignored,
    # so in CI the gate resolved nothing, exited 0, and this harness correctly reported it
    # as a gate that cannot fail. The index carries the same candidates with their file
    # order, so the case now runs everywhere.
    "validate_polygon_binding_determinism.py": (
        "polities_database.csv",
        "polygon_feature_index.csv",
    ),
    "validate_code_year_agreement.py": ("polities_database.csv",),
    # Rewrites one row's code in the CSV; the rename table is only read, but stage() creates
    # nothing it was not asked for, and without it the gate exits 2 naming no defect.
    "validate_subunit_codes.py": ("polities_database.csv", "polity_code_renames.csv"),
    # Rewrites a PAGE, so wiki/polities must be a real copy; the CSV is only read, but the
    # gate needs `wiki/polities` staged at all or it sees zero pages and cannot fire.
    "validate_references.py": ("wiki/polities",),
    # Rewrites a PAGE (fra-1919-2025) and reads nothing else, so wiki/polities must be a real copy.
    "validate_polygon_status_prose.py": ("wiki/polities",),
    # Rewrites one row's polygon_source, so the CSV must be a real copy -- the fifth time
    # this list has been the difference between a self-test and a write into the committed
    # database.
    #
    # The GeoPackage is listed even though the case never writes it, and that is not
    # decorative: stage() creates NOTHING it was not asked for, and the CSV is the only file
    # it symlinks by default. Without this entry the gate exited **2** with "GeoPackage
    # missing" and named no defect -- the "must name the defect" arm of this harness caught
    # it, for the fourth time in this file. The gate measures its areas from the GeoPackage
    # and reads polygon_source from the CSV, so it needs both to see anything at all.
    #
    # The FAOSTAT map is listed so the gate reports reachability rather than calling every
    # step unmapped.
    "validate_source_change_steps.py": (
        "polities_database.csv",
        "polities_database.gpkg",
        "faostat_area_polity_map.csv",
    ),
    # Rewrites MAR-1911-1958's start_year, so the CSV must be a real copy. The successor
    # MAP must be staged too, and finding that out is the point: `stage()` provides only
    # the CSV by default, so without this line the cross-family signal had no territory
    # link, reported that it had checked nothing, and exited 1 for the wrong reason --
    # which the harness's "must NAME the defect" arm is what reported. The gate only
    # READS this file, but WRITABLE is the only mechanism that puts a second data file in
    # the scratch repo at all.
    "validate_period_overlaps.py": (
        "polities_database.csv",
        "iso3_successor_map.csv",
    ),
    # The GeoPackage is what this case rewrites, so it must be a real copy and must be
    # written with write_gpkg(). The other two are READ-ONLY for this gate but stage()
    # creates nothing it was not asked for: without the registry the gate exits 2 with
    # "missing" and names no defect, and without the alias map its double-count arm exits 2
    # the same way — both of which the "must NAME the defect" arm of this harness reports as
    # a failure for the wrong reason.
    "validate_composition_sums.py": (
        "polities_database.gpkg",
        "label_alias_map.csv",
        "pipelines/polity-autoimprove/state/polity_composition.csv",
        # The overlap-cells case REWRITES this table, so it must be a real copy, not a symlink.
        # It also has to be present for the gate's derived-disposition arm to run at all.
        "pipelines/polity-autoimprove/state/composition_overlaps.csv",
    ),
    "validate_alias_chain_overlaps.py": ("label_alias_map.csv",),
    # The case REWRITES a page, so wiki/polities must be a real copy or the mutation would
    # gut the committed France page. territory_basis.csv is the gate's population -- without
    # it the gate finds no data-receiving polities at all, reports that, and exits 1 for the
    # wrong reason, which is the trap validate_chain_integrity's note above describes.
    "validate_page_depth.py": (
        "wiki/polities",
        "pipelines/polity-autoimprove/state/territory_basis.csv",
    ),
    # Same shape: the case rewrites a page's frontmatter, so wiki/polities must be a real
    # copy or the mutation would edit the committed France page. wiki/sources is staged
    # read-only but MUST be present -- the gate resolves every declared slug against it, and
    # with the directory missing it exits 1 saying no source records were found, which is a
    # failure for the wrong reason and would read as this case passing. territory_basis.csv
    # is arm B's population, for the same reason it is staged for validate_page_depth.
    "validate_declared_sources.py": (
        "wiki/polities",
        "wiki/sources",
        "pipelines/polity-autoimprove/state/territory_basis.csv",
    ),
    # Rewrites the published alias map, so it needs a real copy rather than stage()'s
    # symlink; the baseline txt is copied automatically.
    "validate_alias_year_coverage.py": ("label_alias_map.csv",),
    # This case RENAMES a polity, so it needs a real copy of the CSV. Declaring the
    # baseline here instead let the default symlink stand, and the mutation wrote
    # straight through it into the repository — which two gates then correctly reported
    # as a defect in the real data. The baseline is copied by stage() automatically.
    "validate_live_name_ambiguity.py": ("polities_database.csv",),
    # Same lesson, learned twice. This case rewrites iso3_code, so it needs a real copy;
    # I added the case without touching this map and the mutation wrote ZZQ straight into
    # the committed database again. The default is a symlink precisely because most gates
    # only read the CSV, so a case that writes it MUST appear here.
    "validate_local_iso_codes.py": ("polities_database.csv",),
    # Same again: this case blanks an iso3_code, so a real copy is required or the mutation
    # writes through the default symlink into the committed database.
    "validate_dissolved_iso_codes.py": ("polities_database.csv",),
    # Rewrites two successor fields, so a real copy is required. The default symlink would
    # have written the cycle into the committed database -- the failure mode this harness has
    # now caught four times.
    # `wiki/polities` is staged because signals E and G read PAGES, not the CSV. Without it
    # `WIKI_DIR.glob("*.md")` yields nothing and both signals silently cannot fire -- so the
    # cycle case ran against a gate that was two-sevenths blind, and passed anyway because the
    # signal it targets reads the CSV. A gate staged without its inputs is a gate whose other
    # checks are being self-tested vacuously.
    "validate_chain_integrity.py": ("polities_database.csv", "wiki/polities"),
    "validate_area_convention.py": (
        "polities_database.gpkg",
        "scripts/repair_s2_polygons.py",
    ),
    "validate_polygons.py": (
        "polities_database.gpkg",
        "source_stated_area_basis.csv",
    ),
    # The GeoPackage is mutated, so it must be a real copy, and write_gpkg() must be used to
    # replace it -- see that helper: `to_file` over an existing .gpkg APPENDS a layer and the
    # gate reads the unmutated first one. The feature index is the gate's REFERENCE and is
    # deliberately left untouched by the mutation: the defect is that the shipped geometry
    # stopped matching a source area that is still correctly on record.
    "validate_simplification_loss.py": (
        "polities_database.gpkg",
        "polygon_feature_index.csv",
    ),
    # Both files as real copies: the case rewrites the map, and the gate reads polity spans from
    # the CSV to know what "past coverage" means. With the CSV symlinked the read still works, but
    # copying keeps the case honest about what it touches.
    # The case appends to registry_unmapped.csv, so that must be a real copy; the gate also reads
    # the published map and the database to decide whether the claim is false.
    "validate_registry_unmapped.py": (
        "pipelines/faostat-era-matching/state/registry_unmapped.csv",
        "faostat_area_polity_map.csv",
        "polities_database.csv",
    ),
    "validate_map_area_year.py": (
        "faostat_area_polity_map.csv",
        "polities_database.csv",
    ),
    # The case rewrites the map, so it must be a real copy. The manifest is listed although the
    # case never writes it: arm D reads the published scope declaration out of it, and with the
    # manifest absent that arm prints SKIP -- a gate self-tested with one arm silently switched
    # off, which is the trap several entries above document.
    "validate_map_era_scope.py": (
        "faostat_area_polity_map.csv",
        "polities_database.csv",
        "polities_manifest.json",
    ),
    # validate_site_outputs.py builds site outputs into a temp dir via site/build_wiki.sh,
    # checks arms A-D against the master database + wiki, checks arm 0 against git tracking,
    # and checks arm E against tracked site/pre1961/. All mutated files (build_wiki.sh,
    # site/pre1961) and inputs read by build_wiki.sh + the gate must be staged as real copies.
    "validate_site_outputs.py": (
        "site/build_wiki.sh",
        "polities_database.csv",
        "polities_database.gpkg",
        "wiki/polities",
        "wiki/sources",
        "wiki/README.md",
        "wiki/log.md",
        "site/pre1961",
    ),
    "validate_order_decided_families.py": (
        "polities_database.csv",
        "pipelines/polity-autoimprove/state/applied_aliases.csv",
    ),
    "validate_aliases.py": (
        "polities_database.csv",
        "pipelines/polity-autoimprove/state/applied_aliases.csv",
    ),
    "build_database.py": (
        "polities_database.csv",
        "polities_database.gpkg",
        "wiki/polities",
    ),
    # The case rewrites the STATE file, so that must be a real copy or the mutation writes
    # through stage()'s symlink into the committed conventions registry. The published flags
    # are listed because they are what the check compares against: absent, the check reports
    # a missing file rather than the demoted flow, and would not name it.
    "write_source_flow_flags.py": (
        "pipelines/polity-autoimprove/state/source_conventions.csv",
        "source_flow_flags.csv",
        "label_alias_map.csv",
        # The writer resolves `polity_code` from the alias map and `wiki_page` from the
        # pages, so both must be PRESENT or the regenerated text differs from the committed
        # file for reasons that have nothing to do with the mutation — the check would then
        # fail on an unmutated repo, which is a case that proves nothing.
        "wiki/polities",
    ),
    "validate_reporting_areas.py": ("scripts/sources/reporting-areas/build.py",),
    # Rewrites the CSV, so that must be a real copy. The GeoPackage is deliberately
    # NOT listed: the mutation writes a fresh one into `root`, and staging a copy
    # first would give the file two layers and let the gate read the unmutated one.
    # The FAOSTAT map is listed only so it is PRESENT — the gate reads it to say
    # whether a consumer can reach the polities involved, and reports "not
    # FAOSTAT-mapped" for everything if it is absent.
    "validate_shared_polygons.py": (
        "polities_database.csv",
        "faostat_area_polity_map.csv",
    ),
    # Same reasoning as the line above, minus the FAOSTAT map, which this gate does not
    # read: the CSV supplies the spans and statuses and is read-only here, and the
    # GeoPackage is deliberately NOT staged because the mutation writes a fresh one into
    # `root` — staging a copy first would give that file two layers and read_file would
    # return the unmutated one (see write_gpkg).
    "validate_coexisting_overlaps.py": (
        "polities_database.csv",
    ),
    # sources.yaml is read before any page is parsed, so without it the gate dies with a
    # FileNotFoundError -- exit 1 for the wrong reason, which the "must name the defect"
    # requirement is what caught.
    "write_manifest.py": (
        "polities_database.csv",
        "polities_manifest.json",
        "faostat_area_polity_map.csv",
        "label_alias_map.csv",
    ),
    # matchlib.py must be a real COPY, not stage()'s symlink: the case rewrites it,
    # and a symlink would edit the matcher the whole pipeline uses. The other four
    # are read-only for this gate but must be PRESENT — it imports matchlib, and it
    # compares the constant across all three declaring components plus the sentence
    # in wiki/README.md, so a scratch repo missing any of them fails for the wrong
    # reason (one of them reported as "does not declare END_YEAR_EXCLUSIVE" rather
    # than the injected defect, which the "must name the defect" arm would catch).
    "validate_year_semantics.py": (
        "polities_database.csv",
        "pipelines/polity-autoimprove/matchlib.py",
        "pipelines/polity-autoimprove/state/applied_aliases.csv",
        "pipelines/pre1961-matching/match.R",
        "pipelines/faostat-era-matching/match.R",
        "wiki/README.md",
    ),
    # the case strips the write guard out of this module, so it needs a real copy rather than
    # stage()'s symlink -- otherwise the mutation edits the committed pipeline tool in place.
    "validate_territory_basis_write_guard.py": (
        "pipelines/polity-autoimprove/04_territory_basis.py",
    ),
    # the case rewrites the emitted edge table, so it needs a real copy rather than stage()'s
    # symlink. polities_database.csv is deliberately NOT listed: stage() already provides it, and
    # naming it again raises SameFileError -- which is how this entry was first written.
    # The case narrows a rule in the alias map, so that must be a real copy rather than
    # stage()'s symlink -- otherwise the mutation writes straight into the committed table.
    # The ledger is read-only here but must be PRESENT: it is what says which years each unit
    # routed, so without it the gate dies on a missing file rather than reporting the defect.
    # The case rewrites a target inside coverage_json, so the ledger must be a real copy
    # rather than stage()'s symlink -- otherwise the mutation writes into the committed ledger.
    # The case re-points a target inside coverage_json, so the ledger must be a real copy.
    # The case re-points a target inside coverage_json, so the ledger must be a real copy. The
    # GPKG must be PRESENT too: this gate compares POLYGON AREAS, and stage() only materialises a
    # GeoPackage for cases whose mutator writes one. Without it the gate took its "geometry
    # absent -> SKIP" path and returned 0 on a defect it is built to catch -- which this harness
    # reported as a gate that cannot fail. The CSV is needed for polity_type.
    "validate_matched_target_territory.py": (
        "pipelines/agent-harness/state/routing_verdicts.csv",
        "data/final/polities_database.gpkg",
        "polities_database.csv",
    ),
    "validate_coverage_targets.py": (
        "pipelines/agent-harness/state/routing_verdicts.csv",
    ),
    "validate_routed_units_are_aliased.py": (
        "data/final/label_alias_map.csv",
        "pipelines/agent-harness/state/routing_verdicts.csv",
    ),
    "validate_name_labels_single_country.py": (
        "data/final/label_alias_map.csv",
        "pipelines/agent-harness/state/routing_verdicts.csv",
        # Read since 2026-09-24 for the names the ledger does not keep; absent, the gate fails
        # on the missing file rather than on the injected label.
        "pipelines/agent-harness/state/panel_unit_names.csv",
    ),
    # The alias map is the file the case rewrites. The names table, ledger and containment table
    # are read-only here but must be present, or the gate stops on the missing file.
    "validate_alias_labels_cross_country.py": (
        "data/final/label_alias_map.csv",
        "data/final/polity_containment.csv",
        "pipelines/agent-harness/state/routing_verdicts.csv",
        "pipelines/agent-harness/state/panel_unit_names.csv",
    ),
    "validate_polity_containment.py": (
        "data/final/polity_containment.csv",
    ),
    # The edge table is what the case rewrites; the GeoPackage and the composition registry are
    # read-only here but must be present, or the gate stops on the missing file (exit 2) and the
    # case would pass on the traceback rather than on the overlap.
    "validate_containment_sibling_overlaps.py": (
        "data/final/polity_containment.csv",
        "polities_database.gpkg",
        "pipelines/polity-autoimprove/state/polity_composition.csv",
    ),
    # The case drops a row from the overlap table; the registry and alias map are read-only but
    # must be present, since the tool reads both from its own state/ directory.
    "pipelines/polity-autoimprove/19_composition_overlaps.py": (
        "pipelines/polity-autoimprove/state/composition_overlaps.csv",
        "pipelines/polity-autoimprove/state/polity_composition.csv",
        "pipelines/polity-autoimprove/state/applied_aliases.csv",
    ),
    # The case rewrites a ledger segment. The registry, names table and policy are read-only but
    # the tool resolves all three relative to its own directory.
    "pipelines/agent-harness/derive_aliases.py": (
        "pipelines/agent-harness/state/routing_verdicts.csv",
        "pipelines/agent-harness/state/panel_unit_names.csv",
        "pipelines/agent-harness/policy.json",
        "pipelines/polity-autoimprove/state/applied_aliases.csv",
    ),
}


# How many `validate_*.py` gates have NO case in this harness. Not zero, and this harness used to
# imply it was: its final line reads "N gate(s) fail on an injected defect and name it, and every
# gate runs in CI", which is true of the CASES entries and of CI registration, and says nothing
# about gates the mutation harness never exercises. Those gates can be green on real data forever
# without anyone having shown they can go red.
#
# The ceiling is what makes the gap visible rather than implied: a NEW gate landing without a case
# pushes it up, and covering one pushes it down and demands the ceiling follow.
# Now ZERO: every `validate_*` gate has at least one case. The constant stays because the arm that
# reads it is the one that catches a NEW gate landing without a case -- the direction that can still
# regress. The "below the ceiling" arm is unreachable at 0 and is kept only so the pair stays
# symmetric with every other baseline in this file.
BASELINE_GATES_WITHOUT_A_CASE = 0


def _gates_without_a_case() -> list:
    """`validate_*.py` scripts that no CASES entry exercises."""
    have = {c[0] for c in CASES}
    return sorted(
        os.path.basename(p)
        for p in glob.glob(os.path.join(REPO, "scripts", "validate_*.py"))
        if os.path.basename(p) not in have
    )


def ci_invoked_scripts(workflow: str) -> set:
    """Repo-relative paths of every .py file a `run:` command in the workflow executes."""
    import shlex
    try:
        import yaml
    except ImportError:
        yaml = None
    with open(workflow, encoding="utf-8") as fh:
        text = fh.read()
    commands = []
    if yaml is not None:
        doc = yaml.safe_load(text)
        for job in (doc.get("jobs") or {}).values():
            for step in job.get("steps") or []:
                if isinstance(step, dict) and isinstance(step.get("run"), str):
                    commands.extend(step["run"].splitlines())
    else:  # single-line `run:` values; every gate step in this workflow is one
        commands = [m.group(1) for m in re.finditer(r"^\s*run:\s*(.+)$", text, re.M)]
    out = set()
    for line in commands:
        try:
            toks = shlex.split(line, comments=True)
        except ValueError:
            continue
        for i, t in enumerate(toks[:-1]):
            if os.path.basename(t) in ("python", "python3") and toks[i + 1].endswith(".py"):
                out.add(os.path.normpath(toks[i + 1]))
    return out


def check_every_gate_runs_in_ci() -> list:
    """Every gate script must appear in the workflow that claims to run them all.

    A gate absent from `.github/workflows/validate.yml` is not a gate — it passes on the
    author's machine and never runs again. This happened immediately: the
    validate_live_name_ambiguity gate was written, counted in the README, given a
    self-test case, and left out of the workflow, so CI would have run 23 of 24 while
    the README said otherwise.

    Checked here rather than as its own gate, because a gate that verifies gates are
    registered would itself need registering — the same problem one level up. This file
    already runs in CI, so the check runs whether or not anyone remembers it.
    """
    workflow = os.path.join(REPO, ".github/workflows/validate.yml")
    if not os.path.exists(workflow):
        return ["`.github/workflows/validate.yml` is missing"]
    invoked = ci_invoked_scripts(workflow)
    scripts = sorted(
        f
        for f in os.listdir(os.path.join(REPO, "scripts"))
        if f.startswith(("validate_", "crosscheck_", "audit_")) and f.endswith(".py")
    )
    # INVOKED, not MENTIONED. This used to be a substring test over the whole workflow text, so a
    # gate named only in a COMMENT -- validate.yml explains many gates in prose beside the step that
    # runs a different one -- counted as running in CI. Now the script must be the program a `run:`
    # command hands to python3.
    missing = [f for f in scripts if f"scripts/{f}" not in invoked]
    problems = []
    if missing:
        problems.append(
            f"{len(missing)} gate script(s) never run in CI, because "
            f"validate.yml does not mention them: {missing}"
        )

    # And a gate nobody documented is a gate nobody can find. Checked by SCRIPT NAME
    # rather than by counting: the README states its gate count in words, and a numeric
    # claim in prose is exactly what goes stale. This caught the live-name-ambiguity gate,
    # which had a table row describing it but no mention of the script that runs it — so
    # it read as documented while being invisible to any structural check.
    # EVERY BASELINE MUST BE A frozenset({...}), NOT A BARE {...}.
    #
    # A bare set literal is fine until it is EMPTIED, at which point `{}` is a DICT, and
    # `set(observed) - BASELINE` raises TypeError. The gate then breaks precisely when the
    # data becomes correct — the one moment nobody is expecting a failure, and the failure
    # looks like a bug in the check rather than a success in the data.
    #
    # This is not hypothetical and it is not new. validate_spatial_containment has carried a
    # comment explaining the trap since its KNOWN_DISCONTINUOUS was first emptied. On
    # 2026-08-05 it bit validate_period_overlaps anyway, when retiring BLX-1921-1999 removed
    # its last entry — the warning existed and had not been applied to the sibling. Checked
    # structurally here so the next baseline cannot repeat it.
    #
    # Detected by AST rather than by regex: a first pass with a pattern misread
    # `BASELINE_DIFFERENT = {237}` as empty, because the heuristic looked for quotes.
    #
    # WIDENED 2026-09-24 from four name prefixes in scripts/ to EVERY uppercase module-level set in
    # scripts/ and pipelines/. The prefixes missed the same trap under other names --
    # validate_matcher_fixture.py's EXPECT_AMBIGUOUS_LABELS is a pinned expectation, one emptying
    # away from `{}` -- and 64 module constants in 50 files were bare sets. A module-level
    # UPPERCASE name is a constant by convention whatever its prefix, so the name is the rule.
    # Baseline-prefixed names are still caught INSIDE functions too, as before.
    import ast
    import glob as _glob
    bare = []
    paths = sorted(_glob.glob(os.path.join(REPO, "scripts", "*.py"))) + sorted(
        _glob.glob(os.path.join(REPO, "pipelines", "**", "*.py"), recursive=True))
    for path in paths:
        try:
            tree = ast.parse(open(path, encoding="utf-8").read())
        except SyntaxError:
            continue
        module_level = set(map(id, tree.body))
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                targets, value = node.targets, node.value
            elif isinstance(node, ast.AnnAssign) and node.value is not None:
                targets, value = [node.target], node.value
            else:
                continue
            if not isinstance(value, ast.Set):
                continue
            names = [getattr(t, "id", "") for t in targets]
            if not names or not names[0]:
                continue
            constant = (id(node) in module_level and names[0].upper() == names[0]
                        and any(c.isalpha() for c in names[0]))
            if constant or any(
                names[0].startswith(p)
                for p in ("BASELINE", "KNOWN", "TRACKED", "LEGITIMATE")
            ):
                bare.append(f"{os.path.relpath(path, REPO)}:{names[0]}")
    if bare:
        problems.append(
            f"{len(bare)} baseline constant(s) declared as a bare set literal, which "
            f"becomes a DICT when emptied and raises TypeError on set arithmetic — use "
            f"frozenset({{...}}): {bare}"
        )

    readme = os.path.join(REPO, "README.md")
    if os.path.exists(readme):
        with open(readme, encoding="utf-8") as fh:
            rd = fh.read()
        undocumented = [f for f in scripts if f[: -len(".py")] not in rd]
        if undocumented:
            problems.append(
                f"{len(undocumented)} gate script(s) run in CI but are not named in "
                f"README.md: {undocumented}"
            )

    uncovered = _gates_without_a_case()
    if len(uncovered) > BASELINE_GATES_WITHOUT_A_CASE:
        problems.append(
            f"{len(uncovered)} gate(s) have no case in this harness, above the ceiling of "
            f"{BASELINE_GATES_WITHOUT_A_CASE} -- a gate nothing mutates has never been shown able "
            f"to fail: {', '.join(uncovered)}"
        )
    elif len(uncovered) < BASELINE_GATES_WITHOUT_A_CASE:
        problems.append(
            f"only {len(uncovered)} gate(s) now lack a case, below the ceiling of "
            f"{BASELINE_GATES_WITHOUT_A_CASE} -- lower it so the coverage is held"
        )

    if not problems:
        tail = (
            "and EVERY `validate_*` gate has at least one case here"
            if not uncovered else
            f"but {len(uncovered)} have no case here and are NOT exercised by this harness: "
            + ", ".join(g.replace("validate_", "") for g in uncovered)
        )
        print(
            f"every gate runs in CI and is named in the README "
            f"({len(scripts)} scripts), {tail}"
        )
    return problems

def _assert_imported_generators_are_staged() -> None:
    """A gate that IMPORTS a pipeline file must have that file staged, or it dies before it checks.

    THIS HAS BITTEN TWICE, both times in the same shape and both times invisible. `stage()` copies only
    `scripts/<gate>` plus the WRITABLE files a case asks for, so a gate calling
    `spec_from_file_location` on `pipelines/polity-autoimprove/<tool>.py` raises ImportError in the
    scratch root -- and exits 1, which is exactly what a passing case looks like. On 2026-08-21
    `validate_label_hierarchy_identity.py` had three brand-new cases "pass" that way, and
    `validate_edition_conflicts.py` had TWO PRE-EXISTING, unrelated cases silently stop checking when an
    import was added to it. The message assertion caught both, but only because each case pins a
    substring; a case that merely required exit 1 would still be green today.

    The rule is narrow on purpose. Reading a data file and finding it absent is often legitimate -- some
    gates SKIP by design -- but an IMPORT can never degrade gracefully, so this checks only paths passed
    to spec_from_file_location. Anything under `pipelines/` that a gate imports must appear in that
    gate's WRITABLE tuple.
    """
    import ast as _ast
    import re as _re
    src = open(os.path.abspath(__file__), encoding="utf-8").read()
    tree = _ast.parse(src)
    writable = {}
    for node in tree.body:
        if (isinstance(node, _ast.Assign) and isinstance(node.targets[0], _ast.Name)
                and node.targets[0].id == "WRITABLE" and isinstance(node.value, _ast.Dict)):
            for k, v in zip(node.value.keys, node.value.values):
                if isinstance(k, _ast.Constant) and isinstance(v, (_ast.Tuple, _ast.List)):
                    writable[k.value] = {e.value for e in v.elts if isinstance(e, _ast.Constant)}
    gates = sorted({c[0] for c in CASES})
    problems = []
    for gate in gates:
        path = os.path.join(REPO, "scripts", gate)
        if not os.path.exists(path):
            continue
        gsrc = open(path, encoding="utf-8").read()
        if "spec_from_file_location" not in gsrc:
            continue
        # the repo-relative paths this gate builds; an imported one must be staged
        wanted = {m for m in _re.findall(r'os\.path\.join\(REPO,\s*"([^"]+)"\)', gsrc)
                  if m.startswith("pipelines/") and m.endswith(".py")}
        missing = sorted(wanted - writable.get(gate, set()))
        if missing:
            problems.append(f"{gate} imports {missing} but they are not in its WRITABLE tuple, so the "
                            f"gate will die on the import in the scratch root and exit 1 -- which is "
                            f"indistinguishable from working")
    if problems:
        raise SystemExit("\n".join(problems))


def _assert_no_duplicate_registry_keys() -> None:
    """Fail loudly if CASES or WRITABLE declares the same gate twice.

    A duplicate key in a dict literal is legal Python: the later entry silently replaces the earlier
    one. WRITABLE carried `validate_review_ledger.py` twice until 2026-08-20 and the two agreed only
    by luck -- adding a file to the shadowed entry would have had no effect, and the case that needed
    it would have mutated a symlink into the committed table instead of a scratch copy. That is the
    failure this harness exists to prevent, so it should not be possible here.

    CASES is a LIST and may legitimately name one gate more than once (a gate with several arms wants
    a case per arm), so only WRITABLE is checked for uniqueness; CASES is checked for shape.
    """
    import ast as _ast
    src = open(os.path.abspath(__file__), encoding="utf-8").read()
    tree = _ast.parse(src)
    for node in tree.body:
        if not (isinstance(node, _ast.Assign) and isinstance(node.targets[0], _ast.Name)):
            continue
        if node.targets[0].id == "WRITABLE" and isinstance(node.value, _ast.Dict):
            keys = [k.value for k in node.value.keys if isinstance(k, _ast.Constant)]
            dupes = sorted({k for k in keys if keys.count(k) > 1})
            if dupes:
                raise SystemExit(
                    f"WRITABLE declares {dupes} more than once; a duplicate key silently discards "
                    f"the earlier entry, so one case would not get the scratch copy it asked for"
                )
        if node.targets[0].id == "CASES" and isinstance(node.value, (_ast.List, _ast.Tuple)):
            bad = [(len(e.elts), e.lineno) for e in node.value.elts
                   if isinstance(e, _ast.Tuple) and len(e.elts) != 4]
            if bad:
                raise SystemExit(f"CASES entries are not all 4-tuples: {bad}")


_WORKER_GEO = None


def _worker_geo():
    """Lazily import geopandas/shapely once per worker process (after fork/spawn)."""
    global _WORKER_GEO
    if _WORKER_GEO is None:
        import geopandas as gpd
        from shapely import affinity
        from shapely.validation import make_valid

        _WORKER_GEO = (gpd, make_valid, affinity)
    return _WORKER_GEO


def _exec_mutated_case(case_idx: int) -> tuple[int, str, int, str]:
    """Run one mutated case in an isolated tempdir inside a worker process."""
    gate, mutate, _expect, _why = CASES[case_idx]
    gpd, make_valid, affinity = _worker_geo()
    root = stage(
        gate,
        extra=EXTRA_SCRIPTS.get(gate, ()),
        writable=WRITABLE.get(gate, ()),
    )
    try:
        did = mutate(root, gpd, make_valid, affinity)
        code, out = run(root, gate)
        return case_idx, did, code, out
    finally:
        shutil.rmtree(root, ignore_errors=True)


def _exec_unmutated_gate(gate: str) -> tuple[str, int, str]:
    """Run one gate unmutated against the real repo inside a worker process."""
    code, out = run_unmutated(gate)
    return gate, code, out


def _evaluate_case(n, gate, expect, why, did, code, out, base_code, base_out, problems) -> None:
    fired = code != 0
    names = expect in out
    in_passing = expect in base_out
    print(f"case {n}: {gate}")
    print(f"   mutation: {did}")
    print(f"   detects:  {why}")
    print(f"   result:   exit={code} names {expect}: {names}; "
          f"unmutated exit={base_code} names it: {in_passing}")
    if in_passing:
        problems.append(
            f"case {n} ({gate}): {expect!r} also appears in the gate's output on the "
            f"UNMUTATED repository, so naming it proves nothing about the injected defect "
            f"-- pin a string only the failure message prints"
        )
    if not fired:
        problems.append(
            f"{gate} PASSED a mutation it claims to catch ({did}) — the gate "
            f"cannot fail, so its green verdict on real data means nothing"
        )
    elif not names:
        problems.append(
            f"{gate} failed as required but its output does not name {expect}, "
            f"so a real failure would not tell a maintainer where to look"
        )


def main() -> int:
    _assert_no_duplicate_registry_keys()
    _assert_imported_generators_are_staged()
    default_workers = min(os.cpu_count() or 1, 4)
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", type=int, help="run one case by 1-based number")
    ap.add_argument(
        "--workers",
        type=int,
        default=default_workers,
        help=f"worker processes for parallel execution (default: {default_workers}; 1 = sequential)",
    )
    args = ap.parse_args()
    if args.workers < 1:
        print(f"FAIL: --workers must be >= 1 (got {args.workers})")
        return 2

    if (
        importlib.util.find_spec("geopandas") is None
        or importlib.util.find_spec("shapely") is None
    ):
        print("FAIL: geopandas/shapely unavailable")
        return 2
    if not os.path.exists(GPKG):
        print(f"FAIL: {GPKG} missing; run scripts/build_database.py first")
        return 2

    cases = list(enumerate(CASES, start=1))
    if args.case:
        cases = [c for c in cases if c[0] == args.case]
        if not cases:
            print(f"FAIL: no case {args.case}")
            return 2

    problems = []
    # A leaking mutation is worse than a missed defect: it edits the committed database
    # while reporting success.
    before_all = fingerprint_real_data()
    effective_workers = min(args.workers, len(cases))

    if effective_workers == 1:
        try:
            gpd, make_valid, affinity = _worker_geo()
        except ImportError as exc:
            print(f"FAIL: geopandas/shapely unavailable ({exc})")
            return 2
        for n, (gate, mutate, expect, why) in cases:
            root = stage(
                gate,
                extra=EXTRA_SCRIPTS.get(gate, ()),
                writable=WRITABLE.get(gate, ()),
            )
            try:
                did = mutate(root, gpd, make_valid, affinity)
                code, out = run(root, gate)
                base_code, base_out = run_unmutated(gate)
                _evaluate_case(
                    n, gate, expect, why, did, code, out, base_code, base_out, problems
                )
                after_all = fingerprint_real_data()
                leaked = sorted(
                    set(after_all.splitlines()) - set(before_all.splitlines())
                )
                if leaked:
                    problems.append(
                        f"{gate} MUTATED THE REAL REPOSITORY: "
                        f"{', '.join(x.strip() for x in leaked)}. The case "
                        f"writes a file it did not declare in WRITABLE, so stage()'s symlink "
                        f"stood and the mutation went through it. Restore with git checkout "
                        f"and add the file to WRITABLE for this gate."
                    )
                    # Re-fingerprint so one leak is not re-reported for every later case.
                    before_all = fingerprint_real_data()
            finally:
                shutil.rmtree(root, ignore_errors=True)
    else:
        unique_gates = sorted({c[1][0] for c in cases})
        unmutated_results: dict[str, tuple[int, str]] = {}
        case_results: dict[int, tuple[str, int, str]] = {}
        with ProcessPoolExecutor(max_workers=effective_workers) as pool:
            unmutated_futs = {
                gate: pool.submit(_exec_unmutated_gate, gate)
                for gate in unique_gates
            }
            case_futs = {
                n: pool.submit(_exec_mutated_case, n - 1)
                for n, _ in cases
            }
            for gate, fut in unmutated_futs.items():
                _g, base_code, base_out = fut.result()
                unmutated_results[gate] = (base_code, base_out)
            for n, fut in case_futs.items():
                _idx, did, code, out = fut.result()
                case_results[n] = (did, code, out)

        for n, (gate, _mutate, expect, why) in cases:
            did, code, out = case_results[n]
            base_code, base_out = unmutated_results[gate]
            _evaluate_case(
                n, gate, expect, why, did, code, out, base_code, base_out, problems
            )

        after_all = fingerprint_real_data()
        leaked = sorted(
            set(after_all.splitlines()) - set(before_all.splitlines())
        )
        if leaked:
            problems.append(
                f"MUTATED THE REAL REPOSITORY during parallel run: "
                f"{', '.join(x.strip() for x in leaked)}. A case writes a file it "
                f"did not declare in WRITABLE, so stage()'s symlink stood and the "
                f"mutation went through it. Re-run with --workers 1 to attribute the "
                f"exact culprit, restore with git checkout, and add the file to WRITABLE."
            )

    # Mutation proves a gate CAN fail; this proves it ever gets the chance.
    problems.extend(check_every_gate_runs_in_ci())

    if problems:
        print(f"\nFAIL: {len(problems)} problem(s)\n")
        for p in problems:
            print(f"  {p}")
        return 1
    print(f"\nPASS: {len(cases)} gate(s) fail on an injected defect and name it, "
          f"and every gate runs in CI")
    return 0


if __name__ == "__main__":
    sys.exit(main())
