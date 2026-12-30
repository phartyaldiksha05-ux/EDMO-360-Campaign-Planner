"""Module 2 service: recommendation generation, CPR math, budget validation, and plan approval."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.campaign import CampaignRecommendation
from app.models.common import utc_now
from app.models.event_brief import EventBrief, PlanStatus
from app.models.user import User
from app.services.audit_service import record_audit_log


class CampaignRuleError(Exception):
    """Raised when a campaign business rule is violated (mapped to HTTP 400/409/422)."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True)
class ChannelBlueprint:
    """Template metadata for a recommended marketing channel."""

    channel: str
    is_paid: bool
    name_suffix: str
    default_share: float
    rationale_template: str


def _is_graduate_or_professional(brief: EventBrief) -> bool:
    text = f"{brief.program} {brief.target_audience}".lower()
    keywords = ("m.s.", "ms ", "mba", "master", "graduate", "executive", "certificate", "working", "career", "mid-career")
    return any(kw in text for kw in keywords)


def _build_channel_blueprints(brief: EventBrief) -> list[ChannelBlueprint]:
    """Return 4-6 tailored campaign channel blueprints based on event brief attributes."""
    is_grad = _is_graduate_or_professional(brief)
    is_high_touch = brief.event_type.lower() in {"info session", "campus visit", "faculty panel", "application workshop"}

    if brief.paid_budget <= 0:
        # Zero-paid-budget brief: prioritize Organic + Email plus two optional paid placeholders ($0)
        return [
            ChannelBlueprint(
                channel="Organic Social Media",
                is_paid=False,
                name_suffix="Organic Social Spotlight",
                default_share=0.0,
                rationale_template="Drives zero-cost awareness among {audience} using faculty clips and student ambassador posts.",
            ),
            ChannelBlueprint(
                channel="Email Marketing",
                is_paid=False,
                name_suffix="CRM Email Nurture Sequence",
                default_share=0.0,
                rationale_template="Reaches opted-in prospective {program} inquiries directly with high registration intent at $0 paid spend.",
            ),
            ChannelBlueprint(
                channel="Meta Ads",
                is_paid=True,
                name_suffix="Meta Event Awareness",
                default_share=0.0,
                rationale_template="Optional paid boost to broaden reach for {event_type} once paid budget is allocated.",
            ),
            ChannelBlueprint(
                channel="Google Search",
                is_paid=True,
                name_suffix="High-Intent Search Capture",
                default_share=0.0,
                rationale_template="Optional paid search layer capturing prospective students actively searching for {program}.",
            ),
        ]

    # Paid-budget briefs receive 5-6 tailored recommendations summing to <= 100% of paid budget
    if is_grad:
        return [
            ChannelBlueprint(
                channel="LinkedIn Ads",
                is_paid=True,
                name_suffix="LinkedIn Career Decision-Makers",
                default_share=0.30,
                rationale_template="Targets professionals matching {audience} by job title, degree, and industry for {program}.",
            ),
            ChannelBlueprint(
                channel="Google Search",
                is_paid=True,
                name_suffix="High-Intent Search Capture",
                default_share=0.28,
                rationale_template="Captures prospective students actively comparing {program} options and upcoming {event_type} dates.",
            ),
            ChannelBlueprint(
                channel="Meta Ads",
                is_paid=True,
                name_suffix="Meta Lead-Gen Carousel",
                default_share=0.22,
                rationale_template="Scales visual storytelling for {program} outcomes and campus life across Facebook and Instagram.",
            ),
            ChannelBlueprint(
                channel="Retargeting",
                is_paid=True,
                name_suffix="Website Visitor Retargeting",
                default_share=0.20,
                rationale_template="Re-engages program page visitors who have not yet registered for the {event_type}.",
            ),
            ChannelBlueprint(
                channel="Email Marketing",
                is_paid=False,
                name_suffix="CRM Email Nurture Sequence",
                default_share=0.0,
                rationale_template="Converts warm inquiries from Connected University's inquiry list with zero paid media spend.",
            ),
            ChannelBlueprint(
                channel="Organic Social Media",
                is_paid=False,
                name_suffix="Organic Social Spotlight",
                default_share=0.0,
                rationale_template="Builds social proof via faculty Q&A snippets and alumni event reminders at $0 paid budget.",
            ),
        ]

    blueprints = [
        ChannelBlueprint(
            channel="Meta Ads",
            is_paid=True,
            name_suffix="Meta Discovery & Event Feed",
            default_share=0.35,
            rationale_template="Reaches prospective {audience} efficiently with engaging video and event reminder creatives.",
        ),
        ChannelBlueprint(
            channel="Google Search",
            is_paid=True,
            name_suffix="High-Intent Search Capture",
            default_share=0.30,
            rationale_template="Captures active searchers exploring {program} degrees and Connected University events.",
        ),
        ChannelBlueprint(
            channel="Retargeting",
            is_paid=True,
            name_suffix="Abandoned Inquiry Retargeting",
            default_share=0.20,
            rationale_template="Brings back recent site visitors to complete registration before the {event_type} date.",
        ),
        ChannelBlueprint(
            channel="Email Marketing",
            is_paid=False,
            name_suffix="CRM Email Nurture Sequence",
            default_share=0.0,
            rationale_template="Engages opted-in leads already interested in {program} at $0 paid cost.",
        ),
        ChannelBlueprint(
            channel="Organic Social Media",
            is_paid=False,
            name_suffix="Organic Social Spotlight",
            default_share=0.0,
            rationale_template="Extends event visibility through campus channels and student ambassadors at $0 paid cost.",
        ),
    ]
    if is_high_touch:
        blueprints.insert(
            2,
            ChannelBlueprint(
                channel="LinkedIn Ads",
                is_paid=True,
                name_suffix="LinkedIn Professional Outreach",
                default_share=0.15,
                rationale_template="Strengthens credibility for high-touch {event_type} events with targeted education and career segments.",
            ),
        )
    return blueprints


def get_organic_baseline(channel: str) -> tuple[int, str]:
    """Return documented zero-paid-budget baseline registrations and note."""
    settings = get_settings()
    if channel == "Email Marketing":
        baseline = settings.email_marketing_baseline_regs
        return (
            baseline,
            f"Zero paid budget; baseline estimate ({baseline} regs) from historical Connected University email nurture conversion.",
        )
    baseline = settings.organic_social_baseline_regs
    return (
        baseline,
        f"Zero paid budget; baseline estimate ({baseline} regs) from historical Connected University organic social engagement.",
    )


def calculate_estimated_registrations(
    *,
    is_paid: bool,
    channel: str,
    budget: float,
    cost_per_registration: float,
) -> tuple[float, str]:
    """Compute estimated registrations cleanly without ever dividing by zero."""
    if not is_paid:
        baseline, note = get_organic_baseline(channel)
        return float(baseline), note

    if cost_per_registration <= 0:
        raise CampaignRuleError(f"Configured cost per registration for {channel} must be greater than $0.", 500)

    est = round(float(budget) / float(cost_per_registration), 1)
    note = f"Calculated as ${budget:,.2f} / ${cost_per_registration:,.2f} CPR."
    return est, note


def reset_approval_if_needed(brief: EventBrief) -> bool:
    """Reset an approved plan back to draft when its brief or campaigns change."""
    if brief.plan_status == PlanStatus.LAUNCHED:
        raise CampaignRuleError(
            "This campaign plan has already been launched and cannot be modified.",
            status_code=409,
        )
    if brief.plan_status == PlanStatus.APPROVED:
        brief.plan_status = PlanStatus.DRAFT
        brief.plan_approved_by_id = None
        brief.plan_approved_at = None
        return True
    return False


def generate_recommendations(
    db: Session,
    brief: EventBrief,
    current_user: User,
) -> tuple[list[CampaignRecommendation], bool]:
    """Generate 4-6 tailored campaign recommendations for an event brief."""
    approval_reset = reset_approval_if_needed(brief)
    settings = get_settings()
    cpr_map = settings.channel_cpr_map
    blueprints = _build_channel_blueprints(brief)

    try:
        # Remove previous recommendations cleanly before regenerating
        db.execute(delete(CampaignRecommendation).where(CampaignRecommendation.event_brief_id == brief.id))

        created: list[CampaignRecommendation] = []
        allocated_paid = 0.0
        paid_blueprints = [bp for bp in blueprints if bp.is_paid]

        for bp in blueprints:
            cpr = float(cpr_map.get(bp.channel, 0.0)) if bp.is_paid else 0.0
            if bp.is_paid and brief.paid_budget > 0:
                if bp is paid_blueprints[-1]:
                    # Keep rounding exact so total never exceeds brief.paid_budget
                    budget = round(max(0.0, brief.paid_budget - allocated_paid), 2)
                else:
                    budget = round(brief.paid_budget * bp.default_share, 2)
                    allocated_paid = round(allocated_paid + budget, 2)
                is_selected = True
            elif not bp.is_paid:
                budget = 0.0
                is_selected = True
            else:
                budget = 0.0
                is_selected = False

            est_regs, est_note = calculate_estimated_registrations(
                is_paid=bp.is_paid,
                channel=bp.channel,
                budget=budget,
                cost_per_registration=cpr,
            )

            rationale = bp.rationale_template.format(
                audience=brief.target_audience,
                program=brief.program,
                event_type=brief.event_type,
            )
            campaign = CampaignRecommendation(
                event_brief_id=brief.id,
                campaign_name=f"{brief.program} - {bp.name_suffix}",
                channel=bp.channel,
                target_audience=brief.target_audience,
                rationale=rationale,
                is_paid=bp.is_paid,
                is_selected=is_selected,
                cost_per_registration=cpr,
                budget=budget,
                estimated_registrations=est_regs,
                estimate_note=est_note,
            )
            db.add(campaign)
            created.append(campaign)

        db.flush()
        record_audit_log(
            db,
            user=current_user,
            action="GENERATE_CAMPAIGNS",
            entity_type="event_brief",
            entity_id=brief.id,
            event_brief_id=brief.id,
            summary=f"Generated {len(created)} campaign recommendations for '{brief.title}'.",
            details={
                "count": len(created),
                "channels": [c.channel for c in created],
                "paid_budget_limit": brief.paid_budget,
                "approval_reset": approval_reset,
            },
        )
        db.commit()
    except CampaignRuleError:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise

    return list_campaigns_for_brief(db, brief.id), approval_reset


def list_campaigns_for_brief(db: Session, brief_id: int) -> list[CampaignRecommendation]:
    """Fetch campaigns in a deterministic order."""
    stmt = (
        select(CampaignRecommendation)
        .where(CampaignRecommendation.event_brief_id == brief_id)
        .order_by(CampaignRecommendation.id.asc())
    )
    return list(db.execute(stmt).scalars().all())


def compute_campaign_summary(
    db: Session,
    brief: EventBrief,
    campaigns: list[CampaignRecommendation],
) -> dict[str, Any]:
    """Calculate authoritative budget & registration summary metrics on the backend."""
    selected = [c for c in campaigns if c.is_selected]
    total_selected_budget = round(sum(c.budget for c in selected if c.is_paid), 2)
    total_est_regs = round(sum(c.estimated_registrations for c in selected), 1)
    remaining_paid_budget = round(brief.paid_budget - total_selected_budget, 2)
    budget_exceeded = total_selected_budget > brief.paid_budget + 1e-6
    remaining_regs = round(max(0.0, float(brief.registration_goal) - total_est_regs), 1)
    coverage = round(min(100.0, (total_est_regs / brief.registration_goal) * 100.0), 1) if brief.registration_goal > 0 else 0.0

    approved_email: str | None = None
    if brief.plan_approved_by_id is not None:
        approver = db.get(User, brief.plan_approved_by_id)
        approved_email = approver.email if approver else None

    return {
        "event_brief_id": brief.id,
        "paid_budget_limit": round(brief.paid_budget, 2),
        "total_selected_budget": total_selected_budget,
        "remaining_paid_budget": remaining_paid_budget,
        "budget_exceeded": budget_exceeded,
        "selected_count": len(selected),
        "total_count": len(campaigns),
        "total_estimated_registrations": total_est_regs,
        "registration_goal": brief.registration_goal,
        "remaining_registrations_needed": remaining_regs,
        "goal_coverage_percent": coverage,
        "plan_status": brief.plan_status.value,
        "plan_approved_by_email": approved_email,
        "plan_approved_at": brief.plan_approved_at,
    }


def _validate_campaign_budget_value(campaign: CampaignRecommendation, new_budget: float) -> float:
    if new_budget < 0:
        raise CampaignRuleError("Campaign budget cannot be negative.", status_code=422)
    if not campaign.is_paid and new_budget > 0:
        raise CampaignRuleError(
            f"{campaign.channel} campaigns cannot receive paid budgets ($0.00 required).",
            status_code=422,
        )
    return round(float(new_budget), 2)


def update_single_campaign(
    db: Session,
    *,
    brief: EventBrief,
    campaign: CampaignRecommendation,
    is_selected: bool | None,
    budget: float | None,
    current_user: User,
) -> tuple[list[CampaignRecommendation], bool]:
    """Update one campaign's selection and/or budget with strict cap & audit checks."""
    if brief.plan_status == PlanStatus.LAUNCHED:
        raise CampaignRuleError("Launched campaign plans are locked and cannot be edited.", status_code=409)

    old_selected = campaign.is_selected
    old_budget = campaign.budget

    new_selected = campaign.is_selected if is_selected is None else bool(is_selected)
    new_budget = campaign.budget if budget is None else _validate_campaign_budget_value(campaign, budget)

    campaigns = list_campaigns_for_brief(db, brief.id)
    projected_total = 0.0
    for item in campaigns:
        sel = new_selected if item.id == campaign.id else item.is_selected
        bud = new_budget if item.id == campaign.id else item.budget
        if sel and item.is_paid:
            projected_total += bud
    projected_total = round(projected_total, 2)

    if projected_total > brief.paid_budget + 1e-6:
        raise CampaignRuleError(
            f"Selected paid budget (${projected_total:,.2f}) exceeds the event brief paid budget (${brief.paid_budget:,.2f}).",
            status_code=400,
        )

    approval_reset = reset_approval_if_needed(brief)

    try:
        campaign.is_selected = new_selected
        campaign.budget = new_budget
        est_regs, est_note = calculate_estimated_registrations(
            is_paid=campaign.is_paid,
            channel=campaign.channel,
            budget=new_budget,
            cost_per_registration=campaign.cost_per_registration,
        )
        campaign.estimated_registrations = est_regs
        campaign.estimate_note = est_note

        record_audit_log(
            db,
            user=current_user,
            action="EDIT_CAMPAIGN",
            entity_type="campaign",
            entity_id=campaign.id,
            event_brief_id=brief.id,
            summary=f"Updated campaign '{campaign.campaign_name}' ({campaign.channel}).",
            details={
                "old_selected": old_selected,
                "new_selected": new_selected,
                "old_budget": old_budget,
                "new_budget": new_budget,
                "new_estimated_registrations": est_regs,
                "approval_reset": approval_reset,
            },
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return list_campaigns_for_brief(db, brief.id), approval_reset


def bulk_update_campaigns(
    db: Session,
    *,
    brief: EventBrief,
    updates: list[tuple[int, bool, float]],
    current_user: User,
) -> tuple[list[CampaignRecommendation], bool]:
    """Atomically save selections and budgets for multiple campaigns."""
    if brief.plan_status == PlanStatus.LAUNCHED:
        raise CampaignRuleError("Launched campaign plans are locked and cannot be edited.", status_code=409)

    campaigns = list_campaigns_for_brief(db, brief.id)
    by_id = {c.id: c for c in campaigns}
    update_map: dict[int, tuple[bool, float]] = {}

    for campaign_id, is_selected, raw_budget in updates:
        target = by_id.get(campaign_id)
        if target is None:
            raise CampaignRuleError(f"Campaign ID {campaign_id} does not belong to this event brief.", status_code=404)
        valid_budget = _validate_campaign_budget_value(target, raw_budget)
        update_map[campaign_id] = (bool(is_selected), valid_budget)

    projected_total = 0.0
    for c in campaigns:
        sel, bud = update_map.get(c.id, (c.is_selected, c.budget))
        if sel and c.is_paid:
            projected_total += bud
    projected_total = round(projected_total, 2)

    if projected_total > brief.paid_budget + 1e-6:
        raise CampaignRuleError(
            f"Selected paid budget (${projected_total:,.2f}) exceeds the event brief paid budget (${brief.paid_budget:,.2f}).",
            status_code=400,
        )

    approval_reset = reset_approval_if_needed(brief)
    changes: list[dict[str, Any]] = []

    try:
        for campaign_id, (new_sel, new_bud) in update_map.items():
            c = by_id[campaign_id]
            if c.is_selected != new_sel or abs(c.budget - new_bud) > 1e-9:
                changes.append(
                    {
                        "campaign_id": c.id,
                        "channel": c.channel,
                        "old_selected": c.is_selected,
                        "new_selected": new_sel,
                        "old_budget": c.budget,
                        "new_budget": new_bud,
                    }
                )
            c.is_selected = new_sel
            c.budget = new_bud
            est_regs, est_note = calculate_estimated_registrations(
                is_paid=c.is_paid,
                channel=c.channel,
                budget=new_bud,
                cost_per_registration=c.cost_per_registration,
            )
            c.estimated_registrations = est_regs
            c.estimate_note = est_note

        record_audit_log(
            db,
            user=current_user,
            action="EDIT_CAMPAIGN",
            entity_type="campaign_plan",
            entity_id=brief.id,
            event_brief_id=brief.id,
            summary=f"Saved campaign plan selections and budgets ({len(changes)} changed).",
            details={
                "changes": changes,
                "total_selected_budget": projected_total,
                "approval_reset": approval_reset,
            },
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return list_campaigns_for_brief(db, brief.id), approval_reset


def approve_campaign_plan(
    db: Session,
    *,
    brief: EventBrief,
    current_user: User,
) -> list[CampaignRecommendation]:
    """Transactionally validate and approve the campaign plan."""
    if brief.plan_status == PlanStatus.LAUNCHED:
        raise CampaignRuleError("This campaign plan has already been launched.", status_code=409)

    campaigns = list_campaigns_for_brief(db, brief.id)
    if not campaigns:
        raise CampaignRuleError(
            "Generate campaign recommendations before approving the plan.",
            status_code=400,
        )

    selected = [c for c in campaigns if c.is_selected]
    if not selected:
        raise CampaignRuleError(
            "Select at least one campaign before approving the campaign plan.",
            status_code=400,
        )

    for c in campaigns:
        if c.budget < 0:
            raise CampaignRuleError(f"Campaign '{c.campaign_name}' cannot have a negative budget.", status_code=422)
        if not c.is_paid and c.budget > 0:
            raise CampaignRuleError(
                f"{c.channel} campaigns cannot receive paid budgets ($0.00 required).",
                status_code=422,
            )

    total_paid = round(sum(c.budget for c in selected if c.is_paid), 2)
    if total_paid > brief.paid_budget + 1e-6:
        raise CampaignRuleError(
            f"Selected paid budget (${total_paid:,.2f}) exceeds the event brief paid budget (${brief.paid_budget:,.2f}).",
            status_code=400,
        )

    try:
        brief.plan_status = PlanStatus.APPROVED
        brief.plan_approved_by_id = current_user.id
        brief.plan_approved_at = utc_now()

        total_est = round(sum(c.estimated_registrations for c in selected), 1)
        record_audit_log(
            db,
            user=current_user,
            action="APPROVE_PLAN",
            entity_type="campaign_plan",
            entity_id=brief.id,
            event_brief_id=brief.id,
            summary=f"Approved campaign plan for '{brief.title}' with {len(selected)} selected campaigns.",
            details={
                "selected_campaign_ids": [c.id for c in selected],
                "selected_channels": [c.channel for c in selected],
                "total_selected_budget": total_paid,
                "total_estimated_registrations": total_est,
                "paid_budget_limit": brief.paid_budget,
            },
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return campaigns
