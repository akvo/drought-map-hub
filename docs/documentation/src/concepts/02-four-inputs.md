# The four inputs — and why these four

Drought shows up in rain, in the air, in the soil and in the plants. The CDI
uses exactly one satellite-derived measure for each of those, so that the blend
sees the whole picture instead of one slice of it. This chapter explains each
input: what it measures, where the raw data comes from, how far back its
history goes, and how much it counts toward the final CDI.

## The four at a glance

| Input | Measures | Raw source | Native grid | Baseline | Eswatini weight |
|---|---|---|---|---|---|
| **SPI** | rainfall vs normal | CHIRPS v3.0 | 0.05° | 40 yr | 0.45 |
| **ESI** | evaporative stress | ERA5-Land (ET / PET) | 0.1° | 40 yr | 0.45 |
| **SM** | root-zone soil moisture | FLDAS Noah (0–100 cm) | 0.1° | 40 yr | 0.10 |
| **EVI2** | vegetation greenness | VIIRS (VNP13A3 → VJ113A3) | 1 km | 14 yr | 0 |

The weights are a per-country config value, not a constant. The Eswatini set
above (ESI 0.45 / SPI 0.45 / SM 0.10 / EVI2 0) is the **validated** one — see
the note on EVI2 below and [](03-percentiles-and-baselines.md). A deployment
sets its own weights; the pipeline skips any input weighted 0.

## SPI — rainfall

**SPI (Standardized Precipitation Index)** answers "has it rained enough?" It
takes the total rainfall over a window (we use **3 months**, SPI-3, which
captures seasonal rather than single-storm deficits), then expresses it as how
far that total sits from the historical normal for that place and season.

- **Source: CHIRPS v3.0** (Climate Hazards Group InfraRed Precipitation with
  Station data), a 0.05° gridded rainfall product that blends satellite
  estimates with rain-gauge records. We read a small window over the country
  directly from the cloud-hosted COG — no global download.
- CHIRPS is on the **same 0.05° lattice** as our output grid, so it needs no
  resampling, only a windowed read.
- History goes back to 1981, so SPI gets a full **40-year baseline**.

:::{important}
The CHIRPS **version** matters and was a hard-won finding. NDMC's published SPI
is built on **v3.0**, not v2.0. On v2.0 the in-house SPI correlated only ~0.58
with NDMC; on v3.0 it jumps to ~0.96. Switching version also means moving the
rainfall *normals* to the same version. See
{ref}`the CHIRPS-version lesson <chirps-version>`.
:::

## ESI — evaporative stress

**ESI (Evaporative Stress Index)** answers "is the land losing water to the air
faster than it should?" It is the ratio of **actual evaporation (ET)** to
**potential evaporation (PET)** — how much water is actually leaving the surface
versus how much *could* leave under the current weather. A low ratio means the
land has run out of water to give up: an early, sensitive drought signal.

- **Source: ERA5-Land** monthly means from the Copernicus Climate Data Store
  (CDS), variables `total_evaporation` (`e`) and `potential_evaporation`
  (`pev`), at 0.1°.
- We could not use FLDAS for ESI: the global FLDAS product has **no PET
  variable** (measured). ERA5-Land is the only open route.
- ESI carries the **most method uncertainty**. NDMC's exact ESI formula is not
  public, and ERA5-Land's `pev` has documented quirks in arid regions. So ESI is
  isolated behind one function (`derive_esi`) and could be dropped to weight 0
  if it ever fails to reconcile. The working definition: ET/PET, standardised
  per calendar month, clipped at ±3σ, then converted to a percentile.

## SM — soil moisture

**SM (Soil Moisture)** answers "is there water in the root zone?" — the water
plants can actually reach.

- **Source: FLDAS Noah** (`FLDAS_NOAH01_C_GL_M.001`) via NASA Earthdata Cloud
  OPeNDAP, read as a tiny bounding-box subset (~45 KB/month).
- We combine three soil layers into a **0–100 cm root-zone** value with
  depth weights **0.1 · (0–10 cm) + 0.3 · (10–40 cm) + 0.6 · (40–100 cm)** —
  the deeper layers count more because that is where roots draw water. These
  weights match NDMC's old toolkit (`RootZone2`) and live in config.
- 40-year baseline.

## EVI2 — vegetation

**EVI2 (two-band Enhanced Vegetation Index)** answers "are the plants healthy?"
It is a greenness index computed from satellite reflectance; low greenness
relative to normal signals vegetation stress.

- **Source: VIIRS**, specifically **VNP13A3** (on the Suomi-NPP satellite) at
  1 km, QC-masked.
- **A hard deadline drives the design:** NASA stops delivering all Suomi-NPP
  data — VNP13A3 included — on **1 November 2026**. The successor is **VJ113A3**
  (on NOAA-20). The pipeline splices VNP13A3 up to 2026-10 and VJ113A3 after,
  handling the sensor switch from day one.
- VIIRS only started in 2012, so EVI2 gets a shorter **14-year baseline** — the
  one component with a materially shorter history.

:::{warning}
**EVI2 is currently excluded from the Eswatini CDI (weight 0).** Our EVI2 field
correlates only ~0.57 with NDMC's `evi2_1mn` no matter which ranking transform
we try, because NDMC builds EVI2 from a *different source* ("NDVI and EVI2 with
modeled backups") that we cannot reproduce from 14 years of VIIRS. We even
tested MODIS Terra (MOD13A3) as the likely NDMC backbone and it was *worse*
(r 0.477). This is a known source mismatch, not a bug. See
{ref}`why EVI2 is excluded <evi2-excluded>`.
:::

## Why not a single index?

Because each input fails on its own in a different way, and the blend covers for
them:

- Rainfall (SPI) can look normal while crops die in soil that never recharged.
- Soil moisture (SM) misses a slow hydrological drought.
- Vegetation (EVI2) lags — plants look fine until they suddenly do not.
- Evaporative stress (ESI) is early and sensitive but the hardest to pin down.

Blending with weights lets a country emphasise what its data supports and
down-weight what it does not — which is exactly what the Eswatini weights do.

## When four inputs is the wrong answer

The four-input CDI assumes all four sources actually have data over the country.
For **small island and atoll states** that assumption breaks:

- A 0.05° grid cell is ~30 km² — bigger than many atolls.
- FLDAS and ERA5-Land are land-only models with **zero land cells** over
  atolls, so SM and ESI simply do not exist there.
- Only CHIRPS rainfall reliably covers scattered islands.

For such places the honest product is **rainfall-only (SPI)**, published as a
*rainfall drought index*, not a "combined" indicator (the pipeline supports this
through weights `spi: 1.0`, the rest `0`). NDMC confirmed the same: at
small-island scale most remotely-sensed inputs are not viable, and they fall
back to station-based indicators. This is the per-country **product profile**
decision, and it is why the pipeline also has to handle countries that cross the
antimeridian (Fiji) — see {ref}`the antimeridian <antimeridian>`.
