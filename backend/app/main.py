"""FastAPI application entrypoint for Krikbuzz Live."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.api.routes.ws import router as ws_router
from app.core.config import get_settings
from app.services.simulator import simulator_manager


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    if settings.enable_demo_simulator:
        await simulator_manager.start(
            "demo",
            interval_seconds=settings.demo_ball_interval_seconds,
        )
    try:
        yield
    finally:
        await simulator_manager.stop_all()


def create_app() -> FastAPI:
    settings = get_settings()

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(api_router, prefix=settings.api_prefix)
    # Accio contract mounts WebSocket at /ws?matchId=<id>&since=<seq>
    application.include_router(ws_router)

    return application


app = create_app()
