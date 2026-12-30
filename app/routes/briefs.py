"""Module 1 API routes: Event Brief CRUD with validation, RBAC, CSRF, and audit logging."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.auth.dependencies import require_marketing_user, require_marketing_user_with_csrf
from app.database import get_db
from app.models.event_brief import EventBrief, PlanStatus
from app.models.user import User
from app.schemas.event_brief import EventBriefCreate, EventBriefResponse, EventBriefUpdate
from app.services.audit_service import record_audit_log
from app.services.recommendation_service import CampaignRuleError, reset_approval_if_needed

router = APIRouter(prefix="/api/briefs", tags=["briefs"])


def _serialize_brief(db: Session, brief: EventBrief) -> EventBriefResponse:
    selected = [c for c in brief.campaigns if c.is_selected]
    approved_email: str | None = None
    if brief.plan_approved_by_id is not None:
        approver = db.get(User, brief.plan_approved_by_id)
        approved_email = approver.email if approver else None

    return EventBriefResponse(
        id=brief.id,
        event_type=brief.event_type,
        program=brief.program,
        title=brief.title,
        event_date=brief.event_date,
        event_time=brief.event_time,
        target_audience=brief.target_audience,
        registration_goal=brief.registration_goal,
        paid_budget=brief.paid_budget,
        plan_status=brief.plan_status.value,
        plan_approved_by_id=brief.plan_approved_by_id,
        plan_approved_by_email=approved_email,
        plan_approved_at=brief.plan_approved_at,
        created_by_id=brief.created_by_id,
        created_at=brief.created_at,
        updated_at=brief.updated_at,
        campaign_count=len(brief.campaigns),
        selected_campaign_count=len(selected),
        selected_budget=round(sum(c.budget for c in selected if c.is_paid), 2),
        estimated_registrations=round(sum(c.estimated_registrations for c in selected), 1),
    )


def _get_brief_or_404(db: Session, brief_id: int) -> EventBrief:
    stmt = (
        select(EventBrief)
        .options(selectinload(EventBrief.campaigns))
        .where(EventBrief.id == brief_id)
    )
    brief = db.execute(stmt).scalar_one_or_none()
    if brief is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event brief not found.")
    return brief


@router.get("", response_model=list[EventBriefResponse])
def list_briefs(
    _current_user: User = Depends(require_marketing_user),
    db: Session = Depends(get_db),
) -> list[EventBriefResponse]:
    """List all event briefs ordered by most recently updated."""
    stmt = (
        select(EventBrief)
        .options(selectinload(EventBrief.campaigns))
        .order_by(EventBrief.updated_at.desc(), EventBrief.id.desc())
    )
    briefs = list(db.execute(stmt).scalars().all())
    return [_serialize_brief(db, b) for b in briefs]


@router.post("", response_model=EventBriefResponse, status_code=status.HTTP_201_CREATED)
def create_brief(
    payload: EventBriefCreate,
    current_user: User = Depends(require_marketing_user_with_csrf),
    db: Session = Depends(get_db),
) -> EventBriefResponse:
    """Create a new Event Brief and record an audit entry atomically."""
    try:
        brief = EventBrief(
            event_type=payload.event_type,
            program=payload.program,
            title=payload.title,
            event_date=payload.event_date,
            event_time=payload.event_time,
            target_audience=payload.target_audience,
            registration_goal=payload.registration_goal,
            paid_budget=payload.paid_budget,
            plan_status=PlanStatus.DRAFT,
            created_by_id=current_user.id,
        )
        db.add(brief)
        db.flush()

        record_audit_log(
            db,
            user=current_user,
            action="CREATE_BRIEF",
            entity_type="event_brief",
            entity_id=brief.id,
            event_brief_id=brief.id,
            summary=f"Created event brief '{brief.title}' for {brief.program}.",
            details={
                "event_type": brief.event_type,
                "program": brief.program,
                "registration_goal": brief.registration_goal,
                "paid_budget": brief.paid_budget,
            },
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return _serialize_brief(db, _get_brief_or_404(db, brief.id))


@router.get("/{brief_id}", response_model=EventBriefResponse)
def get_brief(
    brief_id: int,
    _current_user: User = Depends(require_marketing_user),
    db: Session = Depends(get_db),
) -> EventBriefResponse:
    """Retrieve a single Event Brief by ID."""
    return _serialize_brief(db, _get_brief_or_404(db, brief_id))


@router.put("/{brief_id}", response_model=EventBriefResponse)
def update_brief(
    brief_id: int,
    payload: EventBriefUpdate,
    current_user: User = Depends(require_marketing_user_with_csrf),
    db: Session = Depends(get_db),
) -> EventBriefResponse:
    """Update an Event Brief; resets plan approval if it was previously approved."""
    brief = _get_brief_or_404(db, brief_id)

    try:
        approval_reset = reset_approval_if_needed(brief)
    except CampaignRuleError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    changes: dict[str, dict[str, object]] = {}
    for field_name in (
        "event_type",
        "program",
        "title",
        "event_date",
        "event_time",
        "target_audience",
        "registration_goal",
        "paid_budget",
    ):
        old_val = getattr(brief, field_name)
        new_val = getattr(payload, field_name)
        if old_val != new_val:
            changes[field_name] = {"old": old_val, "new": new_val}
            setattr(brief, field_name, new_val)

    try:
        record_audit_log(
            db,
            user=current_user,
            action="EDIT_BRIEF",
            entity_type="event_brief",
            entity_id=brief.id,
            event_brief_id=brief.id,
            summary=f"Edited event brief '{brief.title}' ({len(changes)} fields changed).",
            details={"changes": changes, "approval_reset": approval_reset},
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return _serialize_brief(db, _get_brief_or_404(db, brief.id))
