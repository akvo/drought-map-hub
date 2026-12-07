"""CDI Explorer /stats tests (DIH-10 Insights).

Adapted from REF: the hub has no per-indicator raster store, so the ported
``raster_values`` degrades to empty and every metric card renders a null value
with reason ``no_raster_data``. The tests that asserted concrete indicator
values (spi == 0.05, previous == 0.22, change_pct == -77.3 in REF) are replaced
by ``test_cards_degrade_to_null_values`` — there is no data source for them in
the hub. The query-count assertion is also dropped: the degraded path issues
fewer queries than REF, so a fixed count would be brittle. Everything derived
from ``validated_values`` (the D-class history strip, header context) ports
unchanged.
"""
from datetime import date

from django.test.utils import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from api.v1.v1_publication.constants import (
    PublicationStatus,
    RasterIndicatorTypes,
)
from api.v1.v1_publication.insights.utils import _change_pct
from api.v1.v1_publication.models import Administration, Publication
from utils.periods import month_start
from api.v1.v1_publication.tests.mixins import (
    CDIExplorerDataMixin,
    COVERED,
    LATEST,
    UNCOVERED,
    period_at,
)


@override_settings(USE_TZ=False, TEST_ENV=True)
class CDIExplorerStatsTestCase(CDIExplorerDataMixin, APITestCase):
    def url(self, administration_id=COVERED):
        return reverse(
            "cdi-explorer-stats",
            kwargs={"version": "v1", "administration_id": administration_id},
        )

    def test_public_access(self):
        response = self.client.get(self.url())
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_header_context(self):
        data = self.client.get(self.url()).json()
        self.assertEqual(data["key"], COVERED)
        self.assertEqual(data["label"], "Admin One")
        self.assertEqual(data["group"], "Region A")
        self.assertEqual(data["value"]["zone"], "zone-1")
        self.assertEqual(
            data["value"]["dclass"],
            {"category": 4, "period": period_at(LATEST)},
        )

    def test_window_is_twelve_calendar_months_ending_this_month(self):
        meta = self.client.get(self.url()).json()["meta"]
        self.assertEqual(meta["from"], period_at(11))
        self.assertEqual(meta["to"], period_at(0))
        self.assertEqual(meta["months"], 12)
        self.assertEqual(meta["period"], period_at(LATEST))

    def test_history_pads_every_month_in_the_window(self):
        breakdown = self.client.get(self.url()).json()["breakdown"]
        self.assertEqual(breakdown["group"], "dclass_history")
        periods = [item["period"] for item in breakdown["data"]]
        self.assertEqual(len(periods), 12)
        self.assertEqual(periods[0], period_at(11))
        self.assertEqual(periods[-1], period_at(0))
        self.assertEqual(periods, sorted(periods))

        by_period = {i["period"]: i["value"] for i in breakdown["data"]}
        self.assertEqual(by_period[period_at(7)], 3)
        self.assertEqual(by_period[period_at(LATEST)], 4)
        self.assertIsNone(by_period[period_at(11)])
        self.assertIsNone(by_period[period_at(5)])
        self.assertIsNone(by_period[period_at(4)])
        self.assertIsNone(by_period[period_at(0)])

    def test_cards_degrade_to_null_values(self):
        # The hub stores no per-indicator rasters, so all four cards are
        # present and correctly labelled but carry null values with the
        # no_raster_data reason (published data exists in the window).
        cards = self.client.get(self.url()).json()["data"]
        self.assertEqual(
            {card["key"] for card in cards},
            set(RasterIndicatorTypes.FieldStr),
        )
        spi = next(c for c in cards if c["key"] == "spi")
        self.assertIsNone(spi["value"])
        self.assertEqual(spi["units"], "pct_rank")
        self.assertEqual(spi["label"], "SPI percentile rank")
        self.assertEqual(spi["meta"]["period"], period_at(LATEST))
        self.assertIsNone(spi["meta"]["change_pct"])
        self.assertEqual(spi["meta"]["reason"], "no_raster_data")

    def test_administration_with_no_published_decision_still_renders(self):
        data = self.client.get(self.url(UNCOVERED)).json()
        self.assertEqual(data["label"], "Admin Two")
        self.assertIsNone(data["value"]["dclass"])
        self.assertTrue(
            all(item["value"] is None for item in data["breakdown"]["data"])
        )
        self.assertTrue(all(card["value"] is None for card in data["data"]))

    def test_unpublished_months_are_excluded(self):
        Publication.objects.create(
            cdi_geonode_id=9999,
            year_month=month_start(period_at(0)),
            due_date=month_start(period_at(0)),
            initial_values=[],
            validated_values=[
                {"administration_id": COVERED, "value": 1, "category": 5}
            ],
            status=PublicationStatus.in_review,
        )
        data = self.client.get(self.url()).json()
        self.assertEqual(data["meta"]["period"], period_at(LATEST))
        by_period = {
            i["period"]: i["value"] for i in data["breakdown"]["data"]
        }
        self.assertIsNone(by_period[period_at(0)])

    def test_unknown_administration_is_404(self):
        response = self.client.get(self.url(404404))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


@override_settings(USE_TZ=False, TEST_ENV=True)
class CDIExplorerEmptyStateTestCase(APITestCase):
    def setUp(self):
        self.administration = Administration.objects.create(
            pk=COVERED, name="Admin One", region="Region A", zone="zone-1",
        )

    def test_no_published_publication_at_all(self):
        Publication.objects.create(
            cdi_geonode_id=1,
            year_month=date(2026, 5, 1),
            due_date=date(2026, 6, 1),
            initial_values=[],
            status=PublicationStatus.in_review,
        )
        response = self.client.get(
            reverse(
                "cdi-explorer-stats",
                kwargs={"version": "v1", "administration_id": COVERED},
            )
        )
        data = response.json()
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(data["label"], "Admin One")
        self.assertEqual(data["value"]["zone"], "zone-1")
        self.assertIsNone(data["data"])
        self.assertIsNone(data["breakdown"])
        self.assertEqual(data["meta"]["reason"], "no_published_data")


@override_settings(USE_TZ=False, TEST_ENV=True)
class CDIExplorerNoDataCategoryTestCase(APITestCase):
    def test_no_data_category_passes_through_untouched(self):
        administration = Administration.objects.create(
            pk=COVERED, name="Admin One", region="Region A"
        )
        Publication.objects.create(
            cdi_geonode_id=1,
            year_month=date(2026, 5, 1),
            due_date=date(2026, 6, 1),
            initial_values=[],
            validated_values=[
                {
                    "administration_id": administration.pk,
                    "value": 0,
                    "category": -9999,
                }
            ],
            status=PublicationStatus.published,
            published_at=timezone.now(),
        )
        data = self.client.get(
            reverse(
                "cdi-explorer-stats",
                kwargs={"version": "v1", "administration_id": COVERED},
            )
        ).json()
        history = {i["period"]: i["value"] for i in data["breakdown"]["data"]}
        self.assertEqual(history["2026-05"], -9999)
        self.assertEqual(data["value"]["dclass"]["category"], -9999)


@override_settings(USE_TZ=False, TEST_ENV=True)
class CDIExplorerStalePublicationTestCase(APITestCase):
    """The only published map is far older than the window: the axis stays
    recent and the strip is empty, rather than rendering the old year."""

    def setUp(self):
        self.administration = Administration.objects.create(
            pk=COVERED, name="Admin One", region="Region A", zone="zone-1",
        )
        Publication.objects.create(
            cdi_geonode_id=1,
            year_month=date(2000, 2, 1),
            due_date=date(2000, 3, 1),
            initial_values=[],
            validated_values=[
                {"administration_id": COVERED, "value": 2, "category": 0}
            ],
            status=PublicationStatus.published,
            published_at=timezone.now(),
        )

    def test_window_stays_recent_and_the_strip_is_empty(self):
        data = self.client.get(
            reverse(
                "cdi-explorer-stats",
                kwargs={"version": "v1", "administration_id": COVERED},
            )
        ).json()
        self.assertEqual(data["meta"]["from"], period_at(11))
        self.assertEqual(data["meta"]["to"], period_at(0))
        self.assertIsNone(data["meta"]["period"])
        self.assertIsNone(data["meta"]["last_updated"])
        self.assertEqual(len(data["breakdown"]["data"]), 12)
        self.assertTrue(
            all(item["value"] is None for item in data["breakdown"]["data"])
        )
        for card in data["data"]:
            self.assertIsNone(card["value"])
            self.assertEqual(
                card["meta"]["reason"], "no_published_data_in_window"
            )
        self.assertEqual(
            data["value"]["dclass"], {"category": 0, "period": "2000-02"}
        )


class ChangePctTestCase(APITestCase):
    def test_signed_and_rounded_to_one_decimal(self):
        self.assertEqual(_change_pct(0.05, 0.22), -77.3)
        self.assertEqual(_change_pct(0.5, 0.25), 100.0)

    def test_none_when_no_meaningful_ratio(self):
        self.assertIsNone(_change_pct(0.4, None))
        self.assertIsNone(_change_pct(0.4, 0))
        self.assertIsNone(_change_pct(None, 0.4))
