#!/usr/bin/env python3
"""The verification PROTOCOL version — declared in the workflow, read by scripts.

The substantive rules of verification (the historian prompt, the verdict schema,
the confirm_kind definition, the anti-circularity rule) live in
`verify_assertions.workflow.js`. So that is where `PROTOCOL_VERSION` is
DECLARED, and this module is the one place that parses it out for the Python
side of the pipeline:

  - `apply_verdicts.py` STAMPS it onto every ledger row it banks;
  - `00_intake.py` COMPARES it against each banked row and reopens the ones
    banked under an older protocol.

Direction of the dependency is forced: the workflow runs in a sandbox with no
filesystem access, so it cannot read a Python constant — but the scripts can
read the .js. And the value reaches the ledger BY SCRIPT, never by an agent
echoing a string, for exactly the reason `evidence_hash` is script-stamped: an
LLM transcribing an identifier is not a trustworthy record of what it did.
"""
import math
import numbers
import os
import re

WORKFLOW = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "verify_assertions.workflow.js")
_RE = re.compile(
    r"^\s*(?:export\s+)?const\s+PROTOCOL_VERSION\s*=\s*([0-9]+)\s*;?"
    r"\s*(?://.*|/\*[^*]*(?:\*(?!/)[^*]*)*\*/\s*)?$",
    re.M,
)


def protocol_version(path=WORKFLOW):
    """Current verification protocol version (int), from the workflow file."""
    try:
        with open(path, encoding="utf-8") as fh:
            txt = fh.read()
    except (OSError, UnicodeDecodeError) as e:
        raise SystemExit(f"cannot read the verification workflow ({e}) — the "
                         "protocol version lives there and is not optional")
    matches = _RE.findall(txt)
    if not matches:
        raise SystemExit(f"no `const PROTOCOL_VERSION = <int>` in {path} "
                         "— the ledger cannot tell which rules a verdict was "
                         "produced under without it")
    if len(matches) > 1:
        raise SystemExit(f"multiple `const PROTOCOL_VERSION` declarations in {path} "
                         f"({matches}) — expected exactly one")
    ver = int(matches[0])
    if ver < 1:
        raise SystemExit(f"invalid `PROTOCOL_VERSION = {ver}` in {path} "
                         "— protocol version must be a positive integer (>= 1)")
    return ver


def ledger_protocol_version(row):
    """Protocol version a ledger row was banked under; 0 when unstamped."""
    if row is None:
        return 0
    raw = row.get("protocol_version")
    if raw is None or isinstance(raw, bool) or type(raw).__name__ in ("NAType", "NaTType"):
        return 0
    if isinstance(raw, numbers.Integral):
        n = int(raw)
        return n if n > 0 else 0
    if isinstance(raw, numbers.Real):
        f = float(raw)
        return int(f) if math.isfinite(f) and f.is_integer() and f > 0 else 0
    v = str(raw).strip()
    if v.isascii() and v.isdigit():
        n = int(v)
        return n if n > 0 else 0
    return 0
