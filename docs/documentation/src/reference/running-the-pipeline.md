# Running the pipeline

A practical reference: where files live, what the config keys mean, and the
commands to run each stage by hand. For *what* each stage does, see
[](../pipeline/02-pipeline-walkthrough.md).

:::{important}
The pipeline runs **inside the `cdi` Docker container**. Run scripts with
`docker exec cdi …`, or set `PYTHON_VENV` to use a host virtualenv. In
production, Rundeck triggers the whole chain with
`docker exec cdi bash /app/src/background-jobs/job.sh`.
:::

## Directory map

```text
cdi/
├── config/
│   └── cdi_project_settings.json   # per-instance config (synced to .conf at run)
├── src/
│   ├── cdi-scripts/                # the scientific steps (STEP_0000 runs all)
│   │   ├── fetch_raw.py
│   │   ├── regrid_raw.py
│   │   ├── derive_indices.py
│   │   ├── STEP_0110_compute_inhouse_percentiles.py
│   │   ├── STEP_0301_CDI_weighted_sum.py
│   │   ├── STEP_0302_rank_cdi_pooled.py
│   │   ├── STEP_0303_export_ranking_data_rasters.py
│   │   └── libs/                   # config_reader, indices, percentiles, regrid, …
│   ├── background-jobs/            # job_01…job_04 shell wrappers, job.sh
│   └── validation/                 # compare_ndmc.py, notebook, ndmc_geotiffs/
├── input_data/raw/{PARAM}/         # fetched raw, native grid
├── working_data/
│   ├── regrid/{PARAM}/             # on the 0.05° grid
│   ├── index/{PARAM}/              # derived index (z-scores / ratios)
│   └── baseline/                   # frozen vintages {param}_{region}_v{year}.nc
└── output_data/
    ├── STEP_0100_{PARAM}_pct_rank_{region}.nc   # the percentile contract
    └── GeoTiffs/{PARAM}/STEP_0303_*.tif          # exported rasters
```

## Config keys that matter

In `cdi/config/cdi_project_settings.json` (the pipeline syncs JSON → `.conf`):

:::{list-table}
:header-rows: 1

* - Key
  - Meaning
* - `region_name`
  - country name; also the slug used in filenames.
* - `bounds`
  - `{n_lat, s_lat, w_lon, e_lon}`, snapped to 0.05° cell centres. `w_lon > e_lon`
    means the country crosses the antimeridian.
* - `baseline`
  - `{years, end_year}` — baseline length and the vintage end year.
* - `percentile`
  - `{method: gaussian|empirical, clip_sigma: 3, min_years: 10}`.
* - `cdi_parameters.weights`
  - per-input weights; must total 1.0; weight-0 inputs are skipped.
* - `cdi_parameters.names`
  - the NetCDF variable name per input (`spi_pct_rank`, …).
* - `cdi_ranking`
  - `pooled` runs `STEP_0302`; `none` exports the raw blend.
:::

:::{warning}
CDI **weights are seeded in several places** (the example config,
`change-cdi-weight.sh`, the Rundeck template, `configure.sh`, and the backend
template). Change them **together**, or an instance drifts out of sync. The
full procedure — when, why and how — is in
{ref}`Adjusting the CDI weights <adjusting-cdi-weights>`.
:::

## Run the whole chain

```bash
# everything, in order, inside the container (what Rundeck does):
docker exec cdi bash /app/src/background-jobs/job.sh all

# or just the scientific steps:
docker exec cdi python /app/src/cdi-scripts/STEP_0000_run_all.py
```

## Run one stage at a time

```bash
cd /app/src/cdi-scripts   # inside the cdi container

python fetch_raw.py   --param all                        # stage 1: fetch
python regrid_raw.py                                     # stage 2: regrid
python derive_indices.py --param all --from 2012-01 --to latest   # stage 3: derive
python STEP_0110_compute_inhouse_percentiles.py --param all --mode all   # stage 4: percentile
python STEP_0301_CDI_weighted_sum.py                     # stage 5a: blend
python STEP_0302_rank_cdi_pooled.py                      # stage 5b: pooled rank
python STEP_0303_export_ranking_data_rasters.py -m all   # stage 6: export tifs
```

:::{warning}
If you re-run **any** stage by hand, re-run everything **downstream** of it —
especially `STEP_0301 → 0302 → 0303` — or the exported GeoTIFFs stay stale and
validation reads yesterday's data. See
{ref}`the stale-artifacts lesson <stale-artifacts>`.
:::

## Roll the baseline forward (yearly)

```bash
python STEP_0110_compute_inhouse_percentiles.py --rebuild-baseline --end-year 2026
```

This writes a **new** vintage and never overwrites the old one. Published maps
record which vintage they used.

## Validate against NDMC

```bash
cd /app/src/validation
# compare the in-house output against the pinned NDMC reference
python compare_ndmc.py --region Eswatini --from 2012-01 --to latest \
    --methods gaussian,empirical
```

The notebook `compare_ndmc.ipynb` gives the human-readable direct CDI-vs-CDI
view with per-month PASS/FAIL and a trend. See [](../pipeline/03-validation.md).

## Onboarding a new country (outline)

1. Snap the country's GeoJSON boundary to 0.05° centres (the hub Step-2 wizard
   emits the `bounds` block, antimeridian included).
2. Set `region_name`, `bounds`, `weights` (drop inputs the country has no data
   for — SPI-only for atolls) in `cdi_project_settings.json`.
3. Provision `country.topojson` into `cdi/config/` for per-admin aggregation.
4. Fetch history, build the baseline, run the chain, and check coverage before
   publishing.
