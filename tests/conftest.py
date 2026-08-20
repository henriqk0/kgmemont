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


@pytest.fixture
def sample_rex_payload_v2() -> dict:
    return {
        "narrative_models": {
            "domain_narrative": {
                "narrative": "A library management system.",
                "questions": [],
            }
        },
        "requirement_models": {
            "functional_requirements": [
                {
                    "code": "FR001",
                    "description": "Register works.",
                    "actor_name": "Bibliotecário",
                    "objective": "Keep catalog up to date.",
                    "depends_on_requirements_codes": [],
                    "apply_business_rules_codes": [],
                    "priority": "must",
                }
            ],
            "non_functional_requirements": [
                {
                    "code": "NFR001",
                    "description": "Must be intuitive.",
                    "category": "usability",
                    "applies_on_requirements_codes": [],
                    "priority": "should",
                }
            ],
            "business_rules": [{"code": "BR001", "description": "At least 3 copies on shelf."}],
            "questions": [],
        },
        "class_models": {
            "classes": [
                {
                    "name": "Usuario",
                    "stereotype": "kind",
                    "class_attributes": [],
                },
                {
                    "name": "Usuario Cadastrado",
                    "stereotype": "subkind",
                    "class_attributes": [
                        {
                            "name": "nome",
                            "attr_type": "string",
                            "is_multiple": False,
                            "valid_values": [],
                        },
                        {
                            "name": "multa",
                            "attr_type": "float",
                            "is_multiple": False,
                            "valid_values": [],
                        },
                    ],
                },
                {
                    "name": "Emprestimo",
                    "stereotype": "kind",
                    "class_attributes": [],
                },
            ],
            "associations": [
                {
                    "src": {"class_name": "Usuario Cadastrado", "class_min": 0, "class_max": None},
                    "tgt": {"class_name": "Emprestimo", "class_min": 1, "class_max": 1},
                }
            ],
            "relations": [],
            "inheritances": [
                {"parent_class_name": "Usuario", "child_class_name": "Usuario Cadastrado"}
            ],
            "questions": [{"question": "Can a user provide both phone and email?"}],
        },
        "usecase_models": {
            "usecases": [
                {
                    "name": "Cadastrar Usuario",
                    "usecase_events": [
                        {
                            "name": "Registrar Novo Usuario",
                            "functional_requirements_codes": ["FR001"],
                            "event_steps": [
                                {
                                    "step_code": "S001",
                                    "description": "Bibliotecário informa dados.",
                                    "class_name": None,
                                    "next_step": "S002",
                                    "category": "input",
                                },
                                {
                                    "step_code": "S002",
                                    "description": "Sistema cria o Usuário.",
                                    "class_name": "Emprestimo",
                                    "next_step": None,
                                    "category": "create",
                                },
                            ],
                            "actor_name": ["Bibliotecário"],
                        }
                    ],
                    "questions": [],
                }
            ],
            "questions": [],
        },
        "actors": [
            {"name": "Bibliotecário", "description": "Admin."},
            {"name": "Usuário Geral", "description": "Public."},
        ],
    }
