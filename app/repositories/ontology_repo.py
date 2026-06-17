"""Ontology repository — reads schema and constraints from Neo4j."""

from __future__ import annotations

from app.repositories.base import BaseRepository


class OntologyRepository(BaseRepository):
    """Reads ontology metadata from a live Neo4j database."""

    async def get_schema_labels(self) -> list[str]:
        records = await self.run_query("CALL db.labels() YIELD label RETURN label ORDER BY label")
        return [r["label"] for r in records]

    async def get_relationship_types(self) -> list[str]:
        records = await self.run_query(
            "CALL db.relationshipTypes() YIELD relationshipType RETURN relationshipType ORDER BY relationshipType"
        )
        return [r["relationshipType"] for r in records]

    async def get_schema_visualization(self) -> dict:
        records = await self.run_query(
            "CALL db.schema.visualization() YIELD nodes, relationships RETURN nodes, relationships"
        )
        return dict(records[0]) if records else {"nodes": [], "relationships": []}

    async def ontology_excerpt(self) -> str:
        """Generate an ontology excerpt for LLM prompt injection."""
        labels = await self.get_schema_labels()
        rels = await self.get_relationship_types()
        lines = [
            "## Graph Ontology",
            "",
            "### Node Labels",
            ", ".join(sorted(labels)) if labels else "(empty graph)",
            "",
            "### Relationship Types",
            ", ".join(sorted(rels)) if rels else "(empty graph)",
        ]
        return "\n".join(lines)
