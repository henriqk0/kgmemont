"""API v1 routes."""

from fastapi import APIRouter

from app.api.v1.routes.audit import router as audit_router
from app.api.v1.routes.ingestion import router as ingestion_router
from app.api.v1.routes.remediate import router as remediate_router
from app.api.v1.routes.review import router as review_router

router = APIRouter()
router.include_router(ingestion_router)
router.include_router(review_router)
router.include_router(audit_router)
router.include_router(remediate_router)
