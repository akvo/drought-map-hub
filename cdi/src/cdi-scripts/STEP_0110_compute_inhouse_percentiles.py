# -*- coding: utf-8 -*-
"""STEP_0110 (CDP-4) — in-house percentiles against a frozen baseline.

Reads the derived-index files (CDP-3) under working_data/index/{PARAM}/ and
writes the SAME contract STEP_0301 already consumes:

    output_data/STEP_0100_{ESI,EVI2,SPI,SM}_pct_rank_{region}.nc
    variable {param}_pct_rank, dims (time, latitude, longitude), 0-1 scale.

So STEP_0301 cannot tell this engine from the old NDMC-GeoTIFF ingest — which
is the point (CDP-4). Two methods behind percentile.method (gaussian default /
empirical). The baseline is a frozen yearly vintage under
working_data/baseline/; --rebuild-baseline writes a new vintage and never
overwrites the old one.

    python STEP_0110_compute_inhouse_percentiles.py --param all [--mode all]
    python STEP_0110_compute_inhouse_percentiles.py --rebuild-baseline \
        --end-year 2026

Design: docs/global-dih/1-cdi-data-pipeline/CDP-4_baseline-percentile-engine.md
"""
import os
import re
import sys
from argparse import ArgumentParser
from datetime import date
from pathlib import Path

import numpy as np
import netCDF4

from libs.config_reader import ConfigParser
from libs import percentiles

HERE = Path(__file__).resolve().parent
INDEX_DIR = (HERE / ".." / ".." / "working_data" / "index").resolve()
BASELINE_DIR = (HERE / ".." / ".." / "working_data" / "baseline").resolve()
PARAMS = ("esi", "evi2", "spi", "sm")
LABELS = {"esi": "ESI", "evi2": "EVI2", "spi": "SPI", "sm": "SM"}
NODATA = -9999.0
ORIGIN_DATE = date(1900, 1, 1)
# Which indices are standardised against a baseline. SPI is already a z-score
# from CDP-3, so it skips standardisation (percentile = Phi(clip(z))).
_STANDARDISE = {"esi", "evi2", "sm"}
_NAME_RE = re.compile(r"_(\d{4})(\d{2})$")


def _slug(region):
    return region.strip().lower().replace(" ", "_")


def _calendar_value(year, month):
    return float((date(year, month, 1) - ORIGIN_DATE).days)


def _ym(path):
    m = _NAME_RE.search(Path(path).stem)
    if not m:
        raise ValueError(f"cannot parse YYYYMM from {path}")
    return int(m.group(1)), int(m.group(2))


def _index_files(param, region):
    src = INDEX_DIR / param.upper()
    return sorted(src.glob(f"{param}_{region}_*.nc")) if src.is_dir() else []


def _read_index(path):
    with netCDF4.Dataset(str(path)) as ds:
        lat = np.asarray(ds.variables["lat"][:], dtype="float64")
        lon = np.asarray(ds.variables["lon"][:], dtype="float64")
        arr = np.asarray(ds.variables["index"][:], dtype="float64")
    return arr, lat, lon


def _latest_year(files):
    return max(_ym(f)[0] for f in files)


def _baseline_path(param, region, end_year):
    return BASELINE_DIR / f"{param}_{region}_v{end_year}.nc"


def _ensure_baseline(param, region, end_year, years):
    """Build the vintage if it is not already frozen on disk."""
    path = _baseline_path(param, region, end_year)
    if path.exists() and path.stat().st_size > 0:
        return path
    return percentiles.build_baseline(param, region, end_year, years,
                                      INDEX_DIR / param.upper(), BASELINE_DIR)


def _percentile_month(param, arr, method, clip, min_years, bl_month):
    """0-1 percentile for one month's index array."""
    if param not in _STANDARDISE:  # SPI: already a z-score
        return percentiles.percentile_gaussian(
            arr, mu=0.0, sigma=1.0, clip=clip)
    mu, sigma, sample, n_valid = bl_month
    if method == "empirical":
        return percentiles.percentile_empirical(arr, sample, min_years)
    p = percentiles.percentile_gaussian(arr, mu, sigma, clip=clip)
    return np.where(n_valid >= min_years, p, NODATA)


def _write_output(param, region_name, output_dir, times, data, lat, lon,
                  end_year, method):
    import libs.netcdf_functions as netcdf

    # The STEP_0100 contract (what STEP_0301 opens) names the file after the
    # RAW region_name ("Fiji"), not the slug used for the raw/index caches.
    out = os.path.join(output_dir,
                       f"STEP_0100_{LABELS[param]}_pct_rank_{region_name}.nc")
    ds = netcdf.initialize_dataset(out, {
        "latitudes": lat, "longitudes": lon, "times": times,
        "time_units": "days since 1900-01-01 00:00:00.0 UTC",
    })
    try:
        var = ds.createVariable(f"{param}_pct_rank", "float32",
                                ("time", "latitude", "longitude"))
        var.units = "1"
        var.missing_value = NODATA
        var.standard_name = f"{param}_pct_rank"
        var.long_name = f"in-house percentile rank for {LABELS[param]} (0-1)"
        for t, arr in enumerate(data):
            var[t] = arr.astype("float32")
        ds.baseline_vintage = str(end_year)
        ds.percentile_method = method
    finally:
        ds.close()
    return out


def _run_param(param, region, region_name, output_dir, end_year, years,
               method, clip, min_years):
    files = _index_files(param, region)  # region = slug, matches index files
    if not files:
        print(f"[{param}] no index files — skipping")
        return False
    bl_path = None
    if param in _STANDARDISE:
        bl_path = _ensure_baseline(param, region, end_year, years)
        if bl_path is None:
            print(f"[{param}] no baseline could be built — skipping")
            return False

    times, data, lat, lon = [], [], None, None
    for f in sorted(files, key=_ym):
        y, m = _ym(f)
        arr, lat, lon = _read_index(f)
        bl_month = (percentiles.load_baseline_month(bl_path, m)
                    if bl_path else None)
        p = _percentile_month(param, arr, method, clip, min_years, bl_month)
        times.append(_calendar_value(y, m))
        data.append(p)
    out = _write_output(param, region_name, output_dir, times, data, lat, lon,
                        end_year, method)
    print(f"[{param}] {len(data)} month(s) -> {os.path.basename(out)}")
    return True


def main(argv=None):
    ap = ArgumentParser(description=__doc__)
    ap.add_argument("--param", default="all", choices=PARAMS + ("all",))
    ap.add_argument("--mode", default="all",
                    help="accepted for CLI parity; the percentile files "
                         "always hold the full history (0303 selects recent).")
    ap.add_argument("--rebuild-baseline", action="store_true",
                    help="freeze a new baseline vintage and exit")
    ap.add_argument("--end-year", type=int, default=None)
    args = ap.parse_args(argv)

    config = ConfigParser()
    region_name = config.get("region_name")
    region = _slug(region_name)
    output_dir = config.get("output_dir").replace("\\", "/")
    baseline_cfg = config.get("baseline")
    pct_cfg = config.get("percentile")
    years = baseline_cfg["years"]
    method = pct_cfg["method"]
    clip = float(pct_cfg["clip_sigma"])
    min_years = int(pct_cfg["min_years"])
    params = PARAMS if args.param == "all" else (args.param,)

    # end_year: CLI > config > latest year present in the index files.
    end_year = args.end_year or baseline_cfg.get("end_year")

    if args.rebuild_baseline:
        if end_year is None:
            print("--rebuild-baseline needs --end-year (or baseline.end_year)",
                  file=sys.stderr)
            return 2
        for param in params:
            if param not in _STANDARDISE:
                continue
            path = percentiles.build_baseline(
                param, region, end_year, years,
                INDEX_DIR / param.upper(), BASELINE_DIR)
            print(f"[{param}] baseline vintage -> "
                  f"{os.path.basename(str(path)) if path else 'none'}")
        return 0

    for param in params:
        files = _index_files(param, region)
        ey = end_year or (_latest_year(files) if files else None)
        if ey is None:
            print(f"[{param}] no index files — skipping")
            continue
        _run_param(param, region, region_name, output_dir, ey, years,
                   method, clip, min_years)
    return 0


if __name__ == "__main__":
    sys.exit(main())
