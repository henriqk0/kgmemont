# Skill: Rex JSON Schema Ingestion & Ontological Mapping

## Purpose

This skill defines the structural contract, parsing rules, and ontological mapping strategy
for the incoming JSON configuration payload named `rex`. This skill empowers FastAPI endpoints
to safely validate, parse, and map structural and behavioral system models — domain narrative,
requirements (functional + non-functional), business rules, class models, and use case models —
into their equivalent Neo4j graph nodes and relationships according to our core Ontological
Meta-model (see `.claude/skills/ontological-meta-model/SKILL.md`).

> **Dependency:** This skill is a consumer of the Ontological Meta-model skill. Every mapping
> decision below must be validated against that schema before any graph mutation is committed.

---

## 1. Input JSON Schema Reference (`rex`)

The input JSON payload has **five** root keys: `narrative_models`, `requirement_models`,
`class_models`, `usecase_models`, and `actors`. Below is the authoritative structural blueprint
(after Pydantic normalization, `stereotype` and `attr_type` are case-insensitive).

```json
{
  "narrative_models": {
    "domain_narrative": { "narrative": "String" },
    "questions": ["String"]
  },
  "requirement_models": {
    "functional_requirements": [
      {
        "code": "FR001",
        "description": "String",
        "actor_name": "String",
        "objective": "String",
        "depends_on_requirements_codes": ["String"],
        "apply_business_rules_codes": ["String"],
        "priority": "String"
      }
    ],
    "non_functional_requirements": [
      { "code": "NFR001", "description": "String" }
    ],
    "business_rules": [
      { "code": "BR001", "description": "String" }
    ],
    "questions": ["String"]
  },
  "class_models": {
    "classes": [
      {
        "name": "String",
        "stereotype": "entity | enum | mask | primitive | relation (case-insensitive)",
        "class_attributes": [
          {
            "name": "String",
            "attr_type": "String (primitive or declared Class name)",
            "is_multiple": "Boolean",
            "valid_values": ["String"]
          }
        ]
      }
    ],
    "associations": [
      {
        "src": { "class_name": "String", "class_min": "Integer", "class_max": "Integer | null" },
        "tgt": { "class_name": "String", "class_min": "Integer", "class_max": "Integer | null" }
      }
    ],
    "relations": [],
    "inheritances": [],
    "questions": [
      { "question": "String", "class_names": ["String"] }
    ]
  },
  "usecase_models": {
    "usecases": [
      {
        "name": "String",
        "usecase_events": [
          {
            "name": "String",
            "functional_requirements_codes": ["FR00X"],
            "event_steps": [
              {
                "step_code": "S001",
                "description": "String",
                "next_step": "S002 | null",
                "next_steps": ["S003", "S004"],
                "category": {
                  "operation_type": "input | output | read | create | update | delete | math",
                  "description": "String",
                  "attributes": { "ClassName": ["attribute"] }
                }
              }
            ],
            "actor_name": ["ActorName"]
          }
        ]
      }
    ],
    "questions": [
      { "question": "String", "usecase_names": ["String"] }
    ]
  },
  "actors": [
    { "name": "String", "description": "String" }
  ]
}
```

---

## 2. Field Glossary & Validation Rules

### 2.1 `narrative_models`

| JSON Field            | Type   | Required | Validation Rule                                   |
| --------------------- | ------ | -------- | ------------------------------------------------- |
| `domain_narrative`    | Object | Yes     | Must contain a non-empty `narrative` string       |
| `narrative_models.questions` | Array | No | Free-form clarification questions (not persisted) |

### 2.2 `requirement_models`

| JSON Field | Type  | Required | Validation Rule |
| ---------- | ----- | -------- | --------------- |
| `functional_requirements` | Array | No | Each item requires unique non-empty `code`; `depends_on_requirements_codes` and `apply_business_rules_codes` must reference declared codes |
| `non_functional_requirements` | Array | No | Same shape as functional items minus actor/priority fields |
| `business_rules` | Array | No | Each item requires unique non-empty `code` and `description` |

### 2.3 `class_models`

| JSON Field | Type | Required | Validation Rule |
| ---------- | ---- | -------- | --------------- |
| `classes` | Array | No | `stereotype` normalized to lowercase; allowed set `entity, enum, mask, primitive, relation` |
| `associations` | Array | No | `class_name` refs must resolve to a declared class; `class_max >= class_min` or `null` |
| `relations` | Array | No | If non-empty, must **mirror `associations` exactly** (the payload from REx duplicates them) |
| `inheritances` | Array | No | Reserved for inheritance triples |
| `questions` | Array | No | Clarification questions for the LLM (not persisted) |

#### Attribute Object Rules

| Field          | Type   | Required | Validation Rule                                                                         |
| -------------- | ------ | -------- | --------------------------------------------------------------------------------------- |
| `name`         | String | Yes      | Non-empty; unique within its owning class                                               |
| `attr_type`    | String | Yes      | Case-insensitive; must be a known primitive (`string`, `integer`, `boolean`, `double`, `float`, …) or a declared Class name |
| `is_multiple`  | Boolean| Yes      | `false` → max `1`; `true` → max `*`                                                     |
| `valid_values` | Array  | No       | Non-empty signals an enum-typed attribute → creates an `Enum` node                       |

#### Association Object Rules

| Field | Type | Validation Rule |
| ----- | ---- | --------------- |
| `src` / `tgt` `class_name` | String | Must reference a declared Class name |
| `class_min` | Integer | ≥ 0 |
| `class_max` | Integer \| null | ≥ `class_min`, or `null` (unbounded → `"*"`) |

### 2.4 `usecase_models`

| JSON Field | Type | Required | Validation Rule |
| ---------- | ---- | -------- | --------------- |
| `usecases` | Array | No | `name` is the identity key (unique) |
| `usecase_events[].name` | String | Yes | Event identity key (unique) |
| `usecase_events[].functional_requirements_codes` | Array | No | Must reference declared FR codes |
| `usecase_events[].actor_name` | Array | No | Must reference declared root `actors` names |
| `event_steps[]` | Array | No | `step_code` unique **per event**; `next_step` and `next_steps` are mutually exclusive; `next` targets must reference a step of the same event; `category.operation_type` must be one of `input/output/read/create/update/delete/math`; `category.attributes` class names are resolved tolerantly (diacritics stripped) |

### 2.5 `actors`

| JSON Field | Type | Required | Validation Rule |
| ---------- | ---- | -------- | --------------- |
| `name` | String | Yes | Actor identity key (unique); events reference by name |
| `description` | String | No | Free-form |

---

## 3. Ontological Mapping Strategy

### 3.1 Stereotype → Node Label Mapping

| `stereotype` (normalized) | Neo4j Node Label | Notes |
| ------------------------- | ---------------- | ----- |
| `entity`                  | `Class`          | Standard domain entity |
| `enum`                    | `Enum`           | Inherits `[:INHERITS]->Type` |
| `mask`                    | `ClassMask`      | Inherits `[:INHERITS]->Class` |
| `primitive`               | `PrimitiveType`  | Inherits `[:INHERITS]->Type` |
| `relation`                | `Relation`       | Population driven by `associations` |

### 3.2 Class Model Mapping

```
narrative_models.domain_narrative
  └── MERGE (n:DomainNarrative {name: "domain"})
      ON CREATE/MATCH SET n.narrative = narrative

requirement_models.business_rules[i]              — pass 1: merge nodes
  └── MERGE (b:BusinessRule {code, description})

requirement_models.functional_requirements[i]    — pass 2: merge nodes
  └── MERGE (fr:FunctionalRequirement {code, description, objective, priority, actor_name})

requirement_models.functional_requirements[i]    — pass 3: link (all nodes already exist)
  └── for dep in depends_on_requirements_codes:
        MERGE (fr)-[:DEPENDS_ON {1,*}]->(other:FunctionalRequirement {code: dep})
      for br in apply_business_rules_codes:
        MERGE (fr)-[:APPLIES {1,*}]->(b:BusinessRule {code: br})

class_models.classes[i]
  ├── entity    → MERGE (c:Class {name})
  ├── enum      → MERGE (e:Enum {name}) + INHERITS → (:Type)
  ├── mask      → MERGE (m:ClassMask {name}) + INHERITS → (:Class {name: same})
  ├── primitive → MERGE (p:PrimitiveType {name}) + INHERITS → (:Type)
  └── relation  → handled via associations (no direct node from the class entry)

attribute (per class)
  ├── valid_values non-empty → MERGE (enum:Enum {name: "<Class>.<attr>"})
  │                            MERGE (a)-[:VALUED_BY {1,1}]->(enum)
  ├── attr_type primitive    → canonical primitive node (double/float → Double)
  │                            MERGE (a)-[:VALUED_BY {1,1}]->(node)
  ├── attr_type = other class → MERGE (a)-[:VALUED_BY {1,1}]->(c:Class {name})
  │
  └── MERGE (a:ClassAttribute {owner: <Class>, name})
      MERGE (a)-[:BELONGS_TO {1,*}]->(owner node)

association (a single `relations`/`associations` entry, processed once)
  └── MERGE (r:Relation {identifier: "<src>-><tgt>"})
      MERGE (ref_src:RelationClassReference {identifier: "<src>-><tgt>:src"})
          SET ref_src.min, ref_src.max
      MERGE (ref_tgt:RelationClassReference {identifier: "<src>-><tgt>:tgt"})
          SET ref_tgt.min, ref_tgt.max
      MERGE (r)-[:HAS_REFERENCE {1,1}]->(ref_src / ref_tgt)
      MERGE (ref)-[:REFERS_TO {1,1}]->(class node)
```

> **Identity rule:** `Relation` nodes are keyed by `identifier = "<src.class_name>-><tgt.class_name>"`.
> This prevents the previous bug where all associations collapsed into a single `Relation` node.

> **Reference identity rule:** each `RelationClassReference` is keyed by
> `identifier = "<src>-><tgt>:src|tgt"` (owning relation + side). Keying on `(min, max)` alone made
> relations with equal cardinalities share reference nodes, breaking `REFERS_TO` 1:1.

> **Attribute identity rule:** `ClassAttribute` nodes are keyed by the composite `(owner, name)`.
> The same attribute name on different classes must NOT be conflated.

### 3.3 Use Case Model Mapping

```
actors[i]      → MERGE (a:Actor {name, description})
usecases[i]    → MERGE (uc:UseCase {name})

per usecase_event[j]:
  MERGE (ev:Event {name})
  MERGE (uc)-[:HAS_EVENT {1,*}]->(ev)
  for actor in actor_name: MERGE (ac:Actor {name}) MERGE (ac)-[:TRIGGERS {1,*}]->(ev)
  for fr in functional_requirements_codes: MERGE (ev)-[:SATISFIES {1,*}]->(:FunctionalRequirement {code: fr})

per event_step[k]:
  code = "<event_name>:<step_code>"   (unique Step key)
  MERGE (s:Step {code})
  ON CREATE/MATCH SET s.step_code, s.description
  add action label per category.operation_type (section 3.4)
  MERGE (ev)-[:HAS_STEP {1,*}]->(s)
  for nx in next_step / next_steps: MERGE (s)-[:NEXT_STEP {0,*}]->(:Step {code: "<event_name>:<nx>"})
  for (class, attrs) in category.attributes (resolved tolerantly):
    MERGE (s)-[:TARGETS_CLASS {0,*}]->(:Class {name: class})
    for attr in attrs: MERGE (s)-[:TARGETS_ATTRIBUTE {0,*}]->(:ClassAttribute {owner: class, name: attr})
```

### 3.4 Step `operation_type` → Action Label

| `category.operation_type` | Extra label on the `Step` node |
| ------------------------- | ------------------------------ |
| `read`                    | `Read`                         |
| `create`                  | `Create`                       |
| `update`                  | `Update`                       |
| `delete`                  | `Delete`                       |
| `input` / `output` / `math` | `Action`                     |
| _(no category — branch/validation step)_ | `Decision` |

The metamodel's `Read`/`Create`/`Update`/`Delete` labels inherit
`ClassManipulationAction` (→ `Action` → `Step`), which is what authorizes the
`TARGETS_CLASS` / `TARGETS_ATTRIBUTE` edges from categorized steps. Un-categorized
steps (pure validation/branching, e.g. "Sistema valida …") map to `Decision`.

---

## 4. FastAPI Endpoint Specification

### 4.1 Endpoint Definition

```
POST /api/v1/ingest/rex
Content-Type: application/json
```

| Concern          | Detail                                                          |
| ---------------- | --------------------------------------------------------------- |
| Request body     | Raw JSON matching the `rex` schema (Section 1)                  |
| Async (default)  | `202 Accepted` + `{ "job_id": "<uuid>", "status": "queued" }`   |
| Sync mode (dev)  | `?mode=sync` returns `200 OK` + full ingestion report; `422` on validation failure; `503` on repository failure |

Every request first persists a `(:IngestJob {job_id})` node with `status = "queued"`
(`app/repositories/job_repo.py`); if that write fails the endpoint answers `503` instead of
acking a job it could not record. Both modes then run the *same* job id through
`IngestionJobService.run` (`app/services/job_service.py`), which moves the node to
`running` and finally `completed` / `failed` (with `error` and the JSON-encoded report).
The `job_id` returned in the `202` body, the report's `job_id` and the stored node are
therefore always the same value.

```
GET /api/v1/ingest/jobs/{job_id}
```

| Concern          | Detail                                                          |
| ---------------- | --------------------------------------------------------------- |
| Response         | `200 OK` + `{ job_id, status, mode, created_at, updated_at, started_at, finished_at, error, report }` |
| Unknown job      | `404 Not Found`                                                 |
| Repository error | `503` (global handler)                                          |

Timestamps are ISO-8601 UTC strings. The `:IngestJob` label is operational metadata — it is
deliberately **not** registered in `app/ontology/registry.py` and is filtered out of the
schema summary the query endpoint feeds the LLM.

### 4.2 Pydantic Models

Implemented in `app/schemas/ingestion.py` — one model per section of the blueprint with
`model_validator`s for the cross-field rules in Section 2. All `stereotype` and `attr_type`
values are case-normalized at the boundary.

---

## 5. Ingestion Pipeline — Ordered Execution Steps

Graph mutations execute in the following strict order to avoid forward-reference violations:

```
Step 1  — Validate payload (Pydantic + ontology)
Step 2  — MERGE DomainNarrative
Step 3  — MERGE BusinessRule + FunctionalRequirement nodes, then DEPENDS_ON / APPLIES
          (two-pass: every BR/FR node exists before any link — forward DEPENDS_ON refs
          must not be dropped on a cold start)
Step 4  — MERGE Class / Enum / ClassMask / PrimitiveType nodes
Step 5  — MERGE INHERITS edges (enum / mask / primitive → parent)
Step 6  — MERGE ClassAttribute + BELONGS_TO + VALUED_BY (incl. enum-typed attributes)
Step 7  — MERGE Relation + RelationClassReference + HAS_REFERENCE / REFERS_TO
Step 8  — MERGE Actor nodes (by name)
Step 9  — MERGE UseCase + Event nodes; HAS_EVENT; TRIGGERS (actor_name); SATISFIES (FR codes)
Step 10 — MERGE Step nodes (action-typed) + HAS_STEP
Step 11 — MERGE NEXT_STEP edges + TARGETS_CLASS / TARGETS_ATTRIBUTE edges
Step 12 — Collect and return IngestionReport
```

> **Ordering constraint:** Step 3 before Step 9 (`SATISFIES`); Step 4 before Steps 6–7;
> Step 8 before Step 9 (`TRIGGERS`); Step 10 before Step 11 (`NEXT_STEP`, `TARGETS_*`).

---

## 6. Ingestion Report Schema

```json
{
  "job_id": "uuid",
  "status": "completed | failed",
  "nodes_created": {
    "DomainNarrative": 0, "FunctionalRequirement": 0, "BusinessRule": 0,
    "Class": 0, "Enum": 0, "ClassMask": 0, "PrimitiveType": 0,
    "ClassAttribute": 0, "Relation": 0, "RelationClassReference": 0,
    "UseCase": 0, "Actor": 0, "Event": 0, "Step": 0
  },
  "relationships_created": {
    "DEPENDS_ON": 0, "APPLIES": 0, "INHERITS": 0, "BELONGS_TO": 0, "VALUED_BY": 0,
    "HAS_REFERENCE": 0, "REFERS_TO": 0, "HAS_EVENT": 0, "TRIGGERS": 0,
    "SATISFIES": 0, "HAS_STEP": 0, "NEXT_STEP": 0,
    "TARGETS_CLASS": 0, "TARGETS_ATTRIBUTE": 0
  },
  "violations": [],
  "warnings": []
}
```

Violation entries follow the taxonomy of the Ontological Meta-model skill:

```json
{ "code": "UNKNOWN_LABEL | INVALID_PROPERTY | ...", "source_path": "…", "detail": "…" }
```

---

## 7. Error Handling & Halt Conditions

| Condition                          | HTTP Status                | Pipeline Action                                                       |
| ---------------------------------- | -------------------------- | --------------------------------------------------------------------- |
| Pydantic validation failure        | `422 Unprocessable Entity` | Return immediately; no graph writes                                   |
| Unresolvable `attr_type` reference | `422 Unprocessable Entity` | Halt before Step 6; return `INVALID_PROPERTY` violation               |
| Undeclared class / FR / BR / actor reference | `422`            | Halt before the affected step                                          |
| Neo4j connection / query failure   | `503 Service Unavailable`  | `RepositoryError`; fail fast                                           |
| Diacritic / pseudo-attribute mismatch | —                       | **Warning**, pipeline continues (tolerant resolution)                 |
| Unknown stereotype value           | `422 Unprocessable Entity` | Schema violation; halt before Step 4                                  |

---

## 8. LLM / LangGraph Agent Instructions

1. **Schema-first:** never infer field meanings; use only Section 2 definitions.
2. **Mapping fidelity:** follow Section 3 mapping trees exactly; never invent labels,
   relationship types, or properties outside the Ontological Meta-model skill.
3. **Identity keys:** `Relation` → `identifier`; `ClassAttribute` → `(owner, name)`;
   `Step` → `code = "<event>:<step_code>"`; `Actor`/`UseCase`/`Event` → `name`.
4. **`null` max cardinality → `"*"`:** store `max` as a string, never `null`.
5. **Halt on violation:** never auto-correct silently; populate `violations` and return the report.
6. **No property invention:** extra payload fields are logged as warnings, not written to the graph.

---

## Implementation Checklist

- [x] SKILL.md authored for the new (v2) payload contract
- [ ] Pydantic models implemented in `app/schemas/ingestion.py`
- [ ] Ingestion pipeline implemented per Section 5
- [ ] `POST /api/v1/ingest/rex` sync + async working
- [ ] Ontology compliance verified (registry + skill in sync)
- [ ] Integration tests pass against real Neo4j
- [ ] Code reviewed and merged

---

## File Metadata

| Field          | Value                                                                    |
| -------------- | ------------------------------------------------------------------------ |
| Skill path     | `.claude/skills/rex-json-ingestion/SKILL.md`                             |
| Schema version | `2.0.0`                                                                  |
| Depends on     | `.claude/skills/ontological-meta-model/SKILL.md`                         |
| Target systems | FastAPI, Neo4j, LangGraph, OpenRouter                                    |
| Payload name   | `rex`                                                                    |
| Maintained by  | Graph Engineering & Backend Team                                         |