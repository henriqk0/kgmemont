"""Tests for the rex ingestion schema (Pydantic validation)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.schemas.ingestion import (
    AssociationEndpoint,
    ClassAttributeSchema,
    EventStepSchema,
    RexPayload,
    UseCaseEventSchema,
)


class TestClassAttributeSchema:
    def test_valid_attribute(self):
        attr = ClassAttributeSchema(name="email", attr_type="String", is_multiple=False)
        assert attr.name == "email"

    def test_empty_name_raises(self):
        with pytest.raises(ValidationError):
            ClassAttributeSchema(name="", attr_type="String", is_multiple=False)


class TestAssociationEndpoint:
    def test_valid_endpoint(self):
        ep = AssociationEndpoint(class_name="User", class_min=0, class_max=5)
        assert ep.class_name == "User"

    def test_max_less_than_min_raises(self):
        with pytest.raises(ValueError, match="class_max must be >= class_min"):
            AssociationEndpoint(class_name="User", class_min=3, class_max=1)

    def test_null_max_is_allowed(self):
        ep = AssociationEndpoint(class_name="User", class_min=0, class_max=None)
        assert ep.class_max is None


class TestRexPayload:
    def test_valid_payload(self, sample_rex_payload):
        payload = RexPayload.model_validate(sample_rex_payload)
        assert len(payload.class_models.classes) == 2
        assert len(payload.class_models.associations) == 1
        assert len(payload.usecase_models.usecases) == 1

    def test_undeclared_association_class_raises(self):
        data = {
            "class_models": {
                "classes": [{"name": "User", "stereotype": "entity", "class_attributes": []}],
                "associations": [
                    {
                        "src": {"class_name": "User", "class_min": 1, "class_max": 1},
                        "tgt": {"class_name": "NonExistent", "class_min": 0, "class_max": 1},
                    }
                ],
                "relations": [],
                "inheritances": [],
            },
            "usecase_models": {"usecases": []},
        }
        with pytest.raises(ValidationError, match="Association references undeclared class"):
            RexPayload.model_validate(data)

    def test_invalid_stereotype_raises(self):
        data = {
            "class_models": {
                "classes": [{"name": "Bad", "stereotype": "invalid", "class_attributes": []}],
                "associations": [],
                "relations": [],
                "inheritances": [],
            },
            "usecase_models": {"usecases": []},
        }
        with pytest.raises(ValidationError):
            RexPayload.model_validate(data)

    def test_empty_payload_is_valid(self):
        data = {
            "class_models": {
                "classes": [],
                "associations": [],
                "relations": [],
                "inheritances": [],
            },
            "usecase_models": {"usecases": []},
        }
        payload = RexPayload.model_validate(data)
        assert len(payload.class_models.classes) == 0


class TestNewPattern:
    def test_kind_subkind_stereotypes_accepted(self, sample_rex_payload_v2):
        payload = RexPayload.model_validate(sample_rex_payload_v2)
        assert len(payload.class_models.classes) == 3
        assert payload.class_models.inheritances[0].parent_class_name == "Usuario"
        assert payload.class_models.inheritances[0].child_class_name == "Usuario Cadastrado"

    def test_questions_are_optional(self):
        data = {
            "class_models": {
                "classes": [],
                "associations": [],
                "relations": [],
                "inheritances": [],
                "questions": [],
            },
            "usecase_models": {"usecases": [], "questions": []},
            "narrative_models": {"domain_narrative": {"narrative": "", "questions": []}},
            "requirement_models": {
                "functional_requirements": [],
                "non_functional_requirements": [],
                "business_rules": [],
                "questions": [],
            },
            "actors": [],
        }
        payload = RexPayload.model_validate(data)
        assert payload.class_models.questions == []

    def test_float_attr_type_accepted(self):
        data = {
            "class_models": {
                "classes": [
                    {
                        "name": "Emprestimo",
                        "stereotype": "kind",
                        "class_attributes": [
                            {"name": "multa", "attr_type": "float", "is_multiple": False}
                        ],
                    }
                ],
                "associations": [],
                "relations": [],
                "inheritances": [],
            },
            "usecase_models": {"usecases": []},
        }
        payload = RexPayload.model_validate(data)
        assert payload.class_models.classes[0].class_attributes[0].attr_type == "float"

    def test_undeclared_inheritance_class_raises(self):
        data = {
            "class_models": {
                "classes": [{"name": "Usuario", "stereotype": "kind", "class_attributes": []}],
                "associations": [],
                "relations": [],
                "inheritances": [{"parent_class_name": "Usuario", "child_class_name": "Ghost"}],
            },
            "usecase_models": {"usecases": []},
        }
        with pytest.raises(ValidationError, match="Inheritance references undeclared class"):
            RexPayload.model_validate(data)

    def test_undeclared_actor_raises(self):
        data = {
            "class_models": {
                "classes": [],
                "associations": [],
                "relations": [],
                "inheritances": [],
            },
            "usecase_models": {
                "usecases": [
                    {
                        "name": "UC1",
                        "usecase_events": [
                            {"name": "E1", "actor_name": ["Ghost"], "event_steps": []}
                        ],
                    }
                ]
            },
            "actors": [],
        }
        with pytest.raises(ValidationError, match="references undeclared actor"):
            RexPayload.model_validate(data)

    def test_next_step_and_next_steps_are_exclusive(self):
        with pytest.raises(ValueError, match="Use either 'next_step' or 'next_steps'"):
            EventStepSchema(
                step_code="S001",
                description="d",
                next_step="S002",
                next_steps=["S002"],
                category="input",
            )

    def test_duplicate_step_code_raises(self):
        with pytest.raises(ValueError, match="step_code values must be unique"):
            UseCaseEventSchema(
                name="E1",
                actor_name=["A"],
                event_steps=[
                    {"step_code": "S001", "description": "a", "category": "input"},
                    {"step_code": "S001", "description": "b", "category": "input"},
                ],
            )

    def test_invalid_step_category_raises(self):
        with pytest.raises(ValidationError):
            EventStepSchema(
                step_code="S001",
                description="d",
                category="bogus",
            )

    def test_missing_step_category_allowed(self):
        step = EventStepSchema(
            step_code="S002",
            description="d",
            next_steps=["S003", "S005"],
        )
        assert step.category is None
