"""Ingestion job repository — persists job lifecycle state in Neo4j.

``:IngestJob`` is operational metadata, not part of the ontological
meta-model: it is deliberately absent from ``app.ontology.registry`` so it is
never offered to ontology validation or to the LLM's ontology excerpt. The
label is used as a literal below, so it does not go through the ingestion
repository's interpolated-label whitelist.

Timestamps are ISO-8601 UTC strings: Neo4j temporals would surface as
``neo4j.time.DateTime`` objects that do not serialize cleanly through
``dict(record)``.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from app.repositories.base import BaseRepository

JOB_LABEL = "IngestJob"

#: Terminal statuses accepted by :meth:`IngestionJobRepository.finish`.
TERMINAL_STATUSES = ("completed", "failed")

_CREATE = """
MERGE (j:IngestJob {job_id: $job_id})
ON CREATE SET
    j.status = 'queued',
    j.mode = $mode,
    j.created_at = $now,
    j.updated_at = $now
"""

_MARK_RUNNING = """
MATCH (j:IngestJob {job_id: $job_id})
SET j.status = 'running',
    j.updated_at = $now,
    j.started_at = coalesce(j.started_at, $now)
"""

_FINISH = """
MATCH (j:IngestJob {job_id: $job_id})
SET j.status = $status,
    j.updated_at = $now,
    j.finished_at = $now,
    j.report_json = $report_json,
    j.error = $error
"""

_GET = """
MATCH (j:IngestJob {job_id: $job_id})
RETURN properties(j) AS job
"""


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class IngestionJobRepository(BaseRepository):
    """Lifecycle storage for ingestion jobs (``:IngestJob`` nodes)."""

    async def create(self, job_id: str, mode: str) -> None:
        """Persist a ``queued`` job. Idempotent on ``job_id``."""
        await self.run_query(_CREATE, {"job_id": job_id, "mode": mode, "now": _now()})

    async def mark_running(self, job_id: str) -> None:
        """Flag the job as executing, keeping the original ``started_at``."""
        await self.run_query(_MARK_RUNNING, {"job_id": job_id, "now": _now()})

    async def finish(
        self,
        job_id: str,
        status: str,
        report: dict[str, Any] | None = None,
        error: str | None = None,
    ) -> None:
        """Record a terminal outcome plus the ingestion report, when any.

        A ``None`` report/error removes the property, so a job that never
        produced one does not keep a stale value.
        """
        if status not in TERMINAL_STATUSES:
            raise ValueError(f"'{status}' is not a terminal job status")
        await self.run_query(
            _FINISH,
            {
                "job_id": job_id,
                "status": status,
                "now": _now(),
                "report_json": json.dumps(report) if report is not None else None,
                "error": error,
            },
        )

    async def get(self, job_id: str) -> dict[str, Any] | None:
        """Return the job node's properties, or ``None`` when unknown."""
        record = await self.run_query_single(_GET, {"job_id": job_id})
        if record is None:
            return None
        job = record.get("job")
        return dict(job) if job is not None else None
