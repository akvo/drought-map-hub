from datetime import datetime, timedelta
from drf_spectacular.utils import (
    extend_schema,
    inline_serializer,
    OpenApiParameter,
)
from drf_spectacular.types import OpenApiTypes
from rest_framework import status, serializers
from rest_framework.decorators import (
    api_view,
    permission_classes,
    throttle_classes,
)
from rest_framework.throttling import AnonRateThrottle
from rest_framework.response import Response
from django.core import signing
from django.utils import timezone
from django.contrib.auth import authenticate
from django.http import HttpResponseRedirect
from django.conf import settings
from django.db.models import Q
from django_q.tasks import async_task
from rest_framework.permissions import IsAuthenticated
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework.views import APIView
from rest_framework.generics import GenericAPIView
from api.v1.v1_users.serializers import (
    LoginSerializer,
    UserSerializer,
    UpdateUserSerializer,
    VerifyEmailSerializer,
    ResendVerificationEmailSerializer,
    ForgotPasswordSerializer,
    VerifyPasswordTokenSerializer,
    ResetPasswordSerializer,
    UserReviewerSerializer,
    ObserverRequestLinkSerializer,
    ObserverVerifyLinkSerializer,
)
from api.v1.v1_users.models import SystemUser, UserRoleTypes
from api.v1.v1_users.constants import CS_LINK_SALT, CS_LINK_MAX_AGE
from api.v1.v1_weather.citizen_science import dispatch_cs_magic_link
from utils.custom_serializer_fields import validate_serializers_message
from utils.default_serializers import DefaultResponseSerializer
from uuid import uuid4
from api.v1.v1_jobs.models import Jobs, JobTypes, JobStatus
from utils.custom_permissions import IsAdmin, IsReviewer
from utils.custom_pagination import Pagination


@extend_schema(
    request=LoginSerializer,
    responses={200: UserSerializer, 401: DefaultResponseSerializer},
    tags=["Auth"],
)
@api_view(["POST"])
def login(request, version):
    serializer = LoginSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(
            {"message": validate_serializers_message(serializer.errors)},
            status=status.HTTP_400_BAD_REQUEST,
        )

    user = authenticate(
        email=serializer.validated_data["email"],
        password=serializer.validated_data["password"],
    )

    if user:
        user.last_login = timezone.now()
        user.save()
        refresh = RefreshToken.for_user(user)
        # Get the expiration time of the new token
        expiration_time = datetime.fromtimestamp(refresh.access_token["exp"])
        expiration_time = timezone.make_aware(expiration_time)

        data = {}
        data["user"] = UserSerializer(instance=user).data
        data["token"] = str(refresh.access_token)
        data["expiration_time"] = expiration_time
        response = Response(
            data,
            status=status.HTTP_200_OK,
        )
        response.set_cookie(
            "AUTH_TOKEN", str(refresh.access_token), expires=expiration_time
        )
        return response
    return Response(
        {"message": "Invalid login credentials"},
        status=status.HTTP_401_UNAUTHORIZED,
    )


@extend_schema(
    responses={200: DefaultResponseSerializer},
    tags=["Users"],
    parameters=[
        OpenApiParameter(
            name="code",
            required=True,
            type=OpenApiTypes.STR,
            location=OpenApiParameter.QUERY,
        ),
    ],
    summary="Verify the user's email using the verification link.",
)
@api_view(["GET"])
def verify_email(request, version):
    serializer = VerifyEmailSerializer(data=request.GET)
    if not serializer.is_valid():
        return Response(
            {"message": validate_serializers_message(serializer.errors)},
            status=status.HTTP_400_BAD_REQUEST,
        )
    code = serializer.validated_data.get("code")
    user = SystemUser.objects.get(email_verification_code=code)
    if user.email_verified:
        return HttpResponseRedirect(f"{settings.WEBDOMAIN}/login")
    user.email_verified = True
    user.updated = timezone.now()
    user.email_verification_expiry = None
    user.save()
    return HttpResponseRedirect(f"{settings.WEBDOMAIN}/login?verified=true")


@extend_schema(
    request=ResendVerificationEmailSerializer,
    responses={200: DefaultResponseSerializer},
    tags=["Users"],
    summary="Allows the user to request a new verification email.",
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def resend_verification_email(request, version):
    serializer = ResendVerificationEmailSerializer(
        data=request.data,
        context={
            "user": request.user
        }
    )
    if not serializer.is_valid():
        return Response(
            {"message": validate_serializers_message(serializer.errors)},
            status=status.HTTP_400_BAD_REQUEST,
        )
    user = request.user
    # Response 400 when email_verification_expiry less than 1 hour
    code_expiry = user.email_verification_expiry
    if (
        code_expiry and
        code_expiry > timezone.now()
    ):
        return Response(
            {
                "message": (
                    "Verification email already sent. "
                    "Please wait before requesting a new one."
                )
            },
            status=status.HTTP_400_BAD_REQUEST,
        )
    code_expiry = timezone.now() + timedelta(hours=1)
    user.email_verification_code = uuid4()
    user.email_verification_expiry = code_expiry
    user.save()
    job = Jobs.objects.create(
        type=JobTypes.verification_email,
        status=JobStatus.on_progress,
        result=serializer.validated_data["email"],
    )
    task_id = async_task(
        "api.v1.v1_jobs.job.notify_verification_email",
        serializer.validated_data["email"],
        user.email_verification_code,
        hook="api.v1.v1_jobs.job.email_notification_results",
    )
    job.task_id = task_id
    job.save()
    return Response(
        {"message": "Verification email sent successfully"},
        status=status.HTTP_200_OK,
    )


class ProfileView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: UserSerializer},
        tags=["Users"],
        summary="Get user profile",
    )
    def get(self, request, version):
        return Response(
            UserSerializer(instance=request.user).data,
            status=status.HTTP_200_OK
        )

    @extend_schema(
        request=UpdateUserSerializer,
        responses={200: UserSerializer, 400: DefaultResponseSerializer},
        tags=["Users"],
        summary="Update user profile",
    )
    def put(self, request, version):
        serializer = UpdateUserSerializer(
            instance=request.user,
            data=request.data
        )
        if not serializer.is_valid():
            return Response(  # pragma: no cover
                {"message": validate_serializers_message(serializer.errors)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if (
            serializer.validated_data.get("email") and
            serializer.validated_data["email"] != request.user.email
        ):
            request.user.email_verified = False
            request.user.email_verification_code = uuid4()
            request.user.save()

            # Dispatch verification email job
            job = Jobs.objects.create(
                type=JobTypes.verification_email,
                status=JobStatus.on_progress,
                result=serializer.validated_data["email"],
            )
            task_id = async_task(
                "api.v1.v1_jobs.job.notify_verification_email",
                serializer.validated_data["email"],
                request.user.email_verification_code,
                hook="api.v1.v1_jobs.job.email_notification_results",
            )
            job.task_id = task_id
            job.save()
        user = serializer.save()
        return Response(
            UserSerializer(instance=user).data,
            status=status.HTTP_200_OK
        )


@extend_schema(
    request=ForgotPasswordSerializer,
    responses={200: ForgotPasswordSerializer},
    tags=["Auth"],
    summary="Forgot password",
)
@api_view(["POST"])
def forgot_password(request, version):
    serializer = ForgotPasswordSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(
            {"message": "OK"},
            status=status.HTTP_200_OK,
        )
    email = serializer.validated_data["email"]
    user = SystemUser.objects.get(email=email)
    user.generate_reset_password_code()

    # Dispatch forgot password job
    job = Jobs.objects.create(
        type=JobTypes.forgot_password,
        status=JobStatus.on_progress,
        result=serializer.validated_data["email"],
    )
    task_id = async_task(
        "api.v1.v1_jobs.job.notify_reset_password",
        user,
        hook="api.v1.v1_jobs.job.email_notification_results",
    )
    job.task_id = task_id
    job.save()
    return Response(
        {"message": "OK"},
        status=status.HTTP_200_OK,
    )


@extend_schema(
    responses={200: DefaultResponseSerializer},
    tags=["Auth"],
    summary="Verify password code",
    parameters=[
        OpenApiParameter(
            name="code",
            required=True,
            type=OpenApiTypes.STR,
            location=OpenApiParameter.QUERY,
        ),
    ],
)
@api_view(["GET"])
def verify_password_code(request, version):
    serializer = VerifyPasswordTokenSerializer(data=request.GET)
    if not serializer.is_valid():
        return Response(
            {"message": validate_serializers_message(serializer.errors)},
            status=status.HTTP_400_BAD_REQUEST,
        )
    code = serializer.validated_data.get("code")
    user = SystemUser.objects.get(reset_password_code=code)
    if not user.is_reset_code_valid():
        return Response(  # pragma: no cover
            {"message": "Invalid code"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    return Response(
        {"message": "OK"},
        status=status.HTTP_200_OK,
    )


@extend_schema(
    request=ResetPasswordSerializer,
    responses={200: DefaultResponseSerializer},
    tags=["Auth"],
    summary="Reset password",
    parameters=[
        OpenApiParameter(
            name="code",
            required=True,
            type=OpenApiTypes.STR,
            location=OpenApiParameter.QUERY,
        ),
    ],
)
@api_view(["POST"])
def reset_password(request, version):
    new_password = ResetPasswordSerializer(data=request.data)
    if not new_password.is_valid():
        return Response(
            {"message": validate_serializers_message(new_password.errors)},
            status=status.HTTP_400_BAD_REQUEST,
        )
    serializer = VerifyPasswordTokenSerializer(data=request.GET)
    if not serializer.is_valid():
        return Response(
            {"message": validate_serializers_message(serializer.errors)},
            status=status.HTTP_400_BAD_REQUEST,
        )
    code = serializer.validated_data.get("code")
    user = SystemUser.objects.get(reset_password_code=code)
    if not user.is_reset_code_valid():
        return Response(  # pragma: no cover
            {"message": "Invalid code"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    user.set_password(new_password.validated_data["password"])
    user.reset_password_code = None
    user.reset_password_code_expiry = None
    user.save()
    return Response(
        {"message": "Password reset successfully"},
        status=status.HTTP_200_OK,
    )


class CSLinkThrottle(AnonRateThrottle):
    """Per-IP throttle for the public magic-link endpoints."""

    scope = "cs_link"
    rate = "10/hour"


CS_LINK_SENT_MESSAGE = (
    "If this email is registered, a sign-in link is on its way."
)


@extend_schema(
    request=ObserverRequestLinkSerializer,
    responses={200: DefaultResponseSerializer},
    tags=["Auth"],
    summary="Request a citizen-science observer sign-in link",
)
@api_view(["POST"])
@throttle_classes([CSLinkThrottle])
def observer_request_link(request, version):
    serializer = ObserverRequestLinkSerializer(data=request.data)
    # Same 200 whether or not the email belongs to an observer (no
    # enumeration) — mirror of forgot_password.
    if not serializer.is_valid():
        return Response(
            {"message": CS_LINK_SENT_MESSAGE}, status=status.HTTP_200_OK
        )
    user = SystemUser.objects.get(
        email=serializer.validated_data["email"],
        role=UserRoleTypes.observer,
    )
    dispatch_cs_magic_link(user)
    return Response(
        {"message": CS_LINK_SENT_MESSAGE}, status=status.HTTP_200_OK
    )


@extend_schema(
    request=ObserverVerifyLinkSerializer,
    responses={200: UserSerializer, 400: DefaultResponseSerializer},
    tags=["Auth"],
    summary="Exchange a magic-link token for a JWT session",
)
@api_view(["POST"])
@throttle_classes([CSLinkThrottle])
def observer_verify_link(request, version):
    serializer = ObserverVerifyLinkSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(
            {"message": validate_serializers_message(serializer.errors)},
            status=status.HTTP_400_BAD_REQUEST,
        )
    try:
        pk = signing.loads(
            serializer.validated_data["token"],
            salt=CS_LINK_SALT,
            max_age=CS_LINK_MAX_AGE,
        )
    except signing.BadSignature:
        return Response(
            {"message": "Invalid or expired sign-in link"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    user = SystemUser.objects.filter(
        pk=pk,
        role=UserRoleTypes.observer,
        deleted_at__isnull=True,
    ).first()
    if not user:
        return Response(
            {"message": "Invalid or expired sign-in link"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    user.last_login = timezone.now()
    # Opening a link only their inbox received proves address ownership.
    user.email_verified = True
    user.save(update_fields=["last_login", "email_verified"])
    refresh = RefreshToken.for_user(user)
    expiration_time = datetime.fromtimestamp(refresh.access_token["exp"])
    expiration_time = timezone.make_aware(expiration_time)
    data = {
        "user": UserSerializer(instance=user).data,
        "token": str(refresh.access_token),
        "expiration_time": expiration_time,
    }
    response = Response(data, status=status.HTTP_200_OK)
    response.set_cookie(
        "AUTH_TOKEN", str(refresh.access_token), expires=expiration_time
    )
    return response


class ReviewerListAPI(GenericAPIView):
    permission_classes = [IsAuthenticated, IsAdmin]
    serializer_class = UserReviewerSerializer
    pagination_class = Pagination
    queryset = SystemUser.objects.filter(
        role=UserRoleTypes.reviewer,
        # email_verified=True
    ).order_by("name").all()

    @extend_schema(
        summary="Get all reviewers",
        description=(
            "Fetch all reviewers to start new publication"
        ),
        parameters=[
            OpenApiParameter(
                name="page",
                default=1,
                required=True,
                type=OpenApiTypes.NUMBER,
                location=OpenApiParameter.QUERY,
            ),
            OpenApiParameter(
                name="search",
                required=False,
                type=OpenApiTypes.STR,
                location=OpenApiParameter.QUERY,
            ),
        ],
        tags=["Admin"],
        responses={
            200: UserReviewerSerializer(many=True),
            (200, "application/json"): inline_serializer(
                "ReviewerListResponse",
                fields={
                    "current": serializers.IntegerField(),
                    "total": serializers.IntegerField(),
                    "total_page": serializers.IntegerField(),
                    "data": UserReviewerSerializer(many=True),
                },
            ),
            400: DefaultResponseSerializer,
            500: DefaultResponseSerializer,
        },
    )
    def get(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        search = request.GET.get("search")
        if search:
            queryset = queryset.filter(
                Q(name__icontains=search) |
                Q(email__icontains=search)
            )
        page = self.paginate_queryset(queryset)
        serializer = self.get_serializer(page, many=True)
        return self.get_paginated_response(serializer.data)


class ReviewerTreeAPI(GenericAPIView):
    # Widened, not swapped: admins keep access (the start-publication picker
    # needs this roster, and an admin with no organization is normal), and
    # reviewers gain it because the Brief Builder lets a reviewer forward to
    # colleagues in or outside their own group. Unpaginated by design — the
    # whole roster, or the picker quietly lies about who exists.
    #
    # "Technical Working Group" is the reviewer's ``organization`` FK here
    # (the hub has no technical_working_group field); reviewers are grouped by
    # that organization, and those with none fall under "Unassigned".
    permission_classes = [IsAuthenticated, IsAdmin | IsReviewer]

    @extend_schema(
        summary="Get reviewers tree",
        description=(
            "Fetch all reviewers grouped by organization (Technical Working "
            "Group) for a TreeSelect picker."
        ),
        tags=["Admin"],
        responses={200: inline_serializer("ReviewerTreeResponse", fields={})},
    )
    def get(self, request, *args, **kwargs):
        qs = (
            SystemUser.objects.filter(role=UserRoleTypes.reviewer)
            .select_related("organization")
            .order_by("organization__name", "name")
        )

        groups = {}
        unassigned = []
        for user in qs:
            org = user.organization
            if org:
                groups.setdefault(org.id, (org, []))[1].append(user)
            else:
                unassigned.append(user)

        def node(user):
            return {
                "value": user.id,
                "title": user.name,
                "subtitle": user.email,
                "email_verified": user.email_verified,
                "selectable": True,
            }

        tree = [
            {
                "value": f"twg-{org_id}",
                "title": org.name,
                "selectable": False,
                "children": [node(user) for user in members],
            }
            for org_id, (org, members) in groups.items()
        ]
        if unassigned:
            tree.append(
                {
                    "value": "twg-unassigned",
                    "title": "Unassigned",
                    "selectable": False,
                    "children": [node(user) for user in unassigned],
                }
            )
        return Response(tree)
