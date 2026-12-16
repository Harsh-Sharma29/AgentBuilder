"""Shared pytest fixtures and test helpers for uap-api."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr

from uap_api.core.config import Environment, Settings


def make_test_settings(
    *,
    env: Environment = Environment.TEST,
    database_url: str = "postgresql+asyncpg://uap_test:uap_test@127.0.0.1:59998/uap_test",
    redis_url: str = "redis://127.0.0.1:59999/0",
    cors_origins: list[str] | None = None,
    readyz_timeout_seconds: float = 0.5,
) -> Settings:
    """Build deterministic Settings for unit tests without reading external state."""
    return Settings(
        _env_file=None,
        env=env,
        log_level="INFO",
        log_json=True,
        database_url=SecretStr(database_url),
        redis_url=SecretStr(redis_url),
        cors_origins=(
            cors_origins
            if cors_origins is not None
            else ["http://localhost:3000", "http://127.0.0.1:3000"]
        ),
        db_connect_timeout_seconds=0.5,
        db_command_timeout_seconds=0.5,
        redis_socket_connect_timeout_seconds=0.5,
        redis_socket_timeout_seconds=0.5,
        readyz_timeout_seconds=readyz_timeout_seconds,
    )


@asynccontextmanager
async def lifespan_client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    """Run FastAPI lifespan and yield an async HTTPX test client."""
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        ) as client,
    ):
        yield client
