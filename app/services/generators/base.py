"""Common abstract interface for marketing content generators."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from app.models.campaign import CampaignRecommendation
from app.models.event_brief import EventBrief


class ContentGenerator(ABC):
    """Strategy interface implemented by both offline templates and optional LLM providers."""

    name: str = "base"

    @abstractmethod
    def generate_ad_copy(
        self,
        brief: EventBrief,
        campaign: CampaignRecommendation,
        variant: int = 0,
    ) -> dict[str, Any]:
        """Return structured ad copy tailored to the campaign's channel."""

    @abstractmethod
    def generate_landing_page(self, brief: EventBrief, variant: int = 0) -> dict[str, Any]:
        """Return structured landing page content for the event brief."""

    @abstractmethod
    def generate_registration_form(self, brief: EventBrief, variant: int = 0) -> dict[str, Any]:
        """Return structured registration form schema including email consent."""
