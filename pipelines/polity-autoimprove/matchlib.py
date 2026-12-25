#!/usr/bin/env python3
"""Shared deterministic matching core: label/iso/year -> candidate WHEP polity.

Extracted verbatim from 01_match_and_findings.py so every intake path (layer B,
arbitrary user datasets via 00_intake.py) resolves through ONE rule set.

IMPORTANT: the deterministic pass only proposes a CANDIDATE polity (routing by
alias table, iso family, normalized name, year containment). It does not verify
that the source's reporting territory equals the polity's territory — that is
the assertion-verification workflow's job (see README, "assertion").
"""
import pandas as pd, numpy as np, re, unicodedata, csv, os, math, numbers
from collections import defaultdict

# ---------------------------------------------------------------------------
# THE YEAR CONVENTION, named once so it can be checked rather than assumed.
#
# A polity period is the half-open interval [start_year, end_year): `end_year`
# is EXCLUSIVE. CIV-1893-1900 covers 1893-1899. That is stated in
# wiki/README.md, enforced on the polity_code by
# scripts/validate_code_year_agreement.py, and assumed by every gate.
#
# It was NOT what this matcher implemented. pick_by_year tested
# `start <= year <= end`, so at a transition year — where a predecessor's
# end_year equals its successor's start_year — the ENDED period was a
# candidate, and in any family with a third overlapping row it WON on list
# order. Measured against the consolidated layer-B panel (192,670 rows):
# 12 (label, source, year) tuples covering 190 rows resolved to a period that
# had already ended, among them every India transition (1886, 1893, 1914,
# 1937, 1947, 1949), Greece 1919, Indonesia 1949 and Malaysia 1957. Every one
# of the 12 now resolves to what a strictly exclusive reading would give.
#
# The two R matchers declare and use the same constant, and
# scripts/validate_year_semantics.py fails if any of them stops doing so — the
# point of issue #131 being that a component reading this field the other way
# produces a plausible answer and no error.
#
# NOT the same field, and deliberately unchanged here: alias `year_end` in
# pipelines/polity-autoimprove/state/applied_aliases.csv is INCLUSIVE (see
# scripts/write_label_alias_map.py), so a consistent pair has
# end_year == year_end + 1. Where an alias NAMES a target, its human decision
# is honoured as written; issues #79 and #90 own that seam.
END_YEAR_EXCLUSIVE = True

# The alias registry's OWN year bound reads the OTHER way, and is meant to:
# `year_end` in state/applied_aliases.csv and in the published
# data/final/label_alias_map.csv is INCLUSIVE (scripts/write_label_alias_map.py
# publishes it as "last year (inclusive)"), so a consistent pair has
# end_year == year_end + 1. Two fields, two meanings — that is not the defect.
#
# The defect is that this reading was, like the polity-side one before issue
# #131, written as a bare comparison operator in every component that uses it,
# and an operator cannot be compared across files. A name can. Declared here and
# in pipelines/faostat-era-matching/match.R (which CONVERTS a polity end_year
# into an alias year_end when it emits routing rules), and held together by
# scripts/validate_year_semantics.py.
ALIAS_YEAR_END_INCLUSIVE = True


def _is_missing(v):
    """True for None, NaN (float / numpy floating), pd.NA, and pd.NaT."""
    if v is None or v is pd.NA or v is pd.NaT:
        return True
    return isinstance(v, (float, np.floating)) and bool(np.isnan(v))


def _coerce_year(v):
    """Coerce a year scalar to int/float, or None when missing/blank/invalid."""
    if _is_missing(v) or isinstance(v, bool):
        return None
    if isinstance(v, numbers.Integral):
        return int(v)
    if isinstance(v, numbers.Real):
        return float(v)
    if isinstance(v, str):
        s = v.strip()
        if not s:
            return None
        if re.fullmatch(r"-?[0-9]+", s):
            return int(s)
        return None
    return None


def covers(start, end, year):
    """Does the polity period contain `year`?

    The single place this repository's Python side decides that question.
    `end` is exclusive when END_YEAR_EXCLUSIVE, so a row with end == year has
    ALREADY ENDED and does not cover it.
    """
    s, e, y = _coerce_year(start), _coerce_year(end), _coerce_year(year)
    if s is None or e is None or y is None:
        return False
    return s <= y < e if END_YEAR_EXCLUSIVE else s <= y <= e


def alias_covers(y0, y1, year):
    """Does an ALIAS rule's year range contain `year`?

    The single place this repository's Python side decides that question. A
    missing bound is unbounded on that side (see match_alias). `y1` is the LAST
    year the rule applies to when ALIAS_YEAR_END_INCLUSIVE — the opposite of
    `covers()` above, deliberately, because it is a different field.
    """
    y = _coerce_year(year)
    if y is None:
        return False
    lo, hi = _coerce_year(y0), _coerce_year(y1)
    if lo is not None and y < lo:
        return False
    if hi is not None and (y > hi if ALIAS_YEAR_END_INCLUSIVE else y >= hi):
        return False
    return True


# ---------------------------------------------------------------------------
# TWO KEYS, ONE PER SIDE (issue: bracketed qualifiers in source labels).
#
# A SOURCE LABEL's bracketed text is part of what territory it names:
# `australia (excl victoria)` is not `australia`, `british india (excl burma)` is
# not `british india`, `french morocco (former)` in 1958 is not the protectorate.
# `label_key()` therefore folds case, accents, punctuation and a leading "the",
# and KEEPS the bracketed words. Every lookup keyed on a source label -- alias
# rules, the blanket-alias index, the spelling-alias table, assertion keys --
# uses it.
#
# `norm()` is the POLITY-NAME side (and the item side, which is not a territory).
# It still drops parenthesised qualifiers, because a polity's name carries its
# own disambiguation there -- "Santa Cruz (department of Bolivia)",
# "British India (1886-1893)" -- and an unqualified label must still reach it.
#
# Until this split `norm()` was used on BOTH sides, so a qualified label shared
# every alias rule and every name of its base label: whep-normalize's
# `australia (excl victoria)` resolved to AUS-1901-2025 and `british india (excl
# burma)` to the whole of British India. The name fallback is now one-way too:
# a label that carries a qualifier matches a polity name only when the name
# carries the SAME qualifier (see Matcher.resolve_family).
def _fold(s):
    if _is_missing(s): return ""
    s = str(s).strip().lower()
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()


def _squash(s):
    s = re.sub(r"^\s*the\s+", "", s)
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def label_key(s):
    """SOURCE-label key: case, accents, punctuation and a leading "the" fold away;
    bracketed qualifiers are KEPT (their brackets become spaces)."""
    return _squash(_fold(s))


def has_qualifier(s):
    """Does the label carry a bracketed qualifier (closed or truncated)?"""
    return bool(re.search(r"[(\[]", _fold(s)))


def norm(s):
    """POLITY-NAME (and item) key: as label_key, but parenthesised qualifiers are
    DROPPED, so "Gambia (to 1919)" answers to "gambia". Never key a source label
    on this: use label_key()."""
    s = _fold(s)
    prev = None
    while prev != s:
        prev = s
        s = re.sub(r"\s*\([^()]*\)\s*", " ", s)   # drop "(to 1919)" etc., including nested
    return _squash(s)


def toks(s):
    """singularized token set, for order-insensitive name matching (name side)."""
    return frozenset(t[:-1] if len(t) > 3 and t.endswith("s") else t for t in norm(s).split() if t)


def label_toks(s):
    """toks() over label_key(): the qualifier's words stay in the set."""
    return frozenset(t[:-1] if len(t) > 3 and t.endswith("s") else t
                     for t in label_key(s).split() if t)


_YEAR4_RE = re.compile(r"(?<!\d)[0-9]{4}(?!\d)", re.ASCII)


def eff_year(year, period=None):
    """the row's year, or the END year of a period-average label like '1934-1938'."""
    if not _is_missing(year) and not isinstance(year, bool):
        if isinstance(year, str):
            y = _yr(year)
            if y is not None:
                return y
            if year.strip():
                return np.nan
        else:
            return year
    if isinstance(period, str):
        yy = _YEAR4_RE.findall(period)
        if len(yy) >= 2:
            a, b = int(yy[0]), int(yy[-1])
            return b if a <= b else np.nan
        if len(yy) == 1:
            return int(yy[0])
    return np.nan


def period_span(period):
    """(first, last) inclusive year bounds of a period-average label like '1934-1938', else None."""
    if not isinstance(period, str):
        return None
    yy = _YEAR4_RE.findall(period)
    if len(yy) < 2:
        return None
    a, b = int(yy[0]), int(yy[-1])
    return (a, b) if a <= b else None


def period_years_covered(start, end, period):
    """How many integer years of `period` fall inside [start, end) via covers()."""
    span = period_span(period)
    if span is None:
        return 0
    first, last = span
    return sum(1 for y in range(first, last + 1) if covers(start, end, y))


def period_straddle(start, end, period):
    """(years_before_start, years_after_end) of a period average outside [start, end).

    Uses covers() rather than a bare `y >= end` comparison so the exclusive `end_year`
    convention stays defined in one place (issue #310, #131).
    """
    span = period_span(period)
    s, e = _coerce_year(start), _coerce_year(end)
    if span is None or s is None or e is None:
        return (0, 0)
    first, last = span
    before = sum(1 for y in range(first, last + 1) if y < s)
    after = sum(1 for y in range(first, last + 1) if y >= s and not covers(s, e, y))
    return (before, after)


def _yr(v):
    if _is_missing(v) or isinstance(v, bool):
        return None
    if isinstance(v, numbers.Integral):
        return int(v)
    if isinstance(v, numbers.Real):
        f = float(v)
        return int(f) if math.isfinite(f) and f.is_integer() else None
    s = str(v).strip()
    return int(s) if re.fullmatch(r"-?[0-9]+", s) else None


# ---------------------------------------------------------------------------
# ITEM-SCOPED LABEL CORRECTIONS (issue 675).
#
# An alias maps (label, source, years) -> polity. It has no item dimension, so it
# cannot express a source that files ONE item of one territory under ANOTHER
# territory's label: Mitchell prints Natal's pre-Union sugar cane under `south
# africa` (which, for every other item before 1910, is the Cape), and South
# Africa's national 1945-1957 horse count under `natal`. Any single alias target
# is wrong for one of the two.
#
# The fix the issue names as the clean one is to RE-LABEL those rows upstream, so
# that is what this does: rows matching (source, source_label, item, year) are
# given `correct_label` before matching, exactly as the OCR spelling corrections
# are (issue 552), and the ordinary alias / family / year-containment machinery
# then routes them. Relabelling rather than naming a polity directly keeps ONE
# routing authority: a sugar-cane row at 1880 reaches NAT-1843-1895 and one at
# 1900 NAT-1895-1910 because that is where `natal` resolves in those years, not
# because a second table says so. `polity_code` is still recorded per rule, so a
# consumer that does not run this matcher gets the answer, and
# scripts/validate_label_item_corrections.py fails if the relabel and the
# recorded code ever disagree.
#
# Scope is deliberately narrow: an exact source, label and item, and a DATED
# year inside the rule's inclusive [year_start, year_end] (the alias convention,
# read through alias_covers so there is one reading of it). A PERIOD-AVERAGE row
# (year null, period `YYYY-YYYY`) is touched only when BOTH ends of its period
# lie inside the rule's range: a period that straddles a rule's bound has no
# single right answer, so it is left alone. Period rows were out of scope until
# 2026-09-24, when fao1952's USSR `rye` 1934-1938 averages needed a rule (its rye
# series is on post-war boundaries while flax and linseed are not); measured
# then, widening the scope changed the row count of none of the six existing
# rules, all of whose labels carry no period row inside their years.
#
# UNROUTING (2026-09-24). A rule whose `polity_code` is LABEL_ITEM_UNROUTED relabels
# its rows onto a `correct_label` that resolves to NO polity, so they leave the
# panel unrouted instead of landing on a territory. It exists for rows that are a
# WRONG territory with no right one to go to: iia `jamaica` cotton 1934-1945 is the
# British West Indies total (doubled), and routing it to BWI-1833-1962 would sum
# it beside iia `barbados` cotton, which that total already contains. The relabel
# is the same mechanism, so nothing here changes; the gate checks the sentinel
# rule's label resolves nowhere in every year of the rule.
#
# UNIT / INDICATOR SCOPE (2026-09-25, issue 688). A source can file one item's rows under two
# territories that differ ONLY in the table they come from: Mitchell's `viet nam` 1955-1960 rice
# and maize OUTPUT (C2, tonnes) is North plus South summed, while the same label, item and years
# of AREA (C1, ha) are South Vietnam only. (source, source_label, item, year) cannot separate
# them, so an item rule would trade the 12 wrong rows for 12 right ones. The optional `unit` and
# `indicator` columns narrow a rule to rows whose layer-B `unit` / `indicator` equal the value
# EXACTLY; BLANK MEANS ANY, so every rule written before the columns existed selects the same
# rows it always did. `unit` is the preferred scope (a measure, stable across layer-B rebuilds);
# `indicator` is the source table id (`page_12_table_1`) for the case where one unit carries two
# territories, and is only as stable as the extraction that names it.
LABEL_ITEM_UNROUTED = "UNROUTED"
LABEL_ITEM_SCOPE_COLUMNS = ("unit", "indicator")
LABEL_ITEM_CORRECTION_COLUMNS = (
    "source", "source_label", "item", "year_start", "year_end", *LABEL_ITEM_SCOPE_COLUMNS,
    "correct_label", "polity_code", "observed_rows", "issue", "evidence",
)


def load_label_item_corrections(path):
    """Read data/final/source_label_item_corrections.csv into rule dicts.

    Raises on a missing file, a wrong header, a blank key field, an unbounded or
    inverted year range, or a no-op rule: the table is tracked, and silently
    skipping it would put the misfiled rows back on the wrong territory with every
    count still looking plausible. Overlaps and target liveness are the gate's job
    (scripts/validate_label_item_corrections.py), because they need the database.
    """
    if not path or not os.path.exists(path):
        raise FileNotFoundError(f"tracked label/item correction table missing: {path}")
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        if tuple(reader.fieldnames or ()) != LABEL_ITEM_CORRECTION_COLUMNS:
            raise ValueError(f"{path}: header {reader.fieldnames} != "
                             f"{list(LABEL_ITEM_CORRECTION_COLUMNS)}")
        rules = []
        for i, r in enumerate(reader, start=2):
            if None in r or any(v is None for v in r.values()):
                raise ValueError(f"{path}:{i}: malformed CSV row (column count mismatch)")
            for col in ("source", "source_label", "item", "correct_label", "polity_code"):
                if not (r.get(col) or "").strip():
                    raise ValueError(f"{path}:{i}: empty `{col}`")
            y0, y1 = _yr(r.get("year_start")), _yr(r.get("year_end"))
            if y0 is None or y1 is None or y0 > y1:
                raise ValueError(f"{path}:{i}: year range must be bounded and ordered, "
                                 f"got {r.get('year_start')!r}-{r.get('year_end')!r}")
            if r["source_label"] == r["correct_label"]:
                raise ValueError(f"{path}:{i}: correction is a no-op ({r['source_label']!r})")
            scope = {}
            for col in LABEL_ITEM_SCOPE_COLUMNS:
                v = r.get(col) or ""
                if v != v.strip():
                    # Compared exactly against layer B's column, so a stray space would select
                    # nothing -- and a rule selecting nothing leaves its rows on the wrong territory.
                    raise ValueError(f"{path}:{i}: `{col}` {v!r} has surrounding whitespace")
                scope[col] = v
            rules.append({**r, **scope, "y0": y0, "y1": y1})
    return rules


def label_item_rule_scope(ru):
    """{column: value} of the scope columns this rule sets (blank = any, so omitted)."""
    return {c: ru[c] for c in LABEL_ITEM_SCOPE_COLUMNS if ru.get(c)}


def label_item_scopes_disjoint(a, b):
    """True when no row can satisfy both rules' unit/indicator scopes: some column is set on
    BOTH to different values. A column blank on either side constrains nothing, so a scoped
    rule and an unscoped one on the same key and years still overlap."""
    return any(a.get(c) and b.get(c) and a[c] != b[c] for c in LABEL_ITEM_SCOPE_COLUMNS)


def _period_bounds(period):
    """(first, last) of a period label like '1934-1938', else None."""
    return period_span(period)


def label_item_rule_covers(ru, year, period=None):
    """Does rule `ru`'s year range take this row? A dated row: its year is in range. A
    period-average row (no year): BOTH ends of its period are in range. The one reading of
    it, shared by the matcher, validate_label_item_corrections.py and validate_stated_areas.py."""
    if not _is_missing(year) and not (isinstance(year, str) and not year.strip()):
        y = _yr(year)
        return y is not None and alias_covers(ru["y0"], ru["y1"], y)
    b = _period_bounds(period)
    return b is not None and alias_covers(ru["y0"], ru["y1"], b[0]) \
        and alias_covers(ru["y0"], ru["y1"], b[1])


def label_item_correction(rules, source, label, item, year, period=None, unit=None,
                          indicator=None):
    """The rule relabelling this row, or None. At most one may match (the gate
    enforces no overlap); if two ever do, raise rather than let file order pick.

    `unit` / `indicator` are the row's own values. A rule scoped on one of them is decided by
    it, so a caller that does not pass it for a key such a rule covers gets a ValueError rather
    than a silent miss, which would leave the row on the territory the rule moves it off."""
    year_missing = _is_missing(year) or (isinstance(year, str) and not year.strip())
    if year_missing and _period_bounds(period) is None:
        return None
    row_scope = {"unit": unit, "indicator": indicator}
    hit = []
    for ru in rules:
        if not (ru["source"] == source and ru["source_label"] == label and ru["item"] == item
                and label_item_rule_covers(ru, year, period)):
            continue
        scope = label_item_rule_scope(ru)
        missing = [c for c in scope if row_scope[c] is None]
        if missing:
            raise ValueError(f"label/item correction for {(source, label, item)} is scoped on "
                             f"{missing}; pass the row's value to decide it")
        if all((not _is_missing(row_scope[c])) and row_scope[c] == v for c, v in scope.items()):
            hit.append(ru)
    if len(hit) > 1:
        raise ValueError(f"overlapping label/item corrections for {(source, label, item, year)}")
    return hit[0] if hit else None


def apply_label_item_corrections(df, rules, label_col="country", iso_col="iso3c"):
    """Relabel the matching rows of a layer-B-shaped frame; returns a new frame.

    Returns (frame, mask of relabelled rows, {rule index: rows hit}). The key
    columns are compared vectorised; the YEAR test then goes through
    label_item_rule_covers (alias_covers underneath) row by row on that small
    subset, so the inclusive reading of `year_end` lives in one place and is not
    re-typed here as a bare operator.
    """
    out = df.copy()
    # Every rule is tested against the ORIGINAL label, so a relabelled row can never
    # be caught again by a rule keyed on its new label: corrections do not chain.
    orig = df[label_col]
    years = pd.to_numeric(out["year"], errors="coerce")
    periods = out["period"] if "period" in out.columns else pd.Series(None, index=out.index)
    hit_any = pd.Series(False, index=out.index, dtype=bool)
    per_rule = {}
    for k, ru in enumerate(rules):
        key = ((out["source"] == ru["source"]) & (orig == ru["source_label"])
               & (out["item"] == ru["item"]))
        # Unit / indicator scope (blank = any). A frame without the column cannot decide a
        # scoped rule, so it is refused rather than read as "matches every row".
        for col, val in label_item_rule_scope(ru).items():
            if col not in out.columns:
                raise ValueError(f"label/item correction rule {k} is scoped on `{col}`, which "
                                 "the frame does not carry")
            key &= out[col] == val
        key = key.fillna(False).astype(bool)
        m = pd.Series(False, index=out.index, dtype=bool)
        if key.any():
            m.loc[key] = [label_item_rule_covers(ru, y, p)
                          for y, p in zip(years[key], periods[key])]
        if (m & hit_any).any():
            raise ValueError(f"label/item correction rule {k} overlaps an earlier rule")
        out.loc[m, label_col] = ru["correct_label"]
        # The row's iso code came WITH the misfiled label (`fra` on Saint-Pierre-et-Miquelon's eggs,
        # `jam` on the British West Indies cotton), and the matcher prefers an iso family over the
        # name, so leaving it would route the relabelled row straight back to the territory it was
        # misfiled under. Cleared, so the corrected label alone decides, exactly as the gate's arm C
        # resolves it (iso None). Measured when added (2026-09-24): the 106 rows of the eight earlier
        # rules route identically either way; 45 of the 49 new rows depended on it.
        if iso_col in out.columns:
            out.loc[m, iso_col] = None
        hit_any |= m
        per_rule[k] = int(m.sum())
    return out, hit_any, per_rule


# VALUE-SCALE CORRECTIONS (issue 416). A source whose printed UNIT changed between editions carries
# a whole (item, unit, years) block at the wrong power of ten: iia tobacco and hops PRODUCTION are
# 100x from 1934 (both late volumes), hops AREA 10x in 1934-1938 (iia_1938_39 only). That is a
# property of a volume's column, not of a cell, so it is one rule per block rather than one row per
# cell. The rule NEVER rewrites `value`: every diagnostic in this repository (29_, 41_, the era and
# edition tables) convicts the published number, and would stop seeing the defect it pins. It yields
# a per-row DIVISOR that matched_rows.parquet carries beside the value, and the harmonized build
# (pipelines/historical-production-harmonized/build.R) divides by it. Table:
# data/final/source_value_scale_corrections.csv; gate: scripts/validate_value_scale_corrections.py.
#
# CELL RULES (issue 424). The same table also carries single cells one volume printed a power of ten
# off while another volume prints the right figure for the same year -- iia_1933_34's 1933 cells
# ten times too small (japan soybean area 32,367 where iia_1938_39 prints 324,000). Those are scoped
# by `labels` (the layer-B labels the rule is restricted to; blank = every label) and carry a
# divisor BELOW 1 (0.1 multiplies by ten). `volume` names the yearbook volume(s) whose PRINTING the
# rule corrects (`iia_1938_39;iia_1939_45` for the tobacco block, `iia_1933_34` for a 1933 cell); for
# a cell rule it is checked against state/volume_scale_conflicts.csv, where the cell was convicted
# (46_volume_scale_conflicts.py). Layer B carries no volume column, so it documents and is checked,
# but does not select rows.
VALUE_SCALE_CORRECTION_COLUMNS = (
    "source", "item", "unit", "year_start", "year_end", "divisor", "exempt_labels",
    "observed_rows", "issue", "evidence", "labels", "volume",
)

# A divisor is a power of ten other than 1, written plainly: a fitted factor (68x, 9.88x) typed here
# would publish a guess as a correction.
_POW10_DIVISORS = {"10": 10, "100": 100, "1000": 1000, "10000": 10000,
                   "0.1": 0.1, "0.01": 0.01, "0.001": 0.001}


def load_value_scale_corrections(path):
    """Read data/final/source_value_scale_corrections.csv into rule dicts.

    Raises on a missing file, a wrong header, a blank key, an unbounded or inverted year range, a
    divisor that is not a power of ten other than 1 (0.1 to 10,000), or a rule naming both `labels`
    and `exempt_labels`: the defect this table exists for is a printed power of ten, and a fitted
    factor (68x, 9.88x) typed here would publish a guess as a correction."""
    if not path or not os.path.exists(path):
        raise FileNotFoundError(f"tracked value-scale correction table missing: {path}")
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        if tuple(reader.fieldnames or ()) != VALUE_SCALE_CORRECTION_COLUMNS:
            raise ValueError(f"{path}: header {reader.fieldnames} != "
                             f"{list(VALUE_SCALE_CORRECTION_COLUMNS)}")
        rules = []
        for i, r in enumerate(reader, start=2):
            if None in r or any(v is None for v in r.values()):
                raise ValueError(f"{path}:{i}: malformed CSV row (column count mismatch)")
            for col in ("source", "item", "unit", "divisor", "observed_rows", "issue", "evidence",
                        "volume"):
                if not (r.get(col) or "").strip():
                    raise ValueError(f"{path}:{i}: empty `{col}`")
            obs = r["observed_rows"].strip()
            if not (obs.isascii() and obs.isdigit()) or int(obs) <= 0:
                raise ValueError(f"{path}:{i}: observed_rows {obs!r} is not a positive count")
            y0, y1 = _yr(r.get("year_start")), _yr(r.get("year_end"))
            if y0 is None or y1 is None or y0 > y1:
                raise ValueError(f"{path}:{i}: year range must be bounded and ordered, "
                                 f"got {r.get('year_start')!r}-{r.get('year_end')!r}")
            d = _POW10_DIVISORS.get((r.get("divisor") or "").strip())
            if d is None:
                raise ValueError(f"{path}:{i}: divisor {r.get('divisor')!r} is not a power of ten "
                                 f"other than 1 (one of {sorted(_POW10_DIVISORS, key=float)})")
            exempt = tuple(x.strip() for x in (r.get("exempt_labels") or "").split(";") if x.strip())
            labels = tuple(x.strip() for x in (r.get("labels") or "").split(";") if x.strip())
            if exempt and labels:
                raise ValueError(f"{path}:{i}: a rule names `labels` or `exempt_labels`, not both")
            rules.append({**r, "y0": y0, "y1": y1, "div": d, "exempt": exempt, "labels": labels})
    return rules


def value_scale_divisors(df, rules, label_col="country"):
    """Per-row divisor (1.0 where no rule applies) for a layer-B-shaped frame.

    Returns (Series of divisors, {rule index: rows hit}). DATED ROWS ONLY: a period average cannot be
    assigned a volume by its years (`1928-1932` is printed by the inflated iia_1938_39), and the
    harmonized build drops period rows anyway. `label_col` must hold the label AS LAYER B PRINTS IT
    -- the exemptions and the `labels` scope name source labels, not the corrected ones. Two rules
    hitting one row raise, because file order must never decide a factor."""
    years = pd.to_numeric(df["year"], errors="coerce")
    int_year = years.notna() & np.isfinite(years.astype(float)) & (years.astype(float) % 1 == 0)
    div = pd.Series(1.0, index=df.index)
    hit_any = pd.Series(False, index=df.index, dtype=bool)
    per_rule = {}
    for k, ru in enumerate(rules):
        hi_ok = (years <= ru["y1"]) if ALIAS_YEAR_END_INCLUSIVE else (years < ru["y1"])
        m = ((df["source"] == ru["source"]) & (df["item"] == ru["item"])
             & (df["unit"] == ru["unit"]) & int_year
             & (years >= ru["y0"]) & hi_ok)
        if ru["exempt"]:
            m &= ~df[label_col].isin(ru["exempt"])
        if ru.get("labels"):
            m &= df[label_col].isin(ru["labels"])
        m = m.fillna(False).astype(bool)
        if (m & hit_any).any():
            raise ValueError(f"value-scale correction rule {k} overlaps an earlier rule")
        div.loc[m] = float(ru["div"])
        hit_any |= m
        per_rule[k] = int(m.sum())
    return div, per_rule


# ---------------------------------------------------------------------------
# VALUE PRECISION (issue 446).
#
# The panel prints a number and nothing about how it was printed: 47% of its non-zero values sit
# on a 1000-grid and read as exact points. Three row-level facts are derived GENERICALLY here and
# written to matched_rows.parquet so the harmonized build can carry them:
#
#   series_grid          the coarsest power-of-ten grid (10^k, k in GRID_EXP_MIN..GRID_EXP_MAX)
#                        that EVERY non-zero value of the row's series sits on, in the unit the
#                        source printed. NaN when the series has fewer than MIN_SERIES_NONZERO
#                        non-zero values: three round numbers prove nothing about a grid. A series
#                        is (source, label as printed, item, unit, indicator), and for a source
#                        with a registered era boundary (source_value_precision.csv has era rows)
#                        also the era -- else one fine early volume would hide a coarse late one,
#                        which is exactly how iia reads. Zero rows inherit their series' grid:
#                        that is what makes "a zero below half a step" identifiable (state/
#                        grid_ambiguous_zeros.csv).
#   series_grid_n        the number of non-zero values the series grid was derived from.
#   source_grid_verdict  fine / mixed / coarse_100 / coarse_1000 -- the (source, unit, era) verdict
#                        of state/source_value_precision.csv (37_value_precision.py), NaN where the
#                        table has no row. The era of an undated row is its period's END year, the
#                        convention matchlib.eff_year uses for routing.
#   value_grid           the coarsest of series_grid and the verdict's grid (1000 / 100): the step
#                        the value cannot be assumed finer than. NaN = unknown, NOT "exact".
#
# A grid is a statement about a SERIES or a SOURCE, never proof that one value was rounded; the
# columns say "cannot be assumed finer than", and a consumer should widen, not shift, a value.
GRID_EXP_MIN, GRID_EXP_MAX = -3, 6
MIN_SERIES_NONZERO = 5
PRECISION_COLUMNS = ("series_grid", "series_grid_n", "source_grid_verdict", "value_grid")
VERDICT_GRID = {"coarse_1000": 1000.0, "coarse_100": 100.0}


def load_value_precision(path):
    """{(source, unit): {era: verdict}} from state/source_value_precision.csv ({} if absent)."""
    out = {}
    if not path or not os.path.exists(path):
        return out
    required = ("source", "unit", "era", "verdict")
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        fieldnames = tuple(reader.fieldnames or ())
        missing = [c for c in required if c not in fieldnames]
        if missing:
            raise ValueError(f"{path}: missing required column(s) {missing} "
                             f"(present: {list(fieldnames)})")
        for r in reader:
            out.setdefault((r["source"], r["unit"]), {})[r["era"]] = r["verdict"]
    return out


def _era_cut(eras):
    """The year an era table splits at ('pre-1934' / '1934+'), or None for an `all`-only source."""
    for e in sorted(str(x) for x in eras):
        m = re.fullmatch(r"([0-9]{4})\+", e)
        if m:
            return int(m.group(1))
    return None


def row_grid_exponent(values):
    """Per value: the largest k in [GRID_EXP_MIN, GRID_EXP_MAX] with value an integer multiple of
    10^k (float NaN for NaN / zero / infinite values, which carry no grid information)."""
    v = pd.to_numeric(pd.Series(values), errors="coerce").astype(float)
    a = v.abs().where(np.isfinite(v) & (v != 0))
    exp = pd.Series(np.nan, index=v.index)
    exp[a.notna()] = GRID_EXP_MIN            # finer than the floor still reads as the floor
    for k in range(GRID_EXP_MIN, GRID_EXP_MAX + 1):
        r = a / (10.0 ** k)
        rnd = r.round()
        ok = (rnd >= 1.0) & ((r - rnd).abs() <= 1e-9 * np.maximum(1.0, r)) & a.notna()
        exp[ok] = k
    return exp


def value_precision(df, table, label_col="source_label_raw"):
    """Return a frame (index of df) with series_grid, series_grid_n, source_grid_verdict, value_grid.

    `table` is load_value_precision(). `label_col` must hold the label AS LAYER B PRINTS IT, so two
    corrected spellings of one printed label stay one series."""
    year = pd.to_numeric(df["year"], errors="coerce")
    eff = year.copy()
    if "period" in df.columns:
        ends = df["period"].map(lambda p: eff_year(np.nan, p))
        eff = eff.where(eff.notna(), ends)
    cut_by = {k: _era_cut(v) for k, v in table.items()}
    cutv = pd.Series([cut_by.get((s, u)) for s, u in zip(df["source"], df["unit"])],
                     index=df.index, dtype=object)
    era = pd.Series("all", index=df.index, dtype=object)
    has_cut = cutv.notna() & eff.notna()
    for c in sorted({c for c in cutv.dropna().unique()}):
        m = has_cut & (cutv == c)
        era[m & (eff < c)] = f"pre-{c}"
        era[m & (eff >= c)] = f"{c}+"

    ind = df["indicator"].fillna("") if "indicator" in df.columns else ""
    key = pd.DataFrame({"source": df["source"], "label": df[label_col], "item": df["item"],
                        "unit": df["unit"], "ind": ind, "era": era})
    exp = row_grid_exponent(df["value"])
    g = key.assign(exp=exp).groupby(["source", "label", "item", "unit", "ind", "era"],
                                    sort=False, dropna=False)["exp"]
    smin = g.transform("min")
    n = g.transform("count")
    # float("1e-1") is exactly the literal 0.1; 10.0 ** -1 is 0.09999999999999999 under some
    # numpy/pandas builds (it was, on CI), which would publish a grid no consumer can compare to 0.1.
    series_grid = smin.map(lambda k: float(f"1e{int(k)}") if pd.notna(k) else np.nan) \
        .where(n >= MIN_SERIES_NONZERO)
    out = pd.DataFrame(index=df.index)
    out["series_grid"] = series_grid
    out["series_grid_n"] = n.astype("int64")

    def verdict(s, u, e):
        eras = table.get((s, u))
        if not eras:
            return np.nan
        return eras.get(e, eras.get("all", np.nan))
    pairs = pd.Series(list(zip(df["source"], df["unit"], era)), index=df.index)
    memo = {t: verdict(*t) for t in set(pairs)}
    out["source_grid_verdict"] = pairs.map(memo)
    vg = out["source_grid_verdict"].map(VERDICT_GRID)
    out["value_grid"] = pd.concat([out["series_grid"], vg], axis=1).max(axis=1, skipna=True)
    return out[list(PRECISION_COLUMNS)]

# ITEM WITHHOLDS (issue 375). Some layer-B items are not the commodity they are named for, and no
# single re-labelling recovers the right one: iia `wheat` is spelt and meslin cell by cell (the raw IIA
# extract has ZERO wheat production or area rows -- only trade), and iia `other sugar crops n.e.c.` is
# citrus (the extract has no sugar crop besides beet and cane). Published under the FAO item code layer B
# gives them, they sit beside every other source's real wheat and are AVERAGED with it on the consumer's
# (polity, item, unit, year) key. A withhold is the remedy for an item whose correct series in this source
# is EMPTY: the rows stay in layer B and matched_rows.parquet (every diagnostic still sees them), carry
# `item_withheld = True`, and the harmonized build drops them. One rule per (source, item, unit). Table:
# data/final/source_item_withholds.csv; gate: scripts/validate_item_withholds.py, which also requires every
# rule to rest on an item whose raw products are ALL `defect` in state/item_equivalences.csv.
ITEM_WITHHOLD_COLUMNS = ("source", "item", "unit", "observed_rows", "issue", "evidence")


def load_item_withholds(path):
    """Read data/final/source_item_withholds.csv into rule dicts.

    Raises on a missing file, a wrong header, a blank cell, a non-positive `observed_rows`, or a
    duplicated (source, item, unit): the table is applied as a filter, and a rule that cannot be read
    must not be read as "withhold nothing"."""
    if not path or not os.path.exists(path):
        raise FileNotFoundError(f"tracked item-withhold table missing: {path}")
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        if tuple(reader.fieldnames or ()) != ITEM_WITHHOLD_COLUMNS:
            raise ValueError(f"{path}: header {reader.fieldnames} != {list(ITEM_WITHHOLD_COLUMNS)}")
        rules, seen = [], set()
        for i, r in enumerate(reader, start=2):
            if None in r or any(v is None for v in r.values()):
                raise ValueError(f"{path}:{i}: malformed CSV row (column count mismatch)")
            for col in ITEM_WITHHOLD_COLUMNS:
                if not (r.get(col) or "").strip():
                    raise ValueError(f"{path}:{i}: empty `{col}`")
            n = r["observed_rows"].strip()
            if not (n.isascii() and n.isdigit()) or int(n) <= 0:
                raise ValueError(f"{path}:{i}: observed_rows {n!r} is not a positive count")
            key = (r["source"], r["item"], r["unit"])
            if key in seen:
                raise ValueError(f"{path}:{i}: duplicate rule {key}")
            seen.add(key)
            rules.append(dict(r))
    return rules


def item_withheld(df, rules):
    """Per-row withhold flag for a layer-B-shaped frame, and {rule index: rows hit}.

    Keyed on (source, item, unit) as layer B prints them, dated AND period rows alike: the defect is
    the item's identity, which does not depend on whether a row carries a year."""
    flag = pd.Series(False, index=df.index, dtype=bool)
    per_rule = {}
    for k, ru in enumerate(rules):
        m = ((df["source"] == ru["source"]) & (df["item"] == ru["item"])
             & (df["unit"] == ru["unit"])).fillna(False).astype(bool)
        flag |= m
        per_rule[k] = int(m.sum())
    return flag, per_rule


# VALUE-NULL CORRECTIONS (issue 414). A printed cell that carries NO FIGURE -- a dash, `...`, or the
# volume's see-notes marker `-o)` -- can reach layer B as the number 0 when its transcription typed a
# 0 into it, and a 0 is then averaged into the panel as an observation of "none". The repair is to
# withhold the value, not to estimate one, and it is a property of single cells, so the table is one
# row per (source, label, item, unit, year) cell. As with the value-scale table the rule NEVER rewrites
# `value`: every diagnostic keeps convicting the printed 0, and matched_rows.parquet carries a per-row
# `value_is_null` that the harmonized build (pipelines/historical-production-harmonized/build.R) turns
# into NA. Table: data/final/source_value_null_corrections.csv; gate:
# scripts/validate_value_null_corrections.py.
VALUE_NULL_CORRECTION_COLUMNS = (
    "source", "source_label", "item", "unit", "year", "printed_value", "evidence_rule",
    "printed_glyph", "evidence_ref", "observed_rows", "issue", "evidence",
)
# Why a cell may be nulled. Each names evidence the gate can check:
#   scan_no_figure               the scanned page prints no figure in the cell (`printed_glyph`)
#   refuted_by_paired_axis       state/zero_grid_floor.csv: no sub-grid value fits the cell's other axis
#   contradicted_by_other_volume state/edition_conflicts.csv: another edition prints a value the
#                                volume's grid cannot round to 0
VALUE_NULL_EVIDENCE_RULES = ("scan_no_figure", "refuted_by_paired_axis", "contradicted_by_other_volume")
# What the scan shows instead of the typed 0: a dash, `...` (not available), the see-notes marker
# `-o)`, or `figure` -- a NON-ZERO figure the transcription typed as 0 (illegible at the binding, or
# mis-keyed); withholding it is the repair here, restoring it is a value correction for another
# table. A printed `0` is NOT here: in the IIA's coarse volumes it is the grid's way of writing
# "under half a unit" (issue 446), a value rather than a blank.
VALUE_NULL_GLYPHS = ("—", "-", "...", "-o)", "figure")


def load_value_null_corrections(path):
    """Read data/final/source_value_null_corrections.csv into rule dicts.

    Raises on a missing file, a wrong header, a blank key or evidence column, a non-integer year, an
    unknown evidence rule, a `scan_no_figure` row without a non-figure glyph, or a repeated cell."""
    if not path or not os.path.exists(path):
        raise FileNotFoundError(f"tracked value-null correction table missing: {path}")
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        if tuple(reader.fieldnames or ()) != VALUE_NULL_CORRECTION_COLUMNS:
            raise ValueError(f"{path}: header {reader.fieldnames} != "
                             f"{list(VALUE_NULL_CORRECTION_COLUMNS)}")
        rules, seen = [], set()
        for i, r in enumerate(reader, start=2):
            if None in r or any(v is None for v in r.values()):
                raise ValueError(f"{path}:{i}: malformed CSV row (column count mismatch)")
            for col in ("source", "source_label", "item", "unit", "year", "printed_value",
                        "evidence_rule", "evidence_ref", "observed_rows", "issue", "evidence"):
                if not (r.get(col) or "").strip():
                    raise ValueError(f"{path}:{i}: empty `{col}`")
            obs = r["observed_rows"].strip()
            if not (obs.isascii() and obs.isdigit()) or int(obs) <= 0:
                raise ValueError(f"{path}:{i}: observed_rows {obs!r} is not a positive count")
            y = _yr(r["year"])
            if y is None:
                raise ValueError(f"{path}:{i}: year {r['year']!r} is not a single year (DATED rows only)")
            try:
                pv = float(r["printed_value"])
            except ValueError:
                raise ValueError(f"{path}:{i}: printed_value {r['printed_value']!r} is not a number")
            if not math.isfinite(pv):
                raise ValueError(f"{path}:{i}: printed_value {r['printed_value']!r} is not finite")
            if r["evidence_rule"] not in VALUE_NULL_EVIDENCE_RULES:
                raise ValueError(f"{path}:{i}: evidence_rule {r['evidence_rule']!r} not in "
                                 f"{VALUE_NULL_EVIDENCE_RULES}")
            g = (r.get("printed_glyph") or "").strip()
            if g and g not in VALUE_NULL_GLYPHS:
                raise ValueError(f"{path}:{i}: printed_glyph {g!r} is not a recorded glyph "
                                 f"{VALUE_NULL_GLYPHS}; a printed figure is a value, not a blank")
            if r["evidence_rule"] == "scan_no_figure" and not g:
                raise ValueError(f"{path}:{i}: scan_no_figure needs the printed_glyph seen on the scan")
            key = (r["source"], r["source_label"], r["item"], r["unit"], y)
            if key in seen:
                raise ValueError(f"{path}:{i}: cell {key} listed twice")
            seen.add(key)
            rules.append({**r, "y": y, "pv": pv, "glyph": g, "key": key})
    return rules


def value_null_mask(df, rules, label_col="country"):
    """Per-row bool (True = withhold the value) for a layer-B-shaped frame.

    Returns (Series of bools, {rule index: rows hit}). DATED ROWS ONLY, keyed on the label AS LAYER B
    PRINTS IT. Raises when a cell's rows do not all carry `printed_value`: a rule that would null a
    real figure means layer B changed under it, and must be re-adjudicated, not applied."""
    years = pd.to_numeric(df["year"], errors="coerce")
    vals = pd.to_numeric(df["value"], errors="coerce")
    mask = pd.Series(False, index=df.index, dtype=bool)
    per_rule = {}
    for k, ru in enumerate(rules):
        m = ((df["source"] == ru["source"]) & (df[label_col] == ru["source_label"])
             & (df["item"] == ru["item"]) & (df["unit"] == ru["unit"]) & (years == ru["y"]))
        # Nullable year/value columns compare to <NA>; a missing year is not this cell, and a
        # missing value is not the printed one.
        m = m.fillna(False).astype(bool)
        off = m & (vals != ru["pv"]).fillna(True).astype(bool)
        if off.any():
            sample = sorted(
                vals[off].unique().tolist(),
                key=lambda x: (pd.isna(x), 0 if pd.isna(x) else x),
            )[:3]
            raise ValueError(f"value-null correction {ru['key']} matches {int(off.sum())} row(s) whose "
                             f"value is not the printed {ru['printed_value']} "
                             f"({sample}) -- re-adjudicate the cell")
        mask |= m
        per_rule[k] = int(m.sum())
    return mask, per_rule


class Matcher:
    """Deterministic candidate resolver over the polities DB + alias tables.

    Family record layout (tuple): (polity_code, polity_name, iso3_code,
    start_year, end_year, polity_type) — same as 01's `rec`.
    """

    # wiki_status values whose polities must NEVER receive data: 'retired'
    # (row withdrawn) and 'superseded' (split into finer rows, carries
    # superseded_by). Both remain in the DB for provenance, and a collapsed
    # dead row typically spans ALL years with type=national — so left in the
    # families it silently outranks its own live successors.
    DEAD_STATUS = ("retired", "superseded")

    def __init__(self, polities_csv, applied_aliases_csv=None, common_names_csv=None,
                 verbose=True, dead_status=DEAD_STATUS):
        pol = pd.read_csv(polities_csv, encoding="utf-8-sig")   # source of truth: the repo polities database
        req_pol = ("polity_code", "polity_name", "iso3_code", "start_year", "end_year", "polity_type")
        missing_pol = [c for c in req_pol if c not in pol.columns]
        if missing_pol:
            raise ValueError(f"{polities_csv}: missing required column(s) {missing_pol}")
        pol["base"] = pol["polity_name"].map(norm)
        pol["s"] = pd.to_numeric(pol["start_year"], errors="coerce")
        pol["e"] = pd.to_numeric(pol["end_year"],   errors="coerce")
        self.pol = pol                    # full table (metadata lookups)
        status = pol.get("wiki_status")
        self.dead_codes = set() if status is None else \
            set(pol.loc[status.fillna("").astype(str).str.strip().isin(dead_status), "polity_code"])
        live = pol[pol["polity_code"].notna()
                   & (pol["polity_code"].astype(str).str.strip() != "")
                   & ~pol["polity_code"].isin(self.dead_codes)]
        self.valid_codes = set(live["polity_code"])   # matchable codes only

        self.iso_fam, self.name_fam, self.tok_fam = defaultdict(list), defaultdict(list), defaultdict(list)
        # The same names keyed WITH their qualifiers, for a source label that carries one:
        # it may match a polity name only when the name carries the same qualifier, never
        # the bare name (see resolve_family).
        self.name_full, self.tok_full = defaultdict(list), defaultdict(list)
        for _, p in live.iterrows():
            rec = (p.polity_code, p.polity_name, p.iso3_code, p.s, p.e, p.polity_type)
            if isinstance(p.iso3_code, str) and p.iso3_code.strip():
                self.iso_fam[p.iso3_code.strip().upper()].append(rec)
            if p.base:
                self.name_fam[p.base].append(rec)
            t = toks(p.polity_name)
            if t: self.tok_fam[t].append(rec)
            nf = label_key(p.polity_name)
            if nf:
                self.name_full[nf].append(rec)
            t = label_toks(p.polity_name)
            if t: self.tok_full[t].append(rec)
        self.code_row = {p.polity_code: (p.polity_code, p.polity_name, p.iso3_code, p.s, p.e, p.polity_type)
                         for _, p in live.iterrows()}
        if verbose and self.dead_codes:
            print(f"excluded from matching: {len(self.dead_codes)} dead polities "
                  f"({'/'.join(dead_status)}): {', '.join(sorted(self.dead_codes))}")

        # spelling-alias table: norm(original_name) -> norm(common_name).
        # `original_name` here is NOT our spelling: common_names.csv is an EXTERNAL file
        # (Gleditsch/CoW-style common names), so issue 95's rename does not reach it.
        # Its original_names are gazetteer names that carry their own qualifiers ("Aden
        # (1937-1962)"), so it is indexed like the polity names: stripped for an unqualified
        # label, exact-with-qualifier (alias_full) for a qualified one.
        self.alias, self.alias_full = {}, {}
        if common_names_csv and os.path.exists(common_names_csv):
            cn = pd.read_csv(common_names_csv, encoding="utf-8-sig")
            missing_cn = [c for c in ("original_name", "common_name") if c not in cn.columns]
            if missing_cn:
                raise ValueError(f"{common_names_csv}: missing required column(s) {missing_cn}")
            for _, r in cn.iterrows():
                o, c = norm(r["original_name"]), norm(r["common_name"])
                if o and c: self.alias.setdefault(o, c)
                of = label_key(r["original_name"])
                if of and c: self.alias_full.setdefault(of, c)

        # APPLIED aliases: (source_label [, source] [, year_start-year_end]) -> polity_code.
        # A label can resolve to DIFFERENT polities by year/source — the SOURCE's reporting
        # unit need not match our period splits.
        self.override_rules = []
        self.stale_alias_targets = defaultdict(int)   # alias rows aimed at dead polities
        # Rows scoped to one panel `indicator` (column added 2026-09-25; blank = any). Layer B
        # carries no panel indicator -- its `indicator` is a table id -- and validate_aliases.py
        # allows the scope on panel slugs only, which layer B never uses. So a scoped row can
        # never apply here, and loading it unscoped would turn a rule meant for crops into one for
        # every row of the label. Skipped and counted, not silently dropped.
        self.indicator_scoped_rules = 0
        if applied_aliases_csv and os.path.exists(applied_aliases_csv):
            with open(applied_aliases_csv, newline="", encoding="utf-8-sig") as fh:
                reader = csv.DictReader(fh)
                missing_ali = [c for c in ("source_label", "polity_code")
                               if c not in (reader.fieldnames or ())]
                if missing_ali:
                    raise ValueError(f"{applied_aliases_csv}: missing required column(s) {missing_ali}")
                for r in reader:
                    if (r.get("indicator") or "").strip():
                        self.indicator_scoped_rules += 1
                        continue
                    tc = (r.get("polity_code") or "").strip()
                    if tc in self.dead_codes:
                        # the alias itself is stale: let the label fall through to
                        # family resolution (which now sees only live polities)
                        self.stale_alias_targets[tc] += 1
                        continue
                    if tc not in self.code_row: continue
                    lbl = label_key(r["source_label"])
                    if not lbl: continue
                    self.override_rules.append({
                        "n": lbl,   # qualifiers are identity
                        "src": (r.get("source") or "").strip() or None,
                        "y0": _yr(r.get("year_start")), "y1": _yr(r.get("year_end")),
                        "code": tc,
                        # '' (observed) or 'back_cast'; see assign()
                        "disp": (r.get("disposition") or "").strip()})
        # Blanket means NEITHER bound, for the same reason match_alias below does:
        # keying on `y0` alone classified a rule bounded only above as blanket.
        # First rule wins (setdefault), matching match_alias_rule's tie-break order.
        self.blanket_override = {}
        for ru in self.override_rules:
            if ru["y0"] is None and ru["y1"] is None and ru["src"] is None:
                self.blanket_override.setdefault(ru["n"], ru["code"])
        # AMBIGUITY GUARD: match_alias breaks ties by file order (`if s > score`
        # keeps the first rule at a given specificity). Two rules with the SAME
        # specificity, overlapping years and DIFFERENT targets therefore resolve
        # silently by position in the CSV — which is how a broad medium-confidence
        # "russian federation 1917-1991 -> RSFSR" rule sat unnoticed behind six
        # finer high-confidence rules pointing at the F228 chain. Report them.
        self.ambiguous_alias_pairs = []
        by_label = defaultdict(list)
        for ru in self.override_rules:
            by_label[(ru["n"], ru["src"])].append(ru)
        for (name, src), rules in by_label.items():
            for i, a in enumerate(rules):
                for b in rules[i + 1:]:
                    if a["code"] == b["code"]: continue
                    ab = a["y0"] is not None or a["y1"] is not None
                    bb = b["y0"] is not None or b["y1"] is not None
                    if ab != bb: continue                                  # different specificity
                    if not ab:                                             # both blanket
                        self.ambiguous_alias_pairs.append((name, src, a["code"], b["code"], "blanket"))
                    else:
                        # Treat a missing bound as unbounded on that side, so a half-open
                        # rule is compared against its neighbours rather than skipped.
                        a0 = a["y0"] if a["y0"] is not None else -10**6
                        a1 = a["y1"] if a["y1"] is not None else 10**6
                        b0 = b["y0"] if b["y0"] is not None else -10**6
                        b1 = b["y1"] if b["y1"] is not None else 10**6
                        if not (a0 <= b1 and b0 <= a1): continue
                        lo, hi = max(a0, b0), min(a1, b1)
                        # a ONE-year overlap is the shared transition year of two
                        # adjacent periods (inclusive ranges always touch there) and
                        # is resolved by the successor convention — not ambiguity.
                        if hi - lo < 1: continue
                        self.ambiguous_alias_pairs.append(
                            (name, src, a["code"], b["code"], f"{lo}-{hi}"))
        if verbose:
            print(f"applied aliases loaded: {len(self.override_rules)} rules "
                  f"({len(self.blanket_override)} blanket)")
            if self.ambiguous_alias_pairs:
                print(f"  AMBIGUOUS: {len(self.ambiguous_alias_pairs)} equal-specificity alias "
                      f"pair(s) overlap with different targets — resolved by CSV order, not by rule:")
                for name, src, c1, c2, where in self.ambiguous_alias_pairs[:10]:
                    print(f"    '{name}' [{src or 'any source'}] {where}: {c1} vs {c2}")
            if self.stale_alias_targets:
                n = sum(self.stale_alias_targets.values())
                print(f"  STALE: {n} alias rule(s) target dead polities, ignored -> "
                      f"{dict(self.stale_alias_targets)}; rewrite them to the live successor")

    def match_alias(self, name, source, year):
        """best applied-alias TARGET CODE for (name, source, year), or None."""
        ru = self.match_alias_rule(name, source, year)
        return ru["code"] if ru else None

    def match_alias_rule(self, name, source, year):
        """best applied-alias RULE for (name, source, year).

        Returns the rule rather than just its target because a caller sometimes
        has to know WHAT THE RULE SAID, not only where it points: `assign()`
        honours an alias over a target period that has already ended only when
        the rule itself names that year as its inclusive `year_end`. See there.

        Preference order: year-scoped over blanket, then source-scoped, then —
        among equally-scoped rules — the NARROWER year range. That last
        tie-break matters: without it two year-scoped rules covering the same
        year scored identically and the winner was decided by position in the
        CSV, so a broad 1919-1956 rule silently beat a specific 1949-1951 one.

        A MISSING BOUND IS UNBOUNDED ON THAT SIDE, not blanket on both. This used
        to key everything on `y0`, so a rule bounded only above skipped the year
        test entirely and matched every year. One published alias is
        `italy | iia | (blank) | 1860 -> SAR-1800-1860`, which meant IIA data
        labelled "italy" resolved to Sardinia in the year 2000.

        validate_unranged_aliases.py already permits that row on the stated
        grounds that its `year_end` is "bounded exactly where it matters" — the
        rule it enforces is about the upper bound alone. That was true of the
        gate and false of this matcher, which is the disagreement fixed here:
        two components of one repository read the same field differently, and
        the gate's reasoning is the one worth keeping.
        """
        n = label_key(name)
        if not n:
            return None
        src = "" if _is_missing(source) else str(source)
        year = _coerce_year(year)
        best, best_rank = None, None
        for ru in self.override_rules:
            if ru["n"] != n: continue
            if ru["src"] is not None and ru["src"] != src: continue
            bounded = ru["y0"] is not None or ru["y1"] is not None
            lo = ru["y0"] if ru["y0"] is not None else -10**6
            hi = ru["y1"] if ru["y1"] is not None else 10**6
            if bounded and not alias_covers(ru["y0"], ru["y1"], year): continue
            span = (hi - lo) if bounded else 10**6
            rank = ((2 if bounded else 0) + (1 if ru["src"] is not None else 0),
                    -span)                              # higher score, then narrower range
            if best_rank is None or rank > best_rank:
                best, best_rank = ru, rank
        return best

    @staticmethod
    def pick_by_year(fam, year):
        """from a polity family, pick the row covering `year`; prefer national.

        The candidate set is gathered INCLUSIVELY and then narrowed, rather than
        gathered with `covers()` outright, and the difference is the whole of the
        cost line in issue #131. Under a strict exclusive gather, 13 layer-B
        (label, source, year) tuples — 83 rows, Hungary 1919, Syria 1945,
        Senegal 1959, Burkina Faso 1932 among them — stop resolving to anything,
        because their family has no period starting at the boundary year at all.
        Losing those is not a fix; it is the same defect with the sign flipped.

        So: a period that has ENDED (`not covers(...)`, i.e. end_year == year)
        loses to the successor that STARTS here, when that successor is unique at
        its rank and is not a worse polity_type. Otherwise it is kept, and the
        year resolves as it did before.

        Both guards are load-bearing and were measured, not assumed:
          - the UNIQUENESS guard: at Libya 1949 both CYR-1949-1951 (Cyrenaica
            alone) and LBY-1949-1951 (the UN transitional administration) start,
            and both are `national`, so "the successor" is not a fact and family
            order would pick it. Uniqueness is judged at the BEST rank present,
            not over all starters — otherwise Indonesia 1949 stayed on the ended
            IDN-1945-1949 because three subnational Dutch-era reporting units
            also begin in 1949 alongside the one national successor, and the USA
            at 1867 stayed on USA-1848-1867 because ALK-1867-1959 begins there.
          - the TYPE guard: at Ghana 1956 the only row covering the year is
            BTL-1920-1957 — British TOGOLAND, a different territory that merely
            shares iso3 GHA — so dropping GHA-1898-1956 would move whole-Ghana
            data onto it. Czechoslovakia 1918 is likewise held back because the
            row starting there is typed `aggregate`.
        """
        year = _coerce_year(year)
        if year is None: return None, "no_year"
        if not fam: return None, "year_uncovered"
        cands = [r for r in fam if not pd.isna(r[3]) and not pd.isna(r[4]) and r[3] <= year <= r[4]]
        if not cands: return None, "year_uncovered"
        rank = lambda r: 0 if r[5] == "national" else 1
        if len(cands) > 1:
            expired = [r for r in cands if not covers(r[3], r[4], year) and r[3] != year]
            starters = [r for r in cands if r[3] == year and covers(r[3], r[4], year)]
            if starters:                       # uniqueness is judged at the BEST rank
                best = min(rank(r) for r in starters)
                starters = [r for r in starters if rank(r) == best]
            if expired and len(starters) == 1 \
                    and rank(starters[0]) <= min(rank(r) for r in expired):
                cands = [r for r in cands if r not in expired]
        cands.sort(key=rank)
        return cands[0], "ok"

    def fam_for_code(self, code):
        rec = self.code_row[code]; iso = rec[2]
        if isinstance(iso, str) and iso.strip().upper() in self.iso_fam: return self.iso_fam[iso.strip().upper()]
        bn = norm(rec[1])
        if bn and bn in self.name_fam: return self.name_fam[bn]
        return [rec]

    def resolve_family(self, name, iso):
        """return (family, how). High-precision only: applied-alias override, iso,
        exact name, token-set equality, or alias-table.

        A label carrying a bracketed qualifier is keyed WITH it (label_key), and its
        name fallback is one-way: it matches a polity name, token set or spelling
        alias only when that carries the same qualifier. `australia (excl victoria)`
        therefore never reaches the `australia` family by name; a curated alias rule
        for the full label is the only way to route it. An unqualified label is
        unaffected: label_key and norm agree on it, and it still reaches a polity
        whose name carries a qualifier ("Gambia (to 1919)")."""
        n = label_key(name)
        if n and n in self.blanket_override:                 # year/source-independent applied alias
            return self.fam_for_code(self.blanket_override[n]), "applied_alias"
        if isinstance(iso, str) and iso.strip().upper() in self.iso_fam:
            return self.iso_fam[iso.strip().upper()], "iso"
        if not n:
            return None, "none"
        if has_qualifier(name):
            if n in self.name_full: return self.name_full[n], "name"
            t = label_toks(name)
            if t in self.tok_full: return self.tok_full[t], "tokenset"
            if n in self.alias_full:
                a = self.alias_full[n]
                if a in self.name_fam: return self.name_fam[a], "alias"
                if toks(a) in self.tok_fam: return self.tok_fam[toks(a)], "alias"
            return None, "none"
        if n in self.name_fam: return self.name_fam[n], "name"
        t = toks(name)
        if t in self.tok_fam: return self.tok_fam[t], "tokenset"   # "Korea South" == "South Korea"
        if n in self.alias:                                  # spelling alias -> canonical
            a = self.alias[n]
            if a in self.name_fam: return self.name_fam[a], "alias"
            if toks(a) in self.tok_fam: return self.tok_fam[toks(a)], "alias"
        return None, "none"

    def assign(self, name, iso, source, year, fam_cache=None):
        """full per-row resolution: (candidate_code|None, status, how).
        Same decision order as 01's assign(): year/source-conditional alias first,
        then cached family + year containment."""
        year = _coerce_year(year)
        alias_rule = self.match_alias_rule(name, source, year)
        ac = alias_rule["code"] if alias_rule else None
        if ac:
            # HONOR the alias's explicit target when its period covers the year.
            # NOT plain covers() on purpose: an alias row is a HUMAN decision
            # keyed on an INCLUSIVE year_end, so "Libya Tripolitania | fao1952 |
            # ...-1951 -> TRP-1943-1951" asserts that 1951 belongs to
            # Tripolitania. Applying END_YEAR_EXCLUSIVE here would silently
            # overrule that and, measured, would move 12 more tuples / 137 rows —
            # sending whole-Libya 1949 to Cyrenaica alone and Tripolitania 1951 to
            # all of Libya. Whether those alias bounds are right is issues #79/#90;
            # this matcher is not the place to decide it.
            #
            # BUT ONLY WHERE THE RULE ACTUALLY SAID IT. This used to test
            # `rec[3] <= year <= rec[4]` — the INCLUSIVE reading of the TARGET
            # POLITY's `end_year`, which is the exclusive field — for every alias,
            # including the ones that carry no year bound at all. A blanket alias
            # makes no claim about a boundary year, so there was no human decision
            # to honour and the seam of issue #131 survived inside the alias path:
            # 219 of 903 rules could reach their target's `end_year`, and 19 of
            # them did so WITHOUT naming that year as their `year_end`. Now the
            # inclusive reading applies only when `year_end == year`, i.e. when a
            # person wrote that year down; everything else falls through to
            # year-containment in the family, exactly like an unaliased label.
            #
            # Measured effect on the consolidated layer-B panel (192,670 rows,
            # 17,599 (label, source, year, iso3) tuples): ZERO tuples change.
            # Enumerated over the rules themselves, exactly one answer moves —
            # blanket "belgian congo" at 1960 goes from COD-1910-1960 (which ends
            # in 1960 and so does not cover it) to COD-1960-2025, the row that
            # starts there. The other 18 already resolved to the same code by
            # fallback, because their family has no period starting at the
            # boundary.
            # (Re-picking from the target's ISO family let a same-span sibling
            # polity shadow the named target — e.g. an "Alaska" period polity
            # with iso3=USA absorbing mainland-USA rows aliased to USA-1867-1959.)
            rec = self.code_row.get(ac)
            if rec is not None and not pd.isna(year) and not pd.isna(rec[3]) \
                    and not pd.isna(rec[4]) \
                    and (covers(rec[3], rec[4], year)
                         or (ALIAS_YEAR_END_INCLUSIVE
                             and year == rec[4] and alias_rule["y1"] == year)):
                return (ac, "matched", "applied_alias")
            # A `back_cast` rule BEGINS BEFORE ITS TARGET BY DESIGN (validate_aliases.py, the
            # routing verdict schema): the source reports those years FOR the target's territory,
            # reconstructed onto a boundary that did not exist yet, so the data routes to the
            # target while the target's own span still begins when the territory did. The
            # published map (label_alias_map.csv) has always routed them there; this matcher did
            # not, and fell back to the family's contemporaneous polity instead -- so PR 676's
            # `Germany Western` 1937 and `palau` 1915-1918 read as unrouted in layer B, and a
            # back_cast whose target has an ISO family (fao1952 `Romania` 1937 -> ROU-1947-2025)
            # would have gone straight back to the pre-war ROU-1920-1940 it was written to
            # leave. Only years BEFORE the target's start are affected, and only for a rule that
            # says `back_cast`; a year after the target ended still falls through to the family.
            # Measured when added (2026-09-24), before any new back_cast rule: 9 layer-B rows
            # change, all of them PR 676's own intended routes, from unrouted.
            if rec is not None and not pd.isna(year) and not pd.isna(rec[3]) \
                    and alias_rule.get("disp") == "back_cast" and year < rec[3]:
                return (ac, "matched", "applied_alias_back_cast")
            # year outside the target's own span: the alias names a family
            # representative — fall back to year-containment within the family
            rec, st = self.pick_by_year(self.fam_for_code(ac), year)
            if rec is not None: return (rec[0], "matched", "applied_alias")
        key = (None if _is_missing(name) else name, iso if isinstance(iso, str) else None)
        if fam_cache is not None and key in fam_cache:
            fam, how = fam_cache[key]
        else:
            fam, how = self.resolve_family(name, iso if isinstance(iso, str) else None)
            if fam_cache is not None: fam_cache[key] = (fam, how)
        if fam is None: return (None, "unresolved", how)
        rec, st = self.pick_by_year(fam, year)
        if rec is None:
            # ISO-RESOLVED FAMILY THAT DOES NOT REACH THE YEAR: try the NAME.
            # A label's iso code and its name can resolve to DIFFERENT families
            # when a territory's successor took a new code. Mitchell stamps
            # `pse` on every Palestine row, but `pse` reaches only
            # PSE-1948-2025, so 1920-1946 -- the entire British Mandate -- came
            # back `year_uncovered` and the name route to the live, correct
            # PAL-1920-1948 was never tried. 97 rows were dropped this way
            # (95 mitchell/palestine 1920-1946, 2 iia/morocco 1909-1910); the
            # other 53 `year_uncovered` rows are genuine database gaps, where
            # name-matching returns `year_uncovered` too, and are unaffected.
            #
            # THE ISO PREFERENCE IS PROTECTED STRUCTURALLY, NOT BY THESE
            # CONDITIONS (issue #448). Names are ambiguous across families,
            # which is why iso is preferred at all, so the requirement was that
            # a currently-correct row cannot be rerouted. That holds because
            # this block sits inside the `rec is None` branch: a row the iso
            # route MATCHED never reaches it. The explicit conditions below are
            # documentary, and I measured that rather than assuming it --
            # removing all three changes ZERO of the panel's 17,599 (label,
            # iso, source, year) tuples. They are kept because they state the
            # intended scope at the point of the retry, and because each would
            # become load-bearing under a plausible future edit; none of them is
            # what makes the change safe today.
            #   1. only when the iso route failed on the year -- restates the
            #      enclosing branch.
            #   2. only `year_uncovered`, never `no_year`. This one states
            #      intent and is PROVABLY INERT rather than load-bearing:
            #      pick_by_year's FIRST line returns `no_year` for a NaN year
            #      whatever family it is given, so widening the trigger to
            #      no_year changes no answer -- measured, and the fixture case
            #      below could not tell the two apart. Issue #310's 9,210
            #      year-less rows are therefore untouched by construction, not
            #      by this condition. If pick_by_year ever learns to resolve a
            #      year-less row, this becomes load-bearing and needs a case
            #      that bites.
            #   3. only a DIFFERENT family, and never a second iso route.
            #      Also inert today: re-picking inside the same family repeats
            #      the same year test and returns the same refusal, and
            #      resolve_family(name, None) cannot answer "iso" with no iso
            #      passed. The condition keeps a same-family retry from ever
            #      being STAMPED as a fallback, which would misdescribe a row
            #      that nothing rescued.
            # The result is stamped `name_after_iso_year_gap`, NOT `name`, so
            # these rows stay auditable instead of blending into ordinary name
            # matches -- this repo has been bitten by a routing change that
            # could not be told apart afterwards.
            if how == "iso" and st == "year_uncovered":
                nfam, nhow = self.resolve_family(name, None)
                if nfam is not None and nhow != "iso" \
                        and {r[0] for r in nfam} != {r[0] for r in fam}:
                    nrec, nst = self.pick_by_year(nfam, year)
                    if nrec is not None:
                        return (nrec[0], "matched", "name_after_iso_year_gap")
            return (None, st, how)                           # year_uncovered / no_year
        return (rec[0], "matched", how)

    def assign_period(self, name, iso, source, period, fam_cache=None):
        """Resolve a period-average row ('1934-1938', null year) by maximum span coverage.

        Tries every year in [first, last] from the END BACKWARDS and keeps the candidate
        polity live for the most years of the period via `covers()` (issue #310, #383).
        A challenger must be strictly better, so ties keep the end-year answer. Falls back
        to `assign(..., eff_year)` when `period` is unparseable or no year in it resolves.
        """
        span = period_span(period)
        if span is None:
            return self.assign(name, iso, source, eff_year(np.nan, period), fam_cache)
        first, last = span
        best = None
        for y in range(last, first - 1, -1):
            got = self.assign(name, iso, source, y, fam_cache)
            if got[0] is None:
                continue
            rec = self.code_row.get(got[0])
            cov = 0
            if rec is not None and not pd.isna(rec[3]) and not pd.isna(rec[4]):
                cov = period_years_covered(int(rec[3]), int(rec[4]), period)
            if best is None or cov > best[0]:
                best = (cov, got)
        if best is None:
            return self.assign(name, iso, source, eff_year(np.nan, period), fam_cache)
        return best[1]
