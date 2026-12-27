"""Comprehensive offline synthetic invariant tests for core polity validators.

Each test class exercises both positive (valid synthetic fixtures pass with exit
code 0) and negative (planted defects fail with exit code 1 or 2 and report the
expected diagnostic) invariants for seven core registry validators:

1. ``scripts/validate_period_overlaps.py``
2. ``scripts/validate_period_gaps.py``
3. ``scripts/validate_chain_integrity.py``
4. ``scripts/validate_code_year_agreement.py``
5. ``scripts/validate_composition_sums.py``
6. ``scripts/validate_iso_collisions.py``
7. ``scripts/validate_aliases.py``

All fixtures are generated strictly inside ``tmp_path`` with no reads from
committed ``data/final/``, ``wiki/``, SACO, or external networks.
"""
from __future__ import annotations

import ast
import csv
import importlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))


# ---------------------------------------------------------------------------
# Shared synthetic fixture helpers
# ---------------------------------------------------------------------------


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
    status: str = "verified",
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
        "polygon_source": "cshapes-2.0",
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


def _rect(lon0: float, lat0: float, lon1: float, lat1: float):
    shapely_geom = pytest.importorskip("shapely.geometry")
    return shapely_geom.Polygon(
        [
            (lon0, lat0),
            (lon1, lat0),
            (lon1, lat1),
            (lon0, lat1),
            (lon0, lat0),
        ]
    )


def _write_gpkg(path: Path, records: list[dict]) -> Path:
    gpd = pytest.importorskip("geopandas")
    path.parent.mkdir(parents=True, exist_ok=True)
    gdf = gpd.GeoDataFrame(records, crs="EPSG:4326")
    gdf.to_file(path, driver="GPKG")
    return path


def _read_int_constant(script_path: Path, name: str) -> int:
    """Read an integer top-level constant from a script without importing it."""
    tree = ast.parse(script_path.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == name:
                    val = ast.literal_eval(node.value)
                    if isinstance(val, int):
                        return val
    raise AssertionError(f"Constant {name!r} not found in {script_path}")


# ---------------------------------------------------------------------------
# 1. scripts/validate_period_overlaps.py
# ---------------------------------------------------------------------------


def _stage_period_overlaps(
    tmp_path: Path,
    monkeypatch,
    rows: list[dict],
    *,
    territory_families: dict | None = None,
    successor_map_rows: list[dict] | None = None,
    baseline_cross: frozenset = frozenset(),
):
    mod = importlib.import_module("validate_period_overlaps")
    pol = _write_csv(tmp_path / "polities_database.csv", POLITY_FIELDS, rows)
    manifest_path = tmp_path / "polities_manifest.json"
    if territory_families is not None:
        manifest_path.write_text(
            json.dumps({"territory_families": territory_families}),
            encoding="utf-8",
        )
    smap_path = tmp_path / "iso3_successor_map.csv"
    if successor_map_rows is not None:
        _write_csv(
            smap_path,
            [
                "modern_iso3",
                "year",
                "polity_code",
                "polity_iso3",
                "polity_name",
                "hop_depth",
            ],
            successor_map_rows,
        )
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "POLITIES", str(pol))
    monkeypatch.setattr(mod, "MANIFEST", str(manifest_path))
    monkeypatch.setattr(mod, "SUCCESSOR_MAP", str(smap_path))
    monkeypatch.setattr(mod, "BASELINE_CROSS_FAMILY", baseline_cross)
    return mod


class TestValidatePeriodOverlaps:
    def test_valid_contiguous_and_disjoint_linked_families_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            _polity_row("AAA-1800-1900", 1800, 1900),
            _polity_row("AAA-1900-1950", 1900, 1950),
            _polity_row("BBB-1950-2025", 1950, 2025),
            # Unlinked family CCC overlaps AAA and BBB in years — allowed.
            _polity_row("CCC-1800-2025", 1800, 2025),
        ]
        mod = _stage_period_overlaps(
            tmp_path,
            monkeypatch,
            rows,
            territory_families={"BBB": [{"family": "AAA"}]},
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 0
        assert "PASS:" in out

    def test_dead_rows_are_ignored_in_same_and_cross_family_overlaps(
        self, tmp_path, monkeypatch
    ):
        rows = [
            _polity_row("AAA-1800-1950", 1800, 1950),
            _polity_row("AAA-1850-1950", 1850, 1950, status="retired"),
            _polity_row("AAA-1900-1960", 1900, 1960, status="superseded"),
            _polity_row("BBB-1950-2025", 1950, 2025),
            _polity_row("BBB-1920-1960", 1920, 1960, status="retired"),
        ]
        mod = _stage_period_overlaps(
            tmp_path,
            monkeypatch,
            rows,
            territory_families={"BBB": [{"family": "AAA"}]},
        )
        assert mod.main() == 0

    def test_columns_govern_over_embedded_code_years(
        self, tmp_path, monkeypatch, capsys
    ):
        # Code looks overlapping (1922-1964 vs 1961-2025) but columns end at 1961.
        clean_rows = [
            _polity_row("AAA-1922-1964", 1922, 1961),
            _polity_row("BBB-1961-2025", 1961, 2025),
        ]
        mod = _stage_period_overlaps(
            tmp_path / "clean",
            monkeypatch,
            clean_rows,
            territory_families={"BBB": [{"family": "AAA"}]},
        )
        assert mod.main() == 0

        # Code looks adjacent (1800-1900 vs 1900-2000) but column end_year=1905 overlaps.
        dirty_rows = [
            _polity_row("AAA-1800-1900", 1800, 1905),
            _polity_row("AAA-1900-2000", 1900, 2000),
        ]
        mod = _stage_period_overlaps(
            tmp_path / "dirty",
            monkeypatch,
            dirty_rows,
            territory_families={"BBB": [{"family": "AAA"}]},
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "NEW same-family overlap" in out
        assert "1900-1905 (5 years)" in out

    def test_catches_planted_same_family_overlap(self, tmp_path, monkeypatch, capsys):
        rows = [
            _polity_row("AAA-1800-1955", 1800, 1955),
            _polity_row("AAA-1950-2025", 1950, 2025),
        ]
        mod = _stage_period_overlaps(
            tmp_path,
            monkeypatch,
            rows,
            territory_families={"BBB": [{"family": "AAA"}]},
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "NEW same-family overlap" in out
        assert "AAA-1800-1955" in out
        assert "AAA-1950-2025" in out
        assert "1950-1955 (5 years)" in out

    def test_exclusive_end_year_off_by_one_boundary(
        self, tmp_path, monkeypatch, capsys
    ):
        adjacent = [
            _polity_row("AAA-1800-1950", 1800, 1950),
            _polity_row("AAA-1950-2025", 1950, 2025),
        ]
        mod = _stage_period_overlaps(
            tmp_path / "adj",
            monkeypatch,
            adjacent,
            territory_families={"BBB": [{"family": "AAA"}]},
        )
        assert mod.main() == 0

        one_year_overlap = [
            _polity_row("AAA-1800-1951", 1800, 1951),
            _polity_row("AAA-1950-2025", 1950, 2025),
        ]
        mod = _stage_period_overlaps(
            tmp_path / "ov1",
            monkeypatch,
            one_year_overlap,
            territory_families={"BBB": [{"family": "AAA"}]},
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "1950-1951 (1 years)" in out

    def test_catches_planted_cross_family_overlap_via_manifest(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            _polity_row("AAA-1800-1960", 1800, 1960),
            _polity_row("BBB-1950-2025", 1950, 2025),
        ]
        mod = _stage_period_overlaps(
            tmp_path,
            monkeypatch,
            rows,
            territory_families={"BBB": [{"family": "AAA"}]},
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "NEW cross-family overlap" in out
        assert "1950-1960 (10 years)" in out

    def test_cross_family_fallback_reads_hop_depth_1_only(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            _polity_row("AAA-1800-1960", 1800, 1960),
            _polity_row("BBB-1950-2025", 1950, 2025),
            _polity_row("CCC-1950-2025", 1950, 2025),
        ]
        smap_rows = [
            {
                "modern_iso3": "BBB",
                "year": "1940",
                "polity_code": "AAA-1800-1960",
                "polity_iso3": "AAA",
                "polity_name": "Alpha",
                "hop_depth": "1",
            },
            {
                "modern_iso3": "CCC",
                "year": "1940",
                "polity_code": "AAA-1800-1960",
                "polity_iso3": "AAA",
                "polity_name": "Alpha",
                "hop_depth": "2",
            },
        ]
        mod = _stage_period_overlaps(
            tmp_path,
            monkeypatch,
            rows,
            territory_families=None,
            successor_map_rows=smap_rows,
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "BBB-1950-2025" in out
        assert "CCC-1950-2025" not in out

    def test_cross_family_baseline_is_bidirectional(
        self, tmp_path, monkeypatch, capsys
    ):
        baseline = frozenset({("AAA-1800-1960", "BBB-1950-2025")})
        overlapping = [
            _polity_row("AAA-1800-1960", 1800, 1960),
            _polity_row("BBB-1950-2025", 1950, 2025),
        ]
        mod = _stage_period_overlaps(
            tmp_path / "ov",
            monkeypatch,
            overlapping,
            territory_families={"BBB": [{"family": "AAA"}]},
            baseline_cross=baseline,
        )
        assert mod.main() == 0

        resolved = [
            _polity_row("AAA-1800-1950", 1800, 1950),
            _polity_row("BBB-1950-2025", 1950, 2025),
        ]
        mod = _stage_period_overlaps(
            tmp_path / "resolved",
            monkeypatch,
            resolved,
            territory_families={"BBB": [{"family": "AAA"}]},
            baseline_cross=baseline,
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "remove the pair from the baseline" in out

    def test_fails_loudly_when_no_territory_links_available(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [_polity_row("AAA-1800-2025", 1800, 2025)]
        mod = _stage_period_overlaps(
            tmp_path,
            monkeypatch,
            rows,
            territory_families=None,
            successor_map_rows=None,
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "checked NOTHING" in out


# ---------------------------------------------------------------------------
# 2. scripts/validate_period_gaps.py
# ---------------------------------------------------------------------------


def _stage_period_gaps(
    tmp_path: Path,
    monkeypatch,
    rows: list[dict],
    *,
    baseline: frozenset = frozenset(),
    short_accepted: dict | None = None,
    successor_map_rows: list[dict] | None = None,
):
    mod = importlib.import_module("validate_period_gaps")
    db = _write_csv(tmp_path / "polities_database.csv", POLITY_FIELDS, rows)
    smap = tmp_path / "iso3_successor_map.csv"
    if successor_map_rows is not None:
        _write_csv(
            smap,
            [
                "modern_iso3",
                "year",
                "polity_code",
                "polity_iso3",
                "polity_name",
                "hop_depth",
            ],
            successor_map_rows,
        )
    monkeypatch.setattr(mod, "DB", str(db))
    monkeypatch.setattr(mod, "ALIAS", str(tmp_path / "missing_alias.csv"))
    monkeypatch.setattr(mod, "SUCCESSOR_MAP", str(smap))
    monkeypatch.setattr(mod, "BASELINE", baseline)
    monkeypatch.setattr(mod, "SHORT_GAP_ACCEPTED", dict(short_accepted or {}))
    return mod


class TestValidatePeriodGaps:
    def test_valid_contiguous_multi_period_and_single_period_families_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            _polity_row("AAA-1800-1880", 1800, 1880, iso3="AAA"),
            _polity_row("AAA-1880-1950", 1880, 1950, iso3="AAA"),
            _polity_row("AAA-1950-2025", 1950, 2025, iso3="AAA"),
            _polity_row("BBB-1850-2025", 1850, 2025, iso3="BBB"),
        ]
        mod = _stage_period_gaps(tmp_path, monkeypatch, rows)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 0
        assert "PASS:" in out

    @pytest.mark.parametrize("gap_years", [1, 2])
    def test_catches_planted_short_gaps(
        self, tmp_path, monkeypatch, capsys, gap_years
    ):
        end_first = 1950 - gap_years
        rows = [
            _polity_row(f"AAA-1800-{end_first}", 1800, end_first),
            _polity_row("AAA-1950-2025", 1950, 2025),
        ]
        mod = _stage_period_gaps(tmp_path, monkeypatch, rows)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "SHORT gap" in out
        assert f"({gap_years}y)" in out

    def test_short_gap_rejected_in_baseline_but_accepted_in_short_gap_accepted(
        self, tmp_path, monkeypatch, capsys
    ):
        pair = ("AAA-1800-1949", "AAA-1950-2025")
        rows = [
            _polity_row("AAA-1800-1949", 1800, 1949),
            _polity_row("AAA-1950-2025", 1950, 2025),
        ]
        mod = _stage_period_gaps(
            tmp_path / "in_baseline",
            monkeypatch,
            rows,
            baseline=frozenset({pair}),
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "short gap sitting in BASELINE" in out

        mod = _stage_period_gaps(
            tmp_path / "accepted",
            monkeypatch,
            rows,
            short_accepted={pair: "covered by FED-1940-1955"},
        )
        assert mod.main() == 0

    def test_catches_planted_unbaselined_long_gap(self, tmp_path, monkeypatch, capsys):
        rows = [
            _polity_row("AAA-1800-1940", 1800, 1940),
            _polity_row("AAA-1950-2025", 1950, 2025),
        ]
        mod = _stage_period_gaps(tmp_path, monkeypatch, rows)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "NEW gap" in out
        assert "1940-1949" in out

    def test_baselines_are_bidirectional(self, tmp_path, monkeypatch, capsys):
        long_pair = ("AAA-1800-1940", "AAA-1950-2025")
        gapped_rows = [
            _polity_row("AAA-1800-1940", 1800, 1940),
            _polity_row("AAA-1950-2025", 1950, 2025),
        ]
        mod = _stage_period_gaps(
            tmp_path / "long_ok",
            monkeypatch,
            gapped_rows,
            baseline=frozenset({long_pair}),
        )
        assert mod.main() == 0

        closed_rows = [
            _polity_row("AAA-1800-1950", 1800, 1950),
            _polity_row("AAA-1950-2025", 1950, 2025),
        ]
        mod = _stage_period_gaps(
            tmp_path / "long_stale",
            monkeypatch,
            closed_rows,
            baseline=frozenset({long_pair}),
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "remove the pair from BASELINE" in out

        mod = _stage_period_gaps(
            tmp_path / "short_stale",
            monkeypatch,
            closed_rows,
            short_accepted={("AAA-1800-1949", "AAA-1950-2025"): "no longer gapped"},
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "SHORT_GAP_ACCEPTED" in out

    def test_covered_elsewhere_uses_same_iso3_and_successor_map(self):
        mod = importlib.import_module("validate_period_gaps")
        rows = [
            _polity_row("AAA-1800-1920", 1800, 1920, iso3="AAA"),
            _polity_row("COL-1900-1950", 1900, 1950, iso3="AAA"),
            # Exclusive end_year=1930 does NOT cover 1930.
            _polity_row("END-1900-1930", 1900, 1930, iso3="AAA"),
        ]
        smap = {
            ("AAA", 1930): [("FED-1918-1993", 1), ("EMP-1800-1918", 2)],
        }
        covered = mod.covered_elsewhere(
            rows, smap, ("AAA",), 1930, {"AAA-1800-1920", "AAA-1950-2025"}
        )
        assert "COL-1900-1950" in covered
        assert "END-1900-1930" not in covered
        assert "FED-1918-1993" in covered
        assert "EMP-1800-1918 (map depth 2)" in covered


# ---------------------------------------------------------------------------
# 3. scripts/validate_chain_integrity.py
# ---------------------------------------------------------------------------


def _stage_chain(
    tmp_path: Path,
    monkeypatch,
    rows: list[dict],
    *,
    pages: dict[str, str] | None = None,
    baseline_ceiling: dict | None = None,
    baseline_links: dict | None = None,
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
    monkeypatch.setattr(mod, "BASELINE_CEILING", dict(baseline_ceiling or {}))
    monkeypatch.setattr(mod, "BASELINE_LINKS", dict(baseline_links or {}))
    monkeypatch.setattr(
        mod,
        "BASELINE_ASYMMETRY",
        {"successor_only": succ_only, "predecessor_only": pred_only},
    )
    return mod


class TestValidateChainIntegrity:
    def test_valid_split_merge_chain_and_baselined_dead_ceiling_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        mod = importlib.import_module("validate_chain_integrity")
        c = mod.CEILING
        rows = [
            _polity_row("AAA-1800-1900", 1800, 1900, successor="BBB-1900-1950; CCC-1900-1950"),
            _polity_row(
                "BBB-1900-1950",
                1900,
                1950,
                predecessor="AAA-1800-1900",
                successor=f"DDD-1950-{c}",
            ),
            _polity_row(
                "CCC-1900-1950",
                1900,
                1950,
                predecessor="AAA-1800-1900",
                successor=f"DDD-1950-{c}",
            ),
            _polity_row(
                f"DDD-1950-{c}",
                1950,
                c,
                predecessor="BBB-1900-1950, CCC-1900-1950",
            ),
            _polity_row(
                f"OLD-1800-{c}",
                1800,
                c,
                status="superseded",
                successor="AAA-1800-1900",
            ),
        ]
        pages = {
            "aaa-1800-1900.md": (
                "---\npolity_code: AAA-1800-1900\n---\n"
                "Succeeded by [BBB](bbb-1900-1950.md) and [CCC](ccc-1900-1950.md).\n"
                "Notes on `AAA-1800-1900` remain valid when not self-replacing.\n"
            ),
            "bbb-1900-1950.md": f"---\npolity_code: BBB-1900-1950\n---\nSee [DDD](ddd-1950-{c}.md).\n",
            "ccc-1900-1950.md": f"---\npolity_code: CCC-1900-1950\n---\nSee [DDD](ddd-1950-{c}.md).\n",
            f"ddd-1950-{c}.md": (
                f"---\npolity_code: DDD-1950-{c}\n---\n"
                f"Replaced `OLD-1800-{c}`.\n"
            ),
        }
        mod = _stage_chain(
            tmp_path,
            monkeypatch,
            rows,
            pages=pages,
            baseline_ceiling={f"OLD-1800-{c}": "superseded wrapper"},
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 0
        assert "PASS:" in out

    def test_signal_a_catches_dead_predecessor_and_successor_targets(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            _polity_row(
                "AAA-1900-1950",
                1900,
                1950,
                predecessor="GHOST-1800-1900",
                successor="PHANTOM-1950-2025",
            ),
        ]
        mod = _stage_chain(tmp_path, monkeypatch, rows)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "DEAD TARGET: AAA-1900-1950 predecessor -> GHOST-1800-1900" in out
        assert "DEAD TARGET: AAA-1900-1950 successor -> PHANTOM-1950-2025" in out

    def test_signal_b_catches_successor_impossible_order(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            _polity_row("AAA-1920-1960", 1920, 1960, successor="BBB-1800-1912"),
            _polity_row("BBB-1800-1912", 1800, 1912),
            # Exact boundary yt[1] == ya[0] is also impossible.
            _polity_row("CCC-1920-1960", 1920, 1960, successor="DDD-1800-1920"),
            _polity_row("DDD-1800-1920", 1800, 1920),
        ]
        mod = _stage_chain(tmp_path, monkeypatch, rows, succ_only=2)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "IMPOSSIBLE ORDER: AAA-1920-1960" in out
        assert "IMPOSSIBLE ORDER: CCC-1920-1960" in out

    def test_signal_c_catches_pure_successor_two_cycle_and_three_cycle(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            _polity_row("AAA-1900-1950", 1900, 1950, successor="BBB-1900-1950"),
            _polity_row("BBB-1900-1950", 1900, 1950, successor="AAA-1900-1950"),
            _polity_row("XXX-1900-1950", 1900, 1950, successor="YYY-1900-1950"),
            _polity_row("YYY-1900-1950", 1900, 1950, successor="ZZZ-1900-1950"),
            _polity_row("ZZZ-1900-1950", 1900, 1950, successor="XXX-1900-1950"),
        ]
        mod = _stage_chain(tmp_path, monkeypatch, rows, succ_only=5)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "CYCLE:" in out
        assert "AAA-1900-1950" in out
        assert "XXX-1900-1950" in out

    def test_signal_d_ceiling_live_unbaselined_dead_and_stale_baseline(
        self, tmp_path, monkeypatch, capsys
    ):
        c = importlib.import_module("validate_chain_integrity").CEILING
        # Live row at ceiling declaring a successor fails.
        live_rows = [
            _polity_row(f"AAA-1900-{c}", 1900, c, successor=f"BBB-1950-{c}"),
            _polity_row(f"BBB-1950-{c}", 1950, c, predecessor=f"AAA-1900-{c}"),
        ]
        mod = _stage_chain(tmp_path / "live", monkeypatch, live_rows)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "LIVE CEILING:" in out

        # Dead row at ceiling declaring a successor without BASELINE_CEILING fails.
        dead_rows = [
            _polity_row(
                f"OLD-1900-{c}", 1900, c, status="retired", successor="AAA-1900-1950"
            ),
            _polity_row("AAA-1900-1950", 1900, 1950),
        ]
        mod = _stage_chain(tmp_path / "dead", monkeypatch, dead_rows)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "LIVE CEILING:" in out
        assert "not baselined" in out

        # Stale BASELINE_CEILING entry fails.
        stale_rows = [_polity_row(f"OLD-1900-{c}", 1900, c, status="retired")]
        mod = _stage_chain(
            tmp_path / "stale",
            monkeypatch,
            stale_rows,
            baseline_ceiling={f"OLD-1900-{c}": "no longer has successor"},
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "BASELINE_CEILING" in out

    def test_signal_e_broken_national_page_link_and_bidirectional_baseline(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [_polity_row("AAA-1800-1900", 1800, 1900)]
        broken_pages = {
            "aaa-1800-1900.md": "---\npolity_code: AAA-1800-1900\n---\nSee [Z](zzz-1800-1900.md).\n"
        }
        mod = _stage_chain(tmp_path / "unbaselined", monkeypatch, rows, pages=broken_pages)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "BROKEN PAGE LINK:" in out
        assert "zzz-1800-1900.md" in out

        bl = {("aaa-1800-1900.md", "zzz-1800-1900"): "todo"}
        mod = _stage_chain(
            tmp_path / "baselined",
            monkeypatch,
            rows,
            pages=broken_pages,
            baseline_links=bl,
        )
        assert mod.main() == 0

        fixed_pages = {
            **broken_pages,
            "zzz-1800-1900.md": "---\npolity_code: ZZZ-1800-1900\n---\nExists now.\n",
        }
        mod = _stage_chain(
            tmp_path / "stale",
            monkeypatch,
            rows,
            pages=fixed_pages,
            baseline_links=bl,
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "BASELINE_LINKS" in out

    def test_signal_f_asymmetry_bidirectional_and_excludes_dead_rows(
        self, tmp_path, monkeypatch, capsys
    ):
        # One-way successor above pinned count fails.
        succ_asym = [
            _polity_row("AAA-1800-1900", 1800, 1900, successor="AAA-1900-2000"),
            _polity_row("AAA-1900-2000", 1900, 2000),
        ]
        mod = _stage_chain(tmp_path / "succ_up", monkeypatch, succ_asym, succ_only=0)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "ASYMMETRY: 1 successor-only" in out

        # One-way predecessor above pinned count fails.
        pred_asym = [
            _polity_row("AAA-1800-1900", 1800, 1900),
            _polity_row("AAA-1900-2000", 1900, 2000, predecessor="AAA-1800-1900"),
        ]
        mod = _stage_chain(tmp_path / "pred_up", monkeypatch, pred_asym, pred_only=0)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "ASYMMETRY: 1 predecessor-only" in out

        # Actual count lower than pinned baseline fails bidirectionally.
        sym = [
            _polity_row("AAA-1800-1900", 1800, 1900, successor="AAA-1900-2000"),
            _polity_row("AAA-1900-2000", 1900, 2000, predecessor="AAA-1800-1900"),
        ]
        mod = _stage_chain(tmp_path / "down", monkeypatch, sym, succ_only=1)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "DOWN from 1" in out

        # Asymmetric edge on a dead row does not inflate live asymmetry counts.
        dead_asym = [
            *sym,
            _polity_row(
                "OLD-1800-1900",
                1800,
                1900,
                status="retired",
                successor="AAA-1900-2000",
            ),
        ]
        mod = _stage_chain(tmp_path / "dead_ignored", monkeypatch, dead_asym, succ_only=0)
        assert mod.main() == 0

    def test_signal_g_catches_superseded_self_claim(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [_polity_row("AAA-1900-2025", 1900, 2025)]
        pages = {
            "aaa-1900-2025.md": (
                "---\npolity_code: AAA-1900-2025\n---\n"
                "Updated span, superseded `AAA-1900-2025`.\n"
            )
        }
        mod = _stage_chain(tmp_path, monkeypatch, rows, pages=pages)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "SELF-REPLACING PAGE:" in out

    def test_missing_csv_exits_2(self, tmp_path, monkeypatch):
        mod = importlib.import_module("validate_chain_integrity")
        monkeypatch.setattr(mod, "CSV_PATH", str(tmp_path / "missing.csv"))
        assert mod.main() == 2


# ---------------------------------------------------------------------------
# 4. scripts/validate_code_year_agreement.py
# ---------------------------------------------------------------------------


def _stage_code_year(
    tmp_path: Path,
    monkeypatch,
    rows: list[dict],
    *,
    baseline: dict | None = None,
):
    mod = importlib.import_module("validate_code_year_agreement")
    csv_path = _write_csv(tmp_path / "polities_database.csv", POLITY_FIELDS, rows)
    monkeypatch.setattr(mod, "CSV_PATH", str(csv_path))
    monkeypatch.setattr(mod, "BASELINE", dict(baseline or {}))
    return mod


class TestValidateCodeYearAgreement:
    def test_valid_national_subnational_and_non_periodized_codes_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            _polity_row("AAA-1850-1950", 1850, 1950),
            _polity_row("ITA-ABM-1861-2025", 1861, 2025, ptype="subnational"),
            # Non-periodized aggregate has no YYYY-YYYY suffix and is skipped.
            _polity_row("ROW", "", "", ptype="aggregate"),
        ]
        mod = _stage_code_year(tmp_path, monkeypatch, rows)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 0
        assert "PASS:" in out

    def test_catches_national_start_and_end_year_mismatches(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            _polity_row("AAA-1850-1950", 1851, 1950),
            _polity_row("BBB-1922-1964", 1922, 1961),
        ]
        mod = _stage_code_year(tmp_path, monkeypatch, rows)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "AAA-1850-1950" in out
        assert "code says 1850-1950, columns say 1851-1950" in out
        assert "BBB-1922-1964" in out
        assert "code says 1922-1964, columns say 1922-1961" in out

    def test_catches_non_integer_years_on_periodized_code(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            _polity_row("AAA-1850-1950", "", 1950),
            _polity_row("BBB-1850-1950", 1850, "NA"),
        ]
        mod = _stage_code_year(tmp_path, monkeypatch, rows)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "AAA-1850-1950" in out
        assert "BBB-1850-1950" in out
        assert "not an integer" in out

    def test_baseline_is_bidirectional(self, tmp_path, monkeypatch, capsys):
        bl = {"TAN-1922-1964": "open historical dating decision"}
        mod = _stage_code_year(
            tmp_path / "open",
            monkeypatch,
            [_polity_row("TAN-1922-1964", 1922, 1961)],
            baseline=bl,
        )
        assert mod.main() == 0

        mod = _stage_code_year(
            tmp_path / "resolved",
            monkeypatch,
            [_polity_row("TAN-1922-1964", 1922, 1964)],
            baseline=bl,
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "remove them from BASELINE" in out

    def test_missing_csv_exits_2(self, tmp_path, monkeypatch):
        mod = importlib.import_module("validate_code_year_agreement")
        monkeypatch.setattr(mod, "CSV_PATH", str(tmp_path / "missing.csv"))
        assert mod.main() == 2


# ---------------------------------------------------------------------------
# 5. scripts/validate_composition_sums.py
# ---------------------------------------------------------------------------


def _stage_composition(
    tmp_path: Path,
    monkeypatch,
    db_rows: list[dict],
    gpkg_records: list[dict],
    comp_rows: list[dict],
    *,
    alias_rows: list[dict] | None = None,
    overlap_rows: list[dict] | None = None,
    sum_baseline: frozenset = frozenset(),
    containment_baseline: frozenset = frozenset(),
    create_evidence: bool = True,
):
    mod = importlib.import_module("validate_composition_sums")
    if create_evidence:
        ev = tmp_path / "wiki" / "polities" / "ev.md"
        ev.parent.mkdir(parents=True, exist_ok=True)
        ev.write_text("# evidence\n", encoding="utf-8")
    pol_csv = _write_csv(tmp_path / "polities_database.csv", POLITY_FIELDS, db_rows)
    pol_gpkg = _write_gpkg(tmp_path / "polities_database.gpkg", gpkg_records)
    alias_csv = _write_csv(
        tmp_path / "label_alias_map.csv",
        ["source_label", "source", "year_start", "year_end", "polity_code"],
        alias_rows or [],
    )
    reg_csv = _write_csv(
        tmp_path / "polity_composition.csv",
        [
            "whole_code",
            "part_code",
            "relation",
            "overlap_sources",
            "disposition",
            "evidence",
        ],
        comp_rows,
    )
    ov_csv = tmp_path / "composition_overlaps.csv"
    if overlap_rows is not None:
        _write_csv(
            ov_csv,
            [
                "whole_code",
                "part_code",
                "source",
                "year_first",
                "year_last",
                "whole_labels",
                "part_labels",
                "shared_cells",
            ],
            overlap_rows,
        )
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "POLITIES_CSV", str(pol_csv))
    monkeypatch.setattr(mod, "POLITIES_GPKG", str(pol_gpkg))
    monkeypatch.setattr(mod, "ALIAS_MAP", str(alias_csv))
    monkeypatch.setattr(mod, "REGISTRY", str(reg_csv))
    monkeypatch.setattr(mod, "OVERLAP_TABLE", str(ov_csv))
    monkeypatch.setattr(mod, "SUM_BASELINE", sum_baseline)
    monkeypatch.setattr(mod, "CONTAINMENT_BASELINE", containment_baseline)
    monkeypatch.setattr(sys, "argv", ["validate_composition_sums.py"])
    return mod


def _comp_row(
    whole: str,
    part: str,
    *,
    relation: str = "partition",
    overlap_sources: str = "",
    disposition: str = "none",
    evidence: str = "wiki/polities/ev.md",
) -> dict:
    return {
        "whole_code": whole,
        "part_code": part,
        "relation": relation,
        "overlap_sources": overlap_sources,
        "disposition": disposition,
        "evidence": evidence,
    }


class TestValidateCompositionSums:
    def test_valid_partition_and_nested_compositions_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        db_rows = [
            _polity_row("FED-1900-1960", 1900, 1960),
            _polity_row("PA-1900-1960", 1900, 1960),
            _polity_row("PB-1900-1960", 1900, 1960),
            _polity_row("EMP-1900-1960", 1900, 1960),
            _polity_row("SUB-1900-1960", 1900, 1960),
        ]
        # In ESRI:54034, equal-latitude rectangles [0,1]x[0,1] + [1,2]x[0,1] == [0,2]x[0,1].
        gpkg = [
            {"polity_code": "FED-1900-1960", "geometry": _rect(0, 0, 2, 1)},
            {"polity_code": "PA-1900-1960", "geometry": _rect(0, 0, 1, 1)},
            {"polity_code": "PB-1900-1960", "geometry": _rect(1, 0, 2, 1)},
            {"polity_code": "EMP-1900-1960", "geometry": _rect(5, 0, 7, 2)},
            {"polity_code": "SUB-1900-1960", "geometry": _rect(5, 0, 6, 1)},
        ]
        comp = [
            _comp_row("FED-1900-1960", "PA-1900-1960", relation="partition"),
            _comp_row("FED-1900-1960", "PB-1900-1960", relation="partition"),
            # Nested part is 25% of EMP — not subject to Check A sum identity.
            _comp_row("EMP-1900-1960", "SUB-1900-1960", relation="nested"),
        ]
        mod = _stage_composition(tmp_path, monkeypatch, db_rows, gpkg, comp)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 0
        assert "PASS:" in out

    def test_check_r_catches_registry_integrity_defects(
        self, tmp_path, monkeypatch, capsys
    ):
        db_rows = [
            _polity_row("WHL-1900-1960", 1900, 1960),
            _polity_row("DEAD-1900-1960", 1900, 1960, status="retired"),
            _polity_row("DISJ-1960-2000", 1960, 2000),
            _polity_row("NOGEOM-1900-1960", 1900, 1960),
        ]
        gpkg = [
            {"polity_code": "WHL-1900-1960", "geometry": _rect(0, 0, 2, 1)},
            {"polity_code": "DEAD-1900-1960", "geometry": _rect(0, 0, 1, 1)},
            {"polity_code": "DISJ-1960-2000", "geometry": _rect(1, 0, 2, 1)},
        ]
        comp = [
            _comp_row("WHL-1900-1960", "GHOST-1900-1960", relation="nested"),
            _comp_row(
                "WHL-1900-1960",
                "DEAD-1900-1960",
                relation="invalid_rel",
                disposition="invalid_disp",
                evidence="wiki/polities/missing.md",
            ),
            _comp_row("WHL-1900-1960", "DISJ-1960-2000", relation="nested"),
            _comp_row("WHL-1900-1960", "NOGEOM-1900-1960", relation="nested"),
        ]
        mod = _stage_composition(tmp_path, monkeypatch, db_rows, gpkg, comp)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "GHOST-1900-1960 is not a row of the database" in out
        assert "DEAD-1900-1960 is retired" in out
        assert "relation must be one of" in out
        assert "disposition must be one of" in out
        assert "evidence page 'wiki/polities/missing.md' does not exist" in out
        assert "do not overlap" in out
        assert "NOGEOM-1900-1960: registered in a composition but carries no geometry" in out

    def test_empty_registry_and_missing_input_exit_2(self, tmp_path, monkeypatch):
        db_rows = [_polity_row("FED-1900-1960", 1900, 1960)]
        gpkg = [{"polity_code": "FED-1900-1960", "geometry": _rect(0, 0, 1, 1)}]
        mod = _stage_composition(tmp_path / "empty", monkeypatch, db_rows, gpkg, [])
        assert mod.main() == 2

        monkeypatch.setattr(mod, "POLITIES_CSV", str(tmp_path / "absent.csv"))
        assert mod.main() == 2

    def test_check_a_catches_partition_under_sum_and_over_sum(
        self, tmp_path, monkeypatch, capsys
    ):
        # Under-sum: single half-width part (ratio 0.50).
        db_under = [
            _polity_row("FED-1900-1960", 1900, 1960),
            _polity_row("PA-1900-1960", 1900, 1960),
        ]
        gpkg_under = [
            {"polity_code": "FED-1900-1960", "geometry": _rect(0, 0, 2, 1)},
            {"polity_code": "PA-1900-1960", "geometry": _rect(0, 0, 1, 1)},
        ]
        mod = _stage_composition(
            tmp_path / "under",
            monkeypatch,
            db_under,
            gpkg_under,
            [_comp_row("FED-1900-1960", "PA-1900-1960", relation="partition")],
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "A FED-1900-1960:" in out

        # Over-sum: two parts overlap in the middle (ratio 1.50).
        db_over = [
            _polity_row("FED-1900-1960", 1900, 1960),
            _polity_row("PA-1900-1960", 1900, 1960),
            _polity_row("PB-1900-1960", 1900, 1960),
        ]
        gpkg_over = [
            {"polity_code": "FED-1900-1960", "geometry": _rect(0, 0, 2, 1)},
            {"polity_code": "PA-1900-1960", "geometry": _rect(0, 0, 1.5, 1)},
            {"polity_code": "PB-1900-1960", "geometry": _rect(0.5, 0, 2, 1)},
        ]
        comp_over = [
            _comp_row("FED-1900-1960", "PA-1900-1960", relation="partition"),
            _comp_row("FED-1900-1960", "PB-1900-1960", relation="partition"),
        ]
        mod = _stage_composition(
            tmp_path / "over", monkeypatch, db_over, gpkg_over, comp_over
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "A FED-1900-1960:" in out

    def test_check_a_sum_baseline_is_bidirectional(self, tmp_path, monkeypatch, capsys):
        db_rows = [
            _polity_row("FED-1900-1960", 1900, 1960),
            _polity_row("PA-1900-1960", 1900, 1960),
        ]
        gpkg_off = [
            {"polity_code": "FED-1900-1960", "geometry": _rect(0, 0, 2, 1)},
            {"polity_code": "PA-1900-1960", "geometry": _rect(0, 0, 1, 1)},
        ]
        comp = [_comp_row("FED-1900-1960", "PA-1900-1960", relation="partition")]
        bl = frozenset({"FED-1900-1960"})
        mod = _stage_composition(
            tmp_path / "ok", monkeypatch, db_rows, gpkg_off, comp, sum_baseline=bl
        )
        assert mod.main() == 0

        gpkg_fixed = [
            {"polity_code": "FED-1900-1960", "geometry": _rect(0, 0, 2, 1)},
            {"polity_code": "PA-1900-1960", "geometry": _rect(0, 0, 2, 1)},
        ]
        mod = _stage_composition(
            tmp_path / "stale", monkeypatch, db_rows, gpkg_fixed, comp, sum_baseline=bl
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "remove it from SUM_BASELINE" in out

    def test_check_b_catches_part_outside_whole_even_when_area_matches(
        self, tmp_path, monkeypatch, capsys
    ):
        db_rows = [
            _polity_row("FED-1900-1960", 1900, 1960),
            _polity_row("PA-1900-1960", 1900, 1960),
        ]
        # Identical area (Check A ratio = 1.0000), completely disjoint ground (0% inside).
        gpkg = [
            {"polity_code": "FED-1900-1960", "geometry": _rect(0, 0, 1, 1)},
            {"polity_code": "PA-1900-1960", "geometry": _rect(5, 0, 6, 1)},
        ]
        comp = [_comp_row("FED-1900-1960", "PA-1900-1960", relation="partition")]
        mod = _stage_composition(tmp_path, monkeypatch, db_rows, gpkg, comp)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "B FED-1900-1960 <- PA-1900-1960:" in out

    def test_check_b_containment_baseline_is_bidirectional(
        self, tmp_path, monkeypatch, capsys
    ):
        db_rows = [
            _polity_row("FED-1900-1960", 1900, 1960),
            _polity_row("PA-1900-1960", 1900, 1960),
        ]
        comp = [_comp_row("FED-1900-1960", "PA-1900-1960", relation="nested")]
        bl = frozenset({("FED-1900-1960", "PA-1900-1960")})

        gpkg_out = [
            {"polity_code": "FED-1900-1960", "geometry": _rect(0, 0, 1, 1)},
            {"polity_code": "PA-1900-1960", "geometry": _rect(5, 0, 6, 1)},
        ]
        mod = _stage_composition(
            tmp_path / "ok",
            monkeypatch,
            db_rows,
            gpkg_out,
            comp,
            containment_baseline=bl,
        )
        assert mod.main() == 0

        gpkg_in = [
            {"polity_code": "FED-1900-1960", "geometry": _rect(0, 0, 2, 1)},
            {"polity_code": "PA-1900-1960", "geometry": _rect(0, 0, 1, 1)},
        ]
        mod = _stage_composition(
            tmp_path / "stale",
            monkeypatch,
            db_rows,
            gpkg_in,
            comp,
            containment_baseline=bl,
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "remove it from CONTAINMENT_BASELINE" in out

    def test_custom_tolerance_and_containment_cli_thresholds(
        self, tmp_path, monkeypatch, capsys
    ):
        # Whole = [0, 10] x [0, 1]; part = [0, 9.5] x [0, 1] gives a 5% sum shortfall.
        db_sum = [
            _polity_row("FED-1900-1960", 1900, 1960),
            _polity_row("PA-1900-1960", 1900, 1960),
        ]
        gpkg_sum = [
            {"polity_code": "FED-1900-1960", "geometry": _rect(0, 0, 10, 1)},
            {"polity_code": "PA-1900-1960", "geometry": _rect(0, 0, 9.5, 1)},
        ]
        comp_sum = [_comp_row("FED-1900-1960", "PA-1900-1960", relation="partition")]
        mod = _stage_composition(tmp_path / "tol", monkeypatch, db_sum, gpkg_sum, comp_sum)
        assert mod.main() == 1
        capsys.readouterr()

        monkeypatch.setattr(
            sys, "argv", ["validate_composition_sums.py", "--tolerance", "0.10"]
        )
        assert mod.main() == 0

        gpkg_cont = [
            {"polity_code": "FED-1900-1960", "geometry": _rect(0, 0, 10, 1)},
            # 0.9 of width 1.0 lies inside [0, 10] => 90% contained (< 95% default).
            {"polity_code": "PA-1900-1960", "geometry": _rect(9.1, 0, 10.1, 1)},
        ]
        comp_cont = [_comp_row("FED-1900-1960", "PA-1900-1960", relation="nested")]
        mod = _stage_composition(
            tmp_path / "cont", monkeypatch, db_sum, gpkg_cont, comp_cont
        )
        assert mod.main() == 1
        capsys.readouterr()

        monkeypatch.setattr(
            sys, "argv", ["validate_composition_sums.py", "--containment", "0.85"]
        )
        assert mod.main() == 0

    @pytest.mark.parametrize(
        "whole_src,part_src,expected_src",
        [
            ("iia", "iia", "iia"),
            ("", "fao1952", "fao1952"),
            ("", "", "(any)"),
        ],
    )
    def test_check_c_catches_undeclared_alias_overlaps_and_passes_when_declared(
        self, tmp_path, monkeypatch, capsys, whole_src, part_src, expected_src
    ):
        db_rows = [
            _polity_row("FED-1900-1960", 1900, 1960),
            _polity_row("PA-1900-1960", 1900, 1960),
        ]
        gpkg = [
            {"polity_code": "FED-1900-1960", "geometry": _rect(0, 0, 2, 1)},
            {"polity_code": "PA-1900-1960", "geometry": _rect(0, 0, 1, 1)},
        ]
        aliases = [
            {
                "source_label": "Federation",
                "source": whole_src,
                "year_start": "1920",
                "year_end": "1940",
                "polity_code": "FED-1900-1960",
            },
            {
                "source_label": "Province A",
                "source": part_src,
                "year_start": "1930",
                "year_end": "1950",
                "polity_code": "PA-1900-1960",
            },
        ]
        # Undeclared -> fails Check C.
        mod = _stage_composition(
            tmp_path / "undeclared",
            monkeypatch,
            db_rows,
            gpkg,
            [_comp_row("FED-1900-1960", "PA-1900-1960", relation="nested")],
            alias_rows=aliases,
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert expected_src in out
        assert "not recorded in overlap_sources" in out

        # Properly declared with sum_risk -> passes.
        mod = _stage_composition(
            tmp_path / "declared",
            monkeypatch,
            db_rows,
            gpkg,
            [
                _comp_row(
                    "FED-1900-1960",
                    "PA-1900-1960",
                    relation="nested",
                    overlap_sources=expected_src,
                    disposition="sum_risk",
                )
            ],
            alias_rows=aliases,
        )
        assert mod.main() == 0

    def test_check_c_catches_stale_sources_and_disposition_contradictions(
        self, tmp_path, monkeypatch, capsys
    ):
        db_rows = [
            _polity_row("FED-1900-1960", 1900, 1960),
            _polity_row("PA-1900-1960", 1900, 1960),
        ]
        gpkg = [
            {"polity_code": "FED-1900-1960", "geometry": _rect(0, 0, 2, 1)},
            {"polity_code": "PA-1900-1960", "geometry": _rect(0, 0, 1, 1)},
        ]

        # 1. Stale overlap_sources + non-none disposition with no actual overlap.
        mod = _stage_composition(
            tmp_path / "stale_src",
            monkeypatch,
            db_rows,
            gpkg,
            [
                _comp_row(
                    "FED-1900-1960",
                    "PA-1900-1960",
                    relation="nested",
                    overlap_sources="iia",
                    disposition="sum_risk",
                )
            ],
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "claims iia feeds both sides" in out
        assert "disposition is 'sum_risk' but no source feeds both sides" in out

        # 2. Overlap present with disposition="none" fails.
        ov_pos = [
            {
                "whole_code": "FED-1900-1960",
                "part_code": "PA-1900-1960",
                "source": "iia",
                "year_first": "1920",
                "year_last": "1930",
                "whole_labels": "Federation",
                "part_labels": "Province A",
                "shared_cells": "12",
            }
        ]
        mod = _stage_composition(
            tmp_path / "none_disp",
            monkeypatch,
            db_rows,
            gpkg,
            [
                _comp_row(
                    "FED-1900-1960",
                    "PA-1900-1960",
                    relation="nested",
                    overlap_sources="iia",
                    disposition="none",
                )
            ],
            overlap_rows=ov_pos,
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "disposition is `none`" in out

        # 3. separate_series contradicted by shared_cells > 0 fails.
        mod = _stage_composition(
            tmp_path / "sep_contradicted",
            monkeypatch,
            db_rows,
            gpkg,
            [
                _comp_row(
                    "FED-1900-1960",
                    "PA-1900-1960",
                    relation="nested",
                    overlap_sources="iia",
                    disposition="separate_series",
                )
            ],
            overlap_rows=ov_pos,
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "double-counts them" in out

        # 4. shared_cells == 0 passes for both separate_series and over-cautious sum_risk.
        ov_zero = [{**ov_pos[0], "shared_cells": "0"}]
        mod = _stage_composition(
            tmp_path / "sep_ok",
            monkeypatch,
            db_rows,
            gpkg,
            [
                _comp_row(
                    "FED-1900-1960",
                    "PA-1900-1960",
                    relation="nested",
                    overlap_sources="iia",
                    disposition="separate_series",
                )
            ],
            overlap_rows=ov_zero,
        )
        assert mod.main() == 0

        mod = _stage_composition(
            tmp_path / "overcautious_ok",
            monkeypatch,
            db_rows,
            gpkg,
            [
                _comp_row(
                    "FED-1900-1960",
                    "PA-1900-1960",
                    relation="nested",
                    overlap_sources="iia",
                    disposition="sum_risk",
                )
            ],
            overlap_rows=ov_zero,
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 0
        assert "over-cautious dispositions" in out


# ---------------------------------------------------------------------------
# 6. scripts/validate_iso_collisions.py
# ---------------------------------------------------------------------------


def _stage_iso_collisions(
    tmp_path: Path,
    monkeypatch,
    rows: list[dict],
    *,
    containment_rows: list[dict] | None = None,
    baseline: frozenset = frozenset(),
):
    mod = importlib.import_module("validate_iso_collisions")
    pol = _write_csv(tmp_path / "polities_database.csv", POLITY_FIELDS, rows)
    if containment_rows is not None:
        _write_csv(
            tmp_path / "polity_containment.csv",
            ["member_code", "container_code", "start_year", "end_year"],
            containment_rows,
        )
    monkeypatch.setattr(mod, "POLITIES", str(pol))
    monkeypatch.setattr(mod, "BASELINE", baseline)
    return mod


class TestValidateIsoCollisions:
    def test_valid_adjacent_distinct_subnational_dead_and_blank_iso_pass(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            # Adjacent on exclusive end_year=1950 — no overlap.
            _polity_row("AAA-1800-1950", 1800, 1950, iso3="ZZZ"),
            _polity_row("BBB-1950-2025", 1950, 2025, iso3="ZZZ"),
            # Distinct ISO over identical years.
            _polity_row("CCC-1800-2025", 1800, 2025, iso3="YYY"),
            # Subnational rows share parent iso3 by contract — exempt.
            _polity_row("AAA-01-1800-2025", 1800, 2025, ptype="subnational", iso3="ZZZ"),
            _polity_row("AAA-02-1800-2025", 1800, 2025, ptype="subnational", iso3="ZZZ"),
            # Dead rows sharing ZZZ are ignored.
            _polity_row("OLD-1850-1960", 1850, 1960, iso3="ZZZ", status="retired"),
            _polity_row("SUP-1850-1960", 1850, 1960, iso3="ZZZ", status="superseded"),
            # Blank and NA iso3 codes never collide.
            _polity_row("AGG1-1800-2025", 1800, 2025, ptype="aggregate", iso3=""),
            _polity_row("AGG2-1800-2025", 1800, 2025, ptype="aggregate", iso3="NA"),
        ]
        mod = _stage_iso_collisions(
            tmp_path, monkeypatch, rows, containment_rows=[]
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 0
        assert "PASS:" in out

    def test_catches_planted_unbaselined_iso_collision(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            _polity_row("AAA-1900-1960", 1900, 1960, iso3="ZZZ", ptype="national"),
            _polity_row("BBB-1940-1980", 1940, 1980, iso3="ZZZ", ptype="colonial"),
        ]
        mod = _stage_iso_collisions(
            tmp_path, monkeypatch, rows, containment_rows=[]
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "NEW ISO collision" in out
        assert "AAA-1900-1960" in out
        assert "BBB-1940-1980" in out

    def test_exclusive_end_year_one_year_overlap_boundary(
        self, tmp_path, monkeypatch, capsys
    ):
        adjacent = [
            _polity_row("AAA-1900-1950", 1900, 1950, iso3="ZZZ"),
            _polity_row("BBB-1950-2025", 1950, 2025, iso3="ZZZ"),
        ]
        mod = _stage_iso_collisions(
            tmp_path / "adj", monkeypatch, adjacent, containment_rows=[]
        )
        assert mod.main() == 0

        one_year = [
            _polity_row("AAA-1900-1951", 1900, 1951, iso3="ZZZ"),
            _polity_row("BBB-1950-2025", 1950, 2025, iso3="ZZZ"),
        ]
        mod = _stage_iso_collisions(
            tmp_path / "ov1", monkeypatch, one_year, containment_rows=[]
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "NEW ISO collision" in out

    def test_full_single_or_contiguous_multi_edge_containment_exempts_but_gap_fails(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            _polity_row("AAA-1900-1960", 1900, 1960, iso3="ZZZ", ptype="national"),
            _polity_row("BBB-1940-1980", 1940, 1980, iso3="ZZZ", ptype="colonial"),
        ]
        # Single edge covering full overlap [1940, 1960) exempts.
        mod = _stage_iso_collisions(
            tmp_path / "single",
            monkeypatch,
            rows,
            containment_rows=[
                {
                    "member_code": "BBB-1940-1980",
                    "container_code": "AAA-1900-1960",
                    "start_year": "1940",
                    "end_year": "1960",
                }
            ],
        )
        assert mod.main() == 0

        # Two contiguous edges [1940, 1950) + [1950, 1960) also cover the full overlap.
        mod = _stage_iso_collisions(
            tmp_path / "multi_ok",
            monkeypatch,
            rows,
            containment_rows=[
                {
                    "member_code": "BBB-1940-1980",
                    "container_code": "AAA-1900-1960",
                    "start_year": "1940",
                    "end_year": "1950",
                },
                {
                    "member_code": "BBB-1940-1980",
                    "container_code": "AAA-1900-1960",
                    "start_year": "1950",
                    "end_year": "1960",
                },
            ],
        )
        assert mod.main() == 0

        # Gapped multi-edge containment [1940, 1948) + [1950, 1960) leaves 1948-1949 uncovered.
        mod = _stage_iso_collisions(
            tmp_path / "multi_gap",
            monkeypatch,
            rows,
            containment_rows=[
                {
                    "member_code": "BBB-1940-1980",
                    "container_code": "AAA-1900-1960",
                    "start_year": "1940",
                    "end_year": "1948",
                },
                {
                    "member_code": "BBB-1940-1980",
                    "container_code": "AAA-1900-1960",
                    "start_year": "1950",
                    "end_year": "1960",
                },
            ],
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "NEW ISO collision" in out

    def test_missing_containment_file_fails_loudly_on_overlap(
        self, tmp_path, monkeypatch, capsys
    ):
        rows = [
            _polity_row("AAA-1900-1960", 1900, 1960, iso3="ZZZ", ptype="national"),
            _polity_row("BBB-1940-1980", 1940, 1980, iso3="ZZZ", ptype="colonial"),
        ]
        # containment_rows=None omits polity_containment.csv completely.
        mod = _stage_iso_collisions(tmp_path, monkeypatch, rows, containment_rows=None)
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "NEW ISO collision" in out

    def test_baseline_is_bidirectional(self, tmp_path, monkeypatch, capsys):
        bl = frozenset({("ZZZ", "AAA-1900-1960", "BBB-1940-1980")})
        rows_ov = [
            _polity_row("AAA-1900-1960", 1900, 1960, iso3="ZZZ"),
            _polity_row("BBB-1940-1980", 1940, 1980, iso3="ZZZ"),
        ]
        mod = _stage_iso_collisions(
            tmp_path / "baselined",
            monkeypatch,
            rows_ov,
            containment_rows=[],
            baseline=bl,
        )
        assert mod.main() == 0

        # Once explained by full containment, the baseline entry becomes stale and fails.
        mod = _stage_iso_collisions(
            tmp_path / "stale",
            monkeypatch,
            rows_ov,
            containment_rows=[
                {
                    "member_code": "BBB-1940-1980",
                    "container_code": "AAA-1900-1960",
                    "start_year": "1940",
                    "end_year": "1960",
                }
            ],
            baseline=bl,
        )
        rc = mod.main()
        out = capsys.readouterr().out
        assert rc == 1
        assert "remove the pair from the baseline" in out


# ---------------------------------------------------------------------------
# 7. scripts/validate_aliases.py
# ---------------------------------------------------------------------------


ALIAS_FIELDS = [
    "source_label",
    "source",
    "year_start",
    "year_end",
    "polity_code",
    "confidence",
    "disposition",
    "indicator",
    "basis",
]


def _alias_row(
    source_label: str,
    polity_code: str,
    *,
    source: str = "faostat",
    year_start: str = "1980",
    year_end: str = "2020",
    confidence: str = "high",
    disposition: str = "",
    indicator: str = "",
    basis: str = "synthetic fixture",
) -> dict:
    return {
        "source_label": source_label,
        "source": source,
        "year_start": year_start,
        "year_end": year_end,
        "polity_code": polity_code,
        "confidence": confidence,
        "disposition": disposition,
        "indicator": indicator,
        "basis": basis,
    }


def _stage_and_run_validate_aliases(
    tmp_path: Path,
    aliases: list[dict],
    *,
    extra_polities: list[dict] | None = None,
    scoped_count_delta: int = 0,
) -> subprocess.CompletedProcess:
    """Stage `scripts/validate_aliases.py` in a synthetic repo tree and run it."""
    script_src = SCRIPTS_DIR / "validate_aliases.py"
    pinned_scoped = _read_int_constant(script_src, "BASELINE_SCOPED_ROWS")

    (tmp_path / "scripts").mkdir(parents=True, exist_ok=True)
    shutil.copy(SCRIPTS_DIR / "_common.py", tmp_path / "scripts" / "_common.py")
    shutil.copy(script_src, tmp_path / "scripts" / "validate_aliases.py")

    polities = [
        _polity_row("AAA-1950-2025", 1950, 2025, iso3="AAA", status="verified"),
        _polity_row("BBB-1976-2025", 1976, 2025, ptype="subnational", iso3="BBB"),
        _polity_row("DEAD-1800-1950", 1800, 1950, iso3="DDD", status="retired"),
        _polity_row("SUP-1800-1950", 1800, 1950, iso3="SSS", status="superseded"),
        *(extra_polities or []),
    ]
    _write_csv(tmp_path / "data/final/polities_database.csv", POLITY_FIELDS, polities)

    indicators = ("area", "production", "yield", "livestock_stock", "landuse")
    caller_scoped = sum(1 for r in aliases if (r.get("indicator") or "").strip())
    needed_padding = max(0, pinned_scoped + scoped_count_delta - caller_scoped)
    padding: list[dict] = []
    idx = 0
    while len(padding) < needed_padding:
        ind = indicators[idx % len(indicators)]
        unit = idx // len(indicators)
        padding.append(
            _alias_row(
                f"PAD-UNIT-{unit}",
                "BBB-1976-2025",
                source="whep-lab-latam",
                year_start="1976",
                year_end="2023",
                indicator=ind,
            )
        )
        idx += 1

    _write_csv(
        tmp_path / "pipelines/polity-autoimprove/state/applied_aliases.csv",
        ALIAS_FIELDS,
        padding + aliases,
    )
    return subprocess.run(
        [sys.executable, str(tmp_path / "scripts/validate_aliases.py")],
        capture_output=True,
        text=True,
        check=False,
    )


class TestValidateAliases:
    def test_valid_alias_registry_passes(self, tmp_path):
        aliases = [
            _alias_row("Alpha", "AAA-1950-2025", source="faostat", confidence="high"),
            _alias_row("Alpha Med", "AAA-1950-2025", source="iia-cotton", confidence="medium"),
            _alias_row("Alpha Low", "AAA-1950-2025", source="fao1952", confidence="low"),
            _alias_row(
                "Alpha Blank Conf",
                "AAA-1950-2025",
                source="",
                year_start="",
                year_end="",
                confidence="",
            ),
            # Valid back_cast ends strictly before AAA start_year (1950).
            _alias_row(
                "Alpha Pre",
                "AAA-1950-2025",
                source="fao1952",
                year_start="1930",
                year_end="1949",
                disposition="back_cast",
            ),
            # Disjoint indicator scopes on same label & source pass Check 8.
            _alias_row(
                "Split Region",
                "BBB-1976-2025",
                source="juan-subnational",
                year_start="1976",
                year_end="2020",
                indicator="area",
            ),
            _alias_row(
                "Split Region",
                "BBB-1976-2025",
                source="juan-subnational",
                year_start="1976",
                year_end="2020",
                indicator="landuse",
            ),
            # Same label & indicator on a different named panel slug passes Check 8.
            _alias_row(
                "Split Region",
                "BBB-1976-2025",
                source="whep-lab-latam",
                year_start="1976",
                year_end="2020",
                indicator="area",
            ),
        ]
        proc = _stage_and_run_validate_aliases(tmp_path, aliases)
        assert proc.returncode == 0, proc.stdout + proc.stderr
        assert "PASS:" in proc.stdout

    def test_checks_1_and_2_reject_empty_prefix_unknown_and_dead_targets(
        self, tmp_path
    ):
        aliases = [
            _alias_row("No Target", ""),
            _alias_row("Bare Prefix", "AAA"),
            _alias_row("Unknown Target", "ZZZ-1900-2025"),
            _alias_row("Retired Target", "DEAD-1800-1950", year_start="1850", year_end="1900"),
            _alias_row("Superseded Target", "SUP-1800-1950", year_start="1850", year_end="1900"),
        ]
        proc = _stage_and_run_validate_aliases(tmp_path, aliases)
        assert proc.returncode == 1
        assert "no polity_code" in proc.stdout
        assert "bare family prefix" in proc.stdout
        assert "not in the polities database" in proc.stdout
        assert proc.stdout.count("RETIRED or SUPERSEDED") == 2

    def test_checks_3_and_4_reject_bad_confidence_years_and_inverted_span(
        self, tmp_path
    ):
        aliases = [
            _alias_row("Bad Conf", "AAA-1950-2025", confidence="certain"),
            _alias_row("Short Year", "AAA-1950-2025", year_start="99", year_end="2020"),
            _alias_row("Iso Date", "AAA-1950-2025", year_start="1980", year_end="2020-01"),
            _alias_row("Inverted", "AAA-1950-2025", year_start="2000", year_end="1990"),
        ]
        proc = _stage_and_run_validate_aliases(tmp_path, aliases)
        assert proc.returncode == 1
        assert "confidence 'certain'" in proc.stdout
        assert "year_start='99' is not a four-digit year" in proc.stdout
        assert "year_end='2020-01' is not a four-digit year" in proc.stdout
        assert "year_start 2000 is after year_end 1990" in proc.stdout

    def test_check_5_rejects_prose_source_value(self, tmp_path):
        aliases = [
            _alias_row(
                "Serbia",
                "AAA-1950-2025",
                source="Kingdom of Serbia (independent)",
            ),
        ]
        proc = _stage_and_run_validate_aliases(tmp_path, aliases)
        assert proc.returncode == 1
        assert "is not a slug" in proc.stdout

    def test_check_6_enforces_before_target_and_back_cast_bounds(self, tmp_path):
        aliases = [
            # Non-back_cast starting before target start_year=1950.
            _alias_row(
                "Early Observed",
                "AAA-1950-2025",
                year_start="1940",
                year_end="1960",
            ),
            # back_cast missing year_end.
            _alias_row(
                "Unbounded Backcast",
                "AAA-1950-2025",
                year_start="1930",
                year_end="",
                disposition="back_cast",
            ),
            # back_cast reaching target start_year=1950 (must end strictly before).
            _alias_row(
                "Boundary Backcast",
                "AAA-1950-2025",
                year_start="1930",
                year_end="1950",
                disposition="back_cast",
            ),
        ]
        proc = _stage_and_run_validate_aliases(tmp_path, aliases)
        assert proc.returncode == 1
        assert "begins before AAA-1950-2025 existed" in proc.stdout
        assert "back_cast row has no year_end" in proc.stdout
        assert "back_cast row ends 1950, not before AAA-1950-2025 begins (1950)" in proc.stdout

    def test_check_7_rejects_non_panel_scope_and_invalid_indicator(self, tmp_path):
        aliases = [
            _alias_row(
                "Bad Source Scope",
                "BBB-1976-2025",
                source="faostat",
                year_start="1980",
                year_end="2020",
                indicator="area",
            ),
            _alias_row(
                "Blank Source Scope",
                "BBB-1976-2025",
                source="",
                year_start="1980",
                year_end="2020",
                indicator="area",
            ),
            _alias_row(
                "Unknown Indicator",
                "BBB-1976-2025",
                source="whep-lab-latam",
                year_start="1980",
                year_end="2020",
                indicator="population",
            ),
        ]
        proc = _stage_and_run_validate_aliases(tmp_path, aliases)
        assert proc.returncode == 1
        assert proc.stdout.count("no panel indicator vocabulary") == 2
        assert "indicator scope 'population' is not a panel indicator" in proc.stdout

    def test_check_8_catches_same_indicator_and_wildcard_source_collisions(
        self, tmp_path
    ):
        aliases = [
            # Same indicator colliding over 1990-2000.
            _alias_row(
                "Region X",
                "BBB-1976-2025",
                source="whep-lab-latam",
                year_start="1980",
                year_end="2000",
                indicator="yield",
            ),
            _alias_row(
                "Region X",
                "AAA-1950-2025",
                source="whep-lab-latam",
                year_start="1990",
                year_end="2010",
                indicator="yield",
            ),
            # Scoped rule on panel slug vs unscoped wildcard-source rule on same label.
            _alias_row(
                "Region Y",
                "BBB-1976-2025",
                source="juan-subnational",
                year_start="1980",
                year_end="2010",
                indicator="production",
            ),
            _alias_row(
                "Region Y",
                "AAA-1950-2025",
                source="",
                year_start="1985",
                year_end="1995",
                indicator="",
            ),
        ]
        proc = _stage_and_run_validate_aliases(tmp_path, aliases)
        assert proc.returncode == 1
        assert "'region x'" in proc.stdout
        assert "'region y'" in proc.stdout
        assert proc.stdout.count("both claim") == 2

    def test_check_8_enforces_inclusive_year_boundary(self, tmp_path):
        # Alias year_start/year_end are inclusive: [1976, 1990] and [1991, 2020] do not overlap.
        disjoint = [
            _alias_row(
                "Region Boundary",
                "BBB-1976-2025",
                source="whep-lab-latam",
                year_start="1976",
                year_end="1990",
                indicator="area",
            ),
            _alias_row(
                "Region Boundary",
                "AAA-1950-2025",
                source="whep-lab-latam",
                year_start="1991",
                year_end="2020",
                indicator="area",
            ),
        ]
        proc_ok = _stage_and_run_validate_aliases(tmp_path / "disjoint", disjoint)
        assert proc_ok.returncode == 0, proc_ok.stdout + proc_ok.stderr

        # Touching on inclusive year 1990 collides on 1990-1990.
        touching = [
            disjoint[0],
            {**disjoint[1], "year_start": "1990"},
        ]
        proc_bad = _stage_and_run_validate_aliases(tmp_path / "touching", touching)
        assert proc_bad.returncode == 1
        assert "both claim 1990-1990" in proc_bad.stdout

    @pytest.mark.parametrize("delta", [-1, 1])
    def test_check_9_scoped_row_count_pin_is_bidirectional(self, tmp_path, delta):
        proc = _stage_and_run_validate_aliases(
            tmp_path, [], scoped_count_delta=delta
        )
        assert proc.returncode == 1
        assert "indicator-scoped alias rows against the pinned" in proc.stdout

    def test_check_10_rejects_exact_duplicate_alias_row(self, tmp_path):
        row = _alias_row("Duplicate Label", "AAA-1950-2025", source="faostat")
        proc = _stage_and_run_validate_aliases(tmp_path, [row, dict(row)])
        assert proc.returncode == 1
        assert "duplicate alias row" in proc.stdout
