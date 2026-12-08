"""
MFA via TOTP. Enrollment + verification.

Mandatory for SA, FM, and partner owners. Optional for others.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time

from apps.accounts.models import User


class MFAError(Exception):
    pass


class MFAAlreadyEnabled(MFAError):
    pass


class InvalidMFACode(MFAError):
    pass


def enroll(user: User) -> tuple[str, str]:
    """
    Generate a TOTP secret and provisioning URI. Store the secret on the user.
    Returns (secret_b32, provisioning_uri).
    """
    if user.mfa_secret_enc:
        raise MFAAlreadyEnabled("MFA is already enabled for this user.")
    secret = base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")
    user.mfa_secret_enc = secret.encode()
    user.save(update_fields=["mfa_secret_enc", "updated_at"])
    uri = f"otpauth://totp/Chilimo:{user.email}?secret={secret}&issuer=Chilimo"
    return secret, uri


def verify(user: User, code: str) -> None:
    """Verify a 6-digit TOTP code. Tolerates one 30s window of drift."""
    if not user.mfa_secret_enc:
        raise InvalidMFACode("MFA is not enabled for this user.")
    secret = (
        user.mfa_secret_enc.decode()
        if isinstance(user.mfa_secret_enc, bytes)
        else user.mfa_secret_enc
    )
    if not _totp_matches(secret, code):
        raise InvalidMFACode("Invalid MFA code.")


def _totp_matches(secret_b32: str, code: str) -> bool:
    # Pad if needed
    padded = secret_b32 + "=" * (-len(secret_b32) % 8)
    key = base64.b32decode(padded)
    # Check the current 30s window and one on either side
    now = int(time.time()) // 30
    for offset in (-1, 0, 1):
        if _hotp(key, now + offset) == code:
            return True
    return False


def _hotp(key: bytes, counter: int) -> str:
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    truncated = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return f"{truncated % 1_000_000:06d}"
