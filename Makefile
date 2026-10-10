# Makefile — kgmemont developer CLI
#
# Targets are grouped as: setup / run / test / quality / database / cleanup.
# Run `make help` to list everything. Overridable variables:
#
#   make test VENV=/opt/venv
#   make dev PORT=9000
#   COMPOSE="docker compose"  (default)

SHELL     := /bin/bash
.DEFAULT_GOAL := help

VENV      ?= .venv
PYTHON    ?= $(VENV)/bin/python
PIP       ?= $(VENV)/bin/pip
UVICORN   ?= $(VENV)/bin/uvicorn
PYTEST    ?= $(VENV)/bin/pytest
RUFF      ?= $(VENV)/bin/ruff
MYPY      ?= $(VENV)/bin/mypy
PTW       ?= $(VENV)/bin/ptw
COMPOSE   ?= docker compose

HOST      ?= 0.0.0.0
PORT      ?= 8000

.PHONY: help setup install dev run test test-watch coverage \
        lint lint-fix format format-check typecheck check \
        neo4j-up neo4j-down neo4j-reset neo4j-logs neo4j-status \
        migrate clean

help: ## Show this help
	@grep -E '^[a-z0-9_-]+:.*?## ' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

# ---------------------------------------------------------------------------
# Setup
# ---------------------------------------------------------------------------

$(VENV)/bin/python: ## (internal) create the virtualenv if missing
	python3 -m venv $(VENV)

# Stamp that only exists once deps are installed; pyproject.toml as a
# prerequisite means dependency changes re-trigger installation.
$(VENV)/.installed: $(VENV)/bin/python pyproject.toml
	$(PIP) install -e ".[dev]"
	@touch $@

setup: $(VENV)/.installed ## Create the venv and install the project (editable, with dev extras)
	@echo "kgmemont installed into $(VENV). copy .env.example -> .env before running."

install: $(VENV)/.installed ## (Re)install project dependencies into the venv

# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------

dev: $(VENV)/.installed ## Run the FastAPI dev server with hot reload
	$(UVICORN) app.main:app --reload --host $(HOST) --port $(PORT)

run: $(VENV)/.installed ## Run the FastAPI server without reload (4 workers)
	$(UVICORN) app.main:app --host $(HOST) --port $(PORT) --workers 4

# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

test: $(VENV)/.installed ## Run the full test suite
	$(PYTEST)

test-watch: $(VENV)/.installed ## Run tests in watch mode (requires pytest-watch)
	$(PTW) -- -v --tb=short

coverage: $(VENV)/.installed ## Run tests with a coverage report (gate: 75% in pyproject.toml)
	$(PYTEST) --cov=app --cov-report=term-missing

# ---------------------------------------------------------------------------
# Quality
# ---------------------------------------------------------------------------

lint: $(VENV)/.installed ## Lint with ruff
	$(RUFF) check .

lint-fix: $(VENV)/.installed ## Lint and auto-fix what ruff can fix
	$(RUFF) check --fix .

format: $(VENV)/.installed ## Format the codebase with ruff
	$(RUFF) format .

format-check: $(VENV)/.installed ## Check formatting without modifying files
	$(RUFF) format --check .

typecheck: $(VENV)/.installed ## Type-check with mypy (strict)
	$(MYPY) app/

check: lint typecheck coverage ## Run lint + typecheck + coverage (quality gate)

# ---------------------------------------------------------------------------
# Database (Neo4j via docker compose)
# ---------------------------------------------------------------------------

neo4j-up: ## Start Neo4j and wait until it is healthy
	$(COMPOSE) up -d neo4j
	@cid=$$($(COMPOSE) ps -q neo4j); \
	if [ -z "$$cid" ]; then echo "Neo4j container not found"; exit 1; fi; \
	for i in $$(seq 1 30); do \
		st=$$(docker inspect --format '{{.State.Health.Status}}' "$$cid" 2>/dev/null); \
		if [ "$$st" = "healthy" ]; then echo "Neo4j healthy"; break; fi; \
		echo "waiting for Neo4j... ($$st)"; sleep 4; \
	done

neo4j-down: ## Stop Neo4j containers (keeps data volume)
	$(COMPOSE) down

neo4j-reset: ## Stop Neo4j and destroy its data volume (full reset)
	$(COMPOSE) down -v

neo4j-logs: ## Tail Neo4j logs
	$(COMPOSE) logs -f neo4j

neo4j-status: ## Show Neo4j container status
	$(COMPOSE) ps

migrate: $(VENV)/.installed ## Apply Neo4j schema constraints and seeds (Neo4j must be running; use .env for credentials)
	$(PYTHON) scripts/migrate_db.py

# ---------------------------------------------------------------------------
# Cleanup
# ---------------------------------------------------------------------------

clean: ## Remove Python and tool caches
	@find . -type d -name __pycache__ -prune -exec rm -rf {} +
	@rm -rf .pytest_cache .mypy_cache .ruff_cache .coverage build dist
	@echo "Caches removed. To delete the virtualenv as well, run: rm -rf $(VENV)"