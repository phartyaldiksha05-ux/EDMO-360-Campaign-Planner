"""Module 3 & 4 API routes: draft generation, editing, validation, and approval."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth.dependencies import require_marketing_user, require_marketing_user_with_csrf
from app.database import get_db
from app.models.asset import Asset
from app.models.event_brief import EventBrief
from app.models.user import User
from app.schemas.asset import (
    AssetListResponse,
    AssetResponse,
    AssetSummary,
    AssetUpdate,
    AssetValidationResponse,
    ValidationIssue,
)
from app.services.content_service import (
    AssetRuleError,
    approve_asset,
    compute_asset_summary,
    generate_assets_for_brief,
    list_assets_for_brief,
    regenerate_asset,
    run_asset_validation,
    update_asset,
)

router = APIRouter(tags=["assets"])


def _serialize_asset(db: Session, asset: Asset) -> AssetResponse:
    approver_email: str | None = None
    if asset.approved_by_id is not None:
        approver = db.get(User, asset.approved_by_id)
        approver_email = approver.email if approver else None

    return AssetResponse(
        id=asset.id,
        event_brief_id=asset.event_brief_id,
        campaign_id=asset.campaign_id,
        asset_type=asset.asset_type.value,
        channel=asset.channel,
        title=asset.title,
        content_json=asset.content_json,
        status=asset.status.value,
        variant_index=asset.variant_index,
        generator_used=asset.generator_used,
        validation_passed=asset.validation_passed,
        validation_errors=[ValidationIssue(**err) for err in (asset.validation_errors_json or [])],
        approved_by_id=asset.approved_by_id,
        approved_by_email=approver_email,
        approved_at=asset.approved_at,
        created_at=asset.created_at,
        updated_at=asset.updated_at,
    )


def _get_brief_or_404(db: Session, brief_id: int) -> EventBrief:
    brief = db.get(EventBrief, brief_id)
    if brief is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event brief not found.")
    return brief


def _get_asset_and_brief(db: Session, asset_id: int) -> tuple[Asset, EventBrief]:
    asset = db.get(Asset, asset_id)
    if asset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found.")
    brief = db.get(EventBrief, asset.event_brief_id)
    if brief is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parent event brief not found.")
    return asset, brief


def _raise_rule_error(exc: AssetRuleError) -> None:
    detail: dict[str, object] | str
    if exc.errors:
        detail = {"message": exc.message, "errors": exc.errors}
    else:
        detail = exc.message
    raise HTTPException(status_code=exc.status_code, detail=detail) from exc


@router.post("/api/briefs/{brief_id}/assets/generate", response_model=AssetListResponse)
def generate_assets(
    brief_id: int,
    current_user: User = Depends(require_marketing_user_with_csrf),
    db: Session = Depends(get_db),
) -> AssetListResponse:
    """Generate ad copy for selected campaigns plus 1 landing page and 1 registration form."""
    brief = _get_brief_or_404(db, brief_id)
    try:
        rows = generate_assets_for_brief(db, brief, current_user)
    except AssetRuleError as exc:
        _raise_rule_error(exc)
    return AssetListResponse(
        summary=AssetSummary(**compute_asset_summary(brief, rows)),
        assets=[_serialize_asset(db, a) for a in rows],
        message=f"Generated {len(rows)} draft marketing assets.",
    )


@router.get("/api/briefs/{brief_id}/assets", response_model=AssetListResponse)
def get_assets(
    brief_id: int,
    _current_user: User = Depends(require_marketing_user),
    db: Session = Depends(get_db),
) -> AssetListResponse:
    """List all assets and readiness summary for an Event Brief."""
    brief = _get_brief_or_404(db, brief_id)
    rows = list_assets_for_brief(db, brief.id)
    return AssetListResponse(
        summary=AssetSummary(**compute_asset_summary(brief, rows)),
        assets=[_serialize_asset(db, a) for a in rows],
    )


@router.get("/api/assets/{asset_id}", response_model=AssetResponse)
def get_single_asset(
    asset_id: int,
    _current_user: User = Depends(require_marketing_user),
    db: Session = Depends(get_db),
) -> AssetResponse:
    """View a single asset."""
    asset, _brief = _get_asset_and_brief(db, asset_id)
    return _serialize_asset(db, asset)


@router.put("/api/assets/{asset_id}", response_model=AssetResponse)
def edit_asset(
    asset_id: int,
    payload: AssetUpdate,
    current_user: User = Depends(require_marketing_user_with_csrf),
    db: Session = Depends(get_db),
) -> AssetResponse:
    """Edit and save asset content (resets approval status to draft and re-validates)."""
    asset, brief = _get_asset_and_brief(db, asset_id)
    try:
        updated, _reset = update_asset(
            db,
            asset=asset,
            brief=brief,
            title=payload.title,
            content_json=payload.content_json,
            current_user=current_user,
        )
    except AssetRuleError as exc:
        _raise_rule_error(exc)
    return _serialize_asset(db, updated)


@router.post("/api/assets/{asset_id}/regenerate", response_model=AssetResponse)
def regenerate_single_asset(
    asset_id: int,
    current_user: User = Depends(require_marketing_user_with_csrf),
    db: Session = Depends(get_db),
) -> AssetResponse:
    """Regenerate a single asset using the next variant index."""
    asset, brief = _get_asset_and_brief(db, asset_id)
    try:
        updated, _reset = regenerate_asset(
            db,
            asset=asset,
            brief=brief,
            current_user=current_user,
        )
    except AssetRuleError as exc:
        _raise_rule_error(exc)
    return _serialize_asset(db, updated)


@router.post("/api/assets/{asset_id}/validate", response_model=AssetValidationResponse)
def validate_single_asset(
    asset_id: int,
    _current_user: User = Depends(require_marketing_user_with_csrf),
    db: Session = Depends(get_db),
) -> AssetValidationResponse:
    """Run server-side content validation on demand."""
    asset, _brief = _get_asset_and_brief(db, asset_id)
    passed, errors = run_asset_validation(db, asset)
    return AssetValidationResponse(
        asset_id=asset.id,
        passed=passed,
        errors=[ValidationIssue(**err) for err in errors],
    )


@router.post("/api/assets/{asset_id}/approve", response_model=AssetResponse)
def approve_single_asset(
    asset_id: int,
    current_user: User = Depends(require_marketing_user_with_csrf),
    db: Session = Depends(get_db),
) -> AssetResponse:
    """Validate and approve an asset; returns HTTP 422 if any compliance rule fails."""
    asset, brief = _get_asset_and_brief(db, asset_id)
    try:
        approved = approve_asset(
            db,
            asset=asset,
            brief=brief,
            current_user=current_user,
        )
    except AssetRuleError as exc:
        _raise_rule_error(exc)
    return _serialize_asset(db, approved)
