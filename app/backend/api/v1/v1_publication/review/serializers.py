from rest_framework import serializers

from api.v1.v1_publication.constants import BANDS
from api.v1.v1_publication.review.utils import confidence_available


class ReviewMetaSerializer(serializers.Serializer):
    """``meta`` block for the review-queue responses (from a Publication).

    ``confidence_enabled`` is the DIH-10 confidence-availability switch (D-5):
    false tells the frontend to render progress-only — no Confidence column,
    toggle or bulk-accept banner — so a deployment with no usable confidence
    (weather module off, OR on but its backend cannot produce scores) never
    shows an empty confidence state.
    """
    publication_id = serializers.IntegerField(source="id")
    year_month = serializers.DateField(format="%Y-%m")
    total = serializers.SerializerMethodField()
    confidence_enabled = serializers.SerializerMethodField()

    def get_total(self, obj):
        return self.context.get("total", 0)

    def get_confidence_enabled(self, obj):
        return confidence_available(obj)


class ReviewQueueFilterSerializer(serializers.Serializer):
    """Query-param filters for the review-queue table and map endpoints.

    ``zone`` is a free-form string (not an enum): the admin-unit zoning is
    per-instance, so the generic hub cannot pin it to a fixed choice set.
    """
    search = serializers.CharField(required=False, allow_blank=True)
    confidence = serializers.ChoiceField(
        choices=BANDS, required=False, allow_null=True
    )
    reviewed = serializers.BooleanField(
        required=False, default=None, allow_null=True
    )
    region = serializers.CharField(required=False, allow_blank=True)
    zone = serializers.CharField(required=False, allow_blank=True)

    def filters(self):
        """Cleaned kwargs for utils.filter_rows.

        Empty strings become None ("no filter"); ``reviewed`` passes through
        untouched, because False is a filter here and not an empty value.
        """
        data = self.validated_data
        return {
            "search": data.get("search") or None,
            "confidence": data.get("confidence") or None,
            "reviewed": data.get("reviewed"),
            "region": data.get("region") or None,
            "zone": data.get("zone") or None,
        }
