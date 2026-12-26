#!/usr/bin/env Rscript
# Fetch Spanish province boundaries from the mapSpain R package.
# Source: Instituto Geográfico Nacional (IGN). Provinces have been stable
# since 1833.

suppressPackageStartupMessages({
  library(sf)
  library(mapSpain)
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
out_dir     <- file.path(proj_root, "data/geodata/mapspain-ign")

# moveCAN = FALSE: mapSpain by default shifts the Canary Islands next to the Peninsula as a
# map inset (lon -13..-8.5, lat 34.7..36.3), which placed Las Palmas and Santa Cruz de Tenerife
# in the ocean off Morocco instead of at their true position (lon -18.2..-13.3, lat 27.6..29.5).
provinces <- mapSpain::esp_get_prov(resolution = 3, moveCAN = FALSE)
if (!inherits(provinces, "sf") || nrow(provinces) == 0L) {
  stop("mapSpain::esp_get_prov() returned an empty or non-sf result.", call. = FALSE)
}
# mapSpain uses `cpro` as the 2-digit province code (id_column in scripts/sources.yaml).
if (!("cpro" %in% names(provinces))) {
  stop("mapSpain::esp_get_prov() output is missing required column 'cpro'.", call. = FALSE)
}
if (any(is.na(provinces$cpro)) || any(sf::st_is_empty(provinces))) {
  stop("mapSpain::esp_get_prov() returned missing cpro or empty geometry.", call. = FALSE)
}
geom_col <- attr(provinces, "sf_column")
optional <- intersect(c("ine.prov.name", "iso2.prov.code"), names(provinces))
provinces <- provinces[, unique(c("cpro", optional, geom_col))]

out_file <- file.path(out_dir, "provinces.gpkg")
write_gpkg_atomic(provinces, out_file)
message("Wrote: ", out_file, " (", nrow(provinces), " provinces)")
