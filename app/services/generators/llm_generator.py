"""Optional OpenAI-compatible HTTP chat-completions generator with safe fallback."""

from __future__ import annotations

import json
import logging
from typing import Any

import httpx

from app.config import get_settings
from app.models.campaign import CampaignRecommendation
from app.models.event_brief import EventBrief
from app.services.generators.base import ContentGenerator
from app.services.generators.template_generator import TemplateContentGenerator

logger = logging.getLogger(__name__)


class LLMContentGenerator(ContentGenerator):
    """Calls an OpenAI-compatible chat-completions API using env-configured credentials.

    Never exposes API keys to the frontend and gracefully falls back to the offline
    TemplateContentGenerator if unconfigured, unreachable, or returning invalid JSON.
    """

    name = "llm"

    def __init__(self, fallback: ContentGenerator | None = None) -> None:
        self._fallback = fallback or TemplateContentGenerator()
        self.last_used_generator = self.name

    def _call_llm_json(self, prompt: str) -> dict[str, Any] | None:
        settings = get_settings()
        if not settings.llm_api_key:
            return None

        headers = {
            "Authorization": f"Bearer {settings.llm_api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": settings.llm_model,
            "temperature": 0.6,
            "response_format": {"type": "json_object"},
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You write compliant university enrollment marketing copy for Connected University. "
                        "Never promise admission, acceptance, scholarships, jobs, or guaranteed outcomes. "
                        "Return ONLY valid JSON matching the requested schema."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
        }

        try:
            with httpx.Client(timeout=settings.llm_timeout_seconds) as client:
                response = client.post(settings.llm_api_url, headers=headers, json=payload)
                response.raise_for_status()
                body = response.json()
                raw_text = body["choices"][0]["message"]["content"]
                parsed = json.loads(raw_text)
                if isinstance(parsed, dict):
                    return parsed
        except Exception as exc:  # noqa: BLE001 — intentional safe fallback without leaking secrets
            logger.warning("LLM generation failed (%s); falling back to offline template generator.", type(exc).__name__)
        return None

    def generate_ad_copy(
        self,
        brief: EventBrief,
        campaign: CampaignRecommendation,
        variant: int = 0,
    ) -> dict[str, Any]:
        schema_hint = (
            '{"format":"google_search","headlines":[3 strings <=30 chars each],"descriptions":[2 strings <=90 chars each],"cta":"string"}'
            if campaign.channel == "Google Search"
            else '{"format":"email","subject":"string","preview_text":"string","body":"string","cta":"string"}'
            if campaign.channel == "Email Marketing"
            else '{"format":"social","headline":"string","primary_text":"string","cta":"string"}'
        )
        prompt = (
            f"Create variant #{variant + 1} ad copy for channel '{campaign.channel}'.\n"
            f"Event: {brief.title} ({brief.event_type}) on {brief.event_date} at {brief.event_time}\n"
            f"Program: {brief.program}\nAudience: {brief.target_audience}\nSchema: {schema_hint}"
        )
        result = self._call_llm_json(prompt)
        if result is not None:
            self.last_used_generator = "llm"
            return result
        self.last_used_generator = "template"
        return self._fallback.generate_ad_copy(brief, campaign, variant=variant)

    def generate_landing_page(self, brief: EventBrief, variant: int = 0) -> dict[str, Any]:
        prompt = (
            f"Create variant #{variant + 1} landing page JSON for {brief.title} ({brief.event_type}), "
            f"program {brief.program}, date {brief.event_date} {brief.event_time}, audience {brief.target_audience}. "
            'Schema: {"hero_headline":"string","subheadline":"string","overview":"string","highlights":[3 strings],"event_details":"string","cta_text":"string"}'
        )
        result = self._call_llm_json(prompt)
        if result is not None:
            self.last_used_generator = "llm"
            return result
        self.last_used_generator = "template"
        return self._fallback.generate_landing_page(brief, variant=variant)

    def generate_registration_form(self, brief: EventBrief, variant: int = 0) -> dict[str, Any]:
        # Always include a structured compliant email_consent field via template fallback
        self.last_used_generator = "template"
        return self._fallback.generate_registration_form(brief, variant=variant)


def get_content_generator() -> ContentGenerator:
    """Return LLMContentGenerator only when explicitly enabled with an API key; else Template."""
    settings = get_settings()
    if settings.llm_provider == "llm" and settings.llm_api_key:
        return LLMContentGenerator()
    return TemplateContentGenerator()
