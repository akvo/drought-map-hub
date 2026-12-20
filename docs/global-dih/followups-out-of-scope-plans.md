# Follow-ups — execution plans for the DIH-2a out-of-scope items

**Author**: Iwan Firmawan (with Claude)
**Date**: 2026-12-18
**Context**: the three items [DIH-2a](2-v2-porting/DIH-2a_visibility-gaps-execution-plan.md) section 8 parked as out of scope, plus the per-indicator-ESI question. Grounded against the repo + existing design docs this session.

> Plan only — no code. Two of the three are **already designed or built**; this doc says what is real work vs. already done, so effort lands where it is missing.

---

## 0. Status at a glance

| Item | State today | What this doc adds |
|---|---|---|
| **A. CDP-6 Hub config API** | designed ([CDP-6](1-cdi-data-pipeline/CDP-6_pipeline-integration.md) section 4.1 / D-4); **no execution plan** | a full phased plan (section 1) |
| **B. Weather / IKS features** | **largely built** — [DIH-10](2-v2-porting/DIH-10_execution-plan.md) Phases A–E done (2026-12-07); backend `v1_weather`/`v1_iks`/`v1_indicators`/`v1_risk_level` present | status + the genuine remaining gaps (section 2) — not a rebuild |
| **C. Per-tenant move (WS-3)** | **fully designed** — [3-multi-tenancy/README](3-multi-tenancy/README.md) task series E1–E5 (MT-1..MT-11), ~2 weeks | a condensed execution checklist + first steps (section 3) |
| **D. Per-indicator rasters (incl. ESI)** | not built; the single blocker behind 3 degraded surfaces | a recommendation + path (section 4) |

---

## 1. CDP-6 Hub config API — execution plan

**Goal** ([CDP-6](1-cdi-data-pipeline/CDP-6_pipeline-integration.md) section 4.1, D-4): serve the two per-country files the pipeline needs over HTTP, so a k8s/split deploy works without the `post-installation.sh` filesystem copy. Reuses existing `HasApiKey` + the `DROUGHTMAP_HUB_*` creds the pipeline already holds.

### Phase 1 — backend endpoints

| # | Task | Files | Verify |
|---|---|---|---|
| 1.1 | Two `HasApiKey`-guarded GET views: `GET /api/v1/cdi/project-settings` → `source/config/cdi_project_settings.json`; `GET /api/v1/cdi/country-topojson` → `source/country.topojson`. A small view module (e.g. in `v1_init` or `v1_setup`); `FileResponse`/`JsonResponse`, 404 when the file is absent. | new view + `urls.py` in the chosen app; `utils/custom_permissions.py` (`HasApiKey`, exists) | request with `X-API-KEY` returns the file; wrong/absent key → 401/403; missing file → 404 |
| 1.2 | OQ-4 (CDP-6): keep **two** endpoints (byte-identical to the files the pipeline expects) for now; one bundled `{settings, topojson}` is the MT-11 shape — defer. | — | both endpoints return the raw files |

### Phase 2 — pipeline pull

| # | Task | Files | Verify |
|---|---|---|---|
| 2.1 | `job.sh` bootstrap: at run start, **before** the config→`.conf` sync, pull both files into `cdi/config/` using `DROUGHTMAP_HUB_URL`/`DROUGHTMAP_HUB_API_KEY`. Unset creds → skip, use on-disk files. Non-2xx or empty body → abort the run (don't compute on stale config). | `cdi/src/background-jobs/job.sh` (before `client_conf` sync, ~line 27) | creds set → `cdi/config/*` refreshed from the hub; unset → on-disk used; hub 500 → run aborts |

### Phase 3 — drop the copy + document

| # | Task | Files | Verify |
|---|---|---|---|
| 3.1 | Remove the `cp cdi_project_settings.json → cdi/config/` block from `post-installation.sh` (co-located dev may keep it; the pull covers both). | `post-installation.sh:32-35` | a split deploy onboards with no filesystem copy |
| 3.2 | Onboarding runbook: "set the config in the hub; the pipeline pulls it." | `docs/onboarding-a-country.md` | runbook step reflects the pull |

**Forward path (MT-11):** these two endpoints generalise to the MT-11 tenant-config API — one call lists active tenants + each tenant's config; standalone = the `default` tenant. Build the two-endpoint version now; MT-11 (section 3, E5) widens it.

**Effort:** ~0.5–1 day. Order: 1 → 2 → 3. No migration.

---

## 2. Weather / IKS — status, not a rebuild

**These are built.** [DIH-10 execution plan](2-v2-porting/DIH-10_execution-plan.md) Phases A–E are ✅ (2026-12-07):

- Insights tabs **Weather** (`weather`), **IKS** (`iks`), **Risk Level** (`risk_level`) ported into `InsightsShell`, module-gated (`InsightsShell.js:23-71`) — verified correct earlier this session.
- Backend modules `v1_weather`, `v1_iks`, `v1_indicators`, `v1_risk_level` present and `module_enabled`-gated; weather-off review contract shipped (`confidence:null` + `meta.confidence_enabled:false`).
- Fetchers exist: `v1_insights/fetch_chirps_monthly`, `v1_iks/download_iks_data`.

**So "building weather/IKS" is done.** The genuine remaining work is **per-instance data + the per-indicator-raster gap**, not feature code:

| Gap | What it blocks | Owner |
|---|---|---|
| **No per-indicator rasters** (hub keeps one combined `Raster` per publication) | CDI component cards/series empty, **ESI map layer empty**, confidence scoring can't run | section 4 (its own task) |
| Weather-station data not provisioned per instance | Weather tab + overview metric cards empty until seeded | onboarding / [DIH-4](2-v2-porting/DIH-4_country-pack.md) |
| IKS (Kobo) data not connected per instance | IKS tab empty until the client's Kobo/IKS series are wired | onboarding / `v1_iks` config |

**Action:** no build plan. Treat as (a) per-instance provisioning in the onboarding runbook, and (b) the per-indicator-raster task (section 4). The visibility gates from [DIH-2a](2-v2-porting/DIH-2a_visibility-gaps-execution-plan.md) already hide these tabs/layers when their data is absent, so an un-provisioned instance is clean, not broken.

---

## 3. Per-tenant move (WS-3) — execution checklist

**Fully designed** in [3-multi-tenancy/README](3-multi-tenancy/README.md) (hybrid model, agreed 2026-10-30) with a 5-epic series. This is the **sequencing + first steps**, not a redesign — each epic's detail lives in its MT docs.

| Epic | Docs | First concrete step | Est. |
|---|---|---|---|
| **E1 — tenant core** | [MT-1](3-multi-tenancy/MT-1_tenant-model-scoping.md)/[MT-2](3-multi-tenancy/MT-2_read-isolation.md)/[MT-3](3-multi-tenancy/MT-3_write-enforcement.md) | `Tenant` model in `v1_users` + migration backfilling `Tenant(subdomain="default")` and stamping every existing row; add `TENANT_PATH` per model; `for_user`/`for_tenant` managers | ~2.5d |
| **E2 — routing + auth** | [MT-4](3-multi-tenancy/MT-4_subdomain-routing.md)/[MT-5](3-multi-tenancy/MT-5_email-per-tenant.md) | `TenantMiddleware` resolving `request.tenant` from subdomain; `GET /api/v1/tenant-info`; email `UniqueConstraint(email, tenant)` | ~1.5d |
| **E3 — self-service onboarding** | [MT-6](3-multi-tenancy/MT-6_self-service-onboarding.md) | two-phase sign-up → verify → configure (boundary + modules); auto-issue a per-tenant pipeline API key | ~1.5d |
| **E4 — per-tenant surfaces** | [MT-7](3-multi-tenancy/MT-7_per-tenant-branding-config.md)/[MT-8](3-multi-tenancy/MT-8_geonode-tenant-attribution.md)/[MT-9](3-multi-tenancy/MT-9_jobs-datasets-scoping.md) | branding via `tenant-info` (replaces baked `appConfig`); GeoNode category prefix + push attribution; `Jobs`/datasets scoping | ~1.5d |
| **E5 — central pipeline** | [MT-11](3-multi-tenancy/MT-11_central-pipeline.md) | hub tenant-config API (generalises **section 1** above); `job.sh` tenant loop with per-tenant failure isolation + bounded CDS pool (≤8) | ~2.5d |

**Critical path:** E1 → E2 → E3; E1 → E4; (E3 + E4) → E5. **E1 is the hinge** (invasive scoping refactor across every query site) and **unblocks WS-2's per-tenant country pack** (DIH-4 rewrite). **E5 lands last** — needs the WS-1 pipeline + E1–E3's hub API. Total **≈ 2 weeks**; risk concentrated in E1 and E5.

**Before starting:** the README is marked "Foundation / proposal — must be reviewed and agreed **before** the cascade edits (section 5) to WS-2/HANDOFF are applied." So **gate E1 on sign-off of the WS-3 README**, then apply the section-5 cascade to DIH-1/2/4/9/10 + WS-1.

**Relation to section 1:** the CDP-6 Hub config API is MT-11's precursor — building it now (standalone `default` tenant) is a down-payment on E5, not throwaway.

---

## 4. Per-indicator rasters (incl. ESI) — recommendation + path

**The question was "per-indicator ESI: proceed or out of scope?"** Code tracing reframes it: ESI is empty because the hub stores **one combined `Raster` per publication, no per-indicator rasters** (`build_esi` hard-coded empty; [DIH-10](2-v2-porting/DIH-10_execution-plan.md) Phase D note). That **same** gap empties:

1. the **ESI map layer** (and any component layer),
2. the **CDI component cards / series** in the CDI Explorer,
3. **confidence scoring** (`confidence_enabled` false when the score backend can't run without component rasters).

**Recommendation: worth proceeding — but as its own "per-indicator rasters" task, not inside the visibility work, and only when a client wants those surfaces.** It is not merely an ESI tab; it unblocks three degraded surfaces at once, so the payoff is broader than it looks. It is a **pipeline (CDP) + hub (DIH) change across the workstream boundary**, medium effort — hence a dedicated task, scheduled on demand.

For the current visibility task, **OQ-E stands: `esi` stays dropped** from `LAYERS` until this lands.

**Path (when scheduled — new task, e.g. CDP-8 / DIH-11):**

| Step | Where | Note |
|---|---|---|
| 1 | Pipeline exports a **per-indicator percentile raster** per month (ESI first; EVI2/SPI/SM optional) alongside the combined CDI GeoTIFF | `cdi/` STEP_03xx export; EVI2 was dropped in CDP-5 (source mismatch) — ESI/SPI/SM are the viable ones |
| 2 | Upload each per-indicator raster to GeoNode under a component category; hub ingests as a `Raster` tagged by indicator | `v1_geonode` (DIH-1) + a `Raster.indicator` tag |
| 3 | Extract per-admin values from each component raster (as `build_precipitation` does from the CHIRPS sidecar) | `v1_insights/map_layers.py` — add component extract |
| 4 | Wire `build_esi` (and CDI component cards, confidence `_publication_scores`) to read the extracted values; re-add `esi` to `LAYERS` | `map_layers.build_esi`, `constants.LAYERS`, confidence backend |

**Verdict:** not "just out of scope" — a real, worthwhile follow-up with broad payoff; sequenced as its own cross-boundary task, triggered by demand for the ESI/component/confidence surfaces.

---

## 5. Suggested sequencing of the follow-ups

1. **CDP-6 Hub config API** (section 1) — small (~1d), unblocks split/k8s deploy now, and is a down-payment on MT-11.
2. **Per-indicator rasters** (section 4) — when a client wants ESI/component/confidence surfaces; unblocks three at once.
3. **Per-tenant WS-3** (section 3) — the big one (~2 weeks); gate E1 on README sign-off; E5 reuses section 1's API.
4. Weather/IKS (section 2) — no build; per-instance provisioning folded into onboarding.
