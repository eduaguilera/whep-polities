#!/usr/bin/env python3
"""No tool may TRUNCATE a tracked state file that holds work nobody can re-derive.

`open(path, "w")` and `pandas.to_csv(path)` both truncate on open, so a failure between the truncate
and the last row leaves a tracked file half-written. That has already cost this repository two state
files. Every tool from `16_source_splices.py` onward builds its output in memory and replaces it
atomically; issue 431 found the lesson had never reached the older tools and named the four sites
where it mattered, `pipelines/polity-autoimprove/atomic.py` closed them, and this gate is what stops
a fifth from appearing.

WHY A GATE AND NOT JUST THE FIX (issue 431). The four sites were found by grepping for
`open(x, "w")`. That detector is a floor, not a census, and the issue said so: it cannot see
`pandas.to_csv`, `pathlib.write_text`, or a `json.dump` whose `open` sits on another line. Re-swept
with an AST instead of a regex, the repository has **48 write sites, not 16** -- the regex missed
about forty, nearly all of them `to_csv`. Every one of those forty writes a REGENERABLE output, so
nothing was actually exposed, but the margin was luck rather than design: a `to_csv(LEDGER)` added
tomorrow would have been invisible to the check that found the original four.

WHAT IS PROTECTED, AND WHY EACH. Only files whose content cannot be rebuilt by re-running a tool.
A truncated measurement table (`magnitude_outliers.csv`, `yield_corrections.csv`, and the other
regenerable tables issue 431 lists) is repaired by regenerating it, and `atomic.py`'s own docstring
declines to cover them on exactly that ground -- so this gate does not either. Overreaching here
would make the gate a nuisance that gets weakened, which is worse than a narrow one that holds.

HOW "ATOMIC" IS RECOGNISED, and why the rule is phrased negatively. An atomic writer never names the
destination in its truncating call -- it truncates a temp file in the same directory and then
`os.replace`s it onto the target. So the check does not try to prove a write is safe; it looks for a
truncating call whose target RESOLVES to a protected path, which an atomic writer cannot produce.
`write_csv_atomic(LEDGER, ...)` therefore passes without being special-cased, and a hand-rolled
mkstemp/replace pair passes too.

APPEND IS NOT TRUNCATION. `verdicts_applied.jsonl` is opened `"a"`, which cannot lose the existing
record, and issue 431's first pass wrongly listed it as exposed. Append modes are allowed, and the
gate asserts that file is never opened `"w"` rather than that it is never opened at all.

Checks:
  A. no truncating write resolves to a protected path.
  B. the protected registry still matches `atomic.py`'s docstring claim about which files hold
     adjudications, so the two cannot drift apart silently.
  C. the AST sweep still finds every write site it found when this gate was written -- a floor on
     coverage, so that a rewrite which stops parsing (and therefore stops checking) is visible.
  D. every function that calls `mkstemp` also unlinks the temp file on failure.

WHY D EXISTS, AND WHY IT IS NOT ABOUT LOSING DATA. An atomic writer that raises between `mkstemp` and
`os.replace` leaves a half-written `.tmp` behind. The destination is untouched, so nothing is lost --
but the orphan lands in `pipelines/polity-autoimprove/state/`, which is TRACKED, and is one
`git add -A` from being committed as though it were a state table.

Nine tools (16 through 24) were in that shape until 2026-08-20, and the trigger is mundane:
`csv.DictWriter` raises on a key absent from `fieldnames`, so adding a column to the rows and
forgetting the field list both loses the write and leaks the file. That is exactly how it was found --
`17_constant_runs.py` gained two columns, DictWriter raised, and the orphan turned up in `git status`
while staging an unrelated commit (issue 503). `*.tmp` is now gitignored under the state directories
too, but the gitignore is defence in depth and this arm is the actual rule.

The check is structural, not behavioural: a function mentioning `mkstemp` must contain a `try` and an
`unlink`. That is loose enough to accept any correct shape -- `os.fdopen` inside the try, a bare
`except BaseException`, a `finally` -- and strict enough that the nine old writers all failed it.
"""
import ast
import glob
import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Files holding banked judgements that no re-run can reproduce. The reason is recorded per file
# because a future maintainer must be able to tell whether a new file belongs in here.
PROTECTED = {
    "applied_aliases.csv": "routing decisions confirmed by prior runs; the matcher reads this, not "
                           "the derived data/final/label_alias_map.csv",
    "source_conventions.csv": "verified source conventions with the evidence that established each",
}

# Calls that truncate their destination on open.
TRUNCATING_SINKS = frozenset({"to_csv", "to_parquet", "to_json", "write_text", "write_bytes"})
# Pathlib methods where the destination is the receiver (`path.write_text(data)`), not arg 0.
METHOD_TARGET_SINKS = frozenset({"write_text", "write_bytes"})
OPEN_MODULES = frozenset({"io", "codecs", "builtins", "os"})
# A target expression mentioning any of these is a temp handle, i.e. the atomic pattern.
TEMP_HINTS = ("tmp", "fd", "tempfile", "TMP", "StringIO", "buf")

# C. floor on total parsed write sites (non-temp + temp + mkstemp), so a parse regression cannot
# quietly disable this gate while converting truncating writes to atomic never breaks coverage.
MIN_WRITE_SITES = 35

# D. Functions allowed to call mkstemp without an unlink handler. Empty by design: if a writer has a
# reason to leave its temp file behind, that reason belongs here in writing.
MKSTEMP_WITHOUT_CLEANUP_ALLOWED: dict = {}


def _consts(tree) -> dict:
    out = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            try:
                out[n.targets[0].id] = ast.unparse(n.value)
            except Exception:
                pass
        elif isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.value is not None:
            try:
                out[n.target.id] = ast.unparse(n.value)
            except Exception:
                pass
    return out


def _resolve(expr: str, consts: dict, depth: int = 0) -> str:
    """Follow NAME -> its assigned expression (including wrapped calls like str(LEDGER))."""
    e = expr.strip()
    if depth > 4:
        return e
    if e in consts:
        return _resolve(consts[e], consts, depth + 1)
    nxt = re.sub(r"(?<!\.)\b([A-Za-z_]\w*)\b", lambda m: consts.get(m.group(1), m.group(1)), e)
    if nxt != e:
        return _resolve(nxt, consts, depth + 1)
    return e


def _str_const(node: ast.AST | None) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _write_sites(path: str):
    """(tree, [(lineno, kind, target_expression)]) for every call that truncates its destination."""
    try:
        with open(path, encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
    except (SyntaxError, UnicodeDecodeError, OSError):
        return None, []
    sites = []
    for n in ast.walk(tree):
        if not isinstance(n, ast.Call):
            continue
        f = n.func
        is_attr = isinstance(f, ast.Attribute)
        name = f.attr if is_attr else (f.id if isinstance(f, ast.Name) else None)
        target = None
        if name == "open":
            is_path_open = (
                is_attr
                and not (isinstance(f.value, ast.Name) and f.value.id in OPEN_MODULES)
            )
            mode = None
            if is_path_open:
                if n.args:
                    mode = _str_const(n.args[0])
                for kw in n.keywords:
                    if kw.arg == "mode":
                        mode = _str_const(kw.value)
                # APPEND IS NOT TRUNCATION -- see the docstring. Only "w"/"x" destroy what is there.
                if mode and ("w" in mode or "x" in mode):
                    target = ast.unparse(f.value)
            else:
                if len(n.args) > 1:
                    mode = _str_const(n.args[1])
                for kw in n.keywords:
                    if kw.arg == "mode":
                        mode = _str_const(kw.value)
                if mode and ("w" in mode or "x" in mode):
                    if n.args:
                        target = ast.unparse(n.args[0])
                    else:
                        for kw in n.keywords:
                            if kw.arg == "file":
                                target = ast.unparse(kw.value)
        elif name in METHOD_TARGET_SINKS and is_attr:
            target = ast.unparse(f.value)
        elif name in TRUNCATING_SINKS:
            if n.args:
                target = ast.unparse(n.args[0])
            else:
                for kw in n.keywords:
                    if kw.arg in ("path_or_buf", "path"):
                        target = ast.unparse(kw.value)
        if target is None:
            continue
        sites.append((n.lineno, name, target))
    return tree, sites


def _walk_scope(node: ast.AST):
    """Walk AST nodes belonging to `node`'s own scope without entering nested function defs."""
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        yield child
        yield from _walk_scope(child)


def _call_name(node: ast.Call) -> str | None:
    fn = node.func
    if isinstance(fn, ast.Attribute):
        return fn.attr
    if isinstance(fn, ast.Name):
        return fn.id
    return None


def _scope_calls_mkstemp(scope_node: ast.AST) -> bool:
    return any(
        isinstance(n, ast.Call) and _call_name(n) == "mkstemp"
        for n in _walk_scope(scope_node)
    )


def _scope_unlinks_in_try(scope_node: ast.AST) -> bool:
    for n in _walk_scope(scope_node):
        if not isinstance(n, ast.Try):
            continue
        cleanup_stmts = [stmt for h in n.handlers for stmt in h.body] + list(n.finalbody)
        for stmt in cleanup_stmts:
            for sub in (stmt, *_walk_scope(stmt)):
                if isinstance(sub, ast.Call) and _call_name(sub) in ("unlink", "remove"):
                    return True
    return False


def main() -> int:
    problems = []
    files = sorted(
        set(
            glob.glob(os.path.join(REPO, "pipelines/**/*.py"), recursive=True)
            + glob.glob(os.path.join(REPO, "scripts/**/*.py"), recursive=True)
        )
    )
    n_sites = 0
    n_temp_sites = 0
    n_scanned = 0
    n_mkstemp = 0
    for p in files:
        # selftest_gates.py writes ~80 files into its own temp scratch tree by design.
        if os.path.basename(p) == "selftest_gates.py":
            continue
        tree, sites = _write_sites(p)
        if tree is None:
            problems.append(f"C {os.path.relpath(p, REPO)}: does not parse, so its write sites are "
                            f"unchecked")
            continue
        n_scanned += 1
        rel = os.path.relpath(p, REPO)
        consts = _consts(tree)
        for lineno, kind, target in sites:
            if any(h in target for h in TEMP_HINTS):      # the atomic pattern
                n_temp_sites += 1
                continue
            n_sites += 1
            resolved = _resolve(target, consts)
            for base, why in PROTECTED.items():
                if base in resolved:
                    problems.append(
                        f"A {rel}:{lineno}: {kind}({target}) truncates "
                        f"{base}, which holds {why}. Build the rows fully and replace atomically "
                        f"(pipelines/polity-autoimprove/atomic.py::write_csv_atomic); a failure "
                        f"part-way through this write loses the file rather than corrupting it")

        # D. mkstemp without cleanup on failure (both function-level and module-level)
        scopes: list[tuple[str, ast.AST]] = [("<module>", tree)]
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                scopes.append((node.name, node))
        for scope_name, scope_node in scopes:
            if not _scope_calls_mkstemp(scope_node):
                continue
            n_mkstemp += 1
            if (rel, scope_name) in MKSTEMP_WITHOUT_CLEANUP_ALLOWED:
                continue
            if not _scope_unlinks_in_try(scope_node):
                label = f"{rel}::{scope_name}()" if scope_name != "<module>" else f"{rel}::<module>"
                problems.append(
                    f"D {label} calls mkstemp with no try/except that unlinks the temp "
                    f"file. If the write raises -- and csv.DictWriter raises on a key missing from "
                    f"fieldnames -- the half-written .tmp is left in a TRACKED directory, one "
                    f"`git add -A` from being committed as a state table (issue 503)")

    # --- B. the registry must not drift from atomic.py's own account ---
    doc = os.path.join(REPO, "pipelines/polity-autoimprove/atomic.py")
    if not os.path.exists(doc):
        problems.append("B pipelines/polity-autoimprove/atomic.py is gone, so the shared atomic "
                        "writer these tools depend on no longer exists")
    else:
        with open(doc, encoding="utf-8") as fh:
            text = fh.read()
        for base in ("applied_aliases.csv", "source_conventions.csv"):
            if base not in text:
                problems.append(f"B atomic.py no longer mentions {base}, so its docstring and this "
                                f"gate's registry have drifted apart")

    print(f"D. mkstemp writers: {n_mkstemp} scanned, "
          f"{len(MKSTEMP_WITHOUT_CLEANUP_ALLOWED)} exempted")

    # --- C. coverage floor (includes temp-hinted and mkstemp atomic writers) ---
    n_total_sites = n_sites + n_temp_sites + n_mkstemp
    if n_total_sites < MIN_WRITE_SITES:
        problems.append(f"C the AST sweep found only {n_total_sites} write site(s) "
                        f"({n_sites} non-temp, {n_temp_sites} temp, {n_mkstemp} mkstemp), below the "
                        f"floor of {MIN_WRITE_SITES} recorded when this gate was written. Either a "
                        f"lot of code was deleted or the sweep stopped seeing a whole call form -- "
                        f"and a sweep that sees nothing passes this gate for the wrong reason")

    print(f"{n_sites} non-temp + {n_temp_sites} temp truncating write site(s) + "
          f"{n_mkstemp} mkstemp writer(s) ({n_total_sites} total) across {n_scanned} module(s); "
          f"{len(PROTECTED)} protected file(s)")
    if problems:
        print(f"FAIL: {len(problems)} non-atomic state-write problem(s)", file=sys.stderr)
        for pr in problems[:30]:
            print("  - " + pr, file=sys.stderr)
        return 1
    print("PASS: no tool truncates a tracked state file that holds unregenerable adjudications")
    return 0


if __name__ == "__main__":
    sys.exit(main())
