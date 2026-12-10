#!/usr/bin/env python3
"""CDP-S — sources + math spike.

The lightest evidence that the in-house CDI approach is right: one throwaway
script that produces ONE number per target month — how closely our in-house
ESI/SPI percentiles match NDMC's published percentiles for Eswatini — before
any production code exists.

    python spike_compare.py --months 2016-02,2022-01,2022-07 --params esi,spi
    python spike_compare.py --selftest        # offline math checks, no network

Design: docs/global-dih/1-cdi-data-pipeline/CDP-S_sources-math-spike.md
This is scratch. It does NOT land in cdi/ and reuses none of its contracts.

What it does, per the design doc:
  1. Fetch ERA5-Land e/pev (CDS, one batched request) + CHIRPS-2.0 (vsicurl
     windowed COG reads) for the Eswatini bbox, target + 40-yr baseline months.
  2. Regrid onto NDMC's own Eswatini grid (read NDMC's transform, snap to it,
     never resample the NDMC side); derive ESI = ET/PET ratio (sign-flipped)
     and SPI-3 (gamma fit → z) — see derive_esi() / spi_gamma().
  3. Gaussian percentile p = Φ(clip(z, −3, 3)) against the inline baseline
     μ,σ per calendar month (ESI); p = Φ(SPI) for SPI.
  4. Fetch NDMC published percentiles; compare on cells valid on BOTH sides;
     print per month: Pearson r, mean bias (percentile points), D-class
     same-class % (hub cut-offs 0.30/0.20/0.10/0.05/0.02).

Credentials: ECMWF_API_KEY / ECMWF_API_URL read from the environment, else
from cdi/.env. Never put them on argv; never logged.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import warnings
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np
import numpy.ma as ma
import scipy.stats as stats

# ---------------------------------------------------------------------------
# Constants — all measured/resolved in CDP-S and its parents.
# ---------------------------------------------------------------------------

HERE = Path(__file__).resolve().parent
SCRATCH = HERE / "scratch"
REPO_ROOT = HERE.parent
CDI_ENV = REPO_ROOT / "cdi" / ".env"

GRID_STEP = 0.05

# Eswatini bounds as CELL CENTRES (CDP-2 §3; already on NDMC's …025/…075
# lattice, so the spike aligns with no half-cell shift — CDP-S OQ-4).
ESWATINI_CENTRES = {
    "n_lat": -25.675,
    "s_lat": -27.825,
    "w_lon": 30.675,
    "e_lon": 32.825,
}
# A 0.5° margin so bilinear regridding has neighbours at the edges (CDP-1).
FETCH_MARGIN = 0.5

# Baseline window (CDP-S OQ-3). "fixed" = one 1981–2020 window for every
# target; "rolling" = a 40-year window ending at the target year (capped at
# the data start). Rolling matches NDMC's rolling-history approach and tests
# whether the out-of-baseline 2022 bias is a baseline-window artefact.
DATA_START = 1981          # CHIRPS starts 1981; ERA5-Land fetched from 1981
BASELINE_LENGTH = 40
BASELINE_FIXED = list(range(1981, 2021))  # 1981–2020 inclusive


def baseline_years_for(target_year: int, mode: str) -> list:
    """The baseline years μ,σ (and the SPI gamma fit) are estimated over, for
    one target year. Rolling ends at the target year (≤40 yr once capped)."""
    if mode == "rolling":
        start = max(DATA_START, target_year - (BASELINE_LENGTH - 1))
        return list(range(start, target_year + 1))
    return list(BASELINE_FIXED)

# NDMC authoritative published files (CDP-S D-3; never GeoNode / cached).
NDMC_BASE = (
    "https://droughtcenter.unl.edu/Outgoing/Regional_Percentiles/Southern_Africa"
)
NDMC_DATASET = {"esi": "era5_esi_1mn", "spi": "chirps_spi_3mn"}
# NDMC files: 0–100, nodata −1.0 (CDP-S OQ-5).
NDMC_SCALE = 100.0

# CHIRPS monthly COGs — windowed /vsicurl read, no full download (CDP-1).
# v3.0 is the A/B against v2.0 for the SPI dry-season bias (REPORT rec #1);
# both start 1981, so the baseline window is identical. Note the different
# directory layout between versions.
CHIRPS_COG = {
    "v2.0": (
        "https://data.chc.ucsb.edu/products/CHIRPS/v2.0/global_monthly/"
        "cogs/chirps-v2.0.{year}.{month:02d}.cog"
    ),
    "v3.0": (
        "https://data.chc.ucsb.edu/products/CHIRPS/v3.0/monthly/global/"
        "cogs/chirps-v3.0.{year}.{month:02d}.cog"
    ),
}

# ERA5-Land monthly means via CDS (CDP-1 §6; licence accepted 2026-12-02).
CDS_DATASET = "reanalysis-era5-land-monthly-means"
CDS_VARIABLES = ["total_evaporation", "potential_evaporation"]
CDS_DEFAULT_URL = "https://cds.climate.copernicus.eu/api"
CDS_LICENCE_URL = (
    "https://cds.climate.copernicus.eu/datasets/"
    "reanalysis-era5-land-monthly-means?tab=download#manage-licences"
)

MISSING = -9999.0  # in-house nodata sentinel

# D-class reading rule (CDP-S OQ-2).
ESI_PASS_R = 0.8


# ---------------------------------------------------------------------------
# D-class mapping — byte-for-byte the hub's get_category()
# (app/backend/api/v1/v1_publication/utils.py), as codes 0..5 / −1 (No Data).
# ---------------------------------------------------------------------------

def dclass(value: float) -> int:
    """Scalar D-class code, matching the hub get_category() exactly."""
    value = round(value, 3)
    if value < 0:
        return -1  # No Data
    if value <= 0.02:
        return 5  # D4
    if value <= 0.05:
        return 4  # D3
    if value <= 0.10:
        return 3  # D2
    if value <= 0.20:
        return 2  # D1
    if value <= 0.30:
        return 1  # D0
    return 0  # Normal


def dclass_arr(values: np.ndarray) -> np.ndarray:
    """Vectorised dclass(): round to 3 dp, then the hub's exact cut-offs."""
    v = np.round(values, 3)
    codes = np.zeros(v.shape, dtype=int)  # Normal
    codes = np.where(v <= 0.30, 1, codes)
    codes = np.where(v <= 0.20, 2, codes)
    codes = np.where(v <= 0.10, 3, codes)
    codes = np.where(v <= 0.05, 4, codes)
    codes = np.where(v <= 0.02, 5, codes)
    codes = np.where(v < 0, -1, codes)  # No Data (negative)
    return codes


# ---------------------------------------------------------------------------
# Index derivation — the two functions the NDMC answer would replace.
# ---------------------------------------------------------------------------

def derive_esi(e: np.ndarray, pev: np.ndarray) -> np.ndarray:
    """ESI = actual ET / potential ET from ERA5-Land monthly means.

    CDP-3 §2 / EPIC-2 D-4: ERA5 uses negative = evaporation, so flip the sign
    (ET = −e, PET = −pev). Where there is no evaporative demand (flipped
    PET ≤ 0) the ratio is undefined → nodata. Units cancel in the ratio.

    This is the component carrying the most method uncertainty (NDMC's ERA5
    formula is unpublished) — isolated in one function on purpose.
    """
    et = -e
    pet = -pev
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = et / pet
    ratio = np.where(pet > 0, ratio, np.nan)  # no demand → nodata
    ratio = np.where(np.isfinite(ratio), ratio, np.nan)
    return ratio


def spi_gamma(stack: np.ndarray) -> np.ndarray:
    """Standardized Precipitation Index per the Edwards & McKee / Thom gamma
    method, vectorised per pixel over the time axis.

    Ported verbatim from cdi/src/cdi-scripts/libs/spi_calculations.py
    (calculate_monthly_spi) — the design says the spike *reuses* it.

    Args:
        stack: 3D array [n_periods, lat, lon] of 3-month precip totals
               (mm) for one calendar month across the baseline years.
    Returns:
        3D array of SPI (z-scores); MISSING where the pixel had no rain.
    """
    warnings.simplefilter("ignore")
    values = stack
    data_mask = np.where(values == 0.0, 0, 1)
    masked_values = ma.masked_equal(values, 0.0)
    mean_precip = ma.average(masked_values, axis=0)
    period_log_total = ma.sum(ma.log(masked_values), axis=0)
    period_length = len(values)
    alpha = np.maximum(
        0.01, ma.log(mean_precip) - (period_log_total / period_length)
    )
    alpha_hat = np.reciprocal(alpha * 4.0) * (
        1.0 + ma.sqrt(1.0 + (1.333334 * alpha))
    )
    beta_hat = np.maximum(0.0001, mean_precip / alpha_hat)
    gamma_cd = stats.gamma.cdf(masked_values, a=alpha_hat, scale=beta_hat)
    zero_count = np.sum(np.equal(np.array(values), 0.0), axis=0)
    q_factor = np.clip(zero_count / period_length, 0.0, 1.0)
    cumulative_prob = q_factor + ((1.0 - q_factor) * gamma_cd)
    spi_values = stats.norm.ppf(cumulative_prob)
    return np.where(data_mask, spi_values, MISSING)


def gaussian_percentile(z: np.ndarray, clip: float | None = 3.0) -> np.ndarray:
    """p = Φ(clip(z, −c, c)). ESI clips at ±3 (matches NDMC's published ESI,
    which stops at 100·Φ(±3)); SPI passes clip=None (NDMC does not clip it)."""
    if clip is not None:
        z = np.clip(z, -clip, clip)
    return stats.norm.cdf(z)


def standardise(baseline_stack: np.ndarray, target: np.ndarray) -> np.ndarray:
    """z = (target − μ) / σ, μ,σ per pixel over the baseline (ddof=1).

    baseline_stack: [n_years, H, W]; target: [H, W]. NaN-aware.
    """
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        mu = np.nanmean(baseline_stack, axis=0)
        sigma = np.nanstd(baseline_stack, axis=0, ddof=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        z = (target - mu) / sigma
    z = np.where(sigma > 0, z, np.nan)
    return z


# ---------------------------------------------------------------------------
# Comparison metrics — in-house vs NDMC, both in 0–1, valid-on-both only.
# ---------------------------------------------------------------------------

@dataclass
class Metrics:
    n: int
    r: float
    bias_pp: float          # mean (in-house − NDMC) × 100, percentile points
    same_class_pct: float   # % of cells in the same D-class
    within_one_pct: float   # % within one D-class

    def line(self) -> str:
        return (
            f"r={self.r:+.3f}  bias={self.bias_pp:+.2f}pp  "
            f"same-class={self.same_class_pct:5.1f}%  "
            f"within-1={self.within_one_pct:5.1f}%  (n={self.n})"
        )


def compare(inhouse: np.ndarray, ndmc: np.ndarray) -> Metrics:
    """Both arrays are 0–1 percentiles on the same grid, nodata = NaN.

    Metrics are computed only on cells valid on BOTH sides (CDP-S §2).
    """
    valid = np.isfinite(inhouse) & np.isfinite(ndmc)
    a = inhouse[valid]
    b = ndmc[valid]
    n = int(a.size)
    if n < 2:
        return Metrics(n, float("nan"), float("nan"), float("nan"), float("nan"))
    if np.std(a) == 0 or np.std(b) == 0:
        r = float("nan")
    else:
        r = float(np.corrcoef(a, b)[0, 1])
    bias_pp = float(np.mean(a - b) * 100.0)
    ca = dclass_arr(a)
    cb = dclass_arr(b)
    same = float(np.mean(ca == cb) * 100.0)
    within = float(np.mean(np.abs(ca - cb) <= 1) * 100.0)
    return Metrics(n, r, bias_pp, same, within)


# ---------------------------------------------------------------------------
# Grid helpers (rasterio imported lazily so --selftest needs no GDAL).
# ---------------------------------------------------------------------------

@dataclass
class Grid:
    transform: object  # affine.Affine
    width: int
    height: int
    crs: object

    def bounds_edges(self):
        from rasterio.transform import array_bounds
        return array_bounds(self.height, self.width, self.transform)


def _window_from_bounds(src, left, bottom, right, top):
    from rasterio.windows import Window, from_bounds
    win = from_bounds(left, bottom, right, top, src.transform)
    return Window(
        col_off=int(round(win.col_off)),
        row_off=int(round(win.row_off)),
        width=int(round(win.width)),
        height=int(round(win.height)),
    )


def fetch_scratch_dir(*parts) -> Path:
    d = SCRATCH.joinpath(*parts)
    d.mkdir(parents=True, exist_ok=True)
    return d


# ---------------------------------------------------------------------------
# NDMC reference — read directly from Regional_Percentiles, define the grid.
# ---------------------------------------------------------------------------

def ndmc_url(param: str, year: int, month: int) -> str:
    ds = NDMC_DATASET[param]
    return f"{NDMC_BASE}/{ds}/{year}/{ds}_{year}-{month:02d}-01.tif"


def download_ndmc(param: str, year: int, month: int) -> Path:
    import requests

    ds = NDMC_DATASET[param]
    out = fetch_scratch_dir("ndmc", param) / f"{ds}_{year}-{month:02d}-01.tif"
    if out.exists() and out.stat().st_size > 1000:
        return out
    url = ndmc_url(param, year, month)
    resp = requests.get(url, timeout=120)
    resp.raise_for_status()
    tmp = out.with_suffix(".tif.tmp")
    tmp.write_bytes(resp.content)
    tmp.rename(out)
    return out


def read_ndmc(param: str, year: int, month: int):
    """Return (percentile_0_1 on the Eswatini window with NaN nodata, Grid)."""
    import rasterio

    path = download_ndmc(param, year, month)
    left = ESWATINI_CENTRES["w_lon"] - GRID_STEP / 2
    right = ESWATINI_CENTRES["e_lon"] + GRID_STEP / 2
    top = ESWATINI_CENTRES["n_lat"] + GRID_STEP / 2
    bottom = ESWATINI_CENTRES["s_lat"] - GRID_STEP / 2
    with rasterio.open(path) as src:
        win = _window_from_bounds(src, left, bottom, right, top)
        arr = src.read(1, window=win).astype("float64")
        transform = src.window_transform(win)
        grid = Grid(transform, win.width, win.height, src.crs or "EPSG:4326")
    # 0–100 → 0–1; nodata (−1.0 fill, any negative) → NaN (CDP-S OQ-5).
    arr = np.where(arr < 0, np.nan, arr / NDMC_SCALE)
    return arr, grid


# ---------------------------------------------------------------------------
# CHIRPS — windowed /vsicurl COG read, cached raw to scratch.
# ---------------------------------------------------------------------------

def read_chirps_window(year: int, month: int, version: str = "v2.0"):
    """Return (precip mm array with NaN nodata, affine transform, crs).

    Windowed /vsicurl read of the monthly COG over the padded Eswatini bbox;
    the raw window is cached to scratch (per version) so re-runs transfer
    nothing.
    """
    import rasterio

    cache = (
        fetch_scratch_dir("chirps", version) / f"chirps_{year}{month:02d}.npz"
    )
    if cache.exists():
        z = np.load(cache, allow_pickle=True)
        from affine import Affine
        return z["arr"], Affine(*z["transform"]), "EPSG:4326"

    url = CHIRPS_COG[version].format(year=year, month=month)
    left = ESWATINI_CENTRES["w_lon"] - GRID_STEP / 2 - FETCH_MARGIN
    right = ESWATINI_CENTRES["e_lon"] + GRID_STEP / 2 + FETCH_MARGIN
    top = ESWATINI_CENTRES["n_lat"] + GRID_STEP / 2 + FETCH_MARGIN
    bottom = ESWATINI_CENTRES["s_lat"] - GRID_STEP / 2 - FETCH_MARGIN
    env = rasterio.Env(
        GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
        CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".cog,.tif",
        # CHC's server is intermittently flaky: it occasionally serves a
        # truncated body or an HTML error page, which GDAL then rejects with
        # "not recognized as a supported file format". Let GDAL retry HTTP
        # 429/5xx itself, and retry the open below for a bad body sneaking
        # through with a 200.
        GDAL_HTTP_MAX_RETRY="3",
        GDAL_HTTP_RETRY_DELAY="2",
    )
    from rasterio.errors import RasterioIOError
    for attempt in range(3):
        try:
            with env, rasterio.open(f"/vsicurl/{url}") as src:
                win = _window_from_bounds(src, left, bottom, right, top)
                arr = src.read(1, window=win).astype("float64")
                transform = src.window_transform(win)
            break
        except RasterioIOError:
            if attempt == 2:
                raise
            time.sleep(2 * (attempt + 1))  # ponytail: linear backoff, fine for a 3-try spike fetch
    arr = np.where(arr < 0, np.nan, arr)  # CHIRPS nodata −9999 / ocean
    np.savez(
        cache, arr=arr, transform=np.array(transform[:6], dtype="float64")
    )
    return arr, transform, "EPSG:4326"


# ---------------------------------------------------------------------------
# ERA5-Land — one batched CDS request for every needed year × month.
# ---------------------------------------------------------------------------

def load_credentials() -> dict:
    env = {}
    if CDI_ENV.exists():
        for line in CDI_ENV.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    # Real environment wins over the .env file.
    for k in ("ECMWF_API_KEY", "ECMWF_API_URL"):
        if os.environ.get(k):
            env[k] = os.environ[k]
    return env


def fetch_era5land(years: list[int], months: list[int]):
    """One batched CDS request → path to a NetCDF holding e & pev for every
    (year, month) over the Eswatini window. Cached to scratch."""
    import cdsapi

    tag = (f"{min(years)}-{max(years)}_n{len(years)}"
           f"_m{'-'.join(f'{m:02d}' for m in months)}")
    out = fetch_scratch_dir("era5land") / f"era5land_{tag}.nc"
    if out.exists() and out.stat().st_size > 1000:
        return out

    creds = load_credentials()
    key = creds.get("ECMWF_API_KEY")
    url = creds.get("ECMWF_API_URL") or CDS_DEFAULT_URL
    if not key:
        raise SystemExit(
            "ECMWF_API_KEY is not set (env or cdi/.env). Put the CDS personal "
            f"access token in cdi/.env and accept the ERA5-Land licence at "
            f"{CDS_LICENCE_URL}"
        )
    area = [  # CDS area is [N, W, S, E], padded by the fetch margin.
        ESWATINI_CENTRES["n_lat"] + FETCH_MARGIN,
        ESWATINI_CENTRES["w_lon"] - FETCH_MARGIN,
        ESWATINI_CENTRES["s_lat"] - FETCH_MARGIN,
        ESWATINI_CENTRES["e_lon"] + FETCH_MARGIN,
    ]
    request = {
        "product_type": ["monthly_averaged_reanalysis"],
        "variable": CDS_VARIABLES,
        "year": [str(y) for y in years],
        "month": [f"{m:02d}" for m in months],
        "time": ["00:00"],
        "data_format": "netcdf",
        "download_format": "unarchived",
        "area": area,
    }
    client = cdsapi.Client(url=url, key=key, quiet=True, progress=False)
    tmp = out.with_suffix(".nc.tmp")
    try:
        client.retrieve(CDS_DATASET, request, str(tmp))
    except Exception as exc:  # noqa: BLE001 — surface a clean message
        msg = str(exc)
        if "licence" in msg.lower() or "license" in msg.lower():
            raise SystemExit(
                "CDS refused the request: the account owning ECMWF_API_KEY has "
                f"not accepted the ERA5-Land licence. Accept it once at "
                f"{CDS_LICENCE_URL}"
            ) from exc
        raise SystemExit(f"CDS request failed: {msg[:400]}") from exc
    tmp.rename(out)
    return out


def era5land_ratio(nc_path: Path, year: int, month: int):
    """Return (ESI ratio array with NaN nodata, affine transform, crs) for one
    (year, month), derived via derive_esi() on the ERA5-Land grid."""
    import xarray as xr
    from affine import Affine

    ds = xr.open_dataset(nc_path)
    # Time coordinate name varies by CDS vintage (time / valid_time).
    tname = "valid_time" if "valid_time" in ds.coords else "time"
    times = ds[tname].values
    sel = None
    for i, t in enumerate(np.atleast_1d(times)):
        ts = np.datetime64(t, "M").astype(object)
        if ts.year == year and ts.month == month:
            sel = i
            break
    if sel is None:
        ds.close()
        raise RuntimeError(f"ERA5-Land has no {year}-{month:02d} in {nc_path}")

    def layer(name_opts):
        for nm in name_opts:
            if nm in ds:
                return np.asarray(ds[nm].isel({tname: sel}).values, dtype="float64")
        raise KeyError(f"none of {name_opts} in ERA5-Land file")

    e = layer(["e", "total_evaporation"])
    pev = layer(["pev", "potential_evaporation"])
    ratio = derive_esi(e, pev)

    lat = np.asarray(ds["latitude"].values, dtype="float64")
    lon = np.asarray(ds["longitude"].values, dtype="float64")
    ds.close()
    res_x = float(lon[1] - lon[0])
    res_y = float(lat[1] - lat[0])  # negative (lat descending)
    transform = Affine.translation(
        lon[0] - res_x / 2, lat[0] - res_y / 2
    ) * Affine.scale(res_x, res_y)
    return ratio, transform, "EPSG:4326"


# ---------------------------------------------------------------------------
# Regridding onto the NDMC grid (never resample the NDMC side — CDP-S OQ-4).
# ---------------------------------------------------------------------------

def regrid_to(arr, src_transform, src_crs, grid: Grid, method: str):
    from rasterio.warp import Resampling, reproject

    resampling = {
        "bilinear": Resampling.bilinear,
        "nearest": Resampling.nearest,
    }[method]
    dst = np.full((grid.height, grid.width), np.nan, dtype="float64")
    reproject(
        source=np.ascontiguousarray(arr),
        destination=dst,
        src_transform=src_transform,
        src_crs=src_crs,
        dst_transform=grid.transform,
        dst_crs=grid.crs,
        src_nodata=np.nan,
        dst_nodata=np.nan,
        resampling=resampling,
    )
    return dst


# ---------------------------------------------------------------------------
# Per-month in-house computations.
# ---------------------------------------------------------------------------

def three_month_window(year: int, month: int):
    """The (year, month) triple ending at (year, month): [M, M−1, M−2]."""
    out = []
    y, m = year, month
    for _ in range(3):
        out.append((y, m))
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    return out


def chirps_exists(year: int, month: int) -> bool:
    return year > 1981 or (year == 1981 and month >= 1)


def inhouse_spi(year: int, month: int, grid: Grid, mode: str,
                version: str, log):
    """In-house SPI-3 percentile for (year, month) on the NDMC grid."""
    stack_years = sorted(set(baseline_years_for(year, mode)) | {year})
    acc_list = []
    used_years = []
    for y in stack_years:
        window = three_month_window(y, month)
        if not all(chirps_exists(yy, mm) for yy, mm in window):
            log(f"    SPI: skip {y}-{month:02d} (3-mo window predates CHIRPS)")
            continue
        total = None
        for yy, mm in window:
            raw, tr, crs = read_chirps_window(yy, mm, version)
            reg = regrid_to(raw, tr, crs, grid, "bilinear")
            total = reg if total is None else total + reg
        acc_list.append(total)
        used_years.append(y)
    stack = np.stack(acc_list, axis=0)  # [n, H, W]; NaN over ocean
    # spi_gamma works on plain floats; feed 0.0 where NaN and re-mask after.
    filled = np.where(np.isfinite(stack), stack, 0.0)
    spi = spi_gamma(filled)
    ti = used_years.index(year)
    spi_target = spi[ti]
    land = np.isfinite(stack[ti]) & (spi_target != MISSING)
    z = np.where(land, spi_target, np.nan)
    p = gaussian_percentile(z, clip=None)  # NDMC does not clip SPI
    p = np.where(np.isfinite(z), p, np.nan)
    log(f"    SPI: {len(used_years)} baseline periods, "
        f"{int(np.isfinite(p).sum())} valid cells")
    return p


def inhouse_esi(year: int, month: int, nc_path: Path, grid: Grid, mode: str,
                log):
    """In-house ESI percentile for (year, month) on the NDMC grid."""
    byears = baseline_years_for(year, mode)
    base = []
    for y in byears:
        ratio, tr, crs = era5land_ratio(nc_path, y, month)
        base.append(regrid_to(ratio, tr, crs, grid, "bilinear"))
    baseline = np.stack(base, axis=0)
    t_ratio, tr, crs = era5land_ratio(nc_path, year, month)
    target = regrid_to(t_ratio, tr, crs, grid, "bilinear")
    z = standardise(baseline, target)
    p = gaussian_percentile(z, clip=3.0)  # ESI clips at ±3 (matches NDMC)
    p = np.where(np.isfinite(z), p, np.nan)
    log(f"    ESI: baseline {byears[0]}–{byears[-1]} ({len(byears)} yr), "
        f"{int(np.isfinite(p).sum())} valid cells")
    return p


# ---------------------------------------------------------------------------
# Self-checks — the only tests a throwaway needs (CDP-S §9). No network.
# ---------------------------------------------------------------------------

def selftest() -> int:
    print("Self-checks (offline) — CDP-S §9")
    rng = np.random.default_rng(0)
    p = rng.random((44, 44))

    # 1. Identical inputs → r = 1, bias = 0, 100% same class.
    m = compare(p.copy(), p.copy())
    assert abs(m.r - 1.0) < 1e-9, m
    assert abs(m.bias_pp) < 1e-9, m
    assert abs(m.same_class_pct - 100.0) < 1e-9, m
    print(f"  [ok] identical inputs → {m.line()}")

    # 2. A known +0.1 shift (0–1) → bias = +10.0 percentile points.
    base = np.clip(p, 0, 0.85)
    shifted = base + 0.1
    m = compare(shifted, base)
    assert abs(m.bias_pp - 10.0) < 1e-9, m  # +0.1 in 0–1 == +10 pp
    print(f"  [ok] +0.1 shift → bias {m.bias_pp:+.2f}pp (== +0.1 in 0–1)")

    # 3. D-class mapping at the exact hub cut-offs.
    # Values at 3 dp so get_category's round(value, 3) is a no-op. (A value
    # like 0.0201 rounds to 0.020 → D4; that IS the hub's behaviour.)
    cases = {
        -1.0: -1, 0.0: 5, 0.02: 5, 0.021: 4, 0.05: 4, 0.051: 3,
        0.10: 3, 0.101: 2, 0.20: 2, 0.201: 1, 0.30: 1, 0.301: 0, 1.0: 0,
    }
    for value, expected in cases.items():
        got = dclass(value)
        assert got == expected, f"dclass({value})={got} != {expected}"
    assert np.array_equal(
        dclass_arr(np.array(list(cases))), np.array(list(cases.values()))
    )
    print(f"  [ok] D-class cut-offs at 0.30/0.20/0.10/0.05/0.02 ({len(cases)} edges)")

    # 4. derive_esi sign + nodata: ET=−e, PET=−pev, nodata where PET ≤ 0.
    e = np.array([[-2.0, -1.0], [-1.0, 1.0]])    # ERA5 sign: neg = evaporation
    pev = np.array([[-4.0, -4.0], [0.0, -4.0]])  # [1,0]: pev=0 → no demand
    esi = derive_esi(e, pev)
    assert abs(esi[0, 0] - 0.5) < 1e-12          # ET/PET = 2/4
    assert abs(esi[0, 1] - 0.25) < 1e-12         # 1/4
    assert np.isnan(esi[1, 0])                    # PET = 0 → nodata
    assert abs(esi[1, 1] - (-0.25)) < 1e-12       # e>0 → ET=−1, PET=4 → −0.25
    print("  [ok] derive_esi sign-flip + nodata over no-demand cells")

    # 5. spi_gamma: a constant positive series is ~median (SPI ≈ 0 → p ≈ 0.5).
    const = np.full((40, 3, 3), 50.0)
    spi = spi_gamma(const)
    p_spi = gaussian_percentile(spi[0], clip=None)
    assert np.all(np.abs(p_spi - 0.5) < 0.2), p_spi
    # an all-zero-rain pixel is masked to MISSING.
    z = np.zeros((40, 1, 1))
    assert spi_gamma(z)[0, 0, 0] == MISSING
    print("  [ok] spi_gamma: constant → ~median percentile; zero-rain → nodata")

    # 6. gaussian_percentile clip: Φ(clip(±9,±3)) == Φ(±3).
    assert abs(gaussian_percentile(np.array([9.0]))[0]
               - stats.norm.cdf(3.0)) < 1e-12
    assert abs(gaussian_percentile(np.array([9.0]), clip=None)[0] - 1.0) < 1e-9
    print("  [ok] gaussian_percentile clips ESI z at ±3; SPI unclipped")

    print("\nAll self-checks passed.")
    return 0


# ---------------------------------------------------------------------------
# Main run.
# ---------------------------------------------------------------------------

def parse_month(s: str):
    y, m = s.split("-")
    return int(y), int(m)


def ndmc_self_sanity(param: str, year: int, month: int, log) -> None:
    """NDMC files compared against themselves give a perfect score before any
    in-house comparison is trusted (CDP-S §9 sanity)."""
    arr, _ = read_ndmc(param, year, month)
    m = compare(arr.copy(), arr.copy())
    ok = (abs(m.r - 1.0) < 1e-9 and abs(m.bias_pp) < 1e-9
          and abs(m.same_class_pct - 100.0) < 1e-9)
    log(f"    sanity NDMC-vs-itself: {m.line()} {'OK' if ok else 'FAIL'}")
    if not ok:
        raise SystemExit("NDMC self-sanity failed — aborting before comparison")


def run(months: list[str], params: list[str], baseline_mode: str,
        chirps_version: str = "v2.0") -> int:
    def log(msg=""):
        print(msg, flush=True)

    log(f"CDP-S spike — Eswatini  |  baseline={baseline_mode} "
        f"({BASELINE_LENGTH} yr)  |  CHIRPS={chirps_version}  |  "
        f"run {date.today().isoformat()}")
    log(f"params={params}  months={months}")
    log("")

    targets = [parse_month(m) for m in months]

    # ESI: one batched CDS request covering a contiguous superset of every
    # year any target's baseline needs, so fixed and rolling share one file.
    nc_path = None
    if "esi" in params:
        needed = set()
        for y, _ in targets:
            needed |= set(baseline_years_for(y, baseline_mode)) | {y}
        esi_years = list(range(min(needed), max(needed) + 1))
        esi_months = sorted({m for _, m in targets})
        log(f"Fetching ERA5-Land (CDS): years {esi_years[0]}–{esi_years[-1]}, "
            f"months {esi_months} — one batched request…")
        nc_path = fetch_era5land(esi_years, esi_months)
        log(f"  → {nc_path.name}\n")

    results = {}
    for (year, month) in targets:
        key = f"{year}-{month:02d}"
        log(f"=== {key} ===")
        results[key] = {}
        for param in params:
            ndmc_self_sanity(param, year, month, log)
            ndmc_arr, grid = read_ndmc(param, year, month)
            if param == "spi":
                inh = inhouse_spi(
                    year, month, grid, baseline_mode, chirps_version, log
                )
            else:
                inh = inhouse_esi(
                    year, month, nc_path, grid, baseline_mode, log
                )
            m = compare(inh, ndmc_arr)
            results[key][param] = m.__dict__
            log(f"  {param.upper():4s} vs NDMC: {m.line()}")
        log("")

    # Headline + the OQ-2 reading rule.
    log("================ SUMMARY ================")
    header = f"{'month':9s} " + " ".join(
        f"{p.upper()+' r':>8s} {p.upper()+' bias':>9s} {p.upper()+' same%':>9s}"
        for p in params
    )
    log(header)
    for key in results:
        cells = [f"{key:9s}"]
        for p in params:
            m = results[key].get(p)
            if m:
                cells.append(
                    f"{m['r']:>8.3f} {m['bias_pp']:>8.2f}p {m['same_class_pct']:>8.1f}%"
                )
        log(" ".join(cells))
    log("")
    _reading(results, params, log)

    vtag = "" if chirps_version == "v2.0" else "_" + chirps_version.replace(".", "")
    out = SCRATCH / f"results_{baseline_mode}{vtag}.json"
    out.write_text(json.dumps(
        {"baseline_mode": baseline_mode,
         "baseline_length": BASELINE_LENGTH,
         "chirps_version": chirps_version,
         "run_date": date.today().isoformat(),
         "params": params, "months": months, "results": results},
        indent=2))
    log(f"Wrote {out}")
    return 0


def _reading(results, params, log):
    """Apply the CDP-S OQ-2 reading rule to the median ESI/SPI r."""
    def median_r(p):
        rs = [results[k][p]["r"] for k in results
              if p in results[k] and np.isfinite(results[k][p]["r"])]
        return float(np.median(rs)) if rs else float("nan")

    log("Reading (CDP-S OQ-2):")
    esi_r = median_r("esi") if "esi" in params else float("nan")
    spi_r = median_r("spi") if "spi" in params else float("nan")
    if "esi" in params:
        log(f"  median ESI r = {esi_r:+.3f}")
    if "spi" in params:
        log(f"  median SPI r = {spi_r:+.3f}")
    if "esi" in params and np.isfinite(esi_r):
        if esi_r >= ESI_PASS_R:
            log("  → ESI r ≳ 0.8: source variable and ESI math look right — "
                "start the build (CDP-0 → CDP-6).")
        elif "spi" in params and np.isfinite(spi_r) and spi_r >= ESI_PASS_R:
            log("  → ESI low, SPI high: sources/percentile math fine; the ESI "
                "FORMULA is the problem. Take EPIC-2 D-4's fallback before building.")
        else:
            log("  → Both low: the percentile method or baseline is wrong. "
                "Fix the approach before any production code exists.")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--months", default="2016-02,2022-01,2022-07",
        help="comma-separated YYYY-MM target months",
    )
    ap.add_argument(
        "--params", default="esi,spi",
        help="comma-separated subset of {esi,spi}",
    )
    ap.add_argument(
        "--baseline", default="fixed", choices=["fixed", "rolling"],
        help="baseline window: 'fixed' 1981–2020, or 'rolling' 40-yr ending "
             "at each target year (default: fixed)",
    )
    ap.add_argument(
        "--chirps", default="v2.0", choices=["v2.0", "v3.0"],
        help="CHIRPS version for SPI (A/B the dry-season bias; default v2.0)",
    )
    ap.add_argument(
        "--selftest", action="store_true",
        help="run the offline math self-checks and exit (no network)",
    )
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()
    months = [s.strip() for s in args.months.split(",") if s.strip()]
    params = [s.strip().lower() for s in args.params.split(",") if s.strip()]
    bad = set(params) - {"esi", "spi"}
    if bad:
        ap.error(f"unknown params: {sorted(bad)} (only esi, spi)")
    return run(months, params, args.baseline, args.chirps)


if __name__ == "__main__":
    sys.exit(main())
