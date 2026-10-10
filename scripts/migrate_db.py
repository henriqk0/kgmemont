"""Apply Neo4j schema constraints and seeds without booting the app.

Used by `make migrate`. Requires a running Neo4j and credentials
available via ``.env`` or environment variables (see ``.env.example``).
"""

import asyncio
import sys

from app.core.config import settings
from app.core.database import close_database, connect_database
from app.repositories.migrations import run_migrations


async def _main() -> None:
    await connect_database()
    try:
        await run_migrations()
    finally:
        await close_database()


if __name__ == "__main__":
    if not settings.neo4j_password:
        print(
            "no Neo4j password configured — create .env from .env.example "
            "or export NEO4J_PASSWORD, then run make migrate again",
            file=sys.stderr,
        )
        sys.exit(1)
    try:
        asyncio.run(_main())
    except Exception as exc:  # keep the CLI entry point user-friendly
        message = f"migration failed: {exc}"
        if "Unauthorized" in str(exc):
            message += " (check NEO4J_USER and NEO4J_PASSWORD)"
        print(message, file=sys.stderr)
        sys.exit(1)
