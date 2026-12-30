"""Pydantic schemas for Module 6: Audit Logs."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class AuditLogResponse(BaseModel):
    """Immutable audit log entry returned to Marketing Users."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int | None = None
    user_email: str
    action: str
    entity_type: str
    entity_id: int
    event_brief_id: int | None = None
    summary: str
    details_json: dict[str, Any]
    created_at: datetime
