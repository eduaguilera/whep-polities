#!/usr/bin/env Rscript
# Fetch Brazil historical state boundaries from the geobr R package.
# geobr wraps IBGE's territorial division snapshots (1872, 1900, 1911, 1920,
# 1933, 1940, 1950, 1960, 1970, 1980, 1991, 2000, 2010, ...).
#
# This script reads needed (state, year) pairs from wiki frontmatter where
# polygon_source == 'geobr-ibge' and writes one GPKG with features keyed
# by (abbrev_state, year).

suppressPackageStartupMessages({
  library(sf)
  library(geobr)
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
out_dir     <- file.path(proj_root, "data/geodata/geobr-ibge")
wiki_dir    <- file.path(proj_root, "wiki/polities")
pages       <- sort(list.files(wiki_dir, pattern = "\\.md$", full.names = TRUE))
pages       <- pages[!grepl("^_", basename(pages))]

dead_status <- c("retired", "superseded")
years_needed <- integer()
for (p in pages) {
  fm <- parse_fm(p)
  if (is.null(fm)) next
  if (!is_yaml_null(fm$status) && tolower(fm$status) %in% dead_status) next
  if (isTRUE(fm$polygon_source == "geobr-ibge")) {
    raw_year <- if (!is_yaml_null(fm$polygon_feature_year)) fm$polygon_feature_year else fm$start_year
    y <- suppressWarnings(as.integer(raw_year))
    if (is.na(y)) {
      stop("Invalid year for geobr-ibge page: ", basename(p), call. = FALSE)
    }
    years_needed <- union(years_needed, y)
  }
}

if (length(years_needed) == 0L) {
  message("No wiki pages cite geobr-ibge. Nothing to fetch.")
  quit(save = "no", status = 0)
}

parts <- list()
for (y in sort(years_needed)) {
  s <- tryCatch(
    geobr::read_state(year = y, showProgress = FALSE),
    error = function(e) {
      stop("Failed to fetch geobr state boundaries for year ", y, ": ", conditionMessage(e), call. = FALSE)
    }
  )
  if (!inherits(s, "sf") || nrow(s) == 0L) {
    stop("geobr::read_state() returned empty or non-sf result for year ", y, call. = FALSE)
  }
  required_cols <- c("abbrev_state", "name_state")
  missing_cols <- setdiff(required_cols, names(s))
  if (length(missing_cols) > 0L) {
    stop("geobr::read_state() missing columns for year ", y, ": ", paste(missing_cols, collapse = ", "), call. = FALSE)
  }
  if (any(is.na(s$abbrev_state)) || any(sf::st_is_empty(s))) {
    stop("geobr::read_state() returned missing abbrev_state or empty geometry for year ", y, call. = FALSE)
  }
  geom_col <- attr(s, "sf_column")
  s$year <- as.integer(y)
  s <- s[, c("abbrev_state", "name_state", "year", geom_col)]
  sf::st_geometry(s) <- "geom"
  parts[[length(parts) + 1L]] <- s
}

out <- do.call(rbind, parts)
out_file <- file.path(out_dir, "states.gpkg")
write_gpkg_atomic(out, out_file)
message("Wrote: ", out_file, " (", nrow(out), " features)")
