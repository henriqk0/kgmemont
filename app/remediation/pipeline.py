"""Pipeline stages for the graph remediation workflow.

Composes Audit → Plan → Validate → Execute → Re-audit into a
reusable pipeline using the pipeline-abstraction pattern.
"""

from __future__ import annotations

import logging
from typing import Any

from app.ontology.auditor import OntologyAuditor
from app.ontology.validator import Violation
from app.pipelines.base import Pipeline, PipelineContext, Stage
from app.remediation.executor import RemediationExecutor
from app.remediation.planner import generate_fix_plan
from app.remediation.validator import validate_statement

logger = logging.getLogger(__name__)


class AuditStage(Stage):
    """Runs ontology audit and stores violations in context."""

    def __init__(self, auditor: OntologyAuditor | None = None) -> None:
        self.auditor = auditor or OntologyAuditor()

    async def process(self, ctx: PipelineContext) -> PipelineContext:
        raw_violations = await self.auditor.audit_all()
        ctx.violations = [
            {"code": v.code, "detail": v.detail, "source": v.source}
            for v in raw_violations
        ]
        ctx.result["audit_violations"] = ctx.violations
        if not ctx.violations:
            ctx.result["note"] = "No violations found — no remediation needed."
            ctx.halt = True
        return ctx


class PlanStage(Stage):
    """Generates a fix plan from violations via LLM."""

    async def process(self, ctx: PipelineContext) -> PipelineContext:
        violations_obj = [
            Violation(code=v["code"], detail=v["detail"], source=v.get("source", ""))
            for v in ctx.violations
        ]
        plan = await generate_fix_plan(violations_obj)
        ctx.result["fix_plan"] = plan

        if not plan:
            ctx.result["note"] = "LLM did not return any fix statements."
            ctx.halt = True
        return ctx


class ValidatePlanStage(Stage):
    """Validates each LLM-generated statement against the ontology."""

    async def process(self, ctx: PipelineContext) -> PipelineContext:
        plan = ctx.result.get("fix_plan", [])
        validated: list[dict[str, Any]] = []
        all_valid = True
        for entry in plan:
            stmt = entry["statement"]
            result = validate_statement(stmt)
            result["description"] = entry.get("description", "")
            validated.append(result)
            if not result["valid"]:
                all_valid = False

        ctx.result["validated_plan"] = validated
        if not all_valid:
            ctx.result["note"] = "Some statements failed ontology validation."
            ctx.halt = True
        return ctx


class ExecuteStage(Stage):
    """Executes validated statements in dry-run or execute mode."""

    def __init__(self, executor: RemediationExecutor | None = None, dry_run: bool = True) -> None:
        self._executor = executor
        self.dry_run = dry_run

    @property
    def executor(self) -> RemediationExecutor:
        if self._executor is None:
            self._executor = RemediationExecutor()
        return self._executor

    async def process(self, ctx: PipelineContext) -> PipelineContext:
        plan = ctx.result.get("fix_plan", [])
        if self.dry_run:
            ctx.result["execution"] = await self.executor.dry_run(plan)
        else:
            ctx.result["execution"] = await self.executor.execute(plan)
        ctx.result["dry_run"] = self.dry_run
        return ctx


async def run_remediation(dry_run: bool = True) -> dict[str, Any]:
    """Convenience: build and run the full remediation pipeline."""
    ctx = PipelineContext()
    pipeline = Pipeline(
        stages=[
            AuditStage(),
            PlanStage(),
            ValidatePlanStage(),
            ExecuteStage(dry_run=dry_run),
        ],
        name="graph-remediation",
    )
    final = await pipeline.run(ctx)
    return final.result
