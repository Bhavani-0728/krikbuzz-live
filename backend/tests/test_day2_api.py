"""Automated tests for Day 2 backend foundations: models, auth, RBAC, and match APIs."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.database import Base, get_db
from app.core.security import hash_password, verify_password
from app.main import create_app
from app.models import Ball, Match, MatchStatus, User, UserRole


@pytest.fixture()
def test_db_path(tmp_path: Path) -> Path:
    return tmp_path / "krikbuzz_test.db"


@pytest.fixture()
def test_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JWT_SECRET_KEY", "test-only-secret-key-at-least-32-chars!!")
    monkeypatch.setenv("JWT_ALGORITHM", "HS256")
    monkeypatch.setenv("JWT_ACCESS_TOKEN_EXPIRE_MINUTES", "30")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture()
def db_session_factory(test_db_path: Path):
    engine = create_engine(
        f"sqlite:///{test_db_path}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    try:
        yield engine, factory
    finally:
        engine.dispose()


@pytest.fixture()
def client(test_env: None, db_session_factory) -> TestClient:
    _, factory = db_session_factory
    app = create_app()

    def _override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    return TestClient(app)


def test_signup_hashes_password_and_forces_fan_role(client: TestClient, db_session_factory) -> None:
    _, factory = db_session_factory
    res = client.post(
        "/api/auth/signup",
        json={
            "name": "Ravi Shastri",
            "email": "Ravi@Example.com",
            "password": "StrongPassword123!",
            "role": "ADMIN",  # Client-supplied role must be ignored
        },
    )
    assert res.status_code == 201
    body = res.json()
    assert "token" in body and isinstance(body["token"], str)
    assert body["user"]["email"] == "ravi@example.com"
    assert body["user"]["role"] == "FAN"
    assert "hashed_password" not in body["user"]
    assert "password" not in body["user"]

    with factory() as db:
        stored = db.execute(select(User).where(User.email == "ravi@example.com")).scalar_one()
        assert stored.hashed_password != "StrongPassword123!"
        assert stored.hashed_password.startswith("$2")
        assert verify_password("StrongPassword123!", stored.hashed_password) is True
        assert verify_password("WrongPassword", stored.hashed_password) is False
        assert stored.role == UserRole.FAN.value


def test_duplicate_email_rejected_case_insensitive(client: TestClient) -> None:
    payload = {
        "name": "Fan One",
        "email": "fan@example.com",
        "password": "StrongPassword123!",
    }
    first = client.post("/api/auth/signup", json=payload)
    assert first.status_code == 201

    second = client.post(
        "/api/auth/signup",
        json={**payload, "email": "FAN@EXAMPLE.COM"},
    )
    assert second.status_code == 409


def test_login_success_and_invalid_credentials(client: TestClient) -> None:
    client.post(
        "/api/auth/signup",
        json={
            "name": "Harsha",
            "email": "harsha@example.com",
            "password": "ValidPassword99!",
        },
    )

    ok = client.post(
        "/api/auth/login",
        json={"email": "harsha@example.com", "password": "ValidPassword99!"},
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["token"]
    assert body["user"]["email"] == "harsha@example.com"
    assert "hashed_password" not in body["user"]

    bad_pw = client.post(
        "/api/auth/login",
        json={"email": "harsha@example.com", "password": "WrongPassword!"},
    )
    assert bad_pw.status_code == 401

    bad_email = client.post(
        "/api/auth/login",
        json={"email": "nobody@example.com", "password": "ValidPassword99!"},
    )
    assert bad_email.status_code == 401


def test_rbac_fan_vs_admin_and_invalid_tokens(client: TestClient, db_session_factory) -> None:
    _, factory = db_session_factory

    # Unauthenticated
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/admin-check").status_code == 401

    # Malformed token
    assert (
        client.get("/api/auth/admin-check", headers={"Authorization": "Bearer not-a-jwt"}).status_code
        == 401
    )

    # Expired token
    settings = get_settings()
    expired_token = jwt.encode(
        {
            "sub": "1",
            "role": "ADMIN",
            "exp": int((datetime.now(timezone.utc) - timedelta(minutes=5)).timestamp()),
        },
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    assert (
        client.get(
            "/api/auth/admin-check",
            headers={"Authorization": f"Bearer {expired_token}"},
        ).status_code
        == 401
    )

    # Regular FAN signup cannot access admin endpoint
    fan_res = client.post(
        "/api/auth/signup",
        json={
            "name": "Fan User",
            "email": "fanuser@example.com",
            "password": "FanPassword123!",
        },
    )
    fan_token = fan_res.json()["token"]
    assert (
        client.get("/api/auth/me", headers={"Authorization": f"Bearer {fan_token}"}).status_code
        == 200
    )
    assert (
        client.get(
            "/api/auth/admin-check",
            headers={"Authorization": f"Bearer {fan_token}"},
        ).status_code
        == 403
    )

    # Controlled ADMIN creation in DB can access admin endpoint
    with factory() as db:
        admin = User(
            name="Admin User",
            email="admin@example.com",
            hashed_password=hash_password("AdminPassword123!"),
            role=UserRole.ADMIN.value,
        )
        db.add(admin)
        db.commit()

    admin_login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "AdminPassword123!"},
    )
    assert admin_login.status_code == 200
    admin_token = admin_login.json()["token"]
    admin_check = client.get(
        "/api/auth/admin-check",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert admin_check.status_code == 200
    assert admin_check.json() == {"status": "ok", "role": "ADMIN"}


def test_matches_and_balls_replay_ordering(client: TestClient, db_session_factory) -> None:
    _, factory = db_session_factory

    # Initially empty
    empty_matches = client.get("/api/matches")
    assert empty_matches.status_code == 200
    assert empty_matches.json() == {"matches": []}

    # Invalid match ID
    assert client.get("/api/matches/does-not-exist/balls").status_code == 404

    with factory() as db:
        match = Match(
            id="demo",
            title="Demo T20",
            team_a="Team A",
            team_b="Team B",
            status=MatchStatus.UPCOMING.value,
            current_innings=1,
            total_overs=20,
            is_simulated=True,
            metadata_json={"format": "T20"},
        )
        db.add(match)
        db.commit()

    # Valid match with no balls yet
    no_balls = client.get("/api/matches/demo/balls?since=0")
    assert no_balls.status_code == 200
    assert no_balls.json() == {"balls": []}

    # Insert balls out of sequence order to prove SQL ordering by seq ASC
    with factory() as db:
        db.add_all(
            [
                Ball(
                    match_id="demo",
                    innings=1,
                    over_number=0,
                    ball_number=3,
                    seq=3,
                    runs=4,
                    extras=0,
                    total_runs=4,
                    is_legal=True,
                    commentary="Driven for four.",
                ),
                Ball(
                    match_id="demo",
                    innings=1,
                    over_number=0,
                    ball_number=1,
                    seq=1,
                    runs=1,
                    extras=0,
                    total_runs=1,
                    is_legal=True,
                    commentary="Single to mid-on.",
                ),
                Ball(
                    match_id="demo",
                    innings=1,
                    over_number=0,
                    ball_number=2,
                    seq=2,
                    runs=0,
                    extras=1,
                    extra_type="wide",
                    total_runs=1,
                    is_legal=False,
                    commentary="Wide down leg.",
                ),
            ]
        )
        db.commit()

    matches_res = client.get("/api/matches")
    assert matches_res.status_code == 200
    assert len(matches_res.json()["matches"]) == 1
    assert matches_res.json()["matches"][0]["id"] == "demo"

    all_balls = client.get("/api/matches/demo/balls")
    assert all_balls.status_code == 200
    seqs = [b["seq"] for b in all_balls.json()["balls"]]
    assert seqs == [1, 2, 3]

    since_balls = client.get("/api/matches/demo/balls?since=1")
    assert since_balls.status_code == 200
    assert [b["seq"] for b in since_balls.json()["balls"]] == [2, 3]

    since_latest = client.get("/api/matches/demo/balls?since=3")
    assert since_latest.status_code == 200
    assert since_latest.json() == {"balls": []}

    assert client.get("/api/matches/demo/balls?since=-1").status_code == 422


def test_unique_match_seq_constraint(db_session_factory) -> None:
    _, factory = db_session_factory
    with factory() as db:
        db.add(
            Match(
                id="demo",
                title="Demo",
                team_a="A",
                team_b="B",
                status=MatchStatus.LIVE.value,
                metadata_json={},
            )
        )
        db.commit()

        db.add(Ball(match_id="demo", innings=1, over_number=0, ball_number=1, seq=1))
        db.commit()

        db.add(Ball(match_id="demo", innings=1, over_number=0, ball_number=2, seq=1))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()


def test_persistence_across_app_and_engine_restart(test_db_path: Path, test_env: None) -> None:
    # First app/engine lifecycle: create user, match, and ball
    engine1 = create_engine(
        f"sqlite:///{test_db_path}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine1)
    factory1 = sessionmaker(autocommit=False, autoflush=False, bind=engine1)

    app1 = create_app()
    app1.dependency_overrides[get_db] = lambda: (yield from _yield_session(factory1))
    c1 = TestClient(app1)
    assert c1.post(
        "/api/auth/signup",
        json={"name": "Persist User", "email": "persist@example.com", "password": "Password123!"},
    ).status_code == 201
    with factory1() as db:
        db.add(
            Match(
                id="demo",
                title="Persist Match",
                team_a="X",
                team_b="Y",
                status=MatchStatus.UPCOMING.value,
                metadata_json={},
            )
        )
        db.add(Ball(match_id="demo", innings=1, over_number=0, ball_number=1, seq=1, runs=6, total_runs=6))
        db.commit()
    engine1.dispose()

    # Second completely fresh app/engine lifecycle: data must still be present
    engine2 = create_engine(
        f"sqlite:///{test_db_path}",
        connect_args={"check_same_thread": False},
    )
    factory2 = sessionmaker(autocommit=False, autoflush=False, bind=engine2)
    app2 = create_app()
    app2.dependency_overrides[get_db] = lambda: (yield from _yield_session(factory2))
    c2 = TestClient(app2)

    login = c2.post(
        "/api/auth/login",
        json={"email": "persist@example.com", "password": "Password123!"},
    )
    assert login.status_code == 200
    balls = c2.get("/api/matches/demo/balls?since=0")
    assert balls.status_code == 200
    assert len(balls.json()["balls"]) == 1
    assert balls.json()["balls"][0]["runs"] == 6
    engine2.dispose()


def _yield_session(factory):
    db: Session = factory()
    try:
        yield db
    finally:
        db.close()
