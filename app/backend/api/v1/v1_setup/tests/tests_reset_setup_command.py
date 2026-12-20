from datetime import date
from unittest import mock

from django.test import TestCase
from django.test.utils import override_settings
from django.core.management import call_command
from django.core.management.base import CommandError

from api.v1.v1_publication.models import (
    Administration,
    Publication,
    Raster,
    Review,
    ValidationDecision,
)
from api.v1.v1_setup.models import SiteConfig, Organization
from api.v1.v1_users.constants import UserRoleTypes
from api.v1.v1_users.models import SystemUser, Ability


@override_settings(USE_TZ=False, TEST_ENV=True)
class ResetSetupCommandTests(TestCase):
    """reset_setup wipes the "configured" state so the wizard re-runs."""

    def setUp(self) -> None:
        SiteConfig.objects.create(uuid="cfg-1", name="Eswatini")
        Organization.objects.create(name="Host", is_host=True)
        Ability.objects.create(
            role=UserRoleTypes.admin, action="manage", subject="Publication"
        )
        self.administration = Administration.objects.create(
            name="District One", region="North"
        )
        # Raster must survive (Publication.raster is SET_NULL).
        self.raster = Raster.objects.create(
            category="cdi-raster-map",
            title="CDI 2025-01",
            year_month=date(2025, 1, 1),
        )
        self.publication = Publication.objects.create(
            year_month=date(2025, 1, 1),
            cdi_geonode_id=12345,
            initial_values=[{"administration_id": 1, "value": 10}],
            due_date=date(2025, 2, 1),
            raster=self.raster,
        )
        self.user = SystemUser.objects._create_user(
            email="reviewer@example.com", password="pass", name="Rev"
        )
        # Children that must cascade with the hard publication delete.
        Review.objects.create(
            publication=self.publication, user=self.user
        )
        ValidationDecision.objects.create(
            publication=self.publication, administration=self.administration
        )

    def test_reset_wipes_config_rows_keeps_users(self) -> None:
        call_command("reset_setup", noinput=True)

        self.assertEqual(SiteConfig.objects.count(), 0)
        self.assertEqual(Organization.objects.count(), 0)
        self.assertEqual(Ability.objects.count(), 0)
        self.assertEqual(Administration.objects.count(), 0)
        # Publication hard-deleted; children cascade; source Raster kept.
        self.assertEqual(Publication.objects_with_deleted.count(), 0)
        self.assertEqual(Review.objects.count(), 0)
        self.assertEqual(ValidationDecision.objects.count(), 0)
        self.assertTrue(Raster.objects.filter(pk=self.raster.pk).exists())
        # Without --with-users the account stays.
        self.assertTrue(SystemUser.objects.filter(pk=self.user.pk).exists())

    def test_reset_hard_deletes_already_soft_deleted_publication(self) -> None:
        self.publication.delete()  # soft delete
        self.assertEqual(Publication.objects.count(), 0)
        self.assertEqual(Publication.objects_with_deleted.count(), 1)

        call_command("reset_setup", noinput=True)

        self.assertEqual(Publication.objects_with_deleted.count(), 0)

    def test_reset_with_users_deletes_protecting_user_first(self) -> None:
        # SystemUser.administration is PROTECT, so the user must go before
        # the administration it points at.
        observer = SystemUser.objects._create_user(
            email="obs@example.org",
            password="pass",
            name="Obs",
            role=UserRoleTypes.observer,
            administration=self.administration,
        )

        call_command("reset_setup", noinput=True, with_users=True)

        self.assertEqual(SystemUser.objects_with_deleted.count(), 0)
        self.assertEqual(Administration.objects.count(), 0)
        self.assertFalse(
            SystemUser.objects.filter(pk=observer.pk).exists()
        )

    def test_reset_hard_deletes_already_soft_deleted_user(self) -> None:
        self.user.delete()  # soft delete; unique email would still block
        self.assertEqual(SystemUser.objects.count(), 0)
        self.assertEqual(SystemUser.objects_with_deleted.count(), 1)

        call_command("reset_setup", noinput=True, with_users=True)

        self.assertEqual(SystemUser.objects_with_deleted.count(), 0)

    def test_reset_aborts_on_negative_confirmation(self) -> None:
        with mock.patch("builtins.input", return_value="no"):
            with self.assertRaises(CommandError):
                call_command("reset_setup")

        # Nothing deleted on abort.
        self.assertEqual(SiteConfig.objects.count(), 1)
        self.assertEqual(Publication.objects.count(), 1)

    def test_reset_proceeds_on_yes_confirmation(self) -> None:
        with mock.patch("builtins.input", return_value="yes"):
            call_command("reset_setup")

        self.assertEqual(SiteConfig.objects.count(), 0)
        self.assertEqual(Publication.objects_with_deleted.count(), 0)
