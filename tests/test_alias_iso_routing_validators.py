"""Offline regression tests for alias, ISO, COW, FAOSTAT map, and routing validators.

Every test runs purely on synthetic `tmp_path` fixtures with no reliance on live
`data/final/` tables, external datasets, or network access.
"""
from __future__ import annotations

import csv
import json
import os
import shutil
import subprocess
import sys
import types
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return path


def _stage_validate_aliases(
    tmp_path: Path,
    polities: list[dict],
    aliases: list[dict],
    extra_raw_lines: list[str] | None = None,
) -> subprocess.CompletedProcess:
    """Stage `validate_aliases.py` into a synthetic repo tree with 40 valid scoped rows."""
    (tmp_path / "scripts").mkdir(parents=True, exist_ok=True)
    shutil.copy(SCRIPTS / "_common.py", tmp_path / "scripts" / "_common.py")
    shutil.copy(SCRIPTS / "validate_aliases.py", tmp_path / "scripts" / "validate_aliases.py")

    base_polities = [
        {
            "polity_code": "CHL-BI-1976-2025",
            "polity_name": "Biobio",
            "iso3_code": "CHL",
            "start_year": "1976",
            "end_year": "2025",
            "polity_type": "subnational",
            "wiki_status": "verified",
        },
        *polities,
    ]
    _write_csv(
        tmp_path / "data/final/polities_database.csv",
        ["polity_code", "polity_name", "iso3_code", "start_year", "end_year", "polity_type", "wiki_status"],
        base_polities,
    )

    indicators = ("area", "production", "yield", "livestock_stock", "landuse")
    scoped_rows = []
    # 8 distinct non-colliding labels x 5 indicators = 40 pinned scoped rows.
    for idx in range(8):
        for ind in indicators:
            scoped_rows.append({
                "source_label": f"UNIT-{idx}",
                "source": "whep-lab-latam",
                "year_start": "1976",
                "year_end": "2023",
                "polity_code": "CHL-BI-1976-2025",
                "confidence": "high",
                "disposition": "",
                "indicator": ind,
                "basis": "fixture",
            })

    # If the caller supplies indicator-scoped rows, drop an equal number of dummy scoped rows
    # so the total stays at BASELINE_SCOPED_ROWS (40).
    extra_scoped = sum(1 for r in aliases if (r.get("indicator") or "").strip())
    all_aliases = scoped_rows[extra_scoped:] + aliases
    alias_path = _write_csv(
        tmp_path / "pipelines/polity-autoimprove/state/applied_aliases.csv",
        [
            "source_label", "source", "year_start", "year_end",
            "polity_code", "confidence", "disposition", "indicator", "basis",
        ],
        all_aliases,
    )
    if extra_raw_lines:
        with open(alias_path, "a", encoding="utf-8", newline="") as fh:
            for line in extra_raw_lines:
                fh.write(line + "\n")

    return subprocess.run(
        [sys.executable, str(tmp_path / "scripts/validate_aliases.py")],
        capture_output=True,
        text=True,
        check=False,
    )


# ---------------------------------------------------------------------------
# 1. scripts/validate_aliases.py
# ---------------------------------------------------------------------------


def test_validate_aliases_check8_catches_accent_and_article_label_key_collision(tmp_path):
    proc = _stage_validate_aliases(
        tmp_path,
        polities=[],
        aliases=[
            {
                "source_label": "Biobío",
                "source": "juan-subnational",
                "year_start": "1976",
                "year_end": "2023",
                "polity_code": "CHL-BI-1976-2025",
                "confidence": "high",
                "disposition": "",
                "indicator": "landuse",
                "basis": "scoped",
            },
            {
                "source_label": "The Biobio",
                "source": "juan-subnational",
                "year_start": "1980",
                "year_end": "2020",
                "polity_code": "CHL-BI-1976-2025",
                "confidence": "high",
                "disposition": "",
                "indicator": "",
                "basis": "unscoped colliding under label_key",
            },
        ],
    )
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "both claim" in proc.stdout


def test_validate_aliases_rejects_blank_source_label(tmp_path):
    proc = _stage_validate_aliases(
        tmp_path,
        polities=[],
        aliases=[
            {
                "source_label": "   ",
                "source": "faostat",
                "year_start": "1980",
                "year_end": "2020",
                "polity_code": "CHL-BI-1976-2025",
                "confidence": "high",
                "disposition": "",
                "indicator": "",
                "basis": "blank label",
            },
        ],
    )
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "source_label" in proc.stdout


def test_validate_aliases_rejects_unquoted_comma_extra_columns_and_short_rows(tmp_path):
    proc = _stage_validate_aliases(
        tmp_path,
        polities=[],
        aliases=[],
        extra_raw_lines=[
            "ValidLabel,faostat,1980,2020,CHL-BI-1976-2025,high,,,unquoted,comma,in,basis",
            "ShortLabel,faostat,1980,2020,CHL-BI-1976-2025",
        ],
    )
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "column" in proc.stdout.lower()


# ---------------------------------------------------------------------------
# 2. scripts/validate_alias_chain_overlaps.py
# ---------------------------------------------------------------------------


def test_validate_alias_chain_overlaps_catches_non_adjacent_overlap(tmp_path, monkeypatch):
    import validate_alias_chain_overlaps as mod

    alias_csv = _write_csv(
        tmp_path / "label_alias_map.csv",
        ["source_label", "source", "year_start", "year_end", "polity_code", "indicator"],
        [
            {"source_label": "Alpha", "source": "", "year_start": "", "year_end": "", "polity_code": "ALP-1800-2025", "indicator": ""},
            {"source_label": "Alpha", "source": "", "year_start": "1900", "year_end": "1920", "polity_code": "ALP-1800-2025", "indicator": ""},
            {"source_label": "Alpha", "source": "", "year_start": "1950", "year_end": "1960", "polity_code": "BET-1950-2025", "indicator": ""},
        ],
    )
    bl = tmp_path / "baseline.txt"
    bl.write_text("", encoding="utf-8")
    monkeypatch.setattr(mod, "ALIAS_MAP", str(alias_csv))
    monkeypatch.setattr(mod, "BASELINE_PATH", str(bl))

    assert mod.main() == 1


def test_validate_alias_chain_overlaps_strips_polity_code_whitespace(tmp_path, monkeypatch):
    import validate_alias_chain_overlaps as mod

    alias_csv = _write_csv(
        tmp_path / "label_alias_map.csv",
        ["source_label", "source", "year_start", "year_end", "polity_code", "indicator"],
        [
            {"source_label": "Alpha", "source": "", "year_start": "1900", "year_end": "1950", "polity_code": "ALP-1800-2025", "indicator": ""},
            {"source_label": "Alpha", "source": "", "year_start": "1940", "year_end": "1960", "polity_code": "ALP-1800-2025 ", "indicator": ""},
        ],
    )
    bl = tmp_path / "baseline.txt"
    bl.write_text("", encoding="utf-8")
    monkeypatch.setattr(mod, "ALIAS_MAP", str(alias_csv))
    monkeypatch.setattr(mod, "BASELINE_PATH", str(bl))

    assert mod.main() == 0


# ---------------------------------------------------------------------------
# 3. scripts/validate_alias_labels_cross_country.py
# ---------------------------------------------------------------------------


def test_validate_alias_labels_cross_country_ignores_empty_normalized_admin_name(tmp_path, monkeypatch):
    import validate_alias_labels_cross_country as mod

    ledger = _write_csv(
        tmp_path / "routing_verdicts.csv",
        ["unit_id", "admin_name"],
        [{"unit_id": "ARG-TEST", "admin_name": "---"}],
    )
    names = _write_csv(
        tmp_path / "panel_unit_names.csv",
        ["unit_id", "country", "admin_name", "first_year", "last_year", "valued_rows"],
        [{"unit_id": "ARG-TEST", "country": "Argentina", "admin_name": "---", "first_year": "1900", "last_year": "1950", "valued_rows": "10"}],
    )
    poldb = _write_csv(
        tmp_path / "polities_database.csv",
        ["polity_code", "iso3_code", "successor"],
        [{"polity_code": "TWN-1895-1945", "iso3_code": "TWN", "successor": ""}],
    )
    contain = _write_csv(
        tmp_path / "polity_containment.csv",
        ["member_code", "container_code"],
        [],
    )
    aliases = _write_csv(
        tmp_path / "label_alias_map.csv",
        ["source_label", "source", "year_start", "year_end", "polity_code"],
        [{"source_label": "...", "source": "", "year_start": "1900", "year_end": "1940", "polity_code": "TWN-1895-1945"}],
    )
    monkeypatch.setattr(mod, "LEDGER", str(ledger))
    monkeypatch.setattr(mod, "NAMES", str(names))
    monkeypatch.setattr(mod, "POLDB", str(poldb))
    monkeypatch.setattr(mod, "CONTAIN", str(contain))
    monkeypatch.setattr(mod, "ALIASES", str(aliases))
    monkeypatch.setattr(sys, "argv", ["validate_alias_labels_cross_country.py"])

    assert mod.main() == 0


def test_validate_alias_labels_cross_country_strips_whitespace_and_handles_missing_source(tmp_path, monkeypatch):
    import validate_alias_labels_cross_country as mod

    ledger = _write_csv(
        tmp_path / "routing_verdicts.csv",
        ["unit_id", "admin_name"],
        [{"unit_id": "ARG-FORMOSA", "admin_name": "Formosa"}],
    )
    names = _write_csv(
        tmp_path / "panel_unit_names.csv",
        ["unit_id", "country", "admin_name", "first_year", "last_year", "valued_rows"],
        [{"unit_id": "ARG-FORMOSA", "country": "Argentina", "admin_name": " Formosa ", "first_year": "1900", "last_year": "1950", "valued_rows": "10"}],
    )
    poldb = _write_csv(
        tmp_path / "polities_database.csv",
        ["polity_code", "iso3_code", "successor"],
        [{"polity_code": "ARG-P-1955-2025", "iso3_code": "ARG", "successor": ""}],
    )
    contain = _write_csv(
        tmp_path / "polity_containment.csv",
        ["member_code", "container_code"],
        [],
    )
    aliases = tmp_path / "label_alias_map.csv"
    # Truncated row omits `source` so DictReader sets r["source"] = None, and polity_code has whitespace.
    aliases.write_text(
        "source_label,year_start,year_end,polity_code,source\n"
        "Formosa,1955,2020,ARG-P-1955-2025 \n",
        encoding="utf-8",
    )
    monkeypatch.setattr(mod, "LEDGER", str(ledger))
    monkeypatch.setattr(mod, "NAMES", str(names))
    monkeypatch.setattr(mod, "POLDB", str(poldb))
    monkeypatch.setattr(mod, "CONTAIN", str(contain))
    monkeypatch.setattr(mod, "ALIASES", str(aliases))
    monkeypatch.setattr(sys, "argv", ["validate_alias_labels_cross_country.py"])

    assert mod.main() == 0


# ---------------------------------------------------------------------------
# 4. scripts/validate_alias_year_coverage.py
# ---------------------------------------------------------------------------


def test_validate_alias_year_coverage_fails_on_unknown_and_dead_targets(tmp_path, monkeypatch):
    import validate_alias_year_coverage as mod

    db = _write_csv(
        tmp_path / "polities_database.csv",
        ["polity_code", "end_year", "wiki_status"],
        [{"polity_code": "OLD-1800-1950", "end_year": "1950", "wiki_status": "retired"}],
    )
    alias = _write_csv(
        tmp_path / "label_alias_map.csv",
        ["source_label", "source", "year_end", "polity_code", "observed_rows"],
        [
            {"source_label": "Ghost", "source": "iia", "year_end": "1940", "polity_code": "NOPE-1800-1950", "observed_rows": "5"},
            {"source_label": "DeadTarget", "source": "iia", "year_end": "1940", "polity_code": "OLD-1800-1950", "observed_rows": "5"},
        ],
    )
    bl = tmp_path / "baseline.txt"
    bl.write_text("", encoding="utf-8")
    monkeypatch.setattr(mod, "DB", str(db))
    monkeypatch.setattr(mod, "ALIAS", str(alias))
    monkeypatch.setattr(mod, "BASELINE", str(bl))
    monkeypatch.setattr(sys, "argv", ["validate_alias_year_coverage.py"])

    assert mod.main() == 1


def test_validate_alias_year_coverage_keeps_worst_year_end_on_duplicate_key(tmp_path, monkeypatch, capsys):
    import validate_alias_year_coverage as mod

    db = _write_csv(
        tmp_path / "polities_database.csv",
        ["polity_code", "end_year", "wiki_status"],
        [{"polity_code": "OLD-1800-1950", "end_year": "1950", "wiki_status": "verified"}],
    )
    alias = _write_csv(
        tmp_path / "label_alias_map.csv",
        ["source_label", "source", "year_end", "polity_code", "observed_rows"],
        [
            {"source_label": "Dup", "source": "iia", "year_end": "1965", "polity_code": "OLD-1800-1950", "observed_rows": "10"},
            {"source_label": "Dup", "source": "iia", "year_end": "1950", "polity_code": "OLD-1800-1950", "observed_rows": "3"},
        ],
    )
    bl = tmp_path / "baseline.txt"
    bl.write_text("", encoding="utf-8")
    monkeypatch.setattr(mod, "DB", str(db))
    monkeypatch.setattr(mod, "ALIAS", str(alias))
    monkeypatch.setattr(mod, "BASELINE", str(bl))
    monkeypatch.setattr(sys, "argv", ["validate_alias_year_coverage.py"])

    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "claims to 1965" in out


# ---------------------------------------------------------------------------
# 5. scripts/validate_unranged_aliases.py
# ---------------------------------------------------------------------------


def test_validate_unranged_aliases_handles_whitespace_and_none_polity_code(tmp_path, monkeypatch):
    import validate_unranged_aliases as mod

    alias = tmp_path / "label_alias_map.csv"
    alias.write_text(
        "source_label,source,year_start,year_end,polity_code\n"
        "OldEmpire,iia,1800,,OLD-1800-1950 \n"
        "TruncatedRow,iia,1800,1900\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(mod, "MAP", str(alias))
    monkeypatch.setattr(mod, "BASELINE", frozenset())
    monkeypatch.setattr(mod, "BASELINE_EARLY", frozenset())

    assert mod.main() == 1


def test_validate_unranged_aliases_catches_non_numeric_year_start(tmp_path, monkeypatch):
    import validate_unranged_aliases as mod

    alias = _write_csv(
        tmp_path / "label_alias_map.csv",
        ["source_label", "source", "year_start", "year_end", "polity_code"],
        [
            {"source_label": "LateState", "source": "iia", "year_start": "NA", "year_end": "2020", "polity_code": "LAT-1900-2025"},
        ],
    )
    monkeypatch.setattr(mod, "MAP", str(alias))
    monkeypatch.setattr(mod, "BASELINE", frozenset())
    monkeypatch.setattr(mod, "BASELINE_EARLY", frozenset())

    assert mod.main() == 1


# ---------------------------------------------------------------------------
# 6. scripts/validate_label_item_corrections.py
# ---------------------------------------------------------------------------


def test_validate_label_item_corrections_arm_e_scopes_collision_check_per_rule(tmp_path, monkeypatch, capsys):
    import pandas as pd
    import validate_label_item_corrections as mod

    poldb = _write_csv(
        tmp_path / "polities_database.csv",
        ["polity_code", "polity_name", "iso3_code", "start_year", "end_year", "polity_type", "wiki_status"],
        [
            {"polity_code": "WHO-1900-2025", "polity_name": "Wholeland", "iso3_code": "WHO", "start_year": "1900", "end_year": "2025", "polity_type": "national", "wiki_status": "verified"},
            {"polity_code": "PLA-1900-2025", "polity_name": "Place A", "iso3_code": "PLA", "start_year": "1900", "end_year": "2025", "polity_type": "national", "wiki_status": "verified"},
            {"polity_code": "PLB-1900-2025", "polity_name": "Place B", "iso3_code": "PLB", "start_year": "1900", "end_year": "2025", "polity_type": "national", "wiki_status": "verified"},
        ],
    )
    aliases = _write_csv(
        tmp_path / "applied_aliases.csv",
        ["source_label", "source", "year_start", "year_end", "polity_code", "disposition", "indicator"],
        [],
    )
    table = _write_csv(
        tmp_path / "source_label_item_corrections.csv",
        [
            "source", "source_label", "item", "year_start", "year_end",
            "unit", "indicator", "correct_label", "polity_code",
            "observed_rows", "issue", "evidence",
        ],
        [
            {
                "source": "iia", "source_label": "Wholeland", "item": "wheat",
                "year_start": "1920", "year_end": "1920", "unit": "ha", "indicator": "",
                "correct_label": "Place A", "polity_code": "PLA-1900-2025",
                "observed_rows": "1", "issue": "#1", "evidence": "area is Place A",
            },
            {
                "source": "iia", "source_label": "Wholeland", "item": "wheat",
                "year_start": "1920", "year_end": "1920", "unit": "tonnes", "indicator": "",
                "correct_label": "Place B", "polity_code": "PLB-1900-2025",
                "observed_rows": "1", "issue": "#1", "evidence": "output is Place B",
            },
        ],
    )

    fake_lb = pd.DataFrame([
        {"source": "iia", "country": "Wholeland", "iso3c": "WHO", "item": "wheat", "unit": "ha", "indicator": "t1", "year": 1920, "period": None, "is_aggregate": False},
        {"source": "iia", "country": "Wholeland", "iso3c": "WHO", "item": "wheat", "unit": "tonnes", "indicator": "t2", "year": 1920, "period": None, "is_aggregate": False},
        # Place A already carries tonnes (NOT ha) for 1920 — no real collision with Rule 1 (ha) or Rule 2 (Place B).
        {"source": "iia", "country": "Place A", "iso3c": "PLA", "item": "wheat", "unit": "tonnes", "indicator": "t2", "year": 1920, "period": None, "is_aggregate": False},
    ])
    fake_layer_b_path = tmp_path / "layer_b.parquet"
    fake_layer_b_path.write_text("stub", encoding="utf-8")

    fake_extdata = types.SimpleNamespace(
        LAYER_B=str(fake_layer_b_path),
        load_layer_b=lambda: fake_lb.copy(),
    )
    probe = ("iia", "Wholeland", "WHO", "wheat", "ha", None, 1920, None, "PLA-1900-2025", True, "probe")
    monkeypatch.setitem(sys.modules, "extdata", fake_extdata)
    monkeypatch.setattr(mod, "TABLE", str(table))
    monkeypatch.setattr(mod, "POLDB", str(poldb))
    monkeypatch.setattr(mod, "ALIASES", str(aliases))
    monkeypatch.setattr(mod, "MATCHED", str(tmp_path / "missing_matched.parquet"))
    monkeypatch.setattr(mod, "BASELINE_RULES", 2)
    monkeypatch.setattr(mod, "BASELINE_ROWS", 2)
    monkeypatch.setattr(mod, "BASELINE_SCOPED_RULES", 2)
    monkeypatch.setattr(mod, "OFFLINE_PROBES", (probe,))

    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 0, out


def test_validate_label_item_corrections_arm_d_strips_observed_rows_whitespace(tmp_path, monkeypatch):
    import validate_label_item_corrections as mod

    poldb = _write_csv(
        tmp_path / "polities_database.csv",
        ["polity_code", "polity_name", "iso3_code", "start_year", "end_year", "polity_type", "wiki_status"],
        [
            {"polity_code": "WHO-1900-2025", "polity_name": "Wholeland", "iso3_code": "WHO", "start_year": "1900", "end_year": "2025", "polity_type": "national", "wiki_status": "verified"},
            {"polity_code": "PLA-1900-2025", "polity_name": "Place A", "iso3_code": "PLA", "start_year": "1900", "end_year": "2025", "polity_type": "national", "wiki_status": "verified"},
        ],
    )
    aliases = _write_csv(
        tmp_path / "applied_aliases.csv",
        ["source_label", "source", "year_start", "year_end", "polity_code", "disposition", "indicator"],
        [],
    )
    table = _write_csv(
        tmp_path / "source_label_item_corrections.csv",
        [
            "source", "source_label", "item", "year_start", "year_end",
            "unit", "indicator", "correct_label", "polity_code",
            "observed_rows", "issue", "evidence",
        ],
        [
            {
                "source": "iia", "source_label": "Wholeland", "item": "wheat",
                "year_start": "1920", "year_end": "1920", "unit": "", "indicator": "",
                "correct_label": "Place A", "polity_code": "PLA-1900-2025",
                "observed_rows": " 5 ", "issue": "#1", "evidence": "whitespace padded count",
            },
        ],
    )
    fake_extdata = types.SimpleNamespace(LAYER_B=str(tmp_path / "absent_layer_b.parquet"))
    probe = ("iia", "Wholeland", "WHO", "wheat", "ha", None, 1920, None, "PLA-1900-2025", True, "probe")
    monkeypatch.setitem(sys.modules, "extdata", fake_extdata)
    monkeypatch.setattr(mod, "TABLE", str(table))
    monkeypatch.setattr(mod, "POLDB", str(poldb))
    monkeypatch.setattr(mod, "ALIASES", str(aliases))
    monkeypatch.setattr(mod, "BASELINE_RULES", 1)
    monkeypatch.setattr(mod, "BASELINE_ROWS", 5)
    monkeypatch.setattr(mod, "BASELINE_SCOPED_RULES", 0)
    monkeypatch.setattr(mod, "OFFLINE_PROBES", (probe,))

    assert mod.main() == 0


def test_validate_label_item_corrections_survives_blank_db_years_and_empty_probes(tmp_path, monkeypatch):
    import validate_label_item_corrections as mod

    poldb = _write_csv(
        tmp_path / "polities_database.csv",
        ["polity_code", "polity_name", "iso3_code", "start_year", "end_year", "polity_type", "wiki_status"],
        [
            {"polity_code": "WHO-1900-2025", "polity_name": "Wholeland", "iso3_code": "WHO", "start_year": "1900", "end_year": "2025", "polity_type": "national", "wiki_status": "verified"},
            {"polity_code": "PLA-1900-2025", "polity_name": "Place A", "iso3_code": "PLA", "start_year": "1900", "end_year": "2025", "polity_type": "national", "wiki_status": "verified"},
            {"polity_code": "UNR-0000-0000", "polity_name": "Unrelated", "iso3_code": "", "start_year": "", "end_year": "", "polity_type": "aggregate", "wiki_status": "retired"},
        ],
    )
    aliases = _write_csv(
        tmp_path / "applied_aliases.csv",
        ["source_label", "source", "year_start", "year_end", "polity_code", "disposition", "indicator"],
        [],
    )
    table = _write_csv(
        tmp_path / "source_label_item_corrections.csv",
        [
            "source", "source_label", "item", "year_start", "year_end",
            "unit", "indicator", "correct_label", "polity_code",
            "observed_rows", "issue", "evidence",
        ],
        [
            {
                "source": "iia", "source_label": "Wholeland", "item": "wheat",
                "year_start": "1920", "year_end": "1920", "unit": "", "indicator": "",
                "correct_label": "Place A", "polity_code": "PLA-1900-2025",
                "observed_rows": "5", "issue": "#1", "evidence": "ok",
            },
        ],
    )
    fake_extdata = types.SimpleNamespace(LAYER_B=str(tmp_path / "absent_layer_b.parquet"))
    monkeypatch.setitem(sys.modules, "extdata", fake_extdata)
    monkeypatch.setattr(mod, "TABLE", str(table))
    monkeypatch.setattr(mod, "POLDB", str(poldb))
    monkeypatch.setattr(mod, "ALIASES", str(aliases))
    monkeypatch.setattr(mod, "BASELINE_RULES", 1)
    monkeypatch.setattr(mod, "BASELINE_ROWS", 5)
    monkeypatch.setattr(mod, "BASELINE_SCOPED_RULES", 0)
    monkeypatch.setattr(mod, "OFFLINE_PROBES", ())

    assert mod.main() == 0


# ---------------------------------------------------------------------------
# 7. scripts/validate_iso_codes.py
# ---------------------------------------------------------------------------


def test_validate_iso_codes_exclusive_end_year_1974_is_pre_iso_era(tmp_path, monkeypatch):
    import validate_iso_codes as mod

    poldb = _write_csv(
        tmp_path / "polities_database.csv",
        ["polity_code", "polity_name", "iso3_code", "wiki_status"],
        [
            # end_year=1974 is exclusive => covers 1886..1973, pre-ISO-3166 era.
            {"polity_code": "OLD-1886-1974", "polity_name": "Old Territory", "iso3_code": "OLD", "wiki_status": "verified"},
            {"polity_code": "FRA-1919-2025", "polity_name": "France", "iso3_code": "FRA", "wiki_status": "verified"},
        ],
    )
    monkeypatch.setattr(mod, "POLITIES", str(poldb))
    monkeypatch.setattr(mod, "EXEMPT", frozenset())

    assert mod.main() == 0


def test_validate_iso_codes_strips_polity_code_whitespace(tmp_path, monkeypatch):
    import validate_iso_codes as mod

    poldb = _write_csv(
        tmp_path / "polities_database.csv",
        ["polity_code", "polity_name", "iso3_code", "wiki_status"],
        [
            {"polity_code": "BAD-1900-2025 ", "polity_name": "Bad ISO", "iso3_code": "ZZZ", "wiki_status": "verified"},
        ],
    )
    monkeypatch.setattr(mod, "POLITIES", str(poldb))
    monkeypatch.setattr(mod, "EXEMPT", frozenset())

    assert mod.main() == 1


# ---------------------------------------------------------------------------
# 8. scripts/validate_iso_collisions.py
# ---------------------------------------------------------------------------


def test_validate_iso_collisions_requires_containment_to_cover_overlap_years(tmp_path, monkeypatch):
    import validate_iso_collisions as mod

    poldb = _write_csv(
        tmp_path / "polities_database.csv",
        ["polity_code", "iso3_code", "polity_type", "wiki_status"],
        [
            {"polity_code": "AAA-1900-1960", "iso3_code": "ZZZ", "polity_type": "national", "wiki_status": "verified"},
            {"polity_code": "BBB-1900-1960", "iso3_code": "ZZZ", "polity_type": "colonial", "wiki_status": "verified"},
        ],
    )
    # Containment only covers 1950-1960, leaving 1900-1950 unexplained!
    _write_csv(
        tmp_path / "polity_containment.csv",
        ["member_code", "container_code", "start_year", "end_year"],
        [{"member_code": "BBB-1900-1960", "container_code": "AAA-1900-1960", "start_year": "1950", "end_year": "1960"}],
    )
    monkeypatch.setattr(mod, "POLITIES", str(poldb))
    monkeypatch.setattr(mod, "BASELINE", frozenset())

    assert mod.main() == 1


def test_validate_iso_collisions_case_insensitive_iso3(tmp_path, monkeypatch):
    import validate_iso_collisions as mod

    poldb = _write_csv(
        tmp_path / "polities_database.csv",
        ["polity_code", "iso3_code", "polity_type", "wiki_status"],
        [
            {"polity_code": "AAA-1900-1960", "iso3_code": "zzz", "polity_type": "national", "wiki_status": "verified"},
            {"polity_code": "BBB-1900-1960", "iso3_code": "ZZZ", "polity_type": "colonial", "wiki_status": "verified"},
        ],
    )
    _write_csv(tmp_path / "polity_containment.csv", ["member_code", "container_code", "start_year", "end_year"], [])
    monkeypatch.setattr(mod, "POLITIES", str(poldb))
    monkeypatch.setattr(mod, "BASELINE", frozenset())

    assert mod.main() == 1


# ---------------------------------------------------------------------------
# 9. scripts/validate_dissolved_iso_codes.py
# ---------------------------------------------------------------------------


def test_validate_dissolved_iso_codes_rejects_na_as_live_iso(tmp_path, monkeypatch):
    import validate_dissolved_iso_codes as mod

    poldb = _write_csv(
        tmp_path / "polities_database.csv",
        ["polity_code", "iso3_code", "end_year", "wiki_status"],
        [
            {"polity_code": "COD-1910-1960", "iso3_code": "NA", "end_year": "1960", "wiki_status": "verified"},
            {"polity_code": "COD-1960-2025", "iso3_code": "NA", "end_year": "2025", "wiki_status": "verified"},
        ],
    )
    monkeypatch.setattr(mod, "POLITIES", str(poldb))
    monkeypatch.setattr(mod, "ENTITIES", {"ZAR": ("Zaire", ("COD-1910-1960", "COD-1960-2025"))})

    assert mod.main() == 1


def test_validate_dissolved_iso_codes_catches_lowercase_former_code_carrier(tmp_path, monkeypatch):
    import validate_dissolved_iso_codes as mod

    poldb = _write_csv(
        tmp_path / "polities_database.csv",
        ["polity_code", "iso3_code", "end_year", "wiki_status"],
        [
            {"polity_code": "COD-1910-1960", "iso3_code": "COD", "end_year": "1960", "wiki_status": "verified"},
            {"polity_code": "COD-1960-2025", "iso3_code": "COD", "end_year": "2025", "wiki_status": "verified"},
            {"polity_code": "STR-1960-1970", "iso3_code": "zar", "end_year": "1970", "wiki_status": "verified"},
        ],
    )
    monkeypatch.setattr(mod, "POLITIES", str(poldb))
    monkeypatch.setattr(mod, "ENTITIES", {"ZAR": ("Zaire", ("COD-1910-1960", "COD-1960-2025"))})

    assert mod.main() == 1


# ---------------------------------------------------------------------------
# 10. scripts/validate_cow_codes.py
# ---------------------------------------------------------------------------


def test_validate_cow_codes_skips_na_iso3_and_compares_case_insensitively(tmp_path, monkeypatch):
    import validate_cow_codes as mod

    cow_csv = _write_csv(
        tmp_path / "cow_state_system.csv",
        ["cow_code", "iso3"],
        [{"cow_code": "220", "iso3": "FRA"}],
    )
    poldb = _write_csv(
        tmp_path / "polities_database.csv",
        ["polity_code", "cow_code", "iso3_code", "wiki_status"],
        [
            {"polity_code": "NON-1800-1900", "cow_code": "220", "iso3_code": "NA", "wiki_status": "verified"},
            {"polity_code": "FRA-1919-2025", "cow_code": "220", "iso3_code": "fra", "wiki_status": "verified"},
        ],
    )
    monkeypatch.setattr(mod, "COW_STATES", str(cow_csv))
    monkeypatch.setattr(mod, "POLITIES", str(poldb))

    assert mod.iso3_observed() == set()


# ---------------------------------------------------------------------------
# 11. scripts/validate_subunit_codes.py
# ---------------------------------------------------------------------------


def test_validate_subunit_codes_catches_multi_hyphen_subunit_code(tmp_path, monkeypatch):
    import validate_subunit_codes as mod

    db = _write_csv(
        tmp_path / "polities_database.csv",
        ["polity_code", "polygon_source", "polygon_feature_id", "wiki_status"],
        [{"polity_code": "ARG-SAN-JUAN-1810-2025", "polygon_source": "", "polygon_feature_id": "", "wiki_status": "verified"}],
    )
    renames = _write_csv(tmp_path / "polity_code_renames.csv", mod.RENAME_FIELDS, [])
    monkeypatch.setattr(mod, "DB", str(db))
    monkeypatch.setattr(mod, "RENAMES", str(renames))

    assert mod.main() == 1


def test_validate_subunit_codes_rejects_rename_to_dead_polity(tmp_path, monkeypatch):
    import validate_subunit_codes as mod

    db = _write_csv(
        tmp_path / "polities_database.csv",
        ["polity_code", "polygon_source", "polygon_feature_id", "wiki_status"],
        [{"polity_code": "ARG-M-1853-2025", "polygon_source": "", "polygon_feature_id": "", "wiki_status": "retired"}],
    )
    renames = _write_csv(
        tmp_path / "polity_code_renames.csv",
        mod.RENAME_FIELDS,
        [{
            "old_code": "ARG-MENDOZA-1853-2025",
            "new_code": "ARG-M-1853-2025",
            "renamed_on": "2026-10-02",
            "change_ref": "#1",
            "rule_applied": "iso",
            "iso3166_2": "AR-M",
            "reason": "test",
        }],
    )
    monkeypatch.setattr(mod, "DB", str(db))
    monkeypatch.setattr(mod, "RENAMES", str(renames))

    assert mod.main() == 1


def test_validate_subunit_codes_rejects_impossible_calendar_date(tmp_path, monkeypatch):
    import validate_subunit_codes as mod

    db = _write_csv(
        tmp_path / "polities_database.csv",
        ["polity_code", "polygon_source", "polygon_feature_id", "wiki_status"],
        [{"polity_code": "ARG-M-1853-2025", "polygon_source": "", "polygon_feature_id": "", "wiki_status": "verified"}],
    )
    renames = _write_csv(
        tmp_path / "polity_code_renames.csv",
        mod.RENAME_FIELDS,
        [{
            "old_code": "ARG-MENDOZA-1853-2025",
            "new_code": "ARG-M-1853-2025",
            "renamed_on": "2026-02-30",
            "change_ref": "#1",
            "rule_applied": "iso",
            "iso3166_2": "AR-M",
            "reason": "test",
        }],
    )
    monkeypatch.setattr(mod, "DB", str(db))
    monkeypatch.setattr(mod, "RENAMES", str(renames))

    assert mod.main() == 1


def test_validate_subunit_codes_handles_wrong_rename_header_without_keyerror(tmp_path, monkeypatch):
    import validate_subunit_codes as mod

    db = _write_csv(
        tmp_path / "polities_database.csv",
        ["polity_code", "polygon_source", "polygon_feature_id", "wiki_status"],
        [{"polity_code": "ARG-M-1853-2025", "polygon_source": "", "polygon_feature_id": "", "wiki_status": "verified"}],
    )
    renames = _write_csv(
        tmp_path / "polity_code_renames.csv",
        ["wrong_col", "other_col"],
        [{"wrong_col": "A", "other_col": "B"}],
    )
    monkeypatch.setattr(mod, "DB", str(db))
    monkeypatch.setattr(mod, "RENAMES", str(renames))

    assert mod.main() == 1


# ---------------------------------------------------------------------------
# 12. scripts/validate_map_area_year.py
# ---------------------------------------------------------------------------


def test_validate_map_area_year_catches_year_end_past_ceiling():
    import validate_map_area_year as mod

    mappings = [{"area_code": "6", "polity_code": "AND-1800-2025", "year_end": "2030"}]
    spans = {"AND-1800-2025": (1800, 2025)}
    assert ("6", "AND-1800-2025") in mod.year_end_past_coverage(mappings, spans)


def test_validate_map_area_year_strips_wiki_status(tmp_path, monkeypatch):
    import validate_map_area_year as mod

    db = _write_csv(
        tmp_path / "polities_database.csv",
        ["polity_code", "start_year", "end_year", "wiki_status"],
        [
            {"polity_code": "OLD-1800-1990", "start_year": "1800", "end_year": "1990", "wiki_status": " retired "},
            {"polity_code": "LIV-1961-2025", "start_year": "1961", "end_year": "2025", "wiki_status": "verified"},
        ],
    )
    monkeypatch.setattr(mod, "DB", str(db))
    assert "OLD-1800-1990" not in mod.live_polity_codes()


def test_validate_map_area_year_rejects_inverted_range(tmp_path, monkeypatch):
    import validate_map_area_year as mod

    db = _write_csv(
        tmp_path / "polities_database.csv",
        ["polity_code", "start_year", "end_year", "wiki_status"],
        [{"polity_code": "LIV-1961-2025", "start_year": "1961", "end_year": "2025", "wiki_status": "verified"}],
    )
    fmap = _write_csv(
        tmp_path / "faostat_area_polity_map.csv",
        ["area_code", "polity_code", "year_start", "year_end"],
        [{"area_code": "1", "polity_code": "LIV-1961-2025", "year_start": "2000", "year_end": "1990"}],
    )
    edges = _write_csv(tmp_path / "polity_containment.csv", ["member_code", "container_code", "start_year", "end_year"], [])
    monkeypatch.setattr(mod, "DB", str(db))
    monkeypatch.setattr(mod, "MAP", str(fmap))
    monkeypatch.setattr(mod, "EDGES", str(edges))
    monkeypatch.setattr(mod, "BASELINE_YEAR_END_PAST_COVERAGE", frozenset())

    assert mod.main() == 1


# ---------------------------------------------------------------------------
# 13. scripts/validate_map_era_scope.py
# ---------------------------------------------------------------------------


def test_validate_map_era_scope_int_handles_inf_and_non_integer_float():
    import validate_map_era_scope as mod

    assert mod._int("inf") is None
    assert mod._int("-inf", -1) == -1
    assert mod._int("1960.5") is None
    assert mod._int("1961.0") == 1961


# ---------------------------------------------------------------------------
# 14. scripts/validate_matcher_fixture.py
# ---------------------------------------------------------------------------


def test_validate_matcher_fixture_cleans_tempfile_on_subprocess_exception(tmp_path, monkeypatch):
    import validate_matcher_fixture as mod

    fake_intake = tmp_path / "00_intake.py"
    fake_intake.write_text("# stub\n", encoding="utf-8")
    monkeypatch.setattr(mod, "INTAKE", str(fake_intake))

    created: list[str] = []
    real_ntf = mod.tempfile.NamedTemporaryFile

    def tracking_ntf(*args, **kwargs):
        fh = real_ntf(*args, **kwargs)
        created.append(fh.name)
        return fh

    def boom(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd="python3", timeout=1)

    monkeypatch.setattr(mod.tempfile, "NamedTemporaryFile", tracking_ntf)
    monkeypatch.setattr(mod.subprocess, "run", boom)

    with pytest.raises(subprocess.TimeoutExpired):
        mod.check_intake_runs()

    assert len(created) == 1
    assert not os.path.exists(created[0])


# ---------------------------------------------------------------------------
# 15. scripts/validate_matcher_orphan_guard.py
# ---------------------------------------------------------------------------


def test_validate_matcher_orphan_guard_rejects_blank_polity_code_in_crosswalk(tmp_path, monkeypatch):
    import validate_matcher_orphan_guard as mod

    _write_csv(
        tmp_path / "data/final/polities_database.csv",
        ["polity_code", "wiki_status"],
        [{"polity_code": "ALP-1900-2025", "wiki_status": "verified"}],
    )
    _write_csv(
        tmp_path / "crosswalk.csv",
        ["polity_code"],
        [{"polity_code": "ALP-1900-2025"}, {"polity_code": "   "}],
    )
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "CROSSWALKS", (("crosswalk.csv", "polity_code"),))
    monkeypatch.setattr(mod, "GUARDED_WRITERS", ())
    monkeypatch.setattr(mod, "GUARD_DECLARATIONS", ())

    assert mod.main() == 1


def test_validate_matcher_orphan_guard_ignores_commented_out_guard_call(tmp_path, monkeypatch):
    import validate_matcher_orphan_guard as mod

    _write_csv(
        tmp_path / "data/final/polities_database.csv",
        ["polity_code", "wiki_status"],
        [{"polity_code": "ALP-1900-2025", "wiki_status": "verified"}],
    )
    _write_csv(tmp_path / "crosswalk.csv", ["polity_code"], [{"polity_code": "ALP-1900-2025"}])
    (tmp_path / "writer.py").write_text(
        "# refuse_orphan_codes(counts)\n"
        "df.to_parquet('out.parquet')\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "CROSSWALKS", (("crosswalk.csv", "polity_code"),))
    monkeypatch.setattr(mod, "GUARDED_WRITERS", (("writer.py", "refuse_orphan_codes(", "to_parquet("),))
    monkeypatch.setattr(mod, "GUARD_DECLARATIONS", ())

    assert mod.main() == 1


# ---------------------------------------------------------------------------
# 16. scripts/validate_routed_units_are_aliased.py
# ---------------------------------------------------------------------------


def test_validate_routed_units_are_aliased_requires_alias_to_target_routed_polity(tmp_path, monkeypatch):
    import validate_routed_units_are_aliased as mod

    poldb = _write_csv(
        tmp_path / "polities_database.csv",
        ["polity_code", "start_year", "end_year", "wiki_status"],
        [
            {"polity_code": "ARG-P-1955-2025", "start_year": "1955", "end_year": "2025", "wiki_status": "verified"},
            {"polity_code": "TWN-1895-1945", "start_year": "1895", "end_year": "1945", "wiki_status": "verified"},
        ],
    )
    aliases = _write_csv(
        tmp_path / "label_alias_map.csv",
        ["source_label", "year_start", "year_end", "polity_code"],
        [{"source_label": "Formosa", "year_start": "1955", "year_end": "2020", "polity_code": "TWN-1895-1945"}],
    )
    ledger = _write_csv(
        tmp_path / "routing_verdicts.csv",
        ["country", "unit_id", "admin_name", "page_polity_code", "matched_polity_code", "extra_pages", "coverage_json"],
        [{
            "country": "Argentina",
            "unit_id": "ARG-FORMOSA",
            "admin_name": "Formosa",
            "page_polity_code": "ARG-P-1955-2025",
            "matched_polity_code": "",
            "extra_pages": "",
            "coverage_json": json.dumps([{"disposition": "matched", "start_year": 1960, "end_year": 1965}]),
        }],
    )
    monkeypatch.setattr(mod, "POLDB", str(poldb))
    monkeypatch.setattr(mod, "ALIASES", str(aliases))
    monkeypatch.setattr(mod, "LEDGER", str(ledger))

    assert mod.main() == 1


def test_validate_routed_units_are_aliased_accepts_unranged_and_label_key_aliases(tmp_path, monkeypatch):
    import validate_routed_units_are_aliased as mod

    poldb = _write_csv(
        tmp_path / "polities_database.csv",
        ["polity_code", "start_year", "end_year", "wiki_status"],
        [{"polity_code": "CHL-BI-1976-2025", "start_year": "1976", "end_year": "2025", "wiki_status": "verified"}],
    )
    aliases = _write_csv(
        tmp_path / "label_alias_map.csv",
        ["source_label", "year_start", "year_end", "polity_code"],
        # Unranged (blank bounds) + accent/case normalized via label_key.
        [{"source_label": "biobio", "year_start": "", "year_end": "", "polity_code": "CHL-BI-1976-2025"}],
    )
    ledger = _write_csv(
        tmp_path / "routing_verdicts.csv",
        ["country", "unit_id", "admin_name", "page_polity_code", "matched_polity_code", "extra_pages", "coverage_json"],
        [{
            "country": "Chile",
            "unit_id": "CHL-BI",
            "admin_name": "Biobío",
            "page_polity_code": "CHL-BI-1976-2025",
            "matched_polity_code": "",
            "extra_pages": "",
            "coverage_json": json.dumps([{"disposition": "matched", "start_year": 1980, "end_year": 1990}]),
        }],
    )
    monkeypatch.setattr(mod, "POLDB", str(poldb))
    monkeypatch.setattr(mod, "ALIASES", str(aliases))
    monkeypatch.setattr(mod, "LEDGER", str(ledger))

    assert mod.main() == 0


def test_validate_routed_units_are_aliased_falls_back_on_whitespace_page_polity_code(tmp_path, monkeypatch):
    import validate_routed_units_are_aliased as mod

    poldb = _write_csv(
        tmp_path / "polities_database.csv",
        ["polity_code", "start_year", "end_year", "wiki_status"],
        [{"polity_code": "CHL-BI-1976-2025", "start_year": "1976", "end_year": "2025", "wiki_status": "verified"}],
    )
    aliases = _write_csv(
        tmp_path / "label_alias_map.csv",
        ["source_label", "year_start", "year_end", "polity_code"],
        [],
    )
    ledger = _write_csv(
        tmp_path / "routing_verdicts.csv",
        ["country", "unit_id", "admin_name", "page_polity_code", "matched_polity_code", "extra_pages", "coverage_json"],
        [{
            "country": "Chile",
            "unit_id": "CHL-BI",
            "admin_name": "Biobío",
            "page_polity_code": "   ",
            "matched_polity_code": "CHL-BI-1976-2025",
            "extra_pages": "",
            "coverage_json": json.dumps([{"disposition": "matched", "start_year": 1980, "end_year": 1990}]),
        }],
    )
    monkeypatch.setattr(mod, "POLDB", str(poldb))
    monkeypatch.setattr(mod, "ALIASES", str(aliases))
    monkeypatch.setattr(mod, "LEDGER", str(ledger))

    assert mod.main() == 1


# ---------------------------------------------------------------------------
# 17. scripts/validate_name_labels_single_country.py
# ---------------------------------------------------------------------------


def test_validate_name_labels_single_country_normalizes_with_label_key(tmp_path, monkeypatch):
    import validate_name_labels_single_country as mod

    ledger = _write_csv(
        tmp_path / "routing_verdicts.csv",
        ["country", "unit_id", "admin_name"],
        [
            {"country": "Argentina", "unit_id": "ARG-CORDOBA", "admin_name": "Córdoba"},
            {"country": "Colombia", "unit_id": "COL-CORDOBA", "admin_name": "Cordoba"},
        ],
    )
    names = _write_csv(
        tmp_path / "panel_unit_names.csv",
        ["country", "unit_id", "admin_name"],
        [
            {"country": "Argentina", "unit_id": "ARG-CORDOBA", "admin_name": "Córdoba"},
            {"country": "Colombia", "unit_id": "COL-CORDOBA", "admin_name": "Cordoba"},
        ],
    )
    aliases = _write_csv(
        tmp_path / "label_alias_map.csv",
        ["source_label", "source", "polity_code"],
        [{"source_label": "cordoba", "source": "juan-subnational", "polity_code": "ARG-X-1853-2025"}],
    )
    monkeypatch.setattr(mod, "LEDGER", str(ledger))
    monkeypatch.setattr(mod, "NAMES", str(names))
    monkeypatch.setattr(mod, "ALIASES", str(aliases))

    assert mod.main() == 1


def test_validate_name_labels_single_country_handles_missing_aliases_cleanly(tmp_path, monkeypatch):
    import validate_name_labels_single_country as mod

    ledger = _write_csv(tmp_path / "routing_verdicts.csv", ["country", "unit_id", "admin_name"], [])
    names = _write_csv(tmp_path / "panel_unit_names.csv", ["country", "unit_id", "admin_name"], [])
    monkeypatch.setattr(mod, "LEDGER", str(ledger))
    monkeypatch.setattr(mod, "NAMES", str(names))
    monkeypatch.setattr(mod, "ALIASES", str(tmp_path / "missing_aliases.csv"))

    assert mod.main() == 1


# ---------------------------------------------------------------------------
# 18. scripts/validate_matched_target_territory.py
# ---------------------------------------------------------------------------


def test_validate_matched_target_territory_whitespace_page_polity_fallback(tmp_path, monkeypatch):
    gpd = pytest.importorskip("geopandas")
    from shapely.geometry import box
    import validate_matched_target_territory as mod

    gpkg = tmp_path / "polities_database.gpkg"
    gdf = gpd.GeoDataFrame(
        [
            {"polity_code": "SUB-1900-2025", "geometry": box(0, 0, 1, 1)},
            {"polity_code": "BIG-1900-2025", "geometry": box(0, 0, 5, 5)},
        ],
        crs="EPSG:4326",
    )
    gdf.to_file(gpkg, driver="GPKG")

    poldb = _write_csv(
        tmp_path / "polities_database.csv",
        ["polity_code", "polity_type"],
        [
            {"polity_code": "SUB-1900-2025", "polity_type": "subnational"},
            {"polity_code": "BIG-1900-2025", "polity_type": "national"},
        ],
    )
    ledger = _write_csv(
        tmp_path / "routing_verdicts.csv",
        ["country", "unit_id", "page_polity_code", "matched_polity_code", "coverage_json"],
        [
            {
                "country": "Testland",
                "unit_id": "TST-SUB",
                "page_polity_code": "   ",
                "matched_polity_code": "SUB-1900-2025",
                "coverage_json": json.dumps([
                    {"disposition": "matched", "polity_code": "BIG-1900-2025", "start_year": 1950, "end_year": 1960}
                ]),
            },
        ],
    )
    monkeypatch.setattr(mod, "LEDGER", str(ledger))
    monkeypatch.setattr(mod, "POLDB", str(poldb))
    monkeypatch.setattr(mod, "GPKG", str(gpkg))

    assert mod.main() == 1


def test_validate_matched_target_territory_handles_non_list_coverage_json(tmp_path, monkeypatch):
    gpd = pytest.importorskip("geopandas")
    from shapely.geometry import box
    import validate_matched_target_territory as mod

    gpkg = tmp_path / "polities_database.gpkg"
    gdf = gpd.GeoDataFrame(
        [{"polity_code": "SUB-1900-2025", "geometry": box(0, 0, 1, 1)}],
        crs="EPSG:4326",
    )
    gdf.to_file(gpkg, driver="GPKG")

    poldb = _write_csv(
        tmp_path / "polities_database.csv",
        ["polity_code", "polity_type"],
        [{"polity_code": "SUB-1900-2025", "polity_type": "subnational"}],
    )
    ledger = _write_csv(
        tmp_path / "routing_verdicts.csv",
        ["country", "unit_id", "page_polity_code", "matched_polity_code", "coverage_json"],
        [
            {
                "country": "Testland",
                "unit_id": "TST-BADJSON",
                "page_polity_code": "SUB-1900-2025",
                "matched_polity_code": "",
                "coverage_json": "123",
            },
        ],
    )
    monkeypatch.setattr(mod, "LEDGER", str(ledger))
    monkeypatch.setattr(mod, "POLDB", str(poldb))
    monkeypatch.setattr(mod, "GPKG", str(gpkg))

    assert mod.main() == 1


def test_validate_matched_target_territory_checks_missing_poldb(tmp_path, monkeypatch):
    import validate_matched_target_territory as mod

    ledger = _write_csv(tmp_path / "routing_verdicts.csv", ["unit_id"], [])
    gpkg = tmp_path / "polities_database.gpkg"
    gpkg.write_text("stub", encoding="utf-8")
    monkeypatch.setattr(mod, "LEDGER", str(ledger))
    monkeypatch.setattr(mod, "POLDB", str(tmp_path / "missing_polities.csv"))
    monkeypatch.setattr(mod, "GPKG", str(gpkg))

    assert mod.main() == 1


# ---------------------------------------------------------------------------
# 19. scripts/validate_order_decided_families.py
# ---------------------------------------------------------------------------


def test_validate_order_decided_families_bad_row_does_not_blind_entire_family(tmp_path, monkeypatch):
    import validate_order_decided_families as mod

    poldb = _write_csv(
        tmp_path / "polities_database.csv",
        ["polity_code", "iso3_code", "start_year", "end_year", "polity_type", "wiki_status"],
        [
            {"polity_code": "ZZ1-1900-1950", "iso3_code": "ZZZ", "start_year": "1900", "end_year": "1950", "polity_type": "colonial", "wiki_status": "verified"},
            {"polity_code": "ZZ2-1900-1950", "iso3_code": "ZZZ", "start_year": "1900", "end_year": "1950", "polity_type": "colonial", "wiki_status": "verified"},
            {"polity_code": "ZZ3-1900-1950", "iso3_code": "ZZZ", "start_year": "", "end_year": "", "polity_type": "colonial", "wiki_status": "verified"},
        ],
    )
    monkeypatch.setattr(mod, "CSV_PATH", str(poldb))
    monkeypatch.setattr(mod, "ALIAS_PATH", str(tmp_path / "missing_aliases.csv"))
    monkeypatch.setattr(mod, "BASELINE_ORDERED", {})

    assert mod.main() == 1


def test_validate_order_decided_families_skips_na_and_normalizes_case(tmp_path, monkeypatch):
    import validate_order_decided_families as mod

    # Case 1: two unrelated rows with iso3_code="NA" must NOT collide as family "NA".
    poldb_na = _write_csv(
        tmp_path / "polities_na.csv",
        ["polity_code", "iso3_code", "start_year", "end_year", "polity_type", "wiki_status"],
        [
            {"polity_code": "AA1-1900-1950", "iso3_code": "NA", "start_year": "1900", "end_year": "1950", "polity_type": "colonial", "wiki_status": "verified"},
            {"polity_code": "BB1-1900-1950", "iso3_code": "NA", "start_year": "1900", "end_year": "1950", "polity_type": "colonial", "wiki_status": "verified"},
        ],
    )
    monkeypatch.setattr(mod, "CSV_PATH", str(poldb_na))
    monkeypatch.setattr(mod, "ALIAS_PATH", str(tmp_path / "missing_aliases.csv"))
    monkeypatch.setattr(mod, "BASELINE_ORDERED", {})
    assert mod.main() == 0

    # Case 2: lowercase "zzz" and uppercase "ZZZ" are one ISO family in matchlib and MUST fail.
    poldb_case = _write_csv(
        tmp_path / "polities_case.csv",
        ["polity_code", "iso3_code", "start_year", "end_year", "polity_type", "wiki_status"],
        [
            {"polity_code": "ZZ1-1900-1950", "iso3_code": "zzz", "start_year": "1900", "end_year": "1950", "polity_type": "colonial", "wiki_status": "verified"},
            {"polity_code": "ZZ2-1900-1950", "iso3_code": "ZZZ", "start_year": "1900", "end_year": "1950", "polity_type": "colonial", "wiki_status": "verified"},
        ],
    )
    monkeypatch.setattr(mod, "CSV_PATH", str(poldb_case))
    assert mod.main() == 1


# ---------------------------------------------------------------------------
# 20. scripts/validate_panel_units_shared_polity.py
# ---------------------------------------------------------------------------


def test_validate_panel_units_shared_polity_supports_dict_coverage_json_and_large_fields(tmp_path, monkeypatch):
    import validate_panel_units_shared_polity as mod

    ledger = _write_csv(
        tmp_path / "routing_verdicts.csv",
        ["unit_id", "matched_polity_code", "page_polity_code", "coverage_json", "notes"],
        [
            {
                "unit_id": "ESP-A",
                "matched_polity_code": "   ",
                "page_polity_code": "ESP-07-1833-2025 ",
                "coverage_json": json.dumps({"segments": [{"disposition": "matched", "polity_code": "  ", "start_year": 1950, "end_year": 2000}]}),
                "notes": "x" * 150000,
            },
            {
                "unit_id": "ESP-B",
                "matched_polity_code": "ESP-07-1833-2025",
                "page_polity_code": "",
                "coverage_json": json.dumps({"segments": [{"disposition": "matched", "start_year": 1960, "end_year": 2010}]}),
                "notes": "",
            },
        ],
    )
    segs = mod.routed_segments(str(ledger))
    pairs = mod.shared_pairs(segs)
    assert ("ESP-07-1833-2025", "ESP-A", "ESP-B") in pairs


def test_validate_panel_units_shared_polity_ignores_inverted_interval():
    import validate_panel_units_shared_polity as mod

    segs = {"ESP-07-1833-2025": [("ESP-A", 1980, 1970), ("ESP-B", 1950, 2000)]}
    assert mod.shared_pairs(segs) == {}


# ---------------------------------------------------------------------------
# 21. scripts/validate_registry_unmapped.py
# ---------------------------------------------------------------------------


def test_validate_registry_unmapped_case_insensitive_iso_and_skips_na(tmp_path, monkeypatch):
    import validate_registry_unmapped as mod

    db = _write_csv(
        tmp_path / "polities_database.csv",
        ["polity_code", "iso3_code", "wiki_status"],
        [
            {"polity_code": "ABW-1800-2025", "iso3_code": "ABW", "wiki_status": "verified"},
            {"polity_code": "NA-1900-2025", "iso3_code": "", "wiki_status": "verified"},
        ],
    )
    fmap = _write_csv(tmp_path / "faostat_area_polity_map.csv", ["area_code", "polity_code"], [])

    # Lowercase "abw" must match live ABW-1800-2025 -> FAIL.
    unmapped_case = _write_csv(
        tmp_path / "unmapped_case.csv",
        ["area_code", "iso3", "source_label"],
        [{"area_code": "22", "iso3": "abw", "source_label": "Aruba"}],
    )
    monkeypatch.setattr(mod, "DB", str(db))
    monkeypatch.setattr(mod, "MAP", str(fmap))
    monkeypatch.setattr(mod, "UNMAPPED", str(unmapped_case))
    assert mod.main() == 1

    # Literal "NA" in iso3 means missing, must NOT match prefix "NA" -> PASS.
    unmapped_na = _write_csv(
        tmp_path / "unmapped_na.csv",
        ["area_code", "iso3", "source_label"],
        [{"area_code": "999", "iso3": "NA", "source_label": "Unspecified"}],
    )
    monkeypatch.setattr(mod, "UNMAPPED", str(unmapped_na))
    assert mod.main() == 0


# ---------------------------------------------------------------------------
# 22. scripts/validate_same_polity_overlaps.py
# ---------------------------------------------------------------------------


def test_validate_same_polity_overlaps_handles_non_integer_counts(tmp_path, monkeypatch):
    import validate_same_polity_overlaps as mod

    poldb = _write_csv(
        tmp_path / "polities_database.csv",
        ["polity_code", "wiki_status"],
        [{"polity_code": "ETH-1907-1936", "wiki_status": "verified"}],
    )
    bad_int = _write_csv(
        tmp_path / "bad_int.csv",
        ["whep_code", "source", "label_a", "label_b", "relation", "shared_cells", "n_equal", "n_a_gt_b", "n_b_gt_a"],
        [{
            "whep_code": "ETH-1907-1936", "source": "iia", "label_a": "a", "label_b": "b",
            "relation": "identical", "shared_cells": "oops", "n_equal": "1", "n_a_gt_b": "0", "n_b_gt_a": "0",
        }],
    )
    monkeypatch.setattr(mod, "POLITIES", str(poldb))
    monkeypatch.setattr(mod, "TABLE", str(bad_int))
    monkeypatch.setattr(mod, "BASELINE_PAIRS", 1)
    monkeypatch.setattr(mod, "BASELINE_SUPPORTED", frozenset({("ETH-1907-1936", "iia", "a", "b", "identical")}))

    assert mod.main() == 1


def test_validate_same_polity_overlaps_rejects_negative_and_zero_counts(tmp_path, monkeypatch):
    import validate_same_polity_overlaps as mod

    poldb = _write_csv(
        tmp_path / "polities_database.csv",
        ["polity_code", "wiki_status"],
        [{"polity_code": "ETH-1907-1936", "wiki_status": "verified"}],
    )
    neg_count = _write_csv(
        tmp_path / "neg_count.csv",
        ["whep_code", "source", "label_a", "label_b", "relation", "shared_cells", "n_equal", "n_a_gt_b", "n_b_gt_a"],
        [{
            "whep_code": "ETH-1907-1936", "source": "iia", "label_a": "a", "label_b": "b",
            "relation": "identical", "shared_cells": "5", "n_equal": "6", "n_a_gt_b": "-1", "n_b_gt_a": "0",
        }],
    )
    monkeypatch.setattr(mod, "POLITIES", str(poldb))
    monkeypatch.setattr(mod, "TABLE", str(neg_count))
    monkeypatch.setattr(mod, "BASELINE_PAIRS", 1)
    monkeypatch.setattr(mod, "BASELINE_SUPPORTED", frozenset({("ETH-1907-1936", "iia", "a", "b", "identical")}))

    assert mod.main() == 1


def test_validate_same_polity_overlaps_rejects_duplicate_pair_rows(tmp_path, monkeypatch):
    import validate_same_polity_overlaps as mod

    poldb = _write_csv(
        tmp_path / "polities_database.csv",
        ["polity_code", "wiki_status"],
        [{"polity_code": "ETH-1907-1936", "wiki_status": "verified"}],
    )
    dup_tbl = _write_csv(
        tmp_path / "dup.csv",
        ["whep_code", "source", "label_a", "label_b", "relation", "shared_cells", "n_equal", "n_a_gt_b", "n_b_gt_a"],
        [
            {
                "whep_code": "ETH-1907-1936", "source": "iia", "label_a": "a", "label_b": "b",
                "relation": "identical", "shared_cells": "2", "n_equal": "2", "n_a_gt_b": "0", "n_b_gt_a": "0",
            },
            {
                "whep_code": "ETH-1907-1936", "source": "iia", "label_a": "a", "label_b": "b",
                "relation": "identical", "shared_cells": "2", "n_equal": "2", "n_a_gt_b": "0", "n_b_gt_a": "0",
            },
        ],
    )
    monkeypatch.setattr(mod, "POLITIES", str(poldb))
    monkeypatch.setattr(mod, "TABLE", str(dup_tbl))
    monkeypatch.setattr(mod, "BASELINE_PAIRS", 2)
    monkeypatch.setattr(
        mod,
        "BASELINE_SUPPORTED",
        frozenset({("ETH-1907-1936", "iia", "a", "b", "identical")}),
    )

    assert mod.main() == 1


# ---------------------------------------------------------------------------
# 23. scripts/validate_cross_family_names.py
# ---------------------------------------------------------------------------


def test_validate_cross_family_names_folds_unicode_accents_and_ignores_empty_names(tmp_path, monkeypatch):
    import validate_cross_family_names as mod

    assert mod.normalise("Córdoba") == "cordoba"

    # Accented vs unaccented across families MUST collide.
    poldb = _write_csv(
        tmp_path / "polities_accents.csv",
        ["polity_code", "polity_name", "wiki_status"],
        [
            {"polity_code": "AAA-1900-2025", "polity_name": "Córdoba", "wiki_status": "verified"},
            {"polity_code": "BBB-1900-2025", "polity_name": "Cordoba", "wiki_status": "verified"},
        ],
    )
    monkeypatch.setattr(mod, "POLITIES", str(poldb))
    monkeypatch.setattr(mod, "BASELINE", frozenset())
    assert mod.main() == 1

    # Blank / symbol-only names MUST NOT falsely collide.
    poldb_empty = _write_csv(
        tmp_path / "polities_empty.csv",
        ["polity_code", "polity_name", "wiki_status"],
        [
            {"polity_code": "AAA-1900-2025", "polity_name": "---", "wiki_status": "verified"},
            {"polity_code": "BBB-1900-2025", "polity_name": "...", "wiki_status": "verified"},
        ],
    )
    monkeypatch.setattr(mod, "POLITIES", str(poldb_empty))
    assert mod.main() == 0


# ---------------------------------------------------------------------------
# 24. scripts/validate_live_name_ambiguity.py
# ---------------------------------------------------------------------------


def test_validate_live_name_ambiguity_ignores_empty_or_inverted_exclusive_span(tmp_path, monkeypatch):
    import validate_live_name_ambiguity as mod

    poldb = _write_csv(
        tmp_path / "polities_database.csv",
        ["polity_code", "polity_name", "start_year", "end_year", "wiki_status"],
        [
            {"polity_code": "ALP-1900-2000", "polity_name": "Alpina", "start_year": "1900", "end_year": "2000", "wiki_status": "verified"},
            {"polity_code": "ALP-1950-1950", "polity_name": "Alpina", "start_year": "1950", "end_year": "1950", "wiki_status": "verified"},
        ],
    )
    bl = tmp_path / "baseline.txt"
    bl.write_text("", encoding="utf-8")
    monkeypatch.setattr(mod, "CSV_PATH", str(poldb))
    monkeypatch.setattr(mod, "BASELINE_PATH", str(bl))

    assert mod.main() == 0
