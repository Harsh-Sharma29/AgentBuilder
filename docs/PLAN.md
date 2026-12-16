# PLAN — uap

Only the slice marked **IN PROGRESS** is active. The developer moves the marker after reviewing the report. Status values: TODO · IN PROGRESS · DONE.

## Status
| # | Slice | Status | Tag |
|---|---|---|---|
| 1 | Foundation | IN PROGRESS (awaiting review) | slice-01 |
| 2 | Agent Spec v1 | TODO | |
| 3 | Database + tenancy | TODO | |
| 4 | Key vault | TODO | |
| 5 | Runtime core (`qa` graph) | TODO | |
| 6 | Knowledge base | TODO | |
| 7 | Telegram channel | TODO | |
| 8 | Cost controls | TODO | |
| 9 | Builder agent | TODO | |
| 10 | Web app | TODO | |
| 11 | Evals, observability, hardening | TODO | |
| 12 | Billing + beta readiness | TODO | |

## Decisions pending (human decides; never assume)
Project name · auth provider (slice 10) · Celery vs Arq (slice 6) · embeddings approach (slice 6) · tracing backend (slice 11) · payments provider (slice 12) · hosting target.

## Rules for every slice
- Follow `AGENTS.md`. Plan first and wait for approval. Do only this slice.
- Acceptance criteria must be run, with real trimmed output in the report. Not run = `NOT VERIFIED`.
- `make check` green; migrations upgrade and downgrade; no secrets in git.
- Update `docs/ARCHITECTURE.md` markers ([P] → [I]) for what was implemented.

## Progress report template (`docs/progress/NN-<slug>.md`)
1. Summary (5 lines)
2. What was built (new/changed file tree)
3. Decisions and deviations from the plan, with reasons
4. Versions pinned and new dependencies, each justified
5. Acceptance criteria: for each, the command run, trimmed REAL output, and PASS / FAIL / NOT VERIFIED
6. Tests: counts, notable cases, coverage if available
7. Security notes: secrets handling, tenant isolation, new attack surface
8. Known issues / tech debt
9. Fixes (appended later by FIX prompts)
10. Suggested next steps

---

## Slice 1 — Foundation
**Goal:** a clean, verifiable monorepo skeleton.
**Scope:**
- Layout from ARCHITECTURE section 3: `apps/api`, `apps/web`, `infra`, `docs`, CI, Makefile, pre-commit, `.env.example`, README.
- API: app factory, pydantic-settings config (`ENV` enum `development|test|production`, fail-closed production CORS allowlist), structlog JSON logging with secret redaction and pure ASGI request-id middleware, `GET /healthz`, `GET /readyz` (concurrent Postgres and Redis checks with 2s timeout, 503 when either is down), consistent error model, async SQLAlchemy session setup (`pool_pre_ping`, timeouts, `application_name`, `expire_on_commit=False`), Alembic initialised (async) with an empty baseline migration.
- Dev infra: `infra/docker-compose.dev.yml` (project `uap`) with `pgvector/pgvector:pg17` (matching production stability target per ADR-0001) and `redis:8-alpine`; healthchecks, named volumes, env-file credentials, non-default ports (`55432`, `56379`) bound to `127.0.0.1`.
- Web: minimal Next.js page that shows API `/healthz` status. ESLint + strict TypeScript. No UI libraries.
- Quality gates: cross-platform Makefile targets `setup dev lint typecheck test check` (with Python helpers in `scripts/`); `pytest` `unit` and `integration` markers; tests for healthz, readyz OK/503/timeout/concurrency, pure ASGI request-id + streaming propagation, log redaction, CORS, and production config checks.
- CI: hardened workflow (`permissions: contents: read`, concurrency, `timeout-minutes`, SHA-pinned actions), `actionlint` + `gitleaks` secret scan job, backend job (uv sync, ruff, mypy, alembic up/down/up, pytest with `pgvector/pgvector:pg17` and `redis:8-alpine` service containers), and web job (npm ci, lint, typecheck, build). No secrets required.
- Docs: README quickstart; `docs/decisions/ADR-0001-stack.md`.
**Out of scope:** auth, business tables, LangGraph code, LLM calls, Telegram, Celery, any UI beyond the status page.
**Acceptance:**
1. `make setup` works from a clean checkout.
2. Compose gives healthy Postgres and Redis.
3. `make check` passes.
4. `/healthz` 200; `/readyz` 200 with both deps; 503 with Redis stopped.
5. `alembic upgrade head` and `downgrade base` succeed.
6. Web builds and displays API status.
7. CI YAML is valid (use actionlint if available).
8. No secrets committed; `.env` ignored.
9. `docker build` of `apps/api` succeeds and runs as non-root (`id -u` != 0).
10. Log redaction test strips fake secrets under `authorization`, `api_key`, `token`, `password`.
11. CORS and production-config validation tests pass.
12. Backend checks verified inside a Linux container (`NOT VERIFIED` if infeasible).

## Slice 2 — Agent Spec v1
**Goal:** the single validated contract for every agent.
**Scope:** Pydantic v2 models per ARCHITECTURE section 4 (`AgentSpec`, `ModelConfig`, `ToolRef`, `ChannelRef`, `Policies`); JSON Schema export script and committed schema file; strict validation (unknown fields rejected, bounds on policy values, tool names against an allowlist registry stub); `spec_version` and an upgrader registry skeleton; human-readable summary renderer (spec → plain text); fixtures: 5 valid and 15 invalid specs; property-style tests for bounds.
**Out of scope:** database, runtime, LLM calls.
**Acceptance:** all fixtures behave as expected; schema export is deterministic (CI fails if the committed schema is stale); `fallback_models` validation rule is unit-tested with a provider-keys stub; mypy strict clean.

## Slice 3 — Database + tenancy
**Goal:** safe multi-tenant persistence.
**Scope:** tables `tenants`, `users`, `memberships`, `agents`, `agent_versions`, `audit_log`; Alembic migrations; repository layer requiring `TenantContext`; RLS policies with `SET LOCAL app.tenant_id` and an app DB role without BYPASSRLS; RBAC dependency (owner/admin/member); dev-only auth stub (header-based) that refuses to start when `ENV=production`; endpoints to create/list/get agents, create/publish agent versions (spec validated by Slice 2 models), version history.
**Out of scope:** real auth, provider keys, runtime.
**Acceptance:** migrations up/down; for every repository method and endpoint a cross-tenant test (read, list, update, delete) passes; raw SQL as the app role cannot cross tenants; published versions are immutable (test); dev stub cannot be enabled in production config (test).

## Slice 4 — Key vault
**Goal:** BYOK secrets handled correctly.
**Scope:** crypto module (AES-256-GCM envelope, data key per record, KEK provider abstraction: env-based for dev, KMS interface stub); `provider_keys` table; endpoints add / list (last4 only) / revoke / test (minimal provider call, faked in tests) / rotate KEK; decrypt only via a scoped context manager; audit log entries without secret values; safe `repr` for secret-bearing objects.
**Out of scope:** channel tokens (reuse later), runtime.
**Acceptance:** canary tests prove a planted fake key never appears in DB plaintext columns, logs, API responses, exception messages or `repr`; KEK rotation re-wraps data keys without changing ciphertext semantics (test); tenant isolation tests for all endpoints; revoked keys cannot be decrypted for use.

## Slice 5 — Runtime core (`qa` graph)
**Goal:** a durable, secure chat run for a `qa` agent without retrieval.
**Scope:** `AgentRuntime` interface; LLM factory (google, openai, anthropic) plus a deterministic fake provider for tests; `qa` graph template (persona + trimmed history window) following ARCHITECTURE section 5; Postgres checkpointer on its own pool with `setup()` in the migration/deploy step; thread-id helper; Redis per-thread lock (TTL + renewal, released on cancellation); conversations and messages tables; `POST /v1/agents/{id}/chat` with SSE streaming; state schema with `state_version`; `recursion_limit` from the spec; basic usage capture (tokens) stored for Slice 8.
**Out of scope:** retrieval, channels, builder, web UI.
**Acceptance (with the fake LLM):** two simultaneous messages on one thread serialize; crash/resume works from a checkpoint; step limit enforced; canary secret absent from checkpoint tables including metadata, logs and responses; state contains no secrets (test); tenant isolation tests; lock released when the client disconnects.

## Slice 6 — Knowledge base
**Goal:** grounded answers with citations.
**Scope:** upload endpoint (PDF, TXT, MD) and URL ingestion (SSRF-safe fetcher); validation and size limits; background ingestion job (decide Celery vs Arq and record an ADR); chunking; embeddings via the tenant's provider key; pgvector storage with HNSW and per-source model/dimension; retrieval node added to the `qa` graph; citations in responses; "no answer" threshold; delete source → delete chunks.
**Out of scope:** OCR, connectors (Drive/Notion), reranking.
**Acceptance:** ingestion → retrieval → cited answer works end-to-end with the fake embedding provider; SSRF tests (private IPs, redirects, DNS rebinding case) pass; cross-tenant retrieval impossible (test); oversized/invalid files rejected; deletion verified.

## Slice 7 — Telegram channel
**Goal:** a live agent on Telegram.
**Scope:** connect endpoint (bot token stored via vault); webhook registration with `secret_token`; webhook endpoint verifying the header; idempotency by `update_id`; normalized event model; private chat and group behaviour (groups: mention/reply/command); per-chat rate limit; message splitting and escaping; safe user-facing error messages; `/handoff` command; disconnect endpoint.
**Out of scope:** WhatsApp, voice, images, payments.
**Acceptance:** simulated Telegram updates drive full runs; duplicate updates are processed once; wrong secret is rejected; token never appears in logs or responses (canary); no real Telegram calls in CI.

## Slice 8 — Cost controls
**Goal:** users never get bill shock.
**Scope:** `usage_events` and versioned price table; cost estimates labelled as estimates; pre-call budget check and post-call recording; spend caps per agent and workspace; Redis token-bucket rate limits; kill switch (agent, workspace, global); step/token limits from spec clamped by plan; usage API (per agent, per day); 80% threshold event.
**Out of scope:** billing/invoicing, plans UI.
**Acceptance:** caps hold under concurrent requests (test); unknown model price uses a conservative default and flags it; kill switch stops new runs immediately and in-flight runs at the next step; fail-closed behaviour tested.

## Slice 9 — Builder agent
**Goal:** chat → valid, tested Agent Spec.
**Scope:** `builder` graph per ARCHITECTURE section 12; tools `ask_user`, `draft_spec`, `validate_spec`, `run_test_conversation`, `save_draft`, `publish`; validation-repair loop (max 3); auto-generated test conversations; 3 platform templates (FAQ bot, lead-capture bot, reminder bot); human-readable spec preview; explicit user confirmation before publish; eval harness with 30 fixed prompts and tracked metrics (valid-spec rate, test pass rate, average turns).
**Out of scope:** UI, new tools beyond the allowlist.
**Acceptance:** eval harness runs against the fake LLM in CI and optionally against a real model locally; builder cannot add non-allowlisted tools (test); prompt-injection attempts in user input do not change permissions (tests); publish requires confirmation (test).

## Slice 10 — Web app
**Goal:** the product UI end to end.
**Scope:** auth via the chosen managed provider (JWT verification in the API; dev stub disabled outside dev); workspace onboarding; provider-key wizard; builder chat UI with streaming; agent list, version history and rollback; test console; knowledge upload; Telegram connect wizard; usage/cost page; kill switch UI; empty/error/loading states; basic accessibility; Playwright smoke tests.
**Out of scope:** billing, widget, marketing site.
**Acceptance:** a new user can reach a live Telegram agent following the UI only (documented manual run); Playwright smoke passes; no secrets in client bundles or network responses.

## Slice 11 — Evals, observability, hardening
**Goal:** trust and operability.
**Scope:** tracing backend with redaction and per-tenant opt-out; audit-log review; OWASP API Top 10 checklist pass; `pip-audit` and `npm audit` in CI; prompt-injection regression suite; basic load test with documented targets; checkpoint retention job; backup and restore drill; runbooks (incident, leaked key, runaway cost, restore).
**Out of scope:** new features.
**Acceptance:** each checklist item has evidence; restore drill documented with timings; load test results recorded; redaction tests pass.

## Slice 12 — Billing + beta readiness
**Goal:** safe to onboard paying beta users.
**Scope:** plans and limits (agents, messages, knowledge size); billing provider integration in test mode; plan enforcement; web widget channel; Terms/Privacy placeholders marked "needs legal review"; account export and deletion; feature flags; status/health page; "Made with" badge on Free; release checklist.
**Out of scope:** agency plan, marketplace, WhatsApp.
**Acceptance:** upgrade/downgrade flows work in test mode; limits enforced (tests); deletion removes tenant data including vectors, checkpoints and keys (test); release checklist completed.
