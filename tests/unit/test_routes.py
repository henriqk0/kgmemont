"""Tests for the FastAPI application routes (v2 contract)."""

from __future__ import annotations

import os
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("OPENROUTER_API_KEY", "test-placeholder")
os.environ.setdefault("NEO4J_USER", "neo4j")
os.environ.setdefault("NEO4J_PASSWORD", "test")

from app.core.exceptions import RepositoryError
from app.main import app
from app.repositories.job_repo import IngestionJobRepository
from app.schemas.job import JobStatusResponse
from app.services.ingestion_service import IngestionService
from app.services.job_service import IngestionJobService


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


class TestIngestRex:
    def test_sync_mode_completed(self, sample_rex_payload):
        response = client.post("/api/v1/ingest/rex?mode=sync", json=sample_rex_payload)
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "completed"

    def test_sync_mode_uses_one_job_id_for_store_and_report(
        self, sample_rex_payload: dict[str, object]
    ) -> None:
        async def _echo(payload: object, job_id: str | None = None) -> dict[str, object]:
            return {
                "job_id": job_id,
                "status": "completed",
                "nodes_created": {},
                "relationships_created": {},
                "violations": [],
                "warnings": [],
            }

        ingest = AsyncMock(side_effect=_echo)
        create = AsyncMock()
        with (
            patch.object(IngestionJobService, "create", new=create),
            patch.object(IngestionService, "ingest", new=ingest),
        ):
            response = client.post("/api/v1/ingest/rex?mode=sync", json=sample_rex_payload)

        assert response.status_code == 200
        job_id = response.json()["job_id"]
        assert create.await_args.args == (job_id, "sync")
        assert ingest.await_args.kwargs["job_id"] == job_id

    def test_async_mode_persists_and_queues_the_same_job_id(
        self, sample_rex_payload: dict[str, object]
    ) -> None:
        create = AsyncMock()
        run = AsyncMock()
        with (
            patch.object(IngestionJobService, "create", new=create),
            patch.object(IngestionJobService, "run", new=run),
        ):
            response = client.post("/api/v1/ingest/rex", json=sample_rex_payload)

        assert response.status_code == 202
        data = response.json()
        assert data["status"] == "queued"
        job_id = data["job_id"]
        assert create.await_args.args == (job_id, "async")
        # TestClient drains background tasks before returning the response.
        assert run.await_args.args[0] == job_id

    def test_job_persistence_failure_blocks_the_ack(
        self, sample_rex_payload: dict[str, object]
    ) -> None:
        with patch.object(
            IngestionJobService,
            "create",
            new=AsyncMock(side_effect=RepositoryError("neo4j unavailable")),
        ):
            response = client.post("/api/v1/ingest/rex", json=sample_rex_payload)

        assert response.status_code == 503

    def test_invalid_payload_rejected(self):
        response = client.post("/api/v1/ingest/rex", json={"invalid": True})
        assert response.status_code == 422

    def test_repository_failure_maps_503(self, sample_rex_payload):
        with patch.object(
            IngestionService,
            "ingest",
            new=AsyncMock(side_effect=RepositoryError("neo4j unavailable")),
        ):
            response = client.post("/api/v1/ingest/rex?mode=sync", json=sample_rex_payload)
        assert response.status_code == 503

    def test_validation_failure_maps_422(self, sample_rex_payload):
        fake_report = {
            "job_id": "abc",
            "status": "failed",
            "nodes_created": {},
            "relationships_created": {},
            "violations": [{"code": "INVALID_PROPERTY", "detail": "boom"}],
            "warnings": [],
        }
        with patch.object(IngestionService, "ingest", new=AsyncMock(return_value=fake_report)):
            response = client.post("/api/v1/ingest/rex?mode=sync", json=sample_rex_payload)
        assert response.status_code == 422


class TestIngestJobStatus:
    def test_returns_the_persisted_job(self) -> None:
        stored = JobStatusResponse(
            job_id="job-1",
            status="completed",
            mode="async",
            created_at="2026-10-28T10:00:00+00:00",
            updated_at="2026-10-28T10:00:02+00:00",
            report={"job_id": "job-1", "status": "completed"},
        )
        with patch.object(IngestionJobService, "get", new=AsyncMock(return_value=stored)):
            response = client.get("/api/v1/ingest/jobs/job-1")

        assert response.status_code == 200
        data = response.json()
        assert data["job_id"] == "job-1"
        assert data["status"] == "completed"
        assert data["report"]["status"] == "completed"

    def test_unknown_job_maps_404(self) -> None:
        with patch.object(IngestionJobService, "get", new=AsyncMock(return_value=None)):
            response = client.get("/api/v1/ingest/jobs/missing")

        assert response.status_code == 404
        assert "not found" in response.json()["detail"]


class TestReviewRoute:
    def test_review_accepts_json_body(self):
        with patch(
            "app.agents.nodes.review_node.complete",
            new=AsyncMock(return_value="Looks solid."),
        ):
            response = client.post(
                "/api/v1/review/",
                json={"raw_input": '{"nodes": [], "relationships": []}'},
            )
        assert response.status_code == 200
        data = response.json()
        assert data["violations"] == []
        assert data["review"] == "Looks solid."

    def test_review_reports_llm_failure_gracefully(self):
        with patch(
            "app.agents.nodes.review_node.complete",
            new=AsyncMock(side_effect=RuntimeError("openrouter down")),
        ):
            response = client.post(
                "/api/v1/review/",
                json={"raw_input": '{"nodes": [], "relationships": []}'},
            )
        assert response.status_code == 200
        assert "Review failed" in response.json()["review"]

    def test_review_with_invalid_json_reports_violations(self):
        response = client.post(
            "/api/v1/review/",
            json={"raw_input": "not json"},
        )
        assert response.status_code == 200
        data = response.json()
        assert any("not valid JSON" in v for v in data["violations"])
        assert data["review"] is None

    def test_nested_review_route_removed(self):
        # /api/v1/ingest/review/ no longer exists — review lives at /api/v1/review/
        response = client.post("/api/v1/ingest/review/", json={"raw_input": "x"})
        assert response.status_code == 404


class TestQueryRoute:
    def test_valid_question_returns_answered(self):
        from app.services.ontology_query_service import OntologyQueryService, QueryResult

        with patch.object(
            OntologyQueryService,
            "answer",
            new=AsyncMock(
                return_value=QueryResult(
                    status="answered",
                    question_type="EXISTENCE",
                    subject="Class:Livro",
                    answer="# Livro exists\n\n## Evidence\n- `Class Livro` is present.",
                )
            ),
        ):
            response = client.post(
                "/api/v1/query/",
                json={"question": "Does class Livro exist?", "include_cypher": 0},
            )
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "answered"
        assert data["question_type"] == "EXISTENCE"
        assert data["subject"] == "Class:Livro"
        assert data["answer"].startswith("# Livro exists")

    def test_out_of_scope_returns_markdown_statement(self):
        from app.services.ontology_query_service import OntologyQueryService, QueryResult

        with patch.object(
            OntologyQueryService,
            "answer",
            new=AsyncMock(
                return_value=QueryResult(
                    status="out_of_scope",
                    question_type="UNRECOGNIZED",
                    subject=None,
                    answer="This question does not relate to anything in the database (Neo4j).",
                )
            ),
        ):
            response = client.post(
                "/api/v1/query/",
                json={"question": "What is the best pizza topping?"},
            )
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "out_of_scope"
        assert "does not relate" in data["answer"]

    def test_repository_failure_maps_503(self):
        from app.core.exceptions import RepositoryError
        from app.services.ontology_query_service import OntologyQueryService

        with patch.object(
            OntologyQueryService,
            "answer",
            new=AsyncMock(side_effect=RepositoryError("neo4j unavailable")),
        ):
            response = client.post(
                "/api/v1/query/",
                json={"question": "Does class Livro exist?"},
            )
        assert response.status_code == 503

    def test_invalid_request_bodies_rejected(self):
        assert client.post("/api/v1/query/", json={"question": ""}).status_code == 422
        assert client.post("/api/v1/query/", json={"question": "ab"}).status_code == 422
        assert (
            client.post(
                "/api/v1/query/",
                json={"question": "Does class Livro exist?", "include_cypher": 2},
            ).status_code
            == 422
        )
        assert client.post("/api/v1/query/", json={}).status_code == 422
