"""Offline unit tests for wiki/citation/CI-guard validators and source geometry builders."""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import geopandas as gpd
import pytest
from osgeo import ogr, osr
from shapely.geometry import GeometryCollection, LineString, Polygon

ogr.UseExceptions()
osr.UseExceptions()

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"


def _copy_script(tmp_path: Path, script_name: str) -> Path:
    scripts_out = tmp_path / "scripts"
    scripts_out.mkdir(parents=True, exist_ok=True)
    common_src = SCRIPTS_DIR / "_common.py"
    if common_src.exists():
        shutil.copy2(common_src, scripts_out / "_common.py")
    dst = scripts_out / script_name
    shutil.copy2(SCRIPTS_DIR / script_name, dst)
    return dst


def _run_script(
    script_path: Path,
    args: list[str] | None = None,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    run_env = os.environ.copy()
    run_env.pop("WHEP_CI_SKIP_LOG", None)
    if env:
        run_env.update(env)
    return subprocess.run(
        [sys.executable, str(script_path), *(args or [])],
        capture_output=True,
        text=True,
        env=run_env,
        check=False,
    )


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _write(path: Path, content: str, newline: str | None = None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if newline is None:
        path.write_text(content, encoding="utf-8")
    else:
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(content.replace("\n", newline))
    return path


# ---------------------------------------------------------------------------
# 1. scripts/validate_citations.py
# ---------------------------------------------------------------------------


def test_validate_citations_rejects_template_source(tmp_path: Path) -> None:
    script = _copy_script(tmp_path, "validate_citations.py")
    _write(tmp_path / "wiki/sources/_template.md", "# Template\n\n## Overview\n")
    _write(tmp_path / "wiki/sources/real-src.md", "# Real\n\n## Section\n")
    _write(
        tmp_path / "wiki/polities/aaa-1900-2000.md",
        "# AAA\n\nSee [tpl](../sources/_template.md#overview).\n",
    )
    proc = _run_script(script)
    assert proc.returncode != 0, proc.stdout + proc.stderr
    assert "_template.md" in proc.stdout


def test_validate_citations_ignores_frontmatter_and_fenced_code_headings(
    tmp_path: Path,
) -> None:
    script = _copy_script(tmp_path, "validate_citations.py")
    _write(
        tmp_path / "wiki/sources/src-a.md",
        "---\n"
        "# fake-fm-heading\n"
        "title: Source A\n"
        "---\n\n"
        "# Real Heading\n\n"
        "```markdown\n"
        "## fake-code-heading\n"
        "```\n\n"
        "~~~\n"
        "## fake-tilde-heading\n"
        "~~~\n",
    )
    _write(
        tmp_path / "wiki/polities/aaa-1900-2000.md",
        "# AAA\n\n"
        "[a](../sources/src-a.md#fake-fm-heading)\n"
        "[b](../sources/src-a.md#fake-code-heading)\n"
        "[c](../sources/src-a.md#fake-tilde-heading)\n",
    )
    proc = _run_script(script)
    assert proc.returncode != 0, proc.stdout + proc.stderr
    assert "fake-fm-heading" in proc.stdout
    assert "fake-code-heading" in proc.stdout
    assert "fake-tilde-heading" in proc.stdout


def test_validate_citations_rejects_malformed_source_links(tmp_path: Path) -> None:
    script = _copy_script(tmp_path, "validate_citations.py")
    _write(tmp_path / "wiki/sources/real-src.md", "# Real\n\n## Valid\n")
    _write(
        tmp_path / "wiki/polities/aaa-1900-2000.md",
        "# AAA\n\n"
        "Empty anchor: [a](../sources/real-src.md#)\n"
        "Missing ext: [b](../sources/real-src)\n",
    )
    proc = _run_script(script)
    assert proc.returncode != 0, proc.stdout + proc.stderr


def test_validate_citations_fails_on_empty_sources_or_polities(tmp_path: Path) -> None:
    script = _copy_script(tmp_path, "validate_citations.py")
    (tmp_path / "wiki/sources").mkdir(parents=True)
    (tmp_path / "wiki/polities").mkdir(parents=True)
    proc = _run_script(script)
    assert proc.returncode != 0, proc.stdout + proc.stderr


def test_validate_citations_importable_without_side_effects() -> None:
    proc = subprocess.run(
        [
            sys.executable,
            "-c",
            f"import sys; sys.path.insert(0, {str(SCRIPTS_DIR)!r}); "
            "import validate_citations; assert callable(validate_citations.anchors_for)",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "PASS:" not in proc.stdout and "FAIL:" not in proc.stdout


# ---------------------------------------------------------------------------
# 2. scripts/validate_declared_sources.py
# ---------------------------------------------------------------------------


def _setup_declared_sources_repo(tmp_path: Path) -> Path:
    script = _copy_script(tmp_path, "validate_declared_sources.py")
    _write(tmp_path / "scripts/sources.yaml", "sources:\n  cshapes-2.0: {}\n")
    _write(tmp_path / "wiki/sources/real-src.md", "# Real\n")
    _write(
        tmp_path / "pipelines/polity-autoimprove/state/territory_basis.csv",
        "polity_code,layerb_data_rows\nAAA-1900-2000,10\n",
    )
    return script


def test_declared_sources_ignores_body_sources_line(tmp_path: Path) -> None:
    script = _setup_declared_sources_repo(tmp_path)
    _write(
        tmp_path / "wiki/polities/aaa-1900-2000.md",
        "---\n"
        "polity_code: AAA-1900-2000\n"
        "polygon_source: cshapes-2.0\n"
        "---\n\n"
        "# AAA\n\n"
        "Example YAML in body:\n"
        "sources: [real-src]\n",
    )
    proc = _run_script(script)
    assert proc.returncode != 0, proc.stdout + proc.stderr
    assert "AAA-1900-2000" in proc.stdout


def test_declared_sources_handles_yaml_comments_multiline_and_crlf(
    tmp_path: Path,
) -> None:
    script = _setup_declared_sources_repo(tmp_path)
    _write(
        tmp_path / "wiki/polities/aaa-1900-2000.md",
        "---\n"
        "polity_code: AAA-1900-2000\n"
        "polygon_source: cshapes-2.0\n"
        "sources: [unreg-inline] # trailing comment\n"
        "---\n\n# AAA\n",
    )
    _write(
        tmp_path / "wiki/polities/bbb-1900-2000.md",
        "---\n"
        "polity_code: BBB-1900-2000\n"
        "polygon_source: none\n"
        "sources:\n"
        "  - unreg-block # block comment\n"
        "---\n\n# BBB\n",
        newline="\r\n",
    )
    _write(
        tmp_path / "wiki/polities/ccc-1900-2000.md",
        "---\n"
        "polity_code: CCC-1900-2000\n"
        "polygon_source: none\n"
        "sources: [\n"
        "  unreg-multi\n"
        "]\n"
        "---\n\n# CCC\n",
    )
    proc = _run_script(script)
    assert proc.returncode != 0, proc.stdout + proc.stderr
    assert "unreg-inline" in proc.stdout
    assert "unreg-block" in proc.stdout
    assert "unreg-multi" in proc.stdout


def test_declared_sources_arm_d_handles_quoted_commented_and_dashes(
    tmp_path: Path,
) -> None:
    script = _setup_declared_sources_repo(tmp_path)
    # Valid page with quoted polygon_source and inline comment
    _write(
        tmp_path / "wiki/polities/aaa-1900-2000.md",
        "---\n"
        "polity_code: AAA-1900-2000\n"
        'polygon_source: "cshapes-2.0" # comment\n'
        "sources: [real-src]\n"
        "---\n\n# AAA\n",
    )
    proc_ok = _run_script(script)
    assert proc_ok.returncode == 0, proc_ok.stdout + proc_ok.stderr

    # Invalid page whose polygon_source sits after a frontmatter value containing `---`
    _write(
        tmp_path / "wiki/polities/bbb-1900-2000.md",
        "---\n"
        "polity_code: BBB-1900-2000\n"
        'polygon_notes: "border---note"\n'
        "polygon_source: bogus-slug\n"
        "sources: [real-src]\n"
        "---\n\n# BBB\n",
    )
    proc_bad = _run_script(script)
    assert proc_bad.returncode != 0, proc_bad.stdout + proc_bad.stderr
    assert "bogus-slug" in proc_bad.stdout


def test_declared_sources_rejects_broken_yaml_frontmatter(tmp_path: Path) -> None:
    script = _setup_declared_sources_repo(tmp_path)
    _write(
        tmp_path / "wiki/polities/aaa-1900-2000.md",
        "---\n"
        "polity_code: AAA-1900-2000\n"
        "sources: [real-src\n"
        "---\n\n# AAA\n[cite](../sources/real-src.md#top)\n",
    )
    proc = _run_script(script)
    assert proc.returncode != 0, proc.stdout + proc.stderr


# ---------------------------------------------------------------------------
# 3. scripts/validate_page_depth.py
# ---------------------------------------------------------------------------


def test_page_depth_no_zero_division_when_zero_receiving_rows(tmp_path: Path) -> None:
    script = _copy_script(tmp_path, "validate_page_depth.py")
    _write(
        tmp_path / "pipelines/polity-autoimprove/state/territory_basis.csv",
        "polity_code,layerb_data_rows\nAAA-1900-2000,0\n",
    )
    _write(tmp_path / "wiki/polities/aaa-1900-2000.md", "# AAA\n")
    proc = _run_script(script)
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "ZeroDivisionError" not in proc.stderr


def test_page_depth_missing_baselined_page_reported_stale_not_graduated(
    tmp_path: Path,
) -> None:
    script = _copy_script(tmp_path, "validate_page_depth.py")
    _write(
        tmp_path / "pipelines/polity-autoimprove/state/territory_basis.csv",
        "polity_code,layerb_data_rows\nAAA-1900-2000,100\nBBB-1900-2000,50\n",
    )
    _write(
        tmp_path / "wiki/polities/aaa-1900-2000.md",
        "# AAA\n" + ("x" * 3000) + "\n[s](../sources/a.md#x)\n",
    )
    # BBB-1900-2000 is baselined and still receives data, but its page was deleted.
    _write(tmp_path / "scripts/validate_page_depth_baseline.txt", "BBB-1900-2000\n")
    proc = _run_script(script)
    assert proc.returncode != 0, proc.stdout + proc.stderr
    assert "BASELINED PAGES THAT ARE NO LONGER STUBS: 0" in proc.stdout
    assert "page missing" in proc.stdout
    assert "0 graduated, 1 stale" in proc.stdout


# ---------------------------------------------------------------------------
# 4. scripts/validate_references.py
# ---------------------------------------------------------------------------


def _setup_references_repo(
    tmp_path: Path,
    builder_src: str | None = None,
    csv_rows: str | None = None,
) -> Path:
    script = _copy_script(tmp_path, "validate_references.py")
    if builder_src is None:
        builder_src = (
            'CSV_COLUMN_TO_FM_KEY = {\n'
            '    "polity_code": "polity_code",\n'
            '    "polity_name": "polity_name",\n'
            '    "start_year": "start_year",\n'
            '    "end_year": "end_year",\n'
            '    "wiki_status": "status",\n'
            '    "predecessor": "predecessor",\n'
            '    "successor": "successor",\n'
            '}\n'
        )
    _write(tmp_path / "scripts/build_database.py", builder_src)
    if csv_rows is None:
        csv_rows = "polity_code,wiki_status\nAAA-1900-2000,draft\n"
    _write(tmp_path / "data/final/polities_database.csv", csv_rows)
    return script


def test_references_split_page_trailing_ws_and_eof_frontmatter(tmp_path: Path) -> None:
    script = _setup_references_repo(
        tmp_path,
        csv_rows="polity_code,wiki_status\nAAA-1900-2000,draft\nBBB-1900-2000,draft\n",
    )
    # Trailing spaces after opening/closing `---` delimiter
    _write(
        tmp_path / "wiki/polities/aaa-1900-2000.md",
        "---  \n"
        "polity_code: AAA-1900-2000\n"
        "unknown_ws_key: 1\n"
        "---  \n\n# AAA\n",
    )
    # Closing `---` right at EOF with no trailing newline
    _write(
        tmp_path / "wiki/polities/bbb-1900-2000.md",
        "---\n"
        "polity_code: BBB-1900-2000\n"
        "unknown_eof_key: 1\n"
        "---",
    )
    proc = _run_script(script)
    assert proc.returncode != 0, proc.stdout + proc.stderr
    assert "unknown_ws_key" in proc.stdout
    assert "unknown_eof_key" in proc.stdout


def test_references_rejects_malformed_yaml_frontmatter(tmp_path: Path) -> None:
    script = _setup_references_repo(tmp_path)
    _write(
        tmp_path / "wiki/polities/aaa-1900-2000.md",
        "---\npolity_code: [unclosed\n---\n\n# AAA\n",
    )
    proc = _run_script(script)
    assert proc.returncode != 0, proc.stdout + proc.stderr


def test_references_body_lines_handles_inline_triple_backticks_and_tildes(
    tmp_path: Path,
) -> None:
    script = _setup_references_repo(tmp_path)
    _write(
        tmp_path / "wiki/polities/aaa-1900-2000.md",
        "---\n"
        "polity_code: AAA-1900-2000\n"
        "start_year: 1900\n"
        "end_year: 2000\n"
        "status: draft\n"
        "---\n\n"
        "# AAA\n\n"
        "```inline_code``` on one line should not hide what follows.\n"
        "Broken link: [ghost](ghost-1900-2000.md)\n\n"
        "~~~\n"
        "[ignored-in-tilde](tilde-1900-2000.md)\n"
        "~~~\n",
    )
    proc = _run_script(script)
    assert proc.returncode != 0, proc.stdout + proc.stderr
    assert "ghost-1900-2000.md" in proc.stdout
    assert "tilde-1900-2000.md" not in proc.stdout


def test_references_builder_key_map_ast_handles_annotations_single_quotes_and_comments(
    tmp_path: Path,
) -> None:
    builder_src = (
        "CSV_COLUMN_TO_FM_KEY: dict[str, str] = {\n"
        "    # note with closing brace }\n"
        "    'polity_code': 'polity_code',\n"
        '    # "commented_key": "commented_key",\n'
        "    'wiki_status': 'status',\n"
        "}\n"
    )
    script = _setup_references_repo(tmp_path, builder_src=builder_src)
    _write(
        tmp_path / "wiki/polities/aaa-1900-2000.md",
        "---\n"
        "polity_code: AAA-1900-2000\n"
        "status: draft\n"
        "commented_key: oops\n"
        "---\n\n# AAA\n",
    )
    proc = _run_script(script)
    assert proc.returncode != 0, proc.stdout + proc.stderr
    assert "commented_key" in proc.stdout
    assert "no longer declares" not in proc.stderr


def test_references_catches_dotslash_and_uppercase_broken_links(tmp_path: Path) -> None:
    script = _setup_references_repo(tmp_path)
    _write(
        tmp_path / "wiki/polities/aaa-1900-2000.md",
        "---\n"
        "polity_code: AAA-1900-2000\n"
        "status: draft\n"
        "---\n\n"
        "# AAA\n\n"
        "See [rel](./missing-rel-1900-2000.md) and [up](MISSING-UP-1900-2000.md).\n",
    )
    proc = _run_script(script)
    assert proc.returncode != 0, proc.stdout + proc.stderr
    assert "missing-rel-1900-2000.md" in proc.stdout
    assert "MISSING-UP-1900-2000.md" in proc.stdout


def test_references_importable_without_side_effects() -> None:
    proc = subprocess.run(
        [
            sys.executable,
            "-c",
            f"import sys; sys.path.insert(0, {str(SCRIPTS_DIR)!r}); "
            "import validate_references; assert callable(validate_references.split_page)",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "PASS:" not in proc.stdout and "FAIL:" not in proc.stdout


# ---------------------------------------------------------------------------
# 5. scripts/validate_coverage_targets.py
# ---------------------------------------------------------------------------


def test_coverage_targets_fails_when_ledger_missing(tmp_path: Path) -> None:
    script = _copy_script(tmp_path, "validate_coverage_targets.py")
    _write(
        tmp_path / "data/final/polities_database.csv",
        "polity_code,wiki_status\nAAA-1900-2000,draft\n",
    )
    proc = _run_script(script)
    assert proc.returncode != 0, proc.stdout + proc.stderr


def test_coverage_targets_fails_cleanly_on_malformed_json_shapes(
    tmp_path: Path,
) -> None:
    script = _copy_script(tmp_path, "validate_coverage_targets.py")
    _write(
        tmp_path / "data/final/polities_database.csv",
        "polity_code,wiki_status\nAAA-1900-2000,draft\n",
    )
    for bad_json in (
        "null",
        '{"segments": null}',
        '["not-a-dict"]',
        '[{"polity_code": 123, "disposition": "matched"}]',
    ):
        _write(
            tmp_path / "pipelines/agent-harness/state/routing_verdicts.csv",
            f'unit_id,coverage_json\nU1,"{bad_json.replace(chr(34), chr(34)*2)}"\n',
        )
        proc = _run_script(script)
        assert proc.returncode == 1, f"bad_json={bad_json}: {proc.stdout}\n{proc.stderr}"
        assert "Traceback" not in proc.stderr


def test_coverage_targets_catches_whitespace_back_cast_without_polity(
    tmp_path: Path,
) -> None:
    script = _copy_script(tmp_path, "validate_coverage_targets.py")
    _write(
        tmp_path / "data/final/polities_database.csv",
        "polity_code,wiki_status\nAAA-1900-2000,draft\n",
    )
    payload = json.dumps(
        [{"start_year": 1900, "end_year": 1910, "disposition": " back_cast ", "polity_code": ""}]
    )
    _write(
        tmp_path / "pipelines/agent-harness/state/routing_verdicts.csv",
        f'unit_id,coverage_json\nU1,"{payload.replace(chr(34), chr(34)*2)}"\n',
    )
    proc = _run_script(script)
    assert proc.returncode != 0, proc.stdout + proc.stderr


def test_coverage_targets_fails_when_poldb_missing_or_ledger_lacks_column(
    tmp_path: Path,
) -> None:
    script = _copy_script(tmp_path, "validate_coverage_targets.py")
    _write(
        tmp_path / "pipelines/agent-harness/state/routing_verdicts.csv",
        "unit_id,other_col\nU1,foo\n",
    )
    proc_missing_db = _run_script(script)
    assert proc_missing_db.returncode == 1
    assert "Traceback" not in proc_missing_db.stderr

    _write(
        tmp_path / "data/final/polities_database.csv",
        "polity_code,wiki_status\nAAA-1900-2000,draft\n",
    )
    proc_missing_col = _run_script(script)
    assert proc_missing_col.returncode == 1, proc_missing_col.stdout + proc_missing_col.stderr


# ---------------------------------------------------------------------------
# 6. scripts/validate_site_outputs.py
# ---------------------------------------------------------------------------


def test_site_outputs_pre1961_completeness_checked_when_no_dead_polities(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sys.path.insert(0, str(SCRIPTS_DIR))
    mod = _load_module("test_vso_1", SCRIPTS_DIR / "validate_site_outputs.py")
    db_csv = _write(
        tmp_path / "data/final/polities_database.csv",
        "polity_code,wiki_status\nUSA-1800-2025,draft\n",
    )
    pre_dir = tmp_path / "site/pre1961"
    pre_dir.mkdir(parents=True)
    monkeypatch.setattr(mod, "DB_CSV", str(db_csv))
    monkeypatch.setattr(mod, "SITE_PRE1961", str(pre_dir))
    problems = mod.dead_codes_in_pre1961()
    assert any("summary_by_polity.json" in p for p in problems), problems


def test_site_outputs_pre1961_no_substring_false_positive_and_strips_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sys.path.insert(0, str(SCRIPTS_DIR))
    mod = _load_module("test_vso_2", SCRIPTS_DIR / "validate_site_outputs.py")
    db_csv = _write(
        tmp_path / "data/final/polities_database.csv",
        "polity_code,wiki_status\n"
        "USA-1800-2025,draft\n"
        "SA-1800-2025, retired \n",
    )
    pre_dir = tmp_path / "site/pre1961"
    _write(pre_dir / "summary_by_polity.json", '{"USA-1800-2025": 1}\n')
    _write(pre_dir / "by_item_index.json", '{"wheat": 1}\n')
    _write(pre_dir / "by_item/wheat.json", '{"USA-1800-2025": 1}\n')
    monkeypatch.setattr(mod, "DB_CSV", str(db_csv))
    monkeypatch.setattr(mod, "SITE_PRE1961", str(pre_dir))

    # Must NOT false-positive on SA-1800-2025 inside USA-1800-2025
    assert mod.dead_codes_in_pre1961() == []

    # Must detect actual dead polity SA-1800-2025 even though wiki_status has whitespace
    _write(pre_dir / "summary_by_polity.json", '{"SA-1800-2025": 1}\n')
    problems = mod.dead_codes_in_pre1961()
    assert any("SA-1800-2025" in p for p in problems), problems


def test_site_outputs_pre1961_catches_missing_by_item_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sys.path.insert(0, str(SCRIPTS_DIR))
    mod = _load_module("test_vso_3", SCRIPTS_DIR / "validate_site_outputs.py")
    db_csv = _write(
        tmp_path / "data/final/polities_database.csv",
        "polity_code,wiki_status\nUSA-1800-2025,draft\nOLD-1800-1900,retired\n",
    )
    pre_dir = tmp_path / "site/pre1961"
    _write(pre_dir / "summary_by_polity.json", '{"USA-1800-2025": 1}\n')
    _write(pre_dir / "by_item_index.json", '{"wheat": 1}\n')
    monkeypatch.setattr(mod, "DB_CSV", str(db_csv))
    monkeypatch.setattr(mod, "SITE_PRE1961", str(pre_dir))
    problems = mod.dead_codes_in_pre1961()
    assert any("by_item" in p for p in problems), problems


def test_site_outputs_check_built_site_catches_duplicate_geojson_features(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sys.path.insert(0, str(SCRIPTS_DIR))
    mod = _load_module("test_vso_4", SCRIPTS_DIR / "validate_site_outputs.py")
    db_csv = _write(
        tmp_path / "data/final/polities_database.csv",
        "polity_code,wiki_status\nAAA-1900-2000,draft\n",
    )
    build_dir = tmp_path / "build"
    _write(build_dir / "polities.csv", "polity_code,wiki_status\nAAA-1900-2000,draft\n")
    dup_geo = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"polity_code": "AAA-1900-2000", "wiki_status": "draft"},
                "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]},
            },
            {
                "type": "Feature",
                "properties": {"polity_code": "AAA-1900-2000", "wiki_status": "draft"},
                "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]},
            },
        ],
    }
    _write(build_dir / "polities.geojson", json.dumps(dup_geo))
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "DB_CSV", str(db_csv))
    monkeypatch.setattr(mod, "live_with_geometry", lambda: {"AAA-1900-2000"})
    problems = mod.check_built_site(str(build_dir))
    assert any("duplicate" in p.lower() and "AAA-1900-2000" in p for p in problems), problems


# ---------------------------------------------------------------------------
# 7. scripts/validate_ci_skips.py
# ---------------------------------------------------------------------------


def test_ci_skips_scans_nested_scripts_recursively(tmp_path: Path) -> None:
    script = _copy_script(tmp_path, "validate_ci_skips.py")
    token = "SKIP-IN" + "-CI:"
    _write(tmp_path / "scripts/nested/secret_skip.py", f'print("{token} hidden")\n')
    proc = _run_script(script)
    assert proc.returncode != 0, proc.stdout + proc.stderr
    assert "secret_skip.py" in proc.stdout


def test_ci_skips_catches_split_and_concatenated_token_literals(tmp_path: Path) -> None:
    script = _copy_script(tmp_path, "validate_ci_skips.py")
    _write(tmp_path / "scripts/sneaky_implicit.py", 'print("SKIP-IN" "-CI: split")\n')
    _write(tmp_path / "scripts/sneaky_concat.py", 'print("SKIP-IN" + "-CI: concat")\n')
    proc = _run_script(script)
    assert proc.returncode != 0, proc.stdout + proc.stderr
    assert "sneaky_implicit.py" in proc.stdout
    assert "sneaky_concat.py" in proc.stdout


def test_ci_skips_ignores_token_in_comments_and_docstrings(tmp_path: Path) -> None:
    script = _copy_script(tmp_path, "validate_ci_skips.py")
    token = "SKIP-IN" + "-CI:"
    _write(
        tmp_path / "scripts/doc_only.py",
        f'"""Documents the {token} token."""\n'
        f"# Do not emit {token} from this script.\n"
        "x = 1\n",
    )
    proc = _run_script(script)
    assert proc.returncode == 0, proc.stdout + proc.stderr


# ---------------------------------------------------------------------------
# 8. scripts/validate_atomic_state_writes.py
# ---------------------------------------------------------------------------


def _setup_atomic_repo(tmp_path: Path, n_filler_writes: int = 40) -> Path:
    script = _copy_script(tmp_path, "validate_atomic_state_writes.py")
    _write(
        tmp_path / "pipelines/polity-autoimprove/atomic.py",
        '"""Protects applied_aliases.csv and source_conventions.csv."""\n',
    )
    if n_filler_writes > 0:
        lines = [f'open("out_{i}.csv", "w").close()' for i in range(n_filler_writes)]
        _write(tmp_path / "pipelines/filler.py", "\n".join(lines) + "\n")
    return script


def test_atomic_writes_check_c_counts_atomic_and_temp_writes(tmp_path: Path) -> None:
    script = _setup_atomic_repo(tmp_path, n_filler_writes=10)
    # 15 temp-hinted writes + 15 atomic mkstemp writers => 40 total >= MIN_WRITE_SITES (35)
    temp_lines = [f'df.to_csv(tmp_{i})' for i in range(15)]
    _write(tmp_path / "pipelines/temp_writes.py", "\n".join(temp_lines) + "\n")
    mk_funcs = []
    for i in range(15):
        mk_funcs.append(
            f"def write_{i}(dest):\n"
            f"    fd, tmp = tempfile.mkstemp()\n"
            f"    try:\n"
            f"        os.close(fd)\n"
            f"        os.replace(tmp, dest)\n"
            f"    except BaseException:\n"
            f"        os.unlink(tmp)\n"
            f"        raise\n"
        )
    _write(
        tmp_path / "pipelines/atomic_writers.py",
        "import os, tempfile\n" + "\n".join(mk_funcs),
    )
    proc = _run_script(script)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_atomic_writes_catches_pathlib_write_text_write_bytes_and_open(
    tmp_path: Path,
) -> None:
    for case_name, snippet in (
        ("write_text", 'Path("applied_aliases.csv").write_text(data)\n'),
        ("write_bytes", 'Path("applied_aliases.csv").write_bytes(b"abc")\n'),
        ("path_open", 'Path("applied_aliases.csv").open("w")\n'),
        ("open_kw_file", 'open(file="applied_aliases.csv", mode="w")\n'),
    ):
        case_dir = tmp_path / case_name
        script = _setup_atomic_repo(case_dir)
        _write(case_dir / "pipelines/offender.py", f"from pathlib import Path\n{snippet}")
        proc = _run_script(script)
        assert proc.returncode != 0, f"{case_name} passed silently:\n{proc.stdout}\n{proc.stderr}"
        assert "applied_aliases.csv" in proc.stderr


def test_atomic_writes_handles_non_string_open_mode_without_crashing(
    tmp_path: Path,
) -> None:
    script = _setup_atomic_repo(tmp_path)
    _write(tmp_path / "pipelines/os_open.py", 'import os\nos.open("foo.txt", 1)\n')
    proc = _run_script(script)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "TypeError" not in proc.stderr


def test_atomic_writes_resolves_wrapped_and_annotated_constants(tmp_path: Path) -> None:
    script = _setup_atomic_repo(tmp_path)
    _write(
        tmp_path / "pipelines/wrapped.py",
        "import os\n"
        "from pathlib import Path\n"
        'PA: str = os.path.join("state", "applied_aliases.csv")\n'
        'open(str(PA), "w").close()\n',
    )
    proc = _run_script(script)
    assert proc.returncode != 0, proc.stdout + proc.stderr
    assert "applied_aliases.csv" in proc.stderr


def test_atomic_writes_scans_nested_scripts_recursively(tmp_path: Path) -> None:
    script = _setup_atomic_repo(tmp_path)
    _write(
        tmp_path / "scripts/nested/offender.py",
        'open("source_conventions.csv", "w").close()\n',
    )
    proc = _run_script(script)
    assert proc.returncode != 0, proc.stdout + proc.stderr
    assert "source_conventions.csv" in proc.stderr


def test_atomic_writes_check_d_catches_module_level_and_fake_unlink_mkstemp(
    tmp_path: Path,
) -> None:
    # (i) Module-level mkstemp with no cleanup
    d1 = tmp_path / "mod_level"
    s1 = _setup_atomic_repo(d1)
    _write(d1 / "pipelines/top_mkstemp.py", "import tempfile\nfd, tmp = tempfile.mkstemp()\n")
    p1 = _run_script(s1)
    assert p1.returncode != 0, p1.stdout + p1.stderr
    assert "mkstemp" in p1.stderr

    # (ii) Function with mkstemp and "unlink" only in a docstring + empty try/except
    d2 = tmp_path / "fake_unlink"
    s2 = _setup_atomic_repo(d2)
    _write(
        d2 / "pipelines/fake_unlink.py",
        "import tempfile\n"
        "def bad_writer():\n"
        '    """TODO: unlink temp file on error."""\n'
        "    fd, tmp = tempfile.mkstemp()\n"
        "    try:\n"
        "        pass\n"
        "    except Exception:\n"
        "        raise\n",
    )
    p2 = _run_script(s2)
    assert p2.returncode != 0, p2.stdout + p2.stderr
    assert "bad_writer" in p2.stderr

    # (iii) Function mentioning "mkstemp" only as a string literal must NOT be flagged
    d3 = tmp_path / "literal_only"
    s3 = _setup_atomic_repo(d3)
    p_base = _run_script(s3)
    assert p_base.returncode == 0, p_base.stdout + p_base.stderr
    base_line = next(
        line for line in p_base.stdout.splitlines() if line.startswith("D. mkstemp writers:")
    )
    _write(
        d3 / "pipelines/doc_mkstemp.py",
        'def inspect():\n    return "mkstemp"\n',
    )
    p3 = _run_script(s3)
    assert p3.returncode == 0, p3.stdout + p3.stderr
    assert base_line in p3.stdout


# ---------------------------------------------------------------------------
# 9. scripts/validate_layer_b_column_guard.py
# ---------------------------------------------------------------------------


def _setup_layer_b_repo(tmp_path: Path) -> Path:
    script = _copy_script(tmp_path, "validate_layer_b_column_guard.py")
    _write(
        tmp_path / "data/final/polities_database.csv",
        "polity_code,wiki_status\nAAA-1900-2000,draft\n",
    )
    _write(
        tmp_path / "pipelines/polity-autoimprove/extdata.py",
        "import os\n"
        "import pandas as pd\n"
        'LAYER_B_MISNAMED = {"polity_code": "iso3_lower"}\n'
        'LAYER_B = os.environ.get("WHEP_LAYER_B") or os.environ.get("WHEP_LAYERB") or "consolidated_layer_b.parquet"\n'
        "def polity_codes_from_database():\n"
        "    return {'AAA-1900-2000'}\n"
        "def rename_layer_b_misnamed(df, polity_codes=None):\n"
        "    return df.rename(columns=LAYER_B_MISNAMED)\n"
        "def load_layer_b(path=None, polity_codes=None):\n"
        "    p = path or LAYER_B\n"
        "    if polity_codes is None:\n"
        "        polity_codes = polity_codes_from_database()\n"
        "    return rename_layer_b_misnamed(pd.read_parquet(p), polity_codes=polity_codes)\n",
    )
    return script


def test_layer_b_guard_catches_getenv_and_environ_subscript_env_splits(
    tmp_path: Path,
) -> None:
    for case_name, expr in (
        ("getenv", 'os.getenv("WHEP_LAYERB")'),
        ("subscript", 'os.environ["WHEP_LAYER_B"]'),
    ):
        case_dir = tmp_path / case_name
        script = _setup_layer_b_repo(case_dir)
        _write(case_dir / "pipelines/split_reader.py", f"import os\nP = {expr}\n")
        proc = _run_script(script)
        assert proc.returncode != 0, f"{case_name} passed silently:\n{proc.stdout}\n{proc.stderr}"
        assert "reads only" in proc.stdout


def test_layer_b_guard_catches_whep_layer_b_spelling_without_rename(
    tmp_path: Path,
) -> None:
    script = _setup_layer_b_repo(tmp_path)
    _write(
        tmp_path / "pipelines/reader_underscore.py",
        "import os, pandas as pd\n"
        'P = os.environ.get("WHEP_LAYER_B")\n'
        "df = pd.read_parquet(P)\n",
    )
    proc = _run_script(script)
    assert proc.returncode != 0, proc.stdout + proc.stderr
    assert "never renames" in proc.stdout


def test_layer_b_guard_catches_wrapped_and_kwarg_read_parquet(tmp_path: Path) -> None:
    for case_name, call in (
        ("str_wrap", "pd.read_parquet(str(LB))"),
        ("kwarg_path", "pd.read_parquet(path=LB)"),
        ("pyarrow_table", "pq.read_table(LB)"),
    ):
        case_dir = tmp_path / case_name
        script = _setup_layer_b_repo(case_dir)
        _write(
            case_dir / "pipelines/reader.py",
            "import os, pandas as pd\n"
            'LB = os.environ.get("WHEP_LAYER_B") or os.environ.get("WHEP_LAYERB")\n'
            f"df = {call}\n",
        )
        proc = _run_script(script)
        assert proc.returncode != 0, f"{case_name} passed silently:\n{proc.stdout}\n{proc.stderr}"
        assert "never renames" in proc.stdout


def test_layer_b_guard_ignores_commented_out_guard_token(tmp_path: Path) -> None:
    script = _setup_layer_b_repo(tmp_path)
    _write(
        tmp_path / "pipelines/commented_guard.py",
        "import os, pandas as pd\n"
        'LB = os.environ.get("WHEP_LAYER_B") or os.environ.get("WHEP_LAYERB")\n'
        "df = pd.read_parquet(LB)\n"
        "# df = rename_layer_b_misnamed(df)\n",
    )
    proc = _run_script(script)
    assert proc.returncode != 0, proc.stdout + proc.stderr
    assert "never renames" in proc.stdout


def test_layer_b_guard_fails_when_load_layer_b_or_csv_missing(tmp_path: Path) -> None:
    d1 = tmp_path / "no_loader"
    s1 = _setup_layer_b_repo(d1)
    _write(
        d1 / "pipelines/polity-autoimprove/extdata.py",
        "import os, pandas as pd\n"
        'LAYER_B_MISNAMED = {"polity_code": "iso3_lower"}\n'
        'LAYER_B = os.environ.get("WHEP_LAYER_B") or os.environ.get("WHEP_LAYERB") or "consolidated_layer_b.parquet"\n'
        "CODES = polity_codes_from_database()\n"
        "def helper():\n"
        "    return rename_layer_b_misnamed(pd.read_parquet(LAYER_B))\n",
    )
    p1 = _run_script(s1)
    assert p1.returncode != 0, p1.stdout + p1.stderr

    d2 = tmp_path / "no_csv"
    s2 = _setup_layer_b_repo(d2)
    (d2 / "data/final/polities_database.csv").unlink()
    p2 = _run_script(s2)
    assert p2.returncode != 0, p2.stdout + p2.stderr


# ---------------------------------------------------------------------------
# 10. scripts/validate_territory_basis_write_guard.py
# ---------------------------------------------------------------------------


_VALID_TB_BODY = """\
import os, sys
_DEST = "territory_basis.csv"
_VOLATILE = {
    "layerb_data_rows": os.path.join("state", "matched_rows.parquet"),
    "priority_review": os.path.join("state", "territorial_flagged.json"),
}
_missing = [c for c, p in _VOLATILE.items() if not os.path.exists(p)]
if _missing and os.path.exists(_DEST):
    raise SystemExit(1)
out.to_csv(_DEST, index=False)
"""


def test_tb_guard_catches_second_write_via_kwarg_or_open_or_replace(
    tmp_path: Path,
) -> None:
    for case_name, extra_write in (
        ("kwarg_to_csv", "out.to_csv(path_or_buf=_DEST, index=False)\n"),
        ("open_write", 'open(_DEST, "w").close()\n'),
        ("os_replace", "os.replace(tmp, _DEST)\n"),
    ):
        case_dir = tmp_path / case_name
        script = _copy_script(case_dir, "validate_territory_basis_write_guard.py")
        _write(
            case_dir / "pipelines/polity-autoimprove/04_territory_basis.py",
            _VALID_TB_BODY + extra_write,
        )
        proc = _run_script(script)
        assert proc.returncode != 0, f"{case_name} passed silently:\n{proc.stdout}"


def test_tb_guard_catches_commented_out_volatile_entry(tmp_path: Path) -> None:
    script = _copy_script(tmp_path, "validate_territory_basis_write_guard.py")
    _write(
        tmp_path / "pipelines/polity-autoimprove/04_territory_basis.py",
        "import os\n"
        '_DEST = "territory_basis.csv"\n'
        "_VOLATILE = {\n"
        '    # "layerb_data_rows": os.path.join("state", "matched_rows.parquet"),\n'
        '    "priority_review": os.path.join("state", "territorial_flagged.json"),\n'
        "}\n"
        "_missing = []\n"
        "if _missing:\n"
        "    raise SystemExit(1)\n"
        "out.to_csv(_DEST, index=False)\n",
    )
    proc = _run_script(script)
    assert proc.returncode != 0, proc.stdout + proc.stderr


def test_tb_guard_catches_refusal_only_in_else_branch_or_negated_if(
    tmp_path: Path,
) -> None:
    for case_name, guard_block in (
        ("else_branch", "if _missing:\n    pass\nelse:\n    raise SystemExit(1)\n"),
        ("negated_test", "if not _missing:\n    raise SystemExit(1)\n"),
    ):
        case_dir = tmp_path / case_name
        script = _copy_script(case_dir, "validate_territory_basis_write_guard.py")
        _write(
            case_dir / "pipelines/polity-autoimprove/04_territory_basis.py",
            "import os\n"
            '_DEST = "territory_basis.csv"\n'
            "_VOLATILE = {\n"
            '    "layerb_data_rows": "matched_rows.parquet",\n'
            '    "priority_review": "territorial_flagged.json",\n'
            "}\n"
            "_missing = []\n"
            f"{guard_block}"
            "out.to_csv(_DEST, index=False)\n",
        )
        proc = _run_script(script)
        assert proc.returncode != 0, f"{case_name} passed silently:\n{proc.stdout}"


def test_tb_guard_catches_zero_exit_variants(tmp_path: Path) -> None:
    for case_name, exit_stmt in (
        ("empty_systemexit", "raise SystemExit()"),
        ("none_systemexit", "raise SystemExit(None)"),
        ("false_systemexit", "raise SystemExit(False)"),
        ("spaced_zero", "raise SystemExit( 0 )"),
        ("sys_exit_zero", "sys.exit(0)"),
    ):
        case_dir = tmp_path / case_name
        script = _copy_script(case_dir, "validate_territory_basis_write_guard.py")
        _write(
            case_dir / "pipelines/polity-autoimprove/04_territory_basis.py",
            "import os, sys\n"
            '_DEST = "territory_basis.csv"\n'
            "_VOLATILE = {\n"
            '    "layerb_data_rows": "matched_rows.parquet",\n'
            '    "priority_review": "territorial_flagged.json",\n'
            "}\n"
            "_missing = []\n"
            f"if _missing:\n    {exit_stmt}\n"
            "out.to_csv(_DEST, index=False)\n",
        )
        proc = _run_script(script)
        assert proc.returncode != 0, f"{case_name} passed silently:\n{proc.stdout}"


def test_tb_guard_accepts_annotated_volatile_and_sys_exit_nonzero(
    tmp_path: Path,
) -> None:
    script = _copy_script(tmp_path, "validate_territory_basis_write_guard.py")
    _write(
        tmp_path / "pipelines/polity-autoimprove/04_territory_basis.py",
        "import os, sys\n"
        '_DEST = "territory_basis.csv"\n'
        "_VOLATILE: dict[str, str] = {\n"
        '    "layerb_data_rows": "matched_rows.parquet",\n'
        '    "priority_review": "territorial_flagged.json",\n'
        "}\n"
        "_missing = []\n"
        "if _missing:\n"
        "    sys.exit(1)\n"
        "out.to_csv(_DEST, index=False)\n",
    )
    proc = _run_script(script)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_tb_guard_rejects_opt_in_splice_or_nested_conditional_exit(
    tmp_path: Path,
) -> None:
    for case_name, guard_block in (
        (
            "opt_in_splice_block",
            'if "--splice" in sys.argv and _missing:\n    sys.exit(1)\n',
        ),
        (
            "nested_conditional_exit",
            "if _missing:\n    if bad:\n        sys.exit(1)\n",
        ),
    ):
        case_dir = tmp_path / case_name
        script = _copy_script(case_dir, "validate_territory_basis_write_guard.py")
        _write(
            case_dir / "pipelines/polity-autoimprove/04_territory_basis.py",
            "import os, sys\n"
            '_DEST = "territory_basis.csv"\n'
            "_VOLATILE = {\n"
            '    "layerb_data_rows": "matched_rows.parquet",\n'
            '    "priority_review": "territorial_flagged.json",\n'
            "}\n"
            "_missing = []\n"
            f"{guard_block}"
            "out.to_csv(_DEST, index=False)\n",
        )
        proc = _run_script(script)
        assert proc.returncode != 0, f"{case_name} passed silently:\n{proc.stdout}"
        assert "no module-level guard" in proc.stdout


# ---------------------------------------------------------------------------
# 11. scripts/sources/constructed/build.py
# ---------------------------------------------------------------------------


def test_constructed_main_atomic_and_fails_on_builder_error_or_empty_geom(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mod = _load_module("test_constructed_1", SCRIPTS_DIR / "sources/constructed/build.py")
    out_path = tmp_path / "constructed.gpkg"
    out_path.write_bytes(b"PRIOR_GOOD_CONTENT")
    monkeypatch.setattr(mod, "OUT", out_path)

    # Raising builder must fail with exit 1 and leave prior OUT untouched
    monkeypatch.setattr(
        mod,
        "BUILDERS",
        [("AAA-1900-2000", "AAA", lambda: (_ for _ in ()).throw(RuntimeError("boom")), "prov")],
    )
    assert mod.main() == 1
    assert out_path.read_bytes() == b"PRIOR_GOOD_CONTENT"

    # Builder returning None or empty geometry must also fail and keep prior OUT
    empty_poly = ogr.Geometry(ogr.wkbMultiPolygon)
    for bad_fn in (lambda: None, lambda: empty_poly):
        monkeypatch.setattr(
            mod,
            "BUILDERS",
            [("AAA-1900-2000", "AAA", bad_fn, "prov")],
        )
        assert mod.main() == 1
        assert out_path.read_bytes() == b"PRIOR_GOOD_CONTENT"

    # Duplicate polity codes in BUILDERS must fail and keep prior OUT
    sq = ogr.CreateGeometryFromWkt("POLYGON((0 0, 1 0, 1 1, 0 1, 0 0))")
    monkeypatch.setattr(
        mod,
        "BUILDERS",
        [
            ("AAA-1900-2000", "AAA", lambda: sq.Clone(), "prov1"),
            ("AAA-1900-2000", "AAA dup", lambda: sq.Clone(), "prov2"),
        ],
    )
    assert mod.main() == 1
    assert out_path.read_bytes() == b"PRIOR_GOOD_CONTENT"


def test_constructed_union_and_difference_strip_geometrycollection() -> None:
    mod = _load_module("test_constructed_2", SCRIPTS_DIR / "sources/constructed/build.py")
    # Two overlapping polygons plus a touching degenerate edge/collection
    gc = ogr.CreateGeometryFromWkt(
        "GEOMETRYCOLLECTION(POLYGON((0 0, 1 0, 1 1, 0 1, 0 0)), LINESTRING(1 0, 2 0))"
    )
    sub = ogr.CreateGeometryFromWkt("POLYGON((5 5, 6 5, 6 6, 5 6, 5 5))")
    diff = mod._difference(gc, sub)
    assert ogr.GT_Flatten(diff.GetGeometryType()) == ogr.wkbMultiPolygon
    un = mod._union(gc)
    assert ogr.GT_Flatten(un.GetGeometryType()) == ogr.wkbMultiPolygon
    with pytest.raises(ValueError):
        mod._union()


def test_constructed_drop_holes_below_handles_single_polygon() -> None:
    mod = _load_module("test_constructed_3", SCRIPTS_DIR / "sources/constructed/build.py")
    # Single Polygon with one tiny hole (area 0.0001) and one large hole (area 1.0)
    poly = ogr.CreateGeometryFromWkt(
        "POLYGON("
        "(0 0, 10 0, 10 10, 0 10, 0 0),"
        "(1 1, 1.01 1, 1.01 1.01, 1 1.01, 1 1),"
        "(5 5, 6 5, 6 6, 5 6, 5 5)"
        ")"
    )
    cleaned = mod._drop_holes_below(poly, max_deg2=0.01)
    assert ogr.GT_Flatten(cleaned.GetGeometryType()) == ogr.wkbMultiPolygon
    assert cleaned.GetGeometryCount() == 1
    # Exterior ring + 1 retained large hole = 2 rings
    assert cleaned.GetGeometryRef(0).GetGeometryCount() == 2


def test_constructed_keep_parts_within_consistent_empty_for_polygon() -> None:
    mod = _load_module("test_constructed_4", SCRIPTS_DIR / "sources/constructed/build.py")
    poly = ogr.CreateGeometryFromWkt("POLYGON((0 0, 1 0, 1 1, 0 1, 0 0))")
    res = mod._keep_parts_within(poly, 10.0, 10.0, 12.0, 12.0)
    assert res is not None
    assert res.IsEmpty()


def test_constructed_valid_rejects_none_and_empty_and_shifted_south_handles_25d() -> None:
    mod = _load_module("test_constructed_5", SCRIPTS_DIR / "sources/constructed/build.py")
    with pytest.raises(ValueError):
        mod._valid(None, "null-geom")
    with pytest.raises(ValueError):
        mod._valid(ogr.Geometry(ogr.wkbPolygon), "empty-geom")

    poly_z = ogr.CreateGeometryFromWkt("POLYGON Z((10 50 0, 11 50 0, 11 51 0, 10 51 0, 10 50 0))")
    shifted = mod._shifted_south(poly_z, 1.0)
    minx, maxx, miny, maxy = shifted.GetEnvelope()
    assert pytest.approx(miny) == 49.0
    assert pytest.approx(maxy) == 50.0


# ---------------------------------------------------------------------------
# 12. scripts/sources/histogis-1860-habsburg/build.py
# ---------------------------------------------------------------------------


def _write_test_shapefile(
    shp_path: Path,
    features: list[tuple[int, ogr.Geometry | None]],
    with_srs: bool = True,
) -> None:
    shp_path.parent.mkdir(parents=True, exist_ok=True)
    drv = ogr.GetDriverByName("ESRI Shapefile")
    ds = drv.CreateDataSource(str(shp_path))
    srs = None
    if with_srs:
        srs = osr.SpatialReference()
        srs.ImportFromEPSG(3857)
        srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    lyr = ds.CreateLayer("crownlands", srs, ogr.wkbPolygon)
    lyr.CreateField(ogr.FieldDefn("id", ogr.OFTInteger))
    defn = lyr.GetLayerDefn()
    for fid, geom in features:
        feat = ogr.Feature(defn)
        feat.SetField("id", fid)
        if geom is not None:
            feat.SetGeometry(geom)
        lyr.CreateFeature(feat)
    ds = None


def test_histogis_paths_are_repo_relative_not_cwd_dependent() -> None:
    mod = _load_module("test_histogis_1", SCRIPTS_DIR / "sources/histogis-1860-habsburg/build.py")
    assert Path(mod.SHP).is_absolute()
    assert Path(mod.OUT_GPKG).is_absolute()
    assert str(mod.SHP).startswith(str(REPO_ROOT))
    assert str(mod.OUT_GPKG).startswith(str(REPO_ROOT))


def test_histogis_area_km2_not_degrees_divided_by_1e6(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    mod = _load_module("test_histogis_2", SCRIPTS_DIR / "sources/histogis-1860-habsburg/build.py")
    shp = tmp_path / "in/crownlands.shp"
    out_gpkg = tmp_path / "out/habsburg.gpkg"
    # Two ~100km x 100km squares in EPSG:3857 around Vienna (16E, 48N -> ~1.78e6, 6.1e6)
    g0 = ogr.CreateGeometryFromWkt(
        "POLYGON((1700000 6000000, 1850000 6000000, 1850000 6150000, 1700000 6150000, 1700000 6000000))"
    )
    g1 = ogr.CreateGeometryFromWkt(
        "POLYGON((1850000 6000000, 2000000 6000000, 2000000 6150000, 1850000 6150000, 1850000 6000000))"
    )
    _write_test_shapefile(shp, [(0, g0), (1, g1)], with_srs=True)
    monkeypatch.setattr(mod, "SHP", shp)
    monkeypatch.setattr(mod, "OUT_GPKG", out_gpkg)
    monkeypatch.setattr(mod, "ASSIGNMENTS", {0: ("C", "Lower Austria"), 1: ("T", "Hungary")})

    mod.main()
    captured = capsys.readouterr().out
    assert out_gpkg.exists()
    # Area must be thousands of km2 (approx 10,000 km2 at 48N), NOT "0 km²"
    assert " 0 km²" not in captured
    assert "AUT-1800-1918" in captured and "HUN-1800-1918" in captured


def test_histogis_handles_missing_crs_null_geom_and_preserves_out_on_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mod = _load_module("test_histogis_3", SCRIPTS_DIR / "sources/histogis-1860-habsburg/build.py")
    out_gpkg = tmp_path / "out/habsburg.gpkg"
    out_gpkg.parent.mkdir(parents=True, exist_ok=True)
    out_gpkg.write_bytes(b"PRIOR_HABSBURG")
    monkeypatch.setattr(mod, "OUT_GPKG", out_gpkg)
    monkeypatch.setattr(mod, "ASSIGNMENTS", {0: ("C", "Lower Austria"), 1: ("T", "Hungary")})

    # Missing .prj (src_srs is None) -> must exit non-zero cleanly (not AttributeError) and keep OUT_GPKG
    shp_no_prj = tmp_path / "no_prj/crownlands.shp"
    g0 = ogr.CreateGeometryFromWkt(
        "POLYGON((1700000 6000000, 1850000 6000000, 1850000 6150000, 1700000 6150000, 1700000 6000000))"
    )
    _write_test_shapefile(shp_no_prj, [(0, g0)], with_srs=False)
    monkeypatch.setattr(mod, "SHP", shp_no_prj)
    with pytest.raises(SystemExit) as exc:
        mod.main()
    assert exc.value.code != 0
    assert out_gpkg.read_bytes() == b"PRIOR_HABSBURG"

    # Feature with NULL geometry -> must exit non-zero cleanly (not AttributeError) and keep OUT_GPKG
    shp_null = tmp_path / "null_geom/crownlands.shp"
    _write_test_shapefile(shp_null, [(0, None), (1, g0)], with_srs=True)
    monkeypatch.setattr(mod, "SHP", shp_null)
    with pytest.raises(SystemExit) as exc2:
        mod.main()
    assert exc2.value.code != 0
    assert out_gpkg.read_bytes() == b"PRIOR_HABSBURG"


# ---------------------------------------------------------------------------
# 13. scripts/sources/reporting-areas/build.py
# ---------------------------------------------------------------------------


def test_reporting_areas_load_gadm_handles_null_geom_and_reprojects_crs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mod = _load_module("test_ra_1", SCRIPTS_DIR / "sources/reporting-areas/build.py")
    gadm_path = tmp_path / "gadm41_adm0.gpkg"
    # Build GADM in EPSG:3857 with one valid polygon and one unrelated NULL geometry
    gdf_in = gpd.GeoDataFrame(
        {
            "GID_0": ["BEL", "NULLROW"],
            "geometry": [
                Polygon([(400000, 6500000), (500000, 6500000), (500000, 6600000), (400000, 6600000)]),
                None,
            ],
        },
        crs="EPSG:3857",
    )
    gdf_in.to_file(gadm_path, layer="polygons", driver="GPKG")
    monkeypatch.setattr(mod, "GADM41_ADM0", gadm_path)

    loaded = mod.load_gadm()
    assert loaded.crs is not None and loaded.crs.to_epsg() == 4326
    bel_geom = loaded.loc[loaded["GID_0"] == "BEL", "geometry"].iloc[0]
    minx, miny, maxx, maxy = bel_geom.bounds
    assert -180.0 <= minx < maxx <= 180.0
    assert -90.0 <= miny < maxy <= 90.0


def test_reporting_areas_union_components_rejects_null_empty_and_strips_gc() -> None:
    mod = _load_module("test_ra_2", SCRIPTS_DIR / "sources/reporting-areas/build.py")
    gdf_null = gpd.GeoDataFrame(
        {
            "GID_0": ["BEL", "LUX"],
            "geometry": [
                Polygon([(3, 50), (4, 50), (4, 51), (3, 51)]),
                None,
            ],
        },
        crs="EPSG:4326",
    )
    with pytest.raises(ValueError):
        mod.union_components(gdf_null, ["BEL", "LUX"])
    with pytest.raises(ValueError):
        mod.union_components(gdf_null, [])

    # GeometryCollection containing a Polygon and a LineString must reduce to Polygon/MultiPolygon
    gc = GeometryCollection([Polygon([(0, 0), (1, 0), (1, 1), (0, 1)]), LineString([(1, 0), (2, 0)])])
    gdf_gc = gpd.GeoDataFrame({"GID_0": ["AAA"], "geometry": [gc]}, crs="EPSG:4326")
    out_geom = mod.union_components(gdf_gc, ["AAA"])
    assert out_geom.geom_type in ("Polygon", "MultiPolygon")


def test_reporting_areas_main_atomic_preserves_existing_out_on_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mod = _load_module("test_ra_3", SCRIPTS_DIR / "sources/reporting-areas/build.py")
    out_path = tmp_path / "reporting_areas.gpkg"
    out_path.write_bytes(b"PRIOR_REPORTING_AREAS")
    gadm = gpd.GeoDataFrame(
        {
            "GID_0": ["BEL", "LUX"],
            "geometry": [
                Polygon([(3, 50), (4, 50), (4, 51), (3, 51)]),
                Polygon([(5, 49), (6, 49), (6, 50), (5, 50)]),
            ],
        },
        crs="EPSG:4326",
    )
    monkeypatch.setattr(mod, "OUT", out_path)
    monkeypatch.setattr(mod, "load_gadm", lambda: gadm)
    monkeypatch.setattr(
        mod,
        "REPORTING_AREAS",
        {"BLX-1850-1999": {"name": "Belgium-Luxembourg", "components": ["BEL", "LUX"], "note": "n"}},
    )
    monkeypatch.setattr(mod, "ROW_COMPONENTS", ["BLX-1850-1999"])

    def _boom(self, *args, **kwargs):
        raise RuntimeError("disk full")

    monkeypatch.setattr(gpd.GeoDataFrame, "to_file", _boom)
    with pytest.raises(RuntimeError, match="disk full"):
        mod.main()
    assert out_path.read_bytes() == b"PRIOR_REPORTING_AREAS"
