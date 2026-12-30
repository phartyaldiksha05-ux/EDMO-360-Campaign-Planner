"""Pydantic schemas for the Request Access feature."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AccessRequestCreate(BaseModel):
    """Public submission payload — explicitly forbids extra fields such as `role`."""

    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=255)
    reason: str = Field(..., min_length=10, max_length=1000)

    @field_validator("full_name", "reason")
    @classmethod
    def strip_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("This field cannot be blank.")
        return cleaned

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if " " in cleaned or cleaned.count("@") != 1:
            raise ValueError("Please enter a valid university email address.")
        local, domain = cleaned.split("@", 1)
        if not local or "." not in domain or domain.startswith(".") or domain.endswith("."):
            raise ValueError("Please enter a valid university email address.")
        return cleaned


class AccessRequestSubmitResponse(BaseModel):
    """Public response after submitting an access request (no session issued)."""

    id: int
    status: str
    message: str


class AccessRequestApprove(BaseModel):
    """Payload for a Marketing User approving a pending request.

    Defaults to `admissions_advisor` (least privilege) so Campaign Planner access
    is never granted automatically.
    """

    model_config = ConfigDict(extra="forbid")

    role: Literal["admissions_advisor", "marketing_user"] = "admissions_advisor"
    review_note: str | None = Field(default=None, max_length=500)

    @field_validator("review_note")
    @classmethod
    def clean_note(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class AccessRequestReject(BaseModel):
    """Payload for a Marketing User rejecting a pending request."""

    model_config = ConfigDict(extra="forbid")

    review_note: str | None = Field(default=None, max_length=500)

    @field_validator("review_note")
    @classmethod
    def clean_note(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class AccessRequestResponse(BaseModel):
    """Safe representation returned to authorized Marketing Users (no password hashes)."""

    id: int
    full_name: str
    email: str
    reason: str
    status: str
    assigned_role: str | None = None
    review_note: str | None = None
    reviewed_by_email: str | None = None
    reviewed_at: datetime | None = None
    created_user_id: int | None = None
    created_at: datetime


class AccessRequestDecisionResponse(BaseModel):
    """Response after approving or rejecting an access request."""

    request: AccessRequestResponse
    message: str
    created_user_email: str | None = None
    assigned_role: str | None = None
    # One-time setup password returned only once on approval; never logged or stored in plaintext.
    temporary_password: str | None = None
