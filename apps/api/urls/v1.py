"""Top-level /api/v1/ router."""

from django.http import JsonResponse
from django.urls import include, path

from apps.api.views.account.auth import LoginView, LogoutView, RefreshView
from apps.api.views.account.auth import (
    LoginView,
    LogoutView,
    RefreshView,
    RequestOTPView,
    VerifyOTPView,
    MFAEnrollView,
    MFAVerifyView,
)


def health(_request):
    return JsonResponse({"data": {"status": "ok"}})


urlpatterns = [
    path("health/", health, name="health"),
    path("auth/login", LoginView.as_view(), name="auth-login"),
    path("auth/refresh", RefreshView.as_view(), name="auth-refresh"),
    path("auth/logout", LogoutView.as_view(), name="auth-logout"),
    path("", include("apps.api.urls.public")),
    path("", include("apps.api.urls.partner")),
    path("", include("apps.api.urls.admin")),
    path("auth/otp/request", RequestOTPView.as_view(), name="auth-otp-request"),
    path("auth/otp/verify", VerifyOTPView.as_view(), name="auth-otp-verify"),
    path("auth/mfa/enroll", MFAEnrollView.as_view(), name="auth-mfa-enroll"),
    path("auth/mfa/verify", MFAVerifyView.as_view(), name="auth-mfa-verify"),
]
