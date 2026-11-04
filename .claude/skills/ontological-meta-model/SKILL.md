# Skill: Ontological Meta-model Specification

## Purpose

This skill defines the foundational ontological meta-model used to store, query, and reason about software engineering concepts (such as domain models, use cases, actors, and system behaviors) within our Neo4j knowledge graph. All LLM operations via OpenRouter and graph mutations via LangGraph must strictly conform to this schema.

---

## Metamodel Description

### 1. Nodes (Classes) and Their Properties

Below is the strict list of allowed node labels (Classes) and their respective properties. If a property is marked as `(abstract)`, this class serves as a conceptual parent and should not be instantiated directly as a node, but its properties are inherited.

| Class                   | Properties                                            |
| ----------------------- | ----------------------------------------------------- |
| Type                    | _(abstract)_                                          |
| PrimitiveType           | _(none)_                                              |
| Enum                    | name: String                                          |
| Class                   | name: String                                          |
| ClassAttribute          | name: String, owner: String                            |
| ClassMask               | name: String _(inherited)_                            |
| ClassMaskAttribute      | label: String                                         |
| RelationClassReference  | identifier: String, min: int, max: int               |
| Relation                | identifier: String                                    |
| UseCase                 | name: String                                          |
| Actor                   | name: String, description: String                     |
| Event                   | name: String                                          |
| Step                    | code: String, step_code: String, description: String  |
| DomainNarrative         | name: String, narrative: String                       |
| FunctionalRequirement   | code: String, description: String, objective: String, priority: String, actor_name: String |
| NonFunctionalRequirement| code: String, description: String                     |
| BusinessRule            | code: String, description: String                     |
| Action                  | _(none)_                                              |
| Decision                | _(none)_                                              |
| GenerateGraphic         | _(none)_                                              |
| ClassManipulationAction | _(none)_                                              |
| Read                    | _(none)_                                              |
| Create                  | _(none)_                                              |
| Delete                  | _(none)_                                              |
| Update                  | _(none)_                                              |
| ReadWithFilter          | _(none)_                                              |
| ReadWithTextualFilter   | matchPercent: double                                  |
| GraphicClassTarget      | _(none)_                                              |
| GraphicClassTargetGroup | identifier: String                                    |

> **Enforcement Rule:** Node creation Cypher MUST NOT introduce labels or properties outside this table. Any unlisted label or property constitutes a **schema violation** and must be rejected by the LangGraph validation agent before the mutation reaches the database.

---

### 2. Inheritance Relationships

The meta-model utilizes an inheritance pattern. In the Neo4j graph implementation, a child node type **MUST** implicitly carry or support the structural expectations of its parent. The conceptual relationship is represented as `child -[:INHERITS]-> parent`.

| Child                   | Parent                  |
| ----------------------- | ----------------------- |
| PrimitiveType           | Type                    |
| Enum                    | Type                    |
| ClassMask               | Class                   |
| ClassMaskAttribute      | ClassAttribute          |
| Action                  | Step                    |
| Decision                | Step                    |
| ClassManipulationAction | Action                  |
| GenerateGraphic         | Action                  |
| Read                    | ClassManipulationAction |
| Create                  | ClassManipulationAction |
| Delete                  | ClassManipulationAction |
| Update                  | ClassManipulationAction |
| ReadWithFilter          | Read                    |
| ReadWithTextualFilter   | ReadWithFilter          |
| GraphicClassTargetGroup | GraphicClassTarget      |

> **Enforcement Rule:** Every `[:INHERITS]` edge must flow strictly from child to parent as listed above. Reverse or lateral inheritance edges are schema violations. Abstract classes (e.g., `Type`) must never appear as the source (`child`) of an `[:INHERITS]` edge.

---

### 3. Association Relationships (Graph Edges)

These are the strict edge types (Relationships) allowed between specific node labels, including their directional constraints and cardinalities (`Min` / `Max`). An asterisk `*` denotes unbound upper limits.

| From (Source Node)      | Relationship Type | To (Target Node)       | Min | Max |
| ----------------------- | ----------------- | ---------------------- | --- | --- |
| ClassAttribute          | VALUED_BY         | Type                   | 1   | 1   |
| ClassAttribute          | VALUED_BY         | Enum                   | 1   | 1   |
| ClassAttribute          | VALUED_BY         | Class                  | 1   | 1   |
| ClassAttribute          | BELONGS_TO        | Class                  | 1   | \*  |
| ClassMask               | HAS_ATTRIBUTE     | ClassMaskAttribute     | 1   | \*  |
| ClassMask               | MASKS             | Class                  | 1   | \*  |
| RelationClassReference  | REFERS_TO         | Class                  | 1   | 1   |
| Relation                | HAS_REFERENCE     | RelationClassReference | 1   | 1   |
| UseCase                 | HAS_EVENT         | Event                  | 1   | \*  |
| Actor                   | TRIGGERS          | Event                  | 1   | \*  |
| Event                   | HAS_STEP          | Step                   | 1   | \*  |
| Event                   | SATISFIES         | FunctionalRequirement  | 1   | \*  |
| Step                    | NEXT_STEP         | Step                   | 0   | \*  |
| Step                    | MANIPULATES       | Action                 | 0   | \*  |
| Read                    | TARGETS_CLASS     | Class                  | 0   | \*  |
| Read                    | TARGETS_ATTRIBUTE | ClassAttribute         | 0   | \*  |
| Create                  | TARGETS_CLASS     | Class                  | 0   | \*  |
| Create                  | TARGETS_ATTRIBUTE | ClassAttribute         | 0   | \*  |
| Update                  | TARGETS_CLASS     | Class                  | 0   | \*  |
| Update                  | TARGETS_ATTRIBUTE | ClassAttribute         | 0   | \*  |
| Delete                  | TARGETS_CLASS     | Class                  | 0   | \*  |
| Delete                  | TARGETS_ATTRIBUTE | ClassAttribute         | 0   | \*  |
| Action                  | TARGETS_CLASS     | Class                  | 0   | \*  |
| Action                  | TARGETS_ATTRIBUTE | ClassAttribute         | 0   | \*  |
| Decision                | TARGETS_CLASS     | Class                  | 0   | \*  |
| Decision                | TARGETS_ATTRIBUTE | ClassAttribute         | 0   | \*  |
| FunctionalRequirement   | DEPENDS_ON        | FunctionalRequirement  | 0   | \*  |
| FunctionalRequirement   | APPLIES           | BusinessRule           | 0   | \*  |
| ClassManipulationAction | TARGETS_CLASS     | Class                  | 0   | \*  |
| ClassManipulationAction | TARGETS_ATTRIBUTE | ClassAttribute         | 0   | \*  |
| ReadWithFilter          | USES_MASK         | ClassMask              | 0   | \*  |
| GenerateGraphic         | HAS_TARGET        | GraphicClassTarget     | 1   | \*  |
| GraphicClassTarget      | TARGETS_CLASS     | Class                  | 1   | 1   |

> **Enforcement Rule:** Only the relationship types listed in this table are permitted between their specified source and target node labels. Relationship directionality is fixed and must not be reversed. Cardinality lower bounds of `1` are mandatory — the LangGraph agent must verify that at least one such edge exists after any creation operation involving the source node.
>
> **Validator semantics** (`app/ontology/validator.py`):
>
> - **Subtype resolution:** a relationship declared for a parent label also holds for its subtypes, on both the source and the target side (e.g. `Event -[:HAS_STEP]-> ReadWithFilter` is valid because `ReadWithFilter` → `Read` → … → `Step`). `INHERITS` is the exception and is matched exactly against the declared parent.
> - **Alternatives:** several rows of the same relationship type with different targets (e.g. `VALUED_BY` to `Type`, `Enum` or `Class`) are alternatives. A missing mandatory type is reported once as `CARDINALITY_VIOLATION`, listing the allowed targets.
> - **Intrinsic inheritance:** `INHERITS` edges are part of the meta-model itself and are not required in submitted payloads, so they are excluded from the cardinality check.

---

## Validation & LLM Instructions

### Rule 1 — Cypher Generation Constraint

Any Cypher query generated by OpenRouter models to create or update nodes/edges **MUST** strictly adhere to the types, properties, and cardinalities specified in Sections 1–3 above. The following sub-rules apply unconditionally:

- **No unlisted labels.** A `MERGE` or `CREATE` statement must not introduce a node label absent from Section 1.
- **No unlisted properties.** Properties not defined for a given class in Section 1 must not be set on that node.
- **No unlisted relationship types.** Only relationship type names from Section 3 are valid. Synonyms or reformulations (e.g., `HAS_CLASS` instead of `TARGETS_CLASS`) are violations.
- **Abstract class instantiation is forbidden.** The label `Type` must never appear as the sole label of a concrete node.
- **Cardinality must be encoded as relationship properties.** Every association edge must carry `{minCardinality: <min>, maxCardinality: '<max>'}` properties, where `*` is stored as the string `"*"`.
- **Use `MERGE` for idempotency.** All generated Cypher must use `MERGE` (not `CREATE`) to prevent duplicate nodes and edges across repeated LangGraph runs.

### Rule 2 — Architecture Review Guardrails

When performing an architecture review, LangGraph agents must parse the incoming software design artifact against this meta-model and apply the following checks in order:

1. **Label Check** — Every entity in the design maps to exactly one allowed node label from Section 1. Unmapped entities are flagged as `UNKNOWN_LABEL` violations.
2. **Property Check** — Every attribute of a design entity maps to a declared property for its resolved label. Extra or mistyped properties are flagged as `INVALID_PROPERTY` violations.
3. **Inheritance Integrity Check** — Every stated subtype relationship must exactly match an entry in Section 2. Undeclared inheritance is flagged as `INVALID_INHERITANCE`.
4. **Edge Type Check** — Every association between two entities must match a row in Section 3 (correct source label, relationship type, and target label). Mismatches are flagged as `INVALID_EDGE_TYPE`.
5. **Cardinality Check** — After all nodes and edges are resolved, the agent verifies that mandatory lower bounds (`Min = 1`) are satisfied. Missing mandatory edges are flagged as `CARDINALITY_VIOLATION`.
6. **Abstract Instantiation Check** — Any design element mapped to an abstract class (`Type`) is flagged as `ABSTRACT_INSTANTIATION`.

> **Escalation Policy:** Any flagged violation MUST halt the graph mutation pipeline and surface a structured error report to the orchestrating LangGraph node before any `MERGE` is committed to Neo4j. Violations must not be silently ignored or auto-corrected without explicit human or supervisor-agent approval.

---

## Quick Reference — Violation Taxonomy

| Violation Code           | Trigger Condition                                              |
| ------------------------ | -------------------------------------------------------------- |
| `UNKNOWN_LABEL`          | Node label not listed in Section 1                             |
| `INVALID_PROPERTY`       | Property not declared for the node's label                     |
| `ABSTRACT_INSTANTIATION` | Concrete node created with an abstract label                   |
| `INVALID_INHERITANCE`    | `[:INHERITS]` edge not listed in Section 2                     |
| `INVALID_EDGE_TYPE`      | Relationship type, source, or target not in Section 3          |
| `CARDINALITY_VIOLATION`  | Mandatory (`Min ≥ 1`) edge missing after node creation         |
| `DIRECTION_VIOLATION`    | Relationship edge direction reversed from Section 3 definition |

---

## 10. Implementation Checklist

- [ ] SKILL.md authored and reviewed
- [ ] Failing tests written for label, property, relationship, cardinality, and abstract instantiation violations
- [ ] Ontology validation module implemented in `app/ontology/`
- [ ] Pydantic models for all ontology node labels defined
- [ ] Ontology excerpt formatter for LLM prompt injection implemented
- [ ] Neo4j constraints (unique properties, existence) created via migration
- [ ] All tests pass
- [ ] Ontology compliance verified against live Neo4j schema
- [ ] Code reviewed and merged

---

## File Metadata

| Field          | Value                                                                            |
| -------------- | -------------------------------------------------------------------------------- |
| Skill path     | `.claude/skills/ontological-meta-model/SKILL.md`                                 |
| Schema version | `1.0.0`                                                                          |
| Target systems | Neo4j (graph store), LangGraph (agent orchestration), OpenRouter (LLM inference) |
| Maintained by  | Knowledge Graph Engineering Team                                                 |
| Last reviewed  | 2026-06-15                                                                       |
