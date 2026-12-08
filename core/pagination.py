"""Pagination — page-number for small lists, cursor for high-volume."""

from rest_framework.pagination import (
    CursorPagination,
    PageNumberPagination,
)


class DefaultPagination(PageNumberPagination):
    """Page-number for catalog and admin lists."""

    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


class HighVolumePagination(CursorPagination):
    """Cursor for bookings, audit log, search results."""

    page_size = 50
    ordering = "-created_at"
