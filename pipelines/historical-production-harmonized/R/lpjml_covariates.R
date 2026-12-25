lpjml_grid_cell_area_ha <- function(lat, lon_res, lat_res) {
  if (
    length(lon_res) != 1L || !is.finite(lon_res) || lon_res <= 0 ||
      length(lat_res) != 1L || !is.finite(lat_res) || lat_res <= 0
  ) {
    stop("`lon_res` and `lat_res` must be single positive finite numbers.")
  }
  radius_m <- 6371008.8
  dlon <- lon_res * pi / 180
  lat1 <- pmax(-90, lat - lat_res / 2) * pi / 180
  lat2 <- pmin(90, lat + lat_res / 2) * pi / 180
  abs(radius_m^2 * dlon * (sin(lat2) - sin(lat1))) / 10000
}

lpjml_nearest_grid_index <- function(x, min_value, max_value, resolution) {
  if (
    length(resolution) != 1L || !is.finite(resolution) || resolution <= 0
  ) {
    stop("`resolution` must be a single positive finite number.")
  }
  outside <- !is.finite(x) |
    x < (min_value - resolution / 2) |
    x > (max_value + resolution / 2)
  index <- rep(NA_integer_, length(x))
  in_bounds <- !outside
  if (any(in_bounds)) {
    clamped <- pmin(max_value, pmax(min_value, x[in_bounds]))
    index[in_bounds] <- as.integer(round((clamped - min_value) / resolution))
  }
  index
}

make_lpjml_surface_covariate <- function(surface, value_col, label = value_col) {
  stopifnot(all(c("lon", "lat", "year", value_col) %in% names(surface)))

  surface <- as.data.frame(surface)
  keep <- is.finite(surface$lon) &
    is.finite(surface$lat) &
    is.finite(surface$year) &
    is.finite(surface[[value_col]]) &
    surface[[value_col]] > 0
  surface <- surface[keep, , drop = FALSE]
  if (nrow(surface) == 0L) {
    stop("No positive rows available for LPJmL covariate: ", label)
  }
  surface$year <- as.integer(surface$year)

  lon_vals <- sort(unique(surface$lon))
  lat_vals <- sort(unique(surface$lat))
  if (length(lon_vals) < 2L || length(lat_vals) < 2L) {
    stop(
      "LPJmL covariate surface must contain at least two longitude and ",
      "latitude values to infer grid resolution."
    )
  }
  lon_res <- min(diff(lon_vals))
  lat_res <- min(diff(lat_vals))
  lon_min <- min(lon_vals)
  lat_min <- min(lat_vals)
  lon_max <- max(lon_vals)
  lat_max <- max(lat_vals)
  available_years <- sort(unique(surface$year))

  surface$lon_i <- lpjml_nearest_grid_index(
    surface$lon, lon_min, lon_max, lon_res
  )
  surface$lat_i <- lpjml_nearest_grid_index(
    surface$lat, lat_min, lat_max, lat_res
  )
  surface$density <- pmax(
    surface[[value_col]] /
      lpjml_grid_cell_area_ha(surface$lat, lon_res, lat_res),
    0
  )

  dt <- data.table::as.data.table(surface[, c(
    "year", "lon_i", "lat_i", "density"
  )])
  dt <- dt[, .(density = sum(density, na.rm = TRUE)), by = .(year, lon_i, lat_i)]
  data.table::setkey(dt, year, lon_i, lat_i)

  fn <- function(centroids_sf, year) {
    if (length(year) != 1L || !is.finite(year)) {
      stop("`year` must be a single finite numeric value.")
    }
    n_pts <- length(sf::st_geometry(centroids_sf))
    if (n_pts == 0L) {
      return(numeric(0))
    }
    coords <- sf::st_coordinates(sf::st_transform(centroids_sf, 4326))
    if (nrow(coords) != n_pts) {
      stop(
        "Expected one coordinate pair per centroid; got ",
        nrow(coords), " for ", n_pts, " geometries."
      )
    }
    nearest_year <- available_years[which.min(abs(available_years - year))]
    query <- data.table::data.table(
      year = as.integer(nearest_year),
      lon_i = lpjml_nearest_grid_index(coords[, "X"], lon_min, lon_max, lon_res),
      lat_i = lpjml_nearest_grid_index(coords[, "Y"], lat_min, lat_max, lat_res)
    )
    values <- dt[query, on = .(year, lon_i, lat_i)]$density
    values[is.na(values)] <- 0
    values
  }
  attr(fn, "label") <- label
  fn
}

make_lpjml_total_cropland_covariate <- function(input_dir, years) {
  years <- suppressWarnings(as.integer(years))
  if (length(years) == 0L || anyNA(years)) {
    stop("`years` must be a non-empty vector of non-NA integer years.")
  }
  cropland <- arrow::open_dataset(
    file.path(input_dir, "gridded_cropland.parquet")
  ) |>
    dplyr::filter(year %in% !!years) |>
    dplyr::select("lon", "lat", "year", "cropland_ha") |>
    dplyr::collect()

  make_lpjml_surface_covariate(
    cropland,
    value_col = "cropland_ha",
    label = "lpjml_total_cropland"
  )
}

make_lpjml_crop_pattern_covariate <- function(
  input_dir,
  years,
  item_prod_code,
  cft_mapping = whep::cft_mapping
) {
  years <- suppressWarnings(as.integer(years))
  if (length(years) == 0L || anyNA(years)) {
    stop("`years` must be a non-empty vector of non-NA integer years.")
  }
  item_prod_code <- suppressWarnings(as.integer(item_prod_code))
  if (length(item_prod_code) != 1L || is.na(item_prod_code)) {
    stop("`item_prod_code` must be a single non-NA integer value.")
  }

  keep_map <- !is.na(cft_mapping$item_prod_code) &
    cft_mapping$item_prod_code == item_prod_code
  item_map <- cft_mapping[keep_map, , drop = FALSE]
  if (nrow(item_map) != 1L) {
    stop(
      "Expected exactly one cft_mapping row for item_prod_code ",
      item_prod_code,
      "; found ",
      nrow(item_map),
      "."
    )
  }
  luh2_type <- item_map$luh2_type[[1]]
  if (is.na(luh2_type) || !nzchar(luh2_type)) {
    stop("cft_mapping has no `luh2_type` for item_prod_code ", item_prod_code, ".")
  }

  type_cropland <- arrow::open_dataset(
    file.path(input_dir, "type_cropland.parquet")
  ) |>
    dplyr::filter(year %in% !!years, luh2_type == !!luh2_type) |>
    dplyr::select("lon", "lat", "year", "type_ha") |>
    dplyr::collect()

  crop_pattern <- arrow::open_dataset(
    file.path(input_dir, "crop_patterns.parquet")
  ) |>
    dplyr::filter(item_prod_code == !!item_prod_code) |>
    dplyr::select("lon", "lat", "harvest_fraction") |>
    dplyr::collect()

  if (nrow(crop_pattern) == 0L) {
    stop("No crop pattern rows found for item_prod_code ", item_prod_code, ".")
  }

  dt <- data.table::as.data.table(type_cropland)
  dt <- dt[is.finite(lon) & is.finite(lat) & is.finite(year)]
  pattern <- data.table::as.data.table(crop_pattern)
  pattern <- pattern[is.finite(lon) & is.finite(lat)]
  if (nrow(pattern) == 0L) {
    stop("No finite crop pattern coordinates found for item_prod_code ", item_prod_code, ".")
  }
  if (anyDuplicated(pattern, by = c("lon", "lat")) > 0L) {
    stop("Duplicate (lon, lat) rows found in crop_patterns for item_prod_code ", item_prod_code, ".")
  }

  dt[pattern, harvest_fraction := i.harvest_fraction, on = .(lon, lat)]
  dt[!is.finite(harvest_fraction) | harvest_fraction < 0, harvest_fraction := 0]
  dt[!is.finite(type_ha) | type_ha < 0, type_ha := 0]
  dt[, crop_pattern_ha := type_ha * harvest_fraction]

  item_name <- if (
    "item_prod_name" %in% names(item_map) &&
      !is.na(item_map$item_prod_name[[1]]) &&
      nzchar(item_map$item_prod_name[[1]])
  ) {
    item_map$item_prod_name[[1]]
  } else {
    as.character(item_prod_code)
  }

  make_lpjml_surface_covariate(
    dt[, .(lon, lat, year, crop_pattern_ha)],
    value_col = "crop_pattern_ha",
    label = paste0(
      "lpjml_",
      item_name,
      "_",
      luh2_type,
      "_crop_pattern"
    )
  )
}
