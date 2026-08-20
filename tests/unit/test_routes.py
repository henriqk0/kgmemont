"""Tests for the FastAPI application."""

from __future__ import annotations

import os
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("OPENROUTER_API_KEY", "test-placeholder")
os.environ.setdefault("NEO4J_USER", "neo4j")
os.environ.setdefault("NEO4J_PASSWORD", "test")

from app.main import app


@pytest.fixture(autouse=True)
def mock_neo4j():
    mock_driver = MagicMock()
    with (
        patch("app.main.connect_database", new_callable=AsyncMock),
        patch("app.main.close_database", new_callable=AsyncMock),
        patch("app.main.run_migrations", new_callable=AsyncMock),
        patch("app.core.database.get_driver", return_value=mock_driver),
        patch("app.repositories.base.get_driver", return_value=mock_driver),
    ):
        yield


client = TestClient(app)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert "status" in data
    assert "neo4j" in data
    assert "version" in data


def test_ingest_rex_sync(sample_rex_payload):
    response = client.post(
        "/api/v1/ingest/rex?mode=sync",
        json=sample_rex_payload,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "completed"


def test_ingest_rex_async(sample_rex_payload):
    response = client.post(
        "/api/v1/ingest/rex",
        json=sample_rex_payload,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "queued"


def test_ingest_rex_sync_new_pattern(sample_rex_payload_v2):
    response = client.post(
        "/api/v1/ingest/rex?mode=sync",
        json=sample_rex_payload_v2,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "completed"
    assert data["violations"] == []


def test_audit_endpoint():
    with (
        patch(
            "app.api.v1.routes.audit.OntologyAuditor.audit_all", new_callable=AsyncMock
        ) as mock_audit,
        patch("app.repositories.base.get_driver"),
    ):
        mock_audit.return_value = []
        response = client.post("/api/v1/audit/")
    assert response.status_code == 200
    data = response.json()
    assert data["count"] == 0
    assert data["violations"] == []


def test_ingest_rex_invalid_payload():
    response = client.post(
        "/api/v1/ingest/rex",
        json={"invalid": True},
    )
    assert response.status_code == 422


def test_review_endpoint(sample_rex_payload):
    with patch("app.api.v1.routes.review.complete", new_callable=AsyncMock) as mock_complete:
        mock_complete.return_value = "Review looks good. No violations found."
        response = client.post(
            "/api/v1/review/",
            json=sample_rex_payload,
        )
    assert response.status_code == 200
    data = response.json()
    assert "violations" in data
    assert "review" in data
    assert data["review"] == "Review looks good. No violations found."


def test_review_endpoint_llm_fails(sample_rex_payload):
    with patch("app.api.v1.routes.review.complete", side_effect=Exception("LLM down")):
        response = client.post(
            "/api/v1/review/",
            json=sample_rex_payload,
        )
    assert response.status_code == 502
    assert "LLM down" in response.json()["detail"]


def test_remediation_fix_dry_run():
    with (
        patch("app.remediation.pipeline.OntologyAuditor") as MockAuditor,
        patch("app.remediation.pipeline.generate_fix_plan", new_callable=AsyncMock) as mock_plan,
        patch("app.repositories.base.get_driver"),
    ):
        mock_auditor_instance = MagicMock()
        mock_auditor_instance.audit_all = AsyncMock(
            return_value=[MagicMock(code="UNKNOWN_LABEL", detail="Bogus", source="BogusLabel")]
        )
        MockAuditor.return_value = mock_auditor_instance
        mock_plan.return_value = [
            {"statement": "MATCH (n:BogusLabel {name: $n}) DELETE n", "description": "Cleanup"},
        ]

        response = client.post("/api/v1/audit/fix", json={"dry_run": True})

    assert response.status_code == 200
    data = response.json()
    assert "audit_violations" in data
    assert "fix_plan" in data
    assert "validated_plan" in data
    assert "execution" in data
    assert data["dry_run"] is True


def test_remediation_no_violations():
    with (
        patch("app.remediation.pipeline.OntologyAuditor") as MockAuditor,
        patch("app.repositories.base.get_driver"),
    ):
        mock_auditor_instance = MagicMock()
        mock_auditor_instance.audit_all = AsyncMock(return_value=[])
        MockAuditor.return_value = mock_auditor_instance

        response = client.post("/api/v1/audit/fix", json={"dry_run": True})

    assert response.status_code == 200
    data = response.json()
    assert "audit_violations" in data
    assert data["audit_violations"] == []
    assert data["note"] == "No violations found — no remediation needed."
