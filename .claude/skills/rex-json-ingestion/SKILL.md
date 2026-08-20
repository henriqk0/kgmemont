# Skill: Rex JSON Schema Ingestion & Ontological Mapping

## Purpose

This skill defines the structural contract, parsing rules, and ontological mapping strategy
for the incoming JSON configuration payload named `rex`. This skill empowers FastAPI endpoints
to safely validate, parse, and map structural system models (Narratives, Requirement Models,
Class Diagrams, and Use Case Diagrams) into their equivalent Neo4j graph nodes and
relationships according to our core Ontological Meta-model (see
`.claude/skills/ontological-meta-model/SKILLS.md`).

> **Dependency:** This skill is a consumer of the Ontological Meta-model skill. Every mapping
> decision below must be validated against that schema before any graph mutation is committed.

---

## 1. Input JSON Schema Reference (`rex`)

The input JSON payload is divided into five root properties: `narrative_models`,
`requirement_models`, `class_models`, `usecase_models`, and `actors`. Below is the
authoritative structural blueprint with annotated field types.

```json
{
  "narrative_models": {
    "domain_narrative": {
      "narrative": "String",
      "questions": [{"question": "String"}]
    }
  },
  "requirement_models": {
    "functional_requirements": [
      {
        "code": "String",
        "description": "String",
        "actor_name": "String",
        "objective": "String",
        "depends_on_requirements_codes": ["String"],
        "apply_business_rules_codes": ["String"],
        "priority": "String"
      }
    ],
    "non_functional_requirements": [
      {
        "code": "String",
        "description": "String",
        "category": "String",
        "applies_on_requirements_codes": ["String"],
        "priority": "String"
      }
    ],
    "business_rules": [
      {
        "code": "String",
        "description": "String"
      }
    ],
    "questions": [{"question": "String"}]
  },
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
    "inheritances": [
      {
        "parent_class_name": "String",
        "child_class_name": "String"
      }
    ],
    "questions": [{"question": "String"}]
  },
  "usecase_models": {
    "usecases": [
      {
        "name": "String",
        "usecase_events": [
          {
            "name": "String",
            "functional_requirements_codes": ["String"],
            "event_steps": [
              {
                "step_code": "String",
                "description": "String",
                "class_name": "String | null",
                "next_step": "String | null",
                "next_steps": ["String"] | null,
                "category": "String"
              }
            ],
            "actor_name": ["String"]
          }
        ]
      }
    ],
    "questions": [{"question": "String"}]
  },
  "actors": [
    {
      "name": "String",
      "description": "String"
    }
  ]
}
```

> **Important — semantic rules:**
> 1. **`questions` is optional:** A `questions` array may be empty (`[]`). When populated,
>    every entry follows the same structure `{"question": "..."}`.
> 2. **NFR scope:** When a non-functional requirement has an empty
>    `applies_on_requirements_codes` array (`[]`), the NFR applies to the **entire system**,
>    not to any specific functional requirement.
> 3. **`class_max: null` means "many":** In an association, `null` upper cardinality is
>    equivalent to an unbounded `*`/`N`. E.g. `class_min: 1, class_max: null` is `1..N`.

---

## 2. Field Glossary & Validation Rules

### 2.1 `narrative_models`

| JSON Field                                  | Type   | Required | Validation Rule                                          |
| ------------------------------------------- | ------ | -------- | -------------------------------------------------------- |
| `narrative_models`                          | Object | No       | Optional root key; default `{}`                          |
| `narrative_models.domain_narrative`         | Object | No       | Optional; `narrative` may be empty string `""`           |
| `domain_narrative.narrative`                | String | No       | Free-form domain story; not persisted to the graph       |
| `domain_narrative.questions`                | Array  | No       | May be `[]`; see Question Object rules                   |

#### Question Object Rules

| Field      | Type   | Required | Validation Rule          |
| ---------- | ------ | -------- | ------------------------ |
| `question` | String | Yes      | Non-empty; parsed only, never persisted |

### 2.2 `requirement_models`

| JSON Field                              | Type   | Required | Validation Rule                          |
| --------------------------------------- | ------ | -------- | ---------------------------------------- |
| `requirement_models`                    | Object | No       | Optional root key; default `{}`          |
| `requirement_models.functional_requirements` | Array | No   | Min length: 0; see FR Object rules       |
| `requirement_models.non_functional_requirements` | Array | No | Min length: 0; see NFR Object rules      |
| `requirement_models.business_rules`     | Array  | No       | Min length: 0; see BR Object rules       |
| `requirement_models.questions`          | Array  | No       | May be `[]`; see Question Object rules   |

#### Functional Requirement (FR) Object Rules

| Field                        | Type          | Required | Validation Rule                                                    |
| ---------------------------- | ------------- | -------- | ------------------------------------------------------------------ |
| `code`                       | String        | Yes      | Non-empty; unique within the payload; e.g. `FR001`                 |
| `description`                | String        | No       | May be empty string `""`                                            |
| `actor_name`                 | String        | No       | Should reference an entry in the root `actors` array                |
| `objective`                  | String        | No       | May be empty string `""`                                            |
| `depends_on_requirements_codes` | Array[String] | No      | May be `[]`; references other FR `code` values                      |
| `apply_business_rules_codes` | Array[String] | No       | May be `[]`; references BR `code` values                            |
| `priority`                   | String        | No       | Free-form; commonly `must`/`should`/`could`                         |

#### Non-Functional Requirement (NFR) Object Rules

| Field                          | Type          | Required | Validation Rule                                                                 |
| ------------------------------ | ------------- | -------- | ------------------------------------------------------------------------------- |
| `code`                         | String        | Yes      | Non-empty; unique within the payload; e.g. `NFR001`                              |
| `description`                  | String        | No       | May be empty string `""`                                                         |
| `category`                     | String        | No       | e.g. `usability`, `reliability`                                                  |
| `applies_on_requirements_codes`| Array[String] | No       | May be `[]` — **empty array means the NFR applies to the entire system** (rule 2)|
| `priority`                     | String        | No       | Free-form; commonly `must`/`should`/`could`                                      |

#### Business Rule (BR) Object Rules

| Field         | Type   | Required | Validation Rule            |
| ------------- | ------ | -------- | -------------------------- |
| `code`        | String | Yes      | Non-empty; e.g. `BR001`    |
| `description` | String | No       | May be empty string `""`   |

### 2.3 `class_models`

| JSON Field                  | Type   | Required | Validation Rule                                             |
| --------------------------- | ------ | -------- | ----------------------------------------------------------- |
| `class_models`              | Object | Yes      | Root key; must be present even if sub-arrays are empty      |
| `class_models.classes`      | Array  | Yes      | Min length: 0; each item must conform to Class Object rules |
| `class_models.associations` | Array  | Yes      | Min length: 0; each item must have `src` and `tgt`          |
| `class_models.relations`    | Array  | Yes      | May be empty `[]`; mirrors `associations`; reserved, parsed but not ingested |
| `class_models.inheritances` | Array  | Yes      | May be empty `[]`; each item is `{parent_class_name, child_class_name}` |
| `class_models.questions`    | Array  | No       | May be `[]`; see Question Object rules                      |

#### Class Object Rules

| Field              | Type   | Required | Validation Rule                                                                                                |
| ------------------ | ------ | -------- | -------------------------------------------------------------------------------------------------------------- |
| `name`             | String | Yes      | Non-empty; maps to `Class.name` in the meta-model                                                              |
| `stereotype`       | String | Yes      | Allowed values: `"entity"`, `"enum"`, `"mask"`, `"primitive"`, `"relation"`, `"kind"`, `"subkind"` (see Section 3) |
| `class_attributes` | Array  | Yes      | Min length: 0; each item must conform to Attribute Object rules                                                |

#### Attribute Object Rules

| Field          | Type          | Required | Validation Rule                                                                                         |
| -------------- | ------------- | -------- | ------------------------------------------------------------------------------------------------------- |
| `name`         | String        | Yes      | Non-empty; maps to `ClassAttribute.name`                                                                |
| `attr_type`    | String        | Yes      | Must reference an existing `Class.name` or a known primitive (`String`, `Integer`, `Boolean`, `Double`, `Float`) |
| `is_multiple`  | Boolean       | Yes      | Signals upper cardinality: `false` → max `1`; `true` → max `*`                                          |
| `valid_values` | Array[String] | No       | Non-empty list signals the attribute is an `Enum` type; may be `null` or `[]`                           |

> **Primitive normalization:** `attr_type` values are case-insensitive and normalized to
> canonical seeded forms. `"float"` and `"double"` both normalize to `Double`.

#### Association Object Rules

| Field            | Type            | Required | Validation Rule                                            |
| ---------------- | --------------- | -------- | ---------------------------------------------------------- |
| `src.class_name` | String          | Yes      | Must reference an existing `Class.name` already registered |
| `src.class_min`  | Integer         | Yes      | ≥ 0                                                        |
| `src.class_max`  | Integer \| null | Yes      | ≥ `src.class_min` or `null` (unbounded, maps to `*`/`N`)   |
| `tgt.class_name` | String          | Yes      | Must reference an existing `Class.name` already registered |
| `tgt.class_min`  | Integer         | Yes      | ≥ 0                                                        |
| `tgt.class_max`  | Integer \| null | Yes      | ≥ `tgt.class_min` or `null` (unbounded, maps to `*`/`N`)   |

> **`class_max: null` → "many" (rule 3):** When `class_max` is `null`, the cardinality is
> "many" — equivalent to `1..N` (with `class_min` as the lower bound). It is stored as the
> string `"*"` on the `RelationClassReference.max` property.

#### Inheritance Object Rules

| Field               | Type   | Required | Validation Rule                                          |
| ------------------- | ------ | -------- | -------------------------------------------------------- |
| `parent_class_name` | String | Yes      | Must reference an existing `Class.name`                  |
| `child_class_name`  | String | Yes      | Must reference an existing `Class.name`                  |

> Subkind classes typically declare an inheritance entry: `child_class_name` is the
> `subkind` class and `parent_class_name` is its `kind` parent.

---

### 2.4 `usecase_models`

| JSON Field                | Type   | Required | Validation Rule                                       |
| ------------------------- | ------ | -------- | ----------------------------------------------------- |
| `usecase_models`          | Object | Yes      | Root key; must be present even if `usecases` is empty |
| `usecase_models.usecases` | Array  | Yes      | Min length: 0                                         |
| `usecase_models.questions`| Array  | No       | May be `[]`; see Question Object rules                |

#### UseCase Object Rules

| Field            | Type   | Required | Validation Rule                                                         |
| ---------------- | ------ | -------- | ----------------------------------------------------------------------- |
| `name`           | String | Yes      | Non-empty; unique within the payload; doubles as `UseCase.identifier`   |
| `usecase_events` | Array  | Yes      | Min length: 0; each item must conform to Event Object rules             |

> **No `id`:** Use cases do not carry an `id` field. The `UseCase.identifier` property is
> derived from the use case `name`.

#### Event Object Rules

| Field                         | Type          | Required | Validation Rule                                                          |
| ----------------------------- | ------------- | -------- | ------------------------------------------------------------------------ |
| `name`                        | String        | Yes      | Non-empty; maps to `Event.name`                                          |
| `functional_requirements_codes` | Array[String] | No      | May be `[]`; references FR `code` values                                 |
| `event_steps`                 | Array         | Yes      | Min length: 0; each item must conform to Event Step Object rules         |
| `actor_name`                  | Array[String] | Yes      | Every entry must reference an entry in the root `actors` array           |

> **Event identifier:** Events carry no `id`. `Event.identifier` is derived as
> `"<usecase_name>:<event_name>"`.

#### Event Step Object Rules

| Field         | Type          | Required | Validation Rule                                                            |
| ------------- | ------------- | -------- | -------------------------------------------------------------------------- |
| `step_code`   | String        | Yes      | Non-empty; unique within the event                                         |
| `description` | String        | Yes      | Non-empty; maps to `Step.description`                                      |
| `class_name`  | String \| null| No       | **Informational only:** references a class if the step touches one. Stored on `Step.class_name`. Mismatches against declared classes produce **warnings**, never violations |
| `next_step`   | String \| null| No       | Mutually exclusive with `next_steps`; references another `step_code`       |
| `next_steps`  | Array \| null | No       | Mutually exclusive with `next_step`; branching successor `step_code`s     |
| `category`    | String \| null| No       | Optional. When present: `input`, `create`, `read`, `update`, `success`, `failure`, `validation`, `output`. Branching steps (with `next_steps`) commonly omit it |

#### Actor Object Rules (root `actors`)

| Field         | Type   | Required | Validation Rule                                                             |
| ------------- | ------ | -------- | --------------------------------------------------------------------------- |
| `name`        | String | Yes      | Non-empty; deduplication key; doubles as `Actor.identifier`                 |
| `description` | String | No       | May be empty string `""`; maps to `Actor.description`                       |

> **Actor deduplication:** Actors are deduplicated on `name` (not an id). Two identical
> `name` values in the root `actors` array collapse into one `Actor` node; the
> first-seen `description` wins. Event `actor_name` entries must reference these names.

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
| `"kind"`           | `Class`          | Domain kind; standard `Class` node                                      |
| `"subkind"`        | `Class`          | Domain subkind; `Class` node plus an `[:INHERITS]` edge from `inheritances[]` |
| _(unrecognized)_   | —                | **SCHEMA VIOLATION → `UNKNOWN_LABEL`**; halt pipeline                   |

### 3.2 Class Model Mapping

```
rex.class_models.classes[i]
  ├── stereotype = "entity" | "kind" | "subkind" → MERGE (c:Class {name: classes[i].name})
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

`attr_type` normalization: `float`/`double` → `Double`, `string` → `String`,
`integer` → `Integer`, `boolean` → `Boolean` (case-insensitive). If `attr_type` is not a
primitive, it must reference a declared class; if that class is an `Enum`, the `VALUED_BY`
target label is `Enum`, otherwise `Class`.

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

> **`class_max: null`** is coalesced to the string `"*"` on `RelationClassReference.max`
> (rule 3). `class_models.relations` mirrors `associations` and is validated but **not**
> ingested, to avoid duplicate `Relation` nodes.

For each entry in `class_models.inheritances`:

```
inheritance
  └── MERGE (child:Class {name: child_class_name})
      MERGE (parent:Class {name: parent_class_name})
      MERGE (child)-[:INHERITS]->(parent)
```

> Domain-level `Class → Class` inheritance is supported by the meta-model; both endpoints
> use the `Class` label.

---

### 3.3 Use Case Model Mapping

```
rex.usecase_models.usecases[i]
  └── MERGE (uc:UseCase {identifier: usecases[i].name, name: usecases[i].name})

  for each usecase_events[j] in usecases[i]:
    └── MERGE (ev:Event {identifier: "<usecase.name>:<event.name>", name: events[j].name})
        MERGE (uc)-[:HAS_EVENT {minCardinality: 1, maxCardinality: "*"}]->(ev)

        for each actor_name[k] in events[j].actor_name:
            └── MERGE (ac:Actor {identifier: actor_name[k], name: actor_name[k]})
                MERGE (ac)-[:TRIGGERS {minCardinality: 1, maxCardinality: "*"}]->(ev)

        for each step in events[j].event_steps:
            └── MERGE (st:Step {
                  step_code: step.step_code,
                  description: step.description,
                  category: step.category,
                  class_name: step.class_name,
                  next_step: step.next_step | join(next_steps, ",")
                })
                MERGE (ev)-[:HAS_STEP {minCardinality: 1, maxCardinality: "*"}]->(st)
```

### 3.4 Non-Graph Metadata

`narrative_models`, `requirement_models` (FR/NFR/BR), and every `questions` array are
validated by the Pydantic schema but are **never persisted** to the Neo4j graph. They are
carried as parsed metadata only.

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
from pydantic import BaseModel, Field, model_validator


# ── Shared ────────────────────────────────────────────────────────────────────

class QuestionSchema(BaseModel):
    question: str = Field(..., min_length=1)


# ── Class Model ─────────────────────────────────────────────────────────────

class ClassAttributeSchema(BaseModel):
    name: str = Field(..., min_length=1)
    attr_type: str = Field(..., min_length=1)
    is_multiple: bool
    valid_values: list[str] | None = None


class ClassSchema(BaseModel):
    name: str = Field(..., min_length=1)
    stereotype: str = Field(..., pattern=r"^(entity|enum|mask|primitive|relation|kind|subkind)$")
    class_attributes: list[ClassAttributeSchema] = []


class AssociationEndpoint(BaseModel):
    class_name: str = Field(..., min_length=1)
    class_min: int = Field(..., ge=0)
    class_max: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def max_gte_min(self) -> AssociationEndpoint:
        if self.class_max is not None and self.class_max < self.class_min:
            raise ValueError("class_max must be >= class_min")
        return self


class AssociationSchema(BaseModel):
    src: AssociationEndpoint
    tgt: AssociationEndpoint


class InheritanceSchema(BaseModel):
    parent_class_name: str = Field(..., min_length=1)
    child_class_name: str = Field(..., min_length=1)


class ClassModelsSchema(BaseModel):
    classes: list[ClassSchema] = []
    associations: list[AssociationSchema] = []
    relations: list[AssociationSchema] = []
    inheritances: list[InheritanceSchema] = []
    questions: list[QuestionSchema] = []


# ── Narrative & Requirement Models ───────────────────────────────────────────

class DomainNarrativeSchema(BaseModel):
    narrative: str = ""
    questions: list[QuestionSchema] = []


class NarrativeModelsSchema(BaseModel):
    domain_narrative: DomainNarrativeSchema = DomainNarrativeSchema()


class FunctionalRequirementSchema(BaseModel):
    code: str = Field(..., min_length=1)
    description: str = ""
    actor_name: str = ""
    objective: str = ""
    depends_on_requirements_codes: list[str] = []
    apply_business_rules_codes: list[str] = []
    priority: str = ""


class NonFunctionalRequirementSchema(BaseModel):
    code: str = Field(..., min_length=1)
    description: str = ""
    category: str = ""
    applies_on_requirements_codes: list[str] = []
    priority: str = ""


class BusinessRuleSchema(BaseModel):
    code: str = Field(..., min_length=1)
    description: str = ""


class RequirementModelsSchema(BaseModel):
    functional_requirements: list[FunctionalRequirementSchema] = []
    non_functional_requirements: list[NonFunctionalRequirementSchema] = []
    business_rules: list[BusinessRuleSchema] = []
    questions: list[QuestionSchema] = []


# ── Use Case Model ───────────────────────────────────────────────────────────

class ActorSchema(BaseModel):
    name: str = Field(..., min_length=1)
    description: str = ""


class EventStepSchema(BaseModel):
    step_code: str = Field(..., min_length=1)
    description: str = Field(..., min_length=1)
    class_name: str | None = None
    next_step: str | None = None
    next_steps: list[str] | None = None
    category: str | None = Field(default=None, pattern=r"^(input|create|read|update|success|failure|validation|output)$")

    @model_validator(mode="after")
    def next_step_xor_next_steps(self) -> EventStepSchema:
        if self.next_step is not None and self.next_steps is not None:
            raise ValueError("Use either 'next_step' or 'next_steps', not both.")
        return self


class UseCaseEventSchema(BaseModel):
    name: str = Field(..., min_length=1)
    functional_requirements_codes: list[str] = []
    event_steps: list[EventStepSchema] = []
    actor_name: list[str] = []

    @model_validator(mode="after")
    def unique_step_codes(self) -> UseCaseEventSchema:
        codes = [s.step_code for s in self.event_steps]
        if len(codes) != len(set(codes)):
            raise ValueError("step_code values must be unique within an event.")
        return self


class UseCaseSchema(BaseModel):
    name: str = Field(..., min_length=1)
    usecase_events: list[UseCaseEventSchema] = []


class UseCaseModelsSchema(BaseModel):
    usecases: list[UseCaseSchema] = []
    questions: list[QuestionSchema] = []


# ── Root Payload ─────────────────────────────────────────────────────────────

class RexPayload(BaseModel):
    class_models: ClassModelsSchema = ClassModelsSchema()
    usecase_models: UseCaseModelsSchema = UseCaseModelsSchema()
    narrative_models: NarrativeModelsSchema = NarrativeModelsSchema()
    requirement_models: RequirementModelsSchema = RequirementModelsSchema()
    actors: list[ActorSchema] = []

    @model_validator(mode="after")
    def validate_association_class_refs(self) -> RexPayload:
        """Association and inheritance class_name references must resolve."""
        declared = {c.name for c in self.class_models.classes}
        for assoc in self.class_models.associations:
            for ref in (assoc.src.class_name, assoc.tgt.class_name):
                if ref not in declared:
                    raise ValueError(
                        f"Association references undeclared class '{ref}'. "
                        "Declare it in class_models.classes first."
                    )
        for inh in self.class_models.inheritances:
            for ref in (inh.parent_class_name, inh.child_class_name):
                if ref not in declared:
                    raise ValueError(
                        f"Inheritance references undeclared class '{ref}'. "
                        "Declare it in class_models.classes first."
                    )
        return self

    @model_validator(mode="after")
    def validate_actor_refs(self) -> RexPayload:
        """Event actor_name entries must reference declared root actors."""
        declared = {a.name for a in self.actors}
        for uc in self.usecase_models.usecases:
            for event in uc.usecase_events:
                for actor_name in event.actor_name:
                    if actor_name not in declared:
                        raise ValueError(
                            f"Event '{event.name}' references undeclared actor '{actor_name}'. "
                            "Declare it in actors first."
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
Step 2  — Resolve stereotype → node label for every class (incl. kind/subkind → Class)
Step 3  — MERGE all Class / Enum / ClassMask / PrimitiveType nodes
Step 4  — MERGE all [:INHERITS] edges derived from stereotype AND from inheritances[]
Step 5  — MERGE all ClassAttribute / ClassMaskAttribute nodes + [:BELONGS_TO] edges
Step 6  — MERGE all [:VALUED_BY] edges (attr_type → Type/Enum/PrimitiveType node)
Step 7  — MERGE all Relation + RelationClassReference nodes + [:HAS_REFERENCE] / [:REFERS_TO] edges
Step 8  — MERGE all UseCase nodes (identifier = usecase name)
Step 9  — MERGE all Actor nodes from root actors[] (deduplicated by name)
Step 10 — MERGE all Event nodes + [:HAS_EVENT] (UseCase→Event) + [:TRIGGERS] (Actor→Event) edges
Step 11 — MERGE all Step nodes per event_step + [:HAS_STEP] (Event→Step) edges
Step 12 — Collect and return IngestionReport
```

> **Ordering constraint:** Steps 3–4 must fully complete before Steps 5–7. Actor nodes
> (Step 9) must be merged before Event edges (Step 10) to satisfy the `[:TRIGGERS]`
> relationship cardinality rule.
>
> **Identifiers are derived, not supplied:** UseCase.identifier = `usecase.name`;
> Event.identifier = `"<usecase.name>:<event.name>"`; Actor.identifier = `actor.name`.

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

`warnings` includes informational entries, e.g. `UNDECLARED_STEP_CLASS` when an event
step references a class not declared in `class_models.classes`.

---

## 7. Error Handling & Halt Conditions

| Condition                          | HTTP Status                | Pipeline Action                                                       |
| ---------------------------------- | -------------------------- | --------------------------------------------------------------------- |
| Pydantic validation failure        | `422 Unprocessable Entity` | Return error immediately; no graph writes                             |
| Unresolvable `attr_type` reference | `422 Unprocessable Entity` | Halt before Step 5; return `INVALID_PROPERTY` violation               |
| Undeclared class in association/inheritance | `422 Unprocessable Entity` | Halt before Step 7; return `UNKNOWN_LABEL` violation   |
| Undeclared actor in `actor_name`   | `422 Unprocessable Entity` | Pydantic rejects the payload before any graph write                   |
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
3. **Deduplication by identity key:** `Actor` nodes are deduplicated on `name` (the root
   `actors` array), not on an id. Two events sharing an `actor_name` reuse the same
   `Actor` node.
4. **Derived identifiers:** `UseCase.identifier = usecase.name`,
   `Event.identifier = "<usecase.name>:<event.name>"`, `Actor.identifier = actor.name`.
5. **`null` max cardinality → `"*"` / many:** When `class_max` is `null`, always store the
   string `"*"` as the `max` property on `RelationClassReference` and `maxCardinality` on
   relationship properties, never `null`. This denotes an unbounded (N) upper bound.
6. **NFR empty scope → whole system:** An NFR with empty `applies_on_requirements_codes`
   applies to the entire system. Reflect this in any review or reasoning.
7. **`questions` are optional metadata:** Empty `[]` arrays are valid; populated arrays
   share the `{"question": ...}` structure. Questions are never persisted to the graph.
8. **Step `class_name` is informational:** A step referencing an undeclared class is
   stored on `Step.class_name` as metadata and logged as a warning
   (`UNDECLARED_STEP_CLASS`). It is **not** a violation and must not halt the pipeline.
9. **Halt on violation:** If a schema violation is detected at any mapping step, the
   agent must stop Cypher generation, populate the `violations` array, and return the
   partial `IngestionReport`. It must not attempt to auto-correct or skip the offending
   element silently.
10. **No property invention:** The agent must not add properties to nodes that are not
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
| Schema version | `2.0.0`                                                                                                    |
| Depends on     | `.claude/skills/ontological-meta-model/SKILLS.md v1.1.0`                                                   |
| Target systems | FastAPI (REST ingestion), Neo4j (graph store), LangGraph (agent orchestration), OpenRouter (LLM inference) |
| Payload name   | `rex`                                                                                                      |
| Maintained by  | Graph Engineering & Backend Team                                                                           |
| Last reviewed  | 2026-08-17                                                                                                 |