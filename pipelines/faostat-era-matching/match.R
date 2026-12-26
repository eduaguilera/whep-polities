# faostat-era-matching/match.R
#
# Deterministic matcher: FAOSTAT-era (1961+) reporting areas -> WHEP polities.
#
# Scans the WHEP package's cached FAOSTAT pins for every reporting area that
# actually carries data (area_code, area name, observed year span, row count),
# matches each area to the WHEP polity period(s) covering its span, and emits
# year-ranged routing aliases. High-confidence rows are appended (idempotent)
# to pipelines/polity-autoimprove/state/applied_aliases.csv with
# source = "faostat", so the alias table knows about the FAOSTAT era without
# ever affecting other sources (rules are source- and year-scoped).
#
# Run from the repo root:
#   Rscript --vanilla pipelines/faostat-era-matching/match.R [--no-apply] [--accept-diff]
#
# --accept-diff (or env WHEP_FAOSTAT_ACCEPT_DIFF=1): accept a merge that
# drops or retargets EXISTING faostat rows in applied_aliases.csv (only
# legitimate after an intentional match.R route change; the guard otherwise
# aborts so hand-edits are never silently wiped).
#
# Env:
#   WHEP_REPO  path to a WHEP checkout (pins cache + area registry).
#              Default ~/WHEP.

# Rscript --vanilla starts in the C locale; area names are UTF-8 (Türkiye,
# Côte d'Ivoire), so string handling needs a UTF-8 locale.
invisible(suppressWarnings(Sys.setlocale("LC_CTYPE", "C.UTF-8")))

suppressMessages({
  library(dplyr)
  library(readr)
  library(purrr)
  library(tidyr)
})

args <- commandArgs(trailingOnly = TRUE)
apply_aliases <- !("--no-apply" %in% args)

whep_repo <- path.expand(Sys.getenv("WHEP_REPO", unset = "~/WHEP"))
# Refuses to write a crosswalk naming a polity code data cannot be routed to (issue 17).
source(file.path("pipelines", "lib", "orphan_guard.R"))
pipe_dir <- file.path("pipelines", "faostat-era-matching")
state_dir <- file.path(pipe_dir, "state")
dir.create(state_dir, showWarnings = FALSE, recursive = TRUE)
applied_path <- file.path(
  "pipelines", "polity-autoimprove", "state", "applied_aliases.csv"
)

faostat_era_start <- 1961L

# A polity period is [start_year, end_year): `end_year` is EXCLUSIVE, while the
# alias `year_end` this script EMITS is INCLUSIVE, so a consistent pair has
# end_year == year_end + 1. Named rather than written as a bare `- 1L` because
# the two readings of one field, each plausible and neither erroring, is issue
# #131; scripts/validate_year_semantics.py fails if this file, matchlib.py or
# pipelines/pre1961-matching/match.R stops declaring and using it.
END_YEAR_EXCLUSIVE <- TRUE

# INCLUSIVE last year covered by a period whose exclusive bound is `end_year`.
last_covered_year <- function(end_year) {
  end_year - as.integer(END_YEAR_EXCLUSIVE)
}

# The OTHER half of the same conversion, and the one this script actually needs:
# the alias `year_end` it emits is INCLUSIVE, so it equals the last covered year.
# Named for the same reason END_YEAR_EXCLUSIVE is — the alias reading was left as
# an unnamed assumption when the polity reading was fixed, which is precisely the
# shape of issue #131 one field over. matchlib.py declares the same constant and
# scripts/validate_year_semantics.py fails if either file stops doing so.
ALIAS_YEAR_END_INCLUSIVE <- TRUE

# The alias `year_end` that means the same last covered year as `end_year`.
alias_year_end <- function(end_year) {
  last_covered_year(end_year) + (1L - as.integer(ALIAS_YEAR_END_INCLUSIVE))
}

# Pins scanned for the observed reporting-area inventory. Column names vary
# slightly across dumps; resolved per file below.
pins <- c(
  "faostat-production",
  "faostat-fbs-new",
  "faostat-fbs-old",
  "faostat-cbs-old-crops",
  "faostat-cbs-old-animal",
  "faostat-cbs-new",
  "faostat-trade-totals"
)

# -- 1. Observed inventory from WHEP pins --------------------------------------

message("Loading WHEP from ", whep_repo)
suppressMessages(devtools::load_all(whep_repo, quiet = TRUE))

col_candidates <- list(
  area_code = c("Area Code", "AreaCode", "area_code"),
  area_name = c("Area", "AreaName", "area"),
  year = c("Year", "year")
)

`%||%` <- function(a, b) if (is.null(a)) b else a

scan_pin <- function(alias) {
  message("Scanning pin ", alias)
  paths <- tryCatch(
    getFromNamespace(".download_pin_paths", "whep")(alias),
    error = function(e) {
      message("  skipped (", conditionMessage(e), ")")
      NULL
    }
  )
  parquet <- grep("\\.parquet$", paths %||% character(), value = TRUE)
  if (length(parquet) == 0L) {
    return(NULL)
  }
  ds <- arrow::open_dataset(parquet, format = "parquet")
  resolved <- map_chr(col_candidates, function(cands) {
    hit <- intersect(cands, names(ds))
    if (length(hit) == 0L) NA_character_ else hit[[1L]]
  })
  if (anyNA(resolved)) {
    message("  skipped (columns not found)")
    return(NULL)
  }
  ds |>
    select(all_of(unname(resolved))) |>
    rename(
      area_code = all_of(resolved[["area_code"]]),
      area_name = all_of(resolved[["area_name"]]),
      year = all_of(resolved[["year"]])
    ) |>
    collect() |>
    mutate(
      area_code = suppressWarnings(as.integer(area_code)),
      year = suppressWarnings(as.integer(year)),
      pin = alias
    ) |>
    filter(!is.na(area_code), !is.na(year))
}

# Some pin dumps carry latin1-encoded names (e.g. C\xf4te d'Ivoire); force
# valid UTF-8 so names round-trip through the alias CSV.
.fix_utf8 <- function(x) {
  bad <- !validUTF8(x)
  x[bad] <- iconv(x[bad], "latin1", "UTF-8")
  x
}

observed <- pins |>
  map(scan_pin) |>
  compact() |>
  bind_rows()

if (nrow(observed) == 0L) {
  stop("No FAOSTAT pins could be scanned (0 rows observed).", call. = FALSE)
}

observed <- observed |>
  mutate(area_name = .fix_utf8(area_name))

inventory <- observed |>
  summarise(
    year_first = min(year),
    year_last = max(year),
    n_rows = n(),
    pins = paste(sort(unique(pin)), collapse = ";"),
    .by = c(area_code, area_name)
  ) |>
  # One name per code: keep the non-NA name carrying the most rows (tie-break alphabetically).
  arrange(area_code, is.na(area_name), desc(n_rows), area_name) |>
  mutate(
    n_rows = sum(n_rows),
    year_first = min(year_first),
    year_last = max(year_last),
    pins = paste(sort(unique(unlist(strsplit(pins, ";")))), collapse = ";"),
    .by = area_code
  ) |>
  distinct(area_code, .keep_all = TRUE)

message("Observed reporting areas: ", nrow(inventory))

# -- 2. ISO3 attribution (FAOSTAT registry metadata via WHEP crosswalk) --------

crosswalk_env <- new.env()
load(
  file.path(whep_repo, "data", "polity_area_crosswalk.rda"),
  envir = crosswalk_env
)
area_iso3 <- crosswalk_env$polity_area_crosswalk |>
  as_tibble() |>
  filter(!is.na(area_code)) |>
  distinct(area_code, iso3 = area_iso3c)

inventory <- inventory |> left_join(area_iso3, by = "area_code")

# FAOSTAT statistical aggregates are intentionally unrouted: their rows sum
# other reporting areas, so routing them to a polity would double-count.
# Codes >= 5000 are FAOSTAT group codes (World, continents, income groups);
# 351 "China" is the mainland+HKG+MAC+TWN aggregate reported alongside its
# components (see pipelines/pre1961-matching and the WHEP crosswalk).
aggregate_codes <- c(351L)
aggregates <- inventory |>
  filter(
    area_code >= 5000L |
      area_code %in% aggregate_codes |
      # Trade-reporter groups (EU-N, China incl. components).
      grepl("excluding intra-trade", area_name, fixed = TRUE)
  )
inventory <- inventory |>
  anti_join(aggregates, by = "area_code") |>
  mutate(has_data = TRUE)

# Registry completeness: WHEP's PROCESSED production imputes rows for
# reporting areas that carry no data in the RAW pins (micro-states like
# Andorra, dependent territories). The alias table must map those too, or a
# straight swap in WHEP's crosswalk would drop their polity. Add every
# crosswalk area we did NOT observe and that isn't an aggregate, excluding
# the 900+ WHEP-internal codes (999 RoW, 901-906 "X Other") which are
# FABIO-collapse TARGETS, not raw FAOSTAT reporting areas.
registry <- crosswalk_env$polity_area_crosswalk |>
  as_tibble() |>
  filter(!is.na(area_code), area_code < 900L) |>
  distinct(area_code, area_name, iso3 = area_iso3c)
nodata <- registry |>
  anti_join(inventory, by = "area_code") |>
  anti_join(aggregates, by = "area_code") |>
  mutate(
    year_first = NA_integer_,
    year_last = NA_integer_,
    n_rows = 0L,
    pins = "(no data in scanned pins)",
    has_data = FALSE
  )
inventory <- bind_rows(inventory, nodata)
message("  + ", nrow(nodata), " no-data registry areas for completeness")

# -- 3. Polity families --------------------------------------------------------

polities <- suppressWarnings(read_csv(
  file.path("data", "final", "polities_database.csv"),
  show_col_types = FALSE
)) |>
  mutate(
    start_year = suppressWarnings(as.integer(start_year)),
    end_year = suppressWarnings(as.integer(end_year))
  )

malformed_polities <- polities |>
  filter(is.na(start_year) | is.na(end_year))
if (nrow(malformed_polities) > 0L) {
  warning(
    "Skipping polity rows with unparseable years (malformed CSV?): ",
    paste(malformed_polities$polity_code, collapse = ", ")
  )
  polities <- polities |> filter(!is.na(start_year), !is.na(end_year))
}

# Retired/superseded rows are kept in the DB for provenance but must never
# receive data (e.g. DJI-1886-2025 is retired in favour of the FRS chain).
polities <- polities |>
  filter(!tolower(trimws(coalesce(as.character(wiki_status), ""))) %in% c("retired", "superseded"))

# EXTEND routes: the manual prefix is added ON TOP of the ISO3 family, so
# post-independence periods still match via iso3. Pre-independence colonial
# chains (Portuguese Angola ANG, Bechuanaland BEC, French Somaliland FRS) and
# French overseas départements (GUF/REU, whose polity rows carry iso3_code=NA
# so an iso3 match alone misses them) sit here.
manual_prefix <- c(
  "7" = "ANG", # Angola (Portuguese, to 1975) + modern AGO via iso3
  "20" = "BEC", # Botswana (Bechuanaland Protectorate) + modern BWA via iso3
  "69" = "GUF", # French Guiana (iso3 NA on GUF polity rows)
  "72" = "FRS", # Djibouti (French Somaliland chain) + modern DJI via iso3
  "182" = "REU" # Réunion (iso3 NA on REU polity rows)
)

# REPLACE routes: a FORMER-entity reporting code whose successor(s) report
# under their OWN code. Its data ALWAYS represents the former polity's
# territory, so the ISO3 family is REPLACED (not extended) — otherwise a
# successor whose iso3 the former code happens to carry leaks into the
# candidate set. Critical for 206 "Sudan (former)", whose crosswalk iso3 is
# SDN (the rump successor): without this, undivided-Sudan data at the shared
# 2011 boundary year is mis-assigned to rump SDN (a ~25%-smaller territory,
# dropping South Sudan's share) and collides with area 276. The dissolved
# states (51/228/248) map to their WHEP composite F-polities the same way.
manual_prefix_replace <- c(
  "51" = "F51", # Czechoslovakia (successors CZE 167 / SVK 199)
  "206" = "SUD", # undivided Sudan (rump Sudan reports under 276)
  "228" = "F228", # USSR (successor republics have own codes)
  "248" = "F248" # Yugoslav SFR (successor republics have own codes)
)

polity_prefix <- sub("-.*", "", polities$polity_code)

family_for <- function(area_code, iso3) {
  key <- as.character(area_code)
  if (key %in% names(manual_prefix_replace)) {
    return(list(
      fam = polities[polity_prefix == manual_prefix_replace[[key]], ],
      route = "manual-replace"
    ))
  }
  fam <- polities[0, ]
  route <- "no-family"
  if (!is.na(iso3) && iso3 %in% polities$iso3_code) {
    fam <- polities[!is.na(polities$iso3_code) & polities$iso3_code == iso3, ]
    route <- "iso-equal"
  }
  if (key %in% names(manual_prefix)) {
    fam <- bind_rows(
      fam,
      polities[polity_prefix == manual_prefix[[key]], ]
    ) |>
      distinct(polity_code, .keep_all = TRUE)
    route <- "manual-route"
  }
  list(fam = fam, route = route)
}

# Preference order when several polity periods cover the same years.
.polity_type_rank <- function(type) {
  rank <- c(
    national = 1,
    colonial = 2,
    territory = 3,
    "city-territory" = 3,
    disputed = 4,
    aggregate = 5,
    statistical = 6
  )
  out <- unname(rank[type])
  out[is.na(out)] <- 7
  out
}

# -- 4. Match each area's observed span to polity periods ----------------------

match_area <- function(row) {
  res <- family_for(row$area_code, row$iso3)
  fam <- res$fam

  # No-data registry areas: no observed span to split. Emit the family's
  # periods so WHEP can map the area at any year; if there is no family it
  # is a genuine non-country (Antarctica, "Unspecified", uninhabited isle)
  # and stays unmapped WITHOUT becoming an actionable finding.
  if (!isTRUE(row$has_data)) {
    return(.match_registry(row, fam, res$route))
  }

  span0 <- max(row$year_first, faostat_era_start)
  span1 <- row$year_last

  if (is.na(span0) || is.na(span1) || span0 > span1) {
    return(tibble(
      area_code = row$area_code,
      area_name = row$area_name,
      iso3 = row$iso3,
      year_start = as.integer(row$year_first),
      year_end = as.integer(row$year_last),
      target_polity_code = NA_character_,
      common_name = NA_character_,
      match_route = res$route,
      match_status = "unmatched",
      note = "no observations in FAOSTAT era (>= 1961)"
    ))
  }

  if (nrow(fam) == 0L) {
    return(tibble(
      area_code = row$area_code,
      area_name = row$area_name,
      iso3 = row$iso3,
      year_start = span0,
      year_end = span1,
      target_polity_code = NA_character_,
      common_name = NA_character_,
      match_route = res$route,
      match_status = "unmatched",
      note = "no polity family for this reporting area"
    ))
  }

  fam <- fam |>
    filter(start_year <= span1, end_year >= span0) |>
    arrange(start_year)

  if (nrow(fam) == 0L) {
    return(tibble(
      area_code = row$area_code,
      area_name = row$area_name,
      iso3 = row$iso3,
      year_start = span0,
      year_end = span1,
      target_polity_code = NA_character_,
      common_name = NA_character_,
      match_route = res$route,
      match_status = "unmatched",
      note = "family exists but no period intersects the observed span"
    ))
  }

  pieces <- .match_span(fam, span0, span1)
  uncovered <- pieces |> filter(is.na(target_polity_code))
  gap_note <- if (nrow(uncovered) > 0L) {
    sprintf(
      "no covering polity period for observed years %s",
      .format_year_ranges(unlist(
        Map(seq.int, uncovered$year_start, uncovered$year_end)
      ))
    )
  } else {
    NA_character_
  }

  matched_pieces <- pieces |> filter(!is.na(target_polity_code))
  if (nrow(matched_pieces) == 0L) {
    return(tibble(
      area_code = row$area_code,
      area_name = row$area_name,
      iso3 = row$iso3,
      year_start = span0,
      year_end = span1,
      target_polity_code = NA_character_,
      common_name = NA_character_,
      match_route = res$route,
      match_status = "unmatched",
      note = coalesce(gap_note, "family exists but no period covers the observed span")
    ))
  }

  matched_pieces |>
    transmute(
      area_code = row$area_code,
      area_name = row$area_name,
      iso3 = row$iso3,
      year_start,
      year_end,
      target_polity_code,
      common_name,
      match_route = res$route,
      match_status,
      note = if_else(
        match_status == "ambiguous",
        "overlapping polity periods for this span",
        gap_note
      )
    )
}

# No-data registry area -> one alias row per family period (best type rank),
# clamped to WHEP's [1850, 2025] range. No observed data, so never a
# coverage gap or ambiguity finding; areas with no family are marked
# 'registry_unmapped' (informational, not an actionable finding).
.match_registry <- function(row, fam, route) {
  base <- tibble(
    area_code = row$area_code,
    area_name = row$area_name,
    iso3 = row$iso3
  )
  fam <- fam |> filter(!is.na(start_year), !is.na(end_year), start_year < end_year)
  if (nrow(fam) == 0L) {
    return(base |>
      mutate(
        year_start = 1850L,
        year_end = 2025L,
        target_polity_code = NA_character_,
        common_name = NA_character_,
        match_route = "registry",
        match_status = "registry_unmapped",
        note = "registry area with no polity family (non-country/aggregate)"
      ))
  }
  # The type preference is applied AMONG THE PERIODS THAT OVERLAP EACH OTHER, not across the
  # whole family. Ranking over the whole family let one period's type veto every other period
  # of the chain even where the two never coexist: area 88 Guam has GUM-1898-1950 (colonial)
  # and GUM-1950-2025 (territory), the colonial rank won family-wide, and 1950-2024 was left
  # with no row at all. A period is kept when no period overlapping it in time outranks it;
  # periods are [start_year, end_year) with end_year EXCLUSIVE, so adjacent periods sharing a
  # boundary year do not overlap.
  fam_rank <- .polity_type_rank(fam$polity_type)
  best_in_window <- vapply(seq_len(nrow(fam)), function(i) {
    overlapping <- fam$start_year < fam$end_year[i] &
      fam$end_year > fam$start_year[i]
    any(overlapping) && fam_rank[i] == min(fam_rank[overlapping])
  }, logical(1))
  out <- fam[best_in_window, ] |>
    transmute(
      area_code = row$area_code,
      area_name = row$area_name,
      iso3 = row$iso3,
      year_start = pmax(start_year, 1850L),
      # end_year is EXCLUSIVE in the polities database and year_end here is INCLUSIVE, so
      # alias_year_end() is the convention conversion, and it names BOTH readings rather
      # than only the polity-side one (issue 131). Without it this route wrote the polity
      # code's end year verbatim and claimed one year past the polity's coverage: 16 of the 18
      # registry rows sat at `end_year - year_end == 0` while 243 of 249 iso-equal rows sat at
      # 1. Three were material -- ESH-1958-1975, SHN-1834-1967, CXR-1946-1958 -- and the ESH
      # one was ALSO the single baselined (area, year) ambiguity in validate_map_area_year,
      # because area 205's two rows both claimed 1975. See `+ 1L` at the segment splitter
      # below, which already had this right.
      year_end = pmin(alias_year_end(end_year), 2025L),
      target_polity_code = polity_code,
      common_name = polity_name,
      match_route = "registry",
      match_status = "matched",
      note = NA_character_
    ) |>
    filter(year_start <= year_end)
  if (nrow(out) == 0L) {
    return(base |>
      mutate(
        year_start = 1850L,
        year_end = 2025L,
        target_polity_code = NA_character_,
        common_name = NA_character_,
        match_route = "registry",
        match_status = "registry_unmapped",
        note = "registry area family has no period intersecting 1850-2025"
      ))
  }
  out
}

# Split [span0, span1] at every period boundary; per segment pick the
# covering period, preferring national > colonial > territory. Several
# best-ranked candidates from the SAME polity prefix mean blanket +
# periodized modelling of one chain: the most specific (shortest) period
# wins. Candidates from DIFFERENT prefixes are genuinely simultaneous
# entities (e.g. Malaya vs Sarawak vs North Borneo for FAOSTAT "Malaysia"
# 1961-1963): all are emitted as ambiguous, never silently picked.
# Uncovered segments come back with NA target so the caller can flag them.
.match_span <- function(fam, span0, span1) {
  empty_pieces <- tibble(
    year_start = integer(),
    year_end = integer(),
    target_polity_code = character(),
    common_name = character(),
    match_status = character()
  )
  if (is.na(span0) || is.na(span1) || span0 > span1 || nrow(fam) == 0L) {
    return(empty_pieces)
  }
  span0 <- as.integer(span0)
  span1 <- as.integer(span1)
  bounds <- sort(unique(c(
    span0,
    span1 + 1L,
    pmax(as.integer(fam$start_year), span0),
    pmax(pmin(as.integer(fam$end_year), span1 + 1L), span0),
    pmin(as.integer(fam$end_year), span1) + 1L
  )))
  segments <- tibble(
    seg_start = bounds[-length(bounds)],
    seg_end = bounds[-1L] - 1L
  ) |>
    filter(seg_start <= seg_end)

  pieces <- segments |>
    pmap(function(seg_start, seg_end) {
      covering <- fam |>
        filter(start_year <= seg_start, end_year >= seg_end)
      if (nrow(covering) == 0L) {
        return(tibble(
          year_start = seg_start,
          year_end = seg_end,
          target_polity_code = NA_character_,
          common_name = NA_character_,
          match_status = "uncovered"
        ))
      }
      if (nrow(covering) > 1L) {
        # end_year is EXCLUSIVE: drop any period that has already ended on
        # this segment whenever at least one live period covers it. Keeping
        # the inclusive fallback when nrow(active) == 0L preserves final
        # boundary years of dissolved entities with no successor (e.g. SUD 2011).
        active <- covering |> filter(seg_end <= last_covered_year(end_year))
        if (nrow(active) > 0L) {
          covering <- active
        }
      }
      best <- covering |>
        filter(
          .polity_type_rank(polity_type) ==
            min(.polity_type_rank(covering$polity_type))
        )
      prefixes <- unique(sub("-.*", "", best$polity_code))
      if (length(prefixes) == 1L) {
        best <- best |>
          arrange(end_year - start_year) |>
          slice(1L)
      }
      best |>
        transmute(
          year_start = as.integer(seg_start),
          year_end = as.integer(seg_end),
          target_polity_code = polity_code,
          common_name = polity_name,
          match_status = if_else(
            length(prefixes) == 1L,
            "matched",
            "ambiguous"
          )
        )
    }) |>
    bind_rows()

  # Merge runs of adjacent segments resolved to the same polity (a blanket
  # period can win several consecutive segments). Ambiguous rows are kept
  # as-is: one row per candidate.
  non_ambig <- pieces |> filter(match_status != "ambiguous")
  resolved <- if (nrow(non_ambig) == 0L) {
    empty_pieces
  } else {
    non_ambig |>
      arrange(year_start) |>
      mutate(
        run_key = coalesce(target_polity_code, "<uncovered>"),
        run = cumsum(coalesce(
          run_key != lag(run_key) | year_start != lag(year_end) + 1L,
          TRUE
        ))
      ) |>
      summarise(
        year_start = min(year_start),
        year_end = max(year_end),
        target_polity_code = target_polity_code[1L],
        common_name = common_name[1L],
        match_status = match_status[1L],
        .by = run
      ) |>
      select(-run)
  }

  bind_rows(resolved, filter(pieces, match_status == "ambiguous")) |>
    arrange(year_start)
}

.format_year_ranges <- function(years) {
  years <- sort(unique(years[!is.na(years)]))
  if (length(years) == 0L) {
    return("")
  }
  breaks <- c(0L, which(diff(years) > 1L), length(years))
  ranges <- map_chr(seq_len(length(breaks) - 1L), function(i) {
    lo <- years[breaks[i] + 1L]
    hi <- years[breaks[i + 1L]]
    if (lo == hi) as.character(lo) else sprintf("%d-%d", lo, hi)
  })
  paste(ranges, collapse = ", ")
}

# Curated routes for spans the deterministic matcher must leave ambiguous,
# each resolved from data magnitudes (recorded in the basis). Kept here —
# not as hand rows in applied_aliases.csv — because the faostat merge is
# replace-by-source and would wipe hand rows on the next run.
manual_span_routes <- tibble::tribble(
  ~area_code,
  ~year_start,
  ~year_end,
  ~target_polity_code,
  ~route_basis,
  131L,
  1961L,
  1962L,
  "MYS-1957-1963",
  paste(
    "FAOSTAT Malaysia pre-1963 is the Federation of Malaya (peninsula):",
    "natural-rubber production jumps ~23% between 1962 and 1963 when",
    "Sabah and Sarawak accede - a territorial step, not organic growth",
    "for a tree crop"
  )
)

.apply_span_routes <- function(matches, routes, polities) {
  for (i in seq_len(nrow(routes))) {
    r <- routes[i, ]
    if (is.na(r$year_start) || is.na(r$year_end) || r$year_start > r$year_end) {
      stop(
        "manual span route for area ", r$area_code, " has invalid year bounds (",
        r$year_start, "-", r$year_end, ")",
        call. = FALSE
      )
    }
    target <- polities[
      !is.na(polities$polity_code) & polities$polity_code == r$target_polity_code,
    ]
    if (nrow(target) != 1L) {
      stop(
        "manual span route for area ", r$area_code, " targets ",
        r$target_polity_code, ", which is not a live polity",
        call. = FALSE
      )
    }
    if (
      target$start_year > r$year_start ||
        last_covered_year(target$end_year) < r$year_end
    ) {
      stop(
        "manual span route for area ", r$area_code, " (", r$year_start,
        "-", r$year_end, ") falls outside ", r$target_polity_code, "'s years",
        call. = FALSE
      )
    }
    hit <- !is.na(matches$area_code) & matches$area_code == r$area_code &
      !is.na(matches$match_status) & matches$match_status == "ambiguous" &
      !is.na(matches$year_start) & matches$year_start >= r$year_start &
      !is.na(matches$year_end) & matches$year_end <= r$year_end
    if (!any(hit)) {
      next
    }
    resolved <- matches[which(hit)[1L], ] |>
      mutate(
        year_start = r$year_start,
        year_end = r$year_end,
        target_polity_code = r$target_polity_code,
        common_name = target$polity_name,
        match_route = "manual-span",
        match_status = "matched",
        note = r$route_basis
      )
    matches <- bind_rows(matches[!hit, ], resolved)
  }
  matches
}

# Curated routes that OVERRIDE an unambiguous period match, because the territory FAOSTAT
# reports for an area is not the territory of the polity period that covers its years. The
# deterministic matcher picks the polity that governed the ground; these areas report a
# DIFFERENT ground -- a wing, a part under one administration, or a union FAOSTAT reports
# before the state existed -- and routing them to the covering period attributes the data to
# territory it does not describe (or to territory another area already reports: area 165
# Pakistan 1961-1970 on PAK-1949-1971 claimed East Pakistan, which area 16 reports).
# Each target is a reporting-area polity whose wiki page carries the evidence; the basis
# below is the series break or the separately-reported sibling that shows the territory.
# `.apply_territory_routes()` refuses a route whose target is unknown, retired, or does not
# cover the years, and one that no longer overlaps any matched row (a stale route).
manual_territory_routes <- tibble::tribble(
  ~area_code,
  ~year_start,
  ~year_end,
  ~target_polity_code,
  ~route_basis,
  165L, 1961L, 1970L, "PAK-WP-1949-1971",
  paste(
    "FAOSTAT Pakistan 1961-1970 is West Pakistan only: East Pakistan reports",
    "separately as area 16 Bangladesh from 1961 (rice 1961: area 165 1.69 Mt,",
    "area 16 14.43 Mt; jute: area 165 0 t, area 16 1.31 Mt), and area 165 shows",
    "no break at 1971"
  ),
  101L, 1976L, 2001L, "IDN-XTL-1976-2002",
  paste(
    "FAOSTAT Timor-Leste (area 176) reports East Timor separately for every year",
    "1961-2024, so area 101 Indonesia 1976-2001 is Indonesia net of East Timor",
    "(no break in area 101 at 2002: harvested area 2001 31.72 Mha, 2002 31.97 Mha)"
  ),
  105L, 1967L, 2024L, "ISR-RA-1967-2025",
  paste(
    "FAOSTAT Israel shows no step in 1967 (olives harvested 11,400 ha in 1966,",
    "11,000 ha in 1967; total harvested area 288,073 -> 316,025 ha, 2% above",
    "1965) and area 299 Palestine reports the West Bank and Gaza from",
    "1991: the series follows the area of Israeli national statistics"
  ),
  50L, 1975L, 2024L, "CYP-RA-1975-2025",
  paste(
    "FAOSTAT Cyprus drops at 1975 to the area under the effective control of the",
    "Government of the Republic of Cyprus: wheat harvested 86,957 ha in 1974,",
    "26,756 in 1975; barley 73,579 -> 29,432; total harvested area",
    "300,826 -> 169,088 ha"
  ),
  186L, 1999L, 2005L, "SCG-XK-1999-2006",
  paste(
    "FAOSTAT Serbia and Montenegro excludes Kosovo from 1999: total harvested",
    "area 3.40 Mha in 1998, 3.09 Mha in 1999 (cattle stocks 1.81 M in 1999,",
    "1.43 M in 2000), and 2005's 3.00 Mha continues without a step into",
    "area 272 Serbia 2.95 Mha plus area 273 Montenegro 0.03 Mha in 2006"
  ),
  272L, 2006L, 2007L, "SRB-XK-2006-2008",
  paste(
    "FAOSTAT Serbia shows no step at 2008, when Kosovo's declaration of",
    "independence ends SRB-2006-2008 (total harvested area 2007 3.01 Mha,",
    "2008 2.99 Mha), and continues area 186's Kosovo-excluding series:",
    "2006-2007 is Serbia net of Kosovo"
  ),
  215L, 1961L, 1963L, "F215-1961-1964",
  paste(
    "FAOSTAT United Republic of Tanzania 1961-1963 includes Zanzibar before the",
    "1964 union: cloves, grown almost only on Zanzibar and Pemba, are 9,500 t in",
    "1961 and 13,000 t in 1963, with no step at 1964 (10,000 t)"
  ),
  143L, 1975L, 2024L, "MAR-XESH-1975-2025",
  paste(
    "FAOSTAT Morocco reports 446,550 km2 excluding Western Sahara (area 205",
    "Western Sahara is maintained separately at 266,000 km2) and shows no step",
    "at 1975 or 1979 (harvested area 5.79 Mha in 1974, 5.41 Mha in 1975,",
    "5.85 Mha in 1978, 5.69 Mha in 1979): 1975-2024 is Morocco net of Western",
    "Sahara (WP-P8, issue 143)"
  )
)

.apply_territory_routes <- function(matches, routes, polities) {
  matches$.ord <- seq_len(nrow(matches))
  for (i in seq_len(nrow(routes))) {
    r <- routes[i, ]
    if (is.na(r$year_start) || is.na(r$year_end) || r$year_start > r$year_end) {
      stop(
        "manual territory route for area ", r$area_code, " has invalid year bounds (",
        r$year_start, "-", r$year_end, ")",
        call. = FALSE
      )
    }
    target <- polities[
      !is.na(polities$polity_code) & polities$polity_code == r$target_polity_code,
    ]
    if (nrow(target) != 1L) {
      stop(
        "manual territory route for area ", r$area_code, " targets ",
        r$target_polity_code, ", which is not a live polity",
        call. = FALSE
      )
    }
    if (
      target$start_year > r$year_start ||
        last_covered_year(target$end_year) < r$year_end
    ) {
      stop(
        "manual territory route for area ", r$area_code, " (", r$year_start,
        "-", r$year_end, ") falls outside ", r$target_polity_code, "'s years",
        call. = FALSE
      )
    }
    hit <- !is.na(matches$area_code) & matches$area_code == r$area_code &
      !is.na(matches$match_status) & matches$match_status == "matched" &
      !is.na(matches$year_start) & matches$year_start <= r$year_end &
      !is.na(matches$year_end) & matches$year_end >= r$year_start
    if (!any(hit)) {
      stop(
        "manual territory route for area ", r$area_code, " (", r$year_start,
        "-", r$year_end, ") overlaps no matched row: stale route",
        call. = FALSE
      )
    }
    covered <- matches[hit, ]
    covered_years <- unlist(Map(seq.int, covered$year_start, covered$year_end))
    if (
      min(covered$year_start) > r$year_start ||
        max(covered$year_end) < r$year_end ||
        !all(seq.int(r$year_start, r$year_end) %in% covered_years)
    ) {
      stop(
        "manual territory route for area ", r$area_code, " (", r$year_start,
        "-", r$year_end, ") reaches past the area's matched years",
        call. = FALSE
      )
    }
    # Rows straddling the route keep their years outside it; the years inside go to the
    # route's target. Re-indexing `.ord` after each route keeps every split piece in place
    # even when multiple routes apply to the same area.
    before <- covered |>
      filter(year_start < r$year_start) |>
      mutate(year_end = r$year_start - 1L)
    after <- covered |>
      filter(year_end > r$year_end) |>
      mutate(year_start = r$year_end + 1L, .ord = .ord + 0.9)
    routed <- covered[1L, ] |>
      mutate(
        year_start = r$year_start,
        year_end = r$year_end,
        target_polity_code = r$target_polity_code,
        common_name = target$polity_name,
        match_route = "manual-territory",
        match_status = "matched",
        note = r$route_basis,
        .ord = .ord + 0.5
      )
    matches <- bind_rows(matches[!hit, ], before, routed, after) |>
      arrange(.ord, year_start)
    matches$.ord <- seq_len(nrow(matches))
  }
  matches |>
    arrange(.ord, year_start) |>
    select(-.ord)
}

matches <- inventory |>
  group_split(area_code) |>
  map(\(g) match_area(as.list(g[1, ]))) |>
  bind_rows() |>
  .apply_span_routes(manual_span_routes, polities) |>
  .apply_territory_routes(manual_territory_routes, polities) |>
  left_join(
    inventory |> select(area_code, n_rows, pins),
    by = "area_code"
  )

# -- 5. Write pipeline state ---------------------------------------------------

alias_base <- matches |>
  filter(!is.na(target_polity_code)) |>
  mutate(
    source = "faostat",
    confidence = "high",
    basis = if_else(
      match_route == "registry",
      sprintf(
        "FAOSTAT area code %d; no data in scanned pins; registry map to %s (%d-%d)",
        area_code, target_polity_code, year_start, year_end
      ),
      sprintf(
        "FAOSTAT area code %d; observed %d-%d in pins %s; %s period match%s",
        area_code, year_start, year_end, pins, match_route,
        if_else(is.na(note), "", paste0("; ", note))
      )
    )
  ) |>
  # Column names are the repo-wide vocabulary (issue 95): the label is
  # `source_label`, the row count `observed_rows`, the polity code `polity_code`.
  # `area_name`/`n_rows`/`target_polity_code` stay as INTERNAL variable names here;
  # only what lands in a file is renamed, and scripts/validate_schema_contract.py
  # pins the result.
  select(
    source_label = area_name,
    source,
    year_start,
    year_end,
    common_name,
    polity_code = target_polity_code,
    confidence,
    basis,
    observed_rows = n_rows,
    area_code,
    iso3,
    match_route,
    match_status,
    note
  )

aliases <- alias_base |> filter(match_status == "matched")

# KEEP AN EXISTING `basis` FOR A ROW WHOSE DECISION HAS NOT CHANGED. `basis` is prose, and some
# of it was written by hand when a row was added or corrected (48 rows on 2026-09-24, e.g. the
# Indonesia 1963 split and the 16 registry rows added in PR 210). Regenerating it silently
# replaced that record with boilerplate. So when the previous state file holds the same
# (area_code, year_start, year_end, polity_code), its basis is carried over; only a row whose
# area, years or target changed gets freshly generated text.
.carry_basis <- function(aliases, prior_path) {
  if (!file.exists(prior_path)) {
    return(aliases)
  }
  prior <- read_csv(prior_path, col_types = cols(.default = "c"), progress = FALSE) |>
    transmute(
      area_code = suppressWarnings(as.integer(area_code)),
      year_start = suppressWarnings(as.integer(year_start)),
      year_end = suppressWarnings(as.integer(year_end)),
      polity_code,
      prior_basis = basis
    ) |>
    filter(
      !is.na(area_code),
      !is.na(year_start),
      !is.na(year_end),
      !is.na(polity_code),
      !is.na(prior_basis),
      nzchar(trimws(prior_basis))
    ) |>
    distinct(area_code, year_start, year_end, polity_code, .keep_all = TRUE)
  aliases |>
    left_join(prior, by = c("area_code", "year_start", "year_end", "polity_code")) |>
    mutate(basis = coalesce(prior_basis, basis)) |>
    select(-prior_basis)
}

ambiguous <- alias_base |> filter(match_status == "ambiguous")
gaps <- aliases |>
  filter(!is.na(note), !match_route %in% c("manual-span", "manual-territory")) |>
  distinct(area_code, .keep_all = TRUE)

# Data-bearing areas with no polity family are ACTIONABLE (create a polity);
# no-data registry areas with no family are genuine non-countries and only
# informational.
unmatched <- matches |>
  filter(is.na(target_polity_code), match_status == "unmatched") |>
  select(area_code, source_label = area_name, iso3, year_start, year_end, note,
         observed_rows = n_rows, pins)
registry_unmapped <- matches |>
  filter(match_status == "registry_unmapped") |>
  select(area_code, source_label = area_name, iso3, note) |>
  arrange(area_code)

registry_matched <- aliases |> filter(match_route == "registry")
# The published FAOSTAT map (data/final/faostat_area_polity_map.csv) is a republication of
# the `matched` rows below, and the gates that read it SKIP any row whose code is not live --
# so an orphan target reaches consumers unremarked. Refuse here instead.
refuse_orphan_codes(
  aliases$polity_code,
  what = "faostat_aliases.csv",
  fix = paste("the polity this area resolved to has been re-spanned or retired;",
              "re-check the manual routes above and re-run."),
  polities_csv = file.path("data", "final", "polities_database.csv")
)
# State files are written to a temporary file and renamed into place, so an error part-way
# through a write never leaves a truncated table behind. Defined after the orphan guard so
# that no write path exists before it (validate_matcher_orphan_guard reads the source order).
.write_csv_atomic <- function(df, path) {
  tmp <- tempfile(
    pattern = paste0(".", basename(path), "."),
    tmpdir = dirname(path),
    fileext = ".tmp"
  )
  on.exit(if (file.exists(tmp)) unlink(tmp), add = TRUE)
  write_csv(df, tmp)
  if (!file.rename(tmp, path)) {
    stop("could not move ", tmp, " into place", call. = FALSE)
  }
}

.write_lines_atomic <- function(lines, path) {
  tmp <- tempfile(
    pattern = paste0(".", basename(path), "."),
    tmpdir = dirname(path),
    fileext = ".tmp"
  )
  on.exit(if (file.exists(tmp)) unlink(tmp), add = TRUE)
  writeLines(lines, tmp)
  if (!file.rename(tmp, path)) {
    stop("could not move ", tmp, " into place", call. = FALSE)
  }
}

.write_bytes_atomic <- function(raw_bytes, path) {
  tmp <- tempfile(
    pattern = paste0(".", basename(path), "."),
    tmpdir = dirname(path),
    fileext = ".tmp"
  )
  on.exit(if (file.exists(tmp)) unlink(tmp), add = TRUE)
  con <- file(tmp, open = "wb")
  tryCatch(
    writeBin(raw_bytes, con),
    finally = close(con)
  )
  if (!file.rename(tmp, path)) {
    stop("could not move ", tmp, " into place", call. = FALSE)
  }
}

# Check whether CSV column 2 (`source`) of each raw line equals `target_source`,
# respecting RFC-4180 quotes without re-serialising non-matching lines.
.is_csv_source_line <- function(lines, target_source = "faostat") {
  target <- tolower(target_source)
  quote_byte <- as.raw(0x22)
  comma_byte <- as.raw(0x2c)
  out <- vapply(lines, function(line) {
    b <- charToRaw(line)
    n <- length(b)
    if (n == 0L) {
      return(FALSE)
    }
    pos <- 1L
    # Field 1 (source_label)
    if (b[1L] == quote_byte) {
      pos <- 2L
      closed <- FALSE
      while (pos <= n) {
        if (b[pos] == quote_byte) {
          if (pos < n && b[pos + 1L] == quote_byte) {
            pos <- pos + 2L
          } else {
            pos <- pos + 1L
            closed <- TRUE
            break
          }
        } else {
          pos <- pos + 1L
        }
      }
      if (!closed || pos > n || b[pos] != comma_byte) {
        return(FALSE)
      }
      pos <- pos + 1L
    } else {
      commas <- which(b == comma_byte)
      if (length(commas) == 0L) {
        return(FALSE)
      }
      pos <- commas[1L] + 1L
    }
    if (pos > n) {
      return(FALSE)
    }
    # Field 2 (source)
    if (b[pos] == quote_byte) {
      pos <- pos + 1L
      start <- pos
      closed <- FALSE
      while (pos <= n) {
        if (b[pos] == quote_byte) {
          if (pos < n && b[pos + 1L] == quote_byte) {
            pos <- pos + 2L
          } else {
            end <- pos - 1L
            pos <- pos + 1L
            closed <- TRUE
            break
          }
        } else {
          pos <- pos + 1L
        }
      }
      if (!closed || (pos <= n && b[pos] != comma_byte)) {
        return(FALSE)
      }
      val <- if (end >= start) rawToChar(b[start:end]) else ""
      val <- gsub('""', '"', val, fixed = TRUE)
    } else {
      rest <- b[pos:n]
      commas <- which(rest == comma_byte)
      end <- if (length(commas) > 0L) pos + commas[1L] - 2L else n
      val <- if (end >= pos) rawToChar(b[pos:end]) else ""
    }
    tolower(trimws(val)) == target
  }, logical(1), USE.NAMES = FALSE)
  if (length(out) >= 1L) {
    out[1L] <- FALSE # Never drop the CSV header
  }
  out
}

# Carried over here, after the orphan guard: it changes only `basis`, never a polity code.
aliases <- .carry_basis(aliases, file.path(state_dir, "faostat_aliases.csv"))
.write_csv_atomic(select(aliases, -note), file.path(state_dir, "faostat_aliases.csv"))
.write_csv_atomic(ambiguous, file.path(state_dir, "ambiguous.csv"))
.write_csv_atomic(unmatched, file.path(state_dir, "unmatched.csv"))
.write_csv_atomic(registry_unmapped, file.path(state_dir, "registry_unmapped.csv"))
.write_csv_atomic(
  aggregates |> rename(source_label = area_name, observed_rows = n_rows),
  file.path(state_dir, "aggregates.csv")
)

.report_lines <- function(df, fmt_fn) {
  if (nrow(df) == 0L) "(none)" else fmt_fn(df)
}

report <- c(
  "# faostat-era-matching report",
  "",
  sprintf(
    "- Observed reporting areas (1961+): %d (+%d statistical aggregates, intentionally unrouted)",
    sum(inventory$has_data), nrow(aggregates)
  ),
  sprintf(
    "- No-data registry areas (for WHEP crosswalk completeness): %d matched, %d unmapped non-countries",
    n_distinct(registry_matched$area_code), nrow(registry_unmapped)
  ),
  sprintf("- Alias rows emitted: %d (of which %d registry/no-data)",
    nrow(aliases), nrow(registry_matched)),
  sprintf("- Areas with coverage gaps (early years without a polity period): %d", nrow(gaps)),
  sprintf("- Ambiguous areas (overlapping polity periods, not applied): %d", n_distinct(ambiguous$area_code)),
  sprintf("- Data-bearing unmatched areas: %d", nrow(unmatched)),
  "",
  "## Coverage gaps (autoimprove queue)",
  "",
  .report_lines(gaps, \(df) sprintf(
    "- %s (%d): %s", df$source_label, df$area_code, df$note
  )),
  "",
  "## Ambiguous areas (autoimprove queue)",
  "",
  .report_lines(ambiguous, \(df) sprintf(
    "- %s (%d) %d-%d -> candidate %s",
    df$source_label, df$area_code, df$year_start, df$year_end,
    df$polity_code
  )),
  "",
  "## Data-bearing unmatched areas (autoimprove queue)",
  "",
  .report_lines(unmatched, \(df) sprintf(
    "- %s (%d) %d-%d: %s [%d rows]",
    df$source_label, df$area_code, df$year_start, df$year_end, df$note,
    df$observed_rows
  )),
  "",
  "## No-data registry areas with no polity family (informational, not a finding)",
  "",
  .report_lines(registry_unmapped, \(df) sprintf(
    "- %s (%d): %s", df$source_label, df$area_code, df$note
  ))
)
.write_lines_atomic(report, file.path(state_dir, "report.md"))
message("Wrote state files under ", state_dir)

# -- 6. Merge into applied_aliases.csv (idempotent) ----------------------------

if (apply_aliases) {
  # source = "faostat" rows are wholly machine-generated by this pipeline,
  # so the merge is replace-by-source: drop every existing faostat row and
  # append the fresh set. Rows from other sources are kept byte-identical
  # (a few historical hand-appended rows are malformed and must never be
  # re-serialised through a CSV parser).
  existing_lines <- readLines(applied_path, encoding = "UTF-8", warn = FALSE)
  is_fao_line <- .is_csv_source_line(existing_lines, "faostat")
  kept <- existing_lines[!is_fao_line]
  dropped <- sum(is_fao_line)
  while (length(kept) > 0L && !nzchar(kept[length(kept)])) {
    kept <- kept[-length(kept)]
  }

  canonical <- aliases |>
    select(
      source_label,
      source,
      year_start,
      year_end,
      common_name,
      polity_code,
      confidence,
      basis,
      observed_rows
    )

  # Guard against silently wiping decisions: every faostat row in the CSV is
  # machine-generated by THIS script, so an existing faostat row the fresh run
  # does not regenerate (dropped key, or same key routed to a different
  # polity) is either (a) a hand-edit about to be lost — encode it as a route
  # in match.R instead — or (b) an intentional match.R change, which must be
  # accepted explicitly. Purely NEW rows never trigger the guard, so steady-
  # state re-runs need no flag.
  accept_diff <- ("--accept-diff" %in% args) ||
    nzchar(Sys.getenv("WHEP_FAOSTAT_ACCEPT_DIFF"))
  existing_fao <- suppressWarnings(read_csv(
    applied_path,
    col_types = cols(.default = "c"),
    progress = FALSE
  )) |>
    filter(!is.na(source), tolower(trimws(source)) == "faostat")
  if (nrow(existing_fao) > 0 && !accept_diff) {
    new_chr <- canonical |>
      mutate(across(everything(), as.character)) |>
      mutate(key = paste(source_label, year_start, year_end, sep = " | "))
    old_chr <- existing_fao |>
      mutate(key = paste(source_label, year_start, year_end, sep = " | "))
    lost <- anti_join(old_chr, new_chr, by = "key")
    changed <- inner_join(
      old_chr |> select(key, old_target = polity_code),
      new_chr |> select(key, new_target = polity_code),
      by = "key"
    ) |>
      filter(coalesce(old_target, "") != coalesce(new_target, ""))
    if (nrow(lost) > 0 || nrow(changed) > 0) {
      stop(paste(c(
        "REFUSING to rewrite faostat rows in applied_aliases.csv:",
        if (nrow(lost) > 0) c(
          sprintf("  %d existing row(s) would be DROPPED:", nrow(lost)),
          head(sprintf("    %s -> %s", lost$key, lost$polity_code), 20)
        ),
        if (nrow(changed) > 0) c(
          sprintf("  %d existing row(s) would change TARGET:", nrow(changed)),
          head(
            sprintf(
              "    %s: %s -> %s",
              changed$key, changed$old_target, changed$new_target
            ),
            20
          )
        ),
        "faostat rows are machine-generated: hand decisions belong in match.R",
        "(manual_prefix / manual_prefix_replace / manual_span_routes), never",
        "in the CSV (the merge is replace-by-source and would wipe them).",
        "If this diff comes from an intentional match.R change, re-run with",
        "--accept-diff (or WHEP_FAOSTAT_ACCEPT_DIFF=1) to accept it."
      ), collapse = "\n"), call. = FALSE)
    }
  }

  formatted <- format_csv(canonical)
  payload <- if (length(kept) == 0L) {
    formatted
  } else {
    new_lines <- sub("^[^\n]*\n", "", formatted, useBytes = TRUE) # drop header
    paste0(paste(kept, collapse = "\n"), "\n", new_lines)
  }

  .write_bytes_atomic(charToRaw(enc2utf8(payload)), applied_path)
  message(
    "Replaced ", dropped, " faostat rows with ", nrow(canonical),
    " in ", applied_path
  )
} else {
  message("--no-apply: skipped merge into ", applied_path)
}
