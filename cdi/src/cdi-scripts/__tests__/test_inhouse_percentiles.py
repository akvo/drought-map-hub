# -*- coding: utf-8 -*-
"""Integration test for the in-house chain CDP-3 -> CDP-4 (CDP-6 wiring).

Drives synthetic CDP-2 regrid files through the real derive_indices.py and
STEP_0110 and asserts the STEP_0100 percentile contract STEP_0301 reads:
output_data/STEP_0100_{LABEL}_pct_rank_{region}.nc, variable {param}_pct_rank,
dims (time, latitude, longitude), 0-1 scale. No network; module data dirs are
redirected to a temp tree.
"""
import os
import sys

import numpy as np
import netCDF4
import pytest

CDI_SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if CDI_SCRIPTS not in sys.path:
    sys.path.insert(0, CDI_SCRIPTS)

import derive_indices  # noqa: E402
import STEP_0110_compute_inhouse_percentiles as step_0110  # noqa: E402
from libs.config_reader import ConfigParser  # noqa: E402
from libs.fetch_sources import write_grid_nc  # noqa: E402

LAT = [0.0, -0.05]
LON = [0.0, 0.05, 0.10]
SHAPE = (len(LAT), len(LON))


def _grid(value):
    return np.full(SHAPE, float(value), dtype="float64")


@pytest.fixture
def chain(tmp_path, monkeypatch):
    regrid = tmp_path / "working_data" / "regrid"
    index = tmp_path / "working_data" / "index"
    baseline = tmp_path / "working_data" / "baseline"
    monkeypatch.setattr(derive_indices, "REGRID_DIR", regrid)
    monkeypatch.setattr(derive_indices, "INDEX_DIR", index)
    monkeypatch.setattr(step_0110, "INDEX_DIR", index)
    monkeypatch.setattr(step_0110, "BASELINE_DIR", baseline)

    work = tmp_path / "a" / "b"
    work.mkdir(parents=True)
    (tmp_path / "output_data").mkdir()
    monkeypatch.chdir(work)
    # output_dir in the committed config is relative (../../output_data/).
    monkeypatch.setattr(step_0110.ConfigParser, "get",
                        _patched_get(step_0110.ConfigParser.get), raising=True)

    region_name = ConfigParser().get("region_name")
    region = region_name.strip().lower().replace(" ", "_")

    def write_regrid(param, year, month, variables, sensor=None):
        # raw/index/regrid caches use the slug; the STEP_0100 output uses the
        # raw region_name (the contract STEP_0301 reads).
        stem = f"{param}_{region}_{year}{month:02d}"
        if sensor:
            stem += f"_{sensor}"
        write_grid_nc(regrid / param.upper() / f"{stem}.nc",
                      variables, LAT, LON, {"regrid_method": "test"})

    return type("Chain", (), {
        "region": region, "region_name": region_name,
        "write_regrid": staticmethod(write_regrid),
        "output_dir": tmp_path / "output_data",
    })


def _patched_get(original):
    """Force a short min_years so a 12-year synthetic baseline is usable."""
    def get(self, parameter, option=None):
        if parameter == "percentile":
            return {"method": "gaussian", "clip_sigma": 3, "min_years": 3}
        if parameter == "output_dir":
            return "../../output_data/"
        return original(self, parameter, option)
    return get


def test_inhouse_chain_writes_step0100_contract(chain):
    # 12 years of one calendar month for the standardised indices.
    for k, year in enumerate(range(2013, 2025)):
        chain.write_regrid("esi", year, 6,
                           {"e": _grid(-(0.001 * (k + 1))),
                            "pev": _grid(-0.004)})
        chain.write_regrid("sm", year, 6, {
            "SoilMoi00_10cm_tavg": _grid(0.1 * (k + 1)),
            "SoilMoi10_40cm_tavg": _grid(0.2 * (k + 1)),
            "SoilMoi40_100cm_tavg": _grid(0.3 * (k + 1))})
        chain.write_regrid("evi2", year, 6, {"evi2": _grid(1000 * (k + 1))},
                           sensor="VNP13A3")
    # SPI needs consecutive months; 14 of them.
    y, m = 2023, 1
    for _ in range(14):
        chain.write_regrid("spi", y, m, {"precip": _grid(50 + (m * 3))})
        m += 1
        if m > 12:
            y, m = y + 1, 1

    assert derive_indices.main(["--param", "all"]) == 0
    assert step_0110.main(["--param", "all"]) == 0

    names = {"esi": "esi_pct_rank", "evi2": "evi2_pct_rank",
             "spi": "spi_pct_rank", "sm": "sm_pct_rank"}
    labels = {"esi": "ESI", "evi2": "EVI2", "spi": "SPI", "sm": "SM"}
    for param, var in names.items():
        out = (chain.output_dir /
               f"STEP_0100_{labels[param]}_pct_rank_{chain.region_name}.nc")
        assert out.exists(), f"missing output for {param}"
        with netCDF4.Dataset(str(out)) as ds:
            assert var in ds.variables
            v = ds.variables[var]
            assert v.dimensions == ("time", "latitude", "longitude")
            data = np.asarray(v[:])
            valid = data[data != -9999.0]
            assert valid.size > 0, f"{param} all nodata"
            assert valid.min() >= 0.0 and valid.max() <= 1.0

    # A standardised index spans the percentile range across its 12 years.
    esi_out = (chain.output_dir /
               f"STEP_0100_ESI_pct_rank_{chain.region_name}.nc")
    with netCDF4.Dataset(str(esi_out)) as ds:
        esi = np.asarray(ds.variables["esi_pct_rank"][:])
    cell = esi[:, 0, 0]
    assert cell.min() < 0.2 and cell.max() > 0.8  # low and high years ranked
