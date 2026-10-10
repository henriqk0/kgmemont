"""API v1 routes."""

from fastapi import APIRouter

from app.api.v1.routes.ingestion import router as ingestion_router
from app.api.v1.routes.query import router as query_router
from app.api.v1.routes.review import router as review_router

router = APIRouter()
router.include_router(ingestion_router)
router.include_router(query_router)
router.include_router(review_router)
