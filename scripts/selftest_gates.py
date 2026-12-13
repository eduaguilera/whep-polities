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
        if r["polity_code"] == "MAR-1911-1958":
            r["start_year"] = "1900"
            hit += 1
    assert hit == 1, f"expected one MAR-1911-1958 row, found {hit}"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(fields))
        w.writeheader()
        w.writerows(rows)
    return (
        "backdated MAR-1911-1958 to 1900 so it claims Moroccan territory that "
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


def mutate_cross_source_indicators_disagree(root, gpd, make_valid, affinity):
    """Make one cell's two sources annotate different measurements.

    The cross-source key excludes `indicator` deliberately: fao1952 and iia use it for a measurement
    type (`crops:production`) while mitchell uses it for a PAGE REFERENCE (`page_12_table_1`), so
    keying on it would split iia from mitchell on a field that does not mean the same thing in each
    and destroy the comparison the table exists for. `unit` already separates production from area.

    What WOULD invalidate a cell is both sides being annotated and disagreeing -- then the ratio is
    between two different measurements and means nothing. Zero such cells today. This mutation
    creates one while leaving the ratio, the values, the sources, the count and the recorded defect
    exactly as they were, so no other arm moves.
    """
    import csv as _csv
    path = os.path.join(root, "pipelines/polity-autoimprove/state/cross_source_agreement.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))
        fields = list(rows[0].keys())
    assert "indicators" in fields, "the table no longer publishes indicators -- case obsolete"
    rows[0]["indicators"] = "crops:area;crops:production"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return (f"gave {rows[0]['polity_code']}/{rows[0]['item']}/{rows[0]['year']} two sources "
            f"annotating `crops:area` and `crops:production`, so its ratio compares an area with a "
            f"tonnage")


def mutate_cross_source_fao1952_unreachable(root, gpd, make_valid, affinity):
    """Drop every cross-source cell that involves fao1952, as the raw-`unit` key did (issue 612).

    fao1952 reports `1000 tonnes` where iia, juan and mitchell say `tonnes`, so keying on the raw unit
    string meant it could never share a cell with another source: 21,167 routed rows and zero
    cross-source checks, with the table still holding ~800 healthy-looking cells from the other three
    sources. The mutation leaves what remains internally consistent -- ratios, citations, indicator
    arm and the unexplained set (those cells are baselined, so removing them only shows as "resolved"
    for any that were unexplained, which the case keeps out by deleting from the baseline too) -- so
    only the reach floor on fao1952 cells can see the regression.
    """
    import csv as _csv
    base = os.path.join(root, "pipelines/polity-autoimprove/state")
    path = os.path.join(base, "cross_source_agreement.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))
        fields = list(rows[0].keys())
    kept = [r for r in rows if "fao1952" not in r["sources"].split(";")]
    assert len(kept) < len(rows), "no cell involves fao1952 -- the case is obsolete"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(kept)
    bpath = os.path.join(base, "cross_source_unexplained_baseline.csv")
    with open(bpath, newline="", encoding="utf-8") as fh:
        brows = [b for b in _csv.DictReader(fh)]
        bfields = list(brows[0].keys())
    with open(bpath, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=bfields, lineterminator="\n")
        w.writeheader()
        w.writerows(b for b in brows if "fao1952" not in b["sources"].split(";"))
    return f"removed the {len(rows) - len(kept)} cross-source cells that involve fao1952"


def mutate_cross_source_thousand_unit_leaks(root, gpd, make_valid, affinity):
    """Let one `1000 tonnes` row into the table, as an unnormalised extraction would (issue 612)."""
    import csv as _csv
    path = os.path.join(root, "pipelines/polity-autoimprove/state/cross_source_agreement.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))
        fields = list(rows[0].keys())
    rows[0]["unit"] = "1000 tonnes"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return f"relabelled {rows[0]['polity_code']}/{rows[0]['item']}/{rows[0]['year']} as `1000 tonnes`"


def mutate_cross_source_defect_citation_vanishes(root, gpd, make_valid, affinity):
    """Strip the recorded explanation from a large cross-source disagreement.

    Two independent publishers differing by an order of magnitude on the same polity, item, unit and
    year is either a routing that put incompatible series together or a defect nobody has recorded.
    Every such cell in this table currently cites a `data_errors.csv` entry, which is what makes the
    ceiling zero and reachable.

    Clearing one citation is precisely what happens when an entry is renamed or retired without the
    cells that leaned on it being revisited: the disagreement is still there, still a full order of
    magnitude, and now nothing explains it. No count changes -- the cell stays in the table, the
    ratio is untouched, the arithmetic still checks out -- so only the unexplained ceiling can see it.
    """
    import csv as _csv
    path = os.path.join(root, "pipelines/polity-autoimprove/state/cross_source_agreement.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))
        fields = list(rows[0].keys())
    hit = next((r for r in rows if float(r["ratio"]) >= 10.0 and r["known_defect"]), None)
    assert hit, "no large disagreement carries a citation -- the table's shape changed"
    hit["known_defect"] = ""
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return (f"cleared the recorded defect behind {hit['polity_code']}/{hit['item']}/{hit['year']}, "
            f"which still disagrees by {float(hit['ratio']):.0f}x between two sources")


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
    """Claim `assigned` on a tiny polygon whose own declared area contradicts it.

    Below check A's 200 km2 floor nothing compares a declared area against its geometry. That floor
    exists for projection noise, worth about half a percent -- issue 569 measured the two area
    conventions at -0.43% to +0.60% -- while issue 570 measured the 100-1,000 km2 band running ~4%
    large with 22 of 28 comparisons on one side, and every polity it named but one sits under the
    floor. The check is blindest exactly where the bias is strongest.

    Flips only the STATUS of a row that already diverges far past tolerance and honestly says so.
    `estimate` is the correct label for a polygon that is not exactly the territory; `assigned` claims
    it IS. Nothing else moves: no area, no geometry, check A still skips the row for being too small,
    and A2's self-referential arm still ignores it because the two figures are nowhere near each other.

    Written against the GEOPACKAGE, not the CSV or the wiki page -- `have` takes both `claimed` and
    `polygon_status` from the .gpkg attribute table, as the mutator below the docstring of
    `mutate_area_read_off_its_own_polygon` records learning the hard way.
    """
    g = gpd.read_file(GPKG)
    live = g[g.geometry.notna() & ~g.geometry.is_empty].copy()
    live["km2"] = live.to_crs("ESRI:54034").geometry.area / 1e6
    hit = None
    for r in live.itertuples():
        try:
            dec = float(r.polygon_area_km2)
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
    return (f"flipped {hit} to polygon_status=assigned while its declared area and its polygon "
            f"disagree by {dev*100:.0f}%, in the size band where check A never compares them")


def mutate_area_read_off_its_own_polygon(root, gpd, make_valid, affinity):
    """Rewrite a declared area to exactly what its own polygon measures, which is the
    tautology check A2 counts.

    THIS MUTATION MAKES CHECK A PASS, and that is the point. The row it targets is
    chosen for having a genuine divergence: overwriting the declared figure with the
    measured one silences check A's disagreement and raises A2's count in the same
    edit. A gate that only reported disagreements would score this as an improvement.

    THE DECLARED AREA IS READ FROM THE GEOPACKAGE, not the CSV -- validate_polygons
    takes `claimed` from `have`, which comes from the .gpkg attribute table. The first
    version of this case rewrote the CSV and the gate did not notice, which is worth
    knowing before writing another case against this gate.
    """
    g = gpd.read_file(GPKG)
    live = g[g.geometry.notna() & ~g.geometry.is_empty].copy()
    live["km2"] = live.to_crs("ESRI:54034").geometry.area / 1e6
    hit = None
    for r in live.itertuples():
        dec = r.polygon_area_km2
        try:
            dec = float(dec)
        except (TypeError, ValueError):
            continue
        # km2 >= 1000 MATTERS. The rewrite rounds to a whole km2, and at small areas that
        # rounding alone exceeds A2's 0.1% band -- AIA-1800-2025 at 79.9 km2 rounds to 80, a
        # 0.125% gap, so the row never entered the band and this case silently PASSED when
        # nine new small territories shifted which row it picked first. At >=1000 km2 the
        # rounding error is at most 0.05%, half the band.
        if dec > 0 and r.km2 >= 1000 and abs(r.km2 / dec - 1) > 0.05:
            hit, newval = r.polity_code, round(r.km2)
            break
    assert hit, "no row over 1000 km2 with a >5% divergence to overwrite"
    # STRING, not int. The column's dtype is str, and newer pandas raises
    # "Invalid value '795' for dtype 'str'" on an int assignment while older pandas
    # silently accepts it -- so this passed locally and failed in CI.
    g.loc[g.polity_code == hit, "polygon_area_km2"] = str(newval)
    write_gpkg(g, root)
    return f"rewrote {hit}'s declared area to {newval:,}, exactly what its polygon measures"


def mutate_declared_area_loses_its_provenance(root, gpd, make_valid, affinity):
    """Blank `polygon_area_source` on a row that declares an area (issue 600).

    Without the label nothing says whether the figure is a source's or the polygon's own
    measurement, which is the ambiguity the field exists to remove: check A would compare the row
    as if it were independent whichever it was. Written to the GeoPackage, which is where
    validate_polygons reads it.
    """
    g = gpd.read_file(GPKG)
    hit = g.index[(g.polygon_area_source == "source-stated")
                  & g.geometry.notna() & ~g.geometry.is_empty][0]
    code = g.loc[hit, "polity_code"]
    g.loc[hit, "polygon_area_source"] = ""
    write_gpkg(g, root)
    return f"blanked polygon_area_source on {code}, which still declares {g.loc[hit, 'polygon_area_km2']} km2"


def mutate_measured_area_goes_stale(root, gpd, make_valid, affinity):
    """Move a `measured-from-polygon` figure 10% off its polygon (issue 600).

    The label claims the figure IS the geometry's measurement. Check A skips such rows because they
    cannot disagree, so only A6 can see that the geometry moved and the claim stopped being true.
    """
    g = gpd.read_file(GPKG)
    live = g[g.geometry.notna() & ~g.geometry.is_empty & (g.polygon_area_source == "measured-from-polygon")]
    hit = live.index[0]
    new = float(g.loc[hit, "polygon_area_km2"]) * 1.10
    g.loc[hit, "polygon_area_km2"] = str(round(new, 1))
    write_gpkg(g, root)
    return f"made {g.loc[hit, 'polity_code']}'s measured-from-polygon figure 10% larger than its polygon"


def mutate_copied_area_relabelled_independent(root, gpd, make_valid, affinity):
    """Relabel a polygon-copied figure `official-gazetteer` (issue 600).

    The cheapest way past the tautology count: leave the number, change the label. A2c catches a
    figure within 0.1% of its own polygon that claims independence and has no corroborating source.
    Picks a row with no entry in source_stated_area_basis.csv, so no corroboration can exist.
    """
    import pandas as _pd
    basis = _pd.read_csv(os.path.join(os.path.dirname(GPKG), "source_stated_area_basis.csv"))
    covered = set(basis.polity_code)
    g = gpd.read_file(GPKG)
    ok = g[g.geometry.notna() & ~g.geometry.is_empty & (g.polygon_area_source == "measured-from-polygon")
           & ~g.polity_code.isin(covered) & ~g.wiki_status.isin(("retired", "superseded"))]
    eq = ok.to_crs("ESRI:54034")
    for i, r in eq.iterrows():
        dec = float(g.loc[i, "polygon_area_km2"])
        if abs(r.geometry.area / 1e6 / dec - 1) <= 0.0005:
            g.loc[i, "polygon_area_source"] = "official-gazetteer"
            write_gpkg(g, root)
            return f"relabelled {g.loc[i, 'polity_code']}'s polygon-measured area as an official gazetteer figure"
    raise AssertionError("no tight measured-from-polygon row without a basis figure")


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

    NPL is chosen because it already appears in the gate's sliver pins twice (`IND`/`NPL`
    2,529.3 km2, `CHN`/`NPL` 2,332.8 km2, each under 2% of Nepal), so the mutation converts a
    KNOWN, budgeted border disagreement into a doubled territory -- 54.9% instead of 1.6% --
    which is exactly the transition the share threshold exists to detect, and it moves the
    `IND`/`NPL` size pin by +75.2% at the same time. A pair that was merely new would prove
    less about the classification.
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
    """Let the site's copy of the schema README fall behind the wiki's.

    `site/build_wiki.sh` copies `wiki/README.md` alongside the two page directories, but the
    comparison arm walked only `polities/` and `sources/`. On 2026-08-25 a PR edited
    `wiki/README.md` to state which area convention the repo means (issue 569), every gate stayed
    green, and the published copy kept serving the old text -- the same failure the page-copy arm
    exists for, one directory up, and it surfaced only when an unrelated rebuild showed the file
    changing.

    This is the README that documents the schema every polity page is written against, so a stale
    copy misdescribes all of them at once. Nothing else can see it: no polity page changes, no count
    moves, and the geojson and CSV arms never look at markdown.
    """
    path = os.path.join(root, "wiki/README.md")
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    marker = "\n\n<!-- selftest: the site copy no longer matches this file -->\n"
    assert marker not in text, "marker already present"
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text + marker)
    return ("appended a line to wiki/README.md without rebuilding, so site/wiki/README.md now "
            "serves a different schema description from the one the pages are written against")


def mutate_site_page_copy_drifts(root, gpd, make_valid, affinity):
    """Edit a published page copy so it no longer matches the wiki page it was copied from.

    `site/build_wiki.sh` `cp`s `wiki/polities/*.md` into `site/wiki/polities/` and `pages.yml`
    publishes `site/**`, so the copies ARE published output. Arms A-C compared the CSV and the geojson
    and nothing looked at the pages -- which is how 45 of them served text from before 9dc37c0
    (2026-08-18) for six days while every gate stayed green.

    The mutation appends a comment rather than changing anything semantic, deliberately: the page still
    parses, still has valid frontmatter, and still passes `validate_citations`. Only a byte comparison
    against its source can see it, which is exactly the arm under test.
    """
    src = os.path.join(root, "site/wiki/polities/atg-1800-2025.md")
    assert os.path.exists(src), "the staged site page copy is missing -- check WRITABLE"
    with open(src, "a", encoding="utf-8") as fh:
        fh.write("\n<!-- selftest: published copy edited without rebuilding -->\n")
    return ("appended a comment to site/wiki/polities/atg-1800-2025.md so the published copy no "
            "longer matches wiki/polities/atg-1800-2025.md")


def mutate_site_shows_withdrawn(root, gpd, make_valid, affinity):
    """Put a retired polity back into site/polities.geojson, which is how the site
    drew Argentina twice.

    THE DATABASE IS UNTOUCHED HERE, and that is the point. Both the CSV and the
    GeoPackage were correct the whole time this defect shipped -- the master carries
    geometry for dead rows on purpose -- and the defect was in what the site converter
    chose to keep. A reader checking either authoritative file would find nothing
    wrong, and `site/` was covered by exactly one workflow: the one that deploys it.
    """
    import json

    path = os.path.join(root, "site/polities.geojson")
    with open(path, encoding="utf-8") as fh:
        geo = json.load(fh)
    ghost = json.loads(json.dumps(geo["features"][0]))
    ghost["properties"]["polity_code"] = "ARG-1800-2025"
    ghost["properties"]["wiki_status"] = "superseded"
    geo["features"].append(ghost)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(geo, fh)
    return "added superseded ARG-1800-2025 back into site/polities.geojson"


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




def mutate_source_splice_hidden(root, gpd, make_valid, affinity):
    """Delete a recorded source seam, so a scale break at a splice stops being accounted for.

    The real defect cannot be re-injected: it lives in layer B, which is gitignored and absent here,
    and the gate deliberately reads the committed table instead. What CAN regress is the table losing
    a seam -- by a regeneration against a changed panel, or by an edit -- at which point a x100 scale
    break goes unrecorded again and the count ceiling silently has room in it.

    So this removes the largest extreme seam and requires the gate to notice. It picks by ratio rather
    than by name because which seam is largest changes when the panel is rebuilt.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/source_splices.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    worst = max(rows, key=lambda r: abs(1 - float(r["ratio"])))
    kept = [r for r in rows if r is not worst]
    assert len(kept) == len(rows) - 1
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(kept)
    return (f"deleted the {worst['country']} / {worst['item']} seam at {worst['year_before']} "
            f"(x{float(worst['ratio']):.0f}, {worst['source_before']} -> {worst['source_after']}), so a "
            f"scale break at a source splice is no longer accounted for")

def mutate_item_total_read_as_siblings(root, gpd, make_valid, affinity):
    """Downgrade a total-beside-parts group to `siblings_only`, leaving its numbers untouched.

    The table's content IS the verdict: `siblings_only` says a group is safe to add up, and
    `total_beside_parts` says summing it returns double. So the dangerous regression is not a malformed
    row -- that is loud -- but a correct group relabelled, after which a consumer adds a total to its own
    parts on the table's authority. Relaxing TOTAL_TOL in the generator and regenerating produces exactly
    this shape, with every count still looking plausible.

    The values, largest, sum_of_rest and ratio are all left alone, so signals A, B and D still pass and
    only the re-derivation of the VERDICT can catch it.

    It picks the largest such group by magnitude, so the mutation is unambiguous, and by measurement
    rather than by name because the table is regenerated from the panel.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/item_axis_aggregates.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    target = max((r for r in rows if r["verdict"] == "total_beside_parts"),
                 key=lambda r: float(r["largest"]))
    before = target["verdict"]
    target["verdict"] = "siblings_only"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"relabelled {target['country']} / {target['item']} {target['year']} "
            f"({target['largest']} == the sum of its parts) from `{before}` to `siblings_only`, so a "
            f"group that doubles when summed now reads as safe to add up")


def mutate_carryover_row_dropped(root, gpd, make_valid, affinity):
    """Delete the carry rows for one orphaned verdict, so the judgement stops being findable.

    Re-spanning renames assertion keys, and a verdict banked under the old name then matches nothing.
    The whole point of this table is that such a judgement stays discoverable; the failure mode is not
    a wrong row but a MISSING one, after which the assertion reads `pending` and is verified again from
    scratch at full cost. Nothing else in the repo would notice, because the queue is internally
    consistent without it.

    So this removes every row for one banked key. Signals B and C still pass -- the surviving rows are
    all arithmetically fine -- so only the nothing-lost arm can catch it, which is the arm that
    encodes the issue this table exists for.

    It picks the orphan with the MOST carry rows, so the deletion is unambiguous, and by measurement
    rather than by name because the table is regenerated from the queue.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/verdict_carryover.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    # Target a `carried` row: that is a verdict re-spanning ORPHANED, whose only trace is this table.
    # Deleting a `matched` row would also fail, but for a weaker reason -- the queue still names it.
    carried = [r for r in rows if r["queue_state"] == "carried"]
    victim = max(carried, key=lambda r: (int(r["n_carries"]), r["banked_key"]))
    kept = [r for r in rows if r["banked_key"] != victim["banked_key"]]
    assert len(kept) == len(rows) - 1
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(kept)
    return (f"deleted the table row for {victim['banked_key']!r}, a verdict re-spanning orphaned onto "
            f"{victim['n_carries']} queue key(s), so the only record that prior work exists is gone "
            f"and the assertion will be decided a second time")


def mutate_defect_mapping_approved(root, gpd, make_valid, affinity):
    """Reclassify a known item/product DEFECT as an approved rename.

    The registry exists because three defects of this shape were found by hand: `wheat` is spelt and
    meslin, `flax fibre and tow` is linseed, `p` is a patchwork of fertiliser materials. Its whole
    value is that each mapping carries an explicit verdict, so the dangerous regression is not a blank
    verdict -- which is loud -- but a defect quietly downgraded to an approval. The table then looks
    100% adjudicated and reads as clean.

    So this flips one `defect` row to `approved_rename` and gives it a plausible note. Signal A still
    passes (the verdict is valid), C still passes (there is a note), D still passes (the counts are
    untouched); only the pinned-baseline arm can catch it.

    It picks the defect row with the most cells, by measurement rather than name, since the table is
    regenerated from the panel and the raw extract.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/item_equivalences.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    target = max((r for r in rows if r["verdict"] == "defect"), key=lambda r: int(r["cells"]))
    before = target["verdict"]
    target["verdict"] = "approved_rename"
    target["note"] = "Same commodity under a different name; reviewed and accepted as equivalent."
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"reclassified {target['item']} <- {target['raw_product']} from `{before}` to "
            f"`approved_rename` with a plausible note, so a known defect reads as an accepted "
            f"synonym and the table still looks fully adjudicated")


def mutate_switch_product_count_thinned(root, gpd, make_valid, affinity):
    """Leave a switching series' second product supplying one cell, keeping everything else.

    The whole claim that a series SWITCHES rests on each product being carried by more than one cell.
    A single cell is as likely to be a value collision -- `australia / sugar` 1942 reads 700, which
    also appears in the raw extract under castorseed, coffee and butter -- so MIN_PER_PRODUCT=2 is
    what separates a real switch from a coincidence. Relax it and regenerate, and the table refills
    with series that alternate only in the noise.

    So this rewrites the `products` column to leave the minority product on one cell while keeping
    n_products, the ratio and worst_switch consistent, which is exactly what a loosened threshold
    produces. Only signal C can catch it: the pinned set is untouched and the ratio still re-derives
    from its own two values, so the case cannot pass for another reason.

    It picks the series with the largest recorded jump, by measurement rather than name, since the
    table is regenerated from the panel and the raw extract.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/item_product_switches.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    target = max(rows, key=lambda r: float(r["worst_switch_ratio"]))
    parts = target["products"].split(";")
    before = target["products"]
    head, tail = parts[0], parts[1:]
    target["products"] = ";".join([head] + [t.rsplit("=", 1)[0] + "=1" for t in tail])
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"thinned {target['layer_b_label']} / {target['item']}'s product counts from "
            f"{before!r} to {target['products']!r}, leaving the minority product on a single cell -- "
            f"the shape a value collision takes rather than a real switch")


def mutate_item_attribution_on_round_values(root, gpd, make_valid, affinity):
    """Mark an attribution as resting on a handful of DISTINCT values, keeping everything else.

    The whole item-provenance result rests on one threshold. A series whose values are a few round
    numbers matches ANY raw label containing them, so without the distinctness filter the method
    returns `cameroon <- new zealand` and `egypt <- yugoslavia` at full agreement -- 43 labels instead
    of 11. The realistic regression is somebody relaxing MIN_DISTINCT and regenerating: every count
    still looks plausible, the table refills with chance collisions, and nothing else here would know.

    So this lowers `n_distinct` on one attributable row and leaves the status, share and raw_label
    alone, which is exactly the shape a loosened threshold produces. Only signal C can catch it --
    the pinned-mixture and self-consistency arms are untouched, so the case cannot pass for another
    reason.

    It picks the row with the MOST distinct values, so the mutation is unambiguous rather than
    borderline, and by measurement rather than by name since the table is regenerated from the panel.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/item_provenance.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    target = max((r for r in rows if r["status"] == "attributable"),
                 key=lambda r: int(r["n_distinct"]))
    before = target["n_distinct"]
    target["n_distinct"] = "3"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"cut {target['layer_b_label']} / {target['item']} ({target['unit']}) from "
            f"{before} distinct values to 3 while it stays attributed to "
            f"{target['raw_label']!r}, the shape a loosened distinctness threshold produces")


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


def mutate_spike_factor_rewritten(root, gpd, make_valid, affinity):
    """Rewrite a spike's factor column so it contradicts its own three values.

    The real defect lives in layer B, gitignored and absent here, so it cannot be re-injected -- the
    gate reads the committed table by design. What CAN regress is the table and the generator drifting
    apart, and `factor_vs_larger_neighbour` is the single number every judgement in this gate rests
    on: change the threshold, change the neighbour rule, or hand-edit a row, and the column stops
    describing the values beside it while still looking perfectly plausible.

    This targets the re-derivation arm specifically rather than the pinned set, because deleting or
    renaming a row would trip signals A and B and the case could pass for the wrong reason. The three
    values are left untouched, so ONLY the arithmetic check can catch it.

    It picks the largest spike by factor rather than by name, since which one is largest changes when
    the panel is rebuilt -- the same reason the splice and constant-run mutators pick by measurement.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/isolated_spikes.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    worst = max(rows, key=lambda r: float(r["factor_vs_larger_neighbour"]))
    before = worst["factor_vs_larger_neighbour"]
    worst["factor_vs_larger_neighbour"] = "1.50"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"rewrote the {worst['country']} / {worst['item']} {worst['year']} spike's factor from "
            f"{before} to 1.50 while leaving its three values alone, so the column every judgement "
            f"rests on no longer describes the row it sits in")


def mutate_nesting_verdict_softened(root, gpd, make_valid, affinity):
    """Downgrade the worst impossible-inclusion pair to `few_violations`, leaving its numbers alone.

    `inclusion` is issue 273's whole finding, and it re-derives exactly from `cells_outer_lt_inner`
    and `shared_cells` under the generator's thresholds (>=3 cells and >10%). Softening a verdict
    without touching those numbers is what a hand edit or a partial merge looks like, and the shape
    matters: 13 of the 20 impossible pairs contradict an already-BANKED verdict, so a verdict quietly
    downgraded removes evidence AGAINST a recorded decision.

    It trades the count back by promoting a `few_violations` row, so the bidirectional pin on 20 stays
    satisfied and only the per-row re-derivation can see the swap. Same trick as the edition-conflict
    and power-of-ten cases, for the same reason: a mutation that tripped the count would also pass
    against a gate that only counted.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/assertion_nesting_flags.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    victim = max((r for r in rows if r["inclusion"] == "impossible_outer_excludes_inner"),
                 key=lambda r: int(r["cells_outer_lt_inner"]))
    donor = next(r for r in rows if r["inclusion"] == "few_violations")
    victim["inclusion"] = "few_violations"
    donor["inclusion"] = "impossible_outer_excludes_inner"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"downgraded {victim['outer_code']} <- {victim['inner_code']} "
            f"({victim['cells_outer_lt_inner']} of {victim['shared_cells']} cells) from impossible to "
            f"few_violations and promoted a lesser pair, so the pinned count of 20 still holds")


def mutate_triage_inclusion_flag_desynced(root, gpd, make_valid, affinity):
    """Desync `inclusion_impossible` from the table it was copied from, keeping the count.

    `assertion_triage.csv` carries a copy of a verdict computed in `assertion_nesting_flags.csv`, and
    a copied verdict is the thing that goes stale when its source is regenerated and its consumer is
    not. This is what that looks like: the flag moves off the pair the arithmetic condemns and onto a
    pair it does not.

    It TRADES the flag rather than setting one, so the number of flagged rows is unchanged at 17 and
    no count -- present or later added -- can see it. Only the per-row biconditional against the
    nesting table can. Same trick as the nesting-flag and edition-conflict cases, for the same reason.

    It also leaves `key`, `label`, `source` and `years_observed` untouched, so arm A still rebuilds
    every key. An earlier version of this case edited the key instead and was caught by arm A while
    arm E never spoke -- a mutation that trips a different arm proves nothing about the arm it aims at.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/assertion_triage.csv")
    nesting = os.path.join(root, "pipelines/polity-autoimprove/state/assertion_nesting_flags.csv")
    imposs = set()
    with open(nesting, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r["inclusion"] == "impossible_outer_excludes_inner":
                imposs.update(v for v in (r.get("outer_key"), r.get("inner_key")) if v)
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    victim = next(r for r in rows if r["key"] in imposs)
    donor = next(r for r in rows if r["key"] not in imposs)
    victim["inclusion_impossible"] = "False"
    donor["inclusion_impossible"] = "True"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"moved the inclusion_impossible flag off {victim['key']!r}, which "
            f"assertion_nesting_flags.csv condemns, onto {donor['key']!r}, which it does not, "
            f"leaving 17 rows flagged so no count changes")


def mutate_outlier_ratio_rewritten(root, gpd, make_valid, affinity):
    """Rewrite the top outlier's ratio while leaving the three numbers it is derived from alone.

    `ratio` is the column the whole table is sorted and judged by, and it is exactly
    (median_value / area) / item_median_intensity for all 2,718 rows. Nothing else in the row carries
    that claim, and until 2026-08-19 nothing checked it — this table was the largest tracked state
    file and no gate read it (issue 432).

    Set to 9.0 rather than something wild so it still clears the --min-ratio floor of 8.0 and the
    row stays plausible on its face; the polity code, item and observation count are untouched, so
    the live-code and count arms stay quiet too. Only the re-derivation can see it.

    Picks the largest ratio rather than a named row, since which one is largest changes when the
    panel is rebuilt — the same reason the splice, spike and collapse mutators pick by measurement.
    Rewriting the FIRST row also leaves the descending-order contract satisfied, so check D cannot
    fire either.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/magnitude_outliers.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    worst = max(rows, key=lambda r: float(r["ratio"]))
    before = worst["ratio"]
    worst["ratio"] = "9.0"
    # keep the table sorted so check D stays quiet: move the edited row to the end
    rows = [r for r in rows if r is not worst] + [worst]
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"rewrote the {worst['whep_code']} / {worst['item']} ratio from {before} to 9.0 while "
            f"leaving median_value, area and item_median_intensity alone, and re-sorted so the "
            f"ordering contract still holds")



def mutate_triage_span_outside_candidate(root, gpd, make_valid, affinity):
    """Reroute one queue row to a LIVE polity whose lifetime its own span misses entirely.

    Arm G exists because two rules in the pipeline disagree: `matchlib.eff_year` dates a
    period-average row to the period's END year, while `01_match_and_findings.py:110-130` picks that
    row's polity by maximum COVERAGE of the period. Where a period straddles a boundary the row ends
    up dated outside the lifetime of the polity it is routed to -- 7 assertions and 337 rows on a
    freshly generated set (issue 310).

    The target polity is chosen LIVE and by measurement, which is what keeps the other arms quiet: a
    made-up code would trip arm F (orphaned candidate) and prove nothing about G. The row is also
    chosen with a three-part key, so changing `candidate` cannot disturb arm A -- only a
    disambiguated key carries the candidate in it. `key` and `inclusion_impossible` are untouched, so
    arms B and E stay silent too.

    Verified: this mutation produces exactly ONE failure, from G.
    """
    import csv as _csv
    pol = os.path.join(root, "data/final/polities_database.csv")
    with open(pol, newline="", encoding="utf-8") as fh:
        spans = {r["polity_code"]: (r["start_year"], r["end_year"]) for r in _csv.DictReader(fh)}
    spans = {k: (int(a), int(b)) for k, (a, b) in spans.items()
             if str(a).isdigit() and str(b).isdigit()}
    path = os.path.join(root, "pipelines/polity-autoimprove/state/assertion_triage.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    victim = target = None
    for r in rows:
        if r["key"].count("|") != 2:
            continue
        y0, y1 = (int(v) for v in r["years_observed"].split("-"))
        for code, (s, e) in sorted(spans.items()):
            if e < y0 or s > y1:
                victim, target = r, code
                break
        if victim:
            break
    was = victim["candidate"]
    victim["candidate"] = target
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"rerouted {victim['key']} from {was} to {target}, a LIVE polity whose lifetime "
            f"{spans[target][0]}-{spans[target][1]} its own observed span "
            f"{victim['years_observed']} misses entirely")


def mutate_landuse_dropped_digit_residual(root, gpd, make_valid, affinity):
    """Nudge a dropped-leading-digit row's total so the residual stops being a power of ten.

    The whole claim in that diagnosis is that the block's residual is EXACTLY 10^k -- 1,000 rather
    than 1,036 -- because that is what distinguishes a dropped leading `1` from an ordinary
    inconsistency. Nothing else in the row carries it: the polity, year, item and action all stay
    valid, and the free-text bucket this replaced would have passed either way.

    So the mutation adds 7 to `implied_correct`, making the residual 1,007. The row still parses, its
    action is still `review`, its candidate count is still positive, and only the arm that recomputes
    the residual from the row's own two numbers can see that the diagnosis has stopped being true.

    This arm exists because 06_landuse_consistency.py could not diagnose this error mode at all until
    2026-08-19 -- its single-component search skipped every candidate with `bad <= good`, so a cell
    that came out too SMALL fell through to free text. Nine blocks did.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/landuse_corrections.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    victim = next(r for r in rows
                  if r["diagnosis"].startswith("leading digit dropped: one component"))
    before = victim["implied_correct"]
    victim["implied_correct"] = f"{float(before) + 7:g}"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"moved the {victim['polity_code']} {victim['year']} block's total from {before} to "
            f"{victim['implied_correct']}, so its residual is 1,007 rather than the exact power of "
            f"ten the diagnosis claims, while every other field stays valid")



def mutate_provenance_split_interleaved(root, gpd, make_valid, affinity):
    """Stretch a split_candidate's early half so the two halves overlap in time.

    `split_candidate` (issue 443) claims a series is two raw labels IN SEQUENCE. The temporal
    separation is the entire claim: two labels matching the same series over OVERLAPPING years is a
    mixture, not a splice, and the two cases need opposite remedies -- a splice can be cut at a
    boundary year, a mixture cannot. USA sugar is the counter-example that proves the distinction
    matters (its own "1938 holds both" evidence was later retracted -- the second value was the
    `1934-1938` period row -- but the four-era composition it led to is real).

    The mutation only rewrites the early half's END year to the late half's end, so the row keeps its
    status, both raw labels, both distinct-value counts and its share -- every other arm stays quiet
    and only the ordering check can see that the claim has stopped being true.
    """
    import re as _re
    path = os.path.join(root, "pipelines/polity-autoimprove/state/item_provenance.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    victim = next(r for r in rows if r["status"] == "split_candidate")
    before = victim["runner_up"]
    m = _re.match(r"(early=.+? )(-?\d+)-(-?\d+)( \(\d+d\); late=.+? )(-?\d+)-(-?\d+)( \(\d+d\))$",
                  before)
    g = m.groups()
    victim["runner_up"] = f"{g[0]}{g[1]}-{g[5]}{g[3]}{g[4]}-{g[5]}{g[6]}"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"stretched {victim['layer_b_label']}/{victim['item']}'s early half to end at "
            f"{g[5]}, so it now overlaps the late half instead of preceding it, while the status, "
            f"both labels, both distinct counts and the share all stay as they were")


def mutate_era_rule_deleted(root, gpd, make_valid, affinity):
    """Delete the corrections rule that carries one `rerouted` era, leaving era_segments.csv as it was.

    48_era_segments.py never curates `rerouted`: it reads it off source_label_item_corrections.csv, so
    the table and the rules agree by construction -- until the rules change without the table being
    regenerated, which in CI is always, because the generator needs the panel and the raw extract.
    Deleting a rule puts that era's rows back on the territory the source misfiled them under (Malaya's
    coffee back on British North Borneo) while the era table still says they moved. Only arm B, which
    re-derives coverage from the rules file itself, can see it.
    """
    path = os.path.join(root, "data/final/source_label_item_corrections.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    victim = next(r for r in rows if r["source"] == "iia" and r["source_label"] == "malaysia"
                  and r["polity_code"] == "FMS-1909-1946")
    rows.remove(victim)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"deleted the {victim['source_label']}/{victim['item']} {victim['year_start']}-"
            f"{victim['year_end']} rule to {victim['polity_code']}, leaving the era table claiming "
            f"the era was rerouted")


def mutate_era_rule_drags_a_period(root, gpd, make_valid, affinity):
    """Record that a rerouted era's rules move a period row another raw label prints.

    Syria's combined-unit eras run 1922-1938, and the `1934-1938` period row inside them is the late
    volume's restatement for `french syria` ALONE. One 1922-1938 rule would carry it to Syria+Lebanon,
    which is why each pair is split at 1934|1935. The generator counts such dragged rows in
    `n_period_moved_other`; the mutation sets one era's count to 1 and touches nothing else, so the
    rules, the years and the disposition all still agree and only arm C can object.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/era_segments.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    victim = next(r for r in rows if r["disposition"] == "rerouted"
                  and r["layer_b_label"] == "syrian arab republic")
    victim["n_period_moved_other"] = "1"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"recorded that {victim['layer_b_label']}/{victim['item']}/{victim['unit']}'s rerouted "
            f"era drags one `french syria` period row into Syria+Lebanon")


def mutate_item_block_count_lowered(root, gpd, make_valid, affinity):
    """Lower a block's n_items while leaving the item list it describes intact.

    The blocks are pinned by (source, country, unit, year) and counted against a ceiling, so both of
    those signals survive a change to the COUNT column. What does not survive is the internal
    agreement between `n_items` and `items` — and that column is the whole finding, because "eight
    items agree to the digit" is what distinguishes a broadcast cell from eight coincidences. Dropped
    to 4 rather than to 1 so it also stays above the generator's floor, leaving only the
    count-versus-list check able to see it.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/item_blocks.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    worst = max(rows, key=lambda r: int(r["n_items"]))
    before = worst["n_items"]
    worst["n_items"] = "4"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"lowered the {worst['country']} / {worst['unit']} {worst['year']} block's n_items from "
            f"{before} to 4 while leaving its {before}-item list in place, so the number carrying the "
            f"finding no longer describes the row it sits in")


def mutate_zero_tail_given_a_factor(root, gpd, make_valid, affinity):
    """Fill in a factor on a zero-position row, where no ratio exists.

    The two zero classes deliberately leave `factor` EMPTY: there is no ratio against zero, and a
    sentinel there is worse than a blank because later arithmetic might believe it. This mutation
    writes a plausible-looking number into that column.

    It dodges every other signal: the row count per position is unchanged so all five ceilings pass,
    the identity tuple (source, country, item, unit, position, year) is untouched so all 239 pins
    match, and the row still sits at value 0 so the zero-shape arm stays quiet. Only the arm that
    forbids a ratio where none can exist can see it.

    Picks the longest-running zero tail by series length rather than by name, since which one is
    longest changes when the panel is rebuilt — the same reason the splice, spike and constant-run
    mutators pick by measurement.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/series_collapses.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    victim = max((r for r in rows if r["position"] == "zero_tail"),
                 key=lambda r: int(r["series_n"]))
    victim["factor"] = "999.0"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"gave the {victim['country']} / {victim['item']} {victim['year']} zero tail a factor of "
            f"999.0, a ratio against zero that cannot exist, while its count, its identity pin and "
            f"its zero value all stay as they were")


def mutate_impossible_pair_area_filled(root, gpd, make_valid, affinity):
    """Give an impossible pair a nonzero area, the state the old divide-by-zero filter produced.

    Until 2026-08-19 `07_yield_consistency.py` filtered `area_ha > 0` before computing any yield, so
    177 cells whose implied yield is INFINITE were dropped before the flagging step -- the tool built
    to find physically impossible yields was silently discarding its most impossible cases, and every
    gate passed. This mutation reproduces the shape of that regression on one row.

    It dodges the ceiling by construction: the row COUNT is unchanged, so the bidirectional ceiling
    stays satisfied and only the per-row shape check, which asserts that an entry in this table must
    actually carry a zero area, can see it. That distinction matters -- a row with a real area is an
    ordinary implausible yield whose derived columns can be re-checked in yield_corrections.csv, and
    letting it sit here instead moves it somewhere nothing re-derives anything.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/impossible_pairs.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    victim = max(rows, key=lambda r: float(r["prod_t"]))
    victim["area_ha"] = "1000.0"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"gave the {victim['country']} / {victim['item']} {victim['year']} impossible pair an "
            f"area of 1000 ha, so it stops being impossible while the row count -- and therefore "
            f"the ceiling -- is untouched")


def mutate_collapse_factor_rewritten(root, gpd, make_valid, affinity):
    """Rewrite the deepest collapse's factor to look ordinary while its two values stay put.

    The mutation dodges both of the gate's headline signals on purpose. The row count per position is
    untouched, so the bidirectional ceilings stay quiet; the source, label, item, unit, position and
    year are untouched, so all 117 identity pins still match. What changes is the one column every
    judgement rests on -- and the row keeps the value and neighbour_value that contradict it.

    That combination is what a partially-regenerated table looks like: the shape survives, the
    measurement rots, and nothing about the row LOOKS wrong on its own. Only check C, which
    recomputes the ratio from the two numbers sitting beside it, can see it.

    It picks the deepest collapse by factor rather than by name, since which one is deepest changes
    when the panel is rebuilt -- the same reason the splice, spike and constant-run mutators pick by
    measurement.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/series_collapses.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    # The zero positions carry no factor at all, so they cannot be the victim of a factor rewrite.
    worst = max((r for r in rows if r["factor"]), key=lambda r: float(r["factor"]))
    before = worst["factor"]
    worst["factor"] = "21.0"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"rewrote the {worst['country']} / {worst['item']} {worst['year']} collapse's factor from "
            f"{before} to 21.0 while leaving its two values alone, so the column every judgement "
            f"rests on no longer describes the row it sits in")


def mutate_pow10_reclassed_as_revised(root, gpd, make_valid, affinity):
    """Move a power-of-ten revision into `revised`, where nothing is expected to be repaired.

    The three kinds are not interchangeable. `revised` is a source restating an estimate -- 959 cells,
    median ratio 1.032 -- and its ceiling exists only to catch a volume being double-loaded.
    `power_of_ten` is 99 cells differing by exactly ten, a hundred or a thousandfold, which no source
    does when revising: they are dropped digits, and 98 of the 99 hold the smaller value in
    iia_1933_34 against a 55% base rate.

    The mutation trades one row each way so BOTH ceilings stay satisfied, exactly as a partially
    regenerated table would. What it cannot preserve is the direction count, because the row it
    removes from the class was one of the 98 -- so only check D's direction arm can see it. That arm
    is the one carrying the actual evidence, and it is worth proving it bites.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/edition_conflicts.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    victim = next(r for r in rows
                  if r["kind"] == "power_of_ten"
                  and (r["volume_a"] if float(r["value_a"]) < float(r["value_b"])
                       else r["volume_b"]) == "iia_1933_34")
    donor = next(r for r in rows if r["kind"] == "revised")
    victim["kind"] = "revised"
    donor["kind"] = "power_of_ten"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"reclassified the {victim['label']}/{victim['product']} {victim['year']} power-of-ten "
            f"revision as an ordinary one, trading a revised row back so both ceilings stay "
            f"satisfied and only the direction count moves")


def mutate_edition_zero_reclassed(root, gpd, make_valid, affinity):
    """Move a contradicted zero into the `revised` class, where the ceiling treats it as normal.

    The two classes are not interchangeable. `revised` is the source doing its job -- 1,058 cells
    where a later volume restates an earlier estimate, median 1.032x -- and a ceiling on it exists
    only to catch a volume being double-loaded. `zero_contradicted` is 83 cells that are PROVABLY
    WRONG: one volume prints a value and another prints 0 for the same territory, commodity, unit
    and year, and a zero publishes as "produced none of this".

    Reclassifying one hides it in the class nobody is expected to repair, and it dodges the other
    signals by construction: both counts stay within their ceilings because one goes down as the
    other goes up, the volume-asymmetry arm only inspects rows already labelled zero_contradicted,
    and the ratio is untouched. Only check C's "a revised row must not carry a zero" can see it.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/edition_conflicts.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    victim = next(r for r in rows if r["kind"] == "zero_contradicted")
    # Keep the counts inside both ceilings by trading one row the other way.
    donor = next(r for r in rows if r["kind"] == "revised")
    victim["kind"] = "revised"
    donor["kind"] = "zero_contradicted"
    donor["value_a"] = "0"
    donor["ratio"] = "inf"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"reclassified the {victim['label']}/{victim['product']} {victim['year']} contradicted "
            f"zero as an ordinary revision, trading a revised row the other way so both ceilings "
            f"stay satisfied")


def mutate_crosslabel_direction_without_a_level(root, gpd, make_valid, affinity):
    """Claim a direction for the one duplication whose block has no level.

    `cross_label_duplication.csv` records which side a copied block came FROM, by comparing the
    block's level against each label's level outside it. That only works when the block HAS a level.
    The iia `czech republic`/`serbia` rye block does not: 26,000 ha sits beside 915,000 ha in adjacent
    years, a 35x swing, so its median describes nothing.

    This is not a hypothetical guard. The first version of the generator ignored the spread and
    answered `serbia` for that pair -- and it is the ONE case whose direction is independently
    established, running czech -> serbia, proven by yield checks against serbia's own 0.80 t/ha median
    (issue 433). A meaningless median landed nearer the smaller series by arithmetic accident and got
    the answer exactly backwards.

    So the mutation fills in the withheld direction while changing nothing else: the block, the
    distinctness, the contiguity and the outside ratio are all untouched, so arms A, B and C stay
    quiet and only the arm tying direction to `block_spread` can see it. It picks the row by the
    largest spread rather than by name, since which pair is worst moves when the panel is rebuilt.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/cross_label_duplication.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    cands = [r for r in rows if not (r["block_matches_level_of"] or "").strip()
             and (r["block_spread"] or "").strip()]
    if not cands:
        raise AssertionError("every row already claims a direction, so this mutation has nothing to "
                             "fill in and the case would pass vacuously")
    hit = max(cands, key=lambda r: float(r["block_spread"]))
    hit["block_matches_level_of"] = hit["smaller_label"]
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"claimed {hit['smaller_label']!r} as the donor for {hit['source']} {hit['item']!r} "
            f"{hit['label_a']}/{hit['label_b']}, whose block swings {hit['block_spread']}x within "
            f"its own {hit['block_years']} years -- the exact wrong answer the spread guard exists "
            f"to prevent")

def mutate_era_zero_area_exonerated(root, gpd, make_valid, affinity):
    """Reclassify a zero-area row as fine, the way the `if area > 0` guard does.

    50 rows in `era_shift_verdicts.csv` carry production of 200 to 85,000 tonnes against an area of
    EXACTLY 0, so their implied yield is infinite -- the strongest evidence in the table. The natural
    way to write the screen tests `if area > 0` before dividing, which sends all 50 to the weaker
    own-history test; measured, that EXONERATES 14 of them and drops the convicted count from 266 to
    252. Those are precisely the counts the first pass at this measurement reported, which is how the
    guard was found.

    So this mutation reproduces the exonerating half: it takes one zero-area row and files it as
    `no_area_level_consistent`, i.e. reported as fine. Every other arm stays quiet BY CONSTRUCTION --
    `convicted` is flipped to False so arm A agrees with the new verdict, and the row already carries no
    implied_yield (it cannot, with a zero area) so arms B and C have nothing to say. Only the zero-area
    rule can see it.

    It picks the highest-production zero-area row rather than one by name, because which rows have a
    zero area moves when the panel is rebuilt -- and the biggest one is the most absurd thing to clear.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/era_shift_verdicts.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    zero = [r for r in rows if (r["area_ha"] or "").strip() == "0"]
    if not zero:
        raise AssertionError("no zero-area rows in era_shift_verdicts.csv, so this mutation has "
                             "nothing to exonerate and the case would pass vacuously")
    hit = max(zero, key=lambda r: float(r["production"]))
    before = hit["verdict"]
    hit["verdict"] = "no_area_level_consistent"
    hit["convicted"] = "False"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"cleared {hit['label']} {hit['item']!r} {hit['year']} -- {hit['production']} tonnes on "
            f"ZERO hectares -- from {before} to no_area_level_consistent, i.e. reported as fine, with "
            f"`convicted` flipped to match so every other arm stays quiet")

def mutate_era_level_drop_exonerated(root, gpd, make_valid, affinity):
    """Put the low-side row back where the ONE-SIDED ratio test left it: reported as fine.

    Until issue 416, `29_era_shift_verdicts.py` convicted a no-area row at `>= 30x` the label's own
    pre-1934 median and filed everything else `no_area_level_consistent`. There was no filter to grep
    for -- the exoneration was the `else` branch -- so a value could not be too SMALL to fail:

        germany / tobacco, unmanufactured / 1945   production 0   baseline 25,833.9   ratio 0.0
        verdict: no_area_level_consistent

    A production of ZERO reported as consistent with a 25,834 t baseline, which is the LARGEST
    disagreement a ratio can express rather than a small one.

    WHY THIS CASE IS NEEDED AND THE OBVIOUS ONE IS NOT ENOUGH. The tempting case is a
    `no_area_level_drop` row whose ratio has been pushed above 1/30 -- the class contradicting its own
    number. That fires, but it only protects the new class from being MISLABELLED. It does nothing
    about the low arm being DELETED: drop it from the tool and its row goes back to
    `no_area_level_consistent`, exactly the pre-fix state, and a gate that only checks the drop class
    has no drop rows left to check and passes. So this mutation reproduces the DELETION rather than a
    typo, and the only arm that can see it is the one requiring `no_area_level_consistent` to sit
    strictly between 1/30 and 30x.

    Every other arm stays quiet BY CONSTRUCTION. `convicted` is flipped to False so arm A agrees with
    the new verdict; the row carries no area and therefore no implied_yield, so arms B and D have
    nothing to say; its year is 1945, so arm E is satisfied; and `ratio_to_own` is left untouched at
    its true 0.0, because the whole point is that the NUMBER was always there and the classifier had
    no way to say "too small" about it.

    It picks the row by verdict rather than by name, since which label occupies this class moves when
    the panel is rebuilt, and it refuses to pass vacuously if the class is empty.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/era_shift_verdicts.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    drops = [r for r in rows if r["verdict"] == "no_area_level_drop"]
    if not drops:
        raise AssertionError("no no_area_level_drop rows in era_shift_verdicts.csv, so this mutation "
                             "has nothing to exonerate and the case would pass vacuously")
    # The most absurd one to clear: the ratio furthest below the line, which is the smallest ratio.
    hit = min(drops, key=lambda r: float(r["ratio_to_own"]))
    hit["verdict"] = "no_area_level_consistent"
    hit["convicted"] = "False"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"refiled {hit['label']} {hit['item']!r} {hit['year']} -- production "
            f"{hit['production']} against a pre-era median of {hit['own_pre_era_median']}, ratio "
            f"{hit['ratio_to_own']} -- as no_area_level_consistent, i.e. reported as fine, which is "
            f"the state the one-sided ratio test left it in")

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


def mutate_derived_count_drifts(root, gpd, make_valid, affinity):
    """Set an `n_<thing>` count to a number the list it names does not have.

    A count column drifting from its list is the cheapest instance of the shape that survived review
    twice: `collapse_groups.ratio_mean_max` disagreeing with its own rounded inputs (issue 457), and
    `cross_label_duplication.smaller_label` naming the LARGER label in all six rows while the column
    beside it stayed correct, because both were derived from the same swapped variables (issue 470).
    Sibling agreement proves nothing when siblings share the defect; only the input does.

    It mutates a row where BOTH the count and the list are populated, which matters: `n_carries` is
    "0" with an EMPTY `carries` on every matched row, and mutating one of those tests nothing because
    the gate correctly ignores a row whose list is empty. My first attempt at this mutation did
    exactly that and reported a miss that was the test's fault, not the gate's.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/collapse_groups.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rd = csv.DictReader(fh)
        rows = list(rd)
        fields = list(rd.fieldnames)
    hit = next((r for r in rows if (r.get("n_labels") or "").strip()
                and (r.get("labels") or "").strip()), None)
    if hit is None:
        raise AssertionError("no row with both n_labels and labels populated, so this mutation tests "
                             "nothing and the case would pass vacuously")
    before = hit["n_labels"]
    hit["n_labels"] = "42"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"set n_labels from {before} to 42 on a row whose `labels` holds "
            f"{len([x for x in hit['labels'].split('|') if x.strip()])} entry(ies), so the count no "
            f"longer describes the list it names")

def mutate_ledger_unit_kind_typo(root, gpd, make_valid, affinity):
    """Typo `unit_kind` so the gate's own filter selects nothing, and see whether it still passes.

    `validate_review_ledger` scopes arms A and B with `pol = [r for r in rows if unit_kind ==
    "polity"]`. So that column decides HOW MUCH the gate checks, and until this case nothing validated
    it. Measured before the fix: typo'ing it on all 256 polity rows took the checked population from
    256 to ZERO and the gate printed "PASS: every banked verdict names a polity that exists" -- its
    strongest claim, on no evidence. That is the shape of issues 407, 412 and 420, this time in the
    scoping of a gate rather than in an arm.

    The mutation typos EVERY polity row rather than one, because one row leaving the population is a
    quiet weakening and all of them leaving is the failure mode -- an empty check that reports
    success. Two arms now catch it: the unit_kind vocabulary, and the floor on how many rows the
    filter may select. `status` is untouched, so arm C stays quiet.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/review_ledger.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rd = csv.DictReader(fh)
        rows = list(rd)
        fields = list(rd.fieldnames)
    n = 0
    for r in rows:
        if (r.get("unit_kind") or "").strip() == "polity":
            r["unit_kind"] = "polty"
            n += 1
    if not n:
        raise AssertionError("no polity-keyed rows in review_ledger.csv, so this mutation cannot "
                             "empty the filter and the case would pass vacuously")
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"typo'd unit_kind on all {n} polity-keyed rows, which empties the population arms A and "
            f"B examine -- before the floor and the vocabulary arm, the gate reported PASS on zero "
            f"rows")

def mutate_ledger_status_typo(root, gpd, make_valid, affinity):
    """Typo one ledger status, the way a hand edit or a new writer would.

    `review_ledger.csv` is the record of what has already been judged, and FOUR tools select banked
    work from it with `status in ("correct", "fixed")` -- 00_intake, 01_match_and_findings,
    02_territorial_evidence and reconcile_quarantine. A status they do not recognise raises nothing:
    the row simply falls out of the filter, so a verdict that WAS reached stops counting as reached
    and its assertion is re-selected for verification as though nobody had looked at it. Nothing
    pinned the vocabulary before this case.

    The mutation is one character on one row -- `correct` -> `corrct` -- because that is the realistic
    failure and because it leaves every other signal quiet: the key still names a live polity, so arm
    A stays silent, and the row is no longer `correct` so arm B (retired-but-judged-correct) cannot
    fire either. Only the vocabulary arm can see it.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/review_ledger.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rd = csv.DictReader(fh)
        rows = list(rd)
        fields = list(rd.fieldnames)
    hit = next((r for r in rows if (r.get("status") or "").strip() == "correct"), None)
    if hit is None:
        raise AssertionError("no `correct` row in review_ledger.csv, so this mutation has nothing to "
                             "typo and the case would pass vacuously")
    hit["status"] = "corrct"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"typo'd the status of {hit.get('key')!r} from `correct` to `corrct`, which drops a "
            f"banked verdict out of the filter four tools use to decide what has already been judged")

def mutate_ledger_write_untruncated_to_atomic(root, gpd, make_valid, affinity):
    """Put back the truncating write that issue 431 removed from the ledger writer.

    `review_ledger.csv` holds every verification decision ever banked, and `01_match_and_findings.py`
    READS it, edits it in memory and writes it back over itself -- so a truncating write that fails
    part-way destroys the input it just consumed. Issue 431 closed that site and three others; this
    mutation restores exactly the shape it had before.

    It is written as a `to_csv` rather than an `open(..., "w")` on purpose. The detector that FOUND
    the original four sites was a grep for `open(x, "w")` and could not see `to_csv` at all -- the
    issue said so itself and called its own count a floor. So this mutation is the one the old
    detector would have missed, which makes it the case that justifies the gate parsing an AST
    instead: if the gate is ever reduced to a regex over `open`, this case goes green while the
    ledger is once again truncated on every run.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/01_match_and_findings.py")
    with open(path, encoding="utf-8") as fh:
        src = fh.read()
    old = "write_csv_atomic(LEDGER, list(_rows[0].keys()), _rows)"
    if old not in src:
        raise AssertionError("01_match_and_findings.py no longer writes the ledger atomically; this "
                             "mutation has nothing to undo, so the case would pass vacuously")
    src = src.replace(old, "pd.DataFrame(_rows).to_csv(LEDGER, index=False)")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(src)
    return ("restored the truncating ledger write in 01_match_and_findings.py as a `to_csv` -- the "
            "call form the grep that found issue 431's four sites was blind to -- so the file that "
            "holds every banked verdict is truncated on every run of the tool that reads it")

def mutate_collapse_indicator_class_flipped(root, gpd, make_valid, affinity):
    """File a multi-measure group as a duplicate key, which points the reader at the wrong remedy.

    The consumer's key excludes `indicator`, the field naming the MEASURE within an item code. So a
    group holding several indicators is several distinct statistics being averaged together -- issue
    13's defect, fixed upstream by splitting the item code -- and NOT a whole and a part colliding on
    one polity, which is fixed by routing or a composition entry. Both are real; the remedies do not
    overlap.

    Counting them as one number is not hypothetical: I published "1,977 groups publish a blend" on
    issue 451 before measuring this axis, and 418 of them (a fifth) are the second kind. The worst
    case is DEU-1920-1938's 1937 population group, which carries FIVE indicators across two labels --
    total, agricultural, economically active, and male/female splits -- and is therefore both kinds at
    once, which is why it publishes 24% of the Reich rather than something between its two labels.

    The mutation relabels the largest multi-indicator group as `true_duplicate_key`. Every other arm
    stays quiet: no value, count, verdict or composition changes, so only the arm that ties the class
    to `n_indicators` can see it. It picks by row count rather than by name because which group is
    largest moves when the panel is rebuilt.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/collapse_groups.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    multi = [r for r in rows if int(r["n_indicators"]) > 1]
    if not multi:
        raise AssertionError("no multi-indicator groups in collapse_groups.csv, so this mutation has "
                             "nothing to misclassify and the case would pass vacuously")
    hit = max(multi, key=lambda r: int(r["n_rows"]))
    before = hit["duplicate_class"]
    hit["duplicate_class"] = "true_duplicate_key"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"relabelled {hit['whep_code']} {hit['item']!r} {hit['year']} -- {hit['n_indicators']} "
            f"distinct measures under one item code -- from {before} to true_duplicate_key, so a "
            f"reader would look for a routing fix that cannot touch it")

def mutate_collapse_mean_outside_range(root, gpd, make_valid, affinity):
    """Publish a "mean" that lies above the largest member of its own group.

    The point of `collapse_groups.csv` is to describe what the consumer's `mean(value)` collapse
    produces, so the one thing the table can never legitimately say is that the collapsed value sits
    outside the range of the values collapsed. That is not a threshold judgement -- it is arithmetic,
    and a row asserting it is describing some other operation (a sum, most likely, which is exactly
    the confusion issue 367 had to clear up and which issue 451 then repeated).

    It dodges every other arm: the identity fields are untouched, the verdict still matches v_min !=
    v_max, n_distinct is unchanged, and `ratio_mean_max` is rewritten to stay consistent with the new
    mean -- so check B's ratio arm and check D stay silent and only the range arm can see it. It picks
    the largest group by row count rather than by name, because which group is largest moves when the
    panel is rebuilt.

    IT MUST ALSO AVOID THE CURATED ANCHORS, and that is not hypothetical: the largest group by row
    count IS one of them (DEU-1920-1938 population 1937, ten rows), so the first version of this
    mutation tripped check C as well and would have passed with the arithmetic arm deleted entirely.
    Anchor keys are excluded from the pick for that reason -- a case that fires two arms tests
    neither.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/collapse_groups.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "_vcg", os.path.join(root, "scripts/validate_collapse_groups.py"))
    vcg = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vcg)
    anchors = set(vcg.ANCHORS)          # read from the gate, so adding an anchor cannot silently
                                        # re-collide with this mutation
    worst = max((r for r in rows if r["verdict"] == "values_differ" and float(r["v_max"]) > 0
                 and (r["whep_code"], r["item"], r["unit"], r["year"]) not in anchors),
                key=lambda r: (int(r["n_rows"]), float(r["v_max"])))
    before = worst["published_mean"]
    vmax = float(worst["v_max"])
    worst["published_mean"] = repr(round(vmax * 1.5, 6))
    worst["ratio_mean_max"] = "1.5"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"moved the published value of {worst['whep_code']} {worst['item']!r} {worst['year']} "
            f"from {before} to 1.5x its own group maximum, keeping the ratio, the verdict and the "
            f"composition consistent with it, so only the arithmetic arm can tell that no mean of "
            f"those {worst['n_rows']} rows can be that number")


def mutate_collapse_parts_relation_dropped(root, gpd, make_valid, affinity):
    """Erase `parts_relation` on a total-beside-parts row that is not an anchor.

    The label is what tells a reader -- and the harmonized build's rule mirrors it -- that the group
    holds a total and its parts rather than siblings. Dropping it leaves every number consistent, so
    only arm F, which recomputes the fingerprint from n_rows, published_mean and v_max, can see it.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/collapse_groups.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    hit = next((r for r in rows if r["parts_relation"] == "total_beside_parts"
                and r["whep_code"] != "USA-1867-1959"), None)
    if hit is None:
        raise AssertionError("no total_beside_parts row outside the anchors, so this tests nothing")
    hit["parts_relation"] = ""
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"erased parts_relation on {hit['whep_code']}/{hit['item']}/{hit['year']}, whose v_max "
            f"{hit['v_max']} is still the sum of its other members")


def mutate_collapse_anchor_silently_agrees(root, gpd, make_valid, affinity):
    """Make a curated anchor read as though the two territories had always agreed.

    The anchors exist because open issues quote specific groups: KOR-1948-2025 publishing 24,900 from
    the peninsula's 29,300 and South Korea's 20,500 is the whole of issue 451's decidable case. If
    that row's value drifts -- from a reroute, an alias, a re-extraction -- the issue text silently
    stops being true, and nothing else in this gate would notice, because a group whose members agree
    is a perfectly ordinary row.

    So the mutation is the realistic one rather than a vandalising one: it lifts the smaller member up
    to the larger, exactly as a "helpful" alias that sent both labels to one series would. Every other
    arm stays quiet BY CONSTRUCTION -- the verdict is rewritten to values_identical to match the new
    v_min == v_max, n_distinct drops to 1 with it, and the mean and ratio are recomputed -- so the row
    is internally flawless and only the pinned anchor can see that the finding evaporated.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/collapse_groups.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    # The KOR-1948-2025 population anchor this used to lift was dissolved by routing (`Korea` now
    # reaches KORP-1948-1953), so it targets the anchor that replaced it: issue 367's US meat total.
    hit = next(r for r in rows if r["whep_code"] == "USA-1867-1959"
               and r["item"] == "meat" and r["year"] == "1950")
    before = f"{hit['v_min']}/{hit['v_max']} -> {hit['published_mean']}"
    hit["v_min"] = hit["v_max"]
    hit["published_mean"] = hit["v_max"]
    hit["ratio_mean_max"] = "1"
    hit["verdict"] = "values_identical"
    hit["n_distinct"] = "1"
    hit["parts_relation"] = ""
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"lifted every US 1950 meat part to the total ({before}), leaving an internally "
            f"consistent values_identical row, so issue 367's total-beside-parts case reads as "
            f"agreement and only the pinned anchor stands between that and a green gate")

def _published_collapse_rows(root):
    path = os.path.join(root, "pipelines/historical-production-harmonized/state/collapse_resolutions.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rd = csv.DictReader(fh)
        return path, list(rd), list(rd.fieldnames)


def mutate_published_collapse_blend(root, gpd, make_valid, affinity):
    """Publish the MEAN of a key's candidates again, as the build did before issue 451.

    The realistic regression: somebody "simplifies" the resolver back to an average. Only the value
    moves -- the resolution, the published source and the rules stay as recorded -- so the row still
    looks like a source_precedence decision, and only re-deriving the value from the candidates (B)
    and checking it is one of that source's own numbers (C) can see a blend was published.
    """
    path, rows, fields = _published_collapse_rows(root)
    hit = next((r for r in rows if r["resolution"] == "source_precedence"), None)
    if hit is None:
        raise AssertionError("no source_precedence row, so this mutation tests nothing")
    vals = [float(x) for part in hit["candidates"].split("|") for x in part.split("=", 1)[1].split(";")]
    before = hit["published_value"]
    hit["published_value"] = repr(sum(vals) / len(vals))
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"replaced {hit['polity_code']}/{hit['year']}'s published {before} by the mean of its "
            f"candidates ({hit['published_value']}), the blend issue 451 measured on 1,706 keys")


def mutate_withheld_key_undocumented(root, gpd, make_valid, affinity):
    """Drop one withheld key from the baseline, as a new contradiction arrives undocumented.

    A withheld key vanishes from the published table. The baseline is what makes that a recorded
    decision rather than silent data loss, so a withheld key the baseline does not list must fail --
    while every other arm stays quiet, because the resolution table itself is untouched.
    """
    path = os.path.join(root, "pipelines/historical-production-harmonized/state/withheld_keys_baseline.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rd = csv.DictReader(fh)
        rows, fields = list(rd), list(rd.fieldnames)
    if not rows:
        raise AssertionError("empty baseline, so this mutation tests nothing")
    gone = rows.pop(0)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"removed {gone['polity_code']}/{gone['year']}/{gone['item_prod_code']}/{gone['unit']} "
            f"({gone['resolution']}) from the baseline while it is still withheld")


def mutate_build_averages_again(root, gpd, make_valid, affinity):
    """Put the pre-451 `summarise(value = mean(.data$value))` back into build.R.

    The table this gate re-derives is written BY build.R, so a build that averages again would keep
    passing on the last committed table until somebody regenerated it. The source arm is what makes
    the regression visible in the commit that introduces it.
    """
    path = os.path.join(root, "pipelines/historical-production-harmonized/build.R")
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    needle = "resolved <- resolve_collapse_groups(candidates)"
    assert needle in text, "build.R no longer calls the resolver where this mutation expects it"
    text = text.replace(needle, needle + "\nblend <- dplyr::summarise(candidates, value = mean(.data$value, "
                        "na.rm = TRUE), .by = \"year\")", 1)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return "build.R"


def mutate_build_drops_arealess_rows(root, gpd, make_valid, affinity):
    """Put the `!is.na(.data$area_code)` filter back into build.R's candidate filter.

    With the package crosswalk this filter silently removed every polity WHEP had not yet synced
    (13,972 publishable rows on 2026-10-08). The table the gate re-derives would still read as
    resolved, because the dropped rows never reach it, so only the source arm can see it.
    """
    path = os.path.join(root, "pipelines/historical-production-harmonized/build.R")
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    needle = "    !is.nan(.data$value)\n  ) |>"
    assert needle in text, "build.R's candidate filter is not where this mutation expects it"
    text = text.replace(needle, "    !is.na(.data$area_code),\n" + needle, 1)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return "build.R"


def mutate_overlap_shrunk_below_floor(root, gpd, make_valid, affinity):
    """Shrink a pinned containment pair's cell count below the floor that made it sayable.

    This has to dodge every OTHER signal in the gate or it would pass for the wrong reason, which is
    the failure mode that made issue 387's selftest case worthless. The identity pins key on
    (code, source, label_a, label_b, relation) and none of those move; the row count is unchanged, so
    the bidirectional ceiling is silent; and the direction counts are rewritten to still add to the
    new total, so the internal-consistency check stays quiet too. ONLY the floor check can see it.

    The floor is the load-bearing constant here -- it is what demoted 18 of 26 first-run containment
    verdicts to `undetermined`, because on one shared cell "the larger side contains the other" is a
    coin flip. A table that kept claiming containment underneath it would be back to issue 355's
    string test, asserting a parent/child relation the evidence does not carry.

    It picks the largest containment by cell count rather than by name, since which pair is largest
    changes when the panel is rebuilt -- the same reason the splice, spike and constant-run mutators
    pick by measurement.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/same_polity_overlaps.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    worst = max((r for r in rows if r["relation"] == "containment"),
                key=lambda r: int(r["shared_cells"]))
    before = worst["shared_cells"]
    worst["shared_cells"] = "3"
    worst["n_equal"] = "0"
    # Keep the direction the row already claims, so only the COUNT falls under the floor.
    if int(worst["n_a_gt_b"]) > 0:
        worst["n_a_gt_b"], worst["n_b_gt_a"] = "3", "0"
    else:
        worst["n_a_gt_b"], worst["n_b_gt_a"] = "0", "3"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"shrank the {worst['whep_code']} {worst['label_a']!r}/{worst['label_b']!r} containment "
            f"from {before} shared cells to 3, keeping its direction and its arithmetic consistent, "
            f"so a parent/child claim rests on a coin flip while every other signal stays quiet")


def mutate_constant_run_shortened(root, gpd, make_valid, affinity):
    """Trim the longest constant run below the pinned length, so it stops being flagged.

    The real defect lives in layer B, which is gitignored and absent here, so it cannot be
    re-injected -- the gate reads the committed table by design. What CAN regress is the table
    understating a run: a regeneration against a changed panel, or an edit, drops `n_values` below
    LONG_RUN and a decade of carried-forward values silently reads as a genuinely flat series.

    Shortening rather than deleting is the sharper test. A deleted row would also move the total and
    could trip the count ceiling instead of the pinned set, so the case could pass for the wrong
    reason; editing `n_values` in place leaves the count untouched and forces signal B to fire alone.

    It picks the longest run by `n_values` rather than by name, because which run is longest changes
    when the panel is rebuilt -- the same reason the splice mutator picks by ratio.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/constant_runs.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    worst = max(rows, key=lambda r: int(r["n_values"]))
    before = int(worst["n_values"])
    worst["n_values"] = "4"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"shortened the {worst['country']} / {worst['item']} run at {worst['year_first']} "
            f"(= {worst['constant']}, {worst['source']}) from {before} values to 4, so a run too long "
            f"to be a rounding floor stops being pinned while the total stays put")


def mutate_potash_joins_the_class(root, gpd, make_valid, affinity):
    """Give a `k` series one under-selected cell, as a widened class would.

    The table's published scope claim is that this defect is confined to `n` and `p`: 8 potassium
    series carry ZERO under-selected cells between them. That claim is load-bearing for the remedy,
    because a fix framed as "nutrient series publish the smallest material" implies potash needs the
    same treatment, and it does not.

    This mutation is the smallest form of that claim breaking, and it is invisible to every other arm.
    `germany / k` has 4 attributable cells and 0 under-selected, so moving it to 1 leaves the census
    row count at 81 (the floor arm), leaves all 8 flagged series untouched (the share, ratio and
    arithmetic arms), and keeps the row's own share consistent with its counts. The verdict stays
    `attributable_no_underselection`, correctly -- 1 of 4 is 25%, below the 60% threshold -- so the
    class-membership arms have nothing to say either. Only the potash scope pin can see it.

    Note the direction: this pin cannot be tripped by a correct REMEDY, which is what separates it
    from the defect count the floor comment deliberately refuses to pin. A remedy drives attribution
    to zero, and `k` is already at zero, so the only thing that moves it is a new finding.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/component_underselection.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    victim = next(r for r in rows if r["item"] == "k" and int(r["n_attributable"] or 0) >= 1)
    na = int(victim["n_attributable"])
    victim["n_underselected"] = "1"
    victim["share_underselected"] = str(round(1 / na, 4))
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"gave {victim['label']} / k one under-selected cell of its {na} attributable, so potash "
            f"joins a class this repo has published as confined to nitrogen and phosphorus, while "
            f"the census count, all 8 findings and every share/ratio identity stay exactly as pinned")


def mutate_period_across_new_break(root, gpd, make_valid, affinity):
    """Inflate one ordinary pair's 1934-1938 value 50x, keeping ratio and verdict self-consistent.

    A new break is exactly what the baseline exists to refuse, and re-deriving ratio and verdict
    from the edited value means arm A stays quiet, so the only arm that can see it is the baseline
    comparison (C). The pair is a mid-ratio one, so the median control barely moves.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/period_across_volumes.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    victim = next(r for r in rows if r["verdict"] == "within_band" and 0.9 < float(r["ratio"]) < 1.1)
    new_val = round(float(victim["value_1934_1938"]) * 50, 4)
    ratio = round(new_val / float(victim["value_1928_1932"]), 6)
    victim["value_1934_1938"], victim["ratio"], victim["verdict"] = str(new_val), str(ratio), \
        "break_higher"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"inflated {victim['label']} / {victim['item']} ({victim['unit']}) 1934-1938 50x with "
            f"ratio and verdict re-derived, so only the baseline of explained breaks can see the "
            f"new unexplained one")


def mutate_period_volume_relabelled(root, gpd, make_valid, affinity):
    """Move one row to a different yearbook volume, leaving its ratio and verdict untouched.

    THE CONTROL IS WHAT THIS GATE PROTECTS, and it is the thing a count cannot protect. The table's
    inference -- that a ratio near a power of ten is a defect -- is available only because the median
    ratio is 1.000 in every volume across 1,655 pairs, i.e. the source computes its own multi-year
    averages correctly as a rule. Group the rows by the wrong volume and that per-volume statistic
    silently changes meaning, while every outlier count stays exactly where it was pinned.

    The period -> volume map is now RESTATED IN THREE PLACES (42_period_volume_provenance.py, its
    gate, and 43_period_vs_dated_consistency.py), so the three drifting apart is a live risk rather
    than a hypothetical one. This mutation is that drift, in its smallest form.

    Relabelling rather than deleting is the sharper test: a deleted row would move the total and the
    verdict counts too, so the case could pass on arm A or D having never exercised the control.
    Verified: on the committed table this fires arm B and nothing else.
    """
    path = os.path.join(root,
                        "pipelines/polity-autoimprove/state/period_vs_dated_consistency.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    victim = next(r for r in rows
                  if r["volume"] == "iia_1925_26" and r["verdict"] == "consistent")
    was = victim["volume"]
    victim["volume"] = "iia_1939_45"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"moved the {victim['label']} / {victim['item']} {victim['period']} pair from {was} to "
            f"iia_1939_45, so the per-volume control statistic is computed over the wrong grouping "
            f"while every ratio, verdict and outlier count stays exactly where it is pinned")


def mutate_period_screen_leaked_to_wheat(root, gpd, make_valid, affinity):
    """Relabel one screened row's item as `wheat`, as a widened screen scope would leave it.

    The 500,000 t threshold in this table means something only because it is confined to tobacco and
    hops: against a world tobacco total of 2-3 Mt a 500 kt national figure is impossible, while 500 kt
    of wheat is an ordinary harvest. So the danger here is not a wrong count -- it is the screen
    reaching an item where the threshold carries no information, which would publish large harvests as
    defects and read as the defect class growing.

    That regression is invisible in every other signal, which is why the mutation rewrites an item in
    place rather than adding a row. The row keeps its period, volume, value and flag, so the row total
    stays 6,163, the screened total stays 341, all four per-period screen counts stay put, the
    late-volume count stays 3,602 and the two clean-volume exonerations are untouched. Only arm E can
    see it.

    It picks a row that is NOT implausible and sits in a LATE volume, so the mutation cannot add a
    clean-volume hit (arm G) or move the era-scope pins (arm H) and make the case pass for the wrong
    reason. Verified: on the committed table this fires arm E and nothing else.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/period_volume_provenance.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    victim = next(r for r in rows if r["implausible_tobacco_hops"] == "no"
                  and r["volume_is_late"] == "yes" and r["era_screened"] == "no")
    was = victim["item"]
    victim["item"] = "wheat"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"relabelled the {victim['country']} / {was} {victim['period']} row "
            f"({victim['value']} t, {victim['volume']}) as `wheat`, so the 500,000 t tobacco screen "
            f"now covers a crop for which 500 kt is an ordinary harvest, while every count in the "
            f"table stays exactly where it was pinned")


def mutate_provenance_raw_product_erased(root, gpd, make_valid, affinity):
    """Blank the raw_product on every attributable row, as an index built per LABEL would leave it.

    20_item_provenance.py indexed raw fingerprints by label alone until 2026-08-19, unioning every
    product that label carries -- `french syria and lebanon` carries 18, so a layer-B `grapes`
    series could score against values belonging to `wine`. Switching to a per-(label, product) index
    withdrew 25 attributions and resolved 25 ambiguities, so the looser version was measurably
    wrong, not merely coarser.

    A regression to it would leave `raw_product` empty while EVERY OTHER SIGNAL stayed healthy: the
    series count, the status counts, the 11 pinned mixtures and the distinctness filter are all
    computed the same way either side of the change. This mutation reproduces exactly that state --
    statuses, labels and shares untouched, only the per-product evidence gone -- so nothing but
    check D can see it.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/item_provenance.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    n = 0
    for r in rows:
        if r["status"] == "attributable" and r.get("raw_product"):
            r["raw_product"] = ""
            n += 1
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"erased raw_product on all {n} attributable rows, the state a label-level index would "
            f"leave, while every status, share, pinned mixture and filter count stays exactly as it "
            f"was")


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
    hit[0]["successor"] = "NNI-1904-1913"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"pointed NWR-1900-1905's successor from {was!r} back at NNI-1904-1913 -- Northern "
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


def mutate_ocr_correction_target_routes_nowhere(root, gpd, make_valid, affinity):
    """Point a tabled OCR correction at a spelling that resolves to nothing.

    This is the failure the table can actually have, and it is invisible everywhere else: the
    entry stays well-formed, the count stays at 12, the OCR label still gets rewritten -- and the
    row lands on a DIFFERENT unresolved label instead of the one it started on. Nothing in the
    pipeline's output distinguishes "unresolved because the spelling was wrong" from "unresolved
    because the correction was wrong", so only a check on the target can see it.

    Mutates `Guatemal`, whose target `Guatemala` resolves to GTM-1821-2025 -- deliberately NOT
    `Bricish Guiana`, the one entry whose target is already expected not to resolve from CI.
    Mutating that one would raise the count to 2 and fire the same arm for the wrong reason.
    """
    import csv as _csv
    path = os.path.join(root, "data/final/source_label_ocr_corrections.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))
        fields = list(rows[0].keys())
    hit = [r for r in rows if r["ocr_label"] == "Guatemal"]
    assert hit, "the `Guatemal` correction moved -- pick another live target"
    assert hit[0]["correct_label"] == "Guatemala", "unexpected target"
    hit[0]["correct_label"] = "Guatemalia"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return ("retargeted the `Guatemal` OCR correction to `Guatemalia`, a spelling no polity "
            "carries, so its two rows would be rewritten onto a label that still routes nowhere")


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


def mutate_value_scale_rule_widened(root, gpd, make_valid, affinity):
    """Stretch the hops-AREA value-scale rule from 1938 to 1945 (issue 416).

    The x10 on hops area is iia_1938_39's alone: iia_1939_45 prints plain hectares, equal to juan on
    all 8 cells with a sibling. A widened rule divides those 8 correct cells by ten -- and every count
    the table carries stays the same in CI, since `observed_rows` is the table's own number. Only the
    pin on the adjudicated rule in full can refuse it there.
    """
    import csv as _csv
    path = os.path.join(root, "data/final/source_value_scale_corrections.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        reader = _csv.DictReader(fh)
        fields = list(reader.fieldnames)
        rows = list(reader)
    hit = [r for r in rows if r["item"] == "hops" and r["unit"] == "ha"]
    assert hit and hit[0]["year_end"] == "1938", "the hops-area rule moved -- pick another rule"
    hit[0]["year_end"] = "1945"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return "widened the iia hops-area /10 rule from 1934-1938 to 1934-1945, over iia_1939_45's plain hectares"


def mutate_volume_conflict_unconvicted(root, gpd, make_valid, affinity):
    """Downgrade the japan 1933 soybean-area cell from `carried_convicted` to `undecided` (issue 424).

    The value-scale table still carries its x10 cell rule, pinned in full, so arms A-C stay quiet: the
    only thing wrong is that nothing convicts the printed value any more -- the state a re-run of
    46_volume_scale_conflicts.py would leave if a neighbour moved. A rule multiplying a cell no
    comparison convicts publishes a guess, and only the cross-check against the conflict table can
    see it.
    """
    import csv as _csv
    path = os.path.join(root, "pipelines/polity-autoimprove/state/volume_scale_conflicts.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        reader = _csv.DictReader(fh)
        fields = list(reader.fieldnames)
        rows = list(reader)
    hit = [r for r in rows if r["layer_b_label"] == "japan" and r["item"] == "soybeans"
           and r["verdict"] == "carried_convicted"]
    assert len(hit) == 1, "the japan soybean conflict moved -- pick another cell"
    hit[0]["verdict"] = "undecided"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return "downgraded japan soybean area 1933 to `undecided` while its x10 cell rule stays"


def mutate_item_withhold_dropped(root, gpd, make_valid, affinity):
    """Delete the iia `wheat` tonnes withhold (issue 375).

    The quiet failure: the table stays well-formed, the other three rules still cover their rows, and
    `wheat` still has a rule (its `ha` one), so the registry arm is satisfied. In the harmonized build
    the 36 dated iia spelt-and-meslin production cells return as FAO wheat and are averaged with
    juan/mitchell's real wheat again. Only the pin on the adjudicated rules can refuse it in CI.
    """
    import csv as _csv
    path = os.path.join(root, "data/final/source_item_withholds.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        reader = _csv.DictReader(fh)
        fields = list(reader.fieldnames)
        rows = list(reader)
    keep = [r for r in rows if not (r["item"] == "wheat" and r["unit"] == "tonnes")]
    assert len(keep) == len(rows) - 1, "the iia wheat tonnes withhold moved -- pick another rule"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(keep)
    return "deleted the iia wheat tonnes withhold, republishing spelt and meslin production as wheat"


def mutate_value_null_printed_zero_withheld(root, gpd, make_valid, affinity):
    """Withhold a zero iia_1938_39 really PRINTS, as if it were a dash (issue 414).

    `fiji / cotton lint / ha / 1933` is a printed digit 0 on iia_1938_39's 1,000 ha grid -- the
    volume's way of writing "under 500 ha" (issue 446), a value. The row is well-formed, cites a
    glyph and a page, and selects one zero-valued layer-B row, so every shape check and (on a
    maintainer's machine) the scope arm pass. Only the pin on the adjudicated cells refuses it.
    """
    import csv as _csv
    path = os.path.join(root, "data/final/source_value_null_corrections.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        reader = _csv.DictReader(fh)
        fields = list(reader.fieldnames)
        rows = list(reader)
    assert not any(r["source_label"] == "fiji" for r in rows), "fiji is adjudicated -- pick another cell"
    rows.append({**rows[-1], "source_label": "fiji", "item": "cotton lint", "unit": "ha",
                 "year": "1933", "evidence_rule": "scan_no_figure", "printed_glyph": "—",
                 "evidence_ref": "scan iia_1938_39 crops_1938_39/400_403algodonsup_prod_rend.pdf p.3",
                 "observed_rows": "1"})
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return "withheld fiji cotton lint area 1933, a digit 0 iia_1938_39 prints on its grid, as a dash"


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


def mutate_lookup_prints_unmaintained_column_bare(root, gpd, make_valid, affinity):
    """Strip the UNMAINTAINED marker from `lookup_known_defect.py`'s provenance line.

    Arm E's whole point is that the marker cannot be quietly removed. The mutation is the exact
    regression it guards: printing `mixing_observed` bare, beside `territory_signal`, which is the
    juxtaposition behind both recorded misreadings (libya in the wiki notes, kwantung on issue 483).
    Nothing about the file's behaviour changes -- it still runs, still prints a provenance block --
    so no other gate and no test can see it."""
    path = os.path.join(root, "scripts", "lookup_known_defect.py")
    src = open(path, encoding="utf-8").read()
    old = ("f\"[STRONGER] mixing_observed={r.get('mixing_observed')!r} \"\n"
           "                  f\"[UNMAINTAINED -- never cite]\")")
    assert old in src, "anchor gone -- re-read the emitting line before trusting this mutator"
    new = "f\"mixing_observed={r.get('mixing_observed')!r}\")"
    open(path, "w", encoding="utf-8").write(src.replace(old, new))
    return ("removed the `[UNMAINTAINED -- never cite]` marker from lookup_known_defect.py's "
            "provenance line, so the column nothing maintains prints bare beside the one that governs")


def mutate_label_provenance_hides_mixing(root, gpd, make_valid, affinity):
    """Mark a span whose values come from ONE territory as coming from two.

    Inverse of the real defect, deliberately: the original state -- no provenance table at all, so
    `serbia` meaning Yugoslavia was invisible -- cannot be re-injected once the file exists. What CAN
    regress is a signal drifting so a mixed span reads clean, at which point the gate stops refusing
    equality claims on it. This goes the other way and requires the ceiling to be breached.

    MUTATES THE SPAN TABLE, because that is what the gate reads. An earlier version perturbed
    `territory_signal` in the LABEL table, and when the gate learned to prefer per-span signals the
    mutation silently stopped biting -- the harness reported "PASSED a mutation it claims to catch",
    which is exactly the state it exists to detect. A mutator has to target the file the gate
    actually consults, and that changed under it.

    Picks its target by scanning for a banked `verified_equal` whose span currently reads clean,
    rather than hard-coding one, since which assertions carry that verdict changes every pass.
    """
    span = os.path.join(root, "pipelines/polity-autoimprove/state/iia_assertion_provenance.csv")
    applied = os.path.join(root, "pipelines/polity-autoimprove/state/verdicts_applied.jsonl")
    ledger = os.path.join(root, "pipelines/polity-autoimprove/state/review_ledger.csv")

    retracted = set()
    with open(ledger, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if (r.get("status") or "") == "issue":
                retracted.add((r.get("key") or "").strip())

    equal_keys = []
    with open(applied, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            v = json.loads(line).get("verdict")
            if not isinstance(v, dict):
                continue
            key = v.get("key") or ""
            if "|iia|" in key and key not in retracted and v.get("confirm_kind") == "verified_equal":
                equal_keys.append(key)

    with open(span, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])

    hit = None
    for r in rows:
        if r["key"] in equal_keys and r["span_signal"] not in ("mixed", "no_dominant_source"):
            if int(r["n_values"] or 0) >= 8:
                hit = r
                break
    assert hit, "no banked verified_equal with a clean, well-sampled span to build the case on"
    hit["span_signal"] = "mixed"
    hit["note"] = "injected: two raw labels above the floor"

    with open(span, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"marked `{hit['key']}` as a span whose values come from two territories at once, so the "
            f"`verified_equal` verdict already banked against it is an equality claim on a span with "
            f"no single territory")

def mutate_ledger_verdict_on_dead_polity(root, gpd, make_valid, affinity):
    """Re-point a banked verdict at a polity code that does not exist.

    The exact state of the ledger until 2026-08-17: four polity-keyed rows judged `correct`
    for codes retired by re-spans (SEN-1886-1959 became SEN-1886-1960 when issue 77 closed a
    one-year hole). Such a row is not a wrong verdict, it is a verdict about nothing -- and it
    silently exempts the row that REPLACED it from ever being examined, because the pipeline
    looks the key up and finds a judgement.

    Nothing else notices: the ledger is not the database, so no polity gate reads it, and the
    conventions gate checks a different file.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/review_ledger.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    head = rows[0]
    ck, cu = head.index("key"), head.index("unit_kind")
    hit = 0
    for r in rows[1:]:
        if len(r) > max(ck, cu) and r[cu] == "polity" and hit == 0:
            r[ck] = "SEN-1886-1959"
            hit += 1
    assert hit == 1, f"expected a polity-keyed ledger row, found {hit}"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows(rows)
    return ("re-pointed a banked verdict at SEN-1886-1959, a code issue 77's re-span retired, "
            "so the ledger judges something that does not exist")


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


def mutate_avoidable_self_referential_area(root, gpd, make_valid, affinity):
    """Give a row with a PUBLISHED stated figure its own polygon's area as polygon_area_km2.

    This is issue 195's tautology, injected: once a row declares what its own geometry
    measures, check A compares the polygon against itself and cannot fail for it -- even
    though source_stated_area_basis.csv already carries an independent figure for that
    (polity, source) which the row could have been checked against instead.

    AFG-1893-1919 is chosen because it HAS a stated figure and declares no area today, so the
    mutation moves it from the honest state into the tautological one, which is the direction
    a careless edit takes. The area is copied from the row's own geometry, so nothing else
    notices: A's divergence is 0.0%, the polygon is unchanged, s2 and containment are untouched.

    The mutation must go into the GEOPACKAGE, not the CSV: validate_polygons reads `claimed`
    from the GeoPackage's attribute table (its line 88), so a CSV-only edit leaves the gate
    measuring the old value and the case silently proves nothing. Verified by making exactly
    that mistake first -- the count stayed at 28 and the gate passed.
    """
    g = gpd.read_file(GPKG)
    eq = g.to_crs("ESRI:54034")
    areas = {r.polity_code: r.geometry.area / 1e6
             for r in eq.itertuples() if r.geometry is not None}
    i = g.index[g.polity_code == "AFG-1893-1919"]
    assert len(i) == 1, f"expected one AFG-1893-1919 row, found {len(i)}"
    i = i[0]
    cur = g.loc[i, "polygon_area_km2"]
    assert cur is None or str(cur).strip() in ("", "nan", "None"), (
        f"AFG-1893-1919 now declares {cur!r}; pick another row that has a stated figure and "
        f"declares no area"
    )
    # str(), not int: CI's pandas raises "Invalid value for dtype 'str'" on an int
    # assignment into a string column while the local version accepts it silently.
    g.loc[i, "polygon_area_km2"] = str(round(areas["AFG-1893-1919"]))
    write_gpkg(g, root)
    return ("gave AFG-1893-1919 its own polygon's area as polygon_area_km2, so check A can only "
            "compare it against itself while a stated figure for it is already published")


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


def mutate_mislabelled_landuse_shift(root, gpd, make_valid, affinity):
    """Relabel Brazil 1947's land-use repair as a x100 decimal shift.

    THIS IS THE STATE THE TABLE SHIPPED IN until 2026-08-14, not an invented edit.
    `06_landuse_consistency.py` tested `recorded / implied` against 100 with a 2%
    window, and 1,918,835 / 18,835 = 101.9 fell inside it — so the row asserted a
    decimal shift while 18,835 x 100 is 1,883,500, a different number from the one
    recorded. The actual fault was two prepended digits.

    It is the right mutation for this gate because nothing else in the repository
    reads this file: the numbers stay exactly as they are, only the stated reason
    changes, so no count moves, no schema breaks, and a consumer that trusts the
    label divides by 100 and lands on 19,188.35 hectares of Brazilian arable land.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/landuse_corrections.csv")
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    target = "1918835.0,18835.0,replace_value,digits prepended"
    assert target in text, "the Brazil 1947 arable repair row is no longer in the table"
    text = text.replace(target, "1918835.0,18835.0,replace_value,decimal point dropped (x100)")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return ("relabelled BRA-1909-2025 1947 arable as a x100 decimal shift, the label the "
            "generator's 2% ratio window really did emit")


def mutate_yield_run_as_clean_power_of_ten(root, gpd, make_valid, affinity):
    """Assert that iia congo green coffee 1922-1934 is off by a clean power of ten.

    THIS IS THE STATE THE TABLE SHIPPED IN until 2026-08-17, not an invented edit.
    `07_yield_consistency.py` wrote `implied_factor_pow10` — the NEAREST power of ten —
    and nothing that said whether the factor is actually one, so this run read as x10
    while the factor that restores the item's reference yield is x26.1. Repairing the
    run by 10 leaves its production 2.6x low, and this is precisely the kind of run
    (114 t recorded against a 1,800 t clean-year level) that gets batch-fixed by
    powers of ten. Issue #111's own headline, "off by a constant power of ten", holds
    for only 14 of the 28 runs naming a column.

    It is the right mutation for this gate because nothing else in the repository reads
    this file: every number stays exactly as it is and only the claim about them changes,
    so no count moves and no schema breaks — the sole thing that can catch it is a gate
    that re-derives the claim from the factor in the same row.
    """
    path = os.path.join(
        root, "pipelines/polity-autoimprove/state/yield_series_corrections.csv"
    )
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    target = "26.1,1,False"
    assert target in text, "the iia congo green-coffee run no longer carries factor 26.1"
    text = text.replace(target, "26.1,1,True")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return ("claimed the iia congo coffee, green 1922-1934 run is off by a clean x10 when "
            "its own factor is x26.1, the unconditional pow10 claim the table really made")

def mutate_yield_run_as_repairable_unseen(root, gpd, make_valid, affinity):
    """License a x100 repair of iia ghana cotton lint 1910-1918 without the source page.

    THIS IS THE CLAIM ISSUE #111 ITSELF MADE, not an invented edit: its table lists
    `iia ghana cotton lint 1910-1918` as "all -2", one of the six series it calls
    "exactly x100", and its follow-up quotes the run's 109.0 as being "within ~9% of 100".
    Both readings measure the run against the item's CROSS-SOURCE reference yield of
    0.140 t/ha. Against Ghana's OWN clean years, which yield 0.071, the factor is 55.0 --
    and 55 is not a power of ten, so a x100 repair would land this series 45% below the
    level its own good years establish. The generator therefore says
    `shift-outside-noise`, and this case restores the licence.

    It is the right mutation for this gate because `repairable_without_source` is the one
    column in either table that authorises editing a cell nobody has seen the page for: a
    false `decimal-shift` is a silent x100 rewrite of seven observations. Nothing else in
    the repository reads the file, every number in the row stays exactly as it is, and only
    the verdict and the published factor change — so no count moves and no schema breaks,
    and the sole thing that can catch it is a gate re-deriving the verdict from the
    residual and the band in the same row.
    """
    path = os.path.join(
        root, "pipelines/polity-autoimprove/state/yield_series_corrections.csv"
    )
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    target = "0.55,shift-outside-noise,,1910;1911"
    assert target in text, "the iia ghana cotton-lint run no longer carries residual 0.55"
    text = text.replace(target, "0.55,decimal-shift,100.0,1910;1911")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return ("licensed an unseen x100 repair of iia ghana cotton lint 1910-1918, whose "
            "residual 0.55 is outside its own clean years' 0.84-1.09 band -- issue #111's "
            "own claim that the run is 'exactly x100'")


def mutate_subnational_aggregate_with_residual(root, gpd, make_valid, affinity):
    """Append the Germany 1937 agricultural-population block as an exact aggregate claim.

    THIS IS THE STATE THE TABLE HAD while 12_subnational_sums.py was being written, not an
    invented edit. The generator's first tolerance was `max(0.5, 0.005 * whole)` — a
    PERCENTAGE window, copied from 10_livestock_consistency.py, where the tables run to five
    figures and it is the right instrument. Here it is not: four keys passed as "the parts sum
    to the stated whole" whose parts are 6, 12, 18 and 31 units short of it, because the
    Berlin row is absent for those population sub-items and Indochina's 1937 parts genuinely
    do not add up. This case restores the largest of the four.

    It is the right mutation for this gate because nothing else in the repository reads this
    file, so no count moves and no schema breaks: the row is arithmetically self-consistent
    (7,098 - 7,116 = -18, exactly what `residual` says) and only its CLAIM is false. A
    consumer acting on `mark_aggregate` drops the whole row as a duplicate of its parts and
    silently loses Berlin's 18,000 agricultural inhabitants — and the only thing that can
    catch it is a gate that asks whether a row calling itself an aggregate has a residual.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/subnational_sums.csv")
    with open(path, "a", encoding="utf-8", newline="") as fh:
        fh.write(
            "fao1952,r_fao_population_1952_10_18.xlsx,Germany,"
            "Germany Eastern; Germany Western,2,r_fao_population_1952_10_18,"
            "population:population agricultural ocupati,1000 people,1937,,"
            "7116.0,7098.0,-18.0,mark_aggregate,,"
            "\"parts sum to the stated whole (7,116.0), so this whole row is an aggregate "
            "of its 2 part row(s) and is_aggregate is False on it\"\n"
        )
    return ("asserted Germany's 1937 agricultural population is the exact sum of its "
            "Eastern and Western zones while the two are 18 (1000 people) short of it, the "
            "claim a 0.5% tolerance really made")


def mutate_irrigated_breach_as_multiple_cropping(root, gpd, make_valid, affinity):
    """Re-label Peru 1950's irrigated-area breach as a possible multiple-cropping case.

    NOT AN INVENTED EDIT: it is the state 13_land_containment.py would have had if the
    crop-area bound had been the only one, which is how it was first written. The crop floor
    legitimately CAN exceed arable land -- harvested area counts a double-cropped field twice --
    so a breach of it is reported and never corrected. The irrigated bound is a different animal:
    irrigated arable land is arable land BY DEFINITION, so a breach of it cannot be cropping
    intensity and dismissing it as one turns the single case no other guard can see back into a
    clean cell. Peru 1950 is exactly that case: arable 600 (1000 ha) against an irrigated 750,
    with the block 1,000 short of its own `use total` -- a deficit that sits UNDER
    06_landuse_consistency.py's 2%-of-total window (2,498), so 06 never sees the block at all.

    It is the right mutation for this gate because nothing else in the repository reads this
    file, so no count moves and no schema breaks: after the edit the row is still internally
    consistent in every re-derivable column (floor, binding_bound and ratio are untouched), and
    only its VERDICT is false. The single thing that can catch it is a gate that asks which bound
    was breached before accepting the cropping-intensity excuse.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/land_containment.csv")
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    target = ",1600.0,replace_value,"
    assert target in text, "PER-1942-2025 1950 no longer proposes 1,600 for its arable cell"
    text = text.replace(
        target,
        ",,review,",
    ).replace(
        "digits dropped: irrigated_arable 750 exceeds arable 600, and the block is 1,000 "
        "short of use total — restoring the leading digit(s) satisfies both",
        "crop area floor 370 over 15 crop(s) exceeds arable 600 (intensity 1.25x); the block "
        "is consistent, so multiple cropping is not excluded and no value is proposed",
    )
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return ("dismissed Peru 1950's irrigated arable land of 750 against a recorded arable of "
            "600 as possible multiple cropping, the escape only the crop-area bound has")


def mutate_short_convention_row(root, gpd, make_valid, affinity):
    """Append a convention row carrying only the FIRST SEVEN columns.

    NOT INVENTED: this is exactly what `apply_verdicts.py` did until issue 24. Its
    `append_dedup` call listed seven fields while the registry has twelve, so every
    convention a verdict taught the pipeline landed as a short row. Read back,
    `flow_type` is empty — and `write_source_flow_flags.py` reads an empty flow_type as
    `production`, so a verdict recording a TRANSIT flow would have published no flag at
    all: the double count that gate exists to expose, arriving through the writer that
    feeds it.

    The mutation is deliberately a plausible NEW entry rather than a corruption of an
    existing one, because that is the shape the defect really has — nothing looks wrong
    until a consumer asks the row a question about a column it never wrote.
    """
    path = os.path.join(
        root, "pipelines/polity-autoimprove/state/source_conventions.csv"
    )
    with open(path, "a", encoding="utf-8", newline="") as fh:
        fh.write(
            "iia,brazil,\"coffee, green\",\"IIA figures under 'brazil' for coffee green "
            "are Santos port shipments, not national output\",\"Placeholder evidence long "
            "enough to pass the minimum-length arm of the gate, so the case can only fire "
            "on the missing columns and not on a short evidence string.\","
            "2026-08-17,assertion-verification (synthetic)\n"
        )
    return (
        "appended a convention row with 7 of the registry's 12 columns, the shape "
        "apply_verdicts.py wrote before issue 24 — its flow_type reads back empty, so a "
        "transit flow would publish as production"
    )


def mutate_convention_flag_without_alias(root, gpd, make_valid, affinity):
    """Give a non-production flow to a convention whose label has no alias row.

    A non-production `flow_type` PUBLISHES the row into data/final/source_flow_flags.csv, and
    write_source_flow_flags.py resolves its `polity_code` from the alias map. A label that reaches
    its polity by iso/name matching -- which most do; only 205 of 832 routings come from an alias --
    has no such row, so the published flag carries an EMPTY polity_code, and 05_magnitude_screen.py
    joins on (source, polity_code, item) and can never match it. The flag reads as a recorded
    decision and does nothing.

    This is not hypothetical: it is what happened when the iia/australia phosphate finding (issue
    372) was first registered, and every gate passed on the inert result.

    THE AUSTRALIA CASE TURNED OUT TO HAVE A DIFFERENT CAUSE, and the correction matters for reading
    this case. I diagnosed it as "australia has no alias row". It has two — both with a BLANK
    `source`, which is a WILDCARD meaning any source — and both `resolve_polities` and this gate's
    own `alias_labels()` required an exact source match, so they skipped those rows along with 188
    of the 995 published aliases covering 81 labels. Fixed; australia now resolves and the flag is
    published. The failure this case guards is real and unchanged, but "no alias row" now means
    genuinely none, wildcard included.

    It picks the first convention whose label is absent from the alias map under those corrected
    semantics, so the case does not depend on any one row surviving; and it sets `origin_iso3` too,
    so check E's "flow with no origin" arm stays quiet and ONLY the alias arm can fire.
    """
    conv = os.path.join(root, "pipelines/polity-autoimprove/state/source_conventions.csv")
    alias = os.path.join(root, "data/final/label_alias_map.csv")
    have = set()
    if os.path.exists(alias):
        with open(alias, newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                if row.get("polity_code"):
                    have.add(((row.get("source") or "").strip(),
                              (row.get("source_label") or "").strip().lower()))
    with open(conv, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    victim = next(r for r in rows
                  if (r.get("label_pattern") or "").strip() not in ("", "*")
                  and ((r.get("source") or "").strip(),
                       (r.get("label_pattern") or "").strip().lower()) not in have)
    victim["flow_type"] = "entrepot_transit"
    victim["origin_iso3"] = "ETH"
    with open(conv, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"flagged {victim['source']}/{victim['label_pattern']} as a non-production flow though "
            f"its label has no alias row, so the published flag would carry an empty polity_code "
            f"and no consumer could ever join it")


def mutate_dead_convention_pattern(root, gpd, make_valid, affinity):
    """Re-point a live convention's `label_pattern` at a label the source never carries.

    This is the silent failure the registry is most exposed to, and it needs no bad faith
    to happen: labels get renamed, re-spanned and re-normalised, and `00_intake.py`
    attaches a convention by NORMALISED SUBSTRING of the label. Miss, and the entry still
    sits in the file, still reads as verified, and reaches no bundle — every verifier
    touching that source goes back to re-deriving what was already settled, or worse,
    routes whole-USSR figures to Russia proper because the note that says not to never
    arrived.

    Nothing else can see it. The file parses, the flow flags regenerate byte-identically
    (the mutated row is a `production` row, so it is not published at all), and the
    pipeline that would notice cannot run in CI.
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
        if r["source"] == "iia" and r["label_pattern"] == "russian federation":
            r["label_pattern"] = "soviet union"      # a label the IIA does not use
            hit += 1
    assert hit == 1, f"expected one iia/russian federation convention, found {hit}"
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = _csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (
        "re-pointed the whole-USSR convention from `russian federation` to `soviet "
        "union`, a label iia never writes, so it attaches to no bundle while still "
        "reading as verified"
    )


def mutate_trace_flow_into_mirror_gaps(root, gpd, make_valid, affinity):
    """Put one trace-quantity flow back into the trade-mirror gap table.

    THIS IS THE SCREEN ISSUE #112 PROPOSED, not an invented edit: "filtered to >=1000x
    (40k)". Measured on the pin, 26,915 of the 39,690 flows above 1000x — 67.8% — have
    their smaller side under one tonne, median 0.1 t against a median 532 t on the other
    side, so the ratio screen alone selects mostly reporting-threshold artefacts in which
    neither figure need be wrong. This mutation shrinks one side of a real disagreement to
    0.02 t, the 25th percentile of that trace population, and leaves everything else
    consistent: the ratio column, `larger_side`, `nearest_pow10` and the row count all
    still agree with each other, so the row reads as an ordinary member of the table.

    Nothing else in the repository reads this file, and the mutated row is still a 1000x+
    ratio between two positive tonnages — which is precisely why only a gate that re-tests
    the ABSOLUTE half of the screen can see it. Admitting the class it belongs to takes the
    investigable set from 12,775 to 39,690 and turns a 0.2% tail into a 0.65% one.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/trade_mirror_gaps.csv")
    with open(path, encoding="utf-8") as fh:
        lines = fh.read().splitlines(keepends=True)
    target = None
    for i, line in enumerate(lines):
        if ",Ice and snow,1993,1.0," in line:
            target = i
            break
    assert target is not None, (
        "the Switzerland/France 1993 'Ice and snow' flow is no longer the table's exp_t=1.0 "
        "row; pick another row whose smaller side is the exporter's"
    )
    old = lines[target]
    new = old.replace(",Ice and snow,1993,1.0,", ",Ice and snow,1993,0.02,")
    assert new != old, "the exp_t field was not rewritten"
    # The ratio has to move with it, or the gate catches the arithmetic instead of the screen
    # and the case proves the wrong thing.
    fields = new.rstrip("\r\n").split(",")
    hi, lo = max(float(fields[7]), float(fields[8])), min(float(fields[7]), float(fields[8]))
    fields[9] = f"{round(hi / lo, 3)}"
    fields[12] = str(int(round(math.log10(hi / lo))))
    lines[target] = ",".join(fields) + "\n"
    with open(path, "w", encoding="utf-8") as fh:
        fh.writelines(lines)
    return ("shrank the exporter's side of the Switzerland->France 1993 'Ice and snow' flow "
            "to 0.02 t, so the row is trace reporting rather than a disagreement — the "
            "class that is 67.8% of what issue 112's ratio-only screen selected")


def mutate_halfdecade_control_dropped(root, gpd, make_valid, affinity):
    """Drop one row out of the CONTROL the power-of-ten reading is measured against.

    `trade_mirror_gaps.csv` reports that 372 of 12,775 ratios (2.9%) sit within 2% of a power
    of ten, and issue #112 read a figure of that shape — its own "21,257 of 178,131 (11.9%)
    within 5% of a clean power of ten" — as proof that the ratios CLUSTER on the decades, the
    signature of a scale error. A share cannot say that. A 2% window on the ratio spans
    log10(1.02/0.98) = 1.74% of a decade, so about 1.7% of any smooth distribution lands in
    it whatever put it there. The claim only becomes a measurement against the same window
    applied half a decade away, at 10^(k+0.5), where a factor of ten cannot reach: 211 rows,
    1.7%, so the real decade-aligned excess is 1.76x — 161 flows out of 12,775.

    That makes the control a DENOMINATOR, and an unchecked denominator is the softest number
    in any self-reported baseline. This mutation flips `ratio_is_halfdecade` off on the
    Australia -> Malaysia 2013 raw-sugar flow (1 t exported against 312,005 t imported, a
    ratio of 312,005 which sits 1.3% below 10^5.5) and then decrements the summary's count
    and re-divides its enrichment to match, so the two files still agree with each other and
    the arithmetic still closes. Nothing about a tonnage changed, the row count is untouched,
    every other derived column is right — and the reported clustering has risen. Only a gate
    that re-derives the control from each row's own ratio can see it; 210 controls against 372
    decades reads as 1.77x, and repeating the trick is how 1.76x becomes whatever a reader is
    told it is.
    """
    gaps = os.path.join(root, "pipelines/polity-autoimprove/state/trade_mirror_gaps.csv")
    summary = os.path.join(root, "pipelines/polity-autoimprove/state/trade_mirror_summary.csv")
    anchor = ("10,Australia,131,Malaysia,162,"
              "Raw cane or beet sugar (centrifugal only),2013,")
    with open(gaps, encoding="utf-8") as fh:
        lines = fh.read().splitlines(keepends=True)
    target = None
    for i, line in enumerate(lines):
        if line.startswith(anchor) and line.rstrip("\r\n").endswith(",True"):
            target = i
            break
    assert target is not None, (
        "the Australia->Malaysia 2013 raw-sugar flow is no longer a half-decade control row; "
        "pick another row whose ratio_is_halfdecade is True"
    )
    lines[target] = lines[target].rstrip("\r\n")[: -len("True")] + "False\n"
    with open(gaps, "w", encoding="utf-8") as fh:
        fh.writelines(lines)

    # And make the summary agree, so the cross-file count check cannot be what fires.
    with open(summary, encoding="utf-8") as fh:
        srows = [ln.rstrip("\r\n").split(",", 1) for ln in fh.read().splitlines() if ln]
    stated = {k: v for k, v in srows}
    controls = int(stated["investigable_ratio_is_halfdecade"]) - 1
    decades = int(stated["investigable_ratio_is_pow10"])
    stated["investigable_ratio_is_halfdecade"] = str(controls)
    stated["investigable_pow10_enrichment"] = f"{round(decades / controls, 3)}"
    with open(summary, "w", encoding="utf-8") as fh:
        for k, _ in srows:
            fh.write(f"{k},{stated[k]}\n")
    return ("flipped the half-decade control off on the Australia->Malaysia 2013 raw-sugar "
            "flow and decremented the summary to match, so the power-of-ten enrichment rises "
            "from 1.76x with no tonnage, row count or other derived column changing")


def mutate_direction_verdict_withdrawn(root, gpd, make_valid, affinity):
    """Return one resolved mirror flow to "nobody knows which side", leaving whep's default.

    THIS IS THE STATE THE REPOSITORY WAS IN BEFORE the availability tie-breaker existed, and
    it is the state `trade_mirror_gaps.csv` is still REQUIRED to be in: a pair of tonnages
    with no third quantity cannot name a guilty side, so that table may not carry a direction
    column at all. What licenses the claim here is production. Mexico reports 195,282 t of
    green onions exported to the United States in 1995; Mexico's entire production that year
    was 71,919 t and its imports 12,936 t, so 84,855 t was everything it had, and the United
    States reports receiving 2 t. whep's rule (R/bilateral_trade.R keeps the exporter's
    figure) keeps the 195,282.

    The mutation withdraws that verdict -- `impossible_side` none, `plausible_side`
    undetermined, `whep_keeps_plausible` unknown -- and changes nothing else. Every tonnage
    still agrees with itself, the ratio is untouched, the row count is unchanged, the flow is
    still in the mirror table, and the summary's `direction_undetermined` count is one of the
    figures this harness's staged copy leaves alone. So the row reads as one of the 3,864
    undecidable flows, and only a gate that re-derives the verdict FROM the availability can
    see that this one was decided and the decision was dropped: 18 flows where whep keeps a
    tonnage the exporter's own supply refutes become 17, and the one that vanishes is
    invisible.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/trade_mirror_direction.csv")
    with open(path, encoding="utf-8") as fh:
        lines = fh.read().splitlines(keepends=True)
    target = None
    for i, line in enumerate(lines):
        if ("Mexico" in line and "Onions and shallots, green" in line
                and ",1995,195282.0," in line and line.rstrip().endswith(
                    ",exporter,importer,false")):
            target = i
            break
    assert target is not None, (
        "the Mexico->USA 1995 'Onions and shallots, green' flow is no longer the table's "
        "exporter-refuted row; pick another row whose plausible_side is `importer`")
    lines[target] = lines[target].rstrip("\r\n").replace(
        ",exporter,importer,false", ",none,undetermined,unknown") + "\n"
    with open(path, "w", encoding="utf-8") as fh:
        fh.writelines(lines)
    return ("withdrew the availability verdict on Mexico->USA 1995 'Onions and shallots, "
            "green' -- 195,282 t exported against 84,855 t of production plus imports -- so "
            "the flow reads as undecidable and whep's exporter preference stands unchallenged")


def mutate_reexport_filed_as_unsourceable(root, gpd, make_valid, affinity):
    """Relabel an entrepot's transit trade as exports nothing could have supplied.

    Issue 14's whole point is that this class is NOT an error: a port that imports and
    re-ships exports far more than it grows, which is why the re-export class is led by the
    Netherlands, Belgium, Hong Kong and Singapore -- #14's own candidate list, arrived at
    from the data. The distinction the table draws is between exports above PRODUCTION
    (a routing label, `reexport`) and exports above production PLUS imports (unsourceable,
    a candidate scale error).

    This mutation moves one re-export row into `exceeds_availability` and touches nothing
    else, so its three tonnages are still internally consistent and both ratio columns still
    check out. The cost is in both directions: a reader triaging the unsourceable class now
    finds ordinary transit trade in it, and the class that #14 asked to have MARKED loses a
    member. Only re-deriving the class from the row's own tonnages against the 1.1x screen
    distinguishes them.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/trade_entrepot_flags.csv")
    with open(path, encoding="utf-8") as fh:
        lines = fh.read().splitlines(keepends=True)
    target = None
    for i, line in enumerate(lines):
        if line.rstrip().endswith(",reexport"):
            target = i
            break
    assert target is not None, "the entrepot table no longer carries a `reexport` row"
    lines[target] = lines[target].rstrip("\r\n")[: -len("reexport")] + \
        "exceeds_availability\n"
    with open(path, "w", encoding="utf-8") as fh:
        fh.writelines(lines)
    return ("filed one re-export row -- exports above production but covered by imports, "
            "which is what an entrepot does -- as exports nothing could have supplied")


def mutate_census_promoted_without_flag(root, gpd, make_valid, affinity):
    """Record a promotion in the census and nowhere else.

    This is the failure the census table invites by existing. Issue 14's whole ask is that a
    transit series be MARKED so an aggregate can exclude it, and the only file an aggregate
    reads is `data/final/source_flow_flags.csv`. A `promote` verdict sitting in
    `entrepot_census.csv` looks like the decision was taken -- the row says so, in a column
    named for exactly that -- while the published flag file still says the series is
    production, so every aggregate keeps double-counting it. Nothing about the census row is
    internally wrong: its tonnages, its modern classes and its year range all still check out,
    which is why only holding the verdict against the flag file catches it.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/entrepot_census.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0].keys())
    target = next((r for r in rows if r["verdict"] == "no_origin_evidence"), None)
    assert target is not None, "the census no longer carries a no_origin_evidence row"
    target["verdict"] = "promote"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"promoted {target['source']} {target['label']} / {target['item']} to an entrepot "
            f"flow in the census only, leaving source_flow_flags.csv -- the file an aggregate "
            f"actually reads -- still calling it production")


def mutate_census_modern_class_stale(root, gpd, make_valid, affinity):
    """Regenerate the entrepot table and leave the census describing the previous run.

    The census carries the modern side of each crossing -- the flow classes, the year range,
    the row count -- copied from `trade_entrepot_flags.csv`. Copied columns are what rot when
    one of two files is regenerated, and they rot silently: `reexport` where the classification
    now says `exceeds_availability` still reads as a perfectly ordinary census row, and a
    reader triaging by class works from the older verdict without knowing it.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/entrepot_census.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0].keys())
    target = next((r for r in rows if r["modern_classes"] == "reexport"), None)
    assert target is not None, "the census no longer carries a reexport-only crossing"
    target["modern_classes"] = "exceeds_availability"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"left {target['source']} {target['label']} / {target['item']} describing its "
            f"modern flow class as exceeds_availability while the entrepot classification "
            f"calls it reexport")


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



def mutate_gridzero_criterion_dropped(root, gpd, make_valid, affinity):
    """Record a series whose smallest observation sits ABOVE the reporting step.

    `min_nonzero == grid` is the entire criterion of `grid_ambiguous_zeros.csv` (issue 446). Being on
    a coarse grid is not suspicious by itself: a series of 500,000-tonne harvests on a 1000-grid
    carries a 0.1% rounding error and its zeros mean exactly what they say. The zeros are ambiguous
    only where the quantity lives at the grid's resolution FLOOR, so that the step below the smallest
    observation is zero and any true value from 1 to half a step lands there. 227 zeros sit in a
    fully-coarse series; 201 survive this condition, and without it the table would grow to every
    coarse series in the panel while asserting nothing.

    The mutation raises one row's `min_nonzero` to the next grid step and changes nothing else, so the
    grid still divides the extremes, the zero accounting still closes, the non-zero floor still holds
    and the total is untouched -- only the criterion arm can see it. It picks the row with the most
    headroom between its grid and its maximum so the raised value stays inside the series' own range,
    and picks by that ratio rather than by name because which series is widest moves when the panel is
    rebuilt.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/grid_ambiguous_zeros.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    cands = [r for r in rows if float(r["max_nonzero"]) >= 2 * float(r["grid"])]
    if not cands:
        raise AssertionError("no row has a maximum at least two grid steps above its floor, so the "
                             "raised value would fall outside the series' own range and the case "
                             "would fire the wrong arm")
    hit = max(cands, key=lambda r: float(r["max_nonzero"]) / float(r["grid"]))
    hit["min_nonzero"] = str(int(float(hit["grid"]) * 2))
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"{hit['source']}/{hit['country']}/{hit['item']} min_nonzero raised to "
            f"{hit['min_nonzero']} above its grid of {hit['grid']}")


def mutate_gridzero_dated_year_dropped(root, gpd, make_valid, affinity):
    """Drop a dated zero from `zero_years` without decrementing `zeros_dated`.

    This is the bug the table actually shipped with. The generator listed only dated years while
    counting every zero, because a `.dropna()` discarded the `period` rows silently -- so four rows
    carried a `zero_years` list shorter than their own `zeros` and nothing in the table explained the
    gap. The split into `zeros_dated`/`zeros_undated` exists because the two are not equally exposed:
    a zero on a period row never reaches the R package (`build.R` filters `!is.na(year)`), so
    `zeros_dated` is the consumer-facing number.

    The mutation removes the last listed year and leaves every count alone, which is exactly the
    shape of the original defect: the totals all still agree with each other, and only the arm tying
    the LIST to `zeros_dated` can see that a year has gone missing.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/grid_ambiguous_zeros.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    cands = [r for r in rows if len([y for y in r["zero_years"].split(";") if y.strip()]) >= 2]
    if not cands:
        raise AssertionError("no row lists two or more dated zero years, so dropping one would empty "
                            "the column rather than shorten it")
    hit = max(cands, key=lambda r: len(r["zero_years"].split(";")))
    kept = [y for y in hit["zero_years"].split(";") if y.strip()][:-1]
    hit["zero_years"] = ";".join(kept)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"{hit['source']}/{hit['country']}/{hit['item']} zero_years shortened to {len(kept)} "
            f"while zeros_dated stays {hit['zeros_dated']}")


def mutate_attribution_outside_the_blind_spot(root, gpd, make_valid, affinity):
    """Claim a cell provenance for a series that already has one.

    `cell_attribution.csv` exists to fill `item_provenance`'s blind spot: the 134 series its 60% share
    floor can only call `unattributable` (issues 372, 443). Its authority depends entirely on staying
    inside that scope -- a row for an `attributable` series asserts a SECOND, competing provenance for a
    series the other table already names, and a consumer joining both would get two answers with nothing
    to choose between them.

    The mutation appends a row for a series that is `attributable` in item_provenance, with its counts
    made self-consistent and its product taken from the crosswalk, so the schema, arithmetic and
    crosswalk arms all stay quiet and only the scope arm can see it. Getting that isolation right
    mattered: the first version left the counts inconsistent and tripped the arithmetic arm instead,
    which would have left the scope arm unproven.
    """
    import csv as _csv
    path = os.path.join(root, "pipelines/polity-autoimprove/state/cell_attribution.csv")
    prov = os.path.join(root, "pipelines/polity-autoimprove/state/item_provenance.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))
        fields = list(rows[0])
    with open(prov, newline="", encoding="utf-8") as fh:
        ok = [r for r in _csv.DictReader(fh) if r["status"] == "attributable" and r["raw_product"]]
    if not rows or not ok:
        raise AssertionError("no rows, or no attributable series to borrow, so this mutation would "
                             "assert nothing")
    t = ok[0]
    rows.append({**rows[0], "layer_b_label": t["layer_b_label"], "item": t["item"],
                 "unit": t["unit"], "raw_product": t["raw_product"], "raw_label": t["raw_label"],
                 "cells_for_this_label": "1", "cells_in_series": "1"})
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def mutate_precision_contradicts_the_registry(root, gpd, make_valid, affinity):
    """Give a source a coarse grid it has no convention for.

    `source_value_precision.csv` is the machine-readable form of grids already registered in
    `source_conventions.csv` with their own re-tests (issue 446). Its value depends entirely on the two
    agreeing: a precision table that contradicts the registry justifying it is worse than no table,
    because a consumer joining it inherits a claim about a source with nothing standing behind it.

    The mutation promotes a `fao1952` row to `coarse_1000` -- fao1952 is genuinely fine (1.1% on a
    1000-grid, 12% sub-unit) and has no grid convention. Its shares are raised to match so the
    arithmetic and verdict-re-derivation arms stay quiet and only the cross-check can see it.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/source_value_precision.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    hit = next((r for r in rows if r["source"] == "fao1952"), None)
    if hit is None:
        raise AssertionError("no fao1952 row to promote, so this mutation would assert nothing")
    hit["share_grid_1000"], hit["share_grid_100"] = "0.95", "0.99"
    hit["verdict"] = "coarse_1000"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def mutate_grid_channel_drops_the_coarsest_rule(root, gpd, make_valid, affinity):
    """Make the resolver keep the FINEST grid when it merges identical rows (issue 446).

    the resolver merges several identical source rows into one harmonized row, and the mean of values on a
    1000-grid is no finer than they are, so the row must keep the coarsest contributor's grid. Keeping
    the minimum instead publishes a narrower interval than any input supports -- and still carries a
    `value_grid` column, so nothing downstream looks wrong. The R cannot run in CI, so the gate reads
    its source text for the rule.
    """
    path = os.path.join(root, "pipelines/historical-production-harmonized/R/resolve_collapse_groups.R")
    with open(path, encoding="utf-8") as fh:
        src = fh.read()
    old = "grid = coarsest_grid(g$value_grid)"
    if old not in src:
        raise AssertionError("resolve_collapse_groups.R no longer merges value_grid with coarsest_grid(), so this "
                             "case would pass vacuously")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(src.replace(old, "grid = min(g$value_grid, na.rm = TRUE)"))
    return "the resolver merges identical rows keeping value_grid with min() instead of the coarsest contributor"


def mutate_grid_channel_derivation_ignores_eras(root, gpd, make_valid, affinity):
    """Key the series grid WITHOUT the era, so a fine early volume hides a coarse late one.

    That is exactly how `iia` reads: its pre-1934 volumes resolve to the unit and its 1934+ volumes to
    100-1000, so one grid over the whole series is 1 and every late value reads as exact. The mutation
    removes `era` from the series key in `matchlib.value_precision`; the synthetic frame in the gate
    has an iia series spanning both eras and must see the late grid collapse.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/matchlib.py")
    with open(path, encoding="utf-8") as fh:
        src = fh.read()
    old = '"unit": df["unit"], "ind": ind, "era": era})'
    if old not in src:
        raise AssertionError("matchlib.value_precision no longer builds its series key this way, so "
                             "this case would pass vacuously")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(src.replace(old, '"unit": df["unit"], "ind": ind, "era": "all"})'))
    return "value_precision's series key no longer includes the era"


def mutate_hierarchy_subfloor_without_the_exemption(root, gpd, make_valid, affinity):
    """Keep a below-floor row while removing what earns it its place.

    The generator's floor is MIN_CELLS = 3, with ONE narrow exemption: a group of fewer cells survives
    only if every named child is present, there are at least two of them, every cell is exact, and at
    least one cell's whole is not a round number. That is what makes a single cell proof --
    `Korea` = `Korea South` + `Korea North`, 108.9 = 98.9 + 10.0, which settled a question two issues
    had left open (#355, #407).

    An exemption is the natural place for a weak row to hide, so the gate RE-DERIVES it rather than
    trusting that a sub-floor row earned its way in. The mutation keeps the row and its cell count but
    reduces it to a single present part, which is exactly the shape the exemption refuses -- one child
    equal to its parent in one cell is a duplicate or a coincidence, and one cell cannot tell which.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/label_hierarchy_identity.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    hit = next((r for r in rows if int(r["cells"]) < 3), None)
    if hit is None:
        raise AssertionError("no below-floor row present, so the exemption is unexercised and this "
                             "case would pass vacuously")
    hit["n_parts_present"] = "1"
    hit["parts_present"] = hit["parts_present"].split("|")[0].strip()
    hit["verdict"] = "duplicate_of_whole_by_one_child"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def mutate_hierarchy_fabricated_tree(root, gpd, make_valid, affinity):
    """File a label as a part of another that is not its prefix.

    `label_hierarchy_identity.csv` decides whether a source's nested labels PARTITION a territory or
    DUPLICATE it, using the source's own arithmetic: `fao1952` prints rye area 1,666 + 1,209 + 3 = 2,878
    for Germany's three subdivisions against 2,878 for the Reich, 28 of 28 cells exact (issues 411, 450).

    THIS IS THE ARM THAT EXISTS BECAUSE THE GENERATOR GOT IT WRONG. An earlier version admitted any
    non-alphanumeric separator as a hierarchy boundary, so `guinea-bissau` was filed as a part of
    `guinea` and the table published a fabricated relationship at a plausible 0.89 ratio over 8 cells.
    Every arithmetic arm stayed green, because the ratios were real -- only the relationship was
    invented. So the tree must be re-verified from the label text, not inferred from the numbers.

    The mutation appends exactly that row: a hyphen-separated child, with internally consistent
    arithmetic and a verdict that classify() agrees with, so the schema, arithmetic, verdict and
    baseline arms all stay quiet and only the tree arm can see it.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/label_hierarchy_identity.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    if not rows:
        raise AssertionError("the table is empty, so this mutation has nothing to add to and the case "
                             "would pass vacuously")
    rows.append({**rows[0], "source": "iia", "whole_label": "guinea", "n_kids": "1",
                 "n_parts_present": "1", "parts_present": "guinea-bissau", "cells": "8",
                 "exact_cells": "0", "median_ratio": "0.8926", "min_ratio": "0.8",
                 "max_ratio": "0.95", "verdict": "subset_all_parts", "items": "rice paddy"})
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def mutate_hierarchy_verdict_upgraded(root, gpd, make_valid, affinity):
    """Promote a shortfall to a proven partition without touching its numbers.

    The verdict is the column other issues quote -- "these labels partition the territory" is a
    different instruction to a consumer than "they fall short of it". Relabelling is the cheapest way
    to make the table say something the arithmetic does not, so the gate re-derives every verdict by
    importing the generator's own classify() and re-running it on the row's recorded numbers.

    The mutation rewrites one `subset` verdict as `partition` and leaves the ratios, cell counts and
    label tree exactly as they were, so only the re-derivation arm can see it.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/label_hierarchy_identity.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    hit = next((r for r in rows if r["verdict"].startswith("subset")), None)
    if hit is None:
        raise AssertionError("no subset row to promote, so this mutation would assert nothing")
    hit["verdict"] = "partition"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def mutate_hierarchy_baseline_identity_dropped(root, gpd, make_valid, affinity):
    """Delete a baselined identity, the way a silently-narrowed rebuild would.

    The three BASELINE rows are exact identities printed by the source itself and cited on issues 411,
    449 and 450. The failure mode a count cannot catch is one of them QUIETLY LEAVING the table -- a
    generator change that narrows the label tree, tightens a floor or drops a source removes the
    evidence those issues rest on while every surviving row stays perfectly consistent.

    The mutation drops the Germany 3-of-3 row and nothing else. The baseline is bidirectional by
    design: a legitimate change to one of these identities must update BASELINE in the same commit.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/label_hierarchy_identity.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    keep = [r for r in rows if not (r["whole_label"] == "germany" and r["n_parts_present"] == "3")]
    if len(keep) == len(rows):
        raise AssertionError("the Germany 3-of-3 partition row is already absent, so the case would "
                             "pass vacuously -- the gate's baseline arm should already be failing")
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(keep)


def mutate_underselection_census_becomes_a_findings_list(root, gpd, make_valid, affinity):
    """Drop the clean series, leaving only the eight findings -- the table's own previous shape.

    This gate used to record, correctly, that neither the defect count nor `n_attributable` could
    carry a floor: a remedy publishing a genuine P2O5 total makes the published value match no raw
    material, so attribution collapses alongside the fix and both counts go to zero. "A regeneration
    silently returning zero rows passes" was left as a stated residual risk.

    Making the table a CENSUS of in-scope series closes it, because the series survive a remedy while
    a broken regeneration destroys them. This mutation is the failure that floor exists for, in its
    most plausible form: every surviving row is still internally consistent, every finding is still
    present and correct, and the eight defects still print. Only the count of series in scope moves.
    """
    import csv as _csv
    path = os.path.join(root, "pipelines/polity-autoimprove/state/component_underselection.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))
        fields = list(rows[0].keys())
    keep = [r for r in rows if r["verdict"] == "underselects_minor_component"]
    assert keep and len(keep) < len(rows), "the table is no longer a census -- this case is obsolete"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(keep)
    return (f"dropped the {len(rows) - len(keep)} clean series, leaving only the {len(keep)} "
            f"findings -- every one still correct, and nothing but the census count changed")


def mutate_underselection_picked_is_the_maximum(root, gpd, make_valid, affinity):
    """Record a series whose picked material IS the same-year maximum.

    `component_underselection.csv` records `iia` nutrient series that consistently publish the SMALLEST
    of several materials the source prints side by side (issue 490). `spain / p` reads 5,400 t of
    phosphate rock while the same page prints 999,607 t of calcium superphosphate, 15 of 15 cells.

    The condition that a picked value be under HALF the same-year maximum is the finding itself, and it
    is what separates this class from issue 379's oscillation gate: a series that picks the largest
    material, or a middling one, is not under-selecting anything. Without the condition the table would
    admit every nutrient series in the panel while asserting nothing.

    The mutation sets one row's picked value equal to its own maximum and updates `worst_ratio` to 1 to
    match, so the arithmetic arm stays quiet and only the under-selection arm can see it -- the counts,
    the share, the floor and the vocabulary are all left untouched. It picks the row by the largest
    ratio rather than by name, since which series is worst moves when the panel is rebuilt.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/component_underselection.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    # FLAGGED ROWS ONLY. The table became a CENSUS of in-scope series, so most rows are clean and
    # carry an empty `worst_ratio`; `max()` over all of them raises on the empty string. The gate was
    # right and this mutation had simply stopped being able to run -- caught by the harness, not by
    # anything in the gate.
    flagged = [r for r in rows if r.get("verdict") == "underselects_minor_component"]
    if not flagged:
        raise AssertionError("no flagged series, so this mutation has nothing to weaken and the "
                             "case would pass vacuously")
    hit = max(flagged, key=lambda r: float(r["worst_ratio"]))
    hit["worst_picked_value"] = hit["worst_max_value"]
    hit["worst_ratio"] = "1"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"{hit['label']}/{hit['item']} picked value raised to its own same-year maximum "
            f"({float(hit['worst_max_value']):,.0f}), so it under-selects nothing")


def mutate_constantrun_witness_is_cross_era(root, gpd, make_valid, affinity):
    """Point a run's in-volume witness at a year from a different yearbook volume.

    `constant_runs.csv` only ever contains runs that have finer evidence SOMEWHERE in their series --
    a run consistent with its grid is never emitted -- so `n_finer_elsewhere` is positive by
    construction and cannot distinguish the two cases that matter (issue 366). If the finer value
    comes from a different volume, whose grid was finer, the run is its own volume's resolution limit
    and nothing is wrong. If it comes from the SAME volume, that volume could express the finer figure
    and printed a round number anyway.

    Reading the cross-era column as though it were the same-volume one is not hypothetical: it is the
    claim issue 366 was retitled to withdraw. `finer_in_volume_year` exists to make the distinction
    visible, and this mutation moves a witness to 1910 -- a year in the 1909-1921 volume only, sharing
    no window with the late-1930s runs that carry witnesses -- so the row asserts same-volume evidence
    while holding cross-era evidence.

    Nothing else moves: the constant, the grid, the run bounds and the counts are untouched, so only
    the arm comparing the witness year's volumes against the run's can see it.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/constant_runs.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    cands = [r for r in rows if (r.get("finer_in_volume_year") or "").strip()
             and int(r["year_first"]) >= 1932]
    if not cands:
        raise AssertionError("no run carries an in-volume witness with a late start, so moving one to "
                             "1910 would not cross a volume boundary and the case would pass vacuously")
    hit = max(cands, key=lambda r: int(r["n_values"]))
    hit["finer_in_volume_year"] = "1910"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"{hit['country']}/{hit['item']} witness moved to 1910, which shares no volume window "
            f"with its {hit['year_first']}-{hit['year_last']} run")


def mutate_precision_row_recoarsened(root, gpd, make_valid, affinity):
    """Re-coarsen ONE row of the precision table, leaving constant_runs.csv untouched.

    The verdict column in `constant_runs.csv` is a JOIN of two committed tables, and the failure a
    join has that neither table has alone is one side moving without the other. `iia`'s pre-1934 `ha`
    grid is the load-bearing row: it is measured `fine` (9.8% on a 1000-grid), which is what makes
    eight of the eleven REFUTED runs refuted -- saint vincent's 400 ha for nine years is only a
    finding because that volume reported to the hectare. Flip that one word to `coarse_1000` and the
    innocent explanation covers them, so the residue this issue exists to isolate evaporates.

    The point of mutating the PRECISION table rather than the verdict is that every count stays put:
    `constant_runs.csv` still says REFUTED eleven times, the 15-run residue is unchanged by identity,
    and the schema arm is satisfied. Only the arm that RE-DERIVES each verdict from the other table can
    see it -- which is why that arm restates the rule instead of importing the generator's `judge()`,
    since an imported rule would move with the table it reads.

    Nothing else in this harness would catch it either: `validate_value_precision.py` re-derives its
    verdict from the row's own shares and would reject this edit, but it knows nothing about the runs,
    so a rebuild of the precision table that legitimately moved the row would pass there and silently
    reclass eight runs here.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/source_value_precision.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    hit = [r for r in rows if (r["source"], r["unit"], r["era"]) == ("iia", "ha", "pre-1934")]
    if len(hit) != 1 or hit[0]["verdict"] != "fine":
        raise AssertionError(
            "iia/ha/pre-1934 is no longer a single `fine` row in source_value_precision.csv, so "
            "re-coarsening it would not reclass the runs that rest on it and the case would pass "
            "vacuously")
    runs = os.path.join(root, "pipelines/polity-autoimprove/state/constant_runs.csv")
    with open(runs, newline="", encoding="utf-8") as fh:
        affected = [r for r in csv.DictReader(fh)
                    if (r["source"], r["unit"], r["precision_era"]) == ("iia", "ha", "pre-1934")]
    if not any(r["country"] == "fiji" for r in affected):
        raise AssertionError("no fiji run is judged against iia/ha/pre-1934 any more; the case pins "
                             "that name, so it would fire without naming the defect")
    hit[0]["verdict"] = "coarse_1000"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return (f"iia/ha/pre-1934 re-coarsened from `fine` to `coarse_1000`, so the {len(affected)} runs "
            f"judged against it now have an innocent explanation the committed verdicts deny, with "
            f"every count and the pinned residue untouched")


def mutate_filled_run_relabelled_unresolved(root, gpd, make_valid, affinity):
    """Re-file one CARRIED_FORWARD run as UNRESOLVED, consistently, so only the census can see it.

    `denmark / potatoes / ha` 54,000 for ten years against a prior 54,100 is this issue's cleanest
    carried-forward exhibit. The mutation rewrites BOTH `shape` and `disposition` to the unresolved
    pair, so the arm that re-derives a disposition from its shape and verdict has nothing to object
    to and the schema arm is satisfied; what moves is the census (one fewer filled run) and the
    identity pin on the filled set. That is the failure the gate exists for: a relaxed generator
    that stops recognising a carried-forward value would regenerate a self-consistent table in which
    a filled gap quietly reads as an observation.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/state/constant_runs.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0])
    hit = [r for r in rows if (r["source"], r["country"], r["item"], r["unit"], r["year_first"])
           == ("juan", "denmark", "potatoes", "ha", "1902")]
    if len(hit) != 1 or hit[0]["disposition"] != "CARRIED_FORWARD":
        raise AssertionError("juan denmark potatoes 1902 is no longer a single CARRIED_FORWARD run, so "
                             "relabelling it would not move the census and the case would pass vacuously")
    hit[0]["shape"], hit[0]["disposition"] = "UNCLASSIFIED", "UNRESOLVED"
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return "juan denmark potatoes 54,000 x10 re-filed from CARRIED_FORWARD to UNRESOLVED, consistently"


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
    path = os.path.join(root, "pipelines/polity-autoimprove/17_constant_runs.py")
    with open(path, encoding="utf-8") as fh:
        src = fh.read()
    needle = ("        except BaseException:\n"
              "            if os.path.exists(tmp):\n"
              "                os.unlink(tmp)\n"
              "            raise")
    if needle not in src:
        raise AssertionError("17_constant_runs.py no longer carries the unlink handler in the expected "
                             "shape, so this mutation would silently do nothing")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(src.replace(needle, "        except BaseException:\n            raise", 1))
    return "17_constant_runs.py's atomic writer can now leak its temp file on any write error"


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

def _queue_rewrite(root, name, edit):
    """Rewrite one adjudication-queue CSV in the scratch tree through `edit(rows, fields)`."""
    path = os.path.join(root, "pipelines/polity-autoimprove/state", name)
    with open(path, newline="", encoding="utf-8") as fh:
        rd = csv.DictReader(fh)
        rows, fields = list(rd), list(rd.fieldnames)
    if not rows:
        raise AssertionError(f"{name} has no rows, so this mutation has nothing to edit")
    what = edit(rows, fields)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return what


def mutate_queue_quarantine_orphan_candidate(root, gpd, make_valid, affinity):
    """A quarantine candidate naming a polity the database does not hold (the #17/#244 class)."""
    def edit(rows, fields):
        rows[0]["candidate"] = "ZZZ-1800-1801"
        return f"quarantine.csv row 1 candidate -> ZZZ-1800-1801 ({rows[0]['key']})"
    return _queue_rewrite(root, "quarantine.csv", edit)


def mutate_queue_resolved_same_candidate(root, gpd, make_valid, affinity):
    """A `route_changed` archive row whose current candidate equals the one it says changed."""
    def edit(rows, fields):
        hit = next(r for r in rows if r["resolution"] == "route_changed")
        hit["current_candidate"] = hit["candidate"]
        return f"quarantine_resolved.csv {hit['key']} current_candidate -> its own candidate"
    return _queue_rewrite(root, "quarantine_resolved.csv", edit)


def mutate_queue_suspect_page_retired(root, gpd, make_valid, affinity):
    """A suspect-page finding re-pointed at a retired/superseded polity."""
    with open(os.path.join(root, "data/final/polities_database.csv"), newline="",
              encoding="utf-8") as fh:
        dead = next(r["polity_code"] for r in csv.DictReader(fh)
                    if r["wiki_status"] in ("retired", "superseded")
                    and os.path.exists(os.path.join(
                        root, "wiki/polities", r["polity_code"].lower() + ".md")))
    def edit(rows, fields):
        rows[0]["polity_code"] = dead
        return f"suspect_wiki_pages.csv row 1 polity_code -> {dead}"
    return _queue_rewrite(root, "suspect_wiki_pages.csv", edit)


def mutate_queue_findings_column_dropped(root, gpd, make_valid, affinity):
    """A column dropped from the findings archive, so every reader of `reason` sees nothing."""
    def edit(rows, fields):
        fields.remove("reason")
        for r in rows:
            r.pop("reason")
        return "wiki_findings_resolved.csv lost its `reason` column"
    return _queue_rewrite(root, "wiki_findings_resolved.csv", edit)


def mutate_quarantine_fallback_resolves(root, gpd, make_valid, affinity):
    """Strip reconcile_quarantine.py's refusal, letting a fallback route close an adjudication.

    assertions.json is gitignored per-run state, absent on any fresh checkout, and the tool then
    re-derives routes through the deterministic matcher. That matcher cannot reproduce an
    ADJUDICATED routing -- reproducing it is what the adjudication exists to record -- so a row
    decided rather than derived reads as "route_changed" and is dropped and archived as resolved.

    Measured 2026-09-01: 10 of 43 quarantine rows carry a candidate the matcher cannot re-derive,
    7 with a bundle agreeing the route is unchanged. Toggling only that file's presence moves
    `rwanda|mitchell|1953-1960` from KEEP to DROP, and the archived row would carry the reason
    "the recorded disagreement ... no longer applies" -- produced by a missing file, not the data.

    The mutation removes only the guard, leaving the --dry-run exit, the write and the classifier
    intact, so the module parses and runs and every other arm stays quiet. Nothing else in the
    harness can see it: with assertions.json present the tool behaves identically either way.
    """
    path = os.path.join(root, "pipelines/polity-autoimprove/reconcile_quarantine.py")
    with open(path, encoding="utf-8") as fh:
        src = fh.read()
    start = "if not os.path.exists(ASSERTIONS)"
    end = "# ---------- archive, then rewrite ----------"
    if start not in src or end not in src:
        raise AssertionError("reconcile_quarantine.py no longer carries the fallback guard and the "
                             "archive block in the expected shape; this mutation would do nothing")
    i, j = src.index(start), src.index(end)
    if i > j:
        raise AssertionError("the guard already follows the write, which is the defect itself")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(src[:i] + src[j:])
    return "reconcile_quarantine.py can now close adjudications on re-derived routes"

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

def mutate_data_errors_entry_uncovered(root, gpd, make_valid, affinity):
    """Append a defect-registry entry that no re-test covers.

    `state/data_errors.csv` holds this repo's per-cell adjudications, and the sentence they are
    trusted on -- "42 entries / 404 claims still reproduce" -- comes from 35_retest_data_errors.py,
    which needs the gitignored layer-B panel and cannot run in CI. Before issue 631 nothing else
    checked coverage either: measured 2026-09-01, a fabricated entry left ALL 90 gates green, and
    only the hand-run suite noticed ("1 of 43 entries are not yet re-tested"), and only when
    somebody ran it.

    The mutation appends one well-formed row with a fresh issue_id and no matching CHECKS key. The
    file stays valid CSV, every other entry keeps its check, and no measurement changes -- so every
    other arm and every other gate stays quiet. It is visible only to a check that asks whether the
    registry and its re-test still describe the same set.
    """
    import csv as _csv

    path = os.path.join(root, "pipelines/polity-autoimprove/state/data_errors.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))
    if not rows:
        raise AssertionError("data_errors.csv is empty, so this mutation would add the only entry "
                             "and the gate's liveness arm would fire instead of its coverage arm")
    fields = list(rows[0].keys())
    new = {f: "" for f in fields}
    new.update({"issue_id": "zzz-selftest-uncovered-entry", "source": "iia", "label": "atlantis",
                "commodity": "unobtainium",
                "summary": "Injected by selftest_gates.py: an entry no re-test covers."})
    rows.append(new)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return "data_errors.csv now carries an entry that no re-test in 35_retest_data_errors.py covers"

def mutate_crosssource_one_entry_absorbs_all(root, gpd, make_valid, affinity):
    """Attribute every cross-source cell to one registry entry, making the zero ceiling unreachable.

    `BASELINE_UNEXPLAINED = 0` is only a check if some cell CAN be unexplained. Until issue 635 none
    could: `coverage()` ignored the registry's `polity_code` column, so an entry declaring 17 codes
    with `commodity = (all)` and a placeholder label matched 804 of 804 cells. The arm had never
    convicted anything, and it was masking 8 real disagreements at 10-14x -- czech `beans, dry` x7
    (the yearbooks print two series and layer B keeps one) and yugoslav `sunflower seed` (production
    x10 on an area both sources agree on), both since registered.

    The mutation rewrites only `known_defect`, setting every cell to that one entry. Every other
    column is untouched, every citation still resolves, every ratio still matches its own values,
    and no cell becomes unexplained -- so arms A-E stay green and the table looks better attributed,
    not worse. That is the shape of the original defect: each individual attribution was defensible
    and the aggregate made the gate blind.
    """
    import csv as _csv

    path = os.path.join(root, "pipelines/polity-autoimprove/state/cross_source_agreement.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))
    if not rows:
        raise AssertionError("cross_source_agreement.csv is empty, so this mutation would do nothing")
    ids = sorted({i for r in rows for i in r["known_defect"].split(";") if i})
    if not ids:
        raise AssertionError("no cell carries a known_defect, so there is no entry to widen")
    for r in rows:
        r["known_defect"] = ids[0]
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = _csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    return f"every cross-source cell is now attributed to {ids[0]!r}, so nothing can be unexplained"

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
    victim = rows[0]["member_code"]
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
        "validate_source_splices.py",
        mutate_source_splice_hidden,
        "not one any more",
        "a recorded source seam deleted from the table, so a x100 scale break at a splice goes "
        "unaccounted for and the count ceiling silently gains headroom",
    ),
    (
        "validate_constant_run_verdicts.py",
        mutate_precision_row_recoarsened,
        "fiji / tea (ha)",
        "one side of a two-table join moved without the other, so 8 runs the source's own measured "
        "precision now explains are still published as REFUTED — the counts, the residue and the "
        "schema all stay exactly where they were pinned",
    ),
    (
        "validate_constant_run_dispositions.py",
        mutate_filled_run_relabelled_unresolved,
        "CARRIED_FORWARD: 22 run(s)",
        "a carried-forward run re-filed as unresolved in a self-consistent table, so a filled gap "
        "reads as an observation while the schema and the shape/verdict re-derivation stay satisfied",
    ),
    (
        "validate_constant_runs.py",
        mutate_constant_run_shortened,
        "not one any more",
        "a long constant run trimmed below the pinned length, so a decade of carried-forward "
        "values stops being flagged and reads as a genuinely unchanging series",
    ),
    (
        "validate_component_underselection.py",
        mutate_potash_joins_the_class,
        "`k` series now show an under-selected cell",
        "potash joining a class published as confined to nitrogen and phosphorus, while the census "
        "count, all eight findings and every share/ratio identity stay exactly where they are pinned",
    ),
    (
        "validate_period_across_volumes.py",
        mutate_period_across_new_break,
        "NEW unexplained break",
        "a fresh 50x break in an ordinary pair, with ratio and verdict consistent, so nothing but "
        "the baseline of explained breaks can notice the screen's tail growing",
    ),
    (
        "validate_period_vs_dated_consistency.py",
        mutate_period_volume_relabelled,
        "pairs, recorded",
        "the per-volume CONTROL computed over a wrong grouping — the median ratio of 1.000 is the "
        "only reason an outlier in this table counts as a defect, and every outlier count stays "
        "identical while it drifts",
    ),
    (
        "validate_period_volume_provenance.py",
        mutate_period_screen_leaked_to_wheat,
        "outside tobacco/hops",
        "a magnitude screen calibrated for tobacco leaking to an item whose ordinary harvests exceed "
        "its threshold, which would publish them as defects while every pinned count in the table "
        "stays exactly where it is",
    ),
    (
        "validate_isolated_spikes.py",
        mutate_spike_factor_rewritten,
        "does not match its own values",
        "a recorded spike's factor column rewritten to look ordinary while its three values stay "
        "put, so the one number every judgement here rests on contradicts the row it describes",
    ),
    (
        "validate_assertion_triage.py",
        mutate_triage_span_outside_candidate,
        "lies entirely outside",
        "a queue row rerouted to a LIVE polity whose lifetime its own observed span misses entirely -- "
        "the shape issue 310's period-dating rule produces, where a row is dated by its period's END "
        "year but routed by which polity covers MOST of that period",
    ),
    (
        "validate_assertion_triage.py",
        mutate_triage_inclusion_flag_desynced,
        "COPY of that table's verdict",
        "the inclusion_impossible flag traded off the pair assertion_nesting_flags.csv condemns onto "
        "one it does not, leaving 17 rows flagged so no count moves -- the triage queue decides what "
        "gets looked at, so a stale copy here means work never done rather than a wrong number",
    ),
    (
        "validate_assertion_nesting_flags.py",
        mutate_nesting_verdict_softened,
        "give 'impossible_outer_excludes_inner'",
        "issue 273's worst impossible-inclusion verdict quietly downgraded, its cell counts untouched "
        "and a lesser pair promoted so the pinned count of 20 still holds — 13 of those 20 are "
        "evidence against an already-banked verdict, so only the re-derivation can see it",
    ),
    (
        "validate_magnitude_outliers.py",
        mutate_outlier_ratio_rewritten,
        "does not match its own numbers",
        "the top outlier's ratio rewritten to a value that still clears the floor, with the three "
        "numbers it derives from left alone and the ordering preserved — so only the re-derivation "
        "can see that the column the whole table is judged by has stopped describing its row",
    ),
    (
        "validate_landuse_corrections.py",
        mutate_landuse_dropped_digit_residual,
        "being a power of ten",
        "a dropped-leading-digit diagnosis whose residual was nudged off an exact power of ten — the "
        "one fact that distinguishes that error mode from an ordinary inconsistency, and the arm "
        "recomputing it from the row's own numbers is the only thing that can see it",
    ),
    (
        "validate_item_blocks.py",
        mutate_item_block_count_lowered,
        "no longer describes the row",
        "a broadcast-cell block whose item COUNT was lowered while its item list stayed — the ceiling "
        "and the identity pin both survive that, and the count is the whole finding since 'eight "
        "items agree to the digit' is what rules out eight coincidences",
    ),
    (
        "validate_series_collapses.py",
        mutate_zero_tail_given_a_factor,
        "there is no ratio against zero",
        "a zero-position row given a fabricated ratio — all five ceilings, all 239 identity pins and "
        "the zero value itself left intact, so only the arm forbidding a measurement where none can "
        "exist can see it",
    ),
    (
        "validate_yield_corrections.py",
        mutate_impossible_pair_area_filled,
        "is not zero, so this row is an ordinary implausible yield",
        "an impossible pair given a real area — the state the divide-by-zero filter produced for "
        "177 cells while every gate passed — with the row count left intact so the ceiling cannot "
        "see it",
    ),
    (
        "validate_series_collapses.py",
        mutate_collapse_factor_rewritten,
        "does not match its own values",
        "the deepest collapse's factor rewritten to look ordinary while its two values stay put — "
        "row counts and all 117 identity pins unchanged, so only the check that recomputes the "
        "ratio from the numbers beside it can see the table has rotted",
    ),
    (
        "validate_edition_conflicts.py",
        mutate_pow10_reclassed_as_revised,
        "THE DIRECTION IS THE EVIDENCE",
        "a dropped-digit revision reclassified as an ordinary one, with a row traded back so both "
        "ceilings still pass — only the direction count, which is what distinguishes a systematic "
        "defect from normal revision, can see it",
    ),
    (
        "validate_edition_conflicts.py",
        mutate_edition_zero_reclassed,
        "is classed revised but carries a zero",
        "a provably-wrong cell — 0 in one yearbook volume, a real value in another — reclassified "
        "as an ordinary revision, with a revised row traded the other way so both ceilings still "
        "pass and only the class-shape check can see it",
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
    ),    (
        "validate_area_revision_boundaries.py",
        mutate_arearevision_verdict_contradicts_span,
        "must follow from the span",
        "a revision whose verdict claims one polity spans it while that polity's own bounds put a "
        "boundary between the source's two figures -- hiding the case the table exists to surface, "
        "with the years, areas, step and bounds all left intact",
    ),
    (
        "validate_constant_runs.py",
        mutate_constantrun_witness_is_cross_era,
        "shares no volume window with the run",
        "an in-volume witness moved to a year from a different yearbook volume, so the row claims "
        "same-volume evidence while holding the cross-era kind -- the exact reading issue 366 was "
        "retitled to withdraw, with every other field left intact",
    ),
    (
        "validate_era_segments.py",
        mutate_era_rule_deleted,
        "no rule in",
        "a corrections rule deleted while the era table still says its era was rerouted -- the "
        "rows go back to the misfiled territory and only the coverage re-derivation can see it",
    ),
    (
        "validate_era_segments.py",
        mutate_era_rule_drags_a_period,
        "period row(s)",
        "a rerouted era whose rules move a period row that another raw label prints, with the rules, "
        "years and disposition left consistent",
    ),
    (
        "validate_cell_attribution.py",
        mutate_attribution_outside_the_blind_spot,
        "not `unattributable`",
        "a cell provenance claimed for a series item_provenance already attributes, with counts and "
        "crosswalk made consistent so only the scope arm can see it",
    ),
    (
        "validate_value_precision.py",
        mutate_precision_contradicts_the_registry,
        "has no registered grid convention",
        "a genuinely fine source promoted to a coarse grid it has no convention for, with its shares "
        "raised to match so only the cross-check against source_conventions.csv can see it",
    ),
    (
        "validate_value_grid_channel.py",
        mutate_grid_channel_drops_the_coarsest_rule,
        "keeps the coarsest grid when it merges identical rows",
        "the harmonized build averaging rows and keeping the finest grid, so a mean of 1000-grid values "
        "is published with a narrower interval than any input supports",
    ),
    (
        "validate_value_grid_channel.py",
        mutate_grid_channel_derivation_ignores_eras,
        "iia 1934+ must read grid 1000",
        "a series key without the era, so a fine early iia volume hides the coarse grid of its late "
        "volumes and every 1934+ value reads as exact",
    ),
    (
        "validate_label_hierarchy_identity.py",
        mutate_hierarchy_subfloor_without_the_exemption,
        "does not meet the exact-full-partition exemption",
        "a below-floor row stripped of the full-partition property that earns it its exemption, so it "
        "survives on a single child in a single cell -- the shape a coincidence produces",
    ),
    (
        "validate_label_hierarchy_identity.py",
        mutate_hierarchy_fabricated_tree,
        "fabricated hierarchy",
        "a label filed as a part of one that is not a space-or-colon-separated prefix of it -- the "
        "exact bug the generator shipped first, where `guinea-bissau` became a part of `guinea` at a "
        "plausible 0.89 ratio while every arithmetic arm stayed green",
    ),
    (
        "validate_label_hierarchy_identity.py",
        mutate_hierarchy_verdict_upgraded,
        "gives 'subset",
        "a shortfall relabelled as a proven partition with its numbers untouched, so only the "
        "re-derivation of classify() from the row's own figures can see it",
    ),
    (
        "validate_label_hierarchy_identity.py",
        mutate_hierarchy_baseline_identity_dropped,
        "a proven source identity vanished",
        "a baselined exact identity quietly removed from the table, the failure a row count cannot "
        "see because every surviving row stays consistent",
    ),
    (
        "validate_component_underselection.py",
        mutate_underselection_census_becomes_a_findings_list,
        "below the floor of",
        "the census reduced to its own findings — every remaining row correct and every defect still "
        "reported, so only a floor on the in-scope count can tell a shrunk table from a clean one",
    ),    (
        "validate_component_underselection.py",
        mutate_underselection_picked_is_the_maximum,
        "That is the finding itself",
        "a series whose picked material is the same-year MAXIMUM rather than a minor one, with its "
        "ratio updated to match so the arithmetic stays consistent and only the under-selection "
        "condition can see it",
    ),
    (
        "validate_grid_ambiguous_zeros.py",
        mutate_gridzero_criterion_dropped,
        "This is the entire criterion",
        "a series whose smallest observation sits a full grid step above the reporting floor, so its "
        "zeros have no rounding path to zero, with the grid, the accounting and the totals all left "
        "consistent so only the criterion arm can see it",
    ),
    (
        "validate_grid_ambiguous_zeros.py",
        mutate_gridzero_dated_year_dropped,
        "means undated zeros are being dropped silently",
        "a dated zero removed from zero_years while every count still agrees with every other count "
        "-- the exact shape of the .dropna() that this table shipped with, visible only to the arm "
        "tying the list to zeros_dated",
    ),
    (
        "validate_cross_label_duplication.py",
        mutate_crosslabel_direction_without_a_level,
        "has no level to match",
        "a direction claimed for the one block that swings 35x within its own four years -- the exact "
        "wrong answer the generator's first version gave for the only pair whose direction is "
        "independently known, with every other field left consistent so only the spread arm can see it",
    ),
    (
        "validate_era_shift_verdicts.py",
        mutate_era_zero_area_exonerated,
        "implied yield is INFINITE",
        "a row with 85,000 tonnes of production on ZERO hectares reclassified as fine, with "
        "`convicted` flipped to match so arms A, B and C stay quiet -- only the zero-area rule stands "
        "between the `if area > 0` guard and 14 exonerated impossible rows",
    ),
    (
        "validate_era_shift_verdicts.py",
        mutate_era_level_drop_exonerated,
        "outside the band",
        "a production of ZERO refiled as consistent with a 25,834 t pre-era median -- the state the "
        "one-sided ratio test left it in, where a value could not be too SMALL to fail. It reproduces "
        "the low arm being DELETED rather than mislabelled, which the class's own threshold clause "
        "cannot see: with the arm gone there are no drop rows left for that clause to check",
    ),
    (
        "validate_derived_counts.py",
        mutate_derived_count_drifts,
        '=42 but labels holds',
        "a count column set to a number its own list does not have -- the cheapest instance of a "
        "derived column disagreeing with its input, which is how two defects survived review while "
        "the columns beside them read correct",
    ),
    (
        "validate_review_ledger.py",
        mutate_ledger_unit_kind_typo,
        "polity-keyed row(s) of",
        "the column that SCOPES this gate typo'd on every row, so its arms examine nothing -- before "
        "the floor, that reported PASS on zero rows while claiming a property of every banked verdict",
    ),
    (
        "validate_review_ledger.py",
        mutate_ledger_status_typo,
        "is not one of",
        "one character changed in one ledger status, which silently drops a banked verdict out of "
        "the filter four tools use to decide what has already been judged -- arms A and B both stay "
        "quiet, so only the vocabulary arm can see it",
    ),
    (
        "validate_atomic_state_writes.py",
        mutate_ledger_write_untruncated_to_atomic,
        "truncates review_ledger.csv",
        "the truncating ledger write issue 431 removed, restored as a `to_csv` -- the call form the "
        "grep that found the original four sites could not see -- so only an AST-based sweep can "
        "tell that the file holding every banked verdict is truncated again",
    ),
    (
        "validate_collapse_groups.py",
        mutate_collapse_indicator_class_flipped,
        "sends the reader at the wrong remedy",
        "a group of FIVE distinct measures sharing one item code relabelled as a duplicate key, with "
        "every value, count and verdict untouched, so only the arm tying the class to n_indicators "
        "can tell that routing is being blamed for an item-code collision",
    ),
    (
        "validate_collapse_groups.py",
        mutate_collapse_mean_outside_range,
        "lies outside",
        "a published value moved above its own group's maximum, with the ratio, verdict and "
        "composition all kept consistent with it, so only the arithmetic arm can see that no mean "
        "of those rows can be that number",
    ),
    (
        "validate_collapse_groups.py",
        mutate_collapse_anchor_silently_agrees,
        "expected 'values_differ'",
        "issue 367's US meat total beside its own three parts rewritten as agreement, internally "
        "flawless, so only the pinned anchor can tell that the finding evaporated",
    ),
    (
        "validate_collapse_groups.py",
        mutate_collapse_parts_relation_dropped,
        "against the other",
        "a total beside its own parts with its parts_relation label erased, every value intact, so "
        "only recomputing the fingerprint from the row can tell the total is no longer marked "
        "(issue 367)",
    ),
    (
        "validate_published_collapse.py",
        mutate_published_collapse_blend,
        "a blend, which",
        "a published key's value replaced by the mean of its candidates, every other field untouched, "
        "so only re-deriving the value and checking it is one of the source's own numbers can see "
        "that the consumer would receive a number from no source (issue 451)",
    ),
    (
        "validate_published_collapse.py",
        mutate_withheld_key_undocumented,
        "NEW withheld key",
        "a withheld key missing from the baseline: the key silently leaves the published table, and "
        "only the bidirectional baseline arm records that as a decision rather than a loss",
    ),
    (
        "validate_published_collapse.py",
        mutate_build_averages_again,
        "averages `value` again",
        "build.R averaging `value` again while the committed table still reads as resolved, so only "
        "the source arm can see the regression before the table is regenerated",
    ),
    (
        "validate_published_collapse.py",
        mutate_build_drops_arealess_rows,
        "drops rows lacking an area_code",
        "build.R filtering out rows with no FAOSTAT area again, which silently removed every polity "
        "the whep package had not synced; the published table never shows the loss, so only the "
        "source arm can",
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
        "a pinned parent/child claim shrunk to three shared cells, keeping its identity, its "
        "direction and its arithmetic intact, so only the floor that makes direction meaningful "
        "stands between the table and issue 355's refuted string test",
    ),
    (
        "validate_item_axis_aggregates.py",
        mutate_item_total_read_as_siblings,
        "is a double count waved through",
        "an item-axis group whose total-beside-parts verdict is downgraded to `siblings_only`, so a "
        "group that doubles when summed reads as safe to add up",
    ),
    (
        "validate_verdict_carryover.py",
        mutate_carryover_row_dropped,
        "paid for twice",
        "a carry row deleted for an orphaned verdict, which is how a banked judgement silently "
        "returns to the queue as pending and gets paid for a second time",
    ),
    (
        "validate_item_equivalences.py",
        mutate_defect_mapping_approved,
        "is pinned as `defect` but is not any more",
        "a known item/product defect reclassified as an approved rename, which is how `wheat` "
        "meaning spelt would be waved back through with the table still looking fully adjudicated",
    ),
    (
        "validate_item_product_switches.py",
        mutate_switch_product_count_thinned,
        "as likely to be a value collision",
        "a switching series whose second product is left supplying a single cell, which is the shape "
        "a value collision takes and is exactly what MIN_PER_PRODUCT exists to reject",
    ),
    (
        "validate_item_provenance.py",
        mutate_provenance_split_interleaved,
        "MIXTURE, not a splice",
        "a split_candidate's two halves made to overlap in time, with its status, labels, distinct "
        "counts and share untouched -- a splice can be cut at a boundary year and a mixture cannot, "
        "so reporting one as the other sends the remedy the wrong way (issue 443)",
    ),
    (
        "validate_item_provenance.py",
        mutate_item_attribution_on_round_values,
        "chance collision and not a measurement",
        "an item series attributed to a raw label on too few DISTINCT values, which is how a few "
        "round numbers match any label containing them and how this method returns nonsense",
    ),
    (
        "validate_composition_sums.py",
        mutate_overlap_cells_raised,
        "cells are present on BOTH sides",
        "a pair declared `separate_series` whose measured shared-cell count has risen above zero, "
        "so a real double count sits behind a disposition that says a sum is safe",
    ),
    (
        "validate_item_provenance.py",
        mutate_provenance_raw_product_erased,
        "the per-product index did not run",
        "every attributable row stripped of its raw_product — the state a regression to the "
        "label-level index would leave, which withdrew 25 attributions and resolved 25 ambiguities "
        "when it was fixed, while the series count, status counts, 11 pinned mixtures and "
        "distinctness filter all stay identical",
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
    ),    (
        "validate_stated_areas.py",
        mutate_lexicon_entry_on_a_colliding_form,
        "routes both to one polity",
        "a lexicon entry on a normalised form that merges two different colonies — well-formed, "
        "pointing at a real polity, and invisible to every other figure the gate prints",
    ),
    (
        "validate_ocr_corrections.py",
        mutate_ocr_correction_target_routes_nowhere,
        "resolve to no polity",
        "an OCR correction pointing at a spelling that routes nowhere — the table stays well-formed "
        "and the right size, and the row simply lands on a different unresolved label",
    ),
    (
        "validate_value_scale_corrections.py",
        mutate_value_scale_rule_widened,
        "differs from the adjudicated set",
        "a value-scale rule widened past the volume that carries the defect -- every count in the "
        "table unchanged, eight sibling-confirmed cells divided by ten",
    ),
    (
        "validate_value_scale_corrections.py",
        mutate_volume_conflict_unconvicted,
        "nothing convicts the printed value",
        "a x10 cell rule left standing after the volume comparison stopped convicting its cell -- "
        "the rule table pinned in full and unchanged",
    ),
    (
        "validate_panel_units_shared_polity.py",
        mutate_panel_unit_island_beside_province,
        "both route to ESP-38-1927-2025",
        "an island unit routed onto its province beside the province's own unit -- each row well "
        "formed and live, every shared cell averaged across two territories",
    ),
    (
        "validate_item_withholds.py",
        mutate_item_withhold_dropped,
        "is missing or was edited",
        "an item withhold deleted -- the table well-formed, the item still carrying a rule in its "
        "other unit, and iia spelt-and-meslin production published as wheat again",
    ),
    (
        "validate_value_null_corrections.py",
        mutate_value_null_printed_zero_withheld,
        "differs from the adjudicated set",
        "a printed grid-floor zero withheld as if the page showed a dash -- well-formed, cited, and "
        "selecting one zero-valued row, so only the pin on the adjudicated cells can refuse it",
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
    ),    (
        "validate_stated_areas.py",
        mutate_source_files_two_territories_as_one,
        "collapse raw labels whose stated areas differ",
        "a source filing two territorially different labels under one polity — the published basis "
        "then picks one value out of a whole and its parts, and no per-polity total can show it",
    ),    (
        "validate_stated_areas.py",
        mutate_lexicon_entry_routes_nowhere,
        "resolve to no polity",
        "a lexicon entry whose target routes nowhere — inert by construction, and invisible in every "
        "other figure this gate prints, so only the ceiling on inert targets can catch it",
    ),
    (
        "validate_iia_label_provenance.py",
        mutate_lookup_prints_unmaintained_column_bare,
        "UNMAINTAINED",
        "a consumer printing the unmaintained `mixing_observed` beside the governing "
        "`territory_signal` with no marker — the file still runs and still prints, so nothing "
        "else in this harness or in CI can see the annotation go missing",
    ),
    (
        "validate_iia_label_provenance.py",
        mutate_label_provenance_hides_mixing,
        'verdicts claim `verified_equal` on an IIA label',
        "a per-SPAN provenance row that hides an observed whole-plus-parts merge, so equality "
        "claims on a span with no single territory stop being refused — the gate reads the span "
        "table in preference to the label table, and a mutator aimed at the wrong one passes",
    ),
    (
        "validate_review_ledger.py",
        mutate_ledger_verdict_on_dead_polity,
        "SEN-1886-1959",
        "a banked verdict naming a polity a re-span retired, which reads as a judgement on the "
        "successor that was never examined",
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
        "validate_cross_source_agreement.py",
        mutate_cross_source_indicators_disagree,
        "annotate DIFFERENT indicators",
        "two sources compared across different measurements — the ratio, values, sources and "
        "recorded defect all stay exactly as they were, so nothing but the indicator arm moves",
    ),    (
        "validate_cross_source_agreement.py",
        mutate_cross_source_fao1952_unreachable,
        "involve fao1952, below the floor",
        "fao1952 shut out of the cross-source table again because its thousands cannot share a "
        "key with another source's units -- the other three sources still give ~800 healthy cells, "
        "so only a reach floor on fao1952 itself can see it",
    ),
    (
        "validate_cross_source_agreement.py",
        mutate_cross_source_thousand_unit_leaks,
        "unnormalised thousand-unit",
        "a value in thousands left in the table beside another source's units, so its ratio is "
        "off by 1000 and reads as a defect or hides one",
    ),
    (
        "validate_cross_source_agreement.py",
        mutate_cross_source_defect_citation_vanishes,
        "with no entry in data_errors.csv explaining them",
        "a large cross-source disagreement losing the entry that explained it — the cell, the ratio "
        "and every count stay exactly as they were, so only the unexplained ceiling can see it",
    ),    (
        "validate_area_convention.py",
        mutate_declared_areas_switch_to_geodesic,
        "no longer track the projected convention",
        "every declared area recomputed on the other area convention — each figure stays plausible "
        "and no tolerance anywhere is exceeded, while hundreds of published values change meaning",
    ),    (
        "validate_polygons.py",
        mutate_subfloor_assigned_area_diverges,
        "the claim is untested rather than true",
        "an `assigned` claim on a polygon under check A's size floor that the row's own declared "
        "area contradicts — the band issue 570 measured the bias in, where nothing compares them",
    ),    (
        "validate_polygons.py",
        mutate_avoidable_self_referential_area,
        "AFG-1893-1919",
        "a declared area copied from the row's own geometry where a source figure was "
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
    ),    (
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
        "a declared area overwritten with its own polygon's measurement, which silences check A",
    ),
    (
        "validate_polygons.py",
        mutate_declared_area_loses_its_provenance,
        "(allowed: derived-arithmetic",
        "a declared area whose provenance label is blank, so nobody can tell a source's figure "
        "from the polygon's own measurement",
    ),
    (
        "validate_polygons.py",
        mutate_measured_area_goes_stale,
        "-- re-measure it or source a figure",
        "a figure labelled as measured off the polygon that the polygon no longer matches, which "
        "check A skips by construction",
    ),
    (
        "validate_polygons.py",
        mutate_copied_area_relabelled_independent,
        "A figure within 0.1% of its own polygon is not evidence",
        "a polygon-copied area relabelled as an official figure, the cheapest way past the "
        "self-referential count",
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
        "the published copy of the schema README falling behind the wiki's — it documents what every "
        "polity page means, and no page, count or geometry changes when it goes stale",
    ),    (
        "validate_site_outputs.py",
        mutate_site_page_copy_drifts,
        "differ from",
        "a published wiki page copy that no longer matches its source — the page still parses and "
        "still passes the citation gate, so only a byte comparison against the repository sees it",
    ),
    (
        "validate_site_outputs.py",
        mutate_site_shows_withdrawn,
        "ARG-1800-2025",
        "a withdrawn polity drawn on the published map, over the rows that replaced it",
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
        "MAR-1911-1958",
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
        "validate_landuse_corrections.py",
        mutate_mislabelled_landuse_shift,
        "BRA-1909-2025",
        "a repair row whose stated reason contradicts its own numbers, so a consumer "
        "applying the label lands on a different value from the one in the table",
    ),
    (
        "validate_yield_corrections.py",
        mutate_yield_run_as_clean_power_of_ten,
        "iia congo coffee, green 1922-1934",
        "a defective series claiming a clean power-of-ten offset its own repair factor "
        "contradicts, so a batch decimal fix leaves the run 2.6x out",
    ),
    (
        "validate_yield_corrections.py",
        mutate_yield_run_as_repairable_unseen,
        "iia ghana cotton lint 1910-1918",
        "a run licensed for an unseen x100 repair whose residual falls outside its own "
        "clean years' dispersion, so seven correct-looking cells get rewritten by 100",
    ),
    (
        "validate_source_conventions.py",
        mutate_short_convention_row,
        "fewer field(s) than the header",
        "a convention appended with fewer columns than the registry has — the shape "
        "apply_verdicts.py really wrote — whose empty flow_type publishes a transit flow "
        "as production",
    ),
    (
        "validate_source_conventions.py",
        mutate_convention_flag_without_alias,
        "an inert flag in a published file",
        "a non-production flow on a label with no alias row at all (wildcard included), so the "
        "published flag resolves an empty polity_code and 05_magnitude_screen.py can never join "
        "it — every gate passed on exactly this shape when the phosphate finding was first filed",
    ),
    (
        "validate_source_conventions.py",
        mutate_dead_convention_pattern,
        "soviet union",
        "a convention whose label_pattern matches nothing the source carries, so the "
        "premise every verifier is supposed to inherit reaches no evidence bundle",
    ),
    (
        "validate_subnational_sums.py",
        mutate_subnational_aggregate_with_residual,
        "Germany r_fao_population_1952_10_18 1937",
        "a whole/part block calling itself an exact aggregate while its parts are 18 units "
        "short, so a consumer dropping the duplicate loses the difference silently",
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
        "validate_trade_mirror_gaps.py",
        mutate_trace_flow_into_mirror_gaps,
        "Ice and snow",
        "a trace-quantity flow readmitted to the mirror-gap table -- 0.02 t against a real "
        "flow is a 1000x 'disagreement' in which neither side need be wrong, and it is "
        "67.8% of what issue 112's ratio-only screen selected",
    ),
    (
        "validate_trade_mirror_gaps.py",
        mutate_halfdecade_control_dropped,
        "Raw cane or beet sugar",
        "a row dropped out of the half-decade CONTROL, with the summary decremented to keep "
        "the arithmetic closing -- the power-of-ten share is 2.9% against a window that "
        "catches 1.7% by construction, so the whole '1.76x, not issue 111's class' reading "
        "rests on a denominator nothing else in the repo re-derives",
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
        "validate_land_containment.py",
        mutate_irrigated_breach_as_multiple_cropping,
        "PER-1942-2025",
        "an irrigated-area breach of arable land waved through as multiple cropping -- "
        "irrigated arable IS arable, so the escape the crop-area bound legitimately has does "
        "not exist here, and Peru 1950's 1,000 (1000 ha) short arable cell goes back to "
        "looking fine",
    ),
    (
        "validate_trade_direction_tiebreak.py",
        mutate_direction_verdict_withdrawn,
        "Onions and shallots, green",
        "a mirror flow whose availability verdict was dropped, so 195,282 t exported "
        "against 84,855 t of production plus imports reads as undecidable and whep's "
        "exporter preference keeps the refuted figure unchallenged",
    ),
    (
        "validate_trade_direction_tiebreak.py",
        mutate_reexport_filed_as_unsourceable,
        "covered by availability",
        "an entrepot's transit trade filed as exports nothing could have supplied -- issue "
        "14's class is a LABEL, not a defect, and the two classes differ only by whether "
        "imports cover the exports",
    ),
    (
        "validate_trade_direction_tiebreak.py",
        mutate_census_promoted_without_flag,
        "census verdict is not a place a decision may live alone",
        "an entrepot promotion recorded only in the census, so the flag file an aggregate "
        "reads still calls the series production and the double count issue 14 exists to "
        "stop goes on being summed",
    ),
    (
        "validate_trade_direction_tiebreak.py",
        mutate_census_modern_class_stale,
        "one file was regenerated and the other was not",
        "a census row still describing the previous entrepot run's flow class -- the copied "
        "column of a two-file artifact, which rots without looking wrong",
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
        "validate_quarantine_resolution_guard.py",
        mutate_quarantine_fallback_resolves,
        "no module-level guard",
        "a tool that resolves quarantined series on a fallback route source, so an open "
        "`uncertain` adjudication is archived as resolved -- with a reason produced by a "
        "gitignored file's absence -- whenever that file is not on disk",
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
        "validate_data_errors_registry.py",
        mutate_data_errors_entry_uncovered,
        "has no check in",
        "a defect-registry entry covered by no re-test, so the adjudication it records is a claim "
        "with nothing behind it -- invisible to CI, because the suite that would re-measure it "
        "needs the gitignored layer-B panel and runs by hand",
    ),
    (
        "validate_cross_source_agreement.py",
        mutate_crosssource_one_entry_absorbs_all,
        "attributed to ALL",
        "one registry entry attributed to every cross-source cell, so the zero ceiling on "
        "unexplained disagreements cannot be exceeded by anything -- the gate reads as fully "
        "explained while being unable to convict, which is how it hid 8 real defects",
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
        "validate_adjudication_queues.py",
        mutate_queue_quarantine_orphan_candidate,
        "candidate 'ZZZ-1800-1801' is not in polities_database.csv",
        "a quarantine row whose candidate polity does not exist, the orphan-code class #17/#244 paid "
        "for, in a queue no other gate reads the content of",
    ),
    (
        "validate_adjudication_queues.py",
        mutate_queue_resolved_same_candidate,
        "says no longer applies",
        "an archived route_changed row whose current candidate is the one it claims was left",
    ),
    (
        "validate_adjudication_queues.py",
        mutate_queue_suspect_page_retired,
        "can no longer be acted on",
        "a wiki finding about a retired page, which reconcile_wiki_queues.py exists to drop",
    ),
    (
        "validate_adjudication_queues.py",
        mutate_queue_findings_column_dropped,
        "is not the writer's field list",
        "a schema change to the archive that every reader would see as an empty string",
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
    # Arm E of this gate reads `lookup_known_defect.py`'s SOURCE to require that the unmaintained
    # `mixing_observed` column is never printed without its marker. Staged without the file, the arm
    # reports "no longer exists -- repoint it" on every run, so the gate would exit 1 unconditionally
    # and its case would pass whether or not the mutation bit. The runner only checks post-mutation
    # exit != 0, so nothing else here would have caught that.
    "validate_iia_label_provenance.py": ("lookup_known_defect.py",),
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
    # crosscheck_matchers imports matchlib from `pipelines/polity-autoimprove` relative to
    # its OWN path, so in a scratch root that directory has to exist or the gate dies on
    # the import -- exit 1 with no defect named, which the "must name the defect" arm of
    # this harness would report as the wrong kind of failure. matchlib.py is the file the
    # case rewrites, so it must be a real copy and not a symlink; the registry and the
    # published FAOSTAT map are read-only but must be present, since a gate that finds no
    # mappings compares nothing and exits 0.
    # The two match.R files are staged because the gate also checks, by source text, that
    # all THREE matchers name both dead statuses. Absent, they would be reported as missing
    # -- true in the scratch root, misleading as a finding -- and the case's own defect would
    # arrive buried under two spurious ones.
    # The case rewrites iia_label_provenance.csv, so it must be a real copy, not a symlink. The
    # applied-verdict log and the ledger are read-only here but must be present: the mutator picks
    # its target by scanning them for an unflagged `verified_equal`, and the gate reads the ledger
    # to tell a retracted verdict from a live one.
    "validate_source_splices.py": (
        "pipelines/polity-autoimprove/state/source_splices.csv",
    ),
    # The case rewrites area_revision_boundaries.csv in place (it flips one verdict).
    "validate_area_revision_boundaries.py": (
        "pipelines/polity-autoimprove/state/area_revision_boundaries.csv",
        # arm C reads the published note column here, so the scratch tree needs it materialised
        "data/final/source_stated_area_basis.csv",
    ),
    # Two cases rewrite constant_runs.csv in place -- one edits n_values, one moves an in-volume
    # witness year -- so it must be a real copy rather than a symlink into the tracked table.
    "validate_constant_runs.py": (
        "pipelines/polity-autoimprove/state/constant_runs.csv",
    ),
    # The case rewrites constant_runs.csv in place (it re-files one run), so a real copy; the gate also
    # joins data_errors.csv, which must be staged or the gate SKIPs/fails for the wrong reason.
    "validate_constant_run_dispositions.py": (
        "pipelines/polity-autoimprove/state/constant_runs.csv",
        "pipelines/polity-autoimprove/state/data_errors.csv",
    ),
    # The case rewrites source_value_precision.csv in place (it re-coarsens the iia/ha/pre-1934 row),
    # so that one must be a real copy. constant_runs.csv is read-only for both gate and mutator, but
    # stage() creates nothing it was not asked for and this gate SKIPS when the table is absent --
    # exit 0, which the runner reads as "the gate cannot fail". It has to be listed.
    "validate_constant_run_verdicts.py": (
        "pipelines/polity-autoimprove/state/source_value_precision.csv",
        "pipelines/polity-autoimprove/state/constant_runs.csv",
    ),
    # The case rewrites period_vs_dated_consistency.csv in place (it edits the volume column), so a
    # real copy rather than a symlink into the tracked table.
    "validate_period_vs_dated_consistency.py": (
        "pipelines/polity-autoimprove/state/period_vs_dated_consistency.csv",
    ),
    # The case rewrites period_across_volumes.csv in place (it inflates one value), so a real copy.
    # data_errors.csv and the rule table are only READ (arms D and E) but stage() creates nothing it
    # was not asked for, and the gate FAILS on a missing input, so the case would pass for the wrong
    # reason ("missing") rather than the one it injects.
    "validate_period_across_volumes.py": (
        "pipelines/polity-autoimprove/state/period_across_volumes.csv",
        "pipelines/polity-autoimprove/state/data_errors.csv",
        "source_value_scale_corrections.csv",
    ),
    # The case rewrites period_volume_provenance.csv in place (it edits the item column), so a real
    # copy rather than a symlink into the tracked table.
    "validate_period_volume_provenance.py": (
        "pipelines/polity-autoimprove/state/period_volume_provenance.csv",
    ),
    # The case rewrites isolated_spikes.csv in place (it edits the factor column), so it must be a
    # real copy rather than a symlink into the tracked table.
    "validate_isolated_spikes.py": (
        "pipelines/polity-autoimprove/state/isolated_spikes.csv",
    ),
    # The case swaps verdicts in assertion_nesting_flags.csv in place, so a real copy.
    "validate_assertion_nesting_flags.py": (
        "pipelines/polity-autoimprove/state/assertion_nesting_flags.csv",
    ),
    # The case trades a flag in assertion_triage.csv in place, so a real copy. The nesting table is
    # only READ by both gate and mutator, but stage() creates nothing it was not asked for, so it must
    # be listed anyway or arm E SKIPS ITSELF ("nesting table absent") and the case passes having
    # checked nothing -- the same trap validate_period_overlaps.py documents above.
    "validate_assertion_triage.py": (
        "pipelines/polity-autoimprove/state/assertion_triage.csv",
        "pipelines/polity-autoimprove/state/assertion_nesting_flags.csv",
    ),
    # The case rewrites magnitude_outliers.csv in place (it edits the ratio column), so a real copy.
    "validate_magnitude_outliers.py": (
        "pipelines/polity-autoimprove/state/magnitude_outliers.csv",
    ),
    # The case rewrites item_blocks.csv in place (it edits n_items), so a real copy.
    "validate_item_blocks.py": (
        "pipelines/polity-autoimprove/state/item_blocks.csv",
    ),
    # The case rewrites series_collapses.csv in place (it edits the factor column), so a real copy.
    "validate_series_collapses.py": (
        "pipelines/polity-autoimprove/state/series_collapses.csv",
    ),
    # The cases rewrite edition_conflicts.csv in place (they reclassify rows), so a real copy. The
    # GENERATOR is staged too, not because a case mutates it, but because the gate now imports its
    # zero_grid_verdict() to re-derive the grid/blank split -- without it the gate dies on the import
    # and still exits 1, which made two unrelated cases "pass" while checking nothing.
    "validate_edition_conflicts.py": (
        "pipelines/polity-autoimprove/state/edition_conflicts.csv",
        "pipelines/polity-autoimprove/26_edition_conflicts.py",
        # the gate cross-checks the generator's hardcoded LATE_GRID against this table's
        # (iia, ha/tonnes, 1934+) verdicts, so it must be present or that arm reports a missing row
        "pipelines/polity-autoimprove/state/source_value_precision.csv",
    ),
    # The case appends a row to cell_attribution.csv; the gate imports the generator and reads both
    # item_provenance.csv and item_equivalences.csv, so all four are staged.
    # The era table, the rules it reads `rerouted` from, and the two registries its references
    # point at. The rules file is mutated by one case and the table by the other, so both are copies.
    "validate_era_segments.py": (
        "pipelines/polity-autoimprove/state/era_segments.csv",
        "source_label_item_corrections.csv",
        "pipelines/polity-autoimprove/state/data_errors.csv",
        "pipelines/polity-autoimprove/state/source_conventions.csv",
    ),
    "validate_cell_attribution.py": (
        "pipelines/polity-autoimprove/state/cell_attribution.csv",
        "pipelines/polity-autoimprove/38_cell_attribution.py",
        "pipelines/polity-autoimprove/state/item_provenance.csv",
        "pipelines/polity-autoimprove/state/item_equivalences.csv",
    ),
    # The case rewrites source_value_precision.csv in place (it promotes one row's verdict), and the
    # gate imports the generator's classify() and reads the conventions registry, so all three are
    # staged.
    # Both cases rewrite a file the gate reads as TEXT or imports (matchlib.py is loaded with
    # spec_from_file_location, so it must be staged); the manifest, README and table are read as data.
    "validate_value_grid_channel.py": (
        "pipelines/polity-autoimprove/matchlib.py",
        "pipelines/polity-autoimprove/01_match_and_findings.py",
        "pipelines/historical-production-harmonized/build.R",
        "pipelines/historical-production-harmonized/R/resolve_collapse_groups.R",
        "pipelines/historical-production-harmonized/README.md",
        "data/final/polities_manifest.json",
        "pipelines/polity-autoimprove/state/source_value_precision.csv",
    ),
    "validate_value_precision.py": (
        "pipelines/polity-autoimprove/state/source_value_precision.csv",
        "pipelines/polity-autoimprove/37_value_precision.py",
        "pipelines/polity-autoimprove/state/source_conventions.csv",
    ),
    # All three cases rewrite label_hierarchy_identity.csv in place (append a row, relabel a verdict,
    # delete a baselined row), so a real copy. The GENERATOR is staged too, not because any case
    # mutates it, but because the gate re-derives every verdict by importing its classify() -- without
    # it the gate dies on the import and still exits 1, so all three cases "passed" while checking
    # nothing until the message assertion caught it.
    "validate_label_hierarchy_identity.py": (
        "pipelines/polity-autoimprove/state/label_hierarchy_identity.csv",
        "pipelines/polity-autoimprove/36_label_hierarchy_identity.py",
    ),
    # The case rewrites component_underselection.csv in place (it raises one picked value).
    "validate_component_underselection.py": (
        "pipelines/polity-autoimprove/state/component_underselection.csv",
    ),
    # Both cases rewrite grid_ambiguous_zeros.csv in place (one raises a floor, one shortens a list).
    "validate_grid_ambiguous_zeros.py": (
        "pipelines/polity-autoimprove/state/grid_ambiguous_zeros.csv",
    ),
    # The case rewrites cross_label_duplication.csv in place (it fills in a withheld direction).
    "validate_cross_label_duplication.py": (
        "pipelines/polity-autoimprove/state/cross_label_duplication.csv",
    ),
    # The case rewrites era_shift_verdicts.csv in place (it reclassifies one row), so a real copy.
    "validate_era_shift_verdicts.py": (
        "pipelines/polity-autoimprove/state/era_shift_verdicts.csv",
    ),
    # The case rewrites collapse_groups.csv (it sets a count the list does not have), and this gate
    # walks the whole state directory, so the tables it reads must exist in the scratch tree.
    "validate_derived_counts.py": (
        "pipelines/polity-autoimprove/state/collapse_groups.csv",
    ),
    # The case typos one status in review_ledger.csv, so a real copy rather than a symlink.
    "validate_review_ledger.py": (
        "pipelines/polity-autoimprove/state/review_ledger.csv",
    ),
    # The case rewrites a PIPELINE MODULE rather than a state table (it restores a truncating write),
    # so the module itself must be materialised as a real copy in the scratch tree.
    "validate_atomic_state_writes.py": (
        "pipelines/polity-autoimprove/01_match_and_findings.py",
        # the arm-D case strips this module's unlink handler, so it needs a real copy
        "pipelines/polity-autoimprove/17_constant_runs.py",
    ),
    # Both cases rewrite collapse_groups.csv in place (one moves a published value, one lifts a
    # member), so a real copy rather than a symlink into the tracked table.
    "validate_collapse_groups.py": (
        "pipelines/polity-autoimprove/state/collapse_groups.csv",
    ),
    # The cases rewrite the resolution table, the withheld-key baseline or build.R in place, so real
    # copies; the resolver is read for its constants and data_errors.csv for arm D's id check.
    "validate_published_collapse.py": (
        "pipelines/historical-production-harmonized/state/collapse_resolutions.csv",
        "pipelines/historical-production-harmonized/state/withheld_keys_baseline.csv",
        "pipelines/historical-production-harmonized/build.R",
        "pipelines/historical-production-harmonized/R/resolve_collapse_groups.R",
        "pipelines/polity-autoimprove/state/data_errors.csv",
    ),
    # The case rewrites same_polity_overlaps.csv in place (it shrinks a cell count), so a real copy
    # rather than a symlink into the tracked table.
    "validate_same_polity_overlaps.py": (
        "pipelines/polity-autoimprove/state/same_polity_overlaps.csv",
    ),
    # The case rewrites item_provenance.csv (it lowers a distinct-value count), so a real copy.
    "validate_item_provenance.py": (
        "pipelines/polity-autoimprove/state/item_provenance.csv",
    ),
    # The case rewrites item_product_switches.csv (it thins a product count), so a real copy.
    "validate_item_product_switches.py": (
        "pipelines/polity-autoimprove/state/item_product_switches.csv",
    ),
    # The case rewrites item_equivalences.csv (it flips a verdict), so a real copy.
    "validate_item_equivalences.py": (
        "pipelines/polity-autoimprove/state/item_equivalences.csv",
    ),
    # The case rewrites verdict_carryover.csv (it deletes rows). The applied log and the queue
    # are read-only here but MUST be listed so they are staged at all: the gate derives the
    # orphan set from them and SKIPS (exit 0) if either is absent, which silently turned the
    # first version of this case into a pass.
    # The case rewrites item_axis_aggregates.csv (it flips a verdict), so it must be a real copy.
    "validate_item_axis_aggregates.py": (
        "pipelines/polity-autoimprove/state/item_axis_aggregates.csv",
    ),
    "validate_verdict_carryover.py": (
        "pipelines/polity-autoimprove/state/verdict_carryover.csv",
        "pipelines/polity-autoimprove/state/verdicts_applied.jsonl",
        "pipelines/polity-autoimprove/state/assertions.json",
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
    # This gate SKIPs unless it can read the geometry, the database, the statements, the lexicon
    # AND import matchlib off `pipelines/polity-autoimprove` -- which is why it had no case for as
    # long as it has existed. A SKIP exits 0, so a case that did not stage all five would report
    # "gate PASSED a mutation it claims to catch" and look like a gate defect rather than a staging
    # one.
    # Needs the polities DB and matchlib to decide whether each target routes; the correction
    # table itself is what the mutation rewrites.
    "validate_ocr_corrections.py": (
        "polities_database.csv",
        "source_label_ocr_corrections.csv",
        "pipelines/polity-autoimprove/matchlib.py",
        "pipelines/polity-autoimprove/state/applied_aliases.csv",
    ),
    # Both mutations rewrite the correction table; the gate re-resolves every relabel through
    # matchlib and the alias registry, and imports extdata to find layer B (absent in CI, where
    # arms E/F SKIP by name; present on a maintainer's machine, where they run in the scratch too).
    # The table is mutated; the gate imports matchlib (loader, divisors) and extdata (layer B path).
    "validate_value_scale_corrections.py": (
        "source_value_scale_corrections.csv",
        "pipelines/polity-autoimprove/matchlib.py",
        "pipelines/polity-autoimprove/extdata.py",
        # Arm G (issue 424) checks the cell rules against it; the second case mutates it.
        "pipelines/polity-autoimprove/state/volume_scale_conflicts.csv",
    ),
    # The gate reads only the routing ledger, which the case appends a unit to.
    "validate_panel_units_shared_polity.py": (
        "pipelines/agent-harness/state/routing_verdicts.csv",
    ),
    # The table is mutated; the gate reads the item registry and imports matchlib (loader) and
    # extdata (layer B path; arms D/E SKIP by name where layer B is absent).
    "validate_item_withholds.py": (
        "source_item_withholds.csv",
        "pipelines/polity-autoimprove/state/item_equivalences.csv",
        "pipelines/polity-autoimprove/matchlib.py",
        "pipelines/polity-autoimprove/extdata.py",
    ),
    # The table is mutated; the gate imports matchlib (loader, mask) and extdata (layer B path), and
    # reads the two state tables its evidence rules cite.
    "validate_value_null_corrections.py": (
        "source_value_null_corrections.csv",
        "pipelines/polity-autoimprove/matchlib.py",
        "pipelines/polity-autoimprove/extdata.py",
        "pipelines/polity-autoimprove/state/zero_grid_floor.csv",
        "pipelines/polity-autoimprove/state/edition_conflicts.csv",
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
    "validate_iia_label_provenance.py": (
        "pipelines/polity-autoimprove/state/iia_assertion_provenance.csv",
        "pipelines/polity-autoimprove/state/iia_label_provenance.csv",
        "pipelines/polity-autoimprove/state/verdicts_applied.jsonl",
        "pipelines/polity-autoimprove/state/review_ledger.csv",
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
    # The correction table is the ONLY file this gate reads, and the case rewrites a
    # diagnosis string in it, so it must be a real copy or the mutation writes the wrong
    # label into the committed table through stage()'s symlink.
    "validate_landuse_corrections.py": (
        "pipelines/polity-autoimprove/state/landuse_corrections.csv",
    ),
    # Same reasoning: the case rewrites one field of the series table, and the gate also
    # reads the per-cell table for the cross-table coverage check, so both must be staged.
    # The series table must be a real copy or the mutation writes through the symlink into
    # the committed table; the per-cell one only has to be present, but naming it here is
    # cheaper than a second mechanism.
    "validate_yield_corrections.py": (
        "pipelines/polity-autoimprove/state/yield_series_corrections.csv",
        "pipelines/polity-autoimprove/state/yield_corrections.csv",
        # The impossible-pairs case rewrites this in place (it fills an area), so a real copy.
        "pipelines/polity-autoimprove/state/impossible_pairs.csv",
    ),
    # Same reasoning again: the sub-national table is the only file this gate reads, and the
    # case APPENDS a row to it, so it must be a real copy or the append lands in the
    # committed table through stage()'s symlink.
    "validate_subnational_sums.py": (
        "pipelines/polity-autoimprove/state/subnational_sums.csv",
    ),
    # Same reasoning once more: the containment table is the only file this gate reads, and the
    # case REWRITES two fields of Peru's row in place, so it must be a real copy or the mutation
    # writes the false verdict through stage()'s symlink into the committed table.
    "validate_land_containment.py": (
        "pipelines/polity-autoimprove/state/land_containment.csv",
    ),
    # The gap table is what the case rewrites, so it must be a real copy or the mutation
    # writes a trace flow through stage()'s symlink into the committed table. The summary is
    # staged because the gate holds the two to each other -- without it the gate exits 1
    # saying a file is missing, which is a failure for the wrong reason and would have read
    # as a pass.
    "validate_trade_mirror_gaps.py": (
        "pipelines/polity-autoimprove/state/trade_mirror_gaps.csv",
        "pipelines/polity-autoimprove/state/trade_mirror_summary.csv",
    ),
    # Both availability tables must be REAL COPIES: one case rewrites a verdict in the
    # direction table and the other rewrites a class in the entrepot table, and with
    # stage()'s default symlink either mutation would write straight through into the
    # committed table. The mirror gap table and the summary are staged because this gate
    # holds all four to each other -- it requires every direction row to exist in the mirror
    # table with the same two tonnages, so without it the gate reports 3,913 flows as never
    # having passed the mirror screen and the case's own defect arrives buried.
    # The census table joins the list for the same reason and with the same requirement: one
    # case rewrites a verdict in it, and the gate holds it against BOTH the entrepot table and
    # the published flag file, so all three must be present or the case's defect arrives
    # buried under "a file is missing".
    "validate_trade_direction_tiebreak.py": (
        "pipelines/polity-autoimprove/state/trade_entrepot_flags.csv",
        "pipelines/polity-autoimprove/state/trade_mirror_direction.csv",
        "pipelines/polity-autoimprove/state/trade_availability_summary.csv",
        "pipelines/polity-autoimprove/state/trade_mirror_gaps.csv",
        "pipelines/polity-autoimprove/state/entrepot_census.csv",
        "source_flow_flags.csv",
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
        "pipelines/polity-autoimprove/state/review_ledger.csv",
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
    # Only the GeoPackage: validate_polygons reads BOTH the declared area and the geometry from
    # it, so that is the file the case mutates. CShapes is not staged, so check B prints "skipped"
    # -- fine, since the case targets A2.
    #
    # NOTE FOR THE NEXT AUTHOR: this is the ONLY gate that both stages the GeoPackage and mutates
    # it, and that combination is a trap -- see write_gpkg(). Use that helper, not to_file().
    # Needs the geopackage (mutated), the CSV it reads declared areas from, and the geodesic
    # measurement, which lives in a sibling script rather than in the gate.
    "validate_cross_source_agreement.py": (
        "pipelines/polity-autoimprove/state/cross_source_agreement.csv",
        "pipelines/polity-autoimprove/state/cross_source_unexplained_baseline.csv",
        "pipelines/polity-autoimprove/state/data_errors.csv",
    ),
    "validate_area_convention.py": (
        "polities_database.gpkg",
        "scripts/repair_s2_polygons.py",
    ),
    "validate_polygons.py": ("polities_database.gpkg",),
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
    # Needs the GeoPackage (to know which rows are live AND polygonal) and both site files,
    # writable because the case mutates the geojson. The master CSV must be a real copy too,
    # not stage()'s symlink: signal A compares it against site/polities.csv byte for byte, and
    # a mutation writing through the symlink would rewrite the committed database.
    # ("validate_review_ledger.py") was listed a SECOND time here with the same value until
    # 2026-08-20. A duplicate key in a dict literal is legal Python and the later one silently wins,
    # so the two agreeing was luck: adding a file to either entry would have had no effect. The
    # duplicate-key self-check below now makes that impossible. Its declaration lives above, beside
    # the case that needs it.
    "validate_site_outputs.py": (
        # arm D byte-compares the published page copies against their sources, so BOTH trees
        # must be staged -- the site copy to mutate, the wiki page to compare it against.
        "wiki/polities",
        "site/wiki/polities",
        "polities_database.csv",
        "polities_database.gpkg",
        "site/polities.csv",
        "site/polities.geojson",
        # site/pre1961 is a DIRECTORY and must be a real copy: the case rewrites the deployed
        # summary, and through stage()'s symlink that write would land in the committed site.
        "site/pre1961",
        # The README arm compares these two directly. Without both staged, the mutation would edit a
        # file the gate never reads and the case would pass vacuously -- the arm's own os.path.exists
        # guard would simply skip it.
        "wiki/README.md",
        "site/wiki/README.md",
        "wiki/log.md",
        "site/wiki/log.md",
    ),
    "validate_order_decided_families.py": (
        "polities_database.csv",
        "pipelines/polity-autoimprove/state/applied_aliases.csv",
    ),
    "validate_aliases.py": (
        "polities_database.csv",
        "pipelines/polity-autoimprove/state/applied_aliases.csv",
    ),
    "build_database.py": ("polities_database.csv", "wiki/polities"),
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
    # Both cases rewrite the registry, so it must be a real copy or the mutation writes
    # through stage()'s symlink into the committed file — the leak this harness has caught
    # four times. The review ledger is listed because the reachability arm reads the
    # (source, label) pairs out of it: absent, that arm cannot fire at all and the
    # dead-pattern case would pass for the wrong reason. 11_retest_conventions.py is
    # listed because the gate IMPORTS it for CHECKS; without it the gate reports "no
    # CHECKS" for every row, which is exit 1 without naming the injected defect — and the
    # "must NAME the defect" arm is what would report that.
    "validate_source_conventions.py": (
        "pipelines/polity-autoimprove/state/source_conventions.csv",
        "pipelines/polity-autoimprove/state/review_ledger.csv",
        "pipelines/polity-autoimprove/11_retest_conventions.py",
    ),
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
    # the case strips the fallback guard out of this module, so it needs a real copy rather
    # than stage()'s symlink -- otherwise the mutation edits the committed pipeline tool.
    "validate_quarantine_resolution_guard.py": (
        "pipelines/polity-autoimprove/reconcile_quarantine.py",
    ),
    # the case appends a row to the registry, and the gate IMPORTS the re-test module to read its
    # CHECKS dict, so both need real copies rather than stage()'s symlinks -- the registry because
    # the mutation writes it, the re-test because an unimportable module fires the gate's arm E
    # instead of the arm this case is about.
    "validate_data_errors_registry.py": (
        "pipelines/polity-autoimprove/state/data_errors.csv",
        "pipelines/polity-autoimprove/35_retest_data_errors.py",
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
    # The cases rewrite the five adjudication queues, so real copies; the wiki pages are read for
    # existence only but must be PRESENT in the scratch root.
    "validate_adjudication_queues.py": (
        "pipelines/polity-autoimprove/state/quarantine.csv",
        "pipelines/polity-autoimprove/state/quarantine_resolved.csv",
        "pipelines/polity-autoimprove/state/suspect_wiki_pages.csv",
        "pipelines/polity-autoimprove/state/wiki_notes_queue.csv",
        "pipelines/polity-autoimprove/state/wiki_findings_resolved.csv",
        "wiki/polities",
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
