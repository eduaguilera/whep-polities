"""Offline red-before-fix unit tests for lineage, period, containment, area, and schema validators.

All tests construct minimal synthetic fixtures inside ``tmp_path`` and never touch
committed ``data/final/``, ``wiki/``, or network resources.
"""
from __future__ import annotations

import csv
import importlib
import json
import math
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return path


def _polity_row(
    code: str,
    start: int | str,
    end: int | str,
    *,
    name: str | None = None,
    ptype: str = "national",
    iso3: str = "",
    status: str = "draft",
    polygon_source: str = "cshapes-2.0",
    predecessor: str = "",
    successor: str = "",
) -> dict:
    return {
        "polity_code": code,
        "polity_name": name or code,
        "start_year": str(start),
        "end_year": str(end),
        "polity_type": ptype,
        "iso3_code": iso3,
        "cow_code": "",
        "continent": "Europe",
        "wiki_status": status,
        "last_ingest": "2026-01-01",
        "polygon_source": polygon_source,
        "polygon_feature_id": "1",
        "polygon_feature_year": "1900",
        "polygon_status": "assigned",
        "polygon_area_km2": "",
        "predecessor": predecessor,
        "successor": successor,
        "polygon_feature_date": "",
        "polygon_area_source": "geodesic_wgs84",
        "stated_area_km2": "",
    }


POLITY_FIELDS = list(_polity_row("AAA-1800-1900", 1800, 1900).keys())


def _write_gpkg(path: Path, records: list[dict]) -> Path:
    gpd = pytest.importorskip("geopandas")
    path.parent.mkdir(parents=True, exist_ok=True)
    gdf = gpd.GeoDataFrame(records, crs="EPSG:4326")
    gdf.to_file(path, driver="GPKG")
    return path


def _square(lon0: float, lat0: float, size: float = 1.0):
    shapely_geom = pytest.importorskip("shapely.geometry")
    return shapely_geom.Polygon(
        [
            (lon0, lat0),
            (lon0 + size, lat0),
            (lon0 + size, lat0 + size),
            (lon0, lat0 + size),
            (lon0, lat0),
        ]
    )


# ---------------------------------------------------------------------------
# 1. validate_chain_integrity.py
# ---------------------------------------------------------------------------


def _setup_chain_fixture(
    tmp_path: Path,
    monkeypatch,
    rows: list[dict],
    pages: dict[str, str] | None = None,
    succ_only: int = 0,
    pred_only: int = 0,
):
    mod = importlib.import_module("validate_chain_integrity")
    csv_path = _write_csv(tmp_path / "polities_database.csv", POLITY_FIELDS, rows)
    wiki_dir = tmp_path / "wiki" / "polities"
    wiki_dir.mkdir(parents=True, exist_ok=True)
    for fname, content in (pages or {}).items():
        (wiki_dir / fname).write_text(content, encoding="utf-8")
    monkeypatch.setattr(mod, "CSV_PATH", str(csv_path))
    monkeypatch.setattr(mod, "WIKI_DIR", str(wiki_dir))
    monkeypatch.setattr(mod, "BASELINE_CEILING", {})
    monkeypatch.setattr(mod, "BASELINE_LINKS", {})
    monkeypatch.setattr(
        mod,
        "BASELINE_ASYMMETRY",
        {"successor_only": succ_only, "predecessor_only": pred_only},
    )
    return mod


def test_chain_integrity_predecessor_impossible_order(tmp_path, monkeypatch, capsys):
    rows = [
        _polity_row("AAA-1800-1900", 1800, 1900, predecessor="BBB-1910-1950"),
        _polity_row("BBB-1910-1950", 1910, 1950),
    ]
    mod = _setup_chain_fixture(tmp_path, monkeypatch, rows, pred_only=1)
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "IMPOSSIBLE ORDER" in out


def test_chain_integrity_predecessor_cycle_and_self_predecessor(
    tmp_path, monkeypatch, capsys
):
    rows = [
        _polity_row("AAA-1900-1950", 1900, 1950, predecessor="BBB-1900-1950"),
        _polity_row("BBB-1900-1950", 1900, 1950, predecessor="AAA-1900-1950"),
        _polity_row("CCC-1900-1950", 1900, 1950, predecessor="CCC-1900-1950"),
    ]
    mod = _setup_chain_fixture(tmp_path, monkeypatch, rows, pred_only=3)
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "CYCLE" in out


def test_chain_integrity_combined_graph_two_cycle(tmp_path, monkeypatch, capsys):
    # Exact shape of #790 (TTPI-1947-1994 / MHL-1874-2025): a single row names
    # an overlapping polity as both predecessor and successor. Neither adj nor
    # pred_adj alone has a cycle, and overlapping spans avoid Signal B.
    rows = [
        _polity_row(
            "AAA-1947-1994",
            1947,
            1994,
            predecessor="BBB-1874-2025",
            successor="BBB-1874-2025",
        ),
        _polity_row("BBB-1874-2025", 1874, 2025),
    ]
    mod = _setup_chain_fixture(tmp_path, monkeypatch, rows, succ_only=1, pred_only=1)
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "CYCLE (combined):" in out
    assert "AAA-1947-1994" in out
    assert "BBB-1874-2025" in out


def test_chain_integrity_combined_graph_three_cycle(tmp_path, monkeypatch, capsys):
    # Mixed 3-cycle: A -> B via successor, B -> C and C -> A via reversed predecessor.
    # Neither adj nor pred_adj alone is cyclic.
    rows = [
        _polity_row(
            "AAA-1900-2000",
            1900,
            2000,
            predecessor="CCC-1900-2000",
            successor="BBB-1900-2000",
        ),
        _polity_row("BBB-1900-2000", 1900, 2000),
        _polity_row("CCC-1900-2000", 1900, 2000, predecessor="BBB-1900-2000"),
    ]
    mod = _setup_chain_fixture(tmp_path, monkeypatch, rows, succ_only=1, pred_only=2)
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "CYCLE (combined):" in out
    assert "AAA-1900-2000" in out
    assert "BBB-1900-2000" in out
    assert "CCC-1900-2000" in out


def test_chain_integrity_subnational_broken_wiki_link(tmp_path, monkeypatch, capsys):
    rows = [_polity_row("ITA-ABM-1861-2025", 1861, 2025)]
    pages = {
        "ita-abm-1861-2025.md": (
            "---\npolity_code: ITA-ABM-1861-2025\n---\n"
            "See [missing](ita-abm-1861-9999.md).\n"
        )
    }
    mod = _setup_chain_fixture(tmp_path, monkeypatch, rows, pages=pages)
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "BROKEN PAGE LINK" in out
    assert "ita-abm-1861-9999" in out


def test_chain_integrity_subnational_self_replacing_page(tmp_path, monkeypatch, capsys):
    rows = [_polity_row("ITA-ABM-1861-2025", 1861, 2025)]
    pages = {
        "ita-abm-1861-2025.md": (
            "---\npolity_code: ITA-ABM-1861-2025\n---\n"
            "Span updated, replacing `ITA-ABM-1861-2025`.\n"
        )
    }
    mod = _setup_chain_fixture(tmp_path, monkeypatch, rows, pages=pages)
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "SELF-REPLACING PAGE" in out


def test_chain_integrity_uses_column_years_for_order(tmp_path, monkeypatch, capsys):
    # Code says 1900-1950, but actual columns say start_year=1930, end_year=1950;
    # successor ends in 1920 (before actual start_year 1930).
    rows = [
        _polity_row("AAA-1900-1950", 1930, 1950, successor="BBB-1890-1920"),
        _polity_row("BBB-1890-1920", 1890, 1920, predecessor="AAA-1900-1950"),
    ]
    mod = _setup_chain_fixture(tmp_path, monkeypatch, rows)
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "IMPOSSIBLE ORDER" in out


def test_chain_integrity_valid_minimal_graph_passes(tmp_path, monkeypatch):
    rows = [
        _polity_row("AAA-1800-1900", 1800, 1900, successor="AAA-1900-2025"),
        _polity_row("AAA-1900-2025", 1900, 2025, predecessor="AAA-1800-1900"),
    ]
    pages = {
        "aaa-1800-1900.md": "---\npolity_code: AAA-1800-1900\n---\nSee [next](aaa-1900-2025.md).\n",
        "aaa-1900-2025.md": "---\npolity_code: AAA-1900-2025\n---\nSee [prev](aaa-1800-1900.md).\n",
    }
    mod = _setup_chain_fixture(tmp_path, monkeypatch, rows, pages=pages)
    assert mod.main() == 0


# ---------------------------------------------------------------------------
# 2. validate_period_gaps.py
# ---------------------------------------------------------------------------


def _setup_gaps_fixture(tmp_path: Path, monkeypatch, rows: list[dict]):
    mod = importlib.import_module("validate_period_gaps")
    db = _write_csv(tmp_path / "polities_database.csv", POLITY_FIELDS, rows)
    monkeypatch.setattr(mod, "DB", str(db))
    monkeypatch.setattr(mod, "ALIAS", str(tmp_path / "missing_alias.csv"))
    monkeypatch.setattr(mod, "SUCCESSOR_MAP", str(tmp_path / "missing_smap.csv"))
    monkeypatch.setattr(mod, "BASELINE", frozenset())
    monkeypatch.setattr(mod, "SHORT_GAP_ACCEPTED", {})
    return mod


def test_period_gaps_nested_period_does_not_fabricate_phantom_gap(
    tmp_path, monkeypatch
):
    # [1800, 1950) covers [1900, 1920), even though [1850, 1900) ends at 1900.
    rows = [
        _polity_row("AAA-1800-1950", 1800, 1950),
        _polity_row("AAA-1850-1900", 1850, 1900),
        _polity_row("AAA-1920-2000", 1920, 2000),
    ]
    mod = _setup_gaps_fixture(tmp_path, monkeypatch, rows)
    assert mod.main() == 0


def test_period_gaps_reads_column_years_not_code(tmp_path, monkeypatch, capsys):
    # Code says 1800-1900, but columns say end_year=1898, leaving a 2-year gap 1898-1899.
    rows = [
        _polity_row("AAA-1800-1900", 1800, 1898),
        _polity_row("AAA-1900-2000", 1900, 2000),
    ]
    mod = _setup_gaps_fixture(tmp_path, monkeypatch, rows)
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "SHORT gap" in out


def test_period_gaps_strips_dead_status_whitespace(tmp_path, monkeypatch):
    rows = [
        _polity_row("AAA-1800-1850", 1800, 1850, status=" retired "),
        _polity_row("AAA-1900-2000", 1900, 2000),
    ]
    mod = _setup_gaps_fixture(tmp_path, monkeypatch, rows)
    assert mod.main() == 0


def test_period_gaps_alias_claims_prefix_and_unranged(tmp_path, monkeypatch):
    mod = importlib.import_module("validate_period_gaps")
    alias_wrong = _write_csv(
        tmp_path / "alias_wrong.csv",
        ["source_label", "source", "year_start", "year_end", "polity_code"],
        [
            {
                "source_label": "Wrong Prefix",
                "source": "iia",
                "year_start": "1900",
                "year_end": "1950",
                "polity_code": "MARX-1900-1950",
            },
        ],
    )
    monkeypatch.setattr(mod, "ALIAS", str(alias_wrong))
    assert mod.alias_claims(1920, "MAR") == 0

    alias_unranged = _write_csv(
        tmp_path / "alias_unranged.csv",
        ["source_label", "source", "year_start", "year_end", "polity_code"],
        [
            {
                "source_label": "Unranged",
                "source": "iia",
                "year_start": "",
                "year_end": "",
                "polity_code": "MAR-1900-1950",
            },
        ],
    )
    monkeypatch.setattr(mod, "ALIAS", str(alias_unranged))
    assert mod.alias_claims(1920, "MAR") == 1


def test_period_gaps_missing_db_exits_cleanly(tmp_path, monkeypatch):
    mod = importlib.import_module("validate_period_gaps")
    monkeypatch.setattr(mod, "DB", str(tmp_path / "missing.csv"))
    assert mod.main() == 2


# ---------------------------------------------------------------------------
# 3. validate_period_overlaps.py
# ---------------------------------------------------------------------------


def _setup_overlaps_fixture(tmp_path: Path, monkeypatch, rows: list[dict]):
    mod = importlib.import_module("validate_period_overlaps")
    pol = _write_csv(tmp_path / "polities_database.csv", POLITY_FIELDS, rows)
    manifest = tmp_path / "polities_manifest.json"
    manifest.write_text(
        json.dumps({"territory_families": {"AAA": [{"family": "BBB"}]}}),
        encoding="utf-8",
    )
    monkeypatch.setattr(mod, "POLITIES", str(pol))
    monkeypatch.setattr(mod, "MANIFEST", str(manifest))
    monkeypatch.setattr(mod, "SUCCESSOR_MAP", str(tmp_path / "missing_smap.csv"))
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "BASELINE_CROSS_FAMILY", frozenset())
    return mod


def test_period_overlaps_catches_duplicate_polity_code(tmp_path, monkeypatch, capsys):
    rows = [
        _polity_row("AAA-1900-1950", 1900, 1950),
        _polity_row("AAA-1900-1950", 1900, 1950),
    ]
    mod = _setup_overlaps_fixture(tmp_path, monkeypatch, rows)
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "AAA-1900-1950" in out


def test_period_overlaps_rejects_inverted_and_malformed_spans(
    tmp_path, monkeypatch, capsys
):
    rows = [
        _polity_row("AAA-1950-1950", 1950, 1950),
        _polity_row("BBB-1960-1950", 1960, 1950),
        _polity_row("CCC-1900-1950", "bad", 1950),
    ]
    mod = _setup_overlaps_fixture(tmp_path, monkeypatch, rows)
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "AAA-1950-1950" in out
    assert "BBB-1960-1950" in out
    assert "CCC-1900-1950" in out


def test_period_overlaps_successor_map_non_periodized_hyphen_code(
    tmp_path, monkeypatch
):
    mod = importlib.import_module("validate_period_overlaps")
    smap = _write_csv(
        tmp_path / "iso3_successor_map.csv",
        ["modern_iso3", "year", "polity_code", "polity_iso3", "polity_name", "hop_depth"],
        [
            {
                "modern_iso3": "ZZZ",
                "year": "1900",
                "polity_code": "FOO-BAR",
                "polity_iso3": "FOO",
                "polity_name": "Foo Bar",
                "hop_depth": "1",
            },
            {
                "modern_iso3": "ZZZ",
                "year": "1900",
                "polity_code": "ITA-ABM-1861-2025",
                "polity_iso3": "ITA",
                "polity_name": "Abruzzo",
                "hop_depth": "1",
            },
        ],
    )
    monkeypatch.setattr(mod, "MANIFEST", str(tmp_path / "missing_manifest.json"))
    monkeypatch.setattr(mod, "SUCCESSOR_MAP", str(smap))
    pairs = mod.territory_family_pairs()
    assert ("FOO", "ZZZ") not in pairs
    assert ("ITA-ABM", "ZZZ") in pairs


def test_period_overlaps_missing_polities_exits_cleanly(tmp_path, monkeypatch):
    mod = importlib.import_module("validate_period_overlaps")
    monkeypatch.setattr(mod, "POLITIES", str(tmp_path / "missing.csv"))
    assert mod.main() == 2


def test_period_overlaps_adjacent_exclusive_periods_pass(tmp_path, monkeypatch):
    rows = [
        _polity_row("AAA-1900-1950", 1900, 1950),
        _polity_row("AAA-1950-2000", 1950, 2000),
    ]
    mod = _setup_overlaps_fixture(tmp_path, monkeypatch, rows)
    assert mod.main() == 0


# ---------------------------------------------------------------------------
# 4. validate_period_straddles.py
# ---------------------------------------------------------------------------


def _setup_straddles_fixture(
    tmp_path: Path,
    monkeypatch,
    polities_rows: list[dict],
    straddle_rows: list[dict],
    alias_rows: list[dict],
):
    mod = importlib.import_module("validate_period_straddles")
    pol = _write_csv(tmp_path / "polities_database.csv", POLITY_FIELDS, polities_rows)
    tbl = _write_csv(
        tmp_path / "period_straddles.csv", list(mod.EXPECTED_COLS), straddle_rows
    )
    ali = _write_csv(
        tmp_path / "applied_aliases.csv",
        [
            "source_label",
            "source",
            "year_start",
            "year_end",
            "common_name",
            "polity_code",
            "confidence",
            "basis",
            "observed_rows",
            "disposition",
            "indicator",
        ],
        alias_rows,
    )
    monkeypatch.setattr(mod, "POLITIES", str(pol))
    monkeypatch.setattr(mod, "TABLE", str(tbl))
    monkeypatch.setattr(mod, "ALIASES", str(ali))
    return mod


def test_period_straddles_missing_db_years_does_not_crash(
    tmp_path, monkeypatch, capsys
):
    pol_rows = [_polity_row("AAA-1900-1950", "", "")]
    str_rows = [
        {
            "polity_code": "AAA-1900-1950",
            "start_year": "",
            "end_year": "",
            "period": "1948-1952",
            "period_first": "1948",
            "period_last": "1952",
            "years_before_start": "0",
            "years_after_end": "3",
            "direction": "after",
            "years_covered": "2",
            "period_years": "5",
            "end_year_boundary_only": "no",
            "observed_rows": "5",
            "sources": "fao1952",
            "n_sources": "1",
        }
    ]
    mod = _setup_straddles_fixture(tmp_path, monkeypatch, pol_rows, str_rows, [])
    rc = mod.main()
    err = capsys.readouterr().err
    assert rc == 1
    assert "AAA-1900-1950" in err


def test_period_straddles_malformed_back_cast_year_not_unbounded(
    tmp_path, monkeypatch, capsys
):
    pol_rows = [_polity_row("AAA-1920-2000", 1920, 2000)]
    str_rows = [
        {
            "polity_code": "AAA-1920-2000",
            "start_year": "1920",
            "end_year": "2000",
            "period": "1910-1914",
            "period_first": "1910",
            "period_last": "1914",
            "years_before_start": "5",
            "years_after_end": "0",
            "direction": "before",
            "years_covered": "0",
            "period_years": "5",
            "end_year_boundary_only": "no",
            "observed_rows": "3",
            "sources": "fao1952",
            "n_sources": "1",
        }
    ]
    alias_rows = [
        {
            "source_label": "AAA",
            "source": "fao1952",
            "year_start": "bad",
            "year_end": "bad",
            "common_name": "AAA",
            "polity_code": "AAA-1920-2000",
            "confidence": "high",
            "basis": "test",
            "observed_rows": "3",
            "disposition": "back_cast",
            "indicator": "",
        }
    ]
    mod = _setup_straddles_fixture(tmp_path, monkeypatch, pol_rows, str_rows, alias_rows)
    rc = mod.main()
    err = capsys.readouterr().err
    assert rc == 1
    assert "back_cast" in err


def test_period_straddles_inverted_back_cast_range_does_not_back(
    tmp_path, monkeypatch, capsys
):
    pol_rows = [_polity_row("AAA-1950-2000", 1950, 2000)]
    str_rows = [
        {
            "polity_code": "AAA-1950-2000",
            "start_year": "1950",
            "end_year": "2000",
            "period": "1910-1930",
            "period_first": "1910",
            "period_last": "1930",
            "years_before_start": "21",
            "years_after_end": "0",
            "direction": "before",
            "years_covered": "0",
            "period_years": "21",
            "end_year_boundary_only": "no",
            "observed_rows": "3",
            "sources": "fao1952",
            "n_sources": "1",
        }
    ]
    alias_rows = [
        {
            "source_label": "AAA",
            "source": "fao1952",
            "year_start": "1925",
            "year_end": "1915",
            "common_name": "AAA",
            "polity_code": "AAA-1950-2000",
            "confidence": "high",
            "basis": "test",
            "observed_rows": "3",
            "disposition": "back_cast",
            "indicator": "",
        }
    ]
    mod = _setup_straddles_fixture(tmp_path, monkeypatch, pol_rows, str_rows, alias_rows)
    rc = mod.main()
    err = capsys.readouterr().err
    assert rc == 1
    assert "back_cast" in err


# ---------------------------------------------------------------------------
# 5. validate_year_semantics.py
# ---------------------------------------------------------------------------


def test_year_semantics_py_constant_ignores_comments_and_docstrings(
    tmp_path, monkeypatch
):
    mod = importlib.import_module("validate_year_semantics")
    py_file = tmp_path / "dummy.py"
    py_file.write_text(
        '"""Mentions END_YEAR_EXCLUSIVE in a docstring."""\n'
        "# END_YEAR_EXCLUSIVE is only in comments\n"
        "END_YEAR_EXCLUSIVE = True\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    probs = mod.check_declarations(
        DECLARERS=(("dummy.py", "py"),),
        CONSTANT="END_YEAR_EXCLUSIVE",
        EXPECTED=True,
    )
    assert any("never reads it" in p for p in probs)


def test_year_semantics_py_constant_ignores_valueless_annotation(tmp_path):
    mod = importlib.import_module("validate_year_semantics")
    py_file = tmp_path / "annot.py"
    py_file.write_text(
        "END_YEAR_EXCLUSIVE = True\n"
        "def f(x):\n"
        "    return x if END_YEAR_EXCLUSIVE else False\n"
        "END_YEAR_EXCLUSIVE: bool\n",
        encoding="utf-8",
    )
    val, uses = mod._py_constant(str(py_file), "END_YEAR_EXCLUSIVE")
    assert val is True
    assert uses >= 2


def test_year_semantics_r_constant_ignores_comments(tmp_path, monkeypatch):
    mod = importlib.import_module("validate_year_semantics")
    r_file = tmp_path / "dummy.R"
    r_file.write_text(
        "# END_YEAR_EXCLUSIVE is declared below but never used\n"
        "END_YEAR_EXCLUSIVE <- TRUE\n"
        "x <- 1L\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    probs = mod.check_declarations(
        DECLARERS=(("dummy.R", "r"),),
        CONSTANT="END_YEAR_EXCLUSIVE",
        EXPECTED=True,
    )
    assert any("never reads it" in p for p in probs)


def test_year_semantics_alias_behaviour_none_years_no_crash(monkeypatch):
    mod = importlib.import_module("validate_year_semantics")
    sys.path.insert(0, str(REPO_ROOT / "pipelines/polity-autoimprove"))
    matchlib = importlib.import_module("matchlib")

    class _StubMatcher:
        def __init__(self, *_args, **_kwargs):
            self.override_rules = [{"code": "AAA-1900-1950", "n": "aaa", "src": "", "y0": None, "y1": None}]
            self.code_row = {"AAA-1900-1950": ("AAA-1900-1950", "AAA", "national", None, None)}

    monkeypatch.setattr(matchlib, "Matcher", _StubMatcher)
    probs, obs = mod.check_alias_behaviour()
    assert probs == []
    assert obs == set()


# ---------------------------------------------------------------------------
# 6. validate_code_year_agreement.py
# ---------------------------------------------------------------------------


def test_code_year_agreement_catches_subnational_mismatch(tmp_path, monkeypatch, capsys):
    mod = importlib.import_module("validate_code_year_agreement")
    rows = [
        _polity_row("ITA-ABM-1861-2025", 1860, 2025, ptype="subnational"),
        _polity_row("MYS-15-1907-1946", 1907, 1945, ptype="subnational"),
    ]
    csv_path = _write_csv(tmp_path / "polities_database.csv", POLITY_FIELDS, rows)
    monkeypatch.setattr(mod, "CSV_PATH", str(csv_path))
    monkeypatch.setattr(mod, "BASELINE", {})
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "ITA-ABM-1861-2025" in out
    assert "MYS-15-1907-1946" in out


def test_code_year_agreement_subnational_matching_passes(tmp_path, monkeypatch):
    mod = importlib.import_module("validate_code_year_agreement")
    rows = [_polity_row("ITA-ABM-1861-2025", 1861, 2025, ptype="subnational")]
    csv_path = _write_csv(tmp_path / "polities_database.csv", POLITY_FIELDS, rows)
    monkeypatch.setattr(mod, "CSV_PATH", str(csv_path))
    monkeypatch.setattr(mod, "BASELINE", {})
    assert mod.main() == 0


# ---------------------------------------------------------------------------
# 7. validate_polity_containment.py
# ---------------------------------------------------------------------------


def _setup_containment_fixture(
    tmp_path: Path, monkeypatch, db_rows: list[dict], edge_rows: list[dict]
):
    mod = importlib.import_module("validate_polity_containment")
    db = _write_csv(tmp_path / "polities_database.csv", POLITY_FIELDS, db_rows)
    edges = _write_csv(
        tmp_path / "polity_containment.csv",
        ["member_code", "container_code", "start_year", "end_year", "basis"],
        edge_rows,
    )
    monkeypatch.setattr(mod, "DB", str(db))
    monkeypatch.setattr(mod, "EDGES", str(edges))
    monkeypatch.setattr(mod, "EXEMPT", {})
    return mod


def test_polity_containment_rejects_dead_member_and_container(
    tmp_path, monkeypatch, capsys
):
    db_rows = [
        _polity_row("AAA-1900-2000", 1900, 2000, status="retired"),
        _polity_row("AAA-01-1900-2000", 1900, 2000, ptype="subnational"),
    ]
    edge_rows = [
        {
            "member_code": "AAA-01-1900-2000",
            "container_code": "AAA-1900-2000",
            "start_year": "1900",
            "end_year": "2000",
            "basis": "test",
        }
    ]
    mod = _setup_containment_fixture(tmp_path, monkeypatch, db_rows, edge_rows)
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "retired" in out


def test_polity_containment_excludes_dead_subnational_from_coverage(
    tmp_path, monkeypatch
):
    db_rows = [
        _polity_row("AAA-1900-2000", 1900, 2000),
        _polity_row("AAA-01-1900-2000", 1900, 2000, ptype="subnational"),
        _polity_row("AAA-02-1900-2000", 1900, 2000, ptype="subnational", status="superseded"),
    ]
    edge_rows = [
        {
            "member_code": "AAA-01-1900-2000",
            "container_code": "AAA-1900-2000",
            "start_year": "1900",
            "end_year": "2000",
            "basis": "test",
        }
    ]
    mod = _setup_containment_fixture(tmp_path, monkeypatch, db_rows, edge_rows)
    assert mod.main() == 0


def test_polity_containment_rejects_empty_and_inverted_edge_intervals(
    tmp_path, monkeypatch, capsys
):
    db_rows = [
        _polity_row("AAA-1900-2000", 1900, 2000),
        _polity_row("AAA-01-1900-2000", 1900, 2000, ptype="subnational"),
        _polity_row("AAA-02-1900-2000", 1900, 2000, ptype="subnational"),
    ]
    edge_rows = [
        {
            "member_code": "AAA-01-1900-2000",
            "container_code": "AAA-1900-2000",
            "start_year": "1950",
            "end_year": "1950",
            "basis": "zero-width",
        },
        {
            "member_code": "AAA-02-1900-2000",
            "container_code": "AAA-1900-2000",
            "start_year": "1960",
            "end_year": "1950",
            "basis": "inverted",
        },
    ]
    mod = _setup_containment_fixture(tmp_path, monkeypatch, db_rows, edge_rows)
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "AAA-01-1900-2000" in out
    assert "AAA-02-1900-2000" in out


def test_polity_containment_none_span_does_not_crash(tmp_path, monkeypatch, capsys):
    db_rows = [
        _polity_row("AAA-1900-2000", 1900, 2000),
        _polity_row("AAA-01-1900-2000", "bad", 2000, ptype="subnational"),
    ]
    edge_rows = [
        {
            "member_code": "AAA-01-1900-2000",
            "container_code": "AAA-1900-2000",
            "start_year": "1900",
            "end_year": "2000",
            "basis": "test",
        }
    ]
    mod = _setup_containment_fixture(tmp_path, monkeypatch, db_rows, edge_rows)
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "AAA-01-1900-2000" in out


def test_polity_containment_detects_three_node_cycle_overlapping_years(
    tmp_path, monkeypatch, capsys
):
    db_rows = [
        _polity_row("AAA-1900-2000", 1900, 2000),
        _polity_row("BBB-1900-2000", 1900, 2000),
        _polity_row("CCC-1900-2000", 1900, 2000),
    ]
    edge_rows = [
        {"member_code": "AAA-1900-2000", "container_code": "BBB-1900-2000", "start_year": "1900", "end_year": "1950", "basis": "a->b"},
        {"member_code": "BBB-1900-2000", "container_code": "CCC-1900-2000", "start_year": "1920", "end_year": "1960", "basis": "b->c"},
        {"member_code": "CCC-1900-2000", "container_code": "AAA-1900-2000", "start_year": "1930", "end_year": "1970", "basis": "c->a"},
    ]
    mod = _setup_containment_fixture(tmp_path, monkeypatch, db_rows, edge_rows)
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "D:" in out


def test_polity_containment_allows_disjoint_exclusive_reversal(tmp_path, monkeypatch):
    # [1900, 1920) and [1920, 1940) are disjoint because end_year is exclusive.
    db_rows = [
        _polity_row("AAA-1900-2000", 1900, 2000),
        _polity_row("BBB-1900-2000", 1900, 2000),
    ]
    edge_rows = [
        {"member_code": "AAA-1900-2000", "container_code": "BBB-1900-2000", "start_year": "1900", "end_year": "1920", "basis": "early"},
        {"member_code": "BBB-1900-2000", "container_code": "AAA-1900-2000", "start_year": "1920", "end_year": "1940", "basis": "late"},
    ]
    mod = _setup_containment_fixture(tmp_path, monkeypatch, db_rows, edge_rows)
    assert mod.main() == 0


def test_polity_containment_missing_db_exits_cleanly(tmp_path, monkeypatch):
    mod = importlib.import_module("validate_polity_containment")
    edges = _write_csv(
        tmp_path / "polity_containment.csv",
        ["member_code", "container_code", "start_year", "end_year", "basis"],
        [{"member_code": "A", "container_code": "B", "start_year": "1900", "end_year": "1950", "basis": "x"}],
    )
    monkeypatch.setattr(mod, "EDGES", str(edges))
    monkeypatch.setattr(mod, "DB", str(tmp_path / "missing_db.csv"))
    assert mod.main() == 1


# ---------------------------------------------------------------------------
# 8. validate_composition_sums.py
# ---------------------------------------------------------------------------


def _setup_composition_fixture(
    tmp_path: Path,
    monkeypatch,
    db_rows: list[dict],
    gpkg_records: list[dict],
    comp_rows: list[dict],
    overlap_rows: list[dict] | None = None,
    alias_rows: list[dict] | None = None,
):
    mod = importlib.import_module("validate_composition_sums")
    ev = tmp_path / "wiki" / "polities" / "ev.md"
    ev.parent.mkdir(parents=True, exist_ok=True)
    ev.write_text("# ev\n", encoding="utf-8")
    pol_csv = _write_csv(tmp_path / "polities_database.csv", POLITY_FIELDS, db_rows)
    pol_gpkg = _write_gpkg(tmp_path / "polities_database.gpkg", gpkg_records)
    alias_csv = _write_csv(
        tmp_path / "label_alias_map.csv",
        ["source_label", "source", "year_start", "year_end", "polity_code"],
        alias_rows or [],
    )
    reg_csv = _write_csv(
        tmp_path / "polity_composition.csv",
        ["whole_code", "part_code", "relation", "overlap_sources", "disposition", "evidence"],
        comp_rows,
    )
    ov_csv = tmp_path / "composition_overlaps.csv"
    if overlap_rows is not None:
        _write_csv(
            ov_csv,
            ["whole_code", "part_code", "source", "year_first", "year_last", "whole_labels", "part_labels", "shared_cells"],
            overlap_rows,
        )
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "POLITIES_CSV", str(pol_csv))
    monkeypatch.setattr(mod, "POLITIES_GPKG", str(pol_gpkg))
    monkeypatch.setattr(mod, "ALIAS_MAP", str(alias_csv))
    monkeypatch.setattr(mod, "REGISTRY", str(reg_csv))
    monkeypatch.setattr(mod, "OVERLAP_TABLE", str(ov_csv))
    monkeypatch.setattr(mod, "SUM_BASELINE", frozenset())
    monkeypatch.setattr(mod, "CONTAINMENT_BASELINE", frozenset())
    monkeypatch.setattr(sys, "argv", ["validate_composition_sums.py"])
    return mod


def test_composition_sums_missing_polity_years_does_not_crash(
    tmp_path, monkeypatch, capsys
):
    db_rows = [
        _polity_row("WHL-1900-1950", "", 1950),
        _polity_row("PRT-1900-1950", 1900, 1950),
    ]
    gpkg = [
        {"polity_code": "WHL-1900-1950", "geometry": _square(0, 0, 2.0)},
        {"polity_code": "PRT-1900-1950", "geometry": _square(0, 0, 2.0)},
    ]
    comp = [
        {
            "whole_code": "WHL-1900-1950",
            "part_code": "PRT-1900-1950",
            "relation": "partition",
            "overlap_sources": "",
            "disposition": "none",
            "evidence": "wiki/polities/ev.md",
        }
    ]
    mod = _setup_composition_fixture(tmp_path, monkeypatch, db_rows, gpkg, comp)
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "WHL-1900-1950" in out


def test_composition_sums_zero_area_whole_no_zero_division(
    tmp_path, monkeypatch, capsys
):
    shapely_geom = pytest.importorskip("shapely.geometry")
    db_rows = [
        _polity_row("WHL-1900-1950", 1900, 1950),
        _polity_row("PRT-1900-1950", 1900, 1950),
    ]
    gpkg = [
        {"polity_code": "WHL-1900-1950", "geometry": shapely_geom.LineString([(0, 0), (1, 1)])},
        {"polity_code": "PRT-1900-1950", "geometry": _square(0, 0, 1.0)},
    ]
    comp = [
        {
            "whole_code": "WHL-1900-1950",
            "part_code": "PRT-1900-1950",
            "relation": "partition",
            "overlap_sources": "",
            "disposition": "none",
            "evidence": "wiki/polities/ev.md",
        }
    ]
    mod = _setup_composition_fixture(tmp_path, monkeypatch, db_rows, gpkg, comp)
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "WHL-1900-1950" in out


def test_composition_sums_rejects_self_and_duplicate_pairs(
    tmp_path, monkeypatch, capsys
):
    db_rows = [
        _polity_row("WHL-1900-1950", 1900, 1950),
        _polity_row("PRT-1900-1950", 1900, 1950),
    ]
    gpkg = [
        {"polity_code": "WHL-1900-1950", "geometry": _square(0, 0, 2.0)},
        {"polity_code": "PRT-1900-1950", "geometry": _square(0, 0, 1.0)},
    ]
    comp = [
        {
            "whole_code": "WHL-1900-1950",
            "part_code": "WHL-1900-1950",
            "relation": "nested",
            "overlap_sources": "",
            "disposition": "none",
            "evidence": "wiki/polities/ev.md",
        },
        {
            "whole_code": "WHL-1900-1950",
            "part_code": "PRT-1900-1950",
            "relation": "nested",
            "overlap_sources": "",
            "disposition": "none",
            "evidence": "wiki/polities/ev.md",
        },
        {
            "whole_code": "WHL-1900-1950",
            "part_code": "PRT-1900-1950",
            "relation": "nested",
            "overlap_sources": "",
            "disposition": "none",
            "evidence": "wiki/polities/ev.md",
        },
    ]
    mod = _setup_composition_fixture(tmp_path, monkeypatch, db_rows, gpkg, comp)
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "WHL-1900-1950 <- WHL-1900-1950" in out
    assert "duplicate" in out.lower()


def test_composition_sums_zero_area_part_flagged_in_check_b(
    tmp_path, monkeypatch, capsys
):
    shapely_geom = pytest.importorskip("shapely.geometry")
    db_rows = [
        _polity_row("WHL-1900-1950", 1900, 1950),
        _polity_row("PRT-1900-1950", 1900, 1950),
    ]
    gpkg = [
        {"polity_code": "WHL-1900-1950", "geometry": _square(0, 0, 2.0)},
        {"polity_code": "PRT-1900-1950", "geometry": shapely_geom.LineString([(0, 0), (1, 1)])},
    ]
    comp = [
        {
            "whole_code": "WHL-1900-1950",
            "part_code": "PRT-1900-1950",
            "relation": "nested",
            "overlap_sources": "",
            "disposition": "none",
            "evidence": "wiki/polities/ev.md",
        }
    ]
    mod = _setup_composition_fixture(tmp_path, monkeypatch, db_rows, gpkg, comp)
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "PRT-1900-1950" in out


def test_composition_sums_malformed_shared_cells_does_not_crash(
    tmp_path, monkeypatch, capsys
):
    db_rows = [
        _polity_row("WHL-1900-1950", 1900, 1950),
        _polity_row("PRT-1900-1950", 1900, 1950),
    ]
    gpkg = [
        {"polity_code": "WHL-1900-1950", "geometry": _square(0, 0, 2.0)},
        {"polity_code": "PRT-1900-1950", "geometry": _square(0, 0, 1.0)},
    ]
    comp = [
        {
            "whole_code": "WHL-1900-1950",
            "part_code": "PRT-1900-1950",
            "relation": "nested",
            "overlap_sources": "iia",
            "disposition": "separate_series",
            "evidence": "wiki/polities/ev.md",
        }
    ]
    overlaps = [
        {
            "whole_code": "WHL-1900-1950",
            "part_code": "PRT-1900-1950",
            "source": "iia",
            "year_first": "1910",
            "year_last": "1920",
            "whole_labels": "WHL",
            "part_labels": "PRT",
            "shared_cells": "not_an_int",
        }
    ]
    mod = _setup_composition_fixture(
        tmp_path, monkeypatch, db_rows, gpkg, comp, overlap_rows=overlaps
    )
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "shared_cells" in out


def test_composition_sums_check_c_resolves_blank_alias_bounds(
    tmp_path, monkeypatch, capsys
):
    db_rows = [
        _polity_row("COD-1910-1960", 1910, 1960),
        _polity_row("COD-LEO-1933-1962", 1933, 1962),
        _polity_row("FID-1887-1954", 1887, 1954),
        _polity_row("VNM-1887-1954", 1887, 1954),
    ]
    gpkg = [
        {"polity_code": "COD-1910-1960", "geometry": _square(0, 0, 2.0)},
        {"polity_code": "COD-LEO-1933-1962", "geometry": _square(0, 0, 1.0)},
        {"polity_code": "FID-1887-1954", "geometry": _square(5, 5, 2.0)},
        {"polity_code": "VNM-1887-1954", "geometry": _square(5, 5, 1.0)},
    ]
    comp = [
        {
            "whole_code": "COD-1910-1960",
            "part_code": "COD-LEO-1933-1962",
            "relation": "nested",
            "overlap_sources": "",
            "disposition": "none",
            "evidence": "wiki/polities/ev.md",
        },
        {
            "whole_code": "FID-1887-1954",
            "part_code": "VNM-1887-1954",
            "relation": "nested",
            "overlap_sources": "",
            "disposition": "none",
            "evidence": "wiki/polities/ev.md",
        },
    ]
    aliases = [
        # Fully blank bounds on whole -> [1910, 1959]
        {
            "source_label": "Belgian Congo",
            "source": "",
            "year_start": "",
            "year_end": "",
            "polity_code": "COD-1910-1960",
        },
        {
            "source_label": "belgian congo: leopoldville",
            "source": "whep-normalize",
            "year_start": "1933",
            "year_end": "1959",
            "polity_code": "COD-LEO-1933-1962",
        },
        # Part alias starting at exclusive end_year=1960 must NOT overlap [1910, 1959]
        {
            "source_label": "leopoldville post-1960",
            "source": "iia",
            "year_start": "1960",
            "year_end": "1961",
            "polity_code": "COD-LEO-1933-1962",
        },
        # Half-open alias (blank year_end) on whole -> [1887, 1953]
        {
            "source_label": "indochina",
            "source": "",
            "year_start": "1887",
            "year_end": "",
            "polity_code": "FID-1887-1954",
        },
        # Fully blank bounds on part with named source -> [1887, 1953]
        {
            "source_label": "viet nam",
            "source": "iia",
            "year_start": "",
            "year_end": "",
            "polity_code": "VNM-1887-1954",
        },
        # Non-blank malformed year_start must NOT silently inherit polity start_year
        {
            "source_label": "corrupt label",
            "source": "mitchell",
            "year_start": "not_a_year",
            "year_end": "",
            "polity_code": "VNM-1887-1954",
        },
    ]
    mod = _setup_composition_fixture(
        tmp_path, monkeypatch, db_rows, gpkg, comp, alias_rows=aliases
    )
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "COD-1910-1960 <- COD-LEO-1933-1962: whep-normalize" in out
    assert "COD-1910-1960 <- COD-LEO-1933-1962: iia" not in out
    assert "FID-1887-1954 <- VNM-1887-1954: iia" in out
    assert "FID-1887-1954 <- VNM-1887-1954: mitchell" not in out


# ---------------------------------------------------------------------------
# 9. validate_family_areas.py
# ---------------------------------------------------------------------------


def test_family_areas_missing_csv_exits_cleanly(tmp_path, monkeypatch):
    mod = importlib.import_module("validate_family_areas")
    gpkg = _write_gpkg(
        tmp_path / "polities_database.gpkg",
        [{"polity_code": "AAA-1800-1900", "geometry": _square(0, 0, 1.0)}],
    )
    monkeypatch.setattr(mod, "POLITIES_GPKG", str(gpkg))
    monkeypatch.setattr(mod, "POLITIES_CSV", str(tmp_path / "missing.csv"))
    monkeypatch.setattr(mod, "BASELINE", frozenset())
    monkeypatch.setattr(sys, "argv", ["validate_family_areas.py"])
    assert mod.main() == 2


def test_family_areas_zero_area_family_and_invalid_ratio_rejected(
    tmp_path, monkeypatch, capsys
):
    shapely_geom = pytest.importorskip("shapely.geometry")
    mod = importlib.import_module("validate_family_areas")
    csv_path = _write_csv(
        tmp_path / "polities_database.csv",
        POLITY_FIELDS,
        [
            _polity_row("AAA-1800-1900", 1800, 1900),
            _polity_row("AAA-1900-2000", 1900, 2000),
        ],
    )
    gpkg = _write_gpkg(
        tmp_path / "polities_database.gpkg",
        [
            {"polity_code": "AAA-1800-1900", "geometry": shapely_geom.LineString([(0, 0), (1, 1)])},
            {"polity_code": "AAA-1900-2000", "geometry": shapely_geom.LineString([(0, 0), (2, 2)])},
        ],
    )
    monkeypatch.setattr(mod, "POLITIES_CSV", str(csv_path))
    monkeypatch.setattr(mod, "POLITIES_GPKG", str(gpkg))
    monkeypatch.setattr(mod, "BASELINE", frozenset())
    monkeypatch.setattr(sys, "argv", ["validate_family_areas.py"])
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "AAA" in out

    monkeypatch.setattr(sys, "argv", ["validate_family_areas.py", "--ratio", "0"])
    assert mod.main() == 2


# ---------------------------------------------------------------------------
# 10. validate_source_change_steps.py
# ---------------------------------------------------------------------------


def test_source_change_steps_missing_csv_exits_cleanly(tmp_path, monkeypatch):
    mod = importlib.import_module("validate_source_change_steps")
    gpkg = _write_gpkg(
        tmp_path / "polities_database.gpkg",
        [{"polity_code": "AAA-1800-1900", "geometry": _square(0, 0, 1.0)}],
    )
    monkeypatch.setattr(mod, "POLITIES_GPKG", str(gpkg))
    monkeypatch.setattr(mod, "POLITIES_CSV", str(tmp_path / "missing.csv"))
    monkeypatch.setattr(mod, "FAOSTAT_MAP", str(tmp_path / "missing_fao.csv"))
    monkeypatch.setattr(mod, "BASELINE", {})
    monkeypatch.setattr(sys, "argv", ["validate_source_change_steps.py"])
    assert mod.main() == 2


def test_source_change_steps_deduplicates_shared_faostat_area_count(
    tmp_path, monkeypatch, capsys
):
    mod = importlib.import_module("validate_source_change_steps")
    csv_path = _write_csv(
        tmp_path / "polities_database.csv",
        POLITY_FIELDS,
        [
            _polity_row("AAA-1800-1900", 1800, 1900, polygon_source="cliopatria"),
            _polity_row("AAA-1900-2000", 1900, 2000, polygon_source="cshapes-2.0"),
        ],
    )
    gpkg = _write_gpkg(
        tmp_path / "polities_database.gpkg",
        [
            {"polity_code": "AAA-1800-1900", "geometry": _square(0, 0, 1.0)},
            {"polity_code": "AAA-1900-2000", "geometry": _square(0, 0, 2.0)},
        ],
    )
    fao = _write_csv(
        tmp_path / "faostat_area_polity_map.csv",
        ["area_code", "polity_code"],
        [
            {"area_code": "42", "polity_code": "AAA-1800-1900"},
            {"area_code": "42", "polity_code": "AAA-1900-2000"},
        ],
    )
    monkeypatch.setattr(mod, "POLITIES_CSV", str(csv_path))
    monkeypatch.setattr(mod, "POLITIES_GPKG", str(gpkg))
    monkeypatch.setattr(mod, "FAOSTAT_MAP", str(fao))
    monkeypatch.setattr(mod, "BASELINE", {})
    monkeypatch.setattr(sys, "argv", ["validate_source_change_steps.py"])
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "via 1 area code(s)" in out
    assert "via 2 area code(s)" not in out


def test_source_change_steps_orders_by_column_years(tmp_path, monkeypatch, capsys):
    mod = importlib.import_module("validate_source_change_steps")
    # Column order is AAA-1920-1940 (cols 1800-1900, cliopatria, 1x) ->
    # AAA-1800-1900 (cols 1900-2000, cshapes, 4x). Code order reverses them.
    csv_path = _write_csv(
        tmp_path / "polities_database.csv",
        POLITY_FIELDS,
        [
            _polity_row("AAA-1920-1940", 1800, 1900, polygon_source="cliopatria"),
            _polity_row("AAA-1800-1900", 1900, 2000, polygon_source="cshapes-2.0"),
        ],
    )
    gpkg = _write_gpkg(
        tmp_path / "polities_database.gpkg",
        [
            {"polity_code": "AAA-1920-1940", "geometry": _square(0, 0, 1.0)},
            {"polity_code": "AAA-1800-1900", "geometry": _square(0, 0, 2.0)},
        ],
    )
    monkeypatch.setattr(mod, "POLITIES_CSV", str(csv_path))
    monkeypatch.setattr(mod, "POLITIES_GPKG", str(gpkg))
    monkeypatch.setattr(mod, "FAOSTAT_MAP", str(tmp_path / "missing_fao.csv"))
    monkeypatch.setattr(mod, "BASELINE", {})
    monkeypatch.setattr(sys, "argv", ["validate_source_change_steps.py"])
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "AAA-1920-1940 -> AAA-1800-1900" in out


# ---------------------------------------------------------------------------
# 11. validate_stated_areas.py
# ---------------------------------------------------------------------------


def _setup_stated_areas_fixture(
    tmp_path: Path,
    monkeypatch,
    db_rows: list[dict],
    gpkg_records: list[dict],
    stated_rows: list[dict],
    lexicon_rows: list[dict],
    baseline: dict | None = None,
):
    mod = importlib.import_module("validate_stated_areas")
    pol_csv = _write_csv(tmp_path / "polities_database.csv", POLITY_FIELDS, db_rows)
    pol_gpkg = _write_gpkg(tmp_path / "polities_database.gpkg", gpkg_records)
    stated_csv = _write_csv(
        tmp_path / "source_stated_areas.csv",
        ["source", "edition", "label", "data_year", "stated_area_km2"],
        stated_rows,
    )
    lex_csv = _write_csv(
        tmp_path / "source_label_lexicon.csv",
        ["normalised_form", "english_label", "year_start", "year_end"],
        lexicon_rows,
    )
    corr_csv = _write_csv(
        tmp_path / "source_label_item_corrections.csv",
        [
            "source",
            "source_label",
            "item",
            "year_start",
            "year_end",
            "unit",
            "indicator",
            "correct_label",
            "polity_code",
            "observed_rows",
            "issue",
            "evidence",
        ],
        [],
    )
    aliases_dir = tmp_path / "pipelines" / "polity-autoimprove" / "state"
    _write_csv(
        aliases_dir / "applied_aliases.csv",
        [
            "source_label",
            "source",
            "year_start",
            "year_end",
            "common_name",
            "polity_code",
            "confidence",
            "basis",
            "observed_rows",
            "disposition",
            "indicator",
        ],
        [],
    )
    # Mirror matchlib path by keeping pipelines/polity-autoimprove on sys.path
    if str(REPO_ROOT / "pipelines/polity-autoimprove") not in sys.path:
        sys.path.insert(0, str(REPO_ROOT / "pipelines/polity-autoimprove"))
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "CSV_PATH", str(pol_csv))
    monkeypatch.setattr(mod, "GPKG_PATH", str(pol_gpkg))
    monkeypatch.setattr(mod, "STATED_PATH", str(stated_csv))
    monkeypatch.setattr(mod, "LEXICON_PATH", str(lex_csv))
    monkeypatch.setattr(mod, "LABEL_ITEM_PATH", str(corr_csv))
    monkeypatch.setattr(mod, "BASELINE", baseline or {})
    monkeypatch.setattr(mod, "SOURCE_NOTES", {})
    monkeypatch.setattr(mod, "BASELINE_COLLIDING_LEXICON_FORMS", 0)
    monkeypatch.setattr(mod, "BASELINE_LABEL_SPREAD", 0)
    monkeypatch.setattr(mod, "BASELINE_INERT_LEXICON", 0)
    return mod


def test_stated_areas_nan_does_not_silence_divergence(tmp_path, monkeypatch, capsys):
    # A 1x1 deg square near equator is ~12,300 km2; stated=1,000 km2 is >12x off.
    # Adding a second row with stated_area_km2="NaN" must NOT mask the divergence.
    db_rows = [_polity_row("AAA-1900-2000", 1900, 2000, name="Alphaia", iso3="AAA")]
    gpkg = [{"polity_code": "AAA-1900-2000", "geometry": _square(0, 0, 1.0)}]
    stated = [
        {"source": "iia", "edition": "1925", "label": "Alphaia", "data_year": "1920", "stated_area_km2": "1000"},
        {"source": "iia", "edition": "1929", "label": "Alphaia", "data_year": "1925", "stated_area_km2": "NaN"},
    ]
    mod = _setup_stated_areas_fixture(tmp_path, monkeypatch, db_rows, gpkg, stated, [])
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "AAA-1900-2000" in out


def test_stated_areas_lexicon_half_bounded_and_inverted_rejected(
    tmp_path, monkeypatch, capsys
):
    db_rows = [_polity_row("AAA-1900-2000", 1900, 2000, name="Alphaia", iso3="AAA")]
    gpkg = [{"polity_code": "AAA-1900-2000", "geometry": _square(0, 0, 1.0)}]
    lex = [
        {"normalised_form": "alphaia", "english_label": "Alphaia", "year_start": "1920", "year_end": ""},
        {"normalised_form": "betaia", "english_label": "Alphaia", "year_start": "1940", "year_end": "1920"},
    ]
    mod = _setup_stated_areas_fixture(tmp_path, monkeypatch, db_rows, gpkg, [], lex)
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "alphaia" in out
    assert "betaia" in out


def test_stated_areas_lexicon_non_integer_year_does_not_crash(
    tmp_path, monkeypatch, capsys
):
    db_rows = [_polity_row("AAA-1900-2000", 1900, 2000, name="Alphaia", iso3="AAA")]
    gpkg = [{"polity_code": "AAA-1900-2000", "geometry": _square(0, 0, 1.0)}]
    lex = [
        {"normalised_form": "alphaia", "english_label": "Alphaia", "year_start": "bad", "year_end": "1930"},
    ]
    mod = _setup_stated_areas_fixture(tmp_path, monkeypatch, db_rows, gpkg, [], lex)
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "alphaia" in out


def test_stated_areas_stale_baseline_missing_from_gpkg_flagged(
    tmp_path, monkeypatch, capsys
):
    db_rows = [_polity_row("AAA-1900-2000", 1900, 2000, name="Alphaia", iso3="AAA")]
    gpkg = [{"polity_code": "AAA-1900-2000", "geometry": _square(0, 0, 1.0)}]
    mod = _setup_stated_areas_fixture(
        tmp_path,
        monkeypatch,
        db_rows,
        gpkg,
        [],
        [],
        baseline={("ZZZ-1800-2025", "iia"): "stale entry for deleted polity"},
    )
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "ZZZ-1800-2025" in out


# ---------------------------------------------------------------------------
# 12. validate_area_convention.py
# ---------------------------------------------------------------------------


def test_area_convention_missing_gpkg_exits_cleanly(tmp_path, monkeypatch, capsys):
    mod = importlib.import_module("validate_area_convention")
    monkeypatch.setattr(mod, "GPKG", str(tmp_path / "missing.gpkg"))
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "FAIL" in out


def test_area_convention_vacuous_arm_b_fewer_than_two_bands_fails(
    tmp_path, monkeypatch, capsys
):
    pyproj = pytest.importorskip("pyproj")
    mod = importlib.import_module("validate_area_convention")
    geod = pyproj.Geod(ellps="WGS84")
    # Put all 6 polygons in one latitude band (35-36 deg) where projected/s2 is inside
    # MEDIAN_LO..MEDIAN_HI, so Arm A and Arm C pass while Arm B has only 1 band.
    records = []
    for i in range(6):
        poly = _square(float(i * 2), 35.0, 1.0)
        area_km2 = mod._wgs84_geodesic_km2(poly, geod)
        records.append(
            {
                "polity_code": f"P{i}-1900-2000",
                "polygon_area_km2": area_km2,
                "geometry": poly,
            }
        )
    gpkg = _write_gpkg(tmp_path / "polities_database.gpkg", records)
    monkeypatch.setattr(mod, "GPKG", str(gpkg))
    monkeypatch.setattr(mod, "MEDIAN_LO", 0.990)
    monkeypatch.setattr(mod, "MEDIAN_HI", 1.010)
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "band" in out.lower()


def test_area_convention_ignores_inf_published_area(tmp_path, monkeypatch, capsys):
    mod = importlib.import_module("validate_area_convention")
    records = []
    # Two latitude bands with >= 5 polygons each, all with infinite published area.
    for lat in (5.0, 65.0):
        for i in range(5):
            records.append(
                {
                    "polity_code": f"P{int(lat)}{i}-1900-2000",
                    "polygon_area_km2": math.inf,
                    "geometry": _square(float(i * 2), lat, 1.0),
                }
            )
    gpkg = _write_gpkg(tmp_path / "polities_database.gpkg", records)
    monkeypatch.setattr(mod, "GPKG", str(gpkg))
    monkeypatch.setattr(mod, "MEDIAN_LO", 0.990)
    monkeypatch.setattr(mod, "MEDIAN_HI", 1.010)
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "no polity publishes polygon_area_km2" in out


# ---------------------------------------------------------------------------
# 13. validate_area_revision_boundaries.py
# ---------------------------------------------------------------------------


def _setup_arb_fixture(
    tmp_path: Path,
    monkeypatch,
    rows: list[dict],
    polities_rows: list[dict] | None = None,
    min_agreeing: int = 1,
    baseline_both: int = 0,
):
    mod = importlib.import_module("validate_area_revision_boundaries")
    tbl = _write_csv(tmp_path / "area_revision_boundaries.csv", mod.FIELDS, rows)
    basis = _write_csv(
        tmp_path / "source_stated_area_basis.csv",
        ["polity_code", "source", "note"],
        [],
    )
    if polities_rows is None:
        polities_rows = [
            _polity_row(r["polity_code"], r["polity_start"], r["polity_end"])
            for r in rows
        ]
    pol = _write_csv(tmp_path / "polities_database.csv", POLITY_FIELDS, polities_rows)
    monkeypatch.setattr(mod, "TABLE", str(tbl))
    monkeypatch.setattr(mod, "BASIS", str(basis))
    monkeypatch.setattr(mod, "POLITIES", str(pol))
    monkeypatch.setattr(mod, "MIN_AGREEING", min_agreeing)
    monkeypatch.setattr(mod, "BASELINE_SELF_REFUTING_POLITIES", baseline_both)
    return mod


def test_area_revision_exclusive_end_year_boundary_786(tmp_path, monkeypatch):
    # polity_end=1920 is EXCLUSIVE -> year_after=1920 lies OUTSIDE [1900, 1920),
    # so verdict MUST be "our_boundary_falls_between", NOT "one_polity_spans_the_revision".
    row = {
        "label": "Alpha",
        "footnote": "",
        "source": "iia",
        "step_pct": "100.0",
        "year_before": "1910",
        "year_after": "1920",
        "area_before": "100",
        "area_after": "200",
        "polity_code": "AAA-1900-1920",
        "polity_start": "1900",
        "polity_end": "1920",
        "verdict": "our_boundary_falls_between",
    }
    mod = _setup_arb_fixture(tmp_path, monkeypatch, [row], min_agreeing=1)
    assert mod.main() == 0

    wrong = dict(row, verdict="one_polity_spans_the_revision")
    mod = _setup_arb_fixture(tmp_path, monkeypatch, [wrong], min_agreeing=0)
    assert mod.main() == 1


def test_area_revision_nan_step_pct_not_silent_pass(tmp_path, monkeypatch, capsys):
    rows = [
        {
            "label": "Alpha",
            "footnote": "",
            "source": "iia",
            "step_pct": "NaN",
            "year_before": "1910",
            "year_after": "1925",
            "area_before": "100",
            "area_after": "105",
            "polity_code": "AAA-1900-1920",
            "polity_start": "1900",
            "polity_end": "1920",
            "verdict": "our_boundary_falls_between",
        }
    ]
    mod = _setup_arb_fixture(tmp_path, monkeypatch, rows, min_agreeing=1)
    rc = mod.main()
    err = capsys.readouterr().err
    assert rc == 1
    assert "FAIL" in err


def test_area_revision_unparseable_step_pct_no_crash(tmp_path, monkeypatch, capsys):
    rows = [
        {
            "label": "Alpha",
            "footnote": "",
            "source": "iia",
            "step_pct": "bad",
            "year_before": "1910",
            "year_after": "1925",
            "area_before": "100",
            "area_after": "200",
            "polity_code": "AAA-1900-1920",
            "polity_start": "1900",
            "polity_end": "1920",
            "verdict": "our_boundary_falls_between",
        }
    ]
    mod = _setup_arb_fixture(tmp_path, monkeypatch, rows, min_agreeing=0)
    rc = mod.main()
    err = capsys.readouterr().err
    assert rc == 1
    assert "unparseable" in err


def test_area_revision_inverted_polity_span_rejected(tmp_path, monkeypatch, capsys):
    rows = [
        {
            "label": "Alpha",
            "footnote": "",
            "source": "iia",
            "step_pct": "100.0",
            "year_before": "1910",
            "year_after": "1925",
            "area_before": "100",
            "area_after": "200",
            "polity_code": "AAA-1950-1940",
            "polity_start": "1950",
            "polity_end": "1940",
            "verdict": "our_boundary_falls_between",
        }
    ]
    mod = _setup_arb_fixture(tmp_path, monkeypatch, rows, min_agreeing=1)
    rc = mod.main()
    err = capsys.readouterr().err
    assert rc == 1
    assert "AAA-1950-1940" in err


def test_area_revision_dead_or_mismatched_polity_rejected(
    tmp_path, monkeypatch, capsys
):
    rows = [
        {
            "label": "Alpha",
            "footnote": "",
            "source": "iia",
            "step_pct": "100.0",
            "year_before": "1910",
            "year_after": "1925",
            "area_before": "100",
            "area_after": "200",
            "polity_code": "AAA-1900-1920",
            "polity_start": "1900",
            "polity_end": "1920",
            "verdict": "our_boundary_falls_between",
        }
    ]
    polities_rows = [_polity_row("AAA-1900-1920", 1900, 1920, status="retired")]
    mod = _setup_arb_fixture(
        tmp_path, monkeypatch, rows, polities_rows=polities_rows, min_agreeing=1
    )
    rc = mod.main()
    err = capsys.readouterr().err
    assert rc == 1
    assert "retired" in err


# ---------------------------------------------------------------------------
# 14. validate_schema_contract.py
# ---------------------------------------------------------------------------


def _setup_schema_fixture(tmp_path: Path, monkeypatch, *, with_gpkg: bool = True, gpkg_cols: list[str] | None = None):
    mod = importlib.import_module("validate_schema_contract")
    for rel, cols in mod.CSV_CONTRACT.items():
        _write_csv(tmp_path / rel, cols, [])
    manifest_data = {k: {} for k in mod.MANIFEST_KEYS}
    manifest_data["polities_schema"] = {
        "version": mod.POLITIES_SCHEMA_VERSION,
        "csv_columns": mod.CSV_CONTRACT["data/final/polities_database.csv"],
        "gpkg_extra_fields": mod.GPKG_EXTRA_FIELDS,
    }
    mpath = tmp_path / "data/final/polities_manifest.json"
    mpath.parent.mkdir(parents=True, exist_ok=True)
    mpath.write_text(json.dumps(manifest_data), encoding="utf-8")
    if with_gpkg:
        gp = tmp_path / "data/final/polities_database.gpkg"
        cols = gpkg_cols or (
            mod.CSV_CONTRACT["data/final/polities_database.csv"] + mod.GPKG_EXTRA_FIELDS
        )
        con = sqlite3.connect(gp)
        con.execute("create table gpkg_contents (table_name text, data_type text)")
        con.execute("insert into gpkg_contents values ('polities', 'features')")
        col_defs = ", ".join(['"fid" integer', '"geom" blob'] + [f'"{c}" text' for c in cols])
        con.execute(f"create table polities ({col_defs})")
        con.commit()
        con.close()
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    return mod


def test_schema_contract_missing_gpkg_fails(tmp_path, monkeypatch, capsys):
    mod = _setup_schema_fixture(tmp_path, monkeypatch, with_gpkg=False)
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "polities_database.gpkg: missing" in out


def test_schema_contract_malformed_manifest_json_no_crash(
    tmp_path, monkeypatch, capsys
):
    mod = _setup_schema_fixture(tmp_path, monkeypatch, with_gpkg=True)
    mpath = tmp_path / "data/final/polities_manifest.json"
    mpath.write_text("{not valid json", encoding="utf-8")
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "polities_manifest.json" in out

    mpath.write_text("[]", encoding="utf-8")
    rc2 = mod.main()
    out2 = capsys.readouterr().out
    assert rc2 == 1
    assert "polities_manifest.json" in out2


def test_schema_contract_missing_manifest_no_spurious_schema_error(
    tmp_path, monkeypatch, capsys
):
    mod = _setup_schema_fixture(tmp_path, monkeypatch, with_gpkg=True)
    (tmp_path / "data/final/polities_manifest.json").unlink()
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "polities_manifest.json: missing" in out
    assert "`polities_schema` missing" not in out


def test_schema_contract_gpkg_reordered_columns_reports_reordered(
    tmp_path, monkeypatch, capsys
):
    mod = importlib.import_module("validate_schema_contract")
    cols = list(mod.CSV_CONTRACT["data/final/polities_database.csv"] + mod.GPKG_EXTRA_FIELDS)
    cols[0], cols[1] = cols[1], cols[0]
    mod = _setup_schema_fixture(tmp_path, monkeypatch, with_gpkg=True, gpkg_cols=cols)
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "REORDERED" in out


def test_schema_contract_iso3_successor_map_renamed_column_fails_791(
    tmp_path, monkeypatch, capsys
):
    mod = _setup_schema_fixture(tmp_path, monkeypatch, with_gpkg=True)
    path = tmp_path / "data/final/iso3_successor_map.csv"
    _write_csv(
        path,
        ["modern_iso3", "year", "polity_code", "polity_iso3", "polity_name", "depth"],
        [],
    )
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "data/final/iso3_successor_map.csv" in out
    assert "hop_depth" in out
    assert "depth" in out

    _write_csv(
        path,
        ["modern_iso3", "year", "polity_code", "polity_iso3", "polity_name", "hop_depth"],
        [],
    )
    assert mod.main() == 0


def test_schema_contract_iso3_successor_map_reordered_columns_fails_791(
    tmp_path, monkeypatch, capsys
):
    mod = _setup_schema_fixture(tmp_path, monkeypatch, with_gpkg=True)
    _write_csv(
        tmp_path / "data/final/iso3_successor_map.csv",
        ["year", "modern_iso3", "polity_code", "polity_iso3", "polity_name", "hop_depth"],
        [],
    )
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "data/final/iso3_successor_map.csv" in out
    assert "REORDERED" in out


def test_schema_contract_polity_containment_renamed_column_fails_791(
    tmp_path, monkeypatch, capsys
):
    mod = _setup_schema_fixture(tmp_path, monkeypatch, with_gpkg=True)
    path = tmp_path / "data/final/polity_containment.csv"
    _write_csv(
        path,
        ["member_code", "parent_code", "start_year", "end_year", "basis"],
        [],
    )
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "data/final/polity_containment.csv" in out
    assert "container_code" in out
    assert "parent_code" in out

    _write_csv(
        path,
        ["member_code", "container_code", "start_year", "end_year", "basis"],
        [],
    )
    assert mod.main() == 0


def test_schema_contract_polity_containment_reordered_columns_fails_791(
    tmp_path, monkeypatch, capsys
):
    mod = _setup_schema_fixture(tmp_path, monkeypatch, with_gpkg=True)
    _write_csv(
        tmp_path / "data/final/polity_containment.csv",
        ["container_code", "member_code", "start_year", "end_year", "basis"],
        [],
    )
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "data/final/polity_containment.csv" in out
    assert "REORDERED" in out


# ---------------------------------------------------------------------------
# 15. validate_constants.py
# ---------------------------------------------------------------------------


def _stage_constants_repo(
    tmp_path: Path,
    *,
    match_r: str = "area_code >= 5000L\naggregate_codes <- c(351L)\n",
    extra_scripts: dict[str, str] | None = None,
    matchlib_src: str = 'DEAD_STATUS = ("retired", "superseded")\n',
) -> Path:
    (tmp_path / "scripts").mkdir(parents=True, exist_ok=True)
    shutil.copy(SCRIPTS_DIR / "_common.py", tmp_path / "scripts" / "_common.py")
    shutil.copy(
        SCRIPTS_DIR / "validate_constants.py",
        tmp_path / "scripts" / "validate_constants.py",
    )
    (tmp_path / "scripts" / "build_database.py").write_text(
        'POLYGON_STATUS_VOCABULARY = ("assigned", "proxy", "estimate", "polygon_vintage_drift", "unassigned")\n',
        encoding="utf-8",
    )
    (tmp_path / "scripts" / "write_manifest.py").write_text(
        "FAOSTAT_GROUP_CODE_MIN = 5000\nFAOSTAT_AGGREGATE_CODES = (351,)\n",
        encoding="utf-8",
    )
    ml = tmp_path / "pipelines" / "polity-autoimprove" / "matchlib.py"
    ml.parent.mkdir(parents=True, exist_ok=True)
    ml.write_text(matchlib_src, encoding="utf-8")

    mr = tmp_path / "pipelines" / "faostat-era-matching" / "match.R"
    mr.parent.mkdir(parents=True, exist_ok=True)
    mr.write_text(match_r, encoding="utf-8")

    readme = tmp_path / "wiki" / "README.md"
    readme.parent.mkdir(parents=True, exist_ok=True)
    readme.write_text(
        "`assigned` `proxy` `estimate` `polygon_vintage_drift` `unassigned`\n",
        encoding="utf-8",
    )
    for rel, src in (extra_scripts or {}).items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(src, encoding="utf-8")
    return tmp_path / "scripts" / "validate_constants.py"


def _run_staged(script: Path) -> tuple[int, str]:
    proc = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        text=True,
        timeout=30,
    )
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def test_constants_catches_set_and_empty_frozenset_dead_status(tmp_path):
    script = _stage_constants_repo(
        tmp_path,
        extra_scripts={
            "scripts/helper_a.py": "DEAD_STATUS = frozenset()\n",
            "scripts/helper_b.py": 'DEAD_STATUS = set(["retired"])\n',
        },
    )
    rc, out = _run_staged(script)
    assert rc == 1
    assert "DEAD_STATUS disagrees" in out


def test_constants_catches_conflicting_claims_polygon_and_non_collection(tmp_path):
    script = _stage_constants_repo(
        tmp_path,
        extra_scripts={
            "scripts/helper_claims.py": (
                'CLAIMS_POLYGON = ("assigned", "proxy", "estimate", "polygon_vintage_drift")\n'
                'def f():\n'
                '    CLAIMS_POLYGON = ("assigned",)\n'
            ),
        },
    )
    rc, out = _run_staged(script)
    assert rc == 1
    assert "CLAIMS_POLYGON" in out

    script2 = _stage_constants_repo(
        tmp_path / "sub2",
        matchlib_src='DEAD_STATUS = "retired"\n',
    )
    rc2, out2 = _run_staged(script2)
    assert rc2 == 1
    assert "Traceback" not in out2


def test_constants_fails_when_match_r_loses_threshold_or_aggregate_codes(tmp_path):
    script = _stage_constants_repo(tmp_path, match_r="# nothing here\n")
    rc, out = _run_staged(script)
    assert rc == 1
    assert "match.R" in out


def test_constants_match_r_without_L_suffix_and_bad_code_no_crash(tmp_path):
    script = _stage_constants_repo(
        tmp_path / "no_l",
        match_r="area_code >= 4000\naggregate_codes <- c(351L)\n",
    )
    rc, out = _run_staged(script)
    assert rc == 1
    assert "FAOSTAT group threshold disagrees" in out

    script2 = _stage_constants_repo(
        tmp_path / "bad_code",
        match_r="area_code >= 5000L\naggregate_codes <- c(bad_val)\n",
    )
    rc2, out2 = _run_staged(script2)
    assert rc2 == 1
    assert "Traceback" not in out2


def test_constants_scans_scripts_subdirectories_and_exposes_main(tmp_path):
    script = _stage_constants_repo(
        tmp_path,
        extra_scripts={
            "scripts/sources/foo/build.py": 'DEAD_STATUS = ("retired",)\n',
        },
    )
    rc, out = _run_staged(script)
    assert rc == 1
    assert "scripts/sources/foo/build.py" in out
    assert "DEAD_STATUS disagrees" in out

    # Also verify validate_constants defines a callable main() without side-effect exit on import.
    proc = subprocess.run(
        [
            sys.executable,
            "-c",
            f"import sys; sys.path.insert(0, {str(SCRIPTS_DIR)!r}); "
            "import validate_constants as vc; assert callable(vc.main)",
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0
