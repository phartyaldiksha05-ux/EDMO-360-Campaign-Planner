"""Server-side content validation engine enforcing Module 4 compliance rules."""

from __future__ import annotations

import re
from typing import Any

from app.models.asset import AssetType

GOOGLE_HEADLINE_MAX = 30
GOOGLE_DESCRIPTION_MAX = 90

# Curated case-insensitive patterns targeting admission or outcome guarantees
# while avoiding false positives on normal phrases like "career outcomes".
GUARANTEE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "guaranteed admission/acceptance",
        re.compile(
            r"\b(?:guarantee(?:d|s)?|assured?|definite(?:ly)?|certain|automatic)\s+(?:your\s+)?(?:admission|admittance|acceptance|enrollment|seat)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "guaranteed admission phrase order",
        re.compile(
            r"\b(?:admission|acceptance|enrollment|seat)\s+(?:is\s+)?(?:guaranteed|assured|certain)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "promise of admission/outcome",
        re.compile(
            r"\bpromise(?:s|d)?\s+(?:you\s+)?(?:a\s+)?(?:admission|acceptance|seat|job|placement|career|scholarship|outcome|offer)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "guaranteed job/placement/outcome",
        re.compile(
            r"\bguarantee(?:d|s)?\s+(?:you\s+)?(?:a\s+)?(?:job|jobs|placement|career|employment|outcome|outcomes|salary|raise|scholarship|degree|success)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "100% placement/admission claim",
        re.compile(
            r"\b100\s*%\s*(?:job\s+)?(?:placement|employment|admission|acceptance|guaranteed|success|hired)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "guaranteed to be admitted/hired",
        re.compile(
            r"\b(?:guaranteed|assured|will\s+definitely|will\s+certainly)\s+(?:to\s+)?(?:be\s+)?(?:admitted|accepted|enrolled|hired|placed)\b",
            re.IGNORECASE,
        ),
    ),
)


def _iter_text_fields(obj: Any, prefix: str = "") -> list[tuple[str, str]]:
    """Flatten nested JSON strings into (field_path, text) pairs for compliance scanning."""
    pairs: list[tuple[str, str]] = []
    if isinstance(obj, str):
        pairs.append((prefix or "content", obj))
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            pairs.extend(_iter_text_fields(item, f"{prefix}[{idx}]"))
    elif isinstance(obj, dict):
        for key, value in obj.items():
            # Skip non-copy metadata keys
            if key in {"format", "type", "required", "name"}:
                continue
            child_prefix = f"{prefix}.{key}" if prefix else str(key)
            pairs.extend(_iter_text_fields(value, child_prefix))
    return pairs


def _check_promise_language(content: dict[str, Any]) -> list[dict[str, str]]:
    errors: list[dict[str, str]] = []
    for field_path, text in _iter_text_fields(content):
        if not text.strip():
            continue
        for label, pattern in GUARANTEE_PATTERNS:
            match = pattern.search(text)
            if match:
                errors.append(
                    {
                        "field": field_path,
                        "rule": "no_guaranteed_outcomes",
                        "message": (
                            f"Field '{field_path}' contains prohibited {label} language: "
                            f"\"{match.group(0)}\". Remove admission or outcome guarantees before approving."
                        ),
                    }
                )
    return errors


def _check_google_search_limits(content: dict[str, Any]) -> list[dict[str, str]]:
    errors: list[dict[str, str]] = []
    headlines = content.get("headlines")
    if not isinstance(headlines, list) or not headlines:
        errors.append(
            {
                "field": "headlines",
                "rule": "google_headline_required",
                "message": "Google Search ad copy must include at least one headline.",
            }
        )
    else:
        for idx, raw in enumerate(headlines):
            text = str(raw or "").strip()
            if not text:
                errors.append(
                    {
                        "field": f"headlines[{idx}]",
                        "rule": "google_headline_required",
                        "message": f"Google Search headline #{idx + 1} cannot be empty.",
                    }
                )
            elif len(text) > GOOGLE_HEADLINE_MAX:
                errors.append(
                    {
                        "field": f"headlines[{idx}]",
                        "rule": "google_headline_limit",
                        "message": (
                            f"Google Search headline #{idx + 1} is {len(text)} characters "
                            f"(maximum allowed is {GOOGLE_HEADLINE_MAX})."
                        ),
                    }
                )

    descriptions = content.get("descriptions")
    if not isinstance(descriptions, list) or not descriptions:
        errors.append(
            {
                "field": "descriptions",
                "rule": "google_description_required",
                "message": "Google Search ad copy must include at least one description.",
            }
        )
    else:
        for idx, raw in enumerate(descriptions):
            text = str(raw or "").strip()
            if not text:
                errors.append(
                    {
                        "field": f"descriptions[{idx}]",
                        "rule": "google_description_required",
                        "message": f"Google Search description #{idx + 1} cannot be empty.",
                    }
                )
            elif len(text) > GOOGLE_DESCRIPTION_MAX:
                errors.append(
                    {
                        "field": f"descriptions[{idx}]",
                        "rule": "google_description_limit",
                        "message": (
                            f"Google Search description #{idx + 1} is {len(text)} characters "
                            f"(maximum allowed is {GOOGLE_DESCRIPTION_MAX})."
                        ),
                    }
                )
    return errors


def _has_email_consent_field(fields: Any) -> bool:
    if not isinstance(fields, list):
        return False
    for item in fields:
        if not isinstance(item, dict):
            continue
        ftype = str(item.get("type", "")).strip().lower()
        name = str(item.get("name", "")).strip().lower()
        label = str(item.get("label", "")).strip().lower()
        if ftype not in {"checkbox", "consent"} or not label:
            continue
        name_matches = any(tok in name for tok in ("email_consent", "consent", "opt_in", "optin"))
        label_matches = (
            any(tok in label for tok in ("email", "emails", "communication", "updates", "reminders"))
            and any(tok in label for tok in ("consent", "agree", "opt in", "opt-in", "permission", "receive"))
        )
        if name_matches or label_matches:
            return True
    return False


def validate_asset_content(
    *,
    asset_type: AssetType | str,
    channel: str | None,
    content: dict[str, Any],
) -> tuple[bool, list[dict[str, str]]]:
    """Run all server-side compliance rules and return (passed, structured_errors)."""
    errors: list[dict[str, str]] = []
    type_val = asset_type.value if isinstance(asset_type, AssetType) else str(asset_type)

    if not isinstance(content, dict):
        return False, [
            {
                "field": "content_json",
                "rule": "invalid_content",
                "message": "Asset content must be a valid structured object.",
            }
        ]

    if type_val == AssetType.AD_COPY.value and channel == "Google Search":
        errors.extend(_check_google_search_limits(content))

    if type_val == AssetType.REGISTRATION_FORM.value:
        if not _has_email_consent_field(content.get("fields")):
            errors.append(
                {
                    "field": "fields",
                    "rule": "email_consent_required",
                    "message": (
                        "Registration form must include an email-consent checkbox field "
                        "(for example, 'I consent to receive event reminders and emails...')."
                    ),
                }
            )

    errors.extend(_check_promise_language(content))
    return (len(errors) == 0), errors
