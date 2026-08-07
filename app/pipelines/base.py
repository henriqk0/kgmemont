"""Pipeline abstraction with composable stages.

Each stage has a single responsibility. Pipelines compose stages
in order, passing the context through. Any stage can short-circuit
by setting `context.halt = True`.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class PipelineContext:
    """Mutable context passed through pipeline stages."""

    payload: Any = None
    result: dict = field(default_factory=dict)
    violations: list[dict] = field(default_factory=list)
    halt: bool = False


class Stage(ABC):
    """A single step in a pipeline."""

    @abstractmethod
    async def process(self, ctx: PipelineContext) -> PipelineContext:
        ...


class Pipeline:
    """Composable sequence of stages. Runs until all stages complete or halted."""

    def __init__(self, stages: list[Stage], name: str = "pipeline") -> None:
        self.stages = stages
        self.name = name

    async def run(self, ctx: PipelineContext) -> PipelineContext:
        logger.info("Pipeline '%s' starting (%d stages)", self.name, len(self.stages))
        for stage in self.stages:
            if ctx.halt:
                logger.info("Pipeline '%s' halted at stage %s", self.name, type(stage).__name__)
                break
            ctx = await stage.process(ctx)
        logger.info("Pipeline '%s' finished", self.name)
        return ctx
