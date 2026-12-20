import logging

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from api.v1.v1_publication.models import Administration, Publication
from api.v1.v1_setup.models import SiteConfig, Organization
from api.v1.v1_users.models import SystemUser, Ability
from utils.soft_deletes_model import SoftDeletesQuerySet

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    """Reset instance setup so the setup wizard runs again (dev/testing).

    Deletes SiteConfig + Organization (the "configured" marker is
    ``SiteConfig.objects.exists()``), all Publication rows (hard, so no
    soft-deleted rows linger into a fresh instance; cascades to Review +
    ValidationDecision), and all Administration rows so the wizard re-seeds
    the admin tree; dropping an Administration cascades to its
    Indicator/weather/dataset/iks rows. With ``--with-users`` it also removes
    all SystemUser accounts so the wizard's admin/reviewer step can re-run
    with the same emails. Destructive: confirmation is required unless
    ``--noinput`` is passed.
    """

    help = "Reset instance setup (SiteConfig/Org) so the wizard re-runs."

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--noinput",
            action="store_true",
            help="Skip the interactive confirmation prompt.",
        )
        parser.add_argument(
            "--with-users",
            action="store_true",
            help="Also delete all SystemUser accounts (fresh admin/reviewers).",
        )

    def handle(self, *args, **options) -> None:
        with_users: bool = options["with_users"]
        site_count = SiteConfig.objects.count()
        org_count = Organization.objects.count()
        admin_count = Administration.objects.count()
        # Publication soft-deletes too; count every row so the hard delete
        # below clears already-soft-deleted publications as well.
        pub_count = SoftDeletesQuerySet(Publication).count()
        # Setup re-seeds abilities; leaving them triggers a duplicate-key
        # 500 when the wizard re-runs generate_roles_n_abilities_seeder.
        ability_count = Ability.objects.count()
        # SystemUser soft-deletes, so .objects hides already-deleted rows
        # whose unique email still blocks re-registration. Count/hard-delete
        # every row (SoftDeletesQuerySet with no filter = all rows).
        all_users = SoftDeletesQuerySet(SystemUser)
        user_count = all_users.count() if with_users else 0

        self.stdout.write(
            "This will delete: "
            f"{site_count} SiteConfig, {org_count} Organization, "
            f"{ability_count} Ability, {admin_count} Administration, "
            f"{pub_count} Publication"
            + (f", {user_count} SystemUser" if with_users else "")
            + "."
        )

        if not options["noinput"]:
            answer = input('Type "yes" to continue: ')
            if answer.strip().lower() != "yes":
                raise CommandError("Aborted.")

        with transaction.atomic():
            SiteConfig.objects.all().delete()
            Organization.objects.all().delete()
            Ability.objects.all().delete()
            # Hard delete so no soft-deleted publication survives into the new
            # instance. Cascades to Review + ValidationDecision; the source
            # Raster is kept (Publication.raster is SET_NULL).
            SoftDeletesQuerySet(Publication).delete(hard=True)
            if with_users:
                SoftDeletesQuerySet(SystemUser).delete(hard=True)
            # After the users: SystemUser.administration is on_delete=PROTECT
            # (observers), so any user must be gone first. Cascades to each
            # administration's Indicator/weather/dataset/iks rows.
            Administration.objects.all().delete()

        logger.info(
            "reset_setup: removed %s SiteConfig, %s Organization, "
            "%s Ability, %s Administration, %s Publication, %s users",
            site_count,
            org_count,
            ability_count,
            admin_count,
            pub_count,
            user_count,
        )
        self.stdout.write(
            self.style.SUCCESS(
                "Setup reset. Clear the browser 'appConfig' cookie (or use "
                "a fresh/incognito window) so the app redirects to /setup."
            )
        )
