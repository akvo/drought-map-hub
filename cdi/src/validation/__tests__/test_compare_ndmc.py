import json

import numpy as np
import pytest

from .. import compare_ndmc as c

# Two-cell-square grid used across the reader/alignment tests.
LATS = np.array([-26.00, -26.05])      # north -> south (descending)
LONS = np.array([31.00, 31.05])        # west -> east (ascending)
STEP = 0.05


def test_dclass_at_exact_cutoffs():
    v = np.array([0.02, 0.05, 0.10, 0.20, 0.30, 0.301, 0.9])
    assert list(c.dclass_arr(v)) == [5, 4, 3, 2, 1, 0, 0]


def test_compare_identical_is_perfect():
    a = np.array([[0.1, 0.5], [0.9, 0.25]])
    m = c.compare(a, a.copy())
    assert m.r == pytest.approx(1.0)
    assert m.bias_pp == pytest.approx(0.0)
    assert m.rmse_pp == pytest.approx(0.0)
    assert m.same_class_pct == 100.0 and m.within_one_pct == 100.0


def test_compare_known_shift_bias_and_rmse():
    a = np.array([0.30, 0.40, 0.50, 0.60])
    b = a - 0.10                    # in-house is +0.10 above NDMC
    m = c.compare(a, b)
    assert m.bias_pp == pytest.approx(10.0)
    assert m.rmse_pp == pytest.approx(10.0)


def test_compare_excludes_nodata_on_either_side():
    a = np.array([0.1, np.nan, 0.3, 0.4])
    b = np.array([0.1, 0.2, np.nan, 0.4])
    m = c.compare(a, b)
    assert m.n == 2                 # only indices 0 and 3 valid on both


def test_compare_too_few_points_is_nan():
    m = c.compare(np.array([0.5]), np.array([0.5]))
    assert m.n == 1 and np.isnan(m.r)


def test_month_range_rollover():
    assert c.month_range((2012, 11), (2013, 1)) == [
        (2012, 11), (2012, 12), (2013, 1)
    ]


def _write_inhouse_nc(path, param, year, month, arr, missing=-9999.0):
    import netCDF4

    ds = netCDF4.Dataset(str(path), "w")
    ds.createDimension("time", 1)
    ds.createDimension("latitude", len(LATS))
    ds.createDimension("longitude", len(LONS))
    ds.createVariable("latitude", "f8", ("latitude",))[:] = LATS
    ds.createVariable("longitude", "f8", ("longitude",))[:] = LONS
    tvar = ds.createVariable("time", "f8", ("time",))
    tvar[:] = [(c.date(year, month, 1) - c.EPOCH).days]
    v = ds.createVariable(
        f"{param}_pct_rank", "f4", ("time", "latitude", "longitude")
    )
    v.missing_value = missing
    v[0] = arr.astype("float32")
    ds.close()


def _write_ndmc_tif(path, arr_0_100):
    import rasterio
    from rasterio.transform import from_origin

    transform = from_origin(
        LONS[0] - STEP / 2, LATS[0] + STEP / 2, STEP, STEP
    )
    with rasterio.open(
        str(path), "w", driver="GTiff", height=len(LATS), width=len(LONS),
        count=1, dtype="float64", crs="EPSG:4326", transform=transform,
    ) as dst:
        dst.write(arr_0_100, 1)


def test_read_inhouse_slices_month_and_masks_nodata(tmp_path):
    arr = np.array([[0.1, 0.5], [-9999.0, 0.25]])
    nc = tmp_path / "ih.nc"
    _write_inhouse_nc(nc, "esi", 2015, 3, arr)
    got = c.read_inhouse(nc, "esi", 2015, 3)
    assert got is not None
    out, lats, lons = got
    assert np.isnan(out[1, 0])              # missing_value -> NaN
    assert out[0, 0] == pytest.approx(0.1)
    assert c.read_inhouse(nc, "esi", 2020, 1) is None   # month absent


def test_read_ndmc_samples_onto_inhouse_grid(tmp_path):
    ndmc_0_100 = np.array([[10.0, 50.0], [-1.0, 25.0]])
    tif = tmp_path / "era5_esi_1mn_2015-03-01.tif"
    _write_ndmc_tif(tif, ndmc_0_100)
    manifest = {"files": [{
        "param": "esi", "year": 2015, "month": 3, "filename": tif.name,
    }]}
    out = c.read_ndmc_on_grid(
        tmp_path, manifest, "esi", 2015, 3, LATS, LONS
    )
    assert out[0, 0] == pytest.approx(0.10)     # 10/100
    assert out[0, 1] == pytest.approx(0.50)
    assert np.isnan(out[1, 0])                  # negative -> NaN
    assert out[1, 1] == pytest.approx(0.25)


def test_read_ndmc_missing_month_returns_none(tmp_path):
    out = c.read_ndmc_on_grid(
        tmp_path, {"files": []}, "esi", 2015, 3, LATS, LONS
    )
    assert out is None


def test_run_end_to_end_pass(tmp_path):
    ref = tmp_path / "ref"
    ref.mkdir()
    ih = tmp_path / "inhouse"
    ih.mkdir()
    arr = np.array([[0.1, 0.5], [0.9, 0.25]])
    _write_inhouse_nc(
        ih / "STEP_0100_ESI_pct_rank_Eswatini.nc", "esi", 2015, 3, arr
    )
    tif = ref / "era5_esi_1mn_2015-03-01.tif"
    _write_ndmc_tif(tif, arr * 100.0)           # identical -> r = 1
    (ref / "manifest.json").write_text(json.dumps({
        "generated_at": "2026-06-02T00:00:00+00:00",
        "files": [{"param": "esi", "year": 2015, "month": 3,
                   "filename": tif.name}],
    }))
    out = tmp_path / "out"
    summary = c.run("Eswatini", (2015, 3), (2015, 3), ref, ih, out)
    assert summary["pass"] is True
    assert summary["per_param"]["esi"]["median_r"] == pytest.approx(1.0)
    assert (out / "metrics.csv").exists()
    assert (out / "report.md").exists()
    assert (out / "summary.json").exists()
