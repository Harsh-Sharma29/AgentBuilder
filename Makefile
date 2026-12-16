.PHONY: setup dev infra-up infra-down migrate migrate-down lint typecheck test check

setup:
	uv run --no-project python scripts/bootstrap_env.py
	uv sync --directory apps/api --locked
	uv run --directory apps/api python ../../scripts/install_hooks.py
	npm --prefix apps/web ci

infra-up:
	docker compose --env-file .env -f infra/docker-compose.dev.yml up -d --wait

infra-down:
	docker compose --env-file .env -f infra/docker-compose.dev.yml down

migrate:
	uv run --directory apps/api alembic upgrade head

migrate-down:
	uv run --directory apps/api alembic downgrade base

dev: infra-up
	uv run --directory apps/api python ../../scripts/run_dev.py

lint:
	uv run --directory apps/api ruff check src tests ../../scripts
	uv run --directory apps/api ruff format --check src tests ../../scripts
	npm --prefix apps/web run lint

typecheck:
	uv run --directory apps/api mypy src tests ../../scripts
	npm --prefix apps/web run typecheck

test:
	uv run --directory apps/api pytest

check: lint typecheck test
	npm --prefix apps/web run build
