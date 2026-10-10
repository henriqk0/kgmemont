# Skill: Graph Ontology Audit

## Purpose

Specifies post-insertion validation of the live Neo4j graph against the canonical ontology registry. Where pre-insertion validation (`ontological-meta-model`) checks data *before* it reaches the database, the auditor queries what *actually exists* and catches issues pre-insertion cannot detect: manual edits, partial migrations, pipeline bugs, and bit rot.

> **Dependency:** Relies on `ontological-meta-model` for the registry definitions and Neo4j for the live graph queries.

## 1. Implementation Status

- **Planned — not yet implemented on `main`.** There is currently **no** `app/ontology/auditor.py`, no `app/api/v1/routes/audit.py`, and no `tests/unit/test_ontology_auditor.py`.
- The foundations this skill builds on **do** exist and are listed in §5/§6.

## 2. Two-Layer Validation Concept

```
Pre-insertion (OntologyValidator)      Post-insertion (OntologyAuditor)
─────────────────────────────           ─────────────────────────────
Pure functions, no I/O                 Queries live Neo4j
Validates payloads before write        Validates actual graph state
Rejects invalid input early            Catches graph corruption over time
Stateless                              Requires database connection
```

## 3. Audit Methods

The `OntologyAuditor` should run five distinct audit checks, implemented over `BaseRepository.run_query` (all queries must use `$` parameters only):

### 3.1 Label Audit

- **Query:** `CALL db.labels() YIELD label`
- **Check:** Every label in the graph is registered in `NODE_LABELS` and is not abstract.
- **Violations:** `UNKNOWN_LABEL`, `ABSTRACT_INSTANTIATION`
- **Reuse:** `OntologyRepository.get_schema_labels()` already reads live labels.

### 3.2 Property Audit

- **Query:** `MATCH (n) WHERE head(labels(n)) = $label RETURN n.name AS name, keys(n) AS props`
- **Check:** Every property on every node is declared in `NODE_LABELS[label].properties`.
- **Violations:** `INVALID_PROPERTY`
- **Notes:** Identity keys in the current registry are `Class.name`, `ClassAttribute (owner, name)`, `Relation.identifier`, `RelationClassReference.identifier`, `Step.code`; audit those in addition to any node carrying extra properties.

### 3.3 Relationship Audit

- **Query:** `MATCH (src)-[r]->(tgt) RETURN type(r) AS rel_type, head(labels(src)) AS src_label, head(labels(tgt)) AS tgt_label`
- **Check:** Every `(rel_type, src_label, tgt_label)` triple exists in `RELATIONSHIP_MAP` (the registry exposes both the flat `RELATIONSHIP_DEFS` list and the keyed `RELATIONSHIP_MAP`). Detects reversed direction.
- **Violations:** `INVALID_EDGE_TYPE`, `DIRECTION_VIOLATION`

### 3.4 Inheritance Audit

- **Query:** `MATCH (child)-[r:INHERITS]->(parent) RETURN head(labels(child)) AS child_label, head(labels(parent)) AS parent_label`
- **Check:** Every `:INHERITS` edge matches `INHERITANCE_MAP` (e.g. `Read → ClassManipulationAction → Action → Step`).
- **Violations:** `INVALID_INHERITANCE`

### 3.5 Cardinality Audit

- **Query:** `MATCH (n) WHERE head(labels(n)) = $label OPTIONAL MATCH (n)-[r]->() RETURN n, collect(DISTINCT type(r)) AS edge_types`
- **Check:** Every node has all mandatory outgoing edges (`min_cardinality >= 1`), computed via `_get_mandatory_edges(label)` from the registry.
- **Violations:** `CARDINALITY_VIOLATION`

## 4. Error Handling

- If a Cypher query fails (e.g., Neo4j unavailable), the auditor catches the exception and records an `AUDIT_ERROR` violation.
- Other audit methods continue to run independently.
- The `audit_all()` method aggregates results from all five checks.

## 5. Proposed API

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

## 6. Key Files

| File | Role |
|---|---|
| `app/ontology/auditor.py` | **Planned** — `OntologyAuditor` with 5 audit methods + `audit_all()` |
| `app/api/v1/routes/audit.py` | **Planned** — `POST /api/v1/audit/` endpoint |
| `app/ontology/registry.py` | Canonical definitions the audit checks against (`NODE_LABELS`, `RELATIONSHIP_MAP`, `INHERITANCE_MAP`, `_get_mandatory_edges`) |
| `app/ontology/validator.py` | Shared violation helpers (`Violation`, `validate_label`, `validate_relationship`, …) |
| `app/repositories/base.py` | `BaseRepository.run_query` — the query path the auditor should use |
| `app/repositories/ontology_repo.py` | `OntologyRepository.get_schema_labels()` — reusable live-label reader |
| `tests/unit/test_ontology_auditor.py` | **Planned** — audit method tests + error handling |

## 7. Dependencies

- `ontological-meta-model` skill (registry + validation helpers)
- `app/repositories/base.py` (`BaseRepository`)
- Live Neo4j instance

## 8. Constraints

- Auditor requires a live Neo4j connection — no mock mode.
- Queries are limited (100–500 rows per audit method) to avoid performance impact on large graphs.
- The auditor is **read-only** — it never creates, updates, or deletes graph data.
- Follow TDD (§6.1 of CLAUDE.md): write failing `tests/unit/test_ontology_auditor.py` before implementing.

## 9. Test Plan

- [ ] Label audit passes for known labels, fails for unknown/abstract labels
- [ ] Inheritance audit passes for valid `:INHERITS` edges, fails for mismatched parents
- [ ] Relationship audit passes for valid edges, fails for reversed/direction violations
- [ ] Property audit detects undeclared properties
- [ ] Cardinality audit detects missing mandatory edges
- [ ] `audit_all()` aggregates all checks and handles query errors gracefully
- [ ] API endpoint returns 200 with violation list
- [ ] API endpoint handles DB errors without crashing