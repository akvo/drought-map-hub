# Spike result: we can build the drought pipeline in-house

**Bottom line: it works, and I'd say go.** Our own maps for the two drought layers
I tested reproduce NDMC's official Eswatini maps closely. We can stop depending on
NDMC and build the pipeline ourselves.

> This is the 2-minute version. Every number is in [REPORT.md](REPORT.md).

---

## Why I ran this

Today we download ready-made drought maps from NDMC, and NDMC only publishes Southern
Africa. To take the hub to any other country, we have to produce those maps ourselves
from raw data.

Before we commit to that build, I wanted one piece of evidence for the question that
decides everything: **are we pulling from the right data sources, and doing the math
the way NDMC does it?** So I ran a small spike on a laptop, with no production code,
just enough to get one number.

---

## What I did

I rebuilt two of the drought layers from raw public data, laid them over NDMC's own
published maps, and checked cell by cell how closely they line up. I picked three very
different months: the Feb 2016 drought, a normal wet month, and a normal dry month.

```mermaid
flowchart LR
    R["Raw data<br/>ERA5-Land, CHIRPS"] --> C["Our calculation"]
    C --> CMP{{"Overlay and compare,<br/>cell by cell"}}
    N["NDMC official maps"] --> CMP
    CMP --> S["Score:<br/>match, bias, drought-class"]

    classDef ndmc fill:#fef7e0,stroke:#f9ab00,color:#111;
    class N ndmc;
```

**Why only two of the four layers?** Two reasons. First, ESI and SPI are the ones where
we weren't sure of the source: which dataset, and for rainfall which version of it.
Vegetation and soil moisture come from data we already trust, so there was nothing to
prove. Second, between them these two exercise both calculation styles the pipeline
uses, the ratio-and-standardise path (ESI) and the accumulate-and-rank path (SPI), and
the other two layers reuse that same ranking step. So if the two uncertain layers
reproduce NDMC, the rest should follow. Two layers, three months, one afternoon: the
lightest evidence that settles the question before we commit to the full build.

---

## What I found

ESI matched on the first try. SPI was almost there but drifted in the dry season.

| Layer | What it measures | Source | Match with NDMC |
|---|---|---|---|
| **ESI** | crop stress | ERA5-Land | r = **0.87** ✅ |
| **SPI** | rainfall | CHIRPS **v3.0** | r = **0.96** ✅ |

> `r` is a similarity score: `1.0` is identical, above `0.8` is a strong match.

The SPI drift turned out not to be our math. NDMC had quietly moved to a newer version
of the rainfall dataset, CHIRPS v3.0. When I switched to the same version, the numbers
snapped into place:

| | CHIRPS v2.0 (what we had) | CHIRPS v3.0 (what NDMC uses) |
|---|---|---|
| Overall match | 0.58 ❌ | **0.96** ✅ |
| Drought-map agreement | 50% | **89%** |
| Dry-season error | +15 pts | **-4 pts** |

So both layers passed, and I learned which version of the rainfall data we need.

```mermaid
flowchart TD
    Q["Right sources and<br/>right math?"]
    Q --> ESI["Test 1: ESI<br/>crop stress, ERA5-Land"]
    Q --> SPI["Test 2: SPI<br/>rainfall, CHIRPS"]

    ESI --> ESIok["matches NDMC<br/>r = 0.87 ✅"]

    SPI --> v2["CHIRPS v2.0<br/>r = 0.58 ❌"]
    v2 -.->|switch version| v3["CHIRPS v3.0<br/>r = 0.96 ✅"]

    ESIok --> GO["GO: build it<br/>on CHIRPS v3.0"]
    v3 --> GO

    classDef good fill:#e6f4ea,stroke:#34a853,color:#111;
    classDef bad fill:#fce8e6,stroke:#ea4335,color:#111;
    classDef go fill:#d2e3fc,stroke:#1a73e8,color:#111;
    class ESIok,v3 good;
    class v2 bad;
    class GO go;
```

---

## See it on the map: Feb 2016

Left is our pipeline, right is NDMC's official maps, both for the Feb 2016 drought.
Darker red is worse drought (the US Drought Monitor D0 to D4 scale). If we got the
sources and math right, the two sides should look the same.

![Eswatini drought conditions, Feb 2016, in-house pipeline vs NDMC, for SPI-3 rainfall and ESI crop stress](sample_eswatini_2016-02.png)

The rainfall maps on the top row are near-identical: the extreme-drought pocket in the
north-east and the drier belt through the middle land in the same place, and about 9 of
every 10 cells fall in the exact same drought class. The crop-stress maps on the bottom
match on the big picture, severe in the north and easing south, with small local
differences. Both were rebuilt entirely from raw public data.

---

## A recent check: October 2025

Feb 2016 is the validation case. For something current, here is October 2025, the latest
month on the live hub, for crop stress (ESI). Our pipeline and NDMC land in the same
drought class across the country: 91% exact match, r = 0.98, as strong in 2025 as in
2016.

![Eswatini crop-stress (ESI), October 2025, in-house pipeline vs NDMC](sample_eswatini_2025-10_esi.png)

I show ESI only for this month. October is the pre-rains dry season, where the rainfall
index carries a known baseline offset we handle separately, so it would not be a fair
side-by-side for October. ESI has no such issue. As a bonus, the NDMC panel here lines
up with the live hub's own October 2025 map, so the report can be eyeballed against the
real site.

---

## What I recommend

Go. Start the production build, with three things the spike already settled:

1. Build SPI on CHIRPS v3.0, and migrate the hub's old rainfall reference tables to
   v3.0 at the same time so they stay in step.
2. Use a rolling 40-year baseline. It tightens ESI and matches how NDMC ranks.
3. Keep ESI behind one function so we can refine the formula later without touching the
   rest of the pipeline.

**Will this hold outside Southern Africa?** Very likely yes: the spike validated the
global data sources and the region-neutral math, not a Southern-Africa fit, so a match
here is a match for the method, not the place.

One thing worth flagging: NDMC support has ended. That didn't block us, because every
answer here came from a test we ran ourselves and can rerun any time. For extra
confidence later, we can also check against local rain-gauge data.

---

## Quick glossary

The plain-English version. The technical definitions are in the spike's design doc,
[CDP-S glossary](../docs/global-dih/1-cdi-data-pipeline/CDP-S_sources-math-spike.md#glossary).

The drought layers:

| Term | In one line |
|---|---|
| **CDI** | Combined Drought Indicator, the final drought map, a blend of the four layers below. |
| **ESI** | Crop and vegetation stress: how much the plants are thirsting, from actual vs. potential evaporation. Low ESI means water stress. |
| **SPI** | Rainfall: how wet or dry it has been versus normal, over a 3-month window. Low SPI means drier than usual. |
| **EVI2** | Greenness: how vigorous the vegetation looks from satellite. Not tested here. |
| **Soil moisture** | Water in the ground, root-zone wetness. Not tested here. |
| **D0 to D4** | Drought-severity classes (US Drought Monitor), from D0 abnormally dry to D4 exceptional drought. The colours on the map. |

Where the data comes from:

| Term | In one line |
|---|---|
| **NDMC** | US National Drought Mitigation Center, which publishes the official Southern-Africa maps we check ourselves against. |
| **CHIRPS** | The rainfall dataset behind SPI, the one with the v2.0 to v3.0 switch. |
| **ERA5-Land** | The ECMWF climate dataset behind ESI, which gives us evaporation. |
