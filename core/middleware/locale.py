"""Parse Accept-Language into request.locale. Never read locale from URL."""


class LocaleMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        header = request.headers.get("Accept-Language", "en")
        request.locale = header.split(",")[0].split("-")[0].strip().lower() or "en"
        return self.get_response(request)
