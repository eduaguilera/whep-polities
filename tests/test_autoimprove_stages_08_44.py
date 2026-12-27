"""Offline regression tests for polity-autoimprove stages 08, 19, 25, 34, and 44.

Every test uses tiny in-memory or TemporaryDirectory fixtures with zero network access.
"""
from __future__ import annotations

import csv
import importlib.util
import os
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

import geopandas as gpd
import pandas as pd
from shapely.geometry import Polygon, box

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AUTOIMPROVE = os.path.join(REPO, "pipelines", "polity-autoimprove")


def _load_stage(filename: str, module_name: str):
    path = os.path.join(AUTOIMPROVE, filename)
    spec = importlib.util.spec_from_file_location(module_name, path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


class TestStage08SourceStatedAreas(unittest.TestCase):
    def setUp(self):
        self.mod = _load_stage("08_source_stated_areas.py", "stage_08_test")

    def test_nan_unit_in_iia_allowed_not_treated_as_literal_nan(self):
        with tempfile.TemporaryDirectory() as td:
            xlsx = os.path.join(td, "r_iia_land_1925_country_area.xlsx")
            open(xlsx, "wb").close()
            frame = pd.DataFrame(
                {
                    "country": ["Tunisie"],
                    "continent": ["Afrique"],
                    "unit": [float("nan")],
                    "1921": [125130.0],
                    "footnotes": [float("nan")],
                }
            )
            with (
                mock.patch.object(self.mod, "IIA_GLOB", os.path.join(td, "r_iia_*.xlsx")),
                mock.patch.object(self.mod, "FAO_GLOB", os.path.join(td, "no_fao_*.xlsx")),
                mock.patch.object(self.mod.pd, "read_excel", return_value=frame),
            ):
                df = self.mod.extract()
            self.assertEqual(len(df), 1)
            self.assertEqual(df.loc[0, "label"], "Tunisie")
            self.assertEqual(df.loc[0, "stated_area_km2"], 125130.0)

    def test_whitespace_only_label_skipped(self):
        with tempfile.TemporaryDirectory() as td:
            xlsx = os.path.join(td, "r_iia_land_1925_country_area.xlsx")
            open(xlsx, "wb").close()
            frame = pd.DataFrame(
                {
                    "country": ["   ", "Tunisie"],
                    "continent": ["Afrique", "Afrique"],
                    "unit": ["square kilometers", "square kilometers"],
                    "1921": [999.0, 125130.0],
                    "footnotes": ["", ""],
                }
            )
            with (
                mock.patch.object(self.mod, "IIA_GLOB", os.path.join(td, "r_iia_*.xlsx")),
                mock.patch.object(self.mod, "FAO_GLOB", os.path.join(td, "no_fao_*.xlsx")),
                mock.patch.object(self.mod.pd, "read_excel", return_value=frame),
            ):
                df = self.mod.extract()
            self.assertEqual(list(df["label"]), ["Tunisie"])

    def test_non_finite_area_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            iia_xlsx = os.path.join(td, "r_iia_land_1925_country_area.xlsx")
            open(iia_xlsx, "wb").close()
            frame = pd.DataFrame(
                {
                    "country": ["Tunisie"],
                    "continent": ["Afrique"],
                    "unit": ["square kilometers"],
                    "1921": [float("inf")],
                    "footnotes": [""],
                }
            )
            with (
                mock.patch.object(self.mod, "IIA_GLOB", os.path.join(td, "r_iia_*.xlsx")),
                mock.patch.object(self.mod, "FAO_GLOB", os.path.join(td, "no_fao_*.xlsx")),
                mock.patch.object(self.mod.pd, "read_excel", return_value=frame),
            ):
                with self.assertRaises(ValueError):
                    self.mod.extract()

    def test_malformed_filename_raises_value_error_not_attribute_error(self):
        with tempfile.TemporaryDirectory() as td:
            bad_xlsx = os.path.join(td, "r_iia_land_country_area.xlsx")
            open(bad_xlsx, "wb").close()
            with (
                mock.patch.object(self.mod, "IIA_GLOB", os.path.join(td, "r_iia_*.xlsx")),
                mock.patch.object(self.mod, "FAO_GLOB", os.path.join(td, "no_fao_*.xlsx")),
            ):
                with self.assertRaises(ValueError):
                    self.mod.extract()

    def test_empty_extraction_returns_empty_dataframe_with_schema(self):
        with tempfile.TemporaryDirectory() as td:
            xlsx = os.path.join(td, "r_iia_land_1925_country_area.xlsx")
            open(xlsx, "wb").close()
            frame = pd.DataFrame(
                {
                    "country": ["Total Europe", "World"],
                    "continent": ["Europe", "World"],
                    "unit": ["square kilometers", "square kilometers"],
                    "1921": [100.0, 200.0],
                    "footnotes": ["", ""],
                }
            )
            with (
                mock.patch.object(self.mod, "IIA_GLOB", os.path.join(td, "r_iia_*.xlsx")),
                mock.patch.object(self.mod, "FAO_GLOB", os.path.join(td, "no_fao_*.xlsx")),
                mock.patch.object(self.mod.pd, "read_excel", return_value=frame),
            ):
                df = self.mod.extract()
            self.assertEqual(len(df), 0)
            self.assertEqual(
                list(df.columns),
                ["source", "edition", "data_year", "label", "continent", "stated_area_km2", "footnote"],
            )

    def test_deterministic_sort_breaks_ties_on_footnote(self):
        with tempfile.TemporaryDirectory() as td:
            xlsx = os.path.join(td, "r_iia_land_1909_country_area.xlsx")
            open(xlsx, "wb").close()
            frame_rev = pd.DataFrame(
                {
                    "country": ["INDE BRITANNIQUE:", "INDE BRITANNIQUE:"],
                    "continent": ["Asie", "Asie"],
                    "unit": ["square kilometers", "square kilometers"],
                    "1911": [2012967.0, 2646259.0],
                    "footnotes": ["india indigenous states", "british"],
                }
            )
            with (
                mock.patch.object(self.mod, "IIA_GLOB", os.path.join(td, "r_iia_*.xlsx")),
                mock.patch.object(self.mod, "FAO_GLOB", os.path.join(td, "no_fao_*.xlsx")),
                mock.patch.object(self.mod.pd, "read_excel", return_value=frame_rev),
            ):
                df = self.mod.extract()
            self.assertEqual(list(df["footnote"]), ["british", "india indigenous states"])

    def test_unknown_cli_flag_exits_nonzero_without_overwriting_dest(self):
        with tempfile.TemporaryDirectory() as td:
            dest = os.path.join(td, "source_stated_areas.csv")
            with open(dest, "w", encoding="utf-8") as fh:
                fh.write("SENTINEL\n")
            fake_df = pd.DataFrame(
                [
                    {
                        "source": "iia",
                        "edition": 1925,
                        "data_year": 1921,
                        "label": "Tunisie",
                        "continent": "Afrique",
                        "stated_area_km2": 125130.0,
                        "footnote": "",
                    }
                ]
            )
            with (
                mock.patch.object(self.mod, "DEST", dest),
                mock.patch.object(self.mod, "extract", return_value=fake_df),
                mock.patch.object(sys, "argv", ["08_source_stated_areas.py", "--chekc"]),
            ):
                with self.assertRaises(SystemExit) as cm:
                    self.mod.main()
            self.assertNotEqual(cm.exception.code, 0)
            with open(dest, encoding="utf-8") as fh:
                self.assertEqual(fh.read(), "SENTINEL\n")

    def test_check_mode_handles_column_mismatch_cleanly(self):
        with tempfile.TemporaryDirectory() as td:
            dest = os.path.join(td, "source_stated_areas.csv")
            with open(dest, "w", encoding="utf-8") as fh:
                fh.write("source,edition,wrong_col\niia,1925,1\n")
            fake_df = pd.DataFrame(
                [
                    {
                        "source": "iia",
                        "edition": 1925,
                        "data_year": 1921,
                        "label": "Tunisie",
                        "continent": "Afrique",
                        "stated_area_km2": 125130.0,
                        "footnote": "",
                    }
                ]
            )
            with (
                mock.patch.object(self.mod, "DEST", dest),
                mock.patch.object(self.mod, "extract", return_value=fake_df),
                mock.patch.object(sys, "argv", ["08_source_stated_areas.py", "--check"]),
            ):
                rc = self.mod.main()
            self.assertEqual(rc, 1)

    def test_atomic_write_preserves_existing_file_and_cleans_tmp_on_error(self):
        with tempfile.TemporaryDirectory() as td:
            dest = os.path.join(td, "source_stated_areas.csv")
            with open(dest, "w", encoding="utf-8") as fh:
                fh.write("ORIGINAL_CONTENT\n")
            fake_df = pd.DataFrame(
                [
                    {
                        "source": "iia",
                        "edition": 1925,
                        "data_year": 1921,
                        "label": "Tunisie",
                        "continent": "Afrique",
                        "stated_area_km2": 125130.0,
                        "footnote": "",
                    }
                ]
            )
            with (
                mock.patch.object(self.mod, "DEST", dest),
                mock.patch.object(self.mod, "extract", return_value=fake_df),
                mock.patch.object(self.mod.os, "replace", side_effect=OSError("disk full")),
                mock.patch.object(sys, "argv", ["08_source_stated_areas.py"]),
            ):
                with self.assertRaises(OSError):
                    self.mod.main()
            with open(dest, encoding="utf-8") as fh:
                self.assertEqual(fh.read(), "ORIGINAL_CONTENT\n")
            leftovers = [f for f in os.listdir(td) if f.endswith(".tmp")]
            self.assertEqual(leftovers, [])


class TestStage19CompositionOverlaps(unittest.TestCase):
    def setUp(self):
        self.mod = _load_stage("19_composition_overlaps.py", "stage_19_test")

    def test_year_handles_inf_and_bool_without_crashing(self):
        self.assertIsNone(self.mod.year(float("inf")))
        self.assertIsNone(self.mod.year("-inf"))
        self.assertIsNone(self.mod.year(float("nan")))
        self.assertIsNone(self.mod.year(True))
        self.assertIsNone(self.mod.year(False))
        self.assertEqual(self.mod.year("1950.0"), 1950)

    def test_norm_returns_empty_for_none_and_nan(self):
        self.assertEqual(self.mod.norm(None), "")
        self.assertEqual(self.mod.norm(float("nan")), "")
        self.assertEqual(self.mod.norm("Côte d'Ivoire"), "c te d ivoire")

    def test_shared_cells_handles_float_string_and_inf_years(self):
        panel = pd.DataFrame(
            {
                "source": ["iia", "iia", "iia", "iia"],
                "country": ["Whole Land", "Part Land", "Whole Land", "Part Land"],
                "item": ["wheat", "wheat", "barley", "barley"],
                "unit": ["t", "t", "t", "t"],
                "year": ["1950.0", "1950.0", float("inf"), float("inf")],
            }
        )
        cells, items = self.mod.shared_cells(panel, "iia", {"Whole Land"}, {"Part Land"})
        self.assertEqual((cells, items), (1, 1))

    def test_main_nullable_is_aggregate_does_not_drop_nulls_or_crash(self):
        with tempfile.TemporaryDirectory() as td:
            aliases = os.path.join(td, "applied_aliases.csv")
            registry = os.path.join(td, "polity_composition.csv")
            routings = os.path.join(td, "match_confidence.csv")
            out_csv = os.path.join(td, "composition_overlaps.csv")
            panel_pq = os.path.join(td, "layer_b.parquet")

            with open(aliases, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(["source_label", "source", "year_start", "year_end", "polity_code"])
                w.writerow(["Whole Land", "iia", "1920", "1930", "WHL-1920-1935"])
                w.writerow(["Part Land", "iia", "1920", "1930", "PRT-1920-1935"])
            with open(registry, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(["whole_code", "part_code"])
                w.writerow(["WHL-1920-1935", "PRT-1920-1935"])

            panel = pd.DataFrame(
                {
                    "source": ["iia", "iia", "iia", "iia"],
                    "country": ["Whole Land", "Part Land", "Whole Land", "Part Land"],
                    "item": ["wheat", "wheat", "rye", "rye"],
                    "unit": ["t", "t", "t", "t"],
                    "year": [1925, 1925, 1926, 1926],
                    "value": [100.0, 50.0, 200.0, 80.0],
                    "is_aggregate": pd.array([False, pd.NA, True, True], dtype="boolean"),
                }
            )
            panel.to_parquet(panel_pq, index=False)

            with (
                mock.patch.object(self.mod, "ALIASES", aliases),
                mock.patch.object(self.mod, "REGISTRY", registry),
                mock.patch.object(self.mod, "ROUTINGS", routings),
                mock.patch.object(self.mod, "OUT", out_csv),
                mock.patch.object(
                    sys, "argv", ["19_composition_overlaps.py", "--layer-b", panel_pq, "--write"]
                ),
            ):
                rc = self.mod.main()
            self.assertEqual(rc, 0)
            with open(out_csv, newline="", encoding="utf-8") as fh:
                rows = list(csv.DictReader(fh))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["shared_cells"], "1")
            self.assertEqual(rows[0]["shared_item_units"], "1")

    def test_main_deduplicates_repeated_registry_pairs(self):
        with tempfile.TemporaryDirectory() as td:
            aliases = os.path.join(td, "applied_aliases.csv")
            registry = os.path.join(td, "polity_composition.csv")
            routings = os.path.join(td, "match_confidence.csv")
            out_csv = os.path.join(td, "composition_overlaps.csv")

            with open(aliases, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(["source_label", "source", "year_start", "year_end", "polity_code"])
                w.writerow(["Whole Land", "iia", "1920", "1930", "WHL-1920-1935"])
                w.writerow(["Part Land", "iia", "1920", "1930", "PRT-1920-1935"])
            with open(registry, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(["whole_code", "part_code"])
                w.writerow(["WHL-1920-1935", "PRT-1920-1935"])
                w.writerow(["WHL-1920-1935", "PRT-1920-1935"])

            with (
                mock.patch.object(self.mod, "ALIASES", aliases),
                mock.patch.object(self.mod, "REGISTRY", registry),
                mock.patch.object(self.mod, "ROUTINGS", routings),
                mock.patch.object(self.mod, "OUT", out_csv),
                mock.patch.object(
                    sys,
                    "argv",
                    ["19_composition_overlaps.py", "--layer-b", os.path.join(td, "missing.parquet"), "--write"],
                ),
            ):
                rc = self.mod.main()
            self.assertEqual(rc, 0)
            with open(out_csv, newline="", encoding="utf-8") as fh:
                rows = list(csv.DictReader(fh))
            self.assertEqual(len(rows), 1)

    def test_check_keys_rejects_duplicate_committed_rows_and_blank_part_code(self):
        with tempfile.TemporaryDirectory() as td:
            aliases = os.path.join(td, "applied_aliases.csv")
            out_csv = os.path.join(td, "composition_overlaps.csv")

            with open(aliases, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(["source_label", "source", "year_start", "year_end", "polity_code"])
                w.writerow(["Whole Land", "iia", "1920", "1930", "WHL-1920-1935"])
                w.writerow(["Part Land", "iia", "1920", "1930", "PRT-1920-1935"])

            # Case A: duplicate (whole, part, source) in committed table
            with open(out_csv, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(["whole_code", "part_code", "source", "year_first", "year_last", "alias_visible"])
                w.writerow(["WHL-1920-1935", "PRT-1920-1935", "iia", "1920", "1930", "yes"])
                w.writerow(["WHL-1920-1935", "PRT-1920-1935", "iia", "1920", "1930", "yes"])

            registry = [{"whole_code": "WHL-1920-1935", "part_code": "PRT-1920-1935"}]
            with (
                mock.patch.object(self.mod, "ALIASES", aliases),
                mock.patch.object(self.mod, "OUT", out_csv),
            ):
                rc_dup = self.mod.check_keys(registry)
            self.assertEqual(rc_dup, 1)

            # Case B: corrupt blank part_code row when registry has a whole-only row
            with open(out_csv, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(["whole_code", "part_code", "source", "year_first", "year_last", "alias_visible"])
                w.writerow(["WHL-1920-1935", "PRT-1920-1935", "iia", "1920", "1930", "yes"])
                w.writerow(["WHL-1920-1935", "", "iia", "1920", "1930", "no"])
            registry_with_blank = [
                {"whole_code": "WHL-1920-1935", "part_code": "PRT-1920-1935"},
                {"whole_code": "WHL-1920-1935", "part_code": ""},
            ]
            with (
                mock.patch.object(self.mod, "ALIASES", aliases),
                mock.patch.object(self.mod, "OUT", out_csv),
            ):
                rc_blank = self.mod.check_keys(registry_with_blank)
            self.assertEqual(rc_blank, 1)

    def test_routing_table_skips_inverted_ranges_and_blank_polity_code(self):
        with tempfile.TemporaryDirectory() as td:
            aliases = os.path.join(td, "applied_aliases.csv")
            with open(aliases, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(["source_label", "source", "year_start", "year_end", "polity_code"])
                w.writerow(["Bad Range", "iia", "1935", "1920", "FOO-1920-1940"])
                w.writerow(["Blank Code", "iia", "1920", "1930", "   "])
                w.writerow(["Valid", "iia", "1920", "1930", "BAR-1920-1940"])
            with mock.patch.object(self.mod, "ALIASES", aliases):
                routes = self.mod.routing_table(include_matcher=False)
            self.assertEqual(list(routes.keys()), ["BAR-1920-1940"])

    def test_routing_table_resolves_blank_alias_bounds_from_polity_span(self):
        with tempfile.TemporaryDirectory() as td:
            polities = os.path.join(td, "polities_database.csv")
            aliases = os.path.join(td, "applied_aliases.csv")
            with open(polities, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(["polity_code", "start_year", "end_year", "wiki_status"])
                w.writerow(["COD-1910-1960", "1910", "1960", "active"])
                w.writerow(["FID-1887-1954", "1887", "1954", "active"])
                w.writerow(["SAR-1800-1860", "1800", "1860", "active"])
                w.writerow(["DED-1900-1950", "1900", "1950", "superseded"])
            with open(aliases, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(["source_label", "source", "year_start", "year_end", "polity_code"])
                # Both bounds blank -> [start_year, end_year - 1]
                w.writerow(["Belgian Congo", "", "", "", "COD-1910-1960"])
                # Blank year_end only -> [year_start, end_year - 1]
                w.writerow(["indochina", "", "1887", "", "FID-1887-1954"])
                # Blank year_start only -> [start_year, explicit year_end]
                w.writerow(["italy", "iia", "", "1860", "SAR-1800-1860"])
                # Non-blank malformed bound must NOT silently inherit polity start
                w.writerow(["Corrupt", "iia", "abc", "", "COD-1910-1960"])
                # Dead polity blank-bound alias ignored
                w.writerow(["Old Colony", "", "", "", "DED-1900-1950"])
                # Explicit year_start beyond end_year - 1 is inverted -> skipped
                w.writerow(["Too Late", "", "1960", "", "COD-1910-1960"])
            with (
                mock.patch.object(self.mod, "POLITIES", polities),
                mock.patch.object(self.mod, "ALIASES", aliases),
            ):
                routes = self.mod.routing_table(include_matcher=False)
            self.assertEqual(routes["COD-1910-1960"], [("", 1910, 1959, "Belgian Congo", "alias")])
            self.assertEqual(routes["FID-1887-1954"], [("", 1887, 1953, "indochina", "alias")])
            self.assertEqual(routes["SAR-1800-1860"], [("iia", 1800, 1860, "italy", "alias")])
            self.assertNotIn("DED-1900-1950", routes)

    def test_main_tracks_alias_visible_per_overlapping_alias_pair(self):
        with tempfile.TemporaryDirectory() as td:
            polities = os.path.join(td, "polities_database.csv")
            aliases = os.path.join(td, "applied_aliases.csv")
            registry = os.path.join(td, "polity_composition.csv")
            routings = os.path.join(td, "match_confidence.csv")
            out_csv = os.path.join(td, "composition_overlaps.csv")

            with open(polities, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(["polity_code", "start_year", "end_year", "wiki_status"])
                w.writerow(["WHL-1920-1935", "1920", "1935", "active"])
                w.writerow(["PRT-1920-1935", "1920", "1935", "active"])
                w.writerow(["WHL2-1920-1935", "1920", "1935", "active"])
                w.writerow(["PRT2-1920-1935", "1920", "1935", "active"])
            with open(aliases, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(["source_label", "source", "year_start", "year_end", "polity_code"])
                # Case A: wildcard alias on BOTH sides + mitchell matcher on BOTH sides.
                # Alias pair produces "(any)", NOT "mitchell"; mitchell must be alias_visible=no.
                w.writerow(["whole wild", "", "1921", "1931", "WHL-1920-1935"])
                w.writerow(["part wild", "", "1921", "1931", "PRT-1920-1935"])
                # Case B: disjoint-year aliases on same source bridged by matcher routings.
                w.writerow(["whole early", "iia", "1920", "1924", "WHL2-1920-1935"])
                w.writerow(["part late", "iia", "1926", "1930", "PRT2-1920-1935"])
            with open(routings, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(["polity_code", "source", "year_min", "year_max", "source_label", "method"])
                w.writerow(["WHL-1920-1935", "mitchell", "1921", "1931", "whole wild", "applied_alias"])
                w.writerow(["PRT-1920-1935", "mitchell", "1921", "1931", "part wild", "applied_alias"])
                w.writerow(["WHL2-1920-1935", "iia", "1926", "1930", "whole iso", "iso"])
                w.writerow(["PRT2-1920-1935", "iia", "1920", "1924", "part iso", "iso"])
            with open(registry, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(["whole_code", "part_code"])
                w.writerow(["WHL-1920-1935", "PRT-1920-1935"])
                w.writerow(["WHL2-1920-1935", "PRT2-1920-1935"])

            with (
                mock.patch.object(self.mod, "POLITIES", polities),
                mock.patch.object(self.mod, "ALIASES", aliases),
                mock.patch.object(self.mod, "REGISTRY", registry),
                mock.patch.object(self.mod, "ROUTINGS", routings),
                mock.patch.object(self.mod, "OUT", out_csv),
                mock.patch.object(
                    sys,
                    "argv",
                    ["19_composition_overlaps.py", "--layer-b", os.path.join(td, "missing.parquet"), "--write"],
                ),
            ):
                rc = self.mod.main()
            self.assertEqual(rc, 0)
            with open(out_csv, newline="", encoding="utf-8") as fh:
                by_key = {(r["whole_code"], r["part_code"], r["source"]): r for r in csv.DictReader(fh)}
            self.assertEqual(by_key[("WHL-1920-1935", "PRT-1920-1935", "(any)")]["alias_visible"], "yes")
            self.assertEqual(by_key[("WHL-1920-1935", "PRT-1920-1935", "mitchell")]["alias_visible"], "no")
            self.assertEqual(by_key[("WHL2-1920-1935", "PRT2-1920-1935", "iia")]["alias_visible"], "no")

    def test_check_keys_catches_unranged_alias_and_false_positive_alias_visible(self):
        with tempfile.TemporaryDirectory() as td:
            polities = os.path.join(td, "polities_database.csv")
            aliases = os.path.join(td, "applied_aliases.csv")
            out_csv = os.path.join(td, "composition_overlaps.csv")
            with open(polities, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(["polity_code", "start_year", "end_year", "wiki_status"])
                w.writerow(["COD-1910-1960", "1910", "1960", "active"])
                w.writerow(["COD-LEO-1933-1962", "1933", "1962", "active"])
            with open(aliases, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(["source_label", "source", "year_start", "year_end", "polity_code"])
                w.writerow(["Belgian Congo", "", "", "", "COD-1910-1960"])
                w.writerow(["belgian congo: leopoldville", "whep-normalize", "1933", "1959", "COD-LEO-1933-1962"])
            registry = [{"whole_code": "COD-1910-1960", "part_code": "COD-LEO-1933-1962"}]

            # Case A: missing row from unranged alias must fail check_keys
            with open(out_csv, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(["whole_code", "part_code", "source", "year_first", "year_last", "alias_visible"])
            with (
                mock.patch.object(self.mod, "POLITIES", polities),
                mock.patch.object(self.mod, "ALIASES", aliases),
                mock.patch.object(self.mod, "OUT", out_csv),
            ):
                self.assertEqual(self.mod.check_keys(registry), 1)

            # Case B: present unranged-alias row plus spurious alias_visible=yes row on another source
            with open(out_csv, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(["whole_code", "part_code", "source", "year_first", "year_last", "alias_visible"])
                w.writerow(["COD-1910-1960", "COD-LEO-1933-1962", "whep-normalize", "1933", "1959", "yes"])
                w.writerow(["COD-1910-1960", "COD-LEO-1933-1962", "mitchell", "1933", "1959", "yes"])
            with (
                mock.patch.object(self.mod, "POLITIES", polities),
                mock.patch.object(self.mod, "ALIASES", aliases),
                mock.patch.object(self.mod, "OUT", out_csv),
            ):
                self.assertEqual(self.mod.check_keys(registry), 1)


class TestStage25SamePolityOverlaps(unittest.TestCase):
    def setUp(self):
        self.mod = _load_stage("25_same_polity_overlaps.py", "stage_25_test")

    def test_norm_returns_empty_for_none_and_nan(self):
        self.assertEqual(self.mod.norm(None), "")
        self.assertEqual(self.mod.norm(float("nan")), "")

    def test_classify_zero_shared_cells_returns_undetermined(self):
        self.assertEqual(self.mod.classify(0, 0, 0, 0, 0, False), "undetermined")

    def test_build_drops_non_finite_values_preserving_count_invariant(self):
        with tempfile.TemporaryDirectory() as td:
            pq = os.path.join(td, "matched.parquet")
            df = pd.DataFrame(
                {
                    "whep_code": ["FOO-1900-2000"] * 6,
                    "source": ["iia"] * 6,
                    "country": ["Alpha", "Beta", "Alpha", "Beta", "Alpha", "Beta"],
                    "item": ["wheat", "wheat", "rye", "rye", "oats", "oats"],
                    "unit": ["t"] * 6,
                    "year": [1920, 1920, 1921, 1921, 1922, 1922],
                    "value": [float("inf"), float("inf"), float("inf"), 1.0, 10.0, 10.0],
                }
            )
            df.to_parquet(pq, index=False)
            rows = self.mod.build(pq)
            self.assertEqual(len(rows), 1)
            r = rows[0]
            self.assertEqual(r["shared_cells"], 1)
            self.assertEqual(r["shared_cells"], r["n_equal"] + r["n_a_gt_b"] + r["n_b_gt_a"])
            self.assertEqual(r["n_equal"], 1)

    def test_build_ignores_blank_whep_code_and_parses_string_or_inf_years(self):
        with tempfile.TemporaryDirectory() as td:
            pq = os.path.join(td, "matched.parquet")
            df = pd.DataFrame(
                {
                    "whep_code": ["   ", "   ", "FOO-1900-2000", "FOO-1900-2000", "FOO-1900-2000", "FOO-1900-2000"],
                    "source": ["iia"] * 6,
                    "country": ["A", "B", "Alpha", "Beta", "Alpha", "Beta"],
                    "item": ["wheat", "wheat", "wheat", "wheat", "rye", "rye"],
                    "unit": ["t"] * 6,
                    "year": ["1920.0", "1920.0", "1950.0", "1950.0", "inf", "inf"],
                    "value": [10.0, 20.0, 10.0, 10.0, 15.0, 15.0],
                }
            )
            df.to_parquet(pq, index=False)
            rows = self.mod.build(pq)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["whep_code"], "FOO-1900-2000")
            self.assertEqual(rows[0]["years"], "1950-1950")

    def test_build_coerces_numeric_string_values(self):
        with tempfile.TemporaryDirectory() as td:
            pq = os.path.join(td, "matched.parquet")
            df = pd.DataFrame(
                {
                    "whep_code": ["FOO-1900-2000", "FOO-1900-2000"],
                    "source": ["iia", "iia"],
                    "country": ["Alpha", "Beta"],
                    "item": ["wheat", "wheat"],
                    "unit": ["t", "t"],
                    "year": [1920, 1920],
                    "value": ["12.5", "12.5"],
                }
            )
            df.to_parquet(pq, index=False)
            rows = self.mod.build(pq)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["n_equal"], 1)

    def test_write_utf8_under_ascii_locale(self):
        with tempfile.TemporaryDirectory() as td:
            out_path = os.path.join(td, "same_polity_overlaps.csv")
            script_path = os.path.join(AUTOIMPROVE, "25_same_polity_overlaps.py")
            code = (
                "import importlib.util\n"
                f"spec = importlib.util.spec_from_file_location('s25', {script_path!r})\n"
                "m = importlib.util.module_from_spec(spec)\n"
                "spec.loader.exec_module(m)\n"
                "rows = [{'whep_code': 'DZA-1919-1962', 'source': 'iia', 'label_a': 'Alg\\xe9rie', "
                "'label_b': 'Alg\\xe9rie Nord', 'relation': 'undetermined', 'shared_cells': 1, "
                "'n_equal': 0, 'n_a_gt_b': 1, 'n_b_gt_a': 0, 'distinct_values': 2, "
                "'years': '1925-1925', 'rows_a': 1, 'rows_b': 1}]\n"
                f"m.write(rows, {out_path!r})\n"
            )
            env = {**os.environ, "LC_ALL": "C", "LANG": "C", "PYTHONUTF8": "0"}
            proc = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            with open(out_path, encoding="utf-8") as fh:
                self.assertIn("Algérie", fh.read())


class TestStage34AreaRevisionBoundaries(unittest.TestCase):
    def setUp(self):
        self.mod = _load_stage("34_area_revision_boundaries.py", "stage_34_test")

    def _run_build_with_fixtures(self, stated_rows, polity_rows, assign_map, ours=None, explained=()):
        with tempfile.TemporaryDirectory() as td:
            stated_csv = os.path.join(td, "source_stated_areas.csv")
            polities_csv = os.path.join(td, "polities_database.csv")
            pd.DataFrame(stated_rows).to_csv(stated_csv, index=False)
            pd.DataFrame(polity_rows).to_csv(polities_csv, index=False)

            fake_v = types.ModuleType("validate_stated_areas")
            fake_v.CSV_PATH = polities_csv
            fake_v.BASELINE = set(explained)
            fake_v.SOURCE_NOTES = set()
            fake_v.analyse = lambda: {
                "lexicon": {},
                "ours": set(ours) if ours is not None else {r["polity_code"] for r in polity_rows},
            }
            fake_v.lexicon_target = lambda lex, label, yr: None
            fake_v.normalise_label = lambda s: str(s).lower().strip()

            fake_ml = types.ModuleType("matchlib")

            class _FakeMatcher:
                def __init__(self, *args, **kwargs):
                    pass

                def assign(self, cand, iso, source, year):
                    return (assign_map.get((cand, source, year)), "mock")

            fake_ml.Matcher = _FakeMatcher

            with (
                mock.patch.object(self.mod, "STATED", stated_csv),
                mock.patch.object(self.mod, "POLITIES", polities_csv),
                mock.patch.dict(sys.modules, {"validate_stated_areas": fake_v, "matchlib": fake_ml}),
            ):
                return self.mod.build()

    def test_format_number_handles_inf_and_nan(self):
        self.assertEqual(self.mod._n(float("inf")), "inf")
        self.assertEqual(self.mod._n(float("nan")), "nan")
        self.assertEqual(self.mod._n(100.0), "100")

    def test_exclusive_end_year_boundary_verdict(self):
        stated = [
            {"source": "iia", "edition": 1913, "data_year": 1913, "label": "Fooland", "stated_area_km2": 100.0, "footnote": ""},
            {"source": "iia", "edition": 1921, "data_year": 1920, "label": "Fooland", "stated_area_km2": 200.0, "footnote": ""},
        ]
        polities = [
            {"polity_code": "FOO-1900-1920", "start_year": 1900, "end_year": 1920, "wiki_status": "active"},
        ]
        rows = self._run_build_with_fixtures(
            stated, polities, {("Fooland", "iia", 1920): "FOO-1900-1920"}
        )
        self.assertEqual(len(rows), 1)
        # end_year=1920 is EXCLUSIVE ([1900, 1920)), so 1913->1920 crosses the boundary at 1920.
        self.assertEqual(rows[0]["verdict"], "our_boundary_falls_between")

    def test_same_year_edition_disagreement_does_not_emit_equal_year_revision(self):
        stated = [
            {"source": "iia", "edition": 1925, "data_year": 1921, "label": "Fooland", "stated_area_km2": 100.0, "footnote": ""},
            {"source": "iia", "edition": 1929, "data_year": 1921, "label": "Fooland", "stated_area_km2": 300.0, "footnote": ""},
            {"source": "iia", "edition": 1933, "data_year": 1925, "label": "Fooland", "stated_area_km2": 300.0, "footnote": ""},
        ]
        polities = [
            {"polity_code": "FOO-1900-1950", "start_year": 1900, "end_year": 1950, "wiki_status": "active"},
        ]
        rows = self._run_build_with_fixtures(
            stated,
            polities,
            {("Fooland", "iia", 1921): "FOO-1900-1950", ("Fooland", "iia", 1925): "FOO-1900-1950"},
        )
        for r in rows:
            self.assertLess(r["year_before"], r["year_after"])

    def test_non_finite_area_and_null_year_ignored_without_crash(self):
        stated = [
            {"source": "iia", "edition": 1913, "data_year": 1913, "label": "Fooland", "stated_area_km2": 100.0, "footnote": ""},
            {"source": "iia", "edition": 1921, "data_year": 1921, "label": "Fooland", "stated_area_km2": float("inf"), "footnote": ""},
            {"source": "iia", "edition": 1925, "data_year": float("nan"), "label": "Fooland", "stated_area_km2": 200.0, "footnote": ""},
        ]
        polities = [
            {"polity_code": "FOO-1900-1950", "start_year": 1900, "end_year": 1950, "wiki_status": "active"},
        ]
        rows = self._run_build_with_fixtures(
            stated, polities, {("Fooland", "iia", 1921): "FOO-1900-1950"}
        )
        self.assertEqual(rows, [])

    def test_dead_polity_excluded_from_build(self):
        stated = [
            {"source": "iia", "edition": 1913, "data_year": 1913, "label": "Fooland", "stated_area_km2": 100.0, "footnote": ""},
            {"source": "iia", "edition": 1921, "data_year": 1921, "label": "Fooland", "stated_area_km2": 250.0, "footnote": ""},
        ]
        polities = [
            {"polity_code": "FOO-1900-1950", "start_year": 1900, "end_year": 1950, "wiki_status": "retired"},
        ]
        rows = self._run_build_with_fixtures(
            stated, polities, {("Fooland", "iia", 1921): "FOO-1900-1950"}
        )
        self.assertEqual(rows, [])

    def test_check_mode_fails_on_missing_committed_input(self):
        with tempfile.TemporaryDirectory() as td:
            with (
                mock.patch.object(self.mod, "STATED", os.path.join(td, "missing_stated.csv")),
                mock.patch.object(self.mod, "POLITIES", os.path.join(td, "missing_polities.csv")),
                mock.patch.object(sys, "argv", ["34_area_revision_boundaries.py", "--check"]),
            ):
                rc = self.mod.main()
            self.assertEqual(rc, 1)

    def test_write_utf8_under_ascii_locale(self):
        with tempfile.TemporaryDirectory() as td:
            out_path = os.path.join(td, "area_revision_boundaries.csv")
            script_path = os.path.join(AUTOIMPROVE, "34_area_revision_boundaries.py")
            code = (
                "import importlib.util\n"
                f"spec = importlib.util.spec_from_file_location('s34', {script_path!r})\n"
                "m = importlib.util.module_from_spec(spec)\n"
                "spec.loader.exec_module(m)\n"
                "rows = [{'label': 'ALG\\xc9RIE', 'footnote': '', 'source': 'iia', 'step_pct': '281.8', "
                "'year_before': 1921, 'year_after': 1932, 'area_before': '575289', 'area_after': '2196294', "
                "'polity_code': 'DZA-1919-1962', 'polity_start': 1919, 'polity_end': 1962, "
                "'verdict': 'one_polity_spans_the_revision'}]\n"
                f"m.write(rows, {out_path!r})\n"
            )
            env = {**os.environ, "LC_ALL": "C", "LANG": "C", "PYTHONUTF8": "0"}
            proc = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            with open(out_path, encoding="utf-8") as fh:
                self.assertIn("ALGÉRIE", fh.read())


class TestStage44BorderStability(unittest.TestCase):
    def setUp(self):
        self.mod = _load_stage("44_border_stability.py", "stage_44_test")

    def test_close_rejects_inf_and_nan(self):
        tol = (10.0, 0.0003)
        self.assertFalse(self.mod._close("inf", "100", tol))
        self.assertFalse(self.mod._close("-inf", "100", tol))
        self.assertFalse(self.mod._close("inf", "-inf", tol))
        self.assertFalse(self.mod._close("inf", "inf", tol))
        self.assertFalse(self.mod._close("nan", "nan", tol))
        self.assertTrue(self.mod._close("", "", tol))
        self.assertTrue(self.mod._close("100", "100.01", tol))

    def test_int_handles_inf_and_bool_without_crashing(self):
        self.assertIsNone(self.mod._int("inf"))
        self.assertIsNone(self.mod._int(float("inf")))
        self.assertIsNone(self.mod._int(float("nan")))
        self.assertIsNone(self.mod._int(True))
        self.assertEqual(self.mod._int("1950"), 1950)

    def test_build_handles_null_gwcode_in_cshapes(self):
        with tempfile.TemporaryDirectory() as td:
            cs_path = os.path.join(td, "cshapes.gpkg")
            pol_csv = os.path.join(td, "polities_database.csv")
            gpkg_path = os.path.join(td, "missing.gpkg")

            sq = box(0, 0, 2, 2)
            cs_gdf = gpd.GeoDataFrame(
                {
                    "gwcode": [2.0, float("nan")],
                    "gwsdate": pd.to_datetime(["1900-01-01", "1900-01-01"]),
                    "gwedate": pd.to_datetime(["1920-12-31", "1920-12-31"]),
                    "gwsyear": [1900, 1900],
                    "gweyear": [1920, 1920],
                },
                geometry=[sq, sq],
                crs="EPSG:4326",
            )
            cs_gdf.to_file(cs_path, driver="GPKG")

            pd.DataFrame(
                [
                    {
                        "polity_code": "FOO-1900-1920",
                        "start_year": "1900",
                        "end_year": "1920",
                        "cow_code": "2",
                        "polity_type": "national",
                        "polygon_source": "test",
                    }
                ]
            ).to_csv(pol_csv, index=False)

            with (
                mock.patch.object(self.mod, "CSHAPES", cs_path),
                mock.patch.object(self.mod, "POLDB", pol_csv),
                mock.patch.object(self.mod, "GPKG", gpkg_path),
            ):
                out = self.mod.build()
            self.assertEqual(len(out), 1)
            self.assertEqual(out.loc[0, "border_verdict"], "stable_confirmed")

    def test_build_handles_invalid_bowtie_cshapes_geometry(self):
        with tempfile.TemporaryDirectory() as td:
            cs_path = os.path.join(td, "cshapes.gpkg")
            pol_csv = os.path.join(td, "polities_database.csv")
            gpkg_path = os.path.join(td, "polities_database.gpkg")

            bowtie = Polygon([(0, 0), (2, 2), (2, 0), (0, 2), (0, 0)])
            sq = box(0, 0, 2, 2)
            cs_gdf = gpd.GeoDataFrame(
                {
                    "gwcode": [2, 2],
                    "gwsdate": pd.to_datetime(["1900-01-01", "1910-01-01"]),
                    "gwedate": pd.to_datetime(["1909-12-31", "1920-12-31"]),
                    "gwsyear": [1900, 1910],
                    "gweyear": [1909, 1920],
                },
                geometry=[bowtie, sq],
                crs="EPSG:4326",
            )
            cs_gdf.to_file(cs_path, driver="GPKG")

            pd.DataFrame(
                [
                    {
                        "polity_code": "FOO-1900-1920",
                        "start_year": "1900",
                        "end_year": "1920",
                        "cow_code": "2",
                        "polity_type": "national",
                        "polygon_source": "test",
                    }
                ]
            ).to_csv(pol_csv, index=False)

            our_gdf = gpd.GeoDataFrame(
                {"polity_code": ["FOO-1900-1920"]}, geometry=[sq], crs="EPSG:4326"
            )
            our_gdf.to_file(gpkg_path, driver="GPKG")

            with (
                mock.patch.object(self.mod, "CSHAPES", cs_path),
                mock.patch.object(self.mod, "POLDB", pol_csv),
                mock.patch.object(self.mod, "GPKG", gpkg_path),
            ):
                out = self.mod.build()
            self.assertEqual(len(out), 1)
            self.assertEqual(out.loc[0, "border_verdict"], "changed")
            self.assertEqual(int(out.loc[0, "n_reference_borders"]), 2)

    def test_build_skips_inverted_span_without_crashing(self):
        with tempfile.TemporaryDirectory() as td:
            cs_path = os.path.join(td, "cshapes.gpkg")
            pol_csv = os.path.join(td, "polities_database.csv")
            gpkg_path = os.path.join(td, "missing.gpkg")

            cs_gdf = gpd.GeoDataFrame(
                {
                    "gwcode": [2],
                    "gwsdate": pd.to_datetime(["1900-01-01"]),
                    "gwedate": pd.to_datetime(["1920-12-31"]),
                    "gwsyear": [1900],
                    "gweyear": [1920],
                },
                geometry=[box(0, 0, 2, 2)],
                crs="EPSG:4326",
            )
            cs_gdf.to_file(cs_path, driver="GPKG")

            pd.DataFrame(
                [
                    {
                        "polity_code": "BAD-1950-1",
                        "start_year": "1950",
                        "end_year": "1",
                        "cow_code": "2",
                        "polity_type": "national",
                        "polygon_source": "test",
                    }
                ]
            ).to_csv(pol_csv, index=False)

            with (
                mock.patch.object(self.mod, "CSHAPES", cs_path),
                mock.patch.object(self.mod, "POLDB", pol_csv),
                mock.patch.object(self.mod, "GPKG", gpkg_path),
            ):
                out = self.mod.build()
            self.assertEqual(len(out), 1)
            self.assertEqual(out.loc[0, "border_verdict"], "no_reference")

    def test_build_counts_inclusive_endpoint_days_for_one_year_polities(self):
        with tempfile.TemporaryDirectory() as td:
            cs_path = os.path.join(td, "cshapes.gpkg")
            pol_csv = os.path.join(td, "polities_database.csv")
            gpkg_path = os.path.join(td, "missing.gpkg")

            sq = box(0, 0, 2, 2)
            cs_gdf = gpd.GeoDataFrame(
                {
                    # 710: exact non-leap year 1913-01-01..1913-12-31 (365 inclusive days)
                    #      plus an adjacent disjoint feature ending 1912-12-31
                    # 552: spanning non-leap year 1889-01-01..1891-06-10 (365 inclusive days in 1890)
                    # 471: spanning leap year 1960-01-01..1961-09-30 (366 inclusive days in 1960)
                    # 901: non-leap missing Jan 1 (1915-01-02..1915-12-31 -> 364 inclusive days)
                    # 902: leap missing Jan 1..2 (1964-01-03..1964-12-31 -> 364 inclusive days)
                    # 903: non-leap missing Dec 31 (1917-01-01..1917-12-30 -> 364 inclusive days)
                    "gwcode": [710, 710, 552, 471, 901, 902, 903],
                    "gwsdate": pd.to_datetime([
                        "1912-01-01",
                        "1913-01-01",
                        "1889-01-01",
                        "1960-01-01",
                        "1915-01-02",
                        "1964-01-03",
                        "1917-01-01",
                    ]),
                    "gwedate": pd.to_datetime([
                        "1912-12-31",
                        "1913-12-31",
                        "1891-06-10",
                        "1961-09-30",
                        "1915-12-31",
                        "1964-12-31",
                        "1917-12-30",
                    ]),
                    "gwsyear": [1912, 1913, 1889, 1960, 1915, 1964, 1917],
                    "gweyear": [1912, 1913, 1891, 1961, 1915, 1964, 1917],
                },
                geometry=[sq] * 7,
                crs="EPSG:4326",
            )
            cs_gdf.to_file(cs_path, driver="GPKG")

            pd.DataFrame(
                [
                    {
                        "polity_code": "NONLEAP-EXACT-1913-1914",
                        "start_year": "1913",
                        "end_year": "1914",
                        "cow_code": "710",
                        "polity_type": "national",
                        "polygon_source": "test",
                    },
                    {
                        "polity_code": "NONLEAP-SPAN-1890-1891",
                        "start_year": "1890",
                        "end_year": "1891",
                        "cow_code": "552",
                        "polity_type": "national",
                        "polygon_source": "test",
                    },
                    {
                        "polity_code": "LEAP-SPAN-1960-1961",
                        "start_year": "1960",
                        "end_year": "1961",
                        "cow_code": "471",
                        "polity_type": "national",
                        "polygon_source": "test",
                    },
                    {
                        "polity_code": "SHORT-START-1915-1916",
                        "start_year": "1915",
                        "end_year": "1916",
                        "cow_code": "901",
                        "polity_type": "national",
                        "polygon_source": "test",
                    },
                    {
                        "polity_code": "SHORT-LEAP-1964-1965",
                        "start_year": "1964",
                        "end_year": "1965",
                        "cow_code": "902",
                        "polity_type": "national",
                        "polygon_source": "test",
                    },
                    {
                        "polity_code": "SHORT-END-1917-1918",
                        "start_year": "1917",
                        "end_year": "1918",
                        "cow_code": "903",
                        "polity_type": "national",
                        "polygon_source": "test",
                    },
                ]
            ).to_csv(pol_csv, index=False)

            with (
                mock.patch.object(self.mod, "CSHAPES", cs_path),
                mock.patch.object(self.mod, "POLDB", pol_csv),
                mock.patch.object(self.mod, "GPKG", gpkg_path),
            ):
                out = self.mod.build().set_index("polity_code")

            self.assertEqual(out.loc["NONLEAP-EXACT-1913-1914", "border_verdict"], "stable_confirmed")
            self.assertEqual(int(out.loc["NONLEAP-EXACT-1913-1914", "n_reference_borders"]), 1)
            self.assertEqual(out.loc["NONLEAP-EXACT-1913-1914", "reference_covers"], "1913-1913")

            self.assertEqual(out.loc["NONLEAP-SPAN-1890-1891", "border_verdict"], "stable_confirmed")
            self.assertEqual(int(out.loc["NONLEAP-SPAN-1890-1891", "n_reference_borders"]), 1)
            self.assertEqual(out.loc["NONLEAP-SPAN-1890-1891", "reference_covers"], "1890-1890")

            self.assertEqual(out.loc["LEAP-SPAN-1960-1961", "border_verdict"], "stable_confirmed")
            self.assertEqual(int(out.loc["LEAP-SPAN-1960-1961", "n_reference_borders"]), 1)
            self.assertEqual(out.loc["LEAP-SPAN-1960-1961", "reference_covers"], "1960-1960")

            # 364 inclusive days (< MIN_OVERLAP_DAYS = 365) must stay excluded
            self.assertEqual(out.loc["SHORT-START-1915-1916", "border_verdict"], "no_reference")
            self.assertEqual(int(out.loc["SHORT-START-1915-1916", "n_reference_borders"]), 0)
            self.assertEqual(out.loc["SHORT-LEAP-1964-1965", "border_verdict"], "no_reference")
            self.assertEqual(int(out.loc["SHORT-LEAP-1964-1965", "n_reference_borders"]), 0)
            self.assertEqual(out.loc["SHORT-END-1917-1918", "border_verdict"], "no_reference")
            self.assertEqual(int(out.loc["SHORT-END-1917-1918", "n_reference_borders"]), 0)

    def test_check_reports_duplicate_polity_code_instead_of_series_crash(self):
        with tempfile.TemporaryDirectory() as td:
            cs_path = os.path.join(td, "fake.shp")
            open(cs_path, "wb").close()
            dest = os.path.join(td, "border_stability.csv")
            row = {col: "" for col in self.mod.FIELDS}
            row.update({"polity_code": "FOO-1900-1920", "start_year": "1900", "end_year": "1920",
                        "border_verdict": "no_reference", "n_reference_borders": "0",
                        "reference_bookkeeping_steps": "0"})
            pd.DataFrame([row, row], columns=self.mod.FIELDS).to_csv(dest, index=False)
            fresh = pd.DataFrame([row], columns=self.mod.FIELDS)

            with (
                mock.patch.object(self.mod, "CSHAPES", cs_path),
                mock.patch.object(self.mod, "DEST", dest),
                mock.patch.object(self.mod, "build", return_value=fresh),
                mock.patch.object(sys, "argv", ["44_border_stability.py", "--check"]),
            ):
                rc = self.mod.main()
            self.assertEqual(rc, 1)

    def test_unknown_cli_flag_exits_nonzero_without_overwriting_dest(self):
        with tempfile.TemporaryDirectory() as td:
            cs_path = os.path.join(td, "fake.shp")
            open(cs_path, "wb").close()
            dest = os.path.join(td, "border_stability.csv")
            with open(dest, "w", encoding="utf-8") as fh:
                fh.write("SENTINEL\n")
            fresh = pd.DataFrame([], columns=self.mod.FIELDS)

            with (
                mock.patch.object(self.mod, "CSHAPES", cs_path),
                mock.patch.object(self.mod, "DEST", dest),
                mock.patch.object(self.mod, "build", return_value=fresh),
                mock.patch.object(sys, "argv", ["44_border_stability.py", "--chekc"]),
            ):
                with self.assertRaises(SystemExit) as cm:
                    self.mod.main()
            self.assertNotEqual(cm.exception.code, 0)
            with open(dest, encoding="utf-8") as fh:
                self.assertEqual(fh.read(), "SENTINEL\n")

    def test_atomic_write_cleans_up_tmp_file_on_error(self):
        with tempfile.TemporaryDirectory() as td:
            cs_path = os.path.join(td, "fake.shp")
            open(cs_path, "wb").close()
            dest = os.path.join(td, "border_stability.csv")
            with open(dest, "w", encoding="utf-8") as fh:
                fh.write("ORIGINAL\n")
            fresh = pd.DataFrame([], columns=self.mod.FIELDS)

            with (
                mock.patch.object(self.mod, "CSHAPES", cs_path),
                mock.patch.object(self.mod, "DEST", dest),
                mock.patch.object(self.mod, "build", return_value=fresh),
                mock.patch.object(self.mod.os, "replace", side_effect=OSError("disk full")),
                mock.patch.object(sys, "argv", ["44_border_stability.py"]),
            ):
                with self.assertRaises(OSError):
                    self.mod.main()
            with open(dest, encoding="utf-8") as fh:
                self.assertEqual(fh.read(), "ORIGINAL\n")
            leftovers = [f for f in os.listdir(td) if ".tmp" in f]
            self.assertEqual(leftovers, [])


if __name__ == "__main__":
    unittest.main()
