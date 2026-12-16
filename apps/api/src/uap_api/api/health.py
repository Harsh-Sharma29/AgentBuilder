"""Health and readiness endpoints for liveness and dependency probes."""

from __future__ import annotations

import asyncio
from typing import Literal, cast

from fastapi import APIRouter, Request
from pydantic import BaseModel
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine

from uap_api.core.config import Settings
from uap_api.core.errors import DependencyUnavailableError, ErrorDetailItem
from uap_api.core.logging import get_logger

router = APIRouter(tags=["health"])
logger = get_logger(__name__)


class HealthResponse(BaseModel):
    """Liveness probe response."""

    status: Literal["ok"] = "ok"
    service: str
    version: str


class ReadinessChecks(BaseModel):
    """Per-dependency readiness status."""

    postgres: Literal["ok"] = "ok"
    redis: Literal["ok"] = "ok"


class ReadinessResponse(BaseModel):
    """Readiness probe response when all dependencies succeed."""

    status: Literal["ready"] = "ready"
    checks: ReadinessChecks


async def _check_postgres(engine: AsyncEngine, timeout_seconds: float) -> tuple[bool, str]:
    """Verify PostgreSQL connectivity within the configured timeout."""
    try:
        async with asyncio.timeout(timeout_seconds):
            async with engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
    except (SQLAlchemyError, OSError, TimeoutError) as exc:
        logger.warning(
            "readiness_check_failed",
            dependency="postgres",
            reason_type=type(exc).__name__,
        )
        return False, "unavailable"
    return True, "ok"


async def _check_redis(redis_client: Redis, timeout_seconds: float) -> tuple[bool, str]:
    """Verify Redis connectivity within the configured timeout."""
    try:
        async with asyncio.timeout(timeout_seconds):
            pong = await redis_client.ping()
    except (RedisError, OSError, TimeoutError) as exc:
        logger.warning(
            "readiness_check_failed",
            dependency="redis",
            reason_type=type(exc).__name__,
        )
        return False, "unavailable"
    if not pong:
        logger.warning(
            "readiness_check_failed",
            dependency="redis",
            reason_type="EmptyPingResponse",
        )
        return False, "unavailable"
    return True, "ok"


@router.get("/healthz", response_model=HealthResponse)
async def healthz(request: Request) -> HealthResponse:
    """Return process liveness without touching external dependencies."""
    settings = cast(Settings, request.app.state.settings)
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
    )


@router.get("/readyz", response_model=ReadinessResponse)
async def readyz(request: Request) -> ReadinessResponse:
    """Concurrently check PostgreSQL and Redis readiness within a 2s default timeout."""
    settings = cast(Settings, request.app.state.settings)
    engine = cast(AsyncEngine, request.app.state.db_engine)
    redis_client = cast(Redis, request.app.state.redis_client)

    timeout = settings.readyz_timeout_seconds
    (pg_ok, pg_status), (redis_ok, redis_status) = await asyncio.gather(
        _check_postgres(engine, timeout),
        _check_redis(redis_client, timeout),
    )

    if not (pg_ok and redis_ok):
        raise DependencyUnavailableError(
            details=[
                ErrorDetailItem(field="postgres", message=pg_status, code=pg_status),
                ErrorDetailItem(field="redis", message=redis_status, code=redis_status),
            ]
        )

    return ReadinessResponse(
        status="ready",
        checks=ReadinessChecks(postgres="ok", redis="ok"),
    )
