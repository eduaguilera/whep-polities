"""Offline unit tests for mechanical bugs in geometry and spatial validators.

All tests run on tiny synthetic tmp_path fixtures and small Shapely polygons in
EPSG:4326, with zero reads from committed data/final/ or gitignored data/geodata/.
"""
from __future__ import annotations

import csv
import importlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pyproj
import pytest
from shapely.geometry import GeometryCollection, LineString, Polygon, box

REPO = Path(__file__).resolve().parents[1]
SCRIPTS = REPO / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

_WGS84 = pyproj.Geod(ellps="WGS84")


def _geodesic_km2(poly: Polygon) -> float:
    lons, lats = poly.exterior.xy
    area, _ = _WGS84.polygon_area_perimeter(lons, lats)
    return abs(area) / 1e6


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames)
        w.writeheader()
        for row in rows:
            w.writerow({k: row.get(k, "") for k in fieldnames})
    return path


def _write_gpkg(path: Path, rows: list[dict]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    df = pd.DataFrame(rows)
    gdf = gpd.GeoDataFrame(df, geometry="geometry", crs="EPSG:4326")
    gdf.to_file(path, layer="polities", driver="GPKG")
    return path


def _stage_script(tmp_path: Path, script_name: str, extra: tuple[str, ...] = ()) -> Path:
    scripts_dir = tmp_path / "scripts"
    scripts_dir.mkdir(parents=True, exist_ok=True)
    for name in ("_common.py", script_name, *extra):
        shutil.copy(SCRIPTS / name, scripts_dir / name)
    return scripts_dir / script_name


def _run_staged(
    tmp_path: Path,
    script_name: str,
    args: tuple[str, ...] = (),
    extra: tuple[str, ...] = (),
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    target = _stage_script(tmp_path, script_name, extra=extra)
    run_env = os.environ.copy()
    if env:
        run_env.update(env)
    return subprocess.run(
        [sys.executable, str(target), *args],
        capture_output=True,
        text=True,
        check=False,
        env=run_env,
    )


def _polity_row(
    code: str,
    geom: Polygon | None,
    *,
    name: str = "Testland",
    start_year: int | str = 1900,
    end_year: int | str = 2000,
    polity_type: str = "national",
    wiki_status: str = "draft",
    polygon_source: str = "constructed",
    polygon_feature_id: str = "TEST",
    polygon_feature_year: str = "",
    polygon_feature_date: str = "",
    polygon_status: str = "assigned",
    stated_area_km2: str = "",
    predecessor: str = "",
    successor: str = "",
) -> dict:
    has_geom = geom is not None and not geom.is_empty
    km2 = round(_geodesic_km2(geom), 2) if has_geom else ""
    return {
        "polity_code": code,
        "polity_name": name,
        "start_year": start_year,
        "end_year": end_year,
        "polity_type": polity_type,
        "iso3_code": code.split("-")[0],
        "cow_code": "",
        "continent": "Europe",
        "wiki_status": wiki_status,
        "last_ingest": "2026-01-01",
        "polygon_source": polygon_source,
        "polygon_feature_id": polygon_feature_id,
        "polygon_feature_year": polygon_feature_year,
        "polygon_feature_date": polygon_feature_date,
        "polygon_status": polygon_status,
        "polygon_area_km2": km2,
        "polygon_area_source": "geodesic_wgs84" if has_geom else "",
        "computed_polygon_area_km2": km2,
        "stated_area_km2": stated_area_km2,
        "predecessor": predecessor,
        "successor": successor,
        "geometry": geom,
    }


CSV_COLS = [
    "polity_code",
    "polity_name",
    "start_year",
    "end_year",
    "polity_type",
    "iso3_code",
    "cow_code",
    "continent",
    "wiki_status",
    "last_ingest",
    "polygon_source",
    "polygon_feature_id",
    "polygon_feature_year",
    "polygon_status",
    "polygon_area_km2",
    "predecessor",
    "successor",
    "polygon_feature_date",
    "polygon_area_source",
    "stated_area_km2",
]


def _write_polity_pair(tmp_path: Path, rows: list[dict]) -> tuple[Path, Path]:
    gpkg = _write_gpkg(tmp_path / "data/final/polities_database.gpkg", rows)
    csv_rows = [{k: v for k, v in r.items() if k in CSV_COLS} for r in rows]
    csv_path = _write_csv(tmp_path / "data/final/polities_database.csv", CSV_COLS, csv_rows)
    return csv_path, gpkg


# ---------------------------------------------------------------------------
# 1. validate_polygons.py
# ---------------------------------------------------------------------------


def test_validate_polygons_negative_stated_area_fails(tmp_path: Path):
    """Negative stated_area_km2 must fail Check A rather than yielding negative divergence."""
    poly = box(0.0, 0.0, 1.0, 1.0)  # ~12,300 km2 (> 200 km2 floor)
    rows = [_polity_row("AAA-1900-2000", poly, stated_area_km2="-500")]
    _write_polity_pair(tmp_path, rows)
    proc = _run_staged(tmp_path, "validate_polygons.py")
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "AAA-1900-2000" in proc.stdout


def test_validate_polygons_subfloor_nonpositive_stated_area_fails(tmp_path: Path):
    """Sub-floor assigned row with stated_area_km2 <= 0 must fail A3 instead of being skipped."""
    tiny = box(0.0, 0.0, 0.05, 0.05)  # ~30 km2 (< 200 km2 floor)
    rows = [_polity_row("AAA-1900-2000", tiny, stated_area_km2="0")]
    _write_polity_pair(tmp_path, rows)
    proc = _run_staged(tmp_path, "validate_polygons.py")
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "AAA-1900-2000" in proc.stdout


def test_validate_polygons_dead_rows_exempt_from_check_a_and_c(tmp_path: Path):
    """Retired/superseded rows must be exempt from Check A and Check C like V/A0/A3/A2c."""
    poly = box(0.0, 0.0, 1.0, 1.0)
    rows = [
        _polity_row("LIV-1900-2000", poly, stated_area_km2="12000"),
        _polity_row(
            "RET-1900-2000",
            poly,
            wiki_status="retired",
            polygon_status="assigned",
            stated_area_km2="500",
        ),
        _polity_row(
            "SUP-1900-2000",
            None,
            wiki_status="superseded",
            polygon_status="assigned",
        ),
    ]
    _write_polity_pair(tmp_path, rows)
    proc = _run_staged(tmp_path, "validate_polygons.py")
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_validate_polygons_reviewed_missing_wiki_file_fails(tmp_path: Path):
    """A wiki_status=reviewed row whose wiki page is absent must fail Check D."""
    poly = box(0.0, 0.0, 1.0, 1.0)
    rows = [_polity_row("REV-1900-2000", poly, wiki_status="reviewed")]
    _write_polity_pair(tmp_path, rows)
    (tmp_path / "wiki/polities").mkdir(parents=True, exist_ok=True)
    proc = _run_staged(tmp_path, "validate_polygons.py")
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "REV-1900-2000" in proc.stdout


def test_validate_polygons_cshapes_non_integer_fid_not_mangled(tmp_path: Path):
    """'10.05' must not be mangled into '105' by .replace('.0', '') in Check B."""
    poly = box(0.0, 0.0, 1.0, 1.0)
    rows = [
        _polity_row(
            "ALP-1900-2000",
            poly,
            name="Alpha",
            polygon_source="cshapes-2.0",
            polygon_feature_id="10.05",
        )
    ]
    _write_polity_pair(tmp_path, rows)
    cs_dir = tmp_path / "data/geodata/cshapes-2.0"
    cs_dir.mkdir(parents=True, exist_ok=True)
    cs = gpd.GeoDataFrame(
        {"gwcode": [105], "cntry_name": ["Betaland"], "geometry": [poly]},
        crs="EPSG:4326",
    )
    cs.to_file(cs_dir / "CShapes-2.0.shp")
    proc = _run_staged(tmp_path, "validate_polygons.py", args=("--strict",))
    assert proc.returncode == 0, proc.stdout + proc.stderr


# ---------------------------------------------------------------------------
# 2. validate_polygon_validity.py
# ---------------------------------------------------------------------------


def test_validate_polygon_validity_deterministic_source_order(tmp_path: Path):
    """Tied invalid-source counts must print in deterministic alphabetical order."""
    bowtie = Polygon([(0, 0), (1, 1), (1, 0), (0, 1), (0, 0)])
    rows = [
        _polity_row("ZZZ-1900-2000", bowtie, polygon_source="zeta-src"),
        _polity_row("AAA-1900-2000", bowtie, polygon_source="alpha-src"),
    ]
    _write_polity_pair(tmp_path, rows)
    orders = set()
    for seed in ("0", "1", "2", "7", "42", "99"):
        proc = _run_staged(
            tmp_path, "validate_polygon_validity.py", env={"PYTHONHASHSEED": seed}
        )
        assert proc.returncode == 1
        a_pos = proc.stdout.index("alpha-src")
        z_pos = proc.stdout.index("zeta-src")
        orders.add(a_pos < z_pos)
    assert orders == {True}, "source breakdown order varied or was not alphabetical on tie"


# ---------------------------------------------------------------------------
# 3. validate_polygon_period_fit.py
# ---------------------------------------------------------------------------


def test_period_fit_signal_a_blank_end_year_no_crash(tmp_path: Path, monkeypatch):
    """Blank end_year in polygon_feature_index.csv must not crash Signal A with TypeError."""
    mod = importlib.import_module("validate_polygon_period_fit")
    csv_path = _write_csv(
        tmp_path / "polities.csv",
        CSV_COLS,
        [
            {
                "polity_code": "TST-1920-1950",
                "wiki_status": "draft",
                "start_year": 1920,
                "end_year": 1950,
                "polygon_source": "cshapes-2.0",
                "polygon_feature_id": "999",
                "polygon_feature_year": "1900",
            }
        ],
    )
    idx_path = _write_csv(
        tmp_path / "index.csv",
        ["source", "feature_id", "row_order", "start_year", "end_year", "area_km2"],
        [
            {"source": "cshapes-2.0", "feature_id": "999", "row_order": 0, "start_year": 1890, "end_year": "", "area_km2": "50000"},
            {"source": "cshapes-2.0", "feature_id": "999", "row_order": 1, "start_year": 1890, "end_year": 1919, "area_km2": "50000"},
            {"source": "cshapes-2.0", "feature_id": "999", "row_order": 2, "start_year": 1920, "end_year": 1950, "area_km2": "90000"},
        ],
    )
    monkeypatch.setattr(mod, "CSV_PATH", str(csv_path))
    monkeypatch.setattr(mod, "INDEX", str(idx_path))
    monkeypatch.setattr(mod, "GPKG", str(tmp_path / "missing.gpkg"))
    monkeypatch.setattr(mod, "WIKI", str(tmp_path / "wiki"))
    monkeypatch.setattr(mod, "BASELINE", frozenset())
    assert mod.main() == 1


def test_period_fit_signal_b_year_zero_end_not_9999(tmp_path: Path, monkeypatch):
    """Feature ending at year 0 CE must not be coerced to end_year=9999 by `c[1] or 9999`."""
    mod = importlib.import_module("validate_polygon_period_fit")
    poly = box(0.0, 0.0, 1.0, 1.0)
    area_km2 = gpd.GeoSeries([poly], crs="EPSG:4326").to_crs("ESRI:54034").area.iloc[0] / 1e6
    rows = [
        _polity_row(
            "TST-1850-1900",
            poly,
            start_year=1850,
            end_year=1900,
            polygon_source="cliopatria",
            polygon_feature_id="Rome",
            polygon_feature_year="1850",
        ),
        _polity_row(
            "TST-1900-1950",
            poly,
            start_year=1900,
            end_year=1950,
            polygon_source="cliopatria",
            polygon_feature_id="Rome",
            polygon_feature_year="1850",
        ),
    ]
    csv_path, gpkg_path = _write_polity_pair(tmp_path, rows)
    idx_path = _write_csv(
        tmp_path / "index.csv",
        ["source", "feature_id", "row_order", "start_year", "end_year", "area_km2"],
        [
            {"source": "cliopatria", "feature_id": "Rome", "row_order": 0, "start_year": -100, "end_year": 0, "area_km2": f"{area_km2 * 3:.1f}"},
            {"source": "cliopatria", "feature_id": "Rome", "row_order": 1, "start_year": 1800, "end_year": 1960, "area_km2": f"{area_km2:.1f}"},
        ],
    )
    monkeypatch.setattr(mod, "CSV_PATH", str(csv_path))
    monkeypatch.setattr(mod, "INDEX", str(idx_path))
    monkeypatch.setattr(mod, "GPKG", str(gpkg_path))
    monkeypatch.setattr(mod, "WIKI", str(tmp_path / "wiki"))
    monkeypatch.setattr(mod, "BASELINE", frozenset())
    assert mod.main() == 0


def test_period_fit_float_feature_id_detected(tmp_path: Path, monkeypatch):
    """Float-formatted polygon_feature_id '365.0' must still match index feature_id '365'."""
    mod = importlib.import_module("validate_polygon_period_fit")
    csv_path = _write_csv(
        tmp_path / "polities.csv",
        CSV_COLS,
        [
            {
                "polity_code": "TST-1920-1950",
                "wiki_status": "draft",
                "start_year": 1920,
                "end_year": 1950,
                "polygon_source": "cshapes-2.0",
                "polygon_feature_id": "365.0",
                "polygon_feature_year": "1900.0",
            }
        ],
    )
    idx_path = _write_csv(
        tmp_path / "index.csv",
        ["source", "feature_id", "row_order", "start_year", "end_year", "area_km2"],
        [
            {"source": "cshapes-2.0", "feature_id": "365", "row_order": 0, "start_year": 1890, "end_year": 1919, "area_km2": "50000"},
            {"source": "cshapes-2.0", "feature_id": "365", "row_order": 1, "start_year": 1920, "end_year": 1950, "area_km2": "90000"},
        ],
    )
    monkeypatch.setattr(mod, "CSV_PATH", str(csv_path))
    monkeypatch.setattr(mod, "INDEX", str(idx_path))
    monkeypatch.setattr(mod, "GPKG", str(tmp_path / "missing.gpkg"))
    monkeypatch.setattr(mod, "WIKI", str(tmp_path / "wiki"))
    monkeypatch.setattr(mod, "BASELINE", frozenset())
    assert mod.main() == 1


def test_period_fit_signal_b_deterministic_tie_order(tmp_path: Path, monkeypatch, capsys):
    """Same-family rows sharing start_year must sort deterministically by polity_code."""
    mod = importlib.import_module("validate_polygon_period_fit")
    poly = box(0.0, 0.0, 1.0, 1.0)
    area_km2 = gpd.GeoSeries([poly], crs="EPSG:4326").to_crs("ESRI:54034").area.iloc[0] / 1e6
    # Put later end_year first in GPKG so unsorted tie order would reverse pair
    rows = [
        _polity_row(
            "TST-1900-1980",
            poly,
            start_year=1900,
            end_year=1980,
            polygon_source="cshapes-2.0",
            polygon_feature_id="365",
            polygon_feature_year="1900",
        ),
        _polity_row(
            "TST-1900-1950",
            poly,
            start_year=1900,
            end_year=1950,
            polygon_source="cshapes-2.0",
            polygon_feature_id="365",
            polygon_feature_year="1900",
        ),
    ]
    csv_path, gpkg_path = _write_polity_pair(tmp_path, rows)
    idx_path = _write_csv(
        tmp_path / "index.csv",
        ["source", "feature_id", "row_order", "start_year", "end_year", "area_km2"],
        [
            {"source": "cshapes-2.0", "feature_id": "365", "row_order": 0, "start_year": 1886, "end_year": 1910, "area_km2": f"{area_km2:.1f}"},
            {"source": "cshapes-2.0", "feature_id": "365", "row_order": 1, "start_year": 1900, "end_year": 1990, "area_km2": f"{area_km2 * 2:.1f}"},
        ],
    )
    monkeypatch.setattr(mod, "CSV_PATH", str(csv_path))
    monkeypatch.setattr(mod, "INDEX", str(idx_path))
    monkeypatch.setattr(mod, "GPKG", str(gpkg_path))
    monkeypatch.setattr(mod, "WIKI", str(tmp_path / "wiki"))
    monkeypatch.setattr(mod, "BASELINE", frozenset())
    assert mod.main() == 1
    out = capsys.readouterr().out
    assert "B TST-1900-1950 / TST-1900-1980" in out


# ---------------------------------------------------------------------------
# 4. validate_polygon_binding_determinism.py
# ---------------------------------------------------------------------------


def _write_determinism_fixture(
    tmp_path: Path,
    csv_rows: list[dict],
    idx_rows: list[dict],
) -> tuple[Path, Path, Path]:
    sources_path = tmp_path / "scripts/sources.yaml"
    sources_path.parent.mkdir(parents=True, exist_ok=True)
    sources_path.write_text(
        "sources:\n"
        "  cshapes-2.0:\n"
        "    file: data/geodata/cshapes-2.0/CShapes-2.0.shp\n"
        "    id_column: gwcode\n"
        "    id_type: int\n"
        "    temporal:\n"
        "      start_column: start\n"
        "      end_column: end\n"
        "      start_date_column: start\n"
        "      end_date_column: end\n"
        "      match_year: within\n",
        encoding="utf-8",
    )
    csv_path = _write_csv(tmp_path / "data/final/polities_database.csv", CSV_COLS, csv_rows)
    idx_path = _write_csv(
        tmp_path / "data/final/polygon_feature_index.csv",
        ["source", "feature_id", "row_order", "start_year", "end_year", "area_km2", "start_date", "end_date"],
        idx_rows,
    )
    return sources_path, csv_path, idx_path


def test_binding_determinism_runs_without_osgeo_when_index_present(tmp_path: Path, monkeypatch):
    """When polygon_feature_index.csv is present, missing osgeo must not cause a silent SKIP."""
    mod = importlib.import_module("validate_polygon_binding_determinism")
    sources_path, csv_path, _ = _write_determinism_fixture(
        tmp_path,
        [
            {
                "polity_code": "TST-1890-1950",
                "wiki_status": "draft",
                "polygon_source": "cshapes-2.0",
                "polygon_feature_id": "815",
                "polygon_feature_year": "1893",
            }
        ],
        [
            {"source": "cshapes-2.0", "feature_id": "815", "row_order": 0, "start_year": 1893, "end_year": 1893, "area_km2": "300000", "start_date": "1893-01-01", "end_date": "1893-06-30"},
            {"source": "cshapes-2.0", "feature_id": "815", "row_order": 1, "start_year": 1893, "end_year": 1954, "area_km2": "350000", "start_date": "1893-07-01", "end_date": "1954-12-31"},
        ],
    )
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "CSV_PATH", str(csv_path))
    monkeypatch.setattr(mod, "SOURCES", str(sources_path))
    monkeypatch.setattr(mod, "BASELINE", {})
    monkeypatch.setitem(sys.modules, "osgeo", None)
    monkeypatch.setitem(sys.modules, "osgeo.ogr", None)
    assert mod.main() == 1


def test_binding_determinism_int_id_float_string_and_nonint_index(tmp_path: Path, monkeypatch):
    """Float-formatted int id '815.0' must resolve, and non-int index rows must not crash."""
    mod = importlib.import_module("validate_polygon_binding_determinism")
    sources_path, csv_path, _ = _write_determinism_fixture(
        tmp_path,
        [
            {
                "polity_code": "TST-1890-1950",
                "wiki_status": "draft",
                "polygon_source": "cshapes-2.0",
                "polygon_feature_id": "815.0",
                "polygon_feature_year": "1893",
            }
        ],
        [
            {"source": "cshapes-2.0", "feature_id": "", "row_order": 0, "start_year": 1893, "end_year": 1893, "area_km2": "100", "start_date": "", "end_date": ""},
            {"source": "cshapes-2.0", "feature_id": "815", "row_order": 1, "start_year": 1893, "end_year": 1893, "area_km2": "300000", "start_date": "1893-01-01", "end_date": "1893-06-30"},
            {"source": "cshapes-2.0", "feature_id": "815", "row_order": 2, "start_year": 1893, "end_year": 1954, "area_km2": "350000", "start_date": "1893-07-01", "end_date": "1954-12-31"},
        ],
    )
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "CSV_PATH", str(csv_path))
    monkeypatch.setattr(mod, "SOURCES", str(sources_path))
    monkeypatch.setattr(mod, "BASELINE", {})
    assert mod.main() == 1


def test_binding_determinism_normalizes_slash_feature_date(tmp_path: Path, monkeypatch):
    """Slash-formatted polygon_feature_date ('1919/09/10') must normalize before <= check."""
    mod = importlib.import_module("validate_polygon_binding_determinism")
    sources_path, csv_path, _ = _write_determinism_fixture(
        tmp_path,
        [
            {
                "polity_code": "TST-1919-1920",
                "wiki_status": "draft",
                "polygon_source": "cshapes-2.0",
                "polygon_feature_id": "360",
                "polygon_feature_year": "1919",
                "polygon_feature_date": "1919/09/10",
            }
        ],
        [
            {"source": "cshapes-2.0", "feature_id": "360", "row_order": 0, "start_year": 1919, "end_year": 1919, "area_km2": "128499", "start_date": "1919-01-01", "end_date": "1919-09-09"},
            {"source": "cshapes-2.0", "feature_id": "360", "row_order": 1, "start_year": 1919, "end_year": 1919, "area_km2": "141247", "start_date": "1919-09-10", "end_date": "1919-11-26"},
            {"source": "cshapes-2.0", "feature_id": "360", "row_order": 2, "start_year": 1919, "end_year": 1919, "area_km2": "148934", "start_date": "1919-11-27", "end_date": "1919-12-31"},
        ],
    )
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(mod, "CSV_PATH", str(csv_path))
    monkeypatch.setattr(mod, "SOURCES", str(sources_path))
    monkeypatch.setattr(mod, "BASELINE", {})
    assert mod.main() == 0


def test_binding_determinism_claimed_identity_float_fid(tmp_path: Path, monkeypatch):
    """check_claimed_identity must catch area drift even when CSV fid has a .0 suffix."""
    mod = importlib.import_module("validate_polygon_binding_determinism")
    _write_determinism_fixture(
        tmp_path,
        [],
        [
            {"source": "cshapes-2.0", "feature_id": "553", "row_order": 0, "start_year": 1964, "end_year": 1964, "area_km2": "118484", "start_date": "", "end_date": ""},
            {"source": "cshapes-2.0", "feature_id": "553", "row_order": 1, "start_year": 1964, "end_year": 2019, "area_km2": "130000", "start_date": "", "end_date": ""},
        ],
    )
    monkeypatch.setattr(mod, "REPO", str(tmp_path))
    monkeypatch.setattr(
        mod,
        "BASELINE",
        {"MWI-1964-2025": "2 identical candidates at year 1964, all 118,484 km2"},
    )
    rows = [
        {
            "polity_code": "MWI-1964-2025",
            "polygon_source": "cshapes-2.0",
            "polygon_feature_id": "553.0",
            "polygon_feature_year": "1964",
        }
    ]
    cfg = {"cshapes-2.0": {"id_type": "int", "temporal": {"match_year": "within"}}}
    problems, verified = mod.check_claimed_identity(rows, cfg)
    assert verified == 1
    assert len(problems) == 1
    assert "MWI-1964-2025" in problems[0]


# ---------------------------------------------------------------------------
# 5. validate_polygon_status_prose.py
# ---------------------------------------------------------------------------


def test_status_prose_catches_unassigned_claiming_vintage_drift(tmp_path: Path, monkeypatch):
    """Unassigned page whose headline claims `polygon_vintage_drift` must fail Check B."""
    mod = importlib.import_module("validate_polygon_status_prose")
    pol_dir = tmp_path / "wiki/polities"
    pol_dir.mkdir(parents=True)
    (pol_dir / "tst-1900-2000.md").write_text(
        "---\n"
        "status: draft\n"
        "polygon_status: unassigned\n"
        "---\n\n"
        "## Territorial extent\n\n"
        "**Polygon status:** `polygon_vintage_drift` using modern proxy.\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(mod, "POLITIES", str(pol_dir))
    monkeypatch.setattr(mod, "BASELINE", str(tmp_path / "baseline.txt"))
    monkeypatch.setattr(sys, "argv", ["validate_polygon_status_prose.py"])
    assert mod.main() == 1


def test_status_prose_non_dict_yaml_frontmatter_no_crash(tmp_path: Path, monkeypatch):
    """Malformed scalar YAML frontmatter must not crash with AttributeError."""
    mod = importlib.import_module("validate_polygon_status_prose")
    pol_dir = tmp_path / "wiki/polities"
    pol_dir.mkdir(parents=True)
    (pol_dir / "bad-1900-2000.md").write_text(
        "---\njust a scalar string\n---\n\n## Territorial extent\n\nSome text.\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(mod, "POLITIES", str(pol_dir))
    monkeypatch.setattr(mod, "BASELINE", str(tmp_path / "baseline.txt"))
    monkeypatch.setattr(sys, "argv", ["validate_polygon_status_prose.py"])
    assert mod.main() == 0


def test_status_prose_flushes_headline_before_code_fence(tmp_path: Path, monkeypatch):
    """A code fence must end the prior paragraph so a superseded note does not swallow the next headline."""
    mod = importlib.import_module("validate_polygon_status_prose")
    pol_dir = tmp_path / "wiki/polities"
    pol_dir.mkdir(parents=True)
    (pol_dir / "tst-1900-2000.md").write_text(
        "---\n"
        "status: draft\n"
        "polygon_status: assigned\n"
        "polygon_source: cshapes-2.0\n"
        "polygon_feature_id: 100\n"
        "---\n\n"
        "## Territorial extent\n\n"
        "**Polygon status (superseded 2026-09-24):** old note.\n"
        "```yaml\n"
        "note: example\n"
        "```\n"
        "**Polygon status:** Not yet assigned.\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(mod, "POLITIES", str(pol_dir))
    monkeypatch.setattr(mod, "BASELINE", str(tmp_path / "baseline.txt"))
    monkeypatch.setattr(sys, "argv", ["validate_polygon_status_prose.py"])
    assert mod.main() == 1


# ---------------------------------------------------------------------------
# 6. validate_s2_polygons.py
# ---------------------------------------------------------------------------


def test_s2_polygons_missing_csv_returns_2_cleanly(tmp_path: Path, monkeypatch):
    """Missing POLITIES_CSV must return 2 cleanly rather than raising FileNotFoundError."""
    mod = importlib.import_module("validate_s2_polygons")
    gpkg = _write_gpkg(tmp_path / "polities.gpkg", [_polity_row("AAA-1900-2000", box(0, 0, 1, 1))])
    monkeypatch.setattr(mod, "POLITIES_GPKG", str(gpkg))
    monkeypatch.setattr(mod, "POLITIES_CSV", str(tmp_path / "missing.csv"))
    monkeypatch.setattr(mod, "REGRESSION_PINS", {})
    assert mod.main() == 2


def test_s2_polygons_duplicate_code_failure_not_masked_by_valid_row(
    tmp_path: Path, monkeypatch, capsys
):
    """A failing duplicate row for a pinned code must not be masked in Check B by a valid twin."""
    mod = importlib.import_module("validate_s2_polygons")
    valid_poly = box(0.0, 0.0, 1.0, 1.0)
    bowtie = Polygon([(0, 0), (1, 1), (1, 0), (0, 1), (0, 0)])
    rows = [
        _polity_row("PIN-1900-2000", bowtie),
        _polity_row("PIN-1900-2000", valid_poly),
    ]
    csv_path, gpkg_path = _write_polity_pair(tmp_path, rows)
    monkeypatch.setattr(mod, "POLITIES_CSV", str(csv_path))
    monkeypatch.setattr(mod, "POLITIES_GPKG", str(gpkg_path))
    monkeypatch.setattr(mod, "REGRESSION_PINS", {"PIN-1900-2000": _geodesic_km2(valid_poly)})
    monkeypatch.setattr(mod, "UNREPAIRABLE", {})
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "regression pin PIN-1900-2000 no longer yields a geodesic area" in out


# ---------------------------------------------------------------------------
# 7. validate_spherical_edges.py
# ---------------------------------------------------------------------------


def test_spherical_edges_iter_rings_handles_geometry_collection():
    """iter_rings must handle GeometryCollection without AttributeError on .exterior."""
    mod = importlib.import_module("validate_spherical_edges")
    gc = GeometryCollection([box(0.0, 49.0, 20.0, 50.0), LineString([(0, 0), (1, 1)])])
    rings = list(mod.iter_rings(gc))
    assert len(rings) == 1
    assert len(rings[0]) == 5


def test_spherical_edges_null_polygon_source_no_format_crash(tmp_path: Path, monkeypatch):
    """Reporting a failing edge with polygon_source=None must return 1, not crash with TypeError."""
    mod = importlib.import_module("validate_spherical_edges")
    # 20-degree straight edge along latitude 49 bulges well past 0.001 deg
    wide = box(-115.0, 48.0, -95.0, 49.0)
    rows = [_polity_row("WID-1900-2000", wide, polygon_source=None)]
    gpkg = _write_gpkg(tmp_path / "polities.gpkg", rows)
    monkeypatch.setattr(mod, "POLITIES_GPKG", str(gpkg))
    monkeypatch.setattr(mod, "KNOWN_ANSWER_PARALLELS", ())
    monkeypatch.setattr(sys, "argv", ["validate_spherical_edges.py"])
    assert mod.main() == 1


def test_spherical_edges_southern_hemisphere_reports_min_lat(
    tmp_path: Path, monkeypatch, capsys
):
    """Southern-hemisphere parallel failure must report poleward extreme (min lat, not max lat)."""
    mod = importlib.import_module("validate_spherical_edges")
    # 20-degree chord at -24 deg bulges southward past -24.3 deg
    south = box(-70.0, -24.0, -50.0, -22.0)
    gpkg = _write_gpkg(tmp_path / "polities.gpkg", [_polity_row("CHL-1900-2000", south)])
    monkeypatch.setattr(mod, "POLITIES_GPKG", str(gpkg))
    monkeypatch.setattr(
        mod,
        "KNOWN_ANSWER_PARALLELS",
        (("CHL-1900-2000", -24.0, (-71.0, -49.0), -24.25, "the 24th south parallel"),),
    )
    monkeypatch.setattr(sys, "argv", ["validate_spherical_edges.py"])
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "reaching latitude -24.00000" not in out
    assert "reaching latitude -24." in out


# ---------------------------------------------------------------------------
# 8. validate_shared_polygons.py
# ---------------------------------------------------------------------------


def test_shared_polygons_lowered_identical_threshold_not_blocked_by_101(
    tmp_path: Path, monkeypatch
):
    """--identical 0.95 must detect a coexisting pair with IoU=0.97 (area ratio 1.031 > 1.01)."""
    mod = importlib.import_module("validate_shared_polygons")
    p_big = box(0.0, 0.0, 1.0, 1.0)
    p_small = box(0.0, 0.0, 0.97, 1.0)  # inside p_big -> IoU ~= 0.97
    rows = [
        _polity_row("AAA-1900-2000", p_big, polygon_feature_id="1"),
        _polity_row("BBB-1900-2000", p_small, polygon_feature_id="2"),
    ]
    csv_path, gpkg_path = _write_polity_pair(tmp_path, rows)
    monkeypatch.setattr(mod, "CSV", str(csv_path))
    monkeypatch.setattr(mod, "GPKG", str(gpkg_path))
    monkeypatch.setattr(mod, "FAOSTAT_MAP", str(tmp_path / "missing_map.csv"))
    monkeypatch.setattr(mod, "REGRESSION_PAIRS", frozenset())
    monkeypatch.setattr(sys, "argv", ["validate_shared_polygons.py", "--identical", "0.95"])
    assert mod.main() == 1


def test_shared_polygons_binding_float_ids_none_source_and_dates():
    """signal_binding normalizes .0 IDs/years, skips source='none', and respects feature_date."""
    mod = importlib.import_module("validate_shared_polygons")
    live = [
        {
            "polity_code": "AAA-1900-2000",
            "start_year": 1900,
            "end_year": 2000,
            "polygon_source": "cshapes-2.0",
            "polygon_feature_id": "411",
            "polygon_feature_year": "1900",
            "polygon_feature_date": "",
        },
        {
            "polity_code": "BBB-1950-2000",
            "start_year": 1950,
            "end_year": 2000,
            "polygon_source": "cshapes-2.0",
            "polygon_feature_id": "411.0",
            "polygon_feature_year": "1900.0",
            "polygon_feature_date": "",
        },
        {
            "polity_code": "NON1-1900-2000",
            "start_year": 1900,
            "end_year": 2000,
            "polygon_source": "none",
            "polygon_feature_id": "none",
            "polygon_feature_year": "",
            "polygon_feature_date": "",
        },
        {
            "polity_code": "NON2-1900-2000",
            "start_year": 1900,
            "end_year": 2000,
            "polygon_source": "none",
            "polygon_feature_id": "none",
            "polygon_feature_year": "",
            "polygon_feature_date": "",
        },
        {
            "polity_code": "DAT1-1919-1920",
            "start_year": 1919,
            "end_year": 1920,
            "polygon_source": "cshapes-2.0",
            "polygon_feature_id": "360",
            "polygon_feature_year": "1919",
            "polygon_feature_date": "1919-01-15",
        },
        {
            "polity_code": "DAT2-1919-1920",
            "start_year": 1919,
            "end_year": 1920,
            "polygon_source": "cshapes-2.0",
            "polygon_feature_id": "360",
            "polygon_feature_year": "1919",
            "polygon_feature_date": "1919-09-10",
        },
    ]
    found = mod.signal_binding(live)
    assert ("AAA-1900-2000", "BBB-1950-2000") in found
    assert ("NON1-1900-2000", "NON2-1900-2000") not in found
    assert ("DAT1-1919-1920", "DAT2-1919-1920") not in found


def test_shared_polygons_float_years_not_dropped_and_exclusive_end(tmp_path: Path, monkeypatch):
    """read_rows must accept float-formatted integer years and obey exclusive end_year."""
    mod = importlib.import_module("validate_shared_polygons")
    csv_path = _write_csv(
        tmp_path / "polities.csv",
        CSV_COLS,
        [
            {"polity_code": "AAA-1800-1900", "wiki_status": "draft", "start_year": "1800.0", "end_year": "1900.0"},
            {"polity_code": "BBB-1900-2000", "wiki_status": "draft", "start_year": "1900.0", "end_year": "2000.0"},
        ],
    )
    monkeypatch.setattr(mod, "CSV", str(csv_path))
    live = mod.read_rows()
    assert len(live) == 2
    assert not mod.coexist(live[0], live[1])


# ---------------------------------------------------------------------------
# 9. validate_simplification_loss.py
# ---------------------------------------------------------------------------


def test_simplification_loss_candidates_inf_and_nonint():
    """candidates() must not raise OverflowError on 'inf' or truncate '12.5' to '12'."""
    mod = importlib.import_module("validate_simplification_loss")
    idx = {("src", "12"): [100.0]}
    assert mod.candidates(idx, "src", "inf") == []
    assert mod.candidates(idx, "src", "12.5") == []
    assert mod.candidates(idx, "src", "12.0") == [100.0]


def test_simplification_loss_zero_candidate_does_not_mask_divergence(tmp_path: Path, monkeypatch):
    """A 0.0 candidate in the index must not beat a tiny positive candidate and skip the row."""
    mod = importlib.import_module("validate_simplification_loss")
    poly = box(0.0, 0.0, 1.0, 1.0)  # ~12,300 km2
    gpkg = _write_gpkg(
        tmp_path / "polities.gpkg",
        [_polity_row("AAA-1900-2000", poly, polygon_source="cshapes-2.0", polygon_feature_id="10")],
    )
    idx_path = _write_csv(
        tmp_path / "index.csv",
        ["source", "feature_id", "row_order", "start_year", "end_year", "area_km2"],
        [
            {"source": "cshapes-2.0", "feature_id": "10", "row_order": 0, "start_year": 1900, "end_year": 1910, "area_km2": "0.0"},
            {"source": "cshapes-2.0", "feature_id": "10", "row_order": 1, "start_year": 1910, "end_year": 2000, "area_km2": "0.000001"},
        ],
    )
    monkeypatch.setattr(mod, "GPKG", str(gpkg))
    monkeypatch.setattr(mod, "INDEX", str(idx_path))
    monkeypatch.setattr(sys, "argv", ["validate_simplification_loss.py"])
    assert mod.main() == 1


def test_simplification_loss_nan_attributes_clean_output(tmp_path: Path, monkeypatch, capsys):
    """NaN polygon_source/feature_id in GPKG must format as blank rather than 'nan'."""
    mod = importlib.import_module("validate_simplification_loss")
    poly = box(0.0, 0.0, 1.0, 1.0)
    gpkg = _write_gpkg(
        tmp_path / "polities.gpkg",
        [
            _polity_row("ZZZ-1900-2000", poly, polygon_source=float("nan"), polygon_feature_id=float("nan")),
            _polity_row("AAA-1900-2000", poly, polygon_source="cshapes-2.0", polygon_feature_id="missing"),
        ],
    )
    idx_path = _write_csv(
        tmp_path / "index.csv",
        ["source", "feature_id", "row_order", "start_year", "end_year", "area_km2"],
        [{"source": "cshapes-2.0", "feature_id": "1", "row_order": 0, "start_year": 1900, "end_year": 2000, "area_km2": "100.0"}],
    )
    monkeypatch.setattr(mod, "GPKG", str(gpkg))
    monkeypatch.setattr(mod, "INDEX", str(idx_path))
    monkeypatch.setattr(sys, "argv", ["validate_simplification_loss.py"])
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "(nan/nan)" not in out
    assert out.index("AAA-1900-2000") < out.index("ZZZ-1900-2000")


# ---------------------------------------------------------------------------
# 10. validate_spatial_containment.py
# ---------------------------------------------------------------------------


def test_spatial_containment_zero_area_collapsed_polygon_fails_continuity(tmp_path: Path):
    """A consecutive period collapsing to zero area after buffer(0) must fail continuity."""
    valid = box(0.0, 0.0, 1.0, 1.0)
    collapsed = Polygon([(0.0, 0.0), (1.0, 0.0), (2.0, 0.0), (0.0, 0.0)])  # collinear -> 0 area
    assert not collapsed.is_empty
    rows = [
        _polity_row("TST-1800-1900", valid, start_year=1800, end_year=1900),
        _polity_row("TST-1900-2000", collapsed, start_year=1900, end_year=2000),
    ]
    _write_polity_pair(tmp_path, rows)
    # Stage script with empty LEGITIMATE_CONTAINERS so only continuity is tested
    staged = _stage_script(tmp_path, "validate_spatial_containment.py")
    src = staged.read_text(encoding="utf-8")
    staged.write_text(src.replace("LEGITIMATE_CONTAINERS = frozenset({", "LEGITIMATE_CONTAINERS = frozenset()\n_UNUSED = frozenset({", 1), encoding="utf-8")
    proc = subprocess.run([sys.executable, str(staged)], capture_output=True, text=True, check=False)
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "TST-1800-1900 / TST-1900-2000" in proc.stdout


def test_spatial_containment_duplicate_polity_code_no_crash(tmp_path: Path):
    """Duplicate polity_code rows in GPKG must not crash with ambiguous Series truth value."""
    rows = [
        _polity_row("AAA-1900-2000", box(0, 0, 2, 2), start_year=1900, end_year=2000),
        _polity_row("AAA-1900-2000", box(0, 0, 2, 2), start_year=1900, end_year=2000),
        _polity_row("BBB-1900-2000", box(0.2, 0.2, 0.8, 0.8), start_year=1900, end_year=2000),
    ]
    _write_polity_pair(tmp_path, rows)
    staged = _stage_script(tmp_path, "validate_spatial_containment.py")
    src = staged.read_text(encoding="utf-8")
    staged.write_text(src.replace("LEGITIMATE_CONTAINERS = frozenset({", "LEGITIMATE_CONTAINERS = frozenset()\n_UNUSED = frozenset({", 1), encoding="utf-8")
    proc = subprocess.run([sys.executable, str(staged)], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stdout + proc.stderr


# ---------------------------------------------------------------------------
# 11. validate_containment_sibling_overlaps.py
# ---------------------------------------------------------------------------


def test_sibling_overlaps_buffer0_empty_counted_as_no_geometry(
    tmp_path: Path, monkeypatch, capsys
):
    """A degenerate ring collapsing to empty after buffer(0) must count as no_geometry, not measured."""
    mod = importlib.import_module("validate_containment_sibling_overlaps")
    valid = box(0.0, 0.0, 1.0, 1.0)
    collapsed = Polygon([(0.0, 0.0), (1.0, 0.0), (2.0, 0.0), (0.0, 0.0)])
    edges_path = _write_csv(
        tmp_path / "edges.csv",
        ["member_code", "container_code", "start_year", "end_year", "basis"],
        [
            {"member_code": "MEM1-1900-2000", "container_code": "CON-1900-2000", "start_year": 1900, "end_year": 2000},
            {"member_code": "MEM2-1900-2000", "container_code": "CON-1900-2000", "start_year": 1900, "end_year": 2000},
        ],
    )
    gpkg = _write_gpkg(
        tmp_path / "polities.gpkg",
        [
            _polity_row("MEM1-1900-2000", valid),
            _polity_row("MEM2-1900-2000", collapsed),
        ],
    )
    monkeypatch.setattr(mod, "EDGES", str(edges_path))
    monkeypatch.setattr(mod, "GPKG", str(gpkg))
    monkeypatch.setattr(mod, "BASELINE", {})
    monkeypatch.setattr(mod, "MIN_PAIRS_MEASURED", 0)
    monkeypatch.setattr(sys, "argv", ["validate_containment_sibling_overlaps.py"])
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 0
    assert "0 sibling pair(s) with overlapping years measured, 1 without geometry" in out


def test_sibling_overlaps_float_edge_years_and_exclusive_end(tmp_path: Path, monkeypatch):
    """Float-formatted integer years in polity_containment.csv must parse cleanly."""
    mod = importlib.import_module("validate_containment_sibling_overlaps")
    p = box(0.0, 0.0, 1.0, 1.0)
    edges_path = _write_csv(
        tmp_path / "edges.csv",
        ["member_code", "container_code", "start_year", "end_year", "basis"],
        [
            {"member_code": "MEM1-1800-1900", "container_code": "CON-1800-2000", "start_year": "1800.0", "end_year": "1900.0"},
            {"member_code": "MEM2-1900-2000", "container_code": "CON-1800-2000", "start_year": "1900.0", "end_year": "2000.0"},
        ],
    )
    gpkg = _write_gpkg(
        tmp_path / "polities.gpkg",
        [
            _polity_row("MEM1-1800-1900", p, start_year=1800, end_year=1900),
            _polity_row("MEM2-1900-2000", p, start_year=1900, end_year=2000),
        ],
    )
    monkeypatch.setattr(mod, "EDGES", str(edges_path))
    monkeypatch.setattr(mod, "GPKG", str(gpkg))
    monkeypatch.setattr(mod, "BASELINE", {})
    monkeypatch.setattr(mod, "MIN_PAIRS_MEASURED", 0)
    monkeypatch.setattr(sys, "argv", ["validate_containment_sibling_overlaps.py"])
    # Exclusive end_year: [1800, 1900) and [1900, 2000) do not overlap
    assert mod.main() == 0


# ---------------------------------------------------------------------------
# 12. validate_coexisting_overlaps.py
# ---------------------------------------------------------------------------


def test_coexisting_overlaps_subnational_exemption_is_year_aware(tmp_path: Path, monkeypatch):
    """Subnational container edge ending at 1950 (exclusive) must not exempt 1990 overlap."""
    mod = importlib.import_module("validate_coexisting_overlaps")
    poly = box(0.0, 0.0, 1.0, 1.0)
    rows = [
        _polity_row("TST-SUB-1800-2025", poly, start_year=1800, end_year=2025, polity_type="subnational"),
        _polity_row("OTH-1800-2025", poly, start_year=1800, end_year=2025, polity_type="national"),
    ]
    csv_path, gpkg_path = _write_polity_pair(tmp_path, rows)
    cont_path = _write_csv(
        tmp_path / "data/final/polity_containment.csv",
        ["member_code", "container_code", "start_year", "end_year", "basis"],
        [{"member_code": "TST-SUB-1800-2025", "container_code": "OTH-1800-2025", "start_year": 1800, "end_year": 1950}],
    )
    monkeypatch.setattr(mod, "CSV", str(csv_path))
    monkeypatch.setattr(mod, "GPKG", str(gpkg_path))
    monkeypatch.setattr(mod, "_CONTAINMENT", str(cont_path))
    if hasattr(mod._declares_container, "_cache"):
        delattr(mod._declares_container, "_cache")
    monkeypatch.setattr(mod, "YEARS", (1990,))
    monkeypatch.setattr(mod, "DECIDED_OVERLAPS", {})
    monkeypatch.setattr(mod, "LARGE_SLIVERS", {})
    monkeypatch.setattr(mod, "TAIL_BUDGET_KM2", {1990: 0.0})
    monkeypatch.setattr(mod, "ENCLAVE_PINS", {})
    monkeypatch.setattr(mod, "RESOLVED_TOPOLOGY_MAX_KM2", {})
    monkeypatch.setattr(sys, "argv", ["validate_coexisting_overlaps.py"])
    assert mod.main() == 1


def test_coexisting_overlaps_zero_tail_budget_no_zero_division(
    tmp_path: Path, monkeypatch, capsys
):
    """TAIL_BUDGET_KM2[year] == 0.0 with nonzero tail must fail cleanly without ZeroDivisionError."""
    mod = importlib.import_module("validate_coexisting_overlaps")
    # Overlap ~5% of smaller (~60 km2 > MIN_OVERLAP_KM2=1.0, < 10% substantial, < 500 max-sliver)
    p1 = box(0.0, 0.0, 1.0, 1.0)
    p2 = box(0.95, 0.0, 1.95, 1.0)
    rows = [
        _polity_row("AAA-1800-2025", p1, start_year=1800, end_year=2025),
        _polity_row("BBB-1800-2025", p2, start_year=1800, end_year=2025),
    ]
    csv_path, gpkg_path = _write_polity_pair(tmp_path, rows)
    monkeypatch.setattr(mod, "CSV", str(csv_path))
    monkeypatch.setattr(mod, "GPKG", str(gpkg_path))
    monkeypatch.setattr(mod, "_CONTAINMENT", str(tmp_path / "missing_cont.csv"))
    if hasattr(mod._declares_container, "_cache"):
        delattr(mod._declares_container, "_cache")
    monkeypatch.setattr(mod, "YEARS", (1990,))
    monkeypatch.setattr(mod, "DECIDED_OVERLAPS", {})
    monkeypatch.setattr(mod, "LARGE_SLIVERS", {})
    monkeypatch.setattr(mod, "TAIL_BUDGET_KM2", {1990: 0.0})
    monkeypatch.setattr(mod, "ENCLAVE_PINS", {})
    monkeypatch.setattr(mod, "RESOLVED_TOPOLOGY_MAX_KM2", {})
    monkeypatch.setattr(sys, "argv", ["validate_coexisting_overlaps.py"])
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "TAIL GREW" in out


def test_coexisting_overlaps_zero_enclave_and_sliver_pins(tmp_path: Path, monkeypatch, capsys):
    """Zero pinned area in ENCLAVE_PINS must fail on nonzero overlap; negative drift prints '-'."""
    mod = importlib.import_module("validate_coexisting_overlaps")
    p1 = box(0.0, 0.0, 1.0, 1.0)
    p2 = box(0.0, 0.0, 0.5, 0.5)
    rows = [
        _polity_row("OUT-1900-2000", p1, start_year=1900, end_year=2000),
        _polity_row("INN-1900-2000", p2, start_year=1900, end_year=2000),
    ]
    _, gpkg_path = _write_polity_pair(tmp_path, rows)
    monkeypatch.setattr(mod, "GPKG", str(gpkg_path))
    monkeypatch.setattr(mod, "RESOLVED_TOPOLOGY_MAX_KM2", {})
    live = {"OUT-1900-2000": (1900, 2000), "INN-1900-2000": (1900, 2000)}

    # Case 1: pinned = 0.0 with large real overlap -> must fail (not drift=0.0)
    monkeypatch.setattr(mod, "ENCLAVE_PINS", {("OUT-1900-2000", "INN-1900-2000", 1950): 0.0})
    probs = mod.enclave_pin_problems(live)
    assert len(probs) == 1
    assert "ENCLAVE PIN" in probs[0]

    # Case 2: measured < pinned -> printed percentage must carry a minus sign
    capsys.readouterr()
    monkeypatch.setattr(mod, "ENCLAVE_PINS", {("OUT-1900-2000", "INN-1900-2000", 1950): 999999.0})
    probs2 = mod.enclave_pin_problems(live)
    out = capsys.readouterr().out
    assert len(probs2) == 1
    assert "-99." in out


def test_coexisting_overlaps_zero_sliver_pin_no_zero_division(tmp_path: Path, monkeypatch, capsys):
    """LARGE_SLIVERS pin == 0.0 with a real sliver must fail cleanly without ZeroDivisionError."""
    mod = importlib.import_module("validate_coexisting_overlaps")
    p1 = box(0.0, 0.0, 1.0, 1.0)
    p2 = box(0.95, 0.0, 1.95, 1.0)
    rows = [
        _polity_row("AAA-1800-2025", p1, start_year=1800, end_year=2025),
        _polity_row("BBB-1800-2025", p2, start_year=1800, end_year=2025),
    ]
    csv_path, gpkg_path = _write_polity_pair(tmp_path, rows)
    monkeypatch.setattr(mod, "CSV", str(csv_path))
    monkeypatch.setattr(mod, "GPKG", str(gpkg_path))
    monkeypatch.setattr(mod, "_CONTAINMENT", str(tmp_path / "missing_cont.csv"))
    if hasattr(mod._declares_container, "_cache"):
        delattr(mod._declares_container, "_cache")
    monkeypatch.setattr(mod, "YEARS", (1990,))
    monkeypatch.setattr(mod, "DECIDED_OVERLAPS", {})
    monkeypatch.setattr(mod, "LARGE_SLIVERS", {("AAA-1800-2025", "BBB-1800-2025"): 0.0})
    monkeypatch.setattr(mod, "TAIL_BUDGET_KM2", {1990: 0.0})
    monkeypatch.setattr(mod, "ENCLAVE_PINS", {})
    monkeypatch.setattr(mod, "RESOLVED_TOPOLOGY_MAX_KM2", {})
    monkeypatch.setattr(sys, "argv", ["validate_coexisting_overlaps.py"])
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert "PINNED SLIVER MOVED" in out


# ---------------------------------------------------------------------------
# 13. validate_reporting_areas.py
# ---------------------------------------------------------------------------


def test_reporting_areas_parses_hyphenated_single_quoted_and_inline(tmp_path: Path, monkeypatch):
    """AST parsing must handle hyphenated codes, single quotes, inline dicts, and no ROW_COMPONENTS."""
    mod = importlib.import_module("validate_reporting_areas")
    builder = tmp_path / "build.py"
    builder.write_text(
        '"""Docstring mentioning REPORTING_AREAS = {}."""\n'
        "REPORTING_AREAS = {\n"
        "  'EUR-OTH-1850-2025': {'components': ['FRO', 'AND']},\n"
        '  "RASI-1850-2025": {\n'
        '    "components": ["FRO", "IOT"],  # note [bracket]\n'
        "  },\n"
        "}\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(mod, "BUILDER", str(builder))
    monkeypatch.setattr(mod, "BASELINE", {})
    assert mod.main() == 1


def test_reporting_areas_missing_builder_returns_2(tmp_path: Path, monkeypatch):
    """Missing builder script must return 2 cleanly rather than raising FileNotFoundError."""
    mod = importlib.import_module("validate_reporting_areas")
    monkeypatch.setattr(mod, "BUILDER", str(tmp_path / "missing_build.py"))
    assert mod.main() == 2


# ---------------------------------------------------------------------------
# 14. validate_succession_geography.py
# ---------------------------------------------------------------------------


def test_succession_geography_filters_dead_rows(tmp_path: Path, monkeypatch):
    """Retired and superseded rows must be excluded from succession geography checks."""
    mod = importlib.import_module("validate_succession_geography")
    p_eur = box(0.0, 45.0, 2.0, 47.0)
    p_pac = box(150.0, -20.0, 152.0, -18.0)
    rows = [
        _polity_row("LIV-1900-2000", p_eur, successor="SUP-1900-2000"),
        _polity_row("RET-1900-2000", p_eur, wiki_status="retired", successor="FAR-1900-2000"),
        _polity_row("SUP-1900-2000", p_pac, wiki_status="superseded"),
        _polity_row("FAR-1900-2000", p_pac),
    ]
    csv_path, gpkg_path = _write_polity_pair(tmp_path, rows)
    monkeypatch.setattr(mod, "POLITIES_CSV", str(csv_path))
    monkeypatch.setattr(mod, "POLITIES_GPKG", str(gpkg_path))
    monkeypatch.setattr(mod, "BASELINE", frozenset())
    assert mod.main() == 0


def test_succession_geography_parse_links_cleans_quotes_and_blanks():
    """parse_links must drop blanks/None and strip quotes on semicolon-separated bracket lists."""
    mod = importlib.import_module("validate_succession_geography")
    assert mod.parse_links("['A-1800-1900', '', None]") == ["A-1800-1900"]
    assert mod.parse_links("['A-1800-1900'; 'B-1900-2000']") == [
        "A-1800-1900",
        "B-1900-2000",
    ]


def test_succession_geography_missing_csv_returns_2(tmp_path: Path, monkeypatch):
    """Missing POLITIES_CSV must return 2 cleanly rather than raising FileNotFoundError."""
    mod = importlib.import_module("validate_succession_geography")
    gpkg = _write_gpkg(tmp_path / "polities.gpkg", [_polity_row("AAA-1900-2000", box(0, 0, 1, 1))])
    monkeypatch.setattr(mod, "POLITIES_GPKG", str(gpkg))
    monkeypatch.setattr(mod, "POLITIES_CSV", str(tmp_path / "missing.csv"))
    monkeypatch.setattr(mod, "BASELINE", frozenset())
    assert mod.main() == 2


# ---------------------------------------------------------------------------
# 15. validate_data_without_geometry.py
# ---------------------------------------------------------------------------


def test_data_without_geometry_duplicate_basis_rows_summed(tmp_path: Path, monkeypatch):
    """A later 0-row duplicate in territory_basis.csv must not erase an earlier positive count."""
    mod = importlib.import_module("validate_data_without_geometry")
    rows = [
        _polity_row("HAS-1900-2000", box(0, 0, 1, 1)),
        _polity_row("BAR-1900-2000", None, polygon_status="unassigned"),
    ]
    csv_path, gpkg_path = _write_polity_pair(tmp_path, rows)
    basis_path = _write_csv(
        tmp_path / "territory_basis.csv",
        ["polity_code", "layerb_data_rows"],
        [
            {"polity_code": "HAS-1900-2000", "layerb_data_rows": "10"},
            {"polity_code": "BAR-1900-2000", "layerb_data_rows": "250"},
            {"polity_code": "BAR-1900-2000", "layerb_data_rows": "0"},
        ],
    )
    monkeypatch.setattr(mod, "BASIS", str(basis_path))
    monkeypatch.setattr(mod, "CSV", str(csv_path))
    monkeypatch.setattr(mod, "GPKG", str(gpkg_path))
    monkeypatch.setattr(mod, "BASELINE", frozenset())
    assert mod.main() == 1


def test_data_without_geometry_inf_row_count_no_overflow(tmp_path: Path, monkeypatch):
    """Non-finite layerb_data_rows ('inf') must not crash with OverflowError."""
    mod = importlib.import_module("validate_data_without_geometry")
    rows = [_polity_row("HAS-1900-2000", box(0, 0, 1, 1))]
    csv_path, gpkg_path = _write_polity_pair(tmp_path, rows)
    basis_path = _write_csv(
        tmp_path / "territory_basis.csv",
        ["polity_code", "layerb_data_rows"],
        [
            {"polity_code": "HAS-1900-2000", "layerb_data_rows": "10"},
            {"polity_code": "INF-1900-2000", "layerb_data_rows": "inf"},
        ],
    )
    monkeypatch.setattr(mod, "BASIS", str(basis_path))
    monkeypatch.setattr(mod, "CSV", str(csv_path))
    monkeypatch.setattr(mod, "GPKG", str(gpkg_path))
    monkeypatch.setattr(mod, "BASELINE", frozenset())
    assert mod.main() == 0


def test_data_without_geometry_missing_inputs_and_deterministic_tie_order(
    tmp_path: Path, monkeypatch, capsys
):
    """Missing CSV/GPKG returns 1 cleanly, and tied row counts sort by polity_code."""
    mod = importlib.import_module("validate_data_without_geometry")
    basis_path = _write_csv(
        tmp_path / "territory_basis.csv",
        ["polity_code", "layerb_data_rows"],
        [
            {"polity_code": "ZZZ-1900-2000", "layerb_data_rows": "50"},
            {"polity_code": "AAA-1900-2000", "layerb_data_rows": "50"},
        ],
    )
    monkeypatch.setattr(mod, "BASIS", str(basis_path))
    monkeypatch.setattr(mod, "CSV", str(tmp_path / "missing.csv"))
    monkeypatch.setattr(mod, "GPKG", str(tmp_path / "missing.gpkg"))
    monkeypatch.setattr(mod, "BASELINE", frozenset())
    assert mod.main() == 1

    rows = [
        _polity_row("ZZZ-1900-2000", None, polygon_status="unassigned"),
        _polity_row("AAA-1900-2000", None, polygon_status="unassigned"),
    ]
    csv_path, gpkg_path = _write_polity_pair(tmp_path, rows)
    monkeypatch.setattr(mod, "CSV", str(csv_path))
    monkeypatch.setattr(mod, "GPKG", str(gpkg_path))
    capsys.readouterr()
    rc = mod.main()
    out = capsys.readouterr().out
    assert rc == 1
    assert out.index("FAIL AAA-1900-2000") < out.index("FAIL ZZZ-1900-2000")
