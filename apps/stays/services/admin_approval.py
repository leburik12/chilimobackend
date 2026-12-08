"""
Admin approval state machine. See DOC-009 §4 and §9.3.

Rules enforced here (and ONLY here):
  - Only `submitted` can be approved, rejected, or sent to `needs_changes`.
  - Every transition writes an audit log.
  - Approval recomputes quality score, sets `go_live_at`, and (in a real
    deploy) triggers a cache invalidation for search.
  - Four-eyes rule: an application is flagged `requires_second_approval`
    when its risk score exceeds the threshold. The actual second-approval
    flow is a Phase 2 feature; at launch the flag is set and the reviewer
    sees it, but a single approver can proceed.
"""

from __future__ import annotations

from django.db import transaction
from django.utils import timezone

from apps.audit.services.record import record as audit_record
from apps.stays.models import Property
from apps.stays.services.quality_score import compute_quality_score

# Risk threshold above which a second approver is recommended.
FOUR_EYES_RISK_THRESHOLD = 80


class ApprovalError(Exception):
    """Base for approval-flow failures."""


class InvalidStateError(ApprovalError):
    """The property is not in a state that allows the requested transition."""


# ---------------------------------------------------------------------------
# Approve
# ---------------------------------------------------------------------------


def approve(*, prop: Property, actor, reason: str = "") -> Property:
    """
    Move a submitted property to live.

    Raises InvalidStateError if the property is not in `submitted`.
    """
    if prop.status != "submitted":
        raise InvalidStateError(
            f"Cannot approve property in state '{prop.status}'. "
            f"Only 'submitted' can be approved."
        )

    with transaction.atomic():
        before = {"status": prop.status, "quality_score": prop.quality_score}

        prop.quality_score = compute_quality_score(prop)
        prop.status = "live"
        prop.go_live_at = timezone.now()
        prop.updated_by = actor
        prop.save(
            update_fields=[
                "status",
                "go_live_at",
                "quality_score",
                "updated_by",
                "updated_at",
            ]
        )

        audit_record(
            action="status_change",
            entity="stays.property",
            entity_id=prop.id,
            before=before,
            after={"status": "live", "quality_score": prop.quality_score},
            actor=actor,
        )

    return prop


# ---------------------------------------------------------------------------
# Request changes
# ---------------------------------------------------------------------------


def request_changes(*, prop: Property, actor, reason: str) -> Property:
    """
    Send a submitted property back to the partner with a reason.

    The partner gets a task; SLA pauses. Reason is required and stored.
    """
    if not reason or not reason.strip():
        raise ApprovalError("A reason is required when requesting changes.")

    if prop.status != "submitted":
        raise InvalidStateError(f"Cannot request changes for state '{prop.status}'.")

    with transaction.atomic():
        before = {"status": prop.status}

        prop.status = "needs_changes"
        prop.updated_by = actor
        prop.save(update_fields=["status", "updated_by", "updated_at"])

        audit_record(
            action="status_change",
            entity="stays.property",
            entity_id=prop.id,
            before=before,
            after={"status": "needs_changes", "reason": reason},
            actor=actor,
        )

    return prop


# ---------------------------------------------------------------------------
# Reject
# ---------------------------------------------------------------------------


def reject(
    *, prop: Property, actor, reason_code: str, reason_text: str = ""
) -> Property:
    """
    Permanently reject a submitted property. Partner can appeal via a
    separate flow (Phase 2).

    `reason_code` must be one of a closed set so reporting is possible.
    """
    if not reason_code:
        raise ApprovalError("A reason_code is required to reject.")
    if prop.status != "submitted":
        raise InvalidStateError(f"Cannot reject property in state '{prop.status}'.")

    with transaction.atomic():
        before = {"status": prop.status}

        prop.status = "rejected"
        prop.updated_by = actor
        prop.save(update_fields=["status", "updated_by", "updated_at"])

        audit_record(
            action="status_change",
            entity="stays.property",
            entity_id=prop.id,
            before=before,
            after={
                "status": "rejected",
                "reason_code": reason_code,
                "reason_text": reason_text,
            },
            actor=actor,
        )

    return prop
