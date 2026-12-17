(adjusting-cdi-weights)=
# Adjusting the CDI weights

The CDI is a weighted blend of up to four percentile inputs — ESI, SPI, SM and
EVI2. The blend is controlled by one config block:

```json
"cdi_parameters": {
  "weights": { "esi": 0.45, "evi2": 0.0, "spi": 0.45, "sm": 0.10 }
}
```

This page is the single place that explains **when** to change those numbers,
**what a weight of 0 actually does**, and **how** to change them safely. The
*reason* the current Eswatini defaults look the way they do lives with the
science, in {ref}`the EVI2 lesson <evi2-excluded>`.

## The validated default

| Input | Weight | Note |
|---|---|---|
| ESI | 0.45 | reproduces NDMC well (r 0.89) |
| SPI | 0.45 | reproduces NDMC well (r 0.93) |
| SM | 0.10 | reproduces NDMC well (r 0.92) |
| EVI2 | **0.0** | excluded — source mismatch, see below |

These are the human-readable realisation of an `esi : spi : sm = 3 : 3 : 1`
split (exactly 0.4286 / 0.4286 / 0.1428); the readable set validates
identically. The exact ESI/SPI/SM ratio barely moves the combined correlation
(0.906–0.915 across sensible splits) — **dropping EVI2 is what matters**.

## When a weight is set to 0

Setting an input's weight to 0 is a deliberate decision, made in one of three
situations:

1. **Source mismatch.** The input cannot be reproduced against the trusted
   reference no matter which ranking transform is used. This is why **EVI2 is 0
   today** (our VIIRS EVI2 correlates only ~0.57 with NDMC's `evi2_1mn`). See
   {ref}`the EVI2 lesson <evi2-excluded>` for the full evidence and the
   rejected MODIS alternative.
2. **A country has no data for that input.** Some bounding boxes have no usable
   soil-moisture or vegetation feed — an atoll CDI may be **SPI-only**. Set the
   missing inputs to 0 for that instance.
3. **Re-validation says so.** If a future validation run fails, CDP-5 fixes the
   fallback order: change the percentile method first, then set **ESI** to 0,
   then enable the EVI2 sensor offset — re-running validation after each step.

:::{important}
A weight of 0 does **not** mean "contributes nothing to the sum." STEP_0301
**drops the input entirely from the CDI time axis** — a zero-weight input is
never opened, and its date gaps stop constraining which months the CDI covers.
This is why, with EVI2 at 0, the pipeline now exports **every** month
(including the Jan/Jul/Aug that EVI2 lacks) instead of only the months all four
inputs share.
:::

## How to change the weights

(cdi-weights-the-rule)=
Two rules hold for any change:

- **The four weights must total 1.0.** `STEP_0301` exits with an error
  otherwise (a small floating-point tolerance is allowed).
- **Change every copy together.** The weights are seeded in **five** places. If
  they drift apart, a freshly provisioned instance silently blends differently
  from the one you tested.

| # | File | Role |
|---|---|---|
| 1 | `cdi/config/cdi_project_settings.json.example` | the example an instance copies from |
| 2 | `cdi/src/background-jobs/change-cdi-weight.sh` | the tool's own default values |
| 3 | `app/rundeck/templates/job_template.json` | the Rundeck job template (carries `--lst_weight` / `--ndvi_weight` legacy aliases) |
| 4 | `configure.sh` | first-time instance setup |
| 5 | `app/backend/source/config/cdi_project_settings.template.json` | the backend template |

The supported way to edit an instance's live config is the script, which
rewrites `cdi/config/cdi_project_settings.json` with `jq`:

```bash
cdi/src/background-jobs/change-cdi-weight.sh \
  --esi_weight=0.45 --evi2_weight=0.0 --spi_weight=0.45 --sm_weight=0.10
```

## After changing weights

The weights only take effect when the blend is recomputed. Re-run the blend and
everything downstream of it, or the exported GeoTIFFs stay stale:

```bash
python STEP_0301_CDI_weighted_sum.py        # blend with the new weights
python STEP_0302_rank_cdi_pooled.py         # pooled rank (if cdi_ranking=pooled)
python STEP_0303_export_ranking_data_rasters.py -m all   # re-export tifs
```

See {ref}`the stale-artifacts lesson <stale-artifacts>` for why this matters,
and [](running-the-pipeline.md) for running the full chain. After any weight
change that is meant to ship, re-run the validation harness
([](../pipeline/03-validation.md)) and confirm the gate still passes.
