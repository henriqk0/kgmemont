"""Tests for the Cypher statement validator."""
from __future__ import annotations

from app.remediation.validator import validate_statement


def test_accepts_valid_merge():
    stmt = "MATCH (c:Class {name: $name}) MERGE (c)-[:HAS_EVENT]->(:Event {identifier: $id})"
    result = validate_statement(stmt)
    assert result["valid"] is True


def test_accepts_set_property():
    stmt = "MATCH (c:Class {name: $name}) SET c.name = $new_name"
    result = validate_statement(stmt)
    assert result["valid"] is True


def test_accepts_remove_property():
    stmt = "MATCH (c:Class {name: $name}) REMOVE c.bogus_prop"
    result = validate_statement(stmt)
    assert result["valid"] is True


def test_accepts_match_delete_not_detach():
    stmt = "MATCH (n:BogusLabel {name: $name}) DELETE n"
    result = validate_statement(stmt)
    assert result["valid"] is True


def test_accepts_match_create():
    stmt = "MATCH (c:Class {name: $name}) CREATE (c)-[:HAS_EVENT]->(:Event {identifier: $id})"
    result = validate_statement(stmt)
    assert result["valid"] is True


def test_accepts_merge_without_match():
    stmt = "MERGE (c:Class {name: $name})"
    result = validate_statement(stmt)
    assert result["valid"] is True


def test_rejects_detach_delete():
    stmt = "MATCH (n) DETACH DELETE n"
    result = validate_statement(stmt)
    assert result["valid"] is False
    assert "DETACH DELETE" in result["reason"]


def test_rejects_remove_label():
    stmt = "MATCH (n) REMOVE n:Class"
    result = validate_statement(stmt)
    assert result["valid"] is False
    assert "REMOVE n:" in result["reason"]


def test_rejects_unregistered_label():
    stmt = "MERGE (x:TotallyBogusLabel {name: $name})"
    result = validate_statement(stmt)
    assert result["valid"] is False
    assert "TotallyBogusLabel" in result["reason"]


def test_rejects_unregistered_relationship():
    stmt = "MATCH (c:Class {name: $name}) MERGE (c)-[:FLYING_SQUIRREL]->(:Event {identifier: $id})"
    result = validate_statement(stmt)
    assert result["valid"] is False
    assert "FLYING_SQUIRREL" in result["reason"]


def test_rejects_bare_match_without_mutation():
    stmt = "MATCH (n:Class) RETURN n"
    result = validate_statement(stmt)
    assert result["valid"] is False
    assert "mutating" in result["reason"].lower()


def test_rejects_call_procedure():
    stmt = "CALL db.index.fulltext.queryNodes('index', $term)"
    result = validate_statement(stmt)
    assert result["valid"] is False
    assert "CALL" in result["reason"]


def test_rejects_create_index():
    stmt = "CREATE INDEX my_index FOR (n:Class) ON (n.name)"
    result = validate_statement(stmt)
    assert result["valid"] is False
    assert "CREATE INDEX" in result["reason"]


def test_rejects_drop_index():
    stmt = "DROP INDEX my_index"
    result = validate_statement(stmt)
    assert result["valid"] is False
    assert "DROP" in result["reason"]


def test_rejects_abstract_label_instantiation():
    stmt = "MERGE (t:Type {name: $name})"
    result = validate_statement(stmt)
    assert result["valid"] is False
    assert "Type" in result["reason"]
    assert "abstract" in result["reason"]
