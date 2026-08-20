# Skill: Architecture Review

## Purpose

Validates a REX architecture payload against the ontological meta-model and sends it to an LLM for expert architectural review. Combines deterministic ontology compliance checking with LLM-based analysis of design quality, risks, and improvement opportunities.

> **Dependency:** Relies on `ontological-meta-model` for validation rules and `rex-json-ingestion` for the `RexPayload` schema.

## 1. Orchestration Flow

```
RexPayload (JSON body)
       │
       ▼
Ontology Validation (pre-insertion)
  ├── UNKNOWN_LABEL — stereotype not in registry
  ├── INVALID_PROPERTY — attr_type not primitive or declared class
  └── Association refs validate against declared classes
       │
       ▼
  ┌────┴────┐
  │Has      │ No
  │violations?────► LLM Review
  └────┬────┘        │
       │ Yes         ▼
       ▼        Structured report:
  Return      violations, recommendations,
  violations  overall score
```

## 2. Input

Same `RexPayload` as the ingest endpoint:

```json
POST /api/v1/review/
{
  "class_models": { "classes": [...], "associations": [...], "relations": [], "inheritances": [] },
  "usecase_models": { "usecases": [...] }
}
```

## 3. Output

```json
{
  "violations": [
    { "code": "INVALID_PROPERTY", "source_path": "...", "detail": "..." }
  ],
  "review": "Structured LLM report with violations, recommendations, and overall score"
}
```

- `violations` is always present (empty list if none found).
- `review` is `null` if ontology violations prevented LLM call.
- HTTP 502 if the LLM call fails.
- HTTP 200 if validation and/or review succeed.

## 4. Validation Rules

| Check | Code | Source |
|---|---|---|
| Stereotype → label mapping exists | `UNKNOWN_LABEL` | `STEREOTYPE_TO_LABEL` map (incl. `kind`/`subkind` → `Class`) |
| Label is not abstract | `ABSTRACT_INSTANTIATION` | `registry.ABSTRACT_LABELS` |
| `attr_type` is primitive or declared class | `INVALID_PROPERTY` | `_PRIMITIVE_LOWER` + class names |
| Association/inheritance references declared classes | `UNKNOWN_LABEL` | Payload class names |
| Event `actor_name` references declared root actors | `UNKNOWN_LABEL` | Payload `actors` array |

Primitive types are case-insensitive: `"string"` → `"String"`, `"integer"` → `"Integer"`,
`"float"`/`"double"` → `"Double"`, etc.

> **Non-graph sections:** `narrative_models`, `requirement_models` (FR/NFR/BR), and all
> `questions` arrays are validated by the ingestion schema but are **not persisted** to the
> graph. A step's `class_name` is informational — a mismatch against declared classes is
> logged as a warning, never a violation.

## 5. LLM Prompt

The `app/core/llm.py` `complete()` function is called with:

- **System prompt:** `"You are an expert software architecture reviewer."`
- **User prompt:** Contains the serialized `RexPayload` as JSON, requesting a structured report with violations, recommendations, and overall score.

## 6. Key Files

| File | Role |
|---|---|
| `app/api/v1/routes/review.py` | Endpoint handler — validates + calls LLM directly (no agent graph) |
| `app/services/ingestion_service.py` | `_validate_against_ontology()` method used for validation |
| `app/ontology/validator.py` | Stateless validation functions |
| `app/core/llm.py` | LLM completion wrapper |
| `tests/unit/test_routes.py` | `test_review_endpoint`, `test_review_endpoint_llm_fails` |

## 7. Dependencies

- `ontological-meta-model` skill (validation rules)
- `rex-json-ingestion` skill (`RexPayload` schema)
- `app/core/llm.py` (OpenRouter client)
- `app/services/ingestion_service.py` (validation method)

## 8. Constraints

- Validation runs **before** the LLM call — violations short-circuit the review.
- The LLM is called **only** if validation passes (no violations).
- `IngestionService` is constructed without a repository — validation is stateless, no Neo4j required.
- OpenRouter API key must be configured for the LLM review to succeed.

## 9. Test Plan

- [ ] Valid payload returns 200 with empty violations and LLM review
- [ ] LLM failure returns 502 with error detail
- [ ] Payload with unknown stereotype returns violations and no review
- [ ] Payload with lowercase primitive types passes validation

## 10. Implementation Checklist

- [ ] SKILL.md authored and reviewed
- [ ] Failing tests written
- [ ] Implementation written to pass tests
- [ ] Ontology compliance verified
- [ ] Code reviewed and merged
