"""Automated tests for predictions, scoring, leaderboard, chat, moderation, and rate limiting."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.api.routes import engagement as engagement_route
from app.api.routes import matches as matches_route
from app.api.routes import ws as ws_route
from app.core.config import get_settings
from app.core.database import Base, get_db
from app.core.security import hash_password
from app.main import create_app
from app.models import Ball, ChatMessage, Match, MatchStatus, Prediction, User, UserRole
from app.services.event_hub import MatchEventHub
from app.services.predictions import (
    calculate_prediction_points,
    classify_runs_bucket,
    score_completed_over,
)
from app.services.rate_limiter import SlidingWindowRateLimiter
from app.services.simulator import MatchSimulatorManager


@pytest.fixture()
def test_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("JWT_SECRET_KEY", "test-only-engagement-secret-key-32-chars!")
    monkeypatch.setenv("ENABLE_DEMO_SIMULATOR", "false")
    monkeypatch.setenv("GEMINI_API_KEY", "")  # Ensure deterministic baseline is tested
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture()
def db_bundle(tmp_path: Path):
    db_path = tmp_path / "krikbuzz_engagement.db"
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
                status=MatchStatus.LIVE.value,
                current_innings=1,
                total_overs=20,
                is_simulated=True,
                metadata_json={"cycle": 1, "cycle_start_seq": 1},
            )
        )
        db.add_all(
            [
                User(
                    name="Fan Alice",
                    email="alice@test.com",
                    hashed_password=hash_password("AlicePass123!"),
                    role=UserRole.FAN.value,
                ),
                User(
                    name="Fan Bob",
                    email="bob@test.com",
                    hashed_password=hash_password("BobPass123!"),
                    role=UserRole.FAN.value,
                ),
                User(
                    name="Fan Carol",
                    email="carol@test.com",
                    hashed_password=hash_password("CarolPass123!"),
                    role=UserRole.FAN.value,
                ),
                User(
                    name="Admin User",
                    email="admin@test.com",
                    hashed_password=hash_password("AdminPass123!"),
                    role=UserRole.ADMIN.value,
                ),
            ]
        )
        db.commit()

    try:
        yield engine, factory
    finally:
        engine.dispose()


def _make_client(monkeypatch: pytest.MonkeyPatch, factory, test_env):
    hub = MatchEventHub()
    manager = MatchSimulatorManager(session_factory=factory, hub=hub)
    limiter = SlidingWindowRateLimiter(max_requests=5, window_seconds=10.0)

    monkeypatch.setattr(matches_route, "simulator_manager", manager)
    monkeypatch.setattr(ws_route, "SessionLocal", factory)
    monkeypatch.setattr(ws_route, "event_hub", hub)
    monkeypatch.setattr(engagement_route, "event_hub", hub)
    monkeypatch.setattr(engagement_route, "chat_rate_limiter", limiter)

    app = create_app()

    def _override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    return TestClient(app), hub, manager, limiter


def _login(client: TestClient, email: str, password: str) -> dict[str, str]:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['token']}"}


def test_bucket_classification_and_points() -> None:
    assert classify_runs_bucket(0) == "0-5"
    assert classify_runs_bucket(5) == "0-5"
    assert classify_runs_bucket(6) == "6-10"
    assert classify_runs_bucket(10) == "6-10"
    assert classify_runs_bucket(11) == "11+"
    assert classify_runs_bucket(24) == "11+"

    assert calculate_prediction_points("0-5", "0-5") == 10
    assert calculate_prediction_points("6-10", "0-5") == 3
    assert calculate_prediction_points("11+", "0-5") == 0
    assert calculate_prediction_points("6-10", "11+") == 3
    assert calculate_prediction_points("0-5", "11+") == 0


def test_prediction_auth_validation_duplicate_and_locking(
    monkeypatch: pytest.MonkeyPatch, db_bundle, test_env
) -> None:
    _, factory = db_bundle
    client, _, _, _ = _make_client(monkeypatch, factory, test_env)

    # Unauthenticated -> 401
    assert (
        client.post(
            "/api/matches/demo/predictions",
            json={"innings": 1, "over": 1, "bucket": "6-10"},
        ).status_code
        == 401
    )

    # ADMIN cannot submit FAN predictions -> 403
    admin_hdr = _login(client, "admin@test.com", "AdminPass123!")
    assert (
        client.post(
            "/api/matches/demo/predictions",
            json={"innings": 1, "over": 1, "bucket": "6-10"},
            headers=admin_hdr,
        ).status_code
        == 403
    )

    alice_hdr = _login(client, "alice@test.com", "AlicePass123!")

    # Unknown match -> 404
    assert (
        client.post(
            "/api/matches/unknown/predictions",
            json={"innings": 1, "over": 1, "bucket": "6-10"},
            headers=alice_hdr,
        ).status_code
        == 404
    )

    # Invalid bucket -> 422
    assert (
        client.post(
            "/api/matches/demo/predictions",
            json={"innings": 1, "over": 1, "bucket": "99+"},
            headers=alice_hdr,
        ).status_code
        == 422
    )

    # Over out of range -> 422
    assert (
        client.post(
            "/api/matches/demo/predictions",
            json={"innings": 1, "over": 25, "bucket": "6-10"},
            headers=alice_hdr,
        ).status_code
        == 422
    )

    # Valid submission -> 201
    ok = client.post(
        "/api/matches/demo/predictions",
        json={"innings": 1, "over": 1, "bucket": "6-10"},
        headers=alice_hdr,
    )
    assert ok.status_code == 201
    body = ok.json()
    assert body["over"] == 1
    assert body["over_number"] == 0
    assert body["bucket"] == "6-10"
    assert body["points_awarded"] is None

    # Duplicate submission -> 409
    dup = client.post(
        "/api/matches/demo/predictions",
        json={"innings": 1, "over": 1, "bucket": "0-5"},
        headers=alice_hdr,
    )
    assert dup.status_code == 409

    # Record first ball of over 1 (over_number=0) -> locks over 1 predictions
    with factory() as db:
        db.add(
            Ball(
                match_id="demo",
                innings=1,
                over_number=0,
                ball_number=1,
                seq=1,
                runs=1,
                total_runs=1,
                is_legal=True,
            )
        )
        db.commit()

    bob_hdr = _login(client, "bob@test.com", "BobPass123!")
    locked = client.post(
        "/api/matches/demo/predictions",
        json={"innings": 1, "over": 1, "bucket": "6-10"},
        headers=bob_hdr,
    )
    assert locked.status_code == 409

    # Future over 2 is still open for Bob
    open_over2 = client.post(
        "/api/matches/demo/predictions",
        json={"innings": 1, "over": 2, "bucket": "11+"},
        headers=bob_hdr,
    )
    assert open_over2.status_code == 201


def test_prediction_scoring_no_duplicate_and_leaderboard_order(
    monkeypatch: pytest.MonkeyPatch, db_bundle, test_env
) -> None:
    _, factory = db_bundle
    client, _, _, _ = _make_client(monkeypatch, factory, test_env)

    alice_hdr = _login(client, "alice@test.com", "AlicePass123!")
    bob_hdr = _login(client, "bob@test.com", "BobPass123!")
    carol_hdr = _login(client, "carol@test.com", "CarolPass123!")

    # All 3 predict over 1 before any ball is bowled:
    # Actual runs will be 8 ("6-10") -> Alice exact (10), Bob adjacent (3), Carol wrong (0)
    assert (
        client.post(
            "/api/matches/demo/predictions",
            json={"innings": 1, "over": 1, "bucket": "6-10"},
            headers=alice_hdr,
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/matches/demo/predictions",
            json={"innings": 1, "over": 1, "bucket": "0-5"},
            headers=bob_hdr,
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/matches/demo/predictions",
            json={"innings": 1, "over": 1, "bucket": "11+"},
            headers=carol_hdr,
        ).status_code
        == 201
    )

    # Wait — 0-5 and 11+ are BOTH adjacent to 6-10! Test exact/adj/wrong against actual runs=4 ("0-5"):
    # Update Bob=6-10 (adj=3), Alice=0-5 (exact=10), Carol=11+ (wrong=0)
    with factory() as db:
        for p in db.execute(select(Prediction)).scalars().all():
            if p.bucket == "6-10":
                p.bucket = "0-5"
            elif p.bucket == "0-5":
                p.bucket = "6-10"
        # Insert 5 legal balls (incomplete over!) totaling 4 runs
        for i in range(1, 6):
            db.add(
                Ball(
                    match_id="demo",
                    innings=1,
                    over_number=0,
                    ball_number=i,
                    seq=i,
                    runs=1 if i <= 4 else 0,
                    total_runs=1 if i <= 4 else 0,
                    is_legal=True,
                )
            )
        db.commit()

        # Incomplete over MUST NOT be scored
        assert score_completed_over(db, "demo", cycle=1, innings=1, over_number=0, cycle_start_seq=1) is None

        # Complete over 1 with 6th legal dot ball -> total 4 runs ("0-5")
        db.add(
            Ball(
                match_id="demo",
                innings=1,
                over_number=0,
                ball_number=6,
                seq=6,
                runs=0,
                total_runs=0,
                is_legal=True,
            )
        )
        db.flush()
        event = score_completed_over(db, "demo", cycle=1, innings=1, over_number=0, cycle_start_seq=1)
        assert event is not None
        assert event["type"] == "predictions_scored"
        assert event["actual_runs"] == 4
        assert event["actual_bucket"] == "0-5"
        assert event["scored_count"] == 3
        db.commit()

        # Calling again MUST NOT duplicate-score
        assert score_completed_over(db, "demo", cycle=1, innings=1, over_number=0, cycle_start_seq=1) is None

    lb = client.get("/api/matches/demo/leaderboard")
    assert lb.status_code == 200
    entries = lb.json()["leaderboard"]
    assert [(e["rank"], e["name"], e["total_points"]) for e in entries] == [
        (1, "Fan Alice", 10),
        (2, "Fan Bob", 3),
        (3, "Fan Carol", 0),
    ]
    assert entries[0]["correct_predictions"] == 1
    assert entries[1]["adjacent_predictions"] == 1
    assert entries[2]["correct_predictions"] == 0


def test_chat_moderation_rate_limit_and_websocket_broadcast(
    monkeypatch: pytest.MonkeyPatch, db_bundle, test_env
) -> None:
    _, factory = db_bundle
    client, _, _, _ = _make_client(monkeypatch, factory, test_env)

    # Unauthenticated -> 401
    assert client.post("/api/matches/demo/chat", json={"text": "Hello!"}).status_code == 401

    alice_hdr = _login(client, "alice@test.com", "AlicePass123!")

    # Empty message -> 422
    assert client.post("/api/matches/demo/chat", json={"text": "   "}, headers=alice_hdr).status_code == 422

    # Abusive / threatening messages -> 422 and NOT persisted
    assert (
        client.post(
            "/api/matches/demo/chat",
            json={"text": "You are a fucking idiot"},
            headers=alice_hdr,
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/matches/demo/chat",
            json={"text": "I will kill you"},
            headers=alice_hdr,
        ).status_code
        == 422
    )

    with factory() as db:
        assert db.execute(select(ChatMessage)).scalars().all() == []

    # Connect WS and verify both chat AND ball events arrive cleanly with proper `type`
    with client.websocket_connect("/ws?matchId=demo&since=0") as ws:
        sync = ws.receive_json()
        assert sync == {"type": "sync", "last_seq": 0, "mode": "live"}

        ok = client.post(
            "/api/matches/demo/chat",
            json={"text": "Great six!"},
            headers=alice_hdr,
        )
        assert ok.status_code == 201
        ws_chat = ws.receive_json()
        assert ws_chat["type"] == "chat"
        assert ws_chat["text"] == "Great six!"
        assert ws_chat["user_name"] == "Fan Alice"

        # Existing ball simulation & WS seq still work cleanly right after chat
        admin_hdr = _login(client, "admin@test.com", "AdminPass123!")
        sim = client.post("/api/matches/demo/simulate", headers=admin_hdr)
        assert sim.status_code == 200
        ws_ball = ws.receive_json()
        assert ws_ball["type"] == "ball"
        assert ws_ball["seq"] == 1

    # Chat history endpoint returns persisted message
    hist = client.get("/api/matches/demo/chat")
    assert hist.status_code == 200
    assert len(hist.json()["messages"]) == 1
    assert hist.json()["messages"][0]["text"] == "Great six!"

    # Rate limiting: Alice already sent 1 accepted message; 4 more allowed, 6th -> 429
    # Use a fresh user Bob so window starts cleanly at 0
    bob_hdr = _login(client, "bob@test.com", "BobPass123!")
    for i in range(5):
        r = client.post(
            "/api/matches/demo/chat",
            json={"text": f"Cheer #{i + 1}!"},
            headers=bob_hdr,
        )
        assert r.status_code == 201

    limited = client.post(
        "/api/matches/demo/chat",
        json={"text": "One too many"},
        headers=bob_hdr,
    )
    assert limited.status_code == 429
    assert "Retry-After" in limited.headers
