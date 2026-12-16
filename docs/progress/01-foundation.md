# Slice 01 Progress Report — Foundation

## 1. Summary

Slice 1 delivers the `uap` monorepo foundation across `apps/api`, `apps/web`, `infra`, `scripts`, `docs`, and GitHub Actions CI.
The FastAPI backend provides an app factory, environment-validated `Settings` with production CORS fail-closed checks, structlog JSON logging with secret redaction, pure ASGI `RequestIDMiddleware` supporting SSE streams, unified `ApiErrorResponse` handling, async SQLAlchemy 2 + Alembic baseline migration, and `/healthz` + concurrent `/readyz` probes.
Local Compose (`uap` project) runs `pgvector/pgvector:pg17` and `redis:8-alpine` bound to `127.0.0.1` on non-default ports (`55432`, `56379`) using `.env` credentials.
The minimal Next.js App Router frontend builds under strict TypeScript + ESLint and targets `/healthz` with zero UI libraries.
All Windows and Linux backend checks, Alembic up/down migrations, `make check`, `actionlint`, `gitleaks`, and non-root Docker build passed; live interactive Chrome rendering could not attach because Chrome remote debugging (`DevToolsActivePort`) was unavailable on the host.

## 2. What Was Built

```text
.
├── .editorconfig
├── .env.example
├── .gitattributes
├── .gitignore
├── .pre-commit-config.yaml
├── .python-version                         # 3.13
├── .github/workflows/ci.yml                # Hardened CI (actionlint, gitleaks, backend, web)
├── AGENTS.md
├── Makefile                                # Cross-platform targets (setup, dev, infra-*, migrate*, lint, typecheck, test, check)
├── README.md
├── apps/
│   ├── api/
│   │   ├── Dockerfile                      # Multi-stage python:3.13-slim non-root (uid 10001)
│   │   ├── alembic.ini
│   │   ├── alembic/
│   │   │   ├── env.py                      # Async Alembic configured via Settings
│   │   │   ├── script.py.mako
│   │   │   └── versions/0001_baseline.py   # Empty baseline revision
│   │   ├── pyproject.toml
│   │   ├── uv.lock                         # 54 locked transitive packages
│   │   ├── src/uap_api/
│   │   │   ├── __init__.py
│   │   │   ├── main.py                     # create_app factory & lifespan
│   │   │   ├── api/{__init__.py,health.py,router.py}
│   │   │   ├── core/{__init__.py,config.py,errors.py,logging.py,middleware.py}
│   │   │   ├── db/{__init__.py,base.py,session.py}
│   │   │   └── {channels,domain,graphs,knowledge,llm,runtime,tools,usage,vault}/__init__.py
│   │   └── tests/
│   │       ├── __init__.py
│   │       ├── conftest.py
│   │       ├── test_config_and_cors.py
│   │       ├── test_health.py
│   │       └── test_middleware_and_logging.py
│   └── web/
│       ├── eslint.config.mjs               # Strict @typescript-eslint/no-explicit-any error
│       ├── next.config.ts
│       ├── package-lock.json               # 410 locked npm packages
│       ├── package.json
│       ├── tsconfig.json                   # strict, noImplicitAny, noUncheckedIndexedAccess
│       └── src/
│           ├── app/{globals.css,layout.tsx,page.tsx}
│           └── components/api-status.tsx
├── docs/
│   ├── ARCHITECTURE.md                     # Moved from root; Slice 1 markers updated
│   ├── PLAN.md                             # Moved from root; Slice 1 corrections & status updated
│   ├── PRODUCT.md                          # Moved from root
│   ├── decisions/ADR-0001-stack.md
│   └── progress/01-foundation.md
├── infra/docker-compose.dev.yml            # project: uap; pgvector:pg17 + redis:8-alpine
└── scripts/
    ├── bootstrap_env.py
    ├── install_hooks.py
    └── run_dev.py
```

## 3. Decisions and Deviations From the Plan

1. **PostgreSQL 17 (`pgvector/pgvector:pg17`) instead of `pg19`:** Changed per approval correction B.1 because managed Postgres offerings and extensions lag brand-new majors and the production hosting target is still undecided. Recorded the matching policy in `docs/decisions/ADR-0001-stack.md` and updated `docs/PLAN.md`.
2. **Non-default Compose ports and `name: uap`:** Bound Postgres to `127.0.0.1:55432` and Redis to `127.0.0.1:56379`, reading credentials strictly from `.env`.
3. **Pure ASGI `RequestIDMiddleware` + `ServerErrorMiddleware` header sync:** Used a pure ASGI middleware instead of Starlette `BaseHTTPMiddleware` for future SSE streaming. Testing `500` error handling revealed that FastAPI/Starlette's `ServerErrorMiddleware` runs outside user middlewares, so `_error_response` and `handle_unexpected_error` in `core/errors.py` also attach `X-Request-ID` and log `request_id`.
4. **Web toolchain compatibility downgrade (`eslint@9.39.5`, `typescript@6.0.3`):** `eslint-config-next@16.5.2` and `typescript-eslint@8.76.0` declare peer dependency `typescript >=4.8.4 <6.1.0` (blocking `typescript@7.0.2`), and `eslint-plugin-react`, `eslint-plugin-import`, and `eslint-plugin-jsx-a11y` pulled by `eslint-config-next@16.5.2` only declare support up to `eslint@^9` (causing `ERESOLVE` peer overrides with `eslint@10.17.0`). Selected `typescript@6.0.3` and `eslint@9.39.5` — the newest combination with zero peer dependency conflicts under `next@16.5.2` and `eslint-config-next@16.5.2`.
5. **CI binary pinning for `actionlint` and `gitleaks`:** `rhysd/actionlint` provides no `action.yml`, and `gitleaks/gitleaks-action` requires a paid `GITLEAKS_LICENSE` for organization repos. Downloaded official `v1.7.12` (`actionlint`) and `v8.30.1` (`gitleaks`) release archives verified via hardcoded SHA256 checksums, while pinning `actions/checkout`, `actions/setup-node`, and `astral-sh/setup-uv` to full commit SHAs.
6. **Pre-commit Ruff path resolution:** Added `known-first-party = ["uap_api"]` and both `tests/**/*.py` and `apps/api/tests/**/*.py` to `[tool.ruff.lint.per-file-ignores]` so `pre-commit` from repo root matches `make lint` from `apps/api`.
7. **Git history note:** While `apps/api` tests were running, commit `07ee750` (`foundation`) was committed and pushed to `origin/main` externally before the final web lint/lockfile fixes and docs commits. History was left untouched; subsequent fixes, docs, and this report are committed cleanly on top and tagged `slice-01`.

## 4. Versions Pinned and New Dependencies

### Local Tools Installed (user-scoped via `scoop`, approved)
- `uv 0.13.16`, `GNU Make 4.4.1`, `actionlint 1.17.1`

### Backend Direct & Locked Versions (`apps/api/pyproject.toml` & `apps/api/uv.lock`, 54 packages)
- **Runtime (9):** `alembic==1.20.1` (async DB migrations), `asyncpg==0.32.0` (async Postgres driver), `fastapi==0.168.1` (ASGI API), `pydantic==2.14.4` (validation), `pydantic-settings==2.16.4` (env config), `redis==8.2.1` (async Redis client), `sqlalchemy==2.1.10` (`[asyncio]` ORM/engine), `structlog==26.1.0` (JSON logging), `uvicorn==0.57.0` (`[standard]` ASGI server).
- **Dev (6):** `httpx==0.29.0` (ASGI test client), `mypy==2.4.1` (strict typing), `pre-commit==4.7.0` (git hooks), `pytest==9.2.0` (tests), `pytest-asyncio==1.5.0` (async tests), `ruff==0.17.7` (linter/formatter).
- **Full `uv.lock` (54 packages):** `alembic==1.20.1`, `annotated-doc==0.0.7`, `annotated-types==0.8.0`, `anyio==4.16.0`, `ast-serialize==0.13.1`, `asyncpg==0.32.0`, `certifi==2026.11.20`, `cfgv==3.5.0`, `click==8.5.1`, `colorama==0.4.6`, `distlib==0.4.5`, `fastapi==0.168.1`, `filelock==4.6.1`, `greenlet==3.5.6`, `h11==0.16.0`, `httpcore==1.0.9`, `httptools==0.9.0`, `httpx==0.29.0`, `identify==2.6.20`, `idna==3.22`, `iniconfig==2.3.1`, `librt==0.17.0`, `mako==1.4.3`, `markupsafe==3.0.4`, `mypy==2.4.1`, `mypy-extensions==1.2.0`, `nodeenv==1.12.0`, `opentelemetry-api==1.46.1`, `packaging==26.4`, `pathspec==1.1.1`, `platformdirs==4.15.1`, `pluggy==1.7.0`, `pre-commit==4.7.0`, `pydantic==2.14.4`, `pydantic-core==2.50.5`, `pydantic-settings==2.16.4`, `pygments==2.21.0`, `pytest==9.2.0`, `pytest-asyncio==1.5.0`, `python-discovery==1.9.14`, `python-dotenv==1.2.4`, `pyyaml==6.0.5`, `redis==8.2.1`, `ruff==0.17.7`, `sqlalchemy==2.1.10`, `starlette==1.10.0`, `structlog==26.1.0`, `typing-extensions==4.16.0`, `typing-inspection==0.4.5`, `uvicorn==0.57.0`, `uvloop==0.24.0`, `virtualenv==21.18.1`, `watchfiles==1.3.0`, `websockets==17.4`.

### Web Direct & Locked Versions (`apps/web/package.json` & `apps/web/package-lock.json`, 410 packages)
- `@types/node==26.6.12`, `@types/react==19.3.4`, `@types/react-dom==19.3.0`, `eslint==9.39.5`, `eslint-config-next==16.5.2`, `next==16.5.2`, `react==19.3.1`, `react-dom==19.3.1`, `typescript==6.0.3`.

### Infra, Hooks & CI Pins
- Docker images: `pgvector/pgvector:pg17`, `redis:8-alpine`, `python:3.13-slim`, `ghcr.io/astral-sh/uv:0.13.16`.
- GitHub Actions: `actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1`, `actions/setup-node@8fccf151e3ba8038c300f83b40c8fd1e94f9c5ce # v7.2.0`, `astral-sh/setup-uv@36300bab3f61b84e19f32b6bd26b7897f3c7e951 # v10.4.2`.
- Pre-commit hooks (`.pre-commit-config.yaml`): `pre-commit-hooks@3e8a8703264a2f4a69428a0aa4dcb512790b2c8c # v6.0.0`, `ruff-pre-commit@38633d9dcfcefeec97cfd6ca7d3466f08dd696d4 # v0.17.7`, `gitleaks@83d9cd684c87d95d656c1458ef04895a7f1cbd8e # v8.30.1`.
  - **Justification for `gitleaks`:** Adds content-based secret pattern scanning across commits and tracked files alongside `detect-private-key`, preventing accidental credential or BYOK key leaks in commits and CI.

## 5. Acceptance Criteria

1. **`make setup` works from a clean checkout — PASS**
   - Command: `make setup`
   - Output:
     ```text
     uv run --no-project python scripts/bootstrap_env.py
     uv sync --directory apps/api --locked
     Resolved 55 packages in 25ms
     Checked 54 packages in 412ms
     uv run --directory apps/api python ../../scripts/install_hooks.py
     pre-commit installed at .git\hooks\pre-commit
     npm --prefix apps/web ci
     added 410 packages in 2m
     ```

2. **Compose gives healthy Postgres and Redis — PASS**
   - Command: `docker compose --env-file .env -f infra/docker-compose.dev.yml ps`
   - Output:
     ```text
     NAME             IMAGE                    SERVICE    STATUS                    PORTS
     uap-postgres-1   pgvector/pgvector:pg17   postgres   Up 27 minutes (healthy)   127.0.0.1:55432->5432/tcp
     uap-redis-1      redis:8-alpine           redis      Up 13 minutes (healthy)   127.0.0.1:56379->6379/tcp
     ```

3. **`make check` passes — PASS**
   - Command: `make check` (runs `lint`, `typecheck`, `test`, `npm --prefix apps/web run build`)
   - Output:
     ```text
     uv run --directory apps/api ruff check src tests ../../scripts -> All checks passed!
     uv run --directory apps/api ruff format --check src tests ../../scripts -> 30 files already formatted
     npm --prefix apps/web run lint -> eslint . (0 errors)
     uv run --directory apps/api mypy src tests ../../scripts -> Success: no issues found in 30 source files
     npm --prefix apps/web run typecheck -> tsc --noEmit (0 errors)
     uv run --directory apps/api pytest -> 15 passed in 4.01s
     npm --prefix apps/web run build -> Compiled successfully in 3.0s; Finished TypeScript in 5.1s
     ```

4. **`/healthz` 200; `/readyz` 200 with both deps; 503 with Redis stopped — PASS**
   - Command: Live uvicorn `127.0.0.1:8000` probed via `Invoke-WebRequest` while toggling `docker compose ... stop/start redis`
   - Output:
     ```text
     healthz (deps up): 200 {"status":"ok","service":"uap-api","version":"0.1.0"}
     readyz (deps up): 200 {"status":"ready","checks":{"postgres":"ok","redis":"ok"}}
     readyz (redis stopped): 503  (duration_ms: 2019.05, reason_type: TimeoutError)
     healthz (redis stopped): 200 {"status":"ok","service":"uap-api","version":"0.1.0"}
     readyz (redis restored): 200 {"status":"ready","checks":{"postgres":"ok","redis":"ok"}}
     ```

5. **`alembic upgrade head` and `downgrade base` succeed — PASS**
   - Command: `uv run --directory apps/api alembic upgrade head && downgrade base && upgrade head`
   - Output:
     ```text
     INFO  [alembic.runtime.migration] Running upgrade  -> 0001_baseline, Baseline empty migration for uap schema initialization.
     INFO  [alembic.runtime.migration] Running downgrade 0001_baseline -> , Baseline empty migration for uap schema initialization.
     INFO  [alembic.runtime.migration] Running upgrade  -> 0001_baseline, Baseline empty migration for uap schema initialization.
     ```

6. **Web builds and displays API status — PARTIAL (Build + HTTP/CORS PASS; interactive Chrome DOM check NOT VERIFIED)**
   - Commands: `npm --prefix apps/web run build` + live `next start` (`127.0.0.1:3000`) & `uvicorn` (`127.0.0.1:8000`) probed via `Invoke-WebRequest` + `browser` subagent attempt
   - Output:
     ```text
     WEB_STATUS: 200 | WEB_CONTAINS_TITLE: True | WEB_CONTAINS_ENDPOINT: True
     API_STATUS: 200 | API_CORS: http://127.0.0.1:3000 | API_BODY: {"status":"ok","service":"uap-api","version":"0.1.0"}
     Browser subagent error: Could not find DevToolsActivePort (Chrome remote debugging disabled on host) -> interactive client-side UI rendering NOT VERIFIED.
     ```

7. **CI YAML is valid (`actionlint`) — PASS**
   - Command: `actionlint -verbose`
   - Output: `Found total 0 errors in 277 ms for .github\workflows\ci.yml`

8. **No secrets committed; `.env` ignored — PASS**
   - Command: `git status --ignored` and `uv run --directory apps/api pre-commit run --all-files`
   - Output: `.env` listed under `Ignored files`; `detect private key...Passed`; `Detect hardcoded secrets (gitleaks)...Passed`.

9. **`docker build` of `apps/api` succeeds; container runs as non-root (`id -u` != 0) — PASS**
   - Command: `docker build -t uap-api:slice-01 apps/api` and `docker run --rm uap-api:slice-01 id -u && id`
   - Output: `10001` and `uid=10001(uap) gid=10001(uap) groups=10001(uap)`.

10. **Log redaction test (`authorization`, `api_key`, `token`, `password`) — PASS**
    - Command: `uv run --directory apps/api pytest tests/test_middleware_and_logging.py -k redaction` (run inside full `pytest`)
    - Output: `test_log_redaction_strips_sensitive_keys PASSED` (zero plaintext values emitted; fields replaced with `[REDACTED]`).

11. **CORS tests and production-config tests pass — PASS**
    - Command: `uv run --directory apps/api pytest tests/test_config_and_cors.py` (run inside full `pytest`)
    - Output: `tests/test_config_and_cors.py ....` (`4 passed` — allowed vs disallowed origin, production empty/wildcard rejection, URL secret masking, 500 sanitization).

12. **Backend checks inside Linux container — PASS**
    - Command: `docker run --rm --network uap_default ... python:3.13-slim` executing `bootstrap_env.py`, `uv sync --locked`, `ruff check`, `ruff format --check`, `mypy`, `make migrate`, `make migrate-down`, `make migrate`, `make test`
    - Output: `platform linux -- Python 3.13.18`, `All checks passed!`, `30 files already formatted`, `Success: no issues found in 30 source files`, `15 passed in 3.20s`.

## 6. Tests

- **Total:** `15 passed` (`13` `@pytest.mark.unit`, `2` `@pytest.mark.integration`).
- **Notable test cases:**
  - `test_health.py`: `/healthz` 200 + `X-Request-ID`, concurrent `/readyz` checks completing in `<0.65s` with two `0.35s` simulated dependencies, 503 on fake failing Redis / failing Postgres / hanging dependency timeout (`<1.0s`), live Postgres+Redis `/readyz` 200, live Postgres `application_name == "uap-api"` verification (integration tests explicitly `pytest.fail` when live deps are down).
  - `test_middleware_and_logging.py`: UUID4 generation, valid `X-Request-ID` propagation, newline header injection rejection, SSE `StreamingResponse` `X-Request-ID` header + per-chunk `request_id` log correlation, key redaction across `authorization`/`api_key`/`token`/`password` + nested dicts, 404 unified error envelope.
  - `test_config_and_cors.py`: production CORS empty/wildcard rejection, `SecretStr` `repr` masking, allowed vs disallowed `Origin` CORS headers, unhandled 500 returning sanitized `ApiErrorResponse` with `X-Request-ID` and zero traceback/message leakage.

## 7. Security Notes

- `Settings` wraps `database_url` and `redis_url` in `SecretStr` (no credential defaults in code) and fails startup if `ENV=production` has empty or wildcard `CORS_ORIGINS`.
- `RequestIDMiddleware` validates `X-Request-ID` against `^[A-Za-z0-9._-]{1,128}$` to prevent log/header injection.
- `core/errors.py` strips stack traces and internal exception details from all HTTP responses (`ApiErrorResponse`), logging details internally only.
- `core/logging.py` redacts secret keys before serialization; `gitleaks` and `detect-private-key` run in both `.pre-commit-config.yaml` and CI.
- Compose binds Postgres and Redis only to `127.0.0.1` using env-file credentials; Docker runtime image runs as non-root `uid=10001`.
- No tenant tables, auth endpoints, or BYOK vault exist yet (deferred to Slices 3–4).

## 8. Known Issues / Tech Debt

- Interactive browser execution of `ApiStatus` client-side fetch (`http://127.0.0.1:3000` → `http://127.0.0.1:8000/healthz`) is `NOT VERIFIED` in Chrome because Chrome DevTools remote debugging was not enabled on the host (`DevToolsActivePort` missing); verified build, SSR HTML serving, and API CORS response separately.
- `make dev` (`scripts/run_dev.py`) compiles/lints cleanly and shares identical process logic, though interactive Ctrl+C multi-process terminal teardown was not manually exercised in a TTY session (`NOT VERIFIED`).
- `apps/api/pyproject.toml` was verified with `make check` and `pre-commit`; `scripts/` helper tests are limited to static `ruff` + `mypy` + real execution of `bootstrap_env.py`, `install_hooks.py`, and `make` targets (`run_dev.py` execution `NOT VERIFIED`).

## 9. Fixes

*(None yet.)*

## 10. Suggested Next Steps

1. Review this report and verify `http://127.0.0.1:3000` visually via `make dev` in a local browser.
2. Once satisfied, update `docs/PLAN.md` Slice 1 status to `DONE` and move `IN PROGRESS` to **Slice 2 — Agent Spec v1**.
