"""Tests for the pipeline abstraction."""

from __future__ import annotations

import pytest

from app.pipelines.base import Pipeline, PipelineContext, Stage


class AddStage(Stage):
    def __init__(self, key: str, value: object) -> None:
        self.key = key
        self.value = value

    async def process(self, ctx: PipelineContext) -> PipelineContext:
        ctx.result[self.key] = self.value
        return ctx


class HaltStage(Stage):
    async def process(self, ctx: PipelineContext) -> PipelineContext:
        ctx.halt = True
        return ctx


class ViolationStage(Stage):
    async def process(self, ctx: PipelineContext) -> PipelineContext:
        ctx.violations.append({"code": "TEST", "detail": "test violation"})
        return ctx


@pytest.mark.asyncio
async def test_empty_pipeline():
    pipeline = Pipeline([])
    ctx = await pipeline.run(PipelineContext())
    assert ctx.result == {}
    assert ctx.violations == []


@pytest.mark.asyncio
async def test_single_stage():
    pipeline = Pipeline([AddStage("hello", "world")])
    ctx = await pipeline.run(PipelineContext())
    assert ctx.result == {"hello": "world"}


@pytest.mark.asyncio
async def test_multiple_stages_order():
    pipeline = Pipeline([AddStage("a", 1), AddStage("b", 2)])
    ctx = await pipeline.run(PipelineContext())
    assert ctx.result == {"a": 1, "b": 2}


@pytest.mark.asyncio
async def test_halt_stops_pipeline():
    pipeline = Pipeline([AddStage("first", 1), HaltStage(), AddStage("second", 2)])
    ctx = await pipeline.run(PipelineContext())
    assert ctx.result == {"first": 1}
    assert "second" not in ctx.result


@pytest.mark.asyncio
async def test_violations_accumulate():
    pipeline = Pipeline([ViolationStage(), ViolationStage()])
    ctx = await pipeline.run(PipelineContext())
    assert len(ctx.violations) == 2


@pytest.mark.asyncio
async def test_context_carries_payload():
    pipeline = Pipeline([AddStage("processed", True)])
    ctx = await pipeline.run(PipelineContext(payload={"data": "test"}))
    assert ctx.payload == {"data": "test"}
    assert ctx.result["processed"] is True
