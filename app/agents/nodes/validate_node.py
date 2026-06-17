"""Validate node — parses input and checks against ontology."""

from __future__ import annotations

import json

from langchain_core.messages import AIMessage

from app.agents.state import ArchitectureReviewState
from app.ontology.validator import OntologyValidator

validator = OntologyValidator()


async def validate_architecture(state: ArchitectureReviewState) -> ArchitectureReviewState:
    raw = state.get("raw_input", "")

    parsed = None
    violations: list[str] = []

    try:
        parsed = json.loads(raw) if isinstance(raw, str) else raw
    except json.JSONDecodeError:
        violations.append("Input is not valid JSON")
        state["ontology_violations"] = violations
        return state

    node_violations = validator.validate_all(
        nodes=parsed.get("nodes", []),
        relationships=parsed.get("relationships", []),
    )
    for v in node_violations:
        violations.append(f"[{v.code}] {v.detail}")

    state["parsed_json"] = parsed
    state["ontology_violations"] = violations

    if not violations:
        state["messages"] = state.get("messages", []) + [
            AIMessage(content="Architecture validated successfully against ontology.")
        ]

    return state
