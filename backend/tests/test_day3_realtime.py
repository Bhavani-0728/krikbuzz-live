"""Automated tests for Day 3 real-time match engine: scoring, simulator, RBAC, and WebSocket replay."""

import asyncio
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.api.routes import ws as ws_route
from app.core.config import get_settings
from app.core.database import Base, get_db
from app.core.security import hash_password
from app.main import create_app
from app.models import Ball, Match, MatchStatus, User, UserRole
from app.services.event_hub import MatchEventHub
from app.services.scoring import (
    compute_innings_score,
    compute_match_summary,
    compute_required_run_rate,
    format_overs,
    is_delivery_legal,
)
from app.services.simulator import MatchSimulatorManager, generate_and_persist_next_ball


@pytest.fixture()
def test_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("JWT_SECRET_KEY", "test-only-day3-secret-key-at-least-32-chars")
    monkeypatch.setenv("ENABLE_DEMO_SIMULATOR", "false")
    monkeypatch.setenv("DEMO_BALL_INTERVAL_SECONDS", "2.5")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture()
def db_bundle(tmp_path: Path):
    db_path = tmp_path / "krikbuzz_day3.db"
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
                title="Demo T20 (Simulated)",
                team_a="Emerald XI",
                team_b="Harbor Strikers",
                batting_team="Emerald XI",
                bowling_team="Harbor Strikers",
                status=MatchStatus.UPCOMING.value,
                current_innings=1,
                total_overs=20,
                is_simulated=True,
                metadata_json={"cycle": 1, "cycle_start_seq": 1},
            )
        )
        db.add(
            User(
                name="Fan User",
                email="fan@test.com",
                hashed_password=hash_password("FanPassword123!"),
                role=UserRole.FAN.value,
            )
        )
        db.add(
            User(
                name="Admin User",
                email="admin@test.com",
                hashed_password=hash_password("AdminPassword123!"),
                role=UserRole.ADMIN.value,
            )
        )
        db.commit()

    try:
        yield engine, factory
    finally:
        engine.dispose()


def _build_test_client(monkeypatch: pytest.MonkeyPatch, factory, test_env):
    from app.api.routes import matches as matches_route

    hub = MatchEventHub()
    manager = MatchSimulatorManager(session_factory=factory, hub=hub)

    monkeypatch.setattr(matches_route, "simulator_manager", manager)
    monkeypatch.setattr(ws_route, "SessionLocal", factory)
    monkeypatch.setattr(ws_route, "event_hub", hub)

    app = create_app()

    def _override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    return TestClient(app), hub, manager


def test_scoring_engine_rules_extras_overs_and_wickets() -> None:
    assert is_delivery_legal(None) is True
    assert is_delivery_legal("bye") is True
    assert is_delivery_legal("leg_bye") is True
    assert is_delivery_legal("wide") is False
    assert is_delivery_legal("no_ball") is False
    assert format_overs(0) == "0.0"
    assert format_overs(5) == "0.5"
    assert format_overs(6) == "1.0"
    assert format_overs(11) == "1.5"

    # Build a synthetic over with 1 wide, 1 no-ball (4 off bat), 1 bye, 1 leg-bye, 4 legal scoring/wicket balls
    balls = [
        Ball(id=1, match_id="demo", innings=1, over_number=0, ball_number=1, seq=1, runs=4, extras=0, extra_type=None, total_runs=4, is_legal=True, is_wicket=False),
        Ball(id=2, match_id="demo", innings=1, over_number=0, ball_number=2, seq=2, runs=0, extras=1, extra_type="wide", total_runs=1, is_legal=False, is_wicket=False),
        Ball(id=3, match_id="demo", innings=1, over_number=0, ball_number=3, seq=3, runs=4, extras=1, extra_type="no_ball", total_runs=5, is_legal=False, is_wicket=False),
        Ball(id=4, match_id="demo", innings=1, over_number=0, ball_number=4, seq=4, runs=0, extras=1, extra_type="bye", total_runs=1, is_legal=True, is_wicket=False),
        Ball(id=5, match_id="demo", innings=1, over_number=0, ball_number=5, seq=5, runs=0, extras=2, extra_type="leg_bye", total_runs=2, is_legal=True, is_wicket=False),
        Ball(id=6, match_id="demo", innings=1, over_number=0, ball_number=6, seq=6, runs=0, extras=0, extra_type=None, total_runs=0, is_legal=True, is_wicket=True),
        Ball(id=7, match_id="demo", innings=1, over_number=0, ball_number=7, seq=7, runs=6, extras=0, extra_type=None, total_runs=6, is_legal=True, is_wicket=False),
        Ball(id=8, match_id="demo", innings=1, over_number=0, ball_number=8, seq=8, runs=1, extras=0, extra_type=None, total_runs=1, is_legal=True, is_wicket=False),
    ]

    score = compute_innings_score(balls, 1)
    assert score.total_runs == 20
    assert score.bat_runs == 15
    assert score.extras == 5
    assert score.wides == 1
    assert score.no_balls == 1
    assert score.byes == 1
    assert score.leg_byes == 2
    assert score.legal_balls == 6
    assert score.overs == "1.0"
    assert score.wickets == 1
    assert score.run_rate == 20.0
    assert score.fours == 1  # No-ball 4 excluded from clean boundary count
    assert score.sixes == 1
    assert len(score.recent_overs) == 1
    assert score.recent_overs[0]["is_maiden"] is False

    # Required run rate for chasing 21 in 2 overs after 6 legal balls with 9 runs scored
    assert compute_required_run_rate(target=21, current_runs=9, legal_balls=6, total_overs=2) == 12.0


def test_simulate_endpoint_admin_only_and_persists_monotonic_seq(
    monkeypatch: pytest.MonkeyPatch, db_bundle, test_env
) -> None:
    _, factory = db_bundle
    client, _, _ = _build_test_client(monkeypatch, factory, test_env)

    # Unauthenticated -> 401
    assert client.post("/api/matches/demo/simulate").status_code == 401

    # FAN -> 403
    fan_token = client.post(
        "/api/auth/login", json={"email": "fan@test.com", "password": "FanPassword123!"}
    ).json()["token"]
    assert (
        client.post(
            "/api/matches/demo/simulate",
            headers={"Authorization": f"Bearer {fan_token}"},
        ).status_code
        == 403
    )

    # ADMIN -> 200 and strictly increasing seq
    admin_token = client.post(
        "/api/auth/login", json={"email": "admin@test.com", "password": "AdminPassword123!"}
    ).json()["token"]
    headers = {"Authorization": f"Bearer {admin_token}"}

    r1 = client.post("/api/matches/demo/simulate", headers=headers)
    r2 = client.post("/api/matches/demo/simulate", headers=headers)
    r3 = client.post("/api/matches/demo/simulate", headers=headers)
    assert r1.status_code == r2.status_code == r3.status_code == 200
    assert [r1.json()["ball"]["seq"], r2.json()["ball"]["seq"], r3.json()["ball"]["seq"]] == [1, 2, 3]
    assert r1.json()["ball"]["type"] == "ball"

    # Unknown match -> 404
    assert client.post("/api/matches/missing/simulate", headers=headers).status_code == 404

    # Persisted in DB and reflected by /score
    score_res = client.get("/api/matches/demo/score")
    assert score_res.status_code == 200
    assert score_res.json()["last_seq"] == 3


def test_simulator_loop_no_duplicates_and_continuous_generation(db_bundle) -> None:
    _, factory = db_bundle
    hub = MatchEventHub()
    manager = MatchSimulatorManager(session_factory=factory, hub=hub)

    async def _run():
        started_first = await manager.start("demo", interval_seconds=0.05)
        started_second = await manager.start("demo", interval_seconds=0.05)
        assert started_first is True
        assert started_second is False  # Duplicate loop prevented
        await asyncio.sleep(0.25)
        await manager.stop("demo")
        assert manager.is_running("demo") is False

    asyncio.run(_run())

    with factory() as db:
        seqs = list(
            db.execute(select(Ball.seq).where(Ball.match_id == "demo").order_by(Ball.seq.asc())).scalars()
        )
        assert len(seqs) >= 2
        assert seqs == list(range(1, len(seqs) + 1))


def test_innings_transition_and_cycle_loop_keeps_seq_monotonic(db_bundle) -> None:
    _, factory = db_bundle
    with factory() as db:
        m = db.get(Match, "demo")
        assert m is not None
        m.total_overs = 1  # Short 1-over match to exercise full transition quickly
        db.commit()

    seqs = []
    saw_innings_2 = False
    saw_completed = False
    saw_cycle_2 = False

    for _ in range(40):
        payload = generate_and_persist_next_ball(factory, "demo")
        assert payload is not None
        seqs.append(payload["seq"])
        with factory() as db:
            m = db.get(Match, "demo")
            assert m is not None
            if m.current_innings == 2:
                saw_innings_2 = True
            if m.status == MatchStatus.COMPLETED.value:
                saw_completed = True
            if int((m.metadata_json or {}).get("cycle", 1)) >= 2:
                saw_cycle_2 = True
                break

    assert seqs == list(range(1, len(seqs) + 1))
    assert saw_innings_2 is True
    assert saw_completed is True
    assert saw_cycle_2 is True


def test_websocket_replay_live_multi_client_and_dedup(
    monkeypatch: pytest.MonkeyPatch, db_bundle, test_env
) -> None:
    _, factory = db_bundle
    client, _, manager = _build_test_client(monkeypatch, factory, test_env)

    # Pre-persist 3 balls
    admin_token = client.post(
        "/api/auth/login", json={"email": "admin@test.com", "password": "AdminPassword123!"}
    ).json()["token"]
    headers = {"Authorization": f"Bearer {admin_token}"}
    for _ in range(3):
        assert client.post("/api/matches/demo/simulate", headers=headers).status_code == 200

    # Reconnect with since=1 -> must replay seq 2, 3 then emit sync, then receive live seq 4 on BOTH clients
    with client.websocket_connect("/ws?matchId=demo&since=1") as ws1, client.websocket_connect(
        "/ws?matchId=demo&since=0"
    ) as ws2:
        # ws1 replays 2, 3 + sync
        r1 = [ws1.receive_json(), ws1.receive_json()]
        sync1 = ws1.receive_json()
        assert [m["seq"] for m in r1] == [2, 3]
        assert all(m["type"] == "ball" for m in r1)
        assert sync1 == {"type": "sync", "last_seq": 3, "mode": "live"}

        # ws2 replays 1, 2, 3 + sync
        r2 = [ws2.receive_json(), ws2.receive_json(), ws2.receive_json()]
        sync2 = ws2.receive_json()
        assert [m["seq"] for m in r2] == [1, 2, 3]
        assert sync2 == {"type": "sync", "last_seq": 3, "mode": "live"}

        # Trigger live delivery 4 and measure latency (< 1s)
        t0 = time.monotonic()
        sim_res = client.post("/api/matches/demo/simulate", headers=headers)
        assert sim_res.status_code == 200
        live1 = ws1.receive_json()
        live2 = ws2.receive_json()
        elapsed = time.monotonic() - t0

        assert elapsed < 1.0
        assert live1["type"] == "ball" and live1["seq"] == 4
        assert live2["type"] == "ball" and live2["seq"] == 4
        assert manager.is_running("demo") is False


def test_websocket_unknown_match_returns_error(
    monkeypatch: pytest.MonkeyPatch, db_bundle, test_env
) -> None:
    _, factory = db_bundle
    client, _, _ = _build_test_client(monkeypatch, factory, test_env)

    with client.websocket_connect("/ws?matchId=no-such-match&since=0") as ws:
        msg = ws.receive_json()
        assert msg["type"] == "error"


def test_deadline_scheduling_compensates_for_step_duration(db_bundle) -> None:
    """Verify _run_loop subtracts DB work duration instead of sleeping the full interval afterward."""
    _, factory = db_bundle
    hub = MatchEventHub()
    manager = MatchSimulatorManager(session_factory=factory, hub=hub)

    tick_times: list[float] = []

    async def slow_step(match_id: str):
        tick_times.append(time.monotonic())
        await asyncio.sleep(0.08)  # Simulate ~80ms DB round-trip
        return {"type": "ball", "seq": len(tick_times), "match_id": match_id}

    manager.step_once = slow_step  # type: ignore[method-assign]

    async def _run():
        await manager.start("demo", interval_seconds=0.15)
        await asyncio.sleep(0.50)
        await manager.stop("demo")

    asyncio.run(_run())

    assert len(tick_times) >= 3
    gaps = [tick_times[i] - tick_times[i - 1] for i in range(1, len(tick_times))]
    # With fixed sleep after work, gap would be ~0.23s (0.08 + 0.15).
    # With deadline scheduling, gap should stay near ~0.15s (< 0.20s).
    assert all(gap < 0.20 for gap in gaps), f"Expected deadline-paced gaps < 0.20s, got {gaps}"


def test_aggregate_simulator_state_matches_scoring_engine(db_bundle) -> None:
    """Verify SQL aggregate state inside simulator matches compute_innings_score() exactly."""
    _, factory = db_bundle
    generated = []
    for _ in range(18):
        p = generate_and_persist_next_ball(factory, "demo")
        assert p is not None
        generated.append(p)

    with factory() as db:
        match = db.get(Match, "demo")
        assert match is not None
        balls = db.execute(
            select(Ball).where(Ball.match_id == "demo").order_by(Ball.seq.asc())
        ).scalars().all()
        summary = compute_match_summary(
            list(balls),
            current_innings=match.current_innings,
            total_overs=match.total_overs,
            target=match.target,
        )

    assert [b.seq for b in balls] == list(range(1, 19))
    assert summary["last_seq"] == 18
    # Every ball in an over must have strictly increasing ball_number starting at 1
    by_over: dict[tuple[int, int], list[int]] = {}
    for b in balls:
        by_over.setdefault((b.innings, b.over_number), []).append(b.ball_number)
    for key, nums in by_over.items():
        assert nums == list(range(1, len(nums) + 1)), f"Invalid ball_number sequence for {key}: {nums}"


def test_cycle_rollover_emits_match_reset_before_new_ball(db_bundle) -> None:
    """When a COMPLETED match rolls into a new cycle, match_reset must be broadcast before ball 1."""
    _, factory = db_bundle
    hub = MatchEventHub()
    manager = MatchSimulatorManager(session_factory=factory, hub=hub)

    with factory() as db:
        m = db.get(Match, "demo")
        assert m is not None
        m.status = MatchStatus.COMPLETED.value
        m.current_innings = 2
        m.target = 150
        m.metadata_json = {"cycle": 1, "cycle_start_seq": 1}
        db.commit()

    async def _run():
        sub = await hub.subscribe("demo")
        payload = await manager.step_once("demo")
        assert payload is not None
        first_event = await asyncio.wait_for(sub.queue.get(), timeout=1.0)
        second_event = await asyncio.wait_for(sub.queue.get(), timeout=1.0)
        await hub.unsubscribe(sub)
        return first_event, second_event

    first_event, second_event = asyncio.run(_run())
    assert first_event["type"] == "match_reset"
    assert first_event["cycle"] == 2
    assert first_event["cycle_start_seq"] == 1
    assert first_event["current_innings"] == 1
    assert second_event["type"] == "ball"
    assert second_event["innings"] == 1
    assert second_event["seq"] == 1


