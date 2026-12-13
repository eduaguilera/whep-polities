#!/usr/bin/env python3
"""Shared constants and small utilities for scripts/ validators and publishers.

Keeping these definitions in one place removes ~35 copy-pasted definitions of
DEAD_STATUS / CLAIMS_POLYGON / load_baseline across scripts/. Cross-directory
consumers (such as pipelines/polity-autoimprove/matchlib.py) remain standalone
and are held in agreement with this module by scripts/validate_constants.py.
"""
import os

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Statuses whose rows must NEVER receive data. Kept in the database for
# provenance; consumers and validators must exclude them from live resolution.
# Mirrors pipelines/polity-autoimprove/matchlib.py (Matcher.DEAD_STATUS).
DEAD_STATUS = ("retired", "superseded")

# Statuses that ASSERT a polygon exists (the enforced polygon_status
# vocabulary in scripts/build_database.py minus `unassigned`).
CLAIMS_POLYGON = ("assigned", "proxy", "estimate", "polygon_vintage_drift")


def load_baseline(path: str) -> set[str]:
    """Read a line-oriented baseline file, stripping `#` comments and blanks.

    Returns an empty set when the file does not exist.
    """
    if not os.path.exists(path):
        return set()
    with open(path, encoding="utf-8") as fh:
        return {
            line.split("#", 1)[0].strip()
            for line in fh
            if line.split("#", 1)[0].strip()
        }
