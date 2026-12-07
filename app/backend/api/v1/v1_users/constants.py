from enum import Enum


class UserRoleTypes:
    admin = 1
    reviewer = 2
    # Citizen-science observer (optional weather module). Observer endpoints
    # scope by the user's bound administration; the SystemUser.administration
    # FK that enables them lands with the citizen-science port (Phase E).
    observer = 3

    FieldStr = {
        admin: "Admin",
        reviewer: "Reviewer",
        observer: "Observer",
    }


# Citizen-science magic link (Phase E): a purpose-salted signed pk, framework
# signing only — no token table. 7-day validity per the product brief. The
# salt must match between the generator (v1_jobs.job._cs_link_token) and the
# verifier (v1_users.views.observer_verify_link).
CS_LINK_SALT = "cs-magic-link"
CS_LINK_MAX_AGE = 7 * 24 * 3600


class ActionEnum(Enum):
    CREATE = 'create'
    READ = 'read'
    UPDATE = 'update'
    DELETE = 'delete'

    @classmethod
    def choices(cls):
        return [(tag.value, tag.name.capitalize()) for tag in cls]
