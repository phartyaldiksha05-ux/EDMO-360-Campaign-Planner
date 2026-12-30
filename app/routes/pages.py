"""Jinja2 HTML page routes for EDMO 360 - Campaign Planner."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.auth.dependencies import get_optional_session
from app.config import get_settings
from app.database import get_db
from app.models.access_request import AccessRequest, AccessRequestStatus
from app.models.asset import AssetStatus
from app.models.audit_log import AuditLog
from app.models.event_brief import EventBrief, PlanStatus
from app.models.user import User, UserRole, UserSession
from app.schemas.event_brief import ALLOWED_EVENT_TYPES
from app.services.access_request_service import list_access_requests
from app.services.content_service import compute_asset_summary, list_assets_for_brief
from app.services.launch_service import get_launch_readiness, list_all_launches
from app.services.recommendation_service import compute_campaign_summary, list_campaigns_for_brief

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

router = APIRouter(include_in_schema=False)


def _base_context(request: Request, session_record: UserSession | None = None) -> dict:
    settings = get_settings()
    return {
        "request": request,
        "app_name": settings.app_name,
        "institution_name": settings.institution_name,
        "current_user": session_record.user if session_record else None,
        "csrf_token": session_record.csrf_token if session_record else "",
    }


def _guard_marketing_page(
    request: Request,
    session_record: UserSession | None,
) -> HTMLResponse | RedirectResponse | None:
    if session_record is None:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    if session_record.user.role != UserRole.MARKETING_USER:
        return templates.TemplateResponse(
            request,
            "forbidden.html",
            _base_context(request, session_record),
            status_code=status.HTTP_403_FORBIDDEN,
        )
    return None


@router.get("/")
def root(session_record: UserSession | None = Depends(get_optional_session)) -> RedirectResponse:
    """Redirect visitors based on authentication state and role."""
    if session_record is None:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    if session_record.user.role == UserRole.MARKETING_USER:
        return RedirectResponse(url="/dashboard", status_code=status.HTTP_302_FOUND)
    return RedirectResponse(url="/forbidden", status_code=status.HTTP_302_FOUND)


@router.get("/login", response_class=HTMLResponse, response_model=None)
def login_page(
    request: Request,
    session_record: UserSession | None = Depends(get_optional_session),
) -> HTMLResponse | RedirectResponse:
    """Render the login page, or redirect authenticated users to their home screen."""
    if session_record is not None:
        target = "/dashboard" if session_record.user.role == UserRole.MARKETING_USER else "/forbidden"
        return RedirectResponse(url=target, status_code=status.HTTP_302_FOUND)
    return templates.TemplateResponse(request, "login.html", _base_context(request))


@router.get("/request-access", response_class=HTMLResponse, response_model=None)
def request_access_page(
    request: Request,
    session_record: UserSession | None = Depends(get_optional_session),
) -> HTMLResponse | RedirectResponse:
    """Render the public Request Access form for prospective university users."""
    if session_record is not None:
        target = "/dashboard" if session_record.user.role == UserRole.MARKETING_USER else "/forbidden"
        return RedirectResponse(url=target, status_code=status.HTTP_302_FOUND)
    return templates.TemplateResponse(request, "request_access.html", _base_context(request))


@router.get("/access-requests", response_class=HTMLResponse, response_model=None)
def access_requests_page(
    request: Request,
    session_record: UserSession | None = Depends(get_optional_session),
    db: Session = Depends(get_db),
) -> HTMLResponse | RedirectResponse:
    """Render the Marketing User Access Requests review queue; 403 for Admissions Advisors."""
    denied = _guard_marketing_page(request, session_record)
    if denied is not None:
        return denied

    rows = list_access_requests(db)
    serialized = []
    counts = {"total": len(rows), "pending": 0, "approved": 0, "rejected": 0}
    for row in rows:
        counts[row.status.value] = counts.get(row.status.value, 0) + 1
        reviewer_email = None
        if row.reviewed_by_id is not None:
            reviewer = db.get(User, row.reviewed_by_id)
            reviewer_email = reviewer.email if reviewer else None
        serialized.append(
            {
                "id": row.id,
                "full_name": row.full_name,
                "email": row.email,
                "reason": row.reason,
                "status": row.status.value,
                "assigned_role": row.assigned_role.value if row.assigned_role else None,
                "review_note": row.review_note,
                "reviewed_by_email": reviewer_email,
                "reviewed_at": row.reviewed_at.isoformat() if row.reviewed_at else None,
                "created_user_id": row.created_user_id,
                "created_at": row.created_at.isoformat(),
            }
        )

    context = _base_context(request, session_record)
    context.update(
        {
            "active_nav": "access_requests",
            "requests": serialized,
            "counts": counts,
        }
    )
    return templates.TemplateResponse(request, "access_requests.html", context)


@router.get("/forbidden", response_class=HTMLResponse, response_model=None)
def forbidden_page(
    request: Request,
    session_record: UserSession | None = Depends(get_optional_session),
) -> HTMLResponse | RedirectResponse:
    """Render a clear HTTP 403 Access Restricted page for unauthorized roles."""
    if session_record is None:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    return templates.TemplateResponse(
        request,
        "forbidden.html",
        _base_context(request, session_record),
        status_code=status.HTTP_403_FORBIDDEN,
    )


@router.get("/dashboard", response_class=HTMLResponse, response_model=None)
def dashboard_page(
    request: Request,
    session_record: UserSession | None = Depends(get_optional_session),
    db: Session = Depends(get_db),
) -> HTMLResponse | RedirectResponse:
    """Render the Marketing User dashboard with KPI summary and event briefs table."""
    denied = _guard_marketing_page(request, session_record)
    if denied is not None:
        return denied

    total_briefs = db.scalar(select(func.count(EventBrief.id))) or 0
    approved_plans = (
        db.scalar(select(func.count(EventBrief.id)).where(EventBrief.plan_status == PlanStatus.APPROVED)) or 0
    )
    launched_campaigns = (
        db.scalar(select(func.count(EventBrief.id)).where(EventBrief.plan_status == PlanStatus.LAUNCHED)) or 0
    )
    audit_events = db.scalar(select(func.count(AuditLog.id))) or 0

    briefs = list(
        db.execute(
            select(EventBrief)
            .options(selectinload(EventBrief.campaigns))
            .order_by(EventBrief.updated_at.desc(), EventBrief.id.desc())
        )
        .scalars()
        .all()
    )

    brief_rows = []
    for b in briefs:
        selected = [c for c in b.campaigns if c.is_selected]
        brief_rows.append(
            {
                "id": b.id,
                "title": b.title,
                "event_type": b.event_type,
                "program": b.program,
                "event_date": b.event_date,
                "event_time": b.event_time,
                "registration_goal": b.registration_goal,
                "paid_budget": b.paid_budget,
                "plan_status": b.plan_status.value,
                "campaign_count": len(b.campaigns),
                "selected_count": len(selected),
                "selected_budget": round(sum(c.budget for c in selected if c.is_paid), 2),
                "estimated_registrations": round(sum(c.estimated_registrations for c in selected), 1),
            }
        )

    context = _base_context(request, session_record)
    context.update(
        {
            "active_nav": "dashboard",
            "metrics": {
                "total_briefs": total_briefs,
                "approved_plans": approved_plans,
                "launched_campaigns": launched_campaigns,
                "audit_events": audit_events,
            },
            "briefs": brief_rows,
        }
    )
    return templates.TemplateResponse(request, "dashboard.html", context)


def _brief_benchmarks() -> dict:
    settings = get_settings()
    return {
        "cpr_map": settings.channel_cpr_map,
        "organic_baseline": settings.organic_social_baseline_regs,
        "email_baseline": settings.email_marketing_baseline_regs,
    }


@router.get("/briefs/new", response_class=HTMLResponse, response_model=None)
def new_brief_page(
    request: Request,
    session_record: UserSession | None = Depends(get_optional_session),
) -> HTMLResponse | RedirectResponse:
    """Render Module 1: Create new Event Brief form."""
    denied = _guard_marketing_page(request, session_record)
    if denied is not None:
        return denied

    context = _base_context(request, session_record)
    context.update(
        {
            "active_nav": "new_brief",
            "brief": None,
            "event_types": ALLOWED_EVENT_TYPES,
            "is_edit": False,
            "benchmarks": _brief_benchmarks(),
        }
    )
    return templates.TemplateResponse(request, "brief_form.html", context)


@router.get("/briefs/{brief_id}", response_class=HTMLResponse, response_model=None)
def edit_brief_page(
    brief_id: int,
    request: Request,
    session_record: UserSession | None = Depends(get_optional_session),
    db: Session = Depends(get_db),
) -> HTMLResponse | RedirectResponse:
    """Render Module 1: View / Edit existing Event Brief form."""
    denied = _guard_marketing_page(request, session_record)
    if denied is not None:
        return denied

    brief = db.get(EventBrief, brief_id)
    if brief is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event brief not found.")

    context = _base_context(request, session_record)
    context.update(
        {
            "active_nav": "new_brief",
            "brief": brief,
            "event_types": ALLOWED_EVENT_TYPES,
            "is_edit": True,
            "benchmarks": _brief_benchmarks(),
        }
    )
    return templates.TemplateResponse(request, "brief_form.html", context)


@router.get("/briefs/{brief_id}/campaigns", response_class=HTMLResponse, response_model=None)
def campaigns_page(
    brief_id: int,
    request: Request,
    session_record: UserSession | None = Depends(get_optional_session),
    db: Session = Depends(get_db),
) -> HTMLResponse | RedirectResponse:
    """Render Module 2: Campaign recommendations, budget controls, and plan approval."""
    denied = _guard_marketing_page(request, session_record)
    if denied is not None:
        return denied

    brief = db.get(EventBrief, brief_id)
    if brief is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event brief not found.")

    campaigns = list_campaigns_for_brief(db, brief.id)
    summary = compute_campaign_summary(db, brief, campaigns)

    context = _base_context(request, session_record)
    context.update(
        {
            "active_nav": "campaigns",
            "brief": brief,
            "campaigns": campaigns,
            "summary": summary,
        }
    )
    return templates.TemplateResponse(request, "campaigns.html", context)


@router.get("/content-studio", response_class=HTMLResponse, response_model=None)
def content_studio_index_page(
    request: Request,
    session_record: UserSession | None = Depends(get_optional_session),
    db: Session = Depends(get_db),
) -> HTMLResponse | RedirectResponse:
    """List event briefs and their Content Studio asset status."""
    denied = _guard_marketing_page(request, session_record)
    if denied is not None:
        return denied

    briefs = list(
        db.execute(
            select(EventBrief).order_by(EventBrief.updated_at.desc(), EventBrief.id.desc())
        )
        .scalars()
        .all()
    )
    rows = []
    for b in briefs:
        b_assets = list_assets_for_brief(db, b.id)
        rows.append(
            {
                "brief": b,
                "asset_summary": compute_asset_summary(b, b_assets),
            }
        )
    context = _base_context(request, session_record)
    context.update({"active_nav": "content", "rows": rows})
    return templates.TemplateResponse(request, "content_index.html", context)


@router.get("/briefs/{brief_id}/assets", response_class=HTMLResponse, response_model=None)
def assets_page(
    brief_id: int,
    request: Request,
    session_record: UserSession | None = Depends(get_optional_session),
    db: Session = Depends(get_db),
) -> HTMLResponse | RedirectResponse:
    """Render Module 3 & 4 Content Studio for an Event Brief."""
    denied = _guard_marketing_page(request, session_record)
    if denied is not None:
        return denied

    brief = db.get(EventBrief, brief_id)
    if brief is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event brief not found.")

    rows = list_assets_for_brief(db, brief.id)
    serialized = []
    for a in rows:
        approver_email = None
        if a.approved_by_id is not None:
            approver = db.get(User, a.approved_by_id)
            approver_email = approver.email if approver else None
        serialized.append(
            {
                "id": a.id,
                "event_brief_id": a.event_brief_id,
                "campaign_id": a.campaign_id,
                "asset_type": a.asset_type.value,
                "channel": a.channel,
                "title": a.title,
                "content_json": a.content_json,
                "status": a.status.value,
                "variant_index": a.variant_index,
                "generator_used": a.generator_used,
                "validation_passed": a.validation_passed,
                "validation_errors": a.validation_errors_json or [],
                "approved_by_email": approver_email,
                "approved_at": a.approved_at.isoformat() if a.approved_at else None,
            }
        )

    context = _base_context(request, session_record)
    context.update(
        {
            "active_nav": "content",
            "brief": brief,
            "summary": compute_asset_summary(brief, rows),
            "assets": serialized,
        }
    )
    return templates.TemplateResponse(request, "assets.html", context)


@router.get("/launch-center", response_class=HTMLResponse, response_model=None)
def launch_center_page(
    request: Request,
    session_record: UserSession | None = Depends(get_optional_session),
    db: Session = Depends(get_db),
) -> HTMLResponse | RedirectResponse:
    """Overview of launch readiness and completed simulated launches."""
    denied = _guard_marketing_page(request, session_record)
    if denied is not None:
        return denied

    briefs = list(
        db.execute(select(EventBrief).order_by(EventBrief.updated_at.desc(), EventBrief.id.desc()))
        .scalars()
        .all()
    )
    readiness_rows = []
    for b in briefs:
        readiness = get_launch_readiness(db, b)
        readiness_rows.append({"brief": b, "readiness": readiness})

    launched = list_all_launches(db)
    context = _base_context(request, session_record)
    context.update(
        {
            "active_nav": "launch",
            "readiness_rows": readiness_rows,
            "launched_records": launched,
        }
    )
    return templates.TemplateResponse(request, "launch_center.html", context)


@router.get("/briefs/{brief_id}/launch", response_class=HTMLResponse, response_model=None)
def brief_launch_page(
    brief_id: int,
    request: Request,
    session_record: UserSession | None = Depends(get_optional_session),
    db: Session = Depends(get_db),
) -> HTMLResponse | RedirectResponse:
    """Render Module 5 launch checklist, confirmation modal, and simulated receipt."""
    denied = _guard_marketing_page(request, session_record)
    if denied is not None:
        return denied

    brief = db.get(EventBrief, brief_id)
    if brief is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event brief not found.")

    readiness = get_launch_readiness(db, brief)
    if readiness["launch_record"]:
        readiness["launch_record"]["launched_at"] = readiness["launch_record"]["launched_at"].isoformat()

    context = _base_context(request, session_record)
    context.update(
        {
            "active_nav": "launch",
            "brief": brief,
            "readiness": readiness,
        }
    )
    return templates.TemplateResponse(request, "launch.html", context)


@router.get("/audit-logs", response_class=HTMLResponse, response_model=None)
def audit_logs_page(
    request: Request,
    session_record: UserSession | None = Depends(get_optional_session),
    db: Session = Depends(get_db),
) -> HTMLResponse | RedirectResponse:
    """Render Module 6 filterable Audit Log viewer."""
    denied = _guard_marketing_page(request, session_record)
    if denied is not None:
        return denied

    logs = list(
        db.execute(select(AuditLog).order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(150))
        .scalars()
        .all()
    )
    briefs = list(
        db.execute(select(EventBrief).order_by(EventBrief.title.asc())).scalars().all()
    )
    actions = sorted({row.action for row in logs})

    serialized = [
        {
            "id": row.id,
            "user_id": row.user_id,
            "user_email": row.user_email,
            "action": row.action,
            "entity_type": row.entity_type,
            "entity_id": row.entity_id,
            "event_brief_id": row.event_brief_id,
            "summary": row.summary,
            "details_json": row.details_json or {},
            "created_at": row.created_at.isoformat(),
        }
        for row in logs
    ]

    context = _base_context(request, session_record)
    context.update(
        {
            "active_nav": "audit",
            "logs": serialized,
            "briefs": briefs,
            "actions": actions,
        }
    )
    return templates.TemplateResponse(request, "audit_logs.html", context)
