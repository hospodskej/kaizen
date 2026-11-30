# Kaizen: common tasks. `make dev` is the one-command local start.
UV ?= uv
RUN = $(UV) run
HOST ?= 127.0.0.1
PORT ?= 8000

.PHONY: dev setup env migrate seed run test lint fmt check docker-up docker-down

dev: setup env migrate seed run ## install, configure, migrate, seed (if empty) and run

setup:
	$(UV) sync --frozen

env:
	@test -f .env || $(RUN) python -m app.cli_env

migrate:
	$(RUN) alembic upgrade head

# Your profile.toml if present (see profile.example.toml), otherwise demo data.
seed:
	@if [ -f profile.toml ]; then $(RUN) kaizen profile apply profile.toml; \
	else $(RUN) kaizen init --demo-if-empty; fi

run:
	$(RUN) uvicorn app.main:create_app --factory --host $(HOST) --port $(PORT) --reload

test:
	$(RUN) pytest

lint:
	$(RUN) ruff check .
	$(RUN) ruff format --check .

fmt:
	$(RUN) ruff check --fix .
	$(RUN) ruff format .

check: lint test

docker-up:
	docker compose up -d --build

docker-down:
	docker compose down
