"""Tests for ontology validation module.

Covers all violation types defined in the ontological meta-model SKILL.md:
UNKNOWN_LABEL, INVALID_PROPERTY, ABSTRACT_INSTANTIATION, INVALID_INHERITANCE,
INVALID_EDGE_TYPE, CARDINALITY_VIOLATION, DIRECTION_VIOLATION.
"""

from __future__ import annotations

from app.ontology.validator import (
    OntologyValidator,
    validate_cardinality,
    validate_inheritance,
    validate_label,
    validate_property,
    validate_relationship,
)


class TestLabelValidation:
    def test_valid_label_passes(self):
        violations = validate_label("Class")
        assert violations == []

    def test_valid_label_enum_passes(self):
        violations = validate_label("Enum")
        assert violations == []

    def test_unknown_label_returns_violation(self):
        violations = validate_label("NonExistentLabel")
        assert len(violations) == 1
        assert violations[0].code == "UNKNOWN_LABEL"
        assert "NonExistentLabel" in violations[0].detail

    def test_case_sensitive_label_check(self):
        violations = validate_label("class")
        assert len(violations) == 1
        assert violations[0].code == "UNKNOWN_LABEL"

    def test_abstract_label_instantiation_returns_violation(self):
        violations = validate_label("Type")
        assert len(violations) == 1
        assert violations[0].code == "ABSTRACT_INSTANTIATION"


class TestPropertyValidation:
    def test_valid_property_for_class_passes(self):
        violations = validate_property("Class", "name", "MyClass")
        assert violations == []

    def test_valid_property_for_actor_passes(self):
        violations = validate_property("Actor", "description", "some desc")
        assert violations == []

    def test_invalid_property_returns_violation(self):
        violations = validate_property("Class", "invalidField", 123)
        assert len(violations) == 1
        assert violations[0].code == "INVALID_PROPERTY"

    def test_unknown_label_property_check_returns_unknown_label(self):
        violations = validate_property("FakeLabel", "name", "x")
        assert len(violations) == 1
        assert violations[0].code == "UNKNOWN_LABEL"

    def test_property_with_wrong_type(self):
        violations = validate_property("UseCase", "identifier", 12345)
        assert violations == []

    def test_step_new_properties_pass(self):
        for prop in ("step_code", "category", "class_name", "next_step"):
            violations = validate_property("Step", prop, "x")
            assert violations == [], f"property {prop} should be valid on Step"

    def test_class_inherits_class_passes(self):
        violations = validate_inheritance("Class", "Class")
        assert violations == []


class TestInheritanceValidation:
    def test_valid_inheritance_passes(self):
        violations = validate_inheritance("Enum", "Type")
        assert violations == []

    def test_invalid_inheritance_returns_violation(self):
        violations = validate_inheritance("Class", "Enum")
        assert len(violations) == 1
        assert violations[0].code == "INVALID_INHERITANCE"

    def test_reverse_inheritance_returns_violation(self):
        violations = validate_inheritance("Type", "Enum")
        assert len(violations) == 1
        assert violations[0].code == "INVALID_INHERITANCE"

    def test_abstract_source_inheritance_returns_violation(self):
        violations = validate_inheritance("Type", "Class")
        assert len(violations) == 1
        assert violations[0].code == "INVALID_INHERITANCE"


class TestRelationshipValidation:
    def test_valid_relationship_passes(self):
        violations = validate_relationship("BELONGS_TO", "ClassAttribute", "Class")
        assert violations == []

    def test_invalid_relationship_type_returns_violation(self):
        violations = validate_relationship("OWNS", "ClassAttribute", "Class")
        assert len(violations) == 1
        assert violations[0].code == "INVALID_EDGE_TYPE"

    def test_wrong_source_label_returns_direction_violation(self):
        violations = validate_relationship("BELONGS_TO", "Class", "ClassAttribute")
        assert len(violations) == 1
        assert violations[0].code == "DIRECTION_VIOLATION"

    def test_wrong_target_label_returns_violation(self):
        violations = validate_relationship("VALUED_BY", "ClassAttribute", "Class")
        assert len(violations) == 1
        assert violations[0].code == "INVALID_EDGE_TYPE"

    def test_direction_reversed_returns_direction_violation(self):
        violations = validate_relationship("BELONGS_TO", "Class", "ClassAttribute")
        assert any(v.code == "DIRECTION_VIOLATION" for v in violations)

    def test_class_inherits_class_relationship_passes(self):
        violations = validate_relationship("INHERITS", "Class", "Class")
        assert violations == []


class TestCardinalityValidation:
    def test_min_1_required_edge_exists_passes(self):
        node_edges = [
            {"type": "BELONGS_TO", "target": "Class"},
            {"type": "VALUED_BY", "target": "Type"},
        ]
        violations = validate_cardinality("ClassAttribute", node_edges)
        assert violations == []

    def test_missing_mandatory_edges(self):
        violations = validate_cardinality("ClassAttribute", [])
        assert all(v.code == "CARDINALITY_VIOLATION" for v in violations)
        assert any("VALUED_BY" in v.detail for v in violations)
        assert any("BELONGS_TO" in v.detail for v in violations)


class TestFullValidator:
    def test_valid_full_graph_passess(self):
        validator = OntologyValidator()
        violations = validator.validate_all(
            nodes=[{"label": "Class", "properties": {"name": "User"}}],
        )
        assert violations == []

    def test_validator_rejects_unknown_label(self):
        validator = OntologyValidator()
        violations = validator.validate_all(
            nodes=[{"label": "Unknown", "properties": {"name": "x"}}],
        )
        codes = {v.code for v in violations}
        assert "UNKNOWN_LABEL" in codes

    def test_validator_aggregates_all_violations(self):
        validator = OntologyValidator()
        violations = validator.validate_all(
            nodes=[
                {"label": "Type", "properties": {"name": "abstract"}},
                {"label": "Unknown", "properties": {"bad": 1}},
            ],
            relationships=[
                {"type": "FAKE_REL", "source": "Unknown", "target": "Unknown"},
            ],
        )
        codes = {v.code for v in violations}
        assert "ABSTRACT_INSTANTIATION" in codes
        assert "UNKNOWN_LABEL" in codes
