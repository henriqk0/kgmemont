# Skill: LangGraph Agent Workflow

## Purpose

Defines the LangGraph `StateGraph`-based agent workflow for architecture review. This workflow is the foundation for future agent-based features (code generation, automated refactoring, etc.). It demonstrates the pattern for composing typed state, deterministic node functions, and conditional edges into a reusable graph.

> **Note:** The `/api/v1/review/` endpoint currently bypasses this graph in favor of a direct pipeline (see `architecture-review` skill). This graph is reserved for the code-generation agent and serves as the reference implementation for LangGraph patterns in this codebase.

## 1. StateGraph Topology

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

## 2. State Schema

```python
class ArchitectureReviewState(TypedDict):
    raw_input: str                           # Raw JSON string from user
    parsed_json: dict | None                 # Parsed payload (if valid JSON)
    ontology_violations: list[str]           # Violation descriptions
    llm_review: str | None                   # LLM-generated review
    messages: Annotated[list, add_messages]  # LangChain message history
```

## 3. Node Contracts

### validate_architecture

| Aspect | Detail |
|---|---|
| File | `app/agents/nodes/validate_node.py` |
| Input | `state.raw_input` (JSON string with `nodes` and `relationships` keys) |
| Output | Mutates `state.parsed_json`, `state.ontology_violations`, `state.messages` |
| Behavior | Tries `json.loads` on raw input; if valid JSON, runs `OntologyValidator.validate_all()` against parsed nodes/relationships. Records violations as formatted strings. |

### review_architecture

| Aspect | Detail |
|---|---|
| File | `app/agents/nodes/review_node.py` |
| Input | `state.parsed_json` |
| Output | Mutates `state.llm_review` |
| Behavior | Calls `app/core/llm.complete()` with a prompt containing the parsed JSON. Stores the review text. |

## 4. Conditional Edge

```python
def _should_review(state: ArchitectureReviewState) -> str:
    if state.get("ontology_violations"):
        return "report_violations"   # Ends without LLM call
    return "review"                   # Proceeds to LLM review node
```

## 5. Compilation

```python
review_graph = workflow.compile()  # Compiled once at import time
```

## 6. Extending for Code Generation

To add a code-generation agent:

1. Create a new `StateGraph` with its own typed state.
2. Add nodes: `parse_spec`, `generate_code`, `validate_code`, `format_output`.
3. Use conditional edges for error recovery (e.g., retry generation on validation failure).
4. Register the compiled graph in a new route or service.

## 7. Key Files

| File | Role |
|---|---|
| `app/agents/graph.py` | StateGraph definition, conditional edge, compilation |
| `app/agents/state.py` | `ArchitectureReviewState` TypedDict |
| `app/agents/nodes/validate_node.py` | JSON parse + ontology validation node |
| `app/agents/nodes/review_node.py` | LLM review node |

## 8. Dependencies

- `langgraph>=0.2.0`
- `langchain-core>=0.3.0`
- `app/ontology/validator.py` (OntologyValidator)
- `app/core/llm.py` (LLM completion)

## 9. Constraints

- Graph state must be a typed `TypedDict` — never untyped dicts.
- Node functions must be pure async functions: `async def name(state: S) -> S`.
- Conditional edge functions must be deterministic and unit-testable without I/O.
- Graphs are compiled **once at startup** — never per-request.
- The `add_messages` reducer is used for the `messages` key to support LangChain message history.

## 10. Test Plan

- [ ] Validate node marks violations for invalid JSON input
- [ ] Validate node runs ontology checks on valid JSON
- [ ] Review node calls LLM and stores result
- [ ] Conditional edge routes to review when no violations
- [ ] Conditional edge ends when violations exist
- [ ] Graph compiles without errors

## 11. Implementation Checklist

- [ ] SKILL.md authored and reviewed
- [ ] Failing tests written
- [ ] Implementation written to pass tests
- [ ] StateGraph compiles and runs
- [ ] Conditional branching works correctly
- [ ] Code reviewed and merged
