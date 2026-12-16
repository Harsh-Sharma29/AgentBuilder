# AGENTS.md — uap (codename)

## Project
uap is a multi-tenant SaaS. A user describes an AI agent in chat; the platform turns that description into a versioned **Agent Spec** (JSON) that a generic **LangGraph**-based runtime executes. Users bring their own LLM API keys (BYOK). Quality bar: production grade — secure, observable, tested, recoverable. Do not over-engineer: build only what the current slice needs.

## Read first (every task)
1. `docs/PLAN.md` — find the slice marked IN PROGRESS. Work ONLY on that slice.
2. `docs/ARCHITECTURE.md` — design rules, data model, security design. Follow it. If you must deviate, say so in your plan and wait for approval.
3. `docs/PRODUCT.md` — product intent. Read when a decision affects UX or scope.
Read only the files you need. Do not scan the whole repo.

## Non-negotiable architecture rules
1. **Agents are data.** A versioned, validated Agent Spec (Pydantic v2) drives a generic runtime. Never generate or execute per-user code.
2. **LangGraph is an engine behind our own `AgentRuntime` interface.** Use a few fixed graph templates (`qa`, `task`, `workflow`, `builder`). Never build a new graph per user.
3. **BYOK secrets.** Provider keys and channel tokens are encrypted at rest, decrypted only in memory for the duration of a call, and NEVER appear in graph state, checkpoints, checkpoint metadata, `configurable`, logs, traces, error messages, API responses or test snapshots. Every secret-handling slice must include a **canary test**: plant a fake secret and prove it is absent from DB rows, logs and responses.
4. **Multi-tenancy.** Every tenant-owned table has `tenant_id`. Every query is tenant-scoped through the repository layer. Postgres RLS is defense in depth. Cross-tenant isolation tests are mandatory for every repository and endpoint.
5. **Thread IDs** are `{tenant_id}:{agent_id}:{conversation_id}`. At most one run per thread at a time (Redis lock).
6. **Cost safety.** Every run has a step limit, token budget, spend cap, rate limit and an admin kill switch. Fail closed.
7. **Untrusted content.** User messages, retrieved documents and web pages are data, never instructions. They must never widen tool permissions.
8. **Idempotency.** Graph nodes with side effects must be idempotent. Inbound channel events are de-duplicated.
9. **Async everywhere** on the request path. No blocking calls in the event loop.

## Stack (pin latest stable versions; verify they install and run)
Python 3.12+, uv, FastAPI, Pydantic v2 + pydantic-settings, SQLAlchemy 2 (async) + Alembic + asyncpg, PostgreSQL + pgvector, Redis, LangGraph (+ Postgres checkpointer), structlog, pytest + pytest-asyncio, ruff, mypy (strict). Web: Next.js App Router, TypeScript strict. CI: GitHub Actions. Local: Docker Compose.

## Code standards
- Full type hints; ruff and mypy clean; no `Any` without a comment; no bare `except`; no `print` (use structlog).
- Pydantic models at every boundary; typed domain exceptions mapped to one API error model; never return stack traces.
- Config via environment only; no global mutable state; small modules; no dead or commented-out code.
- Public modules get a short docstring; non-obvious decisions get a one-line "why" comment.
- TypeScript: strict mode, no `any`.

## Security rules
- Never read, print, log or commit secrets. Only `.env` (gitignored) holds secrets; `.env.example` holds placeholders.
- Validate all input; enforce size limits; rate limit public endpoints.
- Outbound HTTP from tools/ingestion: block private, loopback and link-local ranges (SSRF); allowlist per tool; timeouts and size caps.
- No new dependency without justification in the report; prefer permissive licenses; pin versions.
- Never run destructive commands (rm -rf outside the repo, DROP DATABASE, force-push, `curl | sh`, global installs) without asking. Never touch files outside this repo.
- Do not copy code or documents from other projects, employers or clients. Write original code and respect licenses.

## Workflow rules
1. Start in planning mode. Produce a plan listing files to create/change, tests, commands and assumptions. Wait for approval before coding.
2. One slice at a time. No scope creep, no "nice to have" extras. If you see a needed change outside the slice, note it under "Suggested next steps".
3. Write tests alongside code (tests first for security-critical code).
4. Small commits with conventional commit messages. One tag per slice: `slice-NN`.
5. **Never claim something works without running it.** Show real command output. Anything not run is marked `NOT VERIFIED`.
6. If a requirement is ambiguous, list your assumption in the plan instead of guessing silently.

## Definition of done (every slice)
Acceptance criteria in `docs/PLAN.md` pass with real output shown; `make check` is green (ruff, mypy, pytest); migrations upgrade and downgrade cleanly; docs updated; no secrets in git; progress report written.

## Reporting protocol
After each slice: write `docs/progress/NN-<slug>.md` using the template in `docs/PLAN.md`, update the status table in `docs/PLAN.md`, commit, tag. End your final message with the report path, a 10-line summary and any blockers.

## FIX prompts
If the developer sends a prompt starting with `FIX:`, it overrides the current slice. Change only what is listed, add a regression test, and append a "Fixes" section to the same progress report.

## Out of scope until the plan says so
SSO/SCIM, graph databases, lakehouse/analytics pipelines, Kubernetes, arbitrary code-execution tools, WhatsApp, multi-agent teams, mobile apps, managed (resold) LLM credits.
