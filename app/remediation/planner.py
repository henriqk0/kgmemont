"""LLM-driven fix plan generation.

Builds a system prompt including the ontology registry context and
current violations, sends it to the LLM, and parses the response
into a list of validated Cypher statements.
"""

from __future__ import annotations

import json
import logging

from app.core.llm import complete
from app.ontology.registry import NODE_LABELS, RELATIONSHIP_DEFS, RELATIONSHIP_MAP
from app.ontology.validator import Violation

logger = logging.getLogger(__name__)


def _format_registry_context() -> str:
    lines: list[str] = []
    lines.append("## Registered Node Labels")
    for name, defn in NODE_LABELS.items():
        props = ", ".join(defn.properties.keys()) if defn.properties else "(none)"
        abstract = " (abstract)" if defn.abstract else ""
        lines.append(f"  - {name}: properties={props}{abstract}")

    lines.append("\n## Registered Relationships")
    grouped: dict[str, list[str]] = {}
    for rdef in RELATIONSHIP_DEFS:
        min_c = rdef.min_cardinality
        max_c = rdef.max_cardinality
        entry = f"{rdef.source} -> {rdef.target} (min={min_c}, max={max_c})"
        grouped.setdefault(rdef.type, []).append(entry)

    registered_types = {r[0] for r in RELATIONSHIP_MAP}
    for rel_type in sorted(registered_types):
        lines.append(f"  - {rel_type}:")
        for entry in grouped.get(rel_type, []):
            lines.append(f"      {entry}")

    return "\n".join(lines)


def build_fix_prompt(violations: list[Violation]) -> str:
    """Build the user prompt describing violations to fix."""
    if not violations:
        return "There are no ontology violations. No fix is needed."

    lines: list[str] = [
        "The following ontology violations were detected in the Neo4j graph:",
        "",
    ]
    for v in violations:
        lines.append(f"  [{v.code}] {v.detail}")
        if v.source:
            lines.append(f"         source: {v.source}")
    lines.append("")
    lines.append("Generate minimal Cypher statements to fix each violation.")
    lines.append("Rules:")
    lines.append("- Only use: MERGE, SET, REMOVE x.property, DELETE node, CREATE relationship")
    lines.append("- Never use: DETACH DELETE, REMOVE n:Label, CALL, CREATE INDEX, DROP")
    lines.append("- Every label and relationship type must exist in the registry above.")
    lines.append("- Return a JSON array: "
                 '[{"statement": "CYPHER", "description": "what it does"}]')
    return "\n".join(lines)


def _build_system_prompt() -> str:
    return (
        "You are a Neo4j graph repair assistant. "
        "The ontology registry defines these labels, properties, and relationships:\n\n"
        f"{_format_registry_context()}\n\n"
        "Generate only the requested JSON format."
    )


def parse_llm_response(raw: str) -> list[dict[str, str]]:
    """Parse LLM response into a list of statement dicts."""
    cleaned = raw.strip()
    if cleaned.startswith("```json"):
        cleaned = cleaned[len("```json"):]
    if cleaned.startswith("```"):
        cleaned = cleaned[len("```"):]
    if cleaned.endswith("```"):
        cleaned = cleaned[: -len("```")]

    cleaned = cleaned.strip()
    if not cleaned:
        return []

    try:
        data = json.loads(cleaned)
        if isinstance(data, list) and all(isinstance(i, dict) for i in data):
            return data
        return []
    except json.JSONDecodeError:
        logger.warning("Failed to parse LLM response as JSON: %.100s", raw)
        return []


async def generate_fix_plan(violations: list[Violation]) -> list[dict[str, str]]:
    """Generate a fix plan from violations using the LLM."""
    system = _build_system_prompt()
    user = build_fix_prompt(violations)
    raw = await complete(system_prompt=system, user_prompt=user, temperature=0.0)
    return parse_llm_response(raw)
