"""Ingestion job orchestration — the single job lifecycle used by both modes.

``POST /ingest/rex`` always persists a job first, then either awaits
:meth:`IngestionJobService.run` (``mode=sync``) or hands the same coroutine to
``BackgroundTasks`` (``mode=async``). Both paths share one ``job_id``, so the
202 response, the ingestion report and ``GET /ingest/jobs/{job_id}`` all refer
to the same record.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from app.core.exceptions import RepositoryError
from app.repositories.job_repo import IngestionJobRepository
from app.schemas.ingestion import RexPayload
from app.schemas.job import JobStatusResponse
from app.services.ingestion_service import IngestionService

logger = logging.getLogger(__name__)


class IngestionJobService:
    """Persists job state around one ingestion pipeline run."""

    def __init__(
        self,
        job_repo: IngestionJobRepository | None = None,
        ingestion_service: IngestionService | None = None,
    ) -> None:
        self.jobs = job_repo or IngestionJobRepository()
        self.ingestion = ingestion_service or IngestionService()

    async def create(self, job_id: str, mode: str) -> None:
        """Persist the ``queued`` job before the caller acks the request."""
        await self.jobs.create(job_id, mode)

    async def run(self, job_id: str, payload: RexPayload) -> dict[str, object]:
        """Run the pipeline and record ``running`` → ``completed``/``failed``.

        Re-raises :class:`RepositoryError` so ``mode=sync`` can answer 503; the
        job is flagged failed first. Recording the outcome itself is
        best-effort: a successful ingestion must not be reported as an error
        just because bookkeeping failed afterwards.
        """
        await self.jobs.mark_running(job_id)
        try:
            report = await self.ingestion.ingest(payload, job_id=job_id)
        except RepositoryError as exc:
            await self._finish_best_effort(job_id, "failed", None, str(exc))
            raise
        status = "completed" if report.get("status") == "completed" else "failed"
        error = None if status == "completed" else self._failure_reason(report)
        await self._finish_best_effort(job_id, status, report, error)
        return report

    async def get(self, job_id: str) -> JobStatusResponse | None:
        """Read a job back, decoding the stored report when present."""
        job = await self.jobs.get(job_id)
        if job is None:
            return None
        stored_report: Any = job.get("report_json")
        return JobStatusResponse(
            job_id=str(job["job_id"]),
            status=job["status"],
            mode=str(job.get("mode") or "async"),
            created_at=str(job.get("created_at") or ""),
            updated_at=str(job.get("updated_at") or ""),
            started_at=job.get("started_at"),
            finished_at=job.get("finished_at"),
            error=job.get("error"),
            report=json.loads(stored_report) if isinstance(stored_report, str) else None,
        )

    async def _finish_best_effort(
        self,
        job_id: str,
        status: str,
        report: dict[str, Any] | None,
        error: str | None,
    ) -> None:
        try:
            await self.jobs.finish(job_id, status, report, error)
        except RepositoryError:
            logger.exception("Could not record outcome of ingestion job %s", job_id)

    @staticmethod
    def _failure_reason(report: dict[str, object]) -> str:
        violations = report.get("violations")
        count = len(violations) if isinstance(violations, list) else 0
        return f"ontology validation failed ({count} violation(s))"
