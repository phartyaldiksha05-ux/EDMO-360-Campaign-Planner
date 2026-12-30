"""Event brief model representing a Connected University marketing event."""

from __future__ import annotations

import enum
from datetime import datetime

from sqlalchemy import DateTime, Enum, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.common import utc_now


class PlanStatus(str, enum.Enum):
    """Lifecycle states of a campaign plan for an event brief."""

    DRAFT = "draft"
    APPROVED = "approved"
    LAUNCHED = "launched"


class EventBrief(Base):
    """Core event brief entered by a marketing user."""

    __tablename__ = "event_briefs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    program: Mapped[str] = mapped_column(String(150), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    event_date: Mapped[str] = mapped_column(String(20), nullable=False)  # ISO date YYYY-MM-DD
    event_time: Mapped[str] = mapped_column(String(20), nullable=False)  # 24h time HH:MM
    target_audience: Mapped[str] = mapped_column(Text, nullable=False)
    registration_goal: Mapped[int] = mapped_column(Integer, nullable=False)
    paid_budget: Mapped[float] = mapped_column(Float, nullable=False)

    plan_status: Mapped[PlanStatus] = mapped_column(
        Enum(PlanStatus, values_callable=lambda obj: [e.value for e in obj], name="plan_status"),
        default=PlanStatus.DRAFT,
        nullable=False,
    )
    plan_approved_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    plan_approved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    campaigns: Mapped[list["CampaignRecommendation"]] = relationship(
        back_populates="event_brief",
        cascade="all, delete-orphan",
    )
    assets: Mapped[list["Asset"]] = relationship(
        back_populates="event_brief",
        cascade="all, delete-orphan",
    )
    launch_record: Mapped["LaunchRecord | None"] = relationship(
        back_populates="event_brief",
        uselist=False,
        cascade="all, delete-orphan",
    )
