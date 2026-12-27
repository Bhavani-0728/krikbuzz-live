"""Asynchronous AI ball-by-ball commentary service.

Design guarantees:
- Never blocks ball persistence, scoring, or WebSocket `ball` delivery.
- Uses ONLY structured, persisted delivery data and current match score facts.
- Persists AI commentary directly onto the `balls` row (1:1 with ball_id / unique match+seq)
  with `commentary_source = "ai"`, only if AI commentary has not already been persisted.
- Broadcasts a separate `{"type": "commentary", ...}` WebSocket event that does NOT
  advance or interfere with ball sequence numbers or replay.
- Handles missing API keys, timeouts, and provider errors gracefully without stopping
  the simulator.
"""

import asyncio
import json
import logging
from typing import Any

import httpx
from sqlalchemy import update
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.models.ball import Ball
from app.services.event_hub import MatchEventHub

logger = logging.getLogger(__name__)


def _build_commentary_prompt(ball_payload: dict[str, Any], score_context: dict[str, Any] | None = None) -> str:
    """Build a tightly grounded prompt using ONLY persisted delivery facts."""
    over_number = int(ball_payload.get("over_number", 0))
    ball_number = int(ball_payload.get("ball_number", 1))
    facts = {
        "innings": ball_payload.get("innings"),
        "over_display": f"{over_number}.{ball_number}",
        "current_over_number": over_number + 1,
        "batter": ball_payload.get("batter") or "Batter",
        "bowler": ball_payload.get("bowler") or "Bowler",
        "runs_off_bat": ball_payload.get("runs", 0),
        "extras": ball_payload.get("extras", 0),
        "extra_type": ball_payload.get("extra_type"),
        "total_runs_added": ball_payload.get("total_runs", 0),
        "is_legal": ball_payload.get("is_legal", True),
        "is_wicket": ball_payload.get("is_wicket", False),
        "wicket_info": ball_payload.get("wickets"),
    }
    if score_context:
        facts["score_after_ball"] = score_context

    return (
        "You are a professional live cricket commentator. "
        "Write exactly ONE complete, concise, natural sentence of commentary for this single delivery. "
        "Strict rules:\n"
        "- Use ONLY the facts provided in the JSON below.\n"
        "- Refer to the over using current_over_number if mentioning the over number.\n"
        "- Do NOT invent player statistics, match history, venue details, fielding positions not implied, "
        "or future events.\n"
        "- End cleanly with a period, exclamation mark, or question mark.\n"
        "- Vary phrasing naturally; avoid robotic templates.\n"
        "- Output plain text only (no quotes, no markdown, no emojis).\n\n"
        f"Delivery facts:\n{json.dumps(facts)}"
    )


def is_valid_commentary(text: str, finish_reason: str | None = None) -> bool:
    """Reject empty, truncated, or obviously incomplete AI commentary strings."""
    if finish_reason == "MAX_TOKENS":
        return False
    cleaned = text.strip()
    if len(cleaned) < 18:
        return False
    if len(cleaned.split()) < 4:
        return False
    if cleaned[-1] not in ".!?":
        return False
    return True


async def call_gemini_commentary(
    ball_payload: dict[str, Any],
    api_key: str,
    model: str,
    score_context: dict[str, Any] | None = None,
) -> str | None:
    """Request one concise, complete commentary sentence from Gemini. Returns None on failure."""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    prompt = _build_commentary_prompt(ball_payload, score_context)
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.65,
            "maxOutputTokens": 256,
        },
    }
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.post(url, params={"key": api_key}, json=payload)
            resp.raise_for_status()
            data = resp.json()
            candidate = (data.get("candidates") or [{}])[0]
            finish_reason = candidate.get("finishReason")
            parts = (candidate.get("content") or {}).get("parts") or []
            raw_text = " ".join(
                str(p.get("text", "")) for p in parts if not p.get("thought")
            ).strip()
            cleaned = " ".join(raw_text.replace('"', "").split())[:240]
            if not is_valid_commentary(cleaned, finish_reason=finish_reason):
                logger.warning(
                    "Rejected incomplete AI commentary for match='%s' seq=%s (finish_reason=%s): %r",
                    ball_payload.get("match_id"),
                    ball_payload.get("seq"),
                    finish_reason,
                    cleaned[:80],
                )
                return None
            return cleaned
    except Exception as exc:
        status_code = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
        logger.warning(
            "AI commentary generation failed for match='%s' seq=%s exception=%s status_code=%s; keeping fallback commentary.",
            ball_payload.get("match_id"),
            ball_payload.get("seq"),
            type(exc).__name__,
            status_code,
        )
        return None


def _persist_ai_commentary_if_absent(
    session_factory: sessionmaker[Session],
    ball_id: int,
    commentary: str,
) -> bool:
    """Atomically store AI commentary only if this ball does not already have AI commentary."""
    with session_factory() as db:
        result = db.execute(
            update(Ball)
            .where(
                Ball.id == ball_id,
                (Ball.commentary_source.is_(None)) | (Ball.commentary_source != "ai"),
            )
            .values(commentary=commentary, commentary_source="ai")
        )
        db.commit()
        return bool(result.rowcount and result.rowcount > 0)


def _ball_has_ai_commentary(session_factory: sessionmaker[Session], ball_id: int) -> bool:
    with session_factory() as db:
        source = db.query(Ball.commentary_source).filter(Ball.id == ball_id).scalar()
        return source == "ai"


async def generate_and_publish_commentary(
    session_factory: sessionmaker[Session],
    hub: MatchEventHub,
    ball_payload: dict[str, Any],
    score_context: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Generate AI commentary for a persisted ball, persist it idempotently, and broadcast.

    Returns the broadcast payload if AI commentary was generated and persisted, else None.
    """
    settings = get_settings()
    if not settings.gemini_api_key:
        # AI provider not configured; leave deterministic fallback intact honestly.
        return None

    ball_id = ball_payload.get("id")
    match_id = ball_payload.get("match_id")
    if not isinstance(ball_id, int) or not isinstance(match_id, str):
        return None

    # Prevent duplicate external AI calls if this ball already has AI commentary.
    already_done = await asyncio.to_thread(_ball_has_ai_commentary, session_factory, ball_id)
    if already_done:
        return None

    commentary = await call_gemini_commentary(
        ball_payload=ball_payload,
        api_key=settings.gemini_api_key,
        model=settings.gemini_model,
        score_context=score_context,
    )
    if not commentary:
        return None

    updated = await asyncio.to_thread(
        _persist_ai_commentary_if_absent,
        session_factory,
        ball_id,
        commentary,
    )
    if not updated:
        return None

    event = {
        "type": "commentary",
        "ball_id": ball_id,
        "match_id": match_id,
        "seq": ball_payload.get("seq"),
        "innings": ball_payload.get("innings"),
        "over_number": ball_payload.get("over_number"),
        "ball_number": ball_payload.get("ball_number"),
        "commentary": commentary,
        "commentary_source": "ai",
    }
    await hub.publish(match_id, event)
    return event
