import json
import logging
from datetime import timezone as dt_timezone
from urllib.parse import quote

import requests
from django.core.management.base import BaseCommand
from django.conf import settings
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from shapely.geometry import Point
import geopandas as gpd

from api.v1.v1_iks.models import (
    KoboAdapter,
    KoboForm,
    KoboData,
    IKSIndicator,
    IKSValue,
)
from api.v1.v1_publication.models import Administration
from api.v1.v1_jobs.models import Jobs
from api.v1.v1_jobs.constants import JobStatus, JobTypes
from django_q.tasks import async_task

logger = logging.getLogger(__name__)


def download_attachment(download_url, save_path, username=None, password=None):
    """Downloads an attachment from Kobo Toolbox."""
    try:
        auth = (username, password) if username and password else None
        response = requests.get(download_url, auth=auth, timeout=30)
        if response.status_code == 200:
            with open(save_path, "wb") as f:
                f.write(response.content)
            logger.info(f"Successfully downloaded attachment to {save_path}")
            return True
        else:
            logger.error(
                f"Kobo status {response.status_code} for {download_url}"
            )
    except Exception as e:
        logger.error(f"Failed attachment {download_url}: {str(e)}")
    return False


class Command(BaseCommand):
    help = "Download and sync IKS data from Kobo Toolbox"

    def add_arguments(self, parser):
        parser.add_argument(
            "--reprocess",
            action="store_true",
            help=(
                "Re-extract IKS values from submissions already stored in "
                "the DB, without fetching from Kobo. Needed after the "
                "extractor learns a new question: the sync cursor only moves "
                "forward, so already-pulled submissions are never re-read on "
                "their own."
            ),
        )

    def handle(self, *args, **options):
        if options.get("reprocess"):
            self._reprocess()
            return

        # 1. Load active KoboAdapter
        adapter = (
            KoboAdapter.objects.filter(active=True)
            .order_by("-updated_at")
            .first()
        )
        if not adapter:
            self.stdout.write(
                self.style.WARNING("No active KoboAdapter found.")
            )
            return

        # 2. Load active forms
        forms = KoboForm.objects.filter(active=True)
        if not forms.exists():
            self.stdout.write(
                self.style.WARNING("No active KoboForm registered.")
            )
            return

        gdf = self._load_topojson()
        if gdf is None:
            return

        headers = {}
        # Support API Token if available, otherwise fallback to Basic Auth
        # In a real setup, we would request/authenticate with Kobo API
        auth = (adapter.username, adapter.password)

        sync_count = 0
        for form in forms:
            url = self._build_data_url(adapter, form)
            # Newest submission processed for THIS form on THIS run. The
            # cursor is per form, so a quiet or failing form is never dragged
            # forward by a busy one.
            newest = None
            failed = False

            # Kobo paginates at 100 records per page; follow the "next"
            # link until it is null. Pages are processed and dropped as we
            # go so memory stays flat regardless of total submission count.
            while url:
                try:
                    response = requests.get(
                        url, auth=auth, headers=headers, timeout=30
                    )
                    if response.status_code != 200:
                        self.stdout.write(
                            self.style.ERROR(
                                f"Kobo API returned status {response.status_code} for form {form.uuid}"  # noqa
                            )
                        )
                        failed = True
                        break
                    data = response.json()
                except Exception as e:
                    self.stdout.write(
                        self.style.ERROR(
                            f"Failed to fetch data for form {form.uuid}: {str(e)}"  # noqa
                        )
                    )
                    failed = True
                    break

                for res in data.get("results", []):
                    sub_time = self._process_submission(
                        adapter, form, res, gdf
                    )
                    if sub_time is None:
                        continue
                    sync_count += 1
                    if newest is None or sub_time > newest:
                        newest = sub_time

                url = data.get("next")

            self._advance_cursor(form, newest, failed)

        self.stdout.write(
            self.style.SUCCESS(
                f"Synchronized {sync_count} submissions from Kobo Toolbox."
            )
        )

    def _load_topojson(self):
        """Load the Eswatini boundaries, or None if unreadable."""
        try:
            gdf = gpd.read_file("./source/country.topojson")
            if gdf.crs is None:
                gdf.set_crs("EPSG:4326", inplace=True)
            return gdf
        except Exception as e:
            self.stdout.write(
                self.style.ERROR(f"Failed to load topojson: {str(e)}")
            )
            return None

    def _reprocess(self):
        """Re-extract IKS values from submissions already in the DB.

        Every answer Kobo sent is kept verbatim in KoboData.raw_data, so a
        question added to the extractor after a submission was pulled can be
        backfilled from there — no Kobo round-trip, and no re-running the
        attachment downloads. Values are upserted, so this is repeatable.
        """
        forms = KoboForm.objects.filter(active=True)
        if not forms.exists():
            self.stdout.write(
                self.style.WARNING("No active KoboForm registered.")
            )
            return

        gdf = self._load_topojson()
        if gdf is None:
            return

        count = 0
        for kobo_data in KoboData.objects.filter(form__in=forms).iterator():
            res = kobo_data.raw_data
            if not isinstance(res, dict):
                continue
            _, _, administration_id = self._resolve_location(res, gdf)
            self._map_iks_values(
                kobo_data.form, res, kobo_data.kobo_id, administration_id
            )
            count += 1

        self.stdout.write(
            self.style.SUCCESS(f"Reprocessed {count} stored submissions.")
        )

    def _advance_cursor(self, form, newest, failed):
        """Move this form's cursor to the newest submission seen (its own
        clock, safer than wall-clock now() against API/DB skew).

        A form is only advanced when its whole window came back cleanly. On a
        failure — including one that hits page 2 of 3 — the cursor is left
        alone so the next run re-pulls the window; pages are not ordered by
        submission time, so a partial run's newest would skip the rest.
        Re-pulling is harmless: every write is an update_or_create.
        """
        if failed or newest is None:
            return
        if (
            form.last_sync_timestamp is None
            or newest > form.last_sync_timestamp
        ):
            form.last_sync_timestamp = newest
            form.save(update_fields=["last_sync_timestamp"])

    def _build_data_url(self, adapter, form):
        """Build the Kobo data URL, filtering to new submissions when
        the form has a last_sync_timestamp.

        No cursor means the form has never been pulled (newly registered, or
        reset by an adapter switch), so it is fetched in full.
        """
        url = f"{adapter.server_url.rstrip('/')}/api/v2/assets"
        url += f"/{form.uuid}/data/?format=json"
        if form.last_sync_timestamp:
            # ponytail: Kobo _submission_time is UTC; format the cursor in
            # UTC so the $gt comparison lines up.
            cursor = form.last_sync_timestamp.astimezone(
                dt_timezone.utc
            ).strftime("%Y-%m-%dT%H:%M:%S")
            query = {"_submission_time": {"$gt": cursor}}
            url += "&query=" + quote(json.dumps(query))
        return url

    def _resolve_location(self, res, gdf):
        """Return (lat, lon, administration_id) for a submission.

        Any of the three is None when the submission cannot be placed.
        Parse geolocation with priority:
        1. _geolocation (array: [lat, lon])
        2. start-geopoint (string: "lat lon altitude accuracy")
        3. survey_start_gps (string: "lat lon ...")
        """
        lat, lon = None, None
        administration_id = None

        # Priority 1: _geolocation array
        geolocation = res.get("_geolocation")
        if (
            geolocation
            and isinstance(geolocation, list)
            and len(geolocation) >= 2
        ):
            lat = geolocation[0]
            lon = geolocation[1]

        # Priority 2: start-geopoint string
        if lat is None or lon is None:
            geopoint_str = res.get("start-geopoint", "")
            if geopoint_str:
                try:
                    parts = geopoint_str.split()
                    if len(parts) >= 2:
                        lat = float(parts[0])
                        lon = float(parts[1])
                except Exception as ex:
                    logger.error(
                        f"Error parsing start-geopoint "
                        f"{geopoint_str}: {str(ex)}"
                    )

        # Priority 3: survey_start_gps string
        if lat is None or lon is None:
            gps_str = res.get("survey_start_gps", "")
            if gps_str:
                try:
                    parts = gps_str.split()
                    if len(parts) >= 2:
                        lat = float(parts[0])
                        lon = float(parts[1])
                except Exception as ex:
                    logger.error(
                        f"Error parsing survey_start_gps "
                        f"{gps_str}: {str(ex)}"
                    )

        # Point in polygon check
        if lat is not None and lon is not None:
            try:
                point = Point(lon, lat)
                matched = gdf[gdf.geometry.contains(point)]
                if not matched.empty:
                    administration_id = matched.iloc[0][
                        "administration_id"
                    ]
            except Exception as ex:
                logger.error(
                    f"Error checking point-in-polygon "
                    f"for ({lat}, {lon}): {str(ex)}"
                )

        return lat, lon, administration_id

    def _process_submission(self, adapter, form, res, gdf):
        """Upsert a single Kobo submission and its IKS values.

        Returns the submission_time on success, or None if skipped.
        """
        kobo_id = res.get("_id")
        if not kobo_id:
            return None

        lat, lon, administration_id = self._resolve_location(res, gdf)

        # Get or create KoboData
        sub_time_str = res.get("_submission_time", "")
        sub_time = timezone.now()
        if sub_time_str:
            parsed = parse_datetime(sub_time_str)
            if parsed:
                sub_time = (
                    timezone.make_aware(parsed)
                    if timezone.is_naive(parsed)
                    else parsed
                )

        KoboData.objects.update_or_create(
            kobo_id=kobo_id,
            defaults={
                "form": form,
                "geo": (
                    {"latitude": lat, "longitude": lon}
                    if lat and lon
                    else None
                ),
                "submission_time": sub_time,
                "submitted_by": res.get("_submitted_by"),
                "instance_name": res.get("meta/instanceID"),
                "raw_data": res,
            },
        )

        self._map_iks_values(form, res, kobo_id, administration_id)

        # Trigger image download jobs asynchronously if attachments exist
        self._queue_attachments(adapter, res, kobo_id)

        return sub_time

    def _map_iks_values(self, form, res, kobo_id, administration_id):
        """Upsert the IKS indicators and values a submission reports.

        Shared by the Kobo sync and by --reprocess, so a question added here
        reaches stored submissions too.
        """
        # Scan common indicator group keys B1 and C1
        indicator_fields = [
            (
                "group_tn4ao32/B1_Which_of_the_fol_vile_endzaweni_yakho",
                "B",
            ),
            (
                "group_mq8ds86/C1_Which_of_the_fol_lotivile_kulendzawo",
                "C",
            ),
        ]

        # If administration_id was matched, store mapped IKS values
        if administration_id:
            try:
                admin_obj = Administration.objects.get(pk=administration_id)
                for field_name, section in indicator_fields:
                    answers = res.get(field_name, "")
                    if answers:
                        # Answers is a space separated string
                        # of selected indicators
                        for choice in answers.split():
                            indicator, created = (
                                IKSIndicator.objects.get_or_create(
                                    kobo_form=form,
                                    name=choice,
                                    defaults={"section": section},
                                )
                            )
                            # Backfill section on pre-existing rows
                            if not created and not indicator.section:
                                indicator.section = section
                                indicator.save(update_fields=["section"])
                            # Create or update Value
                            IKSValue.objects.update_or_create(
                                kobo_id=kobo_id,
                                iks_indicator=indicator,
                                defaults={
                                    "administration": admin_obj,
                                    "value": "observed",
                                },
                            )

                # Process Section D1: Soil moisture
                soil_field = (
                    "group_bx6rt12/D1_How_is_the_soil_atsi_endzaweni_yakho"
                )
                soil_val = res.get(soil_field)
                if soil_val:
                    indicator, _ = IKSIndicator.objects.get_or_create(
                        kobo_form=form,
                        name="soil_moisture",
                        defaults={"section": "D"},
                    )
                    IKSValue.objects.update_or_create(
                        kobo_id=kobo_id,
                        iks_indicator=indicator,
                        defaults={
                            "administration": admin_obj,
                            "value": soil_val,
                        },
                    )

                # Process Section D2: Vegetation greenness
                veg_field = (
                    "group_bx6rt12/D2_How_is_the_veget_ato_endzaweni_yakho"
                )
                veg_val = res.get(veg_field)
                if veg_val:
                    indicator, _ = IKSIndicator.objects.get_or_create(
                        kobo_form=form,
                        name="vegetation_greenness",
                        defaults={"section": "D"},
                    )
                    IKSValue.objects.update_or_create(
                        kobo_id=kobo_id,
                        iks_indicator=indicator,
                        defaults={
                            "administration": admin_obj,
                            "value": veg_val,
                        },
                    )

            except Administration.DoesNotExist:
                logger.warning(
                    f"Administration with ID {administration_id} not found in database."  # noqa
                )

    def _queue_attachments(self, adapter, res, kobo_id):
        """Dispatch an async download job per attachment."""
        attachments = res.get("_attachments", [])
        for attach in attachments:
            download_url = attach.get("download_url")
            filename = attach.get("filename", "").split("/")[-1]
            if download_url and filename:
                # Create async job
                job = Jobs.objects.create(
                    type=JobTypes.test,
                    status=JobStatus.pending,
                    info={
                        "filename": filename,
                        "download_url": download_url,
                    },
                )
                # Dispatch async task and link its task_id so the
                # completion hook can resolve this Job.
                save_path = f"{settings.STORAGE_ROOT}/{filename}"
                task_id = async_task(
                    download_attachment,
                    download_url,
                    save_path,
                    username=adapter.username,
                    password=adapter.password,
                    group=f"iks-image-{kobo_id}",
                    hook="api.v1.v1_jobs.job.job_done_hook",  # noqa
                )
                job.task_id = task_id
                job.save()
