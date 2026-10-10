# Skill: Graph Remediation

## Purpose

Specifies automatic repair of ontology violations discovered in the live Neo4j graph by the `graph-audit` skill: an LLM generates a targeted fix plan from the violation list, each proposed Cypher statement is validated against the ontology registry, the valid ones are executed safely, and a re-audit confirms the graph is clean. Follows the same trust boundary pattern the ingestion pipeline already uses (labels/relationship types are whitelisted against the registry before any Cypher is issued — see `app/repositories/ingestion_repo.py`).

> **Dependency:** Relies on `ontological-meta-model` for registry definitions, `graph-audit` for violation detection, and `app/core/llm.py` for LLM calls.

## 1. Implementation Status

- **Planned — not yet implemented on `main`.** There is currently **no** `app/remediation/` package, no `app/api/v1/routes/remediate.py`, and no remediation tests.
- Depends on `graph-audit` being implemented first (no violation source exists yet).

## 2. Remediation Pipeline

```
Audit (violations)
    │
    ▼
Plan (LLM generates Cypher fixes)
    │
    ▼
Validate (each statement checked against registry)
    │
    ├── dry_run=True  →  return planned changes, no execution
    └── dry_run=False →  execute validated statements
            │
            ▼
    Re-audit (confirm violations resolved)
```

## 3. LLM Fix Planner

Input to LLM (via `app/core/llm.complete`):

```
You are a Neo4j graph repair assistant. The ontology registry defines these labels:
  Class {name}, Enum {name}, ClassAttribute {name, owner}, PrimitiveType, ...

And these relationship types (registry RELATIONSHIP_MAP):
  ClassAttribute -[:BELONGS_TO]-> Class|Enum|ClassMask
  ClassAttribute -[:VALUED_BY]-> Type
  Event -[:HAS_STEP]-> Step
  ...

Current violations:
  1. CARDINALITY_VIOLATION: ...
  2. UNKNOWN_LABEL: Node label 'BogusLabel' is not defined in the ontology registry.

Generate minimal Cypher statements to fix each violation.
Rules:
- Only use: MERGE, SET, REMOVE x.property, DELETE node, CREATE (node)-[:REL]->(node)
- Never use: DETACH DELETE, REMOVE n:Label, CALL, CREATE INDEX, DROP
- Every label and relationship type must exist in the registry above.
- Return a JSON array: [{"statement": "CYPHER", "description": "what it does"}]
```

Output: `list[dict]` with `statement` and `description`.

## 4. Cypher Validation Gate

Before any statement executes, it passes through a validator that checks:

| Check | Rule |
|---|---|
| Allowed operations | Only `MERGE`, `SET`, `REMOVE x.property`, `DELETE ...` with explicit `MATCH`, `CREATE ...` with explicit `MATCH` |
| Forbidden operations | `DETACH DELETE`, `REMOVE n:`, `CREATE INDEX`, `DROP`, `CALL`, bare `MATCH` without `CREATE/MERGE/DELETE` |
| Label registration | Every label matches `NODE_LABELS` and is not abstract (`ABSTRACT_LABELS`) |
| Relationship registration | Every `(type, source, target)` matches `RELATIONSHIP_MAP` |
| Parameter safety | No string interpolation — all values must use `$param` syntax |

Statements that fail validation are rejected with an explanation and never reach the graph. This mirrors the registry whitelist already applied in `app/repositories/ingestion_repo.py`.

## 5. Fix Executor

```python
class RemediationExecutor:
    async def dry_run(self, statements: list[dict]) -> dict:
        """Parse and validate each statement, return planned changes without executing."""

    async def execute(self, statements: list[dict]) -> dict:
        """Validate then execute each statement via BaseRepository.run_query."""
```

- Dry-run mode parses and validates all statements, returns a human-readable plan.
- Execute mode runs each validated statement through `app/repositories/base.py::BaseRepository.run_query`.
- Results include per-statement status, records affected, and any errors.

## 6. Proposed API

```
POST /api/v1/audit/fix
{
  "dry_run": true        # optional, default true
}

Response (dry_run=true):
{
  "violations": [...],   # from audit
  "fix_plan": [ {"statement": "...", "description": "...", "valid": true} ],
  "dry_run": true
}

Response (dry_run=false):
{
  "violations": [...],
  "fix_plan": [...],
  "execution": [ {"statement": "...", "status": "ok", "records": 1} ],
  "post_audit_violations": [...],   # re-audit after fix
  "dry_run": false
}
```

## 7. Key Files

| File | Role |
|---|---|
| `app/remediation/validator.py` | **Planned** — Cypher statement parser and ontology gate |
| `app/remediation/planner.py` | **Planned** — LLM prompt builder and response parser |
| `app/remediation/executor.py` | **Planned** — dry-run and execute modes |
| `app/remediation/pipeline.py` | **Planned** — pipeline stages composing the remediation flow |
| `app/api/v1/routes/remediate.py` | **Planned** — `POST /api/v1/audit/fix` endpoint |
| `app/repositories/base.py` | `BaseRepository.run_query` — execution path |
| `app/core/llm.py` | `complete()` — LLM calls |
| `app/ontology/registry.py` | `NODE_LABELS`, `ABSTRACT_LABELS`, `RELATIONSHIP_MAP` — validation source |
| `app/repositories/ingestion_repo.py` | Existing registry-whitelist precedent to mirror |
| `tests/unit/test_remediation_*.py` | **Planned** — validator / planner / executor tests |

## 8. Dependencies

- `ontological-meta-model` skill (registry)
- `graph-audit` skill (violation detection — **not yet implemented**)
- `app/core/llm.py`, `app/repositories/base.py`

## 9. Constraints

- Dry-run is **always** the default — explicit `dry_run: false` is required to mutate.
- Every statement is validated against the ontology **before** execution.
- Statements that fail validation are **rejected**, never skipped or approximated.
- The LLM never receives raw Neo4j credentials or connection strings.
- Generated Cypher is constrained to a whitelist of patterns (see §4).
- After execution, re-audit runs automatically to confirm the fix.
- Follow TDD (§6.1 of CLAUDE.md): write failing remediation tests before implementing.

## 10. Test Plan

### Cypher Validator
- [ ] Accepts valid `MERGE` with registered labels and relationships
- [ ] Accepts valid `SET` property update
- [ ] Accepts valid `REMOVE x.property`
- [ ] Accepts valid `MATCH + DELETE` (not DETACH)
- [ ] Accepts valid `MATCH + CREATE` pair
- [ ] Rejects `DETACH DELETE`
- [ ] Rejects `REMOVE n:Label`
- [ ] Rejects unregistered labels
- [ ] Rejects abstract-label instantiation
- [ ] Rejects unregistered relationship types
- [ ] Rejects bare `MATCH` without mutation
- [ ] Rejects string interpolation (`'$name'` instead of `$name`)
- [ ] Rejects `CALL`, `CREATE INDEX`, `DROP`

### Planner
- [ ] Builds prompt from violations and registry context
- [ ] Parses LLM response into statement list
- [ ] Handles empty violations (no fix needed)

### Executor
- [ ] Dry-run validates but does not execute
- [ ] Execute runs validated statements
- [ ] Execute re-audits after fix
- [ ] Execute handles statement-level errors gracefully

### API
- [ ] Dry-run returns fix plan without execution
- [ ] Full fix runs, executes, and re-audits