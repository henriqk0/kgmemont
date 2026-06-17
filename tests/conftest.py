"""Shared test fixtures."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("OPENROUTER_API_KEY", "test-placeholder")
os.environ.setdefault("NEO4J_USER", "neo4j")
os.environ.setdefault("NEO4J_PASSWORD", "test")


@pytest.fixture
def sample_rex_payload() -> dict:
    return {
        "class_models": {
            "classes": [
                {
                    "name": "User",
                    "stereotype": "entity",
                    "class_attributes": [
                        {"name": "name", "attr_type": "String", "is_multiple": False},
                        {"name": "email", "attr_type": "String", "is_multiple": False},
                    ],
                },
                {
                    "name": "Account",
                    "stereotype": "entity",
                    "class_attributes": [
                        {"name": "balance", "attr_type": "Double", "is_multiple": False},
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
        },
        "usecase_models": {
            "usecases": [
                {
                    "id": 1,
                    "name": "Create Account",
                    "usecase_events": [
                        {
                            "id": 101,
                            "name": "User submits registration",
                            "description": "User fills out registration form",
                            "actor": {"id": 1, "name": "End User", "description": "System user"},
                        },
                    ],
                },
            ],
        },
    }
