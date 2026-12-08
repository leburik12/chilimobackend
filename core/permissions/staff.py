"""
Staff role permission checks. See DOC-008 §4 and DOC-009 §10.1.

Design rule: Super Administrator (SA) is a **superset** of every other role.
Any view that lists allowed roles for a staff member implicitly includes SA.
`IsStaff("PSM", "CO")` therefore permits PSM, CO, AND SA.

This is enforced once, here, so no individual view can forget it.
"""

from rest_framework.permissions import BasePermission

# The one role that overrides every gate.
SUPER_ADMIN = "SA"


def IsStaff(*allowed_roles: str):  # noqa: N802
    """
    Build a permission class that permits staff whose role is one of
    `allowed_roles`, OR any Super Administrator.

    SA is appended automatically. No caller needs to include it.
    """
    effective_roles = set(allowed_roles) | {SUPER_ADMIN}

    class _IsStaff(BasePermission):
        def has_permission(self, request, view) -> bool:
            user = request.user
            if not user or not user.is_authenticated:
                return False
            if not user.is_staff:
                return False
            role = getattr(getattr(user, "staff_profile", None), "role", None)
            return role in effective_roles

    _IsStaff.allowed_roles = tuple(sorted(effective_roles))
    return _IsStaff
