# Skill: Architecture Review

## Purpose

Validates a submitted architecture JSON against the ontological meta-model and — only when it passes — sends it to an LLM for expert review. The flow is driven by the LangGraph agent (see `langgraph-agent-workflow` skill): a deterministic `validate` node runs ontology checks, and a conditional edge short-circuits straight to a report when violations exist.

> **Dependencies:** `langgraph-agent-workflow` (agent graph + nodes), `ontological-meta-model` (registry, violation codes), `app/core/llm.py` (OpenRouter client).

## 1. Implementation Status

- **Live on `main`.** `POST /api/v1/review/` is implemented and tested (`tests/unit/test_routes.py::TestReviewRoute`).
- The endpoint does **not** call the LLM directly — it delegates to the compiled agent graph `review_graph` (`app/agents/graph.py`).

## 2. Orchestration Flow

```
POST /api/v1/review/  {"raw_input": "<stringified JSON>"}
        │
        ▼
review_graph.ainvoke(state)
        ├── validate node — json.loads(raw_input)
        │     ├── JSONDecodeError → violation "Input is not valid JSON"
        │     └── else → OntologyValidator.validate_all(nodes, relationships)
        ├── conditional edge
        │     ├── violations present ──► __end__   (violations returned, no LLM call)
        │     └── no violations      ──► review node — complete(system_prompt, user_prompt)
        ▼
ReviewResponse { "violations": list[str], "review": str | None }
```

## 3. Input

Request body:

```json
{
  "raw_input": "{\"nodes\": [{\"label\": \"Class\", \"properties\": {\"name\": \"Livro\"}}], \"relationships\": []}"
}
```

The embedded JSON uses the ontology validator's generic graph shape — **not** the `RexPayload` ingest schema:

- node: `{"label": "<label>", "properties": {<prop>: <value>}}`
- relationship: `{"type": "<TYPE>", "source": "<src>", "target": "<tgt>", "source_label": "<node label>"}` (`source_label` is optional; consumed only by the cardinality check)

## 4. Output

```json
{
  "violations": ["[UNKNOWN_LABEL] Node label 'BogusLabel' is not defined in the ontology registry."],
  "review": null
}
```

- `violations` is always present: `list[str]`, each formatted as `"[<CODE>] <detail>"`.
- `review` is `str | None`: `null` when violations short-circuited the graph; otherwise the LLM report.
- An LLM failure does **not** fail the request — the review node catches the exception and records `"Review failed: <exc>"` as the review text.
- HTTP 502 is returned only if the graph invocation itself raises (e.g., unexpected validator error).

## 5. Validation Rules

Executed by `app/ontology/validator.py` — `OntologyValidator.validate_all(nodes, relationships)` over the parsed payload:

| Check | Code | Notes |
|---|---|---|
| Label registered in `NODE_LABELS` | `UNKNOWN_LABEL` | `validate_label` |
| Label is not in `ABSTRACT_LABELS` | `ABSTRACT_INSTANTIATION` | `validate_label` |
| Property declared on its label's def | `INVALID_PROPERTY` | `validate_property`; allowed = `NODE_LABELS[label].properties` |
| `(type, source, target)` in `RELATIONSHIP_MAP` | `INVALID_EDGE_TYPE` | `validate_relationship` |
| Relationship exists reversed | `DIRECTION_VIOLATION` | `(type, target, source)` present |
| Mandatory outgoing edges (min_cardinality ≥ 1) | `CARDINALITY_VIOLATION` | `validate_cardinality` + `_get_mandatory_edges(label)` |

> **Not part of `validate_all`:** `validate_inheritance` exists as a standalone function for `INHERITS` checks but is not invoked by the review flow.

## 6. LLM Prompt (review node)

`app/agents/nodes/review_node.py` calls `app/core/llm.py` `complete()`:

- **System prompt:** `"You are an expert software architecture reviewer."`
- **User prompt:** fixed preamble + the parsed architecture dict (`state.parsed_json`), requesting a structured report with violations, recommendations, and overall score.

## 7. Key Files

| File | Role |
|---|---|
| `app/api/v1/routes/review.py` | `POST /api/v1/review/` — accepts `raw_input`, invokes `review_graph` |
| `app/agents/graph.py` | Compiled `review_graph` StateGraph + conditional edge |
| `app/agents/nodes/validate_node.py` | JSON parse + `OntologyValidator.validate_all` |
| `app/agents/nodes/review_node.py` | LLM call via `complete()` |
| `app/ontology/validator.py` | Stateless validation functions + `Violation` dataclass |
| `app/core/llm.py` | OpenRouter completion wrapper |
| `tests/unit/test_routes.py` | `TestReviewRoute` — valid body, graceful LLM failure, invalid JSON, nested-route removal |

## 8. Dependencies

- `langgraph-agent-workflow` skill (graph topology + node contracts)
- `ontological-meta-model` skill (registry, violation codes)
- `app/ontology/validator.py`, `app/core/llm.py`

## 9. Constraints

- Validation runs inside the `validate` node before any LLM call; violations short-circuit to `__end__`.
- The LLM is called only when there are no violations.
- No Neo4j connection is required for review — `validate_all` is pure and stateless.
- OpenRouter must be configured (`OPENROUTER_API_KEY`) for a real review.
- LLM errors are captured into the response text — never a 500.

## 10. Test Plan

- [x] Valid payload returns 200 with empty violations and LLM review
- [x] LLM failure returns 200 with `"Review failed: ..."` text
- [x] Invalid JSON reports a violation and `review: null`
- [x] `/api/v1/ingest/review/` nested route removed (404)