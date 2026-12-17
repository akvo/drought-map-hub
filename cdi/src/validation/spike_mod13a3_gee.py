#!/usr/bin/env python3
"""SPIKE (not production) — is MODIS MOD13A3 a better EVI2 source than VIIRS?

CDP-5 found the in-house EVI2 (VNP13A3 VIIRS) field correlates only ~0.57
with NDMC's ``evi2_1mn`` regardless of the ranking transform, so EVI2 is
dropped from the CDI (decision D-4). NDMC uses "NDVI and EVI2 with modeled
backups"; MODIS MOD13A3 (2000–2026, monthly 1 km) is the likely backbone and
the obvious candidate to test.

This spike answers ONE question: does a MOD13A3-derived EVI2 field correlate
better with NDMC's ``evi2_1mn`` than the ~0.57 VIIRS ceiling? If yes, MODIS is
worth a full percentile build (feed it through STEP_0110 + compare_ndmc). If
it is still ~0.6, NDMC's product is modeled beyond raw MODIS and no source
swap will close the gate.

It reuses the tested ``compare_ndmc`` readers and the pinned NDMC reference —
nothing here reimplements the comparison.

    # 1) export monthly MOD13A3 EVI2 to GeoTIFFs (needs an EE-enabled account)
    python spike_mod13a3_gee.py export --from 2012-01 --to 2025-12 \
        --out ../../working_data/spike_mod13a3

    # 2) correlate against the pinned NDMC reference (no EE needed)
    python spike_mod13a3_gee.py compare \
        --mod ../../working_data/spike_mod13a3 \
        --ref ../../input_data/ndmc_reference

Prereqs for `export`: ``pip install earthengine-api`` and a one-time
``earthengine authenticate`` with a Google account that has Earth Engine
access. Terra retires 2026-12-01, so MOD13A3 is a baseline/validation source,
not a durable production feed — see CDP-5 D-4.

ponytail: raw-field screen first. Percentile ranking is monotone per pixel, so
a raw MOD13A3 EVI2 that already beats 0.57 is the cheap green light for the
full build; if raw does not beat it, the full build will not either.
"""
import argparse
import json
import os
import sys
from datetime import date
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
# cdi-scripts for the exact instance grid (config_reader axis = CDP-2 grid).
sys.path.insert(0, str((HERE / ".." / "cdi-scripts").resolve()))
# compare_ndmc + config_reader are imported lazily inside compare()/
# _config_grid, so `export` runs standalone in Colab from this file (--bbox).

VIIRS_CEILING = 0.57         # the number this spike has to beat (CDP-5)
MOD13A3 = "MODIS/061/MOD13A3"


def _parse_month(s):
    y, m = s.split("-")
    return int(y), int(m)


def _month_range(start, end):
    y, m = start
    out = []
    while (y, m) <= end:
        out.append((y, m))
        m += 1
        if m > 12:
            y, m = y + 1, 1
    return out


def _config_grid(region):
    """(lats desc, lons asc, bbox) for the instance, from config_reader."""
    from libs.config_reader import ConfigParser

    cfg = ConfigParser()
    lats = np.asarray(cfg.get("latitudes"), dtype="float64")
    lons = np.asarray(cfg.get("longitudes"), dtype="float64")
    b = cfg.get("bounds")
    bbox = [b["w_lon"], b["s_lat"], b["e_lon"], b["n_lat"]]
    return lats, lons, bbox


# --------------------------------------------------------------------------
# export (needs Earth Engine)
# --------------------------------------------------------------------------

def export(region, start, end, out_dir, project=None, bbox=None):
    import ee            # lazy: compare does not need EE
    import urllib.request

    # Modern EE needs a Cloud project. Try an already-authenticated init;
    # fall back to the one-time interactive flow (e.g. first run in Colab).
    try:
        ee.Initialize(project=project) if project else ee.Initialize()
    except Exception:                      # noqa: BLE001 — auth/creds missing
        ee.Authenticate()
        ee.Initialize(project=project) if project else ee.Initialize()
    # --bbox lets Colab skip config_reader (this file is then self-contained).
    if bbox is None:
        _, _, bbox = _config_grid(region)
    geom = ee.Geometry.Rectangle(bbox)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    s = date(start[0], start[1], 1).isoformat()
    e_y, e_m = (end[0] + 1, 1) if end[1] == 12 else (end[0], end[1] + 1)
    e = date(e_y, e_m, 1).isoformat()

    def to_evi2(img):
        red = img.select("sur_refl_b01").multiply(0.0001)
        nir = img.select("sur_refl_b02").multiply(0.0001)
        evi2 = nir.subtract(red).multiply(2.5).divide(
            nir.add(red.multiply(2.4)).add(1.0))
        return evi2.rename("evi2").copyProperties(
            img, ["system:time_start"])

    col = (ee.ImageCollection(MOD13A3)
           .filterDate(s, e).filterBounds(geom).map(to_evi2))

    # Pull the list of (date -> image id) client-side, then download each
    # month as a small GeoTIFF (Eswatini bbox is ~40x40 cells at 0.05°).
    info = col.aggregate_array("system:time_start").getInfo()
    stamps = sorted(set(info))
    print(f"[export] {len(stamps)} MOD13A3 month(s) in range")
    for ms in stamps:
        d = date(1970, 1, 1).fromordinal(
            date(1970, 1, 1).toordinal() + ms // 86400000)
        y, m = d.year, d.month
        if (y, m) not in _month_range(start, end):
            continue
        img = col.filter(ee.Filter.eq("system:time_start", ms)).first()
        # No .clip(): it transforms MODIS' global sinusoidal footprint edge to
        # EPSG:4326 and fails at the world edge. `region` below crops instead.
        url = img.getDownloadURL({
            "region": geom, "scale": 5000, "crs": "EPSG:4326",
            "format": "GEO_TIFF",
        })
        dst = out_dir / f"evi2_mod13a3_{y}{m:02d}.tif"
        urllib.request.urlretrieve(url, dst)
        print(f"  {dst.name}")
    print(f"[export] done -> {out_dir}")


# --------------------------------------------------------------------------
# compare (no Earth Engine; reuses compare_ndmc + pinned NDMC)
# --------------------------------------------------------------------------

def _sample_tif(tif, lats, lons):
    """Nearest-cell sample a 0–1 EVI2 GeoTIFF onto (lats, lons). NaN nodata.

    Mirrors compare_ndmc.read_ndmc_on_grid, minus the /100 (MOD13A3 EVI2 is
    already dimensionless, not a 0–100 percentile).
    """
    import rasterio

    with rasterio.open(str(tif)) as src:
        band = src.read(1).astype("float64")
        inv = ~src.transform
        nod = src.nodata
    lon_g, lat_g = np.meshgrid(lons, lats)
    cols, rows = inv * (lon_g.ravel(), lat_g.ravel())
    cols = np.floor(cols).astype("int64")
    rows = np.floor(rows).astype("int64")
    inside = ((rows >= 0) & (rows < band.shape[0])
              & (cols >= 0) & (cols < band.shape[1]))
    out = np.full(lon_g.size, np.nan)
    out[inside] = band[rows[inside], cols[inside]]
    out = out.reshape(lat_g.shape)
    if nod is not None:
        out = np.where(out == nod, np.nan, out)
    # EVI2 outside [-1, 1] is fill/garbage.
    return np.where((out < -1.0) | (out > 1.0), np.nan, out)


def _spatial_r(a, b):
    m = np.isfinite(a) & np.isfinite(b)
    if m.sum() < 10 or a[m].std() < 1e-9 or b[m].std() < 1e-9:
        return np.nan
    return float(np.corrcoef(a[m], b[m])[0, 1])


def compare(region, mod_dir, ref_dir):
    import compare_ndmc as cmp     # lazy: export (Colab) does not need this
    lats, lons, _ = _config_grid(region)
    manifest = json.loads((Path(ref_dir) / "manifest.json").read_text())
    rs = []
    for y, m in sorted({(f["year"], f["month"]) for f in manifest["files"]
                        if f["param"] == "evi2"}):
        tif = Path(mod_dir) / f"evi2_mod13a3_{y}{m:02d}.tif"
        if not tif.exists():
            continue
        mod = _sample_tif(tif, lats, lons)
        nd = cmp.read_ndmc_on_grid(ref_dir, manifest, "evi2", y, m,
                                   lats, lons)
        if nd is None:
            continue
        r = _spatial_r(mod, nd)
        if np.isfinite(r):
            rs.append(r)
    if not rs:
        print("[compare] no overlapping months — export first?")
        return 1
    med = float(np.median(rs))
    print(f"[compare] MOD13A3 EVI2 vs NDMC evi2_1mn: "
          f"median spatial r = {med:.3f} over {len(rs)} month(s)")
    print(f"[compare] VIIRS ceiling to beat = {VIIRS_CEILING:.2f}")
    if med >= 0.75:
        verdict = "PROMISING — run the full percentile build"
    elif med < 0.65:
        verdict = "NOT ENOUGH — NDMC evi2 is modeled beyond raw MODIS"
    else:
        verdict = "MARGINAL — inspect per-month before deciding"
    print(f"[compare] VERDICT: {verdict}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    ex = sub.add_parser("export", help="export MOD13A3 EVI2 (needs EE)")
    ex.add_argument("--from", dest="start", required=True, help="YYYY-MM")
    ex.add_argument("--to", dest="end", required=True, help="YYYY-MM")
    ex.add_argument("--out", required=True)
    ex.add_argument("--region", default="Eswatini")
    ex.add_argument("--project",
                    default=os.environ.get("EARTHENGINE_PROJECT"),
                    help="EE Cloud project id, e.g. ee-hellofirmawan")
    ex.add_argument("--bbox", nargs=4, type=float,
                    metavar=("W", "S", "E", "N"),
                    help="clip bbox; skips config_reader (Colab-standalone)")
    cp = sub.add_parser("compare", help="correlate vs pinned NDMC (no EE)")
    cp.add_argument("--mod", required=True, help="dir of exported tifs")
    cp.add_argument("--ref", required=True, help="ndmc_reference dir")
    cp.add_argument("--region", default="Eswatini")
    args = ap.parse_args(argv)

    if args.cmd == "export":
        export(args.region, _parse_month(args.start),
               _parse_month(args.end), args.out,
               project=args.project, bbox=args.bbox)
        return 0
    return compare(args.region, args.mod, args.ref)


if __name__ == "__main__":
    sys.exit(main())
