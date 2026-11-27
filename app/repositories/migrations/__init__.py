"""Database migrations for ontology schema constraints."""

from __future__ import annotations

from app.core.database import get_driver


async def run_migrations() -> None:
    """Create all ontology constraints and seed nodes in Neo4j."""
    driver = get_driver()
    constraints = [
        "CREATE CONSTRAINT IF NOT EXISTS FOR (c:Class) REQUIRE c.name IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (e:Enum) REQUIRE e.name IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (a:ClassAttribute) "
        "REQUIRE (a.owner, a.name) IS NODE KEY",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (m:ClassMask) REQUIRE m.name IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (uc:UseCase) REQUIRE uc.name IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (ac:Actor) REQUIRE ac.name IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (ev:Event) REQUIRE ev.name IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (s:Step) REQUIRE s.code IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (fr:FunctionalRequirement) REQUIRE fr.code IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (br:BusinessRule) REQUIRE br.code IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (r:Relation) REQUIRE r.identifier IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (n:DomainNarrative) REQUIRE n.name IS UNIQUE",
        # Operational metadata (not ontology): one node per ingestion job.
        "CREATE CONSTRAINT IF NOT EXISTS FOR (j:IngestJob) REQUIRE j.job_id IS UNIQUE",
    ]
    seeds = [
        "MERGE (:Type {name: 'Type'})",
        "MERGE (:PrimitiveType {name: 'String'})",
        "MERGE (:PrimitiveType {name: 'Integer'})",
        "MERGE (:PrimitiveType {name: 'Boolean'})",
        "MERGE (:PrimitiveType {name: 'Double'})",
    ]
    async with driver.session() as session:
        for cypher in constraints:
            await session.run(cypher)
        for cypher in seeds:
            await session.run(cypher)
