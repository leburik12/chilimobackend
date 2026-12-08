"""Admin API routes."""

from django.urls import path

from apps.api.views.admin.approvals import (
    ApprovalDetailView,
    ApprovalQueueView,
    ApproveView,
    RejectView,
    RequestChangesView,
)

urlpatterns = [
    path("admin/approvals", ApprovalQueueView.as_view(), name="admin-approvals"),
    path(
        "admin/approvals/<uuid:property_id>",
        ApprovalDetailView.as_view(),
        name="admin-approval",
    ),
    path(
        "admin/approvals/<uuid:property_id>/approve",
        ApproveView.as_view(),
        name="admin-approve",
    ),
    path(
        "admin/approvals/<uuid:property_id>/request-changes",
        RequestChangesView.as_view(),
        name="admin-request-changes",
    ),
    path(
        "admin/approvals/<uuid:property_id>/reject",
        RejectView.as_view(),
        name="admin-reject",
    ),
]
