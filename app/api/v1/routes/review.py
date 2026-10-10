"""Architecture review endpoint — /api/v1/review"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.agents.graph import review_graph


class ReviewRequest(BaseModel):
    raw_input: str = Field(..., min_length=1)


class ReviewResponse(BaseModel):
    violations: list[str] = []
    review: str | None = None


router = APIRouter(prefix="/review", tags=["Review"])


@router.post("/", response_model=ReviewResponse)
async def review_architecture(request: ReviewRequest) -> ReviewResponse:
    """Validate the submitted architecture JSON and produce an LLM review."""
    try:
        result = await review_graph.ainvoke(
            {
                "raw_input": request.raw_input,
                "parsed_json": None,
                "ontology_violations": [],
                "llm_review": None,
                "messages": [],
            }
        )
        return ReviewResponse(
            violations=list(result.get("ontology_violations", [])),
            review=result.get("llm_review"),
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Review failed: {exc}") from exc
