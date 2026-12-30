"""Pydantic schemas for Module 2: Campaign Recommendations & Plan Approval."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class CampaignResponse(BaseModel):
    """API representation of a single recommended campaign."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    event_brief_id: int
    campaign_name: str
    channel: str
    target_audience: str
    rationale: str
    is_paid: bool
    is_selected: bool
    cost_per_registration: float
    budget: float
    estimated_registrations: float
    estimate_note: str | None = None
    created_at: datetime
    updated_at: datetime


class CampaignUpdate(BaseModel):
    """Partial update payload for a single campaign."""

    is_selected: bool | None = None
    budget: float | None = Field(default=None, ge=0.0, le=10000000.0)

    @field_validator("budget")
    @classmethod
    def round_budget(cls, value: float | None) -> float | None:
        if value is None:
            return None
        return round(float(value), 2)


class CampaignBulkItem(BaseModel):
    """Single item inside a bulk save payload."""

    id: int
    is_selected: bool
    budget: float = Field(..., ge=0.0, le=10000000.0)

    @field_validator("budget")
    @classmethod
    def round_budget(cls, value: float) -> float:
        return round(float(value), 2)


class CampaignBulkUpdate(BaseModel):
    """Bulk update payload to atomically save campaign selections and budgets."""

    campaigns: list[CampaignBulkItem] = Field(..., min_length=1)


class CampaignSummary(BaseModel):
    """Aggregated budget and registration totals computed strictly on the backend."""

    event_brief_id: int
    paid_budget_limit: float
    total_selected_budget: float
    remaining_paid_budget: float
    budget_exceeded: bool
    selected_count: int
    total_count: int
    total_estimated_registrations: float
    registration_goal: int
    remaining_registrations_needed: float
    goal_coverage_percent: float
    plan_status: str
    plan_approved_by_email: str | None = None
    plan_approved_at: datetime | None = None


class CampaignPlanResponse(BaseModel):
    """Combined list of recommendations and summary metrics."""

    summary: CampaignSummary
    campaigns: list[CampaignResponse]
    approval_reset: bool = False
    message: str | None = None
