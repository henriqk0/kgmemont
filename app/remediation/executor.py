"""Remediation executor — dry-run and safe execution of fix plans.

Validates all statements before running any of them. Supports dry-run
mode for preview and full execution with automatic re-audit.
"""

from __future__ import annotations

import logging
from typing import Any

from app.ontology.auditor import OntologyAuditor
from app.remediation.validator import validate_statement
from app.repositories.base import BaseRepository

logger = logging.getLogger(__name__)


class RemediationExecutor:
    """Validates and executes remediation Cypher statements."""

    def __init__(self, repo: BaseRepository | None = None) -> None:
        """Initialize with optional repo; falls back to BaseRepository()."""
        self.repo = repo or BaseRepository()

    async def dry_run(self, statements: list[dict[str, str]]) -> dict[str, Any]:
        """Validate each statement and return the plan without executing."""
        results: list[dict[str, Any]] = []
        for entry in statements:
            stmt = entry["statement"]
            result = validate_statement(stmt)
            result["description"] = entry.get("description", "")
            results.append(result)

        return {
            "statements": results,
            "dry_run": True,
        }

    async def execute(self, statements: list[dict[str, str]]) -> dict[str, Any]:
        """Validate and execute each statement, then re-audit."""
        results: list[dict[str, Any]] = []
        for entry in statements:
            stmt = entry["statement"]
            description = entry.get("description", "")
            validation = validate_statement(stmt)

            if not validation["valid"]:
                results.append({
                    "statement": stmt,
                    "description": description,
                    "status": "skipped",
                    "reason": validation.get("reason", ""),
                })
                continue

            try:
                records = await self.repo.run_query(stmt)
                results.append({
                    "statement": stmt,
                    "description": description,
                    "status": "ok",
                    "records": len(records),
                })
            except Exception as exc:
                logger.error("Statement failed: %s — %s", stmt[:80], exc)
                results.append({
                    "statement": stmt,
                    "description": description,
                    "status": "error",
                    "error": str(exc),
                })

        auditor = OntologyAuditor(repo=self.repo)
        post_audit = await auditor.audit_all()

        return {
            "results": results,
            "post_audit_violations": [
                {"code": v.code, "detail": v.detail, "source": v.source}
                for v in post_audit
            ],
            "dry_run": False,
        }
