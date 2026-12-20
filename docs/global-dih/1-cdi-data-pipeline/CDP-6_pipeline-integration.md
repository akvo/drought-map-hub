# Feature Design Document

## Feature: Pipeline integration — in-house percentiles, scheduling, new-country onboarding, dead-code removal

**Task ID**: CDP-6 (sub-task of [EPIC-2](cdi-inhouse-percentiles.md))
**Author**: Iwan Firmawan (with Claude)
**Date**: 2026-10-12
**Status**: Core wiring implemented (2026-12-15). The Eswatini production cutover still waits on CDP-5 + partner sign-off (D-2).
**Repo affected**: `drought-map-hub` → `cdi/` (after the [CDP-0](CDP-0_port-eswatini-pipeline.md) port; file/line refs to existing code point at the `eswatini-droughtmap-hub-cdi` source until then)

> **Implemented 2026-12-15** — the in-house chain is now the only path:
> - `STEP_0000_execute_all_steps.py` runs regrid (CDP-2) → derive (CDP-3) → STEP_0110 (CDP-4) → 0301 → 0302 → 0303; the NDMC-GeoTIFF `STEP_0100` ingest is no longer called (the script is kept for the CDP-5 Southern-Africa reference path and its integration test).
> - `job.sh rebuild-baseline <year>` added (manual vintage roll-forward).
> - `cleanup_output_data` already rebuilt only `output_data/`, so the `input_data/raw/` and `working_data/{regrid,index,baseline}/` caches persist — no change needed.
> - Dead code removed: `STEP_0104`, `STEP_0204`, `libs/subgrid_calculations.py`, `libs/hdf_functions.py`, `libs/statistics_operations.py` (incl. `rank_parameter`, superseded by CDP-4). All were unreferenced by the live or new chain and by the tests.
> - Product profile: `STEP_0303` tags each GeoTIFF `product: spi_only|cdi` (D-7).
> - Onboarding runbook written: [docs/onboarding-a-country.md](../../../onboarding-a-country.md).
> - `working_data/{regrid,index,baseline}/.gitignore` keep the dirs, ignore generated files.
>
> **Deferred:** the NDMC crawl helpers in `utils.sh` (`check_and_create_download_log_ndmc`, `DOWNLOAD_NDMC_*`) are now unreferenced by `job.sh` but left in place as harmless dead shell (lift to `cdi/src/validation/` or delete in a later cleanup); no `FinalMapOutput-*` / `h4toh5convert` binaries remain to remove.

---

> **Multi-tenancy (WS-3):** the `job.sh` integration here is **reworked** by [MT-11](../3-multi-tenancy/MT-11_central-pipeline.md): instead of one country's `cdi_project_settings.conf` on disk, `job.sh` reads the active tenants + per-tenant config from a hub API and loops over them with per-tenant failure isolation + bounded parallelism, writing to `/app/data/<subdomain>/`. The onboarding runbook below becomes the **self-service** flow ([MT-6](../3-multi-tenancy/MT-6_self-service-onboarding.md)) + auto-discovery. Standalone deploy = the `default` tenant.

## 1. Context & Problem Statement

```
Currently (live production chain, STEP_0000):
  job.sh → job_01 (NDMC download) → STEP_0100 → 0301 → 0302 → 0303
         → upload_to_geonode → sync to hub

- job.sh greps weights from the config (get_weight_from_config, line 34), and
  skips the download for any weight-0 input.
- cleanup_output_data (utils.sh:374) deletes every output_data/*.nc and
  GeoTiffs/*.tif on each run, so everything is recomputed every time.
- Dead code remains:
    STEP_0104 / STEP_0204 (KeyError on removed config keys),
    libs/hdf_functions.py, libs/h4toh5convert(.exe),
    FinalMapOutput-*-ESRI.py (arcpy, hard-coded 'eSwatini').
- Onboarding a new country is undocumented: bounds, region name, weights,
  credentials.

Goal:
- The pipeline derives in-house percentiles for EVERY region (CDP-1 D-8); there
  is no NDMC mode. Everything after STEP_0100 is shared and unchanged. NDMC-
  reference fetching lives in the CDP-5 self-validation harness
  (`cdi/src/validation/`); the pipeline holds zero NDMC code.
- In-house runs are incremental and cheap: fetch only missing months, rank only
  new months, rebuild the baseline once a year on purpose.
- Onboarding a new country is a written runbook that takes hours, not a code
  change.
- The dead code is deleted.
```

---

## 2. Requirements

### User Acceptance Criteria
- [x] A fresh deployment for any region runs the in-house chain end to end from its `cdi_project_settings.conf`, with no code edits and no NDMC dependency. *(Validated by the [CDP-5](CDP-5_eswatini-validation.md) PASS; chain is config-driven, no `percentile_source`.)*
- [ ] Moving Eswatini production from NDMC's published maps to in-house values is a **one-time, announced cutover**, gated on the [CDP-5](CDP-5_eswatini-validation.md) PASS and partner sign-off. Rollback is redeploying the previous (NDMC-based) release — not a config flip.
- [ ] A new country can be onboarded by following `docs/onboarding-a-country.md`, with no code edits.
- [ ] A monthly in-house run for one country finishes in under 30 minutes, excluding CDS queue time.

### Technical Acceptance Criteria
- [x] The in-house chain is the **only** path (D-8): CDP-1 `fetch_raw` → CDP-2 regrid → CDP-3 derive → CDP-4 STEP_0110, writing `STEP_0100_*_pct_rank_{region}.nc`; then 0301 → 0303 run unchanged. There is no `percentile_source` key.
- [x] The pipeline holds no NDMC download (D-8): `job_01_check-dataset.sh` is deleted. NDMC's published reference files (for comparison) are fetched by the CDP-5 self-validation harness in `cdi/src/validation/`, a sibling of `background-jobs/` and `cdi-scripts/`.
- [x] `cleanup_output_data` no longer deletes `input_data/raw/`, `working_data/regrid|index|baseline/`. Only `output_data/` is rebuilt.
- [x] A yearly job (January) runs `--rebuild-baseline --end-year <last full year>`. It is logged, and needs one manual approval before the new vintage becomes active. *(`job.sh rebuild-baseline <year>` implemented, manual and off the schedule by design — D-3; the yearly January trigger is Rundeck deployment config.)*
- [x] **Product profile** (EPIC-2 D-7): *(`STEP_0303.__product_profile` writes `product=spi_only|cdi` into the GeoTIFF tags.)*
  - If the config's weights leave only SPI > 0, the export writes `product: "spi_only"` into the GeoTIFF metadata.
  - The hub (EPIC-1) can then label the map as a rainfall index, not a CDI.
- [ ] **Antimeridian export**: STEP_0303 writes a single GeoTIFF for 0–360° grids with an x-origin above 180° — GeoNode accepts that origin at ingestion, so no split is needed (CDP-2 OQ-1, resolved 2026-12-15). Confirm the layer renders correctly across the dateline in GeoServer/Leaflet here.
- [x] `env.example` lists `EARTHDATA_USERNAME`, `EARTHDATA_PASSWORD`, `ECMWF_API_KEY` and `ECMWF_API_URL`.
- [x] **Config delivery over HTTP, not a filesystem copy** (D-4): when `DROUGHTMAP_HUB_URL`/`DROUGHTMAP_HUB_API_KEY` are set, `job.sh` pulls `cdi_project_settings.json` and `country.topojson` from the hub config API (section 4.1) at the start of a run and writes them into `cdi/config/`, replacing the `post-installation.sh` `cp`. Unset creds → fall back to the files already on disk (co-located dev / offline rerun). A non-2xx or empty body aborts the run rather than computing on a stale config.
- [x] Dead code deleted: STEP_0104, STEP_0204, `libs/hdf_functions.py`, both `h4toh5convert` binaries, `FinalMapOutput-*.py`, and `rank_parameter` (superseded by CDP-4). `CLAUDE.md` and `docs/` are updated to match. *(All removed; `rank_parameter` survives only as a docstring note of what the new percentile code fixes.)*
- [x] The NDMC crawl helper (`check_and_create_download_log_ndmc` in `utils.sh`) and the `DOWNLOAD_NDMC_*` env are now pipeline dead code (`job_01` is gone). Lift them into `cdi/src/validation/` for CDP-5, or delete them from the pipeline. *(Deleted: the helper is orphaned — the validation harness has its own `fetch_ndmc_reference.py` — and `DOWNLOAD_NDMC_BASE_URL` is removed from `env.example` and both compose files.)*

---

## 3. Data Model Changes

### Config (`cdi_project_settings.conf`): final shape

```json
{
  "region_name": "Eswatini",
  "bounds": { "n_lat": -25.675, "s_lat": -27.825, "w_lon": 30.675, "e_lon": 32.825 },
  "sources":    { "...": "CDP-1" },
  "derivation": { "...": "CDP-3" },
  "baseline":   { "years": 40, "end_year": 2025 },
  "percentile": { "method": "gaussian", "clip_sigma": 3, "min_years": 10 },
  "cdi_ranking": "pooled",
  "cdi_parameters": { "names": { "...": "unchanged" }, "weights": { "esi": 0.3, "evi2": 0.3, "spi": 0.3, "sm": 0.1 } }
}
```

### Migration Strategy

```
- The pipeline is in-house for every region from the start; no percentile_source
  switch exists.
- Eswatini's existing production keeps running its currently-deployed
  NDMC-based release until the in-house cutover is validated (CDP-5) and
  announced. The cutover shifts published values and needs partner sign-off.
- Rollback: redeploy the previous release.
```

---

## 4. API Contract

```bash
./cdi/src/background-jobs/job.sh recent        # in-house chain, last ~1 year
./cdi/src/background-jobs/job.sh all            # in-house chain, full history
./cdi/src/background-jobs/job.sh rebuild-baseline 2026      # yearly, manual approval
# onboarding bounds come from the hub Step 2 wizard (emits the `bounds` block, incl. antimeridian; CDP-2)
```

### 4.1 Hub config API (CDI bootstrap) — replaces the `post-installation.sh` copy

The hub (`app/`) is the source of truth for the two per-country files the pipeline needs: `cdi_project_settings.json` (built from `cdi_project_settings.template.json` by the Step 2 setup flow, [`v1_setup/views.py` `BoundingBoxView`](../../../app/backend/api/v1/v1_setup/views.py)) and `country.topojson` (boundaries, also consumed by `admin_values.py`). Co-located dev gets them by [`post-installation.sh`](../../../post-installation.sh) `cp`-ing into `cdi/config/`. In production `app/` runs in k8s (`generic-dih` manifests) and the pipeline runs on a separate CDI VM (Rundeck); there is no shared filesystem, so the `cp` cannot run — hence the pipeline fetches them over HTTP (D-4).

Two read-only endpoints on the hub, authenticated with the existing `HasApiKey` (`X-API-KEY` header == `settings.X_API_KEY`, the same key the pipeline already holds as `DROUGHTMAP_HUB_API_KEY` for `job_04`):

```bash
GET /api/v1/cdi/project-settings   # -> cdi_project_settings.json   (application/json)
GET /api/v1/cdi/country-topojson   # -> source/country.topojson     (application/json)
# header on both:  X-API-KEY: $DROUGHTMAP_HUB_API_KEY
```

`job.sh` pulls both at the start of a run — before the config→`.conf` sync — using `DROUGHTMAP_HUB_URL`/`DROUGHTMAP_HUB_API_KEY`, writing `cdi/config/cdi_project_settings.json` and `cdi/config/country.topojson`. Unset creds skip the pull and use whatever is on disk (keeps co-located dev and offline reruns working). This is the standalone precursor to [MT-11](../3-multi-tenancy/MT-11_central-pipeline.md): the same hub API generalises to per-tenant config (list tenants + their config); standalone = the `default` tenant.

Onboarding runbook (`docs/onboarding-a-country.md`):
1. Snap the bounds via the hub Step 2 onboarding wizard (it emits the `bounds` block from the boundary GeoJSON, incl. antimeridian; CDP-2).
2. Set `region_name`, `bounds` and `weights`; set the weights to SPI-only for atoll states (EPIC-2 D-7).
3. Set the credentials in `.env`.
4. `fetch_raw --param all --from <start> --to latest`.
5. `rebuild-baseline`.
6. `job.sh all`.
7. Check the GeoNode categories.
8. Set `DROUGHTMAP_HUB_URL` + `DROUGHTMAP_HUB_API_KEY` to the country's hub (both required; `job.sh` uses them to **pull** the config + topojson at run start (section 4.1) and `job_04_sync_to_portal.sh` to **push** publications; unset = pull skipped, config read from disk, push skipped). In a k8s/split deploy these replace the `post-installation.sh` copy entirely.

---

## 5. Decision Log

### D-1: In-house is the only path; the tail after STEP_0100 is shared and unchanged
**Rationale**:
- NDMC publishes ready-made percentile maps for Southern Africa only (CDP-1 D-8), so a global product derives percentiles in-house for every region. There is no NDMC mode to fork against.
- The in-house chain writes the same `STEP_0100_*_pct_rank_{region}.nc` contract, so 0301 → upload → sync (tested, in production) run unchanged. No duplicated tail.
- NDMC's only role is the CDP-5 validation reference, fetched by the harness in `cdi/src/validation/` — never by the pipeline.

### D-2: The Eswatini cutover is a one-time validated deploy, not a default mode
**Rationale**:
- NDMC's maps exist only for Southern Africa, and Eswatini's partners are used to those numbers. Moving Eswatini to in-house values shifts what is published, so it is a product decision gated on the CDP-5 PASS and partner sign-off.
- Making it a release cutover (rollback = redeploy) rather than a runtime toggle keeps one code path for every tenant and avoids a dead `ndmc` branch living on forever.

**Impact**: switching Eswatini over is an announced product decision, scheduled after CDP-5, not a line in this task.

### D-3: The baseline roll-forward needs a human approval
**Rationale**: a new vintage shifts every percentile slightly. Someone should look at the CDP-5-style comparison against the old vintage before it goes live.

### D-4: The pipeline pulls its config from the hub API, not a filesystem copy
**Rationale**:
- Production deploys `app/` in k8s (`generic-dih` manifests) and runs the pipeline on a separate CDI VM (Rundeck), so `post-installation.sh`'s `cp ./app/backend/source/config/cdi_project_settings.json ./cdi/config/` has no shared filesystem to copy across — it only works in co-located docker-compose dev. The same gap applies to `country.topojson`.
- The pipeline already carries `DROUGHTMAP_HUB_URL`/`DROUGHTMAP_HUB_API_KEY` outbound (for `job_04`) and the hub already exposes `HasApiKey` and serves config files over HTTP (`get_config_file` → `config.min.js`). Serving the two files the hub already writes is a small, auth'd GET, and makes the hub the single source of truth for both co-located and split deploys.
- **Pull, not push**: the CDI VM can reach the hub (it already does for `job_04`); the k8s hub generally can't reach the VM. Pulling at run start also gives the pipeline the current config, not whatever a deploy hook last copied.

**Impact**: `post-installation.sh` keeps the `cp` only as a labelled co-located-dev convenience (and extends it to `country.topojson`); a split/k8s deploy never runs that script and relies on the pull. The onboarding runbook becomes "set the config in the hub, the pipeline pulls it" instead of "copy the file". No change to the `.conf` sync in `job.sh` — only where the `.json` comes from.

---

## Implementation steps

1. Finalise the in-house `cdi_project_settings.conf` shape (`sources`/`derivation`/`baseline`/`percentile`/`weights`). → verify: a fresh country config runs the in-house chain end to end.
2. `job.sh` runs the in-house chain (`recent`/`all`/`rebuild-baseline`) as the sole acquisition + derivation path; the NDMC download is deleted from the pipeline, its reference-fetch reimplemented in `cdi/src/validation/` (CDP-5). → verify: `job.sh` produces the `STEP_0100` outputs `STEP_0301` expects, for any region.
3. Dead-code removal: `STEP_0104`/`STEP_0204` + unused HDF helpers + bundled binaries + `FinalMapOutput-*` + `rank_parameter` (superseded by CDP-3/CDP-4). → verify: pipeline runs after removal; no import of a deleted module.
4. Onboarding runbook `docs/onboarding-a-country.md` (snap bounds → weights → creds → fetch → baseline → job → GeoNode → hub URL+key). → verify: a new-country dry run follows the runbook end to end.
5. Baseline roll-forward (`rebuild-baseline`) stays manual with human approval. → verify: it is not on the schedule; running it is an explicit step.
6. Hub config API (section 4.1, D-4): add the two `HasApiKey`-guarded GETs on the hub; `job.sh` pulls config + topojson into `cdi/config/` at run start when the hub creds are set, aborting on a non-2xx/empty body, else falls back to disk; keep the `cp` in `post-installation.sh` only as a labelled co-located-dev convenience (a split deploy never runs that script). → verify: a split (k8s hub + separate CDI VM) dry run onboards with no filesystem copy — the pipeline fetches its config and runs end to end.

---

## 6. Type/Constant Mappings

| `job.sh` MODE | Steps before 0301 | Inputs on disk |
|---|---|---|
| `recent` | fetch_raw (last ~1 yr) → regrid → derive → STEP_0110 | `input_data/raw/`, `working_data/{regrid,index,baseline}/` |
| `all` | fetch_raw (full history) → regrid → derive → STEP_0110 | as above |
| `rebuild-baseline <year>` | recompute the frozen baseline vintage (manual approval) | `working_data/baseline/` |

---

## 7. Compatibility & Migration

### Backward Compatibility
- [ ] Eswatini's published output **changes** at the in-house cutover — that is the intended change, gated by CDP-5 and partner sign-off. Until the cutover, production runs the previously-released NDMC-based version unchanged.
- [x] GeoTIFF names, GeoNode categories and the hub sync are unchanged.

### Seeder/CLI Compatibility
- [x] New `job.sh` subcommand: `rebuild-baseline`.
- [x] The removed scripts were never called by `STEP_0000`; the agent report confirmed this. `job_01_check-dataset.sh` is already deleted (D-8); its NDMC-reference fetch is reimplemented in `cdi/src/validation/` (CDP-5).
- [x] In a k8s/split deploy `job.sh` pulls `cdi_project_settings.json` and `country.topojson` from the hub config API (section 4.1, D-4) — there `post-installation.sh` does not run. **Deviation:** the `cp` is *retained* in `post-installation.sh`, clearly labelled as a co-located-dev convenience (and extended to copy `country.topojson`), because removing it would leave co-located dev with no on-disk config for the unset-creds fallback. Co-located docker-compose dev is unaffected — unset hub creds fall back to the on-disk files.

---

## 8. Security Considerations

- [x] Credentials live only in `.env`, never in the config files, which are committed.
- [x] Deleting the bundled `h4toh5convert` ELF and `.exe` binaries removes unauditable executables from the repo.

---

## 9. Testing Strategy

| Test Type | Coverage |
|---|---|
| Unit | `cleanup_output_data` keeps the in-house caches; the SPI-only profile writes the right metadata. |
| Integration | In-house chain: synthetic raw fixtures run end-to-end to GeoTIFF. Antimeridian: a synthetic 0–360° grid exports a GeoTIFF that rasterio reopens with the correct bounds. |
| Manual | Run the onboarding runbook for a dry-run country (e.g. Fiji, with SPI-only and full profiles) up to a local GeoNode upload. |

---

## 10. Open Questions

- [x] **OQ-1**: Where do several countries' pipelines run: one VM with one config per country, or one VM each? Disk is now small (EPIC-2 OQ-5). **— RESOLVED 2026-10-12: one VM, one config per country.**
- [x] **OQ-2**: Who approves a baseline roll-forward: the dev team or the TWG? **— RESOLVED 2026-10-12: the dev team triggers `--rebuild-baseline`; TWG/NDRMA sign off on the new baseline vintage.**
- [x] **OQ-3**: Does the hub (EPIC-1) read `product: "spi_only"` from GeoNode metadata or from its own country config? Coordinate with EPIC-1 task 4. **— RESOLVED 2026-10-12: the hub reads it from its own team-owned country config (B-4), not GeoNode metadata; wire during the iterative EPIC-1 porting.**
- [x] **OQ-4**: One bundled config endpoint (`GET /api/v1/cdi/config` → `{ settings, topojson }`) or the two separate GETs in section 4.1? Two keep each response a byte-identical copy of the file the pipeline already expects and let `admin_values.py` fetch only the topojson; one halves the round trips and matches MT-11's "list tenants + config in one call". **— LOCKED 2026-12-18: two separate GETs. Each response stays a byte-identical copy of the file the pipeline already expects, and `admin_values.py` fetches only the topojson. This is the degenerate (one-tenant) form of [MT-11](../3-multi-tenancy/MT-11_central-pipeline.md) 11a `/pipeline/tenants`, so WS-3 extends these endpoints rather than rebuilding them (WS-3 README [Re-assessment 2026-12-18](../3-multi-tenancy/README.md#re-assessment--2026-12-18-deployment-reality--ws-2-progress), item 4). Final.**

---

## 11. References

- Parent design: [EPIC-2](cdi-inhouse-percentiles.md) section 4.1, section 7, section 11; D-7
- NDMC-as-validation-only decision: [CDP-1](CDP-1_raw-data-fetch.md) D-8
- Hub side: [EPIC-1](../2-v2-porting/README.md)
- Code (eswatini source, pre-port): `src/background-job/job.sh` (line 34), `utils.sh` (lines 308, 374), `STEP_0000_execute_all_steps.py` (lines 34-37), `upload_to_geonode_job.py`
- Hub config API (section 4.1 / D-4): [`app/backend/api/v1/v1_setup/views.py`](../../../app/backend/api/v1/v1_setup/views.py) (`BoundingBoxView` writes `cdi_project_settings.json` from the template), [`app/backend/api/v1/v1_publication/views.py`](../../../app/backend/api/v1/v1_publication/views.py) (`get_config_file` serves `config.min.js`; `country.topojson` load), [`app/backend/utils/custom_permissions.py`](../../../app/backend/utils/custom_permissions.py) (`HasApiKey`), [`post-installation.sh`](../../../post-installation.sh) (the `cp` this API replaces), [`cdi/src/background-jobs/job.sh`](../../../cdi/src/background-jobs/job.sh) (config→`.conf` sync), k8s split: `akvo-config/k8s-manifests/test/generic-dih`

---

## Approval

| Role | Name | Date | Status |
|------|------|------|--------|
| Developer | | | |
| Tech Lead | | | |
| Product | | | |
