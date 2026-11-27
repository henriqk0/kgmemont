"""Schemas for ingestion job tracking.

``queued`` and ``running`` describe work in flight, ``completed`` / ``failed``
are terminal. The report is only present once the pipeline has produced one.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel

JobStatus = Literal["queued", "running", "completed", "failed"]


class JobStatusResponse(BaseModel):
    job_id: str
    status: JobStatus
    mode: str
    created_at: str
    updated_at: str
    started_at: str | None = None
    finished_at: str | None = None
    error: str | None = None
    report: dict[str, Any] | None = None
