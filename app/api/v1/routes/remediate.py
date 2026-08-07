"""Remediation endpoint — POST /api/v1/audit/fix

Runs ontology audit, generates a fix plan via LLM, validates each
statement against the registry, and optionally executes the fixes.
"""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from app.remediation.pipeline import run_remediation

router = APIRouter(prefix="/audit", tags=["Audit"])


class FixRequest(BaseModel):
    dry_run: bool = True


@router.post("/fix")
async def remediate_graph(body: FixRequest) -> dict[str, object]:
    result = await run_remediation(dry_run=body.dry_run)
    return result
