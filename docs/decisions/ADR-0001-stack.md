# ADR-0001: Slice 1 Foundation Stack & Tooling

- **Status:** Accepted
- **Date:** 2026-12-16
- **Context:** Slice 1 establishes the monorepo skeleton, developer environment, CI pipeline, and minimal runtime/UI health checks for `uap`.

## Decisions

1. **API & Validation (`FastAPI` + `Pydantic v2` + `pydantic-settings` + `uvicorn`):**
   - Async FastAPI app factory (`create_app`) with lifespan-managed engine/Redis clients stored on `app.state` (avoiding global mutable state).
   - Pure ASGI `RequestIDMiddleware` instead of Starlette `BaseHTTPMiddleware` so future SSE streaming responses (Slice 5+) flow unbuffered while retaining `X-Request-ID` headers and structured log context.
   - `Settings` loaded strictly from environment with `SecretStr` for connection DSNs and fail-closed `ENV=production` validation requiring an explicit non-wildcard `CORS_ORIGINS` allowlist.

2. **Database & Migrations (`PostgreSQL 17 + pgvector`, `SQLAlchemy 2 async`, `asyncpg`, `Alembic`):**
   - Pin `pgvector/pgvector:pg17` in dev Compose and GitHub Actions CI rather than brand-new majors (`pg19`) because managed cloud PostgreSQL offerings and extensions lag new major releases and the production hosting target is still undecided.
   - **Policy:** Dev/CI PostgreSQL major version must match the production target; upgrade deliberately via an explicit ADR and migration verification.
   - Async SQLAlchemy engine configured with `pool_pre_ping=True`, explicit pool size/overflow/timeouts, `application_name="uap-api"`, and `expire_on_commit=False`.

3. **Cache & Readiness (`Redis 8`):**
   - Pin `redis:8-alpine` in dev Compose and CI with explicit socket connect/read timeouts.
   - `/readyz` runs Postgres (`SELECT 1`) and Redis (`PING`) checks concurrently (`asyncio.gather`) within a 2.0s default timeout and maps failures to the unified `ApiErrorResponse` (HTTP 503) without leaking connection strings or stack traces.
   - Compose project `uap` binds services exclusively to `127.0.0.1` on non-default dev host ports (`55432`, `56379`) and reads credentials from `.env`.

4. **Observability (`structlog`):**
   - JSON structured logging (`merge_contextvars`, ISO UTC timestamps) bridged with stdlib loggers (`uvicorn`, `sqlalchemy`).
   - Built-in redaction processor scrubs sensitive keys (`authorization`, `api_key`, `token`, `password`, `*secret*`, `*key*`, `database_url`, `redis_url`) prior to serialization.

5. **Web Frontend (`Next.js App Router` + `React 19` + strict `TypeScript` + `ESLint`):**
   - Minimal status page polling `/healthz` with zero UI libraries.
   - Pinned `next@16.5.2`, `react@19.3.1`, `typescript@6.0.3`, `eslint@9.39.5`, and `eslint-config-next@16.5.2` — the newest mutually compatible combination officially supported by `eslint-config-next` (`typescript <6.1.0`) and its underlying ESLint plugins (`eslint <=9`).

6. **Tooling, Cross-Platform Scripts, & Hardened CI:**
   - Python toolchain pinned to `3.13` via `.python-version`, `apps/api/Dockerfile`, and CI; managed with `uv`, `ruff` (enforcing `E, F, I, B, UP, S, ASYNC, SIM, C4, PT, RUF, T20, BLE` with `S101` relaxed only for tests), `mypy --strict`, and `pytest` (`unit` and `integration` markers).
   - Cross-platform `Makefile` delegates non-trivial filesystem/process work to Python scripts in `scripts/` so commands behave identically on Windows (`cmd`/PowerShell) and Linux.
   - Secret scanning enforced via `detect-private-key` and `gitleaks` in `.pre-commit-config.yaml` and CI alongside `actionlint`, least-privilege `permissions: contents: read`, `concurrency` cancellation, job `timeout-minutes`, and full commit-SHA pinning of third-party GitHub Actions.

## Consequences

- Zero platform-specific shell assumptions in `Makefile`; CI and local dev share identical DB/Redis images and lockfiles (`apps/api/uv.lock`, `apps/web/package-lock.json`).
- Integration tests fail fast with actionable messages if Compose dependencies are unreachable instead of silently skipping.

## Decisions Still Pending (Human Decides; Deferred)

Project name · Auth provider (Slice 10) · Celery vs Arq (Slice 6) · Embeddings approach (Slice 6) · Tracing backend (Slice 11) · Payments provider (Slice 12) · Hosting target.
