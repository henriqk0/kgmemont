"""Ingestion service — orchestrates the rex payload ingestion pipeline.

Follows the ordered execution steps defined in
.claude/skills/rex-json-ingestion/SKILL.md
"""

from __future__ import annotations

import logging
from uuid import uuid4

from app.ontology.validator import OntologyValidator, validate_label
from app.repositories.ingestion_repo import IngestionRepository
from app.schemas.ingestion import RexPayload

logger = logging.getLogger(__name__)

STEREOTYPE_TO_LABEL: dict[str, str] = {
    "entity": "Class",
    "enum": "Enum",
    "mask": "ClassMask",
    "primitive": "PrimitiveType",
    "relation": "Relation",
}

_PRIMITIVE_TYPES = {"String", "Integer", "Boolean", "Double"}
_PRIMITIVE_LOWER = {t.lower() for t in _PRIMITIVE_TYPES}


class IngestionService:
    """Orchestrates the rex payload ingestion pipeline."""

    def __init__(self, repo: IngestionRepository | None = None) -> None:
        self._repo = repo
        self.validator = OntologyValidator()

    def _get_repo(self) -> IngestionRepository:
        if self._repo is None:
            self._repo = IngestionRepository()
        return self._repo

    async def ingest(self, payload: RexPayload, mode: str = "async") -> dict:
        job_id = str(uuid4())
        report: dict = {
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

            # Step 2-3: MERGE all Class / Enum / ClassMask / PrimitiveType nodes
            for cls in payload.class_models.classes:
                label = STEREOTYPE_TO_LABEL.get(cls.stereotype, "Class")
                if label == "Class":
                    await repo.merge_class_node(cls.name)
                elif label == "Enum":
                    await repo.merge_enum_node(cls.name)
                elif label == "ClassMask":
                    await repo.merge_class_mask_node(cls.name)
                elif label == "PrimitiveType":
                    await repo.merge_primitive_type_node(cls.name)
                nodes_created[label] = nodes_created.get(label, 0) + 1

            # Step 4: MERGE INHERITS edges
            for cls in payload.class_models.classes:
                label = STEREOTYPE_TO_LABEL.get(cls.stereotype, "Class")
                if label == "Enum":
                    await repo.merge_inherits(cls.name, "Enum", "Type")
                    rels_created["INHERITS"] = rels_created.get("INHERITS", 0) + 1
                elif label == "ClassMask":
                    await repo.merge_inherits(cls.name, "ClassMask", "Class", cls.name)
                    rels_created["INHERITS"] = rels_created.get("INHERITS", 0) + 1
                elif label == "PrimitiveType":
                    await repo.merge_inherits(cls.name, "PrimitiveType", "Type")
                    rels_created["INHERITS"] = rels_created.get("INHERITS", 0) + 1

            # Step 5-6: MERGE ClassAttribute + BELONGS_TO + VALUED_BY
            for cls in payload.class_models.classes:
                label = STEREOTYPE_TO_LABEL.get(cls.stereotype, "Class")
                for attr in cls.class_attributes:
                    await repo.merge_class_attribute(attr.name, cls.name, label)
                    rels_created["BELONGS_TO"] = rels_created.get("BELONGS_TO", 0) + 1
                    type_label = await self._resolve_type_label(attr.attr_type, payload)
                    if type_label:
                        canonical_type = attr.attr_type.capitalize()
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

            # Step 8: MERGE UseCase nodes
            for uc in payload.usecase_models.usecases:
                await repo.merge_use_case(str(uc.id), uc.name)
                nodes_created["UseCase"] = nodes_created.get("UseCase", 0) + 1

            # Step 9: MERGE Actor nodes (deduplicated by actor.id)
            seen_actor_ids: set[str] = set()
            for uc in payload.usecase_models.usecases:
                for event in uc.usecase_events:
                    actor = event.actor
                    aid = str(actor.id)
                    if aid not in seen_actor_ids:
                        await repo.merge_actor(aid, actor.name, actor.description)
                        nodes_created["Actor"] = nodes_created.get("Actor", 0) + 1
                        seen_actor_ids.add(aid)

            # Step 10-11: MERGE Event + Step + edges
            for uc in payload.usecase_models.usecases:
                for event in uc.usecase_events:
                    eid = str(event.id)
                    await repo.merge_event(eid, event.name)
                    nodes_created["Event"] = nodes_created.get("Event", 0) + 1

                    await repo.link_use_case_to_event(str(uc.id), eid)
                    rels_created["HAS_EVENT"] = rels_created.get("HAS_EVENT", 0) + 1

                    await repo.link_actor_to_event(str(event.actor.id), eid)
                    rels_created["TRIGGERS"] = rels_created.get("TRIGGERS", 0) + 1

                    await repo.merge_step(event.description)
                    nodes_created["Step"] = nodes_created.get("Step", 0) + 1

                    await repo.link_event_to_step(eid, event.description)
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

    def _validate_against_ontology(self, payload: RexPayload) -> list[dict]:
        """Validate all nodes and relationships in the payload against ontology."""
        violations: list[dict] = []
        seen_labels: set[str] = set()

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
            seen_labels.add(label)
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
                if attr.attr_type.lower() not in _PRIMITIVE_LOWER and attr.attr_type not in {
                    c.name for c in payload.class_models.classes
                }:
                    violations.append(
                        {
                            "code": "INVALID_PROPERTY",
                            "source_path": f"class_models.classes[{cls.name}].class_attributes[{attr.name}].attr_type",
                            "detail": f"attr_type '{attr.attr_type}' does not reference a declared class or primitive type",
                        }
                    )

        for assoc in payload.class_models.associations:
            for ref_name in (assoc.src.class_name, assoc.tgt.class_name):
                if ref_name not in {c.name for c in payload.class_models.classes}:
                    violations.append(
                        {
                            "code": "UNKNOWN_LABEL",
                            "source_path": f"class_models.associations[{assoc.src.class_name}->{assoc.tgt.class_name}]",
                            "detail": f"Association references undeclared class '{ref_name}'",
                        }
                    )

        return violations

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
