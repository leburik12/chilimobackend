"""
Email OTP — issue and verify. Hashed codes, cooldown, attempt cap.

The email is sent via the notification layer, not directly. That way every
OTP has a Notification row, and every failure is logged.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta

from django.utils import timezone

from apps.accounts.models import EmailOTP, User
from apps.notifications.services.dispatch import enqueue

OTP_LENGTH = 6
OTP_TTL_MINUTES = 10
MAX_ATTEMPTS = 5
COOLDOWN_SECONDS = 60


class OTPError(Exception):
    """Base for OTP failures."""


class RateLimited(OTPError):
    """A new code was requested too soon after the last one."""


class InvalidCode(OTPError):
    """The submitted code is wrong, expired, or consumed."""


def issue(user: User, purpose: str) -> EmailOTP:
    """
    Issue a new OTP for `user` with the given `purpose`.

    Invalidates any prior un-consumed OTP for the same purpose. Enforces a
    60-second cooldown between issues.
    """
    now = timezone.now()
    last = (
        EmailOTP.objects.filter(user=user, purpose=purpose)
        .order_by("-created_at")
        .first()
    )
    if last and (now - last.created_at).total_seconds() < COOLDOWN_SECONDS:
        remaining = COOLDOWN_SECONDS - int((now - last.created_at).total_seconds())
        raise RateLimited(f"Please wait {remaining}s before requesting a new code.")

    # Invalidate any old unconsumed codes for this purpose
    EmailOTP.objects.filter(
        user=user, purpose=purpose, consumed_at__isnull=True
    ).update(
        consumed_at=now,
    )

    code = _generate_code()
    otp = EmailOTP.objects.create(
        user=user,
        purpose=purpose,
        code_hash=_hash(code),
        expires_at=now + timedelta(minutes=OTP_TTL_MINUTES),
    )
    enqueue(
        template="email_otp",
        recipient=user.email,
        payload={"code": code},
        channels=["email"],
        user_id=user.id,
    )
    return otp


def verify(user: User, purpose: str, code: str) -> None:
    """
    Verify a code. On success, mark consumed. On failure, increment attempts.

    Raises InvalidCode on any failure.
    """
    now = timezone.now()
    otp = (
        EmailOTP.objects.filter(user=user, purpose=purpose, consumed_at__isnull=True)
        .order_by("-created_at")
        .first()
    )
    if otp is None:
        raise InvalidCode("No active code. Request a new one.")
    if otp.expires_at < now:
        otp.consumed_at = now
        otp.save(update_fields=["consumed_at"])
        raise InvalidCode("Code has expired. Request a new one.")
    if otp.attempts >= MAX_ATTEMPTS:
        otp.consumed_at = now
        otp.save(update_fields=["consumed_at"])
        raise InvalidCode("Too many attempts. Request a new code.")

    if otp.code_hash != _hash(code):
        otp.attempts += 1
        otp.save(update_fields=["attempts"])
        raise InvalidCode("Incorrect code.")

    otp.consumed_at = now
    otp.save(update_fields=["consumed_at"])


def _generate_code() -> str:
    return "".join(secrets.choice("0123456789") for _ in range(OTP_LENGTH))


def _hash(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()
