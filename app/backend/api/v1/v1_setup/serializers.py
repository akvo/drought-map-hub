import os
import ast
import json
from django.conf import settings
from django.core.management import call_command
from django.utils.crypto import get_random_string
from django_q.tasks import async_task
from rest_framework import serializers
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field
from api.v1.v1_setup.models import SiteConfig, Organization
from api.v1.v1_users.models import SystemUser, UserRoleTypes
from api.v1.v1_jobs.models import Jobs, JobTypes, JobStatus
from utils.geojson_processor import process_geojson_file, validate_geojson_file
from uuid import uuid4


class OrganizationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Organization
        fields = [
            'id',
            'name',
            'website',
            'logo',
            'is_twg',
            'is_collaborator',
            'is_host',
            'created_at',
            'updated_at'
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']


class SetupSerializer(serializers.ModelSerializer):
    organizations = OrganizationSerializer(many=True, write_only=True)
    geojson_file = serializers.FileField(write_only=True)
    map_center = serializers.JSONField(required=False, allow_null=True)
    # Optional GeoJSON property names copied onto Administration.region/.zone
    # by process_geojson_file. Write-only, not SiteConfig columns (no
    # migration): they only steer the topojson the seeder later reads.
    region_key = serializers.CharField(
        write_only=True, required=False, allow_blank=True, allow_null=True
    )
    zone_key = serializers.CharField(
        write_only=True, required=False, allow_blank=True, allow_null=True
    )

    class Meta:
        model = SiteConfig
        fields = [
            'uuid',
            'name',
            'country',
            'geojson_file',
            'map_center',
            'map_name_key',
            'region_key',
            'zone_key',
            'theme',
            'admin_label',
            'organizations',
            'created_at',
            'updated_at'
        ]
        read_only_fields = ['uuid', 'created_at', 'updated_at']

    def validate_name(self, value):
        if not value or not value.strip():
            raise serializers.ValidationError("Site name is required.")
        return value

    def validate_geojson_file(self, value):
        if not value:
            raise serializers.ValidationError(
                "GeoJSON file is required."
            )

        try:
            validate_geojson_file(value)
        except ValueError as e:
            raise serializers.ValidationError(str(e))

        return value

    def validate_admin_label(self, value):
        """Require an object with non-empty string ``one`` and ``many``.

        The frontend renders these directly (e.g. ``many.toUpperCase()``), so a
        missing key or non-string value would break the UI. Reject bad shapes
        with a 400 instead of saving them.
        """
        if not isinstance(value, dict):
            raise serializers.ValidationError(
                "admin_label must be an object with 'one' and 'many'."
            )
        for key in ("one", "many"):
            label = value.get(key)
            if not isinstance(label, str) or not label.strip():
                raise serializers.ValidationError(
                    f"admin_label.{key} must be a non-empty string."
                )
        return {"one": value["one"], "many": value["many"]}

    def to_internal_value(self, data):
        """Override to handle multipart form data for nested organizations."""
        # Handle organizations field specially for multipart data
        if hasattr(data, 'get'):
            # For multipart form data, organizations come as individual fields
            organizations_data = []
            i = 0
            while True:
                name_key = f'organizations[{i}][name]'
                website_key = f'organizations[{i}][website]'
                is_twg_key = f'organizations[{i}][is_twg]'
                is_collab_key = f'organizations[{i}][is_collaborator]'
                logo_key = f'organizations[{i}][logo]'

                # Check if any organization field exists for this index
                org_field_exists = (
                    name_key in data or website_key in data or
                    is_twg_key in data or is_collab_key in data or
                    logo_key in data
                )

                if org_field_exists:
                    name_val = data.get(name_key)
                    website_val = data.get(website_key, '')
                    is_twg_val = data.get(is_twg_key)
                    is_collab_val = data.get(is_collab_key)

                    is_host_val = data.get(f'organizations[{i}][is_host]')
                    org_data = {
                        'name': name_val,
                        'website': website_val,
                        'is_twg': is_twg_val in ['true', 'True', '1', True],
                        'is_collaborator': is_collab_val in [
                            'true', 'True', '1', True
                        ],
                        'is_host': is_host_val in ['true', 'True', '1', True],
                    }
                    if logo_key in data:
                        org_data['logo'] = data[logo_key]
                    organizations_data.append(org_data)
                    i += 1
                else:
                    break
            if organizations_data:
                # Create a mutable copy of data
                data_dict = dict(data.items())
                data_dict['organizations'] = organizations_data
                # admin_label arrives as a JSON string over multipart. Leave an
                # unparseable value as-is; validate_admin_label then rejects it
                # with a 400 rather than silently saving bad input.
                if isinstance(data_dict.get('admin_label'), str):
                    try:
                        data_dict['admin_label'] = json.loads(
                            data_dict['admin_label']
                        )
                    except (ValueError, TypeError):
                        pass
                return super().to_internal_value(data_dict)
        return super().to_internal_value(data)

    def validate_organizations(self, value):
        if not value:
            raise serializers.ValidationError(
                "At least one organization is required."
            )
        return value

    def create(self, validated_data):
        # Extract the geojson_file and organizations data. region_key/zone_key
        # are not SiteConfig columns, so pop them before the create() below.
        geojson_file = validated_data.pop('geojson_file')
        organizations_data = validated_data.pop('organizations')
        region_key = validated_data.pop('region_key', None)
        zone_key = validated_data.pop('zone_key', None)

        # Process the GeoJSON file and save it as TopoJSON
        try:
            process_geojson_file(
                geojson_file=geojson_file,
                map_name_key=validated_data.get('map_name_key'),
                region_key=region_key,
                zone_key=zone_key,
            )
        except ValueError as e:
            raise serializers.ValidationError({
                'geojson_file': str(e)
            })

        # Rebuild config.js so the public map reflects the new boundaries
        # (process_geojson_file only writes source/country.topojson).
        if not settings.TEST_ENV:
            call_command("generate_config")

        # Create the SiteConfig (without the geojson_file field)
        validated_data['uuid'] = uuid4()
        site_config = SiteConfig.objects.create(**validated_data)

        # Create organizations
        created_organizations = []
        for org_data in organizations_data:
            organization = Organization.objects.create(**org_data)
            created_organizations.append(organization)

        # Add organizations and geojson path to the response data
        site_config.created_organizations = created_organizations
        site_config.geojson_file = geojson_file
        return site_config

    def update(self, instance, validated_data):
        # Not SiteConfig columns: pop before super().update() sets attrs.
        region_key = validated_data.pop('region_key', None)
        zone_key = validated_data.pop('zone_key', None)
        instance = super().update(instance, validated_data)

        # Delete existing organizations
        Organization.objects.all().delete()

        # Create new organizations
        organizations_data = validated_data.get('organizations', [])
        created_organizations = []
        for org_data in organizations_data:
            organization = Organization.objects.create(**org_data)
            created_organizations.append(organization)

        instance.created_organizations = created_organizations

        # Extract geojson_file if provided
        geojson_file = validated_data.pop('geojson_file', None)
        map_name_key = validated_data.get('map_name_key', None)
        if geojson_file:
            try:
                process_geojson_file(
                    geojson_file,
                    map_name_key=map_name_key,
                    region_key=region_key,
                    zone_key=zone_key,
                )
                instance.geojson_file = geojson_file
                instance.save()
            except ValueError as e:
                raise serializers.ValidationError({
                    'geojson_file': str(e)
                })

            # Rebuild config.js so the public map reflects the new boundaries.
            if not settings.TEST_ENV:
                call_command("generate_config")

        return instance


class SetupResponseSerializer(serializers.ModelSerializer):
    organizations = OrganizationSerializer(many=True, read_only=True)
    is_configured = serializers.SerializerMethodField()
    modules = serializers.SerializerMethodField()

    @extend_schema_field(OpenApiTypes.OBJECT)
    def get_modules(self, obj):
        """Optional-module flags from env ``DIH_MODULES`` (DIH-2).

        Env is the single source of truth; this mirrors the backend gate
        ``utils.modules.module_enabled`` for the client ``useModule`` hook.
        ``None`` (var unset) -> every module on. A configured list becomes
        ``{name: True}`` for the enabled names (absent name = off), matching
        ``module_enabled``'s ``name in modules`` semantics.
        """
        enabled = getattr(settings, "DIH_MODULES", None)
        if enabled is None:
            return None
        return {name: True for name in enabled}

    @extend_schema_field(OpenApiTypes.BOOL)
    def get_is_configured(self, obj):
        config_exists = os.path.exists(
            './source/config/cdi_project_settings.json'
        )
        admin_exists = SystemUser.objects.filter(
            role=UserRoleTypes.admin
        ).exists()
        if not admin_exists or not config_exists:
            return False
        return True

    class Meta:
        model = SiteConfig
        fields = [
            'uuid',
            'name',
            'country',
            'geojson_file',
            'map_center',
            'theme',
            'modules',
            'admin_label',
            'created_at',
            'updated_at',
            'is_configured',
            'organizations',
        ]


class BoundingBoxSerializer(serializers.Serializer):
    n_lat = serializers.FloatField()
    s_lat = serializers.FloatField()
    w_lon = serializers.FloatField()
    e_lon = serializers.FloatField()

    def _align_to_grid(self, value, grid_spacing=0.05):
        """
        Align coordinate values to the HDF grid spacing (0.05 degrees)
        to ensure compatibility with HDFSubGrid calculations.
        """
        return round(round(value / grid_spacing) * grid_spacing, 3)

    @staticmethod
    def _lon_span(w_lon, e_lon):
        """
        Longitude span measured eastward from w_lon to e_lon.
        e_lon < w_lon marks a box that crosses the antimeridian
        (the CDP-2 convention), so wrap the span through 180.
        """
        span = e_lon - w_lon
        return span + 360 if span < 0 else span

    def _validate_grid_alignment(self, data):
        """
        Validate that bounding box coordinates align with HDF grid
        and can generate valid latitude/longitude arrays.
        """
        # Align coordinates to 0.05-degree grid
        aligned_data = {}
        for key, value in data.items():
            aligned_data[key] = self._align_to_grid(value)
        # Calculate dimensions that would be generated
        lat_span = abs(aligned_data['n_lat'] - aligned_data['s_lat'])
        lon_span = self._lon_span(
            aligned_data['w_lon'], aligned_data['e_lon']
        )
        # Calculate rows and columns (same logic as HDFSubGrid)
        rows = int(lat_span * 20) + 1  # 0.05 deg spacing = 20 rows/degree
        columns = int(lon_span * 20) + 1  # 0.05 deg spacing = 20 cols/degree
        if rows <= 0 or columns <= 0:
            raise serializers.ValidationError(
                "Bounding box is too small. Minimum area should be at "
                "least 0.05 degrees in each direction."
            )
        # Validate reasonable size limits (prevent extremely large areas)
        if rows > 2000 or columns > 2000:
            raise serializers.ValidationError(
                "Bounding box is too large. Maximum dimensions are "
                "100x100 degrees."
            )
        return aligned_data

    def validate(self, data):
        # Validate basic latitude ranges
        if not (-90 <= data['s_lat'] <= 90):
            raise serializers.ValidationError(
                "South latitude must be between -90 and 90."
            )
        if not (-90 <= data['n_lat'] <= 90):
            raise serializers.ValidationError(
                "North latitude must be between -90 and 90."
            )
        # Validate basic longitude ranges
        if not (-180 <= data['w_lon'] <= 180):
            raise serializers.ValidationError(
                "West longitude must be between -180 and 180."
            )
        if not (-180 <= data['e_lon'] <= 180):
            raise serializers.ValidationError(
                "East longitude must be between -180 and 180."
            )
        # Validate ordering. e_lon < w_lon is allowed: it marks a box that
        # crosses the antimeridian (CDP-2), measured eastward via _lon_span.
        if data['n_lat'] <= data['s_lat']:
            raise serializers.ValidationError(
                "North latitude must be greater than south latitude."
            )
        # Validate minimum area size
        if abs(data['n_lat'] - data['s_lat']) < 0.05:
            raise serializers.ValidationError(
                "Latitude span must be at least 0.05 degrees."
            )
        if self._lon_span(data['w_lon'], data['e_lon']) < 0.05:
            raise serializers.ValidationError(
                "Longitude span must be at least 0.05 degrees."
            )
        # Validate grid alignment and return aligned coordinates
        aligned_data = self._validate_grid_alignment(data)
        return aligned_data

    class Meta:
        fields = ['n_lat', 's_lat', 'w_lon', 'e_lon']


class BoundingBoxResponseSerializer(serializers.Serializer):
    bounding_box = BoundingBoxSerializer(read_only=True)
    message = serializers.CharField(read_only=True)

    class Meta:
        fields = ['bounding_box', 'message']


class ReviewerSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=255)
    email = serializers.EmailField()
    organization_id = serializers.IntegerField()

    def validate_organization_id(self, value):
        if not Organization.objects.filter(id=value).exists():
            raise serializers.ValidationError("Invalid organization ID.")
        return value

    def validate_email(self, value):
        if SystemUser.objects.filter(email=value).exists():
            raise serializers.ValidationError("Email is already in use.")
        return value

    class Meta:
        fields = ['name', 'email', 'organization_id']


class InitialUserSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=255)
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, min_length=8)
    confirm_password = serializers.CharField(write_only=True, min_length=8)
    reviewers = ReviewerSerializer(many=True, required=False)

    def to_internal_value(self, data):
        """Override to handle multipart form data for nested reviewers."""
        # Handle reviewers field specially for multipart data
        if hasattr(data, 'getlist') and 'reviewers' in data:
            reviewers_list = data.getlist('reviewers')
            reviewers_data = []
            for reviewer_str in reviewers_list:
                try:
                    # Parse string representation of dict to actual dict
                    reviewer_dict = ast.literal_eval(reviewer_str)
                    if isinstance(reviewer_dict, dict):
                        reviewers_data.append(reviewer_dict)
                except (ValueError, SyntaxError):
                    # Skip invalid entries
                    continue
            if reviewers_data:
                # Create a mutable copy of data and replace reviewers
                data_dict = dict(data.items())
                data_dict['reviewers'] = reviewers_data
                return super().to_internal_value(data_dict)
        return super().to_internal_value(data)

    def validate_confirm_password(self, value):
        if 'password' in self.initial_data:
            if value != self.initial_data['password']:
                raise serializers.ValidationError(
                    "Password and confirm password do not match."
                )
        return value

    def validate_email(self, value):
        if SystemUser.objects.filter(email=value).exists():
            raise serializers.ValidationError("Email is already in use.")
        return value

    def create(self, validated_data):
        # Extract reviewers data if present
        reviewers_data = validated_data.pop('reviewers', [])
        # Create the initial admin user
        admin_user = SystemUser.objects.create_superuser(
            name=validated_data['name'],
            email=validated_data['email'],
            password=validated_data['password']
        )
        # Send verification email to admin user
        job = Jobs.objects.create(
            type=JobTypes.verification_email,
            status=JobStatus.on_progress,
            result=admin_user.email,
        )
        task_id = async_task(
            "api.v1.v1_jobs.job.notify_verification_email",
            admin_user.email,
            admin_user.email_verification_code,
            hook="api.v1.v1_jobs.job.email_notification_results",
        )
        job.task_id = task_id
        job.save()
        # Create reviewer users
        for reviewer in reviewers_data:
            r = SystemUser.objects._create_user(
                name=reviewer['name'],
                email=reviewer['email'],
                password=get_random_string(length=12),
                role=UserRoleTypes.reviewer,
                organization_id=reviewer.get('organization_id')
            )
            job = Jobs.objects.create(
                type=JobTypes.verification_email,
                status=JobStatus.on_progress,
                result=reviewer["email"],
            )
            task_id = async_task(
                "api.v1.v1_jobs.job.notify_verification_email",
                reviewer["email"],
                r.email_verification_code,
                hook="api.v1.v1_jobs.job.email_notification_results",
            )
            job.task_id = task_id
            job.save()
        return admin_user

    class Meta:
        fields = [
            'name',
            'email',
            'password',
            'confirm_password',
            'reviewers'
        ]


class InitialUserResponseSerializer(serializers.Serializer):
    name = serializers.CharField(read_only=True)
    email = serializers.EmailField(read_only=True)
    reviewers = ReviewerSerializer(many=True, read_only=True)

    class Meta:
        fields = ['name', 'email', 'reviewers']


class CountrySerializer(serializers.Serializer):
    name = serializers.CharField(read_only=True)
    alpha_2 = serializers.SerializerMethodField(read_only=True)

    @extend_schema_field(OpenApiTypes.STR)
    def get_alpha_2(self, obj):
        return obj.get('alpha-2', '')

    class Meta:
        fields = ['name', 'alpha_2']
