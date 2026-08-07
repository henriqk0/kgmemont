"""Tests for the LLM fix planner."""
from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

import pytest

from app.ontology.validator import Violation
from app.remediation.planner import (
    _build_system_prompt,
    _format_registry_context,
    build_fix_prompt,
    parse_llm_response,
)


class TestBuildPrompt:
    def test_includes_violations(self):
        violations = [
            Violation(code="UNKNOWN_LABEL", detail="Label 'Bogus' not found."),
        ]
        prompt = build_fix_prompt(violations)
        assert "UNKNOWN_LABEL" in prompt
        assert "Bogus" in prompt

    def test_includes_registry_context_in_system_prompt(self):
        system = _build_system_prompt()
        assert "BELONGS_TO" in system
        assert "HAS_EVENT" in system
        assert "ClassAttribute" in system
        assert "Class" in system
        assert "Event" in system

    def test_registry_context_format(self):
        ctx = _format_registry_context()
        assert "Class" in ctx
        assert "BELONGS_TO" in ctx
        assert "VALUED_BY" in ctx

    def test_handles_empty_violations(self):
        prompt = build_fix_prompt([])
        assert "There are no ontology violations" in prompt

    def test_includes_cypher_rules(self):
        violations = [
            Violation(code="TEST", detail="Test violation."),
        ]
        prompt = build_fix_prompt(violations)
        assert "MERGE" in prompt
        assert "DETACH DELETE" in prompt
        assert "REMOVE n:" in prompt


class TestParseLLMResponse:
    def test_parses_valid_json(self):
        stmt = (
            'MATCH (c:Class {name: $n}) '
            'MERGE (c)-[:HAS_EVENT]->(:Event {identifier: $i})'
        )
        raw = f"""[
            {{"statement": "{stmt}", "description": "Add missing HAS_EVENT"}}
        ]"""
        result = parse_llm_response(raw)
        assert len(result) == 1
        assert result[0]["statement"].startswith("MATCH")
        assert result[0]["description"] == "Add missing HAS_EVENT"

    def test_handles_markdown_code_block(self):
        raw = """```json
[
    {"statement": "MATCH (n:BogusLabel {name: $n}) DELETE n", "description": "Remove bogus node"}
]
```"""
        result = parse_llm_response(raw)
        assert len(result) == 1
        assert "BogusLabel" in result[0]["statement"]

    def test_returns_empty_list_on_broken_json(self):
        raw = "This is not JSON at all"
        result = parse_llm_response(raw)
        assert result == []

    def test_returns_empty_list_on_empty_input(self):
        result = parse_llm_response("")
        assert result == []


@pytest.mark.asyncio
async def test_planner_calls_llm():
    from app.remediation.planner import generate_fix_plan

    violations = [
        Violation(code="UNKNOWN_LABEL", detail="Label 'Bogus' not found."),
    ]

    with patch("app.remediation.planner.complete", new_callable=AsyncMock) as mock_complete:
        mock_complete.return_value = json.dumps([
            {"statement": "MATCH (n:BogusLabel {name: $n}) DELETE n", "description": "Clean up"},
        ])
        result = await generate_fix_plan(violations)

    assert len(result) == 1
    assert result[0]["description"] == "Clean up"
    mock_complete.assert_awaited_once()


