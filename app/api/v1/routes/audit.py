"""Audit endpoint — POST /api/v1/audit/

Runs post-insertion ontology validation against the live Neo4j graph.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.ontology.auditor import OntologyAuditor

router = APIRouter(prefix="/audit", tags=["Audit"])


@router.post("/")
async def audit_graph() -> dict[str, object]:
    auditor = OntologyAuditor()
    violations = await auditor.audit_all()
    return {
        "violations": [
            {"code": v.code, "detail": v.detail, "source": v.source}
            for v in violations
        ],
        "count": len(violations),
    }
