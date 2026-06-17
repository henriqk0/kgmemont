"""Architecture review endpoint — /api/v1/review"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.agents.graph import review_graph

router = APIRouter(prefix="/review", tags=["Review"])


@router.post("/")
async def review_architecture(raw_input: str) -> dict[str, object]:
    try:
        result = await review_graph.ainvoke(
            {
                "raw_input": raw_input,
                "parsed_json": None,
                "ontology_violations": [],
                "llm_review": None,
                "messages": [],
            }
        )
        return {
            "violations": result.get("ontology_violations", []),
            "review": result.get("llm_review"),
        }
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Review failed: {exc}") from exc
