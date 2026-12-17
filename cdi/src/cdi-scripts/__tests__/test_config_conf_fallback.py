# -*- coding: utf-8 -*-
"""The project config resolves to the live .conf when present, else the
committed example (the .conf is generated per region and gitignored)."""
import json
import os

from libs.config_reader import _project_conf_path


def test_uses_live_conf_when_present(tmp_path):
    conf = tmp_path / "cdi_project_settings.conf"
    conf.write_text("{}")
    assert _project_conf_path(str(tmp_path)) == str(conf)


def test_falls_back_to_example_when_absent(tmp_path):
    # no .conf in tmp dir -> example path under ../../config
    path = _project_conf_path(str(tmp_path))
    assert path.endswith(
        os.path.join("config", "cdi_project_settings.json.example")
    )


def test_example_target_exists_and_is_valid():
    # The fallback is only safe if the committed example is real and parses.
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = _project_conf_path(base)
    if path.endswith("cdi_project_settings.conf"):
        return  # a live .conf exists locally; example checked by CI runs
    with open(path) as fh:
        cfg = json.load(fh)
    for key in ("region_name", "bounds", "cdi_parameters"):
        assert key in cfg
