"""Tests for the ontology-query service (detect -> guard -> evidence -> LLM)."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, patch

import pytest

from app.core.exceptions import LLMError
from app.services.ontology_query_service import (
    OntologyQueryService,
    QueryResult,
    is_hypothetical,
    tokenize,
)


def _empty_context(label: str, key_value: str) -> dict[str, Any]:
    return {
        "label": label,
        "key_value": key_value,
        "properties": {key_value.lower(): key_value},
        "outgoing": [],
        "incoming": [],
    }


class FakeQueryRepo:
    """Deterministic stand-in for QueryRepository."""

    def __init__(self, instances: list[dict] | None = None, contexts: dict | None = None) -> None:
        self.instances = instances or []
        self.contexts = contexts or {}
        self.summary = {
            "labels": ["Class"],
            "rel_types": ["BELONGS_TO"],
            "label_counts": {"Class": 1},
        }
        self.calls: list[str] = []

    async def find_instances(self, tokens: list[str]) -> list[dict]:
        self.calls.append("find_instances")
        return self.instances

    async def get_entity_context(self, label: str, key_value: str) -> dict[str, Any]:
        self.calls.append(f"get_entity_context:{label}:{key_value}")
        return self.contexts.get((label, key_value), _empty_context(label, key_value))

    async def get_schema_summary(self) -> dict[str, Any]:
        self.calls.append("get_schema_summary")
        return self.summary


@pytest.fixture
def service() -> OntologyQueryService:
    return OntologyQueryService(repo=FakeQueryRepo())  # type: ignore[arg-type]


# -- Pure detection helpers -------------------------------------------------


class TestTokenize:
    @pytest.mark.parametrize(
        ("question", "expected"),
        [
            ("What would be affected if class Livro were removed?", ["livro"]),
            ("which FR001 depends on what?", ["fr001"]),
            ("Tell me about 'Visualizar Acervo Completo'", ["visualizar acervo completo"]),
            ("does the class Usuario exist?", ["usuario"]),
        ],
    )
    def test_tokenize(self, question: str, expected: list[str]) -> None:
        assert tokenize(question) == expected


class TestHypotheticalDetection:
    @pytest.mark.parametrize(
        "question",
        [
            "What if I added class T that must be specified for every Livro?",
            "Suppose we introduce a new attribute for Livro.",
            "If I insert class T, one T can be in many Livro.",
        ],
    )
    def test_marks_hypothetical(self, question: str) -> None:
        assert is_hypothetical(question)

    @pytest.mark.parametrize(
        "question",
        [
            "What would be affected if class Livro were removed?",
            "Which events reference FR003?",
            "Does class Livro exist?",
        ],
    )
    def test_non_hypothetical(self, question: str) -> None:
        assert not is_hypothetical(question)


# -- Orchestration -----------------------------------------------------------


class TestQueryService:
    @pytest.mark.asyncio
    async def test_out_of_scope_question_never_calls_llm(
        self, service: OntologyQueryService
    ) -> None:
        with patch("app.services.ontology_query_service.complete", new=AsyncMock()) as complete:
            result = await service.answer("What is the best pizza topping?", include_cypher=False)

        assert type(result) is QueryResult
        assert result.status == "out_of_scope"
        assert result.question_type == "UNRECOGNIZED"
        assert result.subject is None
        assert "does not relate" in result.answer.lower()
        complete.assert_not_awaited()
        assert "find_instances" in service.repo.calls  # type: ignore[attr-defined]

    @pytest.mark.asyncio
    async def test_existence_question_with_entity_calls_llm_with_context(
        self, service: OntologyQueryService
    ) -> None:
        instance = {
            "label": "Class",
            "key_prop": "name",
            "key_value": "Livro",
            "properties": {"name": "Livro"},
        }
        service.repo = FakeQueryRepo(
            instances=[instance],
            contexts={("Class", "Livro"): _empty_context("Class", "Livro")},
        )  # type: ignore[assignment]
        with patch(
            "app.services.ontology_query_service.complete",
            new=AsyncMock(return_value="# Answer\n\nGrounded result."),
        ) as complete:
            result = await service.answer("Does class Livro exist?", include_cypher=False)

        assert result.status == "answered"
        assert result.subject == "Class:Livro"
        complete.assert_awaited_once()
        user_prompt = complete.call_args.kwargs["user_prompt"]
        assert "Livro" in user_prompt
        assert ("Class", "Livro") in service.repo.contexts  # type: ignore[attr-defined]

    @pytest.mark.asyncio
    async def test_removal_phrasing_classified_as_removal_impact(
        self, service: OntologyQueryService
    ) -> None:
        instance = {
            "label": "Class",
            "key_prop": "name",
            "key_value": "Livro",
            "properties": {"name": "Livro"},
        }
        service.repo = FakeQueryRepo(instances=[instance])  # type: ignore[assignment]
        with patch(
            "app.services.ontology_query_service.complete",
            new=AsyncMock(return_value="# Impact"),
        ):
            result = await service.answer(
                "What would be affected if class Livro were removed?", include_cypher=False
            )

        assert result.status == "answered"
        assert result.question_type == "REMOVAL_IMPACT"
        assert "get_entity_context:Class:Livro" in service.repo.calls  # type: ignore[attr-defined]

    @pytest.mark.asyncio
    async def test_hypothetical_question_gathers_anchor_context(
        self, service: OntologyQueryService
    ) -> None:
        instance = {
            "label": "Class",
            "key_prop": "name",
            "key_value": "Livro",
            "properties": {"name": "Livro"},
        }
        service.repo = FakeQueryRepo(instances=[instance])  # type: ignore[assignment]
        with patch(
            "app.services.ontology_query_service.complete",
            new=AsyncMock(return_value="# Modeling"),
        ) as complete:
            result = await service.answer(
                "What if I added class T that must be specified for every Livro?",
                include_cypher=False,
            )

        assert result.status == "answered"
        assert result.question_type == "HYPOTHETICAL"
        assert "get_entity_context:Class:Livro" in service.repo.calls  # type: ignore[attr-defined]
        assert "Livro" in complete.call_args.kwargs["user_prompt"]

    @pytest.mark.asyncio
    async def test_include_cypher_flag_reaches_prompt(
        self, service: OntologyQueryService
    ) -> None:
        instance = {
            "label": "Class",
            "key_prop": "name",
            "key_value": "Livro",
            "properties": {"name": "Livro"},
        }
        service.repo = FakeQueryRepo(instances=[instance])  # type: ignore[assignment]

        with patch(
            "app.services.ontology_query_service.complete",
            new=AsyncMock(return_value="# Insert"),
        ) as complete:
            await service.answer("What is the best way to insert class Livro?", include_cypher=True)
            assert "INCLUDE_CYPHER=1" in complete.call_args.kwargs["user_prompt"]

            await service.answer(
                "What is the best way to insert class Livro?", include_cypher=False
            )
            assert "INCLUDE_CYPHER=0" in complete.call_args.kwargs["user_prompt"]

    @pytest.mark.asyncio
    async def test_ontology_term_without_instance_is_in_scope(
        self, service: OntologyQueryService
    ) -> None:
        with patch(
            "app.services.ontology_query_service.complete",
            new=AsyncMock(return_value="# Schema"),
        ) as complete:
            result = await service.answer("Does class Livro exist?", include_cypher=False)

        assert result.status == "answered"
        assert "get_schema_summary" in service.repo.calls  # type: ignore[attr-defined]
        complete.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_llm_failure_returns_error_status_no_fabrication(
        self, service: OntologyQueryService
    ) -> None:
        instance = {
            "label": "Class",
            "key_prop": "name",
            "key_value": "Livro",
            "properties": {"name": "Livro"},
        }
        service.repo = FakeQueryRepo(instances=[instance])  # type: ignore[assignment]
        with patch(
            "app.services.ontology_query_service.complete",
            new=AsyncMock(side_effect=LLMError("openrouter down")),
        ):
            result = await service.answer("Does class Livro exist?", include_cypher=False)

        assert result.status == "error"
        assert "openrouter down" in result.answer
        assert "could not" in result.answer.lower()
