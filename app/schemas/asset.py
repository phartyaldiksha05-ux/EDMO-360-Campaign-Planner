"""Pydantic schemas for Module 3 & 4: Marketing Assets and Content Validation."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ValidationIssue(BaseModel):
    """Structured server-side compliance error."""

    field: str
    rule: str
    message: str


class AssetValidationResponse(BaseModel):
    """Response from /api/assets/{asset_id}/validate."""

    asset_id: int
    passed: bool
    errors: list[ValidationIssue]


class AssetUpdate(BaseModel):
    """Editable asset payload saved from Content Studio."""

    title: str | None = Field(default=None, min_length=2, max_length=200)
    content_json: dict[str, Any] = Field(...)

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Asset title cannot be blank.")
        return cleaned


class AssetResponse(BaseModel):
    """Full representation of a generated marketing asset."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    event_brief_id: int
    campaign_id: int | None = None
    asset_type: str
    channel: str | None = None
    title: str
    content_json: dict[str, Any]
    status: str
    variant_index: int
    generator_used: str
    validation_passed: bool
    validation_errors: list[ValidationIssue]
    approved_by_id: int | None = None
    approved_by_email: str | None = None
    approved_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class AssetSummary(BaseModel):
    """Aggregated asset approval/validation readiness summary for an Event Brief."""

    event_brief_id: int
    plan_status: str
    total_assets: int
    approved_assets: int
    draft_assets: int
    invalid_assets: int
    all_approved: bool


class AssetListResponse(BaseModel):
    """Assets list paired with readiness summary."""

    summary: AssetSummary
    assets: list[AssetResponse]
    message: str | None = None
