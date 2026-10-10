"""FastAPI application entrypoint."""

from __future__ import annotations

import logging
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import TypeVar

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.routes import router
from app.core.config import settings
from app.core.database import close_database, connect_database
from app.core.exceptions import (
    IngestionValidationError,
    LLMError,
    OntologyViolationError,
    RepositoryError,
)
from app.repositories.migrations import run_migrations

logger = logging.getLogger(__name__)

_neo4j_available = False

ExceptionT = TypeVar("ExceptionT", bound=Exception)


def _exception_handler(
    status_code: int, error_type: type[ExceptionT]
) -> Callable[[Request, ExceptionT], Awaitable[JSONResponse]]:
    async def handler(request: Request, exc: ExceptionT) -> JSONResponse:
        return JSONResponse(status_code=status_code, content={"detail": str(exc)})

    return handler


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

origins = [
    origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=origins != ["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_exception_handler(
    IngestionValidationError, _exception_handler(422, IngestionValidationError)
)
app.add_exception_handler(
    OntologyViolationError, _exception_handler(409, OntologyViolationError)
)
app.add_exception_handler(RepositoryError, _exception_handler(503, RepositoryError))
app.add_exception_handler(LLMError, _exception_handler(502, LLMError))

app.include_router(router, prefix="/api/v1")


@app.get("/health")
async def health() -> dict[str, str | bool]:
    return {
        "status": "ok" if _neo4j_available else "degraded",
        "neo4j": _neo4j_available,
        "version": "0.1.0",
    }
