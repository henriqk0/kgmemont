"""Ingestion endpoint — /api/v1/ingest/rex"""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks
from pydantic import BaseModel, Field
from starlette.responses import JSONResponse

from app.schemas.ingestion import RexPayload
from app.services.ingestion_service import IngestionService


class QueuedResponse(BaseModel):
    job_id: str = ""
    status: str = Field("queued", pattern=r"^queued$")


router = APIRouter(prefix="/ingest", tags=["Ingestion"])


@router.post("/rex", response_model=None)
async def ingest_rex(
    payload: RexPayload,
    background_tasks: BackgroundTasks,
    mode: str = "async",
):
    service = IngestionService()
    if mode == "sync":
        report = await service.ingest(payload, mode="sync")
        status_code = 200 if report["status"] == "completed" else 422
        return JSONResponse(content=report, status_code=status_code)
    background_tasks.add_task(service.ingest, payload, "async")
    return QueuedResponse()
