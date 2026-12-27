"""Application settings loaded from environment variables."""

from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: str = "development"
    app_name: str = "Krikbuzz Live API"
    app_version: str = "0.2.0"
    api_prefix: str = "/api"

    database_url: str = "postgresql+psycopg://krikbuzz:krikbuzz_dev@localhost:5432/krikbuzz"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Authentication / JWT settings (must be set via environment variable)
    jwt_secret_key: str = ""
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 60

    # Real-time simulator settings
    enable_demo_simulator: bool = True
    demo_ball_interval_seconds: float = 2.5

    # Optional AI provider (read strictly from env; never hardcoded)
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_moderation_model: str = "gemini-3.5-flash-lite"

    # AI commentary batching & 429 exponential backoff
    gemini_commentary_batch_size: int = 6
    gemini_commentary_max_wait_seconds: float = 15.0
    gemini_commentary_backoff_base_seconds: float = 15.0
    gemini_commentary_backoff_max_seconds: float = 300.0

    @field_validator("api_prefix")
    @classmethod
    def validate_api_prefix(cls, value: str) -> str:
        prefix = value.strip()
        if not prefix.startswith("/"):
            prefix = f"/{prefix}"
        return prefix.rstrip("/") or "/api"

    @field_validator("jwt_algorithm")
    @classmethod
    def validate_jwt_algorithm(cls, value: str) -> str:
        allowed = {"HS256", "HS384", "HS512"}
        algo = value.strip().upper()
        if algo not in allowed:
            raise ValueError(f"Unsupported JWT algorithm: {value}")
        return algo

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
