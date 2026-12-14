# Feature Design Document

## Feature: GeoNode-less push — the pipeline syncs values to the hub with no GeoNode at all

**Task ID**: CDP-8 (follow-up to [CDP-7](CDP-7_pipeline-per-admin-values.md); completes the "GeoNode optional" goal of [DIH-1](../2-v2-porting/DIH-1_v1-geonode-optional-app.md) section 11)
**Author**: Iwan Firmawan (with Claude)
**Date**: 2026-12-14
**Status**: Implemented (Layers 1–3). Layer 1 = push contract, Layer 2 = pipeline, Layer 3 = create a publication from a GeoNode-less raster (section 8).
**Repo affected**: `drought-map-hub` → `cdi/` (local-raster sync), `app/backend/api/v1/v1_publication` (push + create contract), `app/frontend` (create payload)

---

## 1. Context & problem

CDP-7 removed the hub's *read-side* dependency on a live GeoNode: the pipeline reduces each raster to per-administration values and pushes them, so a publication is built from `Raster.values` without a download. But the pipeline still **required GeoNode to run at all**:

- `job.sh` always calls `upload_to_geonode` and then `sync_geonode_to_portal`.
- When GeoNode credentials are not configured (`GEONODE_URL` empty), the sync job's `build_payload` path never runs, but the upload step still tries to hit `None/api/...` and the portal sync reads back resources it never uploaded. Observed on a GeoNode-less instance:

```
Invalid URL 'None/api/categories/'
POST None/api/v2/uploads/upload
Syncing GeoNode metadata to 1 portal(s): http://192.168.1.23:8000
=== Portal sync finished with 5 failure(s) ===
```

So an instance that deliberately runs **without** GeoNode cannot sync anything to the hub, and the whole pipeline exits non-zero. That blocks the next milestones in `docs/global-dih/`, all of which assume GeoNode is optional.

[DIH-1](../2-v2-porting/DIH-1_v1-geonode-optional-app.md) section 11 is explicit that the hub's authoritative read path is `Raster.values` populated by `POST /api/v1/rasters`, with GeoNode only an optional raster store/viewer. CDP-7 made the *hub* honour that. This task makes the *pipeline* honour it: produce and push values with no GeoNode in the loop.

## 2. Goal

When GeoNode is not configured, the pipeline still reduces its local GeoTiffs to per-administration values and pushes them to every hub, keyed by `(category, year_month)` instead of `geonode_id`. The pipeline never hard-fails for lack of GeoNode. GeoNode becomes genuinely optional end to end.

## 3. Options

1. **Full GeoNode-less push.** `job.sh` skips the GeoNode upload when `GEONODE_URL` is empty; the sync job gains a GeoNode-less mode that walks the local `output_data/GeoTiffs/<INDEX>/` tree, reduces each raster (reusing CDP-7's `reduce_raster_to_admin_values`), and pushes `(category, year_month, values)` with **no** `geonode_id`. The hub's `RasterPushAPI` upserts such a raster keyed on `(category, year_month)` with `geonode_id = NULL`. **Removes GeoNode from the critical path entirely; reuses the CDP-7 reducer.**
2. **Keep GeoNode mandatory, just fail soft.** Detect the missing credentials and skip sync with a warning, syncing nothing. Does not meet the goal — a GeoNode-less instance would still have an empty hub.
3. **Require a local GeoServer-less mock.** Stand up a throwaway metadata store so the existing `geonode_id`-keyed path keeps working. Pure overhead; reintroduces the dependency this task removes.

**Decision: option 1** (chosen by the user). It is the only option that lets a hub be populated with no GeoNode, and it reuses CDP-7's reducer and sidecar formula verbatim, so hub and pipeline values stay identical.

**Key finding (why option 1 is clean on the hub side):** `Raster.geonode_id` is already **nullable and unique**. A GeoNode-less push therefore needs no schema change — only a second upsert key. `RasterPushAPI` branches: with a `geonode_id` it upserts on that (unchanged); without one it upserts on `(geonode_id__isnull=True, category, year_month)`. A GeoNode-backed and a GeoNode-less raster for the same month+category are distinct rows, so the two modes never collide.

## 4. Open questions

- **OQ-1 (resolved)**: `year_month` for a local raster comes from the `..._<YYYYMM>.tif` suffix STEP_0303 writes (e.g. `CDI_..._202609.tif`). Normalised to the first of the month, matching the GeoNode-mode payload.
- **OQ-2 (resolved)**: Index→category mapping is fixed (`CDI→cdi-raster-map`, `SPI→spi-raster-map`, `ESI→esi-raster-map`, `EVI2→evi2-raster-map`, `SM→sm-raster-map`), mirroring the directory layout STEP_0303 exports and the hub's category identifiers.
- **OQ-3 (resolved)**: Values use the **same** `reduce_raster_to_admin_values` + `country.topojson` as CDP-7, so GeoNode-less and GeoNode-mode values are byte-for-byte identical. Boundaries missing → push metadata only with a loud warning (the hub cannot build a publication without values, so the gap must be visible, not silent).
- **OQ-4 (resolved)**: Idempotency is by `(category, year_month)`. A re-run of the same month updates the one row; a later-day stamp in the same month still lands on the same row (day is normalised to `01`). A metadata-only re-push never wipes existing `values` (same guard as CDP-7).
- **OQ-5 (resolved in Layer 3, section 8)**: A GeoNode-less `Raster` has `geonode_id = NULL`, so the create flow can no longer resolve it via `cdi_geonode_id`. Resolved by resolving the source raster from the hub `Raster` **pk** the picker already carries (`raster_id`), with the `cdi_geonode_id` lookup kept only as the legacy GeoNode fallback. The picker, the create page, and the CDP-7 platform path were already GeoNode-independent, so Layer 3 was a narrow change.

## 5. Acceptance criteria

- [x] With `GEONODE_URL` empty, `job.sh` skips the GeoNode upload and still runs the portal sync; the pipeline does not exit non-zero for lack of GeoNode.
- [x] The GeoNode-less sync walks `output_data/GeoTiffs/<INDEX>/`, reduces each `.tif`, and pushes `(category, year_month, values)` with no `geonode_id`.
- [x] `POST /api/v1/rasters` accepts a payload without `geonode_id` and upserts the raster on `(category, year_month)` with `geonode_id = NULL`.
- [x] A GeoNode-backed and a GeoNode-less push for the same category+month are two distinct rasters.
- [x] A GeoNode-less push skips the optional `POST /api/v1/geonode/publications` cache (there is no GeoNode metadata to cache).
- [x] **(Layer 3)** An admin can create a publication from a GeoNode-less raster through the UI; its pushed `values` become the publication's `initial_values` with no GeoNode download.

## 6. References

- Push contract (Layer 1): `app/backend/api/v1/v1_publication/views.py` `RasterPushAPI.post` (dual-key upsert); `serializers.py` `RasterPushSerializer.geonode_id` (now optional).
- Pipeline (Layer 2): `cdi/src/background-jobs/upload_to_geonode/sync_geonode_publications_job.py` `build_local_payload` / `sync_local_to_portal` / GeoNode-less `main()` branch; `cdi/src/background-jobs/job.sh` upload guard.
- Reducer reused from CDP-7: `cdi/src/background-jobs/upload_to_geonode/admin_values.py` `reduce_raster_to_admin_values`.
- Create flow (Layer 3): `app/backend/api/v1/v1_publication/views.py` `perform_create` (resolves raster by `raster_id` pk, else `cdi_geonode_id`); `serializers.py` `CreatePublicationSerializer` (`raster_id` field + `validate`); `app/frontend/src/components/Forms/PublicationForm.js` (sends `raster_id`). Picker: `views.py` `RasterListAPI`.
- Intended design: [DIH-1](../2-v2-porting/DIH-1_v1-geonode-optional-app.md) section 11.

## 7. Implementation (as built — Layers 1 & 2)

**Layer 1 — hub push contract (`app/backend/api/v1/v1_publication/`):**

- `serializers.py` — `RasterPushSerializer.geonode_id` is now `required=False, allow_null=True`. Every other field is unchanged.
- `views.py` — `RasterPushAPI.post` chooses the upsert key by whether `geonode_id` is present: with it, `update_or_create(geonode_id=…)` and `category`/`year_month` go in `defaults` (unchanged behaviour); without it, `update_or_create(geonode_id__isnull=True, category=…, year_month=…)`. `values`/`resource_created` are written only when sent, so a metadata-only re-push keeps existing values.

**Layer 2 — pipeline (`cdi/src/background-jobs/`):**

- `job.sh` — before the upload step: if `GEONODE_URL` is empty, log and skip the GeoNode upload (GeoNode-less mode); else honour `ENABLE_GEONODE_UPLOAD` as before. `sync_geonode_to_portal` always runs.
- `sync_geonode_publications_job.py`:
  - `build_local_payload(tif_path, category)` — parses `YYYYMM` from the filename, reduces the raster to values via CDP-7's `reduce_raster_to_admin_values` when `country.topojson` is present (else metadata-only with a loud warning), and emits a payload with **no** `geonode_id`.
  - `sync_local_to_portal(targets)` — walks `output_data/GeoTiffs/<INDEX>/`, pushing each `.tif` to every hub with `include_geonode_cache=False`.
  - `push_publication(..., include_geonode_cache=True)` — the flag skips the optional GeoNode-cache endpoint in GeoNode-less mode.
  - `main()` — branches on `geonode_url`: unset → `sync_local_to_portal`; set → the existing per-category GeoNode read loop.

**Provisioning:** same as CDP-7 — place the instance's `country.topojson` at `cdi/config/country.topojson`. Without it the GeoNode-less push sends metadata only and the hub cannot build publications, so the warning is loud.

**Tests:**

- `app/backend/api/v1/v1_publication/tests/tests_raster_push.py` — GeoNode-less upsert by `(category, year_month)` with `geonode_id = NULL`; a GeoNode-backed and a GeoNode-less push for the same month are distinct rasters.
- `cdi/src/background-jobs/upload_to_geonode/__tests__/test_sync_geonode_publications.py` — `build_local_payload` (values when boundaries present, metadata-only when not, bad-suffix reject), `sync_local_to_portal` walk + `include_geonode_cache=False`, and the GeoNode-less `main()` branch.

## 8. Layer 3 (as built) — create a publication from a GeoNode-less raster

After Layers 1–2, GeoNode-less values land in `Raster.values`, but the create flow still resolved the source raster by `cdi_geonode_id` → `Raster.objects.filter(geonode_id=…)`. A GeoNode-less raster has `geonode_id = NULL`, so it was unreachable that way.

**Key finding (why Layer 3 was small):** the picker and create page were already GeoNode-independent. `RasterListAPI` lists the hub's own `Raster` assets by category and the picker links `/publications/create?raster_id=<pk>` (the hub pk, not a GeoNode id); the create page fetches `/admin/rasters?id=<pk>`. The only coupling left was that the create *payload* keyed on `geonode_id`. So Layer 3 is: send and resolve by the pk that already flows through the UI.

**Backend (`app/backend/api/v1/v1_publication/`):**

- `serializers.py` — `CreatePublicationSerializer` gains a write-only `raster_id` field. `validate()` rejects an unknown `raster_id`, and otherwise still requires one of `raster_id` / `cdi_geonode_id` / `initial_values` (nothing to review without a source).
- `views.py` — `perform_create` pops `raster_id` and resolves the source raster by hub pk when present, falling back to the `cdi_geonode_id` → `geonode_id` lookup for the legacy GeoNode path. The existing `if raster and raster.values:` platform path (CDP-7) then applies the pushed values with no download; a raster that still has no values falls through to the empty-`initial_values` guard and is rejected.

**Frontend (`app/frontend/src/components/Forms/PublicationForm.js`):**

- The create payload now sends `raster_id: geonode?.pk` alongside the (now possibly null) `cdi_geonode_id`. The picker link and the create-page fetch already used the pk, so no other frontend change was needed.

This keeps the two modes side by side: GeoNode-backed instances still resolve the same raster (now by pk) and keep their `cdi_geonode_id`; GeoNode-less instances create publications straight from the pushed values.

**Tests:** `tests_raster_push.py` — create from a GeoNode-less raster by pk (values applied, no download job, `cdi_geonode_id` null); unknown `raster_id` rejected. Existing `cdi_geonode_id` and manual-`initial_values` create tests still pass unchanged.
