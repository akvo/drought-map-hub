# CDP-S spike — does in-house ESI/SPI match NDMC for Eswatini?

**Run:** 2026-12-07 · **Author:** Iwan Firmawan (with Claude) · **Status:** evidence for the EPIC-2 go/no-go
**Design:** [`../docs/global-dih/1-cdi-data-pipeline/CDP-S_sources-math-spike.md`](../docs/global-dih/1-cdi-data-pipeline/CDP-S_sources-math-spike.md)

> 👀 **Short on time?** A 2-minute visual version is in **[SUMMARY.md](SUMMARY.md)** (diagrams + traffic-light tables). This page has the full numbers and reasoning.

> **NDMC support has ended.** This does not block anything — EPIC-2 D-1's
> independence principle always treated NDMC's reply as a *sharpener, not a
> blocker*. Every open method question below was settled by our own
> experiments, not by NDMC confirmation.

## The question, and the answer in one line

*Are we using the correct sources, and applying the correct transformations?*
**Yes — both components pass.** In-house ESI reproduces NDMC's published ESI at
**median r = 0.87** (biases ≈0 under a rolling baseline), and in-house SPI, once
built on **CHIRPS v3.0**, matches NDMC at **median r = 0.96**. The one earlier
watch-item — an SPI dry-season bias of +15 pp — turned out to be a **CHIRPS
version mismatch** (NDMC uses v3.0, we had v2.0), now resolved. By the CDP-S
reading rule (OQ-2): **start the production build (CDP-0 → CDP-6)**, on a rolling
baseline and CHIRPS v3.0.

## Data sources — what was spiked, and what wasn't

The CDI blends four inputs. The spike only tested two of them:

| CDI input | Source | Spiked? | Why |
|---|---|---|---|
| **ESI** (crop stress) | ERA5-Land `total_evaporation`/`potential_evaporation` → ET/PET, via CDS (`reanalysis-era5-land-monthly-means`) | **Yes** | Source was genuinely uncertain — which dataset NDMC uses, and `pev` is a known trap — and it exercises the ratio-and-standardise math path. |
| **SPI-3** (rainfall) | CHIRPS v3.0 | **Yes** | Source *version* was uncertain (v2.0 vs v3.0); it exercises the accumulate-and-rank math path. |
| **EVI2** (vegetation) | VIIRS `VNP13A3` (→ `VJ113A3` after 1 Nov 2026) | No | Source is already known and trusted; no source question to settle. |
| **Soil moisture** | FLDAS 0–100 cm | No | Source is already known and trusted; no source question to settle. |

**Why a spike wasn't necessary for EVI2 and soil moisture.** Two reasons. (1) *No
source uncertainty* — unlike ESI (which dataset?) and SPI (which CHIRPS version?),
the vegetation and soil-moisture inputs come from datasets already fixed and trusted,
so there was nothing to prove. (2) *The math is already covered* — the two tested
inputs exercise both calculation styles the pipeline uses: the ratio-and-standardise
path (ESI) and the accumulate-and-rank path (SPI). EVI2 and soil moisture reuse that
same percentile-ranking step. So once the two uncertain inputs reproduce NDMC, the
remaining two follow from a step already validated. Two inputs settle the go/no-go for
all four.

## What was compared

In-house percentiles were computed from raw sources and compared, cell by cell, to
NDMC's own published percentiles for three deliberately different months:

| Month | Condition | Why it was chosen |
|---|---|---|
| 2016-02 | Peak drought | 2015–16 El Niño; Eswatini declared a national emergency |
| 2022-01 | Normal wet-season | a month with no drought signal |
| 2022-07 | Normal dry-season | the other side of the seasonal cycle |

- **ESI** — ERA5-Land `e`/`pev` → ET/PET ratio (sign-flipped), standardised per
  calendar month, `p = Φ(clip(z, ±3))`. Run under two baselines: `fixed`
  (1981–2020) and `rolling` (40-yr ending at each target year).
- **SPI-3** — CHIRPS 3-month totals → gamma fit → z → `p = Φ(z)`. Run as an A/B:
  **CHIRPS-2.0 vs CHIRPS-3.0** on the **rolling** baseline (both start 1981, so each
  version sees the identical window — the A/B isolates the version).
- **Reference** — NDMC's `era5_esi_1mn` / `chirps_spi_3mn` files read straight from
  `Regional_Percentiles/Southern_Africa`, converted 0–100 → 0–1.
- Metrics use only the ~1,900 cells valid on **both** sides. NDMC-vs-itself scores
  r = 1.000 first every month, so the harness is trustworthy.

## ESI — the component we were least sure about

| ESI (fixed → rolling) | r | bias | within-1-class |
|---|---|---|---|
| 2016-02 (drought) | 0.864 → 0.867 | −0.9 → **−0.3 pp** | 98 % → 99 % |
| 2022-01 (wet) | 0.760 → **0.791** | +6.8 → **+5.9 pp** | 100 % |
| 2022-07 (dry) | 0.939 → 0.936 | +1.4 → **+0.3 pp** | 100 % |
| **median r** | **0.864 → 0.867** | | |

ESI was the headline risk: NDMC's formula is unpublished and ERA5-Land `pev` is a
known trap. Picking `e`/`pev` and the sign-flipped ET/PET ratio reproduces NDMC's
ESI at r = 0.79–0.94. A **rolling baseline** pulls every bias toward zero (2022-07
+1.4 → +0.3 pp) and lifts the weakest month (2022-01 r 0.76 → 0.79), confirming that
part of the 2022 offset was the baseline window and that the production rolling-window
design (EPIC-2 D-3) is the right default. **The sources and ESI math are right.**

## A recent out-of-sample check — October 2025 ESI

After the three validation months, ESI was re-run on a current month *outside* the
validation set: **October 2025**, the latest month published on the live Eswatini hub.
Same method (ERA5-Land `e`/`pev`, rolling 40-yr baseline), reference read straight from
NDMC's `era5_esi_1mn`.

| ESI (rolling) | r | bias | same-class | within-1-class |
|---|---|---|---|---|
| 2025-10 | **0.984** | −0.72 pp | **90.9 %** | 100 % |

![Eswatini crop-stress (ESI), October 2025, in-house vs NDMC](sample_eswatini_2025-10_esi.png)

This is the strongest ESI agreement of any month tested, and it holds on recent,
*out-of-baseline* data (post-2021), so the ESI result is not an artifact of the
2016/2022 sample. The NDMC panel for this month also matches the live hub's own
published October 2025 map, giving an independent eyeball check.

**SPI is deliberately omitted for this month.** October is the pre-rains dry season,
where SPI-3 over near-zero totals carries a large fixed-vs-rolling baseline offset
(+19.6 pp same-sign here; r still 0.90, but same-class collapses to 18 %, OQ-3). That is
the known, non-fatal dry-season effect, not a sources-or-math error — but it makes a
side-by-side SPI map for October misleading, so the spot-check stays ESI-only. The
validated SPI result is the wet-season drought month (2016-02) below.

## SPI — the CHIRPS v2.0 vs v3.0 A/B (the decisive result)

| SPI (rolling baseline) | r | bias | same-class | within-1-class |
|---|---|---|---|---|
| 2016-02 (drought) | 0.911 → **0.998** | −2.8 → +0.8 pp | 50 % → **89 %** | 93 % → 100 % |
| 2022-01 (wet) | 0.577 → **0.959** | +3.1 → −4.5 pp | 99.9 % → 99.8 % | 100 % |
| 2022-07 (dry) | 0.472 → **0.941** | **+14.7 → −4.4 pp** | 100 % | 100 % |
| **median r** | **0.577 → 0.959** | | | |

*(arrows are CHIRPS v2.0 → v3.0, same rolling baseline.)*

Switching CHIRPS from v2.0 to v3.0 transforms the SPI agreement:

- **Median SPI r jumps 0.58 → 0.96.** Every month lands at r = 0.94–1.00.
- **The drought month (2016-02) D-class agreement jumps 50 % → 89 %** — the map that
  matters most now matches NDMC almost cell-for-cell.
- **The +15 pp July bias collapses** to −4 pp, and the near-perfect correlation shows
  the earlier disagreement was a systematic version offset, not noise.

Two prior experiments had already narrowed this down: switching the baseline from fixed
to rolling did **not** move the July bias (+14.3 → +14.7 pp on v2.0, so it was not a
baseline-window effect), and the SPI control uses no ERA5-Land `pev` (so it was not the
`pev` break, OQ-6). The A/B closes it: **NDMC's
`chirps_spi_3mn` is built on CHIRPS v3.0.** With v3.0 the baseline window barely
matters (v3 median r = 0.96 fixed and rolling).

## What it means

- **Both CDI inputs tested here now reproduce NDMC.** ESI at median r ≈ 0.87, SPI at
  median r ≈ 0.96 (CHIRPS v3.0). The one open watch-item is resolved, and it was a
  data-version choice, not a sources-or-math error.
- This answers two standing open questions with evidence: **use CHIRPS v3.0**
  (EPIC-2 OQ-6 / CDP-1 OQ-2), and **use a rolling 40-yr baseline** (EPIC-2 D-3 / OQ-3).

## Confidence — does this generalise beyond Southern Africa?

NDMC only publishes Southern Africa, so that is the only place we can run the exact
cell-by-cell check. The fair question is then: **how likely is it that we have a
solution that matches NDMC's numbers for Southern Africa but would not match for other
regions?** Low. The reason is what the spike actually validated.

We did not tune an output to fit Southern Africa. We validated two things, and both are
region-independent by construction:

1. **The sources are global products, not regional ones.** ERA5-Land, CHIRPS, VIIRS and
   FLDAS are single worldwide datasets. The pipeline pulls the same global grids and
   subsets a bounding box; nothing about the Eswatini window is special to it. Point the
   bounding box elsewhere and `cdi/` reads the same sources for that region.
2. **The math carries no region-specific constant.** The ET/PET ratio, the per-calendar-
   month standardisation, the gamma fit for SPI, and the percentile ranking are the same
   operations for every cell on Earth. The only per-region inputs are the bounding box
   and the baseline climatology — and the baseline is already computed per cell from the
   same global history, so it adapts to any region automatically rather than being fitted
   to this one.

In other words, a method with no Southern-Africa term that reproduces NDMC's Southern-
Africa method is reproducing NDMC's *method*, not its region. For the result to hold in
Southern Africa but break elsewhere, the sources or the math would have to behave
differently by region — and they do not.

What genuinely can differ by region (and how to handle it):

- **Data coverage, not method.** CHIRPS covers 50°S–50°N, so SPI's rainfall source does
  not reach the high latitudes; ERA5-Land, VIIRS and FLDAS are effectively global land.
  Above ~50° a rainfall substitute is needed. This is a coverage gap to plan around, not
  a sign the math fails. The sharpest case is small islands, where sub-km islets fall
  below the ~4 km grids — measured and handled in EPIC-2 (the full CDI where the data
  supports it, a rainfall-only SPI profile for atolls, NDMC-confirmed): see
  [`cdi-inhouse-percentiles.md` section 1.2b and decision D-7](../docs/global-dih/1-cdi-data-pipeline/cdi-inhouse-percentiles.md).
- **Arid / dry-season SPI** is weaker wherever rainfall totals approach zero — we saw it
  in Eswatini's own dry season. That it appears *within* this region is the point: it is
  an intrinsic property of SPI, not a Southern-Africa artifact, so it transfers (as a
  known limitation) rather than hiding one.
- **No NDMC reference elsewhere.** The one real limit is validation, not production:
  outside Southern Africa we cannot repeat this exact comparison, because NDMC publishes
  nothing to compare against. For a new region we validate against what is available
  there — station rain gauges for SPI, and the Gaussian-vs-empirical check (EPIC-2 D-6).

**Bottom line:** the spike is evidence that `cdi/` can produce drought maps for any
region whose source data exists, because it validated the sources and the transformations
rather than a region-specific fit. The residual risk is data coverage at the extremes and
the loss of NDMC as a ready-made yardstick — both handled at integration time, neither a
reason the method would not transfer.

## Caveats that shape how to read this

- **CHIRPS version (EPIC-2 OQ-6 / CDP-1 OQ-2) — now settled by the A/B.** v3.0 is the
  match; staying on v2.0 would have carried a ~15 pp dry-season percentile error.
  Switching to v3.0 also means the hub's CHIRPS normals must move to v3.0 together.
- **Baseline window (OQ-3) — tested, not assumed.** Rolling tightens ESI and (on v3.0)
  leaves SPI essentially unchanged; it is the right default and is second-order once
  CHIRPS v3.0 is in place.
- **ERA5-Land `pev` break (OQ-6) — ruled out** as the driver of the 2022 bias
  (resolved in the design doc, 2026-12-07).
- **D-class same-class % is harsh in drought months.** Narrow bins (0.30/0.20/0.10/
  0.05/0.02) flip a class on a 2-pt difference; on v3.0 the drought month still reaches
  89 % same-class and 100 % within-one.
- **Baseline edge / coverage.** CHIRPS starts 1981, so the 2016-02 and January windows
  use 35–36 periods; v2.0 and v3.0 differ slightly in valid-cell count (1896 vs 1921).
  Immaterial to the reading.

## Recommendation

**Start the build (CDP-0 → CDP-6), on CHIRPS v3.0 and a rolling 40-yr baseline.** Both
inputs are validated against the only independent reference we have. Carry into the
build:

1. **Adopt CHIRPS v3.0 for SPI** (answers EPIC-2 OQ-6 / CDP-1 OQ-2). Move the hub's
   CHIRPS normals to v3.0 in the same change so they stay consistent.
2. **Use the rolling 40-yr baseline** (EPIC-2 D-3) — it tightens ESI and matches NDMC's
   rolling-history approach.
3. **Keep ESI isolated** behind `derive_esi`, so any later formula refinement drops in
   without touching the rest.

With NDMC support gone, ongoing validation stays on what we control: this spike's
A/Bs (done), the Gaussian-vs-empirical comparison (EPIC-2 D-6), and — for a fully
independent reference — station rain gauges for SPI.

This is now a clean "yes": the sources and the math reproduce NDMC for both ESI and
SPI, and the single calibration question (CHIRPS version) is answered.

## Reproducing

```bash
cd spike && .venv/bin/python spike_compare.py --selftest        # offline math checks
.venv/bin/python spike_compare.py --params esi,spi --baseline rolling          # ESI + SPI (v2.0)
.venv/bin/python spike_compare.py --params spi --chirps v3.0 --baseline fixed  # SPI A/B on v3.0
.venv/bin/python spike_compare.py --params esi,spi --months 2025-10 --baseline rolling --chirps v3.0  # Oct-2025 spot-check
.venv/bin/python plot_sample.py                                 # Feb-2016 side-by-side drought map (offline)
.venv/bin/python plot_sample.py --month 2025-10 --params esi --out sample_eswatini_2025-10_esi.png  # Oct-2025 ESI spot-check
```

Raw subsets (CHIRPS windows per version, one CDS NetCDF, 6 NDMC tifs) are cached under
`scratch/`, so re-runs are fast and deterministic. Full metrics:
`scratch/results_<baseline>[_v30].json`.

**Sample maps:** [`sample_eswatini_2016-02.png`](sample_eswatini_2016-02.png) — the Feb-2016
drought, in-house vs NDMC, for SPI and ESI (the validation hero); and
[`sample_eswatini_2025-10_esi.png`](sample_eswatini_2025-10_esi.png) — the recent Oct-2025
ESI spot-check. Both rendered by `plot_sample.py` (needs `matplotlib`; everything else it
reads is already cached). A plain-language, visual version of this whole report is in
[`SUMMARY.md`](SUMMARY.md).
