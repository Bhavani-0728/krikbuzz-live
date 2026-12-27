"""Comprehensive tests for CommentaryBatcher batching, validation, backoff, and shutdown."""

import asyncio
from pathlib import Path

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.core.database import Base
from app.models import Ball, Match, MatchStatus
from app.services import ai_commentary
from app.services.ai_commentary import (
    BatchCallOutcome,
    CommentaryBatcher,
    _parse_batch_commentary_response,
)
from app.services.event_hub import MatchEventHub


@pytest.fixture()
def ai_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-never-logged-1234567890")
    monkeypatch.setenv("GEMINI_COMMENTARY_BATCH_SIZE", "6")
    monkeypatch.setenv("GEMINI_COMMENTARY_MAX_WAIT_SECONDS", "15")
    monkeypatch.setenv("GEMINI_COMMENTARY_BACKOFF_BASE_SECONDS", "15")
    monkeypatch.setenv("GEMINI_COMMENTARY_BACKOFF_MAX_SECONDS", "300")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture()
def db_factory(tmp_path: Path):
    db_path = tmp_path / "batcher_test.db"
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    with factory() as db:
        db.add(
            Match(
                id="demo",
                title="Demo T20",
                team_a="Emerald XI",
                team_b="Harbor Strikers",
                batting_team="Emerald XI",
                bowling_team="Harbor Strikers",
                status=MatchStatus.LIVE.value,
                current_innings=1,
                total_overs=20,
                is_simulated=True,
                metadata_json={"cycle": 1, "cycle_start_seq": 1},
            )
        )
        for seq in range(1, 9):
            db.add(
                Ball(
                    match_id="demo",
                    innings=1,
                    over_number=(seq - 1) // 6,
                    ball_number=((seq - 1) % 6) + 1,
                    seq=seq,
                    batter=f"Batter {seq}",
                    bowler="Bowler A",
                    runs=1,
                    extras=0,
                    total_runs=1,
                    is_legal=True,
                    is_wicket=False,
                    commentary=f"Fallback commentary for ball {seq}.",
                    commentary_source="fallback",
                )
            )
        db.commit()

    try:
        yield factory
    finally:
        engine.dispose()


def _load_ball_payloads(factory, count: int) -> list[dict]:
    with factory() as db:
        balls = (
            db.execute(select(Ball).where(Ball.match_id == "demo").order_by(Ball.seq.asc()).limit(count))
            .scalars()
            .all()
        )
        return [
            {
                "id": b.id,
                "match_id": b.match_id,
                "seq": b.seq,
                "innings": b.innings,
                "over_number": b.over_number,
                "ball_number": b.ball_number,
                "batter": b.batter,
                "bowler": b.bowler,
                "runs": b.runs,
                "extras": b.extras,
                "extra_type": b.extra_type,
                "total_runs": b.total_runs,
                "is_legal": b.is_legal,
                "is_wicket": b.is_wicket,
                "wickets": b.wicket_info,
            }
            for b in balls
        ]


def test_parse_batch_response_handles_invalid_json_and_partial_results() -> None:
    expected = {1, 2, 3}
    # Invalid JSON / empty / wrong shape
    assert _parse_batch_commentary_response("", expected) == {}
    assert _parse_batch_commentary_response("not json at all", expected) == {}
    assert _parse_batch_commentary_response('{"seq": 1, "commentary": "Valid sentence here."}', expected) == {}
    assert (
        _parse_batch_commentary_response(
            '[{"seq": 1, "commentary": "Valid sentence for ball one."}]',
            expected,
            finish_reason="MAX_TOKENS",
        )
        == {}
    )

    # Partial / duplicate / unknown seq / truncated commentary
    mixed = """
    ```json
    [
      {"seq": 1, "commentary": "Batter 1 pushes this neatly for a single."},
      {"seq": 1, "commentary": "Duplicate seq should be ignored completely."},
      {"seq": 2, "commentary": "Short"},
      {"seq": 3, "commentary": "Batter 3 drives cleanly through the gap for a run."},
      {"seq": 99, "commentary": "Unknown seq should be ignored completely."}
    ]
    ```
    """
    parsed = _parse_batch_commentary_response(mixed, expected, finish_reason="STOP")
    assert set(parsed.keys()) == {1, 3}
    assert parsed[1].startswith("Batter 1")
    assert parsed[3].startswith("Batter 3")


def test_batch_flushes_at_batch_size_in_ascending_seq_order_and_persists(
    monkeypatch: pytest.MonkeyPatch, db_factory, ai_env
) -> None:
    hub = MatchEventHub()
    batcher = CommentaryBatcher(db_factory, hub, batch_size=6, max_wait_seconds=10.0)
    payloads = _load_ball_payloads(db_factory, 6)
    seen_batches: list[list[int]] = []

    async def fake_batch_call(match_id, items, api_key, model):
        seqs = [b["seq"] for b, _ in items]
        seen_batches.append(seqs)
        # Return out of order to prove events are still broadcast in ascending seq order.
        return BatchCallOutcome(
            commentaries={
                seq: f"AI commentary line for delivery number {seq} completed cleanly."
                for seq in reversed(seqs)
            },
            status_code=200,
        )

    monkeypatch.setattr(ai_commentary, "call_gemini_commentary_batch", fake_batch_call)

    async def _run():
        sub = await hub.subscribe("demo")
        for p in payloads:
            assert batcher.enqueue(p) is True

        # Wait briefly for auto-flush triggered at batch_size=6.
        events = []
        for _ in range(6):
            events.append(await asyncio.wait_for(sub.queue.get(), timeout=2.0))
        await hub.unsubscribe(sub)
        await batcher.shutdown()
        return events

    events = asyncio.run(_run())
    assert seen_batches == [[1, 2, 3, 4, 5, 6]]
    assert [e["type"] for e in events] == ["commentary"] * 6
    assert [e["seq"] for e in events] == [1, 2, 3, 4, 5, 6]
    assert all(e["commentary_source"] == "ai" for e in events)

    with db_factory() as db:
        rows = db.execute(select(Ball).where(Ball.seq <= 6).order_by(Ball.seq.asc())).scalars().all()
        assert all(r.commentary_source == "ai" for r in rows)
        for r in rows:
            assert f"delivery number {r.seq}" in (r.commentary or "")


def test_batch_flushes_after_max_wait_seconds(
    monkeypatch: pytest.MonkeyPatch, db_factory, ai_env
) -> None:
    hub = MatchEventHub()
    batcher = CommentaryBatcher(db_factory, hub, batch_size=6, max_wait_seconds=0.12)
    payloads = _load_ball_payloads(db_factory, 2)
    calls = 0

    async def fake_batch_call(match_id, items, api_key, model):
        nonlocal calls
        calls += 1
        return BatchCallOutcome(
            commentaries={
                b["seq"]: f"Timed flush AI commentary for delivery {b['seq']}."
                for b, _ in items
            },
            status_code=200,
        )

    monkeypatch.setattr(ai_commentary, "call_gemini_commentary_batch", fake_batch_call)

    async def _run():
        sub = await hub.subscribe("demo")
        assert batcher.enqueue(payloads[0]) is True
        assert batcher.enqueue(payloads[1]) is True
        e1 = await asyncio.wait_for(sub.queue.get(), timeout=2.0)
        e2 = await asyncio.wait_for(sub.queue.get(), timeout=2.0)
        await hub.unsubscribe(sub)
        await batcher.shutdown()
        return e1, e2

    e1, e2 = asyncio.run(_run())
    assert calls == 1
    assert [e1["seq"], e2["seq"]] == [1, 2]


def test_partial_response_keeps_fallback_for_missing_balls(
    monkeypatch: pytest.MonkeyPatch, db_factory, ai_env
) -> None:
    hub = MatchEventHub()
    batcher = CommentaryBatcher(db_factory, hub, batch_size=3, max_wait_seconds=5.0)
    payloads = _load_ball_payloads(db_factory, 3)

    async def partial_call(match_id, items, api_key, model):
        return BatchCallOutcome(
            commentaries={
                1: "Only delivery one received a valid AI sentence.",
                3: "Delivery three also received a valid AI sentence.",
            },
            status_code=200,
        )

    monkeypatch.setattr(ai_commentary, "call_gemini_commentary_batch", partial_call)

    async def _run():
        for p in payloads:
            batcher.enqueue(p)
        published = await batcher.flush("demo")
        await batcher.shutdown()
        return published

    published = asyncio.run(_run())
    assert [e["seq"] for e in published] == [1, 3]

    with db_factory() as db:
        b1, b2, b3 = db.execute(select(Ball).where(Ball.seq <= 3).order_by(Ball.seq.asc())).scalars().all()
        assert b1.commentary_source == "ai"
        assert b2.commentary_source == "fallback"
        assert b2.commentary == "Fallback commentary for ball 2."
        assert b3.commentary_source == "ai"


def test_duplicate_balls_prevented_in_queue_and_persistence(
    monkeypatch: pytest.MonkeyPatch, db_factory, ai_env
) -> None:
    hub = MatchEventHub()
    batcher = CommentaryBatcher(db_factory, hub, batch_size=6, max_wait_seconds=5.0)
    payloads = _load_ball_payloads(db_factory, 2)
    seen_seqs: list[int] = []

    async def fake_batch_call(match_id, items, api_key, model):
        seen_seqs.extend(b["seq"] for b, _ in items)
        return BatchCallOutcome(
            commentaries={
                b["seq"]: f"Unique AI commentary for delivery number {b['seq']}."
                for b, _ in items
            },
            status_code=200,
        )

    monkeypatch.setattr(ai_commentary, "call_gemini_commentary_batch", fake_batch_call)

    async def _run():
        assert batcher.enqueue(payloads[0]) is True
        assert batcher.enqueue(payloads[0]) is False  # Duplicate rejected immediately
        assert batcher.enqueue(payloads[1]) is True
        first_flush = await batcher.flush("demo")

        # Even from a fresh batcher instance, already-persisted AI ball must not be called again.
        fresh_batcher = CommentaryBatcher(db_factory, hub, batch_size=6, max_wait_seconds=5.0)
        assert fresh_batcher.enqueue(payloads[0]) is True
        second_flush = await fresh_batcher.flush("demo")
        await batcher.shutdown()
        await fresh_batcher.shutdown()
        return first_flush, second_flush

    first_flush, second_flush = asyncio.run(_run())
    assert seen_seqs == [1, 2]
    assert [e["seq"] for e in first_flush] == [1, 2]
    assert second_flush == []


def test_http_429_triggers_exponential_backoff_and_stops_retrying(
    monkeypatch: pytest.MonkeyPatch, db_factory, ai_env
) -> None:
    hub = MatchEventHub()
    batcher = CommentaryBatcher(
        db_factory,
        hub,
        batch_size=2,
        max_wait_seconds=5.0,
        backoff_base_seconds=15.0,
        backoff_max_seconds=60.0,
    )
    payloads = _load_ball_payloads(db_factory, 4)
    call_count = 0

    async def quota_exhausted_call(match_id, items, api_key, model):
        nonlocal call_count
        call_count += 1
        return BatchCallOutcome(commentaries={}, status_code=429, retry_after_seconds=20.0)

    monkeypatch.setattr(ai_commentary, "call_gemini_commentary_batch", quota_exhausted_call)

    async def _run():
        assert batcher.enqueue(payloads[0]) is True
        assert batcher.enqueue(payloads[1]) is True
        res = await batcher.flush("demo")
        assert res == []
        assert batcher.is_in_cooldown("demo") is True

        # Subsequent balls during cooldown MUST be skipped without calling Gemini again.
        assert batcher.enqueue(payloads[2]) is False
        assert batcher.enqueue(payloads[3]) is False
        await batcher.shutdown()

    asyncio.run(_run())
    assert call_count == 1

    # Verify fallback commentary remains intact for all balls.
    with db_factory() as db:
        rows = db.execute(select(Ball).where(Ball.seq <= 4).order_by(Ball.seq.asc())).scalars().all()
        assert all(r.commentary_source == "fallback" for r in rows)

    # Verify exponential backoff grows and caps cleanly.
    delay2 = batcher._record_429("demo")
    delay3 = batcher._record_429("demo")
    assert delay2 == 30.0
    assert delay3 == 60.0


def test_shutdown_cancels_timer_and_rejects_new_enqueues(
    monkeypatch: pytest.MonkeyPatch, db_factory, ai_env
) -> None:
    hub = MatchEventHub()
    batcher = CommentaryBatcher(db_factory, hub, batch_size=6, max_wait_seconds=30.0)
    payloads = _load_ball_payloads(db_factory, 1)
    calls = 0

    async def should_not_run(*args, **kwargs):
        nonlocal calls
        calls += 1
        return BatchCallOutcome(commentaries={}, status_code=200)

    monkeypatch.setattr(ai_commentary, "call_gemini_commentary_batch", should_not_run)

    async def _run():
        assert batcher.enqueue(payloads[0]) is True
        await batcher.shutdown(flush_pending=False)
        assert batcher.enqueue(payloads[0]) is False

    asyncio.run(_run())
    assert calls == 0
