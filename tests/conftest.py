"""Shared test fixtures."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("OPENROUTER_API_KEY", "test-placeholder")
os.environ.setdefault("NEO4J_USER", "neo4j")
os.environ.setdefault("NEO4J_PASSWORD", "test")


@pytest.fixture
def sample_rex_payload() -> dict:
    """A minimal, schema-valid rex payload (v2 contract)."""
    return {
        "narrative_models": {
            "domain_narrative": {
                "narrative": "A simple registration domain for testing purposes."
            },
            "questions": [],
        },
        "requirement_models": {
            "functional_requirements": [
                {
                    "code": "FR001",
                    "description": "The system must let users register.",
                    "actor_name": "End User",
                    "objective": "Enable account creation.",
                    "depends_on_requirements_codes": [],
                    "apply_business_rules_codes": ["BR001"],
                    "priority": "must",
                }
            ],
            "non_functional_requirements": [],
            "business_rules": [
                {"code": "BR001", "description": "Email must be unique."}
            ],
            "questions": [],
        },
        "class_models": {
            "classes": [
                {
                    "name": "User",
                    "stereotype": "Entity",
                    "class_attributes": [
                        {"name": "name", "attr_type": "String", "is_multiple": False},
                        {"name": "email", "attr_type": "String", "is_multiple": False},
                    ],
                },
                {
                    "name": "Account",
                    "stereotype": "entity",
                    "class_attributes": [
                        {"name": "balance", "attr_type": "float", "is_multiple": False},
                    ],
                },
            ],
            "associations": [
                {
                    "src": {"class_name": "User", "class_min": 1, "class_max": 1},
                    "tgt": {"class_name": "Account", "class_min": 0, "class_max": None},
                },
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
                                    "description": "User fills the registration form.",
                                    "next_step": "S002",
                                    "category": {
                                        "operation_type": "input",
                                        "description": "registration form",
                                    },
                                },
                                {
                                    "step_code": "S002",
                                    "description": "System creates the account.",
                                    "category": {
                                        "operation_type": "create",
                                        "attributes": {"User": ["name", "email"]},
                                    },
                                },
                            ],
                            "actor_name": ["End User"],
                        },
                    ],
                },
            ],
            "questions": [],
        },
        "actors": [{"name": "End User", "description": "System user."}],
    }
