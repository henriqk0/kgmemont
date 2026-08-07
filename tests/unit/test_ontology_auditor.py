"""Tests for the post-insertion OntologyAuditor."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.ontology.auditor import OntologyAuditor


@pytest.fixture
def mock_repo():
    repo = MagicMock()
    repo.run_query = AsyncMock()
    return repo


@pytest.mark.asyncio
async def test_audit_labels_ok(mock_repo):
    mock_repo.run_query.return_value = [
        {"label": "Class"},
        {"label": "Event"},
    ]
    auditor = OntologyAuditor(repo=mock_repo)
    violations = await auditor._audit_labels()
    assert violations == []


@pytest.mark.asyncio
async def test_audit_labels_unknown(mock_repo):
    mock_repo.run_query.return_value = [
        {"label": "BogusLabel"},
    ]
    auditor = OntologyAuditor(repo=mock_repo)
    violations = await auditor._audit_labels()
    assert any("UNKNOWN_LABEL" in v.code for v in violations)


@pytest.mark.asyncio
async def test_audit_labels_abstract(mock_repo):
    mock_repo.run_query.return_value = [
        {"label": "Type"},
    ]
    auditor = OntologyAuditor(repo=mock_repo)
    violations = await auditor._audit_labels()
    assert any("ABSTRACT_INSTANTIATION" in v.code for v in violations)


@pytest.mark.asyncio
async def test_audit_inheritance_ok(mock_repo):
    mock_repo.run_query.return_value = [
        {"child_label": "Enum", "parent_label": "Type"},
    ]
    auditor = OntologyAuditor(repo=mock_repo)
    violations = await auditor._audit_inheritance()
    assert violations == []


@pytest.mark.asyncio
async def test_audit_inheritance_wrong_parent(mock_repo):
    mock_repo.run_query.return_value = [
        {"child_label": "Enum", "parent_label": "Class"},
    ]
    auditor = OntologyAuditor(repo=mock_repo)
    violations = await auditor._audit_inheritance()
    assert any("INVALID_INHERITANCE" in v.code for v in violations)


@pytest.mark.asyncio
async def test_audit_relationships_ok(mock_repo):
    mock_repo.run_query.return_value = [
        {"rel_type": "BELONGS_TO", "src_label": "ClassAttribute", "tgt_label": "Class"},
    ]
    auditor = OntologyAuditor(repo=mock_repo)
    violations = await auditor._audit_relationships()
    assert violations == []


@pytest.mark.asyncio
async def test_audit_relationships_invalid(mock_repo):
    mock_repo.run_query.return_value = [
        {"rel_type": "BELONGS_TO", "src_label": "Class", "tgt_label": "ClassAttribute"},
    ]
    auditor = OntologyAuditor(repo=mock_repo)
    violations = await auditor._audit_relationships()
    assert any("DIRECTION_VIOLATION" in v.code for v in violations)


@pytest.mark.asyncio
async def test_audit_all(mock_repo):
    mock_repo.run_query.return_value = []
    auditor = OntologyAuditor(repo=mock_repo)
    violations = await auditor.audit_all()
    assert isinstance(violations, list)


@pytest.mark.asyncio
async def test_audit_all_handles_errors(mock_repo):
    mock_repo.run_query.side_effect = Exception("DB down")
    auditor = OntologyAuditor(repo=mock_repo)
    violations = await auditor.audit_all()
    assert any("AUDIT_ERROR" in v.code for v in violations)


@pytest.mark.asyncio
async def test_audit_properties(mock_repo):
    mock_repo.run_query.return_value = [
        {"name": "TestClass", "props": ["name", "bogus_prop"]},
    ]
    auditor = OntologyAuditor(repo=mock_repo)
    violations = await auditor._audit_properties()
    assert any("INVALID_PROPERTY" in v.code for v in violations)


@pytest.mark.asyncio
async def test_audit_cardinality_missing_edge(mock_repo):
    mock_repo.run_query.return_value = [
        {"n": {"name": "MyClass"}, "edge_types": []},
    ]
    auditor = OntologyAuditor(repo=mock_repo)
    violations = await auditor._audit_cardinality()
    cardinality_violations = [v for v in violations if "CARDINALITY_VIOLATION" in v.code]
    assert len(cardinality_violations) > 0
