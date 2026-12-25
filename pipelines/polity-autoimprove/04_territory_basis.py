#!/usr/bin/env python3
"""Stage 4 (deterministic): classify each polity's TERRITORY_BASIS — does its
polygon faithfully represent the territory of the period it serves, or is it an
ASSUMPTION (a later/modern border projected back, a single vintage held constant
across a long span, or no polygon at all)?

This operationalises the concern: "WHEP may carry 1860-1961 country data on
expected-same-territory borders that were not the real territory." For each
polity we compare the polygon's vintage (polygon_feature_year) to the polity's
own period [start_year, end_year] and emit a graded basis:

  measured            polygon vintage falls inside the period AND the span is
                      short enough that one vintage is defensible (faithful).
  assumed_constant    vintage inside the period but the span is long (>= SPAN_LONG):
                      one polygon is held constant across years whose borders
                      may have changed (e.g. a 1886 polygon for an 1850-1910 span).
  back_projected      vintage is OUTSIDE the period — a later (usually modern)
                      or earlier border applied to this period. The clearest
                      "not the real territory" case.
  unassigned          no polygon (polygon_status=unassigned / no geometry):
                      an HONEST gap, never a false territory.

A polity is "territory_assumed" (needs review) when basis != measured.
The report focuses on polities overlapping the WINDOW (default 1860-1961).
Data magnitude per polity is attached from the layer-B matched_rows when present.
"""
import pandas as pd, numpy as np, json, os, sys
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
H = os.path.join(REPO, "pipelines/polity-autoimprove/state")
POLDB = os.path.join(REPO, "data/final/polities_database.csv")
GPKG = os.path.join(REPO, "data/final/polities_database.gpkg")
CONSTRUCTED = os.path.join(REPO, "data/geodata/constructed/constructed.geojson")

_ALLOWED_FLAGS = frozenset({"--check", "--splice", "--allow-collapsed-columns", "-h", "--help"})
_cli_args = sys.argv[1:]
if "-h" in _cli_args or "--help" in _cli_args:
    print("Usage: python3 pipelines/polity-autoimprove/04_territory_basis.py "
          "[--check | --splice [--allow-collapsed-columns] | --allow-collapsed-columns]")
    raise SystemExit(0)
_unknown_flags = [a for a in _cli_args if a not in _ALLOWED_FLAGS]
if _unknown_flags:
    print(f"FAIL: unknown argument(s) {_unknown_flags}. Allowed: {sorted(_ALLOWED_FLAGS)}",
          file=sys.stderr)
    raise SystemExit(2)
if "--check" in _cli_args and ("--splice" in _cli_args or "--allow-collapsed-columns" in _cli_args):
    print("FAIL: --check cannot be combined with --splice or --allow-collapsed-columns",
          file=sys.stderr)
    raise SystemExit(2)

WIN_LO, WIN_HI = 1860, 1961   # the concern window
SPAN_LONG = 25                # a span this long can't be one fixed border
DRIFT_TOL = 15                # vintage this far from period edge = real drift
DEAD_STATUS = frozenset({"retired", "superseded"})

pol = pd.read_csv(POLDB)

# has_geometry from the master gpkg (authoritative on what actually carries a polygon)
import geopandas as gpd, warnings
warnings.filterwarnings("ignore")
g = gpd.read_file(GPKG)
has_geom = {}
for _, r in g.iterrows():
    _c = r.polity_code
    _ok = r.geometry is not None and not r.geometry.is_empty
    has_geom[_c] = has_geom.get(_c, False) or _ok

# polygon_method (faithfulness label) for constructed/composed polygons
method = {}
if os.path.exists(CONSTRUCTED):
    cg = gpd.read_file(CONSTRUCTED)
    if "polygon_method" in cg.columns:
        method = {r.polity_code: str(r.polygon_method) for _, r in cg.iterrows()}

# priority signal: polities the territorial-evidence step (02) independently
# flagged (data magnitude step-change vs sibling period, README-known mismatch,
# polygon-vintage drift, or aggregate-contains-concurrent-data). An assumed_constant
# polity that ALSO trips 02 is a HIGH-PRIORITY review (real evidence its single
# polygon misrepresents the territory), vs a long-span border that was actually stable.
flagged_02 = set()
tf = os.path.join(H, "territorial_flagged.json")
if os.path.exists(tf):
    with open(tf, encoding="utf-8") as _fh:
        _titems = json.load(_fh)
    if isinstance(_titems, list):
        flagged_02 = {f["polity_code"] for f in _titems if isinstance(f, dict) and f.get("polity_code")}

# footnote-derived territorial coverage flags (committed; persists across runs,
# unlike the per-run stage-02 flags). Polities whose published figures carry a
# documented coverage caveat from FAO/IIA yearbook footnotes (inclusion/exclusion/
# boundary-vintage) — direct evidence the nominal territory differs from the
# reported one, so always a priority review regardless of polygon vintage.
footnote_flagged = set()
ff = os.path.join(H, "footnote_flags.csv")
if os.path.exists(ff):
    footnote_flagged = set(pd.read_csv(ff)["polity_code"].dropna())

# THE BORDER MEASUREMENT (stage 44). The `assumed_constant` rule below is a guess from SPAN
# LENGTH alone -- it compares no borders. 44_border_stability.py asks a year-stamped source
# (CShapes 2.0) whether the border actually moved inside the span, and how far our own polygon's
# area sits from that reference for the same years. Where the reference confirms the border held
# for the WHOLE span and the areas agree, `assumed_constant` is a false alarm and the row does
# not belong in the review queue: USA-1867-1959 (8,231 layer-B rows) is warned about for holding
# one border across 92 years, while CShapes records a single US border from 1886 to 1959.
#
# state/border_stability.csv IS committed, so both paths below can read it anywhere. It is
# declared volatile all the same: its own input (data/geodata/cshapes-2.0) is gitignored, so a
# local run after deleting the file would collapse these columns exactly as issue 573 describes.
border = {}
bs = os.path.join(H, "border_stability.csv")
if os.path.exists(bs):
    _b = pd.read_csv(bs, keep_default_na=False, dtype=str)
    border = {r["polity_code"]: r.to_dict() for _, r in _b.iterrows()}

# Agreement this close means the reference and our polygon describe the same ground; beyond it
# the two sources disagree about what the territory WAS (Sweden 1814-1905 sits at -41% because
# CShapes' "Sweden" is the union with Norway, ours is Sweden proper -- a definitional split, not
# a wrong polygon, which is why a gap alone never clears or condemns a row on its own).
BORDER_GAP_TOL_PCT = 2.0

# layer-B data magnitude per polity (optional hint)
#
# ORPHAN-CODE GUARD (issue 243). matched_rows.parquet is gitignored per-run state written
# by stage 01; `layerb_data_rows` below is the only column of the TRACKED territory_basis.csv
# derived from it. When a polity is re-spanned, the stale parquet keeps the OLD code, so its
# rows are attributed to a code the database no longer contains -- and this script, which
# only looks codes UP, silently commits 0 rows for the renamed polity. That is not a
# hypothetical: measured on main 2026-08-14, five codes carrying 799 rows were orphaned
# (SEN-1886-1959 471, CHL-1810-1883 168, LAO-1893-1953 89, TCD-1920-1960 46, LBY-1950-1951
# 25) and CHL-1810-1884 had to be dropped from validate_data_without_geometry's baseline
# because committed state said it received nothing.
#
# So refuse to write (or to validate) an accounting whose input describes a different polity
# set. The check costs one set difference and is the invariant that actually broke; it can
# only fire where the parquet exists at all, which is where the damage is authored.
rows_by_code = {}
mp = os.path.join(H, "matched_rows.parquet")
if os.path.exists(mp):
    m = pd.read_parquet(mp)
    rows_by_code = m[m.whep_code.notna()].groupby("whep_code").size().to_dict()
    _all_pol_codes = set(pol["polity_code"])
    if "wiki_status" in pol.columns:
        _live_pol_codes = set(
            pol.loc[~pol["wiki_status"].fillna("").astype(str).str.strip().isin(DEAD_STATUS), "polity_code"]
        )
    else:
        _live_pol_codes = _all_pol_codes
    _orphans = {c: n for c, n in rows_by_code.items() if c not in _live_pol_codes}
    if _orphans:
        print(f"FAIL: matched_rows.parquet attributes {sum(_orphans.values()):,} rows to "
              f"{len(_orphans)} code(s) the database does not contain or cannot route to, so "
              f"layerb_data_rows would undercount their successors:")
        for c, n in sorted(_orphans.items(), key=lambda t: (-t[1], t[0])):
            _why = "retired/superseded" if c in _all_pol_codes else "absent"
            print(f"  {c}  {n:,} rows  [{_why}]")
        print("  the parquet predates a re-span or retirement; regenerate it and rerun:\n"
              "    python3 pipelines/polity-autoimprove/01_match_and_findings.py\n"
              "    python3 pipelines/polity-autoimprove/02_territorial_evidence.py")
        sys.exit(1)

def classify(r):
    code = r.polity_code
    s, e = int(r.start_year), int(r.end_year)
    status = str(r.get("polygon_status") or "").strip().lower()
    src = str(r.get("polygon_source") or "").strip().lower()
    fy = r.get("polygon_feature_year")
    geo = has_geom.get(code, False)
    if status == "unassigned" or not geo or src in ("none", "", "nan"):
        return "unassigned", "no polygon (honest gap; never a false territory)"
    if pd.isna(fy):
        return "assumed_constant", "polygon present but no recorded vintage year"
    fy = int(fy)
    span = e - s
    meth = method.get(code, "")
    if meth in ("modern_proxy", "constructed_estimate"):
        return "back_projected", f"polygon_method={meth} (not a faithful-vintage border)"
    if fy > e:
        return "back_projected", f"polygon vintage {fy} is AFTER the period ends ({e}) — later/modern border applied back"
    if fy < s:
        return "back_projected", f"polygon vintage {fy} is BEFORE the period starts ({s})"
    # vintage inside [s, e]
    drift = max(fy - s, e - fy)
    if span >= SPAN_LONG and drift >= DRIFT_TOL:
        return "assumed_constant", f"single {fy} polygon held across a {span}y span ({s}-{e}); borders may have changed"
    return "measured", f"vintage {fy} faithful to period {s}-{e}"

_OUT_COLUMNS = [
    "polity_code", "polity_name", "start_year", "end_year",
    "polygon_source", "polygon_feature_year", "polygon_status",
    "overlaps_1860_1961", "territory_basis", "territory_assumed",
    "priority_review", "border_check", "border_source_gap_pct",
    "basis_reason", "layerb_data_rows",
]
recs = []
for _, r in pol.iterrows():
    if pd.isna(r.start_year) or pd.isna(r.end_year):
        print(f"FAIL: polity {r.polity_code!r} has missing start_year/end_year", file=sys.stderr)
        sys.exit(1)
    s, e = int(r.start_year), int(r.end_year)
    overlaps = (s <= WIN_HI) and (e >= WIN_LO)
    basis, reason = classify(r)
    fn = r.polity_code in footnote_flagged
    # the measurement, where there is one, overrides the span-length guess about whether this
    # row's single polygon is an ASSUMPTION -- but only when both halves agree: the reference
    # must hold one border across the whole span AND our area must match it.
    _b = border.get(r.polity_code) if border.get(r.polity_code) is not None else {}
    bchk = _b.get("border_verdict", "")
    bgap = _b.get("source_gap_pct", "")
    try:
        _gap_ok = abs(float(bgap)) <= BORDER_GAP_TOL_PCT
    except (TypeError, ValueError):
        _gap_ok = False
    border_confirms = (bchk == "stable_confirmed") and _gap_ok
    assumed = (basis != "measured") and not border_confirms
    if border_confirms and basis != "measured":
        reason = (reason + f"; border VERIFIED STABLE across the whole span against CShapes "
                           f"(area agrees within {abs(float(bgap)):.2f}%), so the single polygon "
                           f"is not an assumption")
    is_prio = ((basis in ("assumed_constant", "back_projected"))
               and (r.polity_code in flagged_02) and not border_confirms) or fn
    if fn:
        reason = reason + "; footnote coverage caveat (FAO/IIA yearbook)"
    recs.append({
        "polity_code": r.polity_code, "polity_name": r.polity_name,
        "start_year": s, "end_year": e,
        "polygon_source": r.get("polygon_source"),
        "polygon_feature_year": (int(r.polygon_feature_year) if pd.notna(r.get("polygon_feature_year")) else None),
        "polygon_status": r.get("polygon_status"),
        "overlaps_1860_1961": overlaps,
        "territory_basis": basis, "territory_assumed": assumed,
        "priority_review": is_prio,
        "border_check": bchk, "border_source_gap_pct": bgap,
        "basis_reason": reason, "layerb_data_rows": int(rows_by_code.get(r.polity_code, 0)),
    })

out = pd.DataFrame(recs, columns=_OUT_COLUMNS)
_DEST = os.path.join(H, "territory_basis.csv")

# --check mirrors the write_*.py convention in scripts/: regenerate in memory and compare,
# exiting 1 on drift, so staleness is a CI failure rather than something a reader has to
# notice. Added 2026-08-05 after this file was found 122 commits behind the database it
# describes -- 721 rows against 749, with 28 polities simply absent. A derived file with no
# freshness check is a file that silently stops describing its input, and this one feeds the
# territory-basis assessment that answers "is WHEP carrying 1860-1961 data on borders that
# were not the real territory" -- so 28 missing rows read as 28 polities with nothing to
# worry about.
# THE UNTRACKED / VOLATILE INPUTS, named once and used by BOTH paths below. --check skips these
# columns when their input is absent; the write path REFUSES, because the same absence that
# makes a column uncomparable also makes it destructive to write (issue 573).
_PRODUCER = {
    "layerb_data_rows": "01_match_and_findings.py",
    "priority_review": "02_territorial_evidence.py",
    "border_check": "44_border_stability.py",
    "border_source_gap_pct": "44_border_stability.py",
    "territory_assumed": "44_border_stability.py",
    "basis_reason": "44_border_stability.py",
}
_VOLATILE = {
    "layerb_data_rows": os.path.join(H, "matched_rows.parquet"),
    "priority_review": os.path.join(H, "territorial_flagged.json"),
    "border_check": os.path.join(H, "border_stability.csv"),
    "border_source_gap_pct": os.path.join(H, "border_stability.csv"),
    "territory_assumed": os.path.join(H, "border_stability.csv"),
    "basis_reason": os.path.join(H, "border_stability.csv"),
}
_missing = sorted(c for c, src in _VOLATILE.items() if not os.path.exists(src))
if not os.path.exists(bs) and "priority_review" not in _missing:
    _missing = sorted(set(_missing) | {"priority_review"})

if "--check" in sys.argv:
    import io
    import csv as _csv

    # TWO OF THIS SCRIPT'S INPUTS ARE UNTRACKED, so CI can never reproduce every column.
    #   state/matched_rows.parquet    -> layerb_data_rows   (layer B lives outside the repo)
    #   state/territorial_flagged.json -> priority_review   (written per-run by stage 02)
    # state/footnote_flags.csv IS committed, so basis_reason is reproducible everywhere.
    #
    # The first version of this check compared the whole frame and turned main red within
    # minutes of merging: CI reported "749 committed rows vs 749 regenerated", identical
    # counts with differing content, because both columns collapse to 0/False without their
    # inputs. Comparing everything looked stricter and was simply broken in the only
    # environment that runs it automatically.
    #
    # So: compare every column when both inputs are present, and otherwise compare the
    # columns that ARE reproducible -- which still catches the failure this check exists for
    # (a polity missing from the file, or a basis reclassified), and says which comparison it
    # performed rather than implying full coverage.

    if not os.path.exists(_DEST):
        print(f"FAIL: {_DEST} missing; run this script without --check")
        raise SystemExit(1)

    committed = pd.read_csv(_DEST, keep_default_na=False, dtype=str)
    fresh = pd.read_csv(io.StringIO(out.to_csv(index=False)), keep_default_na=False, dtype=str)

    problems = []
    if list(committed.columns) != list(fresh.columns):
        _miss_c = [c for c in fresh.columns if c not in committed.columns]
        _extra_c = [c for c in committed.columns if c not in fresh.columns]
        problems.append(
            f"column mismatch: missing={_miss_c}, extra={_extra_c} "
            f"(committed={list(committed.columns)} vs expected={list(fresh.columns)})"
        )

    cf = set(fresh["polity_code"]) if "polity_code" in fresh.columns else set()
    cc = set(committed["polity_code"]) if "polity_code" in committed.columns else set()
    if "polity_code" in committed.columns:
        _dup_c = sorted(committed.loc[committed["polity_code"].duplicated(), "polity_code"].unique())
        if _dup_c:
            problems.append(f"duplicate polity_code(s) in committed file: {_dup_c[:10]}")
    if "polity_code" in fresh.columns:
        _dup_f = sorted(fresh.loc[fresh["polity_code"].duplicated(), "polity_code"].unique())
        if _dup_f:
            problems.append(f"duplicate polity_code(s) in database: {_dup_f[:10]}")
    if not problems:
        if cf - cc:
            problems.append(f"in the database but MISSING from the committed file: {sorted(cf - cc)}")
        if cc - cf:
            problems.append(f"in the committed file but no longer in the database: {sorted(cc - cf)}")

    compared = [c for c in fresh.columns if c not in _missing]
    compare_cols = [c for c in compared if c != "polity_code"]
    if not problems:
        a = committed.set_index("polity_code")[compare_cols].sort_index()
        b = fresh.set_index("polity_code")[compare_cols].sort_index()
        for code in a.index:
            for col in compare_cols:
                if a.at[code, col] != b.at[code, col]:
                    problems.append(
                        f"{code} {col}: committed {a.at[code, col]!r} != regenerated "
                        f"{b.at[code, col]!r}"
                    )
                    if len(problems) > 12:
                        break
            if len(problems) > 12:
                problems.append("... further differences suppressed")
                break

    if problems:
        print(f"FAIL: territory_basis.csv is stale ({len(cc)} committed rows vs {len(cf)} "
              f"regenerated)")
        for line in problems:
            print(f"  {line}")
        print("  rerun: python3 pipelines/polity-autoimprove/04_territory_basis.py "
              "(--splice if layer B / stage 02 outputs are absent here)")
        raise SystemExit(1)

    if _missing:
        print(f"OK: territory_basis.csv matches the database ({len(fresh)} polities); "
              f"{len(compared)} of {len(fresh.columns)} columns compared -- "
              f"{_missing} need untracked inputs and were skipped")
    else:
        print(f"OK: territory_basis.csv matches the database ({len(fresh)} polities, "
              f"all {len(fresh.columns)} columns)")
    raise SystemExit(0)

# --splice: THE SUPPORTED REPLACEMENT FOR HAND-EDITING territory_basis.csv (issue 573).
#
# Most PRs change the polity set or the tracked basis columns (dates, polygon vintage, basis_reason)
# on a machine WITHOUT layer B or a fresh stage-02 run, so the full regeneration refuses (below)
# and contributors used to splice the new rows into the CSV by hand. This does the same thing
# deterministically: every column the TRACKED inputs determine is regenerated, and each column
# whose untracked input is absent keeps its committed value, matched by polity_code.
# A polity that has no committed row cannot be spliced (its value was never computed), so any
# such code leaves that column in `_missing` and the guard below refuses, naming the stage to run
# (--allow-collapsed-columns instead gives only those NEW rows the collapsed value).
# A full pipeline run (01 -> 02 -> 04) followed by --check agrees with a splice for every column
# the splice can see; only layer B / stage 02 can refresh the volatile columns themselves.
if "--splice" in sys.argv and _missing and os.path.exists(_DEST):
    _prior_df = pd.read_csv(_DEST, keep_default_na=False, dtype=str)
    if "polity_code" not in _prior_df.columns or _prior_df["polity_code"].duplicated().any():
        print(f"FAIL: cannot --splice from {_DEST}: missing or duplicate polity_code column",
              file=sys.stderr)
        sys.exit(1)
    _prior = _prior_df.set_index("polity_code")
    _new = [c for c in out["polity_code"] if c not in _prior.index]
    for _c in list(_missing):
        if _c not in _prior.columns:
            continue
        if _new and "--allow-collapsed-columns" not in sys.argv:
            print(f"splice: `{_c}` NOT spliced -- no committed value for {len(_new)} polit"
                  f"{'y' if len(_new) == 1 else 'ies'} ({', '.join(_new[:8])}"
                  f"{', ...' if len(_new) > 8 else ''}); run {_PRODUCER[_c]}, or add "
                  f"--allow-collapsed-columns to give ONLY those new rows the collapsed value")
            continue
        _mapped = out["polity_code"].map(_prior[_c])
        _has_prior = _mapped.notna()
        if out[_c].dtype == bool:
            _parsed = _mapped.fillna("").astype(str).str.strip().str.lower().eq("true")
            out[_c] = out[_c].where(~_has_prior, _parsed)
        elif pd.api.types.is_integer_dtype(out[_c]):
            _parsed = pd.to_numeric(_mapped, errors="coerce").fillna(0).astype(int)
            out[_c] = out[_c].where(~_has_prior, _parsed)
        else:
            out[_c] = out[_c].where(~_has_prior, _mapped.fillna(""))
        _missing.remove(_c)
        print(f"splice: `{_c}` kept from the committed file (input "
              f"{os.path.basename(_VOLATILE[_c])} absent)")

# REFUSE TO WRITE A COLUMN THIS RUN CANNOT COMPUTE (issue 573).
#
# Both volatile columns collapse to a constant when their input is absent -- `priority_review`
# to False, `layerb_data_rows` to 0 -- and `out.to_csv` then publishes that collapse over real
# values, exit 0, no output naming the loss. Measured on 2026-09-01 with territorial_flagged.json
# absent: priority_review went 116 True -> 27 True, DELETING 89 flags that
# pipelines/footnote-territory-extraction/validate_proposals.py reads. #573 records that this
# regeneration was run and very nearly committed during that investigation.
#
# The asymmetry is the whole point. --check can safely DEGRADE on a missing input, because
# comparing fewer columns is merely weaker. The write path cannot: writing fewer columns' worth
# of truth is not weaker, it is wrong, and it overwrites the only copy. So the same condition
# that makes --check skip a column makes writing refuse.
#
# This does NOT decide #573's remedy (exclude the column / commit the input / drop the column).
# It removes the destructive path, which every one of those options requires anyway.
#
# Deliberately conditioned on _DEST existing, so bootstrapping a fresh file still works -- there
# is nothing to destroy when there is no committed file, and requiring untracked inputs to create
# one would make the file unbootstrappable on a clean checkout.
if _missing and os.path.exists(_DEST) and "--allow-collapsed-columns" not in sys.argv:
    _prior = pd.read_csv(_DEST, keep_default_na=False, dtype=str)
    _lost = []
    if "polity_code" in _prior.columns and not _prior["polity_code"].duplicated().any():
        _prior_idx = _prior.set_index("polity_code")
        _out_idx = out.set_index("polity_code")
        _shared = _prior_idx.index.intersection(_out_idx.index)
        for _c in _missing:
            if _c not in _prior_idx.columns or not len(_shared):
                continue
            _now = _out_idx.loc[_shared, _c].astype(str)
            _was = _prior_idx.loc[_shared, _c].astype(str)
            _n = int((_now != _was).sum())
            if _n:
                _lost.append(f"{_c}: {_n} of {len(_shared)} rows would change "
                             f"(input {os.path.basename(_VOLATILE[_c])} is absent)")
    print("REFUSING TO WRITE: this run cannot compute "
          + ", ".join(f"`{c}`" for c in _missing)
          + ", so writing would overwrite committed values with collapsed ones.")
    for _m in _lost:
        print(f"  {_m}")
    if not _lost:
        print("  (no rows would change right now, but the inputs are still absent -- "
              "refusing rather than relying on that holding)")
    print("Fix: regenerate the missing input(s) first --")
    for _c in _missing:
        _src = _VOLATILE[_c]
        # NAMED PER COLUMN, not inferred from the extension. The two-way guess this replaces
        # ("parquet -> stage 01, else stage 02") told anyone hitting the border_check refusal to
        # run 02_territorial_evidence.py, which does not write that file and never would.
        _stage = _PRODUCER.get(_c, "the stage that writes it")
        print(f"  {_c:<18s} needs state/{os.path.basename(_src)}  (run {_stage})")
    print("Or, when only TRACKED inputs changed (polity set, dates, polygons), pass --splice: it "
          "regenerates every reproducible column and keeps these from the committed file.")
    print("Or pass --allow-collapsed-columns to write the collapse deliberately. See issue 573.")
    raise SystemExit(1)

out.to_csv(_DEST, index=False)

ORDER = ["measured", "assumed_constant", "back_projected", "unassigned"]
print(f"classified {len(out)} polities -> state/territory_basis.csv\n")
print("ALL polities by territory_basis:")
for b in ORDER:
    sub = out[out.territory_basis == b]
    print(f"  {b:18s} {len(sub):>4} polities")

win = out[out.overlaps_1860_1961]
print(f"\n=== WINDOW {WIN_LO}-{WIN_HI}: {len(win)} polities overlap ===")
for b in ORDER:
    sub = win[win.territory_basis == b]
    print(f"  {b:18s} {len(sub):>4} polities  {int(sub.layerb_data_rows.sum()):>8,} layer-B rows")

prio = win[win.priority_review].sort_values("layerb_data_rows", ascending=False)
print(f"\n=== {len(prio)} window polities are PRIORITY_REVIEW "
      f"(assumed/back-projected AND flagged by stage 02, OR footnote coverage caveat) ===")
print(f"    ({len(footnote_flagged)} polities carry FAO/IIA footnote coverage flags)")
for _, r in prio.head(30).iterrows():
    print(f"  {r.polity_code:18s} {r.territory_basis:16s} {r.basis_reason[:60]:60s} [{r.layerb_data_rows}r]")
