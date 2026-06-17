"""Neo4j driver lifecycle management."""

from __future__ import annotations

import logging

from neo4j import AsyncDriver, AsyncGraphDatabase

from app.core.config import settings

logger = logging.getLogger(__name__)

_driver: AsyncDriver | None = None


async def connect_database() -> AsyncDriver:
    global _driver
    _driver = AsyncGraphDatabase.driver(
        settings.neo4j_uri,
        auth=(settings.neo4j_user, settings.neo4j_password),
    )
    await _driver.verify_connectivity()
    logger.info("Neo4j connected at %s", settings.neo4j_uri)
    return _driver


async def close_database() -> None:
    global _driver
    if _driver:
        await _driver.close()
        _driver = None
        logger.info("Neo4j disconnected")


def get_driver() -> AsyncDriver:
    if _driver is None:
        raise RuntimeError("Neo4j not connected. Call connect_database() first.")
    return _driver
