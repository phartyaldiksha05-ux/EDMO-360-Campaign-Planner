"""Pydantic schemas for Module 1: Event Brief."""

from __future__ import annotations

from datetime import date, datetime, time

from pydantic import BaseModel, ConfigDict, Field, field_validator

ALLOWED_EVENT_TYPES = (
    "Webinar",
    "Info Session",
    "Virtual Open House",
    "Campus Visit",
    "Application Workshop",
    "Faculty Panel",
)


class EventBriefBase(BaseModel):
    """Shared validation rules for creating and updating an Event Brief."""

    event_type: str = Field(..., min_length=2, max_length=100)
    program: str = Field(..., min_length=2, max_length=150)
    title: str = Field(..., min_length=3, max_length=200)
    event_date: str = Field(..., min_length=10, max_length=20)
    event_time: str = Field(..., min_length=4, max_length=20)
    target_audience: str = Field(..., min_length=5, max_length=1000)
    registration_goal: int = Field(..., gt=0, le=100000)
    paid_budget: float = Field(..., ge=0.0, le=10000000.0)

    @field_validator("event_type", "program", "title", "target_audience")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("This field cannot be blank.")
        return cleaned

    @field_validator("event_date")
    @classmethod
    def validate_iso_date(cls, value: str) -> str:
        cleaned = value.strip()
        try:
            parsed = date.fromisoformat(cleaned)
        except ValueError as exc:
            raise ValueError("Event date must be a valid date in YYYY-MM-DD format.") from exc
        return parsed.isoformat()

    @field_validator("event_time")
    @classmethod
    def validate_time(cls, value: str) -> str:
        cleaned = value.strip()
        try:
            parsed = time.fromisoformat(cleaned)
        except ValueError as exc:
            raise ValueError("Event time must be a valid time in HH:MM (24-hour) format.") from exc
        return parsed.strftime("%H:%M")

    @field_validator("paid_budget")
    @classmethod
    def round_budget(cls, value: float) -> float:
        return round(float(value), 2)


class EventBriefCreate(EventBriefBase):
    """Payload to create a new Event Brief."""


class EventBriefUpdate(EventBriefBase):
    """Payload to update an existing Event Brief."""


class EventBriefResponse(BaseModel):
    """API response model for an Event Brief."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    event_type: str
    program: str
    title: str
    event_date: str
    event_time: str
    target_audience: str
    registration_goal: int
    paid_budget: float
    plan_status: str
    plan_approved_by_id: int | None = None
    plan_approved_by_email: str | None = None
    plan_approved_at: datetime | None = None
    created_by_id: int
    created_at: datetime
    updated_at: datetime
    campaign_count: int = 0
    selected_campaign_count: int = 0
    selected_budget: float = 0.0
    estimated_registrations: float = 0.0
