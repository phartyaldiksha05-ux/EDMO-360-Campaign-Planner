"""Offline template-based content generator (default, requires no API key)."""

from __future__ import annotations

from typing import Any

from app.models.campaign import CampaignRecommendation
from app.models.event_brief import EventBrief
from app.services.generators.base import ContentGenerator


def _clamp(text: str, max_len: int) -> str:
    """Trim text cleanly to max_len characters without trailing dangling spaces."""
    cleaned = " ".join(text.strip().split())
    if len(cleaned) <= max_len:
        return cleaned
    shortened = cleaned[: max_len - 1].rsplit(" ", 1)[0].rstrip(" ,;:-")
    if not shortened:
        shortened = cleaned[:max_len]
    return shortened[:max_len].strip()


def _short_program(program: str) -> str:
    return program.replace("M.S. in ", "M.S. ").replace("B.S. in ", "B.S. ").strip()


class TemplateContentGenerator(ContentGenerator):
    """Deterministic, offline generator that produces compliant Connected University assets."""

    name = "template"

    def generate_ad_copy(
        self,
        brief: EventBrief,
        campaign: CampaignRecommendation,
        variant: int = 0,
    ) -> dict[str, Any]:
        channel = campaign.channel
        prog_short = _short_program(brief.program)
        v = abs(variant) % 3

        if channel == "Google Search":
            headline_sets = [
                [
                    _clamp(f"Explore {prog_short}", 30),
                    _clamp(f"{brief.event_type}: Join Live", 30),
                    _clamp("Connected University Event", 30),
                ],
                [
                    _clamp(f"Learn About {prog_short}", 30),
                    _clamp(f"Live {brief.event_type} Soon", 30),
                    _clamp("Meet Connected U Faculty", 30),
                ],
                [
                    _clamp(f"Advance With {prog_short}", 30),
                    _clamp(f"RSVP: {brief.event_type}", 30),
                    _clamp("Connected U Admissions Q&A", 30),
                ],
            ]
            desc_sets = [
                [
                    _clamp(
                        f"Join Connected University's {brief.event_type} on {brief.event_date} for {prog_short}.",
                        90,
                    ),
                    _clamp(
                        "Explore curriculum, flexible schedules, and admissions Q&A. Reserve your spot today.",
                        90,
                    ),
                ],
                [
                    _clamp(
                        f"Discover {prog_short} at Connected University. Attend our live {brief.event_type} session.",
                        90,
                    ),
                    _clamp(
                        "Hear from faculty and advisors about program fit, deadlines, and next steps.",
                        90,
                    ),
                ],
                [
                    _clamp(
                        f"Thinking about {prog_short}? Meet faculty online at our {brief.event_date} event.",
                        90,
                    ),
                    _clamp(
                        "Get clear answers on courses, tuition planning, and how to apply. Register free.",
                        90,
                    ),
                ],
            ]
            return {
                "format": "google_search",
                "headlines": headline_sets[v],
                "descriptions": desc_sets[v],
                "cta": "Register Now",
            }

        if channel == "Email Marketing":
            subjects = [
                f"You're invited: {brief.title}",
                f"Meet {brief.program} faculty on {brief.event_date}",
                f"Save your seat for Connected University's {brief.event_type}",
            ]
            previews = [
                f"Explore curriculum, student stories, and live Q&A on {brief.event_date}.",
                f"Designed for {brief.target_audience.lower()[:75]}.",
                f"Get answers on program structure, schedules, and application timelines.",
            ]
            bodies = [
                (
                    f"Hello,\n\n"
                    f"We'd love to invite you to Connected University's upcoming {brief.event_type}: {brief.title}.\n\n"
                    f"Date: {brief.event_date} at {brief.event_time}\n"
                    f"Program: {brief.program}\n\n"
                    f"This session is designed for {brief.target_audience}. You'll hear directly from faculty, "
                    f"explore course highlights, and have time for live Q&A with our admissions team.\n\n"
                    f"We look forward to seeing you there.\n\n"
                    f"Warm regards,\nConnected University Enrollment Team"
                ),
                (
                    f"Hello,\n\n"
                    f"Curious whether {brief.program} is the right next step? Join us on {brief.event_date} "
                    f"at {brief.event_time} for {brief.title}.\n\n"
                    f"During this interactive {brief.event_type}, we'll walk through coursework, pacing options, "
                    f"and how to prepare a strong application — with plenty of time for your questions.\n\n"
                    f"Best,\nConnected University Enrollment Team"
                ),
                (
                    f"Hello,\n\n"
                    f"Registration is open for {brief.title}, hosted by Connected University on "
                    f"{brief.event_date} at {brief.event_time}.\n\n"
                    f"Tailored for {brief.target_audience}, this session offers a closer look at {brief.program}, "
                    f"student support resources, and upcoming enrollment dates.\n\n"
                    f"Sincerely,\nConnected University Enrollment Team"
                ),
            ]
            return {
                "format": "email",
                "subject": subjects[v],
                "preview_text": previews[v],
                "body": bodies[v],
                "cta": "Reserve Your Seat",
            }

        # Meta Ads, LinkedIn Ads, Retargeting, Organic Social Media
        channel_ctas = {
            "Meta Ads": "Sign Up",
            "LinkedIn Ads": "Register",
            "Retargeting": "Complete RSVP",
            "Organic Social Media": "Join Us",
        }
        headlines = [
            f"{brief.title}",
            f"Discover {brief.program} at Connected University",
            f"Join Our Live {brief.event_type} on {brief.event_date}",
        ]
        primary_texts = [
            (
                f"Built for {brief.target_audience}: join Connected University on {brief.event_date} at "
                f"{brief.event_time} to explore {brief.program}. Meet faculty, review curriculum highlights, "
                f"and ask admissions questions live."
            ),
            (
                f"Considering {brief.program}? Attend {brief.title} ({brief.event_date}, {brief.event_time}) "
                f"to learn how flexible courses and dedicated advising support your educational goals."
            ),
            (
                f"Don't miss Connected University's upcoming {brief.event_type} for {brief.program}. "
                f"Connect with faculty and admissions advisors to plan your next academic milestone."
            ),
        ]
        if channel == "Retargeting":
            primary_texts = [
                (
                    f"Still exploring {brief.program}? Reserve your spot for {brief.title} on "
                    f"{brief.event_date} at {brief.event_time} and get your questions answered live."
                ),
                (
                    f"Take the next step in your {brief.program} research. Join faculty and current "
                    f"students on {brief.event_date} for a focused {brief.event_type} Q&A."
                ),
                (
                    f"Seats are open for Connected University's {brief.event_type} on {brief.event_date}. "
                    f"Complete your quick registration to receive the event link."
                ),
            ]
        return {
            "format": "social",
            "headline": headlines[v],
            "primary_text": primary_texts[v],
            "cta": channel_ctas.get(channel, "Learn More"),
        }

    def generate_landing_page(self, brief: EventBrief, variant: int = 0) -> dict[str, Any]:
        v = abs(variant) % 3
        hero_options = [
            brief.title,
            f"Explore {brief.program} at Connected University",
            f"Your Guide to {brief.program}: Live {brief.event_type}",
        ]
        sub_options = [
            f"An interactive {brief.event_type.lower()} designed for {brief.target_audience}.",
            f"Join faculty and admissions advisors on {brief.event_date} at {brief.event_time} to plan your next step.",
            f"Discover curriculum structure, schedule flexibility, and application guidance in one live session.",
        ]
        return {
            "hero_headline": hero_options[v],
            "subheadline": sub_options[v],
            "overview": (
                f"Join Connected University on {brief.event_date} at {brief.event_time} for an engaging "
                f"{brief.event_type} focused on {brief.program}. Designed specifically for "
                f"{brief.target_audience}, this session walks through academic expectations, faculty "
                f"mentorship, financing options, and application best practices — without any obligation."
            ),
            "highlights": [
                f"Live overview of the {brief.program} curriculum and learning format",
                "Interactive Q&A with Connected University faculty and admissions advisors",
                "Clear walkthrough of application timelines, prerequisites, and tuition planning",
            ],
            "event_details": (
                f"Host: Connected University | Event Type: {brief.event_type} | "
                f"Date: {brief.event_date} | Time: {brief.event_time}"
            ),
            "cta_text": "Register for This Event",
        }

    def generate_registration_form(self, brief: EventBrief, variant: int = 0) -> dict[str, Any]:
        v = abs(variant) % 2
        intros = [
            f"Complete the short form below to reserve your place for {brief.title} on {brief.event_date} at {brief.event_time}.",
            f"Register now to receive event access details and reminders for Connected University's {brief.program} {brief.event_type}.",
        ]
        return {
            "form_title": f"Register: {brief.title}",
            "intro_text": intros[v],
            "submit_label": "Complete Registration",
            "fields": [
                {
                    "name": "full_name",
                    "label": "Full Name",
                    "type": "text",
                    "required": True,
                },
                {
                    "name": "email",
                    "label": "Email Address",
                    "type": "email",
                    "required": True,
                },
                {
                    "name": "phone",
                    "label": "Phone Number (Optional)",
                    "type": "tel",
                    "required": False,
                },
                {
                    "name": "program_interest",
                    "label": "Program of Interest",
                    "type": "select",
                    "required": True,
                    "options": [brief.program, "Other Connected University Program"],
                },
                {
                    "name": "intended_term",
                    "label": "Intended Start Term",
                    "type": "select",
                    "required": False,
                    "options": ["Fall 2027", "Spring 2028", "Summer 2028", "Exploring Options"],
                },
                {
                    "name": "email_consent",
                    "label": "I consent to receive event reminders and informational emails from Connected University.",
                    "type": "checkbox",
                    "required": True,
                },
            ],
        }
