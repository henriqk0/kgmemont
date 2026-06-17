"""Pydantic schemas for API requests and responses."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class IngestionReport(BaseModel):
    job_id: str
    status: str = Field(..., pattern=r"^(completed|failed|partial)$")
    nodes_created: dict[str, int] = {}
    relationships_created: dict[str, int] = {}
    violations: list[dict[str, str]] = []
    warnings: list[str] = []


class ErrorResponse(BaseModel):
    detail: str
    violations: list[dict[str, Any]] = []
