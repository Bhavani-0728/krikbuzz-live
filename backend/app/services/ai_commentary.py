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
    facts = {
        "innings": ball_payload.get("innings"),
        "over": f"{int(ball_payload.get('over_number', 0))}.{int(ball_payload.get('ball_number', 1))}",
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
        "Write exactly ONE concise, natural, vivid sentence of commentary for this single delivery. "
        "Strict rules:\n"
        "- Use ONLY the facts provided in the JSON below.\n"
        "- Do NOT invent player statistics, match history, venue details, fielding positions not implied, "
        "or future events.\n"
        "- Vary phrasing naturally; avoid robotic templates.\n"
        "- Output plain text only (no quotes, no markdown, no emojis).\n\n"
        f"Delivery facts:\n{json.dumps(facts)}"
    )


async def call_gemini_commentary(
    ball_payload: dict[str, Any],
    api_key: str,
    model: str,
    score_context: dict[str, Any] | None = None,
) -> str | None:
    """Request one concise commentary sentence from Gemini. Returns None on failure."""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    prompt = _build_commentary_prompt(ball_payload, score_context)
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.65, "maxOutputTokens": 60},
    }
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            resp = await client.post(url, params={"key": api_key}, json=payload)
            resp.raise_for_status()
            data = resp.json()
            text = (
                data.get("candidates", [{}])[0]
                .get("content", {})
                .get("parts", [{}])[0]
                .get("text", "")
                .strip()
            )
            if not text:
                return None
            # Keep commentary single-line and bounded.
            cleaned = " ".join(text.replace('"', "").split())
            return cleaned[:240] if cleaned else None
    except Exception:
        logger.warning(
            "AI commentary generation failed for match='%s' seq=%s; keeping fallback commentary.",
            ball_payload.get("match_id"),
            ball_payload.get("seq"),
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
