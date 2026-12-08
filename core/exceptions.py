"""
The single exception handler for the entire API.

Every error — from any layer — is shaped into the same envelope:

    {"error": {"code": "...", "message": "...", "fields": {...}}}

Layers handled:
    1. Our domain exceptions (ApiError + subclasses)
    2. DRF's exception classes (AuthenticationFailed, NotAuthenticated,
       PermissionDenied, NotFound, ValidationError, Throttled, ...)
    3. Django's Http404 and PermissionDenied
    4. Django's core exceptions (SuspiciousOperation, RequestDataTooBig, ...)
    5. Anything else (500 with request_id)

The handler is registered in settings.REST_FRAMEWORK['EXCEPTION_HANDLER'].
"""
from __future__ import annotations

import logging

from django.core.exceptions import (
    ObjectDoesNotExist,
    PermissionDenied as DjangoPermissionDenied,
    SuspiciousOperation,
)
from django.http import Http404
from rest_framework import status
from rest_framework.exceptions import (
    APIException,
    AuthenticationFailed,
    NotAuthenticated,
    NotFound as DRFNotFound,
    PermissionDenied as DRFPermissionDenied,
    Throttled,
    ValidationError as DRFValidationError,
)
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Domain exceptions
# ---------------------------------------------------------------------------

class ApiError(Exception):
    """Base domain exception. Subclasses set status_code and code."""

    status_code: int = status.HTTP_400_BAD_REQUEST
    code: str = "API_ERROR"

    def __init__(self, message: str = "", *, fields: dict | None = None):
        self.message = message or self.__class__.__name__
        self.fields = fields or {}
        super().__init__(self.message)


class ValidationError(ApiError):
    status_code = status.HTTP_422_UNPROCESSABLE_ENTITY
    code = "VALIDATION_ERROR"


class ConflictError(ApiError):
    status_code = status.HTTP_409_CONFLICT
    code = "CONFLICT"


class NotFoundError(ApiError):
    status_code = status.HTTP_404_NOT_FOUND
    code = "NOT_FOUND"


class PermissionDeniedError(ApiError):
    status_code = status.HTTP_403_FORBIDDEN
    code = "PERMISSION_DENIED"


class RateLimitedError(ApiError):
    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    code = "RATE_LIMITED"


# ---------------------------------------------------------------------------
# The handler
# ---------------------------------------------------------------------------

def api_exception_handler(exc, context):
    """Wrap every exception in our envelope."""

    # 1. Domain exceptions
    if isinstance(exc, ApiError):
        return _envelope(
            code=exc.code,
            message=exc.message,
            fields=exc.fields,
            status=exc.status_code,
        )

    # 2. DRF exceptions — map to our envelope
    if isinstance(exc, DRFValidationError):
        return _envelope(
            code="VALIDATION_ERROR",
            message="Invalid request.",
            fields=_normalise_fields(exc.detail),
            status=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    if isinstance(exc, (AuthenticationFailed, NotAuthenticated)):
        return _envelope(
            code="UNAUTHORIZED",
            message="Authentication required.",
            fields={},
            status=status.HTTP_401_UNAUTHORIZED,
        )
    if isinstance(exc, (DRFPermissionDenied, DjangoPermissionDenied)):
        return _envelope(
            code="PERMISSION_DENIED",
            message="You do not have permission to perform this action.",
            fields={},
            status=status.HTTP_403_FORBIDDEN,
        )
    if isinstance(exc, (DRFNotFound, Http404, ObjectDoesNotExist)):
        return _envelope(
            code="NOT_FOUND",
            message="Resource not found.",
            fields={},
            status=status.HTTP_404_NOT_FOUND,
        )
    if isinstance(exc, Throttled):
        return _envelope(
            code="RATE_LIMITED",
            message=f"Rate limit exceeded. Retry in {exc.wait}s.",
            fields={"wait": exc.wait},
            status=status.HTTP_429_TOO_MANY_REQUESTS,
            headers={"Retry-After": str(exc.wait)},
        )
    if isinstance(exc, SuspiciousOperation):
        return _envelope(
            code="BAD_REQUEST",
            message="Bad request.",
            fields={},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if isinstance(exc, APIException):
        return _envelope(
            code=exc.default_code.upper(),
            message=str(exc.detail),
            fields=_normalise_fields(exc.detail),
            status=exc.status_code,
        )

    # 3. Unhandled — log and return 500 with the request_id
    request = context.get("request")
    request_id = getattr(request, "request_id", None)
    logger.exception("Unhandled exception [request_id=%s]", request_id)
    return _envelope(
        code="INTERNAL_ERROR",
        message="Something went wrong. Quote the request id to support.",
        fields={"request_id": str(request_id) if request_id else None},
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _envelope(*, code, message, fields, status, headers=None) -> Response:
    return Response(
        {"error": {"code": code, "message": message, "fields": fields}},
        status=status,
        headers=headers or {},
    )


def _normalise_fields(detail) -> dict:
    """DRF's error detail can be a dict, list, or string. Flatten to dict."""
    if isinstance(detail, dict):
        return {k: _flatten(v) for k, v in detail.items()}
    if isinstance(detail, list):
        return {"_": [_flatten(v) for v in detail]}
    return {"_": [_flatten(detail)]}


def _flatten(value):
    if isinstance(value, list):
        return [_flatten(v) for v in value]
    return str(value)
