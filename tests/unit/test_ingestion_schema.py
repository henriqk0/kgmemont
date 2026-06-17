"""Tests for the rex ingestion schema (Pydantic validation)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.schemas.ingestion import (
    AssociationEndpoint,
    ClassAttributeSchema,
    RexPayload,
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
