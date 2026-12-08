"""X-Response-Time-MS header — used to monitor the p75 SLAs."""

import time


class TimingMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        start = time.monotonic()
        response = self.get_response(request)
        response["X-Response-Time-MS"] = str(int((time.monotonic() - start) * 1000))
        return response
