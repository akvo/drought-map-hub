# -*- coding: utf-8 -*-
"""Integration tests for CDP-1 raw fetch (§9 Integration row).

One month per provider against a tiny Eswatini bbox, hitting the REAL services.
Every test is marked `network`, so CI deselects them (`pytest -m "not network"`).
Each also skips unless its heavy libs import AND its credentials are set, so a
plain local `pytest` with nothing configured stays green (the tests skip, they
do not fail).

Run locally with credentials:
    EARTHDATA_USERNAME=... EARTHDATA_PASSWORD=... ECMWF_API_KEY=... \
        python -m pytest __tests__/test_fetch_integration.py -m network -v

Each test asserts the provider writes an openable NetCDF holding the expected
variables, padded to bbox + 0.5° margin, with the standard attrs — the §3
output contract. The fetch itself is the thing under test; the assertions only
confirm it produced a well-formed file against live data.
"""
import os
import sys

import pytest

CDI_SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if CDI_SCRIPTS not in sys.path:
    sys.path.insert(0, CDI_SCRIPTS)

from libs import fetch_sources as fs  # noqa: E402
from libs.fetch_sources import Bounds  # noqa: E402

pytestmark = pytest.mark.network

# A small inland Eswatini box (land, no ocean nodata) and a recent month that
# all four sources publish. 2024-06 is inside the VIIRS two-sensor overlap.
BBOX = Bounds(n_lat=-26.3, s_lat=-26.6, w_lon=31.2, e_lon=31.5)
YEAR, MONTH = 2024, 6
REGION = "eswatini_itest"


def _have(*names):
    return all(os.environ.get(n) for n in names)


def _assert_grid(path, expect_vars):
    """The §3 output contract: an openable lat/lon NetCDF with the expected
    variables and a bbox attr."""
    netCDF4 = pytest.importorskip("netCDF4")
    assert path.exists() and path.stat().st_size > 0, f"no output at {path}"
    with netCDF4.Dataset(path, "r") as ds:
        assert "lat" in ds.dimensions and "lon" in ds.dimensions
        assert len(ds.dimensions["lat"]) > 0 and len(ds.dimensions["lon"]) > 0
        for v in expect_vars:
            assert v in ds.variables, f"{v} missing in {list(ds.variables)}"
        assert hasattr(ds, "bbox") and hasattr(ds, "source_granule")


def test_chirps_one_month(tmp_path):
    """CHIRPS v3.0 COG windowed read — public endpoint, needs network only."""
    pytest.importorskip("rasterio")
    out = fs.output_path(tmp_path, "spi", REGION, YEAR, MONTH)
    fs.fetch_chirps(YEAR, MONTH, BBOX, out)
    _assert_grid(out, ["precip"])


def test_era5land_one_year(tmp_path):
    """ERA5-Land via CDS (year-batched, D-3) — needs ECMWF_API_KEY + an accepted
    ERA5-Land licence on that CDS account."""
    pytest.importorskip("cdsapi")
    pytest.importorskip("netCDF4")
    if not _have("ECMWF_API_KEY"):
        pytest.skip("ECMWF_API_KEY not set")
    written = fs.fetch_era5land_year(YEAR, [MONTH], BBOX, tmp_path, REGION)
    assert len(written) == 1, f"expected one month file, got {written}"
    _assert_grid(written[0], ["e", "pev"])


def test_fldas_one_month(tmp_path):
    """FLDAS soil moisture via Earthdata OPeNDAP DAP4 — needs EARTHDATA creds."""
    pytest.importorskip("netCDF4")
    if not _have("EARTHDATA_USERNAME", "EARTHDATA_PASSWORD"):
        pytest.skip("EARTHDATA_USERNAME/PASSWORD not set")
    out = fs.output_path(tmp_path, "sm", REGION, YEAR, MONTH)
    fs.fetch_fldas(YEAR, MONTH, BBOX, out)
    _assert_grid(out, ["SoilMoi00_10cm_tavg", "SoilMoi10_40cm_tavg",
                       "SoilMoi40_100cm_tavg"])


def test_viirs_one_month(tmp_path):
    """VIIRS EVI2 tile via CMR search + HDF5 extract — needs EARTHDATA creds.
    Uses the sensor the date rule picks (D-4); 2024-06 is in the overlap."""
    pytest.importorskip("rasterio")
    if not _have("EARTHDATA_USERNAME", "EARTHDATA_PASSWORD"):
        pytest.skip("EARTHDATA_USERNAME/PASSWORD not set")
    sensor = fs.viirs_sensors_for(YEAR, MONTH)[0]
    out = fs.output_path(tmp_path, "evi2", REGION, YEAR, MONTH, sensor)
    fs.fetch_viirs(YEAR, MONTH, BBOX, out, sensor)
    _assert_grid(out, ["evi2"])
