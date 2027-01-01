.DEFAULT_GOAL := help
PREVIEW_PORT ?= 8001
export PREVIEW_PORT
RUN := uv run --locked

.PHONY: help setup preview dev test test-postgres lint format check up down logs status

help: ## Show available commands
	@awk 'BEGIN {FS = ":.*## "} /^[a-z-]+:.*## / {printf "  make %-16s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

setup: ## Install Python and development dependencies from uv.lock
	uv sync --locked

preview: setup ## Start an isolated local preview with Python auto-reload
	@set -eu; umask 077; \
	mkdir -p .preview; \
	if [ ! -s .preview/setup-key ]; then \
		$(RUN) python -c 'import secrets; print(secrets.token_hex(32))' > .preview/setup-key; \
	fi; \
	export PUBLIC_URL="http://127.0.0.1:$$PREVIEW_PORT"; \
	export DATABASE_URL=sqlite:///.preview/life.db; \
	export SETUP_KEY="$$(cat .preview/setup-key)"; \
	export MCP_ENABLED=false OAUTH_ISSUER='' OAUTH_JWKS_URL='' OAUTH_SUBJECTS='{}'; \
	$(RUN) alembic upgrade head; \
	echo "Preview at $$PUBLIC_URL • First-run key in .preview/setup-key • Ctrl+C to stop"; \
	exec $(RUN) uvicorn app.main:app --host 127.0.0.1 --port "$$PREVIEW_PORT" \
		--reload --reload-dir app --no-access-log --no-proxy-headers

dev: preview ## Alias for preview

test: ## Run the suite on temporary SQLite (e.g. make test ARGS="-k mcp")
	@unset TEST_DATABASE_URL; $(RUN) pytest -q $(ARGS)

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
