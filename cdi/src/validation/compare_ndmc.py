"""CDP-5 — compare the in-house percentiles to the pinned NDMC reference.

Reads the in-house ``STEP_0100_{LABEL}_pct_rank_{region}.nc`` output and the
NDMC reference pinned by ``fetch_ndmc_reference.py``, and reports — per input
(ESI/EVI2/SPI/SM), per month, on cells valid on BOTH sides — Pearson r, mean
bias and RMSE in percentile points, plus D-class agreement. It writes
``report.md``, ``summary.json`` (machine-readable verdict), ``metrics.csv``,
and exits non-zero on FAIL so CI or a reviewer can gate on it.

Both sides are 0–1 percentiles on the same 0.05° NDMC-aligned grid (CDP-2).
NDMC files are read directly from the pinned reference, never GeoNode (D-2).

Scope (this module): the **cell-level per-input** comparison — the spike-proven
backbone (CDP-S). The Inkhundla-level aggregation and the final-CDI comparison
(CDP-5 §2) are a follow-up slice: they need, respectively, the Eswatini
boundaries (`eswatini.topojson`) and a confirmed NDMC-CDI source, and the
two-method A/B run needs two in-house output sets.

D-class mapping is a verbatim copy of the hub's ``get_category`` thresholds
(kept in lockstep by a test), matching the pipeline twin in
``background-jobs/upload_to_geonode/admin_values.py``.
"""
import argparse
import csv
import json
import sys
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np

LABELS = {"esi": "ESI", "evi2": "EVI2", "spi": "SPI", "sm": "SM"}
PARAMS = ("esi", "evi2", "spi", "sm")
NDMC_SCALE = 100.0           # NDMC files are 0–100, nodata < 0 (CDP-S OQ-5)
EPOCH = date(1900, 1, 1)     # in-house time units: days since 1900-01-01
CELL_PASS_R = 0.8            # CDP-5 §4.2: median cell Pearson r per param

# D-class cut-offs — verbatim from the hub get_category (CDP-5 §6). The value
# is the percentile (0–1); a negative value is No Data. Codes are 0..5.
D_CUTOFFS = [(0.02, 5), (0.05, 4), (0.10, 3), (0.20, 2), (0.30, 1)]


def dclass_arr(values):
    """0–1 percentiles -> D-class codes 0..5 (same cut-offs as the hub)."""
    v = np.round(np.asarray(values, dtype="float64"), 3)
    out = np.zeros(v.shape, dtype="int64")  # > 0.30 -> Normal (0)
    for cut, code in reversed(D_CUTOFFS):   # assign widest band first
        out[v <= cut] = code
    return out


@dataclass
class Metrics:
    n: int
    r: float
    bias_pp: float          # mean(in-house − NDMC) × 100, percentile points
    rmse_pp: float          # RMSE × 100, percentile points
    same_class_pct: float
    within_one_pct: float


def compare(inhouse, ndmc):
    """Metrics on cells valid on BOTH sides. Arrays are 0–1, nodata = NaN."""
    inhouse = np.asarray(inhouse, dtype="float64")
    ndmc = np.asarray(ndmc, dtype="float64")
    valid = np.isfinite(inhouse) & np.isfinite(ndmc)
    a, b = inhouse[valid], ndmc[valid]
    n = int(a.size)
    nan = float("nan")
    if n < 2:
        return Metrics(n, nan, nan, nan, nan, nan)
    r = nan if np.std(a) == 0 or np.std(b) == 0 else \
        float(np.corrcoef(a, b)[0, 1])
    bias_pp = float(np.mean(a - b) * 100.0)
    rmse_pp = float(np.sqrt(np.mean((a - b) ** 2)) * 100.0)
    ca, cb = dclass_arr(a), dclass_arr(b)
    same = float(np.mean(ca == cb) * 100.0)
    within = float(np.mean(np.abs(ca - cb) <= 1) * 100.0)
    return Metrics(n, r, bias_pp, rmse_pp, same, within)


# ---------------------------------------------------------------------------
# Readers
# ---------------------------------------------------------------------------

def read_inhouse(nc_path, param, year, month):
    """(arr 0–1 with NaN nodata, lats, lons) for one month, or None."""
    import netCDF4

    want = (date(year, month, 1) - EPOCH).days
    with netCDF4.Dataset(str(nc_path)) as ds:
        lats = np.asarray(ds.variables["latitude"][:], dtype="float64")
        lons = np.asarray(ds.variables["longitude"][:], dtype="float64")
        times = np.asarray(ds.variables["time"][:], dtype="float64")
        idx = np.where(np.round(times).astype("int64") == want)[0]
        if idx.size == 0:
            return None
        var = ds.variables[f"{param}_pct_rank"]
        missing = getattr(var, "missing_value", -9999)
        arr = np.asarray(var[int(idx[0])], dtype="float64")
    arr = np.where((arr == missing) | (arr < 0), np.nan, arr)
    return arr, lats, lons


def _find_ndmc_file(ref_dir, manifest, param, year, month):
    for f in manifest.get("files", []):
        if f["param"] == param and f["year"] == year and f["month"] == month:
            return Path(ref_dir) / f["filename"]
    return None


def read_ndmc_on_grid(ref_dir, manifest, param, year, month, lats, lons):
    """Read the pinned NDMC file and sample it onto the in-house grid.

    Nearest-cell sampling at each in-house centre makes the compare robust to
    a sub-pixel offset; CDP-2 aligns the grids, so this is a safety net, not a
    resample. Returns a 0–1 array (NaN nodata) shaped like (lats, lons), or
    None when the month is not in the pinned reference.
    """
    import rasterio

    path = _find_ndmc_file(ref_dir, manifest, param, year, month)
    if path is None or not path.exists():
        return None
    with rasterio.open(path) as src:
        band = src.read(1).astype("float64")
        inv = ~src.transform
    lon_grid, lat_grid = np.meshgrid(lons, lats)
    cols, rows = inv * (lon_grid.ravel(), lat_grid.ravel())
    cols = np.floor(cols).astype("int64")
    rows = np.floor(rows).astype("int64")
    inside = (rows >= 0) & (rows < band.shape[0]) & \
             (cols >= 0) & (cols < band.shape[1])
    out = np.full(lon_grid.size, np.nan)
    sampled = band[rows[inside], cols[inside]]
    out[inside] = sampled
    out = out.reshape(lat_grid.shape)
    out = np.where(out < 0, np.nan, out / NDMC_SCALE)
    return out


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------

def month_range(start, end):
    y, m = start
    out = []
    while (y, m) <= end:
        out.append((y, m))
        m += 1
        if m > 12:
            y, m = y + 1, 1
    return out


def _inhouse_path(inhouse_dir, param, region):
    name = f"STEP_0100_{LABELS[param]}_pct_rank_{region}.nc"
    return Path(inhouse_dir) / name


def run(region, start, end, ref_dir, inhouse_dir, out_dir):
    ref_dir = Path(ref_dir)
    manifest = json.loads((ref_dir / "manifest.json").read_text())
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    rows = []
    per_param_r = {p: [] for p in PARAMS}
    for param in PARAMS:
        nc = _inhouse_path(inhouse_dir, param, region)
        if not nc.exists():
            print(f"[{param}] no in-house output ({nc.name}) — skipping")
            continue
        for year, month in month_range(start, end):
            ih = read_inhouse(nc, param, year, month)
            if ih is None:
                continue
            arr, lats, lons = ih
            nd = read_ndmc_on_grid(
                ref_dir, manifest, param, year, month, lats, lons
            )
            if nd is None:
                continue
            m = compare(arr, nd)
            rows.append((param, year, month, m))
            if np.isfinite(m.r):
                per_param_r[param].append(m.r)

    return _write_outputs(region, manifest, rows, per_param_r, out_dir)


def _write_outputs(region, manifest, rows, per_param_r, out_dir):
    # metrics.csv
    with (out_dir / "metrics.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["param", "year", "month", "n", "r", "bias_pp",
                    "rmse_pp", "same_class_pct", "within_one_pct"])
        for param, year, month, m in rows:
            w.writerow([param, year, month, m.n, f"{m.r:.4f}",
                        f"{m.bias_pp:.3f}", f"{m.rmse_pp:.3f}",
                        f"{m.same_class_pct:.2f}", f"{m.within_one_pct:.2f}"])

    verdict = {}
    for p in PARAMS:
        rs = per_param_r[p]
        median_r = float(np.median(rs)) if rs else None
        verdict[p] = {
            "months": len(rs),
            "median_r": median_r,
            "pass": bool(median_r is not None and median_r >= CELL_PASS_R),
        }
    tested = [p for p in PARAMS if verdict[p]["months"]]
    overall = bool(tested) and all(verdict[p]["pass"] for p in tested)

    summary = {
        "region": region,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "reference_generated_at": manifest.get("generated_at"),
        "cell_pass_r": CELL_PASS_R,
        "per_param": verdict,
        "pass": overall,
        "level": "cell",
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2))
    _write_report(region, verdict, rows, overall, out_dir)
    return summary


def _write_report(region, verdict, rows, overall, out_dir):
    lines = [
        f"# In-house vs NDMC — {region} (cell level)",
        "",
        f"**Verdict: {'PASS' if overall else 'FAIL'}** "
        f"(per-param median cell Pearson r ≥ {CELL_PASS_R})",
        "",
        "| Param | Months | Median r | Pass |",
        "|---|---|---|---|",
    ]
    for p in PARAMS:
        v = verdict[p]
        mr = "—" if v["median_r"] is None else f"{v['median_r']:.3f}"
        lines.append(
            f"| {LABELS[p]} | {v['months']} | {mr} | "
            f"{'✅' if v['pass'] else ('—' if not v['months'] else '❌')} |"
        )
    lines += ["", "Per-month metrics are in `metrics.csv`.", ""]
    (out_dir / "report.md").write_text("\n".join(lines))


def _parse_month(s, latest):
    if s == "latest":
        return latest
    try:
        d = datetime.strptime(s, "%Y-%m")
    except ValueError:
        raise SystemExit(f"Bad month '{s}', expected YYYY-MM or 'latest'.")
    return (d.year, d.month)


def main(argv=None):
    today = date.today()
    p = argparse.ArgumentParser(description="Compare in-house vs NDMC (cell).")
    p.add_argument("--region", default="Eswatini")
    p.add_argument("--from", dest="start", default="2012-01")
    p.add_argument("--to", dest="end", default="latest")
    p.add_argument("--reference", default="input_data/ndmc_reference/")
    p.add_argument("--inhouse", default="output_data/")
    p.add_argument("--out", default="output_data/validation/")
    args = p.parse_args(argv)

    latest = (today.year, today.month)
    start = _parse_month(args.start, latest)
    end = _parse_month(args.end, latest)
    out_dir = Path(args.out) / f"{args.region}_{today.isoformat()}"

    summary = run(args.region, start, end, args.reference, args.inhouse,
                  out_dir)
    print(f"\nVerdict: {'PASS' if summary['pass'] else 'FAIL'}  "
          f"(report: {out_dir / 'report.md'})")
    return 0 if summary["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
