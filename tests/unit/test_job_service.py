"""Unit tests for the ingestion job lifecycle (queue → run → terminal state)."""

from __future__ import annotations

import json
from typing import Any

import pytest

from app.core.exceptions import RepositoryError
from app.schemas.ingestion import RexPayload
from app.services.job_service import IngestionJobService


class FakeJobRepo:
    """Records lifecycle calls and serves a canned job node."""

    def __init__(self, job: dict[str, Any] | None = None) -> None:
        self.calls: list[tuple[str, tuple[Any, ...]]] = []
        self._job = job
        self.finish_calls: list[tuple[str, str, dict[str, Any] | None, str | None]] = []

    async def create(self, job_id: str, mode: str) -> None:
        self.calls.append(("create", (job_id, mode)))

    async def mark_running(self, job_id: str) -> None:
        self.calls.append(("mark_running", (job_id,)))

    async def finish(
        self,
        job_id: str,
        status: str,
        report: dict[str, Any] | None = None,
        error: str | None = None,
    ) -> None:
        self.finish_calls.append((job_id, status, report, error))

    async def get(self, job_id: str) -> dict[str, Any] | None:
        return self._job


class FakeIngestion:
    def __init__(self, outcome: dict[str, object] | Exception) -> None:
        self.outcome = outcome
        self.job_ids: list[str | None] = []

    async def ingest(
        self, payload: RexPayload, job_id: str | None = None
    ) -> dict[str, object]:
        self.job_ids.append(job_id)
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


def _service(
    outcome: dict[str, object] | Exception,
    job: dict[str, Any] | None = None,
) -> tuple[IngestionJobService, FakeJobRepo, FakeIngestion]:
    jobs = FakeJobRepo(job)
    ingestion = FakeIngestion(outcome)
    service = IngestionJobService(
        job_repo=jobs,  # type: ignore[arg-type]
        ingestion_service=ingestion,  # type: ignore[arg-type]
    )
    return service, jobs, ingestion


async def test_run_passes_the_route_job_id_to_the_pipeline() -> None:
    report: dict[str, object] = {"job_id": "job-1", "status": "completed"}
    service, jobs, ingestion = _service(report)

    result = await service.run("job-1", payload=object())  # type: ignore[arg-type]

    assert result is report
    assert ingestion.job_ids == ["job-1"]
    assert jobs.calls == [("mark_running", ("job-1",))]


async def test_run_marks_completed_on_a_clean_report() -> None:
    report: dict[str, object] = {"job_id": "job-1", "status": "completed"}
    service, jobs, _ = _service(report)

    await service.run("job-1", payload=object())  # type: ignore[arg-type]

    assert jobs.finish_calls == [("job-1", "completed", report, None)]


async def test_run_marks_failed_on_ontology_violations() -> None:
    report: dict[str, object] = {
        "job_id": "job-1",
        "status": "failed",
        "violations": [{"code": "INVALID_PROPERTY"}],
    }
    service, jobs, _ = _service(report)

    await service.run("job-1", payload=object())  # type: ignore[arg-type]

    job_id, status, stored, error = jobs.finish_calls[0]
    assert (job_id, status, stored) == ("job-1", "failed", report)
    assert error == "ontology validation failed (1 violation(s))"


async def test_run_records_failure_and_reraises_repository_errors() -> None:
    service, jobs, _ = _service(RepositoryError("neo4j down"))

    with pytest.raises(RepositoryError, match="neo4j down"):
        await service.run("job-1", payload=object())  # type: ignore[arg-type]

    assert jobs.finish_calls == [("job-1", "failed", None, "neo4j down")]


async def test_run_survives_a_failing_bookkeeping_write() -> None:
    report: dict[str, object] = {"job_id": "job-1", "status": "completed"}
    service, jobs, _ = _service(report)

    async def _boom(*_args: object) -> None:
        raise RepositoryError("write failed")

    jobs.finish = _boom  # type: ignore[assignment, method-assign]

    assert await service.run("job-1", payload=object()) is report  # type: ignore[arg-type]


async def test_get_decodes_the_stored_report() -> None:
    job = {
        "job_id": "job-1",
        "status": "failed",
        "mode": "sync",
        "created_at": "2026-10-28T10:00:00+00:00",
        "updated_at": "2026-10-28T10:00:01+00:00",
        "started_at": "2026-10-28T10:00:00+00:00",
        "finished_at": "2026-10-28T10:00:01+00:00",
        "error": "boom",
        "report_json": json.dumps({"job_id": "job-1", "status": "failed"}),
    }
    service, _, _ = _service({}, job)

    status = await service.get("job-1")

    assert status is not None
    assert status.status == "failed"
    assert status.error == "boom"
    assert status.report == {"job_id": "job-1", "status": "failed"}


async def test_get_returns_none_for_unknown_job() -> None:
    service, _, _ = _service({}, None)

    assert await service.get("nope") is None
