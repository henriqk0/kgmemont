"""Ingestion endpoint — /api/v1/ingest/rex"""

from __future__ import annotations

from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel, Field
from starlette.responses import JSONResponse

from app.core.exceptions import RepositoryError
from app.schemas.ingestion import RexPayload
from app.services.ingestion_service import IngestionService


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
    service = IngestionService()
    if mode == "sync":
        try:
            report = await service.ingest(payload, mode="sync")
        except RepositoryError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        status_code = 200 if report["status"] == "completed" else 422
        return JSONResponse(content=report, status_code=status_code)
    background_tasks.add_task(service.ingest, payload, "async")
    return QueuedResponse(job_id=str(uuid4()))
