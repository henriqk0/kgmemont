"""FastAPI application entrypoint."""

from __future__ import annotations

import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.routes import router
from app.core.database import close_database, connect_database
from app.repositories.migrations import run_migrations

logger = logging.getLogger(__name__)

_neo4j_available = False


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    global _neo4j_available
    try:
        await connect_database()
        _neo4j_available = True
        await run_migrations()
        logger.info("Neo4j connected and migrations applied")
    except Exception as exc:
        _neo4j_available = False
        logger.warning("Neo4j unavailable — starting in degraded mode: %s", exc)
    yield
    if _neo4j_available:
        await close_database()


app = FastAPI(
    title="KG Engineering Assistant",
    description="Backend AI platform leveraging Neo4j knowledge graph for architecture review and code generation",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router, prefix="/api/v1")


@app.get("/health")
async def health() -> dict[str, str | bool]:
    return {
        "status": "ok" if _neo4j_available else "degraded",
        "neo4j": _neo4j_available,
        "version": "0.1.0",
    }
