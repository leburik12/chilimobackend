"""
JWT session management. Issues access + refresh tokens, rotates refresh
tokens, blacklists logged-out sessions.

Access token: 15 minutes. Refresh token: 7 days. Refresh rotation is
enabled, so every refresh issues a new refresh token and blacklists the
old one (Architecture doc §7.3).
"""

from __future__ import annotations

from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import User


class SessionError(Exception):
    """Base for session-related failures."""


class InvalidCredentials(SessionError):
    """Email/password combination is wrong, or account is inactive."""


class InvalidRefreshToken(SessionError):
    """Refresh token is expired, revoked, or malformed."""


def authenticate(email: str, password: str) -> User:
    """Verify email + password. Returns the User on success."""
    try:
        user = User.objects.get(email__iexact=email)
    except User.DoesNotExist:
        raise InvalidCredentials("Invalid email or password.")
    if not user.is_active:
        raise InvalidCredentials("Account is inactive.")
    if not user.check_password(password):
        raise InvalidCredentials("Invalid email or password.")
    return user


def issue_tokens(user: User) -> dict:
    """Create an access + refresh token pair for the user."""
    refresh = RefreshToken.for_user(user)
    return {
        "access": str(refresh.access_token),
        "refresh": str(refresh),
        "user": {
            "id": str(user.id),
            "email": user.email,
            "is_partner_owner": user.is_partner_owner,
            "is_staff": user.is_staff,
        },
    }


def rotate_refresh(refresh_token: str) -> dict:
    """Validate a refresh token, blacklist it, return a new pair."""
    try:
        old = RefreshToken(refresh_token)
        old.blacklist()
        user = User.objects.alive().get(id=old["user_id"])
    except (TokenError, User.DoesNotExist):
        raise InvalidRefreshToken("Refresh token is invalid or expired.")
    return issue_tokens(user)


def logout(refresh_token: str) -> None:
    """Blacklist a refresh token. Access token expires on its own."""
    try:
        RefreshToken(refresh_token).blacklist()
    except TokenError:
        pass  # already invalid — no-op
