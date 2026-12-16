"""Weather-off confidence contract for the review queue (DIH-10 Phase C, D-5).

The review-queue rows carry a per-administration ``confidence`` score only when
the ``weather`` module is on AND its confidence backend can run. With weather
off every row is ``confidence: null`` and ``meta.confidence_enabled`` is false,
so the frontend renders progress-only. With weather on but the component-raster
backend absent (the generic hub's state today) the queue must degrade to the
same nulls rather than erroring — and ``meta.confidence_enabled`` is false
there too, so the Confidence column is hidden instead of rendered empty.
"""
from django.test import TestCase, override_settings

from api.v1.v1_publication.models import Administration, Publication
from api.v1.v1_publication.review.serializers import ReviewMetaSerializer
from api.v1.v1_publication.review.utils import build_rows, build_stats


class ReviewConfidenceContractTest(TestCase):
    def setUp(self):
        self.a1 = Administration.objects.create(name="One", region="R1")
        self.a2 = Administration.objects.create(name="Two", region="R2")
        self.publication = Publication.objects.create(
            cdi_geonode_id=1,
            year_month="2025-01-01",
            due_date="2025-02-28",
            initial_values=[
                {"administration_id": self.a1.pk, "category": 1, "value": 0.2},
                {"administration_id": self.a2.pk, "category": 4, "value": 0.8},
            ],
        )

    @override_settings(DIH_MODULES=["datasets"])  # weather off
    def test_weather_off_rows_carry_null_confidence(self):
        rows = build_rows(self.publication)
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertIsNone(row["confidence"])
            self.assertIsNone(row["stations_vs_satellite"])

    @override_settings(DIH_MODULES=["datasets"])  # weather off
    def test_weather_off_meta_confidence_disabled(self):
        meta = ReviewMetaSerializer(
            self.publication, context={"total": 2}
        ).data
        self.assertFalse(meta["confidence_enabled"])

    @override_settings(DIH_MODULES=["datasets"])  # weather off
    def test_weather_off_no_bulk_accept_candidates(self):
        # high_confidence drives the bulk-accept banner; with no confidence
        # band it must be zero so the banner collapses.
        stats = build_stats(build_rows(self.publication))
        self.assertEqual(stats["high_confidence"]["value"], 0)

    @override_settings(DIH_MODULES=None)  # weather on (all modules)
    def test_weather_on_without_rasters_degrades_not_errors(self):
        # The hub stores no per-indicator component rasters, so the confidence
        # framework cannot run; build_rows must degrade to null, never raise.
        rows = build_rows(self.publication)
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertIsNone(row["confidence"])
        # And with no usable confidence the flag is false, so the frontend
        # hides the Confidence column rather than showing one full of dashes.
        meta = ReviewMetaSerializer(
            self.publication, context={"total": 2}
        ).data
        self.assertFalse(meta["confidence_enabled"])
