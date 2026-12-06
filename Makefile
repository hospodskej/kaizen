# Makefile: shortcuts for common tasks across all parts of the project.
# Run `make` or `make help` to list them. Each part also works on its own with its own
# tools (npm, go, uv, pio): the Makefile just saves typing.

PIO ?= pio

.PHONY: help setup api dev-web dev-backend dev-ml check check-web check-backend check-ml \
        check-firmware audit build fw-build fw-flash fw-monitor up down ps logs

help: ## List the available commands
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  make %-15s %s\n", $$1, $$2}'

setup: ## Install dependencies for web, backend and ml
	cd web && npm ci
	cd backend && go mod download
	cd ml && uv sync

api: ## Regenerate web types from the API contract (api/http/backend.yaml)
	cd web && npm run gen:api

# --- Run in development: one terminal each -------------------------------------------------
dev-web: ## Web app with live reload on http://localhost:5173
	cd web && npm run dev

dev-backend: ## Go backend on http://127.0.0.1:8080 (reads deploy/.env if present)
	@# set -a exports every variable the next lines define; ". file" runs the file's
	@# KEY=value lines, so deploy/.env's settings (e.g. Google's) reach the backend.
	cd backend && set -a && { [ ! -f ../deploy/.env ] || . ../deploy/.env; } && set +a && \
		go run ./cmd/kaizen-backend

dev-ml: ## Python ML service on http://127.0.0.1:8001
	cd ml && uv run kaizen-ml

# --- Quality checks: run before every commit -----------------------------------------------
check: check-web check-backend check-ml check-firmware ## Run every check and test

check-web: ## Type-check and test the web app
	cd web && npm run check && npm test

check-backend: ## Format-check, vet and test the Go backend
	@cd backend && unformatted="$$(gofmt -l .)" && \
		if [ -n "$$unformatted" ]; then echo "Not gofmt-formatted: $$unformatted"; exit 1; fi
	cd backend && go vet ./... && go test ./...

check-ml: ## Lint and test the Python ML service
	cd ml && uv run ruff check . && uv run ruff format --check . && uv run pytest -q

check-firmware: ## Run firmware unit tests on this computer (needs PlatformIO)
	cd firmware && $(PIO) test -e native

# --- Security ------------------------------------------------------------------------------
audit: ## Check every dependency for known vulnerabilities (needs internet)
	cd backend && go run golang.org/x/vuln/cmd/govulncheck@v1.10.0 ./...
	cd web && npm audit --audit-level=moderate
	cd ml && uv export --frozen --no-hashes --no-emit-project --format requirements-txt > .audit-requirements.txt && \
		uvx pip-audit@2.9.0 --requirement .audit-requirements.txt --no-deps --disable-pip; \
		status=$$?; rm -f .audit-requirements.txt; exit $$status

# --- Builds --------------------------------------------------------------------------------
build: ## Build the web app and the backend binary
	cd web && npm run build
	cd backend && go build -o bin/kaizen-backend ./cmd/kaizen-backend

fw-build: ## Build the ESP32 firmware
	cd firmware && $(PIO) run -e esp32dev

fw-flash: ## Build and flash the ESP32 over USB
	cd firmware && $(PIO) run -e esp32dev -t upload

fw-monitor: ## Watch the ESP32's serial output
	cd firmware && $(PIO) device monitor

# --- Everything in Docker (see deploy/README.md) ------------------------------------------
COMPOSE = docker compose -f deploy/compose.yaml
# The version baked into the backend image: the current git commit, plus "-dirty" when
# there are uncommitted changes. ?= lets you override it: make up KAIZEN_VERSION=1.0.0
KAIZEN_VERSION ?= $(shell git describe --tags --always --dirty 2>/dev/null || echo dev)

up: ## Build and start backend + ml + mqtt in Docker, wait until healthy
	KAIZEN_VERSION=$(KAIZEN_VERSION) $(COMPOSE) up -d --build --wait
	@echo "Kaizen is up: http://$$($(COMPOSE) port backend 8080)  (make ps, make logs, make down)"

down: ## Stop the Docker stack (data volumes are kept)
	$(COMPOSE) down

ps: ## Show the Docker services and their health
	$(COMPOSE) ps

logs: ## Follow the Docker services' logs (Ctrl+C to stop following)
	$(COMPOSE) logs -f --tail=100
