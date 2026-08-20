"""Ingestion service — orchestrates the rex payload ingestion pipeline.

Follows the ordered execution steps defined in
.claude/skills/rex-json-ingestion/SKILL.md
"""

from __future__ import annotations

import logging
from typing import Any
from uuid import uuid4

from app.ontology.validator import OntologyValidator, validate_label
from app.repositories.ingestion_repo import IngestionRepository
from app.schemas.ingestion import EventStepSchema, RexPayload

logger = logging.getLogger(__name__)

STEREOTYPE_TO_LABEL: dict[str, str] = {
    "entity": "Class",
    "enum": "Enum",
    "mask": "ClassMask",
    "primitive": "PrimitiveType",
    "relation": "Relation",
    "kind": "Class",
    "subkind": "Class",
}

# Lowercase attr_type → canonical seeded PrimitiveType name (case-insensitive).
_PRIMITIVE_CANONICAL: dict[str, str] = {
    "string": "String",
    "integer": "Integer",
    "boolean": "Boolean",
    "double": "Double",
    "float": "Double",
}
_PRIMITIVE_LOWER = frozenset(_PRIMITIVE_CANONICAL)


class IngestionService:
    """Orchestrates the rex payload ingestion pipeline."""

    def __init__(self, repo: IngestionRepository | None = None) -> None:
        self._repo = repo
        self.validator = OntologyValidator()

    def _get_repo(self) -> IngestionRepository:
        if self._repo is None:
            self._repo = IngestionRepository()
        return self._repo

    async def ingest(self, payload: RexPayload, mode: str = "async") -> dict[str, object]:
        job_id = str(uuid4())
        report: dict[str, Any] = {
            "job_id": job_id,
            "status": "completed",
            "nodes_created": {},
            "relationships_created": {},
            "violations": [],
            "warnings": [],
        }

        try:
            repo = self._get_repo()
            nodes_created: dict[str, int] = {}
            rels_created: dict[str, int] = {}

            # Step 1: Validate payload against ontology
            violations = self._validate_against_ontology(payload)
            if violations:
                report["violations"] = violations
                report["status"] = "failed"
                return report

            report["warnings"].extend(self._collect_step_warnings(payload))

            # Step 2-3: MERGE all Class / Enum / ClassMask / PrimitiveType nodes
            for cls in payload.class_models.classes:
                label = STEREOTYPE_TO_LABEL[cls.stereotype]
                if label == "Class":
                    await repo.merge_class_node(cls.name)
                elif label == "Enum":
                    await repo.merge_enum_node(cls.name)
                elif label == "ClassMask":
                    await repo.merge_class_mask_node(cls.name)
                elif label == "PrimitiveType":
                    await repo.merge_primitive_type_node(cls.name)
                nodes_created[label] = nodes_created.get(label, 0) + 1

            # Step 4: MERGE INHERITS edges (stereotype-derived + inheritances[])
            for cls in payload.class_models.classes:
                label = STEREOTYPE_TO_LABEL[cls.stereotype]
                if label == "Enum":
                    await repo.merge_inherits(cls.name, "Enum", "Type")
                    rels_created["INHERITS"] = rels_created.get("INHERITS", 0) + 1
                elif label == "ClassMask":
                    await repo.merge_inherits(cls.name, "ClassMask", "Class", cls.name)
                    rels_created["INHERITS"] = rels_created.get("INHERITS", 0) + 1
                elif label == "PrimitiveType":
                    await repo.merge_inherits(cls.name, "PrimitiveType", "Type")
                    rels_created["INHERITS"] = rels_created.get("INHERITS", 0) + 1

            for inh in payload.class_models.inheritances:
                await repo.merge_inherits(
                    inh.child_class_name, "Class", "Class", inh.parent_class_name
                )
                rels_created["INHERITS"] = rels_created.get("INHERITS", 0) + 1

            # Step 5-6: MERGE ClassAttribute + BELONGS_TO + VALUED_BY
            for cls in payload.class_models.classes:
                label = STEREOTYPE_TO_LABEL[cls.stereotype]
                for attr in cls.class_attributes:
                    await repo.merge_class_attribute(attr.name, cls.name, label)
                    rels_created["BELONGS_TO"] = rels_created.get("BELONGS_TO", 0) + 1
                    type_label = await self._resolve_type_label(attr.attr_type, payload)
                    if type_label:
                        canonical_type = self._canonical_type_name(attr.attr_type)
                        await repo.merge_valued_by(attr.name, canonical_type, type_label)
                        rels_created["VALUED_BY"] = rels_created.get("VALUED_BY", 0) + 1
                    nodes_created["ClassAttribute"] = nodes_created.get("ClassAttribute", 0) + 1

            # Step 7: MERGE Relation + RelationClassReference
            for assoc in payload.class_models.associations:
                await repo.merge_relation_and_references(assoc)
                nodes_created["Relation"] = nodes_created.get("Relation", 0) + 1
                nodes_created["RelationClassReference"] = (
                    nodes_created.get("RelationClassReference", 0) + 2
                )
                rels_created["HAS_REFERENCE"] = rels_created.get("HAS_REFERENCE", 0) + 2
                rels_created["REFERS_TO"] = rels_created.get("REFERS_TO", 0) + 2

            # Step 8: MERGE UseCase nodes (identifier = usecase name)
            for uc in payload.usecase_models.usecases:
                await repo.merge_use_case(uc.name, uc.name)
                nodes_created["UseCase"] = nodes_created.get("UseCase", 0) + 1

            # Step 9: MERGE Actor nodes from root actors[] (deduplicated by name)
            for actor in payload.actors:
                await repo.merge_actor(actor.name, actor.name, actor.description)
                nodes_created["Actor"] = nodes_created.get("Actor", 0) + 1

            # Step 10-11: MERGE Event + Step + edges
            for uc in payload.usecase_models.usecases:
                for event in uc.usecase_events:
                    eid = f"{uc.name}:{event.name}"
                    await repo.merge_event(eid, event.name)
                    nodes_created["Event"] = nodes_created.get("Event", 0) + 1

                    await repo.link_use_case_to_event(uc.name, eid)
                    rels_created["HAS_EVENT"] = rels_created.get("HAS_EVENT", 0) + 1

                    for actor_name in event.actor_name:
                        await repo.link_actor_to_event(actor_name, eid)
                        rels_created["TRIGGERS"] = rels_created.get("TRIGGERS", 0) + 1

                    for step in event.event_steps:
                        next_step_val = self._next_step_value(step)
                        await repo.merge_event_step(
                            step.step_code,
                            step.description,
                            step.category,
                            step.class_name,
                            next_step_val,
                        )
                        nodes_created["Step"] = nodes_created.get("Step", 0) + 1

                        await repo.link_event_to_step(eid, step.step_code, step.description)
                        rels_created["HAS_STEP"] = rels_created.get("HAS_STEP", 0) + 1

            report["nodes_created"] = nodes_created
            report["relationships_created"] = rels_created

        except Exception as exc:
            logger.exception("Ingestion pipeline failed")
            report["status"] = "failed"
            report["violations"].append(
                {
                    "code": "PIPELINE_ERROR",
                    "detail": str(exc),
                }
            )

        return report

    def _validate_against_ontology(self, payload: RexPayload) -> list[dict[str, str]]:
        """Validate all nodes and relationships in the payload against ontology."""
        violations: list[dict[str, str]] = []
        declared = {c.name for c in payload.class_models.classes}

        for cls in payload.class_models.classes:
            label = STEREOTYPE_TO_LABEL.get(cls.stereotype)
            if label is None:
                violations.append(
                    {
                        "code": "UNKNOWN_LABEL",
                        "source_path": f"class_models.classes[{cls.name}].stereotype",
                        "detail": f"Unknown stereotype '{cls.stereotype}' for class '{cls.name}'",
                    }
                )
                continue
            vs = validate_label(label)
            for v in vs:
                violations.append(
                    {
                        "code": v.code,
                        "source_path": f"class_models.classes[{cls.name}]",
                        "detail": v.detail,
                    }
                )
            for attr in cls.class_attributes:
                if (
                    attr.attr_type.lower() not in _PRIMITIVE_LOWER
                    and attr.attr_type not in declared
                ):
                    violations.append(
                        {
                            "code": "INVALID_PROPERTY",
                            "source_path": (
                                f"class_models.classes[{cls.name}].class_attributes"
                                f"[{attr.name}].attr_type"
                            ),
                            "detail": (
                                f"attr_type '{attr.attr_type}' does not reference "
                                "a declared class or primitive type"
                            ),
                        }
                    )

        for assoc in payload.class_models.associations:
            for ref_name in (assoc.src.class_name, assoc.tgt.class_name):
                if ref_name not in declared:
                    violations.append(
                        {
                            "code": "UNKNOWN_LABEL",
                            "source_path": (
                                f"class_models.associations[{assoc.src.class_name}"
                                f"->{assoc.tgt.class_name}]"
                            ),
                            "detail": f"Association references undeclared class '{ref_name}'",
                        }
                    )

        for inh in payload.class_models.inheritances:
            for ref_name in (inh.parent_class_name, inh.child_class_name):
                if ref_name not in declared:
                    violations.append(
                        {
                            "code": "UNKNOWN_LABEL",
                            "source_path": (
                                f"class_models.inheritances[{inh.child_class_name}"
                                f"->{inh.parent_class_name}]"
                            ),
                            "detail": f"Inheritance references undeclared class '{ref_name}'",
                        }
                    )

        return violations

    def _collect_step_warnings(self, payload: RexPayload) -> list[dict[str, str]]:
        """Warn when an event step references a class not declared in class_models."""
        warnings: list[dict[str, str]] = []
        declared = {c.name for c in payload.class_models.classes}
        for uc in payload.usecase_models.usecases:
            for event in uc.usecase_events:
                for step in event.event_steps:
                    if step.class_name and step.class_name not in declared:
                        warnings.append(
                            {
                                "code": "UNDECLARED_STEP_CLASS",
                                "source_path": (
                                    f"usecase_models.usecases[{uc.name}].usecase_events"
                                    f"[{event.name}].event_steps[{step.step_code}].class_name"
                                ),
                                "detail": (
                                    f"Step '{step.step_code}' references undeclared class "
                                    f"'{step.class_name}'; stored as informational metadata"
                                ),
                            }
                        )
        return warnings

    async def _resolve_type_label(self, attr_type: str, payload: RexPayload) -> str | None:
        """Resolve an attr_type to a Neo4j label."""
        if attr_type.lower() in _PRIMITIVE_LOWER:
            return "PrimitiveType"
        for cls in payload.class_models.classes:
            if cls.name == attr_type:
                label = STEREOTYPE_TO_LABEL.get(cls.stereotype, "Class")
                if label == "Enum":
                    return "Enum"
                return "Class"
        return None

    def _canonical_type_name(self, attr_type: str) -> str:
        """Normalize a primitive attr_type to its canonical seeded name."""
        return _PRIMITIVE_CANONICAL.get(attr_type.lower(), attr_type)

    def _next_step_value(self, step: EventStepSchema) -> str | None:
        """Resolve next_step: single value, or branching next_steps joined by comma."""
        if step.next_step is not None:
            return step.next_step
        if step.next_steps:
            return ",".join(step.next_steps)
        return None
