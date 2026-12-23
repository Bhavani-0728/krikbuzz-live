"""Health check route matching the Accio API contract."""

from fastapi import APIRouter

from app.schemas.health import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def get_health() -> HealthResponse:
    """Return service liveness status."""
    return HealthResponse(status="ok")
