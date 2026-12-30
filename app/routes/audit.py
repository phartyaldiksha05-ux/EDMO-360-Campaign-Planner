"""Module 6 API route: filterable audit history for Marketing Users."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import require_marketing_user
from app.database import get_db
from app.models.audit_log import AuditLog
from app.models.user import User
from app.schemas.audit_log import AuditLogResponse

router = APIRouter(prefix="/api/audit-logs", tags=["audit"])


@router.get("", response_model=list[AuditLogResponse])
def list_audit_logs(
    brief_id: int | None = Query(default=None),
    action: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    _current_user: User = Depends(require_marketing_user),
    db: Session = Depends(get_db),
) -> list[AuditLogResponse]:
    """Return audit trail entries ordered newest first (Marketing User only)."""
    stmt = select(AuditLog)
    if brief_id is not None:
        stmt = stmt.where(AuditLog.event_brief_id == brief_id)
    if action and action.strip() and action.strip().lower() != "all":
        stmt = stmt.where(AuditLog.action == action.strip().upper())
    stmt = stmt.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(limit)
    rows = list(db.execute(stmt).scalars().all())
    return [AuditLogResponse.model_validate(row) for row in rows]
