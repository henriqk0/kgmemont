"""Unit tests for the ingestion job repository (Cypher construction + mapping).

Uses a fake driver/session so the exact Cypher and parameters are asserted
without a live database.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from app.repositories.job_repo import IngestionJobRepository


class FakeResult:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows
        self._index = 0

    def __aiter__(self) -> FakeResult:
        return self

    async def __anext__(self) -> dict[str, Any]:
        if self._index >= len(self._rows):
            raise StopAsyncIteration
        row = self._rows[self._index]
        self._index += 1
        return row

    async def single(self) -> dict[str, Any] | None:
        return self._rows[0] if self._rows else None


class FakeSession:
    def __init__(self, rows: list[dict[str, Any]] | None = None) -> None:
        self.queries: list[tuple[str, dict[str, Any]]] = []
        self.rows = rows or []

    async def __aenter__(self) -> FakeSession:
        return self

    async def __aexit__(self, *_exc: object) -> bool:
        return False

    async def run(self, query: str, parameters: dict[str, Any] | None = None) -> FakeResult:
        self.queries.append((query, parameters or {}))
        return FakeResult(self.rows)


class FakeDriver:
    def __init__(self, rows: list[dict[str, Any]] | None = None) -> None:
        self._session = FakeSession(rows)

    def session(self) -> FakeSession:
        return self._session


async def test_create_persists_queued_job_with_iso_timestamps() -> None:
    driver = FakeDriver()
    repo = IngestionJobRepository(driver)  # type: ignore[arg-type]

    await repo.create("job-1", "async")

    query, params = driver.session().queries[0]
    assert "MERGE (j:IngestJob {job_id: $job_id})" in query
    assert params["job_id"] == "job-1"
    assert params["mode"] == "async"
    assert params["now"].endswith("+00:00")
    assert "j.status = 'queued'" in query


async def test_mark_running_keeps_original_started_at() -> None:
    driver = FakeDriver()
    repo = IngestionJobRepository(driver)  # type: ignore[arg-type]

    await repo.mark_running("job-1")

    query, params = driver.session().queries[0]
    assert "j.status = 'running'" in query
    assert "coalesce(j.started_at, $now)" in query
    assert params["job_id"] == "job-1"


async def test_finish_stores_report_as_json_and_the_error() -> None:
    driver = FakeDriver()
    repo = IngestionJobRepository(driver)  # type: ignore[arg-type]
    report: dict[str, Any] = {"job_id": "job-1", "status": "failed", "violations": []}

    await repo.finish("job-1", "failed", report, "boom")

    query, params = driver.session().queries[0]
    assert params["status"] == "failed"
    assert params["error"] == "boom"
    assert json.loads(params["report_json"]) == report
    assert "j.finished_at = $now" in query


async def test_finish_clears_absent_report_and_error() -> None:
    driver = FakeDriver()
    repo = IngestionJobRepository(driver)  # type: ignore[arg-type]

    await repo.finish("job-1", "completed")

    _, params = driver.session().queries[0]
    assert params["report_json"] is None
    assert params["error"] is None


async def test_finish_rejects_non_terminal_status() -> None:
    repo = IngestionJobRepository(FakeDriver())  # type: ignore[arg-type]

    with pytest.raises(ValueError, match="not a terminal job status"):
        await repo.finish("job-1", "running")


async def test_get_returns_properties_or_none() -> None:
    rows = [{"job": {"job_id": "job-1", "status": "completed"}}]
    repo = IngestionJobRepository(FakeDriver(rows))  # type: ignore[arg-type]

    assert await repo.get("job-1") == {"job_id": "job-1", "status": "completed"}
    assert await IngestionJobRepository(FakeDriver()).get("missing") is None  # type: ignore[arg-type]
