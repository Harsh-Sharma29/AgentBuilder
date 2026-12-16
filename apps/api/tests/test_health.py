"""Tests for /healthz and /readyz liveness and readiness behavior."""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import pytest
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.conftest import lifespan_client, make_test_settings
from uap_api.core.config import Settings
from uap_api.main import create_app


class _FakeHealthyConnection:
    def __init__(self, delay_seconds: float = 0.0) -> None:
        self._delay_seconds = delay_seconds

    async def execute(self, _stmt: object) -> None:
        if self._delay_seconds > 0:
            await asyncio.sleep(self._delay_seconds)


class _FakeHealthyEngine:
    def __init__(self, delay_seconds: float = 0.0) -> None:
        self._delay_seconds = delay_seconds

    @asynccontextmanager
    async def connect(self) -> AsyncIterator[_FakeHealthyConnection]:
        yield _FakeHealthyConnection(self._delay_seconds)


class _FailingConnectionContext:
    async def __aenter__(self) -> _FakeHealthyConnection:
        raise OperationalError("SELECT 1", {}, Exception("simulated postgres down"))

    async def __aexit__(self, *_args: object) -> None:
        return None


class _FakeFailingEngine:
    def connect(self) -> _FailingConnectionContext:
        return _FailingConnectionContext()


class _FakeHealthyRedis:
    def __init__(self, delay_seconds: float = 0.0) -> None:
        self._delay_seconds = delay_seconds

    async def ping(self) -> bool:
        if self._delay_seconds > 0:
            await asyncio.sleep(self._delay_seconds)
        return True


class _FakeFailingRedis:
    async def ping(self) -> bool:
        raise RedisError("simulated redis down")


class _FakeHangingRedis:
    async def ping(self) -> bool:
        await asyncio.sleep(5.0)
        return True


@pytest.mark.unit
async def test_healthz_returns_200_with_request_id() -> None:
    app = create_app(make_test_settings())
    async with lifespan_client(app) as client:
        response = await client.get("/healthz")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "uap-api",
        "version": "0.1.0",
    }
    assert "x-request-id" in response.headers


@pytest.mark.unit
async def test_readyz_returns_200_when_dependencies_ok_and_checks_concurrently() -> None:
    app = create_app(make_test_settings(readyz_timeout_seconds=2.0))
    async with lifespan_client(app) as client:
        # Why: each check sleeps 0.35s so total <0.65s proves concurrent asyncio.gather.
        app.state.db_engine = _FakeHealthyEngine(delay_seconds=0.35)
        app.state.redis_client = _FakeHealthyRedis(delay_seconds=0.35)

        start = time.perf_counter()
        response = await client.get("/readyz")
        elapsed = time.perf_counter() - start

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "checks": {"postgres": "ok", "redis": "ok"},
    }
    assert elapsed < 0.65


@pytest.mark.unit
async def test_readyz_returns_503_when_redis_is_unreachable() -> None:
    app = create_app(make_test_settings(readyz_timeout_seconds=0.5))
    async with lifespan_client(app) as client:
        app.state.db_engine = _FakeHealthyEngine()
        app.state.redis_client = _FakeFailingRedis()

        response = await client.get("/readyz", headers={"X-Request-ID": "req-redis-down"})

    assert response.status_code == 503
    body = response.json()
    assert body["error"]["code"] == "dependency_unavailable"
    assert body["error"]["request_id"] == "req-redis-down"
    assert body["error"]["details"] == [
        {"field": "postgres", "message": "ok", "code": "ok"},
        {"field": "redis", "message": "unavailable", "code": "unavailable"},
    ]


@pytest.mark.unit
async def test_readyz_returns_503_when_postgres_is_unreachable() -> None:
    app = create_app(make_test_settings(readyz_timeout_seconds=0.5))
    async with lifespan_client(app) as client:
        app.state.db_engine = _FakeFailingEngine()
        app.state.redis_client = _FakeHealthyRedis()

        response = await client.get("/readyz")

    assert response.status_code == 503
    body = response.json()
    assert body["error"]["code"] == "dependency_unavailable"
    assert body["error"]["details"] == [
        {"field": "postgres", "message": "unavailable", "code": "unavailable"},
        {"field": "redis", "message": "ok", "code": "ok"},
    ]


@pytest.mark.unit
async def test_readyz_returns_503_when_dependency_times_out() -> None:
    app = create_app(make_test_settings(readyz_timeout_seconds=0.15))
    async with lifespan_client(app) as client:
        app.state.db_engine = _FakeHealthyEngine()
        app.state.redis_client = _FakeHangingRedis()

        start = time.perf_counter()
        response = await client.get("/readyz")
        elapsed = time.perf_counter() - start

    assert response.status_code == 503
    assert elapsed < 1.0


@pytest.mark.integration
async def test_readyz_returns_200_against_live_postgres_and_redis() -> None:
    settings = Settings()
    app = create_app(settings)
    async with lifespan_client(app) as client:
        response = await client.get("/readyz")

    if response.status_code != 200:
        pytest.fail(
            "Integration test requires live PostgreSQL and Redis "
            "(start via `make infra-up`): "
            f"status={response.status_code}, body={response.text}"
        )

    assert response.json() == {
        "status": "ready",
        "checks": {"postgres": "ok", "redis": "ok"},
    }


@pytest.mark.integration
async def test_db_engine_sets_application_name_on_live_postgres() -> None:
    settings = Settings()
    app = create_app(settings)
    async with lifespan_client(app):
        engine: AsyncEngine = app.state.db_engine
        try:
            async with engine.connect() as conn:
                result = await conn.execute(text("SELECT current_setting('application_name')"))
                app_name = result.scalar_one()
        except OSError as exc:
            pytest.fail(
                "Integration test requires live PostgreSQL "
                f"(start via `make infra-up`): {type(exc).__name__}"
            )

    assert app_name == settings.app_name
