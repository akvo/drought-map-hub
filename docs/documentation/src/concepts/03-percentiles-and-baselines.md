# Percentiles, baselines and reproducibility

Every input and the final CDI is expressed as a **percentile** against a
**baseline**. Those two ideas carry the whole scientific weight of the pipeline,
and most of the subtle bugs in its history came from getting them wrong. This
chapter explains what a percentile is here, what a baseline is, the two ways we
compute percentiles, and why "the same month must always give the same answer"
is harder than it sounds.

## From a raw value to a percentile

A raw SPI z-score or an ET/PET ratio means little to a partner. What they need
is: **"how unusual is this, for here, for this time of year?"** That is a
percentile.

For each cell and each **calendar month**, we take the history of values for
that same month across many years — a *climatology* — and ask where this
month's value falls in that distribution. A percentile of **0.10** means *only
10% of years were this dry or drier*. Low percentile = dry.

Two things are deliberate:

- **Per calendar month.** July is compared only against other Julys, so the
  seasonal cycle is removed. A dry July is judged against normal Julys, not
  against the wet season.
- **Per cell.** Each 0.05° pixel has its own climatology, so a desert pixel and
  a highland pixel are each judged against their own normal.

## What a baseline is

The **baseline** is the set of historical years the climatology is built from —
the reference period. Decisions that shaped it:

- **Length per component** (EPIC-2 D-2): SPI, ESI and SM use **40 years**; EVI2
  uses the **14 years** VIIRS has. Longer is better (more stable μ and σ), so
  only EVI2 is shortened, and only because its satellite is young.
- **Window:** `[end_year − years + 1, end_year]`, capped at each source's start.
  For an `end_year` of 2025, SPI's window is 1986–2025, EVI2's is 2012–2025.
- A cell with **fewer than 10 valid baseline years** (or σ = 0) becomes
  no-data. This guard is why a country with only ~2 years fetched comes back
  all-no-data for ESI/SM instead of producing garbage — exactly what happened,
  by design, on the first Fiji run.

## Two ways to compute the percentile

The pipeline implements both, behind one config switch (`percentile.method`):

:::{list-table}
:header-rows: 1

* - Method
  - Formula
  - When
* - **Gaussian** (default)
  - `p = Φ(clip((x − μ) / σ, −3, +3))`
  - standardise against the baseline mean μ and std σ, clip at ±3σ, convert with
    the normal CDF Φ.
* - **Empirical** (mid-rank)
  - `p = (count(baseline < x) + 0.5·count(baseline = x)) / n`
  - rank the value directly among the baseline sample, splitting ties fairly.
:::

**Why Gaussian is the default.** NDMC's published maps look parametric: ESI
values stop exactly at 100·Φ(±3), and each map has ~100k distinct values — not
what a short empirical rank produces. Following NDMC means following that.
Gaussian also gives continuous values even with EVI2's 14-year sample, where an
empirical rank could only produce ~15 distinct steps.

**SPI is special.** SPI arrives from the derivation step already as a z-score
(a gamma fit converted through Φ⁻¹). So in the Gaussian path SPI skips
standardisation entirely — it passes `μ=0, σ=1`, and the percentile is just
`Φ(clip(z))`. The other three are standardised against their stored baseline;
SPI is not. Keep this asymmetry in mind: it is the root of a subtle SPI
reproducibility property (below).

The **±3σ clip** matters twice over: it matches what NDMC's ESI shows, and it
stops one freak value with a tiny σ from saturating the whole CDI.

(reproducibility-the-frozen-baseline)=
## Reproducibility — the frozen baseline

The single most important operational rule: **a month that was already
published must never silently change its value.** If last year's map said D2 and
re-running the pipeline today repaints it D0, every partner loses trust.

The first generation of this pipeline broke exactly this. It **re-ranked all
history on every run**, so adding one new month shifted every past month's
percentile. Published values drifted.

The fix is a **frozen baseline vintage**:

- `build_baseline` writes `working_data/baseline/{param}_{region}_v{end_year}.nc`
  — the climatology sample for a fixed `end_year`, stored on disk.
- A month is always ranked against its vintage, **not** re-ranked when newer
  months arrive.
- Rolling the window forward is a **deliberate, logged act**
  (`--rebuild-baseline --end-year 2026`) that writes a *new* vintage file and
  never overwrites the old one. Each published map records which vintage
  (`baseline_vintage`) it used.

```{mermaid}
flowchart TD
    A["derived index value<br/>(this month, this cell)"] --> B{"param?"}
    B -->|"ESI / SM / EVI2"| C["standardise vs frozen<br/>baseline μ, σ"]
    B -->|"SPI"| D["already a z-score<br/>(μ=0, σ=1)"]
    C --> E["Φ(clip(z, ±3))"]
    D --> E
    E --> F["0–1 percentile<br/>STEP_0100 contract"]
```

(the-non-stationarity-trap)=
## The non-stationarity trap

Because SPI's gamma fit is done **in-sample over the whole available record**
(not against a separate frozen out-of-sample window like the other three), a
longer record can shift SPI's historical percentiles. This is a real, latent
property — extending the record from one year to the next moves past SPI values
slightly. It is *correct* (it matches the NDMC toolkit's own code), but it means
SPI does not get the same hard reproducibility guarantee the baseline-frozen
inputs do.

This bit us during validation, but **not** in the way it first looked: the
drought-month divergence we chased turned out to be **stale output files**, not
the SPI math. The lesson is written up in
{ref}`the stale-artifacts lesson <stale-artifacts>`. The short version: when you
re-run one stage of the pipeline by hand, you must re-run everything downstream
of it, or you end up validating yesterday's rasters.

## Why this chapter matters for everything else

- The **STEP_0100 contract** — `output_data/STEP_0100_{ESI,EVI2,SPI,SM}_pct_rank_{region}.nc`,
  0–1 values, −9999 no-data — is the output of this percentile step and the
  input to the blend. Every later stage assumes it.
- The D-class cut-offs in [](01-drought-and-cdi.md) only mean what they are
  designed to mean if the input is a **uniform 0–1 percentile**. That is why
  there is a later "pooled rank" step — see
  {ref}`combine and rank <combine-and-rank>`.
