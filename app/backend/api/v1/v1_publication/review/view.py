"""Review queue backend APIs — "This month review queue" (DIH-10 Phase C).

Endpoints (all publication-scoped, IsAuthenticated + IsReviewer):
- stats                     -> cards + half-doughnut summary
- administrations           -> filtered + paginated table rows
- administrations/{adm_id}  -> single row + the reviewer's own suggestion
- map                       -> rows filtered by confidence / reviewed

Submission stays on the existing PUT /reviewer/review/{review_id} so the
completion job + publication status transition are not forked. ``confidence``
is the 0-5 satellite-vs-station score (see ``v1_weather/confidence.py``), or
null when the weather module is off (``meta.confidence_enabled`` says which).
"""
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.generics import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    extend_schema,
    inline_serializer,
    OpenApiParameter,
)
from rest_framework import serializers

from api.v1.v1_publication.models import Publication
from api.v1.v1_publication.review.utils import (
    build_rows,
    build_stats,
    filter_rows,
    public_row,
    recent_publications,
    build_administration_cdi,
    reviewer_decision_history,
)
from api.v1.v1_publication.review.serializers import (
    ReviewQueueFilterSerializer,
    ReviewMetaSerializer,
)
from api.v1.v1_publication.constants import BANDS
from utils.custom_permissions import IsReviewer
from utils.custom_pagination import ClampedPagination
from utils.default_serializers import DefaultResponseSerializer

_COMMON_FILTER_PARAMS = [
    OpenApiParameter(
        name="search", required=False, type=OpenApiTypes.STR,
        location=OpenApiParameter.QUERY,
    ),
    OpenApiParameter(
        name="confidence", required=False, enum=BANDS,
        type=OpenApiTypes.STR, location=OpenApiParameter.QUERY,
    ),
    OpenApiParameter(
        name="reviewed", required=False, type=OpenApiTypes.BOOL,
        location=OpenApiParameter.QUERY,
    ),
    OpenApiParameter(
        name="region", required=False, type=OpenApiTypes.STR,
        location=OpenApiParameter.QUERY,
    ),
    OpenApiParameter(
        name="zone", required=False, type=OpenApiTypes.STR,
        location=OpenApiParameter.QUERY,
    ),
]


def _filtered_rows(publication, request):
    serializer = ReviewQueueFilterSerializer(data=request.query_params)
    serializer.is_valid(raise_exception=True)
    rows = build_rows(publication, user=request.user)
    return [
        public_row(r)
        for r in filter_rows(rows, **serializer.filters())
    ]


def _previous_rows(publication, user=None):
    """Rows of the preceding publication month, or None if this is the first."""
    previous = Publication.objects.filter(
        year_month__lt=publication.year_month
    ).order_by("-year_month").first()
    return build_rows(previous, user=user) if previous else None


class ReviewStatsAPI(APIView):
    permission_classes = [IsAuthenticated, IsReviewer]

    @extend_schema(
        summary="Review-queue summary (cards + half-doughnut)",
        tags=["Reviewer"],
        responses={
            200: inline_serializer(
                "ReviewStatsResponse",
                fields={
                    "meta": serializers.JSONField(),
                    "summary": serializers.JSONField(),
                },
            ),
            404: DefaultResponseSerializer,
        },
    )
    def get(self, request, version, pk):
        publication = get_object_or_404(Publication, pk=pk)
        rows = build_rows(publication, user=request.user)
        meta = ReviewMetaSerializer(
            publication, context={"total": len(rows)}
        ).data
        summary = build_stats(
            rows, _previous_rows(publication, user=request.user)
        )
        return Response(
            {"meta": meta, "summary": summary},
            status=status.HTTP_200_OK,
        )


class ReviewAdministrationsAPI(APIView):
    permission_classes = [IsAuthenticated, IsReviewer]

    @extend_schema(
        operation_id="reviewer_administrations_list",
        summary="Review-queue table (per-administration, filtered + paged)",
        tags=["Reviewer"],
        parameters=_COMMON_FILTER_PARAMS + [
            OpenApiParameter(
                name="page", required=False, type=OpenApiTypes.INT,
                location=OpenApiParameter.QUERY,
            ),
            OpenApiParameter(
                name="page_size", required=False, type=OpenApiTypes.INT,
                location=OpenApiParameter.QUERY,
            ),
        ],
        responses={200: OpenApiTypes.OBJECT, 404: DefaultResponseSerializer},
    )
    def get(self, request, version, pk):
        publication = get_object_or_404(Publication, pk=pk)
        rows = _filtered_rows(publication, request)
        # Clamped, not plain: the queue shrinks under "Awaiting review", so a
        # page the reviewer was legitimately on can fall past the end.
        paginator = ClampedPagination()
        page = paginator.paginate_queryset(rows, request)
        return paginator.get_paginated_response(page)


class ReviewAdministrationDetailAPI(APIView):
    permission_classes = [IsAuthenticated, IsReviewer]

    @extend_schema(
        operation_id="reviewer_administration_retrieve",
        summary="Single administration review context (submit via review PUT)",
        tags=["Reviewer"],
        responses={
            200: inline_serializer(
                "ReviewAdministrationDetailResponse",
                fields={
                    "administration": serializers.JSONField(),
                    "my_review": serializers.JSONField(),
                },
            ),
            404: DefaultResponseSerializer,
        },
    )
    def get(self, request, version, pk, administration_id):
        publication = get_object_or_404(Publication, pk=pk)
        administration_id = int(administration_id)
        row = next(
            (
                public_row(r)
                for r in build_rows(publication, user=request.user)
                if r["administration_id"] == administration_id
            ),
            None,
        )
        if row is None:
            return Response(
                {"message": "Administration not part of this publication."},
                status=status.HTTP_404_NOT_FOUND,
            )
        publications = recent_publications(publication)
        row["cdi"] = build_administration_cdi(
            publication, administration_id, row["cdi_class"], publications
        )
        row["decision_history"] = reviewer_decision_history(
            request.user, administration_id, publications
        )
        my_review = publication.reviews.filter(
            user_id=request.user.id
        ).first()
        suggestion = None
        if my_review:
            suggestion = next(
                (
                    s for s in (my_review.suggestion_values or [])
                    if s.get("administration_id") == administration_id
                ),
                None,
            )
        return Response(
            {
                "administration": row,
                "my_review": {
                    "review_id": my_review.id if my_review else None,
                    "suggestion": suggestion,
                },
            },
            status=status.HTTP_200_OK,
        )


class ReviewMapAPI(APIView):
    permission_classes = [IsAuthenticated, IsReviewer]

    @extend_schema(
        summary="Review-queue map rows (filtered by confidence / reviewed)",
        tags=["Reviewer"],
        parameters=_COMMON_FILTER_PARAMS,
        responses={
            200: inline_serializer(
                "ReviewMapResponse",
                fields={
                    "meta": serializers.JSONField(),
                    "data": serializers.JSONField(),
                },
            ),
            404: DefaultResponseSerializer,
        },
    )
    def get(self, request, version, pk):
        publication = get_object_or_404(Publication, pk=pk)
        rows = _filtered_rows(publication, request)
        meta = ReviewMetaSerializer(
            publication, context={"total": len(rows)}
        ).data
        return Response(
            {"meta": meta, "data": rows},
            status=status.HTTP_200_OK,
        )
