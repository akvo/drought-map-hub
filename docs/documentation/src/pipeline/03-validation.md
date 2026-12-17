# Validating in-house against NDMC

"Our method matches NDMC" is an untested claim until it is measured. Eswatini is
the **only** country where we hold both sides — NDMC's published percentiles
*and* our own — so it is where we prove the in-house pipeline is trustworthy
before cutting any country over to it. This chapter explains how that proof
works and what counts as a pass.

## Why validate at all, and against what

- NDMC's published Eswatini files are an **independent, trusted reference**.
- The validation harness lives in `cdi/src/validation/` and downloads those
  reference files **itself**. The pipeline proper never touches NDMC data — so
  validation can run against a pinned snapshot while a normal run stays fully
  independent.
- **Never compare against GeoNode.** The GeoTIFF archive and GeoNode hold
  *different vintages* of the same month (0/59 values matched once). Always
  compare against NDMC's `Regional_Percentiles` files directly. The reference is
  pinned with a checksum manifest so a re-run — or another person — compares
  against the identical files, not a later NDMC re-publish.

## Three levels of agreement

A validation is reported at three levels, from strictest to most meaningful:

:::{list-table}
:header-rows: 1

* - Level
  - Metric
  - Why
* - **Cell**
  - Pearson r (per param, median over months)
  - raw spatial agreement, pixel by pixel.
* - **D-class**
  - confusion matrix; share in same class / within one class
  - do the two maps assign the same *severity*?
* - **Inkhundla**
  - share of the 59 Tinkhundla in the same D-class
  - **this is what partners actually see** — one class per administrative unit.
:::

The Inkhundla level is decisive because it is grid-independent: two maps can
differ cell by cell and still agree where it matters (and vice versa). Both
sides are aggregated per administrative unit with the hub's own extraction rule
and `all_touched=True` (so small units are not dropped — see
{ref}`zonal statistics <zonal-stats>`), then classified with the identical D0–D4
cut-offs from [](../concepts/01-drought-and-cdi.md).

## The pass gate

| Level | Metric | Pass |
|---|---|---|
| Inkhundla | same D-class | ≥ 80% of Tinkhundla-months |
| Inkhundla | more than 1 class apart | ≤ 1% of Tinkhundla-months |
| Cell, per param | Pearson r (median over months) | ≥ 0.8 |

The ">1 class apart ≤ 1%" bar was deliberately relaxed from an absolute zero:
for a cross-source comparison, a single boundary pixel flipping two classes
should not fail a whole run. 99.3% within one class is a defensible bar.

## What the validated run actually showed

The first full Eswatini run (with the validated weights, EVI2 excluded):

| | Cell median r | Inkhundla same-class | > 1 class apart |
|---|---|---|---|
| ESI | 0.89 | — | — |
| SPI | 0.93 | — | — |
| SM | 0.92 | — | — |
| EVI2 | **0.50** | — | — |
| **Combined CDI** (EVI2 weight 0) | **0.908** | **83.8%** | **0.72%** |

The CDI **passes both gates**. The two decisions that got it there:

- **Weights** `esi 0.45 / spi 0.45 / sm 0.10 / evi2 0` — the readable form of an
  esi:spi:sm = 3:3:1 split. The exact split barely moves the result; dropping
  EVI2 is what matters.
- **EVI2 excluded** — a known source mismatch, not a bug
  ({ref}`why EVI2 is excluded <evi2-excluded>`).

## The tooling

The harness (`cdi/src/validation/compare_ndmc.py`, with a notebook
`compare_ndmc.ipynb`) can compare in two ways:

- **Per-input** — each STEP_0100 percentile vs the matching NDMC layer.
- **Direct CDI-vs-CDI** — the in-house final CDI GeoTIFF against NDMC's own
  final CDI, aggregated per Inkhundla. This is the human-readable view: "does
  our map for 2026-09 match NDMC's map for 2026-09?" It is grid-independent
  (both sides reduced to the 59 Tinkhundla) and gives a per-month PASS/FAIL plus
  a trend across months.

Both run from a pinned NDMC reference and are deterministic — re-running gives
the same numbers. The pass/fail logic and D-class cut-offs are shared with the
hub so the two sides are always classified identically.

:::{tip}
When a validation month looks wrong, suspect **stale rasters** before suspecting
the science. If you re-ran one stage by hand, re-run `STEP_0301 → 0302 → 0303`
so the GeoTIFFs reflect the current percentiles. A whole investigation once
chased a "SPI defect" that was really a stale export —
{ref}`the stale-artifacts lesson <stale-artifacts>`.
:::
