# Glossary

Acronyms and terms used across the handbook and the `cdi/` code.

Baseline / vintage
: the fixed set of historical years a percentile is ranked against, frozen on
  disk as `working_data/baseline/{param}_{region}_v{end_year}.nc`. Rolled
  forward only by an explicit `--rebuild-baseline`.

CDI
: Combined Drought Indicator — the weighted blend of the four inputs, expressed
  as a 0–1 percentile and shown as a D-class.

CDP-0 … CDP-8
: the ordered sub-tasks of the in-house pipeline build, documented under
  `docs/global-dih/1-cdi-data-pipeline/`. CDP-S was the throwaway proof spike.

CHIRPS
: Climate Hazards Group InfraRed Precipitation with Station data — the rainfall
  source. **v3.0** is the version NDMC uses.

COG
: Cloud-Optimized GeoTIFF — a GeoTIFF laid out so a client can read a window
  over HTTP without downloading the whole file.

CRS / EPSG:4326
: Coordinate Reference System. EPSG:4326 is lon/lat degrees on WGS84 — the
  pipeline's working CRS.

D0 … D4
: U.S. Drought Monitor severity classes, from D0 (abnormally dry) to D4
  (exceptional drought). Mapped from the CDI percentile.

ERA5-Land
: the Copernicus reanalysis providing evaporation (`e`) and potential
  evaporation (`pev`) for ESI, via the CDS API.

ESI
: Evaporative Stress Index — the ET/PET ratio input.

EVI2
: two-band Enhanced Vegetation Index — the vegetation input, from VIIRS.

FLDAS
: Famine Early Warning Systems Network Land Data Assimilation System — the
  soil-moisture (Noah 0–100 cm) source, via Earthdata Cloud OPeNDAP.

Gaussian percentile
: `Φ(clip((x−μ)/σ, −3, +3))` — the default percentile method. Contrast with the
  empirical mid-rank.

GeoNode
: the external spatial data infrastructure maps are uploaded to; optional when
  per-admin values are pushed directly.

Inkhundla / Tinkhundla
: Eswatini administrative units (singular / plural). Validation reports the
  share of the 59 Tinkhundla agreeing with NDMC.

NDMC
: U.S. National Drought Mitigation Center — the provider whose ready-made
  percentiles the Hub used to download (Southern Africa only), now the
  validation reference.

NetCDF
: the multi-dimensional array format used for all intermediate working files.

percentile
: where a value ranks against the baseline for the same cell and calendar month.
  Low = dry. 0–1 scale, −9999 = no data.

regrid
: resampling a source onto the common 0.05° grid (bilinear up, area-mean down,
  identity for CHIRPS).

SM
: Soil Moisture — the depth-weighted 0–100 cm root-zone input.

SPI / SPI-3
: Standardized Precipitation Index over a 3-month accumulation — the rainfall
  input. Arrives as a z-score; percentile is `Φ(clip(z))`.

STEP_0100 contract
: `output_data/STEP_0100_{ESI,EVI2,SPI,SM}_pct_rank_{region}.nc` — 0–1
  percentiles on the 0.05° grid. The stable interface between the percentile
  engine and everything downstream.

TopoJSON
: the format admin boundaries are stored in (`eswatini.topojson`), used for
  per-administration aggregation.

VIIRS (VNP13A3 / VJ113A3)
: Visible Infrared Imaging Radiometer Suite. VNP13A3 (Suomi-NPP) ends
  1 Nov 2026; VJ113A3 (NOAA-20) succeeds it. Provides EVI2.

Zonal statistics
: reducing a raster to one value per administrative polygon. Always with
  `all_touched=True` so small units are not dropped.
