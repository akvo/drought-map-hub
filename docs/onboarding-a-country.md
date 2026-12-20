# Onboarding a country

How to stand up the in-house CDI pipeline for a new country. It takes hours, not
a code change (CDP-6). Everything after the per-country config is shared code.

> The pipeline derives percentiles **in-house for every region** (CDP-6 D-1).
> There is no NDMC mode and no `percentile_source` switch. NDMC's published maps
> (Southern Africa only) are a validation reference, fetched by the CDP-5
> harness in `cdi/src/validation/`, never by the pipeline.

## 1. Snap the bounds

Use the hub's **Step 2 onboarding wizard**: upload the country's boundary
GeoJSON and it emits the `bounds` block (`n_lat`/`s_lat`/`w_lon`/`e_lon`) snapped
to the 0.05° grid, including the antimeridian case (`w_lon > e_lon`, e.g. Fiji;
CDP-2). Copy that block into `cdi/config/cdi_project_settings.json`.

## 2. Set region, bounds and weights

`cdi/config/cdi_project_settings.json` (the instance config `job.sh` syncs to
`cdi_project_settings.conf`):

```json
{
  "region_name": "Fiji",
  "bounds": { "n_lat": -12.425, "s_lat": -20.975, "w_lon": 176.875, "e_lon": -178.225 },
  "cdi_ranking": "pooled",
  "cdi_parameters": {
    "names":   { "esi": "esi_pct_rank", "evi2": "evi2_pct_rank", "spi": "spi_pct_rank", "sm": "sm_pct_rank" },
    "weights": { "esi": 0.3, "evi2": 0.3, "spi": 0.3, "sm": 0.1 }
  }
}
```

`derivation`, `baseline` and `percentile` are optional — the pipeline defaults
them (40-year baseline ending the latest fetched year, gaussian method,
`min_years` 10, SPI-3 gamma, RootZone2 SM weights). Override any block only to
change NDMC's answers; see `libs/config_reader.py` `_BLOCK_DEFAULTS`.

**Atoll / small-island states (EPIC-2 D-7): set SPI-only weights.** With no
long ESI/EVI2/SM baseline available, those indices rank to nodata under the
10-year floor, so a Combined indicator would be mostly empty. Set
`weights` to `{ "spi": 1.0, "esi": 0, "evi2": 0, "sm": 0 }`; the export then tags
the GeoTIFF `product: "spi_only"` (a rainfall index, not a CDI) and the hub
labels it accordingly.

## 3. Credentials

`cdi/.env` (gitignored, never committed):

```bash
EARTHDATA_USERNAME=...      # VIIRS (EVI2) + FLDAS (SM) via Earthdata
EARTHDATA_PASSWORD=...
ECMWF_API_URL=https://cds.climate.copernicus.eu/api
ECMWF_API_KEY=...          # ERA5-Land (ESI) via CDS
```

CHIRPS (SPI) needs no credentials. An SPI-only country needs none at all.

## 4. Fetch the raw history

```bash
docker exec cdi sh -lc 'cd /app/src/background-jobs && \
  python ../cdi-scripts/fetch_raw.py --param all --from <start> --to <latest>'
```

`<start>` is the baseline window start (SPI/ESI/SM ~40 years back, EVI2 from
2012). Idempotent and resumable: a re-run fetches only missing months. ESI goes
through the CDS queue, so budget hours, not minutes.

## 5. Freeze the baseline

```bash
docker exec cdi bash /app/src/background-jobs/job.sh rebuild-baseline <last-full-year>
```

Writes a frozen vintage under `working_data/baseline/`. A published month never
re-ranks when later months arrive; a roll-forward is a deliberate, approved act.

## 6. Run the pipeline

```bash
docker exec cdi bash /app/src/background-jobs/job.sh all      # full history
docker exec cdi bash /app/src/background-jobs/job.sh recent   # last ~1 year
```

Add `--refresh` (anywhere in the args) to re-pull the hub config before the run,
e.g. `job.sh all --refresh`. Without it the run uses the config already on disk
— see [section 8](#8-point-the-instance-at-its-hub).

`job.sh` runs fetch → regrid (CDP-2) → derive (CDP-3) → percentiles
(STEP_0110/CDP-4) → weighted sum (0301) → pooled rank (0302) → export (0303) →
GeoNode upload → hub sync. Only `output_data/` is rebuilt each run; the
`input_data/raw/` and `working_data/{regrid,index,baseline}/` caches persist.

## 7. Check the GeoNode categories

Confirm the rasters landed in GeoNode under the expected category
(`cdi-raster-map`). For an antimeridian country, confirm the layer renders
across the dateline in GeoServer/Leaflet (GeoNode accepts an x-origin above 180°
at ingestion; CDP-2 OQ-1).

## 8. Point the instance at its hub

```bash
# cdi/.env — both required. job.sh uses them to PULL the config + topojson
# from the hub config API on demand (`job.sh --refresh`, section 4.1, replacing
# the post-installation.sh cp in a k8s/split deploy) AND for
# job_04_sync_to_portal.sh to PUSH publications. Unset = pull skipped (config
# read from disk), push skipped. A non-2xx/empty pull aborts the run.
DROUGHTMAP_HUB_URL=https://<country>.<hub-domain>
DROUGHTMAP_HUB_API_KEY=...
```

The config rarely changes, so the pull is **on demand**, not every run: pass
`--refresh` once on first setup and again after any config/bounds/weights/theme
change in the hub wizard. Schedule the normal monthly Rundeck run **without**
`--refresh` so it reuses the on-disk config and never re-pulls needlessly. The
JSON→`.conf` sync still runs each time but only rewrites when the file actually
changed.

In a co-located docker-compose dev run you can leave these unset: the pipeline
uses the config files `post-installation.sh` copied into `cdi/config/`.
