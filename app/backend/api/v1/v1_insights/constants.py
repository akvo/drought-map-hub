"""Constants for the National Overview insights surface.

Paths, palettes and the map-tab inventory live here so the modules that use
them stay about behaviour. The geometry/CHIRPS paths are per-instance: an
instance drops its own files under ``source/`` and ``storage/`` and the
layers light up; absent, each layer degrades to a valid empty state.
"""
import re

# --- CHIRPS monthly rasters ------------------------------------------------

CHIRPS_BASE_URL = (
    "https://data.chc.ucsb.edu/products/CHIRPS-2.0/africa_monthly/tifs/"
    "chirps-v2.0.{year}.{month:02d}.tif.gz"
)
CHIRPS_MONTHLY_DIR = "./storage/chirps_monthly"
CHIRPS_MONTHLY_FILE = "CHIRPS_precip_mm_{year_month}.tif"
# Per-instance download window (minx, miny, maxx, maxy) for the monthly
# raster; must match the climatology normals it is read against.
CHIRPS_BBOX = (30.75, -27.5, 32.25, -25.0)

# --- Agro-ecological zone geometry -----------------------------------------

# The analysis source, in a metric CRS (per-instance): used to overlay
# administrations against the zones for area weighting.
AGRO_TOPOJSON = "./source/agro-ecological-zones.topojson"
# The display copy, reprojected to WGS84 once and committed per instance.
AGRO_WGS84_TOPOJSON = "./source/agro-ecological-zones-wgs84.topojson"

# --- Administrative region geometry ----------------------------------------

# Region polygons, in degrees (per-instance). Joined on the file's own
# ``region`` property, which must carry the values Administration.region holds.
REGION_TOPOJSON = "./source/regions.topojson"
REGION_PROPERTY = "region"

# --- Map data tabs ---------------------------------------------------------

# `year_month` indexes a file on disk, so it is validated before any path
# join rather than after. This is the only place in the feature where request
# input reaches the filesystem.
YEAR_MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")

# `monthVarying` drives whether the frontend offers the compare selector and
# whether the month is passed to the builder. Regions and Agro-eco DO vary:
# they paint the D-class rolled up to a coarser grouping, not a static
# boundary. Only Land use and Population are genuinely time-invariant.
LAYERS = [
    {"key": "drought-class", "label": "Drought class", "monthVarying": True},
    {"key": "precipitation", "label": "Precipitation", "monthVarying": True},
    # `esi` is intentionally absent: build_esi is unconditionally empty in the
    # generic hub (no per-indicator ESI raster). Re-add on a per-indicator-ESI
    # port; build_esi + BUILDABLE keep the key so that port is a one-line add.
    {"key": "land-use", "label": "Land use", "monthVarying": False},
    {"key": "population", "label": "Population map", "monthVarying": False},
    {"key": "regions", "label": "Regions", "monthVarying": True},
    {
        "key": "agro-eco",
        "label": "Agro-ecological zones",
        "monthVarying": True,
    },
]

LAYER_LABELS = {layer["key"]: layer["label"] for layer in LAYERS}

# What each tab is actually showing, in the reader's terms. Backend-side
# because it is provenance, not styling: it names the dataset the builder
# beside it reads, and the two have to move together.
DESCRIPTIONS = {
    "land-use": (
        "Land-use index (DVI-agri) per administration, on a 0-1 scale. "
        "Derived from Google Dynamic World satellite land cover. A static "
        "snapshot - it does not change from month to month."
    ),
    "population": (
        "Estimated residents per administration, from WorldPop gridded "
        "population summed inside each boundary. A modelled estimate rather "
        "than a census count, and a static snapshot - it does not change "
        "from month to month."
    ),
    "esi": (
        "Evaporative Stress Index for the reviewed month, as a percentile "
        "rank from 0 to 1 against the same area's own history - darker "
        "means a higher rank. One of the four components the CDI is built "
        "from. These are ranks, not degrees: this tab was once labelled "
        "Temperature, and it does not show one."
    ),
}

# Layers `map_layers` can build. drought-class is absent on purpose: it
# already renders through Publication.validated_values with an interactive
# per-category legend this generic contract does not model.
BUILDABLE = {
    "precipitation",
    "esi",
    "land-use",
    "population",
    "regions",
    "agro-eco",
}

# Sequential ramps, low -> high. Backend-side so the legend and the values can
# never disagree about what a colour means.
#
# Regions and Agro-eco have no ramp here: they paint the D-class, whose
# palette lives in the frontend config and must have exactly one definition.
# Their legend says `scheme: "drought"` instead.
RAMP_ESI = ["#FFFFB2", "#FED976", "#FD8D3C", "#E31A1C", "#B10026"]
RAMP_POPULATION = ["#FDE0EF", "#F1B6DA", "#DE77AE", "#C51B7D", "#8E0152"]
RAMP_LAND_USE = ["#F7FCF5", "#C7E9C0", "#74C476", "#31A354", "#006D2C"]
# Dry -> wet, so the driest areas read pale and the wettest deep.
RAMP_PRECIPITATION = [
    "#F7FBFF",
    "#C6DBEF",
    "#6BAED6",
    "#2171B5",
    "#08306B",
]

# --- Metric cards ----------------------------------------------------------

# The metric cards' history window, in calendar months.
METRICS_HISTORY_MONTHS = 12
