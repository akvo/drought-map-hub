# -*- coding: utf-8 -*-
"""CDP-2 grid axes: integer-indexed 0.05-degree cells, antimeridian support.

Builds the lat/lon axes the way ConfigParser.get() does, without any .conf
files: a bare ConfigParser with its `config` dict set (same object.__new__
trick as test_cdi_config_validation). Pins the Eswatini grid to 44x44 (backward
compatibility, CDP-2 section 7) and checks Fiji is continuous across 180.
"""
from libs.config_reader import ConfigParser, GRID_STEP

ESWATINI = {
    "n_lat": -25.675, "s_lat": -27.825, "w_lon": 30.675, "e_lon": 32.825,
}
# Fiji crosses the antimeridian: w_lon > e_lon (CDP-2 D-2).
FIJI = {
    "n_lat": -12.425, "s_lat": -21.075, "w_lon": 176.825, "e_lon": -178.175,
}


def _cfg(bounds):
    cfg = object.__new__(ConfigParser)
    cfg.config = {"bounds": bounds}
    return cfg


def _spacing_is_grid_step(axis):
    return all(
        round(abs(b - a), 3) == GRID_STEP for a, b in zip(axis, axis[1:])
    )


def test_grid_step_is_half_degree_twentieth():
    assert GRID_STEP == 0.05


def test_eswatini_axes_are_pinned_44x44():
    cfg = _cfg(ESWATINI)
    lats = cfg.get("latitudes")
    lons = cfg.get("longitudes")
    assert len(lats) == 44
    assert len(lons) == 44
    # Endpoints land exactly on the bounds (already on cell centres).
    assert lats[0] == -25.675 and lats[-1] == -27.825
    assert lons[0] == 30.675 and lons[-1] == 32.825
    # Latitudes descend N->S; longitudes ascend W->E; exact 0.05 spacing.
    assert _spacing_is_grid_step(lats)
    assert _spacing_is_grid_step(lons)
    assert lats[0] > lats[-1]


def test_fiji_longitudes_are_continuous_across_180():
    lons = _cfg(FIJI).get("longitudes")
    # Not an empty axis / single column (the old float-range bug).
    assert len(lons) == 101
    assert lons[0] == 176.825
    # Unwrapped onto a continuous 0-360 frame: last cell is e_lon + 360.
    assert lons[-1] == round(-178.175 + 360.0, 3)  # 181.825
    assert max(lons) > 180.0
    # Strictly increasing with exact 0.05 spacing, no gap at the dateline.
    assert all(b > a for a, b in zip(lons, lons[1:]))
    assert _spacing_is_grid_step(lons)


def test_fiji_latitudes_are_normal():
    lats = _cfg(FIJI).get("latitudes")
    assert lats[0] == -12.425 and lats[-1] == -21.075
    assert _spacing_is_grid_step(lats)
