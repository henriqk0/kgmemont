"""Tests for the ingestion service pipeline (v2 contract).

Covers the ordered pipeline, action-label mapping, traceability edges,
tolerant diacritic resolution, and warning collection.
"""

from __future__ import annotations

import json
import pathlib
from collections.abc import Awaitable, Callable
from typing import Any

import pytest

from app.schemas.ingestion import (
    ClassAttributeSchema,
    ClassModelsSchema,
    ClassSchema,
    DomainNarrativeSchema,
    NarrativeModelsSchema,
    RequirementModelsSchema,
    RexPayload,
    UseCaseModelsSchema,
)
from app.services.ingestion_service import IngestionService

_EXAMPLE_PATH = pathlib.Path("rex-ingestion-example.json")


class FakeRepo:
    """Records every repository call made by the service."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []

    def __getattr__(self, name: str) -> Callable[..., Awaitable[None]]:
        async def _record(*args: Any, **kwargs: Any) -> None:
            self.calls.append((name, args, kwargs))

        return _record

    def count(self, method: str) -> int:
        return sum(1 for name, _args, _kwargs in self.calls if name == method)


def example_payload() -> RexPayload:
    raw = json.loads(_EXAMPLE_PATH.read_text())
    return RexPayload.model_validate(raw)


@pytest.fixture
def repo() -> FakeRepo:
    return FakeRepo()


@pytest.fixture
def payload() -> RexPayload:
    return example_payload()


class TestPipeline:
    @pytest.mark.asyncio
    async def test_report_echoes_the_caller_job_id(
        self, repo: FakeRepo, payload: RexPayload
    ) -> None:
        service = IngestionService(repo=repo)  # type: ignore[arg-type]

        report = await service.ingest(payload, job_id="job-42")

        assert report["job_id"] == "job-42"

    @pytest.mark.asyncio
    async def test_report_generates_a_job_id_when_called_standalone(
        self, repo: FakeRepo, payload: RexPayload
    ) -> None:
        service = IngestionService(repo=repo)  # type: ignore[arg-type]

        report = await service.ingest(payload)

        assert isinstance(report["job_id"], str)
        assert report["job_id"]

    @pytest.mark.asyncio
    async def test_completes_on_canonical_example(
        self, repo: FakeRepo, payload: RexPayload
    ) -> None:
        service = IngestionService(repo=repo)  # type: ignore[arg-type]
        report = await service.ingest(payload)

        assert report["status"] == "completed"
        assert report["violations"] == []
        nodes = report["nodes_created"]
        assert nodes["Class"] == 6
        assert nodes["DomainNarrative"] == 1
        assert nodes["FunctionalRequirement"] == 10
        assert nodes["BusinessRule"] == 3
        assert nodes["Event"] == 7
        assert nodes["Step"] == 32
        assert nodes["Actor"] == 3
        assert nodes["Relation"] == 5
        assert nodes["RelationClassReference"] == 10
        assert nodes["Enum"] == 3
        assert nodes["ClassAttribute"] == 23
        assert nodes["UseCase"] == 4

    @pytest.mark.asyncio
    async def test_domain_narrative_and_requirements_merged(
        self, repo: FakeRepo, payload: RexPayload
    ) -> None:
        service = IngestionService(repo=repo)  # type: ignore[arg-type]
        await service.ingest(payload)

        narrative = payload.narrative_models.domain_narrative.narrative
        assert ("merge_domain_narrative", (narrative,), {}) in repo.calls

        fr_count = len(payload.requirement_models.functional_requirements)
        assert repo.count("merge_functional_requirement") == fr_count
        assert repo.count("merge_business_rule") == len(payload.requirement_models.business_rules)

        dep_total = sum(
            len(fr.depends_on_requirements_codes)
            for fr in payload.requirement_models.functional_requirements
        )
        app_total = sum(
            len(fr.apply_business_rules_codes)
            for fr in payload.requirement_models.functional_requirements
        )
        assert repo.count("link_depends_on") == dep_total
        assert repo.count("link_applies") == app_total
        assert dep_total > 0
        assert app_total > 0

        # BusinessRule nodes must exist before APPLIES edges are created —
        # the linker MATCHes the BR node, so merge must happen first.
        br_merged_at = [
            i for i, (name, _a, _k) in enumerate(repo.calls) if name == "merge_business_rule"
        ]
        applies_linked_at = [
            i for i, (name, _a, _k) in enumerate(repo.calls) if name == "link_applies"
        ]
        assert br_merged_at and applies_linked_at
        assert max(br_merged_at) < min(applies_linked_at)
        assert repo.calls[br_merged_at[0]][1][0] == "BR001"

    @pytest.mark.asyncio
    async def test_requirements_merged_before_dependency_links(
        self, repo: FakeRepo, payload: RexPayload
    ) -> None:
        """FR nodes must all exist before DEPENDS_ON/APPLIES links are created.

        The linkers MATCH the target FR node by code; on a cold start a
        forward reference to a not-yet-merged FR silently drops the edge
        (only healed by a second run). This guards the same bug class the
        NEXT_STEP two-pass fix addresses.
        """
        service = IngestionService(repo=repo)  # type: ignore[arg-type]
        await service.ingest(payload)

        fr_merged_at = [
            i
            for i, (name, _a, _k) in enumerate(repo.calls)
            if name == "merge_functional_requirement"
        ]
        depends_linked_at = [
            i for i, (name, _a, _k) in enumerate(repo.calls) if name == "link_depends_on"
        ]
        applies_linked_at = [
            i for i, (name, _a, _k) in enumerate(repo.calls) if name == "link_applies"
        ]
        assert fr_merged_at and depends_linked_at and applies_linked_at
        assert max(fr_merged_at) < min(depends_linked_at)
        assert max(fr_merged_at) < min(applies_linked_at)

    @pytest.mark.asyncio
    async def test_events_actor_triggers_and_satisfies(
        self, repo: FakeRepo, payload: RexPayload
    ) -> None:
        service = IngestionService(repo=repo)  # type: ignore[arg-type]
        await service.ingest(payload)

        assert repo.count("merge_event") == 7

        trigger_total = sum(
            len(ev.actor_name) for uc in payload.usecase_models.usecases for ev in uc.usecase_events
        )
        assert repo.count("link_actor_to_event") == trigger_total
        # Actors involved in events are keyed by name (with diacritics, verbatim).
        assert ("link_actor_to_event", ("Usuário", "Visualizar Acervo Completo"), {}) in repo.calls

        satisfied_total = sum(
            len(ev.functional_requirements_codes)
            for uc in payload.usecase_models.usecases
            for ev in uc.usecase_events
        )
        assert repo.count("link_satisfies") == satisfied_total

    @pytest.mark.asyncio
    async def test_steps_action_labels_and_sequencing(
        self, repo: FakeRepo, payload: RexPayload
    ) -> None:
        service = IngestionService(repo=repo)  # type: ignore[arg-type]
        await service.ingest(payload)

        step_calls = [
            (name, args, kwargs)
            for name, args, kwargs in repo.calls
            if name == "merge_step"
        ]
        assert len(step_calls) == 32

        labels = {args[3] for _, args, _kwargs in step_calls}
        # read/create/update/delete/input/output/math are typed; uncategorized are Decision
        assert "Read" in labels
        assert "Create" in labels
        assert "Update" in labels
        assert "Decision" in labels
        assert "Action" in labels

        # step_code is unique per event — the graph key embeds the event name
        first_code = step_calls[0][1][0]
        assert ":" in first_code
        assert step_calls[0][1][1].startswith("S")

        # every step is attached to an event and terminal/branch links are materialized
        assert repo.count("link_event_to_step") == 32
        assert repo.count("link_next_step") > 0

        # NEXT_STEP must be linked only after every Step node exists — forward
        # references point at steps merged later in the same event.
        merge_at = [
            i for i, (name, _a, _k) in enumerate(repo.calls) if name == "merge_step"
        ]
        link_at = [
            i for i, (name, _a, _k) in enumerate(repo.calls) if name == "link_next_step"
        ]
        assert merge_at and link_at
        assert max(merge_at) < min(link_at)

    @pytest.mark.asyncio
    async def test_next_step_counts(self, repo: FakeRepo, payload: RexPayload) -> None:
        service = IngestionService(repo=repo)  # type: ignore[arg-type]
        await service.ingest(payload)

        expected_next = 0
        for uc in payload.usecase_models.usecases:
            for ev in uc.usecase_events:
                for step in ev.event_steps:
                    if step.next_step is not None:
                        expected_next += 1
                    else:
                        expected_next += len(step.next_steps or [])
        assert repo.count("link_next_step") == expected_next
        assert expected_next == 27

    @pytest.mark.asyncio
    async def test_diacritics_resolved_for_target_edges(
        self, repo: FakeRepo, payload: RexPayload
    ) -> None:
        service = IngestionService(repo=repo)  # type: ignore[arg-type]
        await service.ingest(payload)

        # "Usuário" and "Empréstimo" in step targets resolve to declared classes
        # "Usuario"/"Emprestimo"
        target_class = {
            args[1] for name, args, _kwargs in repo.calls if name == "link_target_class"
        }
        assert "Usuario" in target_class
        assert "Emprestimo" in target_class
        assert "Usuário" not in target_class

        # TARGETS_ATTRIBUTE carries the resolved owner + attribute names
        target_attr = {
            (args[1], args[2])
            for name, args, _kwargs in repo.calls
            if name == "link_target_attribute"
        }
        assert ("Usuario", "id") in target_attr
        assert ("Emprestimo", "status") in target_attr

    @pytest.mark.asyncio
    async def test_pseudo_attribute_references_become_warnings(
        self, repo: FakeRepo, payload: RexPayload
    ) -> None:
        service = IngestionService(repo=repo)  # type: ignore[arg-type]
        report = await service.ingest(payload)

        warnings = report["warnings"]
        codes = {w["code"] for w in warnings}
        assert "UNKNOWN_ATTRIBUTE_REFERENCE" in codes
        details = " ".join(w["detail"] for w in warnings)
        assert "livro" in details
        assert "multa" in details

    @pytest.mark.asyncio
    async def test_repo_failure_raises_repository_error(
        self, repo: FakeRepo, payload: RexPayload
    ) -> None:
        from app.core.exceptions import RepositoryError

        def boom(*_args: Any, **_kwargs: Any) -> Awaitable[None]:
            async def _fail() -> None:
                raise RuntimeError("connection lost")

            return _fail()

        repo.merge_class_node = boom  # type: ignore[method-assign]
        service = IngestionService(repo=repo)  # type: ignore[arg-type]
        with pytest.raises(RepositoryError):
            await service.ingest(payload)


class TestOntologyValidation:
    @pytest.mark.asyncio
    async def test_unresolvable_attr_type_fails(self, repo: FakeRepo) -> None:
        payload = RexPayload.model_construct(
            narrative_models=NarrativeModelsSchema.model_construct(
                domain_narrative=DomainNarrativeSchema.model_construct(narrative="x")
            ),
            requirement_models=RequirementModelsSchema.model_construct(),
            class_models=ClassModelsSchema.model_construct(
                classes=[
                    ClassSchema.model_construct(
                        name="X",
                        stereotype="entity",
                        class_attributes=[
                            ClassAttributeSchema.model_construct(
                                name="a", attr_type="mystery", is_multiple=False
                            )
                        ],
                    )
                ]
            ),
            usecase_models=UseCaseModelsSchema.model_construct(),
            actors=[],
        )
        service = IngestionService(repo=repo)  # type: ignore[arg-type]
        report = await service.ingest(payload)

        assert report["status"] == "failed"
        codes = {v["code"] for v in report["violations"]}
        assert "INVALID_PROPERTY" in codes
        assert report["nodes_created"]["Class"] == 0
