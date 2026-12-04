"""Published-publication read helpers shared by optional modules (DIH-10).

Only the two helpers the ``v1_weather`` module needs are ported here, adapted
to the hub's publication schema (``Publication.validated_values`` keyed by
``administration_id``). Everything is derived from PUBLISHED publications only
(design D-4): serving an unpublished month would leak a map still under review.

ponytail: the full CDI Explorer helpers (metric cards, series, D-class strip)
live in REF's ``insights/utils.py`` and depend on a per-indicator component
``PublicationRaster`` table the hub does not have. They land with the Insights
backend (Phase D), which is when that table earns its migration.
"""
from datetime import date

from api.v1.v1_publication.constants import PublicationStatus
from api.v1.v1_publication.models import Publication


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
