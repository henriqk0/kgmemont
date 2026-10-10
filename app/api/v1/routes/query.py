"""Ontology query endpoint — /api/v1/query"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.core.exceptions import RepositoryError
from app.services.ontology_query_service import OntologyQueryService


class QueryRequest(BaseModel):
    question: str = Field(..., min_length=3)
    include_cypher: int = Field(default=0, ge=0, le=1)


class QueryResponse(BaseModel):
    status: str
    question_type: str
    subject: str | None = None
    answer: str


router = APIRouter(prefix="/query", tags=["Query"])


@router.post("/", response_model=QueryResponse)
async def query_graph(request: QueryRequest) -> QueryResponse:
    """Answer a natural-language question about the graph, grounded in evidence."""
    service = OntologyQueryService()
    try:
        result = await service.answer(
            request.question, include_cypher=bool(request.include_cypher)
        )
    except RepositoryError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return QueryResponse(
        status=result.status,
        question_type=result.question_type,
        subject=result.subject,
        answer=result.answer,
    )
