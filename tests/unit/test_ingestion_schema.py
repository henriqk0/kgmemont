"""Tests for the rex ingestion schema (Pydantic validation) — v2 contract.

Mirrors .claude/skills/rex-json-ingestion/SKILL.md Section 2.
"""

from __future__ import annotations

import json
import pathlib

import pytest
from pydantic import ValidationError

from app.schemas.ingestion import (
    AssociationEndpoint,
    ClassAttributeSchema,
    ClassSchema,
    EventStepSchema,
    RexPayload,
    StepCategorySchema,
    normalize_name,
)


class TestNameNormalization:
    def test_strips_ascii_accents(self) -> None:
        assert normalize_name("Usuário") == "Usuario"
        assert normalize_name("Empréstimo") == "Emprestimo"
        assert normalize_name("  Sistema  ") == "Sistema"


class TestClassAttributeSchema:
    def test_valid_attribute(self) -> None:
        attr = ClassAttributeSchema(name="email", attr_type="String", is_multiple=False)
        assert attr.name == "email"

    def test_empty_name_raises(self) -> None:
        with pytest.raises(ValidationError):
            ClassAttributeSchema(name="", attr_type="String", is_multiple=False)


class TestClassSchema:
    def test_stereotype_case_insensitive(self) -> None:
        for raw in ("Entity", "ENTITY", "entity", " Entity "):
            cls = ClassSchema(name="User", stereotype=raw, class_attributes=[])
            assert cls.stereotype == "entity"

    def test_invalid_stereotype_raises(self) -> None:
        with pytest.raises(ValidationError):
            ClassSchema(name="Bad", stereotype="abstract", class_attributes=[])


class TestStepCategory:
    def test_operation_type_case_insensitive(self) -> None:
        cat = StepCategorySchema(operation_type="READ")
        assert cat.operation_type == "read"

    def test_unknown_operation_type_raises(self) -> None:
        with pytest.raises(ValidationError):
            StepCategorySchema(description="x", operation_type="archive")


class TestEventStep:
    def test_next_step_and_next_steps_are_exclusive(self) -> None:
        step = EventStepSchema(step_code="S001", description="d", next_step="S002")
        assert step.next_step == "S002"
        with pytest.raises(ValidationError, match="not both"):
            EventStepSchema(
                step_code="S001",
                description="d",
                next_step="S002",
                next_steps=["S003"],
            )


class TestAssociationEndpoint:
    def test_valid_endpoint(self) -> None:
        ep = AssociationEndpoint(class_name="User", class_min=0, class_max=5)
        assert ep.class_name == "User"

    def test_max_less_than_min_raises(self) -> None:
        with pytest.raises(ValidationError, match="class_max must be >= class_min"):
            AssociationEndpoint(class_name="User", class_min=3, class_max=1)

    def test_null_max_is_allowed(self) -> None:
        ep = AssociationEndpoint(class_name="User", class_min=0, class_max=None)
        assert ep.class_max is None


class TestRexPayload:
    def _base(self) -> dict:
        return {
            "narrative_models": {
                "domain_narrative": {"narrative": "A simple domain."},
                "questions": [],
            },
            "requirement_models": {
                "functional_requirements": [
                    {
                        "code": "FR001",
                        "description": "User can register.",
                        "actor_name": "End User",
                        "objective": "Allow registration.",
                        "depends_on_requirements_codes": [],
                        "apply_business_rules_codes": [],
                        "priority": "must",
                    }
                ],
                "non_functional_requirements": [],
                "business_rules": [],
                "questions": [],
            },
            "class_models": {
                "classes": [
                    {
                        "name": "User",
                        "stereotype": "Entity",
                        "class_attributes": [
                            {"name": "name", "attr_type": "String", "is_multiple": False},
                            {"name": "balance", "attr_type": "float", "is_multiple": False},
                        ],
                    },
                    {"name": "Account", "stereotype": "entity", "class_attributes": []},
                ],
                "associations": [
                    {
                        "src": {"class_name": "User", "class_min": 1, "class_max": 1},
                        "tgt": {"class_name": "Account", "class_min": 0, "class_max": None},
                    }
                ],
                "relations": [],
                "inheritances": [],
                "questions": [],
            },
            "usecase_models": {
                "usecases": [
                    {
                        "name": "Create Account",
                        "usecase_events": [
                            {
                                "name": "User submits registration",
                                "functional_requirements_codes": ["FR001"],
                                "event_steps": [
                                    {
                                        "step_code": "S001",
                                        "description": "User fills form.",
                                        "next_step": "S002",
                                        "category": {
                                            "operation_type": "input",
                                            "description": "input data",
                                        },
                                    },
                                    {
                                        "step_code": "S002",
                                        "description": "System reads user.",
                                        "category": {
                                            "operation_type": "read",
                                            "attributes": {"User": ["name"]},
                                        },
                                    },
                                ],
                                "actor_name": ["End User"],
                            }
                        ],
                    }
                ],
                "questions": [],
            },
            "actors": [{"name": "End User", "description": "System user."}],
        }

    def test_valid_payload(self) -> None:
        payload = RexPayload.model_validate(self._base())
        assert len(payload.class_models.classes) == 2
        assert payload.class_models.classes[0].stereotype == "entity"
        assert payload.class_models.associations[0].tgt.class_max is None
        assert len(payload.usecase_models.usecases[0].usecase_events[0].event_steps) == 2
        assert payload.actors[0].name == "End User"

    def test_undeclared_association_class_raises(self) -> None:
        data = self._base()
        data["class_models"]["associations"][0]["tgt"]["class_name"] = "NonExistent"
        with pytest.raises(ValidationError, match="undeclared class"):
            RexPayload.model_validate(data)

    def test_relations_must_mirror_associations(self) -> None:
        data = self._base()
        data["class_models"]["relations"] = [
            {
                "src": {"class_name": "User", "class_min": 1, "class_max": 1},
                "tgt": {"class_name": "Other", "class_min": 0, "class_max": 1},
            }
        ]
        with pytest.raises(ValidationError, match="mirror"):
            RexPayload.model_validate(data)

    def test_unresolvable_attr_type_raises(self) -> None:
        data = self._base()
        data["class_models"]["classes"][1]["class_attributes"] = [
            {"name": "x", "attr_type": "mystery", "is_multiple": False}
        ]
        with pytest.raises(ValidationError, match="attr_type"):
            RexPayload.model_validate(data)

    def test_actor_reference_must_exist(self) -> None:
        data = self._base()
        data["usecase_models"]["usecases"][0]["usecase_events"][0]["actor_name"] = ["Ghost"]
        with pytest.raises(ValidationError, match="undeclared actor"):
            RexPayload.model_validate(data)

    def test_fr_reference_must_exist(self) -> None:
        data = self._base()
        data["usecase_models"]["usecases"][0]["usecase_events"][0][
            "functional_requirements_codes"
        ] = ["FR999"]
        with pytest.raises(ValidationError, match="undeclared functional requirement"):
            RexPayload.model_validate(data)

    def test_fr_dependency_must_exist(self) -> None:
        data = self._base()
        data["requirement_models"]["functional_requirements"][0][
            "depends_on_requirements_codes"
        ] = ["FR998"]
        with pytest.raises(ValidationError, match="undeclared requirement"):
            RexPayload.model_validate(data)

    def test_fr_business_rule_ref_must_exist(self) -> None:
        data = self._base()
        data["requirement_models"]["functional_requirements"][0][
            "apply_business_rules_codes"
        ] = ["BR999"]
        with pytest.raises(ValidationError, match="undeclared business rule"):
            RexPayload.model_validate(data)

    def test_business_rule_payload_ok(self) -> None:
        data = self._base()
        data["requirement_models"]["business_rules"] = [
            {"code": "BR001", "description": "b"}
        ]
        data["requirement_models"]["functional_requirements"][0][
            "apply_business_rules_codes"
        ] = ["BR001"]
        payload = RexPayload.model_validate(data)
        assert payload.requirement_models.business_rules[0].code == "BR001"

    def test_next_step_ref_must_exist_within_event(self) -> None:
        data = self._base()
        data["usecase_models"]["usecases"][0]["usecase_events"][0]["event_steps"][0][
            "next_step"
        ] = "S999"
        with pytest.raises(ValidationError, match="next_step"):
            RexPayload.model_validate(data)

    def test_duplicate_step_code_raises(self) -> None:
        data = self._base()
        steps = data["usecase_models"]["usecases"][0]["usecase_events"][0]["event_steps"]
        steps.append(dict(steps[0]))
        with pytest.raises(ValidationError, match="duplicate step_code"):
            RexPayload.model_validate(data)

    def test_empty_payload_is_invalid_without_new_sections(self) -> None:
        data = {
            "class_models": {
                "classes": [],
                "associations": [],
                "relations": [],
                "inheritances": [],
            },
            "usecase_models": {"usecases": []},
        }
        with pytest.raises(ValidationError):
            RexPayload.model_validate(data)

    def test_example_payload_validates(self) -> None:
        raw = json.loads(pathlib.Path("rex-ingestion-example.json").read_text())
        payload = RexPayload.model_validate(raw)
        assert len(payload.class_models.classes) == 6
        assert len(payload.actors) == 3
        assert len(payload.requirement_models.functional_requirements) == 10
        assert len(payload.requirement_models.business_rules) == 3
        total_steps = sum(
            len(ev.event_steps)
            for uc in payload.usecase_models.usecases
            for ev in uc.usecase_events
        )
        assert total_steps == 32