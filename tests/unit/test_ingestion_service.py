"""Tests for the rex ingestion service mapping (new REX pattern)."""

from __future__ import annotations

import pytest

from app.services.ingestion_service import IngestionService


class FakeRepo:
    """Records IngestionRepository method calls for assertions."""

    def __init__(self) -> None:
        self.calls: list[tuple] = []

    async def merge_class_node(self, name: str) -> None:
        self.calls.append(("merge_class_node", name))

    async def merge_enum_node(self, name: str) -> None:
        self.calls.append(("merge_enum_node", name))

    async def merge_class_mask_node(self, name: str) -> None:
        self.calls.append(("merge_class_mask_node", name))

    async def merge_primitive_type_node(self, name: str) -> None:
        self.calls.append(("merge_primitive_type_node", name))

    async def merge_inherits(
        self, child_name: str, child_label: str, parent_label: str, parent_name: str | None = None
    ) -> None:
        self.calls.append(("merge_inherits", child_name, child_label, parent_label, parent_name))

    async def merge_class_attribute(
        self, attr_name: str, class_name: str, class_label: str
    ) -> None:
        self.calls.append(("merge_class_attribute", attr_name, class_name, class_label))

    async def merge_valued_by(self, attr_name: str, type_name: str, type_label: str) -> None:
        self.calls.append(("merge_valued_by", attr_name, type_name, type_label))

    async def merge_relation_and_references(self, assoc: object) -> None:
        self.calls.append(("merge_relation_and_references", assoc))

    async def merge_use_case(self, identifier: str, name: str) -> None:
        self.calls.append(("merge_use_case", identifier, name))

    async def merge_actor(self, identifier: str, name: str, description: str) -> None:
        self.calls.append(("merge_actor", identifier, name, description))

    async def merge_event(self, identifier: str, name: str) -> None:
        self.calls.append(("merge_event", identifier, name))

    async def link_use_case_to_event(self, uc_identifier: str, event_identifier: str) -> None:
        self.calls.append(("link_use_case_to_event", uc_identifier, event_identifier))

    async def link_actor_to_event(self, actor_identifier: str, event_identifier: str) -> None:
        self.calls.append(("link_actor_to_event", actor_identifier, event_identifier))

    async def merge_event_step(
        self,
        step_code: str,
        description: str,
        category: str | None,
        class_name: str | None,
        next_step: str | None,
    ) -> None:
        self.calls.append(
            ("merge_event_step", step_code, description, category, class_name, next_step)
        )

    async def link_event_to_step(
        self, event_identifier: str, step_code: str, description: str
    ) -> None:
        self.calls.append(("link_event_to_step", event_identifier, step_code, description))


def _build_service() -> tuple[IngestionService, FakeRepo]:
    repo = FakeRepo()
    return IngestionService(repo=repo), repo


class TestIngestNewPattern:
    async def test_ingest_completes_with_new_pattern(self, sample_rex_payload_v2: dict) -> None:
        from app.schemas.ingestion import RexPayload

        service, repo = _build_service()
        payload = RexPayload.model_validate(sample_rex_payload_v2)
        report = await service.ingest(payload, mode="sync")

        assert report["status"] == "completed"
        assert report["violations"] == []
        assert report["warnings"] == []

        assert ("merge_class_node", "Usuario") in repo.calls
        assert ("merge_class_node", "Usuario Cadastrado") in repo.calls
        assert ("merge_class_node", "Emprestimo") in repo.calls

        # Inheritance from inheritances[] → Class → Class INHERITS
        assert (
            "merge_inherits",
            "Usuario Cadastrado",
            "Class",
            "Class",
            "Usuario",
        ) in repo.calls

        # float attr_type normalized to Double
        assert ("merge_valued_by", "multa", "Double", "PrimitiveType") in repo.calls
        assert ("merge_valued_by", "nome", "String", "PrimitiveType") in repo.calls

        # UseCase identifier derived from name
        assert ("merge_use_case", "Cadastrar Usuario", "Cadastrar Usuario") in repo.calls

        # Event identifier derived from "<usecase>:<event>"
        assert (
            "merge_event",
            "Cadastrar Usuario:Registrar Novo Usuario",
            "Registrar Novo Usuario",
        ) in repo.calls
        assert (
            "link_use_case_to_event",
            "Cadastrar Usuario",
            "Cadastrar Usuario:Registrar Novo Usuario",
        ) in repo.calls

        # Actor deduplicated by name, identifier = name
        assert ("merge_actor", "Bibliotecário", "Bibliotecário", "Admin.") in repo.calls
        assert ("merge_actor", "Usuário Geral", "Usuário Geral", "Public.") in repo.calls
        assert (
            "link_actor_to_event",
            "Bibliotecário",
            "Cadastrar Usuario:Registrar Novo Usuario",
        ) in repo.calls

        # Steps merged per event_step with props
        assert (
            "merge_event_step",
            "S001",
            "Bibliotecário informa dados.",
            "input",
            None,
            "S002",
        ) in repo.calls
        assert (
            "merge_event_step",
            "S002",
            "Sistema cria o Usuário.",
            "create",
            "Emprestimo",
            None,
        ) in repo.calls
        assert (
            "link_event_to_step",
            "Cadastrar Usuario:Registrar Novo Usuario",
            "S002",
            "Sistema cria o Usuário.",
        ) in repo.calls

    async def test_step_class_name_mismatch_produces_warning(
        self, sample_rex_payload_v2: dict
    ) -> None:
        from app.schemas.ingestion import RexPayload

        data = dict(sample_rex_payload_v2)
        # Step S002 references class "Usuário" which is not declared (accent mismatch)
        data["usecase_models"]["usecases"][0]["usecase_events"][0]["event_steps"][1][
            "class_name"
        ] = "Usuário"

        service, repo = _build_service()
        payload = RexPayload.model_validate(data)
        report = await service.ingest(payload, mode="sync")

        assert report["status"] == "completed"
        assert report["violations"] == []
        codes = [w["code"] for w in report["warnings"]]
        assert "UNDECLARED_STEP_CLASS" in codes

    async def test_unknown_stereotype_rejected(self, sample_rex_payload_v2: dict) -> None:
        from pydantic import ValidationError

        from app.schemas.ingestion import RexPayload

        data = dict(sample_rex_payload_v2)
        data["class_models"]["classes"][0]["stereotype"] = "bogus"
        with pytest.raises(ValidationError):
            RexPayload.model_validate(data)

    async def test_undeclared_attr_type_produces_violation(
        self, sample_rex_payload_v2: dict
    ) -> None:
        from app.schemas.ingestion import RexPayload

        data = dict(sample_rex_payload_v2)
        data["class_models"]["classes"][1]["class_attributes"][0]["attr_type"] = "Mystery"

        service, repo = _build_service()
        payload = RexPayload.model_validate(data)
        report = await service.ingest(payload, mode="sync")

        assert report["status"] == "failed"
        assert report["violations"][0]["code"] == "INVALID_PROPERTY"
        assert repo.calls == []
