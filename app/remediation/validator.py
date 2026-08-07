"""Cypher statement validation gate.

Every LLM-generated Cypher statement is checked against these rules
before execution. The validator rejects dangerous or ontology-invalid
operations.
"""

from __future__ import annotations

import re
from typing import Any

from app.ontology.registry import ABSTRACT_LABELS, NODE_LABELS, RELATIONSHIP_MAP

FORBIDDEN_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bDETACH\s+DELETE\b", re.IGNORECASE), "DETACH DELETE is forbidden"),
    (re.compile(r"\bREMOVE\s+\w+:", re.IGNORECASE), "REMOVE n:Label is forbidden"),
    (re.compile(r"\bCALL\b", re.IGNORECASE), "CALL procedures are forbidden"),
    (re.compile(r"\bCREATE\s+INDEX\b", re.IGNORECASE), "CREATE INDEX is forbidden"),
    (re.compile(r"\bDROP\b", re.IGNORECASE), "DROP operations are forbidden"),
]

MUTATION_KEYWORDS: list[str] = ["MERGE", "SET", "REMOVE", "DELETE", "CREATE"]

_LABEL_PATTERN = re.compile(r":([A-Za-z_]\w*)")
_REL_TYPE_PATTERN = re.compile(r"\[:(\w+)\]")


def _extract_labels(stmt: str) -> set[str]:
    no_props = re.sub(r'\{[^}]*\}', '', stmt)
    no_rel_types = re.sub(r'\[[^\]]*\]', '', no_props)
    return set(_LABEL_PATTERN.findall(no_rel_types))


def _extract_relationship_types(stmt: str) -> set[str]:
    return set(_REL_TYPE_PATTERN.findall(stmt))


def _has_mutation(stmt: str) -> bool:
    upper = stmt.upper()
    return any(kw in upper for kw in MUTATION_KEYWORDS)


def validate_statement(stmt: str) -> dict[str, Any]:
    """Validate a single Cypher statement against ontology and safety rules.

    Returns a dict with keys:
      - valid: bool
      - reason: str (only present when valid=False)
      - statement: str (the original statement)
    """
    upper = stmt.upper()

    for pattern, msg in FORBIDDEN_PATTERNS:
        if pattern.search(stmt):
            return {"valid": False, "reason": msg, "statement": stmt}

    if not _has_mutation(stmt):
        return {
            "valid": False,
            "reason": "Statement contains no mutating operation (MERGE/SET/REMOVE/DELETE/CREATE)",
            "statement": stmt,
        }

    labels = _extract_labels(stmt)
    is_delete = "DELETE" in upper

    for label in labels:
        if label not in NODE_LABELS:
            if is_delete:
                continue
            return {
                "valid": False,
                "reason": f"Label '{label}' is not registered in the ontology",
                "statement": stmt,
            }
        if label in ABSTRACT_LABELS:
            return {
                "valid": False,
                "reason": f"Label '{label}' is abstract and must not be instantiated",
                "statement": stmt,
            }

    rel_types = _extract_relationship_types(stmt)
    if rel_types:
        registered_types = {r[0] for r in RELATIONSHIP_MAP}
        for rel_type in rel_types:
            if rel_type not in registered_types:
                return {
                    "valid": False,
                    "reason": f"Relationship type '{rel_type}' is not registered in the ontology",
                    "statement": stmt,
                }

    return {"valid": True, "statement": stmt}
