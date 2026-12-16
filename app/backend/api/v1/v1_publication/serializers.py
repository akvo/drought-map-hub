from django.utils import timezone
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field
from collections import defaultdict
from .models import (
    Administration,
    Publication,
    Raster,
    Review,
    validate_json_values,
)
from utils.custom_serializer_fields import (
    CustomCharField,
    CustomListField,
    CustomPrimaryKeyRelatedField,
    CustomChoiceField,
    CustomJSONField,
    CustomDateField,
)
from api.v1.v1_users.serializers import UserReviewerSerializer
from api.v1.v1_users.models import SystemUser, UserRoleTypes
from api.v1.v1_publication.constants import (
    DroughtCategory,
    ExportMapTypes,
    PublicationStatus,
    CDIGeonodeCategory,
)


class AdministrationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Administration
        fields = [
            "id",
            "name",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]


class PublicationSerializer(serializers.ModelSerializer):
    year_month = serializers.DateField(format="%Y-%m")
    progress_reviews = serializers.SerializerMethodField()
    reviewers = serializers.SerializerMethodField()

    @extend_schema_field(OpenApiTypes.STR)
    def get_progress_reviews(self, obj):
        total_reviews = obj.reviews.count()
        total_completed = obj.reviews.filter(is_completed=True).count()
        return f"{total_completed}/{total_reviews}"

    @extend_schema_field(OpenApiTypes.ANY)
    def get_reviewers(self, obj):
        reviewers = [
            {
                "review_id": review.id,
                "is_completed": review.is_completed,
                **UserReviewerSerializer(instance=review.user).data,
            }
            for review in obj.reviews.all()
        ]
        return reviewers

    class Meta:
        model = Publication
        fields = [
            "id",
            "cdi_geonode_id",
            "year_month",
            "initial_values",
            "status",
            "due_date",
            "validated_values",
            "published_at",
            "narrative",
            "bulletin_url",
            "created_at",
            "updated_at",
            "progress_reviews",
            "reviewers",
        ]
        read_only_fields = [
            "created_at",
            "updated_at",
            "progress_reviews",
            "reviewers",
        ]

    def __init__(self, *args, **kwargs):
        super(PublicationSerializer, self).__init__(*args, **kwargs)
        request = self.context.get('request')
        if request and request.method == 'PUT':
            for field in self.fields:
                self.fields[field].required = False


class PublicationInfoSerializer(serializers.ModelSerializer):
    year_month = serializers.DateField(format="%Y-%m")
    # ISO so the frontend can parse it: the global DRF DATE_FORMAT is
    # "%d-%m-%Y", which dayjs reads as Invalid Date. Like ReviewListSerializer.
    due_date = serializers.DateField(format="%Y-%m-%d")

    class Meta:
        model = Publication
        fields = [
            "id",
            "year_month",
            "due_date",
            "initial_values",
            "status",
        ]


class PublicationListSerializer(PublicationInfoSerializer):
    """Publication list rows for the validations queue: the info shape plus
    review progress and last-updated, which the queue's REVIEWS column and
    header date need. Kept off PublicationInfoSerializer so the nested
    publication in review payloads stays minimal (and query-light)."""

    progress_reviews = serializers.SerializerMethodField()

    @extend_schema_field(OpenApiTypes.STR)
    def get_progress_reviews(self, obj):
        total_reviews = obj.reviews.count()
        total_completed = obj.reviews.filter(is_completed=True).count()
        return f"{total_completed}/{total_reviews}"

    class Meta(PublicationInfoSerializer.Meta):
        # Drop initial_values: the validations queue never reads it and it is a
        # large per-administration array on every row.
        fields = [
            f
            for f in PublicationInfoSerializer.Meta.fields
            if f != "initial_values"
        ] + ["progress_reviews", "updated_at"]


class ReviewSerializer(serializers.ModelSerializer):
    publication = PublicationInfoSerializer(read_only=True)
    progress_review = serializers.SerializerMethodField()

    @extend_schema_field(OpenApiTypes.STR)
    def get_progress_review(self, obj):
        suggestion_values = obj.suggestion_values or []
        reviewed_count = sum(
            1 for item in suggestion_values if item.get("reviewed") is True
        )
        total = len(obj.publication.initial_values)
        return f"{reviewed_count}/{total}"

    # Add suggestion_values validation on create and update
    # to ensure category is not None when reviewed is True
    def validate_suggestion_values(self, value):
        if not value:
            return value
        for i, suggestion in enumerate(value):
            # Only validate category is not None when reviewed is True
            reviewed = suggestion.get("reviewed", False)
            category = suggestion.get("category")
            # Check if category is invalid when reviewed is True
            if reviewed:
                if category is None or (category != 0 and not category):
                    admin_id = suggestion.get('administration_id')
                    raise serializers.ValidationError(
                        f"Category required when reviewed is True "
                        f"(item #{i+1}, administration_id: {admin_id})"
                    )
        return value

    class Meta:
        model = Review
        fields = [
            "id",
            "publication_id",
            "publication",
            "user_id",
            "is_completed",
            "suggestion_values",
            "created_at",
            "updated_at",
            "completed_at",
            "progress_review",
        ]
        read_only_fields = ["created_at", "updated_at"]


class ReviewListSerializer(serializers.ModelSerializer):
    year_month = serializers.DateField(
        source="publication.year_month",
        format="%Y-%m"
    )
    due_date = serializers.DateField(
        source="publication.due_date",
        format="%Y-%m-%d"
    )
    progress_review = serializers.SerializerMethodField()
    publication_id = serializers.IntegerField(source="publication.id")

    @extend_schema_field(OpenApiTypes.STR)
    def get_progress_review(self, obj):
        # Filter for suggestion values where reviewed is True
        suggestion_values = obj.suggestion_values or []
        reviewed_count = sum(
            1 for item in suggestion_values if item.get('reviewed') is True
        )
        # total = len(list(filter(
        #     lambda x: x["category"] != DroughtCategory.none,
        #     obj.publication.initial_values
        # )))
        total = len(obj.publication.initial_values)
        return f"{reviewed_count}/{total}"

    class Meta:
        model = Review
        fields = [
            "id",
            "publication_id",
            "year_month",
            "due_date",
            "completed_at",
            "is_completed",
            "progress_review",
        ]


class PublicationReviewsSerializer(serializers.ModelSerializer):
    reviews = serializers.SerializerMethodField()
    users = serializers.SerializerMethodField()

    @extend_schema_field(OpenApiTypes.ANY)
    def get_reviews(self, obj):
        non_disputed = self.context.get("non_disputed", False)
        non_validated = self.context.get("non_validated", False)
        validated_values = obj.validated_values or []
        no_data_ids = [
            v["administration_id"]
            # for v in list(filter(
            #     lambda x: x["category"] == DroughtCategory.none,
            #     obj.initial_values
            # ))
            for v in obj.initial_values
        ]
        non_validated_ids = [
            v["administration_id"]
            for v in list(filter(
                lambda x: (
                    x.get("category") is None
                    or x["administration_id"] not in no_data_ids
                ),
                validated_values
            ))
        ]

        reviews = [
            {
                **s,
                "user_id": review.user.id,
            }
            for review in obj.completed_reviews
            for s in review.suggestion_values
        ]

        if non_disputed:
            filtered_reviews = []
            grouped_reviews = defaultdict(list)
            reviews = reviews + obj.initial_values
            for review in reviews:
                if review["category"] != DroughtCategory.none:
                    grouped_reviews[review["administration_id"]].append(review)
            for _, admin_reviews in grouped_reviews.items():
                categories = {r["category"] for r in admin_reviews}
                if len(categories) == 1:
                    filtered_reviews.extend(admin_reviews)
            reviews = filtered_reviews

        if non_validated and (
            len(non_validated_ids) or
            len(non_validated_ids) == 0 and len(obj.validated_values)
        ):
            reviews = [
                r for r in reviews
                if r["administration_id"] in non_validated_ids
            ]

        return reviews

    @extend_schema_field(OpenApiTypes.ANY)
    def get_users(self, obj):
        return UserReviewerSerializer(
            instance=[
                r.user
                for r in obj.completed_reviews
            ],
            many=True
        ).data

    class Meta:
        model = Publication
        fields = [
            "id",
            "validated_values",
            "reviews",
            "users",
        ]


class CreatePublicationSerializer(serializers.ModelSerializer):
    initial_values = CustomJSONField()
    year_month = CustomDateField()
    due_date = CustomDateField()
    reviewers = CustomListField(
        child=CustomPrimaryKeyRelatedField(
            queryset=SystemUser.objects.none()
        ),
        required=True,
    )
    subject = CustomCharField()
    message = CustomCharField()
    # The source raster, by hub Raster pk. GeoNode-independent: works whether
    # the raster has a geonode_id or not, so it is the path that publishes
    # GeoNode-less rasters. Resolved + values applied in perform_create.
    raster_id = serializers.IntegerField(
        required=False, allow_null=True, write_only=True
    )
    # Optional: only the GeoNode path needs a raster to download.
    download_url = CustomCharField(
        required=False, allow_blank=True, allow_null=True
    )

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.fields.get("reviewers").child.queryset = SystemUser.objects \
            .filter(
                role=UserRoleTypes.reviewer
            ).all()

    def validate_due_date(self, value):
        today = timezone.now().date()
        if value < today:
            raise serializers.ValidationError(
                "The date must be today or later."
            )
        return value

    def validate_reviewers(self, value):
        if len(value) == 0:
            raise serializers.ValidationError(
                "Please select at least one reviewer."
            )
        return value

    def validate(self, attrs):
        # Primary path: a raster chosen by hub pk (GeoNode-independent).
        raster_id = attrs.get("raster_id")
        if raster_id and not Raster.objects.filter(pk=raster_id).exists():
            raise serializers.ValidationError({
                "raster_id": "Raster not found."
            })
        # Otherwise there must be something to review: a GeoNode id to resolve
        # a raster from, or the per-admin initial_values supplied directly.
        if (
            not raster_id
            and not attrs.get("cdi_geonode_id")
            and not attrs.get("initial_values")
        ):
            raise serializers.ValidationError({
                "initial_values": (
                    "Required when no raster is selected."
                )
            })
        return attrs

    def to_representation(self, instance):
        return PublicationSerializer(instance).data

    class Meta:
        model = Publication
        fields = [
            "cdi_geonode_id",
            "raster_id",
            "year_month",
            "initial_values",
            "due_date",
            "reviewers",
            "subject",
            "message",
            "download_url",
        ]
        read_only_fields = ["created_at", "updated_at"]


class ReviewInfoSerializer(serializers.ModelSerializer):
    publication = PublicationInfoSerializer(read_only=True)
    user = UserReviewerSerializer(read_only=True)

    class Meta:
        model = Review
        fields = [
            "id",
            "publication",
            "user",
            "suggestion_values",
            "created_at",
            "updated_at",
            "completed_at",
        ]


class ExportMapSerializer(serializers.Serializer):
    export_type = CustomChoiceField(
        choices=list(ExportMapTypes.FieldStr.keys()),
        required=False,
        allow_null=True,
    )

    class Meta:
        fields = [
            "export_type"
        ]


class PublishedMapSerializer(serializers.ModelSerializer):

    class Meta:
        model = Publication
        fields = [
            "id",
            "cdi_geonode_id",
            "year_month",
            "validated_values",
            "published_at",
            "narrative",
            "bulletin_url",
            "created_at",
            "updated_at",
        ]


class CompareMapSerializer(serializers.Serializer):
    left_date = CustomDateField(required=False)
    right_date = CustomDateField(required=False)

    class Meta:
        fields = [
            "left_date",
            "right_date"
        ]


class RasterFilterSerializer(serializers.Serializer):
    category = CustomChoiceField(
        choices=list(CDIGeonodeCategory.FieldStr.keys()),
        required=False,
        allow_null=True,
    )
    status = CustomChoiceField(
        choices=list(PublicationStatus.FieldStr.keys()),
        required=False,
        allow_null=True,
    )
    id = serializers.IntegerField(required=False)

    class Meta:
        fields = ["category", "status", "id"]


class RasterListSerializer(serializers.Serializer):
    """One raster-asset row for the admin publication picker. URL pointers are
    GeoNode enrichment (optional module) and stay null when absent."""

    pk = serializers.IntegerField()
    # transitional: drives the existing (GeoNode) create flow until it is
    # rewired to the raster id. Not the Publication<->Raster relation key.
    geonode_id = serializers.IntegerField(allow_null=True, required=False)
    title = serializers.CharField(allow_null=True)
    detail_url = serializers.CharField(allow_null=True, required=False)
    embed_url = serializers.CharField(allow_null=True, required=False)
    thumbnail_url = serializers.CharField(allow_null=True, required=False)
    download_url = serializers.CharField(allow_null=True, required=False)
    created = serializers.DateTimeField(allow_null=True)
    # ISO so the frontend's dayjs() parses unambiguously (the project's global
    # DATE_FORMAT is DD-MM-YYYY, which dayjs misreads).
    year_month = serializers.DateField(format="%Y-%m-%d")
    publication_id = serializers.IntegerField(allow_null=True)
    status = serializers.IntegerField(allow_null=True)

    class Meta:
        fields = [
            "pk", "geonode_id", "title", "detail_url", "embed_url",
            "thumbnail_url", "download_url", "created", "year_month",
            "publication_id", "status",
        ]


class RasterPushSerializer(serializers.Serializer):
    """Payload the CDI pipeline posts to upsert a platform Raster asset.

    Unknown fields (e.g. GeoNode URL pointers the pipeline also sends to the
    geonode push endpoint) are ignored, so the pipeline can target this
    endpoint with the same payload. ``values`` carries the pipeline-reduced
    per-administration results; omit it to update metadata only.
    """

    # Optional: a GeoNode-backed pipeline sends the id it uploaded to; a
    # GeoNode-less pipeline omits it and the raster is upserted by
    # (category, year_month) instead (see RasterPushAPI).
    geonode_id = serializers.IntegerField(
        min_value=1, required=False, allow_null=True
    )
    category = serializers.ChoiceField(
        choices=list(CDIGeonodeCategory.FieldStr.keys())
    )
    title = serializers.CharField(max_length=255)
    year_month = serializers.DateField()
    values = serializers.ListField(
        child=serializers.DictField(), required=False, allow_null=True
    )
    resource_created = serializers.DateTimeField(
        required=False, allow_null=True
    )

    def validate_values(self, value):
        if value is None:
            return value
        try:
            validate_json_values(value)
        except DjangoValidationError as e:
            raise serializers.ValidationError(list(e.messages))
        return value


class RasterPushResponseSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    geonode_id = serializers.IntegerField()
    synced_at = serializers.DateTimeField()
