"""Ontology validation logic.

Validates nodes, properties, relationships, inheritance, and cardinality
against the canonical ontological meta-model.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.ontology.registry import (
    ABSTRACT_LABELS,
    INHERITANCE_MAP,
    NODE_LABELS,
    RELATIONSHIP_MAP,
    _get_mandatory_edges,
)


@dataclass
class Violation:
    code: str
    detail: str
    source: str = ""


# -- Individual validation functions ------------------------------------------


def validate_label(label: str) -> list[Violation]:
    """Check label is registered and not abstract."""
    violations: list[Violation] = []
    if label not in NODE_LABELS:
        violations.append(
            Violation(
                code="UNKNOWN_LABEL",
                detail=f"Node label '{label}' is not defined in the ontology registry.",
                source=label,
            )
        )
    elif label in ABSTRACT_LABELS:
        violations.append(
            Violation(
                code="ABSTRACT_INSTANTIATION",
                detail=f"Label '{label}' is abstract and must not be instantiated as a concrete node.",
                source=label,
            )
        )
    return violations


def validate_property(label: str, prop_name: str, prop_value: object) -> list[Violation]:
    """Check property is declared for the given label."""
    violations: list[Violation] = []
    if label not in NODE_LABELS:
        violations.append(
            Violation(
                code="UNKNOWN_LABEL",
                detail=f"Cannot validate properties for unknown label '{label}'.",
                source=f"{label}.{prop_name}",
            )
        )
        return violations
    label_def = NODE_LABELS[label]
    if prop_name not in label_def.properties:
        violations.append(
            Violation(
                code="INVALID_PROPERTY",
                detail=f"Property '{prop_name}' is not declared for label '{label}'. "
                f"Allowed: {list(label_def.properties.keys())}",
                source=f"{label}.{prop_name}",
            )
        )
    return violations


def validate_inheritance(child: str, parent: str) -> list[Violation]:
    """Check inheritance edge matches the ontology."""
    violations: list[Violation] = []
    if child in ABSTRACT_LABELS:
        violations.append(
            Violation(
                code="INVALID_INHERITANCE",
                detail=f"Abstract label '{child}' cannot be a child in an INHERITS relationship.",
                source=f"{child}->{parent}",
            )
        )
        return violations
    expected_parent = INHERITANCE_MAP.get(child)
    if expected_parent is None:
        violations.append(
            Violation(
                code="INVALID_INHERITANCE",
                detail=f"Label '{child}' has no declared parent in the inheritance hierarchy.",
                source=f"{child}->{parent}",
            )
        )
    elif expected_parent != parent:
        violations.append(
            Violation(
                code="INVALID_INHERITANCE",
                detail=f"Label '{child}' inherits from '{expected_parent}', not '{parent}'.",
                source=f"{child}->{parent}",
            )
        )
    return violations


def validate_relationship(
    rel_type: str,
    source_label: str,
    target_label: str,
) -> list[Violation]:
    """Check relationship type, source, and target against ontology.

    Returns DIRECTION_VIOLATION if the relationship exists but with
    reversed source/target.
    """
    violations: list[Violation] = []
    key = (rel_type, source_label, target_label)
    if key in RELATIONSHIP_MAP:
        return violations
    reversed_key = (rel_type, target_label, source_label)
    if reversed_key in RELATIONSHIP_MAP:
        violations.append(
            Violation(
                code="DIRECTION_VIOLATION",
                detail=f"Relationship '{rel_type}' direction is reversed. "
                f"Expected source={target_label}, target={source_label}.",
                source=f"({source_label})-[{rel_type}]->({target_label})",
            )
        )
        return violations
    violations.append(
        Violation(
            code="INVALID_EDGE_TYPE",
            detail=f"Relationship '{rel_type}' from '{source_label}' to '{target_label}' "
            f"is not defined in the ontology.",
            source=f"({source_label})-[{rel_type}]->({target_label})",
        )
    )
    return violations


def validate_cardinality(label: str, node_edges: list[dict]) -> list[Violation]:
    """Check mandatory edges (min_cardinality >= 1) exist."""
    violations: list[Violation] = []
    mandatory = _get_mandatory_edges(label)
    edge_types_found = {e["type"] for e in node_edges}
    for req in mandatory:
        if req.type not in edge_types_found:
            violations.append(
                Violation(
                    code="CARDINALITY_VIOLATION",
                    detail=f"Node '{label}' requires at least one '{req.type}' "
                    f"relationship to '{req.target}'.",
                    source=f"{label}.{req.type}",
                )
            )
    return violations


# -- Composite validator ------------------------------------------------------


class OntologyValidator:
    """Aggregates all ontology validation checks."""

    def validate_all(
        self,
        nodes: list[dict] | None = None,
        relationships: list[dict] | None = None,
    ) -> list[Violation]:
        violations: list[Violation] = []
        nodes = nodes or []
        relationships = relationships or []

        label_node_map: dict[str, list[dict]] = {}
        for node in nodes:
            label = node.get("label", "")
            label_node_map.setdefault(label, []).append(node)
            violations.extend(validate_label(label))
            if label in NODE_LABELS and label not in ABSTRACT_LABELS:
                for prop_name, prop_value in node.get("properties", {}).items():
                    violations.extend(validate_property(label, prop_name, prop_value))

        for rel in relationships:
            v = validate_relationship(
                rel.get("type", ""),
                rel.get("source", ""),
                rel.get("target", ""),
            )
            violations.extend(v)

        for label, instances in label_node_map.items():
            if label not in NODE_LABELS or label in ABSTRACT_LABELS:
                continue
            for _instance in instances:
                edges = [
                    {"type": r["type"], "target": r["target"]}
                    for r in relationships
                    if r.get("source_label") == label or r.get("source") == label
                ]
                violations.extend(validate_cardinality(label, edges))

        return violations
