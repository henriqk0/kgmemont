"""Unit tests for the ontology-query repository (Cypher construction).

Uses a fake driver/session to capture the exact queries the repository
sends, so evidence-query regressions are caught without a live DB.
"""

from __future__ import annotations

import asyncio
from typing import Any

from app.repositories.query_repo import QUERYABLE_LABELS, QueryRepository


class FakeResult:
    """Empty async-iterable query result (repo parses no records here)."""

    def __aiter__(self) -> FakeResult:
        return self

    async def __anext__(self) -> dict[str, Any]:
        raise StopAsyncIteration


class FakeSession:
    def __init__(self) -> None:
        self.queries: list[tuple[str, dict[str, Any]]] = []

    async def __aenter__(self) -> FakeSession:
        return self

    async def __aexit__(self, *_exc: object) -> bool:
        return False

    async def run(self, query: str, parameters: dict[str, Any] | None = None) -> FakeResult:
        self.queries.append((query, parameters or {}))
        return FakeResult()


class FakeDriver:
    def __init__(self) -> None:
        self._fake_session = FakeSession()

    def session(self) -> FakeSession:
        return self._fake_session


def test_find_instances_issues_one_parameterized_query_per_queryable_label() -> None:
    driver = FakeDriver()
    repo = QueryRepository(driver)  # type: ignore[arg-type]

    asyncio.run(repo.find_instances(["Livro", "FR001"]))

    queries = driver.session().queries
    # One query per queryable (label, key) pair, plus nothing else.
    assert len(queries) == len(QUERYABLE_LABELS)
    for (label, key), (query, params) in zip(QUERYABLE_LABELS, queries, strict=True):
        assert f"MATCH (n:`{label}`)" in query
        assert key in query
        assert "IN $tokens" in query
        assert params["tokens"] == ["livro", "fr001"]
        # No string interpolation of user text into the query.
        assert "Livro" not in query.replace(key, "")


def test_find_instances_normalizes_and_deduplicates_tokens() -> None:
    driver = FakeDriver()
    repo = QueryRepository(driver)  # type: ignore[arg-type]

    asyncio.run(repo.find_instances(["LIVRO", "livro", " Livro "]))

    _, params = driver.session().queries[0]
    assert params["tokens"] == ["livro"]


def test_get_entity_context_queries_outgoing_and_incoming_edges() -> None:
    driver = FakeDriver()
    repo = QueryRepository(driver)  # type: ignore[arg-type]

    asyncio.run(repo.get_entity_context("Class", "Livro"))

    queries = driver.session().queries
    assert len(queries) == 2
    outgoing, incoming = queries[0][0], queries[1][0]
    assert "MATCH (n:`Class`" in outgoing
    assert "name: $key_value" in outgoing
    assert "(n)-[r]->(t)" in outgoing
    assert "(s)-[r]->(n)" in incoming
    assert queries[0][1]["key_value"] == "Livro"


def test_get_schema_summary_queries_db_metadata() -> None:
    driver = FakeDriver()
    repo = QueryRepository(driver)  # type: ignore[arg-type]

    result = asyncio.run(repo.get_schema_summary())

    queries = [q for q, _ in driver.session().queries]
    assert any("db.labels()" in q for q in queries)
    assert any("db.relationshipTypes()" in q for q in queries)
    assert any("RETURN labels(n)[0]" in q for q in queries)
    assert set(result) == {"labels", "rel_types", "label_counts"}


class RowsResult:
    """Async-iterable result over prepared rows."""

    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows
        self._index = 0

    def __aiter__(self) -> RowsResult:
        return self

    async def __anext__(self) -> dict[str, Any]:
        if self._index >= len(self._rows):
            raise StopAsyncIteration
        row = self._rows[self._index]
        self._index += 1
        return row


class RowsSession:
    """Serves canned metadata rows so the schema summary can be asserted."""

    async def __aenter__(self) -> RowsSession:
        return self

    async def __aexit__(self, *_exc: object) -> bool:
        return False

    async def run(self, query: str, parameters: dict[str, Any] | None = None) -> RowsResult:
        if "db.labels()" in query:
            return RowsResult([{"label": "Class"}, {"label": "IngestJob"}])
        if "db.relationshipTypes()" in query:
            return RowsResult([{"relationshipType": "HAS_EVENT"}])
        return RowsResult(
            [{"label": "Class", "c": 3}, {"label": "IngestJob", "c": 1}]
        )


def test_schema_summary_hides_platform_bookkeeping_labels() -> None:
    class RowsDriver:
        def session(self) -> RowsSession:
            return RowsSession()

    repo = QueryRepository(RowsDriver())  # type: ignore[arg-type]

    result = asyncio.run(repo.get_schema_summary())

    # :IngestJob is operational metadata, never ontology evidence for the LLM.
    assert result["labels"] == ["Class"]
    assert result["label_counts"] == {"Class": 3}
    assert result["rel_types"] == ["HAS_EVENT"]
