"""
GET /api/v1/cms/pages/<slug> — the dynamic content for one page.

The frontend hits this on page mount. Response:
    {"data": {"page": "home", "locale": "en", "slots": {...}}}
"""

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.cms.selectors import get_published_page


class CmsPageView(APIView):
    authentication_classes = []
    permission_classes = []

    def get(self, request, slug: str):
        locale = request.query_params.get("locale", request.locale)
        variant = request.query_params.get("variant", "default")

        page = get_published_page(slug=slug, locale=locale, variant=variant)
        if page is None:
            return Response(
                {
                    "error": {
                        "code": "NOT_FOUND",
                        "message": f"Page '{slug}' not found or not published.",
                        "fields": {},
                    }
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response({"data": page})
