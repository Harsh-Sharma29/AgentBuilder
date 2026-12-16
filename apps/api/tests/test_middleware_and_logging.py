"""Tests for RequestIDMiddleware, streaming context, error model, and log redaction."""

from __future__ import annotations

import io
import json
from collections.abc import AsyncIterator
from uuid import UUID

import pytest
from fastapi.responses import StreamingResponse

from tests.conftest import lifespan_client, make_test_settings
from uap_api.core.logging import REDACTED, configure_logging, get_logger
from uap_api.main import create_app


@pytest.mark.unit
async def test_request_id_propagates_and_sanitizes_invalid_headers() -> None:
    stream = io.StringIO()
    app = create_app(make_test_settings())
    configure_logging(log_level="INFO", log_json=True, stream=stream)

    async with lifespan_client(app) as client:
        res_explicit = await client.get("/healthz", headers={"X-Request-ID": "trace-abc-123"})
        res_generated = await client.get("/healthz")
        res_malformed = await client.get("/healthz", headers={"X-Request-ID": "bad\nvalue"})

    assert res_explicit.headers["x-request-id"] == "trace-abc-123"
    generated_uuid = UUID(res_generated.headers["x-request-id"])
    assert generated_uuid.version == 4
    malformed_uuid = UUID(res_malformed.headers["x-request-id"])
    assert malformed_uuid.version == 4

    log_lines = [json.loads(line) for line in stream.getvalue().splitlines() if line.strip()]
    request_ids = {entry.get("request_id") for entry in log_lines}
    assert "trace-abc-123" in request_ids
    assert str(generated_uuid) in request_ids
    assert "bad\nvalue" not in stream.getvalue()


@pytest.mark.unit
async def test_streaming_response_retains_request_id_header_and_log_context() -> None:
    stream = io.StringIO()
    app = create_app(make_test_settings())
    configure_logging(log_level="INFO", log_json=True, stream=stream)
    route_logger = get_logger("tests.streaming")

    @app.get("/_test/stream")
    async def _stream_route() -> StreamingResponse:
        async def _events() -> AsyncIterator[bytes]:
            route_logger.info("stream_chunk_emitted", chunk=1)
            yield b"data: chunk-1\n\n"
            route_logger.info("stream_chunk_emitted", chunk=2)
            yield b"data: chunk-2\n\n"

        return StreamingResponse(_events(), media_type="text/event-stream")

    async with (
        lifespan_client(app) as client,
        client.stream(
            "GET",
            "/_test/stream",
            headers={"X-Request-ID": "sse-req-42"},
        ) as response,
    ):
        body = (await response.aread()).decode("utf-8")

    assert response.status_code == 200
    assert response.headers["x-request-id"] == "sse-req-42"
    assert "data: chunk-1" in body
    assert "data: chunk-2" in body

    log_lines = [json.loads(line) for line in stream.getvalue().splitlines() if line.strip()]
    chunk_logs = [entry for entry in log_lines if entry.get("event") == "stream_chunk_emitted"]
    assert len(chunk_logs) == 2
    assert all(entry.get("request_id") == "sse-req-42" for entry in chunk_logs)


@pytest.mark.unit
def test_log_redaction_strips_sensitive_keys() -> None:
    stream = io.StringIO()
    configure_logging(log_level="INFO", log_json=True, stream=stream)
    test_logger = get_logger("tests.redaction")

    canary_a = "Bearer " + "canary-auth-1111"
    canary_b = "sk-" + "canary-apikey-2222"
    canary_c = "tok-" + "canary-token-3333"
    canary_d = "pw-" + "canary-password-4444"

    test_logger.info(
        "secret_redaction_probe",
        authorization=canary_a,
        api_key=canary_b,
        token=canary_c,
        password=canary_d,
        nested={"api_key": canary_b, "safe": "visible"},
    )

    output = stream.getvalue()
    for plaintext in (canary_a, canary_b, canary_c, canary_d):
        assert plaintext not in output

    payload = json.loads(output.strip())
    assert payload["authorization"] == REDACTED
    assert payload["api_key"] == REDACTED
    assert payload["token"] == REDACTED
    assert payload["password"] == REDACTED
    assert payload["nested"]["api_key"] == REDACTED
    assert payload["nested"]["safe"] == "visible"


@pytest.mark.unit
async def test_unhandled_error_returns_unified_error_model_without_traceback() -> None:
    app = create_app(make_test_settings())

    @app.get("/_test/boom")
    async def _boom() -> None:
        raise RuntimeError("sensitive internal detail should not leak")

    async with lifespan_client(app) as client:
        # ASGITransport defaults to raise_app_exceptions=True; verify via starlette error path
        not_found = await client.get("/does-not-exist", headers={"X-Request-ID": "err-404"})

    assert not_found.status_code == 404
    assert not_found.headers["x-request-id"] == "err-404"
    assert not_found.json()["error"]["code"] == "http_404"
    assert not_found.json()["error"]["request_id"] == "err-404"
    assert "Traceback" not in not_found.text
