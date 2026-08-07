"""Post-insertion ontology auditor.

Queries the live Neo4j graph and validates its actual state against
the ontological meta-model registry. Catches violations introduced
by manual edits, partial migrations, or pipeline bugs.
"""

from __future__ import annotations

from app.ontology.registry import (
    ABSTRACT_LABELS,
    INHERITANCE_MAP,
    NODE_LABELS,
    RELATIONSHIP_MAP,
    _get_mandatory_edges,
)
from app.ontology.validator import (
    validate_inheritance,
    validate_label,
    validate_property,
    validate_relationship,
    Violation,
)
from app.repositories.base import BaseRepository


class OntologyAuditor:
    """Validates a live Neo4j graph against the ontology registry."""

    def __init__(self, repo: BaseRepository | None = None) -> None:
        self.repo = repo or BaseRepository()

    async def audit_all(self) -> list[Violation]:
        queries = [
            ("Label violations", self._audit_labels),
            ("Property violations", self._audit_properties),
            ("Relationship violations", self._audit_relationships),
            ("Cardinality violations", self._audit_cardinality),
            ("Inheritance violations", self._audit_inheritance),
        ]
        violations: list[Violation] = []
        for name, method in queries:
            try:
                vs = await method()
                violations.extend(vs)
            except Exception as exc:
                violations.append(
                    Violation(
                        code="AUDIT_ERROR",
                        detail=f"[{name}] {exc}",
                    )
                )
        return violations

    async def _audit_labels(self) -> list[Violation]:
        records = await self.repo.run_query(
            "CALL db.labels() YIELD label RETURN label ORDER BY label"
        )
        violations: list[Violation] = []
        for r in records:
            label = r["label"]
            violations.extend(validate_label(label))
        return violations

    async def _audit_properties(self) -> list[Violation]:
        violations: list[Violation] = []
        for label_name, defn in NODE_LABELS.items():
            if label_name in ABSTRACT_LABELS:
                continue
            if not defn.properties:
                continue
            records = await self.repo.run_query(
                "MATCH (n) "
                "WHERE head(labels(n)) = $label "
                "RETURN n.name AS name, keys(n) AS props "
                "LIMIT 100",
                {"label": label_name},
            )
            for r in records:
                for prop in r["props"]:
                    violations.extend(validate_property(label_name, prop, None))
        return violations

    async def _audit_relationships(self) -> list[Violation]:
        records = await self.repo.run_query(
            "MATCH (src)-[r]->(tgt) "
            "RETURN type(r) AS rel_type, head(labels(src)) AS src_label, head(labels(tgt)) AS tgt_label "
            "LIMIT 500"
        )
        violations: list[Violation] = []
        seen: set[tuple[str, str, str]] = set()
        for r in records:
            key = (r["rel_type"], r["src_label"], r["tgt_label"])
            if key in seen:
                continue
            seen.add(key)
            violations.extend(
                validate_relationship(r["rel_type"], r["src_label"], r["tgt_label"])
            )
        return violations

    async def _audit_inheritance(self) -> list[Violation]:
        records = await self.repo.run_query(
            "MATCH (child)-[r:INHERITS]->(parent) "
            "RETURN head(labels(child)) AS child_label, head(labels(parent)) AS parent_label "
            "LIMIT 100"
        )
        violations: list[Violation] = []
        for r in records:
            violations.extend(
                validate_inheritance(r["child_label"], r["parent_label"])
            )
        return violations

    async def _audit_cardinality(self) -> list[Violation]:
        violations: list[Violation] = []
        for label_name in NODE_LABELS:
            if label_name in ABSTRACT_LABELS:
                continue
            mandatory = _get_mandatory_edges(label_name)
            if not mandatory:
                continue
            records = await self.repo.run_query(
                "MATCH (n) "
                "WHERE head(labels(n)) = $label "
                "OPTIONAL MATCH (n)-[r]->() "
                "RETURN n, collect(DISTINCT type(r)) AS edge_types "
                "LIMIT 200",
                {"label": label_name},
            )
            for r in records:
                edge_types = set(r["edge_types"])
                for req in mandatory:
                    if req.type not in edge_types:
                        node_name = r["n"].get("name") or r["n"].get("identifier") or "?"
                        violations.append(
                            Violation(
                                code="CARDINALITY_VIOLATION",
                                detail=(
                                    f"Node '{label_name}' ({node_name}) lacks mandatory "
                                    f"'{req.type}' -> {req.target}"
                                ),
                            )
                        )
        return violations
