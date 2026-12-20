# Global DIH — session handoff

**Purpose:** carry over the planning sessions of 2026-09-30 → 2026-10-12, which happened in the Eswatini repo (`akvo/eswatini-droughtmap-hub`), to the repo where the work is executed: **`akvo/drought-map-hub`**, the generic multi-country DIH.

**Start a new session in the `akvo/drought-map-hub` repo with:** *"Read `docs/global-dih/HANDOFF.md`, then `docs/global-dih/1-cdi-data-pipeline/README.md`."*

---

## 1. The question that started it

A colleague asked on Slack: *"What would need to change in the system to support other countries and regions?"*
- The only thing every country has in common is the **CDI output**.
- IKS and weather stations may not exist in other countries.
- Clients may bring their own data sources.

**Answer: yes, it is feasible.**
- The CDI publish/review/validate core is mostly country-agnostic already.
- The main blocker is **CDI input data**. NDMC publishes ready-made percentiles for **Southern Africa only**.

The short list sent to the colleague, in four groups:
1. **CDI pipeline:** compute the inputs ourselves.
2. **Pluggable modules:** weather, IKS, risk level and indicators become optional.
3. **Country config:** maintained by the team.
4. **Client data:** a table of admin unit × month × value, shown in Insights only.

---

## 2. Where the work happens (decided 2026-10-12)

- All execution happens in **`akvo/drought-map-hub`**, not in the Eswatini repos.
- Its `cdi/` currently holds the **old** raw-data pipeline (MODIS LST/NDVI). That pipeline is broken upstream:
  - NDMC retired LST/NDVI;
  - the GES DISC on-prem OPeNDAP server returns 410;
  - MODIS is at end of life.
- So the first task is **CDP-0**: port the current pipeline from `akvo/eswatini-droughtmap-hub-cdi` `main @ e3651e9` (NDMC ESI/EVI2/SPI/SM) into `drought-map-hub/cdi`, then rename LST/NDVI → ESI/EVI2 across the app, Rundeck and GeoNode.
- ✅ (2026-10-12) `drought-map-hub`'s uncommitted local work is handled: the per-instance files (`country.topojson`, `cdi/config/cdi_project_settings.json`) are now untracked and gitignored with `.example` templates, and the code fixes (`CDIMap.js` et al.) are committed on branch `chore/untrack-instance-config`.
- ⚠️ **Kenya is outside NDMC's Southern_Africa extent.** NDMC never published maps for it, so Kenya depends entirely on the in-house pipeline (CDP-1 → CDP-6); until that lands there is no CDI for Kenya. See CDP-0 OQ-1.

---

## 3. Decisions (all confirmed by Iwan)

| Ref | Decision | Date |
|---|---|---|
| B-1 | Every country must be covered. The CDI pipeline is the first blocker. | 09-30 |
| B-2 | Client data is forced into one shape: a table per admin unit per month. | 09-30 |
| B-3 | Confidence **requires** weather stations. No stations means the review map shows progress only. | 09-30 |
| B-4 | Country content and config are owned by the team via config. There is no admin UI for it. | 09-30 |
| B-5 | This is future-proofing. No second country is committed yet. | 09-30 |
| B-6 | Client data appears in Insights only. It never feeds review or validation. | 09-30 |
| B-7 | IKS and risk level are also switchable modules. | 09-30 |
| EPIC-2 D-1 | **In-house first:** build with working defaults, self-validate against NDMC's published files, treat NDMC's reply as a sharpener (never a blocker). `inhouse` mode must run with zero NDMC files/replies. | 09-30, rev 10-06, **in-house-first 10-28** |
| EPIC-2 D-2 | Baseline per component: **40 years for SPI/ESI/SM, 14 years for EVI2** (VIIRS starts in 2012). Option 1 was chosen; MODIS stitching is deferred. | 09-30 |
| EPIC-2 D-7 | Full CDI where the data supports it. **SPI-only "rainfall drought index"** for atoll states (Marshall Islands). | 10-06 (proposed) |
| EPIC-1 D-1 | ~~One instance per country, not multi-tenant.~~ **Reframed 2026-10-30 (WS-3):** the target is a **multi-tenant hub** (hybrid — shared GeoNode + central multi-tenant pipeline + self-service onboarding); a tenant can still run **standalone** as the backfilled `default` tenant, so existing single-tenant deployments are unaffected. See [3-multi-tenancy](3-multi-tenancy/README.md). | 09-30, **reframed 10-30** |
| CDP-0 OQ-1 | No live non-Southern-Africa instance; drop and tag the legacy LST/NDVI pipeline. | 10-12 |
| CDP-0 OQ-2 | Extract the eswatini `v1_publication` geonode push endpoints into a new, optional `v1_geonode` app in the generic hub; enable the ported sync job. | 10-12 |
| CDP-0 OQ-3/4 | No wholesale app move: port backend APIs first, frontend iteratively. Keep both CDI repos. | 10-12 |
| EPIC-2 OQ-5 | One VM, one config per country (so prefix GeoNode categories per country). | 10-12 |
| EPIC-2 OQ-4 | Accept the ERA5-Land licence now. | 10-12 |
| EPIC-2 OQ-3 | Pass threshold: ≥80% units same D-class, >1 class apart relaxed to ≤1% (CDP-5 D-4). **Self-set, final 2026-12-18** — NDMC support ended, so the bar is set in-house, not confirmed externally. | 10-12, **finalised 12-18** |
| EPIC-2 OQ-1 | Iwan owns and sends the NDMC correspondence directly. | 10-12 |

---

## 4. Measured facts (do not re-research)

| Fact | When |
|---|---|
| NDMC `Regional_Percentiles/` lists only `Southern_Africa`. That folder now also holds `chirps_spi_1mn`, `era5_esi_3mn` and `ndvi_1mn`. | 09-30, 10-06 |
| NDMC backfilled: all four inputs start in 2012, and `evi2_1mn` has all 12 months. Jan/Jul/Aug were added on 11 Aug 2026, possibly from "modelled backups"; that is unconfirmed. | 10-06 |
| NDMC ranks against **40-year rolling histories** (NDMC mail, line 117). 2012 is only the export window. | 09-30 |
| NDMC's ESI max is exactly 99.865 = 100·Φ(3), and every value seen lies in 0.135–99.865. About 100k distinct values per map, which suggests Gaussian percentiles. SM and SPI reach exactly 0/100. *Inferred, not confirmed.* | 10-06 |
| STEP_0302 "pooled ranking" and the D0–D4 cut-offs (0.30/0.20/0.10/0.05/0.02) are **Akvo's own**, not NDMC's. | 09-30 |
| CHIRPS-2.0 monthly **COG** windowed read: Eswatini comes back as 44×44 cells with no full download. | 10-12 |
| FLDAS global through **Earthdata Cloud OPeNDAP**: a bbox subset is 45 KB per month. The on-prem `hydro1` server returns **410**. FLDAS has **no PET variable**, so ESI needs ERA5(-Land). | 09-30 |
| Earthdata login (`EARTHDATA_USERNAME/PASSWORD`, currently in the **eswatini hub `.env`**) works for LP DAAC and GES DISC. CDS works through the hub's `ECMWF_API_KEY`. The **ERA5-Land licence is not accepted yet.** | 09-30 |
| **Suomi-NPP (VNP13A3) delivery ends 1 Nov 2026.** The successors are VJ113A3 (NOAA-20, from 2018) and VJ213A3 (NOAA-21, from 2023). | 10-06 |
| Pacific: Marshall Islands atolls have CHIRPS data but **0 FLDAS land cells**. Fiji works on its main islands but **crosses 180°**. `config_reader`'s `range(w_lon, e_lon, 50)` returns an empty grid when `w_lon > e_lon`. | 10-06, 10-12 |
| Earth Engine is not available to DIH: no free tier for this use. | earlier |

### Data sources — URL recap

In-house pipeline inputs (full detail in [CDP-1](1-cdi-data-pipeline/CDP-1_raw-data-fetch.md) section 1/section 6/section 8):

| CDI input | Provider · host | Access path | Auth | History |
|---|---|---|---|---|
| **SPI** (rainfall) | CHIRPS-2.0 · `data.chc.ucsb.edu` | `/products/CHIRPS-2.0/global_monthly/cogs/chirps-v2.0.YYYY.MM.cog` (windowed `/vsicurl/`) | none | 1981 → |
| **SM** (soil moisture) | FLDAS Noah · Earthdata Cloud OPeNDAP `opendap.earthdata.nasa.gov` | `/collections/C1563089663-GES_DISC/granules/FLDAS_NOAH01_C_GL_M.001:…` (DAP4 bbox) | Earthdata (`EARTHDATA_USERNAME/PASSWORD`) | 1982 → |
| **ESI** (evaporative stress) | ERA5-Land · CDS `cds.climate.copernicus.eu` | dataset `reanalysis-era5-land-monthly-means`, `area=[N,W,S,E]`; vars `total_evaporation`, `potential_evaporation` | `ECMWF_API_KEY` (cdsapi); **ERA5-Land licence must be accepted** | 1950 → |
| **EVI2** (vegetation) | VIIRS · LP DAAC `data.lpdaac.earthdatacloud.nasa.gov` (granules via `cmr.earthdata.nasa.gov`) | `VNP13A3.002` → `VJ113A3.002`; layer `1 km monthly EVI2` + reliability | Earthdata | 2012 → / 2018 → |
| **NDMC reference** (`ndmc` mode + CDP-5 validation) | NDMC · `droughtcenter.unl.edu` | `/Outgoing/Regional_Percentiles/Southern_Africa/` | none | 2012 → (Southern Africa only) |

Host allow-list (CDP-1 section 8): `data.chc.ucsb.edu`, `opendap.earthdata.nasa.gov`, `data.lpdaac.earthdatacloud.nasa.gov`, `cmr.earthdata.nasa.gov`, `urs.earthdata.nasa.gov`, `cds.climate.copernicus.eu`, plus the LP DAAC delivery CDN `*.cloudfront.net` (authenticated VIIRS redirect; no credentials sent there).

---

## 5. NDMC thread status

- **Contacts:** the NDMC methodology contacts are held privately (not in this repo). The relationship runs through the Akvo leads.
- **Methodology email:** subject "CDI for countries beyond Southern Africa – questions on your methodology". **Both sent — methodology 2026-10-06, follow-up 2026-10-12.** NDMC replied on the Pacific/small-island question (Q7) on 2026-10-28 (see EPIC-2 OQ-7); no reply yet on Q1–Q6. Iwan owns and sends this correspondence directly.
- **Questions:**
  - Q1: ESI formula
  - Q2: Gaussian vs empirical percentiles, and the 40-year window
  - Q3: EVI2 history, and the move to NOAA-20/21
  - Q4: FLDAS soil-moisture weights
  - Q5: CHIRPS v3 and SPI calibration
  - Q6: the example code they offered
  - Q7: suitability for small island states
- The verified references for Q1–Q6, and the likely questions back, are in [`ndmc-method-questions-references.md`](ndmc-method-questions-references.md).
- **Resolved 2026-10-12:** the "new synthetic/emulated data source" Iwan mentioned is NDMC's Southern-Africa Regional_Percentiles (https://droughtcenter.unl.edu/Outgoing/Regional_Percentiles/Southern_Africa/) — the generation-2 input already used by the Eswatini CDI (`eswatini-droughtmap-hub-cdi`). It is not a new source and does not change the Q1/Q3 wording.

---

## 6. Three workstreams (this folder)

All planning groups under **three top-level plan tasks**:

### Workstream 1 — Plan tasks for the global CDI data pipeline
Make the CDI computable **in-house** for any country (independence from NDMC).
- **Design:** [`cdi-inhouse-percentiles.md`](1-cdi-data-pipeline/cdi-inhouse-percentiles.md) (EPIC-2) — pipeline generations, measured access, decisions D-1…D-7, Pacific check (section 1.2b).
- **Sub-tasks:** [`1-cdi-data-pipeline/README.md`](1-cdi-data-pipeline/README.md) — **CDP-0 … CDP-6** (port → fetch → grid → derive → percentiles → self-validate → integrate).

### Workstream 2 — Plan tasks for porting V2 improvements to the generic repo
Bring the Eswatini hub v2 app features into the generic hub as **optional, country-agnostic modules** (backend-first, frontend iteratively — CDP-0 OQ-3).
- **Design:** [WS-2 plan](2-v2-porting/README.md) — optional modules (`DIH_MODULES`), `source/` as the country pack, weather-off → progress-only review map, the `v1_datasets` client table. Written against the Eswatini hub's code (file:line refs); re-map to `drought-map-hub/app` when executing.
- **Sub-tasks:** [`2-v2-porting/README.md`](2-v2-porting/README.md) — **DIH-1 … DIH-10** (v1_geonode → module system → config flags → country pack → map framing → admin label → client data → theming → setup-wizard theme+modules → v2 UI port).

### Workstream 3 — Plan tasks for multi-tenancy (hybrid)
Turn the single-tenant hub into a **multi-tenant** one (adapting Akvo MIS `MT-*`): one hub deployment serves many countries by subdomain, a shared GeoNode (category per tenant), a **central** multi-tenant CDI pipeline, and **self-service onboarding**. Standalone single-tenant deployment stays possible via the `default` tenant.
- **Design + tasks:** [`3-multi-tenancy/README.md`](3-multi-tenancy/README.md) — foundation + **MT-1 … MT-11** (tenant model → read isolation → write enforcement → subdomain routing → email-per-tenant → onboarding → branding → geonode attribution → jobs scoping → platform workspace *(optional)* → central pipeline).

**CDP-0 is the hinge:** it ports the pipeline (WS-1) and bootstraps the first WS-2 backend module (`v1_geonode`, DIH-1). **WS-3 reframes D-1** — see the decisions table and [3-multi-tenancy](3-multi-tenancy/README.md) section 5 for how it changes DIH-1/2/4/9/10 and CDP-0/CDP-6.

### Overall implementation order (15 epics, 5 per workstream)

Each workstream is **5 epics ≈ ~2 weeks**; the detailed `CDP-*` / `DIH-*` / `MT-*` docs are the phases inside each epic. The three tracks overlap — only the cross-workstream dependencies (dotted) force ordering between them.

```mermaid
flowchart LR
    subgraph WS1["WS-1 · CDI pipeline (~2w)"]
        direction LR
        C1["E1 CDP-0 port"] --> C2["E2 fetch+grid"] --> C3["E3 derive+pct"] --> C4["E4 validate"] --> C5["E5 integrate"]
    end
    subgraph WS2["WS-2 · v2 porting (~2w)"]
        direction LR
        V1["E1 module system"] --> V2["E2 geonode+storage"]
        V1 --> V4["E4 client data"]
        V1 --> V3["E3 country adapt"]
        V1 --> V5["E5 theming+UI"]
        V3 --> V5
    end
    subgraph WS3["WS-3 · multi-tenancy (~2w)"]
        direction LR
        M1["E1 tenant core"] --> M2["E2 routing+auth"] --> M3["E3 onboarding"]
        M1 --> M4["E4 surfaces"]
        M3 --> M5["E5 central pipeline"]
        M4 --> M5
    end
    C1 -. bootstraps .-> V2
    M1 -. Tenant model .-> V3
    V2 -. v1_geonode push .-> M4
    C5 -. pipeline .-> M5
    V2 -. push endpoint .-> M5
```

**Sequenced into phases** (WS-1's science track runs in parallel throughout):

1. **Foundation:** WS-1 **E1** (CDP-0 port) + WS-2 **E1** (module system). CDP-0 bootstraps DIH-1.
2. **Tenant core:** WS-3 **E1** (`Tenant` model + isolation) — unblocks the per-tenant country pack (WS-2 E3).
3. **Parallel build-out:** WS-2 **E2–E5** (single-tenant hub features) + WS-3 **E2–E4** (routing, onboarding, surfaces), while WS-1 **E2–E4** (fetch → derive → validate) runs on its own track.
4. **Converge:** WS-1 **E5** (pipeline integration) → WS-3 **E5** (central multi-tenant pipeline) last, since it needs the WS-1 pipeline, the WS-2 `v1_geonode` push, and the WS-3 tenant-config API.

*Deferred, outside the 15:* WS-3 **MT-10** (platform/ops console). Total ≈ **6 weeks** of focused work if run end to end, less where the three tracks overlap.

---

## 7. Next steps

1. ✅ Done (2026-10-12): local work committed/ignored on branch `chore/untrack-instance-config`; CDP-0 OQ-1 answered — no live non-Southern-Africa instance.
2. Execute **CDP-0** on a new branch, e.g. `feature/port-ndmc-cdi-pipeline`. It includes creating the new optional `v1_geonode` app (CDP-0 OQ-2 / D-4).
3. Copy `EARTHDATA_USERNAME`, `EARTHDATA_PASSWORD` and `ECMWF_API_KEY` into `drought-map-hub/cdi/.env`, and **accept the ERA5-Land licence on CDS now** (EPIC-2 OQ-4).
4. ⏱️ **Early & time-sensitive (independent of CDP-0):** pin a checksummed NDMC reference snapshot — build/run `fetch_ndmc_reference.py` (CDP-5) to capture the Eswatini `Regional_Percentiles` with SHA256 + `Last-Modified`. NDMC already re-published files once (11 Aug 2026 backfill); pinning now protects the self-validation baseline before it changes again.
5. CDP-1/CDP-2/CDP-3/CDP-4 and the CDP-6 wiring are ✅ done (see 9, 10); next is **CDP-5** (self-validate Eswatini against NDMC's published files) **without waiting for NDMC** — NDMC's reply only refines defaults. VNP13A3 history still needs capturing **before 1 Nov 2026**.
6. ✅ Decided (2026-10-12, CDP-0 OQ-3/4): no wholesale v2-app move — port backend APIs first, frontend iteratively; keep both CDI repos.
7. ✅ Done (2026-12-11): first live Namibia run validated end-to-end — fetch → CDI → GeoNode upload → portal sync → publication created "In Review" with per-administration drought classes. The pipeline now pushes `Raster.values` ([CDP-7](1-cdi-data-pipeline/CDP-7_pipeline-per-admin-values.md)), so the hub builds `initial_values` without a GeoNode download. Needs `country.topojson` provisioned into `cdi/config/` (gitignored, per instance).
8. ✅ Done (2026-12-14): GeoNode is now optional end to end ([CDP-8](1-cdi-data-pipeline/CDP-8_geonode-less-push.md), Layers 1–3). With `GEONODE_URL` unset the pipeline skips the GeoNode upload and pushes each local GeoTIFF's `values` keyed on `(category, year_month)` with no `geonode_id` (`/api/v1/rasters` upserts them with `geonode_id = NULL`); the pipeline no longer hard-fails without GeoNode. An admin publishes a GeoNode-less raster through the normal picker, resolved by hub `raster_id` instead of `geonode_id`. Realises the "GeoNode-independent" final design in [DIH-1](2-v2-porting/DIH-1_v1-geonode-optional-app.md) section 11.
9. ✅ Done (2026-12-15): **CDP-2** complete ([CDP-2](1-cdi-data-pipeline/CDP-2_grid-bounds-regrid.md), PR [#40](https://github.com/akvo/drought-map-hub/pull/40)) — fixed 0.05° country grid (`GRID_STEP`, NDMC-aligned axes), continuous 0–360° longitude for antimeridian countries (Fiji), and a regrid stage ([regrid.py](../../cdi/src/cdi-scripts/libs/regrid.py)/[regrid_raw.py](../../cdi/src/cdi-scripts/regrid_raw.py)): bilinear (FLDAS/ERA5-Land), area-weighted mean (VIIRS, georeferenced from the tile id and mosaicked across all tiles), identity (CHIRPS), with the <50 %-valid → −9999 rule. Validated end-to-end on real Namibia data for all three methods (~82.6 %). Both open questions resolved: OQ-1 (GeoNode accepts an x-origin > 180° GeoTIFF at ingestion — no antimeridian split) and OQ-3 (VIIRS georeference + mosaic). Also fixed a live-caught FLDAS bug (DAP4 constraint missing the `/X`,`/Y` coordinate arrays).
10. ✅ Done (2026-12-15): **CDP-3 + CDP-4 + CDP-6 core wiring** — the in-house percentile chain is now the only path. [CDP-3](1-cdi-data-pipeline/CDP-3_index-derivation.md) ([indices.py](../../cdi/src/cdi-scripts/libs/indices.py)/[derive_indices.py](../../cdi/src/cdi-scripts/derive_indices.py)) derives SPI-3/SM/EVI2/ESI per month; [CDP-4](1-cdi-data-pipeline/CDP-4_baseline-percentile-engine.md) ([percentiles.py](../../cdi/src/cdi-scripts/libs/percentiles.py)/[STEP_0110](../../cdi/src/cdi-scripts/STEP_0110_compute_inhouse_percentiles.py)) ranks them (gaussian/empirical) against a frozen baseline vintage, writing the unchanged `STEP_0100_*_pct_rank_{region}.nc` contract. [CDP-6](1-cdi-data-pipeline/CDP-6_pipeline-integration.md): `STEP_0000` runs regrid→derive→STEP_0110→0301→0303 (no NDMC ingest), `job.sh rebuild-baseline <year>` added, product-profile GeoTIFF tag (D-7), dead code removed (STEP_0104/0204, subgrid/hdf/statistics_operations), onboarding runbook [docs/onboarding-a-country.md](../../onboarding-a-country.md). Validated live on Fiji: SPI maps across the antimeridian; ESI/SM correctly all-nodata under the 10-year baseline floor (only ~2 years fetched). Still open: fetch the full 40-yr/14-yr history for a non-nodata CDI, the EVI2 sensor offset (deferred), and the Eswatini production cutover (gated on CDP-5).

---

## 8. Related repos and paths

| Repo | Role |
|---|---|
| `akvo/drought-map-hub` | **Target**: generic DIH (app + cdi + geonode + rundeck) |
| `akvo/eswatini-droughtmap-hub-cdi` | Source of the current pipeline (CDP-0); its `docs/` holds the NDMC mail thread |
| `akvo/eswatini-droughtmap-hub` | The Eswatini hub v2, where these docs were written and where the EPIC-1 code refs point |
