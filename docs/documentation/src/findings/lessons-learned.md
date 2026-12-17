# Lessons learned

Hard-won findings from building and validating the in-house pipeline. Each one
cost real debugging time; they are written down so nobody re-checks them. If you
are about to "fix" something in the SPI chain, the EVI2 weight, or a validation
mismatch, read the relevant section first.

(chirps-version)=
## CHIRPS version: NDMC uses v3.0, not v2.0

The single biggest driver of in-house↔NDMC agreement for rainfall was the
**CHIRPS version**. NDMC's published `chirps_spi_3mn` is built on **CHIRPS
v3.0**. Measured on Eswatini:

- In-house SPI on **v2.0**: median r **0.58** vs NDMC.
- In-house SPI on **v3.0**: median r **0.96** vs NDMC.

The whole residual SPI gap was a version mismatch, not a sources-or-math error.

**Watch out:** the two versions live at *different URL paths* on the CHIRPS
server, and v3.0 monthly files are rainfall **in millimetres**, not an SPI — you
still compute SPI from them. Switching version also means moving the rainfall
**normals/climatology** to v3.0 in the same change, or the baseline and the data
disagree. A later A/B spike confirmed the version choice is settled: v2.0 vs
v3.0, same pipeline, v3.0 wins decisively; do not revisit.

(grid-alignment)=
## Grid alignment: snap to cell centres before comparing

NDMC's grid centres sit at `…025` / `…075` (0.05° lattice). `config_reader`
treats configured bounds as cell **centres**. If a country's bounds are on whole
degrees instead, the in-house grid is **half a cell off** from NDMC, and every
cell-level comparison is quietly misaligned — correlations look worse than the
science actually is.

Always snap new-country bounds to 0.05° centres before a run or an NDMC
comparison. Coverage is not the problem (the Eswatini grid covers all 59
Tinkhundla); *alignment* is. A separate check proved the grid itself is never
the cause of a validation miss once bounds are snapped — moving a correct field
between the two grids does not change the Inkhundla result.

(evi2-excluded)=
## EVI2 is excluded from the CDI

EVI2 is weighted **0** in the validated Eswatini CDI. Our VIIRS EVI2 field
correlates only **~0.57** with NDMC's `evi2_1mn`, and **no ranking transform**
(Gaussian, empirical, VCI, smoothing) moves that number, because NDMC builds
EVI2 from a *different source* — "NDVI and EVI2 with modeled backups" — that we
cannot reproduce from 14 years of VIIRS.

- **MODIS Terra (MOD13A3) was tested** as the likely NDMC backbone and
  **rejected**: r **0.477**, *worse* than VIIRS. (Terra also retires 2026-12-01,
  so it is not a durable feed anyway.) Do not re-try it.
- This is a **known source mismatch, not a pipeline bug**. The other three
  inputs reproduce NDMC well (ESI 0.89, SPI 0.93, SM 0.92), and the combined CDI
  with EVI2 dropped reaches r 0.908 and passes the gates.

For *how* to change the weights (the 5 seed locations, the total-1.0 rule, and
what a weight of 0 does to the time axis), see
{ref}`Adjusting the CDI weights <adjusting-cdi-weights>`.

(stale-artifacts)=
## Stale artifacts: re-run downstream after any manual re-run

A validation investigation once concluded the in-house **SPI was broken** on
drought months (same-class as low as 0%). It was not. The GeoTIFFs being
validated were **stale**: the `STEP_0100` percentile inputs had been regenerated
by hand, but `STEP_0301 → 0302 → 0303` had **not** been re-run, so the exported
tifs predated the current percentiles by hours.

The proof chain that located it is worth repeating as a debugging template:

1. The regridded precip matched clean CHIRPS v3.0 → fetch/regrid fine.
2. `Φ(index z)` computed by hand matched NDMC → the derive/gamma fine.
3. The current `STEP_0100_SPI` aggregated correctly → the percentile step fine.
4. Only the on-disk `STEP_0303` tif was wrong, and its file mtime was **hours
   older** than the `STEP_0100` input → **stale export**.

Re-running `STEP_0301 → 0302 → 0303` fixed it: drought months jumped from
~56–61% to ~80–97% same-class.

**Rule:** a normal full run (`STEP_0000`) does every stage in order and is safe.
But whenever you re-run **one** stage by hand, re-run everything downstream of
it, or you validate yesterday's rasters. The earlier "SPI has no frozen
baseline" theory was a real but *non-causal* property
({ref}`the non-stationarity trap <the-non-stationarity-trap>`); the
actual cause was staleness.

(validation-sources)=
## Validation data sources: what is real and what is not

When validating, be precise about which "reference" you are using:

- **`akvotest.org`** data is **seeded fake** (`random.uniform`, Faker
  narratives). Never use it as a validation reference.
- **`cdie.ndrma.org.sz`** (the Eswatini production instance) is **real** but
  **frozen at publish time** — its percentiles do not move when you re-run,
  because percentiles are non-stationary. Useful as a point-in-time check, not
  as a live oracle.
- **NDMC's `Regional_Percentiles` files** (ingested locally under
  `cdi/src/validation/ndmc_geotiffs/`, with the `.tif` rasters gitignored) are
  the real reference the harness compares against. Pin them with a checksum.
- **Never mix the GeoTIFF archive and GeoNode** for the same month — different
  vintages, 0/59 values matched once.

## Access facts (so nobody re-measures them)

- NDMC `Regional_Percentiles` publishes **Southern Africa only** (12–43°E,
  18–36°S). No other region can ever depend on it.
- **Suomi-NPP / VNP13A3 delivery ends 1 November 2026**; successor VJ113A3.
- **FLDAS global has no PET** variable → ESI must come from ERA5-Land.
- The on-prem `hydro1` GES DISC OPeNDAP returns **410 (retired)**; use Earthdata
  Cloud OPeNDAP instead.
- All four NDMC inputs start in **2012** (EVI2 backfilled to all 12 months on
  11 Aug 2026).
- Google Earth Engine is **not** available to the DIH deployment for routine
  runs (it hosts CHIRPS v2.0 but not v3.0 anyway).
