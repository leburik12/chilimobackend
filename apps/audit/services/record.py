"""
The one function that writes to the audit log.

Every state transition in the system calls `record(...)`. The audit log
is append-only — enforced at the DB level by a BEFORE UPDATE OR DELETE
trigger that raises.

Reference: Architecture doc §9.1.
"""
from __future__ import annotations

import uuid
from typing import Any

from apps.audit.models import AuditEvent


def record(
    *,
    action: str,
    entity: str,
    entity_id: uuid.UUID | None = None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    actor=None,
    request_id: uuid.UUID | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> AuditEvent:
    """
    Write an audit event. Returns the created AuditEvent row.
    """
    actor_id = getattr(actor, "id", None) if actor else None
    actor_kind = "user" if actor else "system"

    return AuditEvent.objects.create(
        actor_user_id=actor_id,
        actor_kind=actor_kind,
        action=action,
        entity=entity,
        entity_id=entity_id,
        before=before,
        after=after,
        ip_address=ip_address,
        user_agent=user_agent or "",
        request_id=request_id,
    )
