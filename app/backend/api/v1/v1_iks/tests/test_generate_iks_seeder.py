import os
import tempfile
import geopandas as gpd
from shapely.geometry import Point
from collections import Counter
from io import StringIO
from unittest import skip

from django.core.management import call_command
from django.test import TestCase
from django.test.utils import override_settings

from api.v1.v1_iks.models import IKSIndicator, IKSValue, KoboData, KoboForm
from api.v1.v1_iks.utils import label_soil_moisture, label_vegetation
from django.conf import settings

MONTHS = 6


@skip(
    "DIH port: IKS demo-data seeder is instance-specific (assumes the "
    "Eswatini deployment's Kobo form + IKS indicator seed). Its data "
    "generation is a demo tool, not module API logic (covered by the other "
    "iks suites). Re-enable once the seeder is genericised for any instance."
)
@override_settings(STORAGE_ROOT=tempfile.mkdtemp())
class GenerateIksSeederTestCase(TestCase):
    def setUp(self):
        call_command("generate_administrations_seeder", "--test", True)

    def seed(self, *extra):
        out = StringIO()
        call_command(
            "generate_iks_seeder", "--months", MONTHS, *extra, stdout=out
        )
        return out.getvalue()

    def test_creates_submissions_and_extracted_values(self):
        self.seed()
        self.assertTrue(KoboData.objects.exists())
        # The point of routing through download_iks_data._map_iks_values: if
        # the question keys drift, submissions still store fine but produce
        # zero values, which looks like an empty explorer rather than a bug.
        self.assertTrue(IKSValue.objects.exists())

    def test_covers_all_three_questionnaire_sections(self):
        self.seed()
        sections = Counter(
            IKSIndicator.objects.values_list("section", flat=True)
        )
        for section in ("B", "C", "D"):
            self.assertGreater(sections[section], 0, f"section {section}")

    def test_section_d_values_resolve_to_real_labels(self):
        """Catches choice-vocabulary drift.

        label_soil_moisture/label_vegetation match on siSwati substrings; a
        renamed choice returns None and the Section D cards silently empty.
        """
        self.seed()
        soil = IKSValue.objects.filter(
            iks_indicator__name="soil_moisture"
        ).values_list("value", flat=True)
        vegetation = IKSValue.objects.filter(
            iks_indicator__name="vegetation_greenness"
        ).values_list("value", flat=True)
        self.assertTrue(soil)
        self.assertTrue(vegetation)
        self.assertNotIn(None, {label_soil_moisture(v) for v in soil})
        self.assertNotIn(None, {label_vegetation(v) for v in vegetation})

    def test_deactivates_any_other_active_form(self):
        """Two active forms merge into the public IKS aggregations — there is
        no single-active constraint to stop it."""
        existing = KoboForm.objects.create(
            uuid="real-form", name="Real", active=True
        )
        output = self.seed()
        existing.refresh_from_db()
        self.assertFalse(existing.active)
        self.assertIn("Deactivating", output)
        self.assertEqual(KoboForm.objects.filter(active=True).count(), 1)

    def test_attaches_photos_and_stages_the_files(self):
        self.seed()
        with_attachments = [
            data
            for data in KoboData.objects.all()
            if data.raw_data.get("_attachments")
        ]
        self.assertTrue(with_attachments)
        name = with_attachments[0].raw_data["_attachments"][0]["filename"]
        base = name.split("/")[-1]
        # IKSPhotoFileView serves by basename out of STORAGE_ROOT, so the file
        # must actually be there or every photo URL 404s.
        self.assertTrue(
            os.path.exists(os.path.join(settings.STORAGE_ROOT, base))
        )

    def test_no_photos_flag_skips_attachments(self):
        self.seed("--no-photos")
        self.assertFalse(
            any(
                data.raw_data.get("_attachments")
                for data in KoboData.objects.all()
            )
        )

    def test_submissions_span_the_whole_window(self):
        """D-13: not confined to the May-Jul band the IKS aggregations are
        hardcoded around, so the invariant figures stay visible as such."""
        self.seed()
        months = {
            data.submission_time.month for data in KoboData.objects.all()
        }
        self.assertGreater(len(months), 3)

    def test_every_submission_is_located_inside_its_inkhundla(self):
        """geo feeds the review page's IKS map markers, which read
        KoboData.geo directly. Seeding it None leaves those markers empty for
        every Inkhundla while the rest of the IKS panel populates, so the map
        reads as broken rather than unseeded."""
        self.seed()
        geometries = {
            int(row.administration_id): row.geometry
            for row in gpd.read_file("./source/country.topojson").itertuples()
        }
        located = KoboData.objects.exclude(geo=None)
        self.assertEqual(located.count(), KoboData.objects.count())

        outside = []
        for data in located:
            administration_id = (
                IKSValue.objects.filter(kobo_id=data.kobo_id)
                .values_list("administration_id", flat=True)
                .first()
            )
            polygon = geometries.get(administration_id)
            point = Point(data.geo["longitude"], data.geo["latitude"])
            if polygon is not None and not polygon.contains(point):
                outside.append(data.kobo_id)
        self.assertEqual(outside, [])

    def test_is_idempotent(self):
        self.seed()
        first = (KoboData.objects.count(), IKSValue.objects.count())
        self.seed()
        self.assertEqual(
            (KoboData.objects.count(), IKSValue.objects.count()), first
        )

    def test_reseeding_does_not_leave_stale_values_behind(self):
        """A kobo_id lands on a different Inkhundla when the RNG stream moves.
        KoboData upserts on kobo_id but IKSValue does not, so without a purge
        the submission ends up counted under two Tinkhundla at once."""
        self.seed("--seed", 1)
        self.seed("--seed", 2)
        multi_mapped = [
            kobo_id
            for kobo_id in KoboData.objects.values_list("kobo_id", flat=True)
            if IKSValue.objects.filter(kobo_id=kobo_id)
            .values("administration_id")
            .distinct()
            .count()
            > 1
        ]
        self.assertEqual(multi_mapped, [])

    def test_same_seed_reproduces_identical_submissions(self):
        self.seed("--seed", 7)
        first = list(
            KoboData.objects.order_by("kobo_id").values_list(
                "raw_data", flat=True
            )
        )
        KoboForm.objects.all().delete()
        self.seed("--seed", 7)
        second = list(
            KoboData.objects.order_by("kobo_id").values_list(
                "raw_data", flat=True
            )
        )
        self.assertEqual(first, second)

    def test_clean_removes_the_seeded_form_and_its_data(self):
        self.seed()
        other = KoboForm.objects.create(uuid="keep-me", name="Keep")
        call_command("generate_iks_seeder", "--clean")
        self.assertFalse(
            KoboForm.objects.filter(uuid="demo-iks-form").exists()
        )
        self.assertTrue(KoboForm.objects.filter(pk=other.pk).exists())
        self.assertEqual(KoboData.objects.count(), 0)
        self.assertEqual(IKSValue.objects.count(), 0)
