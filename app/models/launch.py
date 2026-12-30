"""Simulated launch record models preserving an immutable snapshot."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.common import utc_now


class LaunchRecord(Base):
    """Header record for a simulated event campaign launch (one per event brief)."""

    __tablename__ = "launch_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    event_brief_id: Mapped[int] = mapped_column(
        ForeignKey("event_briefs.id", ondelete="CASCADE"),
        unique=True,  # Database-level protection against duplicate launches
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(String(40), default="launched", nullable=False)
    total_budget: Mapped[float] = mapped_column(Float, nullable=False)
    total_estimated_registrations: Mapped[float] = mapped_column(Float, nullable=False)
    launched_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    launched_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)

    event_brief: Mapped["EventBrief"] = relationship(back_populates="launch_record")
    items: Mapped[list[LaunchItem]] = relationship(
        back_populates="launch_record",
        cascade="all, delete-orphan",
    )


class LaunchItem(Base):
    """Snapshot of an individual campaign launched as part of a LaunchRecord."""

    __tablename__ = "launch_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    launch_id: Mapped[int] = mapped_column(
        ForeignKey("launch_records.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    campaign_id: Mapped[int | None] = mapped_column(
        ForeignKey("campaign_recommendations.id", ondelete="SET NULL"),
        nullable=True,
    )
    campaign_name: Mapped[str] = mapped_column(String(200), nullable=False)
    channel: Mapped[str] = mapped_column(String(80), nullable=False)
    budget: Mapped[float] = mapped_column(Float, nullable=False)
    estimated_registrations: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="launched_simulated", nullable=False)

    launch_record: Mapped[LaunchRecord] = relationship(back_populates="items")
