#!/usr/bin/env python3
"""Deterministic territorial-evidence pre-step: attach NUMERIC evidence to each
flagged polity so the audit doesn't rely on the agent's prior knowledge.

For each flagged EXISTING polity P:
  - staple_magnitudes: median reported value for key staples (the data's own scale)
  - contained_with_concurrent_data: WHEP polities whose polygon sits inside P's
    polygon AND report layer-B data in the same years (double-count / polygon-
    overstates-data signal, e.g. Korea+Taiwan inside the Japan-empire polygon).
"""
import geopandas as gpd, pandas as pd, numpy as np, json, warnings, os, re, sys, tempfile
from collections import defaultdict
warnings.filterwarnings("ignore")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
REPO=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
H=os.path.join(REPO,"pipelines/polity-autoimprove/state")     # reads 01's matched_rows + writes territorial_flagged.json
GPKG=os.path.join(REPO,"data/final/polities_database.gpkg")
POLDB=os.path.join(REPO,"data/final/polities_database.csv")
DEAD_STATUS=("retired","superseded")


def _write_json_atomic(path, obj):
    """Write strict RFC-8259 JSON via same-directory temp file and atomic os.replace."""
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(obj, fh, indent=1, allow_nan=False)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def _clean_iso(val):
    if pd.isna(val):
        return None
    s = str(val).strip()
    if not s or s.lower() in ("nan", "na", "none"):
        return None
    return s.upper()


def _finite_float(val):
    if pd.isna(val):
        return None
    f = float(val)
    return f if np.isfinite(f) else None


m=pd.read_parquet(os.path.join(H,"matched_rows.parquet"))
m["v"]=pd.to_numeric(m["value"],errors="coerce")
m["v"]=m["v"].where(np.isfinite(m["v"]))
mm=m[m.whep_code.notna()]
span={}; code2iso={}
pol_all=pd.read_csv(POLDB)
if "wiki_status" in pol_all.columns:
    pol=pol_all[~pol_all["wiki_status"].fillna("").astype(str).str.strip().isin(DEAD_STATUS)].copy()
else:
    pol=pol_all.copy()
pol["_iso_clean"]=pol["iso3_code"].map(_clean_iso)
polmeta={r.polity_code:r for _,r in pol.iterrows()}
for _,r in pol.iterrows():
    if pd.notna(r.start_year) and pd.notna(r.end_year):
        span[r.polity_code]=(int(r.start_year),int(r.end_year))
    code2iso[r.polity_code]=r._iso_clean

# --- BUILD the flag set (deterministic): existing matched polities that are
#     territorially sensitive = data-magnitude step-change vs a sibling period,
#     OR a README-documented known polygon/data extent mismatch. ---
KNOWN=frozenset({"JPN-1895-1945","JPN-1945-1952","F228-1905-1917","ZAF-1828-2025","IND-1937-1947","IND-1947-1949"})
risk=set(); stepev=defaultdict(list)
for iso,fam in pol.groupby("_iso_clean"):
    if not iso or fam.polity_code.nunique()<2: continue
    codes=fam.polity_code.tolist()
    sub=mm[mm.whep_code.isin(codes)]
    if sub.empty: continue
    for (item,src,unit),gg in sub.groupby([sub.item,sub.source,sub.unit.fillna("")]):
        med=gg.groupby("whep_code").v.median().dropna(); med=med[med>0]
        if len(med)<2: continue
        ratio=med.max()/med.min()
        if ratio>=1.6:
            hi,lo=med.idxmax(),med.idxmin()
            for c in (hi,lo):
                risk.add(c); stepev[c].append(f"{item}/{src}: {med[lo]:.0f}->{med[hi]:.0f} ({ratio:.1f}x) vs sibling period")
flagged=[]
for code in sorted(risk|KNOWN):
    if code not in polmeta or code not in span: continue
    r=polmeta[code]; iso=code2iso.get(code)
    fam=pol[pol["_iso_clean"]==iso].sort_values("start_year") if iso else pd.DataFrame()
    reasons=[]
    if code in risk: reasons.append("magnitude step-change vs sibling period")
    if code in KNOWN: reasons.append("README known polygon/data extent mismatch")
    flagged.append({"polity_code":code,"polity_name":r.polity_name,"kind":"existing",
        "period":f"{span[code][0]}-{span[code][1]}","polygon_source":str(r.get('polygon_source')),
        "polygon_feature_year":(int(r.polygon_feature_year) if pd.notna(r.get('polygon_feature_year')) else None),
        "polygon_area_km2":_finite_float(r.get('polygon_area_km2')),
        "n_data_rows":int((mm.whep_code==code).sum()),
        "family_periods":[f"{p.polity_code} {int(p.start_year)}-{int(p.end_year)}" for _,p in fam.iterrows() if pd.notna(p.start_year) and pd.notna(p.end_year)],
        "evidence":stepev.get(code,[])[:5],"flag_reasons":reasons})

# --- intra-span polygon-vintage drift: a single polygon (one vintage) cannot
#     represent a long-lived polity whose borders changed within its span.
#     Flag polities serving data far from their polygon's vintage year. ---
SPAN_MIN, TOL = 25, 15
have={f["polity_code"] for f in flagged}
for code,grp in mm.groupby("whep_code"):
    if code not in polmeta or code not in span or code in have: continue
    r=polmeta[code]
    fy=r.get("polygon_feature_year")
    if pd.isna(fy): continue
    fy=int(fy); pspan=span[code][1]-span[code][0]
    iso=code2iso.get(code)
    # only single-record families: multi-period isos (USA, Italy...) already route data to
    # the period whose polygon vintage fits; a lone long-span record (e.g. CAP-1800-1910) cannot.
    nper=int((pol["_iso_clean"]==iso).sum()) if iso else 1
    if nper>1: continue
    y=pd.to_numeric(grp.year,errors="coerce")
    y=y[np.isfinite(y)]
    if not len(y): continue
    dmin,dmax=int(y.min()),int(y.max())
    drift=max(fy-dmin, dmax-fy)
    if pspan>=SPAN_MIN and drift>=TOL:
        fam=pol[pol["_iso_clean"]==iso].sort_values("start_year") if iso else pd.DataFrame()
        flagged.append({"polity_code":code,"polity_name":r.polity_name,"kind":"existing",
            "period":f"{span[code][0]}-{span[code][1]}","polygon_source":str(r.get('polygon_source')),
            "polygon_feature_year":fy,"polygon_area_km2":_finite_float(r.get('polygon_area_km2')),
            "n_data_rows":int(len(grp)),
            "family_periods":[f"{p.polity_code} {int(p.start_year)}-{int(p.end_year)}" for _,p in fam.iterrows() if pd.notna(p.start_year) and pd.notna(p.end_year)],
            "evidence":[f"polygon vintage {fy} but data spans {dmin}-{dmax} (drift {drift}y over a {pspan}y polity span) -> the single polygon cannot represent border changes within the span"],
            "flag_reasons":["polygon_vintage_drift: do NOT assume territorial stasis across the polygon vintage"]})
print(f"  + {len([f for f in flagged if any('vintage_drift' in r for r in f['flag_reasons'])])} polygon-vintage-drift flags")

# ledger gating: drop polities a prior run already resolved (status correct/fixed)
# — but ONLY while the flag evidence is unchanged: skip requires the ledger's
# evidence_hash to match the hash of the polity's CURRENT flags; mismatch or
# missing hash reopens the polity. Every flag carries its evidence_hash so the
# Cleanup phase can copy it into review_ledger.csv when banking.
import csv as _csv, hashlib as _hashlib
from atomic import write_csv_atomic
LEDGER=os.path.join(H,"review_ledger.csv"); _banked={}
if os.path.exists(LEDGER):
    with open(LEDGER, newline="", encoding="utf-8") as _fh:
        for r in _csv.DictReader(_fh):
            if (r.get("status") or "").strip() in ("correct","fixed") and r.get("key"):
                _banked[r["key"].strip()]=r
def _fhash(fs):
    ev=sorted((tuple(f.get("flag_reasons") or []), tuple(f.get("evidence") or [])) for f in fs)
    return _hashlib.sha256(json.dumps(ev,sort_keys=True).encode()).hexdigest()[:16]
# WHEP_LEDGER_BACKFILL=1: bootstrap mode — see 01_match_and_findings.py (same rule).
_bootstrap=bool(os.environ.get("WHEP_LEDGER_BACKFILL"))
_b=len(flagged); _byc={}
for f in flagged: _byc.setdefault(f["polity_code"],[]).append(f)
_keep=[]; _re=0; _bf=0
for _code,_fs in _byc.items():
    _h=_fhash(_fs)
    for f in _fs: f["evidence_hash"]=_h                 # for ledger banking on resolve
    _row=_banked.get(_code)
    if _row is None: _keep.extend(_fs); continue
    _old=(_row.get("evidence_hash") or "").strip()
    if _old==_h: continue                               # banked + unchanged -> skip
    if _bootstrap and not _old:
        _row["evidence_hash"]=_h; _bf+=1; continue
    _re+=1
    for f in _fs: f["flag_reasons"]=list(f.get("flag_reasons") or [])+["reopened: flag evidence changed since banked (or banked without hash)"]
    _keep.extend(_fs)
flagged=_keep
if _bf:
    with open(LEDGER, newline="", encoding="utf-8") as _fh:
        _reader=_csv.DictReader(_fh)
        _fields=list(_reader.fieldnames or [])
        _rows=list(_reader)
    if "evidence_hash" not in _fields:
        _fields.append("evidence_hash")
    for r in _rows:
        if "evidence_hash" not in r:
            r["evidence_hash"]=""
        if (r.get("status") or "").strip() not in ("correct","fixed"):
            continue
        if (r.get("evidence_hash") or "").strip():
            continue
        b=_banked.get((r.get("key") or "").strip())
        if b is not None and b.get("evidence_hash"):
            r["evidence_hash"]=b["evidence_hash"]
    # Atomic (issue 431): same read-edit-write-over-itself shape as 01_match_and_findings.py.
    if _rows:
        write_csv_atomic(LEDGER, _fields, _rows)
print(f"flagged {len(flagged)} territorially-sensitive existing polities (magnitude-step + known)"
      + (f"; ledger skipped {_b-len(flagged)}" if _b!=len(flagged) else "")
      + (f"; backfilled {_bf} evidence hashes (WHEP_LEDGER_BACKFILL)" if _bf else "")
      + (f"; REOPENED {_re} polities (evidence changed or hash missing)" if _re else ""))

STAPLES=["rice","wheat","maize","cattle","sugar"]
_THOUSAND_UNIT_RE=re.compile(r"\b1,?000\b")
def staples(code):
    g=mm[mm.whep_code==code]; out=[]
    for s in STAPLES:
        gg=g[g["item"].astype(str).str.contains(s,case=False,na=False) & g.unit.astype(str).str.contains("tonne",case=False,na=False)]
        v=gg.v.dropna()
        if len(v):
            u_mode=gg.unit.dropna().mode()
            u=str(u_mode.iloc[0]) if len(u_mode) else "tonnes"
            med=v.median()
            # scale "1000 tonnes" / "1,000 tonnes" units so the displayed value is in tonnes
            if _THOUSAND_UNIT_RE.search(u):
                med=med*1000
                u=re.sub(r"\b1,?000\s*","",u).strip()
            out.append(f"{s}={med:,.0f} {u} (n{len(v)})")
    return out
def yrs(code):
    y=pd.to_numeric(mm[mm.whep_code==code].year,errors="coerce")
    y=y[np.isfinite(y)]
    return (int(y.min()),int(y.max())) if len(y) else None
def has_data(code): return int((mm.whep_code==code).sum())

# IIA source-footnote evidence: territorial/boundary notes (state/iia_territorial_notes.csv)
# attached to the polities whose matched IIA data labels carry them.
NOTES=os.path.join(H,"iia_territorial_notes.csv"); notes_by_country={}
if os.path.exists(NOTES):
    with open(NOTES, newline="", encoding="utf-8") as _fh:
        for r in _csv.DictReader(_fh):
            c=(r.get("country") or "").strip().lower()
            if c: notes_by_country.setdefault(c,[]).append(
                f"{r['note']} [{str(r.get('year_min') or '')}-{str(r.get('year_max') or '')}, {r.get('n_rows')}r]")
# bridge note country-labels -> ISO (matched_rows carries lowercase-iso whep_codes for core
# rows, so join on ISO not code), then attach to flagged polities by their iso3_code.
lab2iso={}
mm_named=mm[mm.country.notna()]
for lbl,gg in mm_named.groupby(mm_named.country.astype(str).str.strip().str.lower()):
    if not lbl: continue
    isos=gg.iso3c.map(_clean_iso).dropna()
    if len(isos):
        modes=isos.mode()
        lab2iso[lbl]=sorted(modes.tolist())[0]
notes_by_iso=defaultdict(list)
for lbl,ns in notes_by_country.items():
    iso=lab2iso.get(lbl)
    if iso:
        for n in ns: notes_by_iso[iso].append(f"'{lbl}': {n}")
def source_notes(code):
    iso=code2iso.get(code)
    return notes_by_iso.get(iso,[])[:8] if iso else []

print("loading polygons...")
g=gpd.read_file(GPKG, layer="polities")
g=g[g["polity_code"].isin(polmeta) & g.geometry.notna() & ~g.geometry.is_empty].copy()
if len(g):
    g=g.dissolve(by="polity_code", as_index=False)
    g["geometry"]=g.geometry.make_valid()
    g=g[g.geometry.notna() & ~g.geometry.is_empty].copy()
    g=g.to_crs(6933)
    g["area"]=g.geometry.area
    gidx={r.polity_code:r.geometry for _,r in g.iterrows()}
    areaof={r.polity_code:r.area for _,r in g.iterrows()}
    gsindex=g.sindex
else:
    gidx={}; areaof={}; gsindex=None

ex=[f for f in flagged if f["kind"]=="existing" and f["polity_code"] in gidx]
print(f"computing containment for {len(ex)} flagged existing polities with polygons...")
for f in flagged:
    if f["kind"]!="existing": continue
    code=f["polity_code"]
    f.pop("contained_with_concurrent_data",None)      # idempotent: clear stale evidence
    f["flag_reasons"]=[r for r in f.get("flag_reasons",[]) if "spatially contains" not in r]
    f["staple_magnitudes"]=staples(code)
    sn=source_notes(code)
    if sn: f["source_notes"]=sn                        # IIA footnote evidence (boundary/territorial scope)
    if code not in gidx or gsindex is None: continue
    P=gidx[code]; Pper=span.get(code,(0,9999))
    # candidate intersectors via spatial index
    cand=g.iloc[list(gsindex.query(P, predicate="intersects"))]
    contained=[]
    for _,q in cand.iterrows():
        qc=q.polity_code
        if qc==code or qc not in polmeta: continue
        pre=lambda c: c.rsplit("-",2)[0]              # ISO-START-END -> entity prefix
        if pre(qc)==pre(code): continue               # skip same-entity temporal siblings (same territory over time, not a sub-component)
        try: inter=P.intersection(q.geometry).area
        except Exception: continue
        if areaof[qc]<=0: continue
        ratio=inter/areaof[qc]
        if ratio<0.7: continue                      # q mostly inside P
        qper=span.get(qc,(0,9999))
        # Half-open [start_year, end_year): exclusive end_year means adjacent periods do not overlap.
        if not (qper[0]<Pper[1] and qper[1]>Pper[0]): continue
        n=has_data(qc)
        if n==0: continue                            # only flag if it reports concurrently
        qname=q.polity_name if "polity_name" in q.index and pd.notna(q.polity_name) else polmeta[qc].polity_name
        contained.append({"code":qc,"name":qname,"contain_ratio":round(ratio,2),
                          "n_data_rows":n,"data_years":yrs(qc),"staples":staples(qc)})
    if contained:
        contained.sort(key=lambda x:(-x["n_data_rows"],x["code"]))
        f["contained_with_concurrent_data"]=contained[:6]
        f.setdefault("flag_reasons",[]).append(f"polygon spatially contains {len(contained)} polity(ies) that report data concurrently -> aggregate-vs-core territorial ambiguity")

_write_json_atomic(os.path.join(H,"territorial_flagged.json"), flagged)
# report the aggregate-overlap cases (the ones with real double-count evidence)
agg=[f for f in flagged if f.get("contained_with_concurrent_data")]
print(f"\n{len(agg)} flagged polities have contained-with-concurrent-data evidence:")
for f in sorted(agg,key=lambda x:-len(x["contained_with_concurrent_data"]))[:12]:
    comps=", ".join(f"{c['code']}({c['n_data_rows']}r)" for c in f["contained_with_concurrent_data"])
    print(f"  {f['polity_code']:16s} own[{'; '.join(f.get('staple_magnitudes',[]))[:40]}]  contains: {comps[:80]}")
