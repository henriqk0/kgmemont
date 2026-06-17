"""Database migrations for ontology schema constraints."""

from __future__ import annotations

from app.core.database import get_driver


async def run_migrations() -> None:
    """Create all ontology constraints in Neo4j."""
    driver = get_driver()
    constraints = [
        "CREATE CONSTRAINT IF NOT EXISTS FOR (c:Class) REQUIRE c.name IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (e:Enum) REQUIRE e.name IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (a:ClassAttribute) REQUIRE a.name IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (m:ClassMask) REQUIRE m.name IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (uc:UseCase) REQUIRE uc.identifier IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (ac:Actor) REQUIRE ac.identifier IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (ev:Event) REQUIRE ev.identifier IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (s:Step) REQUIRE s.description IS NOT NULL",
    ]
    seeds = [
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
