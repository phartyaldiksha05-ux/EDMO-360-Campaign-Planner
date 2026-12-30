"""Protected dashboard summary endpoint for Marketing Users."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.dependencies import require_marketing_user
from app.database import get_db
from app.models.audit_log import AuditLog
from app.models.event_brief import EventBrief, PlanStatus
from app.models.user import User

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/summary")
def get_dashboard_summary(
    _current_user: User = Depends(require_marketing_user),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    """Return high-level planner metrics (protected by Marketing User RBAC)."""
    total_briefs = db.scalar(select(func.count(EventBrief.id))) or 0
    approved_plans = (
        db.scalar(select(func.count(EventBrief.id)).where(EventBrief.plan_status == PlanStatus.APPROVED)) or 0
    )
    launched_campaigns = (
        db.scalar(select(func.count(EventBrief.id)).where(EventBrief.plan_status == PlanStatus.LAUNCHED)) or 0
    )
    audit_events = db.scalar(select(func.count(AuditLog.id))) or 0

    return {
        "total_briefs": total_briefs,
        "approved_plans": approved_plans,
        "launched_campaigns": launched_campaigns,
        "audit_events": audit_events,
    }
