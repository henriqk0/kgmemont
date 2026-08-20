"""Ontology registry — canonical definitions from ontological-meta-model SKILL.md.

This module is the authority on allowed node labels, relationship types,
properties, inheritance hierarchy, and cardinality rules.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class NodeLabelDef:
    name: str
    properties: dict[str, str] = field(default_factory=dict)
    abstract: bool = False


@dataclass
class RelationshipDef:
    type: str
    source: str
    target: str
    min_cardinality: int = 0
    max_cardinality: int | str = "*"


# -- Node label registry ------------------------------------------------------

NODE_LABELS: dict[str, NodeLabelDef] = {
    "Type": NodeLabelDef("Type", {}, abstract=True),
    "PrimitiveType": NodeLabelDef("PrimitiveType", {}),
    "Enum": NodeLabelDef("Enum", {"name": "str"}),
    "Class": NodeLabelDef("Class", {"name": "str"}),
    "ClassAttribute": NodeLabelDef("ClassAttribute", {"name": "str"}),
    "ClassMask": NodeLabelDef("ClassMask", {"name": "str"}),
    "ClassMaskAttribute": NodeLabelDef("ClassMaskAttribute", {"label": "str"}),
    "RelationClassReference": NodeLabelDef("RelationClassReference", {"min": "int", "max": "str"}),
    "Relation": NodeLabelDef("Relation", {}),
    "UseCase": NodeLabelDef("UseCase", {"identifier": "str", "name": "str"}),
    "Actor": NodeLabelDef("Actor", {"identifier": "str", "name": "str", "description": "str"}),
    "Event": NodeLabelDef("Event", {"identifier": "str", "name": "str"}),
    "Step": NodeLabelDef(
        "Step",
        {
            "description": "str",
            "step_code": "str",
            "category": "str",
            "class_name": "str",
            "next_step": "str",
        },
    ),
    "Action": NodeLabelDef("Action", {}),
    "Decision": NodeLabelDef("Decision", {}),
    "GenerateGraphic": NodeLabelDef("GenerateGraphic", {}),
    "ClassManipulationAction": NodeLabelDef("ClassManipulationAction", {}),
    "Read": NodeLabelDef("Read", {}),
    "Create": NodeLabelDef("Create", {}),
    "Delete": NodeLabelDef("Delete", {}),
    "Update": NodeLabelDef("Update", {}),
    "ReadWithFilter": NodeLabelDef("ReadWithFilter", {}),
    "ReadWithTextualFilter": NodeLabelDef("ReadWithTextualFilter", {"matchPercent": "float"}),
    "GraphicClassTarget": NodeLabelDef("GraphicClassTarget", {}),
    "GraphicClassTargetGroup": NodeLabelDef("GraphicClassTargetGroup", {"identifier": "str"}),
}

ABSTRACT_LABELS: frozenset[str] = frozenset(
    label for label, defn in NODE_LABELS.items() if defn.abstract
)


# -- Inheritance map ----------------------------------------------------------

INHERITANCE_MAP: dict[str, str] = {
    "PrimitiveType": "Type",
    "Enum": "Type",
    "ClassMask": "Class",
    "Class": "Class",
    "ClassMaskAttribute": "ClassAttribute",
    "Action": "Step",
    "Decision": "Step",
    "ClassManipulationAction": "Action",
    "GenerateGraphic": "Action",
    "Read": "ClassManipulationAction",
    "Create": "ClassManipulationAction",
    "Delete": "ClassManipulationAction",
    "Update": "ClassManipulationAction",
    "ReadWithFilter": "Read",
    "ReadWithTextualFilter": "ReadWithFilter",
    "GraphicClassTargetGroup": "GraphicClassTarget",
}


# -- Relationship registry ----------------------------------------------------

RELATIONSHIP_DEFS: list[RelationshipDef] = [
    RelationshipDef("VALUED_BY", "ClassAttribute", "Type", 1, 1),
    RelationshipDef("BELONGS_TO", "ClassAttribute", "Class", 1, "*"),
    RelationshipDef("BELONGS_TO", "ClassAttribute", "Enum", 1, "*"),
    RelationshipDef("BELONGS_TO", "ClassAttribute", "ClassMask", 1, "*"),
    RelationshipDef("HAS_ATTRIBUTE", "ClassMask", "ClassMaskAttribute", 1, "*"),
    RelationshipDef("MASKS", "ClassMask", "Class", 1, "*"),
    RelationshipDef("REFERS_TO", "RelationClassReference", "Class", 1, 1),
    RelationshipDef("HAS_REFERENCE", "Relation", "RelationClassReference", 1, 1),
    RelationshipDef("HAS_EVENT", "UseCase", "Event", 1, "*"),
    RelationshipDef("TRIGGERS", "Actor", "Event", 1, "*"),
    RelationshipDef("HAS_STEP", "Event", "Step", 1, "*"),
    RelationshipDef("MANIPULATES", "Step", "Action", 0, "*"),
    RelationshipDef("TARGETS_CLASS", "ClassManipulationAction", "Class", 0, "*"),
    RelationshipDef("TARGETS_ATTRIBUTE", "ClassManipulationAction", "ClassAttribute", 0, "*"),
    RelationshipDef("USES_MASK", "ReadWithFilter", "ClassMask", 0, "*"),
    RelationshipDef("HAS_TARGET", "GenerateGraphic", "GraphicClassTarget", 1, "*"),
    RelationshipDef("TARGETS_CLASS", "GraphicClassTarget", "Class", 1, 1),
    RelationshipDef("INHERITS", "Class", "Class", 0, "*"),
    RelationshipDef("INHERITS", "PrimitiveType", "Type", 1, 1),
    RelationshipDef("INHERITS", "Enum", "Type", 1, 1),
    RelationshipDef("INHERITS", "ClassMask", "Class", 1, 1),
    RelationshipDef("INHERITS", "ClassMaskAttribute", "ClassAttribute", 1, 1),
    RelationshipDef("INHERITS", "Action", "Step", 1, 1),
    RelationshipDef("INHERITS", "Decision", "Step", 1, 1),
    RelationshipDef("INHERITS", "ClassManipulationAction", "Action", 1, 1),
    RelationshipDef("INHERITS", "GenerateGraphic", "Action", 1, 1),
    RelationshipDef("INHERITS", "Read", "ClassManipulationAction", 1, 1),
    RelationshipDef("INHERITS", "Create", "ClassManipulationAction", 1, 1),
    RelationshipDef("INHERITS", "Delete", "ClassManipulationAction", 1, 1),
    RelationshipDef("INHERITS", "Update", "ClassManipulationAction", 1, 1),
    RelationshipDef("INHERITS", "ReadWithFilter", "Read", 1, 1),
    RelationshipDef("INHERITS", "ReadWithTextualFilter", "ReadWithFilter", 1, 1),
    RelationshipDef("INHERITS", "GraphicClassTargetGroup", "GraphicClassTarget", 1, 1),
]


# -- Build lookup maps --------------------------------------------------------


def _build_relationship_map() -> dict[tuple[str, str, str], RelationshipDef]:
    """Map (relationship_type, source_label, target_label) -> RelationshipDef."""
    mapping: dict[tuple[str, str, str], RelationshipDef] = {}
    for rdef in RELATIONSHIP_DEFS:
        mapping[(rdef.type, rdef.source, rdef.target)] = rdef
    return mapping


RELATIONSHIP_MAP = _build_relationship_map()


def _get_mandatory_edges(label: str) -> list[RelationshipDef]:
    """Get relationships where this label as source has min_cardinality >= 1."""
    return [r for r in RELATIONSHIP_DEFS if r.source == label and r.min_cardinality >= 1]
