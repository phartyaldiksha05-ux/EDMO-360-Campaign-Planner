"""Module 5 API routes: simulated campaign launch readiness, execution, and receipts."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth.dependencies import require_marketing_user, require_marketing_user_with_csrf
from app.database import get_db
from app.models.event_brief import EventBrief
from app.models.user import User
from app.schemas.launch import LaunchRecordResponse, LaunchStatusResponse
from app.services.launch_service import (
    LaunchRuleError,
    execute_simulated_launch,
    get_launch_readiness,
    list_all_launches,
)

router = APIRouter(tags=["launches"])


def _get_brief_or_404(db: Session, brief_id: int) -> EventBrief:
    brief = db.get(EventBrief, brief_id)
    if brief is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event brief not found.")
    return brief


@router.get("/api/launches", response_model=list[LaunchRecordResponse])
def get_all_launches(
    _current_user: User = Depends(require_marketing_user),
    db: Session = Depends(get_db),
) -> list[LaunchRecordResponse]:
    """List all simulated launches across all event briefs."""
    return [LaunchRecordResponse(**rec) for rec in list_all_launches(db)]


@router.get("/api/briefs/{brief_id}/launch/status", response_model=LaunchStatusResponse)
def get_brief_launch_status(
    brief_id: int,
    _current_user: User = Depends(require_marketing_user),
    db: Session = Depends(get_db),
) -> LaunchStatusResponse:
    """Return live launch readiness checklist and launch receipt if already launched."""
    brief = _get_brief_or_404(db, brief_id)
    return LaunchStatusResponse(**get_launch_readiness(db, brief))


@router.post("/api/briefs/{brief_id}/launch", response_model=LaunchRecordResponse)
def launch_brief_campaigns(
    brief_id: int,
    current_user: User = Depends(require_marketing_user_with_csrf),
    db: Session = Depends(get_db),
) -> LaunchRecordResponse:
    """Execute a simulated campaign launch once all approval & validation gates pass."""
    brief = _get_brief_or_404(db, brief_id)
    try:
        receipt = execute_simulated_launch(db, brief, current_user)
    except LaunchRuleError as exc:
        detail: dict[str, object] | str = (
            {"message": exc.message, "errors": [{"field": "launch", "rule": "launch_gate", "message": i} for i in exc.issues]}
            if exc.issues
            else exc.message
        )
        raise HTTPException(status_code=exc.status_code, detail=detail) from exc
    return LaunchRecordResponse(**receipt)
