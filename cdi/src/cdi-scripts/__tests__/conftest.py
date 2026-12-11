# -*- coding: utf-8 -*-
"""Shared pytest config for the cdi-scripts tests.

Registers the `network` marker so the CDP-1 integration tests (which hit real
external services) can be deselected in CI with `pytest -m "not network"`
without an unknown-marker warning.
"""


def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        "network: hits real external services (CHIRPS/CDS/Earthdata); "
        "skipped in CI, run locally with credentials.",
    )
