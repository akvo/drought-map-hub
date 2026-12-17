#!/usr/bin/env python3
"""CDP-3 driver: derive one index per month from CDP-2's regridded fields.

Reads the config-grid month files regrid_raw.py wrote under
working_data/regrid/{PARAM}/ and writes one derived-index file per month under
working_data/index/{PARAM}/{param}_{region}_{YYYYMM}.nc (variable ``index``, on
the CDP-2 grid). CDP-4 (STEP_0110) then percentiles these against the baseline.

    python derive_indices.py --param all [--force] [--dry-run]
    python derive_indices.py --param spi

Idempotent and resumable: a present output is skipped unless --force. Runs on
files already on disk; no network. SPI uses the whole available precip history
for the 3-month accumulation and gamma fit, then writes a z-score per month.
Design: docs/global-dih/1-cdi-data-pipeline/CDP-3_index-derivation.md
"""
import re
import sys
from argparse import ArgumentParser
from pathlib import Path

import numpy as np
import netCDF4

from libs.config_reader import ConfigParser
from libs import indices
from libs.fetch_sources import write_grid_nc

HERE = Path(__file__).resolve().parent
REGRID_DIR = (HERE / ".." / ".." / "working_data" / "regrid").resolve()
INDEX_DIR = (HERE / ".." / ".." / "working_data" / "index").resolve()
PARAMS = ("spi", "sm", "esi", "evi2")
NODATA = -9999.0

# Regrid variables per param (must match libs.regrid.PARAM_REGRID).
_SM_VARS = ("SoilMoi00_10cm_tavg", "SoilMoi10_40cm_tavg",
            "SoilMoi40_100cm_tavg")
_NAME_RE = re.compile(r"_(\d{4})(\d{2})(?:_([A-Za-z0-9]+))?$")


def _slug(region):
    return region.strip().lower().replace(" ", "_")


def _ym(path):
    """(year, month, sensor|None) from a regrid filename."""
    m = _NAME_RE.search(Path(path).stem)
    if not m:
        raise ValueError(f"cannot parse YYYYMM from {path}")
    return int(m.group(1)), int(m.group(2)), m.group(3)


def _read(path, var):
    with netCDF4.Dataset(str(path)) as ds:
        lat = np.asarray(ds.variables["lat"][:], dtype="float64")
        lon = np.asarray(ds.variables["lon"][:], dtype="float64")
        arr = np.asarray(ds.variables[var][:], dtype="float64")
    return arr, lat, lon


def _out_path(param, region, year, month):
    return INDEX_DIR / param.upper() / f"{param}_{region}_{year}{month:02d}.nc"


def _write_index(param, region, year, month, arr, lat, lon, derivation):
    out = _out_path(param, region, year, month)
    write_grid_nc(out, {"index": arr}, lat, lon,
                  {"derivation": derivation,
                   "source": f"{param} {year}-{month:02d}"})
    return out


def _derive_spi(region, force, dry_run, accumulation):
    """SPI needs the full history: accumulate, group by calendar month, fit."""
    src_dir = REGRID_DIR / "SPI"
    files = (sorted(src_dir.glob(f"spi_{region}_*.nc"))
             if src_dir.is_dir() else [])
    if not files:
        print("[spi] 0 file(s) to derive")
        return []
    months = [_ym(f) for f in files]
    order = sorted(range(len(files)), key=lambda i: months[i][:2])
    files = [files[i] for i in order]
    months = [months[i] for i in order]

    stack, lat, lon = [], None, None
    for f in files:
        arr, lat, lon = _read(f, "precip")
        stack.append(arr)
    accum = indices.spi3_accumulate(np.stack(stack), accumulation)

    # Group accumulated months by calendar month, fit+transform each group.
    z_by_index = {}
    by_cal = {}
    for i, (y, m, _) in enumerate(months):
        by_cal.setdefault(m, []).append(i)
    for m, idxs in by_cal.items():
        series = np.stack([accum[i] for i in idxs])
        z = indices.derive_spi(series)
        for k, i in enumerate(idxs):
            z_by_index[i] = z[k]

    written = []
    for i, (y, m, _) in enumerate(months):
        out = _out_path("spi", region, y, m)
        if not force and out.exists() and out.stat().st_size > 0:
            continue
        if dry_run:
            print(f"  would derive spi {y}-{m:02d}")
            continue
        _write_index("spi", region, y, m, z_by_index[i], lat, lon,
                     f"SPI-{accumulation} gamma z-score")
        print(f"  {out.name}")
        written.append(out)
    return written


def _derive_per_month(param, region, force, dry_run, cfg):
    src_dir = REGRID_DIR / param.upper()
    files = sorted(src_dir.glob(f"{param}_{region}_*.nc")) \
        if src_dir.is_dir() else []
    if param == "evi2":
        files = _evi2_pick_sensor(files, cfg)
    failures = []
    for f in files:
        y, m, _ = _ym(f)
        out = _out_path(param, region, y, m)
        if not force and out.exists() and out.stat().st_size > 0:
            continue
        if dry_run:
            print(f"  would derive {param} {y}-{m:02d}")
            continue
        try:
            if param == "sm":
                layers = [_read(f, v)[0] for v in _SM_VARS]
                _, lat, lon = _read(f, _SM_VARS[0])
                arr = indices.derive_sm(layers, cfg["sm_weights"])
                deriv = "weighted root-zone soil moisture"
            elif param == "esi":
                e, lat, lon = _read(f, "e")
                pev, _, _ = _read(f, "pev")
                arr = indices.derive_esi(e, pev)
                deriv = "ET/PET ratio (provisional)"
            else:  # evi2
                raw, lat, lon = _read(f, "evi2")
                arr = indices.derive_evi2(raw)
                deriv = "EVI2 (scale removed)"
            _write_index(param, region, y, m, arr, lat, lon, deriv)
            print(f"  {out.name}")
        except Exception as exc:  # noqa: BLE001 — record, keep going
            print(f"  FAILED {param} {f.name}: {str(exc)[:200]}",
                  file=sys.stderr)
            failures.append(f.name)
    return failures


def _evi2_pick_sensor(files, cfg):
    """One file per month: VNP13A3 before the splice month, VJ113A3 from it on.

    ponytail: the measured per-pixel sensor offset (CDP-3 D-3) is NOT applied —
    both are VIIRS on sister satellites and the bias may be negligible (D-3).
    Add the offset step if CDP-5 shows a significant splice discontinuity.
    """
    splice = cfg["evi2_splice"]
    by_month = {}
    for f in files:
        y, m, sensor = _ym(f)
        by_month.setdefault((y, m), {})[sensor] = f
    chosen = []
    for key in sorted(by_month):
        opts = by_month[key]
        want = "VJ113A3" if key >= splice else "VNP13A3"
        chosen.append(opts.get(want) or next(iter(opts.values())))
    return chosen


def main(argv=None):
    ap = ArgumentParser(description=__doc__)
    ap.add_argument("--param", required=True, choices=PARAMS + ("all",))
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    config = ConfigParser()
    region = _slug(config.get("region_name"))
    derivation = config.get("derivation")
    splice = derivation["evi2"]["splice_month"]
    cfg = {
        "sm_weights": derivation["sm"]["weights"],
        "evi2_splice": (int(splice[:4]), int(splice[5:7])),
    }
    accumulation = derivation["spi"]["accumulation_months"]
    params = PARAMS if args.param == "all" else (args.param,)

    any_fail = False
    for param in params:
        print(f"[{param}] deriving" + (" (force)" if args.force else ""))
        if param == "spi":
            _derive_spi(region, args.force, args.dry_run, accumulation)
        else:
            failures = _derive_per_month(param, region, args.force,
                                         args.dry_run, cfg)
            any_fail = any_fail or bool(failures)
    if any_fail:
        print("One or more months failed; see above.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
