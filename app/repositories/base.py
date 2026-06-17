"""Base repository with shared Neo4j driver access."""

from __future__ import annotations

from neo4j import AsyncDriver

from app.core.database import get_driver


class BaseRepository:
    """Base class for all Neo4j repositories.

    Subclasses inherit the driver access and common query helpers.
    """

    def __init__(self, driver: AsyncDriver | None = None) -> None:
        self._driver = driver or get_driver()

    async def run_query(self, query: str, parameters: dict | None = None) -> list[dict]:
        """Execute a parameterized Cypher query and return records as dicts."""
        async with self._driver.session() as session:
            result = await session.run(query, parameters or {})
            records = []
            async for record in result:
                records.append(dict(record))
            return records

    async def run_query_single(self, query: str, parameters: dict | None = None) -> dict | None:
        """Execute a query and return a single record or None."""
        async with self._driver.session() as session:
            result = await session.run(query, parameters or {})
            record = await result.single()
            return dict(record) if record else None
