"""
Django-level error envelope middleware.

Handles every error path that DRF's exception handler can't see:

    1. 404s from the URLConf (raised before the view is built)
    2. 500s from unhandled exceptions in any middleware
    3. Django's HTML error pages (any status, any path under /api/)

The approach: for any /api/* response with a 4xx/5xx status AND an HTML
content type, replace the body with our JSON envelope. This catches both
`process_exception` (which fires for unhandled exceptions) and the
404-from-URLConf path (which does NOT trigger process_exception, because
Django converts it to a response via handler404).

Registered as the outermost middleware in MIDDLEWARE.
"""
from __future__ import annotations

import logging

from django.http import JsonResponse


logger = logging.getLogger(__name__)


class ErrorEnvelopeMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        # If this is an /api/ request that produced an HTML error page,
        # replace the body with our envelope.
        if request.path.startswith("/api/") and self._is_html_error(response):
            return self._wrap(response, request)
        return response

    def process_exception(self, request, exception):
        """Explicit exception handler — belt and suspenders."""
        if not request.path.startswith("/api/"):
            return None
        request_id = getattr(request, "request_id", None)
        logger.exception("Middleware-level unhandled exception [request_id=%s]",
                         request_id)
        return JsonResponse(
            {"error": {
                "code": "INTERNAL_ERROR",
                "message": "Something went wrong. Quote the request id to support.",
                "fields": {"request_id": str(request_id) if request_id else None},
            }},
            status=500,
        )

    # -----------------------------------------------------------------

    @staticmethod
    def _is_html_error(response) -> bool:
        if response.status_code < 400:
            return False
        content_type = response.get("Content-Type", "")
        return "text/html" in content_type

    @staticmethod
    def _wrap(response, request) -> JsonResponse:
        status = response.status_code
        request_id = getattr(request, "request_id", None)

        code, message = _default_message(status)
        return JsonResponse(
            {"error": {
                "code": code,
                "message": message,
                "fields": {"request_id": str(request_id) if request_id else None}
                          if status >= 500 else {},
            }},
            status=status,
        )


def _default_message(status: int) -> tuple[str, str]:
    if status == 404:
        return ("NOT_FOUND", "Resource not found.")
    if status == 403:
        return ("PERMISSION_DENIED", "You do not have permission to perform this action.")
    if status == 401:
        return ("UNAUTHORIZED", "Authentication required.")
    if status == 405:
        return ("METHOD_NOT_ALLOWED", "Method not allowed.")
    if 400 <= status < 500:
        return ("BAD_REQUEST", "Bad request.")
    return ("INTERNAL_ERROR", "Something went wrong. Quote the request id to support.")
