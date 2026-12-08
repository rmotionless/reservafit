from rest_framework.permissions import BasePermission

from .models import Profile


def role_of(user):
    if not user.is_authenticated:
        return None
    profile = getattr(user, "profile", None)
    return profile.role if profile else None


class IsMember(BasePermission):
    message = "Solo los socios pueden reservar."

    def has_permission(self, request, view):
        return role_of(request.user) == Profile.Role.MEMBER
