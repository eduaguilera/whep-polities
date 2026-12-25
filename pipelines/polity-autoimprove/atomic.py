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
import stat
import tempfile


def _fsync_dir(path: str) -> None:
    """Best-effort fsync of parent directory after atomic replace (POSIX)."""
    if not hasattr(os, "O_RDONLY"):
        return
    dir_fd = None
    try:
        dir_fd = os.open(path, os.O_RDONLY)
        os.fsync(dir_fd)
    except OSError:
        pass
    finally:
        if dir_fd is not None:
            try:
                os.close(dir_fd)
            except OSError:
                pass


def write_csv_atomic(path: str, fieldnames, rows) -> None:
    """Write `rows` to `path` via a same-directory temp file and an atomic replace.

    `rows` is materialised before anything is written, so a generator that raises part-way cannot
    leave a partial file: the exception escapes with the original `path` untouched.
    """
    if not path:
        raise ValueError("write_csv_atomic: `path` must be a non-empty path")
    target = os.fspath(path)
    if not target:
        raise ValueError("write_csv_atomic: `path` must be a non-empty path")

    fieldnames = list(fieldnames)
    if not fieldnames:
        raise ValueError("write_csv_atomic: `fieldnames` must be non-empty")
    seen: set[str] = set()
    for name in fieldnames:
        if not isinstance(name, str) or not name:
            raise ValueError(f"write_csv_atomic: invalid field name {name!r}")
        if name in seen:
            raise ValueError(f"write_csv_atomic: duplicate field name {name!r}")
        seen.add(name)

    rows = list(rows)
    parent = os.path.realpath(os.path.dirname(target) or ".")
    existing_mode = None
    try:
        existing_mode = stat.S_IMODE(os.stat(target).st_mode)
    except OSError:
        pass

    fd, tmp = tempfile.mkstemp(dir=parent, suffix=".tmp")
    fd_open = True
    try:
        fh = os.fdopen(fd, "w", newline="", encoding="utf-8")
        fd_open = False
        with fh:
            w = csv.DictWriter(fh, fieldnames=fieldnames)
            w.writeheader()
            w.writerows(rows)
            fh.flush()
            os.fsync(fh.fileno())
        if existing_mode is not None:
            os.chmod(tmp, existing_mode)
        os.replace(tmp, target)
    except BaseException:
        if fd_open:
            try:
                os.close(fd)
            except OSError:
                pass
        try:
            if os.path.exists(tmp):
                os.unlink(tmp)
        except OSError:
            pass
        raise
    _fsync_dir(parent)
