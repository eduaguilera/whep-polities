#!/usr/bin/env python3
"""Source-agnostic intake: any table with country/area labels + years -> assertions.

This is the entry point for onboarding a NEW dataset (or re-deriving the
existing layer-B universe). It runs the deterministic pass (matchlib: alias ->
iso -> name routing + year containment) and emits one EVIDENCE BUNDLE per
distinct assertion:

    (label, source, year_segment) -> candidate polity

The candidate is UNVERIFIED routing. Verification — "does the source's
reporting territory under this label equal the candidate polity's territory?"
— is agent work (verify_assertions.workflow.js), done once per assertion and
banked in review_ledger.csv with an evidence hash.

Usage:
  python3 pipelines/polity-autoimprove/00_intake.py \
    --input data.parquet --label-col country --year-col year \
    [--iso-col iso3c] [--value-col value] [--item-col item] [--indicator-col indicator] \
    [--unit-col unit] \
    [--period-col period] [--aggregate-col is_aggregate] [--prior-code-col polity_code] \
    (--source-col source | --source-tag mydata) \
    [--out pipelines/polity-autoimprove/state/assertions.json]

Ledger-aware: assertions whose FULL key is banked correct/fixed with a matching
evidence_hash AND a protocol_version at least the current one get status
"banked"; everything else is "pending" (never seen) or "reopened" (banked, but
the evidence changed, the verification RULES did, or the only ledger cover is a
pre-assertion-era bare-label row with no hash — see the legacy branch below) for
the verification workflow.
"""
import pandas as pd, numpy as np, json, csv, os, sys, argparse, hashlib, re, tempfile
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from matchlib import Matcher, norm, label_key, eff_year, period_span
from protocol import protocol_version, ledger_protocol_version
import extdata


def _as_bool_mask(series):
    """Parse an aggregate-flag column across bool, nullable boolean, numeric, and CSV strings."""
    if pd.api.types.is_bool_dtype(series):
        return series.fillna(False).astype(bool)
    if pd.api.types.is_numeric_dtype(series):
        return series.fillna(0).astype(float).ne(0.0)
    def _one(v):
        if pd.isna(v):
            return False
        if isinstance(v, (bool, np.bool_)):
            return bool(v)
        return str(v).strip().lower() in ("true", "1", "yes", "t")
    return series.map(_one).astype(bool)


def _safe_mode(series, default=""):
    """Deterministic mode over non-null values, falling back to `default` when empty."""
    vals = series.dropna()
    if not len(vals):
        return default
    counts = Counter(vals.tolist())
    max_n = max(counts.values())
    return sorted((k for k, n in counts.items() if n == max_n), key=str)[0]


def _write_json_atomic(path, obj):
    """Write strict RFC-8259 JSON via same-directory temp file and atomic os.replace."""
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(obj, fh, indent=1, default=str, allow_nan=False)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT_DIR = os.path.join(REPO, "pipelines/polity-autoimprove/state")
POLDB = os.path.join(REPO, "data/final/polities_database.csv")
COMMON_NAMES = extdata.COMMON_NAMES

ap = argparse.ArgumentParser()
ap.add_argument("--input", required=True)
ap.add_argument("--label-col", required=True)
ap.add_argument("--year-col", required=True)
ap.add_argument("--iso-col")
ap.add_argument("--value-col")
ap.add_argument("--item-col")
ap.add_argument("--indicator-col",
                help="column naming the MEASURE within an item code. Some sources reuse ONE item "
                     "code for several unrelated measures (issue 13: FAO-1952's "
                     "r_fao_population_1952_10_18 carries total population, agricultural population, "
                     "population economically active in agriculture and its male/female splits). "
                     "Keying staple medians on the item code alone then mixes them and produces a "
                     "median that is no measure at all. Pass this and the bundle reports each "
                     "measure separately as 'item [indicator]'.")
ap.add_argument("--unit-col")
ap.add_argument("--period-col")
ap.add_argument("--aggregate-col", help="boolean column: True rows are aggregates, dropped")
ap.add_argument("--prior-code-col", help="column with prior polity codes; trusted only if a valid period code")
ap.add_argument("--source-col", help="column naming the source per row")
ap.add_argument("--source-tag", help="fixed source tag when the table is one source")
ap.add_argument("--out", default=os.path.join(OUT_DIR, "assertions.json"))
A = ap.parse_args()
if not A.source_col and not A.source_tag:
    ap.error("one of --source-col / --source-tag is required")

# ---------- load ----------
df = pd.read_parquet(A.input) if A.input.lower().endswith(".parquet") else pd.read_csv(A.input)
_req_cols = [c for c in (A.label_col, A.year_col, A.iso_col, A.value_col, A.item_col,
                         A.indicator_col, A.unit_col, A.period_col, A.aggregate_col,
                         A.prior_code_col, A.source_col) if c]
_missing_cols = [c for c in _req_cols if c not in df.columns]
if _missing_cols:
    raise SystemExit(
        f"00_intake: missing column(s) {_missing_cols} in {A.input} "
        f"(present: {list(df.columns)})"
    )
n_raw = len(df)
if A.aggregate_col:
    df = df[~_as_bool_mask(df[A.aggregate_col])]

# REFUSE a period column that is present and unused (issue 434). matchlib.eff_year exists to read
# "the END year of a period-average label like 1934-1938", and 5.12% of layer B carries its year ONLY
# there. Without --period-col those rows arrive as year=NA, so any label/candidate group whose only
# rows are period rows gets years_observed "None-None" -- and 12_triage_assertions.py:149 raises
# ValueError on that, which froze the triage queue entirely. The failure was silent for exactly the
# reason a warning would not have helped: the run still printed a healthy routing percentage.
#
# Measured on the production input: passing --period-col changes NO row count (189,849 either way) and
# no assertion count (1,074), but takes null spans 14 -> 0 and reconciles 65 of the 71 triage keys the
# period-blind run cannot express. So there is no tradeoff to weigh -- an unused period column is
# always a mistake, which is why this refuses rather than warns.
if not A.period_col and "period" in getattr(df, "columns", ()):
    raise SystemExit(
        "00_intake: the input carries a `period` column but --period-col was not passed, so every "
        "row whose year lives only in a period label (e.g. '1909-1913') arrives undatable and its "
        "assertion gets a 'None-None' span that 12_triage_assertions.py cannot parse (issue 434).\n"
        "  fix: add `--period-col period` to the invocation\n"
        "  if the column genuinely is not a period-average label, rename it in the input first.")

w = pd.DataFrame({
    "label": df[A.label_col],
    "year":  pd.to_numeric(df[A.year_col], errors="coerce"),
    "iso":   df[A.iso_col] if A.iso_col else None,
    "source": df[A.source_col] if A.source_col else A.source_tag,
    "item":  df[A.item_col] if A.item_col else None,
    "value": pd.to_numeric(df[A.value_col], errors="coerce") if A.value_col else np.nan,
    "unit":  df[A.unit_col] if A.unit_col else None,
    "period": df[A.period_col] if A.period_col else None,
})
# `series` is what staple magnitudes are keyed on: the item code, qualified by the
# indicator WHERE ONE ITEM CODE CARRIES MORE THAN ONE MEASURE. Without this the
# median is taken across incommensurable measures — issue 13's whole confusion:
# FAO-1952's single population item code holds total population AND agricultural
# population AND population economically active in agriculture, so Turkey's
# "population" median came out 6,086k, which is the midpoint of ten mixed rows
# and not any figure the yearbook prints. Item codes with a single indicator are
# left unqualified, so bundles for every other source are byte-identical and no
# banked verdict is reopened.
w["series"] = w["item"]
if A.indicator_col:
    ind = df[A.indicator_col].reindex(w.index)
    multi = {it for it, n in ind.groupby(w["item"]).nunique().items() if n > 1}
    mix = w["item"].isin(multi) & ind.notna()
    w.loc[mix, "series"] = w.loc[mix, "item"].astype(str) + " [" + ind[mix].astype(str) + "]"
    print(f"indicator-split series: {len(multi)} item code(s) carry >1 indicator, "
          f"{int(mix.sum()):,} rows qualified")
print(f"input: {n_raw:,} rows ({len(w):,} after aggregate filter)")

# ---------- deterministic pass ----------
M = Matcher(POLDB, applied_aliases_csv=os.path.join(OUT_DIR, "applied_aliases.csv"),
            common_names_csv=COMMON_NAMES)
prior = None
if A.prior_code_col:
    prior = df[A.prior_code_col].where(df[A.prior_code_col].isin(M.valid_codes))
    prior = prior.reindex(w.index)

fam_cache = {}
def _assign(row):
    y = eff_year(row.year, row.period)
    iso = row.iso if isinstance(row.iso, str) else None
    if pd.isna(row.year) and period_span(row.period) is not None:
        return M.assign_period(row.label, iso, row.source, row.period, fam_cache) + (y,)
    return M.assign(row.label, iso, row.source, y, fam_cache) + (y,)

if len(w):
    res = w.apply(_assign, axis=1, result_type="expand")
    res.columns = ["code", "status", "how", "eff_year"]
else:
    res = pd.DataFrame(columns=["code", "status", "how", "eff_year"], index=w.index)
w = pd.concat([w, res], axis=1)
if prior is not None:
    trusted = prior.notna()
    w.loc[trusted, "code"] = prior[trusted]
    w.loc[trusted, "status"] = "matched"
    # keep the resolver's 'how' when it agrees; label pure prior-trust distinctly
    w.loc[trusted & (res["code"] != prior), "how"] = "prior"
matched = w.code.notna()
route_pct = round(100 * matched.mean(), 1) if len(w) else 0.0
print(f"deterministic pass: {matched.sum():,}/{len(w):,} rows routed ({route_pct:.1f}%)")

# ---------- ledger ----------
LEDGER = os.path.join(OUT_DIR, "review_ledger.csv")
banked = {}
if os.path.exists(LEDGER):
    with open(LEDGER, newline="", encoding="utf-8") as _fh:
        for r in csv.DictReader(_fh):
            if (r.get("status") or "").strip() in ("correct", "fixed") and r.get("key"):
                banked[r["key"].strip().lower()] = r

def _hash(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()[:16]

# ---------- verification protocol ----------
# The evidence_hash reopens a banked assertion when its DATA changes; the
# protocol version reopens it when the RULES it was judged under change. The
# version is declared in verify_assertions.workflow.js (where the substantive
# rules live) and stamped into the ledger by apply_verdicts.py, so a bump there
# reopens every row banked below it — no hand-picking of keys.
PROTOCOL = protocol_version()
n_proto_reopened = 0
n_legacy_reopened = 0

# ---------- verified source reporting conventions ----------
# Accumulated by assertion verification: what a given source's label/series
# ACTUALLY measures (e.g. FAO-1952 "population" is not total population; IIA
# "Russian Federation" is whole-USSR). Attached to matching bundles so each
# verifier starts from what earlier verifiers established instead of
# re-discovering it. Patterns are '*' (any) or a normalized substring.
CONVENTIONS = os.path.join(OUT_DIR, "source_conventions.csv")
conventions = []
if os.path.exists(CONVENTIONS):
    with open(CONVENTIONS, newline="", encoding="utf-8") as _fh:
        conventions = list(csv.DictReader(_fh))
def conventions_for(label, source, items):
    out = []
    # The label side keeps its bracketed qualifiers (matchlib.label_key); items still use norm.
    ln, items_n = label_key(label), [norm(i) for i in items]
    for c in conventions:
        if (c.get("source") or "*").strip() not in ("*", str(source)): continue
        lp = label_key(c.get("label_pattern") or "*")
        if lp not in ("", "*") and lp not in ln: continue
        ip = norm(c.get("item_pattern") or "*")
        if ip not in ("", "*") and not any(ip in i for i in items_n): continue
        out.append({"convention": c.get("convention"), "evidence": c.get("evidence"),
                    "verified": c.get("verified")})
    return out

# ---------- wiki page substance ----------
# wiki_status alone is not trustworthy: 10 of 72 pages flagged `reviewed` are
# thin stubs with zero source citations (the whole IND and IDN chains). So the
# bundle carries the page's measurable depth — size and citation count — and the
# verifier judges substance rather than a label.
def page_stats(code):
    fp = os.path.join(REPO, "wiki/polities", f"{str(code).lower()}.md")
    if not os.path.exists(fp): return {"exists": False}
    with open(fp, encoding="utf-8") as _fh:
        txt = _fh.read()
    return {"exists": True, "bytes": len(txt),
            "source_citations": len(re.findall(r"\]\(\.\./sources/", txt)),
            "has_todo_markers": ("(to be documented)" in txt)}

# ---------- assertions: one evidence bundle per (label, source, candidate) ----------
polmeta = {r.polity_code: r for _, r in M.pol.iterrows()}
def staples(grp, k=5):
    """median magnitude for the group's top-k series (the data's own scale)."""
    if grp.series.isna().all() or grp.value.isna().all(): return {}
    out = {}
    vc = grp.series.value_counts()
    top = sorted(vc.index, key=lambda x: (-int(vc[x]), str(x)))[:k]
    for it in top:
        sub = grp[grp.series == it]
        v = pd.to_numeric(sub.value, errors="coerce")
        v = v[np.isfinite(v)]
        if not len(v): continue
        u = str(_safe_mode(sub.unit, default=""))
        out[str(it)] = f"median {v.median():,.0f} {u} (n={len(v)})".strip()
    return out

mm = w[matched].copy()
# Group on the NORMALIZED label: raw case/spacing variants of one label
# ("China and Manchuria" vs "China and manchuria") are the SAME assertion, and
# grouping them separately produced duplicate keys — which silently corrupts
# banking, since a key maps to one ledger row and one evidence bundle.
# Keyed WITH its bracketed qualifiers (matchlib.label_key): `british india (excl burma)` is a
# different territory from `british india`, so it is a different assertion, not a spelling variant.
mm["label_n"] = mm["label"].map(label_key)
mm["source_clean"] = mm["source"].fillna("").astype(str)
assertions, by_label_src = [], defaultdict(list)
base_key_counts = Counter()
for (label_n, src, code), grp in mm.groupby(["label_n", "source_clean", "code"]):
    yrs = pd.to_numeric(grp.eff_year, errors="coerce")
    yrs = yrs[np.isfinite(yrs)]
    y0, y1 = (int(yrs.min()), int(yrs.max())) if len(yrs) else (None, None)
    by_label_src[(label_n, src)].append((code, y0, y1))
    base_key_counts[f"{label_n}|{src}|{y0}-{y1}"] += 1
_disambiguated = defaultdict(list)
for (label_n, src, code), grp in mm.groupby(["label_n", "source_clean", "code"]):
    label = _safe_mode(grp["label"], default="")          # most common raw spelling
    variants = sorted({str(x) for x in grp["label"].dropna().unique()})
    yrs = pd.to_numeric(grp.eff_year, errors="coerce")
    yrs = yrs[np.isfinite(yrs)]
    y0, y1 = (int(yrs.min()), int(yrs.max())) if len(yrs) else (None, None)
    # Disambiguate colliding base keys BEFORE ledger lookup so banked verdicts filed under the
    # emitted `k|candidate` key are matched on subsequent runs (issue 308), while non-colliding
    # keys keep their existing names untouched.
    base_key = f"{label_n}|{src}|{y0}-{y1}"
    if base_key_counts[base_key] > 1:
        key = f"{base_key}|{code}"
        _disambiguated[base_key].append(key)
    else:
        key = base_key
    pm = polmeta.get(code)
    _area = None
    if pm is not None and pd.notna(pm.get("polygon_area_km2")):
        _af = float(pm.polygon_area_km2)
        if np.isfinite(_af):
            _area = _af
    ev = {
        "key": key, "label_raw": str(label), "source": str(src),
        **({"label_variants": variants} if len(variants) > 1 else {}),
        "candidate": code,
        "route": sorted(grp.how.dropna().astype(str).unique().tolist()),
        "rows": int(len(grp)), "years_observed": f"{y0}-{y1}",
        "n_distinct_years": int(yrs.nunique()),
        "iso_in_data": (sorted({str(i) for i in grp.iso.dropna().unique()}) or [None])[0],
        "items_sample": sorted({str(i) for i in grp.series.dropna().unique()})[:5],
        "staple_magnitudes": staples(grp),
        "neighbor_segments": {f"{a}-{b}": c for c, a, b in by_label_src[(label_n, src)] if c != code},
        "candidate_meta": None if pm is None else {
            "polity_name": pm.polity_name, "period": f"{pm.start_year}-{pm.end_year}",
            "polity_type": pm.polity_type,
            "area_km2": _area,
            "polygon_status": pm.get("polygon_status"),
            # wiki_status is load-bearing for verification: 'draft' means the page
            # was written by an earlier (often autonomous) pass and NEVER
            # human-reviewed, so it is a prior hypothesis, not evidence. Verifying
            # against it without external corroboration is circular.
            "wiki_status": pm.get("wiki_status"),
            "polygon_feature_year": (None if pd.isna(pm.get("polygon_feature_year"))
                                     else str(pm.polygon_feature_year)),
            "wiki": f"wiki/polities/{str(code).lower()}.md",
            "wiki_page": page_stats(code)},
    }
    # hash covers the DATA evidence *and* the family structure the verdict was
    # judged against (candidate period + the label's other segments): adding or
    # re-dating a polity in the family changes the hash and REOPENS the banked
    # verdict — essential for "best_available" confirms that deferred to the
    # absence of a better-fitting polity
    # what earlier verification established about this source's labels/series
    ev["source_conventions"] = conventions_for(
        label, src, sorted({str(i) for i in grp.item.dropna().unique()}))
    ev["evidence_hash"] = _hash([ev["candidate"], ev["rows"], ev["years_observed"],
                                 ev["items_sample"], ev["staple_magnitudes"],
                                 ev["candidate_meta"]["period"] if ev["candidate_meta"] else None,
                                 sorted(ev["neighbor_segments"].items())])
    # ledger: full assertion key first, then legacy bare-label key
    row = banked.get(key.lower()) or banked.get(label_key(label))
    if row is not None and (row.get("evidence_hash") or "").strip() == ev["evidence_hash"]:
        # evidence unchanged — but was it judged under the CURRENT rules? A row
        # banked below the current protocol version is reopened exactly as a
        # changed hash reopens one: the verdict may be right, but nothing has
        # checked it against the rule that was added since.
        row_pv = ledger_protocol_version(row)
        if row_pv >= PROTOCOL:
            ev["status"] = "banked"
        else:
            ev["status"] = "reopened"
            ev["note"] = (f"[reopened: verification protocol v{row_pv or 'unstamped'} "
                          f"-> v{PROTOCOL} since banked "
                          f"(ledger last_run {row.get('last_run') or 'n/a'})]")
            n_proto_reopened += 1
    elif row is not None and row is banked.get(label_key(label)) and not (row.get("evidence_hash") or "").strip():
        # LEGACY bare-label banking, no evidence hash. This used to be reported as
        # its own terminal status ("banked_legacy") and skipped like a banked
        # assertion. It is not banked: the pre-assertion ledger recorded only that
        # a LABEL had been looked at, never that this (label, source, year-span) ->
        # polity claim was checked, and a bare label carries no hash, so nothing can
        # detect that the evidence has since moved.
        #
        # Worse, the fallback is keyed on the label alone, so it is a LIVE catch-all,
        # not a closed legacy tail: every assertion whose full key is absent from the
        # ledger — including segments that did not exist when the label was banked,
        # because the polity family was re-spanned or a new period was added since —
        # inherits "already reviewed" from a bare-label row and is never seen. That
        # is the mechanism the retired-polity bug hid behind (ARG-1800-2025,
        # GRC-1919-2025, F248-1920-1991 and 18 others absorbing 7,359 rows while
        # every one of those assertions read as banked). When this changed the tier
        # held 158 assertions / 4,635 layer-B rows over 89 labels, and its LARGEST
        # member was serbia|iia|1920-1944 at 573 rows — which cannot be a legacy
        # small-row remainder, since the label-level review of "serbia" (2026-07-02)
        # predates the SER-1918-1945 segment the key now routes to.
        #
        # So it reopens, in the vocabulary the rest of the pipeline already uses
        # (verify_assertions.workflow.js selects on pending/reopened): the debt
        # becomes scheduled work instead of an invisible skip. Nothing here judges
        # the routing — the 158 may well all be right; they have simply never been
        # asked at assertion level. See issue #8.
        ev["status"] = "reopened"
        ev["note"] = ("[reopened: label-level legacy banking only — ledger row "
                      f"'{row.get('key')}' ({row.get('status')}, last_run "
                      f"{row.get('last_run') or 'n/a'}) has no evidence_hash, so "
                      "this (label, source, span) assertion was never verified]")
        n_legacy_reopened += 1
    else:
        ev["status"] = "pending" if row is None else "reopened"
        if row is not None:
            ev["note"] = ("[reopened: evidence changed since banked "
                          f"(ledger last_run {row.get('last_run') or 'n/a'})]")
    assertions.append(ev)

# ---------- unresolved (findings-shaped, same as 01) ----------
unresolved = []
un = w[~matched]
for (label, iso, how), grp in un.groupby(
    [un.label.fillna(""), un.iso.fillna(""), un.status.fillna("")]
):
    yrs = pd.to_numeric(grp.eff_year, errors="coerce")
    yrs = yrs[np.isfinite(yrs)]
    unresolved.append({
        "entity": str(label), "iso_in_data": iso or None, "reason": str(how),
        "rows": int(len(grp)),
        "years": (f"{int(yrs.min())}-{int(yrs.max())}" if len(yrs) else None),
        "sources": sorted({str(s) for s in grp.source.dropna().unique()}),
    })
unresolved.sort(key=lambda u: (-u["rows"], u["entity"], u["iso_in_data"] or "", u["reason"]))

# ---------- key uniqueness ----------
for k, keys in sorted(_disambiguated.items()):
    print(f"  disambiguated {len(keys)} entries sharing key {k!r}: "
          + ", ".join(sorted(keys)))

# Hard invariant, not a warning. assertions.json is gitignored, so no CI gate can ever read it --
# this is the only place the guarantee can live, and a silent pass here is what issue 308 documents.
_dupes = sorted(k for k, g in Counter(a["key"] for a in assertions).items() if g > 1)
if _dupes:
    raise SystemExit(
        f"{len(_dupes)} assertion key(s) are still not unique after disambiguation: "
        f"{_dupes[:5]}. A key maps to one ledger row and one evidence bundle, so banking would "
        f"silently drop one of each pair (issue 308)")

assertions.sort(key=lambda a: (-a["rows"], a["key"]))
counts = pd.Series([a["status"] for a in assertions]).value_counts().to_dict() if assertions else {}
out = {
    "summary": {
        "input": A.input, "rows": int(len(w)), "rows_routed": int(matched.sum()),
        "route_pct": route_pct,
        "assertions": len(assertions), "by_status": counts,
        "protocol_version": PROTOCOL,
        "unresolved_labels": len(unresolved),
    },
    "assertions": assertions,
    "unresolved": unresolved,
}
_write_json_atomic(A.out, out)
print(f"assertions: {len(assertions)} ({counts}); unresolved labels: {len(unresolved)}")
print(f"verification protocol: v{PROTOCOL}" +
      (f"; REOPENED {n_proto_reopened} banked assertions verified under an older protocol"
       if n_proto_reopened else ""))
if n_legacy_reopened:
    print(f"REOPENED {n_legacy_reopened} assertions held only by LABEL-LEVEL legacy "
          "banking (no evidence_hash): never verified at assertion level (issue #8)")
print(f"wrote {A.out}")
