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


def test_available_months(tmp_path):
    nc = tmp_path / "ih.nc"
    _write_inhouse_nc(nc, "esi", 2015, 3, np.array([[0.1, 0.5], [0.9, 0.2]]))
    assert c.available_months(nc, "esi") == [(2015, 3)]
    assert c.available_months(nc, "spi") == []        # var absent
    assert c.available_months(tmp_path / "none.nc", "esi") == []  # file absent


def _write_admin_geojson(path):
    """Two admins, one per grid column, covering the 2×2 cell centres."""
    import json as _json

    def ring(w, e):
        return [[w, -25.975], [e, -25.975], [e, -26.075],
                [w, -26.075], [w, -25.975]]

    def feat(aid, w, e):
        return {
            "type": "Feature",
            "properties": {"administration_id": aid},
            "geometry": {"type": "Polygon", "coordinates": [ring(w, e)]},
        }

    fc = {"type": "FeatureCollection", "features": [
        feat(1, 30.975, 31.025),
        feat(2, 31.025, 31.075),
    ]}
    path.write_text(_json.dumps(fc))


def test_aggregate_inkhundla_matches_hub_reducer(tmp_path):
    geo = tmp_path / "admin.geojson"
    _write_admin_geojson(geo)
    arr = np.array([[0.1, 0.5], [0.9, 0.25]])    # cols -> admin 1 / admin 2
    reducer = c._load_reducer()
    by_admin = c.aggregate_inkhundla(arr, LATS, LONS, str(geo), reducer)
    # admin 1: cells 0.1,0.9 -> (0.1+0.5)*0.5=0.30 -> D0 (1)
    # admin 2: cells 0.5,0.25 -> (0.25+0.375)*0.5=0.3125 -> Normal (0)
    assert by_admin == {1: 1, 2: 0}


def test_compare_inkhundla_counts():
    ih = {1: 2, 2: 0, 3: 5, 4: None}
    nd = {1: 2, 2: 1, 3: 0, 4: 2}
    total, same, within, worse, rows = c.compare_inkhundla(ih, nd)
    assert total == 3                 # admin 4 excluded (None)
    assert same == 1                  # admin 1 (2==2)
    assert within == 2                # admins 1 and 2 (|diff|<=1)
    assert worse == 1                 # admin 3 (|5-0|=5)
    assert (3, 0, 5) in rows          # (admin, ndmc, inhouse)


def test_inkhundla_verdict_relaxed_worse_threshold():
    # CDP-5 §4.2 relaxed: >=80% same AND <=1% more than one class apart.
    # (total, same, within, worse)
    ok = c._inkhundla_verdict((100, 90, 99, 1))      # worse 1% -> boundary
    assert ok["worse_than_one_pct"] == 1.0 and ok["pass"] is True
    bad = c._inkhundla_verdict((100, 90, 98, 2))     # worse 2% -> fail
    assert bad["worse_than_one_pct"] == 2.0 and bad["pass"] is False
    low = c._inkhundla_verdict((100, 70, 100, 0))    # same 70% -> fail
    assert low["pass"] is False


def test_run_with_inkhundla_writes_agreement_and_passes(tmp_path):
    ref = tmp_path / "ref"
    ref.mkdir()
    ih = tmp_path / "inhouse"
    ih.mkdir()
    geo = tmp_path / "admin.geojson"
    _write_admin_geojson(geo)
    arr = np.array([[0.1, 0.5], [0.9, 0.25]])
    _write_inhouse_nc(
        ih / "STEP_0100_ESI_pct_rank_Eswatini.nc", "esi", 2015, 3, arr
    )
    tif = ref / "era5_esi_1mn_2015-03-01.tif"
    _write_ndmc_tif(tif, arr * 100.0)            # identical -> perfect
    (ref / "manifest.json").write_text(json.dumps({
        "files": [{"param": "esi", "year": 2015, "month": 3,
                   "filename": tif.name}],
    }))
    out = tmp_path / "out"
    summary = c.run("Eswatini", (2015, 3), (2015, 3), ref, ih, out,
                    admin_topojson=str(geo))
    assert summary["level"] == "cell+inkhundla"
    ik = summary["per_param"]["esi"]["inkhundla"]
    assert ik["units"] == 2 and ik["same_class_pct"] == 100.0
    assert ik["worse_than_one"] == 0 and ik["pass"] is True
    assert summary["pass"] is True
    assert (out / "inkhundla_agreement.csv").exists()


def test_weight_zero_input_is_reported_but_not_gated(tmp_path):
    # ESI (gated) matches perfectly; EVI2 is anti-correlated (would fail the
    # cell gate) but carries weight 0 — it must not fail the overall verdict.
    ref = tmp_path / "ref"
    ref.mkdir()
    ih = tmp_path / "inhouse"
    ih.mkdir()
    arr = np.array([[0.1, 0.5], [0.9, 0.25]])
    _write_inhouse_nc(ih / "STEP_0100_ESI_pct_rank_Eswatini.nc",
                      "esi", 2015, 3, arr)
    _write_inhouse_nc(ih / "STEP_0100_EVI2_pct_rank_Eswatini.nc",
                      "evi2", 2015, 3, arr)
    esi_tif = ref / "era5_esi_1mn_2015-03-01.tif"
    evi2_tif = ref / "evi2_1mn_2015-03-01.tif"
    _write_ndmc_tif(esi_tif, arr * 100.0)            # r = 1
    _write_ndmc_tif(evi2_tif, (1.0 - arr) * 100.0)   # r = -1 -> would fail
    (ref / "manifest.json").write_text(json.dumps({"files": [
        {"param": "esi", "year": 2015, "month": 3, "filename": esi_tif.name},
        {"param": "evi2", "year": 2015, "month": 3, "filename": evi2_tif.name},
    ]}))
    out = tmp_path / "out"
    weights = {"esi": 0.5, "evi2": 0.0, "spi": 0.5, "sm": 0.0}
    summary = c.run("Eswatini", (2015, 3), (2015, 3), ref, ih, out,
                    weights=weights)
    assert summary["per_param"]["evi2"]["cell_pass"] is False
    assert summary["per_param"]["evi2"]["gated"] is False
    assert summary["per_param"]["evi2"]["weight"] == 0.0
    assert summary["per_param"]["esi"]["gated"] is True
    assert summary["pass"] is True          # evi2's failure does not gate


def test_common_cdi_months(tmp_path):
    ih = tmp_path / "ih"
    nd = tmp_path / "nd"
    ih.mkdir()
    nd.mkdir()
    for d, months in ((ih, ["202508", "202509"]), (nd, ["202509", "202510"])):
        for ym in months:
            (d / f"STEP_0303_CDI_pct_rank_Eswatini_{ym}.tif").write_text("x")
    assert c.common_cdi_months(ih, nd, "Eswatini") == ["202509"]


def test_compare_cdi_files_identical_passes(tmp_path):
    geo = tmp_path / "admin.geojson"
    _write_admin_geojson(geo)
    arr = np.array([[0.1, 0.5], [0.9, 0.25]])    # 0–1 CDI percentiles
    ih = tmp_path / "ih.tif"
    nd = tmp_path / "nd.tif"
    _write_ndmc_tif(ih, arr)
    _write_ndmc_tif(nd, arr.copy())
    res = c.compare_cdi_files(ih, nd, str(geo))
    assert res["inkhundla"]["same_class_pct"] == 100.0
    assert res["inkhundla"]["mismatches"] == []
    assert res["pass"] is True
    assert res["cell"]["r"] == pytest.approx(1.0)
    assert res["inhouse_dist"] == res["reference_dist"]


def test_compare_cdi_files_divergent_fails(tmp_path):
    geo = tmp_path / "admin.geojson"
    _write_admin_geojson(geo)
    ih = tmp_path / "ih.tif"
    nd = tmp_path / "nd.tif"
    _write_ndmc_tif(ih, np.array([[0.01, 0.01], [0.01, 0.01]]))   # all D4
    _write_ndmc_tif(nd, np.array([[0.9, 0.9], [0.9, 0.9]]))       # all Normal
    res = c.compare_cdi_files(ih, nd, str(geo))
    assert res["inkhundla"]["same_class_pct"] == 0.0
    assert res["pass"] is False
    assert len(res["inkhundla"]["mismatches"]) == 2       # both admins differ


def test_compare_cdi_files_no_topojson_uses_cell(tmp_path):
    arr = np.array([[0.1, 0.5], [0.9, 0.25]])
    ih = tmp_path / "ih.tif"
    nd = tmp_path / "nd.tif"
    _write_ndmc_tif(ih, arr)
    _write_ndmc_tif(nd, arr.copy())
    res = c.compare_cdi_files(ih, nd)             # no admin -> cell fallback
    assert "inkhundla" not in res
    assert res["cell"]["same_class_pct"] == 100.0
    assert res["pass"] is True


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
