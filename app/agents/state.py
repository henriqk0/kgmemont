"""Typed state definitions for LangGraph agents."""

from __future__ import annotations

from typing import Annotated, TypedDict

from langgraph.graph.message import add_messages


class ArchitectureReviewState(TypedDict):
    raw_input: str
    parsed_json: dict | None
    ontology_violations: list[str]
    llm_review: str | None
    messages: Annotated[list, add_messages]
