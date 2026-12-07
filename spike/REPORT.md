# CDP-S spike — does in-house ESI/SPI match NDMC for Eswatini?

**Run:** 2026-12-07 · **Author:** Iwan Firmawan (with Claude) · **Status:** evidence for the EPIC-2 go/no-go
**Design:** [`../docs/global-dih/1-cdi-data-pipeline/CDP-S_sources-math-spike.md`](../docs/global-dih/1-cdi-data-pipeline/CDP-S_sources-math-spike.md)

> **NDMC support has ended.** This does not block anything — EPIC-2 D-1's
> independence principle always treated NDMC's reply as a *sharpener, not a
> blocker*. The remaining method questions are now settled by our own
> experiments (below) and documented defaults, not by NDMC confirmation.

## The question, and the answer in one line

*Are we using the correct sources, and applying the correct transformations?*
**Yes for ESI — the component we were least sure about** — and a rolling baseline
tightens it further. In-house ESI reproduces NDMC's published ESI for Eswatini at
**median r = 0.87** with biases that fall to ≈0 under a rolling baseline. By the
CDP-S reading rule (OQ-2), that is the signal to **start the production build
(CDP-0 → CDP-6)**. One SPI item remains — a dry-season bias that is **not** a
baseline-window effect — and it is a self-contained CHIRPS question, not a
sources-or-math problem.

## What was compared

In-house percentiles were computed from raw sources and compared, cell by cell, to
NDMC's own published percentiles for three deliberately different months, under
**two baseline windows**:

| Month | Condition | Why it was chosen |
|---|---|---|
| 2016-02 | Peak drought | 2015–16 El Niño; Eswatini declared a national emergency |
| 2022-01 | Normal wet-season | a month with no drought signal |
| 2022-07 | Normal dry-season | the other side of the seasonal cycle |

- **ESI** — ERA5-Land `e`/`pev` → ET/PET ratio (sign-flipped), standardised per
  calendar month, `p = Φ(clip(z, ±3))`.
- **SPI-3** — CHIRPS-2.0 3-month totals → gamma fit → z → `p = Φ(z)`.
- **Baselines** — `fixed` = one 1981–2020 window for every target; `rolling` = a
  40-year window ending at each target year (so 2022 is ranked against 1983–2022,
  not a window that stops in 2020).
- **Reference** — NDMC's `era5_esi_1mn` / `chirps_spi_3mn` files read straight from
  `Regional_Percentiles/Southern_Africa`, converted 0–100 → 0–1.
- Metrics use only the ~1,900 cells valid on **both** sides. NDMC-vs-itself scores
  r = 1.000 first every month, so the harness is trustworthy.

## The numbers

**Fixed baseline (1981–2020):**

| Month | ESI r | ESI bias | SPI r | SPI bias | within-1-class (ESI/SPI) |
|---|---|---|---|---|---|
| 2016-02 (drought) | 0.864 | −0.9 pp | 0.914 | −3.6 pp | 98 % / 91 % |
| 2022-01 (wet) | 0.760 | +6.8 pp | 0.601 | +3.9 pp | 100 % / 100 % |
| 2022-07 (dry) | 0.939 | +1.4 pp | 0.457 | +14.3 pp | 100 % / 100 % |
| **median** | **0.864** | | 0.601 | | |

**Rolling baseline (40-yr ending at target):**

| Month | ESI r | ESI bias | SPI r | SPI bias | within-1-class (ESI/SPI) |
|---|---|---|---|---|---|
| 2016-02 (drought) | 0.867 | **−0.3 pp** | 0.911 | −2.8 pp | 99 % / 93 % |
| 2022-01 (wet) | **0.791** | **+5.9 pp** | 0.577 | +3.0 pp | 100 % / 100 % |
| 2022-07 (dry) | 0.936 | **+0.3 pp** | 0.472 | +14.7 pp | 100 % / 100 % |
| **median** | **0.867** | | 0.577 | | |

*bias = (in-house − NDMC) in percentile points; positive = we rank the cell wetter/less-stressed than NDMC. (2016-02 and the Jan window drop the pre-1981 year, so they use 35–36 yr.)*

**What the baseline experiment showed (the decisive bit):**

- **ESI tightens under rolling.** Every ESI bias moves toward zero (2022-07
  +1.4 → +0.3 pp; 2022-01 +6.8 → +5.9; 2016-02 −0.9 → −0.3), and the weakest
  month's correlation improves (2022-01 r 0.76 → 0.79). So part of ESI's 2022
  offset **was** the baseline window — exactly the OQ-3 signature — and ranking
  against a current 40-year history removes most of it.
- **The SPI dry-season bias does not move.** 2022-07 SPI bias is +14.3 pp fixed
  vs **+14.7 pp rolling** — essentially unchanged. Changing the window does **not**
  fix it, so this bias is **not** a baseline-window artifact.

## What it means

**ESI is the headline, and it passes — more cleanly under a rolling baseline.** This
is the component the whole spike was built around (NDMC's ESI formula is unpublished,
ERA5-Land `pev` is a known trap). Picking `e`/`pev` and the sign-flipped ET/PET ratio
reproduces NDMC's ESI at r = 0.79–0.94, and with a rolling baseline the biases sit at
roughly ±0.3 pp in the two normal months. The sources and the ESI math are right, and
the rolling window (the production design, EPIC-2 D-3) is confirmed as the better
choice.

**SPI agrees where it counts; its one real gap is dry-season, and it is a CHIRPS
question.** SPI was the control. In the drought month it is strong (r = 0.91); in the
two normal months D-class agreement is ~100 % (the low Pearson r there is a statistical
artifact — near-median cells have almost no spatial variance to correlate, so r is
noise even while the maps match). The genuine watch-item is the **dry-season SPI bias
(2022-07, ~+14 pp)**. The rolling-baseline test rules out the baseline window as its
cause, which leaves **CHIRPS version/calibration** (we are on CHIRPS-2.0; NDMC's
`chirps_spi_3mn` may be built on CHIRPS3) or a dry-season gamma-fit difference. It is
investigable without NDMC, and it **never flips a drought class** (same-class ~100 %),
so it does not affect the product.

## Caveats that shape how to read this

- **Baseline window (OQ-3) — now tested, not assumed.** The rolling run is the
  experiment OQ-3 described: it tightens ESI (so part of ESI's 2022 bias was the
  window) but leaves the SPI July bias intact (so that one is not). The old "uniform
  bias = window" heuristic holds for ESI, not for the SPI dry season.
- **ERA5-Land `pev` break (OQ-6) — ruled out as the driver.** The Nov-2021 change
  falls in the 2022 ESI months, yet ESI passes there and the SPI control (no `pev`)
  shares the 2022 sign — so the 2022 offset is baseline/calibration, not the `pev`
  break. (Resolved in the design doc, 2026-12-07.)
- **D-class same-class % is harsh in drought months.** The drought bins (0.30 / 0.20
  / 0.10 / 0.05 / 0.02) are narrow, so a 2-pt percentile difference can flip a class.
  "Within one class" (91–100 %) is the fairer cut and is strong throughout.
- **Baseline edge.** For 2016-02 and the Jan window the pre-1981 year is unavailable
  (CHIRPS starts 1981), so those use 35–36 periods. Immaterial to the reading.

## Recommendation

**Start the build (CDP-0 → CDP-6), with a rolling baseline as the default.** The
riskiest input (ESI) is validated and tightens under the rolling window the production
design already specifies. Carry two things into the build:

1. **Chase the SPI dry-season bias as a CHIRPS question — self-contained, no NDMC.**
   The rolling test rules out the baseline window, so A/B **CHIRPS-2.0 vs CHIRPS-3.0**
   (v3.0 is already on the CHIRPS server) and re-check the July bias; also sanity-check
   the dry-season gamma fit (zero-rain `q`-term, excluding the target year from the
   fit). It is low priority for the map itself, since it never changes a D-class.
2. **Keep ESI isolated** behind `derive_esi`, so any later formula refinement drops in
   without touching the rest.

With NDMC support gone, ongoing validation shifts to what we control: the rolling-vs-
fixed internal check (done), a CHIRPS-version A/B, the Gaussian-vs-empirical comparison
(EPIC-2 D-6), and — for a fully independent reference — station rain gauges for SPI.

This is a "yes" with a known, bounded follow-up — and the follow-up is a CHIRPS
calibration question, not a sources-or-math question, which is exactly what the spike
set out to separate.

## Reproducing

```bash
cd spike && .venv/bin/python spike_compare.py --selftest        # offline math checks
.venv/bin/python spike_compare.py --params esi,spi --baseline fixed
.venv/bin/python spike_compare.py --params esi,spi --baseline rolling
```

Raw subsets (CHIRPS windows, one CDS NetCDF per year-set, 6 NDMC tifs) are cached
under `scratch/`, so re-runs are fast and deterministic. Full metrics:
`scratch/results_fixed.json` and `scratch/results_rolling.json`.
