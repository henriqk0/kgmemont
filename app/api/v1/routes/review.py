"""Architecture review endpoint — /api/v1/review"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.schemas.ingestion import RexPayload
from app.services.ingestion_service import IngestionService
from app.core.llm import complete

router = APIRouter(prefix="/review", tags=["Review"])


@router.post("/")
async def review_architecture(payload: RexPayload) -> dict[str, object]:
    try:
        service = IngestionService()
        violations = service._validate_against_ontology(payload)
        payload_dict = payload.model_dump(mode="json")

        prompt = (
            "Review the following software architecture model against best practices. "
            "Identify potential issues, risks, and improvement opportunities.\n\n"
            f"{payload_dict}\n\n"
            "Provide your review as a structured report with: "
            "violations, recommendations, and overall score."
        )
        review = await complete(
            system_prompt="You are an expert software architecture reviewer.",
            user_prompt=prompt,
        )
        return {
            "violations": violations,
            "review": review,
        }
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Review failed: {exc}") from exc
