"""Ingestion endpoints — /api/v1/ingest"""

from __future__ import annotations

from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel, Field
from starlette.responses import JSONResponse

from app.core.exceptions import RepositoryError
from app.schemas.ingestion import RexPayload
from app.schemas.job import JobStatusResponse
from app.services.job_service import IngestionJobService


class QueuedResponse(BaseModel):
    job_id: str
    status: str = Field(default="queued")


router = APIRouter(prefix="/ingest", tags=["Ingestion"])


@router.post("/rex", response_model=None, status_code=202)
async def ingest_rex(
    payload: RexPayload,
    background_tasks: BackgroundTasks,
    mode: str = "async",
) -> BaseModel | JSONResponse:
    """Ingest a rex payload.

    The job is persisted before the request is acked, so the returned
    ``job_id`` is the one stored — it can be polled at ``GET /ingest/jobs``.
    ``sync`` waits for the pipeline and returns its report; anything else
    enqueues the same work as a background task and answers 202.
    """
    job_id = str(uuid4())
    job_service = IngestionJobService()
    try:
        await job_service.create(job_id, mode)
    except RepositoryError as exc:
        # No ack without a durable job: an unrecorded 202 would be untraceable.
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    if mode == "sync":
        try:
            report = await job_service.run(job_id, payload)
        except RepositoryError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        # The route owns the canonical id: the report must never carry another.
        report["job_id"] = job_id
        status_code = 200 if report["status"] == "completed" else 422
        return JSONResponse(content=report, status_code=status_code)

    background_tasks.add_task(job_service.run, job_id, payload)
    return QueuedResponse(job_id=job_id)


@router.get("/jobs/{job_id}", response_model=JobStatusResponse)
async def get_ingest_job(job_id: str) -> JobStatusResponse:
    """Return the persisted state of an ingestion job."""
    job = await IngestionJobService().get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Ingestion job '{job_id}' not found")
    return job
