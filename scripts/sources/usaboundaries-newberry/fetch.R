#!/usr/bin/env Rscript
# Fetch US historical state boundaries from the USAboundaries R package.
# Data: Newberry Library Atlas of Historical County Boundaries.
#
# We snapshot one polygon per WHEP polity (state, start-year). The script
# reads the list of needed (state, start_year) pairs from the wiki frontmatter
# of pages whose polygon_source == 'usaboundaries-newberry', and writes one
# GPKG keyed by (state_abbr, start_year) matching sources.yaml's id_column /
# temporal config.

suppressPackageStartupMessages({
  library(sf)
  library(USAboundaries)
})

# Resolve the project root whether this file is run with Rscript or source()d.
# Rscript encodes spaces in --file= as ~+~; decode them before resolving paths.
resolve_script_path <- function() {
  a <- commandArgs(trailingOnly = FALSE)
  m <- grep("^--file=", a, value = TRUE)
  if (length(m) > 0L) {
    return(gsub("~\\+~", " ", sub("^--file=", "", m[1L])))
  }
  if (sys.nframe() >= 1L && !is.null(sys.frame(1L)$ofile)) {
    return(sys.frame(1L)$ofile)
  }
  stop("Cannot resolve fetch.R path; run via Rscript or source().", call. = FALSE)
}

is_yaml_null <- function(val) {
  is.null(val) || length(val) == 0L || !nzchar(val) || tolower(val) %in% c("null", "~", "na")
}

# Small frontmatter parser: grab status, polygon_source, and polygon_feature_* fields.
parse_fm <- function(path) {
  lines <- sub("\r$", "", readLines(path, warn = FALSE))
  if (length(lines) < 2L || lines[1L] != "---") return(NULL)
  end <- which(lines[-1L] == "---")[1L]
  if (is.na(end) || end < 2L) return(NULL)
  fm <- list()
  for (l in lines[2L:end]) {
    m <- regmatches(l, regexec("^([a-z0-9_]+): *(.*)$", l))[[1L]]
    if (length(m) == 3L) {
      val <- trimws(m[3L])
      val <- gsub("^(['\"])(.*)\\1$", "\\2", val)
      fm[[m[2L]]] <- val
    }
  }
  fm
}

write_gpkg_atomic <- function(obj, out_file) {
  out_dir <- dirname(out_file)
  dir.create(out_dir, recursive = TRUE, showWarnings = FALSE)
  if (!dir.exists(out_dir)) {
    stop("Failed to create output directory: ", out_dir, call. = FALSE)
  }
  tmp_file <- tempfile(
    pattern = paste0(".", basename(out_file), "."),
    tmpdir = out_dir,
    fileext = ".gpkg"
  )
  on.exit(
    unlink(c(tmp_file, paste0(tmp_file, "-wal"), paste0(tmp_file, "-shm"))),
    add = TRUE
  )
  layer_name <- tools::file_path_sans_ext(basename(out_file))
  sf::st_write(obj, tmp_file, layer = layer_name, quiet = TRUE)
  if (!file.exists(tmp_file) || file.size(tmp_file) <= 0) {
    stop("Temporary GeoPackage write produced no output: ", tmp_file, call. = FALSE)
  }
  if (!file.rename(tmp_file, out_file)) {
    stop("Failed to move temporary GeoPackage into place: ", out_file, call. = FALSE)
  }
  invisible(out_file)
}

script_path <- resolve_script_path()
proj_root   <- normalizePath(file.path(dirname(script_path), "../../.."), mustWork = TRUE)
out_dir     <- file.path(proj_root, "data/geodata/usaboundaries-newberry")
wiki_dir    <- file.path(proj_root, "wiki/polities")
pages       <- sort(list.files(wiki_dir, pattern = "\\.md$", full.names = TRUE))
pages       <- pages[!grepl("^_", basename(pages))]

dead_status <- c("retired", "superseded")
needed <- list()
seen_keys <- character()
for (p in pages) {
  fm <- parse_fm(p)
  if (is.null(fm)) next
  if (!is_yaml_null(fm$status) && tolower(fm$status) %in% dead_status) next
  if (isTRUE(fm$polygon_source == "usaboundaries-newberry")) {
    state <- fm$polygon_feature_id
    raw_year <- if (!is_yaml_null(fm$polygon_feature_year)) fm$polygon_feature_year else fm$start_year
    yr <- suppressWarnings(as.integer(raw_year))
    if (is_yaml_null(state) || is.na(yr)) {
      stop("Invalid state or year for usaboundaries-newberry page: ", basename(p), call. = FALSE)
    }
    key <- paste0(toupper(state), "@", yr)
    if (!(key %in% seen_keys)) {
      seen_keys <- c(seen_keys, key)
      needed[[length(needed) + 1L]] <- list(state = state, year = yr)
    }
  }
}

if (length(needed) == 0L) {
  message("No wiki pages cite usaboundaries-newberry. Nothing to fetch.")
  quit(save = "no", status = 0)
}

# For each unique (state, year) snapshot, fetch the state boundary on Jan 1 of that year.
date_cache <- new.env(parent = emptyenv())
features <- list()
for (n in needed) {
  d <- sprintf("%04d-01-01", n$year)
  if (!exists(d, envir = date_cache, inherits = FALSE)) {
    sf0 <- tryCatch(
      USAboundaries::us_states(map_date = d, resolution = "low"),
      error = function(e) {
        stop("Failed to fetch USAboundaries snapshot for ", d, ": ", conditionMessage(e), call. = FALSE)
      }
    )
    if (!inherits(sf0, "sf") || !("state_abbr" %in% names(sf0))) {
      stop("USAboundaries::us_states() returned invalid output for ", d, call. = FALSE)
    }
    assign(d, sf0, envir = date_cache)
  }
  sf0 <- get(d, envir = date_cache, inherits = FALSE)
  keep_idx <- !is.na(sf0$state_abbr) & toupper(sf0$state_abbr) == toupper(n$state)
  hit <- sf0[keep_idx, ]
  if (nrow(hit) == 0L) {
    stop("No USAboundaries match for state '", n$state, "' on ", d, call. = FALSE)
  }
  if (any(sf::st_is_empty(hit))) {
    stop("USAboundaries returned empty geometry for state '", n$state, "' on ", d, call. = FALSE)
  }
  geom_col <- attr(hit, "sf_column")
  hit$start_year <- as.integer(n$year)
  hit$end_year   <- as.integer(n$year)
  hit <- hit[, c("state_abbr", "start_year", "end_year", geom_col)]
  sf::st_geometry(hit) <- "geometry"
  features[[length(features) + 1L]] <- hit
}

out <- do.call(rbind, features)
out_file <- file.path(out_dir, "states.gpkg")
write_gpkg_atomic(out, out_file)
message("Wrote: ", out_file, " (", nrow(out), " features)")
