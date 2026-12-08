"""Public API routes — no authentication required."""

from django.urls import path

from apps.api.views.public.cms import CmsPageView
from apps.api.views.public.stays_booking import StayBookView
from apps.api.views.public.stays_detail import StaysDetailView
from apps.api.views.public.stays_search import StaysSearchView
from apps.api.views.public.payments import (
    ChapaCallbackView,
    ConfirmPaymentView,
    ChapaWebhookView,
)

urlpatterns = [
    path("stays/search", StaysSearchView.as_view(), name="stays-search"),
    path("stays/<slug:slug>/book", StayBookView.as_view(), name="stays-book"),
    path("stays/<slug:slug>", StaysDetailView.as_view(), name="stays-detail"),
    path("cms/pages/<slug:slug>", CmsPageView.as_view(), name="cms-page"),
    path("payments/confirm", ConfirmPaymentView.as_view(), name="payment-confirm"),
    path("payments/chapa/callback", ChapaCallbackView.as_view(), name="chapa-callback"),
    path("payments/confirm", ConfirmPaymentView.as_view(), name="payment-confirm"),
    path("payments/chapa/callback", ChapaCallbackView.as_view(), name="chapa-callback"),
    path("payments/chapa/webhook", ChapaWebhookView.as_view(), name="chapa-webhook"),
]
