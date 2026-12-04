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


class ActionEnum(Enum):
    CREATE = 'create'
    READ = 'read'
    UPDATE = 'update'
    DELETE = 'delete'

    @classmethod
    def choices(cls):
        return [(tag.value, tag.name.capitalize()) for tag in cls]
