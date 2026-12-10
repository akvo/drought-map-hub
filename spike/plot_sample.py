#!/usr/bin/env python3
"""CDP-S — render a side-by-side drought-condition map (in-house vs NDMC).

A visual companion to spike_compare.py: it reuses that script's own readers
and D-class logic to draw the *maps* behind the numbers, so a non-technical
reader can see the agreement rather than read a correlation.

    python plot_sample.py                      # Feb-2016 drought, SPI+ESI
    python plot_sample.py --month 2016-02 --out sample_eswatini_2016-02.png

It is OFFLINE by design: every grid it needs is already cached under scratch/
by prior spike_compare.py runs (NDMC tifs, CHIRPS v3.0, one ERA5-Land NetCDF).
It never calls CDS or the network. If a cache is missing it says which run to
do first, rather than fetching.

Design: docs/global-dih/1-cdi-data-pipeline/CDP-S_sources-math-spike.md
This is scratch — it does not land in cdi/.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

import spike_compare as sc

# Official U.S. Drought Monitor palette, keyed by the hub's D-class code
# (sc.dclass: -1 No Data, 0 none, 1 D0 … 5 D4). This is the colour language
# the hub itself uses, so the sample reads like a real drought map.
DROUGHT_COLORS = {
    -1: "#d9d9d9",  # No data
    0: "#f7f7f7",   # None (not in drought)
    1: "#ffff00",   # D0  Abnormally dry
    2: "#fcd37f",   # D1  Moderate drought
    3: "#ffaa00",   # D2  Severe drought
    4: "#e60000",   # D3  Extreme drought
    5: "#730000",   # D4  Exceptional drought
}
DROUGHT_LABELS = {
    -1: "No data",
    0: "None",
    1: "D0 Abnormally dry",
    2: "D1 Moderate",
    3: "D2 Severe",
    4: "D3 Extreme",
    5: "D4 Exceptional",
}

# Which ESI / ERA5-Land NetCDF to read (prefer the widest cached year range so
# the rolling baseline is fully covered). Must already exist — never fetched.
ERA5_DIR = sc.SCRATCH / "era5land"


def _find_era5_nc(month: int) -> Path:
    """Pick a cached ERA5-Land NetCDF that contains the target calendar month,
    preferring the widest year span. Raises with guidance if none fits."""
    tag = f"m{month:02d}"
    candidates = sorted(ERA5_DIR.glob("*.nc"))
    # Prefer files whose month tag includes this month and that span the most
    # years (the 'n<count>' superset file produced by the rolling run).

    def score(p: Path) -> int:
        name = p.name
        if f"-{month:02d}" not in name and not name.endswith(f"_{tag}.nc"):
            # month list is encoded like _m01-02-07; accept if it contains it
            if f"{month:02d}" not in name.split("_m")[-1]:
                return -1
        return p.stat().st_size
    best = max(candidates, key=score, default=None)
    if best is None or score(best) < 0:
        raise SystemExit(
            f"No cached ERA5-Land NetCDF covering month {month:02d} under "
            f"{ERA5_DIR}.\nRun first:  .venv/bin/python spike_compare.py "
            f"--params esi --baseline rolling"
        )
    return best


def dclass_rgb(p01: np.ndarray) -> np.ndarray:
    """Map a 0–1 percentile grid (NaN = nodata) to an (H,W,3) RGB image using
    the hub's exact D-class cut-offs and the USDM palette."""
    from matplotlib.colors import to_rgb

    codes = sc.dclass_arr(np.where(np.isfinite(p01), p01, -1.0))
    codes = np.where(np.isfinite(p01), codes, -1)
    rgb = np.zeros(codes.shape + (3,), dtype="float64")
    for code, hexc in DROUGHT_COLORS.items():
        rgb[codes == code] = to_rgb(hexc)
    return rgb


def panel(ax, p01, grid, title):
    left, bottom, right, top = grid.bounds_edges()
    ax.imshow(
        dclass_rgb(p01),
        extent=(left, right, bottom, top),
        origin="upper",
        interpolation="nearest",
    )
    ax.set_title(title, fontsize=12, pad=6)
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_edgecolor("#bbbbbb")


def build(month_str: str, out: Path, baseline: str, chirps: str,
          params: list[str]) -> int:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch

    year, month = sc.parse_month(month_str)

    def log(*_a, **_k):
        pass

    nc_path = _find_era5_nc(month) if "esi" in params else None

    rows = []  # (label, inhouse_p, ndmc_p, metrics)
    panels = [("spi", f"SPI-3  (CHIRPS {chirps})"), ("esi", "ESI  (ERA5-Land)")]
    for param, label in [pl for pl in panels if pl[0] in params]:
        ndmc_p, grid = sc.read_ndmc(param, year, month)
        if param == "spi":
            inh = sc.inhouse_spi(year, month, grid, baseline, chirps, log)
        else:
            inh = sc.inhouse_esi(year, month, nc_path, grid, baseline, log)
        m = sc.compare(inh, ndmc_p)
        rows.append((label, inh, ndmc_p, grid, m))

    fig, axes = plt.subplots(
        len(rows), 2, figsize=(8.6, 4.5 * len(rows)),
        constrained_layout=True,
    )
    if len(rows) == 1:
        axes = axes.reshape(1, 2)

    for i, (label, inh, ndmc_p, grid, m) in enumerate(rows):
        panel(axes[i, 0], inh, grid, "In-house pipeline")
        panel(axes[i, 1], ndmc_p, grid, "NDMC (reference)")
        axes[i, 0].set_ylabel(label, fontsize=12, labelpad=10)
        axes[i, 0].annotate(
            f"same drought class: {m.same_class_pct:.0f}%     "
            f"within one class: {m.within_one_pct:.0f}%     r = {m.r:.3f}",
            xy=(0, 0), xytext=(0, -14), textcoords="offset points",
            xycoords="axes fraction", fontsize=9.5, color="#333333",
        )

    handles = [Patch(facecolor=DROUGHT_COLORS[c], edgecolor="#999999",
                     label=DROUGHT_LABELS[c])
               for c in (0, 1, 2, 3, 4, 5, -1)]
    fig.legend(handles=handles, loc="lower center", ncol=7, frameon=False,
               fontsize=8.2, bbox_to_anchor=(0.5, -0.02))

    nice = f"{year}-{month:02d}"
    fig.suptitle(
        f"Eswatini — drought conditions, {nice}\n"
        f"In-house pipeline vs NDMC published percentiles"
        f"  ·  {baseline} 40-yr baseline  ·  D-class (U.S. Drought Monitor)",
        fontsize=13, y=1.04,
    )

    out = out if out.is_absolute() else sc.HERE / out
    fig.savefig(out, dpi=150, bbox_inches="tight", facecolor="white")
    print(f"Wrote {out}")
    for label, _inh, _ndmc, _grid, m in rows:
        print(f"  {label:28s} {m.line()}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--month", default="2016-02",
                    help="YYYY-MM (default 2016-02)")
    ap.add_argument("--baseline", default="rolling",
                    choices=["fixed", "rolling"])
    ap.add_argument("--chirps", default="v3.0", choices=["v2.0", "v3.0"])
    ap.add_argument("--params", default="spi,esi",
                    help="comma-separated subset of {spi,esi} (default both)")
    ap.add_argument("--out", default="sample_eswatini_2016-02.png",
                    help="output PNG path (relative paths land in spike/)")
    args = ap.parse_args(argv)
    params = [p.strip() for p in args.params.split(",") if p.strip()]
    return build(args.month, Path(args.out), args.baseline, args.chirps, params)


if __name__ == "__main__":
    sys.exit(main())
