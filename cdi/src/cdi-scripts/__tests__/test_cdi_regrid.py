# -*- coding: utf-8 -*-
"""CDP-2 step 4 (regrid): resampling math on synthetic grids.

No network and no real source files -- each case is a small grid whose answer
is known by hand, covering the four CDP-2 testing-strategy unit cases:
constant stays constant, a linear field is reproduced by bilinear, area mean
ignores masked pixels, and a target cell under 50% valid becomes nodata. One
extra case round-trips the file wrapper through a fetch_sources-format NetCDF.
"""
import numpy as np
import pytest

from libs.regrid import NODATA, PARAM_REGRID, regrid, regrid_array, regrid_file


def _descending(start, step, n):
    return [round(start - i * step, 3) for i in range(n)]


def _ascending(start, step, n):
    return [round(start + i * step, 3) for i in range(n)]


def test_identity_keeps_a_constant_field():
    lat = _descending(0.075, 0.05, 2)
    lon = _ascending(0.025, 0.05, 2)
    data = np.full((2, 2), 7.0)
    out = regrid_array(data, lat, lon, lat, lon, "identity")
    assert np.allclose(out, 7.0)


def test_bilinear_reproduces_a_linear_field():
    # Source 0.1 deg, value == longitude (linear). Interior dst cells on the
    # 0.05 deg grid must come back equal to their own longitude.
    src_lon = _ascending(0.05, 0.10, 3)   # 0.05, 0.15, 0.25
    src_lat = _descending(0.25, 0.10, 3)
    data = np.array([src_lon] * 3, dtype="float64")  # ramp in longitude
    dst_lon = [0.125, 0.175]              # strictly inside [0.05, 0.25]
    dst_lat = [0.175, 0.125]
    out = regrid_array(data, src_lat, src_lon, dst_lat, dst_lon, "bilinear")
    assert np.allclose(out[:, 0], 0.125, atol=1e-4)
    assert np.allclose(out[:, 1], 0.175, atol=1e-4)


def _area_mean_case(invalid_count):
    """4x4 dst at 0.05 deg over a 20x20 src at 0.01 deg, all valued 4.0. The
    top-left dst cell's 5x5 source footprint gets ``invalid_count`` nodata
    pixels; the rest stay valid. Returns the regridded 4x4 array.

    (The destination is 4x4, not 2x2: GDAL's warp `average` needs a
    non-degenerate destination to aggregate sub-pixels correctly -- real
    country grids are tens of cells, never 2 wide.)"""
    dst_lon = _ascending(0.025, 0.05, 4)   # covers lon 0.00..0.20
    dst_lat = _descending(0.175, 0.05, 4)  # covers lat 0.00..0.20
    src_lon = _ascending(0.005, 0.01, 20)
    src_lat = _descending(0.195, 0.01, 20)
    data = np.full((20, 20), 4.0)
    # Top-left dst cell footprint: src rows 0..4 x cols 0..4 -> 25 pixels.
    block = [(r, c) for r in range(5) for c in range(5)]
    for r, c in block[:invalid_count]:
        data[r, c] = NODATA
    return regrid_array(data, src_lat, src_lon, dst_lat, dst_lon, "area_mean")


def test_area_mean_ignores_masked_pixels():
    # 4 of 25 masked -> clearly majority valid: kept, and the mean of the
    # valid pixels is 4.0, not dragged toward zero by the holes.
    out = _area_mean_case(invalid_count=4)
    assert out[0, 0] == pytest.approx(4.0)
    assert np.allclose(out[0, 1:], 4.0)
    assert np.allclose(out[1, :], 4.0)


def test_under_half_valid_becomes_nodata():
    # 21 of 25 masked -> clearly under 50% valid: the target cell is nodata,
    # while the fully-valid neighbours stay 4.0. (The exact 50% boundary is
    # left to GDAL's overlap weighting; this checks the rule fires.)
    out = _area_mean_case(invalid_count=21)
    assert out[0, 0] == NODATA
    assert np.allclose(out[0, 1:], 4.0)
    assert np.allclose(out[1, :], 4.0)


def test_unknown_method_raises():
    lat = _descending(0.075, 0.05, 2)
    lon = _ascending(0.025, 0.05, 2)
    with pytest.raises(ValueError):
        regrid_array(np.zeros((2, 2)), lat, lon, lat, lon, "cubic")


def test_file_wrapper_reads_fetch_format_netcdf(tmp_path):
    # Round-trip through a fetch_sources-format file: identity regrid onto a
    # matching 0.05 deg window returns the written values.
    from libs.fetch_sources import write_grid_nc

    bounds = {"n_lat": 0.075, "s_lat": 0.025, "w_lon": 0.025, "e_lon": 0.075}
    lat = [0.075, 0.025]
    lon = [0.025, 0.075]
    out_nc = tmp_path / "precip.nc"
    write_grid_nc(out_nc, {"precip": np.full((2, 2), 3.0)}, lat, lon, {})
    out = regrid(out_nc, "precip", "identity", bounds)
    assert out.shape == (2, 2)
    assert np.allclose(out, 3.0)


def test_param_regrid_covers_fetch_raw_params():
    # Guard against drift: the regrid mapping must cover exactly the CDI
    # inputs fetch_raw fetches.
    from fetch_raw import PARAMS
    assert set(PARAM_REGRID) == set(PARAMS)


def test_regrid_file_writes_all_variables_on_config_grid(tmp_path):
    # A raw "sm" (FLDAS) file at 0.1 deg with its three soil-moisture layers,
    # regridded onto a matching 0.05 deg config window: the output holds all
    # three variables on the config grid. Constant fields -> bilinear keeps
    # them constant.
    from libs.fetch_sources import write_grid_nc
    import netCDF4

    variables, _ = PARAM_REGRID["sm"]
    src_lat = [0.15, 0.05]          # 0.1 deg, descending
    src_lon = [0.05, 0.15, 0.25]
    raw = tmp_path / "sm_raw.nc"
    write_grid_nc(raw, {v: np.full((2, 3), 2.0) for v in variables},
                  src_lat, src_lon, {})
    bounds = {"n_lat": 0.125, "s_lat": 0.075, "w_lon": 0.075, "e_lon": 0.225}
    out = regrid_file(raw, "sm", bounds, tmp_path / "sm_grid.nc")
    with netCDF4.Dataset(out) as ds:
        for v in variables:
            arr = np.asarray(ds.variables[v][:])
            assert arr.shape == (2, 4)          # config 0.05 deg window
            assert np.allclose(arr, 2.0)


def test_assert_geographic_rejects_pixel_index_coordinates():
    # Pre-fix VIIRS cache had pixel-index coords (0.5..1199.5); regrid must
    # refuse them with an actionable error, not silently produce garbage (C4).
    from libs.regrid import _assert_geographic

    idx = np.arange(0.5, 1200.5)  # 0.5, 1.5, ... 1199.5
    with pytest.raises(ValueError):
        _assert_geographic(idx, idx, "evi2_legacy.nc")


def test_assert_geographic_accepts_real_degrees():
    from libs.regrid import _assert_geographic

    lat = np.array([-22.0, -22.05, -22.10])
    lon = np.array([14.0, 14.05, 14.10])
    _assert_geographic(lat, lon, "evi2_ok.nc")  # must not raise
