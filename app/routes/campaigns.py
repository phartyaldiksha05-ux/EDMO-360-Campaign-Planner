"""Module 2 API routes: campaign recommendations, budget edits, and plan approval."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth.dependencies import require_marketing_user, require_marketing_user_with_csrf
from app.database import get_db
from app.models.campaign import CampaignRecommendation
from app.models.event_brief import EventBrief
from app.models.user import User
from app.schemas.campaign import (
    CampaignBulkUpdate,
    CampaignPlanResponse,
    CampaignResponse,
    CampaignSummary,
    CampaignUpdate,
)
from app.services.recommendation_service import (
    CampaignRuleError,
    approve_campaign_plan,
    bulk_update_campaigns,
    compute_campaign_summary,
    generate_recommendations,
    list_campaigns_for_brief,
    update_single_campaign,
)

router = APIRouter(prefix="/api/briefs/{brief_id}/campaigns", tags=["campaigns"])


def _get_brief_or_404(db: Session, brief_id: int) -> EventBrief:
    brief = db.get(EventBrief, brief_id)
    if brief is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event brief not found.")
    return brief


def _build_plan_response(
    db: Session,
    brief: EventBrief,
    campaigns: list[CampaignRecommendation],
    *,
    approval_reset: bool = False,
    message: str | None = None,
) -> CampaignPlanResponse:
    summary_dict = compute_campaign_summary(db, brief, campaigns)
    return CampaignPlanResponse(
        summary=CampaignSummary(**summary_dict),
        campaigns=[CampaignResponse.model_validate(c) for c in campaigns],
        approval_reset=approval_reset,
        message=message,
    )


@router.get("", response_model=CampaignPlanResponse)
def get_campaign_plan(
    brief_id: int,
    _current_user: User = Depends(require_marketing_user),
    db: Session = Depends(get_db),
) -> CampaignPlanResponse:
    """Return recommended campaigns and server-calculated budget/registration summary."""
    brief = _get_brief_or_404(db, brief_id)
    campaigns = list_campaigns_for_brief(db, brief.id)
    return _build_plan_response(db, brief, campaigns)


@router.post("/generate", response_model=CampaignPlanResponse)
def generate_campaign_plan(
    brief_id: int,
    current_user: User = Depends(require_marketing_user_with_csrf),
    db: Session = Depends(get_db),
) -> CampaignPlanResponse:
    """Generate 4-6 tailored campaign recommendations for an Event Brief."""
    brief = _get_brief_or_404(db, brief_id)
    try:
        campaigns, approval_reset = generate_recommendations(db, brief, current_user)
    except CampaignRuleError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    msg = f"Generated {len(campaigns)} campaign recommendations."
    if approval_reset:
        msg += " Previous plan approval was reset to draft."
    return _build_plan_response(db, brief, campaigns, approval_reset=approval_reset, message=msg)


@router.patch("/{campaign_id}", response_model=CampaignPlanResponse)
def patch_campaign(
    brief_id: int,
    campaign_id: int,
    payload: CampaignUpdate,
    current_user: User = Depends(require_marketing_user_with_csrf),
    db: Session = Depends(get_db),
) -> CampaignPlanResponse:
    """Select/deselect or edit the budget of a single campaign recommendation."""
    brief = _get_brief_or_404(db, brief_id)
    campaign = db.get(CampaignRecommendation, campaign_id)
    if campaign is None or campaign.event_brief_id != brief.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign recommendation not found.")

    try:
        campaigns, approval_reset = update_single_campaign(
            db,
            brief=brief,
            campaign=campaign,
            is_selected=payload.is_selected,
            budget=payload.budget,
            current_user=current_user,
        )
    except CampaignRuleError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    msg = "Campaign updated."
    if approval_reset:
        msg += " Plan approval was reset to draft because an approved campaign was modified."
    return _build_plan_response(db, brief, campaigns, approval_reset=approval_reset, message=msg)


@router.put("", response_model=CampaignPlanResponse)
def save_campaign_plan(
    brief_id: int,
    payload: CampaignBulkUpdate,
    current_user: User = Depends(require_marketing_user_with_csrf),
    db: Session = Depends(get_db),
) -> CampaignPlanResponse:
    """Atomically save campaign selections and editable budgets."""
    brief = _get_brief_or_404(db, brief_id)
    updates = [(item.id, item.is_selected, item.budget) for item in payload.campaigns]
    try:
        campaigns, approval_reset = bulk_update_campaigns(
            db,
            brief=brief,
            updates=updates,
            current_user=current_user,
        )
    except CampaignRuleError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    msg = "Campaign plan saved successfully."
    if approval_reset:
        msg += " Plan approval was reset to draft because the plan was edited."
    return _build_plan_response(db, brief, campaigns, approval_reset=approval_reset, message=msg)


@router.post("/approve", response_model=CampaignPlanResponse)
def approve_plan(
    brief_id: int,
    current_user: User = Depends(require_marketing_user_with_csrf),
    db: Session = Depends(get_db),
) -> CampaignPlanResponse:
    """Validate and approve the campaign plan using the authenticated session user."""
    brief = _get_brief_or_404(db, brief_id)
    try:
        campaigns = approve_campaign_plan(db, brief=brief, current_user=current_user)
    except CampaignRuleError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    return _build_plan_response(
        db,
        brief,
        campaigns,
        message="Campaign plan approved and logged in the audit trail.",
    )
