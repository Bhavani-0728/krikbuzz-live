"""Top-level API router."""

from fastapi import APIRouter

from app.api.routes.ai import router as ai_router
from app.api.routes.auth import router as auth_router
from app.api.routes.engagement import router as engagement_router
from app.api.routes.health import router as health_router
from app.api.routes.matches import router as matches_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(matches_router)
api_router.include_router(engagement_router)
api_router.include_router(ai_router)
