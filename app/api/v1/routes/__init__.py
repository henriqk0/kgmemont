"""API v1 routes."""

from app.api.v1.routes.ingestion import router as ingestion_router
from app.api.v1.routes.review import router as review_router

router = ingestion_router
router.include_router(review_router)
