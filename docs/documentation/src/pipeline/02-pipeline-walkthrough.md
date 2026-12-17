# The pipeline, stage by stage

This chapter follows **one month of data** from raw satellite files to a
published drought map, naming every stage, its script and its output. Read it
with [](01-inhouse-vs-ndmc.md) already understood: the goal of all of this is to
produce the `STEP_0100` percentile contract from raw data, then blend and export
it exactly as before.

## The whole chain on one page

```{mermaid}
flowchart TD
    A["job_01 · fetch_raw.py<br/>4 adapters, bbox subset"] --> B["regrid_raw.py<br/>→ 0.05° grid"]
    B --> C["derive_indices.py<br/>SPI / ESI / SM / EVI2 → index"]
    C --> D["STEP_0110<br/>frozen baseline → percentile"]
    D --> E["STEP_0301<br/>weighted sum = CDI"]
    E --> F["STEP_0302<br/>pooled rank (optional)"]
    F --> G["STEP_0303<br/>export GeoTIFFs"]
    G --> H["job_03 · upload to GeoNode"]
    G --> I["job_04 · push per-admin values → hub"]
```

Two orchestration layers sit above the scripts:

- **`src/background-jobs/`** — shell wrappers run in order by `job.sh`:
  `job_01_fetch-raw` → `job_02_run_cdi` → `job_03_upload_to_geonode` →
  `job_04_sync_to_portal`.
- **`src/cdi-scripts/`** — the scientific steps. `STEP_0000` runs them all in
  filename order. `job_02_run_cdi` calls into these.

In production, **Rundeck** triggers `job.sh` monthly on the CDI VM, executing
inside the `cdi` Docker container.

## Stage 1 — Fetch raw (`fetch_raw.py`)

One adapter per provider, each subsetting **at the server** so we never download
a global file:

| Input | Provider | How it subsets |
|---|---|---|
| SPI | CHIRPS v3.0 COG | `rasterio` windowed read over `/vsicurl/` |
| ESI | CDS ERA5-Land | request with `area=[N,W,S,E]` |
| SM | FLDAS via Earthdata Cloud OPeNDAP | DAP4 index-range constraint (~45 KB/month) |
| EVI2 | VIIRS via LP DAAC | CMR granule search by bounding box, tile selection |

Output: `input_data/raw/{PARAM}/{param}_{region}_{YYYYMM}.nc` on each source's
native grid. Only **missing** months are fetched; gaps anywhere in the history
are filled, not just the latest month.

:::{note}
Credentials (`EARTHDATA_USERNAME/PASSWORD`, `ECMWF_API_KEY`) come from `cdi/.env`
only — never the command line, never logged. See the pipeline's env template.
:::

## Stage 2 — Regrid (`regrid_raw.py`)

The four sources arrive on four different grids (0.05°, 0.1°, 1 km sinusoidal).
This stage puts them all on the **one 0.05° country grid** so they can be
blended cell-for-cell. The method depends on the source:

| Source | Native | Method onto 0.05° |
|---|---|---|
| CHIRPS | 0.05° (same lattice) | identity copy |
| FLDAS, ERA5-Land | 0.1° | **bilinear** (upscaling = interpolation) |
| VIIRS | 1 km sinusoidal | reproject to lat/lon, then **area-weighted mean** (downscaling = aggregation) |

A target cell becomes no-data if fewer than **50%** of its source area is valid,
so coastal and edge cells do not leak fake values. Output:
`working_data/regrid/{PARAM}/{param}_{region}_{YYYYMM}.nc`. The GIS behind this
stage — grids, CRS, resampling, the antimeridian — is in
[](../gis/gis-for-dih.md).

## Stage 3 — Derive the index (`derive_indices.py`)

Turns each regridded raw field into one index value per cell:

- **SPI** — 3-month rolling rainfall totals, a gamma fit per calendar month,
  converted to a z-score (`z = Φ⁻¹(H)`). Reuses the NDMC toolkit's
  `calculate_monthly_spi`.
- **SM** — the depth-weighted 0–100 cm root zone
  (`0.1·L1 + 0.3·L2 + 0.6·L3`).
- **EVI2** — QC-masked greenness, spliced VNP13A3 → VJ113A3 at the sensor-switch
  month.
- **ESI** — the ET/PET ratio from ERA5-Land (provisional formula, isolated in
  one function so an NDMC answer changes only that function).

Output: `working_data/index/{PARAM}/{param}_{region}_{YYYYMM}.nc`, variable
`index`. Note SPI comes out as a **z-score**; the percentile happens next.

## Stage 4 — Percentile (`STEP_0110_compute_inhouse_percentiles.py`)

Ranks each index value against the **frozen baseline** and writes the
percentile. This is the engine described in detail in
[](../concepts/03-percentiles-and-baselines.md): Gaussian `Φ(clip(z, ±3))` by
default; ESI/SM/EVI2 standardise against the baseline μ/σ, SPI passes through
with `μ=0, σ=1`.

- Reads the vintage `working_data/baseline/{param}_{region}_v{end_year}.nc`.
- `--rebuild-baseline --end-year YYYY` freezes a new vintage (the yearly roll).
- Output: **`output_data/STEP_0100_{PARAM}_pct_rank_{region}.nc`** — the contract
  everything downstream reads.

(combine-and-rank)=
## Stage 5 — Combine and rank

**`STEP_0301_CDI_weighted_sum.py`** blends the four percentile files with the
configured weights into `cdi_weighted_sum` (per cell, per month), skipping any
weight-0 input. Weights must total 1.0.

**`STEP_0302_rank_cdi_pooled.py`** (optional — only when `cdi_ranking` is
`pooled`) percent-ranks that blend against its own full record. Why it exists: a
weighted *average of percentiles is not itself a percentile* — averaging pulls
values toward the middle (the blend's spread is narrower than its inputs'), so
the D4/D3 thresholds would almost never fire. Ranking the blend restores a
uniform 0–1 scale, so the D-class cut-offs mean what they were designed to mean.
It pools **all months together** (not per calendar month), so N is the whole
record length, not 2–4 samples — the mistake that once published a whole country
as D4.

:::{note}
`STEP_0302`'s pooled rank and the D-class cut-offs are **Akvo's own** product
choices, not NDMC science. The resolution ceiling is 1/N (at ~168 months,
~0.6%), so D4 is only indicative on short records.
:::

## Stage 6 — Export rasters (`STEP_0303_export_ranking_data_rasters.py`)

Writes the GeoTIFFs the hub and GeoNode consume, for the CDI and each weighted
input:
`output_data/GeoTiffs/{PARAM}/STEP_0303_{PARAM}_pct_rank_{region}_{YYYYMM}.tif`.
It copies the percentile data straight through (no re-ranking) and tags each
file with a **product profile** — `cdi`, or `spi_only` when SPI is the sole
weighted input — so the hub can label a rainfall-only map correctly.

:::{warning}
`STEP_0303` reads the `STEP_0100` / `STEP_0301` / `STEP_0302` NetCDFs, so if you
re-run an earlier stage by hand you **must** re-run `STEP_0301 → 0302 → 0303`
too, or the exported tifs stay stale. This exact trap cost a day of debugging —
see {ref}`the stale-artifacts lesson <stale-artifacts>`.
:::

## Stage 7 — Push to the hub (`job_03`, `job_04`)

- **`job_03_upload_to_geonode`** uploads the rasters to GeoNode (category
  `cdi-raster-map`), when a GeoNode is configured.
- **`job_04_sync_to_portal`** reduces each raster to **per-administration
  values** (one D-class + value per admin unit, via the same zonal-statistics
  rule the hub uses) and pushes them to the hub's `/api/v1/rasters` endpoint,
  which creates the publication. This is what lets the hub populate maps
  **without** a live GeoNode download; when `GEONODE_URL` is unset the pipeline
  skips the upload entirely and the hub resolves the raster by its own id.

From here the web app takes over: a reviewer validates the publication and the
public frontend serves it.

## The STEP / script map

:::{list-table}
:header-rows: 1

* - Stage
  - Script
  - Reads
  - Writes
* - fetch
  - `fetch_raw.py` (job_01)
  - provider APIs
  - `input_data/raw/{PARAM}/…nc`
* - regrid
  - `regrid_raw.py`
  - `input_data/raw/`
  - `working_data/regrid/{PARAM}/…nc`
* - derive
  - `derive_indices.py`
  - `working_data/regrid/`
  - `working_data/index/{PARAM}/…nc`
* - percentile
  - `STEP_0110_…`
  - `working_data/index/` + `baseline/`
  - `output_data/STEP_0100_{PARAM}_pct_rank_{region}.nc`
* - combine
  - `STEP_0301_…`
  - `STEP_0100_*`
  - `STEP_0301_CDI_weighted_sum_{region}.nc`
* - pooled rank
  - `STEP_0302_…`
  - `STEP_0301_*`
  - `STEP_0302_CDI_pooled_rank_{region}.nc`
* - export
  - `STEP_0303_…`
  - `STEP_0100/0301/0302`
  - `output_data/GeoTiffs/{PARAM}/STEP_0303_*.tif`
* - upload / push
  - `job_03`, `job_04`
  - GeoTIFFs
  - GeoNode + hub `/api/v1/rasters`
:::

Commands for running each stage are in
[](../reference/running-the-pipeline.md).
