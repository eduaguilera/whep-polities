#!/usr/bin/env python3
"""Offline unit and regression tests for the WHEP-polities matchers, orphan guard,
pre-1961 R crosswalk exporter, and matcher crosscheck gate.

Covers:
  - pipelines/lib/orphan_guard.R
  - pipelines/pre1961-matching/write_r_crosswalk.py
  - scripts/crosscheck_matchers.py
  - pipelines/pre1961-matching/match.R
  - pipelines/faostat-era-matching/match.R

Runs 100% offline against tiny synthetic fixtures inside TemporaryDirectory().
"""
from __future__ import annotations

import contextlib
import csv
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import warnings

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORPHAN_GUARD_R = os.path.join(REPO, "pipelines", "lib", "orphan_guard.R")
PRE1961_MATCH_R = os.path.join(REPO, "pipelines", "pre1961-matching", "match.R")
FAOSTAT_MATCH_R = os.path.join(REPO, "pipelines", "faostat-era-matching", "match.R")
WRITE_CROSSWALK_PY = os.path.join(
    REPO, "pipelines", "pre1961-matching", "write_r_crosswalk.py"
)
CROSSCHECK_PY = os.path.join(REPO, "scripts", "crosscheck_matchers.py")
RSCRIPT = shutil.which("Rscript")


def _load_module(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _run_r_script(
    script_body: str,
    tmpdir: str,
    cwd: str | None = None,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    assert RSCRIPT is not None, "Rscript is required for R matcher tests"
    probe = os.path.join(tmpdir, "probe.R")
    with open(probe, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(script_body)
    run_env = os.environ.copy()
    if env:
        run_env.update(env)
    return subprocess.run(
        [RSCRIPT, "--vanilla", probe],
        cwd=cwd or tmpdir,
        env=run_env,
        capture_output=True,
        text=True,
        timeout=60,
    )


def _r_str(value: str) -> str:
    return json.dumps(value)


def _faostat_loader_prelude(match_r_path: str) -> str:
    """R snippet that loads pure helper/constant definitions from faostat match.R
    without running devtools::load_all() or reading external pins."""
    return f"""
suppressMessages({{
  library(dplyr)
  library(readr)
  library(purrr)
  library(tidyr)
}})

.load_faostat_helpers <- function(path) {{
  exprs <- parse(file = path)
  env <- new.env(parent = globalenv())
  allowed_scalars <- c(
    "faostat_era_start", "END_YEAR_EXCLUSIVE", "ALIAS_YEAR_END_INCLUSIVE",
    "aggregate_codes", "manual_prefix", "manual_prefix_replace",
    "manual_span_routes", "manual_territory_routes"
  )
  for (ex in exprs) {{
    if (is.call(ex) && as.character(ex[[1L]]) %in% c("<-", "=")) {{
      lhs <- ex[[2L]]
      rhs <- ex[[3L]]
      if (is.symbol(lhs)) {{
        nm <- as.character(lhs)
        is_fn <- is.call(rhs) && identical(rhs[[1L]], as.symbol("function"))
        if (is_fn || nm %in% allowed_scalars) {{
          eval(ex, envir = env)
        }}
      }}
    }}
  }}
  env$.apply_aliases_expr <- NULL
  for (ex in exprs) {{
    if (is.call(ex) && identical(ex[[1L]], as.symbol("if")) &&
        identical(ex[[2L]], as.symbol("apply_aliases"))) {{
      env$.apply_aliases_expr <- ex
    }}
  }}
  env
}}

fm <- .load_faostat_helpers({_r_str(match_r_path)})
"""


# =============================================================================
# 1. pipelines/lib/orphan_guard.R
# =============================================================================


@unittest.skipIf(RSCRIPT is None, "Rscript not installed")
class TestOrphanGuardR(unittest.TestCase):
    def test_live_codes_excludes_na_and_case_insensitive_dead_and_bom(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = os.path.join(tmp, "polities.csv")
            # UTF-8 BOM + literal "NA" polity_code + mixed-case dead statuses
            content = (
                "\ufeffpolity_code,wiki_status\n"
                "ALP-1800-1900,active\n"
                "NA,active\n"
                ",active\n"
                "RET-1800-1900,Retired\n"
                "SUP-1800-1900, SUPERSEDED \n"
                "LIVE-1900-2025,\n"
            )
            with open(db_path, "wb") as fh:
                fh.write(content.encode("utf-8"))

            res = _run_r_script(
                f"""
                source({_r_str(ORPHAN_GUARD_R)})
                live <- whep_live_polity_codes({_r_str(db_path)})
                cat("HAS_NA=", anyNA(live), "\\n", sep = "")
                cat("LIVE=", paste(sort(live), collapse = ","), "\\n", sep = "")
                """,
                tmp,
            )
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            self.assertIn("HAS_NA=FALSE", res.stdout)
            self.assertIn("LIVE=ALP-1800-1900,LIVE-1900-2025", res.stdout)

    def test_refuses_when_db_exists_but_all_polities_are_dead(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = os.path.join(tmp, "polities.csv")
            with open(db_path, "w", encoding="utf-8", newline="\n") as fh:
                fh.write("polity_code,wiki_status\nOLD-1800-1900,retired\n")

            res = _run_r_script(
                f"""
                source({_r_str(ORPHAN_GUARD_R)})
                refuse_orphan_codes(
                  c("OLD-1800-1900"),
                  what = "test.csv",
                  fix = "fix it",
                  polities_csv = {_r_str(db_path)}
                )
                cat("SHOULD_NOT_REACH\\n")
                """,
                tmp,
            )
            self.assertNotEqual(
                res.returncode,
                0,
                "guard silently skipped when DB existed with 0 live polities:\n"
                + res.stdout
                + res.stderr,
            )
            self.assertNotIn("SHOULD_NOT_REACH", res.stdout)
            self.assertIn("retired/superseded", res.stderr + res.stdout)

    def test_aborts_when_db_exists_without_polity_code_column(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = os.path.join(tmp, "bad_schema.csv")
            with open(db_path, "w", encoding="utf-8", newline="\n") as fh:
                fh.write("code,wiki_status\nALP-1800-1900,active\n")

            res = _run_r_script(
                f"""
                source({_r_str(ORPHAN_GUARD_R)})
                refuse_orphan_codes(
                  c("ALP-1800-1900"),
                  what = "test.csv",
                  fix = "fix it",
                  polities_csv = {_r_str(db_path)}
                )
                cat("SHOULD_NOT_REACH\\n")
                """,
                tmp,
            )
            self.assertNotEqual(
                res.returncode,
                0,
                "guard silently skipped when polity_code column was missing:\n"
                + res.stdout
                + res.stderr,
            )
            self.assertNotIn("SHOULD_NOT_REACH", res.stdout)

    def test_allows_live_codes_and_skips_only_when_db_file_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = os.path.join(tmp, "polities.csv")
            with open(db_path, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(
                    "polity_code,wiki_status\n"
                    "ALP-1800-1900,active\n"
                    "OLD-1800-1900,superseded\n"
                )
            missing_path = os.path.join(tmp, "does_not_exist.csv")

            res_ok = _run_r_script(
                f"""
                source({_r_str(ORPHAN_GUARD_R)})
                refuse_orphan_codes(c("ALP-1800-1900", NA, ""), "ok.csv", "fix", {_r_str(db_path)})
                refuse_orphan_codes(c("ANY-1800-1900"), "missing.csv", "fix", {_r_str(missing_path)})
                cat("OK\\n")
                """,
                tmp,
            )
            self.assertEqual(res_ok.returncode, 0, res_ok.stderr + res_ok.stdout)
            self.assertIn("OK", res_ok.stdout)


# =============================================================================
# 2. pipelines/pre1961-matching/write_r_crosswalk.py
# =============================================================================


class TestWriteRCrosswalk(unittest.TestCase):
    def _run_crosswalk(self, matched_path: str, out_path: str) -> tuple[int, str]:
        mod = _load_module("write_r_crosswalk_test", WRITE_CROSSWALK_PY)
        mod.MATCHED = matched_path
        mod.OUT = out_path
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = mod.main()
        return rc, buf.getvalue()

    def test_missing_whep_polity_code_column_fails_without_clobbering_out(self):
        with tempfile.TemporaryDirectory() as tmp:
            matched = os.path.join(tmp, "matched.csv")
            out = os.path.join(tmp, "r_crosswalk.csv")
            with open(out, "w", encoding="utf-8", newline="\n") as fh:
                fh.write("SENTINEL_PREVIOUS_CONTENT\n")
            with open(matched, "w", encoding="utf-8", newline="\n") as fh:
                fh.write("iso3c,polity_name,country,year,polity_code\n")
                fh.write("FRA,France,France,1900,FRA-1871-1919\n")

            rc, output = self._run_crosswalk(matched, out)
            self.assertEqual(rc, 1, f"expected failure rc=1, got rc={rc}\n{output}")
            self.assertIn("FAIL", output)
            with open(out, encoding="utf-8") as fh:
                self.assertEqual(fh.read(), "SENTINEL_PREVIOUS_CONTENT\n")

    def test_zero_matched_rows_fails_without_clobbering_out(self):
        with tempfile.TemporaryDirectory() as tmp:
            matched = os.path.join(tmp, "matched.csv")
            out = os.path.join(tmp, "r_crosswalk.csv")
            with open(out, "w", encoding="utf-8", newline="\n") as fh:
                fh.write("SENTINEL_PREVIOUS_CONTENT\n")
            with open(matched, "w", encoding="utf-8", newline="\n") as fh:
                fh.write("iso3c,polity_name,country,year,whep_polity_code\n")
                fh.write("FRA,France,France,1900,NA\n")

            rc, output = self._run_crosswalk(matched, out)
            self.assertEqual(rc, 1, f"expected failure rc=1, got rc={rc}\n{output}")
            self.assertIn("FAIL", output)
            with open(out, encoding="utf-8") as fh:
                self.assertEqual(fh.read(), "SENTINEL_PREVIOUS_CONTENT\n")

    def test_malformed_year_returns_rc1_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            matched = os.path.join(tmp, "matched.csv")
            out = os.path.join(tmp, "r_crosswalk.csv")
            with open(matched, "w", encoding="utf-8", newline="\n") as fh:
                fh.write("iso3c,polity_name,country,year,whep_polity_code\n")
                fh.write("FRA,France,France,NA,FRA-1871-1919\n")

            rc, output = self._run_crosswalk(matched, out)
            self.assertEqual(rc, 1, f"expected rc=1 on malformed year, got {rc}\n{output}")
            self.assertIn("FAIL", output)
            self.assertFalse(os.path.exists(out))

    def test_truncated_csv_row_returns_rc1_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            matched = os.path.join(tmp, "matched.csv")
            out = os.path.join(tmp, "r_crosswalk.csv")
            with open(matched, "w", encoding="utf-8", newline="\n") as fh:
                fh.write("iso3c,polity_name,country,year,whep_polity_code\n")
                fh.write("FRA,France,France,1900,FRA-1871-1919\n")
                fh.write("ESP,Spain\n")

            rc, output = self._run_crosswalk(matched, out)
            self.assertEqual(rc, 1, f"expected rc=1 on truncated row, got {rc}\n{output}")
            self.assertIn("FAIL", output)
            self.assertFalse(os.path.exists(out))

    def test_valid_runs_split_on_code_change_and_gap_and_detect_conflicts(self):
        with tempfile.TemporaryDirectory() as tmp:
            matched = os.path.join(tmp, "matched.csv")
            out = os.path.join(tmp, "r_crosswalk.csv")
            with open(matched, "w", encoding="utf-8", newline="\n") as fh:
                w = csv.writer(fh, lineterminator="\n")
                w.writerow(["iso3c", "polity_name", "country", "year", "whep_polity_code"])
                w.writerow(["FRA", "France", "France", "1918", "FRA-1871-1919"])
                w.writerow(["FRA", "France", "France", "1918", "FRA-1871-1919"])
                w.writerow(["FRA", "France", "France", "1919", "FRA-1919-1945"])
                w.writerow(["FRA", "France", "France", "1921", "FRA-1919-1945"])
                w.writerow(["FRA", "France", "France", "1922", "NA"])

            rc, output = self._run_crosswalk(matched, out)
            self.assertEqual(rc, 0, output)
            with open(out, encoding="utf-8", newline="") as fh:
                rows = list(csv.DictReader(fh))
            self.assertEqual(
                rows,
                [
                    {
                        "iso3c": "FRA",
                        "polity_name": "France",
                        "country": "France",
                        "year_start": "1918",
                        "year_end": "1918",
                        "polity_code": "FRA-1871-1919",
                        "rows": "2",
                    },
                    {
                        "iso3c": "FRA",
                        "polity_name": "France",
                        "country": "France",
                        "year_start": "1919",
                        "year_end": "1919",
                        "polity_code": "FRA-1919-1945",
                        "rows": "1",
                    },
                    {
                        "iso3c": "FRA",
                        "polity_name": "France",
                        "country": "France",
                        "year_start": "1921",
                        "year_end": "1921",
                        "polity_code": "FRA-1919-1945",
                        "rows": "1",
                    },
                ],
            )
            # No stray temp files left behind
            leftovers = [f for f in os.listdir(tmp) if f.endswith(".tmp")]
            self.assertEqual(leftovers, [])


# =============================================================================
# 3. scripts/crosscheck_matchers.py
# =============================================================================


class TestCrosscheckMatchers(unittest.TestCase):
    def test_expand_years_rejects_inverted_empty_and_trailing_hyphen(self):
        mod = _load_module("crosscheck_expand_test", CROSSCHECK_PY)
        self.assertEqual(mod.expand_years("1934-1936 1940"), [1934, 1935, 1936, 1940])
        for bad in ("1950-1940", "", "   ", "1950-", "-1950"):
            with self.subTest(spec=bad):
                with self.assertRaises(ValueError):
                    mod.expand_years(bad)

    def test_check_dead_status_ignores_comments_and_accepts_single_quotes(self):
        mod = _load_module("crosscheck_dead_decl_test", CROSSCHECK_PY)
        with tempfile.TemporaryDirectory() as tmp:
            # File A mentions dead statuses ONLY in comments -> must FAIL!
            comment_only = os.path.join(tmp, "comment_only.R")
            with open(comment_only, "w", encoding="utf-8") as fh:
                fh.write('# We used to filter "retired" and "superseded" here\n')
                fh.write("DEAD_STATUS <- c()\n")
            # File B uses single quotes in real code -> must PASS!
            single_quoted = os.path.join(tmp, "single_quoted.py")
            with open(single_quoted, "w", encoding="utf-8") as fh:
                fh.write("DEAD_STATUS = ('retired', 'superseded')\n")

            mod.REPO = tmp
            mod.DEAD_STATUS_DECLARERS = ("comment_only.R", "single_quoted.py")
            problems = mod.check_dead_status_declared()
            self.assertEqual(
                len(problems),
                1,
                f"expected exactly 1 problem (comment_only.R), got: {problems}",
            )
            self.assertIn("comment_only.R", problems[0])

    def test_main_strips_case_insensitive_faostat_handles_empty_aliases_and_no_fd_leaks(self):
        mod = _load_module("crosscheck_main_test", CROSSCHECK_PY)
        with tempfile.TemporaryDirectory() as tmp:
            pol_csv = os.path.join(tmp, "polities.csv")
            alias_csv = os.path.join(tmp, "aliases.csv")
            pub_csv = os.path.join(tmp, "published.csv")
            pre_csv = os.path.join(tmp, "r_crosswalk.csv")
            decl_py = os.path.join(tmp, "decl.py")

            with open(decl_py, "w", encoding="utf-8") as fh:
                fh.write('DEAD_STATUS = ("retired", "superseded")\n')
            with open(pol_csv, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(
                    "polity_code,polity_name,iso3_code,start_year,end_year,polity_type,wiki_status\n"
                    "ALP-1900-2025,Alpina,XAA,1900,2025,national,active\n"
                    "BAD-1900-2025,Badland,XBB,1900,2025,national,Retired\n"
                )
            # Header-only aliases CSV (0 data rows) -> previously crashed with IndexError!
            with open(alias_csv, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(
                    "source_label,source,year_start,year_end,common_name,polity_code,confidence,basis,observed_rows\n"
                )
            with open(pub_csv, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(
                    "area_code,source_label,iso3,year_start,year_end,polity_code\n"
                    "1,Alpina,XAA,1961,2024,ALP-1900-2025\n"
                )
            with open(pre_csv, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(
                    "iso3c,polity_name,country,year_start,year_end,polity_code,rows\n"
                    "XAA,Alpina,Alpina,1950,1960,ALP-1900-2025,10\n"
                )

            mod.REPO = tmp
            mod.POLITIES = pol_csv
            mod.ALIASES = alias_csv
            mod.PUBLISHED = pub_csv
            mod.PRE1961 = pre_csv
            mod.DEAD_STATUS_DECLARERS = ("decl.py",)
            mod.BASELINE_DIFFERENT = frozenset()
            mod.BASELINE_UNRESOLVED = frozenset()
            mod.BASELINE_PRE1961_DIFFERENT = frozenset()
            mod.BASELINE_PRE1961_UNRESOLVED = frozenset()
            mod.FIXTURE = ()
            mod.QUALIFIED_LABEL_YEARS = ()

            buf = io.StringIO()
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always", ResourceWarning)
                with contextlib.redirect_stdout(buf):
                    rc = mod.main()
            self.assertEqual(rc, 0, buf.getvalue())
            res_warnings = [
                w for w in caught
                if issubclass(w.category, ResourceWarning)
                and os.path.abspath(w.filename) == os.path.abspath(CROSSCHECK_PY)
            ]
            self.assertEqual(
                res_warnings,
                [],
                f"unclosed file handles in crosscheck_matchers.py raised ResourceWarning: {[str(w.message) for w in res_warnings]}",
            )

            # Now test case/whitespace ' FAOSTAT ' alias must be stripped to avoid circularity!
            with open(alias_csv, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(
                    "source_label,source,year_start,year_end,common_name,polity_code,confidence,basis,observed_rows\n"
                    "Mysteryland, FAOSTAT ,1961,2024,Alpina,ALP-1900-2025,high,test,10\n"
                )
            with open(pub_csv, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(
                    "area_code,source_label,iso3,year_start,year_end,polity_code\n"
                    "99,Mysteryland,,1961,2024,ALP-1900-2025\n"
                )
            buf2 = io.StringIO()
            with contextlib.redirect_stdout(buf2):
                rc2 = mod.main()
            # Without the circular ' FAOSTAT ' rule, Mysteryland is unresolved -> FAIL (rc=1)
            self.assertEqual(
                rc2,
                1,
                "whitespace/uppercase ' FAOSTAT ' alias was not stripped before crosscheck:\n"
                + buf2.getvalue(),
            )
            self.assertIn("NEW unresolved at area 99", buf2.getvalue())

    def test_dead_polity_in_qualified_label_and_baselined_published_and_inverted_years_fail(self):
        mod = _load_module("crosscheck_guards_test", CROSSCHECK_PY)
        with tempfile.TemporaryDirectory() as tmp:
            pol_csv = os.path.join(tmp, "polities.csv")
            alias_csv = os.path.join(tmp, "aliases.csv")
            pub_csv = os.path.join(tmp, "published.csv")
            pre_csv = os.path.join(tmp, "r_crosswalk.csv")
            decl_py = os.path.join(tmp, "decl.py")

            with open(decl_py, "w", encoding="utf-8") as fh:
                fh.write('DEAD_STATUS = ("retired", "superseded")\n')
            with open(pol_csv, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(
                    "polity_code,polity_name,iso3_code,start_year,end_year,polity_type,wiki_status\n"
                    "ALP-1900-2025,Alpina,XAA,1900,2025,national,active\n"
                    "DEAD-1900-2025,Deadland,XDD,1900,2025,national,retired\n"
                )
            with open(alias_csv, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(
                    "source_label,source,year_start,year_end,common_name,polity_code,confidence,basis,observed_rows\n"
                )
            # Published row targets DEAD-1900-2025 at a BASELINED (area, year) AND has inverted years
            with open(pub_csv, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(
                    "area_code,source_label,iso3,year_start,year_end,polity_code\n"
                    "1,Alpina,XAA,1961,1961,DEAD-1900-2025\n"
                )
            # Empty r_crosswalk.csv (0 rows)
            with open(pre_csv, "w", encoding="utf-8", newline="\n") as fh:
                fh.write("iso3c,polity_name,country,year_start,year_end,polity_code,rows\n")

            mod.REPO = tmp
            mod.POLITIES = pol_csv
            mod.ALIASES = alias_csv
            mod.PUBLISHED = pub_csv
            mod.PRE1961 = pre_csv
            mod.DEAD_STATUS_DECLARERS = ("decl.py",)
            mod.BASELINE_DIFFERENT = frozenset({(1, 1961)})
            mod.BASELINE_UNRESOLVED = frozenset()
            mod.BASELINE_PRE1961_DIFFERENT = frozenset()
            mod.BASELINE_PRE1961_UNRESOLVED = frozenset()
            mod.FIXTURE = ()
            mod.QUALIFIED_LABEL_YEARS = ()

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = mod.main()
            self.assertEqual(
                rc,
                1,
                "baselined dead target + empty r_crosswalk should have failed:\n"
                + buf.getvalue(),
            )
            self.assertIn("DEAD-1900-2025", buf.getvalue())
            self.assertIn("empty", buf.getvalue().lower())

    def test_inverted_year_bounds_and_qualified_label_dead_target_fail(self):
        mod = _load_module("crosscheck_inv_qual_test", CROSSCHECK_PY)
        with tempfile.TemporaryDirectory() as tmp:
            pol_csv = os.path.join(tmp, "polities.csv")
            alias_csv = os.path.join(tmp, "aliases.csv")
            pub_csv = os.path.join(tmp, "published.csv")
            pre_csv = os.path.join(tmp, "r_crosswalk.csv")
            decl_py = os.path.join(tmp, "decl.py")

            with open(decl_py, "w", encoding="utf-8") as fh:
                fh.write('DEAD_STATUS = ("retired", "superseded")\n')
            with open(pol_csv, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(
                    "polity_code,polity_name,iso3_code,start_year,end_year,polity_type,wiki_status\n"
                    "ALP-1900-2025,Alpina,XAA,1900,2025,national,active\n"
                    "DEAD-1900-2025,Deadland,XDD,1900,2025,national,superseded\n"
                )
            with open(alias_csv, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(
                    "source_label,source,year_start,year_end,common_name,polity_code,confidence,basis,observed_rows\n"
                    "alpina (excl north),whep-normalize,1920,1925,Alpina,ALP-1900-2025,high,test,5\n"
                )
            # Inverted year_start > year_end in published map
            with open(pub_csv, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(
                    "area_code,source_label,iso3,year_start,year_end,polity_code\n"
                    "1,Alpina,XAA,2020,1961,ALP-1900-2025\n"
                )
            # Inverted year_start > year_end in pre1961 crosswalk
            with open(pre_csv, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(
                    "iso3c,polity_name,country,year_start,year_end,polity_code,rows\n"
                    "XAA,Alpina,Alpina,1960,1950,ALP-1900-2025,10\n"
                )

            mod.REPO = tmp
            mod.POLITIES = pol_csv
            mod.ALIASES = alias_csv
            mod.PUBLISHED = pub_csv
            mod.PRE1961 = pre_csv
            mod.DEAD_STATUS_DECLARERS = ("decl.py",)
            mod.BASELINE_DIFFERENT = frozenset()
            mod.BASELINE_UNRESOLVED = frozenset()
            mod.BASELINE_PRE1961_DIFFERENT = frozenset()
            mod.BASELINE_PRE1961_UNRESOLVED = frozenset()
            mod.FIXTURE = ()
            mod.QUALIFIED_LABEL_YEARS = (
                ("alpina (excl north)", "ALP-1900-2025", "1920"),
            )

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = mod.main()
            self.assertEqual(
                rc,
                1,
                "inverted year_start > year_end in published & r_crosswalk should fail:\n"
                + buf.getvalue(),
            )
            out = buf.getvalue()
            self.assertIn("year_start", out)
            self.assertIn("2020", out)
            self.assertIn("1960", out)


# =============================================================================
# 4. pipelines/pre1961-matching/match.R
# =============================================================================


@unittest.skipIf(RSCRIPT is None, "Rscript not installed")
class TestPre1961MatchR(unittest.TestCase):
    def _setup_mini_repo(self, tmp: str, polities_rows: list[list[str]], input_rows: list[list[str]]) -> None:
        os.makedirs(os.path.join(tmp, "data", "external"), exist_ok=True)
        os.makedirs(os.path.join(tmp, "data", "final"), exist_ok=True)
        os.makedirs(os.path.join(tmp, "pipelines", "lib"), exist_ok=True)
        shutil.copy(ORPHAN_GUARD_R, os.path.join(tmp, "pipelines", "lib", "orphan_guard.R"))
        with open(
            os.path.join(tmp, "data", "final", "polities_database.csv"),
            "w",
            encoding="utf-8",
            newline="\n",
        ) as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow([
                "polity_code", "polity_name", "iso3_code",
                "start_year", "end_year", "polity_type", "wiki_status",
            ])
            w.writerows(polities_rows)
        with open(
            os.path.join(tmp, "data", "external", "before_1961.csv"),
            "w",
            encoding="utf-8",
            newline="\n",
        ) as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow([
                "iso3c", "country", "polity_name", "year",
                "item", "value", "unit", "Source",
            ])
            w.writerows(input_rows)

    def _run_pre1961_pipeline(
        self, tmp: str, env: dict[str, str] | None = None
    ) -> subprocess.CompletedProcess[str]:
        assert RSCRIPT is not None
        run_env = os.environ.copy()
        if env:
            run_env.update(env)
        return subprocess.run(
            [RSCRIPT, "--vanilla", PRE1961_MATCH_R],
            cwd=tmp,
            env=run_env,
            capture_output=True,
            text=True,
            timeout=60,
        )

    def test_na_polity_type_and_malformed_years_and_dead_count_and_fao1952_stoplist(self):
        with tempfile.TemporaryDirectory() as tmp:
            polities = [
                # Transition year 1950 with a third row whose polity_type is NA
                ["ALP-1900-1950", "Alpina", "XAA", "1900", "1950", "national", "active"],
                ["ALP-1950-2025", "Alpina", "XAA", "1950", "2025", "national", "active"],
                ["ALX-1900-2025", "Alpina Extra", "XAA", "1900", "2025", "", "active"],
                # Two national polities sharing ISO -> triggers name-preferred status
                ["NGA-1900-2025", "Nigeria", "NGA", "1900", "2025", "national", "active"],
                ["NUP-1900-2025", "Nupe Kingdom", "NGA", "1900", "2025", "national", "active"],
                # Dead row (must be counted as excluded, NOT 0 excluded!)
                ["ALP-1800-2025", "Alpina Old", "XAA", "1800", "2025", "national", "retired"],
                # Malformed non-numeric year row (must be skipped cleanly, not NA ghost row!)
                ["BAD-XXXX-YYYY", "Badland", "XAA", "bad", "year", "national", "active"],
                # Korea for blank-iso3c name_override fallback
                ["KOR-1948-2025", "Korea", "KOR", "1948", "2025", "national", "active"],
                # UTF-8 Turkey row for LC_ALL=C locale test
                ["TUR-1920-2025", "Türkiye", "TUR", "1920", "2025", "national", "active"],
            ]
            inputs = [
                # Transition year 1950 with NA polity_type sibling in pool -> crashed drop_expired_periods!
                ["XAA", "Alpina", "Alpina", "1950", "Wheat", "100", "t", "mitchell"],
                # Single national + NA polity_type sibling -> previously created NA ghost row in nat!
                ["XAA", "Alpina", "Alpina", "1930", "Wheat", "90", "t", "mitchell"],
                # fao1952 aggregate row carrying an ISO3 -> must NOT match ALP!
                ["XAA", "Western", "Western", "1952", "Wheat", "999", "t", "fao1952"],
                # Non-fao1952 row with NA Source and country "Western" -> must NOT drop/NA is_fao_aggregate!
                ["XAA", "Western", "Western", "1952", "Wheat", "10", "t", ""],
                # Name-preferred match (two national NGA candidates) -> must count in n_match!
                ["NGA", "Nigeria", "Nigeria", "1950", "Wheat", "50", "t", "mitchell"],
                # Blank iso3c "" (not NA) with country "Korea" -> must fall back to name_override!
                ["", "Korea", "", "1955", "Rice", "40", "t", "mitchell"],
                # Unmatched row with NA year -> previously crashed sprintf("%d-%d", Inf, -Inf)!
                ["ZZZ", "Nowhere", "Nowhere", "", "Wheat", "5", "t", "mitchell"],
                # UTF-8 name under C locale
                ["TUR", "Türkiye", "Türkiye", "1950", "Wheat", "70", "t", "mitchell"],
            ]
            self._setup_mini_repo(tmp, polities, inputs)

            res = self._run_pre1961_pipeline(tmp, env={"LC_ALL": "C", "LANG": "C"})
            self.assertEqual(res.returncode, 0, res.stderr + "\n" + res.stdout)

            # Dead row count must report 1 excluded (not 0!)
            self.assertIn("1 excluded as retired/superseded", res.stdout)

            matched_path = os.path.join(tmp, "data", "compiled", "pre1961", "matched.csv")
            with open(matched_path, encoding="utf-8", newline="") as fh:
                rows = list(csv.DictReader(fh))
            self.assertEqual(len(rows), len(inputs))

            # Row 0: transition year 1950 -> successor ALP-1950-2025
            self.assertEqual(rows[0]["whep_polity_code"], "ALP-1950-2025")
            # Row 1: 1930 -> ALP-1900-1950 (not broken by NA polity_type ghost row)
            self.assertEqual(rows[1]["whep_polity_code"], "ALP-1900-1950")
            # Row 2: fao1952 "Western" -> MUST NOT BE MATCHED!
            self.assertEqual(rows[2]["is_fao_aggregate"], "TRUE")
            self.assertEqual(rows[2]["whep_polity_code"], "NA")
            self.assertEqual(rows[2]["match_status"], "none")
            # Row 3: NA Source with country "Western" -> is_fao_aggregate must be FALSE, not NA
            self.assertEqual(rows[3]["is_fao_aggregate"], "FALSE")
            # Row 4: Nigeria -> NGA-1900-2025 via name-preferred
            self.assertEqual(rows[4]["whep_polity_code"], "NGA-1900-2025")
            self.assertEqual(rows[4]["match_status"], "name-preferred")
            # Row 5: blank iso3c "" -> Korea via name_override
            self.assertEqual(rows[5]["whep_polity_code"], "KOR-1948-2025")
            # Row 7: UTF-8 Türkiye -> TUR-1920-2025
            self.assertEqual(rows[7]["whep_polity_code"], "TUR-1920-2025")

            # n_match must include name-preferred matches (5 matched: rows 0, 1, 4, 5, 7)
            actual_matched = sum(1 for r in rows if r["whep_polity_code"] != "NA")
            self.assertEqual(actual_matched, 5)
            self.assertIn(f"[match] {actual_matched}/{len(inputs)} matched", res.stdout)

            # Report exists and matches the exact matched count
            report_path = os.path.join(tmp, "data", "compiled", "pre1961", "report.md")
            with open(report_path, encoding="utf-8") as fh:
                report = fh.read()
            self.assertIn(f"**Matched total:** {actual_matched} / {len(inputs)}", report)

            # No leftover .tmp files
            out_dir = os.path.join(tmp, "data", "compiled", "pre1961")
            leftovers = [f for f in os.listdir(out_dir) if f.endswith(".tmp")]
            self.assertEqual(leftovers, [])

    def test_zero_row_input_does_not_crash(self):
        with tempfile.TemporaryDirectory() as tmp:
            polities = [
                ["ALP-1900-2025", "Alpina", "XAA", "1900", "2025", "national", "active"],
            ]
            self._setup_mini_repo(tmp, polities, [])
            res = self._run_pre1961_pipeline(tmp)
            self.assertEqual(res.returncode, 0, res.stderr + "\n" + res.stdout)


# =============================================================================
# 5. pipelines/faostat-era-matching/match.R
# =============================================================================


@unittest.skipIf(RSCRIPT is None, "Rscript not installed")
class TestFaostatMatchR(unittest.TestCase):
    def test_match_span_drops_expired_period_even_with_third_spanning_polity(self):
        with tempfile.TemporaryDirectory() as tmp:
            res = _run_r_script(
                _faostat_loader_prelude(FAOSTAT_MATCH_R)
                + """
                # Mirrors real ISR 1979 / MAR 1979: predecessor ends 1979, successor
                # starts 1979, and a reporting-area polity spans across 1979.
                fam <- tibble::tribble(
                  ~polity_code,       ~polity_name, ~start_year, ~end_year, ~polity_type,
                  "ISR-1948-1967",    "Israel",     1948L,       1967L,     "national",
                  "ISR-1967-1979",    "Israel",     1967L,       1979L,     "national",
                  "ISR-1979-2025",    "Israel",     1979L,       2025L,     "national",
                  "ISR-RA-1967-2025", "Israel RA",  1967L,       2025L,     "national"
                )
                out <- fm$.match_span(fam, 1961L, 2024L)
                row_1979 <- out[out$year_start <= 1979L & out$year_end >= 1979L, ]
                cat("TARGET_1979=", paste(row_1979$target_polity_code, collapse = ","), "\\n", sep = "")
                cat("SPAN_67_79=", out$year_end[out$target_polity_code == "ISR-1967-1979"], "\\n", sep = "")

                # Shorter period ending inside a spanning blanket period (no starter at 1975)
                fam2 <- tibble::tribble(
                  ~polity_code,    ~polity_name, ~start_year, ~end_year, ~polity_type,
                  "AAA-1960-1975", "Short",      1960L,       1975L,     "national",
                  "AAA-1900-2025", "Blanket",    1900L,       2025L,     "national"
                )
                out2 <- fm$.match_span(fam2, 1961L, 1980L)
                row_1975 <- out2[out2$year_start <= 1975L & out2$year_end >= 1975L, ]
                cat("TARGET_1975=", paste(row_1975$target_polity_code, collapse = ","), "\\n", sep = "")

                # Dissolved single period with NO active successor keeps final boundary year (Sudan 2011)
                fam3 <- tibble::tribble(
                  ~polity_code,    ~polity_name, ~start_year, ~end_year, ~polity_type,
                  "SUD-1956-2011", "Sudan",      1956L,       2011L,     "national"
                )
                out3 <- fm$.match_span(fam3, 1961L, 2011L)
                cat("SUD_END=", out3$year_end[1L], "\\n", sep = "")
                """,
                tmp,
            )
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            self.assertIn("TARGET_1979=ISR-1979-2025", res.stdout)
            self.assertIn("SPAN_67_79=1978", res.stdout)
            self.assertIn("TARGET_1975=AAA-1900-2025", res.stdout)
            self.assertIn("SUD_END=2011", res.stdout)

    def test_match_span_inverted_span_and_all_ambiguous_and_empty_year_ranges(self):
        with tempfile.TemporaryDirectory() as tmp:
            res = _run_r_script(
                _faostat_loader_prelude(FAOSTAT_MATCH_R)
                + """
                fam <- tibble::tribble(
                  ~polity_code,    ~polity_name, ~start_year, ~end_year, ~polity_type,
                  "AAA-1900-2025", "A",          1900L,       2025L,     "national",
                  "BBB-1900-2025", "B",          1900L,       2025L,     "national"
                )
                # Inverted span (e.g. area observed only before 1961 -> span0=1961 > span1=1960)
                empty_out <- fm$.match_span(fam, 1961L, 1960L)
                cat("EMPTY_ROWS=", nrow(empty_out), "\\n", sep = "")

                # All segments ambiguous -> zero warnings and integer year columns preserved
                warns <- character()
                amb_out <- withCallingHandlers(
                  fm$.match_span(fam, 1961L, 1962L),
                  warning = function(w) {
                    warns <<- c(warns, conditionMessage(w))
                    invokeRestart("muffleWarning")
                  }
                )
                cat("AMB_WARNS=", length(warns), "\\n", sep = "")
                cat("AMB_INT=", is.integer(amb_out$year_start), "\\n", sep = "")

                # Empty input to .format_year_ranges must not crash
                cat("FMT_EMPTY=[", fm$.format_year_ranges(integer(0)), "]\\n", sep = "")
                """,
                tmp,
            )
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            self.assertIn("EMPTY_ROWS=0", res.stdout)
            self.assertIn("AMB_WARNS=0", res.stdout)
            self.assertIn("AMB_INT=TRUE", res.stdout)
            self.assertIn("FMT_EMPTY=[]", res.stdout)

    def test_apply_span_and_territory_routes_guards_and_ordering(self):
        with tempfile.TemporaryDirectory() as tmp:
            res = _run_r_script(
                _faostat_loader_prelude(FAOSTAT_MATCH_R)
                + """
                polities <- tibble::tribble(
                  ~polity_code,    ~polity_name, ~start_year, ~end_year, ~polity_type,
                  "AAA-1950-2025", "Alpha",      1950L,       2025L,     "national",
                  "AA1-1965-1971", "Alpha Pt1",  1965L,       1971L,     "national",
                  "AA2-1980-1986", "Alpha Pt2",  1980L,       1986L,     "national",
                  "BBB-1950-2025", "Beta",       1950L,       2025L,     "national"
                )
                matches <- tibble::tribble(
                  ~area_code, ~area_name, ~iso3, ~year_start, ~year_end, ~target_polity_code, ~common_name, ~match_route, ~match_status, ~note,
                  1L,         "Alpha",    "AAA", 1961L,       2024L,     "AAA-1950-2025",     "Alpha",      "iso-equal",  "matched",     NA_character_,
                  2L,         "Beta",     "BBB", 1961L,       2024L,     "BBB-1950-2025",     "Beta",       "iso-equal",  "matched",     NA_character_,
                  3L,         "Unm",      NA,    NA_integer_, NA_integer_, NA_character_,     NA_character_, "no-family", "unmatched",   "missing"
                )

                # 1. Two territory routes on Area 1 + NA-year row in matches:
                # must neither create NA ghost rows nor scramble Area 1 past Area 2!
                routes <- tibble::tribble(
                  ~area_code, ~year_start, ~year_end, ~target_polity_code, ~route_basis,
                  1L,         1965L,       1970L,     "AA1-1965-1971",     "part 1",
                  1L,         1980L,       1985L,     "AA2-1980-1986",     "part 2"
                )
                out <- fm$.apply_territory_routes(matches, routes, polities)
                cat("NA_AREA_ROWS=", sum(is.na(out$area_code)), "\\n", sep = "")
                cat("AREA_ORDER=", paste(out$area_code, collapse = ","), "\\n", sep = "")

                # 2. Territory route spanning an internal gap must abort!
                gap_matches <- tibble::tribble(
                  ~area_code, ~area_name, ~iso3, ~year_start, ~year_end, ~target_polity_code, ~common_name, ~match_route, ~match_status, ~note,
                  1L,         "Alpha",    "AAA", 1961L,       1965L,     "AAA-1950-2025",     "Alpha",      "iso-equal",  "matched",     NA_character_,
                  1L,         "Alpha",    "AAA", 1970L,       1980L,     "AAA-1950-2025",     "Alpha",      "iso-equal",  "matched",     NA_character_
                )
                gap_route <- tibble::tribble(
                  ~area_code, ~year_start, ~year_end, ~target_polity_code, ~route_basis,
                  1L,         1964L,       1972L,     "AAA-1950-2025",     "bad gap"
                )
                gap_err <- tryCatch({ fm$.apply_territory_routes(gap_matches, gap_route, polities); "NO_ERR" },
                                    error = function(e) "ERR")
                cat("GAP_ERR=", gap_err, "\\n", sep = "")

                # 3. Inverted territory route (year_start > year_end) must abort!
                inv_route <- tibble::tribble(
                  ~area_code, ~year_start, ~year_end, ~target_polity_code, ~route_basis,
                  1L,         1970L,       1965L,     "AAA-1950-2025",     "inverted"
                )
                inv_err <- tryCatch({ fm$.apply_territory_routes(matches, inv_route, polities); "NO_ERR" },
                                    error = function(e) "ERR")
                cat("INV_ERR=", inv_err, "\\n", sep = "")

                # 4. .apply_span_routes must reject dead/unknown target AND not inject NA ghost rows!
                amb_matches <- tibble::tribble(
                  ~area_code, ~area_name, ~iso3, ~year_start, ~year_end, ~target_polity_code, ~common_name, ~match_route, ~match_status, ~note,
                  1L,         "Alpha",    "AAA", 1961L,       1962L,     "AAA-1950-2025",     "Alpha",      "iso-equal",  "ambiguous",   "amb",
                  3L,         "Unm",      NA,    NA_integer_, NA_integer_, NA_character_,     NA_character_, "no-family", "unmatched",   "missing"
                )
                bad_span_route <- tibble::tribble(
                  ~area_code, ~year_start, ~year_end, ~target_polity_code, ~route_basis,
                  1L,         1961L,       1962L,     "DEAD-1900-2025",    "dead"
                )
                span_dead_err <- tryCatch({ fm$.apply_span_routes(amb_matches, bad_span_route, polities); "NO_ERR" },
                                          error = function(e) "ERR")
                cat("SPAN_DEAD_ERR=", span_dead_err, "\\n", sep = "")

                ok_span_route <- tibble::tribble(
                  ~area_code, ~year_start, ~year_end, ~target_polity_code, ~route_basis,
                  1L,         1961L,       1962L,     "AAA-1950-2025",     "ok"
                )
                span_ok <- fm$.apply_span_routes(amb_matches, ok_span_route, polities)
                cat("SPAN_NA_ROWS=", sum(is.na(span_ok$area_code)), "\\n", sep = "")
                """,
                tmp,
            )
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            self.assertIn("NA_AREA_ROWS=0", res.stdout)
            self.assertIn("AREA_ORDER=1,1,1,1,1,2,3", res.stdout)
            self.assertIn("GAP_ERR=ERR", res.stdout)
            self.assertIn("INV_ERR=ERR", res.stdout)
            self.assertIn("SPAN_DEAD_ERR=ERR", res.stdout)
            self.assertIn("SPAN_NA_ROWS=0", res.stdout)

    def test_applied_aliases_merge_preserves_basis_mentioning_faostat_and_replaces_quoted_faostat(self):
        with tempfile.TemporaryDirectory() as tmp:
            applied = os.path.join(tmp, "applied_aliases.csv")
            with open(applied, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(
                    "source_label,source,year_start,year_end,common_name,polity_code,confidence,basis,observed_rows\n"
                    'NonFao,iia,1920,1930,Alpina,ALP-1900-2025,high,"see ,faostat, comparison",5\n'
                    '"Korea, Republic of","faostat",1961,2024,Korea,KOR-1948-2025,high,"old quoted",10\n'
                    'KeepRaw,mitchell,1900,1910,Beta,BET-1900-2025,high,raw unquoted basis,3\n'
                )

            res = _run_r_script(
                _faostat_loader_prelude(FAOSTAT_MATCH_R)
                + f"""
                fm$apply_aliases <- TRUE
                fm$applied_path <- {_r_str(applied)}
                fm$args <- character(0)
                fm$aliases <- tibble::tribble(
                  ~source_label,       ~source,   ~year_start, ~year_end, ~common_name, ~polity_code,    ~confidence, ~basis,        ~observed_rows, ~area_code, ~iso3, ~match_route, ~match_status, ~note,
                  "Korea, Republic of", "faostat", 1961L,       2024L,     "Korea",      "KOR-1948-2025", "high",      "fresh basis", 10L,            117L,       "KOR", "iso-equal",  "matched",     NA_character_
                )
                eval(fm$.apply_aliases_expr, envir = fm)
                """,
                tmp,
            )
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            with open(applied, encoding="utf-8", newline="") as fh:
                rows = list(csv.DictReader(fh))
            labels_sources = [(r["source_label"], r["source"]) for r in rows]
            # NonFao (whose basis mentions ',faostat,') MUST be preserved!
            self.assertIn(("NonFao", "iia"), labels_sources)
            # KeepRaw MUST be preserved!
            self.assertIn(("KeepRaw", "mitchell"), labels_sources)
            # Quoted "faostat" row MUST be replaced, NOT duplicated!
            fao_rows = [r for r in rows if r["source"] == "faostat"]
            self.assertEqual(
                len(fao_rows),
                1,
                f"quoted faostat row was duplicated or lost: {fao_rows}",
            )
            self.assertEqual(fao_rows[0]["basis"], "fresh basis")
            # No stray temp files left behind
            leftovers = [f for f in os.listdir(tmp) if f.endswith(".tmp")]
            self.assertEqual(leftovers, [])

    def test_applied_aliases_merge_detects_na_target_change_and_no_blank_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            applied = os.path.join(tmp, "applied_aliases.csv")
            # Existing faostat row has blank (NA) polity_code + trailing blank line
            with open(applied, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(
                    "source_label,source,year_start,year_end,common_name,polity_code,confidence,basis,observed_rows\n"
                    "Alpina,faostat,1961,2024,Alpina,,high,corrupt blank target,10\n"
                    "\n"
                )

            # Without --accept-diff, changing NA -> ALP-1900-2025 MUST refuse!
            res = _run_r_script(
                _faostat_loader_prelude(FAOSTAT_MATCH_R)
                + f"""
                fm$apply_aliases <- TRUE
                fm$applied_path <- {_r_str(applied)}
                fm$args <- character(0)
                fm$aliases <- tibble::tribble(
                  ~source_label, ~source,   ~year_start, ~year_end, ~common_name, ~polity_code,    ~confidence, ~basis, ~observed_rows, ~area_code, ~iso3, ~match_route, ~match_status, ~note,
                  "Alpina",      "faostat", 1961L,       2024L,     "Alpina",     "ALP-1900-2025", "high",      "new",  10L,            1L,         "XAA", "iso-equal",  "matched",     NA_character_
                )
                err <- tryCatch({{ eval(fm$.apply_aliases_expr, envir = fm); "NO_ERR" }},
                                error = function(e) paste0("REFUSED:", conditionMessage(e)))
                cat(err, "\\n", sep = "")
                """,
                tmp,
            )
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            self.assertIn("REFUSED:", res.stdout)

            # With --accept-diff, must succeed cleanly with NO blank lines injected!
            res2 = _run_r_script(
                _faostat_loader_prelude(FAOSTAT_MATCH_R)
                + f"""
                fm$apply_aliases <- TRUE
                fm$applied_path <- {_r_str(applied)}
                fm$args <- c("--accept-diff")
                fm$aliases <- tibble::tribble(
                  ~source_label, ~source,   ~year_start, ~year_end, ~common_name, ~polity_code,    ~confidence, ~basis, ~observed_rows, ~area_code, ~iso3, ~match_route, ~match_status, ~note,
                  "Alpina",      "faostat", 1961L,       2024L,     "Alpina",     "ALP-1900-2025", "high",      "new",  10L,            1L,         "XAA", "iso-equal",  "matched",     NA_character_
                )
                eval(fm$.apply_aliases_expr, envir = fm)
                """,
                tmp,
            )
            self.assertEqual(res2.returncode, 0, res2.stderr + res2.stdout)
            with open(applied, encoding="utf-8") as fh:
                lines = fh.read().splitlines()
            self.assertEqual(len(lines), 2, f"unexpected blank lines in output: {lines}")

    def test_match_registry_degenerate_and_out_of_range_and_carry_basis_blank(self):
        with tempfile.TemporaryDirectory() as tmp:
            prior_csv = os.path.join(tmp, "prior_aliases.csv")
            with open(prior_csv, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(
                    "source_label,source,year_start,year_end,common_name,polity_code,confidence,basis,observed_rows,area_code,iso3,match_route,match_status\n"
                    'Alpina,faostat,1961,2024,Alpina,ALP-1900-2025,high,"   ",10,1,XAA,iso-equal,matched\n'
                    'Beta,faostat,1961,2024,Beta,BET-1900-2025,high,"hand curated note",10,2,XBB,iso-equal,matched\n'
                )

            res = _run_r_script(
                _faostat_loader_prelude(FAOSTAT_MATCH_R)
                + f"""
                # 1. .match_registry with degenerate [1950, 1950) row must not warn!
                row <- list(area_code = 1L, area_name = "Test", iso3 = "XTT", has_data = FALSE)
                fam_deg <- tibble::tribble(
                  ~polity_code,    ~polity_name, ~start_year, ~end_year, ~polity_type,
                  "TTT-1950-1950", "Degenerate", 1950L,       1950L,     "national",
                  "TTT-1900-2025", "Live",       1900L,       2025L,     "national"
                )
                warns <- character()
                reg_out <- withCallingHandlers(
                  fm$.match_registry(row, fam_deg, "iso-equal"),
                  warning = function(w) {{
                    warns <<- c(warns, conditionMessage(w))
                    invokeRestart("muffleWarning")
                  }}
                )
                cat("REG_WARNS=", length(warns), "\\n", sep = "")
                cat("REG_CODE=", paste(reg_out$target_polity_code, collapse = ","), "\\n", sep = "")

                # 2. .match_registry with family wholly before 1850 must not silently vanish!
                fam_old <- tibble::tribble(
                  ~polity_code,    ~polity_name, ~start_year, ~end_year, ~polity_type,
                  "OLD-1700-1820", "Ancient",    1700L,       1820L,     "national"
                )
                old_out <- fm$.match_registry(row, fam_old, "iso-equal")
                cat("OLD_ROWS=", nrow(old_out), "\\n", sep = "")
                cat("OLD_STATUS=", if (nrow(old_out) > 0L) old_out$match_status[1L] else "NONE", "\\n", sep = "")

                # 3. .carry_basis must NOT overwrite fresh basis with whitespace-only prior_basis,
                #    while preserving genuine hand-curated prior_basis!
                fresh <- tibble::tribble(
                  ~area_code, ~year_start, ~year_end, ~polity_code,    ~basis,
                  1L,         1961L,       2024L,     "ALP-1900-2025", "generated basis 1",
                  2L,         1961L,       2024L,     "BET-1900-2025", "generated basis 2"
                )
                carried <- fm$.carry_basis(fresh, {_r_str(prior_csv)})
                cat("BASIS1=", carried$basis[carried$area_code == 1L], "\\n", sep = "")
                cat("BASIS2=", carried$basis[carried$area_code == 2L], "\\n", sep = "")
                """,
                tmp,
            )
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            self.assertIn("REG_WARNS=0", res.stdout)
            self.assertIn("REG_CODE=TTT-1900-2025", res.stdout)
            self.assertIn("OLD_ROWS=1", res.stdout)
            self.assertIn("OLD_STATUS=registry_unmapped", res.stdout)
            self.assertIn("BASIS1=generated basis 1", res.stdout)
            self.assertIn("BASIS2=hand curated note", res.stdout)

    def test_match_area_pre1961_only_span_does_not_crash(self):
        with tempfile.TemporaryDirectory() as tmp:
            res = _run_r_script(
                _faostat_loader_prelude(FAOSTAT_MATCH_R)
                + """
                fm$polities <- tibble::tribble(
                  ~polity_code,    ~polity_name, ~iso3_code, ~start_year, ~end_year, ~polity_type, ~wiki_status,
                  "ALP-1900-2025", "Alpina",     "XAA",      1900L,       2025L,     "national",   "active"
                )
                fm$polity_prefix <- sub("-.*", "", fm$polities$polity_code)
                row <- list(
                  area_code = 1L, area_name = "Alpina", iso3 = "XAA",
                  year_first = 1950L, year_last = 1960L, has_data = TRUE
                )
                out <- fm$match_area(row)
                cat("PRE61_ROWS=", nrow(out), "\\n", sep = "")
                cat("PRE61_STATUS=", out$match_status[1L], "\\n", sep = "")
                """,
                tmp,
            )
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            self.assertIn("PRE61_ROWS=1", res.stdout)
            self.assertIn("PRE61_STATUS=unmatched", res.stdout)


if __name__ == "__main__":
    unittest.main()
