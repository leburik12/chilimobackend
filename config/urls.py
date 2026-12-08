"""Root URLconf. Only /api/v1/ is public; django-admin is dev-only."""

from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("api/v1/", include("apps.api.urls.v1")),
]


# ---------------------------------------------------------------------------
# Error handlers — return JSON envelope for /api/, HTML for everything else
# ---------------------------------------------------------------------------

def api_404(request, exception=None):
    """Return the standard envelope for API 404s."""
    from django.http import JsonResponse
    if request.path.startswith("/api/"):
        request_id = getattr(request, "request_id", None)
        return JsonResponse(
            {"error": {
                "code": "NOT_FOUND",
                "message": "Resource not found.",
                "fields": {},
            }},
            status=404,
        )
    from django.views.defaults import page_not_found
    return page_not_found(request, exception)


def api_500(request):
    """Return the standard envelope for API 500s."""
    from django.http import JsonResponse
    if request.path.startswith("/api/"):
        request_id = getattr(request, "request_id", None)
        return JsonResponse(
            {"error": {
                "code": "INTERNAL_ERROR",
                "message": "Something went wrong. Quote the request id to support.",
                "fields": {"request_id": str(request_id) if request_id else None},
            }},
            status=500,
        )
    from django.views.defaults import server_error
    return server_error(request)


handler404 = "config.urls.api_404"
handler500 = "config.urls.api_500"
