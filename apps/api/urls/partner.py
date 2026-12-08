"""Partner API routes. All require IsPartnerOwner on the view."""

from django.urls import path

from apps.api.views.partner.calendar import (
    PartnerCalendarBulkEditView,
    PartnerCalendarReadView,
)
from apps.api.views.partner.properties import (
    PartnerPropertiesListCreateView,
    PartnerPropertyContentView,
    PartnerPropertyDetailView,
    PartnerPropertySubmitView,
)
from apps.api.views.partner.reservations import (
    PartnerReservationDetailView,
    PartnerReservationsListView,
)

urlpatterns = [
    path(
        "partner/properties",
        PartnerPropertiesListCreateView.as_view(),
        name="partner-properties",
    ),
    path(
        "partner/properties/<slug:slug>",
        PartnerPropertyDetailView.as_view(),
        name="partner-property",
    ),
    path(
        "partner/properties/<slug:slug>/content",
        PartnerPropertyContentView.as_view(),
        name="partner-property-content",
    ),
    path(
        "partner/properties/<slug:slug>/submit",
        PartnerPropertySubmitView.as_view(),
        name="partner-property-submit",
    ),
    path(
        "partner/properties/<slug:slug>/calendar",
        PartnerCalendarReadView.as_view(),
        name="partner-calendar",
    ),
    path(
        "partner/properties/<slug:slug>/calendar/bulk",
        PartnerCalendarBulkEditView.as_view(),
        name="partner-calendar-bulk",
    ),
    path(
        "partner/reservations",
        PartnerReservationsListView.as_view(),
        name="partner-reservations",
    ),
    path(
        "partner/reservations/<str:ref>",
        PartnerReservationDetailView.as_view(),
        name="partner-reservation",
    ),
]
