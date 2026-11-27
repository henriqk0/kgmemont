"""Ontology query repository — read-only evidence queries for the query endpoint.

Only reads from Neo4j; never mutates the graph. Every query is parameterized
and the (label, key) pairs below are the only interpolated tokens (whitelisted
constants from the ontology registry).
"""

from __future__ import annotations

from typing import Any

from app.repositories.base import BaseRepository

#: (label, key property) pairs that natural-language token matching targets.
QUERYABLE_LABELS: list[tuple[str, str]] = [
    ("Class", "name"),
    ("Enum", "name"),
    ("ClassAttribute", "name"),
    ("Relation", "identifier"),
    ("UseCase", "name"),
    ("Actor", "name"),
    ("Event", "name"),
    ("Step", "code"),
    ("FunctionalRequirement", "code"),
    ("BusinessRule", "code"),
    ("DomainNarrative", "name"),
]

#: Labels the platform writes for its own bookkeeping. They are not ontology
#: entities, so they must not leak into the LLM's schema context.
NON_ONTOLOGY_LABELS: frozenset[str] = frozenset({"IngestJob"})


class QueryRepository(BaseRepository):
    """Evidence gathering: instance resolution, entity context, schema summary."""

    async def find_instances(self, tokens: list[str]) -> list[dict[str, Any]]:
        """Resolve question tokens to concrete graph instances.

        Returns one dict per match: ``label``, ``key_prop``, ``key_value``,
        ``properties``. Tokens are normalized (lowered, deduped) and compared
        against each queryable label's key property.
        """
        normalized = list(dict.fromkeys(t.lower().strip() for t in tokens if t.strip()))
        if not normalized:
            return []

        matches: list[dict[str, Any]] = []
        for label, key in QUERYABLE_LABELS:
            records = await self.run_query(
                f"MATCH (n:`{label}`) "
                f"WHERE toLower(coalesce(n.`{key}`, '')) IN $tokens "
                f"OR any(t IN $tokens WHERE toLower(coalesce(n.`{key}`, '')) CONTAINS t) "
                f"RETURN n.`{key}` AS key_value, n AS node",
                {"tokens": normalized},
            )
            for rec in records:
                matches.append(
                    {
                        "label": label,
                        "key_prop": key,
                        "key_value": rec["key_value"],
                        "properties": dict(rec["node"]),
                    }
                )
        return matches

    async def get_entity_context(
        self, label: str, key_value: str
    ) -> dict[str, Any]:
        """Return a node plus its first-degree edges (outgoing + incoming).

        Edge entries carry ``rel_type``, the endpoint label, the endpoint key
        (via ``code``/``name``/``identifier``), and the relationship properties.
        """
        key = dict(QUERYABLE_LABELS).get(label, "name")

        outgoing_records = await self.run_query(
            f"MATCH (n:`{label}` {{{key}: $key_value}}) "
            "OPTIONAL MATCH (n)-[r]->(t) "
            "RETURN type(r) AS rel_type, head(labels(t)) AS target_label, "
            "       coalesce(t.code, t.name, t.identifier) AS target_key, "
            "       properties(r) AS rel_props",
            {"key_value": key_value},
        )
        incoming_records = await self.run_query(
            f"MATCH (n:`{label}` {{{key}: $key_value}}) "
            "OPTIONAL MATCH (s)-[r]->(n) "
            "RETURN type(r) AS rel_type, head(labels(s)) AS source_label, "
            "       coalesce(s.code, s.name, s.identifier) AS source_key, "
            "       properties(r) AS rel_props",
            {"key_value": key_value},
        )

        def _edges(records: list[dict[str, Any]], direction: str) -> list[dict[str, Any]]:
            return [
                {
                    "type": rec["rel_type"],
                    "direction": direction,
                    "endpoint_label": rec.get("target_label") or rec.get("source_label"),
                    "endpoint_key": rec.get("target_key") or rec.get("source_key"),
                    "properties": rec["rel_props"] or {},
                }
                for rec in records
                if rec["rel_type"] is not None
            ]

        return {
            "label": label,
            "key_value": key_value,
            "key_prop": key,
            "outgoing": _edges(outgoing_records, "out"),
            "incoming": _edges(incoming_records, "in"),
        }

    async def get_schema_summary(self) -> dict[str, Any]:
        """Live schema: label names, relationship type names, and per-label counts."""
        label_records = await self.run_query(
            "CALL db.labels() YIELD label RETURN label ORDER BY label"
        )
        rel_records = await self.run_query(
            "CALL db.relationshipTypes() YIELD relationshipType "
            "RETURN relationshipType ORDER BY relationshipType"
        )
        count_records = await self.run_query(
            "MATCH (n) RETURN labels(n)[0] AS label, count(*) AS c ORDER BY label"
        )
        return {
            "labels": [
                r["label"] for r in label_records if r["label"] not in NON_ONTOLOGY_LABELS
            ],
            "rel_types": [r["relationshipType"] for r in rel_records],
            "label_counts": {
                r["label"]: r["c"]
                for r in count_records
                if r["label"] not in NON_ONTOLOGY_LABELS
            },
        }
