"""Tests for the backend health endpoint and database configuration."""

from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from app.core.config import get_settings
from app.core.database import Base, check_database_connection
from app.main import app


def test_health_endpoint_returns_ok() -> None:
    client = TestClient(app)
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_settings_defaults() -> None:
    settings = get_settings()
    assert settings.api_prefix == "/api"
    assert "http://localhost:5173" in settings.cors_origin_list


def test_database_metadata_and_sqlite_ping() -> None:
    test_engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=test_engine)

    assert check_database_connection(test_engine) is True
