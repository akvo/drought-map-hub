# -*- coding: utf-8 -*-
"""Guard against a names/weights mismatch in cdi_project_settings.

Regression: a stale per-instance config left `cdi_parameters.names` on the old
lst/ndvi keys while `weights` used the new esi/evi2 keys, so STEP_0301 died
with a bare `KeyError: 'esi'`. __validate_parameters now fails fast with an
actionable message. These tests exercise it in isolation (no NetCDF/config
files needed): it runs before any data is opened and touches only three dicts.
"""
import pytest

import STEP_0301_CDI_weighted_sum as step

MANGLED = "_CompositeDroughtIndicator__{}"


def _make(ranking_files, weights, names):
    cdi = object.__new__(step.CompositeDroughtIndicator)
    setattr(cdi, MANGLED.format("ranking_files"), ranking_files)
    setattr(cdi, MANGLED.format("cdi_weights"), weights)
    setattr(cdi, MANGLED.format("parameter_names"), names)
    return cdi


def _validate(cdi):
    getattr(cdi, MANGLED.format("validate_parameters"))()


FILES = {"esi": "", "evi2": "", "spi": "", "sm": ""}


def test_rejects_weight_without_matching_names_entry():
    # weights renamed to esi/evi2 but names left on old lst/ndvi keys
    cdi = _make(
        FILES,
        {"esi": 0.3, "evi2": 0.3, "spi": 0.4, "sm": 0.0},
        {"lst": "x", "ndvi": "x", "spi": "x", "sm": "x"},
    )
    with pytest.raises(SystemExit):
        _validate(cdi)


def test_rejects_unknown_weighted_index():
    # 'lst' is not a known ranking index (esi/evi2/spi/sm)
    cdi = _make(FILES, {"lst": 0.5, "spi": 0.5}, {"lst": "x", "spi": "x"})
    with pytest.raises(SystemExit):
        _validate(cdi)


def test_zero_weight_mismatch_is_ignored():
    # sm has no names entry but weight 0 -> not used, so not an error
    cdi = _make(
        FILES,
        {"esi": 0.3, "evi2": 0.3, "spi": 0.4, "sm": 0.0},
        {"esi": "a", "evi2": "b", "spi": "c"},
    )
    _validate(cdi)  # must not raise


def test_accepts_matching_config():
    cdi = _make(
        FILES,
        {"esi": 0.3, "evi2": 0.3, "spi": 0.4, "sm": 0.0},
        {"esi": "a", "evi2": "b", "spi": "c", "sm": "d"},
    )
    _validate(cdi)  # must not raise
