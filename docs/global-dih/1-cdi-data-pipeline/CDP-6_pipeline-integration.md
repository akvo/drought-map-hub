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
- [ ] A fresh deployment for any region runs the in-house chain end to end from its `cdi_project_settings.conf`, with no code edits and no NDMC dependency.
- [ ] Moving Eswatini production from NDMC's published maps to in-house values is a **one-time, announced cutover**, gated on the [CDP-5](CDP-5_eswatini-validation.md) PASS and partner sign-off. Rollback is redeploying the previous (NDMC-based) release — not a config flip.
- [ ] A new country can be onboarded by following `docs/onboarding-a-country.md`, with no code edits.
- [ ] A monthly in-house run for one country finishes in under 30 minutes, excluding CDS queue time.

### Technical Acceptance Criteria
- [ ] The in-house chain is the **only** path (D-8): CDP-1 `fetch_raw` → CDP-2 regrid → CDP-3 derive → CDP-4 STEP_0110, writing `STEP_0100_*_pct_rank_{region}.nc`; then 0301 → 0303 run unchanged. There is no `percentile_source` key.
- [ ] The pipeline holds no NDMC download (D-8): `job_01_check-dataset.sh` is deleted. NDMC's published reference files (for comparison) are fetched by the CDP-5 self-validation harness in `cdi/src/validation/`, a sibling of `background-jobs/` and `cdi-scripts/`.
- [ ] `cleanup_output_data` no longer deletes `input_data/raw/`, `working_data/regrid|index|baseline/`. Only `output_data/` is rebuilt.
- [ ] A yearly job (January) runs `--rebuild-baseline --end-year <last full year>`. It is logged, and needs one manual approval before the new vintage becomes active.
- [ ] **Product profile** (EPIC-2 D-7):
  - If the config's weights leave only SPI > 0, the export writes `product: "spi_only"` into the GeoTIFF metadata.
  - The hub (EPIC-1) can then label the map as a rainfall index, not a CDI.
- [ ] **Antimeridian export**: STEP_0303 writes a single GeoTIFF for 0–360° grids with an x-origin above 180° — GeoNode accepts that origin at ingestion, so no split is needed (CDP-2 OQ-1, resolved 2026-12-15). Confirm the layer renders correctly across the dateline in GeoServer/Leaflet here.
- [ ] `env.example` lists `EARTHDATA_USERNAME`, `EARTHDATA_PASSWORD`, `ECMWF_API_KEY` and `ECMWF_API_URL`.
- [ ] Dead code deleted: STEP_0104, STEP_0204, `libs/hdf_functions.py`, both `h4toh5convert` binaries, `FinalMapOutput-*.py`, and `rank_parameter` (superseded by CDP-4). `CLAUDE.md` and `docs/` are updated to match.
- [ ] The NDMC crawl helper (`check_and_create_download_log_ndmc` in `utils.sh`) and the `DOWNLOAD_NDMC_*` env are now pipeline dead code (`job_01` is gone). Lift them into `cdi/src/validation/` for CDP-5, or delete them from the pipeline.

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

Onboarding runbook (`docs/onboarding-a-country.md`):
1. Snap the bounds via the hub Step 2 onboarding wizard (it emits the `bounds` block from the boundary GeoJSON, incl. antimeridian; CDP-2).
2. Set `region_name`, `bounds` and `weights`; set the weights to SPI-only for atoll states (EPIC-2 D-7).
3. Set the credentials in `.env`.
4. `fetch_raw --param all --from <start> --to latest`.
5. `rebuild-baseline`.
6. `job.sh all`.
7. Check the GeoNode categories.
8. Set `DROUGHTMAP_HUB_URL` + `DROUGHTMAP_HUB_API_KEY` to the country's hub (both required for `job_04_sync_to_portal.sh` to push; unset = skip).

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

---

## Implementation steps

1. Finalise the in-house `cdi_project_settings.conf` shape (`sources`/`derivation`/`baseline`/`percentile`/`weights`). → verify: a fresh country config runs the in-house chain end to end.
2. `job.sh` runs the in-house chain (`recent`/`all`/`rebuild-baseline`) as the sole acquisition + derivation path; the NDMC download is deleted from the pipeline, its reference-fetch reimplemented in `cdi/src/validation/` (CDP-5). → verify: `job.sh` produces the `STEP_0100` outputs `STEP_0301` expects, for any region.
3. Dead-code removal: `STEP_0104`/`STEP_0204` + unused HDF helpers + bundled binaries + `FinalMapOutput-*` + `rank_parameter` (superseded by CDP-3/CDP-4). → verify: pipeline runs after removal; no import of a deleted module.
4. Onboarding runbook `docs/onboarding-a-country.md` (snap bounds → weights → creds → fetch → baseline → job → GeoNode → hub URL+key). → verify: a new-country dry run follows the runbook end to end.
5. Baseline roll-forward (`rebuild-baseline`) stays manual with human approval. → verify: it is not on the schedule; running it is an explicit step.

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
- [ ] GeoTIFF names, GeoNode categories and the hub sync are unchanged.

### Seeder/CLI Compatibility
- [ ] New `job.sh` subcommand: `rebuild-baseline`.
- [ ] The removed scripts were never called by `STEP_0000`; the agent report confirmed this. `job_01_check-dataset.sh` is already deleted (D-8); its NDMC-reference fetch is reimplemented in `cdi/src/validation/` (CDP-5).

---

## 8. Security Considerations

- [ ] Credentials live only in `.env`, never in the config files, which are committed.
- [ ] Deleting the bundled `h4toh5convert` ELF and `.exe` binaries removes unauditable executables from the repo.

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

---

## 11. References

- Parent design: [EPIC-2](cdi-inhouse-percentiles.md) section 4.1, section 7, section 11; D-7
- NDMC-as-validation-only decision: [CDP-1](CDP-1_raw-data-fetch.md) D-8
- Hub side: [EPIC-1](../2-v2-porting/README.md)
- Code (eswatini source, pre-port): `src/background-job/job.sh` (line 34), `utils.sh` (lines 308, 374), `STEP_0000_execute_all_steps.py` (lines 34-37), `upload_to_geonode_job.py`

---

## Approval

| Role | Name | Date | Status |
|------|------|------|--------|
| Developer | | | |
| Tech Lead | | | |
| Product | | | |
