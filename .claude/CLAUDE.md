# CLAUDE.md — Project Source of Truth

> **Location:** `.claude/CLAUDE.md`
> **Audience:** AI assistants (Claude, Copilot, etc.) and human developers working on this project.
> **Purpose:** This document is thetrauthoritative reference for architecture, development workflows, constraints, and coding standards. Every contributor — human or AI — **must** read and comply with every section before writing a single line of code.

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Repository Structure](#2-repository-structure)
3. [Build & Development Commands](#3-build--development-commands)
4. [Core Architecture Principles](#4-core-architecture-principles)
5. [Skill-Driven Development Workflow](#5-skill-driven-development-workflow)
6. [Strict Constraints](#6-strict-constraints)
7. [Code Style & Quality Standards](#7-code-style--quality-standards)
8. [Error Handling Standards](#8-error-handling-standards)
9. [Dependency Management](#9-dependency-management)
10. [Glossary](#10-glossary)

---

## 1. Project Overview

This system is a **backend AI platform** that leverages a **Neo4j knowledge graph** to assist in software engineering workflows, specifically:

- **Architecture Review:** Automated analysis of software architecture against a canonical ontology stored in the graph.
- **Code Generation:** LLM-powered code generation (via OpenRouter) guided and constrained by the knowledge graph's meta-model.

### Core Tech Stack

| Layer               | Technology                  | Notes                                                   |
| ------------------- | --------------------------- | ------------------------------------------------------- |
| API Framework       | **FastAPI**                 | Async-first, fully typed                                |
| Agent Orchestration | **LangGraph**               | Stateful graph-based agent workflows                    |
| Knowledge Graph     | **Neo4j**                   | Runs via Docker; canonical source of truth for ontology |
| LLM Provider        | **OpenRouter API**          | Unified access to multiple LLM backends                 |
| Testing             | **pytest + pytest-asyncio** | TDD is mandatory — see §6                               |
| Containerization    | **Docker / Docker Compose** | Neo4j and any auxiliary services                        |

---

## 2. Repository Structure

```
.
├── .claude/
│   ├── CLAUDE.md                   # ← You are here
│   └── skills/
│       ├── ontological-meta-model/  # Meta-model & ontology constraints
│       │   └── SKILL.md
│       ├── rex-json-ingestion/      # Rex JSON schema & parsing rules
│       │   └── SKILL.md
│       └── <feature-name>/         # One folder per feature (see §5)
│           └── SKILL.md
│
├── app/
│   ├── main.py                     # FastAPI application entrypoint
│   ├── api/
│   │   └── v1/
│   │       └── routes/             # One module per domain/resource
│   ├── agents/                     # LangGraph agent definitions
│   │   ├── graph.py                # Master LangGraph StateGraph
│   │   └── nodes/                  # Individual agent node implementations
│   ├── services/                   # Business logic, decoupled from API layer
│   ├── repositories/               # All Neo4j query logic lives here
│   ├── schemas/                    # Pydantic models (request, response, internal)
│   ├── ontology/                   # Ontology validation logic
│   └── core/
│       ├── config.py               # Settings via pydantic-settings
│       ├── database.py             # Neo4j driver lifecycle
│       └── llm.py                  # OpenRouter client wrapper
│
├── tests/
│   ├── conftest.py                 # Shared fixtures (DB, client, mocks)
│   ├── unit/                       # Pure unit tests (no I/O)
│   ├── integration/                # Tests against real Neo4j (Docker)
│   └── e2e/                        # Full API flow tests
│
├── docker-compose.yml
├── pyproject.toml
└── .env.example
```

---

## 3. Build & Development Commands

### 3.1 Environment Setup

```bash
# 1. Copy and populate environment variables
cp .env.example .env

# 2. Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate       # Linux / macOS
# .venv\Scripts\activate        # Windows

# 3. Install all dependencies (including dev/test extras)
pip install -e ".[dev]"
```

Required `.env` variables (minimum):

```dotenv
# Neo4j
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your_password

# OpenRouter
OPENROUTER_API_KEY=your_openrouter_key
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
OPENROUTER_DEFAULT_MODEL=openai/gpt-4o

# FastAPI
APP_ENV=development
APP_HOST=0.0.0.0
APP_PORT=8000
```

---

### 3.2 Starting Neo4j via Docker

**Always start the database before running the application or integration tests.**

```bash
# Start Neo4j (and any other services defined in docker-compose.yml)
docker compose up -d neo4j

# Verify Neo4j is healthy
docker compose ps

# Tail Neo4j logs
docker compose logs -f neo4j

# Stop all services
docker compose down

# Stop and destroy volumes (full reset — use with caution)
docker compose down -v
```

The `docker-compose.yml` exposes:

- **Bolt:** `localhost:7687`
- **HTTP (Browser UI):** `localhost:7474`

---

### 3.3 Running the FastAPI Application

```bash
# Development mode with hot-reload
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Production mode (no reload)
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 4

# API documentation (auto-generated)
# Swagger UI  → http://localhost:8000/docs
# ReDoc       → http://localhost:8000/redoc
# OpenAPI JSON → http://localhost:8000/openapi.json
```

---

### 3.4 Running Tests

> **TDD Rule:** Tests are run before code is considered complete. See §6.1 for the full TDD mandate.

```bash
# Run the full test suite
pytest

# Run with verbose output and short traceback
pytest -v --tb=short

# Run only unit tests (fast, no external dependencies)
pytest tests/unit/

# Run only integration tests (requires Neo4j running via Docker)
pytest tests/integration/

# Run end-to-end tests
pytest tests/e2e/

# Run tests for a specific module
pytest tests/unit/test_ontology_validator.py

# Run a single test by name
pytest -k "test_node_creation_validates_against_ontology"

# Run with coverage report
pytest --cov=app --cov-report=term-missing --cov-report=html

# Run in watch mode (requires pytest-watch)
ptw -- -v --tb=short
```

**Coverage threshold:** The project enforces a minimum of **75% coverage**. The CI pipeline will fail below this threshold. This is configured in `pyproject.toml`:

```toml
[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]

[tool.coverage.report]
fail_under = 75
```

---

## 4. Core Architecture Principles

### 4.1 System Architecture Overview

```
┌─────────────────────────────────────────────────────────────┐
│                        FastAPI Layer                         │
│         (Routes → Request Validation → Response)            │
└───────────────────────────┬─────────────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────────┐
│                    Service Layer                             │
│         (Business logic, orchestration triggers)            │
└───────────────────────────┬─────────────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────────┐
│                  LangGraph Agent Layer                       │
│   StateGraph with typed state, nodes, and conditional edges  │
│                                                             │
│   ┌──────────┐   ┌───────────┐   ┌──────────────────────┐  │
│   │  Ingest  │──▶│  Validate │──▶│  Review / Generate   │  │
│   │   Node   │   │   Node    │   │        Node          │  │
│   └──────────┘   └───────────┘   └──────────────────────┘  │
└──────────┬──────────────┬──────────────────────┬────────────┘
           │              │                      │
           ▼              ▼                      ▼
┌──────────────┐  ┌──────────────┐    ┌─────────────────────┐
│   Neo4j      │  │  Ontology    │    │   OpenRouter API     │
│  Repository  │  │  Validator   │    │  (LLM Completion)    │
│  (Cypher)    │  │              │    │                      │
└──────────────┘  └──────────────┘    └─────────────────────┘
```

---

### 4.2 LangGraph Integration

- All multi-step agent workflows are defined as **LangGraph `StateGraph` instances** in `app/agents/`.
- **Agent state** must be a typed `TypedDict` or Pydantic model. Never use untyped dicts as graph state.
- Each agent **node** is a pure async function: `async def node_name(state: AgentState) -> AgentState`.
- **Conditional edges** must be deterministic: their routing functions must be unit-testable without I/O.
- Graphs must be **compiled once at startup** and reused — never compiled per-request.

```python
# Example: Correct graph state definition
from typing import TypedDict, Annotated
from langgraph.graph.message import add_messages

class ArchitectureReviewState(TypedDict):
    raw_input: str
    parsed_json: dict | None
    ontology_violations: list[str]
    llm_review: str | None
    messages: Annotated[list, add_messages]
```

---

### 4.3 Neo4j Repository Pattern

- **All Cypher queries are isolated in `app/repositories/`**. No Cypher string may appear in service, API, or agent layers.
- Repositories are **async classes** using the official `neo4j` Python async driver.
- Queries must be **parameterized** — never use f-strings or `.format()` to build Cypher queries (injection risk).
- Every repository method must have a corresponding integration test in `tests/integration/`.

```python
# CORRECT — parameterized query
async def get_component_by_name(self, name: str) -> dict | None:
    async with self._driver.session() as session:
        result = await session.run(
            "MATCH (c:Component {name: $name}) RETURN c",
            name=name,
        )
        record = await result.single()
        return dict(record["c"]) if record else None

# WRONG — never do this
query = f"MATCH (c:Component {{name: '{name}'}}) RETURN c"
```

---

### 4.4 OpenRouter LLM Client

- All LLM calls are routed through the **`app/core/llm.py` wrapper**. No direct HTTP calls to OpenRouter anywhere else.
- Every LLM prompt must include **ontology context** derived from the graph (see §6.3).
- LLM responses must be **validated** before being stored or returned. Use structured outputs (JSON mode) where possible.
- Rate limits, retries, and timeouts are managed in `app/core/llm.py` exclusively.

---

## 5. Skill-Driven Development Workflow

This project uses a **Skill-Driven Development** model. Every meaningful feature is documented as a "skill" before implementation begins.

### 5.1 The `.claude/skills/` Pattern

**Rule:** Before any feature is implemented, a dedicated folder must exist at:

```
.claude/skills/<feature-name>/
```

This folder **must** contain a `SKILL.md` file.

The folder name must:

- Be **lowercase and hyphenated** (e.g., `rex-json-ingestion`, `ontological-meta-model`).
- **Match exactly** the name used in code modules, API routes, and test directories.
- Represent a **single, cohesive capability** — not a catch-all.

### 5.2 The `SKILL.md` File Structure

Every `SKILL.md` must follow this template:

```markdown
# Skill: <Feature Name>

## 1. Purpose

One paragraph describing what this skill does and why it exists.

## 2. Inputs

Describe the exact inputs this skill/feature accepts (data types, formats, sources).

## 3. Outputs

Describe the exact outputs (data types, formats, side effects).

## 4. Dependencies

List internal modules, external services, and other skills this feature depends on.

## 5. Graph Ontology Interactions

Describe which Neo4j node labels, relationship types, and properties this skill reads or writes.
Must reference `.claude/skills/ontological-meta-model/SKILL.md`.

## 6. LLM Interaction (if applicable)

Describe the prompt structure, expected output format, and validation rules for any LLM calls.

## 7. Constraints & Business Rules

List all hard rules that this skill must enforce (validations, limits, ontology compliance).

## 8. API Contract (if applicable)

Document the endpoint(s), HTTP methods, request schema, and response schema.

## 9. Test Plan

List the key test cases that must pass for this skill to be considered complete.
Include unit, integration, and e2e tests as applicable.

## 10. Implementation Checklist

- [ ] SKILL.md authored and reviewed
- [ ] Failing tests written
- [ ] Implementation written to pass tests
- [ ] Ontology compliance verified
- [ ] Code reviewed and merged
```

### 5.3 Canonical Skills (Pre-defined)

The following skills are foundational and **must be consulted before any implementation work**:

| Skill Folder                           | Purpose                                                                                                                                         |
| -------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| `.claude/skills/ontological-meta-model/` | Defines the Neo4j meta-model: node labels, relationship types, property constraints, and cardinality rules. **This is the ontology authority.** |
| `.claude/skills/rex-json-ingestion/`   | Defines the rex `.json` input schema, parsing rules, validation logic, and mapping to graph nodes/relationships.                                 |
| `.claude/skills/architecture-review/`  | End-to-end description of `POST /api/v1/review/`: ontology validation then LLM review, driven by the LangGraph agent. **Live on `main`.**        |
| `.claude/skills/langgraph-agent-workflow/` | Reference implementation of the LangGraph `StateGraph` pattern (`app/agents/`), production path for the review endpoint. **Live on `main`.**  |
| `.claude/skills/ontology-query/`        | Grounded natural-language Q&A over the graph (`POST /api/v1/query/`): deterministic detection + out-of-scope guard, evidence-backed Markdown answers via `app/services/ontology_query_service.py`. **Live on `main`.** |
| `.claude/skills/graph-audit/`           | **Planned** — post-insertion audit of the live graph against the registry (`app/ontology/auditor.py`, `POST /api/v1/audit/`). Not yet implemented. |
| `.claude/skills/graph-remediation/`    | **Planned** — LLM-generated, registry-gated Cypher fixes for audit violations. Depends on `graph-audit`. Not yet implemented.                   |
| `.claude/skills/pipeline-abstraction/` | **Planned** — generic `Stage`/`Pipeline` composition pattern. Current workflows (ingestion service, review graph) do not use it yet.             |

### 5.4 Workflow: Implementing a New Feature

Follow this sequence **without exception**:

```
1. Create `.claude/skills/<feature-name>/SKILL.md`
   └── Fill every section of the SKILL.md template.

2. Get SKILL.md reviewed (or self-review against this document).

3. Write failing tests in `tests/` mirroring the skill's test plan.
   └── Tests must fail before any production code is written. (See §6.1)

4. Implement production code to make tests pass.
   └── Consult ontological-meta-model/SKILL.md for any graph interactions.
   └── Consult rex-json-ingestion/SKILL.md for any data parsing.

5. Validate ontology compliance (see §6.3).

6. Achieve coverage threshold, then open for review.
```

---

## 6. Strict Constraints

### 6.1 Test-Driven Development (TDD) — Mandatory

**TDD is not optional.** The following rules are enforced:

1. **Red first:** Write a failing test that specifies the desired behavior. Commit it.
2. **Green:** Write the minimum production code to make the test pass.
3. **Refactor:** Clean up both test and production code without changing behavior.
4. **No production code without a test.** If there is no test covering a code path, that code path does not belong in the codebase.
5. Tests must be written in the same PR/commit as the feature, not after.

**AI assistants must follow TDD as well.** When asked to implement a feature:

- First output the test file.
- Then output the implementation file.
- Never reverse this order.

```python
# Example TDD sequence for a new repository method:

# STEP 1 — Write this test first (it will fail):
# tests/integration/test_component_repository.py
async def test_get_component_by_name_returns_none_when_not_found(repo, neo4j_session):
    result = await repo.get_component_by_name("NonExistentComponent")
    assert result is None

# STEP 2 — Only then write the implementation:
# app/repositories/component_repository.py
async def get_component_by_name(self, name: str) -> dict | None:
    ...
```

---

### 6.2 JSON Schema Validation

Any `.json` file ingested by the system must:

1. Be validated against the schema defined in `.claude/skills/rex-json-ingestion/SKILL.md` **before** any processing.
2. Use **Pydantic models** for schema enforcement — never raw `dict` validation.
3. Raise a structured `ValidationError` (mapped to HTTP 422) on schema violations.
4. Never be passed directly to the LLM or written to Neo4j without passing validation.

```python
# Correct approach — validate at the boundary
from app.schemas.ingestion import RexPayload
from pydantic import ValidationError

async def ingest_json(raw: dict) -> RexPayload:
    try:
        return RexPayload.model_validate(raw)
    except ValidationError:
        raise IngestionValidationError("Payload violates the rex ingestion schema")
```

---

### 6.3 Ontology Compliance — Non-Negotiable

The **canonical graph ontology** is defined in `.claude/skills/ontological-meta-model/SKILL.md`. Every interaction with Neo4j and every LLM operation that involves the knowledge graph must comply with this ontology.

**Rules:**

1. **Node labels** used in Cypher queries must be drawn exclusively from the ontology's label registry.
2. **Relationship types** must match the ontology's relationship definitions exactly (case-sensitive).
3. **Property names and types** must match the ontology schema. No ad-hoc properties may be added to nodes or relationships.
4. **LLM prompts** that ask the model to generate Cypher or reason about graph entities must include an ontology excerpt as context. This excerpt is generated programmatically from Neo4j at runtime — never hardcoded in prompt strings.
5. **LLM outputs** that contain Cypher queries must be parsed and validated against the ontology before execution.
6. Any **ontology extension** (new label, relationship type, or property) requires:
   - An update to `.claude/skills/ontological-meta-model/SKILL.md`.
   - A migration script in `app/repositories/migrations/`.
   - Corresponding test coverage.

```python
# Correct — inject ontology context into every LLM call involving the graph
async def build_review_prompt(component_name: str, ontology: OntologyContext) -> str:
    return REVIEW_PROMPT_TEMPLATE.format(
        component_name=component_name,
        ontology_labels=ontology.labels_as_text(),
        ontology_relationships=ontology.relationships_as_text(),
    )
```

---

### 6.4 No Direct LLM Calls Outside `app/core/llm.py`

- The OpenRouter client is instantiated **once** in `app/core/llm.py`.
- All agent nodes call the `LLMClient` abstraction — never the raw HTTP client.
- This ensures that retry logic, token counting, model selection, and logging are applied uniformly.

---

### 6.5 Async-First

- All I/O operations (database, HTTP, file) must be `async`.
- Blocking I/O (e.g., `open()`, `requests.get()`) is forbidden in any `async def` context.
- Use `anyio.to_thread.run_sync()` if a blocking third-party library is unavoidable.

---

## 7. Code Style & Quality Standards

### 7.1 Python Standards

- **Python version:** 3.11+
- **Style guide:** PEP 8, enforced via `ruff`.
- **Formatter:** `ruff format` (Black-compatible).
- **Linter:** `ruff check` with the following rule sets enabled: `E`, `W`, `F`, `I`, `UP`, `B`, `C4`, `ANN`.
- **Type checker:** `mypy` in strict mode.

Run all quality checks:

```bash
ruff format .
ruff check . --fix
mypy app/
```

---

### 7.2 Type Hinting

Type hints are **mandatory on all function signatures** — parameters and return types.

```python
# CORRECT
async def validate_component(
    component_id: str,
    ontology: OntologyContext,
) -> ValidationResult:
    ...

# WRONG — missing type hints
async def validate_component(component_id, ontology):
    ...
```

- Use `X | None` (Python 3.10+ union syntax) instead of `Optional[X]`.
- Use `list[X]`, `dict[K, V]` instead of `List[X]`, `Dict[K, V]`.
- All Pydantic models must use `model_config = ConfigDict(strict=True)`.

---

### 7.3 FastAPI Conventions

- **Routers** are defined in `app/api/v1/routes/` with one file per resource domain.
- **Route handlers** contain zero business logic — they validate input, call a service, and return a response.
- **Dependency injection** via `Depends()` is used for: DB sessions, authentication, service instances, and settings.
- **Response models** must always be specified on route decorators — no naked `dict` returns.

```python
# CORRECT
@router.post(
    "/components",
    response_model=ComponentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new Component node in the knowledge graph",
)
async def create_component(
    payload: ComponentCreateRequest,
    service: ComponentService = Depends(get_component_service),
) -> ComponentResponse:
    return await service.create(payload)
```

---

### 7.4 Pydantic Models

- All request and response schemas live in `app/schemas/`.
- Field descriptions and examples must be provided using `Field(description=..., examples=[...])`.
- Never expose internal graph IDs (Neo4j element IDs) directly in API responses — map them to application-level UUIDs.

---

### 7.5 Naming Conventions

| Element                   | Convention             | Example                                       |
| ------------------------- | ---------------------- | --------------------------------------------- |
| Python files              | `snake_case`           | `component_repository.py`                     |
| Classes                   | `PascalCase`           | `ComponentRepository`                         |
| Functions / methods       | `snake_case`           | `get_component_by_id`                         |
| Constants                 | `SCREAMING_SNAKE_CASE` | `MAX_RETRY_ATTEMPTS`                          |
| Pydantic models           | `PascalCase` + suffix  | `ComponentCreateRequest`, `ComponentResponse` |
| Cypher node labels        | `PascalCase`           | `Component`, `Interface`                      |
| Cypher relationship types | `SCREAMING_SNAKE_CASE` | `DEPENDS_ON`, `IMPLEMENTS`                    |
| Skill folders             | `kebab-case`           | `rex-json-ingestion`                        |
| Environment variables     | `SCREAMING_SNAKE_CASE` | `NEO4J_URI`                                   |

---

## 8. Error Handling Standards

### 8.1 Exception Hierarchy

Define a project-specific exception hierarchy in `app/core/exceptions.py`:

```python
class AppBaseError(Exception):
    """Root exception for all application errors."""

class OntologyViolationError(AppBaseError):
    """Raised when an operation violates the graph ontology."""

class IngestionValidationError(AppBaseError):
    """Raised when an ingested JSON payload fails schema validation."""

class RepositoryError(AppBaseError):
    """Raised on unexpected Neo4j driver errors."""

class LLMError(AppBaseError):
    """Raised on OpenRouter API failures."""
```

### 8.2 FastAPI Exception Handlers

Register global handlers in `app/main.py` for all custom exceptions. Map them to appropriate HTTP status codes:

| Exception                  | HTTP Status               |
| -------------------------- | ------------------------- |
| `IngestionValidationError` | 422 Unprocessable Entity  |
| `OntologyViolationError`   | 409 Conflict              |
| `RepositoryError`          | 503 Service Unavailable   |
| `LLMError`                 | 502 Bad Gateway           |
| Unhandled `Exception`      | 500 Internal Server Error |

### 8.3 Logging

- Use Python's standard `logging` module configured via `app/core/config.py`.
- **Never use `print()`** in production code.
- Log at `DEBUG` level inside repositories and agents.
- Log at `INFO` level for service-layer events (component created, review started, etc.).
- Log at `ERROR` level for all caught exceptions, including full tracebacks.
- **Never log sensitive data:** API keys, passwords, or raw user payloads.

---

## 9. Dependency Management

All dependencies are declared in `pyproject.toml`:

```toml
[project]
name = "kg-engineering-assistant"
requires-python = ">=3.11"

dependencies = [
    "fastapi>=0.115.0",
    "uvicorn[standard]>=0.30.0",
    "pydantic>=2.7.0",
    "pydantic-settings>=2.3.0",
    "neo4j>=5.22.0",
    "langgraph>=0.2.0",
    "langchain-core>=0.3.0",
    "httpx>=0.27.0",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.0.0",
    "pytest-asyncio>=0.23.0",
    "pytest-cov>=5.0.0",
    "pytest-watch>=4.2.0",
    "ruff>=0.5.0",
    "mypy>=1.10.0",
    "anyio[trio]>=4.4.0",
]
```

- **Pin major versions** for production dependencies.
- **Never install packages with `pip install` directly** in a dev session without adding them to `pyproject.toml`.
- Run `pip install -e ".[dev]"` after any `pyproject.toml` change.

---

## 10. Glossary

| Term                   | Definition                                                                                                                                                                  |
| ---------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Skill**              | A documented, self-contained capability of the system. Each skill lives in `.claude/skills/<name>/` and has a `SKILL.md`.                                                  |
| **Ontology**           | The formal definition of node labels, relationship types, and property constraints used in the Neo4j knowledge graph. Defined in `.claude/skills/ontological-meta-model/SKILL.md`. |
| **Meta-model**         | The abstract schema from which the ontology is derived. The foundation for all graph operations and LLM prompts.                                                            |
| **Agent Node**         | A single async function within a LangGraph `StateGraph` responsible for one discrete reasoning or I/O step.                                                                 |
| **Repository**         | A class in `app/repositories/` that owns all Cypher queries for a specific domain entity.                                                                                   |
| **TDD**                | Test-Driven Development. Write failing tests before writing implementation code.                                                                                            |
| **OpenRouter**         | The LLM gateway API used to access various language models in a unified way.                                                                                                |
| **Ontology Violation** | Any operation (graph write or LLM output) that references a label, relationship type, or property not defined in the canonical ontology.                                    |

---

> **Last Updated:** See git history for `CLAUDE.md`.
> **Owner:** Architecture Team.
> **Review Cycle:** This document must be reviewed and updated whenever a new skill is added, a breaking architecture change is made, or a new constraint is introduced.
>
> _Every contributor — human or AI — is expected to have read this document in full before making any change to this codebase._
