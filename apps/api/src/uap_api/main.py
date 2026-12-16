"""FastAPI application factory and lifespan lifecycle management."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis

from uap_api.api.health import router as health_router
from uap_api.api.router import api_v1_router
from uap_api.core.config import Settings
from uap_api.core.errors import register_exception_handlers
from uap_api.core.logging import configure_logging
from uap_api.core.middleware import RequestIDMiddleware
from uap_api.db.session import create_engine_from_settings, create_session_factory


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure a FastAPI application instance."""
    resolved_settings = settings if settings is not None else Settings()
    configure_logging(
        log_level=resolved_settings.log_level,
        log_json=resolved_settings.log_json,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_engine_from_settings(resolved_settings)
        session_factory = create_session_factory(engine)
        redis_client = Redis.from_url(
            resolved_settings.redis_url.get_secret_value(),
            socket_connect_timeout=resolved_settings.redis_socket_connect_timeout_seconds,
            socket_timeout=resolved_settings.redis_socket_timeout_seconds,
            decode_responses=True,
        )

        app.state.settings = resolved_settings
        app.state.db_engine = engine
        app.state.session_factory = session_factory
        app.state.redis_client = redis_client

        try:
            yield
        finally:
            await redis_client.aclose()
            await engine.dispose()

    app = FastAPI(
        title=resolved_settings.app_name,
        version=resolved_settings.app_version,
        debug=resolved_settings.debug,
        lifespan=lifespan,
    )

    # Why: RequestIDMiddleware is added after CORSMiddleware so it wraps outermost.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )
    app.add_middleware(RequestIDMiddleware)

    register_exception_handlers(app)
    app.include_router(health_router)
    app.include_router(api_v1_router)

    return app
