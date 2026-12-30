"""Module 3 & 4 service: generate, edit, regenerate, validate, and approve assets."""

from __future__ import annotations

from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.asset import Asset, AssetStatus, AssetType
from app.models.campaign import CampaignRecommendation
from app.models.common import utc_now
from app.models.event_brief import EventBrief, PlanStatus
from app.models.user import User
from app.services.audit_service import record_audit_log
from app.services.generators.llm_generator import get_content_generator
from app.services.validation_service import validate_asset_content


class AssetRuleError(Exception):
    """Raised when an asset workflow or validation rule blocks an operation."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = 400,
        errors: list[dict[str, str]] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.errors = errors or []


def _generator_name_used(generator: Any) -> str:
    return getattr(generator, "last_used_generator", getattr(generator, "name", "template"))


def list_assets_for_brief(db: Session, brief_id: int) -> list[Asset]:
    """Return assets ordered cleanly: ad copies first, then landing page, then form."""
    stmt = select(Asset).where(Asset.event_brief_id == brief_id).order_by(Asset.id.asc())
    rows = list(db.execute(stmt).scalars().all())
    order_map = {
        AssetType.AD_COPY: 0,
        AssetType.LANDING_PAGE: 1,
        AssetType.REGISTRATION_FORM: 2,
    }
    rows.sort(key=lambda a: (order_map.get(a.asset_type, 9), a.id))
    return rows


def compute_asset_summary(brief: EventBrief, assets: list[Asset]) -> dict[str, Any]:
    total = len(assets)
    approved = sum(1 for a in assets if a.status == AssetStatus.APPROVED)
    invalid = sum(1 for a in assets if not a.validation_passed)
    return {
        "event_brief_id": brief.id,
        "plan_status": brief.plan_status.value,
        "total_assets": total,
        "approved_assets": approved,
        "draft_assets": total - approved,
        "invalid_assets": invalid,
        "all_approved": total > 0 and approved == total and invalid == 0,
    }


def generate_assets_for_brief(
    db: Session,
    brief: EventBrief,
    current_user: User,
) -> list[Asset]:
    """Generate ad copy per selected campaign + 1 landing page + 1 registration form."""
    if brief.plan_status == PlanStatus.LAUNCHED:
        raise AssetRuleError("Launched campaigns are locked; assets cannot be regenerated.", status_code=409)
    if brief.plan_status != PlanStatus.APPROVED:
        raise AssetRuleError(
            "Approve the campaign plan before generating marketing assets.",
            status_code=400,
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
    if not selected_campaigns:
        raise AssetRuleError(
            "No selected campaigns found. Select and approve at least one campaign first.",
            status_code=400,
        )

    generator = get_content_generator()

    try:
        db.execute(delete(Asset).where(Asset.event_brief_id == brief.id))

        created: list[Asset] = []

        # 1. Ad copy for each selected campaign channel
        for campaign in selected_campaigns:
            content = generator.generate_ad_copy(brief, campaign, variant=0)
            passed, errors = validate_asset_content(
                asset_type=AssetType.AD_COPY,
                channel=campaign.channel,
                content=content,
            )
            asset = Asset(
                event_brief_id=brief.id,
                campaign_id=campaign.id,
                asset_type=AssetType.AD_COPY,
                channel=campaign.channel,
                title=f"{campaign.channel} Ad Copy — {brief.program}",
                content_json=content,
                status=AssetStatus.DRAFT,
                variant_index=0,
                generator_used=_generator_name_used(generator),
                validation_passed=passed,
                validation_errors_json=errors,
            )
            db.add(asset)
            created.append(asset)

        # 2. One landing page
        lp_content = generator.generate_landing_page(brief, variant=0)
        lp_passed, lp_errors = validate_asset_content(
            asset_type=AssetType.LANDING_PAGE,
            channel=None,
            content=lp_content,
        )
        lp_asset = Asset(
            event_brief_id=brief.id,
            campaign_id=None,
            asset_type=AssetType.LANDING_PAGE,
            channel=None,
            title=f"Event Landing Page — {brief.title}",
            content_json=lp_content,
            status=AssetStatus.DRAFT,
            variant_index=0,
            generator_used=_generator_name_used(generator),
            validation_passed=lp_passed,
            validation_errors_json=lp_errors,
        )
        db.add(lp_asset)
        created.append(lp_asset)

        # 3. One registration form (with email consent checkbox)
        form_content = generator.generate_registration_form(brief, variant=0)
        form_passed, form_errors = validate_asset_content(
            asset_type=AssetType.REGISTRATION_FORM,
            channel=None,
            content=form_content,
        )
        form_asset = Asset(
            event_brief_id=brief.id,
            campaign_id=None,
            asset_type=AssetType.REGISTRATION_FORM,
            channel=None,
            title=f"Event Registration Form — {brief.title}",
            content_json=form_content,
            status=AssetStatus.DRAFT,
            variant_index=0,
            generator_used=_generator_name_used(generator),
            validation_passed=form_passed,
            validation_errors_json=form_errors,
        )
        db.add(form_asset)
        created.append(form_asset)

        db.flush()
        record_audit_log(
            db,
            user=current_user,
            action="GENERATE_ASSETS",
            entity_type="event_brief",
            entity_id=brief.id,
            event_brief_id=brief.id,
            summary=f"Generated {len(created)} marketing assets for '{brief.title}'.",
            details={
                "asset_count": len(created),
                "channels": [c.channel for c in selected_campaigns],
                "generator_used": generator.name,
            },
        )
        db.commit()
    except AssetRuleError:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise

    return list_assets_for_brief(db, brief.id)


def update_asset(
    db: Session,
    *,
    asset: Asset,
    brief: EventBrief,
    title: str | None,
    content_json: dict[str, Any],
    current_user: User,
) -> tuple[Asset, bool]:
    """Save edits to an asset, reset approval status to draft, re-validate, and log audit."""
    if brief.plan_status == PlanStatus.LAUNCHED:
        raise AssetRuleError("Launched campaigns are locked; assets cannot be edited.", status_code=409)

    approval_reset = asset.status == AssetStatus.APPROVED
    passed, errors = validate_asset_content(
        asset_type=asset.asset_type,
        channel=asset.channel,
        content=content_json,
    )

    try:
        if title is not None:
            asset.title = title
        asset.content_json = content_json
        asset.status = AssetStatus.DRAFT
        asset.approved_by_id = None
        asset.approved_at = None
        asset.validation_passed = passed
        asset.validation_errors_json = errors

        record_audit_log(
            db,
            user=current_user,
            action="EDIT_ASSET",
            entity_type="asset",
            entity_id=asset.id,
            event_brief_id=brief.id,
            summary=f"Edited asset '{asset.title}' ({asset.asset_type.value}).",
            details={
                "asset_type": asset.asset_type.value,
                "channel": asset.channel,
                "validation_passed": passed,
                "validation_error_count": len(errors),
                "approval_reset": approval_reset,
            },
        )
        db.commit()
        db.refresh(asset)
        return asset, approval_reset
    except Exception:
        db.rollback()
        raise


def regenerate_asset(
    db: Session,
    *,
    asset: Asset,
    brief: EventBrief,
    current_user: User,
) -> tuple[Asset, bool]:
    """Regenerate a single asset using the next variant index and reset approval to draft."""
    if brief.plan_status == PlanStatus.LAUNCHED:
        raise AssetRuleError("Launched campaigns are locked; assets cannot be regenerated.", status_code=409)

    approval_reset = asset.status == AssetStatus.APPROVED
    next_variant = asset.variant_index + 1
    generator = get_content_generator()

    if asset.asset_type == AssetType.AD_COPY:
        if asset.campaign_id is None:
            raise AssetRuleError("Ad copy asset is missing its linked campaign.", status_code=400)
        campaign = db.get(CampaignRecommendation, asset.campaign_id)
        if campaign is None:
            raise AssetRuleError("Linked campaign no longer exists.", status_code=404)
        new_content = generator.generate_ad_copy(brief, campaign, variant=next_variant)
    elif asset.asset_type == AssetType.LANDING_PAGE:
        new_content = generator.generate_landing_page(brief, variant=next_variant)
    else:
        new_content = generator.generate_registration_form(brief, variant=next_variant)

    passed, errors = validate_asset_content(
        asset_type=asset.asset_type,
        channel=asset.channel,
        content=new_content,
    )

    try:
        asset.content_json = new_content
        asset.variant_index = next_variant
        asset.generator_used = _generator_name_used(generator)
        asset.status = AssetStatus.DRAFT
        asset.approved_by_id = None
        asset.approved_at = None
        asset.validation_passed = passed
        asset.validation_errors_json = errors

        record_audit_log(
            db,
            user=current_user,
            action="REGENERATE_ASSET",
            entity_type="asset",
            entity_id=asset.id,
            event_brief_id=brief.id,
            summary=f"Regenerated asset '{asset.title}' (variant {next_variant}).",
            details={
                "asset_type": asset.asset_type.value,
                "channel": asset.channel,
                "variant_index": next_variant,
                "generator_used": asset.generator_used,
                "approval_reset": approval_reset,
            },
        )
        db.commit()
        db.refresh(asset)
        return asset, approval_reset
    except Exception:
        db.rollback()
        raise


def run_asset_validation(db: Session, asset: Asset) -> tuple[bool, list[dict[str, str]]]:
    """Validate an asset live and persist updated validation results."""
    passed, errors = validate_asset_content(
        asset_type=asset.asset_type,
        channel=asset.channel,
        content=asset.content_json,
    )
    asset.validation_passed = passed
    asset.validation_errors_json = errors
    if not passed and asset.status == AssetStatus.APPROVED:
        asset.status = AssetStatus.DRAFT
        asset.approved_by_id = None
        asset.approved_at = None
    db.commit()
    db.refresh(asset)
    return passed, errors


def approve_asset(
    db: Session,
    *,
    asset: Asset,
    brief: EventBrief,
    current_user: User,
) -> Asset:
    """Enforce server-side content validation and approve an asset atomically."""
    if brief.plan_status == PlanStatus.LAUNCHED:
        raise AssetRuleError("Launched campaigns are locked; assets cannot be changed.", status_code=409)

    passed, errors = validate_asset_content(
        asset_type=asset.asset_type,
        channel=asset.channel,
        content=asset.content_json,
    )
    asset.validation_passed = passed
    asset.validation_errors_json = errors

    if not passed:
        asset.status = AssetStatus.DRAFT
        asset.approved_by_id = None
        asset.approved_at = None
        db.commit()
        raise AssetRuleError(
            "Approval blocked because content validation failed. Fix the highlighted issues and try again.",
            status_code=422,
            errors=errors,
        )

    try:
        asset.status = AssetStatus.APPROVED
        asset.approved_by_id = current_user.id
        asset.approved_at = utc_now()

        record_audit_log(
            db,
            user=current_user,
            action="APPROVE_ASSET",
            entity_type="asset",
            entity_id=asset.id,
            event_brief_id=brief.id,
            summary=f"Approved asset '{asset.title}' ({asset.asset_type.value}).",
            details={
                "asset_type": asset.asset_type.value,
                "channel": asset.channel,
            },
        )
        db.commit()
        db.refresh(asset)
        return asset
    except Exception:
        db.rollback()
        raise
