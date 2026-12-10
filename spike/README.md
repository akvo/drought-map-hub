# CDP-S — sources + math spike

Throwaway evidence that the in-house CDI approach is right, **before** any
production code exists. One script produces one number per target month: how
closely in-house ESI/SPI percentiles match NDMC's published percentiles for
Eswatini.

Design doc: [`../docs/global-dih/1-cdi-data-pipeline/CDP-S_sources-math-spike.md`](../docs/global-dih/1-cdi-data-pipeline/CDP-S_sources-math-spike.md)

This is **scratch**. It does not land in `cdi/`, reuses none of its contracts,
and the downloaded rasters under `scratch/` are never committed (see
`.gitignore`). The only piece of production code it borrows is the hub's
D-class cut-offs (`get_category`), reimplemented verbatim in `dclass()`.

## What it does

1. **Fetch** (Eswatini bbox, 3 target months + 40-yr baseline 1981–2020):
   - ERA5-Land `e`/`pev` via one batched Copernicus CDS request (`cdsapi`).
   - CHIRPS monthly precip via `/vsicurl` windowed COG reads (no full
     download; the window is cached to `scratch/chirps/<version>/`).
     `--chirps v2.0|v3.0` A/Bs the version — **v3.0 is the match** (see REPORT).
   - NDMC published percentiles read **directly** from
     `Regional_Percentiles/Southern_Africa` (never GeoNode / a cached copy).
2. **Regrid** every in-house input onto NDMC's own Eswatini 0.05° grid
   (bilinear). The NDMC side is never resampled.
3. **Derive** ESI = ET/PET ratio (sign-flipped) and SPI-3 (gamma fit → z),
   then the Gaussian percentile `p = Φ(clip(z, ±3))` (ESI) / `p = Φ(z)` (SPI)
   against the inline baseline μ,σ per calendar month.
4. **Compare** on cells valid on both sides and print, per month: Pearson r,
   mean bias (percentile points), and D-class same-class %.

## Setup

```bash
cd spike
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Credentials (`ECMWF_API_KEY`, `ECMWF_API_URL`) are read from the environment,
else from `../cdi/.env`. The CDS account must have accepted the
[ERA5-Land licence](https://cds.climate.copernicus.eu/datasets/reanalysis-era5-land-monthly-means?tab=download#manage-licences).
CHIRPS and NDMC need no auth.

## Run

```bash
# offline math self-checks (no network) — run this first
.venv/bin/python spike_compare.py --selftest

# the real comparison (default = the three CDP-S target months)
.venv/bin/python spike_compare.py --months 2016-02,2022-01,2022-07 --params esi,spi

# SPI only (no CDS / no credentials needed); A/B the CHIRPS version
.venv/bin/python spike_compare.py --params spi --chirps v3.0 --baseline rolling
```

Flags: `--baseline fixed|rolling` (rolling = 40-yr window ending at each target
year, the production default) and `--chirps v2.0|v3.0`.

The first full run fetches ~360 CHIRPS windows (cached afterwards) and one CDS
request, so it takes a while; re-runs are fast. Results are written to
`scratch/results_<baseline>[_v30].json`.

## Visual outputs

- **[`SUMMARY.md`](SUMMARY.md)** — a 2-minute, non-technical version of the
  report (mermaid diagrams, traffic-light tables, the sample map).
- **[`REPORT.md`](REPORT.md)** — the full write-up with every number.
- **`plot_sample.py`** → `sample_eswatini_2016-02.png` — a side-by-side drought
  map (in-house vs NDMC) for the Feb-2016 drought, SPI and ESI. It is **offline**
  (reads only what `scratch/` already cached) and needs `matplotlib`:

  ```bash
  .venv/bin/python plot_sample.py            # defaults: 2016-02, rolling, v3.0
  .venv/bin/python plot_sample.py --month 2022-07 --out sample_dry.png
  ```

## Reading the number (CDP-S OQ-2)

- **ESI r ≳ 0.8** → the source variable and ESI math are right; start the
  build (CDP-0 → CDP-6).
- **ESI low, SPI high** → sources/percentile math fine; the ESI *formula* is
  the problem. Take EPIC-2 D-4's fallback (ask NDMC, or ESI → weight 0) before
  building.
- **Both low** → stop; the percentile method or baseline is wrong.

## Known caveats (from the design doc)

- The three target months are one drought (`2016-02`), one normal wet
  (`2022-01`), one normal dry (`2022-07`).
- A fixed 1981–2020 baseline won't match NDMC's undisclosed 40-year *rolling*
  window exactly; a **uniform** bias across months is the signature of that
  mismatch, not a method error (CDP-S OQ-3).
- ERA5-Land `pev` changed definition in Nov 2021 (now open-water). A 40-yr
  baseline spans both, so an ESI bias concentrated in the post-2021 target
  month implicates the `pev` break, not our formula (CDP-S OQ-6).
