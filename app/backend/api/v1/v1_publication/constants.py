class PublicationStatus:
    in_review = 1
    in_validation = 2
    published = 3

    FieldStr = {
        in_review: "In Review",
        in_validation: "In Validation",
        published: "Published",
    }


class DroughtCategory:
    normal = 0
    d0 = 1
    d1 = 2
    d2 = 3
    d3 = 4
    d4 = 5
    none = -9999

    FieldStr = {
        normal: "Wet/normal conditions",
        d0: "D0 Abnormally Dry",
        d1: "D1 Moderate Drought",
        d2: "D2 Severe Drought",
        d3: "D3 Extreme Drought",
        d4: "D4 Exceptional Drought",
        none: "No Data",
    }


class CDIGeonodeCategory:
    cdi = "cdi-raster-map"
    spi = "spi-raster-map"
    evi2 = "evi2-raster-map"  # was ndvi-raster-map
    esi = "esi-raster-map"    # was lst-raster-map
    sm = "sm-raster-map"      # SM now has weight > 0 and is exported

    FieldStr = {
        cdi: "CDI Raster Map",
        spi: "SPI Raster Map",
        evi2: "EVI2 Raster Map",
        esi: "ESI Raster Map",
        sm: "SM Raster Map",
    }


class DroughtCategoryColor:
    normal = 0
    d0 = 1
    d1 = 2
    d2 = 3
    d3 = 4
    d4 = 5

    FieldStr = {
        normal: "#b9f8cf",
        d0: "#ffff00",
        d1: "#fbd47f",
        d2: "#ffaa00",
        d3: "#e60000",
        d4: "#730000",
    }


class ExportMapTypes:
    geojson = "geojson"
    shapefile = "shapefile"
    png = "png"
    svg = "svg"

    FieldStr = {
        geojson: "GeoJSON",
        shapefile: "Shapefile",
        png: "PNG",
        svg: "SVG",
    }


# Shared by the optional feature modules (DIH-10). GeoNode request settings
# are read by the indicators module's poller; RasterIndicatorTypes names the
# CDI component indices the weather confidence + Insights explorer speak in.
GEONODE_SSL_VERIFY = True
# (connect, read) timeout in seconds for outbound GeoNode requests so a slow
# or unresponsive upstream can never hang the request thread indefinitely.
GEONODE_REQUEST_TIMEOUT = (10, 60)

# Confidence bands for the review queue's satellite-vs-station score (Phase C).
BANDS = ["low", "medium", "high"]


class RasterIndicatorTypes:
    """The CDI component indices extracted per publication.

    Upstream keys: esi=era5_esi_1mn, evi2=evi2_1mn, sm=noah_soilm_1mn,
    spi=chirps_spi_3mn. Frontend chart titles may name different products;
    the API only ever speaks in these four keys and their FieldStr names.
    """

    esi = "esi"
    evi2 = "evi2"
    sm = "sm"
    spi = "spi"

    FieldStr = {
        esi: "ESI percentile rank",
        evi2: "EVI2 percentile rank",
        sm: "SM percentile rank",
        spi: "SPI percentile rank",
    }

    @classmethod
    def choices(cls):
        return list(cls.FieldStr.items())


# --- Validation queue (DIH-10 Phase C) ---

# A published map must not carry "No Data" as a decision; the validatable
# categories are every real D-class.
VALIDATABLE_CATEGORIES = [
    (key, label)
    for key, label in DroughtCategory.FieldStr.items()
    if key != DroughtCategory.none
]


def is_validated(category):
    """A real, admin-assigned D-class: not null, and not No Data (-9999)."""
    return category is not None and category != DroughtCategory.none


class ValidationStatus:
    """Row status on the admin validation queue (computed per request)."""

    ready = "ready"
    awaiting = "awaiting"
    validated = "validated"

    FieldStr = {
        ready: "Ready for validation",
        awaiting: "Awaits reviews",
        validated: "Validated this period",
    }


class ConsensusBand:
    """Bands over the reviewer-consensus score."""

    high = "high"
    moderate = "moderate"
    low = "low"
    none = "none"

    FieldStr = {
        high: "High consensus",
        moderate: "Moderate consensus",
        low: "Low consensus",
        none: "No consensus",
    }

    # (floor, band), highest floor first.
    THRESHOLDS = ((80, high), (60, moderate), (40, low))


# Consensus is the mean absolute deviation of the submitted D-classes from
# their median, normalized against the worst case (half the panel at each end).
DROUGHT_SCALE_SPAN = DroughtCategory.d4 - DroughtCategory.normal
CONSENSUS_MAX_DEV = DROUGHT_SCALE_SPAN / 2
# Strictly more than this many distinct D-classes counts as high disagreement.
DISAGREEMENT_THRESHOLD = 3
# Agreement is a statement about two or more people.
MIN_SUBMISSIONS_FOR_AGREEMENT = 2
# Distinct Technical Working Groups a new publication's panel must span.
MIN_TWGS_PER_PUBLICATION = 2


class AgreementFilter:
    """Cross-cutting filter over how far apart the reviewers are."""

    undisputed = "undisputed"
    disagreement = "disagreement"

    FieldStr = {
        undisputed: "Non-disputed only",
        disagreement: "High disagreement",
    }


# Bulk-validated decisions get generated reasoning (fixed prefix for audit).
BULK_REASONING_PREFIX = "Bulk-validated:"

# Every extracted index is a percentile rank on a common 0-1 scale, so one
# unit token covers all four CDI component indicators.
PCT_RANK_UNITS = "pct_rank"

# CDI Explorer window bounds. 12 = the D-class history strip length; 120 caps
# a crafted from/to so it cannot walk the whole publication history.
CDI_EXPLORER_DEFAULT_MONTHS = 12
CDI_EXPLORER_MAX_MONTHS = 120
