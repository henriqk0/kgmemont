# Skill: Pipeline Abstraction

## Purpose

Defines a generic, reusable composable pipeline pattern for orchestrating multi-step processing workflows. Any feature that requires sequential stages (validate → transform → persist → audit) should compose `Stage` subclasses into a `Pipeline` rather than writing bespoke orchestration logic.

## 1. Implementation Status

- **Planned — not yet used in the current codebase.** There is currently **no** `app/pipelines/base.py`.
- The two existing workflows are implemented **without** this abstraction on `main`:
  - Ingestion: a direct 12-step service method in `app/services/ingestion_service.py`.
  - Review: a LangGraph `StateGraph` in `app/agents/graph.py` (see `langgraph-agent-workflow`).
- If adopted, `pipeline-abstraction` is the composition mechanism for *new* multi-stage backend flows (e.g. the planned `graph-audit` → `graph-remediation` flow), not a rewrite of the two live workflows.

## 2. Components

### PipelineContext

Mutable dataclass threaded through all stages:

| Field | Type | Description |
|---|---|---|
| `payload` | `Any` | The data being processed (REX payload, graph query result, etc.) |
| `result` | `dict` | Accumulated output from stages |
| `violations` | `list[dict]` | Violations accumulated across stages |
| `halt` | `bool` | When `True`, pipeline stops after current stage |

### Stage (ABC)

```python
class Stage(ABC):
    @abstractmethod
    async def process(self, ctx: PipelineContext) -> PipelineContext:
        ...
```

- Receives and returns `PipelineContext`.
- May mutate `ctx.violations`, `ctx.result`, `ctx.payload`.
- Sets `ctx.halt = True` to short-circuit remaining stages.
- Never raises exceptions — catches them and records violations.

### Pipeline

```python
class Pipeline:
    def __init__(self, stages: list[Stage], name: str = "pipeline") -> None: ...
    async def run(self, ctx: PipelineContext) -> PipelineContext: ...
```

- Executes stages in order.
- Stops early if any stage sets `ctx.halt = True`.
- Logs start/finish per stage.

## 3. Halt Semantics

- A stage that detects a fatal condition (e.g., validation failure) sets `ctx.halt = True`.
- `Pipeline.run()` checks `ctx.halt` before each subsequent stage.
- The halted pipeline returns the context as-is — caller inspects `ctx.violations` and `ctx.result`.

## 4. Error Handling

- Stages catch their own exceptions and record them as violations.
- Stages **never** let unhandled exceptions propagate to the pipeline runner.
- The pipeline itself does not catch exceptions from stages (they are expected to self-handle).

## 5. Composition Example

```python
from app.pipelines.base import Pipeline, PipelineContext, Stage

class ValidateStage(Stage):
    async def process(self, ctx: PipelineContext) -> PipelineContext:
        ctx.violations.extend(validate(ctx.payload))
        ctx.halt = bool(ctx.violations)
        return ctx

class PersistStage(Stage):
    async def process(self, ctx: PipelineContext) -> PipelineContext:
        ctx.result["id"] = await repo.save(ctx.payload)
        return ctx

pipeline = Pipeline(
    stages=[ValidateStage(), PersistStage()],
    name="ingestion",
)
ctx = await pipeline.run(PipelineContext(payload=data))
```

An intended consumer is the planned `graph-remediation` flow: `AuditStage → PlanStage → ValidateStage → (dry-run?) ExecuteStage → ReAuditStage`.

## 6. Key Files

| File | Role |
|---|---|
| `app/pipelines/base.py` | **Planned** — `Stage` ABC, `Pipeline`, `PipelineContext` |
| `tests/unit/test_pipeline_base.py` | **Planned** — empty, single, multi, halt, violations, payload tests |

## 7. Dependencies

- None — pure Python, no external libraries.

## 8. Constraints

- Stages must be **stateless** (all state lives in `PipelineContext`).
- Stages must not depend on other stages' internal state — only on `ctx`.
- A pipeline should have a single, well-defined purpose (single responsibility).
- Do not retrofit existing workflows (`ingestion_service`, `review_graph`) — apply stages to new flows only.

## 9. Test Plan

- [ ] Empty pipeline returns context unchanged
- [ ] Single stage mutates context as expected
- [ ] Multiple stages execute in declared order
- [ ] `halt = True` prevents subsequent stages from running
- [ ] Violations accumulate across stages
- [ ] Payload is carried through unchanged