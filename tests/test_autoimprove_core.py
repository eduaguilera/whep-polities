#!/usr/bin/env python3
"""Offline unit tests for pipelines/polity-autoimprove core modules:
matchlib.py, extdata.py, atomic.py, and protocol.py.
"""
from __future__ import annotations

import csv
import errno
import io
import contextlib
import math
import os
import stat
import sys
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

REPO = Path(__file__).resolve().parent.parent
AUTOIMPROVE = REPO / "pipelines" / "polity-autoimprove"
if str(AUTOIMPROVE) not in sys.path:
    sys.path.insert(0, str(AUTOIMPROVE))

import atomic
import extdata
import matchlib
import protocol


def _write_text(path: Path, text: str, encoding: str = "utf-8") -> Path:
    path.write_text(text, encoding=encoding)
    return path


class TestAtomicWriteCsv(unittest.TestCase):
    def test_writes_csv_and_fsyncs_before_replace(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "state.csv"
            events: list[str] = []
            real_fsync = os.fsync
            real_replace = os.replace

            def spy_fsync(fd):
                events.append("fsync")
                return real_fsync(fd)

            def spy_replace(src, dst):
                events.append("replace")
                return real_replace(src, dst)

            with mock.patch("os.fsync", side_effect=spy_fsync), mock.patch(
                "os.replace", side_effect=spy_replace
            ):
                atomic.write_csv_atomic(
                    str(target),
                    ["polity_code", "status"],
                    [{"polity_code": "ALP-1800-1850", "status": "ok"}],
                )

            self.assertIn("fsync", events)
            self.assertIn("replace", events)
            self.assertLess(events.index("fsync"), events.index("replace"))
            with open(target, newline="", encoding="utf-8") as fh:
                rows = list(csv.DictReader(fh))
            self.assertEqual(rows, [{"polity_code": "ALP-1800-1850", "status": "ok"}])
            self.assertEqual([p.name for p in Path(tmpdir).iterdir()], ["state.csv"])

    def test_preserves_existing_file_permissions(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "applied_aliases.csv"
            target.write_text("a,b\n1,2\n", encoding="utf-8")
            os.chmod(target, 0o644)
            before_mode = stat.S_IMODE(os.stat(target).st_mode)

            atomic.write_csv_atomic(str(target), ["a", "b"], [{"a": "3", "b": "4"}])

            after_mode = stat.S_IMODE(os.stat(target).st_mode)
            self.assertEqual(after_mode, before_mode)

    def test_symlink_dotdot_resolves_real_target_dir(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            real_parent = root / "real_parent"
            real_sub = real_parent / "sub"
            real_sub.mkdir(parents=True)
            other_dir = root / "other"
            other_dir.mkdir()
            link_sub = other_dir / "link_sub"
            os.symlink(real_sub, link_sub)

            # POSIX resolves `other/link_sub/../state.csv` to `real_parent/state.csv`,
            # NOT `other/state.csv`.
            target = os.path.join(str(link_sub), "..", "state.csv")
            seen_dirs: list[str] = []
            real_mkstemp = tempfile.mkstemp

            def spy_mkstemp(*args, **kwargs):
                seen_dirs.append(kwargs.get("dir"))
                return real_mkstemp(*args, **kwargs)

            with mock.patch("tempfile.mkstemp", side_effect=spy_mkstemp):
                atomic.write_csv_atomic(target, ["k"], [{"k": "v"}])

            self.assertEqual(os.path.realpath(seen_dirs[0]), os.path.realpath(real_parent))
            self.assertTrue((real_parent / "state.csv").exists())
            self.assertFalse((other_dir / "state.csv").exists())

    def test_exdev_cleans_up_temp_and_preserves_original(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "source_conventions.csv"
            target.write_text("k,v\norig,1\n", encoding="utf-8")

            with mock.patch(
                "os.replace",
                side_effect=OSError(errno.EXDEV, "Invalid cross-device link"),
            ):
                with self.assertRaises(OSError) as ctx:
                    atomic.write_csv_atomic(str(target), ["k", "v"], [{"k": "new", "v": "2"}])

            self.assertEqual(ctx.exception.errno, errno.EXDEV)
            self.assertEqual(target.read_text(encoding="utf-8"), "k,v\norig,1\n")
            self.assertEqual([p.name for p in Path(tmpdir).iterdir()], ["source_conventions.csv"])

    def test_generator_error_and_dictwriter_error_preserve_original_and_no_tmp_leak(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "state.csv"
            target.write_text("a,b\n1,2\n", encoding="utf-8")

            def broken_rows():
                yield {"a": "3", "b": "4"}
                raise RuntimeError("mid-stream boom")

            with self.assertRaises(RuntimeError):
                atomic.write_csv_atomic(str(target), ["a", "b"], broken_rows())
            self.assertEqual(target.read_text(encoding="utf-8"), "a,b\n1,2\n")
            self.assertEqual([p.name for p in Path(tmpdir).iterdir()], ["state.csv"])

            with self.assertRaises(ValueError):
                atomic.write_csv_atomic(str(target), ["a"], [{"a": "3", "extra": "4"}])
            self.assertEqual(target.read_text(encoding="utf-8"), "a,b\n1,2\n")
            self.assertEqual([p.name for p in Path(tmpdir).iterdir()], ["state.csv"])

    def test_rejects_empty_path_or_invalid_fieldnames(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "state.csv"
            target.write_text("a,b\n1,2\n", encoding="utf-8")

            with self.assertRaises(ValueError):
                atomic.write_csv_atomic("", ["a"], [{"a": "1"}])
            for bad_fields in ([], ["a", "a"], ["a", None], ["a", ""]):
                with self.assertRaises(ValueError, msg=f"accepted fieldnames={bad_fields!r}"):
                    atomic.write_csv_atomic(str(target), bad_fields, [])

            self.assertEqual(target.read_text(encoding="utf-8"), "a,b\n1,2\n")
            self.assertEqual([p.name for p in Path(tmpdir).iterdir()], ["state.csv"])

    def test_fd_closed_if_fdopen_fails_and_unlink_error_does_not_mask(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "state.csv"
            closed_fds: list[int] = []
            real_close = os.close

            def spy_close(fd):
                closed_fds.append(fd)
                return real_close(fd)

            with mock.patch("os.fdopen", side_effect=OSError("fdopen failed")), mock.patch(
                "os.close", side_effect=spy_close
            ):
                with self.assertRaises(OSError) as ctx:
                    atomic.write_csv_atomic(str(target), ["a"], [{"a": "1"}])

            self.assertIn("fdopen failed", str(ctx.exception))
            self.assertEqual(len(closed_fds), 1)
            self.assertEqual(list(Path(tmpdir).iterdir()), [])

            with mock.patch("os.replace", side_effect=RuntimeError("replace boom")), mock.patch(
                "os.unlink", side_effect=PermissionError("unlink boom")
            ):
                with self.assertRaises(RuntimeError) as ctx2:
                    atomic.write_csv_atomic(str(target), ["a"], [{"a": "1"}])
            self.assertIn("replace boom", str(ctx2.exception))


class TestProtocol(unittest.TestCase):
    def test_reads_utf8_workflow_and_closes_file_handle(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            wf = _write_text(
                Path(tmpdir) / "wf.js",
                "// café — em-dash comment\nconst PROTOCOL_VERSION = 3; // bumped\n",
                encoding="utf-8",
            )
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always", ResourceWarning)
                self.assertEqual(protocol.protocol_version(str(wf)), 3)
            res_warns = [w for w in caught if issubclass(w.category, ResourceWarning)]
            self.assertEqual(res_warns, [])

    def test_accepts_export_and_block_comment(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            wf = _write_text(
                Path(tmpdir) / "wf.js",
                "export const PROTOCOL_VERSION = 7 /* active */\n",
            )
            self.assertEqual(protocol.protocol_version(str(wf)), 7)

    def test_rejects_malformed_zero_non_ascii_and_duplicate_declarations(self):
        bad_cases = [
            "const PROTOCOL_VERSION = 0\n",
            "const PROTOCOL_VERSION = 1.5\n",
            "const PROTOCOL_VERSION = 1 + 1\n",
            "const PROTOCOL_VERSION = 1abc\n",
            "const PROTOCOL_VERSION = ١\n",
            "const PROTOCOL_VERSION = 1\nconst PROTOCOL_VERSION = 2\n",
        ]
        with tempfile.TemporaryDirectory() as tmpdir:
            for i, text in enumerate(bad_cases):
                wf = _write_text(Path(tmpdir) / f"bad_{i}.js", text)
                with self.assertRaises(SystemExit, msg=f"should reject: {text!r}"):
                    protocol.protocol_version(str(wf))

    def test_ledger_protocol_version_edge_cases(self):
        self.assertEqual(protocol.ledger_protocol_version({"protocol_version": "2"}), 2)
        self.assertEqual(protocol.ledger_protocol_version({"protocol_version": 3}), 3)
        self.assertEqual(protocol.ledger_protocol_version({"protocol_version": 2.0}), 2)
        self.assertEqual(protocol.ledger_protocol_version({"protocol_version": "²"}), 0)
        self.assertEqual(protocol.ledger_protocol_version({"protocol_version": "١"}), 0)
        self.assertEqual(protocol.ledger_protocol_version({"protocol_version": 1.5}), 0)
        self.assertEqual(protocol.ledger_protocol_version({"protocol_version": float("nan")}), 0)
        self.assertEqual(protocol.ledger_protocol_version({"protocol_version": True}), 0)
        self.assertEqual(protocol.ledger_protocol_version({"protocol_version": -1}), 0)
        self.assertEqual(protocol.ledger_protocol_version(None), 0)
        # pandas Series must not raise ValueError on ambiguous truth value
        row = pd.Series({"protocol_version": "4"})
        self.assertEqual(protocol.ledger_protocol_version(row), 4)
        row_na = pd.Series({"protocol_version": pd.NA})
        self.assertEqual(protocol.ledger_protocol_version(row_na), 0)


class TestMatchlibNormalizationAndYears(unittest.TestCase):
    def test_missing_scalars_fold_to_empty_never_na_or_nan(self):
        for missing in (None, float("nan"), np.nan, np.float32("nan"), pd.NA, pd.NaT):
            self.assertEqual(matchlib.label_key(missing), "", msg=f"label_key({missing!r})")
            self.assertEqual(matchlib.norm(missing), "", msg=f"norm({missing!r})")
            self.assertFalse(matchlib.has_qualifier(missing), msg=f"has_qualifier({missing!r})")
            self.assertEqual(matchlib.toks(missing), frozenset())
            self.assertEqual(matchlib.label_toks(missing), frozenset())
        # Real string "NA" stays "na"
        self.assertEqual(matchlib.label_key("NA"), "na")

    def test_wp_p5_parenthetical_preservation_and_norm_edge_cases(self):
        # WP-P5: label_key preserves qualifiers; norm strips them
        self.assertEqual(
            matchlib.label_key("The British India (excl. Burma)"),
            "british india excl burma",
        )
        self.assertEqual(matchlib.norm("The British India (excl. Burma)"), "british india")
        self.assertEqual(matchlib.norm("(1900-1950) The Gambia"), "gambia")
        self.assertEqual(matchlib.norm("Foo (bar (1900) baz)"), "foo")
        self.assertEqual(matchlib.norm("Foo (excl.\nBar)"), "foo")

    def test_yr_parser_handles_zero_and_rejects_malformed_and_unicode(self):
        self.assertEqual(matchlib._yr(0), 0)
        self.assertEqual(matchlib._yr("0"), 0)
        self.assertEqual(matchlib._yr("-500"), -500)
        self.assertEqual(matchlib._yr(1950.0), 1950)
        self.assertIsNone(matchlib._yr("--1900"))
        self.assertIsNone(matchlib._yr("²"))
        self.assertIsNone(matchlib._yr("١٩٥٠"))
        self.assertIsNone(matchlib._yr(True))
        self.assertIsNone(matchlib._yr(1950.5))
        self.assertIsNone(matchlib._yr(pd.NA))

    def test_covers_and_alias_covers_null_safety_and_boundaries(self):
        self.assertTrue(matchlib.covers(1900, 1950, 1900))
        self.assertTrue(matchlib.covers(1900, 1950, 1949))
        self.assertFalse(matchlib.covers(1900, 1950, 1950))  # exclusive end_year
        for bad in (None, float("nan"), pd.NA, True, ""):
            self.assertFalse(matchlib.covers(1900, 1950, bad))
            self.assertFalse(matchlib.covers(bad, 1950, 1920))
            self.assertFalse(matchlib.covers(1900, bad, 1920))

        self.assertTrue(matchlib.alias_covers(1900, 1950, 1950))  # inclusive year_end
        self.assertTrue(matchlib.alias_covers(pd.NA, 1950, 1920))
        self.assertTrue(matchlib.alias_covers(1900, pd.NA, 1920))
        self.assertFalse(matchlib.alias_covers(1900, 1950, pd.NA))
        self.assertFalse(matchlib.alias_covers(1900, 1950, None))

    def test_period_span_bounds_eff_year_and_straddle_invariants(self):
        self.assertEqual(matchlib.period_span("1934-1938"), (1934, 1938))
        self.assertIsNone(matchlib.period_span("1938-1934"))
        self.assertIsNone(matchlib.period_span("12345678"))
        self.assertIsNone(matchlib.period_span("١٩٣٤-١٩٣٨"))
        self.assertIsNone(matchlib._period_bounds("1938-1934"))
        self.assertIsNone(matchlib._period_bounds("12345678"))

        self.assertEqual(matchlib.eff_year("", "1934-1938"), 1938)
        self.assertEqual(matchlib.eff_year("1950", "1934-1938"), 1950)
        self.assertTrue(math.isnan(matchlib.eff_year(np.nan, "1938-1934")))
        self.assertTrue(math.isnan(matchlib.eff_year(np.nan, "12345678")))

        self.assertEqual(matchlib.period_straddle(None, 1950, "1934-1938"), (0, 0))
        self.assertEqual(matchlib.period_straddle(1900, pd.NA, "1934-1938"), (0, 0))
        for s, e, p in (
            (1930, 1940, "1934-1938"),
            (1936, 1938, "1934-1938"),
            (1940, 1950, "1934-1938"),
            (1920, 1930, "1934-1938"),
        ):
            before, after = matchlib.period_straddle(s, e, p)
            covered = matchlib.period_years_covered(s, e, p)
            lo, hi = matchlib.period_span(p)
            self.assertEqual(before + covered + after, hi - lo + 1)


class TestMatchlibCorrectionsAndPrecision(unittest.TestCase):
    def test_row_grid_exponent_small_values_and_infinities(self):
        vals = [0.001, 0.0005, 0.0001, 0.01, 0.1, 1.0, 100.0, 1e6, 0.0, np.nan, float("inf"), -float("inf")]
        got = matchlib.row_grid_exponent(vals).tolist()
        self.assertEqual(got[:8], [-3.0, -3.0, -3.0, -2.0, -1.0, 0.0, 2.0, 6.0])
        for idx in (8, 9, 10, 11):
            self.assertTrue(math.isnan(got[idx]), msg=f"idx={idx} val={vals[idx]} got={got[idx]}")

    def test_value_precision_small_series_and_inf_handling(self):
        df = pd.DataFrame(
            {
                "source": ["s"] * 6,
                "source_label_raw": ["lbl"] * 6,
                "item": ["wheat"] * 6,
                "unit": ["t"] * 6,
                "year": [1900, 1901, 1902, 1903, 1904, 1905],
                "value": [0.001, 0.002, 0.003, 0.004, 0.005, float("inf")],
            }
        )
        res = matchlib.value_precision(df, {})
        self.assertEqual(res["series_grid"].iloc[0], 0.001)
        self.assertEqual(res["series_grid_n"].iloc[0], 5)

    def test_load_value_precision_none_bom_and_header_validation(self):
        self.assertEqual(matchlib.load_value_precision(None), {})
        with tempfile.TemporaryDirectory() as tmpdir:
            good = _write_text(
                Path(tmpdir) / "prec_bom.csv",
                "source,unit,era,verdict\niia,tonnes,1934+,coarse_1000\n",
                encoding="utf-8-sig",
            )
            self.assertEqual(
                matchlib.load_value_precision(str(good)),
                {("iia", "tonnes"): {"1934+": "coarse_1000"}},
            )
            bad = _write_text(Path(tmpdir) / "prec_bad.csv", "source,unit,verdict\niia,t,fine\n")
            with self.assertRaises(ValueError):
                matchlib.load_value_precision(str(bad))

    def test_label_item_rule_covers_and_correction_edge_cases(self):
        ru = {
            "source": "s",
            "source_label": "a",
            "item": "wheat",
            "y0": 1934,
            "y1": 1938,
            "unit": "tonnes",
            "indicator": "",
            "correct_label": "b",
            "polity_code": "ALP-1800-1950",
        }
        self.assertTrue(matchlib.label_item_rule_covers(ru, "", period="1934-1938"))
        self.assertFalse(matchlib.label_item_rule_covers(ru, None, period="1938-1934"))
        self.assertFalse(matchlib.label_item_rule_covers(ru, 1935.5))
        # pd.NA unit does not crash; None unit still raises ValueError
        self.assertIsNone(
            matchlib.label_item_correction([ru], "s", "a", "wheat", 1935, unit=pd.NA)
        )
        with self.assertRaises(ValueError):
            matchlib.label_item_correction([ru], "s", "a", "wheat", 1935, unit=None)

    def test_nullable_string_dtype_in_dataframe_helpers(self):
        df = pd.DataFrame(
            {
                "source": pd.array(["mitchell", pd.NA], dtype="string"),
                "country": pd.array(["south africa", "south africa"], dtype="string"),
                "item": pd.array(["sugar cane", "sugar cane"], dtype="string"),
                "unit": pd.array(["tonnes", "tonnes"], dtype="string"),
                "year": pd.array([1900, 1900], dtype="Int64"),
                "value": pd.array([0.0, 0.0], dtype="Float64"),
                "iso3c": pd.array(["ZAF", "ZAF"], dtype="string"),
            }
        )
        withhold_rules = [{"source": "mitchell", "item": "sugar cane", "unit": "tonnes"}]
        flag, per_rule = matchlib.item_withheld(df, withhold_rules)
        self.assertEqual(flag.dtype, np.dtype("bool"))
        self.assertFalse(flag.isna().any())
        self.assertEqual(flag.tolist(), [True, False])
        self.assertEqual(per_rule, {0: 1})
        self.assertEqual(len(df[flag]), 1)
        self.assertEqual(len(df[~flag]), 1)

        scale_rules = [
            {
                "source": "mitchell",
                "item": "sugar cane",
                "unit": "tonnes",
                "y0": 1880,
                "y1": 1910,
                "div": 10,
                "exempt": (),
                "labels": (),
            }
        ]
        df_fyr = pd.DataFrame(
            {
                "source": ["mitchell", "mitchell"],
                "country": ["france", "france"],
                "item": ["sugar cane", "sugar cane"],
                "unit": ["tonnes", "tonnes"],
                "year": [1900, 1900.5],
            }
        )
        div, pr = matchlib.value_scale_divisors(df_fyr, scale_rules)
        self.assertEqual(div.tolist(), [10.0, 1.0])
        self.assertEqual(pr, {0: 1})

        # value_null_mask error formatting with mixed float and pd.NA must raise ValueError, not TypeError
        null_rules = [
            {
                "source": "mitchell",
                "source_label": "south africa",
                "item": "sugar cane",
                "unit": "tonnes",
                "y": 1900,
                "pv": 0.0,
                "printed_value": "0",
                "key": ("mitchell", "south africa", "sugar cane", "tonnes", 1900),
            }
        ]
        df_off = pd.DataFrame(
            {
                "source": ["mitchell", "mitchell"],
                "country": ["south africa", "south africa"],
                "item": ["sugar cane", "sugar cane"],
                "unit": ["tonnes", "tonnes"],
                "year": [1900, 1900],
                "value": pd.array([5.0, pd.NA], dtype="Float64"),
            }
        )
        with self.assertRaises(ValueError):
            matchlib.value_null_mask(df_off, null_rules)

    def test_tracked_correction_csv_loaders_reject_malformed_rows_and_accept_bom(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            d = Path(tmpdir)

            # 1. label_item_corrections: BOM OK, extra column rejected
            hdr = ",".join(matchlib.LABEL_ITEM_CORRECTION_COLUMNS)
            good_row = "mitchell,south africa,sugar cane,1880,1910,,,natal,NAT-1895-1910,5,675,proof"
            p_bom = _write_text(d / "item_bom.csv", f"{hdr}\n{good_row}\n", encoding="utf-8-sig")
            self.assertEqual(len(matchlib.load_label_item_corrections(str(p_bom))), 1)
            p_extra = _write_text(d / "item_extra.csv", f"{hdr}\n{good_row},STRAY\n")
            with self.assertRaises(ValueError):
                matchlib.load_label_item_corrections(str(p_extra))

            # 2. value_scale_corrections: BOM OK, extra column & non-positive observed_rows rejected
            shdr = ",".join(matchlib.VALUE_SCALE_CORRECTION_COLUMNS)
            srow = "iia,tobacco,tonnes,1934,1938,100,,10,416,proof,,iia_1938_39"
            p_sbom = _write_text(d / "scale_bom.csv", f"{shdr}\n{srow}\n", encoding="utf-8-sig")
            self.assertEqual(len(matchlib.load_value_scale_corrections(str(p_sbom))), 1)
            p_sbad = _write_text(d / "scale_extra.csv", f"{shdr}\n{srow},STRAY\n")
            with self.assertRaises(ValueError):
                matchlib.load_value_scale_corrections(str(p_sbad))

            # 3. item_withholds: Unicode superscript in observed_rows rejected with ValueError
            whdr = ",".join(matchlib.ITEM_WITHHOLD_COLUMNS)
            p_wbad = _write_text(d / "wh_bad.csv", f"{whdr}\niia,wheat,tonnes,²,375,proof\n")
            with self.assertRaises(ValueError):
                matchlib.load_item_withholds(str(p_wbad))
            p_wextra = _write_text(d / "wh_extra.csv", f"{whdr}\niia,wheat,tonnes,5,375,proof,STRAY\n")
            with self.assertRaises(ValueError):
                matchlib.load_item_withholds(str(p_wextra))

            # 4. value_null_corrections: NaN/inf printed_value & extra column rejected
            nhdr = ",".join(matchlib.VALUE_NULL_CORRECTION_COLUMNS)
            for bad_pv in ("nan", "inf", "-inf"):
                p_nbad = _write_text(
                    d / f"null_{bad_pv}.csv",
                    f"{nhdr}\niia,france,wheat,tonnes,1935,{bad_pv},scan_no_figure,-,p1,1,414,proof\n",
                )
                with self.assertRaises(ValueError, msg=f"accepted printed_value={bad_pv}"):
                    matchlib.load_value_null_corrections(str(p_nbad))
            p_nextra = _write_text(
                d / "null_extra.csv",
                f"{nhdr}\niia,france,wheat,tonnes,1935,0,scan_no_figure,-,p1,1,414,proof,STRAY\n",
            )
            with self.assertRaises(ValueError):
                matchlib.load_value_null_corrections(str(p_nextra))


class TestMatchlibMatcher(unittest.TestCase):
    def _make_polities(self, path: Path, extra_rows: str = "") -> Path:
        text = (
            "polity_code,polity_name,iso3_code,start_year,end_year,polity_type,wiki_status\n"
            "ALP-1800-1850,Alpina,XAA,1800,1850,national,reviewed\n"
            "ALP-1850-1900,Alpina,XAA,1850,1900,national,reviewed\n"
            "BET-1800-2000,Betania,XBB,1800,2000,national,reviewed\n"
            "RET-1800-2000,Alpina,XAA,1800,2000,national, retired \n"
            + extra_rows
        )
        return _write_text(path, text)

    def test_init_closes_aliases_handles_bom_whitespace_status_and_bad_headers(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            d = Path(tmpdir)
            pol = self._make_polities(d / "pol.csv")
            ali = _write_text(
                d / "ali_bom.csv",
                "source_label,source,year_start,year_end,polity_code,disposition\n"
                "Côte Test,,1800,1900,ALP-1800-1850,\n",
                encoding="utf-8-sig",
            )
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always", ResourceWarning)
                m = matchlib.Matcher(str(pol), applied_aliases_csv=str(ali), verbose=False)
            res_warns = [w for w in caught if issubclass(w.category, ResourceWarning)]
            self.assertEqual(res_warns, [])
            # Whitespace-padded " retired " is excluded as dead
            self.assertIn("RET-1800-2000", m.dead_codes)
            self.assertNotIn("RET-1800-2000", m.valid_codes)
            # BOM alias loaded cleanly
            self.assertEqual(m.assign("Côte Test", None, None, 1820)[0], "ALP-1800-1850")

            # Bad headers fail loudly instead of silently loading empty
            bad_pol = _write_text(d / "bad_pol.csv", "code,name\nA,B\n")
            with self.assertRaises(ValueError):
                matchlib.Matcher(str(bad_pol), verbose=False)
            bad_ali = _write_text(d / "bad_ali.csv", "label,target\nA,B\n")
            with self.assertRaises(ValueError):
                matchlib.Matcher(str(pol), applied_aliases_csv=str(bad_ali), verbose=False)
            bad_cn = _write_text(d / "bad_cn.csv", "orig,comm\nA,B\n")
            with self.assertRaises(ValueError):
                matchlib.Matcher(str(pol), common_names_csv=str(bad_cn), verbose=False)

    def test_blank_names_and_blank_aliases_do_not_capture_missing_inputs(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            d = Path(tmpdir)
            pol = self._make_polities(
                d / "pol.csv",
                extra_rows="BLK-1800-2000,,XZZ,1800,2000,national,reviewed\n",
            )
            ali = _write_text(
                d / "ali.csv",
                "source_label,source,year_start,year_end,polity_code,disposition\n"
                ",,, ,BET-1800-2000,\n",
            )
            m = matchlib.Matcher(str(pol), applied_aliases_csv=str(ali), verbose=False)
            self.assertNotIn("", m.name_fam)
            self.assertNotIn("", m.name_full)
            self.assertNotIn("", m.blanket_override)
            for missing in (None, "", float("nan"), pd.NA):
                code, status, _ = m.assign(missing, None, None, 1850)
                self.assertIsNone(code)
                self.assertEqual(status, "unresolved")

    def test_duplicate_blanket_override_matches_first_rule_wins_convention(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            d = Path(tmpdir)
            pol = self._make_polities(d / "pol.csv")
            ali = _write_text(
                d / "ali.csv",
                "source_label,source,year_start,year_end,polity_code,disposition\n"
                "dup label,,,,ALP-1800-1850,\n"
                "dup label,,,,BET-1800-2000,\n",
            )
            m = matchlib.Matcher(str(pol), applied_aliases_csv=str(ali), verbose=False)
            self.assertEqual(m.match_alias("dup label", None, 1820), "ALP-1800-1850")
            self.assertEqual(m.blanket_override["dup label"], "ALP-1800-1850")

    def test_assign_and_pick_by_year_handle_na_strings_bools_and_nan_cache(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            pol = self._make_polities(Path(tmpdir) / "pol.csv")
            m = matchlib.Matcher(str(pol), verbose=False)

            self.assertEqual(m.assign("Alpina", "XAA", pd.NA, 1820), ("ALP-1800-1850", "matched", "iso"))
            self.assertEqual(m.assign("Alpina", "XAA", None, "1820"), ("ALP-1800-1850", "matched", "iso"))
            self.assertEqual(m.assign("Alpina", "XAA", None, ""), (None, "no_year", "iso"))
            self.assertEqual(m.assign("Alpina", "XAA", None, True), (None, "no_year", "iso"))
            self.assertEqual(m.pick_by_year(None, 1820), (None, "year_uncovered"))

            # NaN labels must not leak unbounded entries in fam_cache
            cache: dict = {}
            m.assign(float("nan"), None, None, 1820, fam_cache=cache)
            m.assign(float("nan"), None, None, 1820, fam_cache=cache)
            m.assign(pd.NA, None, None, 1820, fam_cache=cache)
            self.assertEqual(len(cache), 1)


class TestExtdata(unittest.TestCase):
    def test_require_columns_and_require_any_value_edge_cases(self):
        df = pd.DataFrame({"Year": [2020, 2021], "Unit": ["tonnes", "ha"]})
        with self.assertRaises(TypeError):
            extdata.require_columns(df, "Year", "test")
        with self.assertRaises(TypeError):
            extdata.require_any_value(df, "Unit", "tonnes", "test")

        # Generator + non-string expected with case_insensitive=False
        hit = extdata.require_any_value(
            df, "Year", (y for y in [2020]), "test", case_insensitive=False
        )
        self.assertEqual(hit, ["2020"])

        # Generator that misses still formats non-empty expected values cleanly
        with self.assertRaises(extdata.ExternalDataError) as ctx:
            extdata.require_any_value(
                df, "Unit", (u for u in ["kg"]), "test", case_insensitive=False
            )
        self.assertIn("kg", str(ctx.exception))

    def test_polity_code_loaders_bom_header_whitespace_and_case(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            d = Path(tmpdir)
            p_bom = _write_text(
                d / "pol_bom.csv",
                "polity_code,wiki_status\n"
                "ALP-1800-1850,reviewed\n"
                "RET-1800-1850,Retired\n"
                "   ,reviewed\n",
                encoding="utf-8-sig",
            )
            self.assertEqual(
                extdata.polity_codes_from_database(str(p_bom)),
                {"ALP-1800-1850", "RET-1800-1850"},
            )
            self.assertEqual(extdata.live_polity_codes(str(p_bom)), {"ALP-1800-1850"})

            p_bad = _write_text(d / "pol_bad.csv", "code,wiki_status\nALP-1800-1850,reviewed\n")
            with self.assertRaises(extdata.ExternalDataError):
                extdata.polity_codes_from_database(str(p_bad))
            with self.assertRaises(extdata.ExternalDataError):
                extdata.live_polity_codes(str(p_bad))

    def test_refuse_orphan_codes_na_safety_mixed_sort_and_single_csv_read(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            pol = _write_text(
                Path(tmpdir) / "pol.csv",
                "polity_code,wiki_status\nALP-1800-1850,reviewed\nRET-1800-1850,retired\n",
            )
            # Nullable Series with pd.NA and float('nan') must not raise or treat NA as orphan
            s = pd.Series(["ALP-1800-1850", pd.NA, None], dtype="string")
            extdata.refuse_orphan_codes(s, what="test", fix="n/a", path=str(pol))
            extdata.refuse_orphan_codes(["ALP-1800-1850", float("nan"), ""], what="test", fix="n/a", path=str(pol))

            # Mixed-type orphans sort cleanly and polity_codes_from_database is called once
            buf = io.StringIO()
            with mock.patch(
                "extdata.polity_codes_from_database",
                wraps=extdata.polity_codes_from_database,
            ) as spy:
                with contextlib.redirect_stdout(buf):
                    with self.assertRaises(SystemExit) as ctx:
                        extdata.refuse_orphan_codes(
                            {"ZZZ-1800-1900": 2, "RET-1800-1850": 2, 123: 2},
                            what="test",
                            fix="n/a",
                            path=str(pol),
                        )
            self.assertEqual(ctx.exception.code, 1)
            self.assertEqual(spy.call_count, 1)
            self.assertIn("retired/superseded", buf.getvalue())
            self.assertIn("absent", buf.getvalue())

    def test_load_ocr_corrections_validates_header_bom_and_malformed_rows(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            d = Path(tmpdir)
            p_bom = _write_text(
                d / "ocr_bom.csv",
                "source,ocr_label,correct_label,note\nfao1952,Portuga,Portugal,ok\n",
                encoding="utf-8-sig",
            )
            self.assertEqual(
                extdata.load_ocr_corrections(str(p_bom)),
                {("fao1952", "Portuga"): "Portugal"},
            )
            for name, content in (
                ("bad_hdr.csv", "src,wrong,right\nfao1952,A,B\n"),
                ("short_row.csv", "source,ocr_label,correct_label\nfao1952,Portuga\n"),
                ("extra_col.csv", "source,ocr_label,correct_label\nfao1952,Portuga,Portugal,EXTRA\n"),
                ("blank_target.csv", "source,ocr_label,correct_label\nfao1952,Portuga,   \n"),
            ):
                p = _write_text(d / name, content)
                with self.assertRaises(extdata.ExternalDataError, msg=name):
                    extdata.load_ocr_corrections(str(p))

    def test_rename_layer_b_misnamed_generator_whitespace_and_dup_col(self):
        df = pd.DataFrame({"polity_code": [" FRA-1800-1860 "], "v": [1]})
        with self.assertRaises(extdata.ExternalDataError):
            extdata.rename_layer_b_misnamed(
                df, polity_codes=(c for c in ["FRA-1800-1860"]), where="test"
            )
        dup_df = pd.DataFrame([[1, 2]], columns=["polity_code", "polity_code"])
        with self.assertRaises(extdata.ExternalDataError):
            extdata.rename_layer_b_misnamed(dup_df, polity_codes={"FRA-1800-1860"}, where="test")

    def test_decode_latin1_and_code_names_preserve_utf8_and_determinism(self):
        table = pa.table(
            {
                "Item Code": pa.array([1, 2, 3]),
                "Item": pa.array(
                    [b"Mat\xe9 leaves", "Côte d'Ivoire".encode("utf-8"), None],
                    type=pa.binary(),
                ).cast(pa.string(), safe=False),
            }
        )
        out = extdata.decode_latin1_columns(table, ["Item"])
        self.assertEqual(out["Item"].tolist(), ["Maté leaves", "Côte d'Ivoire", None])

        with tempfile.TemporaryDirectory() as tmpdir:
            pq_path = Path(tmpdir) / "trade.parquet"
            pq.write_table(table, pq_path)
            mapping = extdata.trade_bilateral_code_names("Item Code", "Item", path=str(pq_path))
            self.assertEqual(mapping, {1: "Maté leaves", 2: "Côte d'Ivoire"})
            with self.assertRaises(extdata.ExternalDataError):
                extdata.trade_bilateral_code_names("Item", "Item", path=str(pq_path))

    def test_parquet_loaders_reject_empty_str_and_duplicate_columns(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            missing_pq = str(Path(tmpdir) / "absent.parquet")
            for fn in (
                extdata.load_trade_bilateral,
                extdata.load_faostat_production,
                extdata.load_whep_crops,
            ):
                with self.assertRaises(extdata.ExternalDataError):
                    fn(path=missing_pq, columns=[])
                with self.assertRaises(TypeError):
                    fn(path=missing_pq, columns="Year")
                with self.assertRaises(extdata.ExternalDataError):
                    fn(path=missing_pq, columns=["Year", "Year"])

    def test_find_pin_honors_runtime_env_and_deterministic_mtime_tiebreak(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            d = Path(tmpdir)
            p1 = d / "a" / "faostat-trade-bilateral.parquet"
            p2 = d / "b" / "faostat-trade-bilateral.parquet"
            p1.parent.mkdir()
            p2.parent.mkdir()
            p1.write_bytes(b"")
            p2.write_bytes(b"")
            os.utime(p1, (1700000000, 1700000000))
            os.utime(p2, (1700000000, 1700000000))

            with mock.patch.object(extdata, "TRADE_BILATERAL", ""), mock.patch.dict(
                os.environ, {"WHEP_TRADE_BILATERAL": str(p1)}
            ):
                self.assertEqual(extdata.find_trade_bilateral(), str(p1))

            glob_pat = str(d / "*" / "faostat-trade-bilateral.parquet")
            with mock.patch.object(extdata, "TRADE_BILATERAL", ""), mock.patch.object(
                extdata, "TRADE_BILATERAL_GLOB", glob_pat
            ), mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop("WHEP_TRADE_BILATERAL", None)
                with mock.patch("glob.glob", return_value=[str(p1), str(p2)]):
                    r1 = extdata.find_trade_bilateral()
                with mock.patch("glob.glob", return_value=[str(p2), str(p1)]):
                    r2 = extdata.find_trade_bilateral()
                self.assertEqual(r1, r2)

    def test_require_trade_and_production_code_guards(self):
        with self.assertRaises(extdata.ExternalDataError):
            extdata.require_trade_quantity_codes({"not_a_number": "Export Quantity"})
        with self.assertRaises(extdata.ExternalDataError):
            extdata.require_trade_quantity_codes(
                {5910: "Export Quantity", "5910": "Export Value", 5610: "Import Quantity"}
            )
        mixed = pd.DataFrame(
            {
                "Element Code": [5510, 5510],
                "Element": ["Production", "Area harvested"],
                "Unit": ["t", "t"],
            }
        )
        with self.assertRaises(extdata.ExternalDataError):
            extdata.require_production_tonnes_code(mixed)


if __name__ == "__main__":
    unittest.main()
