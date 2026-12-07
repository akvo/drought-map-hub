"""Shared test fixtures for the CDI Explorer (DIH-10 Insights).

Adapted from REF: the hub has no per-indicator ``PublicationRaster`` table, so
this seeds only published publications with ``validated_values`` (the D-class
history strip's data source). The per-indicator raster rows REF seeded are
dropped — there is no model for them, and the ported ``raster_values``
degrades to empty, so the metric cards and index series render null regardless.
"""
from django.utils import timezone

from api.v1.v1_publication.constants import PublicationStatus
from api.v1.v1_publication.models import Administration, Publication
from utils.periods import month_start, shift_period

COVERED = 101  # has published data in the window
UNCOVERED = 102  # never appears in any published month


def period_at(offset: int) -> str:
    """'YYYY-MM' `offset` months back from the current month."""
    return shift_period(timezone.now().date().strftime("%Y-%m"), -offset)


LATEST = 1
PREVIOUS = 2
DECISIONLESS = 4
PUBLISHED_OFFSETS = [7, 6, DECISIONLESS, PREVIOUS, LATEST]
COVERED_OFFSETS = [7, 6, PREVIOUS, LATEST]
CATEGORY_BY_OFFSET = {7: 3, 6: 5, PREVIOUS: 0, LATEST: 4}


class CDIExplorerDataMixin:
    """Seeds five published months for the covered administration inside the
    current window, with one gap, one decision-less month and a second
    administration that never appears.
    """

    def setUp(self):
        super().setUp()
        self.administration = Administration.objects.create(
            pk=COVERED,
            name="Admin One",
            region="Region A",
            zone="zone-1",
        )
        self.uncovered = Administration.objects.create(
            pk=UNCOVERED, name="Admin Two", region="Region B"
        )
        self.publications = {
            period_at(offset): self._publish(offset, index)
            for index, offset in enumerate(PUBLISHED_OFFSETS)
        }

    def _publish(self, offset, index):
        covered = offset in COVERED_OFFSETS
        period = period_at(offset)
        return Publication.objects.create(
            cdi_geonode_id=1000 + index,
            year_month=month_start(period),
            due_date=month_start(period),
            initial_values=[],
            validated_values=(
                [
                    {
                        "administration_id": COVERED,
                        "value": 2,
                        "category": CATEGORY_BY_OFFSET[offset],
                    }
                ]
                if covered
                else []
            ),
            status=PublicationStatus.published,
            published_at=timezone.now(),
        )
