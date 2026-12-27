---
source_slug: cshapes-europe
title: "CShapes-Europe: Historical Borders of European States, 1816–2023"
author: Lars-Erik Cederman, Luc Girardin, Carl Müller-Crepon, and Yannick Pengl (International Conflict Research, ETH Zürich)
publisher: "International Conflict Research (ICR), ETH Zürich; companion monograph: Cambridge University Press (2025)"
year: 2025
license: Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International (CC BY-NC-SA 4.0)
url: https://icr.ethz.ch/data/cshapes/
dataset_url: https://icr.ethz.ch/data/cshapes/CShapes-Europe.geojson
geojson_sha256: 9831764d2ad17e37bc009031829265621534de097f7b3e8d6928d1a828436279
geojson_bytes: 4574391
access_date: '2026-12-27'
type: dataset
coverage: Europe (sovereign states, German and Italian pre-unification states, Ottoman/Balkan and microstate polities), 1816–2023 (two microstates from 1806/1811; 322 polygon features)
---

# CShapes-Europe (Cederman et al. 2025 / ETH Zürich ICR)

European historical-border extension distributed by the International Conflict
Research (ICR) group at ETH Zürich alongside [cshapes-2.0](cshapes-2.0.md).
Per the ETH Zürich ICR distribution page (`https://icr.ethz.ch/data/cshapes/`),
the canonical publication to cite when using CShapes-Europe is:

> Cederman, Lars-Erik, Luc Girardin, Carl Müller-Crepon, and Yannick Pengl.
> 2025. *Nationalism and the Transformation of the State: Border Change and
> Political Violence in the Modern World*. Cambridge University Press.

Inspected directly from the live official GeoJSON distribution
(`CShapes-Europe.geojson`, 4,574,391 bytes, SHA-256
`9831764d2ad17e37bc009031829265621534de097f7b3e8d6928d1a828436279`), which is
also registered as polygon source `cshapes-europe` in `scripts/sources.yaml`
and fetched via `scripts/sources/cshapes-europe/fetch.sh`.

## Why it was ingested

[cshapes-2.0](cshapes-2.0.md) has a hard temporal floor at 1886; CShapes-Europe
is the distinct ETH Zürich dataset that supplies pre-1886 European state
boundaries back to the post-Congress of Vienna settlement (1816), and is
already bound in `scripts/sources.yaml` and declared in polity frontmatter
(`sources: [cshapes-europe]`). Registering this source record replaces an
unregistered declared-source baseline entry with verified provenance, schema
details, and limitations.

## What it adds

### schema-and-coverage

Verified directly from `CShapes-Europe.geojson`:

- **Size and feature counts:** **322 polygon features** representing **100
  unique `Id` codes** and **105 distinct `Name` values**, of which **295
  features** intersect the 1816–1960 historical window and 53 extend into
  2000–2023.
- **Attribute columns:** `From`, `To`, `Id`, `Holder`, `Name`, `Status`,
  `Area`, `Capital`, `capital_geom`, `centroid_geom`.
- **Temporal coding:** Unlike CShapes 2.0's daily `gwsdate`/`gwedate` stamps,
  CShapes-Europe uses integer year bounds (`From`–`To`, matched via
  `match_year: within` in `scripts/sources.yaml`). `From` runs 1806–2014
  (Liechtenstein `Id=223` begins in 1806 and San Marino `Id=331` in 1811;
  other historical states begin at 1816 or later) and `To` runs 1816–2023.
- **Status breakdown:** 310 `independent`, 7 `occupied`, 3 `colony`, 1
  `mandate`, 1 `protectorate`.
- **Pre-1886 European polities covered:** Pre-unification German states
  (Prussia, Bavaria, Baden, Württemberg, Saxony, Hanover, Hesse, Anhalt,
  Bremen, etc.), pre-unification Italian states (Piedmont-Sardinia, Two
  Sicilies, Papal States, Tuscany, Modena, Parma, Lombardy-Venetia), Free City
  of Cracow, post-1815 France (before and after Savoy/Nice 1860 and
  Alsace-Lorraine 1871), Denmark with Schleswig-Holstein (pre-1864),
  post-1878 Principality of Bulgaria, and 19th-century Balkan/Caucasian
  polities.

### whep-polities-bindings

In `data/final/polities_database.csv` (as of 2026-12-27), `cshapes-europe`
directly supplies polygons for **8 live pre-1886/early European rows**
(`BGR-1878-1885`, `DEU-1800-1866`, `DEU-1866-1871`, `DNK-1800-1864`,
`FRA-1800-1860`, `FRA-1860-1871`, `GBR-1800-1921`, `PAP-1860-1870`), plus
pre-1886 inputs to `constructed` recipes in `scripts/sources/constructed/build.py`.
Post-1886 European rows previously bound to `cshapes-europe` were largely
rebound onto `cshapes-2.0` (and microstates `AND`/`LIE` onto
`eurostat-gisco-countries`) during issue `#143` to eliminate cross-source
boundary slivers.

## Known limitations

1. **Coarse vertex resolution and microstate overstatement.** Geometries are
   generalized relative to `cshapes-2.0` and `eurostat-gisco-countries`;
   small states (e.g., Andorra with 13 vertices, Liechtenstein with 14
   vertices) substantially overstate land area and produce neighbor slivers
   when mixed with `cshapes-2.0` rows (hence issue `#143` rebindings).
2. **Annual (not daily) time resolution.** Integer `From`/`To` columns cannot
   disambiguate multiple territorial changes occurring within a single
   calendar year.
3. **European scope only; 1816 effective floor.** Non-European territories and
   colonial empires outside Europe are absent, and pre-1816 Napoleonic borders
   are not modeled (rows spanning 1800–1860 bound to an 1816 snapshot carry a
   pre-1816 back-projection caveat).
4. **Non-commercial license.** Distributed under CC BY-NC-SA 4.0 (per the ETH
   Zürich ICR portal); raw GeoJSON files remain gitignored and are fetched on
   demand via `scripts/sources/cshapes-europe/fetch.sh`.
5. **Distinct ID and boundary genealogy from CShapes 2.0.** Although `Id`
   frequently matches Gleditsch–Ward codes, CShapes-Europe uses separate
   digitized geometries; mixing `cshapes-europe` and `cshapes-2.0` polygons
   across adjacent countries in the same year can create cross-source boundary
   steps or slivers.

[ETH Zürich ICR CShapes Portal](https://icr.ethz.ch/data/cshapes/) ·
[Official CShapes-Europe GeoJSON](https://icr.ethz.ch/data/cshapes/CShapes-Europe.geojson)
