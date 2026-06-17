"""Ontology validation package."""
from app.ontology.registry import (
    ABSTRACT_LABELS,
    INHERITANCE_MAP,
    NODE_LABELS,
    RELATIONSHIP_DEFS,
    RELATIONSHIP_MAP,
    NodeLabelDef,
    RelationshipDef,
)
from app.ontology.validator import (
    OntologyValidator,
    Violation,
    validate_cardinality,
    validate_inheritance,
    validate_label,
    validate_property,
    validate_relationship,
)

__all__ = [
    "ABSTRACT_LABELS",
    "INHERITANCE_MAP",
    "NODE_LABELS",
    "RELATIONSHIP_DEFS",
    "RELATIONSHIP_MAP",
    "NodeLabelDef",
    "RelationshipDef",
    "OntologyValidator",
    "Violation",
    "validate_cardinality",
    "validate_inheritance",
    "validate_label",
    "validate_property",
    "validate_relationship",
]
