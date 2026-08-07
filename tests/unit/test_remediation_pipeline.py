"""Tests for remediation pipeline stages."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.pipelines.base import PipelineContext
from app.remediation.pipeline import (
    AuditStage,
    ExecuteStage,
    PlanStage,
    ValidatePlanStage,
    run_remediation,
)


@pytest.mark.asyncio
async def test_audit_stage_finds_violations():
    with patch("app.remediation.pipeline.OntologyAuditor") as MockAuditor:
        mock_auditor = MagicMock()
        mock_auditor.audit_all = AsyncMock(
            return_value=[MagicMock(code="UNKNOWN_LABEL", detail="Bogus", source="BogusLabel")]
        )
        MockAuditor.return_value = mock_auditor

        stage = AuditStage(auditor=mock_auditor)
        ctx = await stage.process(PipelineContext())

    assert len(ctx.violations) == 1
    assert ctx.violations[0]["code"] == "UNKNOWN_LABEL"
    assert ctx.halt is False


@pytest.mark.asyncio
async def test_audit_stage_no_violations_halts():
    with patch("app.remediation.pipeline.OntologyAuditor") as MockAuditor:
        mock_auditor = MagicMock()
        mock_auditor.audit_all = AsyncMock(return_value=[])
        MockAuditor.return_value = mock_auditor

        stage = AuditStage(auditor=mock_auditor)
        ctx = await stage.process(PipelineContext())

    assert ctx.violations == []
    assert ctx.halt is True


@pytest.mark.asyncio
async def test_plan_stage_generates_plan():
    ctx = PipelineContext()
    ctx.violations = [{"code": "UNKNOWN_LABEL", "detail": "Bogus", "source": "BogusLabel"}]

    with patch("app.remediation.pipeline.generate_fix_plan", new_callable=AsyncMock) as mock_plan:
        mock_plan.return_value = [
            {"statement": "MATCH (n:BogusLabel) DELETE n", "description": "Cleanup"},
        ]
        stage = PlanStage()
        ctx = await stage.process(ctx)

    assert "fix_plan" in ctx.result
    assert len(ctx.result["fix_plan"]) == 1
    assert ctx.halt is False


@pytest.mark.asyncio
async def test_plan_stage_empty_plan_halts():
    ctx = PipelineContext()
    ctx.violations = [{"code": "UNKNOWN_LABEL", "detail": "Bogus", "source": "BogusLabel"}]

    with patch("app.remediation.pipeline.generate_fix_plan", new_callable=AsyncMock) as mock_plan:
        mock_plan.return_value = []
        stage = PlanStage()
        ctx = await stage.process(ctx)

    assert ctx.result["fix_plan"] == []
    assert ctx.halt is True


@pytest.mark.asyncio
async def test_validate_plan_stage_all_valid():
    ctx = PipelineContext()
    ctx.result["fix_plan"] = [
        {"statement": "MATCH (n:BogusLabel {name: $n}) DELETE n", "description": "Cleanup"},
    ]
    stage = ValidatePlanStage()
    ctx = await stage.process(ctx)

    assert "validated_plan" in ctx.result
    assert len(ctx.result["validated_plan"]) == 1
    assert ctx.result["validated_plan"][0]["valid"] is True


@pytest.mark.asyncio
async def test_validate_plan_stage_invalid_halts():
    ctx = PipelineContext()
    ctx.result["fix_plan"] = [
        {"statement": "MATCH (n) DETACH DELETE n", "description": "Dangerous"},
    ]
    stage = ValidatePlanStage()
    ctx = await stage.process(ctx)

    assert ctx.result["validated_plan"][0]["valid"] is False
    assert ctx.halt is True


@pytest.mark.asyncio
async def test_execute_stage_dry_run():
    ctx = PipelineContext()
    ctx.result["fix_plan"] = [
        {"statement": "MATCH (n:BogusLabel {name: $n}) DELETE n", "description": "Cleanup"},
    ]

    mock_executor = MagicMock()
    mock_executor.dry_run = AsyncMock(return_value={"statements": [], "dry_run": True})

    stage = ExecuteStage(dry_run=True)
    stage._executor = mock_executor
    ctx = await stage.process(ctx)

    assert ctx.result["execution"]["dry_run"] is True
    assert ctx.result["dry_run"] is True
    mock_executor.dry_run.assert_awaited_once()


@pytest.mark.asyncio
async def test_execute_stage_execute_mode():
    ctx = PipelineContext()
    ctx.result["fix_plan"] = [
        {"statement": "MATCH (n:BogusLabel {name: $n}) DELETE n", "description": "Cleanup"},
    ]

    mock_executor = MagicMock()
    mock_executor.execute = AsyncMock(
        return_value={"results": [], "post_audit_violations": [], "dry_run": False},
    )

    stage = ExecuteStage(dry_run=False)
    stage._executor = mock_executor
    ctx = await stage.process(ctx)

    assert ctx.result["execution"]["dry_run"] is False
    assert ctx.result["dry_run"] is False
    mock_executor.execute.assert_awaited_once()


@pytest.mark.asyncio
async def test_run_remediation_full_flow():
    with (
        patch("app.remediation.pipeline.OntologyAuditor") as MockAuditor,
        patch("app.remediation.pipeline.generate_fix_plan", new_callable=AsyncMock) as mock_plan,
        patch("app.remediation.pipeline.RemediationExecutor") as MockExecutor,
    ):
        mock_auditor = MagicMock()
        mock_auditor.audit_all = AsyncMock(
            return_value=[MagicMock(code="UNKNOWN_LABEL", detail="Bogus", source="BogusLabel")]
        )
        MockAuditor.return_value = mock_auditor

        mock_plan.return_value = [
            {"statement": "MATCH (n:BogusLabel {name: $n}) DELETE n", "description": "Cleanup"},
        ]

        mock_executor = MagicMock()
        mock_executor.dry_run = AsyncMock(
            return_value={"statements": [{"valid": True}], "dry_run": True},
        )
        MockExecutor.return_value = mock_executor

        result = await run_remediation(dry_run=True)

    assert "audit_violations" in result
    assert "fix_plan" in result
    assert "validated_plan" in result
    assert "execution" in result


@pytest.mark.asyncio
async def test_run_remediation_no_violations():
    with patch("app.remediation.pipeline.OntologyAuditor") as MockAuditor:
        mock_auditor = MagicMock()
        mock_auditor.audit_all = AsyncMock(return_value=[])
        MockAuditor.return_value = mock_auditor

        result = await run_remediation(dry_run=True)

    assert result["audit_violations"] == []
    assert result["note"] == "No violations found — no remediation needed."
