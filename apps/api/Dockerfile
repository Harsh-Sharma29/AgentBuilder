# syntax=docker/dockerfile:1

FROM python:3.13-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:0.13.16 /uv /uvx /bin/

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-install-project --no-dev

COPY src ./src
COPY alembic.ini ./
COPY alembic ./alembic
RUN uv sync --locked --no-dev --no-editable

FROM python:3.13-slim AS runtime

RUN groupadd --system --gid 10001 uap \
    && useradd --system --uid 10001 --gid 10001 --create-home uap

WORKDIR /app

COPY --from=builder --chown=uap:uap /app/.venv /app/.venv
COPY --from=builder --chown=uap:uap /app/src /app/src
COPY --from=builder --chown=uap:uap /app/alembic.ini /app/alembic.ini
COPY --from=builder --chown=uap:uap /app/alembic /app/alembic

ENV PATH="/app/.venv/bin:${PATH}" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

USER 10001:10001

EXPOSE 8000

CMD ["uvicorn", "uap_api.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
