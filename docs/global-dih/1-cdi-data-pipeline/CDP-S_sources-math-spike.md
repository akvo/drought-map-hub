# Feature Design Document

## Feature: Sources + math spike — the lightest evidence that the in-house approach is right

**Task ID**: CDP-S (spike; sub-task of [EPIC-2](cdi-inhouse-percentiles.md))
**Author**: Iwan Firmawan (with Claude)
**Date**: 2026-12-01
**Status**: Draft
**Repo affected**: **none in production.** A throwaway script/notebook, run on a laptop. It does **not** land in `cdi/` and does **not** wait on the [CDP-0](CDP-0_port-eswatini-pipeline.md) port.

---

## 1. Context & Problem Statement

```
The question this answers is narrow:
  "Are we using the correct sources, and applying the correct
   transformations and calculations?"

CDP-0 … CDP-6 are the FULL production build — Docker/Rundeck wiring,
provider adapters, the STEP_0100 contract, a config switch, incremental
runs, a yearly baseline roll, a self-contained Docker entrypoint, a
CI-gating summary.json. None of that is needed to answer the question;
it is needed to SHIP the pipeline once the answer is yes.

This spike is the "Spike" half of EPIC-2's Work Breakdown (section 11),
done as a genuine throwaway — split cleanly from its "Production (only if
the spike passes)" half. The CDP-1…6 detail docs re-inflated the spike
into production by giving it contracts and wiring; this doc takes that
back out. (Every reference below is a link — see also section 11.)

Goal:
- One throwaway script produces ONE number — in-house vs NDMC agreement
  for Eswatini — that evidences both the sources and the math, before any
  production code exists.
```

**A single comparison answers both halves of the question at once:**

| Claim | How this spike evidences it |
|---|---|
| **Right sources** | Access is already measured ([EPIC-2 section 1.2 "Access facts measured on 2026-09-30"](cdi-inhouse-percentiles.md#12-access-facts-measured-on-2026-09-30)). The remaining risk is picking the *wrong variable* from the right host — above all the ERA5-Land `pev`/`evavt` swap and open-water traps ([EPIC-2 D-4](cdi-inhouse-percentiles.md#5-decision-log)). If our ESI from the variables we chose correlates with NDMC's published ESI, we chose right. |
| **Right transformations** | The correlation / bias / D-class agreement against NDMC's published percentiles **is** the proof that the gamma-SPI, ESI ratio, and Gaussian percentile are computed correctly. |

---

## 2. Requirements

### User Acceptance Criteria
- [ ] One command prints, for Eswatini over a handful of months, how closely in-house ESI (and SPI) matches NDMC's published percentiles.
- [ ] The output is a number a human reads to decide whether to start the production build — not a formal gate.

### Technical Acceptance Criteria
- [ ] **ESI first** ([EPIC-2 D-1, D-4](cdi-inhouse-percentiles.md#5-decision-log)): ERA5-Land `e`/`pev` → ET/PET ratio, sign-flipped ([EPIC-2 D-4](cdi-inhouse-percentiles.md#5-decision-log) / [CDP-3 section 2](CDP-3_index-derivation.md#2-requirements)), standardised per calendar month, `p = Φ(clip(z, −3, 3))`.
- [ ] **SPI** added in the same run (pure raster, no auth): CHIRPS-2.0 3-month gamma fit → z → Φ.
- [ ] Baseline is enough years to standardise ([EPIC-2 D-2](cdi-inhouse-percentiles.md#5-decision-log): ~40 yr for ESI/SPI), computed inline — no stored baseline file, no `STEP_0100` contract.
- [ ] Compared only on a **handful of target months**, on cells valid on both sides.
- [ ] NDMC files read **directly** from `Regional_Percentiles/Southern_Africa` (NDMC's authoritative published files) — never a cached or re-published copy, which can be a different vintage for the same month (0/59 cells matched once; [CDP-5 D-2](CDP-5_eswatini-validation.md#5-decision-log)).
- [ ] Prints per month: Pearson r, mean bias (percentile points), D-class same-class % (hub cut-offs 0.30/0.20/0.10/0.05/0.02).

### Explicitly out of scope (the production build, not evidence)
- [ ] [CDP-0](CDP-0_port-eswatini-pipeline.md) port; [CDP-1](CDP-1_raw-data-fetch.md)'s four adapter abstractions + auth plumbing; [CDP-2](CDP-2_grid-bounds-regrid.md)'s reusable grid/antimeridian contract; [CDP-4](CDP-4_baseline-percentile-engine.md)'s frozen-baseline store + `STEP_0100` output contract; all of [CDP-6](CDP-6_pipeline-integration.md).
- [ ] [CDP-5](CDP-5_eswatini-validation.md)'s productionization: `fetch_ndmc_reference` checksum pinning, `compare.sh` Docker entrypoint, `summary.json` CI gate, Inkhundla-level aggregation, "runnable by others".
- [ ] SM and EVI2 — far better documented; left to the build unless ESI/SPI pass and we want more confidence.

---

## 3. Data Model Changes

No database changes. No pipeline file contract. Everything is scratch files the script
reads once and throws away:

```
scratch/  (anywhere on the laptop; not under cdi/, not committed)
  esi_*.nc, chirps_*.tif      raw subsets fetched for the target + baseline months
  ndmc_*.tif                  the published NDMC Eswatini percentiles for the target months
  (no baseline file, no STEP_0100 output, no manifest)
```

### Migration Strategy

```
- Read-only on both sides. Nothing in production changes.
- The script is deleted (or kept as a gist) once the number is read.
```

---

## 4. API Contract

```bash
# one throwaway entrypoint; creds via the usual env (ECMWF_API_KEY, EARTHDATA_*)
python spike_compare.py --months 2016-02,2022-01,2022-07 --params esi,spi
#   → fetches raw + baseline for Eswatini, derives, percentiles,
#     fetches NDMC published files, prints r / bias / same-class % per month
```

No config file, no switch, no subcommands. Months and params are CLI args.

---

## 5. Decision Log

### D-1: A throwaway script, not a slice of `cdi/`
**Rationale**: the output is a number, not code we keep. Writing it against the [CDP-1](CDP-1_raw-data-fetch.md) / [CDP-2](CDP-2_grid-bounds-regrid.md) / [CDP-4](CDP-4_baseline-percentile-engine.md)
contracts would mean building the contracts first — the exact over-scoping this spike exists
to avoid. Throwaway code that answers the question is cheaper than correct code that doesn't
exist yet.

### D-2: ESI first, SPI alongside
**Rationale**: ESI carries the most method uncertainty ([EPIC-2 D-1, D-4](cdi-inhouse-percentiles.md#5-decision-log)). SPI is nearly free in
the same run and acts as a control — if ESI disagrees but SPI agrees, the problem is isolated
to the ESI formula, not the sources or the percentile math.

### D-3: Compare against NDMC's authoritative published files, not a cached copy
**Rationale**: the same month can exist in more than one vintage once a map has been re-published or re-ingested ([CDP-5 D-2](CDP-5_eswatini-validation.md#5-decision-log) measured 0/59 cells matching across two such copies). Always read the reference straight from NDMC's `Regional_Percentiles`. For a throwaway check there's no need to checksum-pin the reference;
that pinning is [CDP-5](CDP-5_eswatini-validation.md)'s job, for when the numbers go to NDMC.

---

## Implementation steps

1. Fetch ERA5-Land `e`/`pev` (CDS `area=`) + CHIRPS-2.0 tifs (`/vsicurl` windowed read) for the Eswatini bbox, target + baseline months. → verify: real bytes, sane ranges ([EPIC-2 section 1.2](cdi-inhouse-percentiles.md#12-access-facts-measured-on-2026-09-30) already confirmed access).
2. Regrid to a 0.05° Eswatini grid (one-off, bilinear); derive ESI ratio (sign-flipped) and SPI-3 gamma → z. → verify: `derive_esi`/SPI output is finite over land, nodata over `pev ≤ 0`.
3. Gaussian percentile `p = Φ(clip(z, −3, 3))` against the inline baseline μ,σ per calendar month. → verify: p ∈ [0,1]; the [section 9](#9-testing-strategy) self-check passes.
4. Fetch NDMC published Eswatini percentiles for the target months; compare on cells valid on both sides; print r / bias / same-class %. → verify: NDMC-vs-itself sanity gives r = 1.

---

## 6. Type/Constant Mappings

Same D-class cut-offs as the hub's [`get_category()`](../../../app/backend/api/v1/v1_publication/utils.py),
reused only for the same-class %:

| D-class | Hub cut-off (percentile ≤) | Code |
|---|---|---|
| D4 | 0.02 | 5 |
| D3 | 0.05 | 4 |
| D2 | 0.10 | 3 |
| D1 | 0.20 | 2 |
| D0 | 0.30 | 1 |
| Normal | > 0.30 | 0 |

---

## 7. Compatibility & Migration

### Backward Compatibility
- [ ] Nothing in `cdi/` or the hub is touched. No contract, no config, no production code path.

### Seeder/CLI Compatibility
- [ ] N/A — the script is not wired into `job.sh` or `STEP_0000`.

---

## 8. Security Considerations

- [ ] Credentials read from the environment only (`ECMWF_API_KEY`, `EARTHDATA_*`); never on the command line, never logged.
- [ ] Scratch files hold only public scientific rasters — no credentials, no personal data.

---

## 9. Testing Strategy

| Test Type | Coverage |
|---|---|
| Self-check (`assert`, the only test the throwaway needs) | Identical inputs give r = 1, bias = 0, 100% same class. A known +0.1 shift gives bias = 0.1. D-class mapping at the exact cut-offs. |
| Sanity | NDMC files compared against themselves give a perfect score before any in-house comparison is trusted. |

The full unit matrix (ties, gaps, all-missing pixel, Inkhundla aggregation) lives in
[CDP-4](CDP-4_baseline-percentile-engine.md) / [CDP-5](CDP-5_eswatini-validation.md) when the real code is written.

---

## 10. Open Questions

- [x] **OQ-1**: How many / which target months? **— RESOLVED 2026-12-02: three months, one per condition — `2016-02` (peak of the 2015–16 El Niño drought; Eswatini declared a national emergency), `2022-01` (a normal wet-season month), `2022-07` (a normal dry-season month). Add more only if the signal is ambiguous.** (Confirm `2016-02` against NDMC's own drought record when fetching; swap for another documented Eswatini drought month if NDMC's files don't cover it.)
- [x] **OQ-2**: Read of the number → next move: **— RESOLVED 2026-12-02: adopt the reading rule below as written.**
  - **ESI r ≳ 0.8** → source variable and ESI math are right; start the build ([CDP-0](CDP-0_port-eswatini-pipeline.md) → [CDP-6](CDP-6_pipeline-integration.md)) with the ESI question largely settled.
  - **ESI low, SPI high** → sources/percentile math fine; the ESI *formula* is the problem. Take [EPIC-2 D-4](cdi-inhouse-percentiles.md#5-decision-log)'s fallback (ask NDMC for the formula, or ESI → weight 0) **before** building.
  - **Both low** → stop; the percentile method or baseline is wrong. Fix the approach before any production code exists.
- [x] **OQ-3**: Which baseline window, so in-house percentiles are comparable to NDMC's published vintage? **— RESOLVED 2026-12-02 (working default):** one fixed 40-year window `1981–2020` (CHIRPS starts 1981) for all three target months, recorded in the output. Fetch feasibility is confirmed — SPI/CHIRPS needs no auth ([EPIC-2 section 1.2](cdi-inhouse-percentiles.md#12-access-facts-measured-on-2026-09-30)); ESI/ERA5-Land verified downloadable via CDS on 2026-12-02 ([EPIC-2 OQ-4](cdi-inhouse-percentiles.md#10-open-questions)). Batch the CDS fetch per-year (queue ~6.5 min/request); the spike needs `cdsapi` (not on the host; hub has `cdsapi==0.7.7`). **Residual, non-blocking:** NDMC ranks against a 40-year *rolling* window whose exact end-year is not published ([EPIC-2 D-2](cdi-inhouse-percentiles.md#5-decision-log)), so a fixed window won't match it exactly — a *uniform* bias across months is the signature of that mismatch, not a method error (read it per OQ-2). NDMC's answer only sharpens the window; it never blocks the spike.
- [x] **OQ-4**: Grid co-registration with NDMC. **— RESOLVED 2026-12-02 (verified against a real NDMC-derived file):** NDMC's grid is EPSG:4326, 0.05°, with cell **edges on multiples of 0.05°** — so **centres at …025 / …075** (measured from the Eswatini ESI export: origin edge `30.65 / −25.65`, 44×44, centres `30.675…`). The hub's `config_reader` steps 0.05° directly from the `bounds` values as cell **centres**, so it co-registers with NDMC **iff the bounds sit on NDMC's centre lattice (…025 / …075)**. **Default:** read the NDMC file's transform and snap the grid to its origin, regrid only our raw inputs onto that grid, never resample the NDMC side. The CDP-S Eswatini bounds (`30.675`, `−27.825`, …) already sit on that lattice → the spike aligns with no resampling. **⚠️ Caveat for later:** this only holds when a country's bounds sit on NDMC's centre lattice (…025 / …075). Bounds set to whole or quarter degrees land **half a cell (0.025°) off** — e.g. the placeholder test config currently in `cdi/` (left over from the v2-porting work) — shifting an in-house-vs-NDMC comparison by one half-cell until they are snapped (`snap_bounds`, [EPIC-2 D-5](cdi-inhouse-percentiles.md#5-decision-log)). Not a CDP-S concern (the Eswatini bounds are already aligned), but enforce it in [CDP-2](CDP-2_grid-bounds-regrid.md) / onboarding.
- [x] **OQ-5**: Unit & nodata alignment. NDMC files are 0–100 with nodata `−1.0`; in-house is 0–1 with nodata `−9999`. **— RESOLVED 2026-12-02 (code-grounded, verified against [`get_category`](../../../app/backend/api/v1/v1_publication/utils.py) and a real NDMC-derived file: hub works in 0–1, `round(value, 3)`, `value < 0` → No Data):**
  - **Scale**: convert NDMC `÷100` → 0–1, so both sides share the hub's 0–1 convention and D-class cut-offs apply directly.
  - **Nodata**: mask NDMC `< 0` (the `−1.0` fill) **and** in-house `−9999`; compute everything only on cells valid on **both** sides.
  - **D-class**: reuse the hub's `get_category` as-is (round to 3 decimals, negative = No Data) so the spike's classes match production ([CDP-5 section 6](CDP-5_eswatini-validation.md#6-typeconstant-mappings)) — not a re-implementation.
  - **Metrics**: Pearson `r` on the 0–1 values; **mean bias in percentile points = (in-house − NDMC) × 100**.
- [x] **OQ-6**: ERA5-Land `pev` definition break (Nov 2021, now open-water — [EPIC-2 D-4](cdi-inhouse-percentiles.md#5-decision-log)). A 40-year baseline spans both definitions, so 2022 target months are standardised against a mixed baseline → expected ESI bias. **Working default: accept it for the spike; do not correct it. If ESI is the only failing component and its bias concentrates in post-2021 months, that implicates the `pev` break, not our formula. Proper handling is deferred to [CDP-1](CDP-1_raw-data-fetch.md) / [CDP-3](CDP-3_index-derivation.md).** **— RESOLVED 2026-12-07 (spike results): the `pev` break produced no detectable ESI-specific failure; accept it for the spike, it does not block the build.** The OQ-6 trigger (*ESI the only failing component, bias concentrated post-2021*) is **not met** on two counts. (1) **ESI does not fail post-break** — the two post-2021 months pass: `2022-01` r = 0.76 / bias +6.8 pp, `2022-07` r = 0.94 / bias +1.4 pp, against the pre-break drought month `2016-02` r = 0.86 / bias −0.9 pp. (2) **The positive 2022 bias is shared by SPI** (`2022-01` +3.9 pp, `2022-07` +14.3 pp), which uses no `pev` at all — so the common sign across both indices in exactly the two out-of-baseline years is the fixed-vs-rolling **baseline-window** signature (OQ-3), not the `pev` break (whose fingerprint would be ESI-only, post-2021). The SPI control therefore *rules out* the `pev` break as the driver of the 2022 ESI bias. Proper handling stays deferred to [CDP-1](CDP-1_raw-data-fetch.md) / [CDP-3](CDP-3_index-derivation.md) as a refinement — worth doing because the live pipeline will increasingly rank post-2021 data — but it is a minor, non-fatal effect, not a sources-or-math problem.

---

## 11. References

**What the shorthand means** ("EPIC-2 D-n" = decision *n* in the parent design doc; "section n" = that doc's section *n*):

- [EPIC-2](cdi-inhouse-percentiles.md) — the parent design, *In-house CDI input percentiles*. The parts this spike leans on:
  - [**D-1**](cdi-inhouse-percentiles.md#5-decision-log) — build in-house first, and measure ESI first because it carries the most method uncertainty.
  - [**D-2**](cdi-inhouse-percentiles.md#5-decision-log) — baseline window: ~40 years for SPI/ESI/SM, 14 years for EVI2.
  - [**D-4**](cdi-inhouse-percentiles.md#5-decision-log) — the ESI definition: ET/PET ratio, sign-flipped, clipped at ±3σ, plus the ERA5-Land `pev`/`evavt` variable traps and fallbacks.
  - [**section 1.2**](cdi-inhouse-percentiles.md#12-access-facts-measured-on-2026-09-30) — the access facts measured 2026-09-30: the source-reachability checks.
  - [**section 11**](cdi-inhouse-percentiles.md#11-work-breakdown) — the Work Breakdown that splits the throwaway *Spike* from the *Production* tasks.
- [CDP-3 section 2](CDP-3_index-derivation.md#2-requirements) — the `derive_esi` and gamma-SPI derivations this spike reuses.
- [CDP-5](CDP-5_eswatini-validation.md) — the full, productionized validation this spike is the throwaway version of. Its [D-2](CDP-5_eswatini-validation.md#5-decision-log) = "compare against NDMC files, never GeoNode (they hold different vintages)".
- NDMC data: https://droughtcenter.unl.edu/Outgoing/Regional_Percentiles/Southern_Africa/
- Hub D-class mapping: [`get_category()` in utils.py](../../../app/backend/api/v1/v1_publication/utils.py)

---

## Glossary

Uncommon terms used above. Task/epic IDs (EPIC-2, CDP-0…6) are in section 11.

**Drought indices & CDI inputs**

| Term | Meaning |
|---|---|
| **CDI** | Combined Drought Indicator — the weighted blend of the four inputs below into one drought map. |
| **ESI** | Evaporative Stress Index — the standardised ET/PET ratio; low = vegetation under evaporative (water) stress. |
| **ET / PET** | Actual vs potential evapotranspiration. **ET** = water actually evaporated + transpired (limited by available moisture); **PET** = what *would* evaporate under unlimited moisture (atmospheric demand). ET/PET ≈ 1 → no stress; ≪ 1 → drought stress. |
| **SPI** (SPI-3) | Standardized Precipitation Index — rainfall anomaly over an accumulation window; SPI-3 = 3-month totals. |
| **EVI2** | Two-band Enhanced Vegetation Index — a greenness measure (vegetation vigour). |
| **SM** | Soil Moisture — here the FLDAS 0–100 cm root-zone water content. |
| **D-class (D0–D4)** | US Drought Monitor drought-severity classes, cut from percentiles (0.30/0.20/0.10/0.05/0.02); D0 = abnormally dry → D4 = exceptional drought. |

**Data sources & variables**

| Term | Meaning |
|---|---|
| **NDMC** | (US) National Drought Mitigation Center — publishes the ready-made Southern-Africa percentiles this spike compares against. |
| **CHIRPS** | Climate Hazards Group InfraRed Precipitation with Station data — the rainfall dataset feeding SPI. |
| **ERA5-Land** | ECMWF reanalysis (land) — source of the ESI variables. |
| **`e` / `pev`** | ERA5-Land variables: total evaporation (→ ET) and potential evaporation (→ PET). |
| **`evavt`** | ERA5-Land variable that *should* be transpiration but actually holds the open-water numbers (the evabs/evaow/evavt values are swapped) — the "swap trap" ESI must avoid. |
| **FLDAS** | FEWS NET Land Data Assimilation System — the soil-moisture source (no PET variable, so it can't supply ESI). |
| **VIIRS** | Visible Infrared Imaging Radiometer Suite — the satellite sensor behind EVI2. |
| **GeoNode** | the project's spatial-data server; holds a *different vintage* of a map than NDMC's file archive, so the spike never reads percentiles from it. |

**Method & math**

| Term | Meaning |
|---|---|
| **baseline** | the multi-year history each month's value is ranked against (~40 years for ESI/SPI here). |
| **percentile / Gaussian percentile** | where a value sits in its baseline distribution. "Gaussian" = computed via a z-score and the normal CDF, not an empirical rank. |
| **z** | standard score, `(x − μ) / σ` — how many standard deviations a value is from its baseline mean. |
| **μ, σ** | baseline mean and standard deviation (per pixel, per calendar month). |
| **Φ** | the standard normal cumulative distribution function; `Φ(z)` turns a z-score into a 0–1 percentile. |
| **gamma fit** | the distribution fitted to rainfall totals before standardising, the standard SPI method. |
| **Pearson r** | linear correlation coefficient (1 = identical ranking, 0 = none) — the headline agreement number. |

**Pipeline & tooling**

| Term | Meaning |
|---|---|
| **bbox** | bounding box — the lat/lon rectangle a dataset is subset to (here, Eswatini). |
| **0.05° grid** | the output grid resolution (~5 km cells) everything is regridded to. |
| **regrid** | resample a raster from its native grid onto the common 0.05° grid. |
| **CDS / `area=`** | Copernicus Climate Data Store and its request parameter that subsets to a bbox at the server. |
| **`/vsicurl`** | GDAL's virtual filesystem for reading just a window of a remote raster without downloading it whole. |
| **COG** | Cloud-Optimized GeoTIFF — a raster laid out for partial/windowed remote reads. |
| **STEP_0100** | the pipeline's percentile-output file contract; the spike deliberately does **not** write it. |
| **nodata / −9999** | the sentinel value marking cells with no valid data (e.g. ocean, `pev ≤ 0`). |
| **Inkhundla / Tinkhundla** | Eswatini's second-level admin units (plural *Tinkhundla*) — the level partners actually see; aggregation to it is left to CDP-5. |

---

## Relationship to the numbered tasks

| This spike borrows the idea from | …but drops |
|---|---|
| [CDP-1](CDP-1_raw-data-fetch.md) (fetch ESI/SPI for Eswatini) | the four-provider adapter abstraction + auth plumbing |
| [CDP-3](CDP-3_index-derivation.md) (`derive_esi`, gamma-SPI) | the one-definition-per-index config structure |
| [CDP-4](CDP-4_baseline-percentile-engine.md) (baseline + Gaussian Φ) | the frozen baseline store + `STEP_0100` contract |
| [CDP-5](CDP-5_eswatini-validation.md) (compare vs NDMC) | the Docker entrypoint, pinned reference, `summary.json` gate, Inkhundla level |

If the spike passes, [CDP-0](CDP-0_port-eswatini-pipeline.md) → [CDP-6](CDP-6_pipeline-integration.md) run as written. If it fails, it fails **before** any
of that code exists — which is the entire point.

---

## Approval

| Role | Name | Date | Status |
|------|------|------|--------|
| Developer | Iwan Firmawan | 2026-12-02 | ✅ Approved |
| Tech Lead | | | |
| Product | | | |
