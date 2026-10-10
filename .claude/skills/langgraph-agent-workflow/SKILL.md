# Skill: LangGraph Agent Workflow

## Purpose

Defines the LangGraph `StateGraph`-based agent workflow for architecture review. This workflow is the reference implementation for composing typed state, deterministic node functions, and conditional edges into a reusable graph in this codebase, and is the pattern for future agent-based features (code generation, automated refactoring, etc.).

## 1. Implementation Status

- **Live on `main`.** `POST /api/v1/review/` runs through this graph (`review_graph.ainvoke`), so this is now the production review path — not a bypassed prototype.

## 2. StateGraph Topology

```
                     ┌──────────────┐
                     │   validate   │
                     │    node      │
                     └──────┬───────┘
                            │
                    ┌───────┴───────┐
                    │               │
              Has violations?   No violations
                    │               │
                    ▼               ▼
              (END - report)    ┌──────────────┐
                                │   review     │
                                │    node      │
                                └──────┬───────┘
                                       │
                                       ▼
                                  (END - LLM
                                   review)
```

## 3. State Schema

`app/agents/state.py`:

```python
class ArchitectureReviewState(TypedDict):
    raw_input: str                           # Raw JSON string from user
    parsed_json: dict | None                 # Parsed payload (if valid JSON)
    ontology_violations: list[str]           # Violation strings "[CODE] detail"
    llm_review: str | None                   # LLM-generated review
    messages: Annotated[list, add_messages]  # LangChain message history
```

## 4. Node Contracts

### validate_architecture — `app/agents/nodes/validate_node.py`

| Aspect | Detail |
|---|---|
| Input | `state.raw_input` (JSON string with `nodes` and `relationships` keys) |
| Output | Mutates `state.parsed_json`, `state.ontology_violations`, `state.messages` |
| Behavior | `json.loads` on raw input; on `JSONDecodeError` records `"Input is not valid JSON"` and returns. Otherwise runs `OntologyValidator.validate_all(nodes=parsed["nodes"], relationships=parsed["relationships"])` and formats each violation as `"[<code>] <detail>"`. On clean validation, appends an `AIMessage`. |

### review_architecture — `app/agents/nodes/review_node.py`

| Aspect | Detail |
|---|---|
| Input | `state.parsed_json` |
| Output | Mutates `state.llm_review` |
| Behavior | Calls `app/core/llm.complete(system_prompt="You are an expert software architecture reviewer.", user_prompt=<fixed preamble + parsed dict>)`. Catches exceptions and records `"Review failed: <exc>"` as the review text (never raises). |

## 5. Conditional Edge

`app/agents/graph.py`:

```python
def _should_review(state: ArchitectureReviewState) -> str:
    if state.get("ontology_violations"):
        return "report_violations"   # Ends without LLM call
    return "review"                   # Proceeds to LLM review node
```

Mapped as `{"review": "review", "report_violations": "__end__"}`.

## 6. Compilation

```python
review_graph = workflow.compile()   # Compiled once at import time
```

## 7. Extending for Code Generation

To add a code-generation agent:

1. Create a new `StateGraph` with its own typed state.
2. Add nodes: `parse_spec`, `generate_code`, `validate_code`, `format_output`.
3. Use conditional edges for error recovery (e.g., retry generation on validation failure).
4. Register the compiled graph in a new route or service.

## 8. Key Files

| File | Role |
|---|---|
| `app/agents/graph.py` | `review_graph` StateGraph definition, conditional edge, compile-at-import |
| `app/agents/state.py` | `ArchitectureReviewState` TypedDict |
| `app/agents/nodes/validate_node.py` | JSON parse + ontology validation node |
| `app/agents/nodes/review_node.py` | LLM review node |
| `app/api/v1/routes/review.py` | Consumer — invokes `review_graph.ainvoke` per request |

## 9. Dependencies

- `langgraph>=0.2.0`, `langchain-core>=0.3.0` (declared in `pyproject.toml`)
- `app/ontology/validator.py` (`OntologyValidator`)
- `app/core/llm.py` (`complete`)

## 10. Constraints

- Graph state must be a typed `TypedDict` — never untyped dicts.
- Node functions must be pure async functions: `async def name(state: S) -> S`.
- Conditional edge functions must be deterministic and unit-testable without I/O.
- Graphs are compiled **once at import** — never per-request.
- The `add_messages` reducer is used for the `messages` key to support LangChain message history.

## 11. Test Plan

The graph is exercised end-to-end through `tests/unit/test_routes.py::TestReviewRoute` (valid body, graceful LLM failure, invalid JSON, nested-route removal). Dedicated agent-node unit tests are not yet present — before extending the graph, add:

- [ ] Validate node marks violations for invalid JSON input
- [ ] Validate node runs ontology checks on valid JSON
- [ ] Review node calls LLM and stores result
- [ ] Conditional edge routes to review when no violations and ends otherwise
- [ ] Graph compiles without errors