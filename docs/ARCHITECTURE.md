# ARCHITECTURE — uap

Status legend: **[P]** planned · **[I]** implemented. Update markers as slices complete.

## 1. Overview
Components: Web app (Next.js) · API (FastAPI) · Runtime (LangGraph graphs behind `AgentRuntime`) · Key Vault · Knowledge service · Channel adapters (Telegram, web widget) · Usage/Cost service · Workers (ingestion, scheduled jobs) · PostgreSQL + pgvector · Redis.

Chat request path:
channel adapter → normalize event → dedupe (idempotency key) → resolve agent + pinned version → check kill switch, rate limit, spend cap → acquire per-thread Redis lock → build LLM client from decrypted key (memory only) → invoke compiled graph (`thread_id`, spec) → stream/collect output → persist messages + usage event → release lock → reply via channel adapter.

## 2. Stack and rationale
| Layer | Choice | Why |
|---|---|---|
| API | FastAPI (async) + Pydantic v2 | Typed boundaries; Spec models double as JSON Schema |
| Agent engine | LangGraph behind `AgentRuntime` | Durable state, interrupts, streaming; swappable behind our interface |
| DB | PostgreSQL + pgvector, SQLAlchemy 2 async, Alembic | One datastore for relational data and embeddings |
| Cache/locks/queues | Redis | Per-thread locks, rate limits, idempotency keys, dedupe |
| Background jobs | Celery or Arq (decide in slice 6) | Ingestion and scheduled jobs; chat path stays async in FastAPI |
| Web | Next.js (App Router), TypeScript strict | Dashboard, builder chat, test console |
| Auth | Managed auth provider (decide in slice 10); dev-only stub before that | Do not hand-roll auth |
| Observability | structlog JSON + correlation IDs; tracing backend decided in slice 11 | Redaction required |
| Infra | Docker, GitHub Actions, managed Postgres in prod | Simple and recoverable |

## 3. Repo layout
```
uap/
  AGENTS.md
  docs/{PRODUCT.md, ARCHITECTURE.md, PLAN.md, decisions/, progress/}
  apps/api/
    src/uap_api/{core,db,domain,vault,llm,runtime,graphs,tools,knowledge,channels,usage,api}
    tests/  alembic/  pyproject.toml  Dockerfile
  apps/web/
  infra/docker-compose.dev.yml
  .github/workflows/ci.yml
  Makefile  .env.example  README.md
```
Module roles: `core` config/logging/errors · `db` engine, models, repositories · `domain` Agent Spec and services · `vault` key encryption · `llm` provider factory · `runtime` AgentRuntime, locks, thread IDs · `graphs` qa/task/workflow/builder · `tools` registry · `knowledge` ingestion/retrieval · `channels` telegram/widget · `usage` cost and caps · `api` routers (`/v1`).

## 4. Agent Spec v1 [P]
Pydantic v2 is the source of truth; export JSON Schema. Unknown fields are rejected. A published version is immutable. Deployments pin a version. Changes between spec versions use explicit upgrader functions.
```json
{
  "spec_version": "1.0",
  "agent_type": "qa",
  "name": "Coaching FAQ Bot",
  "description": "Answers student FAQs and reminds about deadlines",
  "language": "auto",
  "model": { "provider": "google", "model": "<user-selected>", "temperature": 0.2, "max_output_tokens": 800 },
  "fallback_models": [],
  "persona": "Friendly assistant for ABC Classes. Keep answers short.",
  "knowledge": [{ "source_id": "<uuid>" }],
  "tools": [{ "name": "knowledge_search" }, { "name": "human_handoff", "config": { "target": "admin" } }],
  "channels": [{ "type": "telegram", "scope": "group" }],
  "policies": {
    "max_steps": 6,
    "max_input_tokens": 6000,
    "monthly_spend_cap_usd": 5.0,
    "rate_limit_per_minute": 20,
    "handoff_on_low_confidence": true,
    "blocked_topics": [],
    "pii_redaction": true
  }
}
```
Rules: `fallback_models` may only reference providers for which the tenant has a configured key. Tools must be in the platform allowlist. Policy values are clamped by plan limits.

## 5. Runtime and LangGraph rules [P]
1. Fixed templates only (`qa`, `task`, `workflow`, `builder`). Compile once per `(graph_name, graph_version)` and cache. Spec-driven parameters arrive via runtime context, not via new graphs.
2. State is a typed schema with `state_version`. Additive changes only; a breaking change needs a migration plan and an ADR. Keep state small: bounded message window plus rolling summary, retrieval ids and short snippets only. No secrets, no raw documents.
3. Checkpointer: official Postgres checkpointer (it uses psycopg 3 — verify in the pinned version) on its own connection pool, separate from the SQLAlchemy/asyncpg pool. `setup()` runs in the migration/deploy step, never on the request path. A retention job prunes old checkpoints (default 30 days, configurable). Monitor table size.
4. Secret injection: pass the LLM client or a secret accessor through a non-persisted mechanism (closure or the runtime-context object of the pinned LangGraph version). Never as a string in state, `configurable` or metadata, because config values may be persisted with checkpoints. A canary test must inspect checkpoint rows and metadata.
5. Concurrency: per-thread Redis lock with TTL and renewal. Messages arriving during an active run are queued or answered with a friendly "busy" message (decide in slice 5, document it). Cancellation must release the lock.
6. Nodes are idempotent. Side effects use idempotency keys `(run_id, node, attempt)`.
7. Explicit reducers for every state key.
8. `recursion_limit` derives from `policies.max_steps`, with a global hard ceiling.
9. Human-approval interrupts only in sequential sections, never inside parallel fan-out.
10. LLM fallback: only across the same tenant's own keys; circuit breaker per `(tenant, provider)`; never fall back to platform-owned keys.
11. Tracing hooks must redact; tracing can be disabled per tenant.

Graph sketches:
- `qa`: ingest → guard_input → retrieve → generate → guard_output → (handoff) → finalize.
- `task`: tool-calling loop over the agent's allowlisted tools, bounded by `max_steps`.
- `workflow`: durable multi-step with approvals and schedules (later).
- `builder`: see section 12.

## 6. Multi-tenancy [P]
- `tenant_id` on every tenant-owned table; repositories require a `TenantContext`; no raw queries outside repositories.
- RLS enabled as defense in depth: set `app.tenant_id` per transaction (`SET LOCAL`), app DB role without BYPASSRLS.
- Redis keys, object-storage paths and vector queries are tenant-prefixed or tenant-filtered.
- Mandatory tests: for every repository method and endpoint, tenant A cannot read, list, update or delete tenant B data.

## 7. Data model sketch [P]
`tenants` · `users` · `memberships(role: owner|admin|member)` · `agents` · `agent_versions(spec jsonb, version, status draft|published)` · `provider_keys` · `channels` · `knowledge_sources` · `documents` · `chunks(embedding vector, model, dim)` · `conversations` · `messages` · `runs` · `usage_events` · `price_table_versions` · `spend_caps` · `audit_log`. Every row carries `tenant_id`, timestamps and, where relevant, `created_by`. Use UUIDs.

## 8. Key vault [P]
- Envelope encryption: AES-256-GCM, a data key per record, data keys wrapped by a KEK. KEK provider is an abstraction: env-based in dev, cloud KMS in prod.
- `provider_keys`: id, tenant_id, provider, label, ciphertext, nonce, wrapped_dek, kek_id, last4, created_at, revoked_at.
- API: add, list (last4 only), test (minimal provider call), revoke, rotate KEK. Plaintext is never returned.
- Decryption happens inside a context manager scoped to one call; zero out references afterwards.
- Channel tokens (e.g. Telegram bot token) use the same vault.
- Every vault operation writes an audit_log entry (no secret values).

## 9. Cost controls [P]
- `usage_events`: run_id, provider, model, input_tokens, output_tokens, estimated_cost, price_table_version. Costs are labelled **estimates** because the provider bills the user directly.
- Pre-call budget check and post-call recording; caps per agent and per workspace; fail closed.
- Rate limits via Redis token bucket (per agent, per chat, per tenant).
- Kill switch at agent, workspace and global level; effective immediately.
- Step and token limits come from the spec, clamped by plan.

## 10. Channels [P]
- **Telegram:** webhook with `secret_token` header verification; idempotency by `update_id` (Redis, TTL); bot token stored in the vault; private chats respond always; groups respond on mention, reply or command by default; per-chat rate limit; safe message splitting and escaping; errors produce a safe user-facing message, never internals.
- **Web widget:** embeddable script, SSE streaming, per-widget public key and allowed-origin list, rate limit per visitor.
- Adapters share one normalized event model so the runtime is channel-agnostic.

## 11. Knowledge base [P]
Sources: PDF, TXT, MD, URL (SSRF-safe fetch). Pipeline: validate (type sniffing, size limit) → parse → chunk → embed with the tenant's own provider key → store in pgvector (HNSW) with embedding model and dimension recorded per source. Retrieval always filters by `tenant_id` and agent's sources, returns citations, and supports a "no answer" threshold. Deleting a source deletes its chunks. If the tenant's provider has no embeddings API, the source cannot be ingested (clear error); managed embeddings are a later option.

## 12. Builder agent [P]
Internal `builder` graph with tools: `ask_user`, `draft_spec`, `validate_spec`, `run_test_conversation`, `save_draft`, `publish`. The LLM output is parsed into the Pydantic Spec; on validation failure it gets error messages and retries (max 3). It can only select allowlisted tools and platform templates. Auto-generated test conversations must pass before publish; the user must explicitly confirm publish. Quality is measured by an eval set (valid-spec rate, test pass rate, turns to completion).

## 13. Security [P]
- Auth: managed provider, short-lived JWTs verified by the API; RBAC (owner/admin/member); dev stub is impossible to enable in production config.
- Web: CORS allowlist, secure cookies, CSRF protection where cookies are used, security headers.
- Prompt injection: untrusted content is delimited and never changes tool permissions; output filtering; tool calls validated against the spec allowlist and Pydantic arg schemas; tools have timeouts and output size caps.
- SSRF: resolve and block private, loopback and link-local ranges for every outbound fetch (including redirects).
- Uploads: size and type limits, no execution, stored under tenant-prefixed paths.
- Logging: redact secrets and PII; correlation IDs (`request_id`, `tenant_id`, `agent_id`, `run_id`).
- Audit log for key operations, publishes, kill-switch use, membership changes.
- Dependencies: lockfiles, `pip-audit` / `npm audit` in CI from slice 11.
- Data lifecycle: tenant deletion and export paths (slice 12).

## 14. Observability [P]
structlog JSON logs with secret redaction [I]; `/healthz` and `/readyz` [I]; pure ASGI request-id middleware [I]; metrics hooks for latency, token usage and error rates [P]; tracing backend (Langfuse self-hosted or LangSmith) chosen in slice 11 with redaction and per-tenant opt-out [P].

## 15. Testing strategy
- Unit tests for pure logic; integration tests against real Postgres and Redis (compose or service containers).
- Fake LLM provider for deterministic runtime tests; no real provider calls in CI.
- Mandatory suites: tenant isolation, canary secrets, concurrency (lock), idempotency, SSRF, prompt-injection regressions.
- Builder eval harness with a fixed prompt set tracked over time.
- Web: Playwright smoke tests from slice 10.

## 16. Deployment and operations [P]
Docker images (multi-stage, non-root) (`apps/api/Dockerfile` [I]). CI: lint, typecheck, tests, build, actionlint, gitleaks [I]. Production: app on a VM or container service; **managed Postgres** with backups and a tested restore; Redis managed or hardened; secrets via environment/secret manager; migrations run as an explicit deploy step [P]. Runbooks (slice 11): incident, leaked key, runaway cost, restore [P].

## 17. Deferred (do not build now)
SSO/SCIM, graph DB, lakehouse/analytics, Kubernetes, code-execution tool, WhatsApp, multi-agent teams, managed LLM credits, MCP servers beyond a curated allowlist.

## 18. Decisions pending (human decides)
Project name · auth provider · Celery vs Arq · embeddings approach · tracing backend · payments provider · hosting target.
