# -*- coding: utf-8 -*-
"""CDP-4: baseline store + percentile engine.

Turns each derived index (CDP-3) into a 0-1 percentile per cell and calendar
month against a stored, versioned baseline. Two methods behind one switch
(``percentile.method``):

    gaussian : p = Phi(clip((x - mu) / sigma, -c, +c))   (default, EPIC-2 D-6)
    empirical: mid-rank (count(b<x) + 0.5*count(b=x)) / n (fixes rank_parameter)

The baseline is a FROZEN yearly vintage: a published month never drifts when a
new month arrives (generation-1's bug). A roll-forward writes a new vintage and
never overwrites the old one.

ponytail: the vintage file stores only the per-(month, year, cell) ``sample``
and its ``n_valid``; mu/sigma are recomputed from the sample on load. Same
numbers as storing them, half the writer, and no chance of a stored mu drifting
out of step with its sample.
"""
from pathlib import Path

import numpy as np
from scipy.stats import norm

NODATA = -9999.0


# --- pure percentile functions ------------------------------------------------

def percentile_gaussian(x, mu, sigma, clip=3.0):
    """p = Phi(clip((x - mu)/sigma, -clip, +clip)); nodata where sigma<=0 or any
    input is nodata. SPI is already a z-score, so the caller passes mu=0,
    sigma=1 and this becomes Phi(clip(z))."""
    x = np.asarray(x, dtype="float64")
    mu = np.broadcast_to(np.asarray(mu, dtype="float64"), x.shape)
    sigma = np.broadcast_to(np.asarray(sigma, dtype="float64"), x.shape)
    valid = (x != NODATA) & (mu != NODATA) & (sigma != NODATA) & (sigma > 0)
    safe_sigma = np.where(sigma > 0, sigma, 1.0)
    z = np.clip((x - mu) / safe_sigma, -clip, clip)
    p = norm.cdf(z)
    return np.where(valid, p, NODATA)


def percentile_empirical(x, sample, min_years=10):
    """Mid-rank percentile of ``x`` (lat,lon) against ``sample`` (year,lat,lon).

    p = (count(b < x) + 0.5*count(b == x)) / n over valid baseline years. This
    fixes both rank_parameter defects: the max value gives (n-0.5)/n, not
    (n-1)/n, and ties divide by the right n. nodata where x is nodata or fewer
    than ``min_years`` valid baseline years.
    """
    x = np.asarray(x, dtype="float64")
    sample = np.asarray(sample, dtype="float64")
    valid_s = sample != NODATA
    n = valid_s.sum(axis=0)
    less = ((sample < x) & valid_s).sum(axis=0)
    eq = ((sample == x) & valid_s).sum(axis=0)
    safe_n = np.where(n > 0, n, 1)
    p = (less + 0.5 * eq) / safe_n
    good = (x != NODATA) & (n >= min_years)
    return np.where(good, p, NODATA)


# --- baseline store -----------------------------------------------------------

def _month_year_from_name(path):
    """(year, month) from an index filename '…_{YYYYMM}.nc'."""
    stem = Path(path).stem
    tag = stem.split("_")[-1]
    return int(tag[:4]), int(tag[4:6])


def build_baseline(param, region, end_year, years, index_dir, baseline_dir):
    """Freeze a baseline vintage from the derived-index files of ``param``.

    Reads working_data/index/{PARAM}/{param}_{region}_{YYYYMM}.nc, groups by
    calendar month over the window [end_year-years+1, end_year], and writes
    working_data/baseline/{param}_{region}_v{end_year}.nc with dims
    (month=12, year, lat, lon): per-cell ``sample`` and ``n_valid``. Returns the
    path, or None if no index files are present.
    """
    import netCDF4

    index_dir = Path(index_dir)
    files = sorted(index_dir.glob(f"{param}_{region}_*.nc"))
    if not files:
        return None
    start_year = end_year - years + 1
    by_month = {}  # month -> list of (year, path)
    lat = lon = None
    for f in files:
        y, m = _month_year_from_name(f)
        if start_year <= y <= end_year:
            by_month.setdefault(m, []).append((y, f))

    # Grid from the first file.
    with netCDF4.Dataset(str(files[0])) as ds:
        lat = np.asarray(ds.variables["lat"][:], dtype="float64")
        lon = np.asarray(ds.variables["lon"][:], dtype="float64")
    nlat, nlon = len(lat), len(lon)

    max_years = max((len(v) for v in by_month.values()), default=0)
    sample = np.full((12, max_years, nlat, nlon), NODATA, dtype="float64")
    n_valid = np.zeros((12, nlat, nlon), dtype="float64")

    for m, entries in by_month.items():
        for k, (y, f) in enumerate(sorted(entries)):
            with netCDF4.Dataset(str(f)) as ds:
                sample[m - 1, k] = np.asarray(ds.variables["index"][:],
                                              dtype="float64")
        valid = sample[m - 1] != NODATA
        n_valid[m - 1] = valid.sum(axis=0)

    baseline_dir = Path(baseline_dir)
    baseline_dir.mkdir(parents=True, exist_ok=True)
    out = baseline_dir / f"{param}_{region}_v{end_year}.nc"
    tmp = out.with_suffix(".nc.tmp")
    with netCDF4.Dataset(str(tmp), "w") as ds:
        ds.createDimension("month", 12)
        ds.createDimension("year", max_years)
        ds.createDimension("lat", nlat)
        ds.createDimension("lon", nlon)
        ds.createVariable("lat", "f8", ("lat",))[:] = lat
        ds.createVariable("lon", "f8", ("lon",))[:] = lon
        v = ds.createVariable("sample", "f8",
                              ("month", "year", "lat", "lon"),
                              fill_value=NODATA)
        v[:] = sample
        nv = ds.createVariable("n_valid", "f8", ("month", "lat", "lon"))
        nv[:] = n_valid
        ds.baseline_start = start_year
        ds.baseline_end = end_year
        ds.years = years
        ds.param = param
    tmp.replace(out)
    return out


def load_baseline_month(path, month):
    """(mu, sigma, sample, n_valid) for one calendar month (1-12) of a vintage.

    mu/sigma are computed from the stored sample over valid years (ddof=1), so
    they can never drift from it. Cells with no valid year give mu=sigma=NODATA.
    """
    import netCDF4

    with netCDF4.Dataset(str(path)) as ds:
        sample = np.asarray(ds.variables["sample"][month - 1], dtype="float64")
        n_valid = np.asarray(ds.variables["n_valid"][month - 1],
                             dtype="float64")
    masked = np.ma.masked_equal(sample, NODATA)
    mu = np.ma.mean(masked, axis=0)
    # ddof=1 needs >=2 valid years; where <2, std is undefined -> nodata.
    sigma = np.ma.std(masked, axis=0, ddof=1)
    mu = np.where(n_valid >= 1, np.ma.filled(mu, NODATA), NODATA)
    sigma = np.where(n_valid >= 2, np.ma.filled(sigma, NODATA), NODATA)
    return mu, sigma, sample, n_valid


if __name__ == "__main__":  # ponytail: one runnable self-check for the math
    # Gaussian: p(mu)=0.5; clip at +/-3 gives the tail bounds; sigma=0 -> nodata.
    g = percentile_gaussian(np.array([[0.0, 30.0, -30.0]]),
                            mu=np.array([[0.0, 0.0, 0.0]]),
                            sigma=np.array([[1.0, 1.0, 1.0]]))
    assert abs(g[0, 0] - 0.5) < 1e-9
    assert abs(g[0, 1] - 0.99865) < 1e-4 and abs(g[0, 2] - 0.00135) < 1e-4
    z0 = percentile_gaussian(np.array([[5.0]]), np.array([[0.0]]),
                             np.array([[0.0]]))
    assert z0[0, 0] == NODATA

    # Empirical: the max value -> (n-0.5)/n, a tie splits, n<min -> nodata.
    s = np.array([[[1.0]], [[2.0]], [[3.0]], [[4.0]]])  # 4 years, 1 cell
    e_max = percentile_empirical(np.array([[4.0]]), s, min_years=1)
    assert abs(e_max[0, 0] - (3 + 0.5) / 4) < 1e-9
    e_few = percentile_empirical(np.array([[4.0]]), s, min_years=10)
    assert e_few[0, 0] == NODATA
    print("percentiles.py self-check OK")
