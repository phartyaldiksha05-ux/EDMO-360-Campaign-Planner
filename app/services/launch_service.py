"""Module 5 service: launch readiness verification and simulated transactional launch."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.models.asset import Asset, AssetStatus, AssetType
from app.models.campaign import CampaignRecommendation
from app.models.common import utc_now
from app.models.event_brief import EventBrief, PlanStatus
from app.models.launch import LaunchItem, LaunchRecord
from app.models.user import User
from app.services.audit_service import record_audit_log
from app.services.content_service import list_assets_for_brief
from app.services.validation_service import validate_asset_content


class LaunchRuleError(Exception):
    """Raised when a simulated campaign launch violates a precondition."""

    def __init__(self, message: str, *, status_code: int = 400, issues: list[str] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.issues = issues or []


def serialize_launch_record(db: Session, record: LaunchRecord, brief: EventBrief) -> dict[str, Any]:
    launcher = db.get(User, record.launched_by_id)
    return {
        "id": record.id,
        "event_brief_id": record.event_brief_id,
        "event_title": brief.title,
        "program": brief.program,
        "status": record.status,
        "total_budget": record.total_budget,
        "total_estimated_registrations": record.total_estimated_registrations,
        "launched_by_email": launcher.email if launcher else "unknown",
        "launched_at": record.launched_at,
        "items": [
            {
                "id": item.id,
                "campaign_id": item.campaign_id,
                "campaign_name": item.campaign_name,
                "channel": item.channel,
                "budget": item.budget,
                "estimated_registrations": item.estimated_registrations,
                "status": item.status,
            }
            for item in sorted(record.items, key=lambda x: x.id)
        ],
    }


def _get_existing_launch(db: Session, brief_id: int) -> LaunchRecord | None:
    stmt = (
        select(LaunchRecord)
        .options(selectinload(LaunchRecord.items))
        .where(LaunchRecord.event_brief_id == brief_id)
    )
    return db.execute(stmt).scalar_one_or_none()


def get_launch_readiness(db: Session, brief: EventBrief) -> dict[str, Any]:
    """Evaluate every launch precondition live from database state."""
    existing = _get_existing_launch(db, brief.id)
    already_launched = existing is not None or brief.plan_status == PlanStatus.LAUNCHED

    selected_campaigns = list(
        db.execute(
            select(CampaignRecommendation)
            .where(
                CampaignRecommendation.event_brief_id == brief.id,
                CampaignRecommendation.is_selected.is_(True),
            )
            .order_by(CampaignRecommendation.id.asc())
        )
        .scalars()
        .all()
    )
    total_budget = round(sum(c.budget for c in selected_campaigns if c.is_paid), 2)
    total_est = round(sum(c.estimated_registrations for c in selected_campaigns), 1)
    budget_ok = total_budget <= brief.paid_budget + 1e-6

    assets = list_assets_for_brief(db, brief.id)
    ad_campaign_ids = {a.campaign_id for a in assets if a.asset_type == AssetType.AD_COPY and a.campaign_id is not None}
    selected_ids = {c.id for c in selected_campaigns}
    has_lp = any(a.asset_type == AssetType.LANDING_PAGE for a in assets)
    has_form = any(a.asset_type == AssetType.REGISTRATION_FORM for a in assets)
    all_required_present = bool(selected_ids) and selected_ids.issubset(ad_campaign_ids) and has_lp and has_form

    unapproved_assets = [a for a in assets if a.status != AssetStatus.APPROVED]
    invalid_assets: list[Asset] = []
    for a in assets:
        passed, _errs = validate_asset_content(
            asset_type=a.asset_type,
            channel=a.channel,
            content=a.content_json,
        )
        if not passed:
            invalid_assets.append(a)

    checks = [
        {
            "key": "not_already_launched",
            "label": "Not Already Launched",
            "passed": not already_launched,
            "detail": (
                "Already launched (simulated)."
                if already_launched
                else "Ready for initial simulated launch."
            ),
        },
        {
            "key": "plan_approved",
            "label": "Campaign Plan Approved",
            "passed": brief.plan_status in {PlanStatus.APPROVED, PlanStatus.LAUNCHED},
            "detail": (
                "Campaign plan is approved."
                if brief.plan_status in {PlanStatus.APPROVED, PlanStatus.LAUNCHED}
                else "Approve the campaign plan in Step 2 first."
            ),
        },
        {
            "key": "selected_campaigns_within_budget",
            "label": "Selected Campaigns Within USD Budget",
            "passed": len(selected_campaigns) > 0 and budget_ok,
            "detail": (
                f"{len(selected_campaigns)} campaign(s) selected (${total_budget:,.2f} / ${brief.paid_budget:,.2f})."
                if len(selected_campaigns) > 0 and budget_ok
                else "Select at least one campaign and stay within the paid budget cap."
            ),
        },
        {
            "key": "all_required_assets_generated",
            "label": "All Required Assets Generated",
            "passed": all_required_present,
            "detail": (
                f"{len(assets)} assets present (ad copy per selected campaign, landing page, registration form)."
                if all_required_present
                else "Generate ad copy for every selected campaign, plus a landing page and registration form in Content Studio."
            ),
        },
        {
            "key": "all_assets_approved",
            "label": "Every Asset Approved",
            "passed": all_required_present and len(unapproved_assets) == 0,
            "detail": (
                "All generated assets are approved."
                if all_required_present and len(unapproved_assets) == 0
                else f"{len(unapproved_assets)} asset(s) still awaiting approval."
            ),
        },
        {
            "key": "all_validations_pass",
            "label": "All Content Validation Rules Pass",
            "passed": len(assets) > 0 and len(invalid_assets) == 0,
            "detail": (
                "Zero compliance errors detected across all assets."
                if len(assets) > 0 and len(invalid_assets) == 0
                else f"{len(invalid_assets)} asset(s) fail content validation checks."
            ),
        },
    ]

    ready_to_launch = all(item["passed"] for item in checks)
    return {
        "event_brief_id": brief.id,
        "plan_status": brief.plan_status.value,
        "already_launched": already_launched,
        "ready_to_launch": ready_to_launch,
        "checks": checks,
        "selected_campaign_count": len(selected_campaigns),
        "total_selected_budget": total_budget,
        "total_estimated_registrations": total_est,
        "launch_record": serialize_launch_record(db, existing, brief) if existing else None,
    }


def execute_simulated_launch(
    db: Session,
    brief: EventBrief,
    current_user: User,
) -> dict[str, Any]:
    """Transactionally execute a simulated launch once all gates pass."""
    readiness = get_launch_readiness(db, brief)
    if readiness["already_launched"]:
        raise LaunchRuleError(
            "This campaign plan has already been launched and cannot be launched again.",
            status_code=409,
        )

    failed_checks = [c["detail"] for c in readiness["checks"] if not c["passed"]]
    if failed_checks:
        raise LaunchRuleError(
            "Launch blocked until all readiness requirements pass.",
            status_code=400,
            issues=failed_checks,
        )

    selected_campaigns = list(
        db.execute(
            select(CampaignRecommendation)
            .where(
                CampaignRecommendation.event_brief_id == brief.id,
                CampaignRecommendation.is_selected.is_(True),
            )
            .order_by(CampaignRecommendation.id.asc())
        )
        .scalars()
        .all()
    )

    try:
        record = LaunchRecord(
            event_brief_id=brief.id,
            status="launched",
            total_budget=readiness["total_selected_budget"],
            total_estimated_registrations=readiness["total_estimated_registrations"],
            launched_by_id=current_user.id,
            launched_at=utc_now(),
        )
        db.add(record)
        db.flush()

        for camp in selected_campaigns:
            db.add(
                LaunchItem(
                    launch_id=record.id,
                    campaign_id=camp.id,
                    campaign_name=camp.campaign_name,
                    channel=camp.channel,
                    budget=camp.budget,
                    estimated_registrations=camp.estimated_registrations,
                    status="launched_simulated",
                )
            )

        brief.plan_status = PlanStatus.LAUNCHED
        record_audit_log(
            db,
            user=current_user,
            action="LAUNCH_CAMPAIGN",
            entity_type="launch",
            entity_id=record.id,
            event_brief_id=brief.id,
            summary=(
                f"Simulated launch completed for '{brief.title}' "
                f"({len(selected_campaigns)} campaigns, ${readiness['total_selected_budget']:,.2f})."
            ),
            details={
                "launch_record_id": record.id,
                "campaign_count": len(selected_campaigns),
                "channels": [c.channel for c in selected_campaigns],
                "total_budget": readiness["total_selected_budget"],
                "total_estimated_registrations": readiness["total_estimated_registrations"],
            },
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise LaunchRuleError(
            "This campaign plan has already been launched.",
            status_code=409,
        ) from exc
    except Exception:
        db.rollback()
        raise

    fresh = _get_existing_launch(db, brief.id)
    assert fresh is not None
    return serialize_launch_record(db, fresh, brief)


def list_all_launches(db: Session) -> list[dict[str, Any]]:
    """Return all completed simulated launches ordered newest first."""
    stmt = (
        select(LaunchRecord)
        .options(selectinload(LaunchRecord.items), selectinload(LaunchRecord.event_brief))
        .order_by(LaunchRecord.launched_at.desc(), LaunchRecord.id.desc())
    )
    rows = list(db.execute(stmt).scalars().all())
    return [serialize_launch_record(db, rec, rec.event_brief) for rec in rows]
