import json
import os

# The CDI runs on a fixed 0.05-degree grid (EPIC-2 D-5 / CDP-2 D-1). Defined
# once here; netcdf_functions (DX/DY) and STEP_0303 (raster res) import it so
# the step lives in a single place (CDP-2 technical AC).
GRID_STEP = 0.05
_STEP_MILLI = int(round(GRID_STEP * 1000.0))  # 50 thousandths of a degree

# CDP-3/CDP-4 blocks default here so an older config (without derivation /
# baseline / percentile) still runs the chain; an instance config overrides.
_BLOCK_DEFAULTS = {
    "derivation": {
        "spi": {"accumulation_months": 3, "distribution": "gamma"},
        "sm": {"layers_cm": [[0, 10], [10, 40], [40, 100]],
               "weights": [0.1, 0.3, 0.6]},
        "evi2": {"splice_month": "2026-11", "apply_sensor_offset": "auto"},
        "esi": {"et": "total_evaporation", "pet": "potential_evaporation",
                "status": "provisional"},
    },
    "baseline": {"years": 40, "end_year": None},  # end_year None = latest year
    "percentile": {"method": "gaussian", "clip_sigma": 3, "min_years": 10},
}


def _project_conf_path(base_path):
    """Path to the project config: the live per-region .conf if present,
    else the committed example.

    The .conf is generated per region (job.sh syncs it from
    config/cdi_project_settings.json) and is gitignored, so a fresh
    checkout / CI has none. Fall back to the tracked example so the
    pipeline and the test suite still have a valid config to read.
    """
    live = os.path.join(base_path, 'cdi_project_settings.conf')
    if os.path.exists(live):
        return live
    return os.path.join(
        base_path, '..', '..', 'config', 'cdi_project_settings.json.example'
    )


def _axis(start, end, descending=False):
    """Inclusive cell-centre axis at exactly GRID_STEP spacing.

    Built from integer cell indices (thousandths of a degree) rather than
    float stepping, so spacing is exactly 0.05 and the last cell is never
    irregular. ``end`` is snapped to the nearest 0.05 cell from ``start``.
    """
    s = int(round(start * 1000.0))
    e = int(round(end * 1000.0))
    step = -_STEP_MILLI if descending else _STEP_MILLI
    count = int(round((e - s) / step))  # whole 0.05 steps from start to end
    return [round((s + i * step) * 0.001, 3) for i in range(count + 1)]


class ConfigParser:
    """
    This class handles the parsing and "get" calls for the configuration settings
    """
    def __init__(self):
        self.config = {}
        # get the base path of the project #
        base_path = os.path.dirname(
            os.path.dirname(os.path.abspath(__file__))
        )

        # read the project config settings from the JSON #
        with open(_project_conf_path(base_path), 'r') as fh:
            self.config = json.loads(fh.read())
        # read the directory settings from the JSON #
        with open(base_path + '/cdi_directory_settings.conf', 'r') as fh:
            file_config = json.loads(fh.read())
            for item in file_config.keys():
                self.config[item] = file_config[item]
        # read the file patterns settings from the JSON #
        with open(base_path + '/cdi_pattern_settings.conf', 'r') as fh:
            file_config = json.loads(fh.read())
            for item in file_config.keys():
                self.config[item] = file_config[item]

    def get(self, parameter, option=None):
        """
        This function returns the requested configuration item

        Args:
            parameter (str): The name of the config item to return
            option (str): The name of the sub-option if defined

        Returns:
            The requested configuration setting
        """
        if parameter in _BLOCK_DEFAULTS:
            block = {**_BLOCK_DEFAULTS[parameter],
                     **self.config.get(parameter, {})}
            return block[option] if option is not None else block
        if option is not None:
            return self.config[parameter][option]
        elif parameter == 'latitudes':
            bounds = self.config['bounds']
            return _axis(bounds['n_lat'], bounds['s_lat'], descending=True)
        elif parameter == 'longitudes':
            bounds = self.config['bounds']
            w_lon = bounds['w_lon']
            e_lon = bounds['e_lon']
            # w_lon > e_lon marks an antimeridian-crossing country (CDP-2 D-2,
            # e.g. Fiji). Run the axis on a continuous 0-360 frame so it spans
            # 177 -> 182 instead of producing an empty range; values past 180
            # are intended and handled at raster export (CDP-6).
            if w_lon > e_lon:
                e_lon += 360.0
            return _axis(w_lon, e_lon)
        else:
            return self.config[parameter]
