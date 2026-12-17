# In-house vs NDMC — the big picture

Everything in the `cdi/` pipeline exists to answer one question: **can any
country get a drought map, without depending on a single outside provider?**
This chapter explains what we used to depend on, why that was a dead end, and
how the in-house pipeline replaces it — the "migration" you keep hearing about.

## The dependency we are removing

Until now the Hub did **not** compute drought percentiles at all. It
**downloaded ready-made percentiles from NDMC** (the U.S. National Drought
Mitigation Center) and blended them. Concretely, the old first step was:

> `STEP_0100` — download NDMC's percentile GeoTIFF → clip to the country box →
> divide by 100.

That worked and was scientifically sound. But NDMC publishes those percentiles
for **exactly one region: Southern Africa** (12–43°E, 18–36°S). Any country
outside that box — Kenya, Fiji, the Marshall Islands — **cannot get a CDI at
all** through this path. NDMC could also stop publishing them at any time, and a
single volunteer-scale feed already failed once (the 2026 MODIS LST disruption).

So the goal, stated plainly:

> For **any** country's bounding box, produce the same four percentile files the
> old `STEP_0100` produced — but compute them ourselves from **raw** satellite
> data, so no NDMC file is ever needed.

## Three generations — and what each taught

The pipeline has been rebuilt twice before this. Knowing why is the fastest way
to understand the current design's rules.

:::{list-table}
:header-rows: 1

* - Generation
  - Inputs
  - Percentiles
  - What went wrong
* - **1. Generic hub** (2025)
  - raw MODIS LST + NDVI, global CHIRPS, FLDAS
  - in-house, **re-ranked over all years every run**
  - ~100 GB of global rasters downloaded to serve one country; a `+12` index
    stride assumed no gaps; SM steps broken; **published values drifted** because
    history was re-ranked every run; then NDMC retired LST/NDVI.
* - **2. Current** (Eswatini, 2026)
  - NDMC's finished percentiles
  - NDMC's (40-yr rolling, true percentiles)
  - **Southern Africa only**; single-source risk; EVI2 had gaps until Aug 2026.
* - **3. This design** (in-house, now)
  - **raw** ESI/EVI2/SPI/SM, subset at the server
  - in-house, against a **frozen baseline**
  - the subject of this handbook.
:::

Three rules fall straight out of that history:

1. **Subset at the server, never download the globe.** Generation 1's 100 GB is
   why every adapter reads a small bounding-box window (OPeNDAP constraints, CDS
   `area`, windowed COG reads, tile selection).
2. **Freeze the baseline.** Generation 1's drift is why percentiles rank against
   a stored vintage and roll forward only on an explicit, logged job. See
   {ref}`the frozen baseline <reproducibility-the-frozen-baseline>`.
3. **Depend on no one source.** Generation 2's single-region limit is why the
   whole point is independence: a run must complete with **zero NDMC files**.

## What stays the same

The clever part of the migration is how little it changes downstream. The
in-house engine was built to produce **the exact same file contract** the old
NDMC download produced:

> `output_data/STEP_0100_{ESI,EVI2,SPI,SM}_pct_rank_{region}.nc` — 0–1
> percentiles, 0.05° grid, −9999 no-data.

Because the contract is identical, everything after it — the weighted blend, the
GeoTIFF export, the GeoNode upload, the hub — **cannot tell the difference** and
runs unchanged. The migration swaps the *source of the percentiles*, not the
rest of the pipeline.

```{mermaid}
flowchart LR
    subgraph OLD["Generation 2 (NDMC)"]
        N["download NDMC<br/>percentile GeoTIFF"] --> C1["STEP_0100 contract"]
    end
    subgraph NEW["Generation 3 (in-house)"]
        R["fetch raw → regrid →<br/>derive → percentile"] --> C2["STEP_0100 contract"]
    end
    C1 --> X["STEP_0301 → 0303 →<br/>upload → hub (UNCHANGED)"]
    C2 --> X
```

## Where NDMC still appears

Only in **validation**. NDMC's published Eswatini files are the one place we can
check our numbers against an independent, trusted source. So the validation
harness (`cdi/src/validation/`) downloads NDMC's files *itself* and compares them
to our output. The **pipeline proper contains no NDMC code** — if a run ever
blocked waiting on an NDMC file, that would be a bug, not a dependency. See
[](03-validation.md).

## The migration, task by task

The work was broken into ordered sub-tasks (the "CDP" docs under
`docs/global-dih/1-cdi-data-pipeline/`). In sequence:

```{mermaid}
flowchart LR
    S["CDP-S<br/>laptop spike<br/>(proves sources + math)"] --> P0["CDP-0<br/>port Eswatini<br/>pipeline into cdi/"]
    P0 --> P1["CDP-1<br/>fetch raw<br/>(4 adapters)"]
    P1 --> P2["CDP-2<br/>grid + regrid<br/>to 0.05°"]
    P2 --> P3["CDP-3<br/>derive indices<br/>(SPI/ESI/SM/EVI2)"]
    P3 --> P4["CDP-4<br/>baseline +<br/>percentile engine"]
    P4 --> P5["CDP-5<br/>validate vs NDMC<br/>(go / no-go)"]
    P5 --> P6["CDP-6/7/8<br/>integrate +<br/>push to hub"]
```

| Task | What it delivered |
|---|---|
| **CDP-S** | A throwaway laptop spike. Proved the sources and math reproduce NDMC (ESI r 0.87, SPI r 0.96 on CHIRPS v3.0). The go-ahead for the build. |
| **CDP-0** | Ported the existing Eswatini pipeline into the generic hub's `cdi/` folder (Docker/Rundeck wiring, the LST/NDVI → ESI/EVI2 rename). |
| **CDP-1** | The raw-fetch adapters: CHIRPS, ERA5-Land (CDS), FLDAS (OPeNDAP), VIIRS (LP DAAC), each subsetting at the server. |
| **CDP-2** | The 0.05° country grid, bounds snapping, antimeridian support, and regridding every source onto that grid. |
| **CDP-3** | Deriving each index (SPI-3 gamma, SM depth-weighting, EVI2 splice, ESI ratio) from the regridded fields. |
| **CDP-4** | The frozen-baseline store and the Gaussian/empirical percentile engine (`STEP_0110`), writing the STEP_0100 contract. |
| **CDP-5** | The self-validation harness: in-house vs NDMC at cell / Inkhundla / D-class level, with a PASS/FAIL gate. |
| **CDP-6/7/8** | Integration: in-house as the only path, per-administration value push, and making GeoNode optional. |

The next chapter, [](02-pipeline-walkthrough.md), follows a single month through
all of these stages in order.
