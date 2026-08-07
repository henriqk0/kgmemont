"""Tests for the remediation executor."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.remediation.executor import RemediationExecutor

FIX_CARDINALITY_STMT = (
    "MATCH (c:Class {name: $n}) "
    "MERGE (c)-[:HAS_EVENT]->(:Event {identifier: $i})"
)
DELETE_BOGUS_STMT = "MATCH (n:BogusLabel {name: $n}) DELETE n"


@pytest.fixture
def statements():
    return [
        {"statement": FIX_CARDINALITY_STMT, "description": "Fix cardinality"},
        {"statement": DELETE_BOGUS_STMT, "description": "Remove bogus label"},
    ]


@pytest.fixture
def mock_repo():
    repo = MagicMock()
    repo.run_query = AsyncMock(return_value=[{"records": 1}])
    return repo


@pytest.mark.asyncio
async def test_dry_run_returns_plan_without_executing(statements, mock_repo):
    executor = RemediationExecutor(repo=mock_repo)
    result = await executor.dry_run(statements)

    assert len(result["statements"]) == 2
    assert result["statements"][0]["valid"] is True
    assert result["statements"][1]["valid"] is True
    assert result["dry_run"] is True
    mock_repo.run_query.assert_not_called()


@pytest.mark.asyncio
async def test_dry_run_marks_invalid_statements(statements, mock_repo):
    statements.append({"statement": "MATCH (n) DETACH DELETE n", "description": "Dangerous"})
    executor = RemediationExecutor(repo=mock_repo)
    result = await executor.dry_run(statements)

    assert result["statements"][2]["valid"] is False
    assert "DETACH DELETE" in result["statements"][2]["reason"]


@pytest.mark.asyncio
async def test_execute_runs_validated_statements(statements, mock_repo):
    with patch("app.remediation.executor.OntologyAuditor") as MockAuditor:
        mock_auditor_instance = MagicMock()
        mock_auditor_instance.audit_all = AsyncMock(return_value=[])
        MockAuditor.return_value = mock_auditor_instance

        executor = RemediationExecutor(repo=mock_repo)
        result = await executor.execute(statements)

    assert result["dry_run"] is False
    assert len(result["results"]) == 2
    assert mock_repo.run_query.await_count == 2


@pytest.mark.asyncio
async def test_execute_skips_invalid_statements(statements, mock_repo):
    statements.append({"statement": "MATCH (n) DETACH DELETE n", "description": "Dangerous"})
    with patch("app.remediation.executor.OntologyAuditor") as MockAuditor:
        mock_auditor_instance = MagicMock()
        mock_auditor_instance.audit_all = AsyncMock(return_value=[])
        MockAuditor.return_value = mock_auditor_instance

        executor = RemediationExecutor(repo=mock_repo)
        result = await executor.execute(statements)

    assert len(result["results"]) == 3
    assert result["results"][2]["status"] == "skipped"
    assert mock_repo.run_query.await_count == 2


@pytest.mark.asyncio
async def test_execute_reaudits_after_fix(statements, mock_repo):
    with patch("app.remediation.executor.OntologyAuditor") as MockAuditor:
        mock_auditor_instance = MagicMock()
        mock_auditor_instance.audit_all = AsyncMock(return_value=[])
        MockAuditor.return_value = mock_auditor_instance

        executor = RemediationExecutor(repo=mock_repo)
        result = await executor.execute(statements)

        assert "post_audit_violations" in result
        assert result["post_audit_violations"] == []
        mock_auditor_instance.audit_all.assert_awaited_once()


@pytest.mark.asyncio
async def test_execute_handles_statement_error_gracefully(statements, mock_repo):
    mock_repo.run_query.side_effect = [Exception("Query failed"), [{"records": 1}]]
    with patch("app.remediation.executor.OntologyAuditor") as MockAuditor:
        mock_auditor_instance = MagicMock()
        mock_auditor_instance.audit_all = AsyncMock(return_value=[])
        MockAuditor.return_value = mock_auditor_instance

        executor = RemediationExecutor(repo=mock_repo)
        result = await executor.execute(statements)

    assert result["results"][0]["status"] == "error"
    assert "Query failed" in result["results"][0]["error"]
    assert result["results"][1]["status"] == "ok"
