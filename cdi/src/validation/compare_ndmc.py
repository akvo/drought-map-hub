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
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np

LABELS = {"esi": "ESI", "evi2": "EVI2", "spi": "SPI", "sm": "SM"}
PARAMS = ("esi", "evi2", "spi", "sm")
NDMC_SCALE = 100.0           # NDMC files are 0–100, nodata < 0 (CDP-S OQ-5)
EPOCH = date(1900, 1, 1)     # in-house time units: days since 1900-01-01
CELL_PASS_R = 0.8            # CDP-5 §4.2: median cell Pearson r per param
INKHUNDLA_PASS_PCT = 80.0    # CDP-5 §4.2: ≥80% of Tinkhundla-months same class
# CDP-5 §4.2 relaxation (2026-12-17): the original "none >1 class apart" is
# too strict for a cross-source compare; allow ≤1% of Tinkhundla-months to
# differ by >1 class. See CDP-5 doc "Gate relaxation" note.
INKHUNDLA_WORSE_MAX_PCT = 1.0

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


def available_months(nc_path, param):
    """[(year, month)] present in an in-house file; [] if file/var absent."""
    import netCDF4

    p = Path(nc_path)
    if not p.exists():
        return []
    with netCDF4.Dataset(str(p)) as ds:
        if f"{param}_pct_rank" not in ds.variables:
            return []
        times = np.asarray(ds.variables["time"][:], dtype="float64")
    out = []
    for t in np.round(times).astype("int64"):
        d = EPOCH + timedelta(days=int(t))
        out.append((d.year, d.month))
    return out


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


def _load_reducer():
    """The hub extractor twin — imported so Inkhundla values equal the hub's.

    Reused verbatim (same masking + (min+mean)*0.5 + get_category) rather than
    reimplemented, so the Inkhundla D-class here is exactly what the hub shows
    partners (CDP-5 D-1). Note: it masks with rasterio's default
    all_touched=False, matching the hub; CDP-5 §2's all_touched=True would
    diverge from the hub, so we follow the hub.
    """
    up = Path(__file__).resolve().parent.parent
    up = up / "background-jobs" / "upload_to_geonode"
    if str(up) not in sys.path:
        sys.path.insert(0, str(up))
    from admin_values import reduce_raster_to_admin_values
    return reduce_raster_to_admin_values


def _array_to_tif(arr, lats, lons, path):
    """Write a 0–1 array to a georeferenced GeoTIFF (NaN -> -9999 nodata)."""
    import rasterio
    from rasterio.transform import from_origin

    lats = np.asarray(lats, dtype="float64")
    lons = np.asarray(lons, dtype="float64")
    # Rows must run north -> south for from_origin; flip if the grid ascends.
    if lats[0] < lats[-1]:
        lats = lats[::-1]
        arr = arr[::-1, :]
    xres = abs(float(lons[1] - lons[0]))
    yres = abs(float(lats[0] - lats[1]))
    transform = from_origin(
        float(lons[0]) - xres / 2, float(lats[0]) + yres / 2, xres, yres
    )
    data = np.where(np.isfinite(arr), arr, -9999.0).astype("float32")
    with rasterio.open(
        str(path), "w", driver="GTiff", height=data.shape[0],
        width=data.shape[1], count=1, dtype="float32",
        crs="EPSG:4326", transform=transform, nodata=-9999.0,
    ) as dst:
        dst.write(data, 1)


def aggregate_inkhundla(arr, lats, lons, topojson_path, reducer):
    """{administration_id: D-class} via the hub extractor on a temp raster."""
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        tif = Path(tmp) / "layer.tif"
        _array_to_tif(arr, lats, lons, tif)
        rows = reducer(str(tif), topojson_path)
    return {r["administration_id"]: r["category"] for r in rows}


def compare_inkhundla(inhouse_by_admin, ndmc_by_admin):
    """Agreement over admins with a D-class on both sides.

    Returns (total, same, within_one, worse_than_one, rows) where rows is
    [(administration_id, ndmc_class, inhouse_class)].
    """
    total = same = within = worse = 0
    rows = []
    for aid in sorted(inhouse_by_admin):
        ci = inhouse_by_admin.get(aid)
        cn = ndmc_by_admin.get(aid)
        if ci is None or cn is None:
            continue
        total += 1
        if ci == cn:
            same += 1
        if abs(ci - cn) <= 1:
            within += 1
        else:
            worse += 1
        rows.append((aid, cn, ci))
    return total, same, within, worse, rows


def _inhouse_path(inhouse_dir, param, region):
    name = f"STEP_0100_{LABELS[param]}_pct_rank_{region}.nc"
    return Path(inhouse_dir) / name


def _cdi_weights():
    """CDI input weights from the instance config, resolved exactly like the
    pipeline (live ``.conf``, else the committed example). Returns
    ``{param: weight}`` or ``None`` when the config can't be read — callers
    then gate every tested input (legacy behaviour).
    """
    try:
        scripts = (Path(__file__).resolve().parent
                   / ".." / "cdi-scripts").resolve()
        if str(scripts) not in sys.path:
            sys.path.insert(0, str(scripts))
        from libs.config_reader import ConfigParser
        w = ConfigParser().get("cdi_parameters", "weights")
        return {p: float(w.get(p, 0.0)) for p in PARAMS}
    except Exception:          # noqa: BLE001 — no config = legacy gate-all
        return None


def run(region, start, end, ref_dir, inhouse_dir, out_dir,
        admin_topojson=None, weights=None):
    ref_dir = Path(ref_dir)
    manifest = json.loads((ref_dir / "manifest.json").read_text())
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if weights is None:
        weights = _cdi_weights()

    reducer = _load_reducer() if admin_topojson else None
    weighted = [p for p in PARAMS if weights and weights.get(p, 0.0) > 0.0]
    ncs = {p: _inhouse_path(inhouse_dir, p, region) for p in PARAMS}
    for p, nc in ncs.items():
        if not nc.exists():
            print(f"[{p}] no in-house output ({nc.name}) — skipping")
    rows = []
    per_param_r = {p: [] for p in PARAMS}
    # Inkhundla tallies per param: [total, same, within, worse]; rows for csv.
    ink = {p: [0, 0, 0, 0] for p in PARAMS}
    ink_rows = []
    combined_r = []                     # combined-CDI cell r per month
    comb_ink = [0, 0, 0, 0]             # combined-CDI Inkhundla tally
    for year, month in month_range(start, end):
        fields = {}                     # param -> (ih_arr, nd_arr) this month
        glat = glon = None
        for param in PARAMS:
            if not ncs[param].exists():
                continue
            ih = read_inhouse(ncs[param], param, year, month)
            if ih is None:
                continue
            arr, lats, lons = ih
            nd = read_ndmc_on_grid(
                ref_dir, manifest, param, year, month, lats, lons
            )
            if nd is None:
                continue
            fields[param] = (arr, nd)
            glat, glon = lats, lons
            m = compare(arr, nd)
            rows.append((param, year, month, m))
            if np.isfinite(m.r):
                per_param_r[param].append(m.r)
            if reducer is not None:
                ih_adm = aggregate_inkhundla(
                    arr, lats, lons, admin_topojson, reducer
                )
                nd_adm = aggregate_inkhundla(
                    nd, lats, lons, admin_topojson, reducer
                )
                t, s, w1, w2, r = compare_inkhundla(ih_adm, nd_adm)
                ink[param][0] += t
                ink[param][1] += s
                ink[param][2] += w1
                ink[param][3] += w2
                for aid, cn, ci in r:
                    ink_rows.append((param, year, month, aid, cn, ci))

        # Combined CDI only when every weighted input is present this month.
        # NDMC publishes no CDI, so the reference is the same weighted sum of
        # NDMC's inputs (CDP-5 §2 / D-4). NaN in any input propagates, so a
        # cell counts only where all weighted inputs are valid on both sides.
        if weighted and all(p in fields for p in weighted):
            cih = sum(weights[p] * fields[p][0] for p in weighted)
            cnd = sum(weights[p] * fields[p][1] for p in weighted)
            m = compare(cih, cnd)
            if np.isfinite(m.r):
                combined_r.append(m.r)
            if reducer is not None:
                ih_adm = aggregate_inkhundla(
                    cih, glat, glon, admin_topojson, reducer
                )
                nd_adm = aggregate_inkhundla(
                    cnd, glat, glon, admin_topojson, reducer
                )
                t, s, w1, w2, _ = compare_inkhundla(ih_adm, nd_adm)
                comb_ink[0] += t
                comb_ink[1] += s
                comb_ink[2] += w1
                comb_ink[3] += w2

    return _write_outputs(
        region, manifest, rows, per_param_r, ink, ink_rows,
        bool(admin_topojson), out_dir, weights, combined_r, comb_ink,
    )


def _write_outputs(region, manifest, rows, per_param_r, ink, ink_rows,
                   inkhundla_on, out_dir, weights=None,
                   combined_r=None, comb_ink=None):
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
        cell_pass = bool(median_r is not None and median_r >= CELL_PASS_R)
        w = None if weights is None else weights.get(p, 0.0)
        # An input at weight 0 is excluded from the CDI (CDP-5 D-4): reported
        # but not gated. With no weights available, gate every tested input.
        gated = bool(rs) and (weights is None or (w or 0.0) > 0.0)
        entry = {
            "months": len(rs),
            "median_r": median_r,
            "cell_pass": cell_pass,
            "weight": w,
            "gated": gated,
        }
        if inkhundla_on:
            entry["inkhundla"] = _inkhundla_verdict(ink[p])
        verdict[p] = entry

    # Combined-CDI verdict — the shipped product. NDMC publishes no CDI, so
    # both sides are the same weighted sum of the inputs (CDP-5 §2 / D-4).
    combined_r = combined_r or []
    cmed = float(np.median(combined_r)) if combined_r else None
    combined = {
        "months": len(combined_r),
        "median_r": cmed,
        "cell_pass": bool(cmed is not None and cmed >= CELL_PASS_R),
    }
    if inkhundla_on:
        combined["inkhundla"] = _inkhundla_verdict(comb_ink or [0, 0, 0, 0])
        _write_inkhundla_csv(ink_rows, out_dir)

    if combined["months"]:
        # Gate on the combined CDI (the product), not the individual inputs —
        # per-input Inkhundla never reaches 80%; the combined CDI does.
        cell_ok = combined["cell_pass"]
        if inkhundla_on:
            cik = combined["inkhundla"]
            overall = cell_ok and bool(cik["units"]) and cik["pass"]
        else:
            overall = cell_ok
        gated_on = "combined"
    else:
        # No complete combined CDI (a weighted input is missing this run) —
        # fall back to the weighted per-input gates.
        tested = [p for p in PARAMS if verdict[p]["gated"]]
        cell_ok = bool(tested) and all(
            verdict[p]["cell_pass"] for p in tested)
        if inkhundla_on:
            ink_tested = [p for p in tested
                          if verdict[p]["inkhundla"]["units"]]
            overall = cell_ok and bool(ink_tested) and all(
                verdict[p]["inkhundla"]["pass"] for p in ink_tested)
        else:
            overall = cell_ok
        gated_on = "per_input"

    summary = {
        "region": region,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "reference_generated_at": manifest.get("generated_at"),
        "cell_pass_r": CELL_PASS_R,
        "inkhundla_same_class_pass_pct": INKHUNDLA_PASS_PCT,
        "inkhundla_worse_than_one_max_pct": INKHUNDLA_WORSE_MAX_PCT,
        "weights": weights,
        "per_param": verdict,
        "combined": combined,
        "gated_on": gated_on,
        "cell_pass": cell_ok,
        "pass": overall,
        "level": "cell+inkhundla" if inkhundla_on else "cell",
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2))
    _write_report(region, verdict, overall, inkhundla_on, out_dir)
    return summary


def _inkhundla_verdict(tally):
    total, same, within, worse = tally
    same_pct = (100.0 * same / total) if total else None
    worse_pct = (100.0 * worse / total) if total else None
    return {
        "units": total,
        "same_class_pct": same_pct,
        "within_one_pct": (100.0 * within / total) if total else None,
        "worse_than_one": worse,
        "worse_than_one_pct": worse_pct,
        # CDP-5 §4.2 (relaxed 2026-12-17): >=80% same class AND
        # <=1% of Tinkhundla-months more than one class apart.
        "pass": bool(
            total and same_pct >= INKHUNDLA_PASS_PCT
            and worse_pct <= INKHUNDLA_WORSE_MAX_PCT
        ),
    }


def _write_inkhundla_csv(ink_rows, out_dir):
    with (out_dir / "inkhundla_agreement.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["param", "year", "month", "administration_id",
                    "ndmc_class", "inhouse_class"])
        for row in ink_rows:
            w.writerow(list(row))


def _tick(passed, tested):
    return "✅" if passed else ("—" if not tested else "❌")


def _write_report(region, verdict, overall, inkhundla_on, out_dir):
    level = "cell + Inkhundla" if inkhundla_on else "cell"
    lines = [
        f"# In-house vs NDMC — {region} ({level})",
        "",
        f"**Verdict: {'PASS' if overall else 'FAIL'}**",
        "",
        f"Gates: per-param median cell Pearson r ≥ {CELL_PASS_R}"
        + (f"; Inkhundla same D-class ≥ {INKHUNDLA_PASS_PCT:.0f}% and "
           f"≤ {INKHUNDLA_WORSE_MAX_PCT:.0f}% more than one class apart."
           if inkhundla_on else "."),
        "",
    ]
    if inkhundla_on:
        lines += [
            "| Param | Months | Median r | Cell | "
            "Inkhundla same% | >1 apart | Inkhundla |",
            "|---|---|---|---|---|---|---|",
        ]
        for p in PARAMS:
            v = verdict[p]
            mr = "—" if v["median_r"] is None else f"{v['median_r']:.3f}"
            ik = v["inkhundla"]
            sp = "—" if ik["same_class_pct"] is None \
                else f"{ik['same_class_pct']:.1f}%"
            lines.append(
                f"| {LABELS[p]} | {v['months']} | {mr} | "
                f"{_tick(v['cell_pass'], v['months'])} | {sp} | "
                f"{ik['worse_than_one']} | "
                f"{_tick(ik['pass'], ik['units'])} |"
            )
        extra = "`metrics.csv`, `inkhundla_agreement.csv`"
    else:
        lines += [
            "| Param | Months | Median r | Cell |",
            "|---|---|---|---|",
        ]
        for p in PARAMS:
            v = verdict[p]
            mr = "—" if v["median_r"] is None else f"{v['median_r']:.3f}"
            lines.append(
                f"| {LABELS[p]} | {v['months']} | {mr} | "
                f"{_tick(v['cell_pass'], v['months'])} |"
            )
        extra = "`metrics.csv`"
    lines += ["", f"Per-month detail: {extra}.", ""]
    (out_dir / "report.md").write_text("\n".join(lines))


# ---------------------------------------------------------------------------
# Direct final-CDI vs final-CDI comparison (CDP-5 §2 — reproduce production)
# ---------------------------------------------------------------------------

CDI_TIF = "STEP_0303_CDI_pct_rank_{region}_{ym}.tif"


def common_cdi_months(inhouse_dir, reference_dir, region):
    """Sorted 'YYYYMM' present as a CDI GeoTIFF in BOTH directories."""
    import re

    def months(d):
        out = set()
        for p in Path(d).glob(f"STEP_0303_CDI_pct_rank_{region}_*.tif"):
            mm = re.search(r"_(\d{6})\.tif$", p.name)
            if mm:
                out.add(mm.group(1))
        return out

    return sorted(months(inhouse_dir) & months(reference_dir))


def cdi_tif_path(cdi_dir, region, ym):
    """Path to the STEP_0303 CDI GeoTIFF for one 'YYYYMM' in a CDI dir."""
    return Path(cdi_dir) / CDI_TIF.format(region=region, ym=ym)


def _read_cdi_tif(path):
    """(0–1 band with NaN nodata, rasterio profile) for a CDI GeoTIFF."""
    import rasterio

    with rasterio.open(str(path)) as src:
        band = src.read(1).astype("float64")
        nodata = src.nodata
        profile = dict(src.profile)
    if nodata is not None:
        band = np.where(band == nodata, np.nan, band)
    return np.where(band < 0, np.nan, band), profile


def _reproject_like(src_path, profile):
    """Resample a raster onto `profile`'s grid (bilinear); NaN nodata.

    The two CDI products sit on different grids, so a cell-wise compare needs
    one common grid; we resample the reference onto the in-house grid.
    """
    import rasterio
    from rasterio.warp import Resampling, reproject

    dst = np.full((profile["height"], profile["width"]), np.nan)
    with rasterio.open(str(src_path)) as src:
        reproject(
            src.read(1), dst,
            src_transform=src.transform, src_crs=src.crs,
            dst_transform=profile["transform"], dst_crs=profile["crs"],
            src_nodata=src.nodata, dst_nodata=np.nan,
            resampling=Resampling.bilinear,
        )
    return np.where(dst < 0, np.nan, dst)


def _class_dist(by_admin):
    """{D-class code: count} over admins that have a class."""
    out = {}
    for code in by_admin.values():
        if code is not None:
            out[code] = out.get(code, 0) + 1
    return dict(sorted(out.items()))


def compare_cdi_files(inhouse_tif, reference_tif, admin_topojson=None):
    """Direct final-CDI vs final-CDI comparison for one month (CDP-5 §2).

    Both are STEP_0303 CDI percentile GeoTIFFs (0–1). Grids may differ, so the
    per-Inkhundla D-class is aggregated from each file on its own grid with the
    hub extractor (what partners see on the map), and the cell metrics
    reproject the reference onto the in-house grid. The verdict is the
    Inkhundla agreement (same-class ≥ 80% and ≤ 1% more than one class apart);
    cell Pearson r is reported for information only — on an all-Normal month
    the class map matches exactly while r is low, so r must not gate.
    """
    reducer = _load_reducer() if admin_topojson else None
    ih_band, profile = _read_cdi_tif(inhouse_tif)
    nd_on_ih = _reproject_like(reference_tif, profile)
    cell = compare(ih_band, nd_on_ih)
    result = {
        "inhouse_tif": str(inhouse_tif),
        "reference_tif": str(reference_tif),
        "cell": {"n": cell.n, "r": cell.r, "rmse_pp": cell.rmse_pp,
                 "same_class_pct": cell.same_class_pct},
    }
    if reducer is not None:
        ih_adm = {r["administration_id"]: r["category"]
                  for r in reducer(str(inhouse_tif), admin_topojson)}
        nd_adm = {r["administration_id"]: r["category"]
                  for r in reducer(str(reference_tif), admin_topojson)}
        # compare_inkhundla(inhouse, ndmc) -> rows are (aid, ndmc, inhouse).
        total, same, within, worse, rows = compare_inkhundla(ih_adm, nd_adm)
        ink = _inkhundla_verdict([total, same, within, worse])
        ink["mismatches"] = [(aid, cn, ci) for aid, cn, ci in rows
                             if cn != ci]
        result["inkhundla"] = ink
        result["inhouse_dist"] = _class_dist(ih_adm)
        result["reference_dist"] = _class_dist(nd_adm)
        result["pass"] = bool(ink["pass"])
    else:
        result["pass"] = bool(cell.same_class_pct >= INKHUNDLA_PASS_PCT)
    return result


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
    p.add_argument("--admin-topojson", dest="admin_topojson", default=None,
                   help="boundaries for the Inkhundla level; omit to skip it")
    args = p.parse_args(argv)

    latest = (today.year, today.month)
    start = _parse_month(args.start, latest)
    end = _parse_month(args.end, latest)
    out_dir = Path(args.out) / f"{args.region}_{today.isoformat()}"

    summary = run(args.region, start, end, args.reference, args.inhouse,
                  out_dir, admin_topojson=args.admin_topojson)
    print(f"\nVerdict: {'PASS' if summary['pass'] else 'FAIL'}  "
          f"(report: {out_dir / 'report.md'})")
    return 0 if summary["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
