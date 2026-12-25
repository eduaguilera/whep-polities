# One published row per consumer key, never a blend (whep-polities issues 451 and 367).
#
# WHY. `.prepare_historical_production()` in the WHEP R package reduces every
# (year, area, item, unit) key with `mean(value)`, and this build used to do the same over a
# finer key before handing the table over. A mean over rows that are not the same measurement of
# the same territory is a number from nowhere: fao1952 prints Yugoslavia's 1949 dry beans as two
# rows, 38,000 ha and 783,000 ha, whose SUM is the 821,000 ha juan reports, and the old build
# published their mean against juan's total -- 547,333 ha after the consumer's second mean. Where a
# total sits beside its own parts (Italy grapes 1950: 6,544 = 4,014 + 2,530 thousand t) a mean
# returns a third of the truth and a sum returns double. So the build now resolves every key to
# ONE candidate row it can name, and records how.
#
# THE RULES, applied per key, in order. A key is (year, polity_code, area_code, item_prod_code,
# item_cbs_code, live_anim_code, unit) -- the consumer's key plus the polity, which the consumer
# keeps apart through `area` (one area_code carries two polities in 1949).
#
#   1. Within ONE source, reduce its rows to one value:
#        single               one row.
#        identical            all rows carry the same number (one series under two spellings,
#                             e.g. iia `ethiopia` / `ethiopia pdr`): keep one.
#        total_beside_parts   three or more rows whose largest equals the sum of the rest to within
#                             TBP_TOLERANCE (issue 367's fingerprint): keep the total.
#        ambiguous            anything else -- siblings with no total, or two series sharing an item
#                             code. Nothing in the panel says whether to add them or pick one, so
#                             this source contributes NOTHING to the key rather than a guess.
#   2. Across the sources that survive step 1:
#        identical               every candidate row carries the same number.
#        one_source              one source survives.
#        source_precedence       several survive and agree to within CONTRADICTION_RATIO: publish
#                                the first in PRECEDENCE. Cross-source agreement has a median of
#                                1.0011 (state/cross_source_agreement.csv), so which one is
#                                published moves the value by revision noise, not by territory.
#        withheld_contradiction  several survive and the largest exceeds CONTRADICTION_RATIO times
#                                the smallest. They cannot both be this key's measurement, and the
#                                panel does not say which is: iia's `wheat` on F51-1918-1938 in
#                                1930 reads 311.9 t against juan's 1,377,280 t. Precedence would
#                                publish the 311.9; the mean published 688,796, right for neither.
#        withheld_ambiguous      no source survives step 1.
#   A withheld key is NOT published. Every one must be listed in state/withheld_keys_baseline.csv
#   with a reason, or scripts/validate_published_collapse.py fails: a NEW withheld key is a new
#   defect to document (data_errors.csv) or resolve upstream, never a silent loss.
#
# PRECEDENCE is WHEP's own `.prod_source_rank()`: every `historical_*` source ranks 3 and ties
# break alphabetically, so the consumer already LABELS each averaged key with the first of these.
# Publishing that source's value makes the label true instead of introducing a new ranking here.
# It is a convention, not a judgement of source quality; reorder it in one place if a historian
# ranks the sources, and `scripts/validate_published_collapse.py` re-derives every key from it.
PRECEDENCE <- c("fao1952", "iia", "juan", "mitchell", "sa_colonial")
TBP_TOLERANCE <- 0.02
CONTRADICTION_RATIO <- 2
IDENTICAL_TOLERANCE <- 1e-9

COLLAPSE_KEY <- c(
  "year",
  "polity_code",
  "area_code",
  "item_prod_code",
  "item_cbs_code",
  "live_anim_code",
  "unit"
)

# Coarse-to-fine order of `source_grid_verdict`, so a group of rows keeps the WORST (coarsest) one.
grid_verdict_rank <- c("fine", "mixed", "coarse_100", "coarse_1000")

coarsest_grid <- function(x) {
  x <- x[is.finite(x)]
  if (length(x) == 0L) NA_real_ else max(x)
}

coarsest_verdict <- function(x) {
  r <- match(x, grid_verdict_rank)
  if (all(is.na(r))) NA_character_ else grid_verdict_rank[max(r, na.rm = TRUE)]
}

.same_values <- function(v) {
  if (length(v) == 0L || any(!is.finite(v))) {
    return(FALSE)
  }
  (max(v) - min(v)) <= IDENTICAL_TOLERANCE * max(1, max(abs(v)))
}

# The rule one source's rows fall under, and which of its rows carries the value.
.reduce_one_source <- function(v) {
  if (length(v) == 0L || any(!is.finite(v))) {
    return(list(rule = "ambiguous", pick = NA_integer_))
  }
  if (length(v) == 1L) {
    return(list(rule = "single", pick = 1L))
  }
  if (.same_values(v)) {
    return(list(rule = "identical", pick = 1L))
  }
  top <- which.max(v)
  if (length(v) >= 3L &&
    abs(v[[top]] - sum(v[-top])) <= TBP_TOLERANCE * abs(v[[top]])) {
    return(list(rule = "total_beside_parts", pick = top))
  }
  list(rule = "ambiguous", pick = NA_integer_)
}

# Survivors that cannot be one measurement: a ratio beyond CONTRADICTION_RATIO, or a zero beside
# a non-zero (a ratio of infinity). Two zeros are identical and never reach here.
.contradicts <- function(v) {
  if (length(v) < 2L) {
    return(FALSE)
  }
  if (any(!is.finite(v))) {
    return(TRUE)
  }
  lo <- min(v)
  hi <- max(v)
  if (lo < 0) {
    if (hi >= 0) {
      return(TRUE)
    }
    return(abs(lo) / abs(hi) > CONTRADICTION_RATIO)
  }
  if (lo == 0) {
    return(hi > 0)
  }
  hi / lo > CONTRADICTION_RATIO
}

.source_rank <- function(source) {
  r <- match(source, PRECEDENCE)
  r[is.na(r)] <- length(PRECEDENCE) + 1L
  as.integer(r)
}

# Render a number so the tracked table diffs cleanly and Python re-reads it exactly.
.fmt_value <- function(x) {
  sprintf("%.15g", x)
}

.empty_resolutions_tbl <- function() {
  tibble::tibble(
    year = integer(),
    polity_code = character(),
    item_prod_code = character(),
    item_prod_name = character(),
    unit = character(),
    n_candidates = integer(),
    candidates = character(),
    labels = character(),
    raw_items = character(),
    source_rules = character(),
    resolution = character(),
    published_source = character(),
    published_value = character()
  )
}

# `rows` carries COLLAPSE_KEY, `raw_source`, `value` and whatever provenance columns the build
# keeps. Returns list(published = one row per key, resolutions = the tracked audit table).
resolve_collapse_groups <- function(rows) {
  required_cols <- c(COLLAPSE_KEY, "raw_source", "value")
  missing_cols <- setdiff(required_cols, names(rows))
  if (length(missing_cols) > 0L) {
    stop(
      "resolve_collapse_groups() is missing required columns: ",
      paste(missing_cols, collapse = ", ")
    )
  }
  if (any(is.na(rows$raw_source) | !nzchar(as.character(rows$raw_source)))) {
    stop("resolve_collapse_groups() received missing or empty `raw_source`")
  }
  if (any(!is.finite(rows$value))) {
    stop("resolve_collapse_groups() received non-finite or NA `value`")
  }

  rows <- rows |>
    dplyr::mutate(
      .rcg_row = dplyr::row_number(),
      .rcg_rank = .source_rank(.data$raw_source)
    ) |>
    dplyr::arrange(.data$.rcg_rank, .data$raw_source, .data$.rcg_row)

  rows <- rows |>
    dplyr::mutate(.rcg_key = dplyr::cur_group_id(), .by = dplyr::all_of(COLLAPSE_KEY))
  n_by_key <- tabulate(rows$.rcg_key)
  single <- rows[n_by_key[rows$.rcg_key] == 1L, , drop = FALSE]
  multi <- rows[n_by_key[rows$.rcg_key] > 1L, , drop = FALSE]

  picked <- integer(0)
  # PRECISION (issue 446): a published row carries the grid of the row it was chosen from; where
  # several rows carrying the SAME number were merged (identical), the COARSEST of their grids,
  # because the number is no more precise than its least precise printing.
  has_grid <- all(c("value_grid", "source_grid_verdict") %in% names(rows))
  grid_override <- list()
  audit <- vector("list", 0L)
  for (part in split(seq_len(nrow(multi)), multi$.rcg_key)) {
    g <- multi[part, , drop = FALSE]
    by_src <- split(seq_len(nrow(g)), factor(g$raw_source, levels = unique(g$raw_source)))
    rules <- character(0)
    survivors <- integer(0)
    for (s in names(by_src)) {
      idx <- by_src[[s]]
      red <- .reduce_one_source(g$value[idx])
      rules[[s]] <- red$rule
      if (!is.na(red$pick)) {
        survivors[[s]] <- part[idx[[red$pick]]]
      }
    }
    all_same <- .same_values(g$value)
    sv <- multi$value[survivors]
    resolution <- if (length(survivors) == 0L) {
      "withheld_ambiguous"
    } else if (all_same) {
      "identical"
    } else if (length(survivors) == 1L) {
      "one_source"
    } else if (.contradicts(sv)) {
      "withheld_contradiction"
    } else {
      "source_precedence"
    }
    # `by_src` is in PRECEDENCE order already, so the first survivor is the winner.
    chosen <- if (length(survivors) && !startsWith(resolution, "withheld")) {
      survivors[[1L]]
    } else {
      NA_integer_
    }
    if (!is.na(chosen)) {
      picked <- c(picked, chosen)
      if (has_grid && all_same) {
        grid_override[[as.character(chosen)]] <- list(
          grid = coarsest_grid(g$value_grid),
          verdict = coarsest_verdict(g$source_grid_verdict)
        )
      }
    }
    one_source_dups <- any(lengths(by_src) > 1L)
    if (all_same && !one_source_dups) {
      # Two publishers agreeing to the digit: corroboration, not a collapse. Published as one row
      # and not listed, or the table would be 2,500 rows of agreement burying the decisions.
      next
    }
    item_prod_name <- if ("item_prod" %in% names(g)) {
      as.character(g$item_prod[[1L]])
    } else {
      NA_character_
    }
    raw_countries <- if ("raw_country" %in% names(g)) g$raw_country else character(0)
    raw_items_vec <- if ("raw_item" %in% names(g)) g$raw_item else character(0)
    audit[[length(audit) + 1L]] <- tibble::tibble(
      year = g$year[[1L]],
      polity_code = g$polity_code[[1L]],
      item_prod_code = .fmt_value(g$item_prod_code[[1L]]),
      item_prod_name = item_prod_name,
      unit = g$unit[[1L]],
      n_candidates = nrow(g),
      candidates = paste(
        vapply(
          names(by_src),
          \(s) paste0(s, "=", paste(.fmt_value(sort(g$value[by_src[[s]]])), collapse = ";")),
          character(1)
        ),
        collapse = "|"
      ),
      labels = paste(sort(unique(raw_countries)), collapse = " | "),
      raw_items = paste(sort(unique(raw_items_vec)), collapse = " | "),
      source_rules = paste0(names(rules), "=", rules, collapse = "|"),
      resolution = resolution,
      published_source = if (is.na(chosen)) "" else multi$raw_source[[chosen]],
      published_value = if (is.na(chosen)) "" else .fmt_value(multi$value[[chosen]])
    )
  }

  if (has_grid && length(grid_override)) {
    for (k in names(grid_override)) {
      multi$value_grid[[as.integer(k)]] <- grid_override[[k]]$grid
      multi$source_grid_verdict[[as.integer(k)]] <- grid_override[[k]]$verdict
    }
  }
  published <- dplyr::bind_rows(single, multi[picked, , drop = FALSE]) |>
    dplyr::arrange(.data$.rcg_row) |>
    dplyr::select(-dplyr::all_of(c(".rcg_row", ".rcg_rank", ".rcg_key")))
  resolutions <- if (length(audit) > 0L) {
    dplyr::bind_rows(audit) |>
      dplyr::arrange(.data$polity_code, .data$item_prod_code, .data$unit, .data$year)
  } else {
    .empty_resolutions_tbl()
  }
  list(published = published, resolutions = resolutions)
}
