"""Atomic CSV replacement for tracked state files that hold unregenerable decisions.

WHY THIS EXISTS. `open(path, "w")` and `pandas.to_csv(path)` both truncate on open, so a failure
between the truncate and the last row leaves a tracked file half-written. That has cost this
repository two state files already, which is why tracked state writers build output in memory and
then `os.replace` it into place.

Protected tracked files that cannot be re-derived by re-running a script include
`applied_aliases.csv` and `source_conventions.csv`.

`os.replace` is atomic within a filesystem, so the temporary file is created in the SAME directory
as the target rather than in /tmp -- a cross-device replace is not atomic and would silently
reintroduce the window this closes.
"""
from __future__ import annotations

import csv
import os
import tempfile


def write_csv_atomic(path: str, fieldnames, rows) -> None:
    """Write `rows` to `path` via a same-directory temp file and an atomic replace.

    `rows` is materialised before anything is written, so a generator that raises part-way cannot
    leave a partial file: the exception escapes with the original `path` untouched.
    """
    rows = list(rows)
    fieldnames = list(fieldnames)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(path)), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=fieldnames)
            w.writeheader()
            w.writerows(rows)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
