"""Unit tests for the ingestion repository (Cypher construction).

Uses a fake driver/session to capture the exact queries the repository
sends, so ordering and keying regressions are caught without a live DB.
"""

from __future__ import annotations

import asyncio
from typing import Any

from app.repositories.ingestion_repo import IngestionRepository
from app.schemas.ingestion import AssociationSchema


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


def _build_assoc() -> AssociationSchema:
    return AssociationSchema.model_validate(
        {
            "src": {"class_name": "User", "class_min": 1, "class_max": 1},
            "tgt": {"class_name": "Account", "class_min": 0, "class_max": None},
        }
    )


def test_relation_reference_nodes_are_keyed_per_relation_side() -> None:
    """REFERS_TO must stay 1:1 — each reference belongs to exactly one relation.

    Reference nodes used to be MERGEd on (min, max) alone, so relations with
    identical cardinalities shared one node per side and that node accumulated
    REFERS_TO edges to several classes. The MERGE key must include the owning
    relation, otherwise the registry's 1:1 cardinality is violated.
    """
    driver = FakeDriver()
    repo = IngestionRepository(driver)  # type: ignore[arg-type]

    asyncio.run(repo.merge_relation_and_references(_build_assoc()))

    query, params = driver.session().queries[0]
    assert "MERGE (ref_src:RelationClassReference {identifier: $src_ref_id})" in query
    assert "MERGE (ref_tgt:RelationClassReference {identifier: $tgt_ref_id})" in query
    assert params["src_ref_id"] == "User->Account:src"
    assert params["tgt_ref_id"] == "User->Account:tgt"


def test_relation_reference_nodes_keep_cardinality_properties() -> None:
    """min/max are still written on the reference node (via SET, not MERGE key)."""
    driver = FakeDriver()
    repo = IngestionRepository(driver)  # type: ignore[arg-type]

    asyncio.run(repo.merge_relation_and_references(_build_assoc()))

    query, params = driver.session().queries[0]
    assert "SET ref_src.min = $src_min, ref_src.max = $src_max_str" in query
    assert "SET ref_tgt.min = $tgt_min, ref_tgt.max = $tgt_max_str" in query
    assert params["src_min"] == 1
    assert params["src_max_str"] == "1"
    assert params["tgt_min"] == 0
    assert params["tgt_max_str"] == "*"
