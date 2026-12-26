"""Chat moderation service with deterministic safety baseline and optional AI layer.

Security model:
- Deterministic baseline checks ALWAYS execute first and cannot be bypassed by an LLM
  outage or missing API key.
- If `GEMINI_API_KEY` is configured in the environment, an optional secondary AI
  moderation check runs via the Gemini REST API. No API key is ever hardcoded or exposed.
- When no external AI provider is configured, only the deterministic baseline is active.
"""

import json
import logging
import re
from dataclasses import dataclass

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)

# Deterministic baseline patterns covering abusive, hateful, threatening, and harmful language.
_BLOCKED_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(
            r"\b(kill\s+yourself|kys|i\s+will\s+kill\s+you|murder\s+you|bomb\s+the|shoot\s+you|stab\s+you|die\s+you)\b",
            re.IGNORECASE,
        ),
        "Message contains threatening or violent language.",
    ),
    (
        re.compile(
            r"\b(fuck(?:ing|er|ed|s)?|shit(?:ty|head)?|bitch(?:es)?|asshole(?:s)?|bastard(?:s)?|motherfucker|dickhead|cunt|retard(?:ed)?|slut|whore)\b",
            re.IGNORECASE,
        ),
        "Message contains abusive or profane language.",
    ),
    (
        re.compile(
            r"\b(nigger|faggot|kike|chink|spic|go\s+back\s+to\s+your\s+country|subhuman)\b",
            re.IGNORECASE,
        ),
        "Message contains hateful or discriminatory language.",
    ),
    (
        re.compile(r"(.)\1{14,}"),
        "Message looks like repetitive spam.",
    ),
]


@dataclass
class ModerationResult:
    allowed: bool
    reason: str | None = None
    provider: str = "baseline"


def check_baseline_moderation(text: str) -> ModerationResult:
    """Deterministic safety filter that always runs regardless of AI availability."""
    normalized = " ".join(text.split())
    for pattern, reason in _BLOCKED_PATTERNS:
        if pattern.search(normalized):
            return ModerationResult(allowed=False, reason=reason, provider="baseline")
    return ModerationResult(allowed=True, reason=None, provider="baseline")


async def _check_gemini_moderation(text: str, api_key: str, model: str) -> ModerationResult | None:
    """Optional Gemini moderation check. Returns None on provider error so baseline remains active."""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    prompt = (
        "You are a strict live cricket chat moderator. "
        "Decide whether the user message is safe to post. "
        "Block hate speech, slurs, harassment, threats, violence, or abusive insults. "
        "Allow normal cricket banter and excitement (e.g. 'What a six!', 'Out!'). "
        'Respond ONLY with JSON: {"allowed": true/false, "reason": "short safe explanation or null"}.\n\n'
        f"Message: {json.dumps(text)}"
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.0, "maxOutputTokens": 80},
    }
    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            resp = await client.post(url, params={"key": api_key}, json=payload)
            resp.raise_for_status()
            data = resp.json()
            raw_text = (
                data.get("candidates", [{}])[0]
                .get("content", {})
                .get("parts", [{}])[0]
                .get("text", "")
                .strip()
            )
            cleaned = re.sub(r"^```(?:json)?|```$", "", raw_text, flags=re.MULTILINE).strip()
            parsed = json.loads(cleaned)
            allowed = bool(parsed.get("allowed", True))
            reason = parsed.get("reason") if not allowed else None
            return ModerationResult(
                allowed=allowed,
                reason=str(reason)[:160] if reason else "Message violated community guidelines.",
                provider="gemini",
            )
    except Exception:
        logger.warning("Optional AI moderation check unavailable; falling back to baseline filter.")
        return None


async def moderate_chat_message(text: str) -> ModerationResult:
    """Run deterministic baseline moderation first, then optional AI moderation if configured."""
    baseline = check_baseline_moderation(text)
    if not baseline.allowed:
        return baseline

    settings = get_settings()
    if settings.gemini_api_key:
        ai_result = await _check_gemini_moderation(
            text=text,
            api_key=settings.gemini_api_key,
            model=settings.gemini_moderation_model,
        )
        if ai_result is not None:
            return ai_result

    return baseline
