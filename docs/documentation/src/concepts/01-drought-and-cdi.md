# Drought and the Combined Drought Indicator

This chapter starts from zero: what drought actually *is*, why you cannot
measure it with a single rain gauge, and how the Drought Intelligence Hub turns
four satellite measurements into one colour on a map.

## What is drought?

Drought is not "it did not rain." It is a **deficit relative to what is normal
for that place and that time of year**. Ten millimetres of rain in a month is a
catastrophe for an English spring and a windfall for the Namib Desert. The same
number means opposite things depending on the local climate. So every useful
drought measure is **relative**, never absolute.

Scientists split drought into four kinds that arrive in sequence:

```{mermaid}
flowchart LR
    M["Meteorological<br/>(rainfall deficit)"] --> A["Agricultural<br/>(dry soil, stressed crops)"]
    A --> H["Hydrological<br/>(low rivers, reservoirs, groundwater)"]
    H --> S["Socioeconomic<br/>(failed harvests, water rationing)"]
```

- **Meteorological** — less rain than normal. The first signal.
- **Agricultural** — the soil dries out and plants are stressed. Follows weeks
  to months later.
- **Hydrological** — rivers, reservoirs and groundwater fall. Months to years.
- **Socioeconomic** — crops fail, water is rationed, livelihoods suffer.

No single sensor sees all of this. Rainfall alone misses a crop already dying
in dry soil; soil moisture alone misses a river system running low. That is why
the Hub combines **several** signals.

## Why a *combined* indicator

Each satellite product answers one question:

| Question | What it measures | Our input |
|---|---|---|
| Has it rained enough? | Rainfall vs normal | **SPI** |
| Is the land losing water to the air faster than it should? | Evaporative stress | **ESI** |
| Is there water in the root zone? | Soil moisture | **SM** |
| Are the plants healthy? | Vegetation greenness | **EVI2** |

The **Combined Drought Indicator (CDI)** blends these four into one number per
location, so a map can show a single, honest "how bad is it here" even though
drought is really several things at once. The next chapter,
[](02-four-inputs.md), explains why these four and where each comes from.

## From a number to a drought class

The blended CDI is a **percentile**: a value between 0 and 1 that says "this
month ranks in the driest X% of years on record for this place and month."
A percentile of 0.05 means *only 5% of years were this dry or drier* — a severe
event. (The next chapter, [](03-percentiles-and-baselines.md), explains exactly
how we compute a percentile.)

The Hub then maps that percentile onto the **U.S. Drought Monitor** five-level
scale, which is the standard partners recognise:

| Class | Meaning | CDI percentile ≤ | Code |
|---|---|---|---|
| **D4** | Exceptional drought | 0.02 | 5 |
| **D3** | Extreme drought | 0.05 | 4 |
| **D2** | Severe drought | 0.10 | 3 |
| **D1** | Moderate drought | 0.20 | 2 |
| **D0** | Abnormally dry | 0.30 | 1 |
| — | Normal or wet | > 0.30 | 0 |

These cut-offs live in one place in the hub code — `get_category()` in
`app/backend/api/v1/v1_publication/utils.py` — and the validation harness uses
the identical thresholds so both sides of a comparison are classified the same
way. A negative value means *no data* (ocean, missing pixels), not "wet."

:::{note}
The D0–D4 cut-offs and the final "pooled ranking" step are **Akvo's own
choices**, following the U.S. Drought Monitor. They are not part of NDMC's
method. Keep that distinction in mind: some of the pipeline is reproducing
NDMC's science, and some is the Hub's own product decisions.
:::

## Where the Hub fits

The Drought Intelligence Hub is three parts that only make sense together:

- **`cdi/`** — the pipeline this handbook is about. It produces the monthly
  drought maps (GeoTIFF rasters + per-administration values).
- **`app/`** — the web application where reviewers validate a map and publish
  it, and where the public explores published maps.
- **`geonode/`** — the spatial data store the maps are uploaded to.

A map's life: the pipeline runs monthly → outputs are pushed to the hub →
reviewers validate → the public frontend serves the published map. Everything
in this handbook happens in that first step, inside `cdi/`.

## Key terms

SPI
: Standardized Precipitation Index — the rainfall input.

ESI
: Evaporative Stress Index — the evaporation input.

SM
: Soil Moisture — the root-zone water input.

EVI2
: two-band Enhanced Vegetation Index — the vegetation input.

CDI
: Combined Drought Indicator — the weighted blend of the four, expressed as a
  0–1 percentile and shown as a D-class.

percentile
: where this month ranks against the historical record for the same place and
  calendar month. Low = dry.

D-class
: the D0–D4 drought severity level a percentile maps to.
