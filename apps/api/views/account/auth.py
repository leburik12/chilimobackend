"""
Auth endpoints — login, refresh, logout.

POST /api/v1/auth/login     {email, password}  → {access, refresh, user}
POST /api/v1/auth/refresh   {refresh}          → {access, refresh, user}
POST /api/v1/auth/logout    {refresh}          → 204
"""

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.services.sessions import (
    InvalidCredentials,
    InvalidRefreshToken,
    authenticate,
    issue_tokens,
    logout,
    rotate_refresh,
)

from apps.accounts.services.mfa import (
    InvalidMFACode,
    MFAAlreadyEnabled,
    enroll as mfa_enroll,
    verify as mfa_verify,
)
from apps.accounts.services.otp import (
    InvalidCode,
    OTPError,
    RateLimited,
    issue as otp_issue,
    verify as otp_verify,
)


class LoginView(APIView):
    authentication_classes = []
    permission_classes = []

    def post(self, request):
        email = (request.data.get("email") or "").strip()
        password = request.data.get("password") or ""
        if not email or not password:
            return _error(
                "MISSING_CREDENTIALS",
                "email and password are required.",
                status.HTTP_400_BAD_REQUEST,
            )
        try:
            user = authenticate(email, password)
        except InvalidCredentials as e:
            return _error("INVALID_CREDENTIALS", str(e), status.HTTP_401_UNAUTHORIZED)

        if user.mfa_secret_enc:
            from django.core import signing

            mfa_token = signing.dumps({"user_id": str(user.id)})
            return Response({"data": {"mfa_required": True, "mfa_token": mfa_token}})

        return Response({"data": issue_tokens(user)})


class RefreshView(APIView):
    authentication_classes = []
    permission_classes = []

    def post(self, request):
        refresh_token = request.data.get("refresh") or ""
        if not refresh_token:
            return _error(
                "MISSING_TOKEN", "refresh is required.", status.HTTP_400_BAD_REQUEST
            )
        try:
            data = rotate_refresh(refresh_token)
        except InvalidRefreshToken as e:
            return _error("INVALID_REFRESH", str(e), status.HTTP_401_UNAUTHORIZED)
        return Response({"data": data})


class LogoutView(APIView):
    authentication_classes = []
    permission_classes = []

    def post(self, request):
        refresh_token = request.data.get("refresh") or ""
        if refresh_token:
            logout(refresh_token)
        return Response(status=status.HTTP_204_NO_CONTENT)


class RequestOTPView(APIView):
    """POST /api/v1/auth/otp/request {email, purpose}"""

    authentication_classes = []
    permission_classes = []

    def post(self, request):
        from apps.accounts.models import User

        email = (request.data.get("email") or "").strip()
        purpose = request.data.get("purpose") or "signup_verify"
        if not email:
            return _error(
                "MISSING_EMAIL", "email is required.", status.HTTP_400_BAD_REQUEST
            )
        try:
            user = User.objects.get(email__iexact=email)
        except User.DoesNotExist:
            # Don't leak whether the email exists
            return Response({"data": {"ok": True}})
        try:
            otp_issue(user, purpose)
        except RateLimited as e:
            return _error("RATE_LIMITED", str(e), status.HTTP_429_TOO_MANY_REQUESTS)
        except OTPError as e:
            return _error("OTP_ERROR", str(e), status.HTTP_400_BAD_REQUEST)
        return Response({"data": {"ok": True}})


class VerifyOTPView(APIView):
    """POST /api/v1/auth/otp/verify {email, purpose, code}"""

    authentication_classes = []
    permission_classes = []

    def post(self, request):
        from apps.accounts.models import User

        email = (request.data.get("email") or "").strip()
        purpose = request.data.get("purpose") or "signup_verify"
        code = (request.data.get("code") or "").strip()
        try:
            user = User.objects.get(email__iexact=email)
        except User.DoesNotExist:
            return _error(
                "INVALID_CODE", "Incorrect code.", status.HTTP_401_UNAUTHORIZED
            )
        try:
            otp_verify(user, purpose, code)
        except InvalidCode as e:
            return _error("INVALID_CODE", str(e), status.HTTP_401_UNAUTHORIZED)

        # Mark the user verified for the matching purpose
        from django.utils import timezone

        now = timezone.now()
        if purpose == "signup_verify" and not user.email_verified_at:
            user.email_verified_at = now
            user.save(update_fields=["email_verified_at", "updated_at"])

        return Response({"data": {"verified": True}})


class MFAEnrollView(APIView):
    """POST /api/v1/auth/mfa/enroll — returns a provisioning URI."""

    def post(self, request):
        try:
            secret, uri = mfa_enroll(request.user)
        except MFAAlreadyEnabled as e:
            return _error("MFA_ALREADY_ENABLED", str(e), status.HTTP_409_CONFLICT)
        return Response({"data": {"secret": secret, "provisioning_uri": uri}})


class MFAVerifyView(APIView):
    """POST /api/v1/auth/mfa/verify {code}"""

    authentication_classes = []
    permission_classes = []

    def post(self, request):
        # Used during login when the user has MFA enabled. Reads from a
        # short-lived token issued by LoginView instead of a JWT.
        mfa_token = request.data.get("mfa_token") or ""
        code = request.data.get("code") or ""
        from apps.accounts.models import User
        from django.core import signing

        try:
            payload = signing.loads(mfa_token, max_age=300)
        except signing.BadSignature:
            return _error(
                "INVALID_TOKEN",
                "Invalid or expired MFA token.",
                status.HTTP_401_UNAUTHORIZED,
            )
        try:
            user = User.objects.get(id=payload["user_id"])
        except User.DoesNotExist:
            return _error(
                "INVALID_TOKEN", "User not found.", status.HTTP_401_UNAUTHORIZED
            )
        try:
            mfa_verify(user, code)
        except InvalidMFACode as e:
            return _error("INVALID_CODE", str(e), status.HTTP_401_UNAUTHORIZED)
        from apps.accounts.services.sessions import issue_tokens

        return Response({"data": issue_tokens(user)})


def _error(code: str, message: str, http_status: int) -> Response:
    return Response(
        {"error": {"code": code, "message": message, "fields": {}}},
        status=http_status,
    )
