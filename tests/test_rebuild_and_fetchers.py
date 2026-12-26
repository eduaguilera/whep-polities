"""Offline behavioral tests for scripts/rebuild.sh, source fetchers, and Saudi/Yemen test."""

from __future__ import annotations

import importlib.util
import os
import shutil
import stat
import subprocess
import sys
import textwrap
import zipfile
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
REBUILD_SH = REPO_ROOT / "scripts" / "rebuild.sh"
SOURCES_DIR = REPO_ROOT / "scripts" / "sources"
SAUDI_TEST = REPO_ROOT / "scripts" / "test_saudi_yemen_periods.py"

ALL_SHELL_SCRIPTS = [REBUILD_SH] + sorted(SOURCES_DIR.glob("*/fetch.sh"))
ALL_R_FETCHERS = sorted(SOURCES_DIR.glob("*/fetch.R"))


def _write_executable(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


def _stub_env(stub_bin: Path, extra: dict[str, str] | None = None) -> dict[str, str]:
    env = os.environ.copy()
    env["PATH"] = f"{stub_bin}{os.pathsep}{env.get('PATH', '/usr/bin:/bin')}"
    if extra:
        env.update(extra)
    return env


def _stage_rebuild_repo(
    base: Path,
    *,
    sources_yaml: str = "sources:\n  dummy:\n    file: data/geodata/dummy/file.gpkg\n",
    create_raw_geodata: bool = True,
    create_before_1961: bool = False,
    match_r_exit: int = 0,
    build_db_exit: int = 0,
) -> tuple[Path, Path, Path]:
    """Create an isolated mini-repo with stub scripts that log every invocation."""
    base.mkdir(parents=True, exist_ok=True)
    log_file = base / "invocations.log"
    stub_bin = base / "stub_bin"
    stub_bin.mkdir(exist_ok=True)

    rebuild_copy = base / "scripts" / "rebuild.sh"
    rebuild_copy.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(REBUILD_SH, rebuild_copy)

    (base / "scripts" / "sources.yaml").write_text(sources_yaml, encoding="utf-8")

    if create_raw_geodata:
        cshapes = base / "data" / "geodata" / "cshapes-2.0" / "CShapes-2.0.shp"
        cshapes.parent.mkdir(parents=True, exist_ok=True)
        cshapes.write_text("stub", encoding="utf-8")
        gadm = base / "data" / "geodata" / "gadm-4.1" / "gadm41_adm0.gpkg"
        gadm.parent.mkdir(parents=True, exist_ok=True)
        gadm.write_text("stub", encoding="utf-8")

    if create_before_1961:
        b1961 = base / "data" / "external" / "before_1961.csv"
        b1961.parent.mkdir(parents=True, exist_ok=True)
        b1961.write_text("col\n1\n", encoding="utf-8")

    def write_py_stub(rel: str, *, exit_code: int = 0, help_zero: bool = False) -> None:
        target = base / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        body = textwrap.dedent(
            f"""\
            import sys
            from pathlib import Path
            with open({str(log_file)!r}, "a", encoding="utf-8") as fh:
                fh.write({rel!r} + " " + " ".join(sys.argv[1:]) + "\\n")
            if {help_zero!r} and any(a in ("-h", "--help") for a in sys.argv[1:]):
                print("usage: build_database.py")
                raise SystemExit(0)
            raise SystemExit({exit_code})
            """
        )
        target.write_text(body, encoding="utf-8")

    write_py_stub("scripts/sources/constructed/build.py")
    write_py_stub("scripts/sources/reporting-areas/build.py")
    write_py_stub("scripts/build_database.py", exit_code=build_db_exit, help_zero=True)
    for pub in (
        "scripts/write_faostat_area_map.py",
        "scripts/write_label_alias_map.py",
        "scripts/write_iso3_successor_map.py",
        "scripts/write_polity_containment.py",
        "scripts/write_source_flow_flags.py",
        "scripts/write_stated_area_basis.py",
        "scripts/write_feature_index.py",
        "scripts/update_wiki_index.py",
        "scripts/write_manifest.py",
    ):
        write_py_stub(pub)

    _write_executable(
        base / "site" / "build_wiki.sh",
        textwrap.dedent(
            f"""\
            #!/bin/bash
            printf 'site/build_wiki.sh %s\\n' "$*" >> {str(log_file)!r}
            """
        ),
    )

    _write_executable(
        stub_bin / "Rscript",
        textwrap.dedent(
            f"""\
            #!/bin/bash
            printf 'Rscript %s\\n' "$*" >> {str(log_file)!r}
            exit {match_r_exit}
            """
        ),
    )

    return base, log_file, stub_bin


def _read_log(log_file: Path) -> list[str]:
    if not log_file.exists():
        return []
    return [line.strip() for line in log_file.read_text(encoding="utf-8").splitlines() if line.strip()]


def _stage_fetch_sh(tmp_path: Path, slug: str, *, with_spaces: bool = False) -> tuple[Path, Path, Path]:
    repo = tmp_path / ("repo with spaces" if with_spaces else "repo")
    dst = repo / "scripts" / "sources" / slug / "fetch.sh"
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(SOURCES_DIR / slug / "fetch.sh", dst)
    out_dir = repo / "data" / "geodata" / slug
    stub_bin = tmp_path / "stub_bin"
    stub_bin.mkdir(parents=True, exist_ok=True)
    return repo, dst, out_dir


def _make_curl_stub(stub_bin: Path, body: str) -> Path:
    return _write_executable(
        stub_bin / "curl",
        textwrap.dedent(
            f"""\
            #!/bin/bash
            OUT=""
            while [ $# -gt 0 ]; do
              case "$1" in
                -o) OUT="$2"; shift 2 ;;
                -A|--data-urlencode) shift 2 ;;
                *) shift ;;
              esac
            done
            {body}
            """
        ),
    )


def _list_entries(directory: Path) -> list[str]:
    if not directory.exists():
        return []
    return sorted(p.name for p in directory.iterdir())


# ---------------------------------------------------------------------------
# 1. scripts/rebuild.sh
# ---------------------------------------------------------------------------


def test_rebuild_unknown_flag_fails_without_running_step0(tmp_path: Path) -> None:
    repo, log_file, stub_bin = _stage_rebuild_repo(tmp_path / "repo")
    res = subprocess.run(
        ["bash", str(repo / "scripts" / "rebuild.sh"), "--bogus-flag"],
        capture_output=True,
        text=True,
        env=_stub_env(stub_bin),
    )
    assert res.returncode != 0
    assert _read_log(log_file) == []


@pytest.mark.parametrize("flag", ["--help", "-h"])
def test_rebuild_help_flag_exits_zero_without_mutating(tmp_path: Path, flag: str) -> None:
    repo, log_file, stub_bin = _stage_rebuild_repo(tmp_path / "repo")
    res = subprocess.run(
        ["bash", str(repo / "scripts" / "rebuild.sh"), flag],
        capture_output=True,
        text=True,
        env=_stub_env(stub_bin),
    )
    assert res.returncode == 0
    assert "Usage:" in res.stdout or "usage:" in res.stdout.lower()
    assert _read_log(log_file) == []


def test_rebuild_check_substring_in_arg_not_treated_as_check(tmp_path: Path) -> None:
    repo, log_file, stub_bin = _stage_rebuild_repo(tmp_path / "repo")
    res = subprocess.run(
        ["bash", str(repo / "scripts" / "rebuild.sh"), "foo --check bar"],
        capture_output=True,
        text=True,
        env=_stub_env(stub_bin),
    )
    assert res.returncode != 0
    assert _read_log(log_file) == []


@pytest.mark.parametrize(
    "args",
    [
        ["--check", "--sync-attributes"],
        ["--check", "--bogus"],
    ],
)
def test_rebuild_check_rejects_conflicting_or_unknown_flags(
    tmp_path: Path, args: list[str]
) -> None:
    repo, log_file, stub_bin = _stage_rebuild_repo(tmp_path / "repo")
    res = subprocess.run(
        ["bash", str(repo / "scripts" / "rebuild.sh"), *args],
        capture_output=True,
        text=True,
        env=_stub_env(stub_bin),
    )
    assert res.returncode != 0
    assert _read_log(log_file) == []


def test_rebuild_sync_attributes_skips_step0_polygon_builders(tmp_path: Path) -> None:
    repo, log_file, stub_bin = _stage_rebuild_repo(tmp_path / "repo", create_raw_geodata=True)
    res = subprocess.run(
        ["bash", str(repo / "scripts" / "rebuild.sh"), "--sync-attributes"],
        capture_output=True,
        text=True,
        env=_stub_env(stub_bin),
    )
    assert res.returncode == 0, res.stderr
    calls = _read_log(log_file)
    assert not any("constructed/build.py" in c for c in calls)
    assert not any("reporting-areas/build.py" in c for c in calls)
    assert "scripts/build_database.py --sync-attributes" in calls


def test_rebuild_corrupt_sources_yaml_fails_loudly(tmp_path: Path) -> None:
    repo, log_file, stub_bin = _stage_rebuild_repo(
        tmp_path / "repo",
        sources_yaml="sources: [unterminated\n",
        create_raw_geodata=False,
    )
    res = subprocess.run(
        ["bash", str(repo / "scripts" / "rebuild.sh")],
        capture_output=True,
        text=True,
        env=_stub_env(stub_bin),
    )
    assert res.returncode != 0
    assert "Skipping scripts/write_feature_index.py" not in res.stdout


def test_rebuild_empty_sources_yaml_skips_feature_index(tmp_path: Path) -> None:
    repo, log_file, stub_bin = _stage_rebuild_repo(
        tmp_path / "repo",
        sources_yaml="sources: {}\n",
        create_raw_geodata=False,
    )
    res = subprocess.run(
        ["bash", str(repo / "scripts" / "rebuild.sh")],
        capture_output=True,
        text=True,
        env=_stub_env(stub_bin),
    )
    assert res.returncode == 0, res.stderr
    calls = _read_log(log_file)
    assert not any("write_feature_index.py" in c for c in calls)


def test_rebuild_match_r_failure_does_not_claim_pre1961_refreshed(tmp_path: Path) -> None:
    repo, log_file, stub_bin = _stage_rebuild_repo(
        tmp_path / "repo",
        create_raw_geodata=False,
        create_before_1961=True,
        match_r_exit=1,
    )
    res = subprocess.run(
        ["bash", str(repo / "scripts" / "rebuild.sh")],
        capture_output=True,
        text=True,
        env=_stub_env(stub_bin),
    )
    assert res.returncode == 0, res.stderr
    assert "WARN: match.R failed" in res.stderr
    assert "site/pre1961/ refreshed" not in res.stdout
    wiki_calls = [c for c in _read_log(log_file) if c.startswith("site/build_wiki.sh")]
    assert len(wiki_calls) == 1


def test_rebuild_check_mode_happy_path_with_spaces_in_repo_path(tmp_path: Path) -> None:
    repo, log_file, stub_bin = _stage_rebuild_repo(tmp_path / "repo with spaces")
    res = subprocess.run(
        ["bash", str(repo / "scripts" / "rebuild.sh"), "--check"],
        capture_output=True,
        text=True,
        env=_stub_env(stub_bin),
    )
    assert res.returncode == 0, res.stderr
    calls = _read_log(log_file)
    assert calls == [
        "scripts/build_database.py --check",
        "scripts/write_faostat_area_map.py --check",
        "scripts/write_label_alias_map.py --check",
        "scripts/write_iso3_successor_map.py --check",
        "scripts/write_polity_containment.py --check",
        "scripts/write_source_flow_flags.py --check",
        "scripts/write_stated_area_basis.py --check",
        "scripts/write_feature_index.py --check",
        "scripts/update_wiki_index.py --check",
        "scripts/write_manifest.py --check",
    ]


# ---------------------------------------------------------------------------
# 2. scripts/sources/*/fetch.sh
# ---------------------------------------------------------------------------


def test_berlin_alkis_failed_curl_leaves_no_tmp_and_rejects_empty(tmp_path: Path) -> None:
    repo, fetch_sh, out_dir = _stage_fetch_sh(tmp_path, "berlin-alkis", with_spaces=True)
    stub_bin = tmp_path / "stub_bin"

    _make_curl_stub(stub_bin, 'printf "partial" > "$OUT"; exit 22')
    res = subprocess.run(["bash", str(fetch_sh)], capture_output=True, text=True, env=_stub_env(stub_bin))
    assert res.returncode != 0
    assert _list_entries(out_dir) == []

    _make_curl_stub(stub_bin, ': > "$OUT"; exit 0')
    res2 = subprocess.run(["bash", str(fetch_sh)], capture_output=True, text=True, env=_stub_env(stub_bin))
    assert res2.returncode != 0
    assert _list_entries(out_dir) == []


def test_chgis_v6_failed_curl_preserves_existing_zip(tmp_path: Path) -> None:
    repo, fetch_sh, out_dir = _stage_fetch_sh(tmp_path, "chgis-v6", with_spaces=True)
    stub_bin = tmp_path / "stub_bin"
    out_dir.mkdir(parents=True, exist_ok=True)
    existing = out_dir / "chgis_v6.zip"
    existing.write_text("GOOD_ARCHIVE", encoding="utf-8")

    _make_curl_stub(stub_bin, 'printf "PARTIAL_BAD" > "$OUT"; exit 22')
    res = subprocess.run(["bash", str(fetch_sh)], capture_output=True, text=True, env=_stub_env(stub_bin))
    assert res.returncode != 0
    assert existing.read_text(encoding="utf-8") == "GOOD_ARCHIVE"
    assert _list_entries(out_dir) == ["chgis_v6.zip"]


def test_cliopatria_atomic_download_and_verified_output_path(tmp_path: Path) -> None:
    repo, fetch_sh, out_dir = _stage_fetch_sh(tmp_path, "cliopatria", with_spaces=True)
    stub_bin = tmp_path / "stub_bin"
    out_dir.mkdir(parents=True, exist_ok=True)
    existing = out_dir / "cliopatria.geojson.zip"
    existing.write_text("GOOD_ARCHIVE", encoding="utf-8")

    _make_curl_stub(stub_bin, 'printf "CORRUPT" > "$OUT"; exit 22')
    res = subprocess.run(["bash", str(fetch_sh)], capture_output=True, text=True, env=_stub_env(stub_bin))
    assert res.returncode != 0
    assert existing.read_text(encoding="utf-8") == "GOOD_ARCHIVE"
    assert _list_entries(out_dir) == ["cliopatria.geojson.zip"]

    good_zip = tmp_path / "good.zip"
    with zipfile.ZipFile(good_zip, "w") as zf:
        zf.writestr("cliopatria_polities_only.geojson", '{"type":"FeatureCollection","features":[]}')
    _make_curl_stub(stub_bin, f'cp {str(good_zip)!r} "$OUT"; exit 0')
    res_ok = subprocess.run(["bash", str(fetch_sh)], capture_output=True, text=True, env=_stub_env(stub_bin))
    assert res_ok.returncode == 0, res_ok.stderr
    assert "cliopatria_polities_only.geojson" in res_ok.stdout

    bad_zip = tmp_path / "bad.zip"
    with zipfile.ZipFile(bad_zip, "w") as zf:
        zf.writestr("unrelated.txt", "oops")
    (out_dir / "cliopatria_polities_only.geojson").unlink()
    _make_curl_stub(stub_bin, f'cp {str(bad_zip)!r} "$OUT"; exit 0')
    res_missing = subprocess.run(["bash", str(fetch_sh)], capture_output=True, text=True, env=_stub_env(stub_bin))
    assert res_missing.returncode != 0


def test_cshapes_2_0_failed_curl_leaves_no_corrupt_zip_and_errors_to_stderr(tmp_path: Path) -> None:
    repo, fetch_sh, out_dir = _stage_fetch_sh(tmp_path, "cshapes-2.0", with_spaces=True)
    stub_bin = tmp_path / "stub_bin"

    _make_curl_stub(stub_bin, 'printf "PARTIAL_ZIP" > "$OUT"; exit 22')
    res = subprocess.run(["bash", str(fetch_sh)], capture_output=True, text=True, env=_stub_env(stub_bin))
    assert res.returncode != 0
    assert _list_entries(out_dir) == []
    assert "ERROR:" in res.stderr


def test_cshapes_europe_failed_curl_leaves_no_corrupt_geojson_and_errors_to_stderr(
    tmp_path: Path,
) -> None:
    repo, fetch_sh, out_dir = _stage_fetch_sh(tmp_path, "cshapes-europe", with_spaces=True)
    stub_bin = tmp_path / "stub_bin"

    _make_curl_stub(stub_bin, 'printf "PARTIAL_JSON" > "$OUT"; exit 22')
    res = subprocess.run(["bash", str(fetch_sh)], capture_output=True, text=True, env=_stub_env(stub_bin))
    assert res.returncode != 0
    assert _list_entries(out_dir) == []
    assert "ERROR:" in res.stderr


def test_eurostat_gisco_countries_sigterm_atomic_and_rejects_empty(tmp_path: Path) -> None:
    repo, fetch_sh, out_dir = _stage_fetch_sh(tmp_path, "eurostat-gisco-countries", with_spaces=True)
    stub_bin = tmp_path / "stub_bin"

    _make_curl_stub(stub_bin, 'printf "PARTIAL" > "$OUT"; kill -TERM "$PPID"; sleep 1')
    res = subprocess.run(["bash", str(fetch_sh)], capture_output=True, text=True, env=_stub_env(stub_bin))
    assert res.returncode != 0
    assert _list_entries(out_dir) == []

    _make_curl_stub(stub_bin, ': > "$OUT"; exit 0')
    res2 = subprocess.run(["bash", str(fetch_sh)], capture_output=True, text=True, env=_stub_env(stub_bin))
    assert res2.returncode != 0
    assert _list_entries(out_dir) == []
    assert "ERROR:" in res2.stderr


def test_eurostat_gisco_nuts_failed_curl_leaves_no_corrupt_geojson_and_errors_to_stderr(
    tmp_path: Path,
) -> None:
    repo, fetch_sh, out_dir = _stage_fetch_sh(tmp_path, "eurostat-gisco-nuts", with_spaces=True)
    stub_bin = tmp_path / "stub_bin"

    _make_curl_stub(stub_bin, 'printf "PARTIAL" > "$OUT"; exit 22')
    res = subprocess.run(["bash", str(fetch_sh)], capture_output=True, text=True, env=_stub_env(stub_bin))
    assert res.returncode != 0
    assert _list_entries(out_dir) == []
    assert "ERROR:" in res.stderr


def test_gadm_3_6_failed_curl_preserves_existing_zip(tmp_path: Path) -> None:
    repo, fetch_sh, out_dir = _stage_fetch_sh(tmp_path, "gadm-3.6", with_spaces=True)
    stub_bin = tmp_path / "stub_bin"
    out_dir.mkdir(parents=True, exist_ok=True)
    existing = out_dir / "gadm36_levels_gpkg.zip"
    existing.write_text("GOOD_GADM36", encoding="utf-8")

    _make_curl_stub(stub_bin, 'printf "CORRUPT" > "$OUT"; exit 22')
    res = subprocess.run(["bash", str(fetch_sh)], capture_output=True, text=True, env=_stub_env(stub_bin))
    assert res.returncode != 0
    assert existing.read_text(encoding="utf-8") == "GOOD_GADM36"
    assert _list_entries(out_dir) == ["gadm36_levels_gpkg.zip"]


def _make_gadm_ogr_stubs(
    stub_bin: Path,
    *,
    ogrinfo_body: str,
    ogr2ogr_body: str,
) -> None:
    _write_executable(stub_bin / "ogrinfo", f"#!/bin/bash\n{ogrinfo_body}\n")
    _write_executable(stub_bin / "ogr2ogr", f"#!/bin/bash\n{ogr2ogr_body}\n")


def test_gadm_4_1_failed_ogr2ogr_preserves_existing_combined_gpkgs(tmp_path: Path) -> None:
    repo, fetch_sh, out_dir = _stage_fetch_sh(tmp_path, "gadm-4.1", with_spaces=True)
    stub_bin = tmp_path / "stub_bin"
    out_dir.mkdir(parents=True, exist_ok=True)
    adm0 = out_dir / "gadm41_adm0.gpkg"
    adm0.write_text("SENTINEL_ADM0", encoding="utf-8")

    _make_curl_stub(stub_bin, 'printf "GPKG_DATA" > "$OUT"; exit 0')
    _make_gadm_ogr_stubs(
        stub_bin,
        ogrinfo_body='echo "1: ADM_ADM_0 (Multi Polygon)"',
        ogr2ogr_body="exit 1",
    )
    res = subprocess.run(["bash", str(fetch_sh)], capture_output=True, text=True, env=_stub_env(stub_bin))
    assert res.returncode != 0
    assert adm0.read_text(encoding="utf-8") == "SENTINEL_ADM0"
    assert not any(p.name.startswith(".") for p in out_dir.iterdir())


def test_gadm_4_1_adm2_late_creates_adm2_when_adm2_countries_skipped(tmp_path: Path) -> None:
    repo, fetch_sh, out_dir = _stage_fetch_sh(tmp_path, "gadm-4.1")
    stub_bin = tmp_path / "stub_bin"

    # Fail download for IDN, FRA, ITA; succeed for CHN and ABW.
    _write_executable(
        stub_bin / "curl",
        textwrap.dedent(
            """\
            #!/bin/bash
            OUT=""
            URL=""
            while [ $# -gt 0 ]; do
              case "$1" in
                -o) OUT="$2"; shift 2 ;;
                http*) URL="$1"; shift ;;
                *) shift ;;
              esac
            done
            case "$URL" in
              *gadm41_CHN.gpkg|*gadm41_ABW.gpkg)
                printf "GPKG_DATA" > "$OUT"
                exit 0
                ;;
              *)
                exit 22
                ;;
            esac
            """
        ),
    )
    _make_gadm_ogr_stubs(
        stub_bin,
        ogrinfo_body=textwrap.dedent(
            """\
            echo "1: ADM_ADM_0 (Multi Polygon)"
            echo "2: ADM_ADM_1 (Multi Polygon)"
            echo "3: ADM_ADM_2 (Multi Polygon)"
            """
        ),
        ogr2ogr_body=textwrap.dedent(
            """\
            UPDATE=0
            ARGS=()
            for a in "$@"; do
              if [ "$a" = "-update" ]; then UPDATE=1; fi
              ARGS+=("$a")
            done
            # Destination path is the 3rd-to-last arg: ... DST SRC LAYER
            DST="${ARGS[${#ARGS[@]}-3]}"
            if [ "$UPDATE" -eq 1 ] && [ ! -f "$DST" ]; then
              echo "ERROR: -update on missing destination $DST" >&2
              exit 1
            fi
            printf "row\\n" >> "$DST"
            """
        ),
    )
    res = subprocess.run(["bash", str(fetch_sh)], capture_output=True, text=True, env=_stub_env(stub_bin))
    assert res.returncode == 0, res.stderr
    assert (out_dir / "gadm41_adm2.gpkg").exists()


def test_gadm_4_1_exits_zero_when_adm2_not_built(tmp_path: Path) -> None:
    repo, fetch_sh, out_dir = _stage_fetch_sh(tmp_path, "gadm-4.1")
    stub_bin = tmp_path / "stub_bin"

    _write_executable(
        stub_bin / "curl",
        textwrap.dedent(
            """\
            #!/bin/bash
            OUT=""
            URL=""
            while [ $# -gt 0 ]; do
              case "$1" in
                -o) OUT="$2"; shift 2 ;;
                http*) URL="$1"; shift ;;
                *) shift ;;
              esac
            done
            case "$URL" in
              *gadm41_ABW.gpkg) printf "GPKG_DATA" > "$OUT"; exit 0 ;;
              *) exit 22 ;;
            esac
            """
        ),
    )
    _make_gadm_ogr_stubs(
        stub_bin,
        ogrinfo_body='echo "1: ADM_ADM_0 (Multi Polygon)"\necho "2: ADM_ADM_1 (Multi Polygon)"',
        ogr2ogr_body=textwrap.dedent(
            """\
            ARGS=("$@")
            DST="${ARGS[${#ARGS[@]}-3]}"
            printf "row\\n" >> "$DST"
            """
        ),
    )
    res = subprocess.run(["bash", str(fetch_sh)], capture_output=True, text=True, env=_stub_env(stub_bin))
    assert res.returncode == 0, res.stderr
    assert (out_dir / "gadm41_adm0.gpkg").exists()
    assert not (out_dir / "gadm41_adm2.gpkg").exists()


def test_gadm_4_1_ogrinfo_large_output_does_not_drop_layers_under_pipefail(tmp_path: Path) -> None:
    repo, fetch_sh, out_dir = _stage_fetch_sh(tmp_path, "gadm-4.1")
    stub_bin = tmp_path / "stub_bin"

    _write_executable(
        stub_bin / "curl",
        textwrap.dedent(
            """\
            #!/bin/bash
            OUT=""
            URL=""
            while [ $# -gt 0 ]; do
              case "$1" in
                -o) OUT="$2"; shift 2 ;;
                http*) URL="$1"; shift ;;
                *) shift ;;
              esac
            done
            case "$URL" in
              *gadm41_ABW.gpkg) printf "GPKG_DATA" > "$OUT"; exit 0 ;;
              *) exit 22 ;;
            esac
            """
        ),
    )
    # Emit ADM_ADM_0 first, then >128 KB so `ogrinfo | grep -q` hits SIGPIPE (141) under pipefail.
    _make_gadm_ogr_stubs(
        stub_bin,
        ogrinfo_body=textwrap.dedent(
            """\
            echo "1: ADM_ADM_0 (Multi Polygon)"
            python3 -c 'print("x" * 200000)'
            """
        ),
        ogr2ogr_body=textwrap.dedent(
            """\
            ARGS=("$@")
            DST="${ARGS[${#ARGS[@]}-3]}"
            printf "row\\n" >> "$DST"
            """
        ),
    )
    res = subprocess.run(["bash", str(fetch_sh)], capture_output=True, text=True, env=_stub_env(stub_bin))
    assert res.returncode == 0, res.stderr
    assert (out_dir / "gadm41_adm0.gpkg").exists()


def test_geoboundaries_6_0_failed_fetch_preserves_existing_adm0_and_rejects_empty(
    tmp_path: Path,
) -> None:
    repo, fetch_sh, out_dir = _stage_fetch_sh(tmp_path, "geoboundaries-6.0", with_spaces=True)
    stub_bin = tmp_path / "stub_bin"
    out_dir.mkdir(parents=True, exist_ok=True)
    adm0 = out_dir / "gbopen_adm0.gpkg"
    adm0.write_text("SENTINEL_GBOPEN", encoding="utf-8")

    _make_curl_stub(stub_bin, 'printf "PARTIAL" > "$OUT"; exit 22')
    res = subprocess.run(["bash", str(fetch_sh)], capture_output=True, text=True, env=_stub_env(stub_bin))
    assert res.returncode != 0
    assert adm0.read_text(encoding="utf-8") == "SENTINEL_GBOPEN"
    assert _list_entries(out_dir) == ["gbopen_adm0.gpkg"]

    _make_curl_stub(stub_bin, ': > "$OUT"; exit 0')
    res2 = subprocess.run(["bash", str(fetch_sh)], capture_output=True, text=True, env=_stub_env(stub_bin))
    assert res2.returncode != 0
    assert adm0.read_text(encoding="utf-8") == "SENTINEL_GBOPEN"
    assert _list_entries(out_dir) == ["gbopen_adm0.gpkg"]


def test_histogis_1860_habsburg_failed_curl_preserves_existing_zip(tmp_path: Path) -> None:
    repo, fetch_sh, out_dir = _stage_fetch_sh(tmp_path, "histogis-1860-habsburg", with_spaces=True)
    stub_bin = tmp_path / "stub_bin"
    out_dir.mkdir(parents=True, exist_ok=True)
    existing = out_dir / "austrian_empire_adm2_crownlands_1860.zip"
    existing.write_text("GOOD_HISTOGIS", encoding="utf-8")

    _make_curl_stub(stub_bin, 'printf "PARTIAL" > "$OUT"; exit 22')
    res = subprocess.run(["bash", str(fetch_sh)], capture_output=True, text=True, env=_stub_env(stub_bin))
    assert res.returncode != 0
    assert existing.read_text(encoding="utf-8") == "GOOD_HISTOGIS"
    assert _list_entries(out_dir) == ["austrian_empire_adm2_crownlands_1860.zip"]


def test_india_1941_bad_sha256_does_not_install_corrupt_file_and_cleans_tmp(tmp_path: Path) -> None:
    repo, fetch_sh, out_dir = _stage_fetch_sh(tmp_path, "india-1941", with_spaces=True)
    stub_bin = tmp_path / "stub_bin"

    _make_curl_stub(stub_bin, 'printf "WRONG_CHECKSUM_BYTES" > "$OUT"; exit 0')
    res = subprocess.run(["bash", str(fetch_sh)], capture_output=True, text=True, env=_stub_env(stub_bin))
    assert res.returncode != 0
    assert "SHA256 mismatch" in res.stderr
    assert _list_entries(out_dir) == []

    _make_curl_stub(stub_bin, 'printf "PARTIAL" > "$OUT"; exit 22')
    res2 = subprocess.run(["bash", str(fetch_sh)], capture_output=True, text=True, env=_stub_env(stub_bin))
    assert res2.returncode != 0
    assert _list_entries(out_dir) == []


def test_openhistoricalmap_failed_curl_leaves_no_tmp_and_rejects_empty(tmp_path: Path) -> None:
    repo, fetch_sh, out_dir = _stage_fetch_sh(tmp_path, "openhistoricalmap", with_spaces=True)
    stub_bin = tmp_path / "stub_bin"

    _make_curl_stub(stub_bin, 'printf "PARTIAL" > "$OUT"; exit 22')
    res = subprocess.run(["bash", str(fetch_sh)], capture_output=True, text=True, env=_stub_env(stub_bin))
    assert res.returncode != 0
    assert _list_entries(out_dir) == []

    _make_curl_stub(stub_bin, ': > "$OUT"; exit 0')
    res2 = subprocess.run(["bash", str(fetch_sh)], capture_output=True, text=True, env=_stub_env(stub_bin))
    assert res2.returncode != 0
    assert _list_entries(out_dir) == []


def test_paine_2024_atomic_download_clean_normalize_and_missing_pcs_guard(tmp_path: Path) -> None:
    repo, fetch_sh, out_dir = _stage_fetch_sh(tmp_path, "paine-2024", with_spaces=True)
    stub_bin = tmp_path / "stub_bin"
    out_dir.mkdir(parents=True, exist_ok=True)
    existing_zip = out_dir / "dataverse_files.zip"
    existing_zip.write_text("GOOD_ZIP", encoding="utf-8")

    # 1. Failed curl preserves existing zip.
    _make_curl_stub(stub_bin, 'printf "CORRUPT" > "$OUT"; exit 22')
    res = subprocess.run(["bash", str(fetch_sh)], capture_output=True, text=True, env=_stub_env(stub_bin))
    assert res.returncode != 0
    assert existing_zip.read_text(encoding="utf-8") == "GOOD_ZIP"
    assert _list_entries(out_dir) == ["dataverse_files.zip"]

    # 2. Zip lacking PCS.shp must fail loudly.
    no_pcs_zip = tmp_path / "no_pcs.zip"
    with zipfile.ZipFile(no_pcs_zip, "w") as zf:
        zf.writestr("README.txt", "no shapefile here")
    _make_curl_stub(stub_bin, f'cp {str(no_pcs_zip)!r} "$OUT"; exit 0')
    res_missing = subprocess.run(["bash", str(fetch_sh)], capture_output=True, text=True, env=_stub_env(stub_bin))
    assert res_missing.returncode != 0

    # 3. Re-fetch overwrites stale PCS.shp cleanly without cp -n warning.
    (out_dir / "PCS.shp").write_text("STALE_PCS", encoding="utf-8")
    good_pcs_zip = tmp_path / "good_pcs.zip"
    with zipfile.ZipFile(good_pcs_zip, "w") as zf:
        zf.writestr("Shapefiles/Precolonial states/PCS.shp", "FRESH_PCS")
        zf.writestr("Shapefiles/Precolonial states/PCS.dbf", "FRESH_DBF")
    _make_curl_stub(stub_bin, f'cp {str(good_pcs_zip)!r} "$OUT"; exit 0')
    res_ok = subprocess.run(["bash", str(fetch_sh)], capture_output=True, text=True, env=_stub_env(stub_bin))
    assert res_ok.returncode == 0, res_ok.stderr
    assert (out_dir / "PCS.shp").read_text(encoding="utf-8") == "FRESH_PCS"
    assert "warning: behavior of -n" not in res_ok.stderr


def test_roc_provinces_1947_bad_sha256_does_not_install_corrupt_zip_and_cleans_tmp(
    tmp_path: Path,
) -> None:
    repo, fetch_sh, out_dir = _stage_fetch_sh(tmp_path, "roc-provinces-1947", with_spaces=True)
    stub_bin = tmp_path / "stub_bin"

    _make_curl_stub(stub_bin, 'printf "WRONG_ZIP" > "$OUT"; exit 0')
    res = subprocess.run(["bash", str(fetch_sh)], capture_output=True, text=True, env=_stub_env(stub_bin))
    assert res.returncode != 0
    assert "SHA256 mismatch" in res.stderr
    assert _list_entries(out_dir) == []

    _make_curl_stub(stub_bin, 'printf "PARTIAL" > "$OUT"; exit 22')
    res2 = subprocess.run(["bash", str(fetch_sh)], capture_output=True, text=True, env=_stub_env(stub_bin))
    assert res2.returncode != 0
    assert _list_entries(out_dir) == []


# ---------------------------------------------------------------------------
# 3. scripts/sources/*/fetch.R (offline R stubs + real sf::st_write)
# ---------------------------------------------------------------------------


def _install_stub_r_pkg(lib_dir: Path, src_dir: Path, name: str, exports: list[str], r_code: str) -> None:
    pkg_dir = src_dir / name
    (pkg_dir / "R").mkdir(parents=True, exist_ok=True)
    (pkg_dir / "DESCRIPTION").write_text(
        f"Package: {name}\nVersion: 0.1.0\nTitle: Offline test stub\nDescription: Offline test stub.\n",
        encoding="utf-8",
    )
    (pkg_dir / "NAMESPACE").write_text(
        "\n".join(f"export({e})" for e in exports) + ("\n" if exports else ""),
        encoding="utf-8",
    )
    (pkg_dir / "R" / "stub.R").write_text(r_code, encoding="utf-8")
    subprocess.run(
        [
            "R",
            "CMD",
            "INSTALL",
            "--vanilla",
            "--no-multiarch",
            "--no-docs",
            "--no-test-load",
            "--no-byte-compile",
            "-l",
            str(lib_dir),
            str(pkg_dir),
        ],
        check=True,
        capture_output=True,
        text=True,
    )


@pytest.fixture(scope="module")
def stub_r_lib(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, str]:
    if shutil.which("Rscript") is None:
        pytest.skip("Rscript not installed")
    check_sf = subprocess.run(
        [
            "Rscript",
            "--vanilla",
            "-e",
            'if (!requireNamespace("sf", quietly = TRUE)) quit(status = 1); '
            'cat(paste(.libPaths(), collapse = .Platform$path.sep))',
        ],
        capture_output=True,
        text=True,
    )
    if check_sf.returncode != 0:
        pytest.skip("R sf package not installed")
    base_lib_paths = check_sf.stdout.strip()

    base = tmp_path_factory.mktemp("r_stubs")
    lib_dir = base / "lib"
    src_dir = base / "src"
    lib_dir.mkdir()
    src_dir.mkdir()

    _install_stub_r_pkg(
        lib_dir,
        src_dir,
        "geobr",
        ["read_state"],
        textwrap.dedent(
            """\
            read_state <- function(year = 2020, showProgress = FALSE, ...) {
              mode <- Sys.getenv("WHEP_STUB_MODE", "ok")
              if (mode == "fail_year" && identical(as.integer(year), 1950L)) {
                stop("simulated network error for 1950")
              }
              p <- sf::st_polygon(list(rbind(c(-48,-23), c(-47,-23), c(-47,-22), c(-48,-22), c(-48,-23))))
              if (mode == "empty_geom") {
                p <- sf::st_polygon()
              }
              g <- sf::st_sf(
                abbrev_state = "SP",
                name_state = "Sao Paulo",
                geom = sf::st_sfc(p, crs = 4326)
              )
              if (mode == "bad_crs") {
                attr(g$geom, "crs") <- structure(list(input = "BAD", wkt = "NOT_VALID_WKT"), class = "crs")
              }
              g
            }
            """
        ),
    )

    _install_stub_r_pkg(
        lib_dir,
        src_dir,
        "mapSpain",
        ["esp_get_prov"],
        textwrap.dedent(
            """\
            esp_get_prov <- function(resolution = 3, moveCAN = FALSE, ...) {
              mode <- Sys.getenv("WHEP_STUB_MODE", "ok")
              p <- sf::st_polygon(list(rbind(c(-4,40), c(-3,40), c(-3,41), c(-4,41), c(-4,40))))
              if (mode == "empty_geom") {
                p <- sf::st_polygon()
              }
              if (mode == "missing_cpro") {
                return(sf::st_sf(
                  ine.prov.name = "Madrid",
                  iso2.prov.code = "ES-M",
                  geometry = sf::st_sfc(p, crs = 4326)
                ))
              }
              g <- sf::st_sf(
                cpro = "28",
                ine.prov.name = "Madrid",
                iso2.prov.code = "ES-M",
                geometry = sf::st_sfc(p, crs = 4326)
              )
              if (mode == "bad_crs") {
                attr(g$geometry, "crs") <- structure(list(input = "BAD", wkt = "NOT_VALID_WKT"), class = "crs")
              }
              g
            }
            """
        ),
    )

    _install_stub_r_pkg(
        lib_dir,
        src_dir,
        "USAboundaries",
        ["us_states"],
        textwrap.dedent(
            """\
            us_states <- function(map_date = NULL, resolution = "low", ...) {
              mode <- Sys.getenv("WHEP_STUB_MODE", "ok")
              p1 <- sf::st_polygon(list(rbind(c(-75,42), c(-74,42), c(-74,43), c(-75,43), c(-75,42))))
              p2 <- sf::st_polygon(list(rbind(c(-100,44), c(-99,44), c(-99,45), c(-100,45), c(-100,44))))
              if (mode == "empty_geom") {
                p1 <- sf::st_polygon()
              }
              if (mode == "missing_second" && identical(map_date, "1860-01-01")) {
                stop("simulated fetch error for 1860-01-01")
              }
              g <- sf::st_sf(
                state_abbr = c("NY", NA_character_),
                name = c("New York", "Unorganized Territory"),
                geometry = sf::st_sfc(p1, p2, crs = 4326)
              )
              if (mode == "bad_crs") {
                attr(g$geometry, "crs") <- structure(list(input = "BAD", wkt = "NOT_VALID_WKT"), class = "crs")
              }
              g
            }
            """
        ),
    )

    # Poison stub for jsonlite so any unused `library(jsonlite)` fails immediately.
    _install_stub_r_pkg(
        lib_dir,
        src_dir,
        "jsonlite",
        [],
        '.onLoad <- function(libname, pkgname) stop("unused jsonlite package must not be loaded")\n',
    )

    return lib_dir, base_lib_paths


def _run_fetch_r(
    repo: Path,
    slug: str,
    stub_r_lib: tuple[Path, str],
    *,
    mode: str = "ok",
) -> subprocess.CompletedProcess[str]:
    lib_dir, base_lib_paths = stub_r_lib
    dst = repo / "scripts" / "sources" / slug / "fetch.R"
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(SOURCES_DIR / slug / "fetch.R", dst)
    env = os.environ.copy()
    env["R_LIBS_USER"] = (
        f"{lib_dir}{os.pathsep}{base_lib_paths}" if base_lib_paths else str(lib_dir)
    )
    env["WHEP_STUB_MODE"] = mode
    return subprocess.run(
        ["Rscript", "--vanilla", str(dst)],
        capture_output=True,
        text=True,
        env=env,
    )


def _read_gpkg_rows(gpkg_path: Path) -> list[dict[str, object]]:
    from osgeo import ogr

    ogr.UseExceptions()
    ds = ogr.Open(str(gpkg_path))
    assert ds is not None, f"failed to open {gpkg_path}"
    lyr = ds.GetLayer(0)
    rows = []
    for feat in lyr:
        geom = feat.GetGeometryRef()
        row = {
            lyr.GetLayerDefn().GetFieldDefn(i).GetName(): feat.GetField(i)
            for i in range(lyr.GetLayerDefn().GetFieldCount())
        }
        row["_geom_empty"] = geom is None or geom.IsEmpty()
        rows.append(row)
    ds = None
    return rows


def test_geobr_ibge_spaces_single_quotes_null_year_and_dead_status(
    tmp_path: Path, stub_r_lib: tuple[Path, str]
) -> None:
    repo = tmp_path / "repo with spaces"
    wiki = repo / "wiki" / "polities"
    wiki.mkdir(parents=True)
    (wiki / "bra-sp-1940-2025.md").write_text(
        "---\npolity_code: BRA-SP-1940-2025\nstatus: draft\nstart_year: 1940\n"
        "polygon_source: 'geobr-ibge'\npolygon_feature_id: 'SP'\npolygon_feature_year: null\n---\n",
        encoding="utf-8",
    )
    (wiki / "bra-sp-old.md").write_text(
        "---\npolity_code: BRA-SP-OLD\nstatus: superseded\nstart_year: 1999\n"
        "polygon_source: geobr-ibge\npolygon_feature_year: 1999\n---\n",
        encoding="utf-8",
    )
    (wiki / "_template.md").write_text(
        "---\npolity_code: TEMPLATE\nstatus: draft\nstart_year: 1988\n"
        "polygon_source: geobr-ibge\npolygon_feature_year: 1988\n---\n",
        encoding="utf-8",
    )
    (wiki / "empty.md").write_text("---\n---\n", encoding="utf-8")

    res = _run_fetch_r(repo, "geobr-ibge", stub_r_lib, mode="ok")
    assert res.returncode == 0, res.stderr
    out_gpkg = repo / "data" / "geodata" / "geobr-ibge" / "states.gpkg"
    assert out_gpkg.exists()
    rows = _read_gpkg_rows(out_gpkg)
    assert len(rows) == 1
    assert rows[0]["abbrev_state"] == "SP"
    assert rows[0]["year"] == 1940
    assert rows[0]["_geom_empty"] is False


@pytest.mark.parametrize("mode", ["fail_year", "empty_geom", "bad_crs"])
def test_geobr_ibge_fails_loudly_and_preserves_existing_gpkg(
    tmp_path: Path, stub_r_lib: tuple[Path, str], mode: str
) -> None:
    repo = tmp_path / f"repo_{mode}"
    wiki = repo / "wiki" / "polities"
    wiki.mkdir(parents=True)
    (wiki / "a.md").write_text(
        "---\nstatus: draft\nstart_year: 1940\npolygon_source: geobr-ibge\npolygon_feature_year: 1940\n---\n",
        encoding="utf-8",
    )
    (wiki / "b.md").write_text(
        "---\nstatus: draft\nstart_year: 1950\npolygon_source: geobr-ibge\npolygon_feature_year: 1950\n---\n",
        encoding="utf-8",
    )
    out_dir = repo / "data" / "geodata" / "geobr-ibge"
    out_dir.mkdir(parents=True)
    existing = out_dir / "states.gpkg"
    existing.write_text("SENTINEL", encoding="utf-8")

    res = _run_fetch_r(repo, "geobr-ibge", stub_r_lib, mode=mode)
    assert "there is no package called" not in res.stderr
    assert res.returncode != 0
    assert existing.read_text(encoding="utf-8") == "SENTINEL"
    assert _list_entries(out_dir) == ["states.gpkg"]


def test_mapspain_ign_spaces_in_path_and_atomic_write(
    tmp_path: Path, stub_r_lib: tuple[Path, str]
) -> None:
    repo = tmp_path / "repo with spaces"
    res = _run_fetch_r(repo, "mapspain-ign", stub_r_lib, mode="ok")
    assert res.returncode == 0, res.stderr
    out_gpkg = repo / "data" / "geodata" / "mapspain-ign" / "provinces.gpkg"
    assert out_gpkg.exists()
    rows = _read_gpkg_rows(out_gpkg)
    assert len(rows) == 1
    assert rows[0]["cpro"] == "28"
    assert rows[0]["_geom_empty"] is False

    out_gpkg.write_text("SENTINEL", encoding="utf-8")
    res_fail = _run_fetch_r(repo, "mapspain-ign", stub_r_lib, mode="bad_crs")
    assert "there is no package called" not in res_fail.stderr
    assert res_fail.returncode != 0
    assert out_gpkg.read_text(encoding="utf-8") == "SENTINEL"
    assert _list_entries(out_gpkg.parent) == ["provinces.gpkg"]


@pytest.mark.parametrize("mode", ["missing_cpro", "empty_geom"])
def test_mapspain_ign_rejects_missing_cpro_or_empty_geom(
    tmp_path: Path, stub_r_lib: tuple[Path, str], mode: str
) -> None:
    repo = tmp_path / f"repo_{mode}"
    res = _run_fetch_r(repo, "mapspain-ign", stub_r_lib, mode=mode)
    assert "there is no package called" not in res.stderr
    assert res.returncode != 0
    assert not (repo / "data" / "geodata" / "mapspain-ign" / "provinces.gpkg").exists()


def test_usaboundaries_no_jsonlite_spaces_single_quotes_null_year_na_and_dedup(
    tmp_path: Path, stub_r_lib: tuple[Path, str]
) -> None:
    repo = tmp_path / "repo with spaces"
    wiki = repo / "wiki" / "polities"
    wiki.mkdir(parents=True)
    (wiki / "usa-ny-1.md").write_text(
        "---\npolity_code: USA-NY-1850-2025\nstatus: draft\nstart_year: 1850\n"
        "polygon_source: 'usaboundaries-newberry'\npolygon_feature_id: 'NY'\npolygon_feature_year: null\n---\n",
        encoding="utf-8",
    )
    (wiki / "usa-ny-2.md").write_text(
        "---\npolity_code: USA-NY-DUP\nstatus: draft\nstart_year: 1850\n"
        "polygon_source: usaboundaries-newberry\npolygon_feature_id: NY\npolygon_feature_year: 1850\n---\n",
        encoding="utf-8",
    )
    (wiki / "usa-dead.md").write_text(
        "---\npolity_code: USA-TX-DEAD\nstatus: retired\nstart_year: 1860\n"
        "polygon_source: usaboundaries-newberry\npolygon_feature_id: TX\npolygon_feature_year: 1860\n---\n",
        encoding="utf-8",
    )

    res = _run_fetch_r(repo, "usaboundaries-newberry", stub_r_lib, mode="ok")
    assert res.returncode == 0, res.stderr
    out_gpkg = repo / "data" / "geodata" / "usaboundaries-newberry" / "states.gpkg"
    assert out_gpkg.exists()
    rows = _read_gpkg_rows(out_gpkg)
    assert len(rows) == 1, f"expected 1 deduped non-NA row, got {rows}"
    assert rows[0]["state_abbr"] == "NY"
    assert rows[0]["start_year"] == 1850
    assert rows[0]["end_year"] == 1850
    assert rows[0]["_geom_empty"] is False


@pytest.mark.parametrize("mode", ["missing_second", "empty_geom", "bad_crs"])
def test_usaboundaries_fails_loudly_and_preserves_existing_gpkg(
    tmp_path: Path, stub_r_lib: tuple[Path, str], mode: str
) -> None:
    repo = tmp_path / f"repo_{mode}"
    wiki = repo / "wiki" / "polities"
    wiki.mkdir(parents=True)
    (wiki / "ny1.md").write_text(
        "---\nstatus: draft\nstart_year: 1850\npolygon_source: usaboundaries-newberry\n"
        "polygon_feature_id: NY\npolygon_feature_year: 1850\n---\n",
        encoding="utf-8",
    )
    if mode == "missing_second":
        (wiki / "ny2.md").write_text(
            "---\nstatus: draft\nstart_year: 1860\npolygon_source: usaboundaries-newberry\n"
            "polygon_feature_id: NY\npolygon_feature_year: 1860\n---\n",
            encoding="utf-8",
        )
    out_dir = repo / "data" / "geodata" / "usaboundaries-newberry"
    out_dir.mkdir(parents=True)
    existing = out_dir / "states.gpkg"
    existing.write_text("SENTINEL", encoding="utf-8")

    res = _run_fetch_r(repo, "usaboundaries-newberry", stub_r_lib, mode=mode)
    assert "there is no package called" not in res.stderr
    assert "unused jsonlite" not in res.stderr
    assert res.returncode != 0
    assert existing.read_text(encoding="utf-8") == "SENTINEL"
    assert _list_entries(out_dir) == ["states.gpkg"]


# ---------------------------------------------------------------------------
# 4. scripts/test_saudi_yemen_periods.py & syntax gates
# ---------------------------------------------------------------------------


def _load_saudi_module():
    spec = importlib.util.spec_from_file_location("test_saudi_yemen_periods_mod", SAUDI_TEST)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_saudi_yemen_importable_from_repo_root_without_scripts_on_syspath() -> None:
    res = subprocess.run(
        [
            sys.executable,
            "-c",
            "import importlib.util, pathlib; "
            f"p = pathlib.Path({str(SAUDI_TEST)!r}); "
            "s = importlib.util.spec_from_file_location('syp', p); "
            "m = importlib.util.module_from_spec(s); s.loader.exec_module(m); "
            "assert callable(m.reporting_period)",
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, res.stderr


def test_saudi_yemen_handles_empty_frontmatter_embedded_dashes_and_templates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    wiki = tmp_path / "wiki" / "polities"
    wiki.mkdir(parents=True)
    (wiki / "empty.md").write_text("---\n---\nBody\n", encoding="utf-8")
    (wiki / "_template.md").write_text(
        "---\npolity_code: SAU-TEMPLATE\niso3: SAU\nstatus: draft\nstart_year: 1924\nend_year: 2000\n---\n",
        encoding="utf-8",
    )
    (wiki / "sau-1924-2000.md").write_text(
        '---\nnote: "border --- pre-2000"\npolity_code: SAU-1924-2000\niso3: SAU\nstatus: draft\n'
        "start_year: 1924\nend_year: 2000\npolygon_source: cshapes-2.0\n"
        "polygon_feature_id: 670\npolygon_feature_year: 1935\n---\n",
        encoding="utf-8",
    )

    monkeypatch.syspath_prepend(str(REPO_ROOT / "scripts"))
    mod = _load_saudi_module()
    monkeypatch.setattr(mod, "ROOT", tmp_path)
    rows = mod.reporting_period("SAU", 1995)
    assert [r["polity_code"] for r in rows] == ["SAU-1924-2000"]


def test_saudi_yemen_handles_null_start_or_end_year(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    wiki = tmp_path / "wiki" / "polities"
    wiki.mkdir(parents=True)
    (wiki / "sau-null-start.md").write_text(
        "---\npolity_code: SAU-NULL-START\niso3: SAU\nstatus: draft\nstart_year: null\nend_year: 2000\n---\n",
        encoding="utf-8",
    )
    (wiki / "sau-null-end.md").write_text(
        "---\npolity_code: SAU-NULL-END\niso3: SAU\nstatus: draft\nstart_year: 1924\nend_year: null\n---\n",
        encoding="utf-8",
    )
    (wiki / "sau-1924-2000.md").write_text(
        "---\npolity_code: SAU-1924-2000\niso3: SAU\nstatus: draft\nstart_year: 1924\nend_year: 2000\n---\n",
        encoding="utf-8",
    )

    monkeypatch.syspath_prepend(str(REPO_ROOT / "scripts"))
    mod = _load_saudi_module()
    monkeypatch.setattr(mod, "ROOT", tmp_path)
    rows = mod.reporting_period("SAU", 1995)
    assert [r["polity_code"] for r in rows] == ["SAU-1924-2000"]
    assert mod.reporting_period("SAU", 2000) == []


def test_all_shell_and_r_scripts_parse_cleanly() -> None:
    for sh in ALL_SHELL_SCRIPTS:
        res = subprocess.run(["bash", "-n", str(sh)], capture_output=True, text=True)
        assert res.returncode == 0, f"bash -n failed on {sh}: {res.stderr}"

    if shutil.which("Rscript") is not None:
        for rf in ALL_R_FETCHERS:
            res = subprocess.run(
                ["Rscript", "--vanilla", "-e", f"parse(file = {str(rf)!r})"],
                capture_output=True,
                text=True,
            )
            assert res.returncode == 0, f"R parse failed on {rf}: {res.stderr}"
