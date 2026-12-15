# -*- coding: utf-8 -*-
"""CDP-2 step 4: regrid a native-grid source onto the 0.05-degree config grid.

``fetch_sources`` writes each raw source on its NATIVE grid (CHIRPS 0.05 deg,
ERA5-Land / FLDAS 0.1 deg, VIIRS ~1 km), each file carrying its own lat/lon.
This module resamples one of those onto the country's 0.05-degree config grid
so all four inputs share one lattice before percentiles (CDP-4) and the
weighted sum (STEP_0301).

Methods (CDP-2 D-3 / section 6):
  - "bilinear"  : 0.1 deg models (FLDAS, ERA5-Land) upsampled to 0.05 deg.
  - "area_mean" : finer sources (VIIRS 1 km) area-averaged to 0.05 deg,
                  over valid pixels only.
  - "identity"  : CHIRPS (already 0.05 deg) copied onto the aligned window.

Nodata is -9999.0 throughout. A target cell becomes nodata when under 50% of
its source footprint is valid (CDP-2 technical AC).

Resampling uses rasterio.warp.reproject (GDAL) rather than a hand-rolled
kernel: it is already a dependency (fetch_sources uses rasterio) and handles
the transforms and nodata. One known nuance: GDAL bilinear does not
renormalise weights across nodata the way the old NDMC STEP_0104 kernel did,
so coastal cells can differ slightly; the <50%-valid rule bounds that, and the
real-source integration test (CDP-2 section 9) is the validation gate.
"""
from pathlib import Path

import numpy as np
from rasterio.transform import Affine
from rasterio.warp import Resampling, reproject

from libs.config_reader import _axis

NODATA = -9999.0
_CRS = "EPSG:4326"
_RESAMPLING = {
    "bilinear": Resampling.bilinear,
    "area_mean": Resampling.average,
    "identity": Resampling.nearest,
}

# Per CDI input: the NetCDF variables fetch_sources writes, and the method to
# put each on the 0.05-degree grid (CDP-2 D-3 / section 6). Keys match
# fetch_raw's --param and the input_data/raw/{PARAM}/ layout.
PARAM_REGRID = {
    "spi": (("precip",), "identity"),            # CHIRPS, already 0.05 deg
    "sm": (("SoilMoi00_10cm_tavg", "SoilMoi10_40cm_tavg",
            "SoilMoi40_100cm_tavg"), "bilinear"),  # FLDAS, 0.1 deg
    "esi": (("e", "pev"), "bilinear"),           # ERA5-Land, 0.1 deg
    "evi2": (("evi2",), "area_mean"),            # VIIRS, ~1 km
}


def _transform(lat, lon):
    """Affine for a regular cell-centre lat/lon grid (lat may descend N->S)."""
    res_x = float(lon[1] - lon[0])
    res_y = float(lat[1] - lat[0])  # negative when lat descends N->S
    west = float(lon[0]) - res_x / 2.0
    north = float(lat[0]) - res_y / 2.0
    return Affine(res_x, 0.0, west, 0.0, res_y, north)


def regrid_array(data, src_lat, src_lon, dst_lat, dst_lon, method,
                 nodata=NODATA):
    """Resample a 2-D array from its (src_lat, src_lon) grid onto
    (dst_lat, dst_lon).

    Returns a float64 array shaped (len(dst_lat), len(dst_lon)) with ``nodata``
    where under 50% of the source footprint is valid.
    """
    try:
        resampling = _RESAMPLING[method]
    except KeyError:
        raise ValueError(f"unknown regrid method: {method!r}")

    src = np.ascontiguousarray(data, dtype="float64")
    valid = np.isfinite(src) & (src != nodata)
    src = np.where(valid, src, nodata)
    src_t = _transform(src_lat, src_lon)
    dst_t = _transform(dst_lat, dst_lon)
    shape = (len(dst_lat), len(dst_lon))

    out = np.full(shape, nodata, dtype="float64")
    reproject(
        source=src, destination=out,
        src_transform=src_t, src_crs=_CRS,
        dst_transform=dst_t, dst_crs=_CRS,
        src_nodata=nodata, dst_nodata=nodata,
        resampling=resampling,
    )

    # Valid-area fraction per target cell -> nodata where < 50% (CDP-2 AC).
    frac = np.zeros(shape, dtype="float64")
    reproject(
        source=valid.astype("float64"), destination=frac,
        src_transform=src_t, src_crs=_CRS,
        dst_transform=dst_t, dst_crs=_CRS,
        resampling=Resampling.average,
    )
    out[frac < 0.5] = nodata
    return out


def regrid(src, var, method, bounds, nodata=NODATA):
    """Regrid variable ``var`` of a native-grid NetCDF (as written by
    fetch_sources) onto the 0.05-degree config grid for ``bounds``.

    ``bounds`` is the config bounds dict. Antimeridian-crossing bounds
    (``w_lon > e_lon``) must be handled by the caller per source window
    (fetch_sources already splits them): this function assumes ``src`` and
    ``bounds`` share one longitude frame.
    """
    import netCDF4

    with netCDF4.Dataset(str(src)) as ds:
        src_lat = np.asarray(ds.variables["lat"][:], dtype="float64")
        src_lon = np.asarray(ds.variables["lon"][:], dtype="float64")
        data = np.asarray(ds.variables[var][:], dtype="float64")

    _assert_geographic(src_lat, src_lon, src)
    dst_lat, dst_lon = _config_axes(bounds)
    return regrid_array(
        data, src_lat, src_lon,
        np.asarray(dst_lat), np.asarray(dst_lon),
        method, nodata=nodata,
    )


def _assert_geographic(lat, lon, src):
    """Reject a source whose lat/lon are not geographic degrees.

    Pre-fix VIIRS files carried pixel-index coordinates (0.5 … 1199.5) because
    the HDF5 subdataset had no geotransform; fetch_raw.py skips such nonempty
    cached files unless forced, so a plain upgrade would feed them here and
    silently produce an empty or wrong regrid. Fail with an actionable refetch
    message instead (CDP-2 OQ-3 fixed the writer).
    """
    if lat.size == 0 or lon.size == 0:
        return
    if (abs(lat).max() > 90.0 or lon.min() < -180.0 or lon.max() > 360.0):
        raise ValueError(
            f"{Path(src).name} has non-geographic coordinates (lat max "
            f"{abs(lat).max():.1f}, lon [{lon.min():.1f}, {lon.max():.1f}]); "
            "it predates the VIIRS georeferencing fix. Refetch and regrid with "
            "--force (regrid_raw.py --force / fetch_raw.py --force).")


def _config_axes(bounds):
    """Destination 0.05-degree axes for bounds (antimeridian-aware)."""
    lat = _axis(bounds["n_lat"], bounds["s_lat"], descending=True)
    w_lon, e_lon = bounds["w_lon"], bounds["e_lon"]
    if w_lon > e_lon:  # antimeridian: continuous 0-360 frame (CDP-2 D-2)
        e_lon += 360.0
    return lat, _axis(w_lon, e_lon)


def regrid_file(src, param, bounds, out):
    """Regrid every variable of a raw ``param`` file onto the config grid and
    write one NetCDF at ``out`` (CDP-2 section 3 output, CDP-4's input).

    Returns the written path. The variables and method come from
    ``PARAM_REGRID[param]``.
    """
    from libs.fetch_sources import write_grid_nc

    variables, method = PARAM_REGRID[param]
    lat, lon = _config_axes(bounds)
    data = {v: regrid(src, v, method, bounds) for v in variables}
    return write_grid_nc(Path(out), data, lat, lon, {
        "regrid_method": method,
        "source_file": Path(src).name,
    })
