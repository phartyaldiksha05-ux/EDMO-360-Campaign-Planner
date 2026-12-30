"""Campaign recommendation model linked to an event brief."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.common import utc_now


class CampaignRecommendation(Base):
    """Recommended marketing campaign channel with editable budget and estimates."""

    __tablename__ = "campaign_recommendations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    event_brief_id: Mapped[int] = mapped_column(
        ForeignKey("event_briefs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    campaign_name: Mapped[str] = mapped_column(String(200), nullable=False)
    channel: Mapped[str] = mapped_column(String(80), nullable=False)
    target_audience: Mapped[str] = mapped_column(Text, nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)

    is_paid: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_selected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    cost_per_registration: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    budget: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    estimated_registrations: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    estimate_note: Mapped[str | None] = mapped_column(String(255), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    event_brief: Mapped["EventBrief"] = relationship(back_populates="campaigns")
    assets: Mapped[list["Asset"]] = relationship(back_populates="campaign")
