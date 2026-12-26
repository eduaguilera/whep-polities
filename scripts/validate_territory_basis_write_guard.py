#!/usr/bin/env python3
"""`04_territory_basis.py` cannot publish a column the run was unable to compute.

WHY THIS EXISTS (issue 573). Two of that script's inputs are untracked -- `matched_rows.parquet`
(layer B, outside the repo) and `territorial_flagged.json` (per-run, written by stage 02 and
gitignored). When one is absent the column it feeds does not go missing, it COLLAPSES to a
constant: `priority_review` to False, `layerb_data_rows` to 0. The write then publishes that
collapse over real values and exits 0.

Measured on 2026-09-01 with `territorial_flagged.json` absent: `priority_review` went from 116
True to 27 True -- 89 flags deleted, silently -- and those flags are read by
`pipelines/footnote-territory-extraction/validate_proposals.py`. Issue 573 records that exactly
this regeneration was run and nearly committed while investigating something else. The file's
own `--check` cannot catch it, because the same missing input makes the check SKIP that column:
it is green precisely where it cannot see.

The asymmetry the guard encodes, and what this gate protects: a CHECK may safely degrade on a
missing input, since comparing fewer columns is only weaker. A WRITE may not -- publishing fewer
columns' worth of truth is wrong rather than weak, and it overwrites the only copy. So the same
condition that makes `--check` skip a column must make the write refuse.

This gate is static because a dynamic one would have to attempt the destructive write to observe
it being refused, and a test that can leave a collapsed file behind on interruption is a poor
trade for what it adds. It reads the module with `ast` rather than by grep, so a guard that is
present but UNREACHABLE -- nested inside a function, or placed after the write -- fails here.

Four checks:
  A. ONE WRITE. Exactly one module-level write of the destination, so there is one path to guard.
  B. THE VOLATILE MAP is declared at module level and names both untracked inputs.
  C. THE GUARD EXISTS, at module level, testing the missing-input set and raising a NON-ZERO exit.
  D. THE GUARD PRECEDES THE WRITE. A refusal after the write refuses nothing.
"""
import ast
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(REPO, "pipelines", "polity-autoimprove", "04_territory_basis.py")

# Restated here rather than imported: a gate that imports the constant it checks agrees with the
# tool by construction. If either name is renamed, this gate must be updated deliberately.
VOLATILE_COLUMNS = frozenset({"layerb_data_rows", "priority_review"})
VOLATILE_INPUTS = frozenset({"matched_rows.parquet", "territorial_flagged.json"})
MISSING_NAME = "_missing"
DEST_NAME = "_DEST"


def _expr_is_dest(node: ast.AST | None) -> bool:
    if node is None:
        return False
    if isinstance(node, ast.Name) and node.id == DEST_NAME:
        return True
    if isinstance(node, ast.Call) and len(node.args) == 1:
        fn = node.func
        fname = fn.attr if isinstance(fn, ast.Attribute) else (fn.id if isinstance(fn, ast.Name) else None)
        if fname in ("str", "Path", "fspath"):
            return _expr_is_dest(node.args[0])
    return False


def _str_const(node: ast.AST | None) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _is_dest_write(call: ast.Call) -> bool:
    fn = call.func
    is_attr = isinstance(fn, ast.Attribute)
    name = fn.attr if is_attr else (fn.id if isinstance(fn, ast.Name) else None)
    if name == "to_csv":
        if call.args and _expr_is_dest(call.args[0]):
            return True
        return any(kw.arg == "path_or_buf" and _expr_is_dest(kw.value) for kw in call.keywords)
    if name in ("write_text", "write_bytes") and is_attr:
        return _expr_is_dest(fn.value)
    if name == "open":
        is_path_open = is_attr and not (
            isinstance(fn.value, ast.Name) and fn.value.id in ("io", "codecs", "builtins", "os")
        )
        mode = None
        if is_path_open:
            if call.args:
                mode = _str_const(call.args[0])
            for kw in call.keywords:
                if kw.arg == "mode":
                    mode = _str_const(kw.value)
            return bool(mode and ("w" in mode or "x" in mode) and _expr_is_dest(fn.value))
        if len(call.args) > 1:
            mode = _str_const(call.args[1])
        for kw in call.keywords:
            if kw.arg == "mode":
                mode = _str_const(kw.value)
        if not (mode and ("w" in mode or "x" in mode)):
            return False
        if call.args and _expr_is_dest(call.args[0]):
            return True
        return any(kw.arg == "file" and _expr_is_dest(kw.value) for kw in call.keywords)
    if name in ("replace", "rename", "move", "copy", "copy2", "copyfile"):
        if len(call.args) >= 2 and _expr_is_dest(call.args[1]):
            return True
        return any(kw.arg == "dst" and _expr_is_dest(kw.value) for kw in call.keywords)
    if name == "write_csv_atomic":
        if call.args and _expr_is_dest(call.args[0]):
            return True
        return any(kw.arg in ("path", "dest") and _expr_is_dest(kw.value) for kw in call.keywords)
    return False


def _test_requires_missing(test: ast.AST) -> bool:
    """True when `test` positively requires `_missing` to be truthy/non-empty."""
    if isinstance(test, ast.Name) and test.id == MISSING_NAME:
        return True
    if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.And):
        return any(_test_requires_missing(v) for v in test.values)
    if isinstance(test, ast.Call):
        fn = test.func
        if isinstance(fn, ast.Name) and fn.id == "bool" and len(test.args) == 1:
            return _test_requires_missing(test.args[0])
    if isinstance(test, ast.Compare) and len(test.ops) == 1 and len(test.comparators) == 1:
        left, op, right = test.left, test.ops[0], test.comparators[0]
        if (
            isinstance(left, ast.Call)
            and isinstance(left.func, ast.Name)
            and left.func.id == "len"
            and len(left.args) == 1
            and isinstance(left.args[0], ast.Name)
            and left.args[0].id == MISSING_NAME
            and isinstance(right, ast.Constant)
            and right.value == 0
            and isinstance(op, (ast.Gt, ast.NotEq))
        ):
            return True
    return False


def _is_sys_argv(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id == "sys"
        and node.attr == "argv"
    )


def _test_requires_opt_in_flag(test: ast.AST) -> bool:
    """True when `test` requires an opt-in CLI flag such as `'--splice' in sys.argv`."""
    if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.And):
        return any(_test_requires_opt_in_flag(v) for v in test.values)
    if isinstance(test, ast.Compare) and len(test.ops) == 1 and len(test.comparators) == 1:
        if isinstance(test.ops[0], ast.In) and _is_sys_argv(test.comparators[0]):
            return True
    return False


def _body_unconditional_exit_kind(stmts: list[ast.stmt]) -> str | None:
    """Return 'zero' or 'nonzero' only when `stmts` unconditionally exits."""
    for stmt in stmts:
        if isinstance(stmt, ast.Raise):
            kind = _exit_status_kind(stmt)
            if kind is not None:
                return kind
        elif isinstance(stmt, ast.Expr):
            kind = _exit_status_kind(stmt.value)
            if kind is not None:
                return kind
        elif isinstance(stmt, ast.If) and stmt.orelse:
            left = _body_unconditional_exit_kind(stmt.body)
            right = _body_unconditional_exit_kind(stmt.orelse)
            if left is not None and right is not None:
                return "zero" if "zero" in (left, right) else "nonzero"
    return None


def _exit_status_kind(node: ast.AST) -> str | None:
    """Return 'zero', 'nonzero', or None if node is not a SystemExit raise or sys.exit call."""
    if isinstance(node, ast.Raise) and node.exc is not None:
        exc = node.exc
        if isinstance(exc, ast.Name) and exc.id == "SystemExit":
            return "zero"
        if isinstance(exc, ast.Call):
            fn = exc.func
            is_se = (isinstance(fn, ast.Name) and fn.id == "SystemExit") or (
                isinstance(fn, ast.Attribute) and fn.attr == "SystemExit"
            )
            if is_se:
                if not exc.args:
                    return "zero"
                arg = exc.args[0]
                if isinstance(arg, ast.Constant) and (arg.value is None or arg.value == 0 or arg.value is False):
                    return "zero"
                return "nonzero"
    if isinstance(node, ast.Call):
        fn = node.func
        is_exit = (
            isinstance(fn, ast.Attribute)
            and isinstance(fn.value, ast.Name)
            and fn.value.id == "sys"
            and fn.attr == "exit"
        )
        if is_exit:
            if not node.args:
                return "zero"
            arg = node.args[0]
            if isinstance(arg, ast.Constant) and (arg.value is None or arg.value == 0 or arg.value is False):
                return "zero"
            return "nonzero"
    return None


def main():
    if not os.path.exists(TOOL):
        print(f"FAIL: {TOOL} not found")
        return 1

    with open(TOOL, encoding="utf-8") as fh:
        src = fh.read()
    tree = ast.parse(src)
    problems = []

    # A. exactly one module-level write of the destination
    writes = []
    for node in tree.body:
        for sub in ast.walk(node):
            if isinstance(sub, ast.Call) and _is_dest_write(sub):
                writes.append((node, sub.lineno))
    if len(writes) != 1:
        problems.append(
            f"A: expected exactly ONE write of {DEST_NAME} at module level, found {len(writes)} "
            f"at line(s) {[ln for _, ln in writes]}. Each write needs its own guard, so this "
            f"gate's single-path assumption no longer holds -- guard the new write and update "
            f"this check.")
    write_line = writes[0][1] if writes else None

    # B. the volatile map, at module level, naming both untracked inputs (via AST, ignoring comments)
    vol_val = None
    for n in tree.body:
        if isinstance(n, ast.Assign) and any(getattr(t, "id", None) == "_VOLATILE" for t in n.targets):
            vol_val = n.value
            break
        if isinstance(n, ast.AnnAssign) and getattr(n.target, "id", None) == "_VOLATILE":
            vol_val = n.value
            break
    if vol_val is None:
        problems.append(
            "B: no module-level `_VOLATILE` assignment. It names which columns depend on "
            "untracked inputs; without it neither the check's skip list nor the write's refusal "
            "has a source of truth.")
    elif not isinstance(vol_val, ast.Dict):
        problems.append("B: `_VOLATILE` must be a dict literal mapping columns to untracked inputs.")
    else:
        dict_keys = {
            k.value for k in vol_val.keys if isinstance(k, ast.Constant) and isinstance(k.value, str)
        }
        value_strings = [
            sub.value
            for v in vol_val.values
            for sub in ast.walk(v)
            if isinstance(sub, ast.Constant) and isinstance(sub.value, str)
        ]
        for col in sorted(VOLATILE_COLUMNS):
            if col not in dict_keys:
                problems.append(f"B: `_VOLATILE` no longer names the column `{col}`.")
        for inp in sorted(VOLATILE_INPUTS):
            if not any(inp in s for s in value_strings):
                problems.append(
                    f"B: `_VOLATILE` no longer names the untracked input `{inp}`. If the input "
                    f"became tracked, this gate and issue 573 both need updating.")

    # C + D. a module-level refusal, testing the missing set positively, exiting non-zero, before the write
    guards = []
    for node in tree.body:
        if not isinstance(node, ast.If):
            continue
        if not _test_requires_missing(node.test):
            continue
        if _test_requires_opt_in_flag(node.test):
            continue
        kind = _body_unconditional_exit_kind(node.body)
        if kind == "zero":
            problems.append(
                f"C: the refusal at line {node.lineno} exits ZERO, so a caller cannot "
                f"tell it refused. A silent refusal and a silent overwrite are equally "
                f"invisible to a script that checks the exit status.")
        elif kind == "nonzero":
            guards.append(node.lineno)
    if not guards:
        problems.append(
            f"C: no module-level guard found that tests `{MISSING_NAME}` and raises SystemExit. "
            f"Without it, running the tool while an untracked input is absent overwrites the "
            f"committed column with its collapsed value and exits 0 -- 89 `priority_review` "
            f"flags on the 2026-09-01 measurement. See issue 573.")
    elif write_line is not None and min(guards) > write_line:
        problems.append(
            f"D: the guard is at line {min(guards)} but the write is at line {write_line}. "
            f"A refusal that runs after the write refuses nothing -- the file is already "
            f"overwritten.")

    if problems:
        print(f"\nFAIL: {len(problems)} problem(s)\n")
        for p in problems:
            print(f"  {p}")
        return 1

    print("\nPASS: 04_territory_basis.py refuses to write when an untracked input is absent, "
          "and the refusal is reachable and precedes the write")
    return 0


if __name__ == "__main__":
    sys.exit(main())
