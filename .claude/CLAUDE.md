# CLAUDE.md — Project Source of Truth

> **Location:** `.claude/CLAUDE.md`
> **Audience:** AI assistants and human developers.
> **Purpose:** Authoritative reference for architecture, workflows, constraints, and code standards. Every contributor **must** read and comply before writing code.

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Repository Structure](#2-repository-structure)
3. [Build & Development Commands](#3-build--development-commands)
4. [Core Architecture Principles](#4-core-architecture-principles)
5. [Skill-Driven Development Workflow](#5-skill-driven-development-workflow)
6. [Validation Architecture](#6-validation-architecture)
7. [Strict Constraints](#7-strict-constraints)
8. [Code Style & Quality Standards](#8-code-style--quality-standards)
9. [Error Handling Standards](#9-error-handling-standards)
10. [Dependency Management](#10-dependency-management)
11. [Glossary](#11-glossary)

---

## 1. Project Overview

Backend AI platform that uses a **Neo4j knowledge graph** for software engineering artifact generation:

- **Architecture Review:** Analyzes architecture REX payloads against a canonical ontology.
- **Code Generation:** LLM-powered code generation constrained by the graph meta-model.

### Core Tech Stack

| Layer               | Technology                  | Notes                                                   |
| ------------------- | --------------------------- | ------------------------------------------------------- |
| API Framework       | **FastAPI**                 | Async-first, fully typed                                |
| Pipeline/Stages     | **Custom Pipeline Pattern** | Composable Stage ABC in `app/pipelines/`                |
| Agent Orchestration | **LangGraph**               | Stateful graph-based workflows (reserved for code-gen)   |
| Knowledge Graph     | **Neo4j**                   | Docker; canonical ontology in `app/ontology/registry.py` |
| LLM Provider        | **OpenRouter API**          | Unified LLM access via `app/core/llm.py`                |
| Validation          | **Pydantic + OntologyValidator + OntologyAuditor** | Pre + post insertion |
| Testing             | **pytest + pytest-asyncio** | TDD mandatory                                           |
| Containerization    | **Docker Compose**          | Neo4j community on ports 7688/7475                      |

---

## 2. Repository Structure

```
.
├── .claude/
│   ├── CLAUDE.md                   # ← You are here
│   └── skills/
│       ├── ontological-meta-model/ # Canonical node/edge/constraint definitions
│       │   └── SKILL.md
│       ├── rex-json-ingestion/     # REX JSON schema + mapping rules
│       │   └── SKILL.md
│       ├── pipeline-abstraction/   # Composable Stage/Pipeline pattern
│       │   └── SKILL.md
│       ├── architecture-review/    # Validate + LLM review endpoint
│       │   └── SKILL.md
│       ├── graph-audit/            # Post-insertion ontology audit
│       │   └── SKILL.md
│       ├── graph-remediation/      # LLM-driven Cypher fix planning + safe execution
│       │   └── SKILL.md
│       └── langgraph-agent-workflow/ # LangGraph StateGraph patterns
│           └── SKILL.md
│
├── app/
│   ├── __init__.py
│   ├── main.py                     # FastAPI entrypoint with lifespan, CORS, /health
│   │
│   ├── api/v1/routes/
│   │   ├── __init__.py             # Composes all sub-routers
│   │   ├── ingestion.py            # POST /ingest/rex (sync + async)
│   │   ├── review.py               # POST /review  (ontology validation + LLM review)
│   │   └── audit.py                # POST /audit   (post-insertion graph audit)
│   │
│   ├── pipelines/
│   │   ├── __init__.py
│   │   └── base.py                 # Stage ABC + Pipeline compositor
│   │
│   ├── agents/                     # LangGraph (reserved for code-gen agent)
│   │   ├── graph.py                # StateGraph: validate → review
│   │   ├── state.py                # ArchitectureReviewState TypedDict
│   │   └── nodes/
│   │       ├── validate_node.py
│   │       └── review_node.py
│   │
│   ├── core/
│   │   ├── config.py               # pydantic-settings (Neo4j, OpenRouter, FastAPI)
│   │   ├── database.py             # Neo4j async driver lifecycle
│   │   ├── llm.py                  # OpenRouter wrapper (complete, complete_stream)
│   │   └── exceptions.py           # AppBaseError hierarchy
│   │
│   ├── ontology/
│   │   ├── registry.py             # 26 node labels, 19 relationship types, inheritance map
│   │   ├── validator.py            # Pre-insertion: 7 violation types (UNKNOWN_LABEL, INVALID_PROPERTY, ABSTRACT_INSTANTIATION, INVALID_INHERITANCE, INVALID_EDGE_TYPE, DIRECTION_VIOLATION, CARDINALITY_VIOLATION)
│   │   └── auditor.py              # Post-insertion: queries live Neo4j, validates actual graph state
│   │
│   ├── repositories/
│   │   ├── base.py                 # BaseRepository with run_query / run_query_single
│   │   ├── ingestion_repo.py       # 20+ Cypher merge/link methods for REX → Neo4j
│   │   ├── ontology_repo.py        # Schema visualization, LLM excerpt generation
│   │   └── migrations/__init__.py  # Constraints + PrimitiveType seed nodes
│   │
│   ├── remediation/
│   │   ├── validator.py            # Cypher statement parser and ontology gate
│   │   ├── planner.py              # LLM prompt builder and response parser
│   │   ├── executor.py             # Dry-run and execute modes
│   │   └── pipeline.py             # Pipeline stages composing the remediation flow
│   │
│   ├── schemas/
│   │   ├── ingestion.py            # RexPayload, ClassSchema, AssociationSchema, etc.
│   │   └── __init__.py             # Response schemas (QueuedResponse, etc.)
│   │
│   └── services/
│       └── ingestion_service.py    # 11-step REX ingestion pipeline orchestrator
│
├── tests/
│   ├── conftest.py                 # Fixtures: sample_rex_payload
│   └── unit/
│       ├── test_ontology_validator.py   # 24 tests
│       ├── test_ontology_auditor.py     # 11 tests
│       ├── test_pipeline_base.py        # 6 tests
│       ├── test_ingestion_schema.py     # 9 tests
│       └── test_routes.py              # 7 tests (health, ingest, review, audit)
│
├── docker-compose.yml              # Neo4j 5 community on ports 7688/7475
├── pyproject.toml
└── .env.example
```

---

## 3. Build & Development Commands

### 3.1 Environment Setup

```bash
cp .env.example .env
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

Required `.env`:

```dotenv
NEO4J_URI=bolt://localhost:7688
NEO4J_USER=neo4j
NEO4J_PASSWORD=strong_P4ssword
OPENROUTER_API_KEY=sk-or-v1-...
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
OPENROUTER_DEFAULT_MODEL=poolside/laguna-m.1:free
APP_ENV=development
APP_HOST=0.0.0.0
APP_PORT=8000
```

### 3.2 Starting Neo4j

```bash
docker compose up -d neo4j
docker compose ps
```

**Ports:** Bolt → `localhost:7688`, HTTP (Browser UI) → `localhost:7475`

### 3.3 Running the Application

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
# Swagger → http://localhost:8000/docs
```

### 3.4 Running Tests

```bash
pytest                                          # full suite
pytest --cov=app --cov-report=term-missing      # with coverage
pytest tests/unit/                              # unit only
pytest -k "test_audit"                          # single test
```

**Coverage threshold:** 75% (configured in `pyproject.toml`)

---

## 4. Core Architecture Principles

### 4.1 Two-Layer Validation

```
REX JSON ──► Pre-insertion ──► Neo4j ──► Post-insertion
                    │                          │
            Pydantic +                    OntologyAuditor
            OntologyValidator             (queries live graph,
            (stateless, no I/O)            validates actual state)
```

- **Pre-insertion** (`app/ontology/validator.py`): Pure functions. Validates payload against registry before any Neo4j write. Used by both `/ingest/rex` and `/review`.
- **Post-insertion** (`app/ontology/auditor.py`): Queries the live Neo4j graph. Validates labels, properties, relationships, inheritance, and cardinality against the registry. Available via `POST /api/v1/audit/`.

### 4.2 Pipeline Pattern

New features should compose `Stage` subclasses into a `Pipeline`:

```python
from app.pipelines.base import Pipeline, PipelineContext, Stage

class ValidateStage(Stage):
    async def process(self, ctx: PipelineContext) -> PipelineContext:
        ctx.violations.extend(validate(ctx.payload))
        ctx.halt = bool(ctx.violations)
        return ctx

pipeline = Pipeline(stages=[ValidateStage(), PersistStage()])
ctx = await pipeline.run(PipelineContext(payload=data))
```

### 4.3 API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Health check (reports Neo4j status) |
| POST | `/api/v1/ingest/rex` | Ingest REX payload. `?mode=sync` for synchronous, `?mode=async` (default) for background task |
| POST | `/api/v1/review/` | Validate + LLM review. Body: `RexPayload` JSON |
| POST | `/api/v1/audit/` | Post-insertion ontology audit against live Neo4j |

### 4.4 Neo4j Repository Pattern

- **All Cypher in `app/repositories/`** — never in services, API, or agents.
- **Async `neo4j` driver** — parameterized queries only, no f-strings.
- Every repo method should have a corresponding test.

### 4.5 OpenRouter LLM Client

- All LLM calls through `app/core/llm.py` — no direct HTTP to OpenRouter elsewhere.
- Rate limits, retries, and timeouts managed exclusively there.

---

## 5. Skill-Driven Development Workflow

### 5.1 Skill File Convention

- Folder: `.claude/skills/<kebab-case-name>/`
- File: `SKILL.md` (singular, uppercase) — **not** `SKILLS.md`
- Must exist before any implementation begins.

### 5.2 Canonical Skills

| Skill Folder | Purpose |
|---|---|
| `.claude/skills/ontological-meta-model/` | Node labels, relationship types, property constraints, cardinality rules |
| `.claude/skills/rex-json-ingestion/` | REX JSON schema, parsing rules, mapping to Neo4j |
| `.claude/skills/pipeline-abstraction/` | `Stage`/`Pipeline` composable orchestration pattern |
| `.claude/skills/architecture-review/` | Ontology validation + LLM architecture review endpoint |
| `.claude/skills/graph-audit/` | Post-insertion graph audit against ontology registry |
| `.claude/skills/graph-remediation/` | LLM-generated fix plan, Cypher validation gate, safe execution |
| `.claude/skills/langgraph-agent-workflow/` | LangGraph StateGraph typed state, nodes, conditional edges |

### 5.3 Implementation Sequence

```
1. Author .claude/skills/<feature>/SKILL.md
2. Write failing tests
3. Implement to make tests pass
4. Run full test suite + coverage check
```

---

## 6. Validation Architecture

### 6.1 Pre-Insertion Validator (`app/ontology/validator.py`)

Stateless functions operating against `app/ontology/registry.py`:

| Function | Checks |
|---|---|
| `validate_label(label)` | Label registered + not abstract |
| `validate_property(label, prop, val)` | Property declared for label |
| `validate_inheritance(child, parent)` | Matches inheritance map |
| `validate_relationship(type, src, tgt)` | Exists in relationship map; catches reversed direction |
| `validate_cardinality(label, edges)` | Mandatory edges (min≥1) exist |

### 6.2 Post-Insertion Auditor (`app/ontology/auditor.py`)

Queries live Neo4j via `CALL db.labels()`, `MATCH (n)-[r]->(m)`, etc., then runs the same validation functions against the actual graph state. Catches:
- Manual graph edits that violate ontology
- Partial migrations / pipeline bugs
- Missing mandatory relationships
- Invalid inheritance chains

### 6.3 Case-Insensitive Primitive Types

`attr_type` values `"string"`, `"integer"`, `"boolean"`, `"double"` are normalized to `"String"`, `"Integer"`, `"Boolean"`, `"Double"` (canonical forms seeded as `:PrimitiveType` nodes in migrations).

---

## 7. Strict Constraints

### 7.1 TDD — Mandatory

1. Red: Write failing test first.
2. Green: Minimum implementation.
3. Refactor: Clean up.
4. No production code without a test.

### 7.2 Ontology Compliance

- All Cypher labels/relationships/properties must match `app/ontology/registry.py`.
- LLM prompts involving the graph must include ontology context.
- Any ontology extension requires: registry update + migration + tests.

### 7.3 All LLM calls through `app/core/llm.py`

No raw HTTP calls to OpenRouter elsewhere.

### 7.4 Async-First

All I/O must be `async`. Blocking I/O forbidden in `async def` contexts.

---

## 8. Code Style & Quality Standards

- **Python:** 3.11+
- **Formatter:** `ruff format`
- **Linter:** `ruff check` (E, W, F, I, UP, B, C4, ANN)
- **Type checker:** `mypy --strict`
- **Type hints mandatory** on all function signatures
- Use `X | None`, `list[X]`, `dict[K,V]` (no `Optional`, `List`, `Dict`)
- Routes contain zero business logic — validate → call service → return

```bash
ruff format .
ruff check . --fix
mypy app/
```

---

## 9. Error Handling Standards

### 9.1 Exception Hierarchy (`app/core/exceptions.py`)

```python
AppBaseError
├── OntologyViolationError    → 409 Conflict
├── IngestionValidationError  → 422 Unprocessable Entity
├── RepositoryError           → 503 Service Unavailable
└── LLMError                  → 502 Bad Gateway
```

### 9.2 Logging

- `logging` module only — never `print()`.
- DEBUG: repositories, agents.
- INFO: service-layer events.
- ERROR: caught exceptions with full traceback.
- Never log secrets (API keys, passwords, raw payloads).

---

## 10. Dependency Management

```toml
[project]
dependencies = [
    "fastapi>=0.115.0",
    "uvicorn[standard]>=0.30.0",
    "pydantic>=2.7.0",
    "pydantic-settings>=2.3.0",
    "neo4j>=5.22.0",
    "langgraph>=0.2.0",
    "langchain-core>=0.3.0",
    "httpx>=0.27.0",
    "openai>=1.0.0",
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

- Pin major versions for production deps.
- Never `pip install` without updating `pyproject.toml`.
- Run `pip install -e ".[dev]"` after changes.

---

## 11. Glossary

| Term | Definition |
|---|---|
| **REX** | Architecture model JSON payload (classes, associations, use cases) |
| **Skill** | Documented capability in `.claude/skills/<name>/SKILL.md` |
| **Ontology** | Formal node/edge/property definitions in `app/ontology/registry.py` |
| **Meta-model** | Abstract schema from which ontology is derived |
| **Pipeline** | Composable `Stage` sequence in `app/pipelines/base.py` |
| **Stage** | Single-responsibility step (`Stage.process(ctx) → ctx`) |
| **Pre-insertion** | Validation before Neo4j write (Pydantic + OntologyValidator) |
| **Post-insertion** | Audit of actual graph state against registry (OntologyAuditor) |
| **Repository** | Class in `app/repositories/` owning all Cypher for a domain |
| **TDD** | Test-Driven Development: failing test before implementation |

---

> **Last Updated:** 2026-06-23
> **Owner:** Architecture Team.
> **Review Cycle:** Update whenever a skill is added, architecture changes, or new constraints are introduced.
>
> _Every contributor — human or AI — must read this document in full before making any change._
