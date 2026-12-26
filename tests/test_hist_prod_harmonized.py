#!/usr/bin/env python3
"""Offline unit tests for pipelines/historical-production-harmonized/*.R.

Covers mechanical bugs and invariants in:
  - pipelines/historical-production-harmonized/R/resolve_collapse_groups.R
  - pipelines/historical-production-harmonized/R/lpjml_covariates.R
  - pipelines/historical-production-harmonized/build.R

All fixtures are tiny synthetic tables created inside TemporaryDirectory().
Zero network access and strictly low memory footprint.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PIPE_DIR = os.path.join(REPO, "pipelines", "historical-production-harmonized")
BUILD_R = os.path.join(PIPE_DIR, "build.R")
RCG_R = os.path.join(PIPE_DIR, "R", "resolve_collapse_groups.R")
LPJ_R = os.path.join(PIPE_DIR, "R", "lpjml_covariates.R")


def _r_str(path: str) -> str:
    return path.replace("\\", "\\\\").replace('"', '\\"')


def run_r_script(
    code: str,
    tmpdir: str,
    env_override: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    script_path = os.path.join(tmpdir, "test_case.R")
    with open(script_path, "w", encoding="utf-8") as fh:
        fh.write(code)
    env = os.environ.copy()
    if env_override:
        env.update(env_override)
    return subprocess.run(
        ["Rscript", "--vanilla", script_path],
        cwd=tmpdir,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


LOAD_BUILD_HELPERS_R = f"""
load_build_helpers <- function(build_path = "{_r_str(BUILD_R)}") {{
  env <- new.env(parent = globalenv())
  exprs <- parse(file = build_path)
  for (e in exprs) {{
    if (is.call(e) && identical(e[[1L]], as.name("<-")) && length(e) == 3L) {{
      rhs <- e[[3L]]
      if (is.call(rhs) && identical(rhs[[1L]], as.name("function"))) {{
        eval(e, envir = env)
      }}
      lhs <- e[[2L]]
      if (is.name(lhs) && as.character(lhs) %in% c("DEAD_WIKI_STATUS")) {{
        eval(e, envir = env)
      }}
    }}
  }}
  env
}}
"""


class TestResolveCollapseGroups(unittest.TestCase):
    def _run(self, body: str) -> subprocess.CompletedProcess[str]:
        with tempfile.TemporaryDirectory() as tmpdir:
            code = f'source("{_r_str(RCG_R)}")\n{body}\n'
            return run_r_script(code, tmpdir)

    def test_source_rank_empty_returns_integer(self) -> None:
        proc = self._run(
            """
            r <- .source_rank(character(0))
            stopifnot(is.integer(r), length(r) == 0L)
            r2 <- .source_rank(c("fao1952", "sa_colonial", "unknown_src"))
            stopifnot(identical(r2, c(1L, 5L, 6L)))
            """
        )
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)

    def test_empty_and_singleton_resolutions_keep_full_schema_no_warning(self) -> None:
        proc = self._run(
            """
            expected_cols <- c(
              "year", "polity_code", "item_prod_code", "item_prod_name", "unit",
              "n_candidates", "candidates", "labels", "raw_items", "source_rules",
              "resolution", "published_source", "published_value"
            )
            empty_rows <- tibble::tibble(
              year = integer(), polity_code = character(), area_code = numeric(),
              item_prod_code = numeric(), item_prod = character(), item_cbs_code = numeric(),
              live_anim_code = numeric(), unit = character(), raw_source = character(),
              raw_country = character(), raw_item = character(), value = numeric(),
              value_grid = numeric(), source_grid_verdict = character()
            )
            res0 <- resolve_collapse_groups(empty_rows)
            stopifnot(nrow(res0$published) == 0L, nrow(res0$resolutions) == 0L)
            stopifnot(identical(names(res0$resolutions), expected_cols))
            stopifnot(is.character(res0$resolutions$resolution))

            single_row <- tibble::tibble(
              year = 1930L, polity_code = "AUT-1919-2025", area_code = 11,
              item_prod_code = 15, item_prod = "Wheat", item_cbs_code = 2511,
              live_anim_code = NA_real_, unit = "tonnes", raw_source = "juan",
              raw_country = "Austria", raw_item = "wheat", value = 100,
              value_grid = 1, source_grid_verdict = "fine"
            )
            res1 <- resolve_collapse_groups(single_row)
            stopifnot(nrow(res1$published) == 1L, nrow(res1$resolutions) == 0L)
            stopifnot(identical(names(res1$resolutions), expected_cols))
            options(warn = 2)
            tbl <- table(res1$resolutions$resolution)
            stopifnot(length(tbl) == 0L)
            """
        )
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)

    def test_na_or_empty_raw_source_rejected(self) -> None:
        proc = self._run(
            """
            rows_na <- tibble::tibble(
              year = c(1930L, 1930L), polity_code = c("AUT-1919-2025", "AUT-1919-2025"),
              area_code = c(11, 11), item_prod_code = c(15, 15), item_prod = c("Wheat", "Wheat"),
              item_cbs_code = c(2511, 2511), live_anim_code = c(NA_real_, NA_real_),
              unit = c("tonnes", "tonnes"), raw_source = c("iia", NA_character_),
              raw_country = c("Austria", "Austria"), raw_item = c("wheat", "wheat"),
              value = c(100, 50000), value_grid = c(1, 1), source_grid_verdict = c("fine", "fine")
            )
            err_na <- tryCatch({ resolve_collapse_groups(rows_na); FALSE }, error = function(e) TRUE)
            stopifnot(isTRUE(err_na))

            rows_empty <- rows_na
            rows_empty$raw_source[[2L]] <- ""
            err_empty <- tryCatch({ resolve_collapse_groups(rows_empty); FALSE }, error = function(e) TRUE)
            stopifnot(isTRUE(err_empty))
            """
        )
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)

    def test_same_values_rejects_nonfinite_and_empty(self) -> None:
        proc = self._run(
            """
            options(warn = 2)
            stopifnot(identical(.same_values(c(100, Inf)), FALSE))
            stopifnot(identical(.same_values(c(0, Inf)), FALSE))
            stopifnot(identical(.same_values(c(Inf, Inf)), FALSE))
            stopifnot(identical(.same_values(c(-Inf, -Inf)), FALSE))
            stopifnot(identical(.same_values(c(100, NA_real_)), FALSE))
            stopifnot(identical(.same_values(c(100, NaN)), FALSE))
            stopifnot(identical(.same_values(numeric(0)), FALSE))
            stopifnot(identical(.same_values(c(100, 100 + 1e-10)), TRUE))
            stopifnot(identical(.same_values(c(0, 0)), TRUE))
            """
        )
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)

    def test_reduce_one_source_nonfinite_and_empty(self) -> None:
        proc = self._run(
            """
            options(warn = 2)
            r_inf <- .reduce_one_source(c(100, 100, Inf))
            stopifnot(identical(r_inf$rule, "ambiguous"), is.na(r_inf$pick))

            r_na <- .reduce_one_source(c(100, NA_real_))
            stopifnot(identical(r_na$rule, "ambiguous"), is.na(r_na$pick))

            r_empty <- .reduce_one_source(numeric(0))
            stopifnot(identical(r_empty$rule, "ambiguous"), is.na(r_empty$pick))

            r_tbp <- .reduce_one_source(c(600, 350, 250))
            stopifnot(identical(r_tbp$rule, "total_beside_parts"), identical(r_tbp$pick, 1L))
            """
        )
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)

    def test_contradicts_handles_negative_nonfinite_and_empty(self) -> None:
        proc = self._run(
            """
            options(warn = 2)
            stopifnot(identical(.contradicts(c(-100, 0)), TRUE))
            stopifnot(identical(.contradicts(c(-10, -1)), TRUE))
            stopifnot(identical(.contradicts(c(-10, -8)), FALSE))
            stopifnot(identical(.contradicts(c(-5, 5)), TRUE))
            stopifnot(identical(.contradicts(c(100, NA_real_)), TRUE))
            stopifnot(identical(.contradicts(c(Inf, Inf)), TRUE))
            stopifnot(identical(.contradicts(numeric(0)), FALSE))
            stopifnot(identical(.contradicts(c(100)), FALSE))
            stopifnot(identical(.contradicts(c(0, 10)), TRUE))
            stopifnot(identical(.contradicts(c(100, 150)), FALSE))
            stopifnot(identical(.contradicts(c(100, 250)), TRUE))
            """
        )
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)

    def test_resolve_rejects_nonfinite_values_and_handles_missing_item_prod(self) -> None:
        proc = self._run(
            """
            mk_rows <- function(vals) {
              tibble::tibble(
                year = c(1930L, 1930L), polity_code = c("AUT-1919-2025", "AUT-1919-2025"),
                area_code = c(11, 11), item_prod_code = c(15, 15), item_prod = c("Wheat", "Wheat"),
                item_cbs_code = c(2511, 2511), live_anim_code = c(NA_real_, NA_real_),
                unit = c("tonnes", "tonnes"), raw_source = c("fao1952", "juan"),
                raw_country = c("Austria", "Austria"), raw_item = c("wheat", "wheat"),
                value = vals
              )
            }
            for (bad in list(c(100, Inf), c(100, -Inf), c(100, NA_real_), c(100, NaN))) {
              ok <- tryCatch({ resolve_collapse_groups(mk_rows(bad)); FALSE }, error = function(e) TRUE)
              stopifnot(isTRUE(ok))
            }

            # Direct call omitting optional provenance columns must keep item_prod_name column
            minimal <- mk_rows(c(100, 120)) |> dplyr::select(-"item_prod", -"raw_country", -"raw_item")
            res <- resolve_collapse_groups(minimal)
            stopifnot("item_prod_name" %in% names(res$resolutions))
            stopifnot(is.na(res$resolutions$item_prod_name[[1L]]))
            """
        )
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)

    def test_valid_resolution_rules_and_grid_coarsening(self) -> None:
        proc = self._run(
            """
            rows <- tibble::tibble(
              year = c(1930L, 1931L, 1931L, 1932L, 1932L, 1933L, 1933L, 1933L, 1934L, 1934L, 1935L, 1935L),
              polity_code = rep("AUT-1919-2025", 12L),
              area_code = rep(11, 12L),
              item_prod_code = rep(15, 12L),
              item_prod = rep("Wheat", 12L),
              item_cbs_code = rep(2511, 12L),
              live_anim_code = rep(NA_real_, 12L),
              unit = rep("tonnes", 12L),
              raw_source = c("juan", "fao1952", "juan", "iia", "iia", "iia", "iia", "iia", "fao1952", "juan", "fao1952", "juan"),
              raw_country = rep("Austria", 12L),
              raw_item = rep("wheat", 12L),
              value = c(100, 200, 200, 300, 300, 600, 350, 250, 400, 450, 100, 500),
              value_grid = c(1, 1, 100, 1, 1000, 1, 1, 1, 10, 1, 1, 1),
              source_grid_verdict = c("fine", "fine", "coarse_100", "mixed", "coarse_1000", "fine", "fine", "fine", "mixed", "fine", "fine", "fine")
            )
            res <- resolve_collapse_groups(rows)
            pub <- res$published
            # 1930 single, 1931 corroboration (grid coarsened to 100), 1932 within-src identical (grid 1000),
            # 1933 total_beside_parts (600), 1934 source_precedence (fao1952=400), 1935 withheld_contradiction
            stopifnot(identical(pub$year, c(1930L, 1931L, 1932L, 1933L, 1934L)))
            stopifnot(identical(pub$value, c(100, 200, 300, 600, 400)))
            stopifnot(identical(pub$value_grid, c(1, 100, 1000, 1, 10)))
            stopifnot(identical(pub$source_grid_verdict, c("fine", "coarse_100", "coarse_1000", "fine", "mixed")))
            # 1931 cross-source corroboration is not logged in audit; 1932..1935 are logged
            stopifnot(identical(res$resolutions$year, c(1932L, 1933L, 1934L, 1935L)))
            stopifnot(identical(
              res$resolutions$resolution,
              c("identical", "one_source", "source_precedence", "withheld_contradiction")
            ))
            """
        )
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)


class TestLPJmLCovariates(unittest.TestCase):
    def _run(self, body: str) -> subprocess.CompletedProcess[str]:
        with tempfile.TemporaryDirectory() as tmpdir:
            code = f'source("{_r_str(LPJ_R)}")\n{body}\n'
            return run_r_script(code, tmpdir)

    def test_single_lon_or_lat_surface_aborts_cleanly(self) -> None:
        proc = self._run(
            """
            surf_1lon <- data.frame(lon = c(10.25, 10.25), lat = c(47.25, 47.75), year = c(1900L, 1900L), val = c(100, 200))
            err1 <- tryCatch({ make_lpjml_surface_covariate(surf_1lon, "val"); FALSE }, error = function(e) TRUE)
            stopifnot(isTRUE(err1))

            surf_1lat <- data.frame(lon = c(10.25, 10.75), lat = c(47.25, 47.25), year = c(1900L, 1900L), val = c(100, 200))
            err2 <- tryCatch({ make_lpjml_surface_covariate(surf_1lat, "val"); FALSE }, error = function(e) TRUE)
            stopifnot(isTRUE(err2))
            """
        )
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)

    def test_nonfinite_surface_coords_and_values_filtered(self) -> None:
        proc = self._run(
            """
            base_surf <- data.frame(
              lon = c(10.25, 10.75, 10.25, 10.75),
              lat = c(47.25, 47.25, 47.75, 47.75),
              year = c(1900L, 1900L, 1900L, 1900L),
              val = c(100, 200, 300, 400)
            )
            dirty_surf <- rbind(
              base_surf,
              data.frame(lon = 10.25, lat = 47.25, year = 1900L, val = Inf),
              data.frame(lon = NA_real_, lat = 47.25, year = 1900L, val = 999),
              data.frame(lon = 10.25, lat = NA_real_, year = 1900L, val = 999),
              data.frame(lon = 10.25, lat = 47.25, year = NA_integer_, val = 999)
            )
            fn_clean <- make_lpjml_surface_covariate(base_surf, "val")
            fn_dirty <- make_lpjml_surface_covariate(dirty_surf, "val")

            pts <- sf::st_sf(geometry = sf::st_sfc(
              sf::st_point(c(10.25, 47.25)),
              sf::st_point(),
              sf::st_point(c(-70, 47.25)),
              crs = 4326
            ))
            v_clean <- fn_clean(pts, 1900)
            v_dirty <- fn_dirty(pts, 1900)
            stopifnot(all(is.finite(v_dirty)))
            stopifnot(identical(v_dirty, v_clean))
            stopifnot(v_dirty[[2L]] == 0, v_dirty[[3L]] == 0)
            """
        )
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)

    def test_out_of_bounds_query_returns_zero_and_polar_area_finite(self) -> None:
        proc = self._run(
            """
            # Polar cell centered at +/-90 must have positive finite area, never 0 -> Inf
            a_pole <- lpjml_grid_cell_area_ha(c(-90, 90), 0.5, 0.5)
            stopifnot(all(is.finite(a_pole)), all(a_pole > 0))

            # Out-of-bounds coordinates return NA_integer_ (density 0), not edge cell index
            idx <- lpjml_nearest_grid_index(c(-70, 9.99, 10.0, 10.25, 10.75, 11.0, 11.01, 50, NA, Inf), 10.25, 10.75, 0.5)
            stopifnot(identical(idx, c(NA_integer_, NA_integer_, 0L, 0L, 1L, 1L, NA_integer_, NA_integer_, NA_integer_, NA_integer_)))

            surf <- data.frame(
              lon = c(10.25, 10.75, 10.25, 10.75),
              lat = c(47.25, 47.25, 47.75, 47.75),
              year = c(1900L, 1900L, 1900L, 1900L),
              val = c(100, 200, 300, 400)
            )
            fn <- make_lpjml_surface_covariate(surf, "val")
            far_pts <- sf::st_sf(geometry = sf::st_sfc(
              sf::st_point(c(-70, -30)),
              sf::st_point(c(10.25, 80)),
              sf::st_point(c(10.25, 47.25)),
              crs = 4326
            ))
            vals <- fn(far_pts, 1900)
            stopifnot(vals[[1L]] == 0, vals[[2L]] == 0, vals[[3L]] > 0)
            """
        )
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)

    def test_empty_centroids_and_invalid_year(self) -> None:
        proc = self._run(
            """
            surf <- data.frame(
              lon = c(10.25, 10.75, 10.25, 10.75),
              lat = c(47.25, 47.25, 47.75, 47.75),
              year = c(1900L, 1900L, 1900L, 1900L),
              val = c(100, 200, 300, 400)
            )
            fn <- make_lpjml_surface_covariate(surf, "val")

            empty_sf <- sf::st_sf(geometry = sf::st_sfc(crs = 4326))
            res_empty <- fn(empty_sf, 1900)
            stopifnot(is.numeric(res_empty), length(res_empty) == 0L)

            pt_sf <- sf::st_sf(geometry = sf::st_sfc(sf::st_point(c(10.25, 47.25)), crs = 4326))
            for (bad_y in list(NA_real_, NaN, Inf, c(1900, 1950), numeric(0))) {
              err <- tryCatch({ fn(pt_sf, bad_y); FALSE }, error = function(e) TRUE)
              stopifnot(isTRUE(err))
            }
            """
        )
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)

    def test_crop_pattern_na_in_cft_mapping_and_invalid_args(self) -> None:
        proc = self._run(
            """
            tmp <- tempfile("lpj_cft_")
            dir.create(tmp)
            type_df <- tibble::tibble(
              lon = c(10.25, 10.75, 10.25, 10.75),
              lat = c(47.25, 47.25, 47.75, 47.75),
              year = rep(1900L, 4L),
              luh2_type = rep("c3ann", 4L),
              type_ha = c(100, 200, 300, 400)
            )
            pat_df <- tibble::tibble(
              lon = c(10.25, 10.75, 10.25, 10.75),
              lat = c(47.25, 47.25, 47.75, 47.75),
              item_prod_code = rep(15L, 4L),
              harvest_fraction = c(0.5, 0.5, 0.5, 0.5)
            )
            arrow::write_parquet(type_df, file.path(tmp, "type_cropland.parquet"))
            arrow::write_parquet(pat_df, file.path(tmp, "crop_patterns.parquet"))

            # cft_mapping with an NA item_prod_code row and missing item_prod_name column
            cft_with_na <- data.frame(
              item_prod_code = c(NA_integer_, 15L),
              luh2_type = c("c3ann", "c3ann"),
              stringsAsFactors = FALSE
            )
            fn <- make_lpjml_crop_pattern_covariate(tmp, 1900L, 15L, cft_mapping = cft_with_na)
            stopifnot(identical(attr(fn, "label"), "lpjml_15_c3ann_crop_pattern"))

            # NA item_prod_code or missing luh2_type must abort
            err_na_code <- tryCatch({
              make_lpjml_crop_pattern_covariate(tmp, 1900L, NA_integer_, cft_mapping = cft_with_na)
              FALSE
            }, error = function(e) TRUE)
            stopifnot(isTRUE(err_na_code))

            cft_bad_luh <- data.frame(item_prod_code = 15L, luh2_type = NA_character_, stringsAsFactors = FALSE)
            err_bad_luh <- tryCatch({
              make_lpjml_crop_pattern_covariate(tmp, 1900L, 15L, cft_mapping = cft_bad_luh)
              FALSE
            }, error = function(e) TRUE)
            stopifnot(isTRUE(err_bad_luh))
            """
        )
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)

    def test_crop_pattern_na_coords_dup_keys_and_double_negative(self) -> None:
        proc = self._run(
            """
            tmp <- tempfile("lpj_edge_")
            dir.create(tmp)
            cft <- data.frame(item_prod_code = 15L, item_prod_name = "Wheat", luh2_type = "c3ann", stringsAsFactors = FALSE)

            # 1. Duplicate (lon, lat) in crop_patterns must abort instead of silent overwrite
            type_df <- tibble::tibble(
              lon = c(10.25, 10.75, 10.25, 10.75),
              lat = c(47.25, 47.25, 47.75, 47.75),
              year = rep(1900L, 4L),
              luh2_type = rep("c3ann", 4L),
              type_ha = c(100, 200, 300, 400)
            )
            pat_dup <- tibble::tibble(
              lon = c(10.25, 10.25, 10.75, 10.25, 10.75),
              lat = c(47.25, 47.25, 47.25, 47.75, 47.75),
              item_prod_code = rep(15L, 5L),
              harvest_fraction = c(0.1, 0.9, 0.5, 0.5, 0.5)
            )
            arrow::write_parquet(type_df, file.path(tmp, "type_cropland.parquet"))
            arrow::write_parquet(pat_dup, file.path(tmp, "crop_patterns.parquet"))
            err_dup <- tryCatch({
              make_lpjml_crop_pattern_covariate(tmp, 1900L, 15L, cft_mapping = cft)
              FALSE
            }, error = function(e) TRUE)
            stopifnot(isTRUE(err_dup))

            # 2. Negative type_ha * negative harvest_fraction must NOT produce positive crop_pattern_ha
            type_neg <- tibble::tibble(
              lon = c(10.25, 10.75, 10.25, 10.75, 11.25),
              lat = c(47.25, 47.25, 47.75, 47.75, 47.25),
              year = rep(1900L, 5L),
              luh2_type = rep("c3ann", 5L),
              type_ha = c(100, 200, 300, 400, -500)
            )
            pat_neg <- tibble::tibble(
              lon = c(10.25, 10.75, 10.25, 10.75, 11.25),
              lat = c(47.25, 47.25, 47.75, 47.75, 47.25),
              item_prod_code = rep(15L, 5L),
              harvest_fraction = c(0.5, 0.5, 0.5, 0.5, -0.8)
            )
            arrow::write_parquet(type_neg, file.path(tmp, "type_cropland.parquet"))
            arrow::write_parquet(pat_neg, file.path(tmp, "crop_patterns.parquet"))
            fn_neg <- make_lpjml_crop_pattern_covariate(tmp, 1900L, 15L, cft_mapping = cft)
            pt_bad <- sf::st_sf(geometry = sf::st_sfc(sf::st_point(c(11.25, 47.25)), crs = 4326))
            stopifnot(fn_neg(pt_bad, 1900) == 0)

            # 3. NA coordinates in both type_cropland and crop_patterns must not join NA == NA
            type_na <- rbind(type_df, tibble::tibble(lon = NA_real_, lat = NA_real_, year = 1900L, luh2_type = "c3ann", type_ha = 999))
            pat_na <- tibble::tibble(
              lon = c(10.25, 10.75, 10.25, 10.75, NA_real_),
              lat = c(47.25, 47.25, 47.75, 47.75, NA_real_),
              item_prod_code = rep(15L, 5L),
              harvest_fraction = c(0.5, 0.5, 0.5, 0.5, 1.0)
            )
            arrow::write_parquet(type_na, file.path(tmp, "type_cropland.parquet"))
            arrow::write_parquet(pat_na, file.path(tmp, "crop_patterns.parquet"))
            fn_na <- make_lpjml_crop_pattern_covariate(tmp, 1900L, 15L, cft_mapping = cft)
            pt_empty <- sf::st_sf(geometry = sf::st_sfc(sf::st_point(), crs = 4326))
            stopifnot(fn_na(pt_empty, 1900) == 0)
            """
        )
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)

    def test_valid_total_cropland_and_crop_pattern_happy_path(self) -> None:
        proc = self._run(
            """
            tmp <- tempfile("lpj_ok_")
            dir.create(tmp)
            surf <- tibble::tibble(
              lon = c(10.25, 10.75, 10.25, 10.75),
              lat = c(47.25, 47.25, 47.75, 47.75),
              year = rep(1900L, 4L),
              cropland_ha = c(100, 200, 300, 400)
            )
            arrow::write_parquet(surf, file.path(tmp, "gridded_cropland.parquet"))
            fn_tot <- make_lpjml_total_cropland_covariate(tmp, 1900L)
            pts <- sf::st_sf(geometry = sf::st_sfc(
              sf::st_point(c(10.25, 47.25)),
              sf::st_point(c(10.75, 47.75)),
              crs = 4326
            ))
            vals <- fn_tot(sf::st_transform(pts, 3857), 1900)
            stopifnot(length(vals) == 2L, all(vals > 0), vals[[2L]] > vals[[1L]])
            """
        )
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)


class TestBuildHarmonized(unittest.TestCase):
    def _run_helper(self, body: str) -> subprocess.CompletedProcess[str]:
        with tempfile.TemporaryDirectory() as tmpdir:
            code = f"{LOAD_BUILD_HELPERS_R}\nbenv <- load_build_helpers()\n{body}\n"
            return run_r_script(code, tmpdir)

    def _run_build_fixture(
        self,
        setup_r: str,
        expect_success: bool = True,
    ) -> tuple[subprocess.CompletedProcess[str], str]:
        with tempfile.TemporaryDirectory() as tmpdir:
            lb_path = os.path.join(tmpdir, "layer_b.parquet")
            m_path = os.path.join(tmpdir, "matches.parquet")
            out_dir = os.path.join(tmpdir, "out")
            prep = run_r_script(
                f'lb_path <- "{_r_str(lb_path)}"\n'
                f'm_path <- "{_r_str(m_path)}"\n'
                f"{setup_r}\n",
                tmpdir,
            )
            self.assertEqual(prep.returncode, 0, f"Fixture prep failed:\n{prep.stderr}\n{prep.stdout}")
            proc = subprocess.run(
                ["Rscript", "--vanilla", BUILD_R, lb_path, m_path, out_dir],
                cwd=tmpdir,
                capture_output=True,
                text=True,
                check=False,
            )
            if expect_success:
                self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
            return proc, out_dir

    def test_polity_lookup_excludes_dead_polities_and_build_stops_on_retired(self) -> None:
        # 1. polity_lookup() must exclude retired & superseded rows from polities_database.csv
        proc = self._run_helper(
            f"""
            repo <- "{_r_str(REPO)}"
            raw_pol <- readr::read_csv(
              file.path(repo, "data", "final", "polities_database.csv"),
              col_types = readr::cols(.default = readr::col_character()),
              na = ""
            )
            dead_codes <- raw_pol$polity_code[raw_pol$wiki_status %in% c("retired", "superseded")]
            stopifnot(length(dead_codes) > 0L)
            pl <- benv$polity_lookup(repo)
            stopifnot(!any(pl$polity_code %in% dead_codes))
            """
        )
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)

        # 2. End-to-end build.R must STOP when a matched row routes to a retired polity
        setup = """
        lb <- tibble::tibble(
          source = "juan", source_detail = "d1", country = "Angola", iso3c = "AGO",
          item = "Wheat", item_code = "15", year = 1930L, value = 100, unit = "tonnes"
        )
        m <- tibble::tibble(
          source = "juan", country = "Angola", source_label_raw = "Angola", iso3c = "AGO",
          year = 1930L, item = "Wheat", value = 100, unit = "tonnes",
          whep_code = "AGO-1816-2025", match_method = "exact",
          value_divisor = 1, value_grid = 1, source_grid_verdict = "fine",
          item_withheld = FALSE, value_is_null = FALSE
        )
        arrow::write_parquet(lb, lb_path)
        arrow::write_parquet(m, m_path)
        """
        proc2, _ = self._run_build_fixture(setup, expect_success=False)
        self.assertNotEqual(
            proc2.returncode,
            0,
            f"build.R silently published retired polity AGO-1816-2025!\n{proc2.stdout}\n{proc2.stderr}",
        )

    def test_normalise_item_code_rejects_fractional_and_overflow(self) -> None:
        proc = self._run_helper(
            """
            got <- benv$normalise_item_code(c("15", "15.0", "15.7", "-15.3", "Inf", "NaN", "1e12", NA, "", "abc"))
            want <- c("15", "15", NA_character_, NA_character_, NA_character_, NA_character_, NA_character_, NA_character_, NA_character_, NA_character_)
            stopifnot(identical(got, want))
            stopifnot(identical(benv$normalise_item_code(character(0)), character(0)))
            """
        )
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)

    def test_same_or_both_na_num_inf_and_alignment_nrow_guard(self) -> None:
        proc = self._run_helper(
            """
            got <- benv$same_or_both_na_num(
              c(Inf, -Inf, Inf, 1.0, NA_real_, NaN),
              c(Inf, -Inf, -Inf, 1.0, NA_real_, NA_real_)
            )
            stopifnot(identical(got, c(TRUE, TRUE, FALSE, TRUE, TRUE, TRUE)))

            lb <- tibble::tibble(source = c("a", "b"), country = c("X", "Y"), iso3c = c("AUT", "AUT"), year = c(1930L, 1931L), item = c("Wheat", "Wheat"), unit = c("tonnes", "tonnes"), value = c(1, 2))
            m <- lb[1L, ]
            err <- tryCatch({ benv$validate_alignment(lb, m); FALSE }, error = function(e) TRUE)
            stopifnot(isTRUE(err))
            """
        )
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)

    def test_prepare_products_no_cross_item_live_anim_leak(self) -> None:
        proc = self._run_helper(
            """
            lookup <- benv$product_lookup()
            # Pick a real crop code (15 = Wheat, live_anim = NA) paired with an alias of a livestock product
            liv_row <- lookup[!is.na(lookup$item_alias) & !is.na(lookup$live_anim_code), ][1L, ]
            stopifnot(nrow(liv_row) == 1L)
            base <- tibble::tibble(
              raw_source = "juan", source_detail = "d1", raw_country = "Austria", iso3c = "AUT",
              raw_item = liv_row$item_alias, raw_item_code = "15", year = 1930L, value = 100,
              unit = "tonnes", raw_unit = "tonnes", whep_code = "AUT-1919-2025",
              match_method = "exact", value_grid = 1, source_grid_verdict = "fine",
              item_code = "15", item_alias = liv_row$item_alias
            )
            out <- benv$prepare_products(base, lookup)
            stopifnot(nrow(out) == 1L)
            stopifnot(identical(out$item_prod_code, "15"))
            stopifnot(is.na(out$live_anim), is.na(out$live_anim_code))
            """
        )
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)

    def test_build_handles_missing_match_method_and_layer_b_extra_cols(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            lb_path = os.path.join(tmpdir, "layer_b.parquet")
            m_path = os.path.join(tmpdir, "matches.parquet")
            out_dir = os.path.join(tmpdir, "out")
            prep = run_r_script(
                f"""
                lb <- tibble::tibble(
                  source = "juan", source_detail = "d1", country = "Austria", iso3c = "AUT",
                  item = "Wheat", item_code = "15", year = 1930L, value = 100, unit = "tonnes",
                  whep_code = "BOGUS", value_divisor = 999, match_method = "BOGUS"
                )
                m <- tibble::tibble(
                  source = "juan", country = "Austria", source_label_raw = "Austria", iso3c = "AUT",
                  year = 1930L, item = "Wheat", value = 100, unit = "tonnes",
                  whep_code = "AUT-1919-2025",
                  value_divisor = 1, value_grid = 1, source_grid_verdict = "fine",
                  item_withheld = FALSE, value_is_null = FALSE
                )
                arrow::write_parquet(lb, "{_r_str(lb_path)}")
                arrow::write_parquet(m, "{_r_str(m_path)}")
                """,
                tmpdir,
            )
            self.assertEqual(prep.returncode, 0, prep.stderr + prep.stdout)
            proc = subprocess.run(
                ["Rscript", "--vanilla", BUILD_R, lb_path, m_path, out_dir],
                cwd=tmpdir,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
            check = run_r_script(
                f"""
                h <- arrow::read_parquet("{_r_str(os.path.join(out_dir, 'historical_production_harmonized.parquet'))}")
                stopifnot(nrow(h) == 1L)
                stopifnot(identical(h$polity_code, "AUT-1919-2025"))
                stopifnot(identical(h$value, 100))
                stopifnot("match_method" %in% names(h), is.na(h$match_method[[1L]]))
                """,
                tmpdir,
            )
            self.assertEqual(check.returncode, 0, check.stderr + check.stdout)

    def test_build_rejects_invalid_divisors_flags_and_handles_non_int_inverse(self) -> None:
        # 1. Invalid divisors (0, negative, NA) and NA flags must abort
        for case_name, override_r in [
            ("zero_divisor", "m$value_divisor <- 0"),
            ("neg_divisor", "m$value_divisor <- -1"),
            ("na_divisor", "m$value_divisor <- NA_real_"),
            ("na_value_is_null", "m$value_is_null <- NA"),
            ("na_item_withheld", "m$item_withheld <- NA"),
        ]:
            setup = f"""
            lb <- tibble::tibble(
              source = "juan", source_detail = "d1", country = "Austria", iso3c = "AUT",
              item = "Wheat", item_code = "15", year = 1930L, value = 100, unit = "tonnes"
            )
            m <- tibble::tibble(
              source = "juan", country = "Austria", source_label_raw = "Austria", iso3c = "AUT",
              year = 1930L, item = "Wheat", value = 100, unit = "tonnes",
              whep_code = "AUT-1919-2025", match_method = "exact",
              value_divisor = 1, value_grid = 1, source_grid_verdict = "fine",
              item_withheld = FALSE, value_is_null = FALSE
            )
            {override_r}
            arrow::write_parquet(lb, lb_path)
            arrow::write_parquet(m, m_path)
            """
            proc, _ = self._run_build_fixture(setup, expect_success=False)
            self.assertNotEqual(
                proc.returncode,
                0,
                f"Case {case_name} should have aborted!\n{proc.stdout}\n{proc.stderr}",
            )

        # 2. Non-integer-inverse divisor 0.4 must scale 100 -> 250 (not 100 * round(2.5) = 200)
        with tempfile.TemporaryDirectory() as tmpdir:
            lb_path = os.path.join(tmpdir, "layer_b.parquet")
            m_path = os.path.join(tmpdir, "matches.parquet")
            out_dir = os.path.join(tmpdir, "out")
            prep = run_r_script(
                f"""
                lb <- tibble::tibble(
                  source = c("juan", "juan"), source_detail = c("d1", "d2"),
                  country = c("Austria", "Austria"), iso3c = c("AUT", "AUT"),
                  item = c("Wheat", "Wheat"), item_code = c("15", "15"),
                  year = c(1930L, 1931L), value = c(100, 25), unit = c("tonnes", "tonnes")
                )
                m <- tibble::tibble(
                  source = lb$source, country = lb$country, source_label_raw = lb$country,
                  iso3c = lb$iso3c, year = lb$year, item = lb$item, value = lb$value, unit = lb$unit,
                  whep_code = c("AUT-1919-2025", "AUT-1919-2025"), match_method = c("exact", "exact"),
                  value_divisor = c(0.4, 0.1), value_grid = c(0.4, 0.1),
                  source_grid_verdict = c("fine", "fine"),
                  item_withheld = c(FALSE, FALSE), value_is_null = c(FALSE, FALSE)
                )
                arrow::write_parquet(lb, "{_r_str(lb_path)}")
                arrow::write_parquet(m, "{_r_str(m_path)}")
                """,
                tmpdir,
            )
            self.assertEqual(prep.returncode, 0, prep.stderr + prep.stdout)
            proc = subprocess.run(
                ["Rscript", "--vanilla", BUILD_R, lb_path, m_path, out_dir],
                cwd=tmpdir,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
            check = run_r_script(
                f"""
                h <- arrow::read_parquet("{_r_str(os.path.join(out_dir, 'historical_production_harmonized.parquet'))}")
                stopifnot(nrow(h) == 2L)
                stopifnot(abs(h$value[h$year == 1930L] - 250) < 1e-9)
                stopifnot(abs(h$value_grid[h$year == 1930L] - 1) < 1e-9)
                stopifnot(identical(h$value[h$year == 1931L], 250))
                stopifnot(identical(h$value_grid[h$year == 1931L], 1))
                """,
                tmpdir,
            )
            self.assertEqual(check.returncode, 0, check.stderr + check.stdout)

    def test_build_filters_inf_values_and_rejects_na_source(self) -> None:
        # 1. Inf value must never leak into published parquet
        with tempfile.TemporaryDirectory() as tmpdir:
            lb_path = os.path.join(tmpdir, "layer_b.parquet")
            m_path = os.path.join(tmpdir, "matches.parquet")
            out_dir = os.path.join(tmpdir, "out")
            prep = run_r_script(
                f"""
                lb <- tibble::tibble(
                  source = c("juan", "iia"), source_detail = c("d1", "d2"),
                  country = c("Austria", "Austria"), iso3c = c("AUT", "AUT"),
                  item = c("Wheat", "Wheat"), item_code = c("15", "15"),
                  year = c(1930L, 1931L), value = c(100, Inf), unit = c("tonnes", "tonnes")
                )
                m <- tibble::tibble(
                  source = lb$source, country = lb$country, source_label_raw = lb$country,
                  iso3c = lb$iso3c, year = lb$year, item = lb$item, value = lb$value, unit = lb$unit,
                  whep_code = c("AUT-1919-2025", "AUT-1919-2025"), match_method = c("exact", "exact"),
                  value_divisor = c(1, 1), value_grid = c(1, 1),
                  source_grid_verdict = c("fine", "fine"),
                  item_withheld = c(FALSE, FALSE), value_is_null = c(FALSE, FALSE)
                )
                arrow::write_parquet(lb, "{_r_str(lb_path)}")
                arrow::write_parquet(m, "{_r_str(m_path)}")
                """,
                tmpdir,
            )
            self.assertEqual(prep.returncode, 0, prep.stderr + prep.stdout)
            proc = subprocess.run(
                ["Rscript", "--vanilla", BUILD_R, lb_path, m_path, out_dir],
                cwd=tmpdir,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
            check = run_r_script(
                f"""
                h <- arrow::read_parquet("{_r_str(os.path.join(out_dir, 'historical_production_harmonized.parquet'))}")
                stopifnot(nrow(h) == 1L, all(is.finite(h$value)), identical(h$year, 1930L))
                """,
                tmpdir,
            )
            self.assertEqual(check.returncode, 0, check.stderr + check.stdout)

        # 2. NA source on retained row must abort instead of synthesizing "historical_NA"
        setup_na_src = """
        lb <- tibble::tibble(
          source = NA_character_, source_detail = "d1", country = "Austria", iso3c = "AUT",
          item = "Wheat", item_code = "15", year = 1930L, value = 100, unit = "tonnes"
        )
        m <- tibble::tibble(
          source = NA_character_, country = "Austria", source_label_raw = "Austria", iso3c = "AUT",
          year = 1930L, item = "Wheat", value = 100, unit = "tonnes",
          whep_code = "AUT-1919-2025", match_method = "exact",
          value_divisor = 1, value_grid = 1, source_grid_verdict = "fine",
          item_withheld = FALSE, value_is_null = FALSE
        )
        arrow::write_parquet(lb, lb_path)
        arrow::write_parquet(m, m_path)
        """
        proc_src, _ = self._run_build_fixture(setup_na_src, expect_success=False)
        self.assertNotEqual(
            proc_src.returncode,
            0,
            f"build.R accepted NA source!\n{proc_src.stdout}\n{proc_src.stderr}",
        )

    def test_build_env_var_empty_whep_layer_b_falls_back_to_whep_layerb(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            # Mirror minimal repo layout inside tmpdir so default-arg run is 100% isolated
            pdir = os.path.join(tmpdir, "pipelines", "historical-production-harmonized")
            os.makedirs(os.path.join(pdir, "R"))
            os.makedirs(os.path.join(tmpdir, "pipelines", "polity-autoimprove", "state"))
            os.makedirs(os.path.join(tmpdir, "data", "final"))
            nc_dir = os.path.join(tmpdir, "nextcloud")

            shutil.copy2(BUILD_R, os.path.join(pdir, "build.R"))
            shutil.copy2(RCG_R, os.path.join(pdir, "R", "resolve_collapse_groups.R"))
            shutil.copy2(
                os.path.join(REPO, "data", "final", "polities_database.csv"),
                os.path.join(tmpdir, "data", "final", "polities_database.csv"),
            )
            shutil.copy2(
                os.path.join(REPO, "data", "final", "faostat_area_polity_map.csv"),
                os.path.join(tmpdir, "data", "final", "faostat_area_polity_map.csv"),
            )

            lb_custom = os.path.join(tmpdir, "custom_layer_b.parquet")
            m_default = os.path.join(tmpdir, "pipelines", "polity-autoimprove", "state", "matched_rows.parquet")
            prep = run_r_script(
                f"""
                lb <- tibble::tibble(
                  source = "juan", source_detail = "d1", country = "Austria", iso3c = "AUT",
                  item = "Wheat", item_code = "15", year = 1930L, value = 100, unit = "tonnes"
                )
                m <- tibble::tibble(
                  source = "juan", country = "Austria", source_label_raw = "Austria", iso3c = "AUT",
                  year = 1930L, item = "Wheat", value = 100, unit = "tonnes",
                  whep_code = "AUT-1919-2025", match_method = "exact",
                  value_divisor = 1, value_grid = 1, source_grid_verdict = "fine",
                  item_withheld = FALSE, value_is_null = FALSE
                )
                arrow::write_parquet(lb, "{_r_str(lb_custom)}")
                arrow::write_parquet(m, "{_r_str(m_default)}")
                """,
                tmpdir,
            )
            self.assertEqual(prep.returncode, 0, prep.stderr + prep.stdout)

            env = os.environ.copy()
            env["WHEP_LAYER_B"] = ""
            env["WHEP_LAYERB"] = lb_custom
            env["WHEP_NEXTCLOUD_DIR"] = nc_dir
            proc = subprocess.run(
                ["Rscript", "--vanilla", os.path.join(pdir, "build.R")],
                cwd=tmpdir,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
            # Atomic tracked state CSV must exist with header and no leftover .tmp files
            state_dir = os.path.join(pdir, "state")
            res_csv = os.path.join(state_dir, "collapse_resolutions.csv")
            self.assertTrue(os.path.exists(res_csv))
            with open(res_csv, encoding="utf-8") as fh:
                header = fh.readline().strip()
            self.assertTrue(header.startswith("year,polity_code,item_prod_code,"), f"Bad header: {header!r}")
            leftover = [f for f in os.listdir(state_dir) if f.endswith(".tmp")]
            self.assertEqual(leftover, [])

    def test_build_singleton_zero_audit_no_warning_and_zero_rows(self) -> None:
        setup_single = """
        lb <- tibble::tibble(
          source = "juan", source_detail = "d1", country = "Austria", iso3c = "AUT",
          item = "Wheat", item_code = "15", year = 1930L, value = 100, unit = "tonnes"
        )
        m <- tibble::tibble(
          source = "juan", country = "Austria", source_label_raw = "Austria", iso3c = "AUT",
          year = 1930L, item = "Wheat", value = 100, unit = "tonnes",
          whep_code = "AUT-1919-2025", match_method = "exact",
          value_divisor = 1, value_grid = 1, source_grid_verdict = "fine",
          item_withheld = FALSE, value_is_null = FALSE
        )
        arrow::write_parquet(lb, lb_path)
        arrow::write_parquet(m, m_path)
        """
        proc, _ = self._run_build_fixture(setup_single, expect_success=True)
        self.assertNotIn("Unknown or uninitialised column", proc.stderr + proc.stdout)

        # Zero retained rows (all withheld) must also succeed without warnings
        setup_zero = """
        lb <- tibble::tibble(
          source = "juan", source_detail = "d1", country = "Austria", iso3c = "AUT",
          item = "Wheat", item_code = "15", year = 1930L, value = 100, unit = "tonnes"
        )
        m <- tibble::tibble(
          source = "juan", country = "Austria", source_label_raw = "Austria", iso3c = "AUT",
          year = 1930L, item = "Wheat", value = 100, unit = "tonnes",
          whep_code = "AUT-1919-2025", match_method = "exact",
          value_divisor = 1, value_grid = 1, source_grid_verdict = "fine",
          item_withheld = TRUE, value_is_null = FALSE
        )
        arrow::write_parquet(lb, lb_path)
        arrow::write_parquet(m, m_path)
        """
        proc0, _ = self._run_build_fixture(setup_zero, expect_success=True)
        self.assertNotIn("Unknown or uninitialised column", proc0.stderr + proc0.stdout)

    def test_build_happy_path_invariants(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            lb_path = os.path.join(tmpdir, "layer_b.parquet")
            m_path = os.path.join(tmpdir, "matches.parquet")
            out_dir = os.path.join(tmpdir, "out")
            prep = run_r_script(
                f"""
                lb <- tibble::tibble(
                  source = c("fao1952", "juan", "iia"),
                  source_detail = c("d1", "d2", "d3"),
                  country = c("Austria", "Austria", "Afghanistan"),
                  iso3c = c("AUT", "AUT", "AFG"),
                  polity_code = c("aut", "aut", "afg"),
                  item = c("Wheat", "Wheat", "Sheep"),
                  item_code = c("15", "15", "976"),
                  year = c(1930L, 1930L, 1950L),
                  value = c(325, 320, 1200),
                  unit = c("1000 tonnes", "1000 tonnes", "1000 heads")
                )
                m <- tibble::tibble(
                  source = lb$source, country = lb$country, source_label_raw = lb$country,
                  iso3c = lb$iso3c, year = lb$year, item = lb$item, value = lb$value, unit = lb$unit,
                  whep_code = c("AUT-1919-2025", "AUT-1919-2025", "AFG-1919-2025"),
                  match_method = c("exact", "exact", "exact"),
                  value_divisor = c(1, 1, 1), value_grid = c(1, 1, 1),
                  source_grid_verdict = c("coarse_1000", "mixed", "coarse_1000"),
                  item_withheld = c(FALSE, FALSE, FALSE), value_is_null = c(FALSE, FALSE, FALSE)
                )
                arrow::write_parquet(lb, "{_r_str(lb_path)}")
                arrow::write_parquet(m, "{_r_str(m_path)}")
                """,
                tmpdir,
            )
            self.assertEqual(prep.returncode, 0, prep.stderr + prep.stdout)
            proc = subprocess.run(
                ["Rscript", "--vanilla", BUILD_R, lb_path, m_path, out_dir],
                cwd=tmpdir,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
            check = run_r_script(
                f"""
                h <- arrow::read_parquet("{_r_str(os.path.join(out_dir, 'historical_production_harmonized.parquet'))}")
                stopifnot(nrow(h) == 2L)
                w <- h[h$item_prod_code == 15, ]
                s <- h[h$item_prod_code == 976, ]
                stopifnot(identical(w$source, "historical_fao1952"), identical(w$value, 325000))
                stopifnot(identical(s$source, "historical_iia"), identical(s$value, 1200000), identical(s$unit, "heads"))
                """,
                tmpdir,
            )
            self.assertEqual(check.returncode, 0, check.stderr + check.stdout)


if __name__ == "__main__":
    unittest.main()
