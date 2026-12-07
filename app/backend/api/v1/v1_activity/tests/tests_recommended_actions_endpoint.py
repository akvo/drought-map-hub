from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from api.v1.v1_users.models import SystemUser
from api.v1.v1_users.constants import UserRoleTypes
from api.v1.v1_publication.models import (
    Administration,
    Publication,
    PublicationStatus,
)
from api.v1.v1_publication.constants import DroughtCategory
from api.v1.v1_indicators.models import Indicator
from api.v1.v1_activity.models import ResponseActivity
from api.v1.v1_activity.constants import (
    ActivityStatus,
    ActivityResponseType,
    ActivitySector,
)


@override_settings(USE_TZ=False, TEST_ENV=True)
class RecommendedActionsTestCase(APITestCase):
    def _activity(self, code, sector, response_type, triggers):
        return ResponseActivity.objects.create(
            code=code,
            title=code,
            sector=sector,
            status=ActivityStatus.active,
            response_type=response_type,
            triggers=triggers,
        )

    def setUp(self):
        # The four active activities are created directly (the hub ships no
        # activity-library CSV for the seeder to read). Triggers mirror the
        # sample library the reference project seeds.
        self._activity(
            "ACT-WASH-1",
            ActivitySector.wash,
            ActivityResponseType.institutional,
            {
                "dclass": {"class": 3, "months": 3},
                "vuln": {"op": 1, "value": 2},
                "exp": [{"indicator": "population", "op": 1, "value": 2000}],
                "other": None,
            },
        )
        self._activity(
            "ACT-FOOD-1",
            ActivitySector.food,
            ActivityResponseType.institutional,
            {
                "dclass": {"class": 4, "months": 2},
                "vuln": {"op": 1, "value": 3},
                "exp": [
                    {"indicator": "cattle", "op": 1, "value": 1500},
                    {"indicator": "cropland", "op": 1, "value": 3000},
                ],
                "other": None,
            },
        )
        self._activity(
            "ACT-HEALTH-1",
            ActivitySector.health,
            ActivityResponseType.public,
            {
                "dclass": {"class": 3, "months": 4},
                "vuln": {"op": 1, "value": 3},
                "exp": [{"indicator": "population", "op": 1, "value": 1000}],
                "other": None,
            },
        )
        self._activity(
            "ACT-COORD-1",
            ActivitySector.coord,
            ActivityResponseType.institutional,
            {
                "dclass": {"class": 4, "months": 1},
                "vuln": None,
                "exp": [],
                "other": "Escalate when multiple sectors trigger",
            },
        )

        self.viewer = SystemUser.objects.create(
            email="v@x.org", name="Viewer", role=UserRoleTypes.reviewer
        )
        self.nkwene = Administration.objects.create(id=101, name="Area A")
        self.sigwe = Administration.objects.create(id=102, name="Area B")
        self.kumethula = Administration.objects.create(id=103, name="Area C")
        self.hosea = Administration.objects.create(id=104, name="Area D")
        Indicator.objects.update_or_create(
            administration=self.nkwene,
            defaults={
                "population": 8956,
                "rainfed_cropland": 2000,
                "cattle": 1364,
                "water_demand": 5000,
                "ipc_phase": 3,
            },
        )
        Indicator.objects.update_or_create(
            administration=self.sigwe,
            defaults={
                "population": 8836,
                "rainfed_cropland": 1500,
                "cattle": 1000,
                "water_demand": 4000,
                "ipc_phase": 3,
            },
        )
        Indicator.objects.update_or_create(
            administration=self.kumethula,
            defaults={
                "population": 15000,
                "rainfed_cropland": 3500,
                "cattle": 2500,
                "water_demand": 8000,
                "ipc_phase": 4,
            },
        )
        Indicator.objects.update_or_create(
            administration=self.hosea,
            defaults={
                "population": 1200,
                "rainfed_cropland": 100,
                "cattle": 50,
                "water_demand": 100,
                "ipc_phase": 1,
            },
        )

        Publication.objects.create(
            year_month="2025-02-01",
            cdi_geonode_id=1,
            due_date="2025-03-01",
            initial_values=[],
            validated_values=[
                {"administration_id": 101, "category": DroughtCategory.d3},
                {"administration_id": 102, "category": DroughtCategory.d2},
                {"administration_id": 103, "category": DroughtCategory.d4},
                {"administration_id": 104, "category": DroughtCategory.d0},
            ],
            status=PublicationStatus.published,
            published_at=timezone.now(),
        )

    def _url(self, adm_id=None):
        base = reverse("recommended-actions", kwargs={"version": "v1"})
        return base if adm_id is None else f"{base}?administration_id={adm_id}"

    def _codes(self, resp):
        return sorted(item["code"] for item in resp.data["recommended"])

    # --- Regression cases (authenticated: public + institutional) --------

    def test_nkwene_d3(self):
        # D3: WASH-1 (pop 8956>=2000), HEALTH-1 (pop>=1000), COORD-1 (D3).
        # FOOD-1 fails: cattle 1364 < 1500.
        self.client.force_authenticate(self.viewer)
        resp = self.client.get(self._url(101))
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(
            self._codes(resp), ["ACT-COORD-1", "ACT-HEALTH-1", "ACT-WASH-1"]
        )

    def test_sigwe_d2(self):
        # D2: WASH-1 and HEALTH-1 (both D2 gates, pop ok). FOOD-1/COORD-1
        # need D3.
        self.client.force_authenticate(self.viewer)
        resp = self.client.get(self._url(102))
        self.assertEqual(self._codes(resp), ["ACT-HEALTH-1", "ACT-WASH-1"])

    def test_kumethula_d4_all_fire(self):
        # D4: FOOD-1 fires (cattle 2500>=1500, cropland 3500>=3000);
        # all four fire.
        self.client.force_authenticate(self.viewer)
        resp = self.client.get(self._url(103))
        self.assertEqual(
            self._codes(resp),
            ["ACT-COORD-1", "ACT-FOOD-1", "ACT-HEALTH-1", "ACT-WASH-1"],
        )

    def test_hosea_d0_none_fire(self):
        # D0 is below every activity's dclass gate -> empty.
        self.client.force_authenticate(self.viewer)
        resp = self.client.get(self._url(104))
        self.assertEqual(resp.data["recommended"], [])

    # --- response_type gating by auth (D-5) ------------------------------

    def test_anonymous_sees_public_only(self):
        # Same as Nkwene D3 but anonymous: only the public HEALTH-1.
        resp = self.client.get(self._url(101))
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(self._codes(resp), ["ACT-HEALTH-1"])

    # --- matched_on shape ------------------------------------------------

    def test_matched_on_reports_unavailable_dimensions(self):
        self.client.force_authenticate(self.viewer)
        resp = self.client.get(self._url(101))
        wash = next(
            i for i in resp.data["recommended"] if i["code"] == "ACT-WASH-1"
        )
        matched = wash["matched_on"]
        self.assertTrue(matched["dclass"]["pass"])
        self.assertEqual(
            matched["dclass"]["actual_category"], DroughtCategory.d3
        )
        self.assertEqual(matched["vuln"]["source"], "unavailable")
        exp = matched["exp"][0]
        self.assertEqual(exp["indicator"], "population")
        self.assertEqual(exp["actual"], 8956)
        self.assertTrue(exp["pass"])

    # --- errors / empties ------------------------------------------------

    def test_missing_param_400(self):
        self.client.force_authenticate(self.viewer)
        resp = self.client.get(self._url())
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_non_integer_param_400(self):
        self.client.force_authenticate(self.viewer)
        resp = self.client.get(f"{self._url()}?administration_id=abc")
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_unknown_admin_404(self):
        self.client.force_authenticate(self.viewer)
        resp = self.client.get(self._url(999999))
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)

    def test_no_published_map_empty(self):
        Publication.objects.all().delete()
        self.client.force_authenticate(self.viewer)
        resp = self.client.get(self._url(101))
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data["recommended"], [])
        self.assertIsNone(resp.data["drought_category"])
