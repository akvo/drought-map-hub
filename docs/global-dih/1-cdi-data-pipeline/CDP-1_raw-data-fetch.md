# Feature Design Document

## Feature: Raw data fetch adapters — CHIRPS, ERA5-Land, FLDAS, VIIRS (bbox subset at the source)

**Task ID**: CDP-1 (sub-task of [EPIC-2](cdi-inhouse-percentiles.md))
**Author**: Iwan Firmawan (with Claude)
**Date**: 2026-10-12
**Status**: Draft
**Repo affected**: `drought-map-hub` → `cdi/` (after the [CDP-0](CDP-0_port-eswatini-pipeline.md) port; file/line refs to existing code point at the `eswatini-droughtmap-hub-cdi` source until then)

---

## 1. Context & Problem Statement

```
Currently:
- job_01 crawls NDMC's directory listing and wgets ready-made percentile
  GeoTIFFs (utils.sh:308 check_and_create_download_log_ndmc).
- No raw source is fetched at all.
- The previous generation (akvo/drought-map-hub) did fetch raw data, and hit
  four problems:
    - it downloaded ~100 GB of global files to cut out one country;
    - it used GES DISC's on-prem OPeNDAP (hydro1), which now answers
      410 Service Retired;
    - its CHIRPS gap-fill only fetched the LAST missing month;
    - it passed the Earthdata password on the wget command line.

Goal:
- One Python entry point that fetches, for any bbox and month range, the raw
  monthly fields needed by the four CDI inputs.
- Each request is subset at the source, so we only transfer the country.
- Any missing month anywhere in a 40-year history is filled.
- Credentials never appear in argv or logs.
```

**Measured facts this design relies on:**

| Source | Access path | Measured |
|---|---|---|
| CHIRPS monthly | **Default is v3.0** (OQ-2, CDP-S): `data.chc.ucsb.edu/products/CHIRPS/v3.0/monthly/global/cogs/chirps-v3.0.YYYY.MM.cog`. The v2.0 COG (`…/CHIRPS/v2.0/global_monthly/cogs/chirps-v2.0.YYYY.MM.cog`) is what the access test below ran on; v3.0 uses the same `/vsicurl/` COG mechanism. | A windowed `/vsicurl/` read of Eswatini returns 44×44 cells directly (measured on v2.0, 2026-10-12). The 40 −9999 cells are Maputo Bay, which is ocean. No full download is needed. |
| FLDAS Noah global | Earthdata Cloud OPeNDAP, `opendap.earthdata.nasa.gov/collections/C1563089663-GES_DISC/granules/FLDAS_NOAH01_C_GL_M.001:FLDAS_NOAH01_C_GL_M.AYYYYMM.001.nc.dap.nc4?dap4.ce=…` | A 2-variable bbox subset is **45 KB** per month (2026-09-30). The on-prem `hydro1` server returns **410**. |
| ERA5-Land monthly | CDS `reanalysis-era5-land-monthly-means`, `area=[N,W,S,E]` | The hub already uses `cdsapi` with `ECMWF_API_KEY`. The **ERA5-Land licence is not accepted yet.** |
| VIIRS EVI2 | LP DAAC Cloud: VNP13A3.002 (Suomi-NPP, **ends 1 Nov 2026**), then VJ113A3.002 (NOAA-20, from 2018) | Earthdata login returned 206 with real HDF5. Eswatini fits in one tile, h20v11, at 27.6 MB per month. |

---

## 2. Requirements

### User Acceptance Criteria
- [ ] An operator can run `python fetch_raw.py --param spi --from 1986-01 --to 2026-09` for the configured bbox and get one file per month.
- [ ] Running the same command again downloads nothing if every month is already on disk.
- [ ] Deleting any single month in the middle of the history and re-running fetches exactly that month.

### Technical Acceptance Criteria
- [ ] CHIRPS, FLDAS and ERA5-Land are fetched as **bbox subsets at the source**, with no global files.
- [ ] VIIRS is fetched by tile: **every** sinusoidal tile covering the bbox is pulled, only the EVI2 and QC layers are kept, and the tiles are georeferenced from their `hHHvVV` id and mosaicked onto one ~1 km lat/lon grid (a single tile rarely covers a whole country). Raw tiles are deleted after extraction. **— implemented + validated ahead during CDP-2 (`fetch_viirs`/`_mosaic_sinusoidal_tiles`; CDP-2 OQ-3).**
- [ ] The bbox is padded by 0.5° on each side so that CDP-2's regridding has neighbours at the edges.
- [ ] Writes are atomic: download to `*.tmp`, validate it opens, then rename.
- [ ] Failed requests retry 3 times with exponential backoff. A month that still fails for a real reason (network/auth/corrupt) is listed in the run summary and the run exits non-zero. A month the provider has not published yet (a trailing-edge 404 / empty search) is reported as a skip, not a failure (D-9).
- [ ] The EVI2 sensor is chosen by date: VNP13A3 up to and including 2026-10, and VJ113A3 after that. For the 2018-01 → 2026-10 overlap, **both** sensors are fetched so CDP-3 can measure the bias between them.
- [ ] A bbox that crosses the antimeridian (`w_lon > e_lon`, e.g. Fiji) is split into two requests and joined. This uses CDP-2's `split_bounds()`.
- [ ] A full 40-year Eswatini fetch of SPI, SM and ESI, plus 14 years of EVI2, transfers less than 6 GB, nearly all of it VIIRS tiles.

---

## 3. Data Model Changes

There are no hub database changes. These are the file and config contracts.

### Source configuration — environment variables (see D-6)

Source endpoints, datasets and variables are **environment variables**, canonical values committed in `env.example` (D-6), not a JSON block. The shape below is a *readable description of the fields each provider needs*, not a file that is read:

```
# CHIRPS (SPI) — v3.0 default (OQ-2)
CHIRPS_URL_TEMPLATE  .../CHIRPS/{version}/monthly/global/cogs/chirps-{version}.{year}.{month:02d}.cog
CHIRPS_VERSION       v3.0
# FLDAS (SM) — OPeNDAP, vars SoilMoi 0-10 / 10-40 / 40-100 cm
FLDAS_URL_TEMPLATE   .../FLDAS_NOAH01_C_GL_M.001:...{granule}.dap.nc4?dap4.ce={ce}
# ERA5-Land (ESI) — CDS; ECMWF_API_URL already exists
ECMWF_API_URL        https://cds.climate.copernicus.eu/api
ERA5_DATASET         reanalysis-era5-land-monthly-means
ERA5_VARIABLES       total_evaporation,potential_evaporation
# VIIRS (EVI2) — CMR search endpoint; the two-sensor VNP13A3→VJ113A3 cutover rule is in code (D-6)
VIIRS_CMR_URL        https://cmr.earthdata.nasa.gov/search/granules.json
```

### New files

```
input_data/raw/{SPI,SM,ESI,EVI2}/{param}_{region}_{YYYYMM}[_{sensor}].nc
    native grid, bbox + 0.5° margin
    attrs: source_product, source_granule, fetched_at, bbox
input_data/raw/fetch_log.json
    per param: months present, last run, failures
```

### Migration Strategy

```
- Additive only: fetch writes under `input_data/raw/` only. The old NDMC inputs dir (`input_data/{ESI,EVI2,SPI,SM}/*.tif`) is no longer produced; CDP-5's validation harness (`cdi/src/validation/`) manages its own NDMC reference files.
- Rollback: delete input_data/raw/.
```

---

## 4. API Contract

### CLI

```bash
python cdi/src/cdi-scripts/fetch_raw.py --param {spi|sm|esi|evi2|all} \
       --from YYYY-MM --to YYYY-MM [--force] [--dry-run]
# exit 0 = every month present or not-yet-published (skipped); exit 1 = a real failure (listed)
```

### Provider functions (one module, a plain dict, no registry class)

```python
# Per-month providers — signature (year, month, bounds, out, sensor=None) -> Path.
PROVIDERS = {
    "chirps":  fetch_chirps,   # SPI  — rasterio /vsicurl/ windowed read
    "opendap": fetch_fldas,    # SM   — DAP4 index-range constraint (incl. /X,/Y coord arrays)
    "lpdaac":  fetch_viirs,    # EVI2 — CMR granule search (bbox+temporal) → all tiles → mosaic
}
PARAM_PROVIDER = {"spi": "chirps", "sm": "opendap", "evi2": "lpdaac"}

# ESI is NOT in the per-month dict: CDS batches a whole year per request (D-3),
# so it has its own signature and fetch_raw.py routes it separately.
def fetch_era5land_year(year: int, months: list[int], bounds: Bounds,
                        raw_dir: Path, region: str) -> list[Path]: ...
```

---

## 5. Decision Log

### D-1: Subset at the source, never download global files
**Options**:
1. Download global files and clip locally, as generation 1 did.
2. Subset at the source with COG windows, OPeNDAP or the CDS `area` parameter.

**Decision**: 2. VIIRS is the exception: every tile covering the bbox is fetched, pruned to the EVI2 and QC layers, and mosaicked (CDP-2 OQ-3).

**Rationale**:
- Measured: 45 KB per month (FLDAS) vs ~121 MB per global file.
- CHIRPS needs no download at all.
- This removes the ~100 GB disk problem of generation 1.

**Impact**: the pipeline VM needs very little disk. A country's 40-year history becomes realistic.

### D-2: Python `requests` + temporary netrc instead of shell `wget`
**Decision**: all four providers are Python. Earthdata auth writes a mode-600 netrc and a cookie jar to a temp directory, both deleted at exit.

**Rationale**:
- Generation 1 passed `wget --user --password` on the command line, where `ps` exposes it.
- `requests` is already a dependency of `background-job`.

### D-3: One CDS request per year, not per month
**Rationale**: the CDS queues every request, so 12× fewer requests means far less waiting. A year of ERA5-Land monthly means over one country is small.

### D-4: Fetch both VIIRS sensors during their overlap
**Rationale**:
- VNP13A3 stops on 1 Nov 2026.
- The EVI2 baseline (2012 →) must splice onto VJ113A3. Without the 2018–2026 overlap there is no way to measure a sensor bias.

### D-5: Fetch is a Python tool invoked by a thin shell job, not a pure shell script
**Options**:
1. A pure shell script, as the legacy NDMC download job was.
2. A Python CLI (`cdi-scripts/fetch_raw.py`) called by a thin shell wrapper (`background-jobs/job_01_fetch-raw.sh`), the way `job_02_run_cdi.sh` calls `STEP_0000`.

**Decision**: 2. The shell job orchestrates (activate env → run the tool); the fetch itself is Python.

**Rationale**:
- The legacy NDMC download was pure shell only because NDMC serving is a dumb HTTP download of ready-made `.tif`s. In-house fetch is not dumb: **3 of 4 providers need Python/GDAL libraries** — `cdsapi` for CDS ERA5-Land (the hub already pins `cdsapi==0.7.7`; there is no clean shell equivalent for its queue/poll/retrieve), a windowed `/vsicurl/` COG read for CHIRPS, a DAP4 index-range constraint for FLDAS, and HDF5 layer extraction for VIIRS. A shell version would be curl + `gdal_translate` glue reimplementing what `cdsapi` and `rasterio` already do — and CDP-S already wrote and proved the CHIRPS + ERA5-Land fetch in Python.
- **Security (= D-2).** Generation 1 fetched in shell with `wget --user --password`, leaking the Earthdata password on the command line (visible in `ps`). The move to Python + a mode-600 netrc was the fix. A shell fetch reopens that.
- **File organisation.** This keeps every shell script in `background-jobs/` and every Python file in `cdi-scripts/`, matching the `job_02_run_cdi.sh → STEP_0000` split (shell orchestrates, Python computes).

**Impact**:
- New shell wrapper `background-jobs/job_01_fetch-raw.sh` — fetch is the first acquisition step, so with the NDMC download gone the jobs renumber to `job_01_fetch-raw` → `job_02_run_cdi` → `job_03_upload_to_geonode` → `job_04_sync_to_portal`. It activates the Python env and runs `fetch_raw.py`, exactly like `job_02_run_cdi.sh`.
- `job.sh` calls `job_01_fetch-raw.sh` as its sole acquisition step, in place of the old NDMC download — for every region (D-8).
- Note for naming: `fetch_raw.py` is **not** a `STEP_NNNN` script — those are the no-argument, network-free compute steps that `STEP_0000` runs inline (the CDP-3 derivations). Fetch is the acquisition layer — the in-house replacement for the old NDMC download.

### D-6: Source config is env-based, with the VIIRS sensor rule in code
**Options**:
1. A JSON config file (e.g. `cdi_sources.json`) read by `config_reader`.
2. Environment variables, the way `DOWNLOAD_NDMC_BASE_URL` and `ECMWF_API_KEY` already work.

**Decision**: 2 — env. Each source's endpoint, dataset/product and variables are environment variables; **`env.example` is the committed source of truth** for the canonical values, and the code reads them as `os.environ.get("NAME", DEFAULT)` so a deployment can override but rarely needs to. Secrets (`ECMWF_API_KEY`, `EARTHDATA_USERNAME/PASSWORD`) stay env-only and are referenced by name, never printed. **The one exception is VIIRS**: only its endpoint template + `EARTHDATA_*` go to env; the two-sensor, date-ranged selection stays in code.

**Rationale**:
- **Consistency + simplicity.** Env is already the pattern (NDMC base URL, CDS key), it needs no new file and no `config_reader` change, and it is a clean 12-factor layout.
- **"One place" when a URL changes.** Endpoints are identical for every country, so they are *not* per-instance values. Keeping the canonical values in the committed `env.example` (plus the code default) means a provider URL change (CHC moved the CHIRPS path, GES DISC retired `hydro1`) is **one commit**, inherited by every deployment — not an edit of N client `.env` files. A per-instance file would have reintroduced exactly that pain.
- **Why VIIRS is the exception.** The other three providers are "an endpoint plus a couple of scalars" — a natural fit for `KEY=value`. VIIRS is not a scalar: it is two products with a **dated cutover** (VNP13A3 until 2026-10, VJ113A3 from 2018; D-4) and NASA's successor lineage still moves (VJ213A3 was NASA's first-choice successor, [EPIC-2](cdi-inhouse-percentiles.md) §1.2). Expressing a date-ranged, two-sensor rule as a flat env string is a mini-DSL; and switching sensors already requires code anyway (measuring the new inter-sensor bias offset, CDP-3). So the **endpoint** is env, the **sensor-for-date-range rule** is code. The deciding factor is structure, not how often the value changes.

**Impact**:
- `env.example` gains the in-house source vars (e.g. `CHIRPS_URL_TEMPLATE`, `CHIRPS_VERSION`, `FLDAS_URL_TEMPLATE`, `ERA5_DATASET`, `ERA5_VARIABLES`, `VIIRS_CMR_URL`) alongside the existing `DOWNLOAD_NDMC_*` and `ECMWF_*` (the CDS endpoint reuses the existing `ECMWF_API_URL`, not a new var). `EARTHDATA_USERNAME/PASSWORD` are added (CDP-1 §7).
- The §3 `sources` block below, sketched as JSON, is **superseded by these env vars** — it remains only as a readable description of the fields each provider needs.
- **Remove a layer** = set its weight to `0` in `cdi_project_settings.conf` ([EPIC-2 D-7](cdi-inhouse-percentiles.md#5-decision-log)), not by deleting a URL.
- **Allow-list (§8) is derived from the configured endpoints**: the resolved (post-redirect) host must match a configured provider host, plus the LP DAAC delivery CDN (`*.cloudfront.net`) that an authenticated Earthdata download redirects to; a redirect to any other host is refused. One source of truth, no SSRF hole.

### D-7: Fetch is idempotent and resumable at month granularity, not within a file
**Decision**: a run resumes by **skipping months already on disk and fetching only the missing ones**. There is no byte-level (HTTP range) resume inside a single file — a partial download is discarded and that month is re-fetched whole.

**Rationale**:
- **Month-level resume is the one that matters.** A 40-year backfill is thousands of monthly files; if a run dies at month 300 of 480, re-running must pick up at 301, not restart. That is covered by gap detection (UAC, §2) + the `fetch_log.json` state file.
- **Atomic writes make resume safe.** Download to `*.tmp`, validate it opens, then rename (D-1/§2). A run killed mid-write never leaves a half-file that looks complete, and a stale `*.tmp` is simply ignored/overwritten on the next run, so no cleanup step is needed.
- **Failures are explicit, not silent.** Each month retries 3× with exponential backoff; months that still fail for a real reason are listed in the run summary and the run exits non-zero, so the operator knows exactly what to re-run. Months the provider has not published yet are skipped, not failed (D-9).
- **Within-file byte resume is not worth it.** The files are tiny — CHIRPS is a windowed read, FLDAS ~45 KB, ERA5-Land ~35 KB; the largest is a VIIRS tile (~27 MB), still cheap to redo. HTTP range resume would add complexity and per-provider edge cases for no real gain.

**Impact**:
- The CLI checks for a present, openable file (`missing_months()`) before fetching, and every provider writes atomically.
- No partial-file or `.tmp`-cleanup logic is required beyond the atomic rename.
- A re-run after a crash, or after deleting specific months, converges to a complete history with no `--force` needed (`--force` only overrides the skip to re-fetch present months).

### D-8: No NDMC data mode — the pipeline is generic (in-house) for every region
**Options**:
1. A runtime `percentile_source` switch (`ndmc` | `inhouse`): download NDMC's ready-made maps, or fetch raw and derive percentiles in-house.
2. One generic path: always fetch raw and derive percentiles in-house; NDMC is not a data source.

**Decision**: 2. `job.sh` always runs `job_01_fetch-raw.sh`. There is no `PERCENTILE_SOURCE` toggle.

**Rationale**:
- **NDMC covers Southern Africa only.** Its published percentile maps do not exist for other regions, so a global DIH deployment — the whole point of EPIC-2 — cannot depend on them. On day one a region may be anywhere; the in-house path is the only one that works everywhere, which makes it *the* path, not a mode.
- **A toggle defaulting to `ndmc` is the wrong default for a global product** and adds a dead branch every non-Southern-Africa instance must avoid. Deleting it is less code (removed the `PERCENTILE_SOURCE` block and its per-layer weight pre-compute from `job.sh`).
- **NDMC keeps exactly one role: a validation reference.** [CDP-5](CDP-5_eswatini-validation.md) downloads NDMC's *published* Eswatini files to compare in-house output against them. That fetch lives in the CDP-5 self-validation harness (`cdi/src/validation/`, a sibling of `background-jobs/` and `cdi-scripts/`); the old `job_01_check-dataset.sh` is deleted so the pipeline holds zero NDMC code.

**Impact**:
- `job.sh` acquisition is a single `fetch_raw_data "$MODE"`; the NDMC download branch and the `weight_*` pre-compute are gone (weight gating lives inside `fetch_raw_data`). With the old NDMC job removed, the remaining jobs renumber to `job_01_fetch-raw` … `job_04_sync_to_portal`.
- [CDP-6](CDP-6_pipeline-integration.md) no longer "formalises a switch" — the pipeline carries no NDMC download at all; NDMC-reference fetching belongs to the CDP-5 harness in `cdi/src/validation/`.
- Supersedes the earlier `PERCENTILE_SOURCE` framing in D-5's Impact.

### D-9: A month the provider has not published yet is a skip, not a failure
**Options**:
1. Any month that does not download is a failure (retry, list, exit 1).
2. Distinguish "the provider has no data for this month yet" from a real error, and treat the former as a skip.

**Decision**: 2. When a source legitimately has no data for a requested month — a trailing-edge 404 (CHIRPS COG) or an empty CMR search (VIIRS) — the adapter raises a `SourceNotAvailable` sentinel that `fetch_raw.py` reports as a warned **skip**: not retried, not counted as a failure, no non-zero exit. Real errors (network, auth, corrupt data) are unchanged — retried, listed, exit 1.

**Rationale**:
- In `recent` mode the requested window runs to the current month, but the newest 1–2 months are usually unpublished (CHIRPS v3 and VIIRS both lag), so treating that as a failure made every routine run exit 1.
- ERA5-Land already behaved this way — CDS simply returns the months it has — so this aligns the other sources with it.

**Impact**:
- `job.sh` no longer reports "raw fetch had failures" for a routine trailing-edge gap; downstream steps run on whatever months are present (STEP_0100 already tolerates missing months).
- Added during implementation and validated on a live Namibia run (all four indices fetched, derived, uploaded and synced; the only skips were the current/next unpublished months).

---

## Implementation steps

1. Add the in-house source vars to `env.example` (D-6): `CHIRPS_URL_TEMPLATE`/`CHIRPS_VERSION`, `FLDAS_URL_TEMPLATE`, `ERA5_DATASET`/`ERA5_VARIABLES` (CDS endpoint reuses `ECMWF_API_URL`), `VIIRS_CMR_URL`, plus `EARTHDATA_USERNAME/PASSWORD`. → verify: code reads each via `os.environ.get(NAME, DEFAULT)`; no existing pipeline files are overwritten.
2. Implement the provider functions in one module: a plain `PROVIDERS` dict for the three per-month providers (`chirps`/`opendap`/`lpdaac`) plus `fetch_era5land_year()` for ESI (year-batched, D-3); the VIIRS sensor-for-date-range cutover lives in code (D-6). → verify: unit test each provider against a mocked response writes a `.nc` with bbox + 0.5° margin and the required attrs.
3. `fetch_raw.py` CLI (`--param/--from/--to/--force/--dry-run`), writing `input_data/raw/{PARAM}/…` + `fetch_log.json`, idempotent + month-resumable with atomic writes (D-7). → verify: `--dry-run` lists months; a re-run skips present months and fetches only missing ones; exit 1 on a real failure (listed), while a not-yet-published month is skipped (D-9).
4. ERA5-Land one request per **year**; VIIRS fetches both sensors during overlap. → verify: a 2-year ESI fetch issues 2 CDS requests; a VIIRS overlap month pulls both VNP13A3 + VJ113A3.
5. Shell wrapper `background-jobs/job_01_fetch-raw.sh` (D-5): activate the Python env and run `fetch_raw.py`, like `job_02_run_cdi.sh`; wire `job.sh` to call it as the sole acquisition step, replacing the old NDMC download (D-8). → verify: `job.sh` runs the raw fetch for any configured region; no NDMC download in the run path.

---

## 6. Type/Constant Mappings

| CDI input | Provider | Product | Variables fetched | History |
|---|---|---|---|---|
| SPI | `chirps` | CHIRPS v3.0 monthly COG (OQ-2) | precip (mm) | 1981 → |
| SM | `opendap` | FLDAS_NOAH01_C_GL_M.001 | SoilMoi 0–10, 10–40, 40–100 cm | 1982 → |
| ESI | `cds` (year-batched, D-3) | ERA5-Land monthly means | total_evaporation, potential_evaporation | 1950 → |
| EVI2 | `lpdaac` | VNP13A3.002 → VJ113A3.002 | `1 km monthly EVI2` + pixel reliability | 2012 → / 2018 → |

---

## 7. Compatibility & Migration

### Backward Compatibility
- [ ] The NDMC download (`job_01_check-dataset.sh`) is deleted from the pipeline (D-8). NDMC's published reference files are downloaded by the [CDP-5](CDP-5_eswatini-validation.md) self-validation harness in `cdi/src/validation/`, which owns that code.
- [ ] `ECMWF_API_KEY`, `EARTHDATA_USERNAME` and `EARTHDATA_PASSWORD` are added to the pipeline's `env.example`. Today they exist only in the hub's `.env`.
- [ ] `cdsapi` is added to `cdi-scripts/requirements.txt`. No other new dependency is needed.

### Seeder/CLI Compatibility
- [ ] New CLI: `fetch_raw.py` (Python, in `cdi-scripts/`), invoked by a thin shell wrapper `background-jobs/job_01_fetch-raw.sh` (D-5). `job.sh` calls `job_01_fetch-raw.sh` as its sole acquisition step for every region (D-8).

---

## 8. Security Considerations

- [ ] Credentials come from the environment only. The netrc is mode 600 in a temp dir, removed in a `finally` block.
- [ ] They are never passed on argv and never logged. `cdsapi` logging is muted, as in the hub's `fetch_agera5_observations`.
- [ ] Hosts are allow-listed, **derived from the configured source endpoints** (D-6): the resolved (post-redirect) host of every fetch must match the host of its configured URL. With today's endpoints that set is `data.chc.ucsb.edu`, `opendap.earthdata.nasa.gov`, `data.lpdaac.earthdatacloud.nasa.gov`, `cmr.earthdata.nasa.gov`, `urs.earthdata.nasa.gov`, `cds.climate.copernicus.eu`, plus the LP DAAC delivery CDN `*.cloudfront.net` that the authenticated VIIRS download redirects to (no credentials are sent there — the netrc is scoped to `urs.earthdata.nasa.gov`). Redirects to any other host are refused.

---

## 9. Testing Strategy

| Test Type | Coverage |
|---|---|
| Unit | Missing-month detection (gaps at the start, middle and end); bbox padding; antimeridian split; sensor selection by date; atomic write leaves no partial file on failure. HTTP is mocked by monkeypatching `requests.Session`. |
| Integration | One month per provider against a tiny fixture bbox, marked `@pytest.mark.network`. These run locally but are skipped in CI. |
| Manual | A full Eswatini fetch 1986 → 2026. Record transfer size and duration in the PR. |

---

## 10. Open Questions

- [ ] **OQ-1**: ERA5 or ERA5-Land? ERA5-Land `pev` is pan evaporation since Nov 2021. **— PENDING: NDMC to confirm ERA5 vs ERA5-Land; working default: ERA5-Land.**
- [x] **OQ-2**: CHIRPS-2.0 or 3.0? The hub's normals are on 2.0. **— RESOLVED 2026-12-07 (CDP-S A/B, not NDMC): fetch CHIRPS v3.0.** The spike ran in-house SPI as a v2.0-vs-v3.0 A/B against NDMC's published `chirps_spi_3mn`: v3.0 matches, v2.0 does not (rolling baseline; median SPI r **0.58 → 0.96**; drought-month D-class same-class **50% → 89%**; dry-season bias **+14.7 → −4.4 pp**). NDMC's `chirps_spi_3mn` is built on v3.0. Adapter default changes to v3.0; **the hub's CHIRPS normals must move to v3.0 in the same change** (= [EPIC-2 OQ-6](cdi-inhouse-percentiles.md#10-open-questions)). Evidence: [CDP-S](CDP-S_sources-math-spike.md) → [spike REPORT §SPI](../../../spike/REPORT.md).
- [x] **OQ-3**: Who accepts the ERA5-Land licence on the CDS account behind `ECMWF_API_KEY`? **— RESOLVED 2026-10-12: Iwan accepts the licence now, on the CDS account behind `ECMWF_API_KEY`.**
- [x] **OQ-4**: Should VIIRS use OPeNDAP subsetting instead of tile download? The research agent saw an OPeNDAP link on the collection, but it is untested. **— RESOLVED 2026-10-12 (default): use tile download; revisit OPeNDAP subsetting in the spike only if tiles prove too heavy.**

---

## 11. References

- Parent design: [EPIC-2](cdi-inhouse-percentiles.md) section 1.2, section 4.2
- GES DISC OPeNDAP retirement: https://disc.gsfc.nasa.gov/information/tools?title=OPeNDAP%20In%20The%20Cloud
- Suomi-NPP end of delivery: https://www.earthdata.nasa.gov/data/alerts-outages/suomi-npp-data-product-delivery-cease-november-1-2026
- Prior art: `akvo/drought-map-hub` `cdi/src/background-jobs/` (`job_00_login.sh`, `utils.sh`), including its pitfalls

---

## Approval

| Role | Name | Date | Status |
|------|------|------|--------|
| Developer | Iwan Firmawan | 2026-12-10 | ✅ Approved |
| Tech Lead | | | |
| Product | | | |
