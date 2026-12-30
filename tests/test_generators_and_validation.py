"""Tests for text generation interface (template + optional LLM fallback) and content validation."""

from __future__ import annotations

from app.models.asset import AssetType
from app.models.campaign import CampaignRecommendation
from app.models.event_brief import EventBrief
from app.services.generators.llm_generator import LLMContentGenerator, get_content_generator
from app.services.generators.template_generator import TemplateContentGenerator
from app.services.validation_service import validate_asset_content


def _sample_brief() -> EventBrief:
    return EventBrief(
        id=1,
        event_type="Info Session",
        program="M.S. in Data Science",
        title="Fall 2027 M.S. Data Science Virtual Info Session",
        event_date="2027-02-20",
        event_time="18:00",
        target_audience="Working STEM professionals exploring graduate degrees",
        registration_goal=150,
        paid_budget=4500.0,
        created_by_id=1,
    )


def _sample_campaign(channel: str) -> CampaignRecommendation:
    return CampaignRecommendation(
        id=10,
        event_brief_id=1,
        campaign_name=f"M.S. Data Science - {channel}",
        channel=channel,
        target_audience="Working STEM professionals",
        rationale="Reaches target audience.",
        is_paid=channel not in {"Organic Social Media", "Email Marketing"},
        is_selected=True,
        cost_per_registration=45.0,
        budget=1000.0,
        estimated_registrations=22.2,
    )


def test_template_generator_outputs_compliant_assets_and_variants() -> None:
    gen = TemplateContentGenerator()
    brief = _sample_brief()

    g0 = gen.generate_ad_copy(brief, _sample_campaign("Google Search"), variant=0)
    g1 = gen.generate_ad_copy(brief, _sample_campaign("Google Search"), variant=1)
    assert g0 != g1
    passed, errs = validate_asset_content(asset_type=AssetType.AD_COPY, channel="Google Search", content=g0)
    assert passed is True, errs

    lp = gen.generate_landing_page(brief, variant=0)
    lp_ok, lp_errs = validate_asset_content(asset_type=AssetType.LANDING_PAGE, channel=None, content=lp)
    assert lp_ok is True, lp_errs

    form = gen.generate_registration_form(brief, variant=0)
    form_ok, form_errs = validate_asset_content(asset_type=AssetType.REGISTRATION_FORM, channel=None, content=form)
    assert form_ok is True, form_errs


def test_llm_generator_falls_back_cleanly_without_api_key(monkeypatch) -> None:
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "template")
    from app.config import get_settings

    get_settings.cache_clear()
    try:
        default_gen = get_content_generator()
        assert isinstance(default_gen, TemplateContentGenerator)

        llm_gen = LLMContentGenerator()
        content = llm_gen.generate_ad_copy(_sample_brief(), _sample_campaign("Meta Ads"), variant=0)
        assert llm_gen.last_used_generator == "template"
        assert "headline" in content and "primary_text" in content
    finally:
        get_settings.cache_clear()


def test_google_search_headline_and_description_limits() -> None:
    # Headline > 30 characters must fail
    bad_headline = {
        "format": "google_search",
        "headlines": ["This Headline Is Definitely Way Too Long For Google"],
        "descriptions": ["Short compliant description for Connected University."],
    }
    ok, errs = validate_asset_content(asset_type=AssetType.AD_COPY, channel="Google Search", content=bad_headline)
    assert ok is False
    assert any(e["rule"] == "google_headline_limit" for e in errs)

    # Description > 90 characters must fail
    bad_desc = {
        "format": "google_search",
        "headlines": ["Join Live Info Session"],
        "descriptions": [
            "This Google Search description deliberately exceeds ninety characters so the validator rejects approval right away."
        ],
    }
    ok2, errs2 = validate_asset_content(asset_type=AssetType.AD_COPY, channel="Google Search", content=bad_desc)
    assert ok2 is False
    assert any(e["rule"] == "google_description_limit" for e in errs2)

    # Exact boundaries (30 and 90 chars) must pass
    boundary = {
        "format": "google_search",
        "headlines": ["A" * 30],
        "descriptions": ["B" * 90],
    }
    ok3, errs3 = validate_asset_content(asset_type=AssetType.AD_COPY, channel="Google Search", content=boundary)
    assert ok3 is True, errs3


def test_admission_and_outcome_promise_detection() -> None:
    prohibited_samples = [
        "Apply today for guaranteed admission to our Fall cohort.",
        "Our program offers 100% placement after graduation.",
        "We promise you a job within six months.",
        "Attend and you will definitely be admitted.",
    ]
    for sample in prohibited_samples:
        ok, errs = validate_asset_content(
            asset_type=AssetType.LANDING_PAGE,
            channel=None,
            content={"hero_headline": "Info Session", "overview": sample},
        )
        assert ok is False, f"Expected block for: {sample}"
        assert any(e["rule"] == "no_guaranteed_outcomes" for e in errs)

    # Benign academic wording must NOT trigger false positives
    benign = {
        "hero_headline": "Meet Admissions Advisors",
        "overview": "Explore career outcomes, faculty mentorship, and flexible study options.",
    }
    ok_b, errs_b = validate_asset_content(asset_type=AssetType.LANDING_PAGE, channel=None, content=benign)
    assert ok_b is True, errs_b


def test_registration_form_requires_email_consent_field() -> None:
    missing_consent = {
        "form_title": "Event Registration",
        "fields": [
            {"name": "full_name", "label": "Full Name", "type": "text", "required": True},
            {"name": "email", "label": "Email Address", "type": "email", "required": True},
        ],
    }
    ok, errs = validate_asset_content(
        asset_type=AssetType.REGISTRATION_FORM,
        channel=None,
        content=missing_consent,
    )
    assert ok is False
    assert any(e["rule"] == "email_consent_required" for e in errs)

    with_consent = {
        "form_title": "Event Registration",
        "fields": [
            {"name": "full_name", "label": "Full Name", "type": "text", "required": True},
            {
                "name": "email_consent",
                "label": "I consent to receive event reminder emails from Connected University.",
                "type": "checkbox",
                "required": True,
            },
        ],
    }
    ok2, errs2 = validate_asset_content(
        asset_type=AssetType.REGISTRATION_FORM,
        channel=None,
        content=with_consent,
    )
    assert ok2 is True, errs2
