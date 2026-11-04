"""Tests for ontology validation module.

Covers all violation types defined in the ontological meta-model SKILL.md:
UNKNOWN_LABEL, INVALID_PROPERTY, ABSTRACT_INSTANTIATION, INVALID_INHERITANCE,
INVALID_EDGE_TYPE, CARDINALITY_VIOLATION, DIRECTION_VIOLATION.
"""

from __future__ import annotations

from app.ontology.registry import lineage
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
        # The validator checks property names, not values — any value passes for a declared key.
        violations = validate_property("UseCase", "name", 12345)
        assert violations == []

    def test_step_code_property_passes(self):
        violations = validate_property("Step", "code", "Visualizar Acervo Completo:S001")
        assert violations == []

    def test_class_attribute_owner_property_passes(self):
        violations = validate_property("ClassAttribute", "owner", "Livro")
        assert violations == []

    def test_relation_identifier_property_passes(self):
        violations = validate_property("Relation", "identifier", "Livro->Emprestimo")
        assert violations == []

    def test_use_case_identifier_removed(self):
        # v2 contract keys UseCase by name — identifier is no longer declared.
        violations = validate_property("UseCase", "identifier", "uc1")
        assert len(violations) == 1
        assert violations[0].code == "INVALID_PROPERTY"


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
        violations = validate_relationship("VALUED_BY", "ClassAttribute", "Relation")
        assert len(violations) == 1
        assert violations[0].code == "INVALID_EDGE_TYPE"

    def test_direction_reversed_returns_direction_violation(self):
        violations = validate_relationship("BELONGS_TO", "Class", "ClassAttribute")
        assert any(v.code == "DIRECTION_VIOLATION" for v in violations)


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

    def test_alternative_targets_report_one_violation_per_type(self):
        # VALUED_BY / BELONGS_TO each have several allowed targets; they are
        # alternatives, so a missing type must be reported once, not once per target.
        violations = validate_cardinality("ClassAttribute", [])
        assert sorted(v.source for v in violations) == [
            "ClassAttribute.BELONGS_TO",
            "ClassAttribute.VALUED_BY",
        ]

    def test_violation_detail_lists_allowed_targets(self):
        violations = validate_cardinality("ClassAttribute", [])
        valued_by = next(v for v in violations if v.source == "ClassAttribute.VALUED_BY")
        for target in ("Type", "Enum", "Class"):
            assert target in valued_by.detail

    def test_any_allowed_target_satisfies_the_requirement(self):
        node_edges = [
            {"type": "BELONGS_TO", "target": "Enum"},
            {"type": "VALUED_BY", "target": "Enum"},
        ]
        assert validate_cardinality("ClassAttribute", node_edges) == []

    def test_inherits_is_not_a_mandatory_payload_edge(self):
        # The hierarchy is intrinsic to the ontology: callers do not supply it.
        for label in ("Enum", "PrimitiveType", "Read", "ReadWithFilter"):
            assert validate_cardinality(label, []) == []

    def test_other_mandatory_edges_are_still_required(self):
        violations = validate_cardinality("Event", [])
        assert sorted(v.source for v in violations) == ["Event.HAS_STEP", "Event.SATISFIES"]

        violations = validate_cardinality("ClassMask", [])
        assert sorted(v.source for v in violations) == [
            "ClassMask.HAS_ATTRIBUTE",
            "ClassMask.MASKS",
        ]


class TestNewRequirementLabels:
    def test_new_ontology_labels_pass(self):
        assert validate_label("DomainNarrative") == []
        assert validate_label("FunctionalRequirement") == []
        assert validate_label("NonFunctionalRequirement") == []
        assert validate_label("BusinessRule") == []

    def test_functional_requirement_properties(self):
        violations = validate_property("FunctionalRequirement", "code", "FR001")
        assert violations == []
        violations = validate_property("FunctionalRequirement", "objective", "do x")
        assert violations == []
        violations = validate_property("FunctionalRequirement", "actor_name", "Usuário")
        assert violations == []

    def test_business_rule_properties(self):
        assert validate_property("BusinessRule", "code", "BR001") == []
        assert validate_property("BusinessRule", "description", "rule") == []

    def test_domain_narrative_properties(self):
        assert validate_property("DomainNarrative", "name", "domain") == []
        assert validate_property("DomainNarrative", "narrative", "n") == []


class TestNewRelationships:
    def test_depends_on(self):
        assert validate_relationship("DEPENDS_ON", "FunctionalRequirement", "FunctionalRequirement") == []

    def test_applies(self):
        assert validate_relationship("APPLIES", "FunctionalRequirement", "BusinessRule") == []

    def test_satisfies(self):
        assert validate_relationship("SATISFIES", "Event", "FunctionalRequirement") == []

    def test_next_step(self):
        assert validate_relationship("NEXT_STEP", "Step", "Step") == []

    def test_targets_class_from_action_subtypes(self):
        for label in ("Read", "Create", "Update", "Delete", "Action", "Decision"):
            violations = validate_relationship("TARGETS_CLASS", label, "Class")
            assert violations == []

    def test_targets_attribute_from_action_subtypes(self):
        for label in ("Read", "Create", "Update", "Delete", "Action", "Decision"):
            violations = validate_relationship("TARGETS_ATTRIBUTE", label, "ClassAttribute")
            assert violations == []

    def test_valued_by_enum_and_class(self):
        assert validate_relationship("VALUED_BY", "ClassAttribute", "Enum") == []
        assert validate_relationship("VALUED_BY", "ClassAttribute", "Class") == []


class TestLineage:
    def test_label_without_parent_is_its_own_lineage(self):
        assert lineage("Class") == ["Class"]

    def test_unknown_label_is_its_own_lineage(self):
        assert lineage("Nope") == ["Nope"]

    def test_lineage_walks_up_to_the_root_nearest_first(self):
        assert lineage("ReadWithTextualFilter") == [
            "ReadWithTextualFilter",
            "ReadWithFilter",
            "Read",
            "ClassManipulationAction",
            "Action",
            "Step",
        ]


class TestSubtypeRelationships:
    """A relationship declared for a parent label also holds for its subtypes."""

    def test_targets_class_from_read_subtypes(self):
        for label in ("ReadWithFilter", "ReadWithTextualFilter", "GenerateGraphic"):
            assert validate_relationship("TARGETS_CLASS", label, "Class") == []
            assert validate_relationship("TARGETS_ATTRIBUTE", label, "ClassAttribute") == []

    def test_event_has_step_accepts_any_step_subtype(self):
        for label in ("Step", "Action", "Decision", "Read", "ReadWithFilter"):
            assert validate_relationship("HAS_STEP", "Event", label) == []

    def test_next_step_between_step_subtypes(self):
        assert validate_relationship("NEXT_STEP", "Action", "Decision") == []

    def test_target_side_subtyping(self):
        assert validate_relationship("VALUED_BY", "ClassAttribute", "PrimitiveType") == []

    def test_subtyping_does_not_legitimise_unrelated_pairs(self):
        violations = validate_relationship("TARGETS_CLASS", "Actor", "Class")
        assert [v.code for v in violations] == ["INVALID_EDGE_TYPE"]

    def test_reversed_subtype_edge_is_a_direction_violation(self):
        violations = validate_relationship("TARGETS_CLASS", "Class", "ReadWithFilter")
        assert [v.code for v in violations] == ["DIRECTION_VIOLATION"]

    def test_inherits_edges_stay_exact(self):
        # ReadWithFilter's declared parent is Read, not its grandparent.
        assert validate_relationship("INHERITS", "ReadWithFilter", "Read") == []
        violations = validate_relationship(
            "INHERITS", "ReadWithFilter", "ClassManipulationAction"
        )
        assert [v.code for v in violations] == ["INVALID_EDGE_TYPE"]


class TestFullValidator:
    def test_intrinsic_inheritance_is_not_required_in_the_payload(self):
        validator = OntologyValidator()
        violations = validator.validate_all(
            nodes=[
                {"label": "Enum", "properties": {"name": "Status"}},
                {"label": "Read", "properties": {}},
            ],
            relationships=[],
        )
        assert violations == []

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
