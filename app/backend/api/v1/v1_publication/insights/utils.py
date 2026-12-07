"""Published-publication read helpers shared by optional modules (DIH-10).

Adapted to the hub's publication schema (``Publication.validated_values`` keyed
by ``administration_id``). Everything is derived from PUBLISHED publications
only (design D-4): serving an unpublished month would leak a map still under
review and run the charts a month ahead of the strip beside them.

ponytail: the CDI Explorer metric cards and index series are per-INDICATOR
(ESI / EVI2 / SM / SPI percentile ranks). The hub stores ONE ``Raster`` per
publication (``Publication.raster``) with no per-indicator breakdown, so there
is no data source for those values. ``raster_values`` therefore degrades to an
empty mapping: the cards and series render with null values (reason
``no_raster_data``), while the D-class history strip still works off
``validated_values``. Same precedent as the v1_insights/map_layers ESI layer.
If a per-indicator raster table ever lands, only ``raster_values`` changes.
"""
from datetime import date

from django.utils import timezone
from rest_framework.exceptions import ValidationError

from api.v1.v1_publication.constants import (
    CDI_EXPLORER_DEFAULT_MONTHS,
    CDI_EXPLORER_MAX_MONTHS,
    PCT_RANK_UNITS,
    PublicationStatus,
    RasterIndicatorTypes,
)
from api.v1.v1_publication.models import Publication
from utils.periods import (
    month_range,
    month_start,
    period_span,
    shift_period,
)

ALL_INDICATORS = list(RasterIndicatorTypes.FieldStr)


def _period(value: date) -> str:
    """A publication's ``year_month`` as the 'YYYY-MM' period string."""
    return value.strftime("%Y-%m")


def _pluck(items, administration_id, field):
    """One administration's entry out of a per-publication JSON blob."""
    return next(
        (
            item.get(field)
            for item in (items or [])
            if item.get("administration_id") == administration_id
        ),
        None,
    )


def latest_published_month():
    """The 'YYYY-MM' of the most recent published map, or None when none."""
    publication = (
        Publication.objects.filter(
            status=PublicationStatus.published,
            published_at__isnull=False,
        )
        .order_by("-year_month")
        .first()
    )
    return _period(publication.year_month) if publication else None


def current_dclass(administration):
    """This administration's drought class from the latest PUBLISHED map.

    One definition (design D-6): every Detailed Insights tab renders the same
    chip. Labels and colors stay in frontend config. None when no published
    month covers this administration.
    """
    publication = (
        Publication.objects.filter(
            status=PublicationStatus.published,
            validated_values__isnull=False,
        )
        .order_by("-year_month")
        .first()
    )
    if not publication:
        return None
    category = _pluck(
        publication.validated_values, administration.pk, "category"
    )
    if category is None:
        return None
    return {
        "category": category,
        "period": _period(publication.year_month),
    }


def has_published_publication() -> bool:
    return Publication.objects.filter(
        status=PublicationStatus.published, published_at__isnull=False
    ).exists()


def current_period() -> str:
    return timezone.now().date().strftime("%Y-%m")


def resolve_window(from_month: str = None, to_month: str = None):
    """(from_period, to_period) — always a real window.

    The default is the last CDI_EXPLORER_DEFAULT_MONTHS calendar months ending
    at the CURRENT month, so the strip reads as "the last year". Anchored on
    today rather than the latest published month so a long publication pause
    shows up as empty cells on the right instead of an old axis.
    """
    end = to_month or current_period()
    start = from_month or shift_period(end, -(CDI_EXPLORER_DEFAULT_MONTHS - 1))
    if period_span(start, end) > CDI_EXPLORER_MAX_MONTHS:
        raise ValidationError(
            f"Range too large (max {CDI_EXPLORER_MAX_MONTHS} months)"
        )
    return start, end


def published_in_window(from_period: str, to_period: str) -> list:
    return list(
        Publication.objects.filter(
            status=PublicationStatus.published,
            published_at__isnull=False,
            year_month__range=(
                month_start(from_period),
                month_start(to_period),
            ),
        ).order_by("year_month")
    )


def raster_values(publications, administration_id, indicators) -> dict:
    """{(period, indicator): value} for the window.

    ponytail: the hub has no per-indicator raster store (one ``Raster`` per
    publication, no ESI/EVI2/SM/SPI breakdown), so there is nothing to read.
    Returns empty; cards and series then render null values. This is the one
    place a future per-indicator table would plug in.
    """
    return {}


def _change_pct(value, previous):
    """Signed percent change, or None when there is no meaningful ratio.

    None rather than 0 when the previous month is missing or zero — the card
    then omits its delta row instead of claiming "no change".
    """
    if value is None or not previous:
        return None
    return round((value - previous) / previous * 100, 1)


def build_cards(period, previous_period, values, indicators) -> list:
    cards = []
    for indicator in indicators:
        value = values.get((period, indicator))
        previous = (
            values.get((previous_period, indicator))
            if previous_period
            else None
        )
        meta = {
            "period": period,
            "previous": previous,
            "previous_period": (
                previous_period if previous is not None else None
            ),
            "change_pct": _change_pct(value, previous),
        }
        if value is None:
            # Distinguish "this index has no raster for the latest published
            # month" from "nothing was published in the window at all".
            meta["reason"] = (
                "no_raster_data" if period else "no_published_data_in_window"
            )
        cards.append(
            {
                "key": indicator,
                "label": RasterIndicatorTypes.FieldStr[indicator],
                "value": value,
                "units": PCT_RANK_UNITS,
                "meta": meta,
            }
        )
    return cards


def build_series(periods, values, indicators) -> list:
    return [
        {
            "key": indicator,
            "label": RasterIndicatorTypes.FieldStr[indicator],
            "units": PCT_RANK_UNITS,
            "data": [
                {"period": period, "value": values.get((period, indicator))}
                for period in periods
            ],
        }
        for indicator in indicators
    ]


def _base(administration) -> dict:
    return {
        "key": administration.pk,
        "label": administration.name,
        "group": administration.region,
    }


def administration_stats(administration) -> dict:
    """Header context + D-class history strip + the metric cards.

    Range-independent, so the frontend fetches it once per administration
    while /series re-fetches on every picker change (design D-2).
    """
    base = _base(administration)
    base["value"] = {
        "zone": administration.zone,
        "dclass": current_dclass(administration),
    }
    if not has_published_publication():
        base["data"] = None
        base["breakdown"] = None
        base["meta"] = {"reason": "no_published_data"}
        return base

    from_period, to_period = resolve_window()
    publications = published_in_window(from_period, to_period)
    periods = month_range(from_period, to_period)
    values = raster_values(publications, administration.pk, ALL_INDICATORS)
    categories = {
        _period(publication.year_month): _pluck(
            publication.validated_values, administration.pk, "category"
        )
        for publication in publications
    }
    # The two most recent published months IN THE WINDOW. A publication pause
    # longer than the window leaves both absent, which must render as a blank
    # strip rather than raise.
    latest = publications[-1] if publications else None
    previous = publications[-2] if len(publications) > 1 else None

    base["data"] = build_cards(
        _period(latest.year_month) if latest else None,
        _period(previous.year_month) if previous else None,
        values,
        ALL_INDICATORS,
    )
    base["breakdown"] = {
        "group": "dclass_history",
        "data": [
            {"period": period, "value": categories.get(period)}
            for period in periods
        ],
    }
    base["meta"] = {
        "period": _period(latest.year_month) if latest else None,
        "last_updated": latest.published_at if latest else None,
        "from": from_period,
        "to": to_period,
        "months": len(periods),
    }
    return base


def administration_series(
    administration, from_month=None, to_month=None, indicators=None
) -> dict:
    """The chart series. Each chart owns its own date picker, so this is
    range- and indicator-filterable independently of /stats."""
    base = _base(administration)
    indicators = indicators or ALL_INDICATORS
    from_period, to_period = resolve_window(from_month, to_month)
    publications = published_in_window(from_period, to_period)
    periods = month_range(from_period, to_period)
    values = raster_values(publications, administration.pk, indicators)
    base["data"] = build_series(periods, values, indicators)
    base["meta"] = {
        "from": from_period,
        "to": to_period,
        "months": len(periods),
        "indicators": indicators,
    }
    return base
