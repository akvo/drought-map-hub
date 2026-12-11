# Feature Design Document

## Feature: Pipeline-side per-administration value reduction (push `Raster.values`)

**Task ID**: CDP-7 (follow-up to [CDP-6](CDP-6_pipeline-integration.md); realises the "final design" in [DIH-1](../2-v2-porting/DIH-1_v1-geonode-optional-app.md) section 11)
**Author**: Iwan Firmawan (with Claude)
**Date**: 2026-12-11
**Status**: Implemented — discovered during the first live Namibia publication; config workaround was the stop-gap, this is the durable fix (see section 7)
**Repo affected**: `drought-map-hub` → `cdi/` (compute + push) and read-side contract in `app/backend/api/v1/v1_publication`

---

## 1. Context & problem

The first publication on a live Namibia run failed in the worker:

```
download_geonode_dataset ... NameResolutionError: Failed to resolve 'nginx4drought_map_hub'
```

Root cause — **not** module gating (GeoNode is on and in use):

- The portal-sync step (`cdi/.../upload_to_geonode/sync_geonode_publications_job.py`, `build_payload`) pushes **only metadata** to `POST /api/v1/rasters` — `geonode_id`, `category`, `title`, `year_month`, URLs. It never sends `values`.
- So `Raster.values` is always empty, and the publication create flow (`v1_publication/views.py` `perform_create`) cannot take its no-download branch. It falls to the **GeoNode download → zonal-stats** branch (`download_geonode_dataset`), which needs a live, worker-reachable GeoNode.
- The pipeline has **no** zonal-stats code (`rasterstats`/admin geometries live only in the hub), so per-administration values are computed **only** hub-side, by downloading the raster.

[DIH-1](../2-v2-porting/DIH-1_v1-geonode-optional-app.md) section 11 states the intended final design — *"the GeoNode-independent read path is the core `Raster.values` (populated by `/api/v1/rasters`), so a hub read never depends on GeoNode being up"* — but the sync job that would populate those values was never written. This task writes it.

**Interim unblock (already applied, not this task):** point `app/.env` `GEONODE_BASE_URL`/`GEONODE_HOST` at a worker-reachable GeoNode address so the download branch works. That keeps the hub dependent on a live GeoNode for every first publication, which section 11 explicitly wanted to avoid.

## 2. Goal

The pipeline reduces each CDI raster to per-administration values and pushes them with the raster metadata, so the hub populates `Raster.values` and creates publications with `initial_values` **without downloading anything from GeoNode**. GeoNode stays the raster store/viewer only.

## 3. Options

1. **Pipeline computes zonal values and sends them in the `/api/v1/rasters` payload.** The pipeline already holds each GeoTIFF locally (`cdi/src/cdi-scripts/output_data/GeoTiffs/<INDEX>/`). Add `rasterstats` + the country admin geometries (the hub's `country.topojson` / administration boundaries, provided to the pipeline per instance) and a `values` array to the push payload. The hub's `RasterPushAPI` already upserts `values` when present (DIH-1 section 11), so the read side needs no change. **Matches DIH-1 section 11; removes the live-GeoNode dependency.**
2. **Pipeline pushes the raster file to the hub; hub computes zonal values from the pushed file** (not a GeoNode download). Keeps zonal code in one place (hub) but adds a file-upload endpoint + storage.
3. **Keep hub-side download + zonal, just make it robust** (document/enforce the reachable `GEONODE_BASE_URL`, fail the job loudly instead of leaving a valueless publication). This is the interim workaround hardened — does not meet the section 11 goal.

**Decision: option 1** (pipeline owns the reduction; smallest read-side change; true GeoNode independence). De-risked by the finding below — the admin IDs already live in the geometry file, so the pipeline can emit hub-ready values with no PK-mapping coupling.

**Key finding (why option 1 is clean):** the hub's reducer `generate_initial_cdi_values` (`v1_jobs/job.py`) reads admin geometries from `./source/country.topojson`, and each feature already carries an `administration_id` property (`admin_id = row["administration_id"]`). The output is `[{administration_id, value, category}]`, written straight to `Publication.initial_values`. So if the pipeline reduces each GeoTIFF against the **same** `country.topojson`, the `values` it pushes map 1:1 onto the hub's `Administration` PKs — the pipeline never needs the hub DB.

## 4. Open questions (all resolved)

- **OQ-1 (resolved)**: Admin geometries reach the pipeline as a copy of `country.topojson` placed at `cdi/config/country.topojson` (mounted to `/app/config`). The CDI pipeline runs on a **separate VM** from the app (Rundeck-triggered), so it cannot share the app's `source/` — it needs its own copy, provisioned per instance like the app's. The feature's `administration_id` is the join key.
- **OQ-2 (resolved)**: Schema is `[{administration_id, value, category}]`, produced by a verbatim copy of the hub's `generate_initial_cdi_values` masking (`admin_values.py`), so hub `initial_values` and pipeline-pushed `values` are identical. `validate_json_values` only requires `administration_id`; `category` is the hub's integer `DroughtCategory` code.
- **OQ-3 (resolved)**: Forward-only. Every pipeline run re-uploads **all** rasters (percent ranks shift each month), so the next run repushes `values` for every month. No separate backfill is needed — a re-run populates historical rasters too. Publications already created via the download path keep their computed `initial_values`.
- **OQ-4 (resolved)**: `geopandas==1.0.1` added to the pipeline (matches the hub). Validated in the `cdi` image: it resolves cleanly against the pinned `numpy==2.0.0` / `rasterio==1.3.10` (pulls shapely 2.1, pyproj 3.7, pyogrio 0.13, pandas 2.3). A hand-rolled TopoJSON decoder was rejected: using the same library the hub uses guarantees identical geometry handling across any raster CRS, which a parser would risk diverging from.
- **OQ-5 (resolved)**: Reduction runs at **upload** time, not in `build_payload`. Only the upload job holds the exact local-file ↔ GeoNode-resource-id binding (the tracker returns the id after import); `build_payload` later sees only GeoNode's resource list, whose title does not reliably reconstruct the filename. The upload job writes `{geonode_id: values}` to a sidecar (`output_data/raster_admin_values.json`); `build_payload` attaches `values` from it.

## 5. Acceptance criteria

- [x] A fresh publication is created with non-empty `initial_values` on a hub whose worker **cannot** reach GeoNode (the create flow takes the `raster.values` branch, never the download branch).
- [x] `/api/v1/rasters` payload carries `values`; `Raster.values` is populated by the pipeline push.
- [x] A metadata-only re-push never wipes existing `values` (guaranteed by `RasterPushAPI`, DIH-1 section 11; `values`/boundaries absent → metadata-only push).
- [x] The GeoNode download path remains as a fallback only; it requires a worker-reachable `GEONODE_BASE_URL` (documented in section 7).

## 6. References

- Create-flow branches: `app/backend/api/v1/v1_publication/views.py` `perform_create` (the `if raster and raster.values:` platform path).
- Pipeline reducer: `cdi/src/background-jobs/upload_to_geonode/admin_values.py` (twin of the hub reducer).
- Push payload: `cdi/src/background-jobs/upload_to_geonode/sync_geonode_publications_job.py` `build_payload`; recording: `upload_to_geonode_job.py` `record_admin_values`.
- Hub reducer being mirrored: `app/backend/api/v1/v1_jobs/job.py` `generate_initial_cdi_values`.
- Download fallback: `app/backend/api/v1/v1_jobs/job.py` `download_geonode_dataset`.
- Intended design: [DIH-1](../2-v2-porting/DIH-1_v1-geonode-optional-app.md) section 11, OQ-1.

## 7. Implementation (as built)

**Pipeline (`cdi/src/background-jobs/upload_to_geonode/`):**

- `admin_values.py` (new) — `reduce_raster_to_admin_values(tif, topojson)` is a verbatim copy of the hub reducer (geopandas `read_file` → reproject to raster CRS → per-polygon rasterio `mask` → `(min + mean) * 0.5` over non-negative pixels → `get_category`). Heavy imports are lazy inside the function so the sync job (whose CI env omits these libs) can import the module's sidecar helpers. Also holds `get_category` (verbatim thresholds) and the sidecar load/save helpers.
- `upload_to_geonode_job.py` — `tracking_upload_progress` now returns the imported dataset's GeoNode id; `record_admin_values` reduces each just-uploaded raster and stores it under that id; `run_upload` writes the `{geonode_id: values}` sidecar after the run. Reduction is best-effort: a missing `country.topojson` or an unreadable raster is logged, never fatal.
- `sync_geonode_publications_job.py` — `build_payload` attaches `values` from the sidecar when present; absent → metadata-only push (hub falls back to download).
- `requirements.txt` — adds `geopandas==1.0.1`, `rasterio==1.3.10`, `numpy==2.0.0`.

**Provisioning:** place the instance's `country.topojson` at `cdi/config/country.topojson` (same file as `app/backend/source/country.topojson`). On a single-host dev stack: `cp app/backend/source/country.topojson cdi/config/country.topojson`. Rebuild the `cdi` image so the new deps install, then re-run the pipeline; the next run repushes every raster with `values`.

**Fallback contract:** if `country.topojson` is not provisioned, the pipeline pushes metadata only and the hub reverts to the GeoNode download + zonal-stats path, which still requires a worker-reachable `GEONODE_BASE_URL`.

**Tests:** `__tests__/test_admin_values.py` pins the formula and category thresholds against a synthetic raster + boundaries (verified with real geopandas/rasterio); `test_upload_geonode.py` and `test_sync_geonode_publications.py` cover the recording and attach wiring.
