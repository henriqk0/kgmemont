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
    "ClassAttribute": NodeLabelDef("ClassAttribute", {"name": "str", "owner": "str"}),
    "ClassMask": NodeLabelDef("ClassMask", {"name": "str"}),
    "ClassMaskAttribute": NodeLabelDef("ClassMaskAttribute", {"label": "str"}),
    "RelationClassReference": NodeLabelDef(
        "RelationClassReference", {"identifier": "str", "min": "int", "max": "str"}
    ),
    "Relation": NodeLabelDef("Relation", {"identifier": "str"}),
    "UseCase": NodeLabelDef("UseCase", {"name": "str"}),
    "Actor": NodeLabelDef("Actor", {"name": "str", "description": "str"}),
    "Event": NodeLabelDef("Event", {"name": "str"}),
    "Step": NodeLabelDef("Step", {"code": "str", "step_code": "str", "description": "str"}),
    "DomainNarrative": NodeLabelDef(
        "DomainNarrative", {"name": "str", "narrative": "str"}
    ),
    "FunctionalRequirement": NodeLabelDef(
        "FunctionalRequirement",
        {
            "code": "str",
            "description": "str",
            "objective": "str",
            "priority": "str",
            "actor_name": "str",
        },
    ),
    "NonFunctionalRequirement": NodeLabelDef(
        "NonFunctionalRequirement", {"code": "str", "description": "str"}
    ),
    "BusinessRule": NodeLabelDef("BusinessRule", {"code": "str", "description": "str"}),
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
    RelationshipDef("VALUED_BY", "ClassAttribute", "Enum", 1, 1),
    RelationshipDef("VALUED_BY", "ClassAttribute", "Class", 1, 1),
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
    RelationshipDef("SATISFIES", "Event", "FunctionalRequirement", 1, "*"),
    RelationshipDef("NEXT_STEP", "Step", "Step", 0, "*"),
    RelationshipDef("DEPENDS_ON", "FunctionalRequirement", "FunctionalRequirement", 0, "*"),
    RelationshipDef("APPLIES", "FunctionalRequirement", "BusinessRule", 0, "*"),
    RelationshipDef("MANIPULATES", "Step", "Action", 0, "*"),
    RelationshipDef("TARGETS_CLASS", "ClassManipulationAction", "Class", 0, "*"),
    RelationshipDef("TARGETS_ATTRIBUTE", "ClassManipulationAction", "ClassAttribute", 0, "*"),
    RelationshipDef("TARGETS_CLASS", "Action", "Class", 0, "*"),
    RelationshipDef("TARGETS_ATTRIBUTE", "Action", "ClassAttribute", 0, "*"),
    RelationshipDef("TARGETS_CLASS", "Decision", "Class", 0, "*"),
    RelationshipDef("TARGETS_ATTRIBUTE", "Decision", "ClassAttribute", 0, "*"),
    RelationshipDef("TARGETS_CLASS", "Read", "Class", 0, "*"),
    RelationshipDef("TARGETS_ATTRIBUTE", "Read", "ClassAttribute", 0, "*"),
    RelationshipDef("TARGETS_CLASS", "Create", "Class", 0, "*"),
    RelationshipDef("TARGETS_ATTRIBUTE", "Create", "ClassAttribute", 0, "*"),
    RelationshipDef("TARGETS_CLASS", "Update", "Class", 0, "*"),
    RelationshipDef("TARGETS_ATTRIBUTE", "Update", "ClassAttribute", 0, "*"),
    RelationshipDef("TARGETS_CLASS", "Delete", "Class", 0, "*"),
    RelationshipDef("TARGETS_ATTRIBUTE", "Delete", "ClassAttribute", 0, "*"),
    RelationshipDef("USES_MASK", "ReadWithFilter", "ClassMask", 0, "*"),
    RelationshipDef("HAS_TARGET", "GenerateGraphic", "GraphicClassTarget", 1, "*"),
    RelationshipDef("TARGETS_CLASS", "GraphicClassTarget", "Class", 1, 1),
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


def lineage(label: str) -> list[str]:
    """Return ``label`` followed by its ancestors, nearest first."""
    chain = [label]
    while chain[-1] in INHERITANCE_MAP:
        chain.append(INHERITANCE_MAP[chain[-1]])
    return chain


def _get_mandatory_edges(label: str) -> list[RelationshipDef]:
    """Get relationships where this label as source has min_cardinality >= 1.

    ``INHERITS`` edges are excluded: the hierarchy is intrinsic to the ontology
    (see ``INHERITANCE_MAP``), so callers are not expected to supply them.
    """
    return [
        r
        for r in RELATIONSHIP_DEFS
        if r.source == label and r.min_cardinality >= 1 and r.type != "INHERITS"
    ]
