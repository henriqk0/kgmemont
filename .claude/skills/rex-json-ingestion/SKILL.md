# Skill: Rex JSON Schema Ingestion & Ontological Mapping

## Purpose

This skill defines the structural contract, parsing rules, and ontological mapping strategy
for the incoming JSON configuration payload named `rex`. This skill empowers FastAPI endpoints
to safely validate, parse, and map structural system models (Class Diagrams and Use Case
Diagrams) into their equivalent Neo4j graph nodes and relationships according to our core
Ontological Meta-model (see `.claude/skills/ontological-meta-model/SKILLS.md`).

> **Dependency:** This skill is a consumer of the Ontological Meta-model skill. Every mapping
> decision below must be validated against that schema before any graph mutation is committed.

---

## 1. Input JSON Schema Reference (`rex`)

The input JSON payload is divided into two primary root properties: `class_models` and
`usecase_models`. Below is the authoritative structural blueprint with annotated field types.

```json
{
  "class_models": {
    "classes": [
      {
        "name": "String",
        "stereotype": "String",
        "class_attributes": [
          {
            "name": "String",
            "attr_type": "String",
            "is_multiple": "Boolean",
            "valid_values": ["String"]
          }
        ]
      }
    ],
    "associations": [
      {
        "src": {
          "class_name": "String",
          "class_min": "Integer",
          "class_max": "Integer | null"
        },
        "tgt": {
          "class_name": "String",
          "class_min": "Integer",
          "class_max": "Integer | null"
        }
      }
    ],
    "relations": [],
    "inheritances": []
  },
  "usecase_models": {
    "usecases": [
      {
        "id": "Integer",
        "name": "String",
        "usecase_events": [
          {
            "id": "Integer",
            "name": "String",
            "description": "String",
            "actor": {
              "id": "Integer",
              "name": "String",
              "description": "String"
            }
          }
        ]
      }
    ]
  }
}
```

---

## 2. Field Glossary & Validation Rules

### 2.1 `class_models`

| JSON Field                  | Type   | Required | Validation Rule                                             |
| --------------------------- | ------ | -------- | ----------------------------------------------------------- |
| `class_models`              | Object | Yes      | Root key; must be present even if sub-arrays are empty      |
| `class_models.classes`      | Array  | Yes      | Min length: 0; each item must conform to Class Object rules |
| `class_models.associations` | Array  | Yes      | Min length: 0; each item must have `src` and `tgt`          |
| `class_models.relations`    | Array  | Yes      | May be empty `[]`; reserved for future relation objects     |
| `class_models.inheritances` | Array  | Yes      | May be empty `[]`; reserved for inheritance triples         |

#### Class Object Rules

| Field              | Type   | Required | Validation Rule                                                                                                |
| ------------------ | ------ | -------- | -------------------------------------------------------------------------------------------------------------- |
| `name`             | String | Yes      | Non-empty; maps to `Class.name` in the meta-model                                                              |
| `stereotype`       | String | Yes      | Allowed values: `"entity"`, `"enum"`, `"mask"`, `"primitive"`, `"relation"` (see Section 3 stereotype mapping) |
| `class_attributes` | Array  | Yes      | Min length: 0; each item must conform to Attribute Object rules                                                |

#### Attribute Object Rules

| Field          | Type          | Required | Validation Rule                                                                                         |
| -------------- | ------------- | -------- | ------------------------------------------------------------------------------------------------------- |
| `name`         | String        | Yes      | Non-empty; maps to `ClassAttribute.name`                                                                |
| `attr_type`    | String        | Yes      | Must reference an existing `Class.name` or a known primitive (`String`, `Integer`, `Boolean`, `Double`) |
| `is_multiple`  | Boolean       | Yes      | Signals upper cardinality: `false` → max `1`; `true` → max `*`                                          |
| `valid_values` | Array[String] | No       | Non-empty list signals the attribute is an `Enum` type; may be `null` or `[]`                           |

#### Association Object Rules

| Field            | Type            | Required | Validation Rule                                            |
| ---------------- | --------------- | -------- | ---------------------------------------------------------- |
| `src.class_name` | String          | Yes      | Must reference an existing `Class.name` already registered |
| `src.class_min`  | Integer         | Yes      | ≥ 0                                                        |
| `src.class_max`  | Integer \| null | Yes      | ≥ `src.class_min` or `null` (unbounded, maps to `*`)       |
| `tgt.class_name` | String          | Yes      | Must reference an existing `Class.name` already registered |
| `tgt.class_min`  | Integer         | Yes      | ≥ 0                                                        |
| `tgt.class_max`  | Integer \| null | Yes      | ≥ `tgt.class_min` or `null` (unbounded, maps to `*`)       |

---

### 2.2 `usecase_models`

| JSON Field                | Type   | Required | Validation Rule                                       |
| ------------------------- | ------ | -------- | ----------------------------------------------------- |
| `usecase_models`          | Object | Yes      | Root key; must be present even if `usecases` is empty |
| `usecase_models.usecases` | Array  | Yes      | Min length: 0                                         |

#### UseCase Object Rules

| Field            | Type    | Required | Validation Rule                                                 |
| ---------------- | ------- | -------- | --------------------------------------------------------------- |
| `id`             | Integer | Yes      | Must be unique within the payload; used as `UseCase.identifier` |
| `name`           | String  | Yes      | Non-empty; maps to `UseCase.name`                               |
| `usecase_events` | Array   | Yes      | Min length: 0; each item must conform to Event Object rules     |

#### Event Object Rules

| Field         | Type    | Required | Validation Rule                                                         |
| ------------- | ------- | -------- | ----------------------------------------------------------------------- |
| `id`          | Integer | Yes      | Must be unique within the payload; maps to `Event.identifier`           |
| `name`        | String  | Yes      | Non-empty; maps to `Event.name`                                         |
| `description` | String  | Yes      | May be empty string `""`; maps to `Step.description` via generated Step |
| `actor`       | Object  | Yes      | Must conform to Actor Object rules                                      |

#### Actor Object Rules

| Field         | Type    | Required | Validation Rule                                                                                          |
| ------------- | ------- | -------- | -------------------------------------------------------------------------------------------------------- |
| `id`          | Integer | Yes      | Deduplication key: multiple events may share the same Actor `id`; create the `Actor` node once and reuse |
| `name`        | String  | Yes      | Maps to `Actor.name`                                                                                     |
| `description` | String  | Yes      | May be empty string `""`; maps to `Actor.description`                                                    |

---

## 3. Ontological Mapping Strategy

This section defines the exact translation rules from every `rex` JSON field to its
corresponding node label, property, or relationship type in the Neo4j meta-model.

### 3.1 Stereotype → Node Label Mapping

The `stereotype` field on a class object drives which meta-model node label is created.

| `stereotype` value | Neo4j Node Label | Notes                                                                   |
| ------------------ | ---------------- | ----------------------------------------------------------------------- |
| `"entity"`         | `Class`          | Standard domain entity                                                  |
| `"enum"`           | `Enum`           | Inherits `[:INHERITS]->Type`; `valid_values` become a property array    |
| `"mask"`           | `ClassMask`      | Inherits `[:INHERITS]->Class`; attributes map to `ClassMaskAttribute`   |
| `"primitive"`      | `PrimitiveType`  | Inherits `[:INHERITS]->Type`; no attributes expected                    |
| `"relation"`       | `Relation`       | Triggers creation of `RelationClassReference` nodes from `associations` |
| _(unrecognized)_   | —                | **SCHEMA VIOLATION → `UNKNOWN_LABEL`**; halt pipeline                   |

### 3.2 Class Model Mapping

```
rex.class_models.classes[i]
  ├── stereotype = "entity"   → MERGE (c:Class {name: classes[i].name})
  ├── stereotype = "enum"     → MERGE (e:Enum {name: classes[i].name})
  │                             MERGE (e)-[:INHERITS]->(t:Type)
  ├── stereotype = "mask"     → MERGE (m:ClassMask {name: classes[i].name})
  │                             MERGE (m)-[:INHERITS]->(c:Class {name: classes[i].name})
  └── stereotype = "primitive"→ MERGE (p:PrimitiveType)
                                MERGE (p)-[:INHERITS]->(t:Type)
```

For each attribute inside `classes[i].class_attributes`:

```
attribute
  ├── valid_values non-empty  → attr_type resolves to Enum node
  ├── is_multiple = false     → maxCardinality: "1"
  ├── is_multiple = true      → maxCardinality: "*"
  │
  └── MERGE (a:ClassAttribute {name: attribute.name})
      MERGE (a)-[:BELONGS_TO {minCardinality: 1, maxCardinality: "*"}]->(c:Class|Enum|ClassMask)
      MERGE (a)-[:VALUED_BY  {minCardinality: 1, maxCardinality: "1"}]->(typeNode)
```

For each entry in `class_models.associations`:

```
association
  └── MERGE (src:Class {name: src.class_name})
      MERGE (tgt:Class {name: tgt.class_name})
      MERGE (ref_src:RelationClassReference {min: src.class_min, max: coalesce(src.class_max, "*")})
      MERGE (ref_tgt:RelationClassReference {min: tgt.class_min, max: coalesce(tgt.class_max, "*")})
      MERGE (r:Relation)
      MERGE (r)-[:HAS_REFERENCE {minCardinality: 1, maxCardinality: "1"}]->(ref_src)
      MERGE (r)-[:HAS_REFERENCE {minCardinality: 1, maxCardinality: "1"}]->(ref_tgt)
      MERGE (ref_src)-[:REFERS_TO {minCardinality: 1, maxCardinality: "1"}]->(src)
      MERGE (ref_tgt)-[:REFERS_TO {minCardinality: 1, maxCardinality: "1"}]->(tgt)
```

For each entry in `class_models.inheritances` _(when populated)_:

```
inheritance
  └── MERGE (child:Class {name: child_name})
      MERGE (parent:Class {name: parent_name})
      MERGE (child)-[:INHERITS]->(parent)
```

---

### 3.3 Use Case Model Mapping

```
rex.usecase_models.usecases[i]
  └── MERGE (uc:UseCase {identifier: toString(usecases[i].id), name: usecases[i].name})

  for each usecase_events[j] in usecases[i]:
    └── MERGE (ev:Event {identifier: toString(events[j].id), name: events[j].name})
        MERGE (uc)-[:HAS_EVENT {minCardinality: 1, maxCardinality: "*"}]->(ev)

        MERGE (st:Step {description: events[j].description})
        MERGE (ev)-[:HAS_STEP {minCardinality: 1, maxCardinality: "*"}]->(st)

        // Actor deduplication: key on actor.id across the entire payload
        MERGE (ac:Actor {
          identifier: toString(actor.id),
          name: actor.name,
          description: actor.description
        })
        MERGE (ac)-[:TRIGGERS {minCardinality: 1, maxCardinality: "*"}]->(ev)
```

---

## 4. FastAPI Endpoint Specification

### 4.1 Endpoint Definition

```
POST /api/v1/ingest/rex
Content-Type: application/json
```

| Concern          | Detail                                                          |
| ---------------- | --------------------------------------------------------------- |
| Auth             | Bearer token required (header: `Authorization: Bearer <token>`) |
| Request body     | Raw JSON matching the `rex` schema (Section 1)                  |
| Success response | `202 Accepted` + `{ "job_id": "<uuid>", "status": "queued" }`   |
| Sync mode (dev)  | `?mode=sync` returns `200 OK` + full ingestion report           |
| Max payload size | 10 MB                                                           |

### 4.2 Pydantic Models (Python 3.11+)

```python
from __future__ import annotations
from typing import List, Optional
from pydantic import BaseModel, Field, model_validator


# ── Class Model ─────────────────────────────────────────────────────────────

class ClassAttributeSchema(BaseModel):
    name: str = Field(..., min_length=1)
    attr_type: str = Field(..., min_length=1)
    is_multiple: bool
    valid_values: Optional[List[str]] = None


class ClassSchema(BaseModel):
    name: str = Field(..., min_length=1)
    stereotype: str = Field(..., pattern=r"^(entity|enum|mask|primitive|relation)$")
    class_attributes: List[ClassAttributeSchema] = []


class AssociationEndpoint(BaseModel):
    class_name: str = Field(..., min_length=1)
    class_min: int = Field(..., ge=0)
    class_max: Optional[int] = Field(default=None, ge=0)

    @model_validator(mode="after")
    def max_gte_min(self) -> "AssociationEndpoint":
        if self.class_max is not None and self.class_max < self.class_min:
            raise ValueError("class_max must be >= class_min")
        return self


class AssociationSchema(BaseModel):
    src: AssociationEndpoint
    tgt: AssociationEndpoint


class ClassModelsSchema(BaseModel):
    classes: List[ClassSchema] = []
    associations: List[AssociationSchema] = []
    relations: List[dict] = []
    inheritances: List[dict] = []


# ── Use Case Model ───────────────────────────────────────────────────────────

class ActorSchema(BaseModel):
    id: int
    name: str = Field(..., min_length=1)
    description: str = ""


class UseCaseEventSchema(BaseModel):
    id: int
    name: str = Field(..., min_length=1)
    description: str = ""
    actor: ActorSchema


class UseCaseSchema(BaseModel):
    id: int
    name: str = Field(..., min_length=1)
    usecase_events: List[UseCaseEventSchema] = []


class UseCaseModelsSchema(BaseModel):
    usecases: List[UseCaseSchema] = []


# ── Root Payload ─────────────────────────────────────────────────────────────

class RexPayload(BaseModel):
    class_models: ClassModelsSchema
    usecase_models: UseCaseModelsSchema

    @model_validator(mode="after")
    def validate_association_class_refs(self) -> "RexPayload":
        """All association class_name references must resolve to a declared class."""
        declared = {c.name for c in self.class_models.classes}
        for assoc in self.class_models.associations:
            for ref in (assoc.src.class_name, assoc.tgt.class_name):
                if ref not in declared:
                    raise ValueError(
                        f"Association references undeclared class '{ref}'. "
                        "Declare it in class_models.classes first."
                    )
        return self
```

### 4.3 Endpoint Handler Skeleton

```python
from fastapi import APIRouter, HTTPException, BackgroundTasks
from uuid import uuid4
from .schemas import RexPayload
from .neo4j_mapper import RexNeo4jMapper

router = APIRouter(prefix="/api/v1/ingest", tags=["Ingestion"])


@router.post("/rex", status_code=202)
async def ingest_rex(
    payload: RexPayload,
    background_tasks: BackgroundTasks,
    mode: str = "async",
):
    job_id = str(uuid4())

    if mode == "sync":
        mapper = RexNeo4jMapper(payload)
        report = mapper.run()
        return {"job_id": job_id, "status": "completed", "report": report}

    background_tasks.add_task(RexNeo4jMapper(payload).run)
    return {"job_id": job_id, "status": "queued"}
```

---

## 5. Ingestion Pipeline — Ordered Execution Steps

The `RexNeo4jMapper` must execute graph mutations in the following strict order to avoid
forward-reference violations:

```
Step 1  — Validate payload (Pydantic)
Step 2  — Resolve stereotype → node label for every class
Step 3  — MERGE all Class / Enum / ClassMask / PrimitiveType nodes
Step 4  — MERGE all [:INHERITS] edges derived from stereotype and inheritances[]
Step 5  — MERGE all ClassAttribute / ClassMaskAttribute nodes + [:BELONGS_TO] edges
Step 6  — MERGE all [:VALUED_BY] edges (attr_type → Type/Enum/PrimitiveType node)
Step 7  — MERGE all Relation + RelationClassReference nodes + [:HAS_REFERENCE] / [:REFERS_TO] edges
Step 8  — MERGE all UseCase nodes
Step 9  — MERGE all Actor nodes (deduplicated by actor.id)
Step 10 — MERGE all Event nodes + [:HAS_EVENT] (UseCase→Event) + [:TRIGGERS] (Actor→Event) edges
Step 11 — MERGE all Step nodes + [:HAS_STEP] (Event→Step) edges
Step 12 — Collect and return IngestionReport
```

> **Ordering constraint:** Steps 3–4 must fully complete before Steps 5–7. Actor nodes
> (Step 9) must be merged before Event edges (Step 10) to satisfy the `[:TRIGGERS]`
> relationship cardinality rule.

---

## 6. Ingestion Report Schema

On completion the pipeline returns a structured report:

```json
{
  "job_id": "uuid",
  "status": "completed | failed | partial",
  "nodes_created": {
    "Class": 0,
    "Enum": 0,
    "ClassMask": 0,
    "PrimitiveType": 0,
    "ClassAttribute": 0,
    "ClassMaskAttribute": 0,
    "Relation": 0,
    "RelationClassReference": 0,
    "UseCase": 0,
    "Actor": 0,
    "Event": 0,
    "Step": 0
  },
  "relationships_created": {
    "INHERITS": 0,
    "BELONGS_TO": 0,
    "VALUED_BY": 0,
    "HAS_REFERENCE": 0,
    "REFERS_TO": 0,
    "HAS_EVENT": 0,
    "TRIGGERS": 0,
    "HAS_STEP": 0
  },
  "violations": [],
  "warnings": []
}
```

Each entry in `violations` follows the taxonomy defined in the Ontological Meta-model skill:

```json
{
  "code": "UNKNOWN_LABEL | INVALID_PROPERTY | CARDINALITY_VIOLATION | ...",
  "source_path": "class_models.classes[2].stereotype",
  "detail": "Human-readable explanation"
}
```

---

## 7. Error Handling & Halt Conditions

| Condition                          | HTTP Status                | Pipeline Action                                                       |
| ---------------------------------- | -------------------------- | --------------------------------------------------------------------- |
| Pydantic validation failure        | `422 Unprocessable Entity` | Return error immediately; no graph writes                             |
| Unresolvable `attr_type` reference | `422 Unprocessable Entity` | Halt before Step 5; return `INVALID_PROPERTY` violation               |
| Undeclared class in association    | `422 Unprocessable Entity` | Halt before Step 7; return `UNKNOWN_LABEL` violation                  |
| Neo4j connection failure           | `503 Service Unavailable`  | Halt at affected step; return partial report with `status: "failed"`  |
| Partial write (some steps succeed) | `207 Multi-Status`         | Return partial report with `status: "partial"` and per-step breakdown |
| Unknown stereotype value           | `422 Unprocessable Entity` | Halt before Step 2; return `UNKNOWN_LABEL` violation                  |

---

## 8. LLM / LangGraph Agent Instructions

When this skill is loaded as context by a LangGraph agent or OpenRouter model, the
following behavioral rules apply unconditionally:

1. **Schema-first:** Never infer field meanings. Use only the field definitions in
   Section 2 to interpret payload content.
2. **Mapping fidelity:** When generating Cypher from a `rex` payload, follow the
   mapping trees in Section 3 exactly. Do not create relationship types not present
   in those trees or in the Ontological Meta-model skill.
3. **Deduplication by identity key:** `Actor` nodes must be deduplicated on `actor.id`,
   not on `actor.name`. Two events with the same `actor.id` but different `actor.name`
   values constitute a **data conflict warning**, not a violation — the first-seen value
   wins and the conflict is logged in `warnings`.
4. **`null` max cardinality → `"*"`:** When `class_max` is `null`, always store the
   string `"*"` as the `maxCardinality` property on the relationship, never `null`.
5. **Halt on violation:** If a schema violation is detected at any mapping step, the
   agent must stop Cypher generation, populate the `violations` array, and return the
   partial `IngestionReport`. It must not attempt to auto-correct or skip the offending
   element silently.
6. **No property invention:** The agent must not add properties to nodes that are not
   declared for that label in the Ontological Meta-model skill, even if extra fields are
   present in the `rex` payload. Extra fields must be logged as warnings, not written to
   the graph.

---

## 10. Implementation Checklist

- [ ] SKILL.md authored and reviewed
- [ ] Failing tests written for all Pydantic validation rules, mapping decisions, and error conditions
- [ ] `RexPayload` Pydantic models implemented in `app/schemas/`
- [ ] `RexNeo4jMapper` implemented with ordered execution pipeline
- [ ] `POST /api/v1/ingest/rex` endpoint registered
- [ ] Async mode (background task) and sync mode (`?mode=sync`) both working
- [ ] Ontology compliance verified — all labels, relationships, and properties match ontological-meta-model
- [ ] Integration tests pass against real Neo4j
- [ ] Code reviewed and merged

---

## File Metadata

| Field          | Value                                                                                                      |
| -------------- | ---------------------------------------------------------------------------------------------------------- |
| Skill path     | `.claude/skills/rex-json-ingestion/SKILL.md`                                                               |
| Schema version | `1.0.0`                                                                                                    |
| Depends on     | `.claude/skills/ontological-meta-model/SKILLS.md v1.0.0`                                                   |
| Target systems | FastAPI (REST ingestion), Neo4j (graph store), LangGraph (agent orchestration), OpenRouter (LLM inference) |
| Payload name   | `rex`                                                                                                      |
| Maintained by  | Graph Engineering & Backend Team                                                                           |
| Last reviewed  | 2026-06-15                                                                                                 |
