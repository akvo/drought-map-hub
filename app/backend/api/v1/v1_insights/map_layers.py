"""National Overview map data tabs - one layer contract for every tab.

Sibling of `services.py` rather than part of it: this is presentation config
for one page (colour ramps, legends, render modes). Each tab is described by a
payload carrying a ``type`` discriminator, its data, and its legend. The legend
rides in the same response deliberately: there is no way for a caller to render
a layer without the legend that explains it.

Render modes:
    choropleth  per-administration values painted onto the existing topojson
    image       a pre-coloured PNG + bounds for a Leaflet ImageOverlay
    vector      a URL to a geometry set that is NOT the administration polygons
    empty       a valid "we have no data for this month" answer, not a 404

``drought-class`` is deliberately absent. It already renders through
``Publication.validated_values`` with an interactive per-category legend this
generic contract does not model.
"""
import logging
import os
from collections import defaultdict

from django.conf import settings

from api.v1.v1_indicators.models import Indicator
from api.v1.v1_insights.chirps_extract import read_sidecar
from api.v1.v1_insights.constants import (
    AGRO_WGS84_TOPOJSON,
    BUILDABLE,
    DESCRIPTIONS,
    CHIRPS_MONTHLY_DIR,
    CHIRPS_MONTHLY_FILE,
    LAYER_LABELS,
    LAYERS,
    RAMP_LAND_USE,
    RAMP_POPULATION,
    RAMP_PRECIPITATION,
    REGION_PROPERTY,
    REGION_TOPOJSON,
)
from api.v1.v1_insights.drought_aggregation import grouped_drought
from api.v1.v1_publication.constants import PublicationStatus
from api.v1.v1_publication.models import (
    Administration,
    Publication,
)
from utils.modules import module_enabled

logger = logging.getLogger(__name__)


def chirps_monthly_path(year_month: str) -> str:
    """Absolute path to one month's CHIRPS window. Caller must validate."""
    return os.path.join(
        settings.BASE_DIR,
        CHIRPS_MONTHLY_DIR,
        CHIRPS_MONTHLY_FILE.format(year_month=year_month),
    )


def empty_layer(key: str, reason: str) -> dict:
    """A month we genuinely have no data for. 200, not 404."""
    return {
        "key": key,
        "label": LAYER_LABELS.get(key, key),
        "type": "empty",
        "reason": reason,
    }


def continuous_legend(values, unit, colors, decimals=2):
    """Min/max endpoints for a continuous ramp.

    Endpoints come from the data actually being painted, not a fixed scale: an
    ESI month that never leaves 0.4-0.6 should still use the whole ramp rather
    than rendering as one flat colour.
    """
    numbers = [v for v in values if v is not None]
    if not numbers:
        return None
    low, high = min(numbers), max(numbers)
    if low == high:
        # A degenerate range would make the frontend divide by zero. Widen it
        # so the single value lands mid-ramp instead.
        low, high = low - 1, high + 1
    return {
        "unit": unit,
        "min": round(low, decimals),
        "max": round(high, decimals),
        "continuous": True,
        "colors": colors,
    }


def _indicator_rows(column):
    """([{administration_id, value}], provisional, sources) for one column.

    `is_placeholder` is read rather than assumed, so the provisional badge is
    self-clearing: the seeder sets it True on CSV-backed rows and a real
    source write sets it False.
    """
    rows = list(
        Indicator.objects.filter(**{f"{column}__isnull": False}).values_list(
            "administration_id", column, "is_placeholder", "source"
        )
    )
    data = [
        {"administration_id": adm_id, "value": value}
        for adm_id, value, _, _ in rows
    ]
    provisional = any(is_placeholder for _, _, is_placeholder, _ in rows)
    sources = sorted({source for _, _, _, source in rows if source})
    return data, provisional, sources


def build_population() -> dict:
    data, provisional, sources = _indicator_rows("population")
    if not data:
        return empty_layer("population", "No population data seeded.")
    meta = {
        "source": ", ".join(sources) or None,
        "asOf": None,
        "description": DESCRIPTIONS["population"],
    }
    if provisional:
        meta["provisional"] = True
        meta["note"] = (
            "Source dataset and vintage are not recorded. "
            "Values are indicative."
        )
    return {
        "key": "population",
        "label": LAYER_LABELS["population"],
        "type": "choropleth",
        "data": data,
        "legend": continuous_legend(
            [d["value"] for d in data], "people", RAMP_POPULATION, decimals=0
        ),
        "meta": meta,
    }


def build_land_use() -> dict:
    data, provisional, sources = _indicator_rows("land_use_dvi_agri")
    if not data:
        return empty_layer("land-use", "No land-use data seeded.")
    meta = {
        "source": ", ".join(sources) or None,
        "asOf": None,
        "description": DESCRIPTIONS["land-use"],
    }
    if provisional:
        meta["provisional"] = True
        meta["note"] = (
            "Provisional: derivation method is not fully recorded, and "
            "values vary little between areas - read differences with "
            "caution."
        )
    return {
        "key": "land-use",
        "label": LAYER_LABELS["land-use"],
        "type": "choropleth",
        "data": data,
        "legend": continuous_legend(
            [d["value"] for d in data], "DVI-agri (0-1)", RAMP_LAND_USE
        ),
        "meta": meta,
    }


def build_esi(year_month: str = None) -> dict:
    """ESI tab.

    The reference project served ESI from a per-indicator ESI component
    raster. The generic hub has one raster per publication (no per-indicator
    rasters), so there is no extracted ESI layer to read: the tab degrades to
    a valid empty state until an instance supplies per-indicator ESI values.
    """
    return empty_layer(
        "esi",
        "No Evaporative Stress Index layer is available in this deployment.",
    )


def build_regions(year_month: str = None) -> dict:
    """Drought class aggregated to the administrative regions.

    Drawn on the real region polygons. Grouped dynamically by
    ``Administration.region`` so no instance-specific region list is baked in.
    """
    rows = list(
        Administration.objects.filter(region__isnull=False)
        .exclude(region="")
        .values_list("id", "region")
    )
    if not rows:
        return empty_layer("regions", "No administrative regions seeded.")

    groups = defaultdict(list)
    for adm_id, region in rows:
        groups[region].append(adm_id)

    drought, publication = grouped_drought(groups, year_month)
    if not drought:
        return empty_layer(
            "regions", "No published drought map to aggregate by region."
        )

    return {
        "key": "regions",
        "label": LAYER_LABELS["regions"],
        "type": "vector",
        "url": "/api/v1/insights/geo/regions",
        "property": REGION_PROPERTY,
        # Keyed by the geometry's own `region` property, so the join never
        # depends on the file's feature order.
        "data": [
            {
                "key": region,
                "label": region,
                "value": value,
                "confidence": confidence,
            }
            for region, (value, confidence) in sorted(drought.items())
        ],
        # No colours: the D-class palette lives in the frontend config and
        # must have exactly one definition.
        "legend": {"scheme": "drought"},
        "meta": {
            "source": "Modal drought class per region",
            "asOf": (
                publication.year_month.strftime("%Y-%m-%d")
                if publication
                else None
            ),
        },
    }


def build_agro_eco(year_month: str = None) -> dict:
    """Drought class aggregated to agro-ecological zones.

    Grouped dynamically by ``Administration.zone`` (country-agnostic free
    string; no instance-specific zone list is baked in). Joined on the
    geometry's own ``zone`` property. Degrades to empty when no zone has been
    assigned to any administration.
    """
    rows = list(
        Administration.objects.filter(zone__isnull=False)
        .exclude(zone="")
        .values_list("id", "zone")
    )
    if not rows:
        return empty_layer("agro-eco", "No agro-ecological zones seeded.")

    groups = defaultdict(list)
    for adm_id, zone in rows:
        groups[zone].append(adm_id)

    drought, publication = grouped_drought(groups, year_month)
    if not drought:
        return empty_layer(
            "agro-eco", "No published drought map to aggregate by zone."
        )

    return {
        "key": "agro-eco",
        "label": LAYER_LABELS["agro-eco"],
        "type": "vector",
        "url": "/api/v1/insights/geo/agro-eco",
        "property": "zone",
        "data": [
            {
                "key": zone,
                "label": zone,
                "value": value,
                "confidence": confidence,
            }
            for zone, (value, confidence) in sorted(drought.items())
        ],
        "legend": {"scheme": "drought"},
        "meta": {
            "source": "Modal drought class per agro-ecological zone",
            "asOf": (
                publication.year_month.strftime("%Y-%m-%d")
                if publication
                else None
            ),
            "note": (
                "Zone values are aggregated from administrations by their "
                "dominant zone; an administration may span more than one."
            ),
        },
    }


def build_precipitation(year_month: str = None) -> dict:
    """CHIRPS rainfall for one month, averaged per administration.

    Reads the extract written beside the raster at fetch time, so the web
    process never opens a GeoTIFF. A missing file is the normal state until
    the monthly fetch has run, so it degrades rather than erroring.
    """
    if not year_month:
        publication = (
            Publication.objects.filter(status=PublicationStatus.published)
            .order_by("-year_month", "-id")
            .first()
        )
        if not publication:
            return empty_layer(
                "precipitation", "No published month to show rainfall for."
            )
        year_month = publication.year_month.strftime("%Y-%m")

    path = chirps_monthly_path(year_month)
    if not os.path.exists(path):
        return empty_layer(
            "precipitation",
            f"No CHIRPS rainfall raster stored for {year_month}.",
        )

    data = read_sidecar(path)
    if not data:
        return empty_layer(
            "precipitation",
            f"Rainfall for {year_month} has not been extracted per "
            "administration yet.",
        )

    return {
        "key": "precipitation",
        "label": LAYER_LABELS["precipitation"],
        "type": "choropleth",
        "data": data,
        "legend": continuous_legend(
            [row["value"] for row in data], "mm", RAMP_PRECIPITATION,
            decimals=1,
        ),
        "meta": {
            "source": "CHIRPS v2.0 africa_monthly",
            "asOf": f"{year_month}-01",
            "attribution": "Funk et al. (2015), UCSB Climate Hazards Center",
        },
    }


BUILDERS = {
    "precipitation": build_precipitation,
    "esi": build_esi,
    "land-use": build_land_use,
    "population": build_population,
    "regions": build_regions,
    "agro-eco": build_agro_eco,
}

# Builders that take a month. Kept in step with the `monthVarying` flags: a
# layer advertised as month-varying whose builder ignores the month would
# silently pin the map to the latest publication.
_MONTHLY = {
    layer["key"] for layer in LAYERS if layer["monthVarying"]
} & BUILDABLE


def build_layer(key: str, year_month: str = None):
    """Dispatch to one layer builder. Returns None for an unknown key."""
    builder = BUILDERS.get(key)
    if builder is None:
        return None
    return builder(year_month) if key in _MONTHLY else builder()


# Layers an optional module owns. Absent from this map => no module gate, so
# the layer shows purely on data availability. `precipitation` is weather-
# derived, so it also hides when the `weather` module is off (DIH-2a OQ-B).
LAYER_MODULE = {"precipitation": "weather"}


def _any_monthly_chirps() -> bool:
    """True when at least one CHIRPS monthly raster has been fetched."""
    directory = os.path.join(settings.BASE_DIR, CHIRPS_MONTHLY_DIR)
    try:
        return any(name.endswith(".tif") for name in os.listdir(directory))
    except OSError:
        return False


def _topojson_exists(relative_path: str) -> bool:
    return os.path.exists(os.path.join(settings.BASE_DIR, relative_path))


def has_data(key: str) -> bool:
    """Cheap existence check for a layer's data — NOT a full build.

    `visible_layers` calls this once per layer on every overview load, so each
    branch must stay to one query / stat. The builders still own the real
    per-month degradation; this only decides whether a tab is offered at all
    (DIH-2 D-4: visibility = module AND data).
    """
    if key == "drought-class":
        return True
    if key == "esi":
        # No per-indicator ESI raster in the generic hub (build_esi is always
        # empty); re-enable on a per-indicator-ESI port.
        return False
    if key == "precipitation":
        return _any_monthly_chirps()
    if key == "land-use":
        return Indicator.objects.filter(
            land_use_dvi_agri__isnull=False
        ).exists()
    if key == "population":
        return Indicator.objects.filter(population__isnull=False).exists()
    if key == "regions":
        return _topojson_exists(REGION_TOPOJSON) and (
            Administration.objects.filter(region__isnull=False)
            .exclude(region="")
            .exists()
        )
    if key == "agro-eco":
        return _topojson_exists(AGRO_WGS84_TOPOJSON) and (
            Administration.objects.filter(zone__isnull=False)
            .exclude(zone="")
            .exists()
        )
    return False


def visible_layers() -> list:
    """The overview tab list: a layer is offered only when its module (if any)
    is enabled AND its data exists (DIH-2 D-4). `drought-class` is the always-on
    core layer; every other builder self-degrades per month on top of this."""
    out = []
    for layer in LAYERS:
        key = layer["key"]
        if key == "drought-class":
            out.append(layer)
            continue
        mod = LAYER_MODULE.get(key)
        if mod and not module_enabled(mod):
            continue
        if has_data(key):
            out.append(layer)
    return out
