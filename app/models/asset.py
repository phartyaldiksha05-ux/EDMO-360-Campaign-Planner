"""Generated marketing asset model (ad copy, landing page, registration form)."""

from __future__ import annotations

import enum
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Enum, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.common import utc_now


class AssetType(str, enum.Enum):
    """Types of generated campaign assets."""

    AD_COPY = "ad_copy"
    LANDING_PAGE = "landing_page"
    REGISTRATION_FORM = "registration_form"


class AssetStatus(str, enum.Enum):
    """Approval status for an asset."""

    DRAFT = "draft"
    APPROVED = "approved"


class Asset(Base):
    """Stores structured generated content and server-side validation state."""

    __tablename__ = "assets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    event_brief_id: Mapped[int] = mapped_column(
        ForeignKey("event_briefs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    campaign_id: Mapped[int | None] = mapped_column(
        ForeignKey("campaign_recommendations.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    asset_type: Mapped[AssetType] = mapped_column(
        Enum(AssetType, values_callable=lambda obj: [e.value for e in obj], name="asset_type"),
        nullable=False,
    )
    channel: Mapped[str | None] = mapped_column(String(80), nullable=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    content_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)

    status: Mapped[AssetStatus] = mapped_column(
        Enum(AssetStatus, values_callable=lambda obj: [e.value for e in obj], name="asset_status"),
        default=AssetStatus.DRAFT,
        nullable=False,
    )
    variant_index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    generator_used: Mapped[str] = mapped_column(String(40), default="template", nullable=False)

    validation_passed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    validation_errors_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)

    approved_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    event_brief: Mapped["EventBrief"] = relationship(back_populates="assets")
    campaign: Mapped["CampaignRecommendation | None"] = relationship(back_populates="assets")
