"""Thread-local for the current user — used by AuditModel and services."""

import threading

_local = threading.local()


def get_current_user():
    return getattr(_local, "user", None)


class AuditActorMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        _local.user = user if user and user.is_authenticated else None
        try:
            return self.get_response(request)
        finally:
            _local.user = None
