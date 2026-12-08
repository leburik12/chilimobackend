"""
Partner permissions. Enforces that the caller is a signed-in partner user
scoped to the partner that owns the requested property.
"""

from rest_framework.permissions import BasePermission

from apps.accounts.models import PartnerUser


class IsPartnerOwner(BasePermission):
    """Caller must be `is_partner_owner=True` on their User."""

    def has_permission(self, request, view) -> bool:
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_partner_owner
        )


class IsPartnerTeamMember(BasePermission):
    """Caller must be a member of any partner team with an active role."""

    def has_permission(self, request, view) -> bool:
        if not request.user or not request.user.is_authenticated:
            return False
        return PartnerUser.objects.filter(
            user=request.user,
            revoked_at__isnull=True,
        ).exists()
