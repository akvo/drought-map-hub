# -*- coding: utf-8 -*-
"""Unit tests for CDP-1 raw fetch (§9 Unit row).

Covers the pure logic (month-gap detection at start/middle/end, bbox padding,
antimeridian split, VIIRS sensor-by-date, output paths) and the thin network
seams with HTTP mocked by monkeypatching `requests` (§9). The atomic-write
"no partial file on failure" case mocks `netCDF4` so it needs no heavy deps.

No real network, no credentials, no numpy/rasterio/netCDF4 required.
"""
import os
import sys
import types

import pytest

CDI_SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if CDI_SCRIPTS not in sys.path:
    sys.path.insert(0, CDI_SCRIPTS)

from libs import fetch_sources as fs  # noqa: E402
from libs.fetch_sources import Bounds  # noqa: E402

ESWATINI = Bounds(n_lat=-25.675, s_lat=-27.825, w_lon=30.675, e_lon=32.825)


# --- month range + gap detection -------------------------------------------

def test_month_range_wraps_year_and_is_inclusive():
    assert fs.month_range("2022-11", "2023-02") == [
        (2022, 11), (2022, 12), (2023, 1), (2023, 2)]


def test_month_range_rejects_reversed_and_bad_month():
    with pytest.raises(ValueError):
        fs.month_range("2023-05", "2023-01")
    with pytest.raises(ValueError):
        fs.month_range("2023-00", "2023-05")


def test_missing_months_detects_gaps_at_start_middle_end(tmp_path):
    months = [(2020, m) for m in range(1, 7)]  # Jan..Jun
    # Present: Feb, Mar, May -> gaps at start (Jan), middle (Apr), end (Jun)
    for y, m in [(2020, 2), (2020, 3), (2020, 5)]:
        p = fs.output_path(tmp_path, "spi", "x", y, m)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("data")
    missing = fs.missing_months(tmp_path, "spi", "x", months)
    assert missing == [(2020, 1), (2020, 4), (2020, 6)]


def test_missing_months_treats_empty_file_as_absent(tmp_path):
    p = fs.output_path(tmp_path, "spi", "x", 2020, 1)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("")  # zero bytes => not done
    assert fs.missing_months(tmp_path, "spi", "x", [(2020, 1)]) == [(2020, 1)]


def test_missing_months_evi2_needs_both_overlap_sensors(tmp_path):
    # 2020-06 is in the overlap => needs BOTH sensors present to be "done".
    only_primary = fs.output_path(tmp_path, "evi2", "x", 2020, 6, "VNP13A3")
    only_primary.parent.mkdir(parents=True, exist_ok=True)
    only_primary.write_text("data")
    assert fs.missing_months(tmp_path, "evi2", "x", [(2020, 6)]) == [(2020, 6)]
    fs.output_path(tmp_path, "evi2", "x", 2020, 6, "VJ113A3").write_text("data")
    assert fs.missing_months(tmp_path, "evi2", "x", [(2020, 6)]) == []


# --- bbox padding + antimeridian --------------------------------------------

def test_bbox_padding_expands_every_side():
    p = ESWATINI.padded()
    assert (p.n_lat, p.s_lat, p.w_lon, p.e_lon) == (
        -25.175, -28.325, 30.175, 33.325)


def test_non_crossing_box_is_unchanged_by_split():
    assert not ESWATINI.crosses_antimeridian()
    assert ESWATINI.split() == [ESWATINI]


def test_antimeridian_box_splits_into_two():
    fiji = Bounds(n_lat=-12.0, s_lat=-21.0, w_lon=177.0, e_lon=-178.0)
    assert fiji.crosses_antimeridian()
    west, east = fiji.split()
    assert west.w_lon == 177.0 and west.e_lon == 180.0
    assert east.w_lon == -180.0 and east.e_lon == -178.0


# --- VIIRS sensor selection by date (D-4) -----------------------------------

@pytest.mark.parametrize("ym,expected", [
    ((2015, 6), ["VNP13A3"]),                 # before the overlap
    ((2018, 1), ["VNP13A3", "VJ113A3"]),      # overlap start
    ((2026, 10), ["VNP13A3", "VJ113A3"]),     # cutover month, still both
    ((2026, 11), ["VJ113A3"]),                # after cutover
    ((2030, 1), ["VJ113A3"]),
])
def test_viirs_sensor_selection(ym, expected):
    assert fs.viirs_sensors_for(*ym) == expected


def test_output_path_adds_sensor_suffix(tmp_path):
    assert fs.output_path(tmp_path, "spi", "eswatini", 2016, 2).name == \
        "spi_eswatini_201602.nc"
    assert fs.output_path(tmp_path, "evi2", "eswatini", 2020, 6, "VJ113A3").name \
        == "evi2_eswatini_202006_VJ113A3.nc"


# --- atomic write: no partial file on failure (netCDF4 mocked) --------------

def _fake_netcdf4(raises: bool):
    mod = types.ModuleType("netCDF4")

    class _Dataset:
        def __init__(self, *_a, **_k):
            if raises:
                raise OSError("not a valid NetCDF file")

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    mod.Dataset = _Dataset
    return mod


def test_finalize_atomic_removes_tmp_when_validation_fails(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "netCDF4", _fake_netcdf4(raises=True))
    tmp = tmp_path / "x.nc.tmp"
    out = tmp_path / "x.nc"
    tmp.write_text("garbage")
    with pytest.raises(OSError):
        fs.finalize_atomic(tmp, out)
    assert not tmp.exists(), "bad tmp must be removed"
    assert not out.exists(), "no partial output must be left"


def test_finalize_atomic_renames_when_valid(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "netCDF4", _fake_netcdf4(raises=False))
    tmp = tmp_path / "x.nc.tmp"
    out = tmp_path / "x.nc"
    tmp.write_text("ok")
    assert fs.finalize_atomic(tmp, out) == out
    assert out.exists() and not tmp.exists()


# --- host allow-list + HTTP seams (requests mocked) -------------------------

def test_check_host_rejects_unknown_and_accepts_known():
    with pytest.raises(SystemExit):
        fs._check_host("https://evil.example.com/data.h5")
    # A configured host passes (CHIRPS default host).
    fs._check_host("https://data.chc.ucsb.edu/products/whatever.cog")


class _Resp:
    def __init__(self, *, json_data=None, url="https://cmr.earthdata.nasa.gov/x",
                 chunks=(b"abc",)):
        self._json = json_data or {}
        self.url = url
        self._chunks = chunks

    def json(self):
        return self._json

    def raise_for_status(self):
        pass

    def iter_content(self, chunk_size=0):
        return iter(self._chunks)


def test_cmr_granules_returns_all_h5_links(monkeypatch):
    # Two tiles cover the bbox -> one .h5 URL per granule (the .xml links and
    # any later links in each entry are ignored once the .h5 is found).
    feed = {"feed": {"entry": [
        {"links": [
            {"href": "https://data.lpdaac.earthdatacloud.nasa.gov/a.xml"},
            {"href": "https://data.lpdaac.earthdatacloud.nasa.gov/h19v11.h5"},
        ]},
        {"links": [
            {"href": "https://data.lpdaac.earthdatacloud.nasa.gov/h20v11.h5"},
        ]},
    ]}}
    monkeypatch.setattr(fs, "source_env", lambda k: "https://cmr/g.json")
    import requests
    monkeypatch.setattr(requests, "get", lambda *a, **k: _Resp(json_data=feed))
    urls = fs._cmr_granules("VNP13A3", 2020, 6, ESWATINI)
    assert [u.rsplit("/", 1)[-1] for u in urls] == ["h19v11.h5", "h20v11.h5"]


def test_cmr_granules_raises_when_no_granule(monkeypatch):
    import requests
    empty = {"feed": {"entry": []}}
    monkeypatch.setattr(requests, "get",
                        lambda *a, **k: _Resp(json_data=empty))
    with pytest.raises(fs.SourceNotAvailable):
        fs._cmr_granules("VNP13A3", 2020, 6, ESWATINI)


def test_cmr_granules_paginates_past_a_full_page(monkeypatch):
    # A full first page (100 granules) must not stop the search: the second
    # (short) page is fetched too, so all 102 tiles are returned, not 100.
    full = {"feed": {"entry": [
        {"links": [{"href":
         f"https://data.lpdaac.earthdatacloud.nasa.gov/t{i}.h5"}]}
        for i in range(100)]}}
    short = {"feed": {"entry": [
        {"links": [{"href": "https://data.lpdaac.earthdatacloud.nasa.gov/a.h5"}]},
        {"links": [{"href": "https://data.lpdaac.earthdatacloud.nasa.gov/b.h5"}]},
    ]}}
    pages = [full, short]
    calls = {"n": 0}

    def fake_get(*a, **k):
        page = pages[min(calls["n"], len(pages) - 1)]
        calls["n"] += 1
        return _Resp(json_data=page)

    monkeypatch.setattr(fs, "source_env", lambda k: "https://cmr/g.json")
    import requests
    monkeypatch.setattr(requests, "get", fake_get)
    urls = fs._cmr_granules("VNP13A3", 2020, 6, ESWATINI)
    assert len(urls) == 102 and calls["n"] == 2


def test_earthdata_download_refuses_offlist_redirect(tmp_path, monkeypatch):
    monkeypatch.setenv("EARTHDATA_USERNAME", "u")
    monkeypatch.setenv("EARTHDATA_PASSWORD", "p")

    class _Sess:
        auth = None

        def get(self, *a, **k):
            return _Resp(url="https://evil.example.com/redirected.h5")

    import requests
    monkeypatch.setattr(requests, "Session", lambda: _Sess())
    with pytest.raises(SystemExit):
        fs._earthdata_download("https://data.lpdaac.earthdatacloud.nasa.gov/g.h5",
                               tmp_path / "out.h5")


def test_earthdata_download_writes_bytes_on_allowed_host(tmp_path, monkeypatch):
    monkeypatch.setenv("EARTHDATA_USERNAME", "u")
    monkeypatch.setenv("EARTHDATA_PASSWORD", "p")

    class _Sess:
        auth = None

        def get(self, *a, **k):
            return _Resp(url="https://data.lpdaac.earthdatacloud.nasa.gov/g.h5",
                         chunks=(b"he", b"llo"))

    import requests
    monkeypatch.setattr(requests, "Session", lambda: _Sess())
    out = tmp_path / "out.h5"
    fs._earthdata_download("https://data.lpdaac.earthdatacloud.nasa.gov/g.h5", out)
    assert out.read_bytes() == b"hello"


def test_pick_evi2_subdataset_matches_field_not_grid():
    subs = [
        'HDF5:"f.h5"://HDFEOS/GRIDS/VIIRS_Grid_monthly_VI_1km/'
        'Data Fields/1 km monthly NDVI',
        'HDF5:"f.h5"://HDFEOS/GRIDS/VIIRS_Grid_monthly_VI_1km/'
        'Data Fields/1 km monthly EVI2',
        'HDF5:"f.h5"://HDFEOS/GRIDS/VIIRS_Grid_monthly_VI_1km/'
        'Data Fields/1 km monthly pixel reliability',
    ]
    assert fs._pick_evi2_subdataset(subs).endswith("1 km monthly EVI2")


def test_pick_evi2_subdataset_raises_when_absent():
    with pytest.raises(RuntimeError):
        fs._pick_evi2_subdataset(['HDF5:"f.h5"://x/Data Fields/1 km monthly NDVI'])


def test_pick_reliability_subdataset_matches_underscored_path():
    # Real granules expose subdataset PATHS with underscores, not spaces — the
    # form that broke the space-only matcher and killed every evi2 month.
    subs = [
        'HDF5:/x/f.h5://HDFEOS/GRIDS/VIIRS_Grid_monthly_VI_1km/'
        'Data_Fields/1_km_monthly_EVI2',
        'HDF5:/x/f.h5://HDFEOS/GRIDS/VIIRS_Grid_monthly_VI_1km/'
        'Data_Fields/1_km_monthly_pixel_reliability',
    ]
    assert fs._pick_reliability_subdataset(subs).endswith(
        "1_km_monthly_pixel_reliability")


def test_pick_reliability_subdataset_none_when_absent():
    # No reliability layer -> None, so the caller skips QC masking instead of
    # dropping the whole month.
    assert fs._pick_reliability_subdataset(
        ['HDF5:"f.h5"://x/Data_Fields/1_km_monthly_EVI2']) is None


def test_parse_viirs_tile_reads_hv_from_granule_name():
    name = "VNP13A3.A2025001.h19v11.002.2025040000000.h5"
    assert fs._parse_viirs_tile(name) == (19, 11)


def test_parse_viirs_tile_raises_without_tile_id():
    with pytest.raises(RuntimeError):
        fs._parse_viirs_tile("VNP13A3.A2025001.002.h5")


def test_mosaic_single_tile_georeferences_onto_bbox():
    # A synthetic constant h19v11 tile (southern Africa), mosaicked onto a bbox
    # that sits fully inside the tile, comes back on the bbox's 1/120° lat/lon
    # grid with the value preserved (OQ-3). Pre-fix fetch_viirs wrote pixel
    # indices (0.5…n); here the coordinates are real degrees.
    import numpy as np

    bbox = fs.Bounds(n_lat=-22.0, s_lat=-26.0, w_lon=14.0, e_lon=18.0)
    tile = np.full((240, 240), 500.0)
    data, lat, lon = fs._mosaic_sinusoidal_tiles([(tile, 19, 11)], bbox,
                                                 nodata=-9999.0)
    assert data.shape == (480, 480)                    # 4° / (1/120°)
    assert 14.0 < lon[0] < 18.0 and lon[0] < lon[-1]   # W -> E, inside bbox
    assert -26.0 < lat[-1] < -22.0 and lat[0] > lat[-1]  # N -> S, inside bbox
    valid = data[data != -9999.0]
    assert valid.size and np.allclose(valid, 500.0)    # value preserved


def test_mosaic_ignores_tiles_outside_the_bbox():
    # A second tile from the far side of the globe (h05v05) must not corrupt
    # the mosaic: it reprojects to all-nodata over this bbox, so the covering
    # tile's values stand.
    import numpy as np

    bbox = fs.Bounds(n_lat=-22.0, s_lat=-26.0, w_lon=14.0, e_lon=18.0)
    here = np.full((240, 240), 500.0)
    elsewhere = np.full((240, 240), 999.0)
    data, _, _ = fs._mosaic_sinusoidal_tiles(
        [(here, 19, 11), (elsewhere, 5, 5)], bbox, nodata=-9999.0)
    valid = data[data != -9999.0]
    assert valid.size and np.allclose(valid, 500.0)    # 999 never appears
    assert not (data == 999.0).any()


def test_mosaic_crossing_builds_a_continuous_0_360_axis():
    # A crossing (Fiji-ish) bbox: the mosaic runs on one continuous 0-360 lon
    # axis, regular across 180, and a tile covering the EAST side (negative
    # longitude) is placed past 180 by the +360-shifted reproject (OQ-3/CDP-2).
    import numpy as np
    from math import radians, cos, floor

    bbox = fs.Bounds(n_lat=-12.0, s_lat=-21.0, w_lon=176.5, e_lon=-177.5)
    # (h, v) of a point on the east side (lon -179, lat -17), via the same
    # sinusoidal forward the mosaic inverts.
    lon_t, lat_t = -179.0, -17.0
    x = fs._SINU_R * radians(lon_t) * cos(radians(lat_t))
    y = fs._SINU_R * radians(lat_t)
    h = int(floor((x - fs._SINU_X0) / fs._SINU_TILE_M))
    v = int(floor((fs._SINU_Y0 - y) / fs._SINU_TILE_M))
    tile = np.full((240, 240), 500.0)
    data, lat, lon = fs._mosaic_sinusoidal_tiles(
        [(tile, h, v)], bbox, nodata=-9999.0)
    lon = np.asarray(lon)
    steps = np.diff(lon)
    assert np.allclose(steps, steps[0])        # regular across the seam
    assert (lon > 180.0).any()                 # continuous past 180
    assert lon[0] > 176.0 and lon[-1] < 183.0  # spans w_lon .. e_lon+360
    assert (data != -9999.0).any()             # the east tile landed past 180


def test_stitch_lon_joins_halves_onto_continuous_axis(tmp_path):
    import numpy as np
    import netCDF4

    west, east, out = tmp_path / "w.nc", tmp_path / "e.nc", tmp_path / "o.nc"
    lat = [-12.0, -12.1]
    fs.write_grid_nc(west, {"v": np.array([[1.0, 2.0], [3.0, 4.0]])},
                     lat, [179.85, 179.95], {})
    fs.write_grid_nc(east, {"v": np.array([[5.0, 6.0], [7.0, 8.0]])},
                     lat, [-179.95, -179.85], {})
    fs._stitch_lon(west, east, out)
    with netCDF4.Dataset(out) as ds:
        lon = np.asarray(ds.variables["lon"][:])
        v = np.asarray(ds.variables["v"][:])
    # East lons shift +360 (180.05, 180.15): continuous, regular 0.1 step.
    assert np.allclose(lon, [179.85, 179.95, 180.05, 180.15])
    assert np.allclose(np.diff(lon), 0.1)
    assert np.allclose(v, [[1, 2, 5, 6], [3, 4, 7, 8]])


def test_stitch_lon_rejects_mismatched_lat(tmp_path):
    import numpy as np

    west, east, out = tmp_path / "w.nc", tmp_path / "e.nc", tmp_path / "o.nc"
    fs.write_grid_nc(west, {"v": np.array([[1.0, 2.0]])},
                     [-12.0], [179.9, 179.95], {})
    fs.write_grid_nc(east, {"v": np.array([[5.0], [6.0]])},
                     [-12.0, -12.1], [-179.9], {})
    with pytest.raises(ValueError):
        fs._stitch_lon(west, east, out)


def test_earthdata_download_accepts_cloudfront_redirect(tmp_path, monkeypatch):
    # LP DAAC redirects the granule to its CloudFront CDN after URS auth.
    monkeypatch.setenv("EARTHDATA_USERNAME", "u")
    monkeypatch.setenv("EARTHDATA_PASSWORD", "p")

    class _Sess:
        auth = None

        def get(self, *a, **k):
            return _Resp(url="https://d1nklfio7vscoe.cloudfront.net/g.h5",
                         chunks=(b"he", b"llo"))

    import requests
    monkeypatch.setattr(requests, "Session", lambda: _Sess())
    out = tmp_path / "out.h5"
    fs._earthdata_download("https://data.lpdaac.earthdatacloud.nasa.gov/g.h5", out)
    assert out.read_bytes() == b"hello"


# --- fetch_raw ESI year-batching (D-3: one CDS request per year) ------------

def test_run_esi_batches_one_request_per_year(monkeypatch):
    import fetch_raw as fr

    calls = []

    def fake_year(year, months, bounds, raw_dir, region):
        calls.append((year, sorted(months)))
        return [fr.Path(f"esi_x_{year}{m:02d}.nc") for m in sorted(months)]

    monkeypatch.setattr(fr, "fetch_era5land_year", fake_year)
    monkeypatch.setattr(fr, "BOUNDS", None, raising=False)
    monkeypatch.setattr(fr, "REGION", "x", raising=False)

    todo = [(2024, 11), (2024, 12), (2025, 1), (2025, 2)]
    failures = fr._run_esi(todo)

    assert calls == [(2024, [11, 12]), (2025, [1, 2])]
    assert failures == []


def test_run_per_month_skips_not_available(monkeypatch):
    # A not-yet-published month is a warned skip, not a failure (exit 0).
    import fetch_raw as fr

    def not_published(y, m, bounds, out, sensor=None):
        raise fs.SourceNotAvailable("nope")

    monkeypatch.setitem(fr.PROVIDERS, "chirps", not_published)
    monkeypatch.setattr(fr, "BOUNDS", None, raising=False)
    monkeypatch.setattr(fr, "REGION", "x", raising=False)

    failures = fr._run_per_month("spi", [(2026, 11), (2026, 12)])
    assert failures == []
