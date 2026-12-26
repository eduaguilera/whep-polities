#!/usr/bin/env python3
"""Validate, clean, and categorize footnote->polity proposals (step 5).

Takes the step-4 ``footnote_polity_proposals.csv`` and:
  - drops low-confidence (< MIN_CONF) and self-referential (host == territory)
    proposals;
  - validates host_polity_code / territory_polity_code against the polity DB and
    checks the host is active in the claim year (polity DB read from the
    polity-autoimprove ``territory_basis.csv``, which carries polity_code,
    polity_name, start_year, end_year for the full set);
  - emits a creation/handling backlog of territories not in the DB;
  - cross-checks boundary-vintage claims against the classifier's
    ``territory_basis`` so disagreements (e.g. data flagged "Bizone only" while
    the classifier guessed assumed_constant) surface for review.

Outputs (in OUT_DIR):
  - footnote_proposals_validated.csv
  - footnote_territory_gaps.csv
  - footnote_territory_basis_crosscheck.csv

Usage:
    python3 validate_proposals.py [PROPOSALS_CSV] [TERRITORY_BASIS_CSV] [OUT_DIR] [FLAGS_CSV]
"""

import csv
import math
import os
import sys
import tempfile
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_OUT = os.path.expanduser(
    os.environ.get("WHEP_FOOTNOTES_OUT", "~/Nextcloud/whep/footnote_territory")
)
DEFAULT_PROPS = os.path.expanduser(
    os.environ.get(
        "WHEP_FOOTNOTES_PROPOSALS",
        os.path.join(DEFAULT_OUT, "footnote_polity_proposals.csv"),
    )
)
DEFAULT_TB = os.path.expanduser(
    os.environ.get(
        "WHEP_TERRITORY_BASIS",
        os.path.join(HERE, "..", "polity-autoimprove", "state", "territory_basis.csv"),
    )
)
DEFAULT_FLAGS = os.path.expanduser(
    os.environ.get(
        "WHEP_FOOTNOTE_FLAGS",
        os.path.join(HERE, "..", "polity-autoimprove", "state", "footnote_flags.csv"),
    )
)
DEFAULT_POLDB = os.path.join(
    HERE, "..", "..", "data", "final", "polities_database.csv"
)
MIN_CONF = 0.85
END_YEAR_EXCLUSIVE = True
DEAD_STATUS = ("retired", "superseded")

REQUIRED_PROP_COLS = (
    "host_country",
    "territory",
    "host_polity_code",
    "territory_polity_code",
    "year",
    "action",
    "confidence",
)
REQUIRED_TB_COLS = ("polity_code", "start_year", "end_year")
CROSSCHECK_COLS = (
    "host_polity_code",
    "year",
    "footnote",
    "classifier_basis",
    "classifier_priority_review",
)
ADDED_COLS = (
    "host_valid",
    "host_active_in_year",
    "territory_in_db",
    "self_referential",
)


def _parse_int_year(val):
    if val is None:
        return None
    s = str(val).strip()
    if not s:
        return None
    try:
        f = float(s)
    except (ValueError, TypeError):
        return None
    if not math.isfinite(f) or not f.is_integer():
        return None
    return int(f)


def _parse_confidence(val):
    if val is None:
        return 0.0
    try:
        conf = float(val)
    except (ValueError, TypeError):
        return 0.0
    return conf if math.isfinite(conf) else 0.0


def _active(ref, code, year):
    code_s = (code or "").strip() if isinstance(code, str) else ""
    p = ref.get(code_s)
    if not p:
        return None
    y = _parse_int_year(year)
    start = _parse_int_year(p.get("start_year"))
    end = _parse_int_year(p.get("end_year"))
    if y is None or start is None or end is None:
        return None
    return start <= y < end if END_YEAR_EXCLUSIVE else start <= y <= end


def _load_dead_codes_from_poldb(poldb_path):
    if not os.path.isfile(poldb_path):
        return set()
    dead = set()
    with open(poldb_path, encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            st = (r.get("wiki_status") or "").strip().lower()
            code = (r.get("polity_code") or "").strip()
            if code and st in DEAD_STATUS:
                dead.add(code)
    return dead


def _atomic_write_dict_csv(path, fieldnames, rows):
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=parent, prefix=".validate_props_", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=fieldnames)
            w.writeheader()
            w.writerows(rows)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _atomic_write_rows_csv(path, header, rows):
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=parent, prefix=".validate_props_", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(header)
            w.writerows(rows)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    props_path = os.path.expanduser(args[0]) if len(args) > 0 else DEFAULT_PROPS
    tb_path = os.path.expanduser(args[1]) if len(args) > 1 else DEFAULT_TB
    out_dir = os.path.expanduser(args[2]) if len(args) > 2 else DEFAULT_OUT
    flags_arg = args[3] if len(args) > 3 else DEFAULT_FLAGS
    flags_path = None if flags_arg == "-" else os.path.expanduser(flags_arg)

    if not os.path.isfile(props_path):
        print(f"FAIL: proposals CSV not found: {props_path}", file=sys.stderr)
        return 1
    if not os.path.isfile(tb_path):
        print(f"FAIL: territory_basis CSV not found: {tb_path}", file=sys.stderr)
        return 1

    with open(props_path, encoding="utf-8", newline="") as fh:
        props_reader = csv.DictReader(fh)
        prop_fields = list(props_reader.fieldnames or [])
        missing_p = [c for c in REQUIRED_PROP_COLS if c not in prop_fields]
        if missing_p:
            print(f"FAIL: proposals CSV missing required column(s): {', '.join(missing_p)}",
                  file=sys.stderr)
            return 1
        props = list(props_reader)

    with open(tb_path, encoding="utf-8", newline="") as fh:
        tb_reader = csv.DictReader(fh)
        tb_fields = list(tb_reader.fieldnames or [])
        missing_tb = [c for c in REQUIRED_TB_COLS if c not in tb_fields]
        if missing_tb:
            print(f"FAIL: territory_basis CSV missing required column(s): {', '.join(missing_tb)}",
                  file=sys.stderr)
            return 1
        tb_rows = list(tb_reader)

    has_wiki_status = "wiki_status" in tb_fields
    dead_from_poldb = (
        set()
        if has_wiki_status
        or os.path.abspath(tb_path) != os.path.abspath(DEFAULT_TB)
        else _load_dead_codes_from_poldb(DEFAULT_POLDB)
    )
    ref = {}
    for r in tb_rows:
        code = (r.get("polity_code") or "").strip()
        if not code:
            continue
        if has_wiki_status:
            st = (r.get("wiki_status") or "").strip().lower()
            if st in DEAD_STATUS:
                continue
        elif code in dead_from_poldb:
            continue
        ref[code] = r

    kept = []
    for p in props:
        conf = _parse_confidence(p.get("confidence"))
        host_c = (p.get("host_country") or "").strip().lower()
        terr_c = (p.get("territory") or "").strip().lower()
        host_code = (p.get("host_polity_code") or "").strip()
        terr_code = (p.get("territory_polity_code") or "").strip()
        self_ref = bool(
            (host_c and host_c == terr_c)
            or (host_code and host_code == terr_code)
        )
        row = {k: ("" if v is None else v) for k, v in p.items() if k is not None}
        row["host_valid"] = host_code in ref
        row["host_active_in_year"] = _active(ref, host_code, p.get("year"))
        row["territory_in_db"] = (
            "NOT_IN_DB" if terr_code in ("NOT_IN_DB", "") else terr_code in ref
        )
        row["self_referential"] = self_ref
        if conf >= MIN_CONF and not self_ref:
            kept.append(row)

    os.makedirs(out_dir, exist_ok=True)
    cols = list(prop_fields)
    for c in ADDED_COLS:
        if c not in cols:
            cols.append(c)

    kept.sort(key=lambda x: (
        x.get("action") or "",
        -_parse_confidence(x.get("confidence")),
        (x.get("host_polity_code") or "").strip(),
        str(x.get("year") or ""),
        (x.get("territory") or "").strip(),
        x.get("text_en") or "",
    ))
    _atomic_write_dict_csv(
        os.path.join(out_dir, "footnote_proposals_validated.csv"), cols, kept
    )

    # territory gaps backlog
    gaps = {}
    for p in kept:
        if (p["territory_in_db"] == "NOT_IN_DB"
                and p["action"] in ("composed_union", "separate_entity", "new_polity")):
            terr_name = (p.get("territory") or "").strip()
            if not terr_name:
                continue
            g = gaps.setdefault(terr_name, {"hosts": set(), "years": set(),
                                            "actions": set()})
            host_name = (p.get("host_country") or "").strip()
            yr = (p.get("year") or "").strip()
            act = (p.get("action") or "").strip()
            if host_name:
                g["hosts"].add(host_name)
            if yr:
                g["years"].add(yr)
            if act:
                g["actions"].add(act)
    gap_rows = [
        [t, "; ".join(sorted(v["hosts"])), ",".join(sorted(v["years"])),
         ",".join(sorted(v["actions"]))]
        for t, v in sorted(gaps.items())
    ]
    _atomic_write_rows_csv(
        os.path.join(out_dir, "footnote_territory_gaps.csv"),
        ["territory", "hosts", "years", "actions"],
        gap_rows,
    )

    # territory_basis cross-check
    cc = []
    for p in kept:
        if p["action"] == "territory_basis" or p.get("relation") == "boundary":
            hp = (p.get("host_polity_code") or "").strip()
            r = ref.get(hp)
            cc.append({
                "host_polity_code": hp,
                "year": p.get("year") or "",
                "footnote": (p.get("text_en") or "")[:80],
                "classifier_basis": r.get("territory_basis", "") if r else "(host not in DB)",
                "classifier_priority_review": r.get("priority_review", "") if r else "",
            })
    _atomic_write_dict_csv(
        os.path.join(out_dir, "footnote_territory_basis_crosscheck.csv"),
        list(CROSSCHECK_COLS),
        cc,
    )

    # committed flag file consumed by polity-autoimprove stage 4
    # (04_territory_basis.py unions these host polities into priority_review).
    flag_actions = {"composed_union", "separate_entity", "territory_basis",
                    "new_polity"}
    flags = {}
    for p in kept:
        hp = (p.get("host_polity_code") or "").strip()
        if not hp or hp not in ref or p["action"] not in flag_actions:
            continue
        f = flags.setdefault(hp, {"n": 0, "actions": set(), "terr": set(), "text": ""})
        f["n"] += 1
        f["actions"].add(p["action"])
        terr_name = (p.get("territory") or "").strip()
        if terr_name:
            f["terr"].add(terr_name)
        if not f["text"]:
            f["text"] = (p.get("text_en") or "")[:70]
    if flags_path is not None:
        flag_rows = [
            [code, f["n"], "|".join(sorted(f["actions"])),
             "; ".join(sorted(f["terr"]))[:120], f["text"]]
            for code, f in sorted(flags.items())
        ]
        _atomic_write_rows_csv(
            flags_path,
            ["polity_code", "n_footnotes", "actions", "territories",
             "sample_footnote"],
            flag_rows,
        )

    print(f"proposals={len(props)} kept(conf>={MIN_CONF},non-selfref)={len(kept)}")
    print("kept by action:", dict(Counter(p["action"] for p in kept)))
    print(f"territory gaps (not in DB): {len(gaps)}")
    print(f"territory_basis cross-check rows: {len(cc)}")
    if flags_path is not None:
        print(f"footnote_flags.csv: {len(flags)} polities -> {flags_path}")
    else:
        print(f"footnote_flags.csv: skipped ({len(flags)} polities)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
