# Global DIH — 1. CDI data pipeline

> The main blocker for taking DIH beyond Eswatini.
> Today we download ready-made percentiles from NDMC, and NDMC only publishes Southern Africa.
> This workstream computes the four CDI inputs ourselves from raw data, so any country can get a CDI.

**Parent design**: [EPIC-2 — In-house CDI input percentiles](cdi-inhouse-percentiles.md)
**Hub-side counterpart**: [EPIC-1 — Multi-country deployment](../2-v2-porting/README.md) · sibling workstream index [2 — Port V2 improvements](../2-v2-porting/README.md)
**Executed in**: **`akvo/drought-map-hub`** (the generic, multi-country DIH), folder `cdi/`. It is not executed in the Eswatini repos.
**Source of the current pipeline code**: `akvo/eswatini-droughtmap-hub-cdi` `main @ e3651e9`, ported first by [CDP-0](CDP-0_port-eswatini-pipeline.md).
**Status**: Build. The CDP-S spike **passed (2026-12-07, GO)** — sources, math and baseline confirmed on Eswatini (ESI r 0.87, SPI r 0.96 on CHIRPS v3.0). The production build (CDP-0 → CDP-6) proceeds on working defaults; NDMC's method replies only refine, never block (D-1).

> **Path convention**: new files in CDP-1 … CDP-6 are written with their post-port paths (`cdi/src/cdi-scripts/…`, `cdi/src/background-jobs/…`). References to *existing* code with line numbers point at the eswatini source until CDP-0 lands.

---

## Summary

- **Today**: we download NDMC's ready-made percentiles, which cover Southern Africa only.
- **Change**: compute the 4 CDI inputs ourselves from raw data (rainfall, evaporation, soil moisture, vegetation), so any country works.
- **Order**: first a test run on Eswatini, compared against NDMC's numbers. Then NDMC reviews our method.
- **Watch out**: NASA stops delivering VNP13A3, the vegetation product we planned to use, on **1 Nov 2026**. We use its successor, VJ113A3, from the start.

---

## Sub-tasks (5 epics)

The per-task docs under each epic are its phases/checklist. Unlike WS-2, **E2–E4 are mostly new in-house computation, not a port** — the Eswatini code only covers the NDMC path — so they are not slashed to "wiring".

| # | Epic | Phases (detail docs) | Estimate |
|---|---|---|---|
| **E1** | Port the Eswatini pipeline into the generic hub | [CDP-0](CDP-0_port-eswatini-pipeline.md) (Docker/Rundeck/wizard wiring; LST/NDVI→ESI/EVI2 rename) | ~2d (a port) |
| **E2** | Raw fetch + grid/regrid | [CDP-1](CDP-1_raw-data-fetch.md) CHIRPS/FLDAS/ERA5-Land/VIIRS adapters · [CDP-2](CDP-2_grid-bounds-regrid.md) 0.05° grid, bounds snap, antimeridian, regrid | ~2–3d |
| **E3** | Index derivation + percentile engine | [CDP-3](CDP-3_index-derivation.md) SPI-3/SM/EVI2 splice/ESI · [CDP-4](CDP-4_baseline-percentile-engine.md) frozen baselines + Gaussian/empirical percentiles + STEP_0100 contract | ~2–3d |
| **E4** | Eswatini self-validation + NDMC review | [CDP-5](CDP-5_eswatini-validation.md) in-house vs NDMC report (cell/Inkhundla/D-class), PASS/FAIL, review email | ~1–2d |
| **E5** | Pipeline integration | [CDP-6](CDP-6_pipeline-integration.md) in-house as the only path (NDMC retired to CDP-5 validation, D-8), incremental runs, yearly baseline roll, onboarding runbook, dead-code removal | ~1–2d |

**WS-1 total ≈ 2 weeks.** E2–E4 carry the real uncertainty (new science + external APIs); E1/E5 are the port/integration bookends.

**Follow-up discovered during integration (implemented):** [CDP-7](CDP-7_pipeline-per-admin-values.md) — the pipeline reduces each raster to per-administration `values` and pushes them to `/api/v1/rasters`, so the hub populates `Raster.values` and creates publications without a live-GeoNode download (realises [DIH-1](../2-v2-porting/DIH-1_v1-geonode-optional-app.md) section 11). Needs `country.topojson` provisioned into `cdi/config/`; the GeoNode download (worker-reachable `GEONODE_BASE_URL`) remains only as a fallback.

**Follow-up — GeoNode genuinely optional (implemented):** [CDP-8](CDP-8_geonode-less-push.md) — when `GEONODE_URL` is unset the pipeline skips the GeoNode upload and pushes each local GeoTIFF's `values` to the hub keyed on `(category, year_month)` with no `geonode_id`; `/api/v1/rasters` upserts such rasters with `geonode_id = NULL`. An admin then publishes a GeoNode-less raster through the normal picker (resolved by hub `raster_id`, not `geonode_id`). The pipeline no longer hard-fails for lack of GeoNode and no publication step needs it (Layers 1–3 complete).

---

## Order of work

```mermaid
flowchart LR
    E1["E1 · CDP-0 port"] --> E2["E2 · CDP-1+2 fetch+grid"]
    E2 --> E3["E3 · CDP-3+4 derive+percentiles"]
    E3 --> E4["E4 · CDP-5 self-validate"]
    E4 --> E5["E5 · CDP-6 integrate"]
    NDMC(["NDMC method review"]) -. "refines defaults only — never gates" .-> E4
```

**Lightest first — before committing to the build:** [CDP-S](CDP-S_sources-math-spike.md) is a throwaway laptop spike (Eswatini, ESI first, a few months) that gives the one number proving we use the right sources and the right math — in-house vs NDMC. It is EPIC-2 section 11's *Spike* rows done as a genuine throwaway, not CDP-0…6. CDP-0 → CDP-6 are the production build that follows only if it passes.

**— CDP-S PASSED 2026-12-07 (GO).** In-house ESI reproduces NDMC at median r 0.87 and SPI at r 0.96 on CHIRPS v3.0 (report: [`spike/REPORT.md`](../../../spike/REPORT.md), 2-min version [`spike/SUMMARY.md`](../../../spike/SUMMARY.md)). The spike code in `spike/` stays throwaway; what follows is lifting each thing it proved into the production pipeline.

### From spike to production code — which subtask carries each proven piece

The spike settled sources, math, and baseline on a laptop. CDP-0 → CDP-5 move those findings into `cdi/` as real pipeline code; CDP-6 then wires the result into the hub. CDP-0 is the prerequisite port (it carries no spike code, but the ported pipeline is where CDP-1…CDP-5 land).

| Spike piece (throwaway, in `spike/`) | What it proved | Productionised by |
|---|---|---|
| — (no spike code) | the existing NDMC-path pipeline must exist in the generic hub first | **[CDP-0](CDP-0_port-eswatini-pipeline.md)** — port Eswatini pipeline into `cdi/` (prerequisite) |
| `fetch_era5land` (CDS ERA5-Land `e`/`pev`), `read_chirps_window` (CHIRPS **v3.0** `/vsicurl`) | right **sources** and that they are reachable | **[CDP-1](CDP-1_raw-data-fetch.md)** — CHIRPS/FLDAS/ERA5-Land/VIIRS adapters |
| Eswatini bbox + 0.05° windowed read | grid alignment to NDMC pixel centres | **[CDP-2](CDP-2_grid-bounds-regrid.md)** — 0.05° grid, bounds snap, regrid |
| `inhouse_spi` (gamma SPI-3), `inhouse_esi` (ET/PET ratio, ±3σ, Φ) | right **math** for both calculation styles | **[CDP-3](CDP-3_index-derivation.md)** — SPI/SM/EVI2/ESI derivation |
| rolling 40-yr baseline + Gaussian Φ(z) percentiles | right **baseline + percentile method** | **[CDP-4](CDP-4_baseline-percentile-engine.md)** — frozen baselines + percentile engine |
| `compare()` + `read_ndmc` cell-by-cell metrics (r, bias, D-class) | the **validation harness** that produced the GO | **[CDP-5](CDP-5_eswatini-validation.md)** — self-validation against NDMC's **published** files (cell/Inkhundla/D-class); the PASS is the go/no-go |

**Before the build:** CDP-0. The owner must first commit or stash the uncommitted local work in `drought-map-hub`: the Kenya config, `country.topojson`, `CDIMap.js`, and the others listed in CDP-0 section 1.

**In-house first — build with working defaults, do not wait for NDMC (after CDP-0):**
- CDP-2 (grid);
- CDP-1 (all four adapters; product choice is a config value);
- CDP-3 (SPI, SM, EVI2 — and ESI with its provisional default);
- CDP-4 (both methods);
- CDP-5 self-validation against NDMC's **published** Eswatini files (needs no NDMC reply).

**NDMC answers only refine (never block):**
- the ESI formula (CDP-3) — provisional default used meanwhile;
- the default percentile method (CDP-4) — Gaussian default, both methods reported;
- NDMC's review of the CDP-5 report sharpens confidence, but the CDP-5 **self-validation PASS** is the go/no-go for CDP-6 — not NDMC's reply.

**Hard date:** VNP13A3 ends on 1 Nov 2026. CDP-1 must fetch the 2012 → Oct 2026 VNP13A3 history and the 2018 → VJ113A3 overlap.

---

## Decisions already made

| Ref | Decision | Date |
|---|---|---|
| EPIC-2 D-1 | In-house first: build with working defaults, self-validate against NDMC's published files, NDMC's reply only refines (never blocks) | 2026-09-30, rev 2026-10-06, in-house-first 2026-10-28 |
| EPIC-2 D-2 | Baseline per component: 40 years for SPI/ESI/SM, 14 years for EVI2 (VIIRS) | 2026-09-30 |
| EPIC-2 D-5 | Keep the 0.05° grid and the STEP_0100 output contract | 2026-09-30 |
| EPIC-2 D-7 | Full CDI where the data supports it; SPI-only (a rainfall index) for atoll states such as the Marshall Islands | 2026-10-06 |

---

## Method details still being confirmed with NDMC

Each already has a working default, so none blocks execution (in-house-first, EPIC-2 D-1). NDMC's answers only refine them.

| Method detail | Working default meanwhile | Affects |
|---|---|---|
| ESI formula; ERA5 vs ERA5-Land; the ±3σ cap | ET/PET from ERA5-Land, clipped ±3σ | CDP-1, CDP-3 |
| Percentile method (Gaussian vs empirical) and the rolling 40-year window | Gaussian, refreshed yearly | CDP-4, CDP-5 |
| EVI2 long history / sensor transition (NOAA-20/21) | 14-year VIIRS baseline | CDP-1, CDP-3 |
| Soil-moisture layer weights (FLDAS 0–100 cm) | 0.1/0.3/0.6 root zone | CDP-3 |
| ~~CHIRPS version (v2 vs v3)~~ **resolved 2026-12-07 (CDP-S): CHIRPS-3.0** — v3.0 matches NDMC (SPI median r 0.96 vs 0.58 on v2.0); normals move to v3.0 too | CHIRPS-3.0 | CDP-1, CDP-3 |
| Example download/processing code from NDMC | not needed | CDP-1 |
| Small-island suitability | answered 2026-10-28 (station-based) | EPIC-2 D-7, CDP-6 |

---

## Key measured facts (so nobody re-checks them)

| Fact | Measured |
|---|---|
| NDMC `Regional_Percentiles` lists only `Southern_Africa` | 2026-09-30 |
| All four NDMC inputs now start in 2012, and EVI2 has all 12 months (backfilled 11 Aug 2026) | 2026-10-06 |
| CHIRPS-2.0 COG windowed read gives Eswatini as 44×44 cells, with no full download | 2026-10-12 |
| In-house SPI matches NDMC's `chirps_spi_3mn` on **CHIRPS v3.0** (median r 0.96), not v2.0 (0.58) — so NDMC uses v3.0 | 2026-12-07 |
| FLDAS bbox subset via Earthdata Cloud OPeNDAP is 45 KB per month; the on-prem `hydro1` OPeNDAP returns 410 | 2026-09-30 |
| FLDAS global has no PET variable, so ESI needs ERA5(-Land) | 2026-09-30 |
| Earthdata login (hub `.env`) reaches LP DAAC and GES DISC | 2026-09-30 |
| Marshall Islands: FLDAS has 0 land cells; CHIRPS has data. Fiji crosses 180° | 2026-10-06 |
| `config_reader` grid is empty for `w_lon > e_lon`, so it breaks for antimeridian countries | 2026-10-12 |
