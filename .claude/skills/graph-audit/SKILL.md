# Skill: Graph Ontology Audit

## Purpose

Provides post-insertion validation of the live Neo4j graph against the canonical ontology registry. Where pre-insertion validation (`ontological-meta-model`) checks data *before* it reaches the database, the auditor queries what *actually exists* and catches issues that pre-insertion cannot detect: manual edits, partial migrations, pipeline bugs, and bit rot.

> **Dependency:** Relies on `ontological-meta-model` for the registry definitions and `Neo4j` for the live graph queries.

## 1. Two-Layer Validation Concept

```
Pre-insertion (OntologyValidator)      Post-insertion (OntologyAuditor)
─────────────────────────────           ─────────────────────────────
Pure functions, no I/O                 Queries live Neo4j
Validates payloads before write        Validates actual graph state
Rejects invalid input early            Catches graph corruption over time
Stateless                              Requires database connection
```

## 2. Audit Methods

The `OntologyAuditor` runs five distinct audit checks:

### 2.1 Label Audit

- **Query:** `CALL db.labels() YIELD label`
- **Check:** Every label in the graph is registered in `NODE_LABELS` and is not abstract.
- **Violations:** `UNKNOWN_LABEL`, `ABSTRACT_INSTANTIATION`

### 2.2 Property Audit

- **Query:** `MATCH (n) WHERE head(labels(n)) = $label RETURN n.name AS name, keys(n) AS props`
- **Check:** Every property on every node is declared in the registry for its label.
- **Violations:** `INVALID_PROPERTY`

### 2.3 Relationship Audit

- **Query:** `MATCH (src)-[r]->(tgt) RETURN type(r) AS rel_type, head(labels(src)) AS src_label, head(labels(tgt)) AS tgt_label`
- **Check:** Every relationship type + source/target label combination exists in `RELATIONSHIP_DEFS`. Detects reversed direction.
- **Violations:** `INVALID_EDGE_TYPE`, `DIRECTION_VIOLATION`

### 2.4 Inheritance Audit

- **Query:** `MATCH (child)-[r:INHERITS]->(parent) RETURN head(labels(child)) AS child_label, head(labels(parent)) AS parent_label`
- **Check:** Every `:INHERITS` edge matches the `INHERITANCE_MAP`.
- **Violations:** `INVALID_INHERITANCE`

### 2.5 Cardinality Audit

- **Query:** `MATCH (n) WHERE head(labels(n)) = $label OPTIONAL MATCH (n)-[r]->() RETURN n, collect(DISTINCT type(r)) AS edge_types`
- **Check:** Every node has all mandatory outgoing edges (min_cardinality ≥ 1).
- **Violations:** `CARDINALITY_VIOLATION`

## 3. Error Handling

- If a Cypher query fails (e.g., Neo4j unavailable), the auditor catches the exception and records an `AUDIT_ERROR` violation.
- Other audit methods continue to run independently.
- The `audit_all()` method aggregates results from all five checks.

## 4. API

```
POST /api/v1/audit/

Response:
{
  "violations": [
    {"code": "UNKNOWN_LABEL", "detail": "...", "source": "..."}
  ],
  "count": 0
}
```

- No request body required.
- Requires Neo4j to be connected.
- HTTP 200 always (errors recorded as `AUDIT_ERROR` violations).

## 5. Key Files

| File | Role |
|---|---|
| `app/ontology/auditor.py` | `OntologyAuditor` with 5 audit methods + `audit_all()` |
| `app/api/v1/routes/audit.py` | `POST /api/v1/audit/` endpoint |
| `app/ontology/registry.py` | Canonical definitions that audit checks against |
| `app/ontology/validator.py` | Shared validation functions (`validate_label`, `validate_relationship`, etc.) |
| `tests/unit/test_ontology_auditor.py` | 11 tests covering all audit methods + error handling |
| `tests/unit/test_routes.py` | `test_audit_endpoint` |

## 6. Dependencies

- `ontological-meta-model` skill (registry + validation functions)
- `app/repositories/base.py` (`BaseRepository` for Cypher execution)
- Live Neo4j instance

## 7. Constraints

- Auditor requires a live Neo4j connection — no mock mode.
- Queries are limited (100-500 rows per audit method) to avoid performance impact on large graphs.
- Property audit only checks nodes with `name` or `identifier` properties — nodes without these are still validated for property keys.
- The auditor is **read-only** — it never creates, updates, or deletes graph data.

## 8. Test Plan

- [ ] Label audit passes for known labels, fails for unknown/abstract labels
- [ ] Inheritance audit passes for valid `:INHERITS` edges, fails for mismatched parents
- [ ] Relationship audit passes for valid edges, fails for reversed/direction violations
- [ ] Property audit detects undeclared properties
- [ ] Cardinality audit detects missing mandatory edges
- [ ] `audit_all()` aggregates all checks and handles query errors gracefully
- [ ] API endpoint returns 200 with violation list
- [ ] API endpoint handles DB errors without crashing

## 9. Implementation Checklist

- [ ] SKILL.md authored and reviewed
- [ ] Failing tests written
- [ ] Implementation written to pass tests
- [ ] All 5 audit methods implemented
- [ ] Error handling for DB failures
- [ ] API endpoint wired into routes
- [ ] Code reviewed and merged
