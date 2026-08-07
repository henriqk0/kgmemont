# Skill: Graph Remediation

## Purpose

Automatically repairs ontology violations discovered in the live Neo4j graph by the `graph-audit` skill. Uses an LLM to generate a targeted fix plan from the violation list, validates each proposed Cypher statement against the ontology registry, executes them safely, and re-audits to confirm the graph is clean.

> **Dependency:** Relies on `ontological-meta-model` for registry definitions, `graph-audit` for violation detection, `pipeline-abstraction` for stage composition, and `app/core/llm.py` for LLM calls.

## 1. Remediation Pipeline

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

## 2. LLM Fix Planner

Input to LLM:

```
You are a Neo4j graph repair assistant. The ontology registry defines these labels:
  Class {name}, Enum {name}, ClassAttribute {name}, PrimitiveType, ...

And these relationships:
  ClassAttribute -[:BELONGS_TO]-> Class|Enum|ClassMask
  ClassAttribute -[:VALUED_BY]-> Type
  Event -[:HAS_STEP]-> Step
  ...

Current violations:
  1. CARDINALITY_VIOLATION: Node 'Class' (Livro) lacks mandatory 'HAS_EVENT' -> Event
  2. UNKNOWN_LABEL: Node label 'BogusLabel' is not defined in the ontology registry.

Generate minimal Cypher statements to fix each violation.
Rules:
- Only use: MERGE, SET, REMOVE x.property, DELETE node, CREATE (node)-[:REL]->(node)
- Never use: DETACH DELETE, REMOVE n:Label, CALL, CREATE INDEX, DROP
- Every label and relationship type must exist in the registry above.
- Return a JSON array: [{"statement": "CYPHER", "description": "what it does"}]
```

Output: `list[dict]` with `statement` and `description`.

## 3. Cypher Validation Gate

Before any statement executes, it passes through a validator that checks:

| Check | Rule |
|---|---|
| Allowed operations | Only `MERGE`, `SET`, `REMOVE x.property`, `DELETE ...` with explicit MATCH, `CREATE ...` with explicit MATCH |
| Forbidden operations | `DETACH DELETE`, `REMOVE n:`, `CREATE INDEX`, `DROP`, `CALL`, bare `MATCH` without `CREATE/MERGE/DELETE` |
| Label registration | Every label in the statement matches `NODE_LABELS` and is not abstract |
| Relationship registration | Every relationship type matches `RELATIONSHIP_MAP` for its source/target labels |
| Parameter safety | No string interpolation — all values must use `$param` syntax |

Statements that fail validation are rejected with an explanation and never reach the graph.

## 4. Fix Executor

```python
class RemediationExecutor:
    async def dry_run(self, statements: list[dict]) -> dict:
        """Parse and validate each statement, return planned changes without executing."""

    async def execute(self, statements: list[dict]) -> dict:
        """Validate then execute each statement in a transaction."""
```

- Dry-run mode parses and validates all statements, returns a human-readable plan.
- Execute mode runs each validated statement via `BaseRepository.run_query`.
- Results include per-statement status, records affected, and any errors.

## 5. API

```
POST /api/v1/audit/fix
{
  "dry_run": true        # optional, default true
}

Response (dry_run=true):
{
  "violations": [...],   # from audit
  "fix_plan": [
    {"statement": "MATCH ... MERGE ...", "description": "...", "valid": true}
  ],
  "dry_run": true
}

Response (dry_run=false):
{
  "violations": [...],
  "fix_plan": [...],
  "execution": [
    {"statement": "...", "status": "ok", "records": 1}
  ],
  "post_audit_violations": [...],   # re-audit after fix
  "dry_run": false
}
```

## 6. Key Files

| File | Role |
|---|---|
| `app/remediation/validator.py` | Cypher statement parser and ontology gate |
| `app/remediation/planner.py` | LLM prompt builder and response parser |
| `app/remediation/executor.py` | Dry-run and execute modes |
| `app/remediation/pipeline.py` | Pipeline stages composing the remediation flow |
| `app/api/v1/routes/remediate.py` | `POST /api/v1/audit/fix` endpoint |
| `tests/unit/test_remediation_validator.py` | Cypher validation tests |
| `tests/unit/test_remediation_executor.py` | Executor tests |
| `tests/unit/test_remediation_planner.py` | Planner tests |

## 7. Dependencies

- `ontological-meta-model` skill (registry for validation)
- `graph-audit` skill (violation detection)
- `pipeline-abstraction` skill (pipeline stages)
- `app/core/llm.py` (LLM completion)
- `app/repositories/base.py` (Cypher execution)

## 8. Constraints

- Dry-run is **always** the default — explicit `dry_run: false` is required to mutate.
- Every statement is validated against the ontology **before** execution.
- Statements that fail validation are **rejected**, never skipped or approximated.
- The LLM never receives raw Neo4j credentials or connection strings.
- Generated Cypher is constrained to a whitelist of patterns (see §3).
- After execution, re-audit runs automatically to confirm the fix.

## 9. Test Plan

### Cypher Validator
- [ ] Accepts valid `MERGE` with registered labels and relationships
- [ ] Accepts valid `SET` property update
- [ ] Accepts valid `REMOVE x.property`
- [ ] Accepts valid `MATCH + DELETE` (not DETACH)
- [ ] Accepts valid `MATCH + CREATE` pair
- [ ] Rejects `DETACH DELETE`
- [ ] Rejects `REMOVE n:Label`
- [ ] Rejects unregistered labels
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

## 10. Implementation Checklist

- [ ] SKILL.md authored and reviewed
- [ ] Failing tests written for Cypher validator
- [ ] Failing tests written for planner
- [ ] Failing tests written for executor
- [ ] Implementation: Cypher validator
- [ ] Implementation: planner → LLM prompt
- [ ] Implementation: executor (dry-run + execute)
- [ ] Implementation: pipeline stages
- [ ] Implementation: API endpoint
- [ ] All tests pass
- [ ] Coverage threshold met
- [ ] Code reviewed and merged
