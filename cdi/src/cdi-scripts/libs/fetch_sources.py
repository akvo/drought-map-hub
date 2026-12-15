"""CDP-1 raw-data fetch — provider adapters + the pure logic around them.

One module, a plain ``PROVIDERS`` dict, no registry class (CDP-1 §4). Each
provider fetches ONE month as a bbox subset at the source and writes an atomic
NetCDF under ``input_data/raw/{PARAM}/`` (D-1, D-7). Source endpoints come from
the environment with committed defaults (D-6); secrets never touch argv/logs.

The CHIRPS and ERA5-Land adapters are ported from the proven spike
(``spike/spike_compare.py``); FLDAS and VIIRS are implemented from the design
and need live Earthdata credentials to verify end to end.

Heavy libraries (numpy, rasterio, netCDF4, cdsapi, requests) are imported lazily
inside the adapters, so the pure logic and its ``--selftest`` run on stdlib
alone. Design: docs/global-dih/1-cdi-data-pipeline/CDP-1_raw-data-fetch.md
"""
from __future__ import annotations

import math
import os
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

# Resolved in CDP-2/CDP-S: 0.05° output grid, 0.5° fetch margin for regrid edges.
GRID_STEP = 0.05
FETCH_MARGIN = 0.5

# VIIRS sensor cutover (D-4/D-6 — the one source rule that stays in code).
VIIRS_PRIMARY = "VNP13A3"       # Suomi-NPP, ends 2026-10
VIIRS_SUCCESSOR = "VJ113A3"     # NOAA-20, from 2018-01
VIIRS_CUTOVER = (2026, 10)      # last month VNP13A3 is delivered
VIIRS_OVERLAP_START = (2018, 1)  # both sensors fetched from here to the cutover

# VIIRS/MODIS sinusoidal grid (CDP-2 OQ-3). The HDF-EOS5 EVI2 subdataset has no
# geotransform in GDAL (reads back as pixel indices), so a tile's real-world
# coordinates are reconstructed from its hHHvVV id and this fixed global grid:
# 36x18 tiles of 10 deg, sphere radius 6371007.181 m.
_SINU_PROJ4 = ("+proj=sinu +lon_0=0 +x_0=0 +y_0=0 +a=6371007.181 "
               "+b=6371007.181 +units=m +no_defs")
_SINU_R = 6371007.181
_SINU_TILE_M = math.pi * _SINU_R / 18.0   # one 10-deg tile edge, sinu metres
_SINU_X0 = -math.pi * _SINU_R             # west edge of tile column h00
_SINU_Y0 = math.pi * _SINU_R / 2.0        # north edge of tile row v00
_VIIRS_DEG = 1.0 / 120.0                  # ~1 km mosaic grid (6 per 0.05° cell)


# ---------------------------------------------------------------------------
# Bounds — cell centres, with source padding and antimeridian split (CDP-2).
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Bounds:
    """Bounding box as cell-centre degrees (matches cdi_project_settings)."""
    n_lat: float
    s_lat: float
    w_lon: float
    e_lon: float

    def padded(self, margin: float = FETCH_MARGIN) -> "Bounds":
        """Expand by a margin on every side so regridding has edge neighbours."""
        return Bounds(
            n_lat=self.n_lat + margin,
            s_lat=self.s_lat - margin,
            w_lon=self.w_lon - margin,
            e_lon=self.e_lon + margin,
        )

    def crosses_antimeridian(self) -> bool:
        """True when the box wraps past 180° (e.g. Fiji), so w_lon > e_lon."""
        return self.w_lon > self.e_lon

    def split(self) -> "list[Bounds]":
        """Split an antimeridian-crossing box into two normal boxes (CDP-2
        split_bounds). A non-crossing box returns itself unchanged."""
        if not self.crosses_antimeridian():
            return [self]
        return [
            Bounds(self.n_lat, self.s_lat, self.w_lon, 180.0),
            Bounds(self.n_lat, self.s_lat, -180.0, self.e_lon),
        ]


def bounds_from_config(cfg: dict) -> Bounds:
    """Build Bounds from a cdi_project_settings ``bounds`` block."""
    return Bounds(
        n_lat=float(cfg["n_lat"]),
        s_lat=float(cfg["s_lat"]),
        w_lon=float(cfg["w_lon"]),
        e_lon=float(cfg["e_lon"]),
    )


def _fetch_windowed(core, year: int, month: int, bounds: Bounds, out: Path,
                    sensor) -> Path:
    """Run a single-window provider ``core`` over ``bounds``, handling the
    antimeridian. ``core(year, month, pad, out, sensor)`` fetches ONE already
    padded, non-crossing box and writes a grid NetCDF.

    Non-crossing: pad once, call core. Crossing (``w_lon > e_lon``, e.g. Fiji):
    pad the whole box first, split it EXACTLY at 180 (so no half overpads the
    seam), fetch each half, then stitch the two onto a continuous 0-360
    longitude axis (CDP-2 D-2). The split halves share the provider's native
    global lattice, so the stitched axis stays regular across 180.
    """
    pad = bounds.padded()
    if not pad.crosses_antimeridian():
        return core(year, month, pad, out, sensor)
    west, east = pad.split()
    tmp_w = out.with_suffix(".west.nc.tmp")
    tmp_e = out.with_suffix(".east.nc.tmp")
    try:
        core(year, month, west, tmp_w, sensor)
        core(year, month, east, tmp_e, sensor)
        return _stitch_lon(tmp_w, tmp_e, out)
    finally:
        tmp_w.unlink(missing_ok=True)
        tmp_e.unlink(missing_ok=True)


def _stitch_lon(west_nc: Path, east_nc: Path, out: Path) -> Path:
    """Concatenate two grid NetCDFs along longitude onto a continuous 0-360
    axis: the west half keeps its [-180,180] longitudes, the east half is
    shifted +360, and the arrays are joined west|east. Both must share the lat
    axis and variables. Writes and returns ``out``."""
    import numpy as np
    import netCDF4

    with netCDF4.Dataset(west_nc) as w, netCDF4.Dataset(east_nc) as e:
        lat = np.asarray(w.variables["lat"][:], dtype="float64")
        lat_e = np.asarray(e.variables["lat"][:], dtype="float64")
        if lat.shape != lat_e.shape:
            raise ValueError(
                f"antimeridian halves have different lat grids "
                f"({lat.shape} vs {lat_e.shape}); cannot stitch {out.name}")
        lon_w = np.asarray(w.variables["lon"][:], dtype="float64")
        lon_e = np.asarray(e.variables["lon"][:], dtype="float64") + 360.0
        names = [n for n in w.variables if n not in ("lat", "lon")]
        data = {}
        for n in names:
            aw = np.asarray(w.variables[n][:], dtype="float64")
            ae = np.asarray(e.variables[n][:], dtype="float64")
            data[n] = np.concatenate([aw, ae], axis=1)
        attrs = {k: getattr(w, k) for k in w.ncattrs()}
    lon = np.concatenate([lon_w, lon_e])
    attrs["antimeridian"] = "stitched west|east onto a continuous 0-360 lon axis"
    return write_grid_nc(out, data, lat, lon, attrs)


# ---------------------------------------------------------------------------
# Month range + gap detection (D-7: resume = fetch only missing months).
# ---------------------------------------------------------------------------

def parse_month(ym: str) -> "tuple[int, int]":
    """'YYYY-MM' -> (year, month), validated."""
    year_s, month_s = ym.split("-")
    year, month = int(year_s), int(month_s)
    if not 1 <= month <= 12:
        raise ValueError(f"month out of range in {ym!r}")
    return year, month


def month_range(from_ym: str, to_ym: str) -> "list[tuple[int, int]]":
    """Inclusive list of (year, month) from from_ym to to_ym."""
    y0, m0 = parse_month(from_ym)
    y1, m1 = parse_month(to_ym)
    if (y0, m0) > (y1, m1):
        raise ValueError(f"--from {from_ym} is after --to {to_ym}")
    out = []
    y, m = y0, m0
    while (y, m) <= (y1, m1):
        out.append((y, m))
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return out


def viirs_sensors_for(year: int, month: int) -> "list[str]":
    """Which VIIRS sensor(s) to fetch for a month (D-4). Both during the
    2018-01..2026-10 overlap so CDP-3 can measure the inter-sensor bias."""
    ym = (year, month)
    sensors = []
    if ym <= VIIRS_CUTOVER:
        sensors.append(VIIRS_PRIMARY)
    if ym >= VIIRS_OVERLAP_START:
        sensors.append(VIIRS_SUCCESSOR)
    return sensors


def output_path(raw_dir: Path, param: str, region: str, year: int,
                month: int, sensor: "str | None" = None) -> Path:
    """input_data/raw/{PARAM}/{param}_{region}_{YYYYMM}[_{sensor}].nc (§3)."""
    stem = f"{param}_{region}_{year}{month:02d}"
    if sensor:
        stem += f"_{sensor}"
    return raw_dir / param.upper() / f"{stem}.nc"


def missing_months(raw_dir: Path, param: str, region: str,
                    months: "list[tuple[int, int]]") -> "list[tuple[int, int]]":
    """The subset of months whose output file is absent (or empty). A present,
    non-empty file is treated as done — resume skips it (D-7)."""
    missing = []
    for year, month in months:
        if param == "evi2":
            sensors = viirs_sensors_for(year, month)
            done = all(
                _present(output_path(raw_dir, param, region, year, month, s))
                for s in sensors
            )
        else:
            done = _present(output_path(raw_dir, param, region, year, month))
        if not done:
            missing.append((year, month))
    return missing


def _present(path: Path) -> bool:
    return path.exists() and path.stat().st_size > 0


# ---------------------------------------------------------------------------
# Source configuration — environment with committed defaults (D-6).
# ---------------------------------------------------------------------------

_DEFAULTS = {
    "CHIRPS_URL_TEMPLATE": (
        "https://data.chc.ucsb.edu/products/CHIRPS/{version}/monthly/global/"
        "cogs/chirps-{version}.{year}.{month:02d}.cog"
    ),
    "CHIRPS_VERSION": "v3.0",
    "ERA5_DATASET": "reanalysis-era5-land-monthly-means",
    "ERA5_VARIABLES": "total_evaporation,potential_evaporation",
    "ECMWF_API_URL": "https://cds.climate.copernicus.eu/api",
    "FLDAS_URL_TEMPLATE": (
        "https://opendap.earthdata.nasa.gov/collections/C1563089663-GES_DISC/"
        "granules/FLDAS_NOAH01_C_GL_M.001:{granule}.dap.nc4?dap4.ce={ce}"
    ),
    "VIIRS_CMR_URL": "https://cmr.earthdata.nasa.gov/search/granules.json",
}


def source_env(name: str) -> str:
    """One source setting: environment wins, else the committed default."""
    return os.environ.get(name, _DEFAULTS[name])


# Hosts the fetch may talk to, derived from the configured endpoints (§8/D-6).
def allowed_hosts() -> "set[str]":
    from urllib.parse import urlparse
    hosts = set()
    for key in ("CHIRPS_URL_TEMPLATE", "FLDAS_URL_TEMPLATE", "ECMWF_API_URL",
                "VIIRS_CMR_URL"):
        host = urlparse(source_env(key).split("{")[0]).hostname
        if host:
            hosts.add(host)
    # LP DAAC data host and Earthdata login, reached via redirect from CMR.
    hosts.update({"data.lpdaac.earthdatacloud.nasa.gov", "urs.earthdata.nasa.gov"})
    return hosts


# ---------------------------------------------------------------------------
# Atomic write (D-7): write to .tmp, validate it opens, then rename.
# ---------------------------------------------------------------------------

def finalize_atomic(tmp: Path, out: Path) -> Path:
    """Validate a freshly-written NetCDF opens, then atomically rename it into
    place. A failed validation removes the tmp and raises (D-7: no half-files)."""
    import netCDF4  # noqa: F401 — import is the "does it open" check

    try:
        with netCDF4.Dataset(tmp, "r"):
            pass
    except Exception:
        tmp.unlink(missing_ok=True)
        raise
    tmp.rename(out)
    return out


def write_grid_nc(out: Path, data: dict, lat, lon, attrs: dict) -> Path:
    """Write a lat/lon NetCDF of one or more named 2-D variables, atomically.

    data: {var_name: 2-D numpy array}. lat/lon: 1-D coordinate arrays.
    """
    import numpy as np
    import netCDF4

    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(out.suffix + ".tmp")
    with netCDF4.Dataset(tmp, "w") as ds:
        ds.createDimension("lat", len(lat))
        ds.createDimension("lon", len(lon))
        vlat = ds.createVariable("lat", "f8", ("lat",))
        vlon = ds.createVariable("lon", "f8", ("lon",))
        vlat[:] = np.asarray(lat)
        vlon[:] = np.asarray(lon)
        vlat.units, vlon.units = "degrees_north", "degrees_east"
        for name, arr in data.items():
            v = ds.createVariable(name, "f8", ("lat", "lon"), fill_value=-9999.0)
            v[:, :] = np.where(np.isfinite(arr), arr, -9999.0)
        for k, val in attrs.items():
            setattr(ds, k, str(val))
    return finalize_atomic(tmp, out)


# ---------------------------------------------------------------------------
# Provider adapters. Signature: (year, month, bounds, out, sensor=None) -> Path
# ---------------------------------------------------------------------------

class SourceNotAvailable(Exception):
    """The provider has no data for the requested month yet — a trailing-edge
    404 / empty search, not a transient or fatal error. fetch_raw treats it as
    a warned skip rather than a failure (the newest month is simply unpublished)."""


def fetch_chirps(year: int, month: int, bounds: Bounds, out: Path,
                 sensor=None) -> Path:
    """CHIRPS precip, windowed /vsicurl COG read (ported from the spike's
    read_chirps_window; proven). Version from env (v3.0 default, OQ-2).
    Antimeridian-crossing bounds are split at 180 and stitched by
    _fetch_windowed."""
    return _fetch_windowed(_chirps_window, year, month, bounds, out, sensor)


def _chirps_window(year: int, month: int, pad: Bounds, out: Path,
                   sensor=None) -> Path:
    """CHIRPS for one already-padded, non-crossing box ``pad``."""
    import numpy as np
    import rasterio
    from rasterio.errors import RasterioIOError
    from rasterio.windows import from_bounds as window_from_bounds
    import time

    version = source_env("CHIRPS_VERSION")
    url = source_env("CHIRPS_URL_TEMPLATE").format(
        version=version, year=year, month=month)
    left = pad.w_lon - GRID_STEP / 2
    right = pad.e_lon + GRID_STEP / 2
    top = pad.n_lat + GRID_STEP / 2
    bottom = pad.s_lat - GRID_STEP / 2
    env = rasterio.Env(
        GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
        CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".cog,.tif",
        GDAL_HTTP_MAX_RETRY="3",
        GDAL_HTTP_RETRY_DELAY="2",
    )
    for attempt in range(3):  # CHC intermittently serves a bad body with a 200
        try:
            with env, rasterio.open(f"/vsicurl/{url}") as src:
                win = window_from_bounds(left, bottom, right, top, src.transform)
                arr = src.read(1, window=win).astype("float64")
                win_t = src.window_transform(win)
            break
        except RasterioIOError as exc:
            if "does not exist" in str(exc):  # COG not published yet (404)
                raise SourceNotAvailable(
                    f"CHIRPS has no {version} COG for {year}-{month:02d} yet"
                ) from exc
            if attempt == 2:
                raise
            time.sleep(2 * (attempt + 1))  # ponytail: linear backoff, 3-try fetch
    arr = np.where(arr < 0, np.nan, arr)  # CHIRPS nodata −9999 / ocean
    nrows, ncols = arr.shape
    lon = [win_t.c + win_t.a * (i + 0.5) for i in range(ncols)]
    lat = [win_t.f + win_t.e * (j + 0.5) for j in range(nrows)]
    return write_grid_nc(out, {"precip": arr}, lat, lon, {
        "source_product": f"CHIRPS {version}",
        "source_granule": url.rsplit("/", 1)[-1],
        "fetched_at": _utcnow(),
        "bbox": _bbox_attr(pad),
    })


def fetch_era5land_year(year: int, months: "list[int]", bounds: Bounds,
                        raw_dir: Path, region: str) -> "list[Path]":
    """ERA5-Land e & pev for all requested months of one year in a SINGLE CDS
    request (D-3: one request per year, not per month — the CDS queue makes
    per-month requests far slower). The multi-month response is then sliced into
    one raw per-month file (§3 output contract). Ported from the spike's
    fetch_era5land, which already batched years × months in one request.

    Antimeridian-crossing bounds issue two CDS requests (the `area` box cannot
    wrap 180), west and east, and each month is stitched onto a continuous
    0-360 longitude axis. NEEDS a live CDS key + accepted ERA5-Land licence.
    """
    pad = bounds.padded()
    if not pad.crosses_antimeridian():
        tmp = _era5_download(year, months, pad, raw_dir, "")
        try:
            return _era5_write_months([tmp], year, months, raw_dir, region, pad)
        finally:
            tmp.unlink(missing_ok=True)
    west, east = pad.split()
    tmps = [_era5_download(year, months, west, raw_dir, ".west"),
            _era5_download(year, months, east, raw_dir, ".east")]
    try:
        return _era5_write_months(tmps, year, months, raw_dir, region, pad)
    finally:
        for tmp in tmps:
            tmp.unlink(missing_ok=True)


def _era5_download(year: int, months: "list[int]", area: Bounds,
                   raw_dir: Path, suffix: str) -> Path:
    """One CDS retrieve for a non-crossing `area` box; returns the temp file."""
    import cdsapi

    key = _require_env("ECMWF_API_KEY")
    url = source_env("ECMWF_API_URL")
    variables = [v.strip() for v in source_env("ERA5_VARIABLES").split(",")]
    request = {
        "product_type": ["monthly_averaged_reanalysis"],
        "variable": variables,
        "year": [str(year)],
        "month": [f"{m:02d}" for m in sorted(months)],
        "time": ["00:00"],
        "data_format": "netcdf",
        "download_format": "unarchived",
        "area": [area.n_lat, area.w_lon, area.s_lat, area.e_lon],
    }
    client = cdsapi.Client(url=url, key=key, quiet=True, progress=False)
    tmp = raw_dir / "ESI" / f".era5land_{year}{suffix}.nc.tmp"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    try:
        client.retrieve(source_env("ERA5_DATASET"), request, str(tmp))
    except Exception as exc:  # noqa: BLE001 — clean, non-leaking message
        tmp.unlink(missing_ok=True)
        msg = str(exc)
        if "licence" in msg.lower() or "license" in msg.lower():
            raise SystemExit(
                "CDS refused the request: the account owning ECMWF_API_KEY has "
                "not accepted the ERA5-Land licence."
            ) from exc
        raise SystemExit(f"CDS request failed: {msg[:300]}") from exc
    return tmp


def _era5_write_months(tmps: "list[Path]", year: int, months: "list[int]",
                       raw_dir: Path, region: str, pad: Bounds) -> "list[Path]":
    """Slice the CDS year file(s) into one raw per-month file. With two halves
    (west, east) each month is concatenated along longitude, the east half
    shifted +360 onto the continuous 0-360 axis."""
    import numpy as np
    import netCDF4

    want = set(months)
    written = []
    dss = [netCDF4.Dataset(t, "r") for t in tmps]
    try:
        tname = "valid_time" if "valid_time" in dss[0].variables else "time"
        tvar = dss[0].variables[tname]
        times = netCDF4.num2date(tvar[:], tvar.units,
                                 getattr(tvar, "calendar", "standard"))
        lat = np.asarray(_coord(dss[0], ("latitude", "lat"))[:], dtype="float64")
        # West half keeps its lon; later halves (east) shift +360 (continuous).
        lon_parts = []
        for k, ds in enumerate(dss):
            lk = np.asarray(_coord(ds, ("longitude", "lon"))[:], dtype="float64")
            lon_parts.append(lk + (360.0 if k else 0.0))
        lon = np.concatenate(lon_parts)
        e_vars = [_coord(ds, ("e", "total_evaporation")) for ds in dss]
        pev_vars = [_coord(ds, ("pev", "potential_evaporation")) for ds in dss]
        for i, t in enumerate(times):
            if t.month not in want:
                continue
            e = np.concatenate(
                [np.asarray(ev[i, :, :], dtype="float64") for ev in e_vars],
                axis=1)
            pev = np.concatenate(
                [np.asarray(pv[i, :, :], dtype="float64") for pv in pev_vars],
                axis=1)
            out = output_path(raw_dir, "esi", region, year, t.month)
            written.append(write_grid_nc(out, {"e": e, "pev": pev}, lat, lon, {
                "source_product": source_env("ERA5_DATASET"),
                "source_granule": f"cds {year}-{t.month:02d}",
                "fetched_at": _utcnow(),
                "bbox": _bbox_attr(pad),
            }))
    finally:
        for ds in dss:
            ds.close()
    return written


def fetch_fldas(year: int, month: int, bounds: Bounds, out: Path,
                sensor=None) -> Path:
    """FLDAS soil moisture via Earthdata Cloud OPeNDAP DAP4, bbox-subset at the
    source (45 KB/month, measured). NEEDS LIVE EARTHDATA CREDENTIALS to verify
    — the DAP4 index-range constraint and auth flow are implemented from the
    design. Antimeridian-crossing bounds are split and stitched by
    _fetch_windowed."""
    return _fetch_windowed(_fldas_window, year, month, bounds, out, sensor)


def _fldas_window(year: int, month: int, pad: Bounds, out: Path,
                  sensor=None) -> Path:
    """FLDAS for one already-padded, non-crossing box ``pad``.

    ponytail: single DAP4 request; the index-range constraint (`ce`) is built
    from the bbox against the FLDAS 0.1° global grid.
    """
    import numpy as np
    import netCDF4

    granule = f"FLDAS_NOAH01_C_GL_M.A{year}{month:02d}.001.nc"
    ce = _fldas_constraint(pad)
    url = source_env("FLDAS_URL_TEMPLATE").format(granule=granule, ce=ce)
    _check_host(url)
    tmp = out.with_suffix(out.suffix + ".tmp")
    out.parent.mkdir(parents=True, exist_ok=True)
    _earthdata_download(url, tmp)
    # Re-pack the DAP4 response into our standard grid NetCDF.
    with netCDF4.Dataset(tmp, "r") as src:
        lat = np.asarray(src.variables["Y"][:])
        lon = np.asarray(src.variables["X"][:])
        layers = {
            name: np.asarray(src.variables[name][0, :, :], dtype="float64")
            for name in ("SoilMoi00_10cm_tavg", "SoilMoi10_40cm_tavg",
                         "SoilMoi40_100cm_tavg")
        }
    tmp.unlink(missing_ok=True)
    return write_grid_nc(out, layers, lat, lon, {
        "source_product": "FLDAS_NOAH01_C_GL_M.001",
        "source_granule": granule,
        "fetched_at": _utcnow(),
        "bbox": _bbox_attr(pad),
    })


def _pick_evi2_subdataset(subdatasets: "list[str]") -> str:
    """The EVI2 layer among an HDF-EOS granule's subdatasets. The VI grid name
    differs across VIIRS products (NPP_Grid_* for VNP13A3, VIIRS_Grid_* for
    VJ113A3), so match on the field name, not a hardcoded grid path."""
    for sds in subdatasets:
        if sds.rstrip().endswith("EVI2"):
            return sds
    raise RuntimeError(f"no EVI2 subdataset in granule; found {subdatasets}")


def _pick_reliability_subdataset(subdatasets: "list[str]"):
    """The per-pixel reliability (QC) layer among the granule's subdatasets.
    Match on the field name, but the subdataset PATHS use underscores
    (…/1_km_monthly_pixel_reliability), so normalise separators before the
    compare. Returns None when the product carries no reliability layer, so the
    caller skips QC masking rather than dropping the whole month."""
    for sds in subdatasets:
        if sds.rstrip().lower().replace("_", " ").endswith("pixel reliability"):
            return sds
    return None


def _parse_viirs_tile(name: str) -> "tuple[int, int]":
    """(h, v) sinusoidal tile indices from a VIIRS granule name (hHHvVV)."""
    import re

    m = re.search(r"h(\d{2})v(\d{2})", name)
    if not m:
        raise RuntimeError(f"no hHHvVV tile id in VIIRS granule name: {name}")
    return int(m.group(1)), int(m.group(2))


def _mosaic_sinusoidal_tiles(tiles, bbox, nodata: float):
    """Reproject VIIRS sinusoidal tiles onto one regular EPSG:4326 grid over
    ``bbox`` and merge them into a single mosaic (CDP-2 OQ-3).

    ``tiles`` is a list of ``(array, h, v)``. The HDF5 subdatasets carry no
    geotransform, so each tile's sinusoidal grid is rebuilt from its id.
    Nearest resampling relabels pixels with real coordinates, no
    interpolation; ``nodata`` is preserved and tiles merge keeping valid pixels
    (adjacent tile footprints barely overlap). Returns (data, lat, lon) on a
    ~1 km (1/120°) grid clipped to ``bbox``; tiles outside it contribute
    nothing.

    Antimeridian (``bbox.w_lon > e_lon``): the output runs on one CONTINUOUS
    0-360 longitude axis (w_lon … e_lon+360). Each tile is reprojected twice —
    once with the destination origin at ``w_lon`` (places tiles whose longitudes
    sit in [w_lon,180]) and once at ``w_lon-360`` (places the negative-longitude
    tiles east of 180 at the matching column) — and the valid pixels of both
    merge, so the seam at 180 has no gap or overlap.
    """
    import numpy as np
    from rasterio.crs import CRS
    from rasterio.transform import Affine
    from rasterio.warp import Resampling, reproject

    step = _VIIRS_DEG
    crosses = bbox.crosses_antimeridian()
    e_lon = bbox.e_lon + 360.0 if crosses else bbox.e_lon
    nlon = int(round((e_lon - bbox.w_lon) / step))
    nlat = int(round((bbox.n_lat - bbox.s_lat) / step))
    # One dst origin normally; add a +360-shifted frame for crossing mosaics so
    # negative-longitude tiles land in the right continuous columns.
    origins = [bbox.w_lon] + ([bbox.w_lon - 360.0] if crosses else [])
    src_crs = CRS.from_proj4(_SINU_PROJ4)
    out = np.full((nlat, nlon), nodata, dtype="float64")
    # ponytail: each tile reprojects into a full-bbox float64 scratch array, so
    # peak memory is ~2 * nlat * nlon * 8 bytes. Fine for national extents
    # (padded 0.5deg); for a pathological multi-continent box, switch to a
    # per-tile destination window and merge incrementally.
    for arr, h, v in tiles:
        ny, nx = arr.shape
        x_min = _SINU_X0 + h * _SINU_TILE_M
        y_max = _SINU_Y0 - v * _SINU_TILE_M
        src_t = Affine(_SINU_TILE_M / nx, 0.0, x_min,
                       0.0, -_SINU_TILE_M / ny, y_max)
        for origin in origins:
            dst_t = Affine(step, 0.0, origin, 0.0, -step, bbox.n_lat)
            tile = np.full((nlat, nlon), nodata, dtype="float64")
            reproject(
                source=np.ascontiguousarray(arr), destination=tile,
                src_transform=src_t, src_crs=src_crs,
                dst_transform=dst_t, dst_crs="EPSG:4326",
                src_nodata=nodata, dst_nodata=nodata,
                resampling=Resampling.nearest)
            mask = tile != nodata
            out[mask] = tile[mask]
    lon = [bbox.w_lon + step * (i + 0.5) for i in range(nlon)]
    lat = [bbox.n_lat - step * (j + 0.5) for j in range(nlat)]
    return out, lat, lon


def fetch_viirs(year: int, month: int, bounds: Bounds, out: Path,
                sensor: str) -> Path:
    """VIIRS EVI2 for one sensor: EVERY sinusoidal tile covering the bbox (CMR
    granule search → tile download → EVI2 extract), each georeferenced from its
    tile id and mosaicked onto one lat/lon grid (CDP-2 OQ-3). NEEDS LIVE
    EARTHDATA CREDENTIALS. Sensor chosen by the caller via viirs_sensors_for().

    Antimeridian-crossing bounds are handled directly: CMR is queried per side
    (its bounding_box cannot wrap 180) and the mosaic places every tile onto one
    continuous 0-360 grid, so no split/stitch of the output is needed.
    """
    import numpy as np
    import rasterio

    short_name = sensor or VIIRS_PRIMARY
    pad = bounds.padded()
    # CMR bounding_box cannot cross the antimeridian, so query each side (a
    # non-crossing box returns [pad]) and merge the granule lists.
    granule_urls = []
    for sb in pad.split():
        try:
            granule_urls += _cmr_granules(short_name, year, month, sb)
        except SourceNotAvailable:
            continue  # one side may be all ocean / unpublished; need only one
    granule_urls = list(dict.fromkeys(granule_urls))  # dedup, keep order
    if not granule_urls:
        raise SourceNotAvailable(f"CMR found no {short_name} granule for "
                                 f"{year}-{month:02d}")
    out.parent.mkdir(parents=True, exist_ok=True)
    tiles = []
    for gurl in granule_urls:
        _check_host(gurl)
        h, v = _parse_viirs_tile(gurl)
        raw_tile = out.with_suffix(f".h{h:02d}v{v:02d}.h5.tmp")
        _earthdata_download(gurl, raw_tile)
        try:
            # EVI2 subdataset; the grid name varies across VIIRS products, so
            # match the field name rather than hardcode the grid path.
            with rasterio.open(str(raw_tile)) as container:
                subds = container.subdatasets
                evi2_sds = _pick_evi2_subdataset(subds)
                qc_sds = _pick_reliability_subdataset(subds)
            with rasterio.open(evi2_sds) as src:
                arr = src.read(1).astype("float64")
            qc = None
            if qc_sds is not None:
                with rasterio.open(qc_sds) as src:
                    qc = src.read(1)
        finally:
            raw_tile.unlink(missing_ok=True)  # raw tile removed after extract
        arr = np.where(arr <= -15000, -9999.0, arr)  # VNP13A3/VJ113A3 fill
        # Pixel reliability: 0 good, 1 marginal, 2 snow/ice, 3 cloudy, -1 fill.
        # Reject everything but good/marginal to nodata BEFORE the area-mean, so
        # bad 1 km pixels never enter the aggregate (CDP-3 cannot undo it after).
        if qc is not None:
            arr = np.where(np.isin(qc, (0, 1)), arr, -9999.0)
        tiles.append((arr, h, v))
    # HDF5 subdatasets have no geotransform, so coordinates come from the tile
    # ids; all tiles are mosaicked onto one bbox grid (CDP-2 OQ-3).
    data, lat, lon = _mosaic_sinusoidal_tiles(tiles, pad, nodata=-9999.0)
    return write_grid_nc(out, {"evi2": data}, lat, lon, {
        "source_product": f"{short_name}.002",
        "source_granule": ";".join(u.rsplit("/", 1)[-1] for u in granule_urls),
        "source_tiles": ",".join(f"h{h:02d}v{v:02d}" for _, h, v in tiles),
        "fetched_at": _utcnow(),
        "bbox": _bbox_attr(pad),
    })


# Per-month providers: signature (year, month, bounds, out, sensor=None) -> Path.
# ESI is NOT here — ERA5-Land batches a whole year per CDS request (D-3) via
# fetch_era5land_year(), which fetch_raw.py routes separately.
PROVIDERS = {
    "chirps": fetch_chirps,    # SPI  — windowed /vsicurl COG read (proven)
    "opendap": fetch_fldas,    # SM   — Earthdata OPeNDAP DAP4 (needs live creds)
    "lpdaac": fetch_viirs,     # EVI2 — CMR + tile HDF5 extract (needs live creds)
}

# Which per-month provider serves each CDI input (§6). ESI is year-batched.
PARAM_PROVIDER = {"spi": "chirps", "sm": "opendap", "evi2": "lpdaac"}


# ---------------------------------------------------------------------------
# Small helpers (network + attrs) — lazy-import heavy deps.
# ---------------------------------------------------------------------------

def _utcnow() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()


def _bbox_attr(b: Bounds) -> str:
    return f"{b.w_lon},{b.s_lat},{b.e_lon},{b.n_lat}"


def _coord(ds, names: "tuple[str, ...]"):
    """First variable in `ds` matching one of `names` (CDS renames vary by
    request: latitude/lat, e/total_evaporation, etc.)."""
    for n in names:
        if n in ds.variables:
            return ds.variables[n]
    raise KeyError(f"none of {names} in dataset {list(ds.variables)}")


def _require_env(name: str) -> str:
    val = os.environ.get(name)
    if not val:
        raise SystemExit(f"{name} is not set (environment or cdi/.env).")
    return val


# LP DAAC cloud delivers the granule bytes from a CloudFront distribution whose
# subdomain rotates (e.g. d1nklfio7vscoe.cloudfront.net), reached only via an
# authenticated redirect from the LP DAAC host; no credentials are sent there
# (netrc is scoped to urs.earthdata.nasa.gov).
# ponytail: trust the whole .cloudfront.net suffix; pin the exact distribution
# only if the delivery CDN ever needs it.
_ALLOWED_HOST_SUFFIXES = (".cloudfront.net",)


def _check_host(url: str) -> None:
    """Refuse a URL whose host is not in the derived allow-list (§8/D-6)."""
    from urllib.parse import urlparse
    host = urlparse(url).hostname
    if host in allowed_hosts() or (host and host.endswith(_ALLOWED_HOST_SUFFIXES)):
        return
    raise SystemExit(f"refusing fetch from non-allow-listed host: {host}")


def _fldas_constraint(bounds: Bounds) -> str:
    """DAP4 constraint expression selecting the 3 soil-moisture layers over the
    bbox on the FLDAS 0.1° global grid (X:-180..180, Y:-60..90).

    The X and Y coordinate arrays are requested alongside the layers: the DAP4
    response omits any variable not named in the CE, so without them fetch_fldas
    has no lat/lon to georeference the subset.
    """
    def idx(val, origin, step):
        return max(0, int(round((val - origin) / step)))
    x0, x1 = idx(bounds.w_lon, -179.95, 0.1), idx(bounds.e_lon, -179.95, 0.1)
    y0, y1 = idx(bounds.s_lat, -59.95, 0.1), idx(bounds.n_lat, -59.95, 0.1)
    layers = ("SoilMoi00_10cm_tavg", "SoilMoi10_40cm_tavg",
              "SoilMoi40_100cm_tavg")
    sel = f"[0][{y0}:{y1}][{x0}:{x1}]"
    coords = [f"/Y[{y0}:{y1}]", f"/X[{x0}:{x1}]"]
    return ";".join(coords + [f"/{name}{sel}" for name in layers])


def _earthdata_session():
    """A requests session authenticated to Earthdata Login, plus a cleanup
    callable. Earthdata redirects cross-host to urs.earthdata.nasa.gov for the
    OAuth step, and requests strips an explicit Authorization header on a
    cross-host redirect, so Basic auth via ``sess.auth`` 401s at URS. A netrc is
    re-applied per host across redirects (Session.rebuild_auth), which is what
    URS needs. The netrc is mode-0600 in a temp dir; the caller must invoke the
    returned cleanup to remove it. Credentials never touch argv/logs (D-2)."""
    import requests
    user = _require_env("EARTHDATA_USERNAME")
    pw = _require_env("EARTHDATA_PASSWORD")
    tmpdir = tempfile.mkdtemp()
    netrc_path = os.path.join(tmpdir, ".netrc")
    fd = os.open(netrc_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        fh.write(f"machine urs.earthdata.nasa.gov login {user} password {pw}\n")
    prev_netrc = os.environ.get("NETRC")
    os.environ["NETRC"] = netrc_path  # requests reads this per host

    def cleanup():
        if prev_netrc is None:
            os.environ.pop("NETRC", None)
        else:
            os.environ["NETRC"] = prev_netrc
        try:
            os.remove(netrc_path)
            os.rmdir(tmpdir)
        except OSError:
            pass

    return requests.Session(), cleanup


def _earthdata_download(url: str, out: Path) -> None:
    sess, cleanup = _earthdata_session()
    try:
        resp = sess.get(url, stream=True, timeout=120, allow_redirects=True)
        resp.raise_for_status()
        _check_host(resp.url)  # refuse a redirect that left the allow-list
        with open(out, "wb") as fh:
            for chunk in resp.iter_content(chunk_size=1 << 20):
                fh.write(chunk)
    finally:
        cleanup()


def _cmr_granules(short_name: str, year: int, month: int,
                  bounds: Bounds) -> "list[str]":
    """Every .h5 granule URL covering (year, month) + bbox — one per sinusoidal
    tile. Pages through ALL matches (CMR caps page_size at 2000), so a bbox with
    more tiles than one page still gets full coverage rather than a silent
    truncation. NEEDS LIVE verification (OQ-4 kept tile download over OPeNDAP)."""
    import requests
    page_size = 100
    url = source_env("VIIRS_CMR_URL")
    base = {
        "short_name": short_name,
        "version": "002",
        "temporal": f"{year}-{month:02d}-01T00:00:00Z,"
                    f"{year}-{month:02d}-28T23:59:59Z",
        "bounding_box": f"{bounds.w_lon},{bounds.s_lat},"
                        f"{bounds.e_lon},{bounds.n_lat}",
        "page_size": page_size,
    }
    urls, seen = [], 0
    page_num = 1
    while True:
        resp = requests.get(url, params={**base, "page_num": page_num},
                            timeout=60)
        resp.raise_for_status()
        entries = resp.json().get("feed", {}).get("entry", [])
        seen += len(entries)
        for entry in entries:
            for link in entry.get("links", []):
                if link.get("href", "").endswith(".h5"):
                    urls.append(link["href"])
                    break
        if len(entries) < page_size:  # last page reached
            break
        page_num += 1
    if seen == 0:
        raise SourceNotAvailable(f"CMR found no {short_name} granule for "
                                 f"{year}-{month:02d}")
    if not urls:
        raise RuntimeError(f"no .h5 link in CMR granules for {short_name}")
    return urls


# ---------------------------------------------------------------------------
# Offline self-test — the pure logic only (no network, no heavy deps).
# ---------------------------------------------------------------------------

def _selftest() -> int:
    # month_range inclusive, wraps years
    assert month_range("2022-11", "2023-02") == [
        (2022, 11), (2022, 12), (2023, 1), (2023, 2)], "month_range wrap"
    assert len(month_range("1986-01", "2026-12")) == (2026 - 1986 + 1) * 12
    try:
        month_range("2023-05", "2023-01")
        assert False
    except ValueError:
        pass
    try:
        parse_month("2023-13")
        assert False
    except ValueError:
        pass

    # bounds padding + antimeridian split
    b = Bounds(n_lat=-25.675, s_lat=-27.825, w_lon=30.675, e_lon=32.825)
    p = b.padded()
    assert (p.n_lat, p.s_lat, p.w_lon, p.e_lon) == (
        -25.175, -28.325, 30.175, 33.325), "padding"
    assert not b.crosses_antimeridian() and b.split() == [b]
    fiji = Bounds(n_lat=-12.0, s_lat=-21.0, w_lon=177.0, e_lon=-178.0)
    assert fiji.crosses_antimeridian()
    parts = fiji.split()
    assert len(parts) == 2 and parts[0].e_lon == 180.0 and parts[1].w_lon == -180.0

    # VIIRS sensor selection by date (D-4)
    assert viirs_sensors_for(2015, 6) == [VIIRS_PRIMARY]          # pre-overlap
    assert viirs_sensors_for(2020, 6) == [VIIRS_PRIMARY, VIIRS_SUCCESSOR]  # overlap
    assert viirs_sensors_for(2027, 1) == [VIIRS_SUCCESSOR]        # post-cutover

    # output path shape, incl. sensor suffix
    raw = Path("/tmp/raw")
    assert output_path(raw, "spi", "eswatini", 2016, 2) == \
        raw / "SPI" / "spi_eswatini_201602.nc"
    assert output_path(raw, "evi2", "eswatini", 2020, 6, "VJ113A3") == \
        raw / "EVI2" / "evi2_eswatini_202006_VJ113A3.nc"

    # gap detection: present file is skipped, absent is kept
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        rd = Path(d)
        p1 = output_path(rd, "spi", "x", 2020, 1)
        p1.parent.mkdir(parents=True)
        p1.write_text("data")  # non-empty => present
        got = missing_months(rd, "spi", "x", [(2020, 1), (2020, 2)])
        assert got == [(2020, 2)], f"gap detect {got}"

    # FLDAS constraint: the 3 layers (3 brackets each) plus the X and Y
    # coordinate arrays (1 bracket each) must all be requested.
    ce = _fldas_constraint(b.padded())
    assert "SoilMoi00_10cm_tavg" in ce and "/Y[" in ce and "/X[" in ce
    assert ce.count("[") == 3 * 3 + 2

    # env default + override
    assert source_env("CHIRPS_VERSION") in (os.environ.get("CHIRPS_VERSION"),
                                            "v3.0")
    print("fetch_sources self-test OK")
    return 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        raise SystemExit(_selftest())
    print(__doc__)
