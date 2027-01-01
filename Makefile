.DEFAULT_GOAL := help
PREVIEW_PORT ?= 8001
export PREVIEW_PORT
RUN := uv run --locked

.PHONY: help setup preview dev demo test test-offline test-postgres lint format check up down logs status

help: ## Show available commands
	@awk 'BEGIN {FS = ":.*## "} /^[a-z-]+:.*## / {printf "  make %-16s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

setup: ## Install Python and development dependencies from uv.lock
	uv sync --locked

preview: setup ## Start an isolated local preview with Python auto-reload
	$(RUN) python -m scripts.preview --port "$$PREVIEW_PORT"

demo: setup ## Start a separate preview seeded with examples/backup.json on first use
	$(RUN) python -m scripts.preview --demo --port "$$PREVIEW_PORT"

dev: preview ## Alias for preview

test: ## Run the suite on temporary SQLite (e.g. make test ARGS="-k mcp")
	@unset TEST_DATABASE_URL; $(RUN) pytest -q $(ARGS)

test-offline: ## Exercise the offline PWA in Chromium on disposable SQLite
	$(RUN) --with playwright python -m scripts.check_offline

test-postgres: ## Run on an empty, disposable PostgreSQL database via TEST_DATABASE_URL
	@case "$$TEST_DATABASE_URL" in \
		postgresql://*|postgresql+psycopg://*) ;; \
		*) echo "Set TEST_DATABASE_URL to an empty PostgreSQL test database." >&2; exit 2 ;; \
	esac
	$(RUN) pytest -q $(ARGS)

lint: ## Check Python lint and formatting without modifying files
	$(RUN) ruff check .
	$(RUN) ruff format --check .

format: ## Format Python files
	$(RUN) ruff format .

check: lint test ## Run all local checks on SQLite

up: ## Build and start the persistent Docker Compose app
	docker compose up -d --build --wait

down: ## Stop Compose and preserve its volumes
	docker compose down

logs: ## Follow the app logs
	docker compose logs --tail=100 --follow app

status: ## Show Compose service health
	docker compose ps
