#!/usr/bin/env python3
"""Check that constants duplicated across this repo still agree.

`scripts/_common.py` holds the canonical `DEAD_STATUS` and `CLAIMS_POLYGON`
for `scripts/`, while standalone pipeline modules (such as
`pipelines/polity-autoimprove/matchlib.py` and `extdata.py`) carry their own
copies so they remain runnable independently. This gate scans ALL Python files
under `scripts/` and `pipelines/` by AST so no copy anywhere can drift:

  DEAD_STATUS   which wiki_status values mean "this row must never receive data"
                (checked across every literal `DEAD_STATUS`, `DEAD_STATUSES`,
                `DEAD_WIKI_STATUS`, or `DEAD` definition in `scripts/*.py` and
                `pipelines/**/*.py`). If the matcher's copy drifted from
                `_common.py`, the matcher would route data to a row the
                published contract calls dead.

  CLAIMS_POLYGON must equal the polygon-status vocabulary enforced in
                `scripts/build_database.py` minus `unassigned`. Checked across
                `scripts/_common.py` and any other literal `CLAIMS_POLYGON`
                under `scripts/` or `pipelines/`.

Constants are read by parsing each file's AST rather than importing it, so this
works regardless of import side effects, and by matching literals (including
`frozenset(...)`) rather than regexes, so formatting changes do not break it.

Usage:
  python3 scripts/validate_constants.py
"""
import ast
import glob
import os
import re
import sys

from _common import REPO

DEAD_NAMES = ("DEAD_STATUS", "DEAD_STATUSES", "DEAD_WIKI_STATUS", "DEAD")
REQUIRED_DEAD_FILES = (
    "scripts/_common.py",
    "pipelines/polity-autoimprove/matchlib.py",
)


_COLLECTION_CTORS = ("frozenset", "set", "tuple", "list")


def _eval_literal(node):
    """Evaluate a literal AST node, including `frozenset`/`set`/`tuple`/`list` constructors."""
    try:
        return ast.literal_eval(node)
    except ValueError:
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in _COLLECTION_CTORS
            and not node.keywords
            and len(node.args) <= 1
        ):
            ctor = {"frozenset": frozenset, "set": set, "tuple": tuple, "list": list}[
                node.func.id
            ]
            if not node.args:
                return ctor()
            arg = ast.literal_eval(node.args[0])
            if isinstance(arg, (tuple, list, set, frozenset)):
                return ctor(arg)
        raise


def literal_assignments(path: str, names) -> list:
    """Every literal assigned to any name in `names` anywhere in the file,
    including inside functions. Returns a list because a name may legitimately
    be assigned once per scope, and disagreement between those is worth
    reporting."""
    if isinstance(names, str):
        names = (names,)
    with open(path, encoding="utf-8") as fh:
        tree = ast.parse(fh.read(), filename=path)
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            targets, value = node.targets, node.value
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            targets, value = [node.target], node.value
        else:
            continue
        for t in targets:
            if isinstance(t, ast.Name) and t.id in names:
                try:
                    found.append(_eval_literal(value))
                except ValueError:
                    pass  # not a literal (e.g. a call); nothing to compare
    return found


def _iter_python_files() -> list[str]:
    """Repo-relative paths of all `.py` files under `scripts/` and `pipelines/`."""
    paths = sorted(
        glob.glob(os.path.join(REPO, "scripts", "**", "*.py"), recursive=True)
    ) + sorted(
        glob.glob(os.path.join(REPO, "pipelines", "**", "*.py"), recursive=True)
    )
    out = []
    for p in paths:
        rel = os.path.relpath(p, REPO)
        if rel == "scripts/selftest_gates.py":
            continue
        out.append(rel)
    return out


def _normalize_collection_literals(rel: str, label: str, vals: list, problems: list[str]) -> list[tuple]:
    norm_vals = []
    for v in vals:
        if not isinstance(v, (tuple, list, set, frozenset)):
            problems.append(
                f"{rel}: {label} literal must be a tuple/list/set/frozenset, got "
                f"{type(v).__name__} ({v!r})"
            )
            continue
        norm_vals.append(tuple(sorted(v)))
    if len(set(norm_vals)) > 1:
        problems.append(
            f"{rel}: multiple conflicting {label} definitions in one file: "
            f"{sorted(set(norm_vals))}"
        )
    return norm_vals


def main() -> int:
    problems: list[str] = []
    all_py = _iter_python_files()

    # ---------- DEAD_STATUS agreement (full repo scan) ----------
    dead_sources: dict[str, tuple | None] = {}
    for rel in REQUIRED_DEAD_FILES:
        path = os.path.join(REPO, rel)
        if not os.path.exists(path):
            problems.append(f"{rel}: file missing, cannot compare DEAD_STATUS")
            continue
        try:
            vals = literal_assignments(path, DEAD_NAMES)
        except SyntaxError as exc:
            problems.append(f"{rel}: syntax error ({exc})")
            continue
        if not vals:
            problems.append(f"{rel}: no literal DEAD_STATUS found")
            continue
        norm_vals = _normalize_collection_literals(rel, "DEAD_STATUS", vals, problems)
        if norm_vals:
            dead_sources[rel] = norm_vals[0]

    for rel in all_py:
        if rel in REQUIRED_DEAD_FILES:
            continue
        path = os.path.join(REPO, rel)
        try:
            vals = literal_assignments(path, DEAD_NAMES)
        except SyntaxError as exc:
            problems.append(f"{rel}: syntax error ({exc})")
            continue
        if not vals:
            continue
        norm_vals = _normalize_collection_literals(rel, "DEAD_STATUS", vals, problems)
        if norm_vals:
            dead_sources[rel] = norm_vals[0]

    defined = {k: v for k, v in dead_sources.items() if v is not None}
    distinct = set(defined.values())
    print(f"DEAD_STATUS definitions found: {len(defined)}")
    for rel, val in sorted(defined.items()):
        print(f"   {rel:<52}{val}")
    if len(distinct) > 1:
        problems.append(
            f"DEAD_STATUS disagrees across files: {sorted(distinct)} — every matcher and "
            f"validator must agree on which rows may never receive data"
        )

    # ---------- CLAIMS_POLYGON vs the enforced vocabulary ----------
    build_db_path = os.path.join(REPO, "scripts/build_database.py")
    vocab = literal_assignments(build_db_path, "POLYGON_STATUS_VOCABULARY") if os.path.exists(build_db_path) else []
    claims_sources: dict[str, set] = {}
    common_path = os.path.join(REPO, "scripts/_common.py")
    common_claims = literal_assignments(common_path, "CLAIMS_POLYGON") if os.path.exists(common_path) else []
    if not common_claims:
        problems.append("scripts/_common.py: no literal CLAIMS_POLYGON found")
    else:
        norm_common = _normalize_collection_literals(
            "scripts/_common.py", "CLAIMS_POLYGON", common_claims, problems
        )
        if norm_common:
            claims_sources["scripts/_common.py"] = set(norm_common[0])

    for rel in all_py:
        if rel == "scripts/_common.py":
            continue
        try:
            vals = literal_assignments(os.path.join(REPO, rel), "CLAIMS_POLYGON")
        except SyntaxError:
            continue
        if not vals:
            continue
        norm_vals = _normalize_collection_literals(rel, "CLAIMS_POLYGON", vals, problems)
        if norm_vals:
            claims_sources[rel] = set(norm_vals[0])

    if not vocab:
        problems.append(
            "scripts/build_database.py: no literal POLYGON_STATUS_VOCABULARY found"
        )
    elif claims_sources:
        vocab_set = set(vocab[0])
        expected = vocab_set - {"unassigned"}
        print(f"\nCLAIMS_POLYGON definitions found: {len(claims_sources)}")
        for rel, claims_set in sorted(claims_sources.items()):
            print(f"   {rel:<52}{sorted(claims_set)}")
            if claims_set != expected:
                missing = sorted(expected - claims_set)
                extra = sorted(claims_set - vocab_set)
                detail = []
                if missing:
                    detail.append(
                        f"in the vocabulary but NOT claiming a polygon: {missing} — a consumer "
                        f"would be told rows with these statuses do not claim one"
                    )
                if extra:
                    detail.append(f"claiming a polygon but not in the vocabulary: {extra}")
                problems.append(
                    f"{rel}: CLAIMS_POLYGON is not the vocabulary minus 'unassigned'; "
                    + "; ".join(detail)
                )
        print(f"POLYGON_STATUS_VOCABULARY: {sorted(vocab_set)}")

    # ---------- the FAOSTAT aggregate constants vs match.R ----------
    # write_manifest.py publishes group_code_min and deliberate_area_codes so the consumer stops
    # re-deriving them. pipelines/faostat-era-matching/match.R acts on the same two values. Two copies of
    # one fact, which is what this script exists for.
    match_r_path = os.path.join(REPO, "pipelines/faostat-era-matching/match.R")
    manifest_py = os.path.join(REPO, "scripts/write_manifest.py")
    manifest_min = literal_assignments(manifest_py, "FAOSTAT_GROUP_CODE_MIN") if os.path.exists(manifest_py) else []
    manifest_codes = literal_assignments(manifest_py, "FAOSTAT_AGGREGATE_CODES") if os.path.exists(manifest_py) else []
    if os.path.exists(match_r_path) and manifest_min and manifest_codes:
        with open(match_r_path, encoding="utf-8") as fh:
            match_src = fh.read()
        # `area_code >= 5000L` (or `area_code >= 5000`) and `aggregate_codes <- c(351L)` in R source.
        r_min = re.search(r"area_code\s*>=\s*(\d+)L?\b", match_src)
        r_codes = re.search(r"aggregate_codes\s*<-\s*c\(([^)]*)\)", match_src)
        print(f"\nFAOSTAT group threshold: manifest {manifest_min[0]}", end="")
        if r_min:
            print(f", match.R {r_min.group(1)}")
            if int(r_min.group(1)) != int(manifest_min[0]):
                problems.append(
                    f"FAOSTAT group threshold disagrees: write_manifest.py has "
                    f"{manifest_min[0]}, match.R has {r_min.group(1)} — the published contract would "
                    f"tell consumers a different boundary than the matcher uses"
                )
        else:
            print(" (match.R threshold not found)")
            problems.append(
                "pipelines/faostat-era-matching/match.R: FAOSTAT group threshold "
                "(`area_code >= ...`) not found — cannot compare against write_manifest.py"
            )
        if r_codes:
            try:
                parsed = tuple(
                    int(x.strip().rstrip("L"))
                    for x in r_codes.group(1).split(",")
                    if x.strip()
                )
            except ValueError as exc:
                problems.append(
                    f"pipelines/faostat-era-matching/match.R: unparseable aggregate_codes "
                    f"({r_codes.group(1)!r}: {exc})"
                )
            else:
                print(
                    f"deliberate aggregate codes: manifest {tuple(manifest_codes[0])}, "
                    f"match.R {parsed}"
                )
                if parsed != tuple(manifest_codes[0]):
                    problems.append(
                        f"deliberate aggregate codes disagree: write_manifest.py has "
                        f"{tuple(manifest_codes[0])}, match.R has {parsed}"
                    )
        else:
            problems.append(
                "pipelines/faostat-era-matching/match.R: `aggregate_codes <- c(...)` "
                "not found — cannot compare against write_manifest.py"
            )

    # ---------- the wiki's documented vocabulary vs the enforced one ----------
    # A third copy of the same fact, in prose. wiki/README.md carries a table of polygon_status
    # values, and build_database.py --check points readers at it by name when it rejects a value —
    # so if the two disagree, the error message sends people to the wrong list.
    #
    # It DID disagree. The table described four legacy values as "still present in the database"
    # after the migration had removed all of them, because the migration updated the data and the
    # gate but not the prose. That is the same defect this script exists for, one medium over.
    wiki_readme = os.path.join(REPO, "wiki/README.md")
    if vocab and os.path.exists(wiki_readme):
        with open(wiki_readme, encoding="utf-8") as fh:
            readme = fh.read()
        documented = {
            v for v in vocab[0]
            if f"`{v}`" in readme
        }
        missing_from_readme = sorted(set(vocab[0]) - documented)
        print(f"\npolygon_status values documented in wiki/README.md: {len(documented)} of {len(vocab[0])}")
        if missing_from_readme:
            problems.append(
                f"wiki/README.md does not document these enforced polygon_status values: "
                f"{missing_from_readme} — build_database.py --check tells readers to consult that "
                f"table, so it has to be complete"
            )
        # And the removed legacy values must not be described as present.
        for legacy in ("derived", "missing", "approximate", "excluded"):
            if f"`{legacy}`" in readme and "no longer present" not in readme:
                problems.append(
                    f"wiki/README.md mentions the legacy value {legacy!r} without saying it has "
                    f"been removed"
                )

    if problems:
        print(f"\nFAIL: {len(problems)} constant disagreement(s)\n")
        for p in problems:
            print(f"  {p}")
        return 1

    print("\nPASS: duplicated constants agree, and CLAIMS_POLYGON is the vocabulary "
          "minus 'unassigned'")
    return 0


if __name__ == "__main__":
    sys.exit(main())
