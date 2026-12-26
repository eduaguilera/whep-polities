"""Offline unit tests for writer scripts, wiki index updater, and structural check.

All tests run exclusively inside pytest `tmp_path` fixtures with zero network
access, zero external data dependencies, and zero mutations to the repository's
committed `data/final/` or `wiki/` files.
"""
from __future__ import annotations

import csv
import importlib.util
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace

import pandas as pd
import pytest

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"


def _stage_script(tmp_path: Path, script_name: str) -> Path:
    """Copy a script and `_common.py` into an isolated `tmp_path/scripts/` tree."""
    scripts_dir = tmp_path / "scripts"
    scripts_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(SCRIPTS / "_common.py", scripts_dir / "_common.py")
    dest = scripts_dir / script_name
    shutil.copy2(SCRIPTS / script_name, dest)
    return dest


def _run_script(script_path: Path, *args: str, env: dict[str, str] | None = None):
    run_env = os.environ.copy()
    if env:
        run_env.update(env)
    return subprocess.run(
        [sys.executable, str(script_path), *args],
        cwd=str(script_path.parent.parent),
        capture_output=True,
        text=True,
        env=run_env,
        timeout=30,
    )


def _import_fresh(script_name: str):
    """Import a script from `REPO/scripts` under an isolated module name."""
    scripts_str = str(SCRIPTS)
    if scripts_str not in sys.path:
        sys.path.insert(0, scripts_str)
    mod_name = f"_test_{Path(script_name).stem}"
    sys.modules.pop(mod_name, None)
    spec = importlib.util.spec_from_file_location(mod_name, SCRIPTS / script_name)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


def _write_csv(path: Path, header: list[str], rows: list[list[object]], lineterminator: str = "\n"):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, lineterminator=lineterminator)
        w.writerow(header)
        w.writerows(rows)


def _make_gpkg(path: Path, layers: list[tuple[str, list[tuple[str, int]], list[dict]]]):
    """Build a small offline GeoPackage with one or more polygon layers."""
    from osgeo import ogr, osr

    ogr.UseExceptions()
    osr.UseExceptions()
    path.parent.mkdir(parents=True, exist_ok=True)
    drv = ogr.GetDriverByName("GPKG")
    ds = drv.CreateDataSource(str(path))
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(4326)
    for layer_name, fields, features in layers:
        lyr = ds.CreateLayer(layer_name, srs, ogr.wkbPolygon)
        for fname, ftype in fields:
            lyr.CreateField(ogr.FieldDefn(fname, ftype))
        defn = lyr.GetLayerDefn()
        for fdict in features:
            feat = ogr.Feature(defn)
            for fname, _ in fields:
                if fname in fdict and fdict[fname] is not None:
                    feat.SetField(fname, fdict[fname])
            geom = ogr.CreateGeometryFromWkt(
                fdict.get("_wkt", "POLYGON ((0 0, 1 0, 1 1, 0 1, 0 0))")
            )
            feat.SetGeometry(geom)
            lyr.CreateFeature(feat)
            feat = None
    ds = None


# ===========================================================================
# 1. scripts/write_faostat_area_map.py
# ===========================================================================


def test_faostat_import_safe_without_side_effects():
    mod = _import_fresh("write_faostat_area_map.py")
    assert callable(getattr(mod, "main", None))


def test_faostat_missing_required_column_fails(tmp_path: Path):
    script = _stage_script(tmp_path, "write_faostat_area_map.py")
    state = tmp_path / "pipelines/faostat-era-matching/state/faostat_aliases.csv"
    _write_csv(
        state,
        ["area_code", "year_start", "year_end", "polity_code", "source_label"],
        [[1, 1992, 2024, "ARM-1991-2025", "Armenia"]],
    )
    res = _run_script(script)
    assert res.returncode != 0
    assert not (tmp_path / "data/final/faostat_area_polity_map.csv").exists()


def test_faostat_malformed_area_code_and_short_row(tmp_path: Path):
    script = _stage_script(tmp_path, "write_faostat_area_map.py")
    state = tmp_path / "pipelines/faostat-era-matching/state/faostat_aliases.csv"
    # Non-integer float area_code must fail cleanly instead of truncating 12.5 -> 12
    _write_csv(
        state,
        [
            "area_code", "year_start", "year_end", "polity_code", "source_label",
            "iso3", "match_route", "confidence", "observed_rows", "match_status",
        ],
        [["12.5", "1961", "2024", "AAA-1900-2025", "Alpha", "AAA", "iso-equal", "high", "10", "matched"]],
    )
    res = _run_script(script)
    assert res.returncode != 0

    # Blank polity_code must not be emitted; short trailing columns must not crash
    state.write_text(
        "area_code,year_start,year_end,polity_code,source_label,iso3,match_route,confidence,observed_rows,match_status\n"
        "2,1961,2024,AFG-1919-2025,Afghanistan,AFG,iso-equal,high,10,matched\n"
        "3,1961,2024,,Unresolved,ZZZ,iso-equal,high,0,matched\n",
        encoding="utf-8",
    )
    res_ok = _run_script(script)
    assert res_ok.returncode == 0, res_ok.stderr
    out = tmp_path / "data/final/faostat_area_polity_map.csv"
    rows = list(csv.DictReader(out.open(encoding="utf-8", newline="")))
    assert [r["polity_code"] for r in rows] == ["AFG-1919-2025"]


def test_faostat_numeric_year_sort_and_deterministic_tiebreak(tmp_path: Path):
    script = _stage_script(tmp_path, "write_faostat_area_map.py")
    state = tmp_path / "pipelines/faostat-era-matching/state/faostat_aliases.csv"
    cols = [
        "area_code", "year_start", "year_end", "polity_code", "source_label",
        "iso3", "match_route", "confidence", "observed_rows", "match_status",
    ]
    rows_a = [
        [10, "1961", "2024", "AAA-1900-2025", "Alpha", "AAA", "iso-equal", "high", "10", "matched"],
        [10, "900", "1960", "AAA-0900-1961", "Alpha Old", "AAA", "manual", "high", "5", "matched"],
        [10, "1961", "2000", "AAA-1900-2025", "Alpha Early", "AAA", "manual", "high", "3", "matched"],
    ]
    _write_csv(state, cols, rows_a)
    assert _run_script(script).returncode == 0
    out = tmp_path / "data/final/faostat_area_polity_map.csv"
    first = out.read_text(encoding="utf-8")

    _write_csv(state, cols, list(reversed(rows_a)))
    assert _run_script(script).returncode == 0
    second = out.read_text(encoding="utf-8")
    assert first == second
    parsed = list(csv.DictReader(out.open(encoding="utf-8", newline="")))
    assert [r["year_start"] for r in parsed] == ["900", "1961", "1961"]
    assert [r["year_end"] for r in parsed] == ["1960", "2000", "2024"]


def test_faostat_check_missing_and_trailing_newline(tmp_path: Path):
    script = _stage_script(tmp_path, "write_faostat_area_map.py")
    state = tmp_path / "pipelines/faostat-era-matching/state/faostat_aliases.csv"
    _write_csv(
        state,
        [
            "area_code", "year_start", "year_end", "polity_code", "source_label",
            "iso3", "match_route", "confidence", "observed_rows", "match_status",
        ],
        [[1, "1992", "2024", "ARM-1991-2025", "Armenia", "ARM", "iso-equal", "high", "10", "matched"]],
    )
    res_missing = _run_script(script, "--check")
    assert res_missing.returncode == 1
    assert "missing" in (res_missing.stdout + res_missing.stderr).lower()

    assert _run_script(script).returncode == 0
    assert _run_script(script, "--check").returncode == 0

    out = tmp_path / "data/final/faostat_area_polity_map.csv"
    out.write_text(out.read_text(encoding="utf-8").rstrip("\n"), encoding="utf-8")
    res_nl = _run_script(script, "--check")
    assert res_nl.returncode == 1
    assert "newline" in (res_nl.stdout + res_nl.stderr).lower() or "line ending" in (res_nl.stdout + res_nl.stderr).lower()


def test_faostat_atomic_write_cleans_temp_on_failure(tmp_path: Path, monkeypatch):
    mod = _import_fresh("write_faostat_area_map.py")
    state = tmp_path / "state.csv"
    out = tmp_path / "out" / "faostat_area_polity_map.csv"
    out.parent.mkdir(parents=True)
    out.write_text("original\n", encoding="utf-8")
    _write_csv(
        state,
        [
            "area_code", "year_start", "year_end", "polity_code", "source_label",
            "iso3", "match_route", "confidence", "observed_rows", "match_status",
        ],
        [[1, "1992", "2024", "ARM-1991-2025", "Armenia", "ARM", "iso-equal", "high", "10", "matched"]],
    )
    monkeypatch.setattr(mod, "STATE", str(state))
    monkeypatch.setattr(mod, "OUT", str(out))

    def boom(src, dst):
        raise OSError("simulated replace failure")

    monkeypatch.setattr(mod.os, "replace", boom)
    with pytest.raises(OSError, match="simulated replace failure"):
        mod.main([])
    assert out.read_text(encoding="utf-8") == "original\n"
    assert list(out.parent.glob("*.tmp")) == []


# ===========================================================================
# 2. scripts/write_feature_index.py
# ===========================================================================


def test_feature_index_respects_declared_layer_in_multilayer_gpkg(tmp_path: Path, monkeypatch):
    from osgeo import ogr

    gpkg = tmp_path / "data/geodata/multi/test.gpkg"
    _make_gpkg(
        gpkg,
        [
            ("wrong_layer", [("code", ogr.OFTString)], [{"code": "WRONG"}]),
            ("target_layer", [("code", ogr.OFTString)], [{"code": "RIGHT"}]),
        ],
    )
    sources_yaml = tmp_path / "scripts/sources.yaml"
    sources_yaml.parent.mkdir(parents=True, exist_ok=True)
    sources_yaml.write_text(
        "sources:\n"
        "  multi-src:\n"
        "    file: data/geodata/multi/test.gpkg\n"
        "    layer: target_layer\n"
        "    id_column: code\n"
        "    id_type: str\n",
        encoding="utf-8",
    )
    db_csv = tmp_path / "data/final/polities_database.csv"
    _write_csv(db_csv, ["polity_code", "polygon_source", "polygon_feature_id"], [["AAA-1900-2025", "multi-src", "RIGHT"]])

    mod = _import_fresh("write_feature_index.py")
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "SOURCES", str(sources_yaml))
    monkeypatch.setattr(mod, "CSV_PATH", str(db_csv))
    recs, unknown, unfetched = mod.build()
    assert unknown == []
    assert unfetched == []
    assert len(recs) == 1
    assert recs[0]["feature_id"] == "RIGHT"


def test_feature_index_parses_bce_three_digit_float_and_blank_years(tmp_path: Path, monkeypatch):
    from osgeo import ogr

    gpkg = tmp_path / "data/geodata/hist/hist.gpkg"
    _make_gpkg(
        gpkg,
        [
            (
                "hist",
                [
                    ("name", ogr.OFTString),
                    ("sy", ogr.OFTString),
                    ("ey", ogr.OFTString),
                ],
                [
                    {"name": "Ancient", "sy": "-1200", "ey": "-900"},
                    {"name": "Medieval", "sy": "755-01-01", "ey": "756.0"},
                    {"name": "BlankYr", "sy": "", "ey": "   "},
                ],
            )
        ],
    )
    sources_yaml = tmp_path / "scripts/sources.yaml"
    sources_yaml.parent.mkdir(parents=True, exist_ok=True)
    sources_yaml.write_text(
        "sources:\n"
        "  hist-src:\n"
        "    file: data/geodata/hist/hist.gpkg\n"
        "    id_column: name\n"
        "    id_type: str\n"
        "    temporal:\n"
        "      start_column: sy\n"
        "      end_column: ey\n",
        encoding="utf-8",
    )
    db_csv = tmp_path / "data/final/polities_database.csv"
    _write_csv(
        db_csv,
        ["polity_code", "polygon_source", "polygon_feature_id"],
        [
            ["ANC-0001-0002", "hist-src", "Ancient"],
            ["MED-0755-0756", "hist-src", "Medieval"],
            ["BLK-1900-2025", "hist-src", "BlankYr"],
        ],
    )
    mod = _import_fresh("write_feature_index.py")
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "SOURCES", str(sources_yaml))
    monkeypatch.setattr(mod, "CSV_PATH", str(db_csv))
    recs, _, _ = mod.build()
    by_id = {r["feature_id"]: r for r in recs}
    assert (by_id["Ancient"]["start_year"], by_id["Ancient"]["end_year"]) == (-1200, -900)
    assert (by_id["Medieval"]["start_year"], by_id["Medieval"]["end_year"]) == (755, 756)
    assert (by_id["BlankYr"]["start_year"], by_id["BlankYr"]["end_year"]) == ("", "")


def test_feature_index_int_ids_matches_float_field(tmp_path: Path, monkeypatch):
    from osgeo import ogr

    gpkg = tmp_path / "data/geodata/num/num.gpkg"
    _make_gpkg(gpkg, [("num", [("gwcode", ogr.OFTReal)], [{"gwcode": 200.0}])])
    sources_yaml = tmp_path / "scripts/sources.yaml"
    sources_yaml.parent.mkdir(parents=True, exist_ok=True)
    sources_yaml.write_text(
        "sources:\n"
        "  num-src:\n"
        "    file: data/geodata/num/num.gpkg\n"
        "    id_column: gwcode\n"
        "    id_type: int\n",
        encoding="utf-8",
    )
    db_csv = tmp_path / "data/final/polities_database.csv"
    _write_csv(db_csv, ["polity_code", "polygon_source", "polygon_feature_id"], [["GBR-1921-2025", "num-src", "200"]])
    mod = _import_fresh("write_feature_index.py")
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "SOURCES", str(sources_yaml))
    monkeypatch.setattr(mod, "CSV_PATH", str(db_csv))
    recs, _, _ = mod.build()
    assert len(recs) == 1
    assert recs[0]["feature_id"] == "200"


def test_feature_index_iso_date_rejects_invalid_calendar_dates():
    mod = _import_fresh("write_feature_index.py")
    assert mod._iso_date("1919/9/5") == "1919-09-05"
    assert mod._iso_date("1919-99-99") == ""
    assert mod._iso_date("1919-00-00") == ""
    assert mod._iso_date("2021-02-29") == ""
    assert mod._iso_date("2020-02-29") == "2020-02-29"


def test_feature_index_empty_yaml_and_missing_inputs(tmp_path: Path):
    script = _stage_script(tmp_path, "write_feature_index.py")
    (tmp_path / "scripts/sources.yaml").write_text("", encoding="utf-8")
    db_csv = tmp_path / "data/final/polities_database.csv"
    _write_csv(db_csv, ["polity_code", "polygon_source", "polygon_feature_id"], [["AAA-1900-2025", "foo", "1"]])
    res = _run_script(script)
    assert res.returncode == 0, res.stderr

    # Missing polities_database.csv exits cleanly without traceback
    db_csv.unlink()
    res_missing = _run_script(script)
    assert res_missing.returncode != 0
    assert "Traceback" not in res_missing.stderr


def test_feature_index_skip_in_ci_and_atomic_cleanup(tmp_path: Path, monkeypatch):
    script = _stage_script(tmp_path, "write_feature_index.py")
    (tmp_path / "scripts/sources.yaml").write_text(
        "sources:\n  missing-src:\n    file: data/geodata/missing.gpkg\n    id_column: id\n",
        encoding="utf-8",
    )
    _write_csv(
        tmp_path / "data/final/polities_database.csv",
        ["polity_code", "polygon_source", "polygon_feature_id"],
        [["AAA-1900-2025", "missing-src", "1"]],
    )
    out = tmp_path / "data/final/polygon_feature_index.csv"
    out.write_text("source,feature_id,row_order,start_year,end_year,area_km2,start_date,end_date\n", encoding="utf-8")
    skip_log = tmp_path / "ci-skips.log"
    res = _run_script(script, "--check", env={"WHEP_CI_SKIP_LOG": str(skip_log)})
    assert res.returncode == 0
    assert "SKIP-IN-CI:" in res.stdout
    assert "write_feature_index.py" in skip_log.read_text(encoding="utf-8")

    # Atomic write cleanup on os.replace failure
    mod = _import_fresh("write_feature_index.py")
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "SOURCES", str(tmp_path / "scripts/sources.yaml"))
    monkeypatch.setattr(mod, "CSV_PATH", str(tmp_path / "data/final/polities_database.csv"))
    monkeypatch.setattr(mod, "OUT", str(out))
    monkeypatch.setattr(mod, "build", lambda: ([], [], []))

    def boom(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr(mod.os, "replace", boom)
    monkeypatch.setattr(sys, "argv", ["write_feature_index.py"])
    with pytest.raises(OSError, match="disk full"):
        mod.main()
    assert list(out.parent.glob("*.tmp")) == []


# ===========================================================================
# 3. scripts/write_iso3_successor_map.py
# ===========================================================================


def test_iso3_links_strips_outer_whitespace_before_brackets():
    mod = _import_fresh("write_iso3_successor_map.py")
    assert mod.links(" [AAA-1800-1900; BBB-1800-1900] ") == ["AAA-1800-1900", "BBB-1800-1900"]
    assert mod.links("  [CCC-1800-1900]  ") == ["CCC-1800-1900"]


def test_iso3_deterministic_start_tiebreak_regardless_of_csv_order(tmp_path: Path, monkeypatch):
    mod = _import_fresh("write_iso3_successor_map.py")
    csv_path = tmp_path / "polities_database.csv"
    header = ["polity_code", "polity_name", "start_year", "end_year", "iso3_code", "wiki_status", "predecessor", "successor"]
    rows = [
        ["OLD-1850-1900", "Old Alpha", "1850", "1900", "OLD", "draft", "", ""],
        ["OTH-1850-1900", "Other Alpha", "1850", "1900", "OTH", "draft", "", ""],
        ["AAA-1900-2025", "Alpha A", "1900", "2025", "AAA", "draft", "OLD-1850-1900", ""],
        ["AAB-1900-2025", "Alpha B", "1900", "2025", "AAA", "draft", "OTH-1850-1900", ""],
    ]
    _write_csv(csv_path, header, rows)
    monkeypatch.setattr(mod, "CSV_PATH", str(csv_path))
    first = mod.build()

    _write_csv(csv_path, header, list(reversed(rows)))
    second = mod.build()
    assert first == second
    assert first[0]["polity_code"] == "OLD-1850-1900"


def test_iso3_help_and_unknown_flag_do_not_overwrite_dest(tmp_path: Path):
    script = _stage_script(tmp_path, "write_iso3_successor_map.py")
    _write_csv(
        tmp_path / "data/final/polities_database.csv",
        ["polity_code", "polity_name", "start_year", "end_year", "iso3_code", "wiki_status", "predecessor", "successor"],
        [["AAA-1900-2025", "Alpha", "1900", "2025", "AAA", "draft", "", ""]],
    )
    dest = tmp_path / "data/final/iso3_successor_map.csv"
    dest.write_text("SENTINEL\n", encoding="utf-8")

    res_help = _run_script(script, "--help")
    assert res_help.returncode == 0
    assert dest.read_text(encoding="utf-8") == "SENTINEL\n"

    res_bad = _run_script(script, "--chek")
    assert res_bad.returncode != 0
    assert dest.read_text(encoding="utf-8") == "SENTINEL\n"


def test_iso3_missing_columns_and_empty_dest_check(tmp_path: Path):
    script = _stage_script(tmp_path, "write_iso3_successor_map.py")
    db = tmp_path / "data/final/polities_database.csv"
    _write_csv(db, ["polity_code", "polity_name"], [["AAA-1900-2025", "Alpha"]])
    res_bad = _run_script(script)
    assert res_bad.returncode != 0
    assert "Traceback" not in res_bad.stderr

    _write_csv(
        db,
        ["polity_code", "polity_name", "start_year", "end_year", "iso3_code", "wiki_status", "predecessor", "successor"],
        [
            ["OLD-1850-1900", "Old", "1850", "1900", "OLD", "draft", "", "AAA-1900-2025"],
            ["AAA-1900-2025", "Alpha", "1900", "2025", "AAA", "draft", "OLD-1850-1900", ""],
        ],
    )
    dest = tmp_path / "data/final/iso3_successor_map.csv"
    dest.write_text("", encoding="utf-8")
    res_chk = _run_script(script, "--check")
    assert res_chk.returncode == 1
    assert "-1 committed rows" not in res_chk.stdout


def test_iso3_atomic_write_cleans_temp_on_failure(tmp_path: Path, monkeypatch):
    mod = _import_fresh("write_iso3_successor_map.py")
    db = tmp_path / "polities_database.csv"
    dest = tmp_path / "iso3_successor_map.csv"
    dest.write_text("original\n", encoding="utf-8")
    _write_csv(
        db,
        ["polity_code", "polity_name", "start_year", "end_year", "iso3_code", "wiki_status", "predecessor", "successor"],
        [["AAA-1900-2025", "Alpha", "1900", "2025", "AAA", "draft", "", ""]],
    )
    monkeypatch.setattr(mod, "CSV_PATH", str(db))
    monkeypatch.setattr(mod, "DEST", str(dest))

    def boom(src, dst):
        raise OSError("replace failed")

    monkeypatch.setattr(mod.os, "replace", boom)
    monkeypatch.setattr(sys, "argv", ["write_iso3_successor_map.py"])
    with pytest.raises(OSError, match="replace failed"):
        mod.main()
    assert dest.read_text(encoding="utf-8") == "original\n"
    assert list(dest.parent.glob("*.tmp")) == []


# ===========================================================================
# 4. scripts/write_label_alias_map.py
# ===========================================================================


def test_label_alias_import_safe_without_side_effects():
    mod = _import_fresh("write_label_alias_map.py")
    assert callable(getattr(mod, "main", None))


def test_label_alias_missing_required_column_fails(tmp_path: Path):
    script = _stage_script(tmp_path, "write_label_alias_map.py")
    reg = tmp_path / "pipelines/polity-autoimprove/state/applied_aliases.csv"
    _write_csv(reg, ["source_label", "source", "year_start", "year_end"], [["Alpha", "iia", "1900", "1950"]])
    res = _run_script(script)
    assert res.returncode != 0
    assert not (tmp_path / "data/final/label_alias_map.csv").exists()


def test_label_alias_numeric_year_sort_and_deterministic_tiebreak(tmp_path: Path):
    script = _stage_script(tmp_path, "write_label_alias_map.py")
    reg = tmp_path / "pipelines/polity-autoimprove/state/applied_aliases.csv"
    cols = [
        "source_label", "source", "year_start", "year_end", "polity_code",
        "common_name", "confidence", "observed_rows", "disposition", "indicator",
    ]
    rows = [
        ["Alpha", "iia", "1850", "1900", "AAA-1800-2025", "Alpha", "high", "5", "", ""],
        ["Alpha", "iia", "900", "1849", "AAA-0900-1850", "Old Alpha", "high", "2", "", ""],
        ["Alpha", "iia", "", "", "AAA-1800-2025", "Alpha", "high", "", "", ""],
        ["alpha", "iia", "1850", "1880", "AAA-1800-2025", "Alpha", "high", "1", "back_cast", ""],
    ]
    _write_csv(reg, cols, rows)
    assert _run_script(script).returncode == 0
    out = tmp_path / "data/final/label_alias_map.csv"
    first = out.read_text(encoding="utf-8")

    _write_csv(reg, cols, list(reversed(rows)))
    assert _run_script(script).returncode == 0
    second = out.read_text(encoding="utf-8")
    assert first == second
    parsed = list(csv.DictReader(out.open(encoding="utf-8", newline="")))
    assert [r["year_start"] for r in parsed] == ["", "900", "1850", "1850"]
    assert [r["year_end"] for r in parsed] == ["", "1849", "1880", "1900"]


def test_label_alias_atomic_write_cleans_orphan_tmp_on_failure(tmp_path: Path, monkeypatch):
    mod = _import_fresh("write_label_alias_map.py")
    reg = tmp_path / "applied_aliases.csv"
    out = tmp_path / "out/label_alias_map.csv"
    out.parent.mkdir(parents=True)
    out.write_text("original\n", encoding="utf-8")
    _write_csv(
        reg,
        ["source_label", "source", "year_start", "year_end", "polity_code"],
        [["Alpha", "iia", "1900", "1950", "AAA-1900-2025"]],
    )
    monkeypatch.setattr(mod, "REGISTRY", str(reg))
    monkeypatch.setattr(mod, "OUT", str(out))

    def boom(src, dst):
        raise OSError("replace boom")

    monkeypatch.setattr(mod.os, "replace", boom)
    with pytest.raises(OSError, match="replace boom"):
        mod.main([])
    assert out.read_text(encoding="utf-8") == "original\n"
    assert list(out.parent.glob("*.tmp")) == []


def test_label_alias_check_missing_and_optional_columns(tmp_path: Path):
    script = _stage_script(tmp_path, "write_label_alias_map.py")
    reg = tmp_path / "pipelines/polity-autoimprove/state/applied_aliases.csv"
    _write_csv(
        reg,
        ["source_label", "source", "year_start", "year_end", "polity_code"],
        [["Alpha", "iia", "1900", "1950", "AAA-1900-2025"]],
    )
    res_missing = _run_script(script, "--check")
    assert res_missing.returncode == 1
    assert "missing" in (res_missing.stdout + res_missing.stderr).lower()

    assert _run_script(script).returncode == 0
    assert _run_script(script, "--check").returncode == 0


# ===========================================================================
# 5. scripts/write_polity_containment.py
# ===========================================================================


def test_containment_yaml_error_and_nondict_frontmatter_fail_loudly(tmp_path: Path):
    script = _stage_script(tmp_path, "write_polity_containment.py")
    wiki = tmp_path / "wiki/polities"
    wiki.mkdir(parents=True)
    (wiki / "bad-yaml.md").write_text("---\npolity_code: [unclosed\n---\n# Bad\n", encoding="utf-8")
    res_yaml = _run_script(script)
    assert res_yaml.returncode == 1

    (wiki / "bad-yaml.md").unlink()
    (wiki / "list-fm.md").write_text("---\n- just\n- a\n- list\n---\n# List\n", encoding="utf-8")
    res_list = _run_script(script)
    assert res_list.returncode == 1
    assert "Traceback" not in res_list.stderr


def test_containment_crlf_and_eof_frontmatter_parsed(tmp_path: Path):
    script = _stage_script(tmp_path, "write_polity_containment.py")
    wiki = tmp_path / "wiki/polities"
    wiki.mkdir(parents=True)
    (wiki / "crlf.md").write_bytes(
        b"---\r\n"
        b"polity_code: SUB-1900-2025\r\n"
        b"status: draft\r\n"
        b"container:\r\n"
        b"  - code: PAR-1900-2025\r\n"
        b"    start_year: 1900\r\n"
        b"    end_year: 2025\r\n"
        b"    basis: CRLF test\r\n"
        b"---\r\n"
    )
    (wiki / "eof.md").write_text(
        "---\n"
        "polity_code: EOF-1900-2025\n"
        "status: draft\n"
        "container:\n"
        "  - code: PAR-1900-2025\n"
        "    start_year: 1900\n"
        "    end_year: 2025\n"
        "    basis: EOF test\n"
        "---",
        encoding="utf-8",
    )
    res = _run_script(script)
    assert res.returncode == 0, res.stdout + res.stderr
    rows = list(csv.DictReader((tmp_path / "data/final/polity_containment.csv").open(encoding="utf-8", newline="")))
    assert {r["member_code"] for r in rows} == {"SUB-1900-2025", "EOF-1900-2025"}


def test_containment_skips_underscore_templates_and_dead_pages(tmp_path: Path):
    script = _stage_script(tmp_path, "write_polity_containment.py")
    wiki = tmp_path / "wiki/polities"
    wiki.mkdir(parents=True)
    (wiki / "_template.md").write_text(
        "---\npolity_code: XXX-0000-0000\nstatus: draft\ncontainer:\n  - code: YYY\n    start_year: 1900\n    end_year: 2000\n---\n",
        encoding="utf-8",
    )
    (wiki / "retired-page.md").write_text(
        "---\npolity_code: RET-1900-1950\nstatus: retired\ncontainer:\n  - code: PAR-1900-2025\n    start_year: 1900\n    end_year: 1950\n---\n",
        encoding="utf-8",
    )
    (wiki / "superseded-page.md").write_text(
        "---\npolity_code: SUP-1900-1950\nstatus: superseded\ncontainer:\n  - code: PAR-1900-2025\n    start_year: 1900\n    end_year: 1950\n---\n",
        encoding="utf-8",
    )
    (wiki / "live-page.md").write_text(
        "---\npolity_code: LIV-1900-2025\nstatus: draft\ncontainer:\n  - code: PAR-1900-2025\n    start_year: 1900\n    end_year: 2025\n---\n",
        encoding="utf-8",
    )
    res = _run_script(script)
    assert res.returncode == 0, res.stdout + res.stderr
    rows = list(csv.DictReader((tmp_path / "data/final/polity_containment.csv").open(encoding="utf-8", newline="")))
    assert [r["member_code"] for r in rows] == ["LIV-1900-2025"]


def test_containment_rejects_inverted_zero_width_bool_whitespace_and_missing_member(tmp_path: Path):
    script = _stage_script(tmp_path, "write_polity_containment.py")
    wiki = tmp_path / "wiki/polities"
    wiki.mkdir(parents=True)
    (tmp_path / "data/final").mkdir(parents=True)
    bad_pages = {
        "zero-width.md": "---\npolity_code: ZER-1947-1948\nstatus: draft\ncontainer:\n  - code: PAR\n    start_year: 1947\n    end_year: 1947\n---\n",
        "inverted.md": "---\npolity_code: INV-1947-1950\nstatus: draft\ncontainer:\n  - code: PAR\n    start_year: 1950\n    end_year: 1947\n---\n",
        "bool-year.md": "---\npolity_code: BOL-1900-2000\nstatus: draft\ncontainer:\n  - code: PAR\n    start_year: false\n    end_year: true\n---\n",
        "blank-code.md": "---\npolity_code: BLK-1900-2000\nstatus: draft\ncontainer:\n  - code: '   '\n    start_year: 1900\n    end_year: 2000\n---\n",
        "no-member.md": "---\nstatus: draft\ncontainer:\n  - code: PAR\n    start_year: 1900\n    end_year: 2000\n---\n",
    }
    for name, body in bad_pages.items():
        for p in wiki.glob("*.md"):
            p.unlink()
        (wiki / name).write_text(body, encoding="utf-8")
        res = _run_script(script)
        assert res.returncode == 1, f"{name} should fail validation"
        assert "Traceback" not in res.stderr


def test_containment_missing_wiki_dir_fails_instead_of_writing_empty(tmp_path: Path):
    script = _stage_script(tmp_path, "write_polity_containment.py")
    (tmp_path / "data/final").mkdir(parents=True)
    res = _run_script(script)
    assert res.returncode != 0
    assert "Traceback" not in res.stderr
    assert not (tmp_path / "data/final/polity_containment.csv").exists()


def test_containment_help_and_unknown_flag_do_not_overwrite_dest(tmp_path: Path):
    script = _stage_script(tmp_path, "write_polity_containment.py")
    (tmp_path / "wiki/polities").mkdir(parents=True)
    dest = tmp_path / "data/final/polity_containment.csv"
    dest.parent.mkdir(parents=True)
    dest.write_text("SENTINEL\n", encoding="utf-8")

    assert _run_script(script, "--help").returncode == 0
    assert dest.read_text(encoding="utf-8") == "SENTINEL\n"

    assert _run_script(script, "--chek").returncode != 0
    assert dest.read_text(encoding="utf-8") == "SENTINEL\n"


def test_containment_atomic_write_and_deterministic_tiebreak(tmp_path: Path, monkeypatch):
    mod = _import_fresh("write_polity_containment.py")
    wiki = tmp_path / "wiki/polities"
    wiki.mkdir(parents=True)
    dest = tmp_path / "data/final/polity_containment.csv"
    dest.parent.mkdir(parents=True)
    dest.write_text("original\n", encoding="utf-8")
    (wiki / "dup.md").write_text(
        "---\npolity_code: SUB-1900-2000\nstatus: draft\ncontainer:\n"
        "  - code: PAR-1900-2000\n    start_year: 1900\n    end_year: 2000\n    basis: b\n"
        "  - code: PAR-1900-2000\n    start_year: 1900\n    end_year: 1950\n    basis: a\n---\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(mod, "REPO", tmp_path)
    monkeypatch.setattr(mod, "WIKI", wiki)
    monkeypatch.setattr(mod, "DEST", dest)
    rows, problems = mod.collect()
    assert problems == []
    assert [r["end_year"] for r in rows] == [1950, 2000]

    def boom(src, dst):
        raise OSError("replace fail")

    monkeypatch.setattr(mod.os, "replace", boom)
    monkeypatch.setattr(sys, "argv", ["write_polity_containment.py"])
    with pytest.raises(OSError, match="replace fail"):
        mod.main()
    assert dest.read_text(encoding="utf-8") == "original\n"
    assert list(dest.parent.glob("*.tmp")) == []


# ===========================================================================
# 6. scripts/write_source_flow_flags.py
# ===========================================================================


def test_flow_flags_missing_state_and_missing_core_columns_fail(tmp_path: Path):
    script = _stage_script(tmp_path, "write_source_flow_flags.py")
    res_missing = _run_script(script)
    assert res_missing.returncode != 0
    assert "Traceback" not in res_missing.stderr

    state = tmp_path / "pipelines/polity-autoimprove/state/source_conventions.csv"
    # Missing `source` column even when all rows are production must fail
    _write_csv(state, ["label_pattern", "item_pattern", "flow_type", "origin_iso3"], [["djibouti", "coffee", "production", ""]])
    res_col = _run_script(script)
    assert res_col.returncode != 0


def test_flow_flags_whitespace_and_short_csv_row_handling(tmp_path: Path):
    script = _stage_script(tmp_path, "write_source_flow_flags.py")
    alias = tmp_path / "data/final/label_alias_map.csv"
    _write_csv(
        alias,
        ["source_label", "source", "year_start", "year_end", "polity_code"],
        [[" djibouti ", "", "1884", "1976", " FRS-1884-1977 "]],
    )
    state = tmp_path / "pipelines/polity-autoimprove/state/source_conventions.csv"
    state.parent.mkdir(parents=True, exist_ok=True)
    # Include whitespace around source/label, padded wildcard " * ", and a short truncated row
    state.write_text(
        "source,label_pattern,item_pattern,flow_type,origin_iso3,verified\n"
        " iia , djibouti ,coffee,entrepot_transit,ETH,2026-07-27\n"
        "iia, * ,tea,entrepot_transit,ETH\n"
        "iia,short_only\n",
        encoding="utf-8",
    )
    res = _run_script(script)
    assert res.returncode == 0, res.stderr
    rows = list(csv.DictReader((tmp_path / "data/final/source_flow_flags.csv").open(encoding="utf-8", newline="")))
    by_label = {r["label_pattern"]: r for r in rows}
    assert by_label["djibouti"]["polity_code"] == "FRS-1884-1977"
    assert by_label["*"]["polity_code"] == ""
    assert by_label["*"]["verified"] == ""


def test_flow_flags_check_survives_corrupt_committed_csv_and_missing_file(tmp_path: Path):
    script = _stage_script(tmp_path, "write_source_flow_flags.py")
    state = tmp_path / "pipelines/polity-autoimprove/state/source_conventions.csv"
    _write_csv(
        state,
        ["source", "label_pattern", "item_pattern", "flow_type", "origin_iso3", "verified"],
        [["iia", "djibouti", "coffee, green", "entrepot_transit", "ETH", "2026-07-27"]],
    )
    res_missing = _run_script(script, "--check")
    assert res_missing.returncode == 1
    assert "missing" in (res_missing.stdout + res_missing.stderr).lower()

    out = tmp_path / "data/final/source_flow_flags.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("bad_col1,bad_col2\nfoo,bar\n", encoding="utf-8")
    res_corrupt = _run_script(script, "--check")
    assert res_corrupt.returncode == 1
    assert "Traceback" not in res_corrupt.stderr


def test_flow_flags_row_count_with_quoted_newline_and_tiebreak(tmp_path: Path):
    script = _stage_script(tmp_path, "write_source_flow_flags.py")
    state = tmp_path / "pipelines/polity-autoimprove/state/source_conventions.csv"
    cols = ["source", "label_pattern", "item_pattern", "flow_type", "origin_iso3", "verified"]
    rows = [
        ["iia", "djibouti", "coffee\ngreen", "transit_b", "KEN", "2026-07-27"],
        ["iia", "djibouti", "coffee\ngreen", "transit_a", "ETH", "2026-07-27"],
    ]
    _write_csv(state, cols, rows)
    res1 = _run_script(script)
    assert res1.returncode == 0
    assert "(2 non-production flow(s))" in res1.stdout
    first = (tmp_path / "data/final/source_flow_flags.csv").read_text(encoding="utf-8")

    _write_csv(state, cols, list(reversed(rows)))
    assert _run_script(script).returncode == 0
    second = (tmp_path / "data/final/source_flow_flags.csv").read_text(encoding="utf-8")
    assert first == second


def test_flow_flags_atomic_write_cleans_temp_on_failure(tmp_path: Path, monkeypatch):
    mod = _import_fresh("write_source_flow_flags.py")
    state = tmp_path / "source_conventions.csv"
    out = tmp_path / "out/source_flow_flags.csv"
    out.parent.mkdir(parents=True)
    out.write_text("original\n", encoding="utf-8")
    _write_csv(
        state,
        ["source", "label_pattern", "item_pattern", "flow_type", "origin_iso3", "verified"],
        [["iia", "djibouti", "coffee", "entrepot_transit", "ETH", "2026-07-27"]],
    )
    monkeypatch.setattr(mod, "STATE", str(state))
    monkeypatch.setattr(mod, "ALIAS", str(tmp_path / "missing_alias.csv"))
    monkeypatch.setattr(mod, "OUT", str(out))

    def boom(src, dst):
        raise OSError("flow replace fail")

    monkeypatch.setattr(mod.os, "replace", boom)
    monkeypatch.setattr(sys, "argv", ["write_source_flow_flags.py"])
    with pytest.raises(OSError, match="flow replace fail"):
        mod.main()
    assert out.read_text(encoding="utf-8") == "original\n"
    assert list(out.parent.glob("*.tmp")) == []


# ===========================================================================
# 7. scripts/write_stated_area_basis.py
# ===========================================================================


def test_stated_basis_same_catches_nan_inf_and_none():
    mod = _import_fresh("write_stated_area_basis.py")
    base = {
        "polity_code": "AAA-1900-2025",
        "polity_name": "Alpha",
        "source": "iia",
        "stated_area_km2": "1000",
        "statements": "2",
        "editions": "1925",
        "source_labels": "Alpha",
        "polygon_area_km2": "1000",
        "ratio_polygon_over_stated": "1.000",
        "basis_flag": "agrees",
        "note": "",
    }
    nan_row = dict(base, ratio_polygon_over_stated="nan")
    assert mod._same([nan_row], [base]) != []

    inf_row = dict(base, polygon_area_km2="inf")
    assert mod._same([inf_row], [inf_row]) != []

    short_row = dict(base, stated_area_km2=None)
    assert mod._same([short_row], [base]) != []


def test_stated_basis_build_nonfinite_or_zero_does_not_flag_agrees(monkeypatch):
    mod = _import_fresh("write_stated_area_basis.py")
    fake_v = SimpleNamespace(
        analyse=lambda: {
            "ours": {"AAA-1900-2025": math.nan, "BBB-1900-2025": 1000.0},
            "names": {"AAA-1900-2025": "Alpha", "BBB-1900-2025": "Beta"},
            "per_source": {
                ("AAA-1900-2025", "iia"): {
                    "stated": 1000.0, "statements": 1, "editions": ["1925"],
                    "labels": ["Alpha"], "digit_error_suspect": False,
                },
                ("BBB-1900-2025", "iia"): {
                    "stated": math.nan, "statements": 1, "editions": ["1925"],
                    "labels": ["Beta"], "digit_error_suspect": False,
                },
            },
        },
        BASELINE={},
        SOURCE_NOTES={},
    )
    monkeypatch.setattr(mod, "V", fake_v)
    rows = mod.build()
    assert all(r["basis_flag"] != "agrees" for r in rows)


def test_stated_basis_help_and_unknown_flag_do_not_overwrite_dest(tmp_path: Path, monkeypatch):
    mod = _import_fresh("write_stated_area_basis.py")
    dest = tmp_path / "source_stated_area_basis.csv"
    dest.write_text("SENTINEL\n", encoding="utf-8")
    monkeypatch.setattr(mod, "DEST", str(dest))
    monkeypatch.setattr(mod, "build", lambda: [])

    monkeypatch.setattr(sys, "argv", ["write_stated_area_basis.py", "--help"])
    with pytest.raises(SystemExit) as exc_help:
        mod.main()
    assert exc_help.value.code == 0
    assert dest.read_text(encoding="utf-8") == "SENTINEL\n"

    monkeypatch.setattr(sys, "argv", ["write_stated_area_basis.py", "--chek"])
    with pytest.raises(SystemExit) as exc_bad:
        mod.main()
    assert exc_bad.value.code != 0
    assert dest.read_text(encoding="utf-8") == "SENTINEL\n"


def test_stated_basis_atomic_write_cleans_temp_on_failure(tmp_path: Path, monkeypatch):
    mod = _import_fresh("write_stated_area_basis.py")
    dest = tmp_path / "out/source_stated_area_basis.csv"
    dest.parent.mkdir(parents=True)
    dest.write_text("original\n", encoding="utf-8")
    monkeypatch.setattr(mod, "DEST", str(dest))
    monkeypatch.setattr(mod, "build", lambda: [])

    def boom(src, dst):
        raise OSError("basis replace fail")

    monkeypatch.setattr(mod.os, "replace", boom)
    monkeypatch.setattr(sys, "argv", ["write_stated_area_basis.py"])
    with pytest.raises(OSError, match="basis replace fail"):
        mod.main()
    assert dest.read_text(encoding="utf-8") == "original\n"
    assert list(dest.parent.glob("*.tmp")) == []


# ===========================================================================
# 8. scripts/update_wiki_index.py
# ===========================================================================


def _seed_wiki_repo(tmp_path: Path, db_rows: list[list[object]], index_text: str):
    _write_csv(
        tmp_path / "data/final/polities_database.csv",
        ["polity_code", "wiki_status", "continent"],
        db_rows,
    )
    pol_dir = tmp_path / "wiki/polities"
    pol_dir.mkdir(parents=True, exist_ok=True)
    (tmp_path / "wiki/sources").mkdir(parents=True, exist_ok=True)
    for code, *_ in db_rows:
        (pol_dir / f"{str(code).lower()}.md").write_text("# Page\n", encoding="utf-8")
    idx = tmp_path / "wiki/index.md"
    idx.write_text(index_text, encoding="utf-8")
    return idx


def test_wiki_index_import_safe_without_side_effects():
    mod = _import_fresh("update_wiki_index.py")
    assert callable(getattr(mod, "main", None))


def test_wiki_index_backslash_in_continent_does_not_corrupt_or_crash(tmp_path: Path):
    script = _stage_script(tmp_path, "update_wiki_index.py")
    idx = _seed_wiki_repo(
        tmp_path,
        [["AAA-1900-2025", "draft", r"North\1America"]],
        "# Wiki Index\n\n<!-- BEGIN AUTOGENERATED COVERAGE -->\nold\n<!-- END AUTOGENERATED COVERAGE -->\n",
    )
    res = _run_script(script)
    assert res.returncode == 0, res.stderr
    assert r"North\1America 1" in idx.read_text(encoding="utf-8")


def test_wiki_index_swapped_or_unpaired_markers_fail_instead_of_false_pass(tmp_path: Path):
    script = _stage_script(tmp_path, "update_wiki_index.py")
    idx = _seed_wiki_repo(
        tmp_path,
        [["AAA-1900-2025", "draft", "Europe"]],
        "# Wiki Index\n\n<!-- END AUTOGENERATED COVERAGE -->\n<!-- BEGIN AUTOGENERATED COVERAGE -->\n",
    )
    res_swapped = _run_script(script, "--check")
    assert res_swapped.returncode != 0

    idx.write_text("# Wiki Index\n\n<!-- BEGIN AUTOGENERATED COVERAGE -->\nno end marker\n", encoding="utf-8")
    res_unpaired = _run_script(script, "--check")
    assert res_unpaired.returncode != 0


def test_wiki_index_coverage_section_at_eof_supported(tmp_path: Path):
    script = _stage_script(tmp_path, "update_wiki_index.py")
    idx = _seed_wiki_repo(
        tmp_path,
        [["AAA-1900-2025", "draft", "Europe"]],
        "# Wiki Index\n\n## Coverage\n\nOld prose with no following section.\n",
    )
    res = _run_script(script)
    assert res.returncode == 0, res.stderr
    text = idx.read_text(encoding="utf-8")
    assert "<!-- BEGIN AUTOGENERATED COVERAGE -->" in text
    assert "<!-- END AUTOGENERATED COVERAGE -->" in text


def test_wiki_index_nan_status_uppercase_dead_link_and_continent_tiebreak(tmp_path: Path):
    script = _stage_script(tmp_path, "update_wiki_index.py")
    idx = _seed_wiki_repo(
        tmp_path,
        [
            ["AAA-1900-2025", "", "Zulu"],
            ["BBB-1900-2025", "draft", "Alpha"],
        ],
        "# Wiki Index\n\n"
        "<!-- BEGIN AUTOGENERATED COVERAGE -->\nold\n<!-- END AUTOGENERATED COVERAGE -->\n\n"
        "- [Alpha](polities/aaa-1900-2025.md) — `AAA-1900-2025`, draft.\n"
        "- [Upper](polities/BBB-1900-2025.md)\n",
    )
    res = _run_script(script, "--check")
    assert res.returncode == 1
    assert "Traceback" not in res.stderr
    assert "BBB-1900-2025.md" in res.stdout

    # Continent tie-breaking is deterministic alphabetical ("Alpha 1 · Zulu 1") regardless of CSV order
    idx.write_text(
        "# Wiki Index\n\n<!-- BEGIN AUTOGENERATED COVERAGE -->\nold\n<!-- END AUTOGENERATED COVERAGE -->\n",
        encoding="utf-8",
    )
    assert _run_script(script).returncode == 0
    assert "**By continent:** Alpha 1 · Zulu 1" in idx.read_text(encoding="utf-8")


def test_wiki_index_atomic_write_cleans_temp_on_failure(tmp_path: Path, monkeypatch):
    mod = _import_fresh("update_wiki_index.py")
    idx = _seed_wiki_repo(
        tmp_path,
        [["AAA-1900-2025", "draft", "Europe"]],
        "# Wiki Index\n\n<!-- BEGIN AUTOGENERATED COVERAGE -->\nold\n<!-- END AUTOGENERATED COVERAGE -->\n",
    )
    original = idx.read_text(encoding="utf-8")
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "INDEX", str(idx))
    monkeypatch.setattr(mod, "CSV", str(tmp_path / "data/final/polities_database.csv"))

    def boom(src, dst):
        raise OSError("wiki replace fail")

    monkeypatch.setattr(mod.os, "replace", boom)
    with pytest.raises(OSError, match="wiki replace fail"):
        mod.main([])
    assert idx.read_text(encoding="utf-8") == original
    assert list(idx.parent.glob("*.tmp")) == []


def test_wiki_index_wrapped_entries_detected_in_check(tmp_path: Path):
    script = _stage_script(tmp_path, "update_wiki_index.py")
    idx = _seed_wiki_repo(
        tmp_path,
        [
            ["AAA-1900-2025", "superseded", "Europe"],
            ["BBB-1900-2025", "retired", "Europe"],
            ["CCC-1900-2025", "reviewed", "Europe"],
        ],
        "# Wiki Index\n\n"
        "<!-- BEGIN AUTOGENERATED COVERAGE -->\nold\n<!-- END AUTOGENERATED COVERAGE -->\n\n"
        "- [Alpha](polities/aaa-1900-2025.md) —\n"
        "  `AAA-1900-2025`, superseded, 2 open questions.\n"
        "- [Beta](polities/bbb-1900-2025.md)\n"
        "  — `BBB-1900-2025`, retired.\n"
        "- [Gamma](polities/ccc-1900-2025.md) — `CCC-1900-2025`,\n"
        "  reviewed, 1 OQ.\n",
    )
    # Sync coverage table first so --check isolates curated-entry status drift.
    assert _run_script(script).returncode == 0
    assert _run_script(script, "--check").returncode == 0

    drifted_text = (
        idx.read_text(encoding="utf-8")
        .replace("`AAA-1900-2025`, superseded", "`AAA-1900-2025`, draft")
        .replace("`BBB-1900-2025`, retired", "`BBB-1900-2025`, draft")
        .replace("`CCC-1900-2025`,\n  reviewed", "`CCC-1900-2025`,\n  draft")
    )
    idx.write_text(drifted_text, encoding="utf-8")

    res = _run_script(script, "--check")
    assert res.returncode == 1
    assert "AAA-1900-2025: index says 'draft', database says 'superseded'" in res.stdout
    assert "BBB-1900-2025: index says 'draft', database says 'retired'" in res.stdout
    assert "CCC-1900-2025: index says 'draft', database says 'reviewed'" in res.stdout


def test_wiki_index_wrapped_entries_rewrite_preserves_line_wraps(tmp_path: Path):
    script = _stage_script(tmp_path, "update_wiki_index.py")
    idx = _seed_wiki_repo(
        tmp_path,
        [
            ["AAA-1900-2025", "superseded", "Europe"],
            ["BBB-1900-2025", "retired", "Europe"],
            ["CCC-1900-2025", "reviewed", "Europe"],
        ],
        "# Wiki Index\n\n"
        "<!-- BEGIN AUTOGENERATED COVERAGE -->\nold\n<!-- END AUTOGENERATED COVERAGE -->\n\n"
        "- [Alpha](polities/aaa-1900-2025.md) —\n"
        "  `AAA-1900-2025`, draft, 2 open questions. Prose stays intact.\n"
        "- [Beta](polities/bbb-1900-2025.md)\n"
        "  — `BBB-1900-2025`, draft. Trailing sentence.\n"
        "- [Gamma](polities/ccc-1900-2025.md) — `CCC-1900-2025`,\n"
        "  draft, 1 OQ.\n",
    )
    res = _run_script(script)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "status tokens rewritten: 3" in res.stdout

    rewritten = idx.read_text(encoding="utf-8")
    assert (
        "- [Alpha](polities/aaa-1900-2025.md) —\n"
        "  `AAA-1900-2025`, superseded, 2 open questions. Prose stays intact.\n"
    ) in rewritten
    assert (
        "- [Beta](polities/bbb-1900-2025.md)\n"
        "  — `BBB-1900-2025`, retired. Trailing sentence.\n"
    ) in rewritten
    assert (
        "- [Gamma](polities/ccc-1900-2025.md) — `CCC-1900-2025`,\n"
        "  reviewed, 1 OQ.\n"
    ) in rewritten
    assert _run_script(script, "--check").returncode == 0


def test_wiki_index_wrapped_entry_unknown_code_and_slug_mismatch_detected(tmp_path: Path):
    script = _stage_script(tmp_path, "update_wiki_index.py")
    idx = _seed_wiki_repo(
        tmp_path,
        [["HUN-1918-1920", "draft", "Europe"]],
        "# Wiki Index\n\n"
        "<!-- BEGIN AUTOGENERATED COVERAGE -->\nold\n<!-- END AUTOGENERATED COVERAGE -->\n\n"
        "- [Hungary (1918-1920)](polities/hun-1918-1920.md) —\n"
        "  `HUN-1918-1920`, draft, 1 open question.\n",
    )
    assert _run_script(script).returncode == 0

    broken = idx.read_text(encoding="utf-8").replace("`HUN-1918-1920`", "`HUN-1918-1919`")
    idx.write_text(broken, encoding="utf-8")

    res_chk = _run_script(script, "--check")
    assert res_chk.returncode == 1
    assert "HUN-1918-1919 is not in the database (index links hun-1918-1920.md)" in res_chk.stdout
    assert "HUN-1918-1919 does not match its own link hun-1918-1920.md" in res_chk.stdout

    res_write = _run_script(script)
    assert res_write.returncode == 1
    assert "NOT fixed automatically" in res_write.stdout
    assert "`HUN-1918-1919`, draft, 1 open question." in idx.read_text(encoding="utf-8")


# ===========================================================================
# 9. scripts/structural_change_check.py
# ===========================================================================


def _seed_structural_repo(tmp_path: Path, matched_rows: list[dict], db_rows: list[list[object]]):
    state = tmp_path / "pipelines/polity-autoimprove/state"
    state.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(
        matched_rows,
        columns=["country", "iso3c", "whep_code"],
    )
    df.to_parquet(state / "matched_rows.parquet", index=False)
    _write_csv(
        tmp_path / "data/final/polities_database.csv",
        ["polity_code", "polity_name", "wiki_status", "polygon_area_km2"],
        db_rows,
    )
    return state


def test_structural_import_safe_without_side_effects():
    mod = _import_fresh("structural_change_check.py")
    assert callable(getattr(mod, "main", None))


def test_structural_snapshot_empty_parquet_no_zero_division(tmp_path: Path):
    script = _stage_script(tmp_path, "structural_change_check.py")
    _seed_structural_repo(tmp_path, [], [["AAA-1900-2025", "Alpha", "draft", "12345.6"]])
    res = _run_script(script, "--snapshot", "--no-rematch")
    assert res.returncode == 0, res.stderr
    assert "ZeroDivisionError" not in res.stderr


def test_structural_compare_tab_in_country_label_no_unpack_crash(tmp_path: Path):
    script = _stage_script(tmp_path, "structural_change_check.py")
    state = _seed_structural_repo(
        tmp_path,
        [{"country": "Alpha\tNorth", "iso3c": "AAA", "whep_code": "AAA-1900-2025"}],
        [["AAA-1900-2025", "Alpha", "draft", "12345.6"]],
    )
    assert _run_script(script, "--snapshot", "--no-rematch").returncode == 0

    # Orphan the tabbed country label
    pd.DataFrame(
        [{"country": "Alpha\tNorth", "iso3c": "AAA", "whep_code": None}],
        columns=["country", "iso3c", "whep_code"],
    ).to_parquet(state / "matched_rows.parquet", index=False)
    res = _run_script(script, "--compare", "--no-rematch", "--skip-checks")
    assert res.returncode == 1
    assert "Traceback" not in res.stderr
    assert "Alpha\\tNorth" in res.stdout


def test_structural_corrupt_snapshot_negative_top_and_empty_whep_code(tmp_path: Path):
    script = _stage_script(tmp_path, "structural_change_check.py")
    state = _seed_structural_repo(
        tmp_path,
        [
            {"country": "Alpha", "iso3c": "AAA", "whep_code": "AAA-1900-2025"},
            {"country": "BlankCode", "iso3c": "BBB", "whep_code": ""},
        ],
        [
            ["AAA-1900-2025", "Alpha", "draft", "12345.6"],
            ["RET-1900-1950", "Retired", " retired ", "1000000"],
        ],
    )
    # Negative --top rejected
    res_neg = _run_script(script, "--snapshot", "--no-rematch", "--top", "-1")
    assert res_neg.returncode != 0

    # Empty string whep_code must not be counted as matched
    res_snap = _run_script(script, "--snapshot", "--no-rematch")
    assert res_snap.returncode == 0, res_snap.stderr
    snap = json.loads((state / "structural_snapshot.json").read_text(encoding="utf-8"))
    assert snap["matched_rows"] == 1
    assert "" not in snap["per_polity"]

    # Corrupt snapshot JSON fails cleanly without raw traceback
    (state / "structural_snapshot.json").write_text("{not valid json", encoding="utf-8")
    res_corrupt = _run_script(script, "--compare", "--no-rematch", "--skip-checks")
    assert res_corrupt.returncode != 0
    assert "Traceback" not in res_corrupt.stderr


def test_structural_compare_detects_drop_and_passes_when_unchanged(tmp_path: Path):
    script = _stage_script(tmp_path, "structural_change_check.py")
    state = _seed_structural_repo(
        tmp_path,
        [
            {"country": "Alpha", "iso3c": "AAA", "whep_code": "AAA-1900-2025"},
            {"country": "Beta", "iso3c": "BBB", "whep_code": "BBB-1900-2025"},
        ],
        [
            ["AAA-1900-2025", "Alpha", "draft", "12345.6"],
            ["BBB-1900-2025", "Beta", "draft", "23456.7"],
        ],
    )
    assert _run_script(script, "--snapshot", "--no-rematch").returncode == 0
    res_same = _run_script(script, "--compare", "--no-rematch", "--skip-checks")
    assert res_same.returncode == 0, res_same.stdout + res_same.stderr

    # Orphan Beta
    pd.DataFrame(
        [
            {"country": "Alpha", "iso3c": "AAA", "whep_code": "AAA-1900-2025"},
            {"country": "Beta", "iso3c": "BBB", "whep_code": None},
        ],
        columns=["country", "iso3c", "whep_code"],
    ).to_parquet(state / "matched_rows.parquet", index=False)
    res_drop = _run_script(script, "--compare", "--no-rematch", "--skip-checks")
    assert res_drop.returncode == 1
    assert "DROPPED" in res_drop.stdout
