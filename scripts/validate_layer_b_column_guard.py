#!/usr/bin/env python3
"""Every layer-B read renames the column whose NAME lies about its contents.

WHY THIS EXISTS. The consolidated layer-B parquet
(`~/Nextcloud/whep/layer_b/consolidated_layer_b.parquet`, `WHEP_LAYERB`) has a column
literally named `polity_code` that does NOT hold polity codes. It holds lowercase ISO
codes. Measured on the current file, 2026-08-17:

    192,670 rows; 165,581 non-null `polity_code`; 166 distinct values;
    99.37% of them exactly `lower(iso3c)`; 0 of the 166 equal to ANY polity_code in
    data/final/polities_database.csv.

So the join a reader naturally writes --

    layer_b.merge(polities, on="polity_code")

-- returns an empty frame, and raises nothing. That is issue 95, option 4, and it cost a
table of zeros nearly published as evidence that no data existed in those years.

The parquet is built OUTSIDE this repository, so its header cannot be fixed here. What can
be fixed here is that no frame held by a script in this repo carries the misleading name:
`extdata.rename_layer_b_misnamed()` renames it to `iso3_lower` on the way in, and refuses
if the column ever starts holding real codes.

WHAT THIS GATE DOES. It is a SOURCE check, not a data check -- deliberately, because layer
B is not redistributable and CI cannot read it, so the property has to be enforced where CI
can see it. It finds every file that reads a layer-B parquet and asserts that the same file
renames the column, and it asserts that the rename and its reverse guard are still declared
in extdata.py. It needs no external data and runs anywhere.

Why source-scanning rather than trusting the loader: the loader already existed when this
was written, and two of its three callers passed no `polity_codes`, so the reverse guard
compared against an empty set and passed for that reason. A guard is only live if something
checks that it is wired up.

WHAT IT DELIBERATELY DOES NOT DO. It does not try to find every wrong join in the repo --
that needs the semantics of a whole script. It checks the one mechanical precondition that
makes the wrong join unwritable: the name is not there to join on.

Usage:
  python3 scripts/validate_layer_b_column_guard.py
"""
import ast
import csv
import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# The misnamed column, and what every reader in this repo must call it instead. Kept here as
# well as in extdata.py on purpose: this gate must fail if extdata stops declaring it, and a
# gate that imports its own expectation from the thing it checks checks nothing.
MISNAMED = "polity_code"
RENAMED_TO = "iso3_lower"

# How a file says "this path is layer B". The env var name, the file's own basename, and the
# module-level constants that hold them.
PANEL_ENV_NAMES = ("WHEP_LAYERB", "WHEP_LAYER_B")
LAYER_B_MARKERS = ("WHEP_LAYERB", "WHEP_LAYER_B", "consolidated_layer_b")

# Any ONE of these in the same file counts as passing the column through the guard:
# the Python helpers, or an explicit rename in R, which has no import of them.
GUARD_TOKENS = (
    "rename_layer_b_misnamed",
    "load_layer_b",
    f'{RENAMED_TO} = "{MISNAMED}"',      # R: dplyr::rename(iso3_lower = "polity_code")
    f"{RENAMED_TO} = '{MISNAMED}'",
    f'"{MISNAMED}": "{RENAMED_TO}"',     # Python: an explicit rename mapping
    f"'{MISNAMED}': '{RENAMED_TO}'",
)

# Files whose only mention of layer B is documentation -- they read a DERIVED table, not the
# parquet. Listed so the scan's variable resolution is checkable rather than implicit.
SKIP = frozenset({
    "scripts/validate_layer_b_column_guard.py",   # this file
    "scripts/validate_schema_contract.py",        # documents the schema, reads no parquet
})

READ_CALL_HEAD = re.compile(r"\b(?:read_parquet|read_table|ParquetFile)\s*\(")
ASSIGN = re.compile(r"^\s*([A-Za-z_][\w.]*)\s*(?:=|<-)\s*(.+)$")


def _strip_hash_comments(text: str) -> str:
    """Strip `#` line comments outside string literals (works for both Python and R)."""
    out_lines = []
    for line in text.splitlines():
        quote = ""
        escaped = False
        cut = len(line)
        for i, ch in enumerate(line):
            if escaped:
                escaped = False
                continue
            if quote:
                if ch == "\\":
                    escaped = True
                elif ch == quote:
                    quote = ""
            else:
                if ch in ("'", '"'):
                    quote = ch
                elif ch == "#":
                    cut = i
                    break
        out_lines.append(line[:cut])
    return "\n".join(out_lines)


def _extract_call_args(text: str, open_paren_end: int) -> str:
    """Return balanced argument list substring starting right after `(`."""
    depth = 1
    quote = ""
    escaped = False
    i = open_paren_end
    n = len(text)
    while i < n and depth > 0:
        ch = text[i]
        if escaped:
            escaped = False
        elif quote:
            if ch == "\\":
                escaped = True
            elif ch == quote:
                quote = ""
        else:
            if ch in ("'", '"'):
                quote = ch
            elif ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
        i += 1
    return text[open_paren_end : max(open_paren_end, i - 1)]


def _split_top_level_args(arg_str: str) -> list[str]:
    parts, cur = [], []
    depth = 0
    quote = ""
    escaped = False
    for ch in arg_str:
        if escaped:
            cur.append(ch)
            escaped = False
            continue
        if quote:
            cur.append(ch)
            if ch == "\\":
                escaped = True
            elif ch == quote:
                quote = ""
            continue
        if ch in ("'", '"'):
            quote = ch
            cur.append(ch)
        elif ch in "([{":
            depth += 1
            cur.append(ch)
        elif ch in ")]}":
            depth -= 1
            cur.append(ch)
        elif ch == "," and depth == 0:
            parts.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
    tail = "".join(cur).strip()
    if tail:
        parts.append(tail)
    return parts


def source_files() -> list:
    out = []
    for base, dirs, names in os.walk(REPO):
        dirs[:] = [d for d in dirs
                   if d not in {".git", ".claude", "node_modules", "renv", "site", "__pycache__"}]
        for name in names:
            if name.endswith((".py", ".R", ".r")):
                out.append(os.path.relpath(os.path.join(base, name), REPO))
    return sorted(out)


def _statements(text: str):
    """(name, whole right-hand side) for each assignment, continuations included.

    The right-hand side has to be read across lines or the scan misses the real ones: both
    `LAYER_B = os.environ.get(\\n "WHEP_LAYERB", ...)` in extdata.py and build.R's
    `layer_b_path <- if (...) {...}` put the marker on a LATER line than the `=`. A version
    of this that matched single lines only found 1 of the 3 readers and printed PASS.
    """
    lines = text.splitlines()
    for i, line in enumerate(lines):
        m = ASSIGN.match(line)
        if not m:
            continue
        rhs = [m.group(2)]
        depth = sum(m.group(2).count(c) for c in "([{") - sum(m.group(2).count(c) for c in ")]}")
        j = i + 1
        while depth > 0 and j < len(lines) and j - i < 40:
            rhs.append(lines[j])
            depth += sum(lines[j].count(c) for c in "([{") - sum(lines[j].count(c) for c in ")]}")
            j += 1
        yield m.group(1), "\n".join(rhs)


def layer_b_variables(text: str) -> set:
    """Names assigned an expression that mentions layer B -- LB, LAYER_B, layer_b_path."""
    names = {n for n, _ in _statements(text) if re.search(r"layer_?b", n, re.I)}
    for name, rhs in _statements(text):
        if any(k in rhs for k in LAYER_B_MARKERS):
            names.add(name)
    # A second pass, so `LB = os.environ.get("WHEP_LAYERB", DEFAULT)` followed by
    # `p = path or LB` is still recognised as layer B.
    for _ in range(2):
        for name, rhs in _statements(text):
            if any(re.search(rf"\b{re.escape(n)}\b", rhs) for n in names):
                names.add(name)
    return names


def reads_layer_b(text: str) -> list:
    """The parquet-read arguments in `text` that resolve to layer B."""
    code = _strip_hash_comments(text)
    variables = layer_b_variables(code)
    hits = []
    for m in READ_CALL_HEAD.finditer(code):
        arg_list = _split_top_level_args(_extract_call_args(code, m.end()))
        if not arg_list:
            continue
        # Target is either a named path/file/source kwarg or the first positional argument.
        target_expr = None
        for a in arg_list:
            km = re.match(r"^(?:path|file|source)\s*=\s*(.+)$", a, re.S)
            if km:
                target_expr = km.group(1).strip()
                break
        if target_expr is None:
            if not re.match(r"^[A-Za-z_]\w*\s*=", arg_list[0]):
                target_expr = arg_list[0]
            else:
                continue
        if any(k in target_expr for k in LAYER_B_MARKERS):
            hits.append(target_expr)
            continue
        for var in sorted(variables):
            if re.search(rf"(?<!\.)\b{re.escape(var)}\b", target_expr):
                hits.append(var)
                break
    return hits


def _env_names(tree: ast.AST) -> set[str]:
    found: set[str] = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Call):
            fn = n.func
            is_env_call = False
            if isinstance(fn, ast.Attribute):
                if fn.attr == "getenv":
                    is_env_call = True
                elif fn.attr == "get" and (
                    (isinstance(fn.value, ast.Attribute) and fn.value.attr == "environ")
                    or (isinstance(fn.value, ast.Name) and fn.value.id == "environ")
                ):
                    is_env_call = True
            elif isinstance(fn, ast.Name) and fn.id == "getenv":
                is_env_call = True
            if is_env_call:
                key_node = (
                    n.args[0]
                    if n.args
                    else next((kw.value for kw in n.keywords if kw.arg == "key"), None)
                )
                if isinstance(key_node, ast.Constant) and key_node.value in PANEL_ENV_NAMES:
                    found.add(key_node.value)
        elif isinstance(n, ast.Subscript):
            v = n.value
            if (isinstance(v, ast.Attribute) and v.attr == "environ") or (
                isinstance(v, ast.Name) and v.id == "environ"
            ):
                if isinstance(n.slice, ast.Constant) and n.slice.value in PANEL_ENV_NAMES:
                    found.add(n.slice.value)
    return found


def main() -> int:
    problems = []
    readers = []

    for rel in source_files():
        if rel in SKIP:
            continue
        try:
            with open(os.path.join(REPO, rel), encoding="utf-8") as fh:
                text = fh.read()
        except (OSError, UnicodeDecodeError):
            continue
        code = _strip_hash_comments(text)
        if not any(k in code for k in LAYER_B_MARKERS):
            continue
        hits = reads_layer_b(code)
        if not hits:
            continue                      # mentions layer B, reads something else
        readers.append((rel, hits))
        if not any(tok in code for tok in GUARD_TOKENS):
            problems.append(
                f"{rel}: reads layer B ({', '.join(sorted(set(hits)))}) but never renames "
                f"{MISNAMED!r} to {RENAMED_TO!r}.\n"
                f"      Layer B's {MISNAMED!r} holds LOWERCASE ISO CODES; joining it to this\n"
                f"      repo's polity_code matches NOTHING and raises NOTHING. Call\n"
                f"      extdata.rename_layer_b_misnamed(df, polity_codes=...) (Python) or\n"
                f"      dplyr::rename({RENAMED_TO} = \"{MISNAMED}\") (R) at the read."
            )

    if not readers:
        problems.append(
            "no layer-B reader found at all -- the scan is looking for "
            f"read_parquet of a name assigned from {LAYER_B_MARKERS}; if the readers moved, "
            "this gate has stopped checking anything"
        )

    # The guard itself must still be declared, with the reverse check that stops a FIXED
    # upstream being relabelled into a wrong name.
    ext = os.path.join(REPO, "pipelines/polity-autoimprove/extdata.py")
    if not os.path.exists(ext):
        problems.append("pipelines/polity-autoimprove/extdata.py: missing -- the rename lives there")
    else:
        with open(ext, encoding="utf-8") as fh:
            etext = fh.read()
        if f'LAYER_B_MISNAMED = {{"{MISNAMED}": "{RENAMED_TO}"}}' not in etext:
            problems.append(
                f"extdata.py no longer declares LAYER_B_MISNAMED = "
                f'{{"{MISNAMED}": "{RENAMED_TO}"}} -- the rename every reader relies on'
            )
        # Looked for INSIDE load_layer_b, not anywhere in the file.
        if "def load_layer_b(" not in etext:
            problems.append("extdata.py no longer declares def load_layer_b(...)")
        else:
            loader = etext.split("def load_layer_b(", 1)[-1].split("\ndef ", 1)[0]
            if "polity_codes_from_database()" not in _strip_hash_comments(loader):
                problems.append(
                    "extdata.load_layer_b no longer defaults `polity_codes` to the published "
                    "codes, so its reverse guard compares against an empty set and passes for "
                    "that reason rather than because the column is still misnamed"
                )

    # And the codes it compares against must exist, or the same guard is inert.
    csvp = os.path.join(REPO, "data/final/polities_database.csv")
    codes = set()
    if not os.path.exists(csvp):
        problems.append("data/final/polities_database.csv is missing -- reverse guard has no polity codes")
    else:
        with open(csvp, newline="", encoding="utf-8") as fh:
            codes = {r["polity_code"] for r in csv.DictReader(fh) if r.get("polity_code")}
        if not codes:
            problems.append("data/final/polities_database.csv holds no polity codes")

    print(f"layer-B readers found: {len(readers)}")
    for rel, hits in readers:
        print(f"  {rel}  <- {', '.join(sorted(set(hits)))}")
    print(f"polity codes available to the reverse guard: {len(codes):,}")

    # ONE PANEL, EITHER SPELLING (issue 629).
    split, total = [], 0
    for sub in ("pipelines", "scripts"):
        base = os.path.join(REPO, sub)
        if not os.path.isdir(base):
            continue
        for dirpath, _dirs, files in os.walk(base):
            for fn in sorted(files):
                if not fn.endswith(".py"):
                    continue
                full = os.path.join(dirpath, fn)
                rel = os.path.relpath(full, REPO)
                if rel in SKIP:
                    continue
                try:
                    with open(full, encoding="utf-8") as fh:
                        names = _env_names(ast.parse(fh.read()))
                except (SyntaxError, UnicodeDecodeError, OSError):
                    continue
                if not names:
                    continue
                total += 1
                if len(names) == 1:
                    split.append((rel, names.pop()))
    if not total:
        problems.append(
            "no module reads the panel path from the environment at all, which cannot be right -- "
            "this arm has lost its subject and would pass forever. Check PANEL_ENV_NAMES.")
    for rel, only in sorted(split):
        other = [n for n in PANEL_ENV_NAMES if n != only][0]
        problems.append(
            f"{rel}: reads only {only} and not {other}, so setting {other} redirects the rest of "
            f"the pipeline and not this tool. Both spellings must resolve the panel -- "
            f"`os.environ.get(\"WHEP_LAYER_B\") or os.environ.get(\"WHEP_LAYERB\") or <default>` "
            f"-- or stage 01 and the analysis stages can read different panels with nothing to show "
            f"for it. See issue 629.")
    print(f"panel-path readers honouring both spellings: {total - len(split)} of {total}")

    if problems:
        print(f"\nFAIL: {len(problems)} problem(s)\n")
        for p in problems:
            print(f"  {p}")
        return 1

    print(f"\nPASS: every layer-B read renames {MISNAMED!r} to {RENAMED_TO!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
