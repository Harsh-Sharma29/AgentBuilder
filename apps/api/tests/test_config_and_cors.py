"""Tests for environment validation, secret masking, and CORS allowlist rules."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr, ValidationError

from tests.conftest import lifespan_client, make_test_settings
from uap_api.core.config import Environment, Settings
from uap_api.main import create_app


@pytest.mark.unit
def test_production_rejects_empty_or_wildcard_cors_origins() -> None:
    with pytest.raises(ValidationError, match="must not be empty in production"):
        make_test_settings(env=Environment.PRODUCTION, cors_origins=[])

    with pytest.raises(ValidationError, match="wildcard"):
        make_test_settings(env=Environment.PRODUCTION, cors_origins=["*"])

    with pytest.raises(ValidationError, match="wildcard"):
        make_test_settings(env=Environment.DEVELOPMENT, cors_origins=["*"])

    prod_settings = make_test_settings(
        env=Environment.PRODUCTION,
        cors_origins=["https://app.uap.example/"],
    )
    assert prod_settings.cors_origins == ["https://app.uap.example"]


@pytest.mark.unit
def test_settings_mask_database_and_redis_urls_in_repr() -> None:
    canary_db_pw = "canary-db-secret-8899"
    canary_redis_pw = "canary-redis-secret-7766"
    settings = Settings(
        _env_file=None,
        env=Environment.TEST,
        database_url=SecretStr(f"postgresql+asyncpg://uap:{canary_db_pw}@127.0.0.1:55432/uap"),
        redis_url=SecretStr(f"redis://:{canary_redis_pw}@127.0.0.1:56379/0"),
    )

    rendered = repr(settings)
    assert canary_db_pw not in rendered
    assert canary_redis_pw not in rendered


@pytest.mark.unit
async def test_cors_allows_configured_origin_and_blocks_disallowed_origin() -> None:
    app = create_app(make_test_settings(cors_origins=["https://console.uap.example"]))
    async with lifespan_client(app) as client:
        allowed = await client.get(
            "/healthz",
            headers={"Origin": "https://console.uap.example"},
        )
        disallowed = await client.get(
            "/healthz",
            headers={"Origin": "https://evil.attacker.example"},
        )

    assert allowed.status_code == 200
    assert allowed.headers.get("access-control-allow-origin") == "https://console.uap.example"
    assert disallowed.status_code == 200
    assert "access-control-allow-origin" not in disallowed.headers


@pytest.mark.unit
async def test_unhandled_500_returns_sanitized_json_without_stack_trace() -> None:
    app = create_app(make_test_settings())

    @app.get("/_test/crash")
    async def _crash() -> None:
        raise RuntimeError("canary-crash-detail-never-exposed")

    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app, raise_app_exceptions=False)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.get("/_test/crash", headers={"X-Request-ID": "req-500"})

    assert response.status_code == 500
    assert response.headers["x-request-id"] == "req-500"
    assert response.json() == {
        "error": {
            "code": "internal_error",
            "message": "Internal server error",
            "request_id": "req-500",
        }
    }
    assert "canary-crash-detail-never-exposed" not in response.text
    assert "Traceback" not in response.text
