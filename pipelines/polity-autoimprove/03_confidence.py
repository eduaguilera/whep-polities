#!/usr/bin/env python3
"""Stage 3 (deterministic): assign a CONFIDENCE CLASS to every match assertion
(label, source, polity, year-range), so we can triage — auto-trust the safe
buckets (after a sample audit), send only the uncertain ones to agents.

A confidence class is NOT a correctness verdict — it records which independent
signals AGREED (iso, name, alias) and which risk flags fired (iso-name mismatch,
boundary year, territorially-flagged polity). Reproducible, free.
"""
import pandas as pd, numpy as np, json, os, sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from matchlib import norm, label_key, has_qualifier
from atomic import write_csv_atomic

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
H = os.path.join(REPO, "pipelines/polity-autoimprove/state")
POLDB = os.path.join(REPO, "data/final/polities_database.csv")
DEAD_STATUS = ("retired", "superseded")


def _toks(s):
    return {t for t in norm(s).split() if len(t) >= 3}


def _clean_iso(val):
    if pd.isna(val):
        return ""
    s = str(val).strip()
    return "" if not s or s.lower() in ("nan", "na", "none") else s.upper()


def _safe_int(val):
    if pd.isna(val):
        return None
    f = float(val)
    return int(f) if np.isfinite(f) else None


def _name_matches_label(lab, p):
    """WP-P5 qualifier-preserving name agreement check between source label and polity."""
    if not (_toks(lab) & p["toks"]):
        return False
    if has_qualifier(lab):
        qual_toks = set(label_key(lab).split()) - set(norm(lab).split())
        if not qual_toks or not (qual_toks <= p["full_all_toks"]):
            return False
    return True


pol = pd.read_csv(POLDB)
if "wiki_status" in pol.columns:
    pol = pol[~pol["wiki_status"].fillna("").astype(str).str.strip().isin(DEAD_STATUS)]
P = {
    r.polity_code: {
        "iso": _clean_iso(r.get("iso3_code")),
        "name": r.polity_name,
        "toks": _toks(r.polity_name),
        "full_all_toks": set(label_key(r.polity_name).split()),
        "s": _safe_int(r.get("start_year")),
        "e": _safe_int(r.get("end_year")),
    }
    for _, r in pol.iterrows()
}
terr = set()
tf = os.path.join(H, "territorial_flagged.json")
if os.path.exists(tf):
    with open(tf, encoding="utf-8") as _fh:
        _titems = json.load(_fh)
    if isinstance(_titems, list):
        terr = {f["polity_code"] for f in _titems if isinstance(f, dict) and f.get("polity_code")}

m = pd.read_parquet(os.path.join(H, "matched_rows.parquet"))
mm = m[m.whep_code.notna()].copy()
mm["lab"] = mm.country.fillna("").astype(str).str.lower().str.strip()
mm["src_clean"] = mm.source.fillna("").astype(str)
mm["y"] = pd.to_numeric(mm.year, errors="coerce")

NAME_METHODS = frozenset({
    "name", "tokenset", "alias", "applied_alias",
    "applied_alias_back_cast", "name_after_iso_year_gap",
})
ALIAS_METHODS = frozenset({"applied_alias", "applied_alias_back_cast"})

rows = []
for (lab, src, code), g in mm.groupby(["lab", "src_clean", "whep_code"]):
    if code not in P:
        continue
    p = P[code]
    _meths = [str(x).strip() for x in g.match_method.dropna().tolist() if str(x).strip()]
    if _meths:
        _mc = Counter(_meths)
        _mx = max(_mc.values())
        meth = sorted(k for k, n in _mc.items() if n == _mx)[0]
    else:
        meth = ""
    isos = {str(x).strip().upper() for x in g.iso3c.dropna().unique() if str(x).strip()}
    iso_present = bool(isos)
    iso_ok = iso_present and bool(p["iso"]) and p["iso"] in isos
    iso_conflict = iso_present and not iso_ok
    name_ok = (meth in NAME_METHODS) or _name_matches_label(lab, p)
    y = g.y[np.isfinite(g.y)]
    ymin, ymax = (int(y.min()), int(y.max())) if len(y) else (None, None)
    # base class
    if meth in ALIAS_METHODS:
        cls = "asserted_alias"                                # our own rule (trust = its recorded basis/confidence)
    elif iso_ok and name_ok:
        cls = "safe_iso_name"                                 # two signals agree
    elif name_ok and not iso_present:
        cls = "ok_name_only"                                  # exact/alias name, no iso to cross-check
    elif iso_ok and not name_ok:
        cls = "suspect_iso_only"                              # iso matches, name doesn't (classic silent FP)
    elif iso_conflict:
        cls = "suspect_iso_conflict"                          # name matched but data iso disagrees
    else:
        cls = "review_weak"
    flags = []
    if code in terr:
        flags.append("territory_flag")   # polity has a known territorial/extent question
    rows.append([lab, src, code, ymin, ymax, int(len(g)), meth, iso_ok, name_ok, cls, ";".join(flags)])

# Column names are the repo-wide vocabulary (issue 95): the label is `source_label`,
# the row count `observed_rows`. `year_min`/`year_max` deliberately stay: they are the
# span the data was OBSERVED over, not the span a rule routes (`year_start`/`year_end`),
# and collapsing the two would make an alias registry and an observation log look joinable.
COLS = [
    "source_label", "source", "polity_code", "year_min", "year_max",
    "observed_rows", "method", "iso_ok", "name_ok", "confidence_class", "risk_flags",
]
out = pd.DataFrame(rows, columns=COLS)
csv_rows = [
    {c: ("" if v is None else v) for c, v in zip(COLS, r)}
    for r in rows
]
write_csv_atomic(os.path.join(H, "match_confidence.csv"), COLS, csv_rows)

SAFE = frozenset({"safe_iso_name", "ok_name_only", "asserted_alias"})
print(f"assertions: {len(out)} | rows: {int(out.observed_rows.sum()):,}\n")
print("by confidence_class (assertions | rows):")
for c, g in out.groupby("confidence_class").agg(n=("source_label", "size"), rows=("observed_rows", "sum")).sort_values("rows", ascending=False).iterrows():
    print(f"  {c:22s} {int(g.n):>5} assertions  {int(g.rows):>9,} rows  [{'SAFE' if c in SAFE else 'REVIEW'}]")
flagged = out[out.risk_flags != ""]
print(f"\nwith risk flags (boundary / territory_flag): {len(flagged)} assertions, {int(flagged.observed_rows.sum()):,} rows")
review = out[(~out.confidence_class.isin(SAFE)) | (out.risk_flags != "")]
print(f"\n=> REVIEW set (suspect classes OR risk-flagged): {len(review)} assertions, {int(review.observed_rows.sum()):,} rows")
print(f"=> SAFE & unflagged (sample-audit only):           {len(out)-len(review)} assertions")
