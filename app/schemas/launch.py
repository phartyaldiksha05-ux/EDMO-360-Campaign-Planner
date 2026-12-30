"""Pydantic schemas for Module 5: Simulated Campaign Launch."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class LaunchCheckItem(BaseModel):
    """Single launch readiness precondition."""

    key: str
    label: str
    passed: bool
    detail: str


class LaunchItemResponse(BaseModel):
    """Launched campaign snapshot row."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    campaign_id: int | None = None
    campaign_name: str
    channel: str
    budget: float
    estimated_registrations: float
    status: str


class LaunchRecordResponse(BaseModel):
    """Complete simulated launch receipt."""

    id: int
    event_brief_id: int
    event_title: str
    program: str
    status: str
    total_budget: float
    total_estimated_registrations: float
    launched_by_email: str
    launched_at: datetime
    items: list[LaunchItemResponse]


class LaunchStatusResponse(BaseModel):
    """Launch readiness checklist paired with receipt if already launched."""

    event_brief_id: int
    plan_status: str
    already_launched: bool
    ready_to_launch: bool
    checks: list[LaunchCheckItem]
    selected_campaign_count: int
    total_selected_budget: float
    total_estimated_registrations: float
    launch_record: LaunchRecordResponse | None = None
