import hmac
from django.conf import settings
from rest_framework.permissions import BasePermission
from api.v1.v1_users.constants import UserRoleTypes


class IsReviewer(BasePermission):
    def has_permission(self, request, view):
        if request.user.role == UserRoleTypes.reviewer:
            return True
        return False


class IsAdmin(BasePermission):
    def has_permission(self, request, view):
        if request.user.role == UserRoleTypes.admin:
            return True
        return False


class IsCitizenScienceManager(BasePermission):
    """Admin, or a user delegated the citizen-science network (CS-DEL-1).

    Deliberately NOT a widening of IsAdmin: that class also guards
    publications, settings and the source config, so relaxing it there would
    hand all of those over too. Only the citizen-science views swap to this.

    ponytail: ``manages_citizen_science`` is a SystemUser field that lands with
    the citizen-science port (Phase E). Until then getattr defaults to False,
    so only admins pass — the endpoints exist but the delegation path is inert.
    """

    def has_permission(self, request, view):
        user = request.user
        return user.role == UserRoleTypes.admin or getattr(
            user, "manages_citizen_science", False
        )


class IsObserver(BasePermission):
    """Citizen-science observer: must have the role AND a bound administration
    — every observer endpoint scopes by request.user.administration.

    ponytail: ``SystemUser.administration`` lands with the citizen-science port
    (Phase E); until then getattr defaults to None, so this denies everyone
    (no observers exist yet) rather than raising.
    """

    def has_permission(self, request, view):
        return (
            request.user.role == UserRoleTypes.observer
            and getattr(request.user, "administration_id", None) is not None
        )


class HasApiKey(BasePermission):
    """Authenticates machine-to-machine pipeline push endpoints (DIH-1).

    Reads the raw key from the request META header defined by
    X_API_KEY_HEADER (default: HTTP_X_API_KEY) and compares it to
    settings.X_API_KEY using a constant-time comparison. No SystemUser /
    JWT involved — these endpoints are key-only. Per-tenant keys = MT-8.
    """

    def has_permission(self, request, view):
        sent = request.META.get(settings.X_API_KEY_HEADER, "")
        if not sent or not settings.X_API_KEY:
            return False
        return hmac.compare_digest(sent, settings.X_API_KEY)
