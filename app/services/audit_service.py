"""Centralized audit logging helper tied to the authenticated server-side user."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.models.user import User


def record_audit_log(
    db: Session,
    *,
    user: User | None,
    action: str,
    entity_type: str,
    entity_id: int,
    summary: str,
    event_brief_id: int | None = None,
    details: dict[str, Any] | None = None,
    actor_email: str | None = None,
) -> AuditLog:
    """Append an AuditLog row in the caller's active database transaction.

    Note: Does NOT commit on its own so the business change and audit record
    commit or roll back atomically together. `user` may be None only for
    unauthenticated public submissions (e.g., SUBMIT_ACCESS_REQUEST).
    """
    resolved_email = user.email if user is not None else (actor_email or "public-requester")
    entry = AuditLog(
        user_id=user.id if user is not None else None,
        user_email=resolved_email,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        event_brief_id=event_brief_id,
        summary=summary,
        details_json=details or {},
    )
    db.add(entry)
    return entry
