"""Asynchronous AI ball-by-ball commentary service with batching and 429 backoff.

Design guarantees:
- Never blocks ball persistence, scoring, or WebSocket `ball` delivery.
- Batches persisted deliveries (default: 6 balls or 15s max wait) into a single
  structured Gemini JSON request to drastically reduce API usage.
- Grounds every commentary line strictly in that individual ball's persisted data.
- Validates each returned commentary independently using `is_valid_commentary()`.
- Persists valid AI commentary directly onto the `balls` row (1:1 with ball_id)
  with `commentary_source = "ai"`, only if AI commentary has not already been persisted.
- Broadcasts individual `{"type": "commentary", ...}` WebSocket events in ascending
  `seq` order without interfering with ball sequence numbers or replay.
- Applies exponential backoff on HTTP 429 responses so exhausted quotas are never
  retried continuously.
- Logs only match ID, sequence info, exception class name, and HTTP status code —
  never API keys, URLs, query parameters, exception messages, or tracebacks.
"""

import asyncio
import json
import logging
import re
import time
from dataclasses import dataclass
from typing import Any

import httpx
from sqlalchemy import update
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.models.ball import Ball
from app.services.event_hub import MatchEventHub

logger = logging.getLogger(__name__)


def _ball_facts(ball_payload: dict[str, Any], score_context: dict[str, Any] | None = None) -> dict[str, Any]:
    """Extract strictly grounded, persisted facts for a single delivery."""
    over_number = int(ball_payload.get("over_number", 0))
    ball_number = int(ball_payload.get("ball_number", 1))
    facts: dict[str, Any] = {
        "seq": ball_payload.get("seq"),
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
    return facts


def _build_commentary_prompt(ball_payload: dict[str, Any], score_context: dict[str, Any] | None = None) -> str:
    """Build a tightly grounded prompt for a single delivery."""
    facts = _ball_facts(ball_payload, score_context)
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


def _build_batch_commentary_prompt(items: list[tuple[dict[str, Any], dict[str, Any] | None]]) -> str:
    """Build a single grounded prompt requesting one commentary sentence per delivery as JSON."""
    deliveries = [_ball_facts(ball_payload, score_context) for ball_payload, score_context in items]
    return (
        "You are a professional live cricket commentator. "
        "For EACH delivery in the JSON array below, write exactly ONE complete, concise, natural sentence "
        "of commentary grounded STRICTLY in that specific delivery's data.\n"
        "Strict rules:\n"
        "- Return ONLY a valid JSON array matching this exact schema:\n"
        '  [{"seq": <integer seq>, "commentary": "<one complete sentence>"}]\n'
        "- Include every input delivery exactly once, matching its exact `seq` integer.\n"
        "- Use ONLY facts from that ball's own JSON object; never mix facts across balls.\n"
        "- Refer to the over using current_over_number if mentioning the over number.\n"
        "- Do NOT invent player statistics, match history, venue details, fielding positions not implied, "
        "or future events.\n"
        "- Every commentary must end cleanly with a period, exclamation mark, or question mark.\n"
        "- Vary phrasing naturally across consecutive deliveries.\n"
        "- No markdown fences, no emojis, no extra keys.\n\n"
        f"Deliveries:\n{json.dumps(deliveries)}"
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


def _parse_batch_commentary_response(
    raw_text: str,
    expected_seqs: set[int],
    finish_reason: str | None = None,
) -> dict[int, str]:
    """Safely parse and independently validate per-ball commentary from a batch JSON response."""
    if finish_reason == "MAX_TOKENS" or not raw_text.strip():
        return {}

    cleaned_json = re.sub(r"^```(?:json)?|```$", "", raw_text.strip(), flags=re.MULTILINE).strip()
    try:
        parsed = json.loads(cleaned_json)
    except Exception:
        return {}

    if not isinstance(parsed, list):
        return {}

    results: dict[int, str] = {}
    for entry in parsed:
        if not isinstance(entry, dict):
            continue
        seq = entry.get("seq")
        commentary = entry.get("commentary")
        if not isinstance(seq, int) or isinstance(seq, bool):
            continue
        if seq not in expected_seqs or seq in results:
            continue
        if not isinstance(commentary, str):
            continue
        normalized = " ".join(commentary.replace('"', "").split())[:240]
        if is_valid_commentary(normalized, finish_reason=finish_reason):
            results[seq] = normalized
    return results


@dataclass
class BatchCallOutcome:
    """Result of a batched Gemini commentary request."""

    commentaries: dict[int, str]
    status_code: int | None = None
    retry_after_seconds: float | None = None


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
                    "Rejected incomplete AI commentary for match='%s' seq=%s (finish_reason=%s)",
                    ball_payload.get("match_id"),
                    ball_payload.get("seq"),
                    finish_reason,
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


def _parse_retry_after(header_value: str | None) -> float | None:
    if not header_value:
        return None
    try:
        seconds = float(header_value.strip())
        return seconds if seconds > 0 else None
    except ValueError:
        return None


async def call_gemini_commentary_batch(
    match_id: str,
    items: list[tuple[dict[str, Any], dict[str, Any] | None]],
    api_key: str,
    model: str,
) -> BatchCallOutcome:
    """Request structured JSON commentary for a batch of deliveries from Gemini."""
    if not items:
        return BatchCallOutcome(commentaries={})

    seqs = [int(ball["seq"]) for ball, _ in items if isinstance(ball.get("seq"), int)]
    expected_seqs = set(seqs)
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    prompt = _build_batch_commentary_prompt(items)
    max_tokens = min(256 * len(items), 2048)
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.65,
            "maxOutputTokens": max_tokens,
            "responseMimeType": "application/json",
        },
    }
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(url, params={"key": api_key}, json=payload)
            resp.raise_for_status()
            data = resp.json()
            candidate = (data.get("candidates") or [{}])[0]
            finish_reason = candidate.get("finishReason")
            parts = (candidate.get("content") or {}).get("parts") or []
            raw_text = " ".join(
                str(p.get("text", "")) for p in parts if not p.get("thought")
            ).strip()
            parsed = _parse_batch_commentary_response(
                raw_text=raw_text,
                expected_seqs=expected_seqs,
                finish_reason=finish_reason,
            )
            if not parsed:
                logger.warning(
                    "Rejected invalid batch AI commentary for match='%s' seqs=%s finish_reason=%s; keeping fallback commentary.",
                    match_id,
                    seqs,
                    finish_reason,
                )
            elif len(parsed) < len(expected_seqs):
                missing = sorted(expected_seqs - set(parsed.keys()))
                logger.warning(
                    "Partial batch AI commentary for match='%s' accepted=%s fallback_seqs=%s.",
                    match_id,
                    sorted(parsed.keys()),
                    missing,
                )
            return BatchCallOutcome(commentaries=parsed, status_code=resp.status_code)
    except Exception as exc:
        status_code = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
        retry_after = (
            _parse_retry_after(exc.response.headers.get("Retry-After"))
            if isinstance(exc, httpx.HTTPStatusError)
            else None
        )
        logger.warning(
            "Batch AI commentary generation failed for match='%s' seqs=%s exception=%s status_code=%s; keeping fallback commentary.",
            match_id,
            seqs,
            type(exc).__name__,
            status_code,
        )
        return BatchCallOutcome(
            commentaries={},
            status_code=status_code,
            retry_after_seconds=retry_after,
        )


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


def _existing_ai_ball_ids(session_factory: sessionmaker[Session], ball_ids: list[int]) -> set[int]:
    if not ball_ids:
        return set()
    with session_factory() as db:
        rows = (
            db.query(Ball.id)
            .filter(Ball.id.in_(ball_ids), Ball.commentary_source == "ai")
            .all()
        )
        return {int(row[0]) for row in rows}


async def generate_and_publish_commentary(
    session_factory: sessionmaker[Session],
    hub: MatchEventHub,
    ball_payload: dict[str, Any],
    score_context: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Single-ball helper preserved for backwards compatibility and focused tests."""
    settings = get_settings()
    if not settings.gemini_api_key:
        return None

    ball_id = ball_payload.get("id")
    match_id = ball_payload.get("match_id")
    if not isinstance(ball_id, int) or not isinstance(match_id, str):
        return None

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


@dataclass
class _QueuedDelivery:
    ball_payload: dict[str, Any]
    score_context: dict[str, Any] | None


class CommentaryBatcher:
    """Non-blocking per-match batcher with size/timer flush and 429 exponential backoff."""

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        hub: MatchEventHub,
        batch_size: int | None = None,
        max_wait_seconds: float | None = None,
        backoff_base_seconds: float | None = None,
        backoff_max_seconds: float | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._hub = hub
        self._batch_size_override = batch_size
        self._max_wait_override = max_wait_seconds
        self._backoff_base_override = backoff_base_seconds
        self._backoff_max_override = backoff_max_seconds

        self._buffers: dict[str, dict[int, _QueuedDelivery]] = {}
        self._seen_ball_ids: dict[str, set[int]] = {}
        self._timers: dict[str, asyncio.Task[None]] = {}
        self._flush_tasks: set[asyncio.Task[Any]] = set()
        self._locks: dict[str, asyncio.Lock] = {}

        # Per-match 429 exponential backoff state (monotonic clock)
        self._consecutive_429s: dict[str, int] = {}
        self._cooldown_until: dict[str, float] = {}
        self._closed = False

    def _batch_size(self) -> int:
        if self._batch_size_override is not None:
            return max(1, self._batch_size_override)
        return max(1, get_settings().gemini_commentary_batch_size)

    def _max_wait_seconds(self) -> float:
        if self._max_wait_override is not None:
            return max(0.01, self._max_wait_override)
        return max(0.01, get_settings().gemini_commentary_max_wait_seconds)

    def _backoff_base_seconds(self) -> float:
        if self._backoff_base_override is not None:
            return max(0.01, self._backoff_base_override)
        return max(0.01, get_settings().gemini_commentary_backoff_base_seconds)

    def _backoff_max_seconds(self) -> float:
        if self._backoff_max_override is not None:
            return max(0.01, self._backoff_max_override)
        return max(0.01, get_settings().gemini_commentary_backoff_max_seconds)

    def _lock_for(self, match_id: str) -> asyncio.Lock:
        lock = self._locks.get(match_id)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[match_id] = lock
        return lock

    def is_in_cooldown(self, match_id: str) -> bool:
        return time.monotonic() < self._cooldown_until.get(match_id, 0.0)

    def _record_429(self, match_id: str, retry_after_seconds: float | None = None) -> float:
        count = self._consecutive_429s.get(match_id, 0) + 1
        self._consecutive_429s[match_id] = count
        base = self._backoff_base_seconds()
        cap = self._backoff_max_seconds()
        delay = min(base * (2 ** (count - 1)), cap)
        if retry_after_seconds is not None:
            delay = min(max(delay, retry_after_seconds), cap)
        self._cooldown_until[match_id] = time.monotonic() + delay
        logger.warning(
            "AI commentary entering HTTP 429 cooldown for match='%s' delay=%.1fs consecutive=%d.",
            match_id,
            delay,
            count,
        )
        return delay

    def _clear_backoff(self, match_id: str) -> None:
        self._consecutive_429s.pop(match_id, None)
        self._cooldown_until.pop(match_id, None)

    def enqueue(
        self,
        ball_payload: dict[str, Any],
        score_context: dict[str, Any] | None = None,
    ) -> bool:
        """Immediately queue a persisted ball for batched AI commentary without blocking.

        Returns True if the ball was queued, False if skipped (missing key, closed, duplicate,
        or currently in HTTP 429 cooldown).
        """
        if self._closed:
            return False

        settings = get_settings()
        if not settings.gemini_api_key:
            return False

        ball_id = ball_payload.get("id")
        match_id = ball_payload.get("match_id")
        seq = ball_payload.get("seq")
        if not isinstance(ball_id, int) or not isinstance(match_id, str) or not isinstance(seq, int):
            return False

        # Never queue or retry continuously during HTTP 429 quota cooldown.
        if self.is_in_cooldown(match_id):
            return False

        seen = self._seen_ball_ids.setdefault(match_id, set())
        if ball_id in seen:
            return False
        seen.add(ball_id)

        buffer = self._buffers.setdefault(match_id, {})
        buffer[ball_id] = _QueuedDelivery(
            ball_payload=dict(ball_payload),
            score_context=dict(score_context) if score_context else None,
        )

        # Keep memory bounded if balls somehow arrive faster than flushes.
        if len(seen) > 2000:
            seen.clear()
            seen.update(buffer.keys())

        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return True

        if len(buffer) >= self._batch_size():
            self._cancel_timer(match_id)
            self._schedule_flush(loop, match_id)
        elif match_id not in self._timers or self._timers[match_id].done():
            self._timers[match_id] = loop.create_task(
                self._delayed_flush(match_id, self._max_wait_seconds()),
                name=f"krikbuzz-commentary-timer-{match_id}",
            )
        return True

    def _cancel_timer(self, match_id: str) -> None:
        timer = self._timers.pop(match_id, None)
        if timer is not None and not timer.done() and timer is not asyncio.current_task():
            timer.cancel()

    def _schedule_flush(self, loop: asyncio.AbstractEventLoop, match_id: str) -> None:
        task = loop.create_task(
            self.flush(match_id),
            name=f"krikbuzz-commentary-flush-{match_id}",
        )
        self._flush_tasks.add(task)
        task.add_done_callback(self._flush_tasks.discard)

    async def _delayed_flush(self, match_id: str, wait_seconds: float) -> None:
        try:
            await asyncio.sleep(wait_seconds)
            await self.flush(match_id)
        except asyncio.CancelledError:
            pass
        finally:
            current = asyncio.current_task()
            if self._timers.get(match_id) is current:
                self._timers.pop(match_id, None)

    async def flush(self, match_id: str) -> list[dict[str, Any]]:
        """Flush pending buffered deliveries for `match_id`, persist valid results, and broadcast."""
        async with self._lock_for(match_id):
            buffer = self._buffers.get(match_id)
            if not buffer:
                return []

            # Take up to one batch at a time in ascending seq order.
            ordered = sorted(
                buffer.items(),
                key=lambda pair: int(pair[1].ball_payload.get("seq", 0)),
            )
            batch_pairs = ordered[: self._batch_size()]
            for ball_id, _ in batch_pairs:
                buffer.pop(ball_id, None)

            if not buffer:
                self._cancel_timer(match_id)

            settings = get_settings()
            if not settings.gemini_api_key or self.is_in_cooldown(match_id):
                return []

            # Skip any balls that already have AI commentary persisted in DB.
            candidate_ids = [ball_id for ball_id, _ in batch_pairs]
            already_ai_ids = await asyncio.to_thread(
                _existing_ai_ball_ids,
                self._session_factory,
                candidate_ids,
            )
            pending_pairs = [
                (ball_id, entry) for ball_id, entry in batch_pairs if ball_id not in already_ai_ids
            ]
            if not pending_pairs:
                return []

            items = [(entry.ball_payload, entry.score_context) for _, entry in pending_pairs]
            outcome = await call_gemini_commentary_batch(
                match_id=match_id,
                items=items,
                api_key=settings.gemini_api_key,
                model=settings.gemini_model,
            )

            if outcome.status_code == 429:
                self._record_429(match_id, retry_after_seconds=outcome.retry_after_seconds)
                # Drop any remaining queued items so we do not retry continuously on quota exhaustion.
                buffer.clear()
                self._cancel_timer(match_id)
                return []

            if outcome.status_code == 200:
                self._clear_backoff(match_id)

            if not outcome.commentaries:
                return []

            published_events: list[dict[str, Any]] = []
            # Persist and broadcast in strictly ascending seq order.
            for ball_id, entry in pending_pairs:
                seq = int(entry.ball_payload["seq"])
                commentary = outcome.commentaries.get(seq)
                if not commentary:
                    continue

                updated = await asyncio.to_thread(
                    _persist_ai_commentary_if_absent,
                    self._session_factory,
                    ball_id,
                    commentary,
                )
                if not updated:
                    continue

                event = {
                    "type": "commentary",
                    "ball_id": ball_id,
                    "match_id": match_id,
                    "seq": seq,
                    "innings": entry.ball_payload.get("innings"),
                    "over_number": entry.ball_payload.get("over_number"),
                    "ball_number": entry.ball_payload.get("ball_number"),
                    "commentary": commentary,
                    "commentary_source": "ai",
                }
                await self._hub.publish(match_id, event)
                published_events.append(event)

            return published_events

    async def shutdown(self, flush_pending: bool = False) -> None:
        """Stop timers cleanly and wait for in-flight flush tasks during server shutdown."""
        self._closed = True
        timers = list(self._timers.values())
        self._timers.clear()
        for timer in timers:
            timer.cancel()
        for timer in timers:
            try:
                await timer
            except asyncio.CancelledError:
                pass

        if flush_pending:
            for match_id in list(self._buffers.keys()):
                if self._buffers.get(match_id):
                    await self.flush(match_id)

        pending_flushes = list(self._flush_tasks)
        self._flush_tasks.clear()
        for task in pending_flushes:
            try:
                await task
            except Exception:
                pass

        self._buffers.clear()
