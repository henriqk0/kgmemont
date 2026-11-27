"""Ingestion service — orchestrates the rex payload ingestion pipeline.

Follows the ordered execution steps defined in
.claude/skills/rex-json-ingestion/SKILL.md
"""

from __future__ import annotations

import logging
from uuid import uuid4

from app.core.exceptions import RepositoryError
from app.ontology.validator import OntologyValidator, validate_label
from app.repositories.ingestion_repo import IngestionRepository
from app.schemas.ingestion import PRIMITIVE_ALIASES, EventStepSchema, RexPayload, normalize_name

logger = logging.getLogger(__name__)

STEREOTYPE_TO_LABEL: dict[str, str] = {
    "entity": "Class",
    "enum": "Enum",
    "mask": "ClassMask",
    "primitive": "PrimitiveType",
    "relation": "Relation",
}

OPERATION_TYPE_TO_ACTION_LABEL: dict[str, str] = {
    "read": "Read",
    "create": "Create",
    "update": "Update",
    "delete": "Delete",
    "input": "Action",
    "output": "Action",
    "math": "Action",
}

_NODE_COUNTER_KEYS = [
    "DomainNarrative",
    "FunctionalRequirement",
    "BusinessRule",
    "Class",
    "Enum",
    "ClassMask",
    "PrimitiveType",
    "ClassAttribute",
    "Relation",
    "RelationClassReference",
    "UseCase",
    "Actor",
    "Event",
    "Step",
]

_REL_COUNTER_KEYS = [
    "DEPENDS_ON",
    "APPLIES",
    "INHERITS",
    "BELONGS_TO",
    "VALUED_BY",
    "HAS_REFERENCE",
    "REFERS_TO",
    "HAS_EVENT",
    "TRIGGERS",
    "SATISFIES",
    "HAS_STEP",
    "NEXT_STEP",
    "TARGETS_CLASS",
    "TARGETS_ATTRIBUTE",
]


def _new_counter(keys: list[str]) -> dict[str, int]:
    return dict.fromkeys(keys, 0)


class IngestionService:
    """Orchestrates the rex payload ingestion pipeline."""

    def __init__(self, repo: IngestionRepository | None = None) -> None:
        self.repo = repo or IngestionRepository()
        self.validator = OntologyValidator()

    async def ingest(
        self, payload: RexPayload, job_id: str | None = None
    ) -> dict[str, object]:
        """Run the full ordered ingestion pipeline. Returns the ingestion report.

        ``job_id`` is supplied by the route so the report matches the job
        persisted before the request was acked. Standalone callers (tests,
        scripts) get a fresh UUID.
        """
        job_id = job_id or str(uuid4())
        nodes_created: dict[str, int] = _new_counter(_NODE_COUNTER_KEYS)
        rels_created: dict[str, int] = _new_counter(_REL_COUNTER_KEYS)
        report: dict[str, object] = {
            "job_id": job_id,
            "status": "completed",
            "nodes_created": nodes_created,
            "relationships_created": rels_created,
            "violations": [],
            "warnings": [],
        }

        # Step 1 — Ontology validation (halt on violation)
        violations = self._validate_against_ontology(payload)
        if violations:
            report["violations"] = violations
            report["status"] = "failed"
            return report

        # Step 2 — Tolerant-reference warnings (diacritics / pseudo-attributes)
        report["warnings"] = self._collect_warnings(payload)

        try:
            # Step 3 — Domain narrative
            await self.repo.merge_domain_narrative(
                payload.narrative_models.domain_narrative.narrative
            )
            nodes_created["DomainNarrative"] += 1

            # Step 4 — Requirements: BR + FR nodes first, then DEPENDS_ON/APPLIES.
            # All FR nodes must exist before any link is materialized: DEPENDS_ON
            # can reference FRs merged later in the payload order, and a MATCH
            # against a missing node silently drops the edge on a cold start.
            for br in payload.requirement_models.business_rules:
                await self.repo.merge_business_rule(br.code, br.description)
                nodes_created["BusinessRule"] += 1
            for fr in payload.requirement_models.functional_requirements:
                await self.repo.merge_functional_requirement(
                    fr.code, fr.description, fr.objective, fr.priority, fr.actor_name
                )
                nodes_created["FunctionalRequirement"] += 1
            for fr in payload.requirement_models.functional_requirements:
                for dep_code in fr.depends_on_requirements_codes:
                    await self.repo.link_depends_on(fr.code, dep_code)
                    rels_created["DEPENDS_ON"] += 1
                for br_code in fr.apply_business_rules_codes:
                    await self.repo.link_applies(fr.code, br_code)
                    rels_created["APPLIES"] += 1

            # Step 5 — Class / Enum / ClassMask / PrimitiveType nodes
            for cls in payload.class_models.classes:
                label = self._stereotype_label(cls.stereotype)
                if label == "Class":
                    await self.repo.merge_class_node(cls.name)
                elif label == "Enum":
                    await self.repo.merge_enum_node(cls.name)
                elif label == "ClassMask":
                    await self.repo.merge_class_mask_node(cls.name)
                elif label == "PrimitiveType":
                    await self.repo.merge_primitive_type_node(cls.name)
                nodes_created[label] += 1

            # Step 6 — INHERITS edges (enum/mask/primitive → parent)
            for cls in payload.class_models.classes:
                label = self._stereotype_label(cls.stereotype)
                if label == "Enum":
                    await self.repo.merge_inherits(cls.name, "Enum", "Type")
                    rels_created["INHERITS"] += 1
                elif label == "ClassMask":
                    await self.repo.merge_inherits(cls.name, "ClassMask", "Class", cls.name)
                    rels_created["INHERITS"] += 1
                elif label == "PrimitiveType":
                    await self.repo.merge_inherits(cls.name, "PrimitiveType", "Type")
                    rels_created["INHERITS"] += 1

            # Step 7 — ClassAttribute + BELONGS_TO + VALUED_BY (+ enums from valid_values)
            for cls in payload.class_models.classes:
                for attr in cls.class_attributes:
                    await self.repo.merge_class_attribute(attr.name, cls.name)
                    rels_created["BELONGS_TO"] += 1
                    if attr.valid_values:
                        enum_name = f"{cls.name}.{attr.name}"
                        await self.repo.merge_enum_node(enum_name)
                        nodes_created["Enum"] += 1
                        await self.repo.merge_valued_by(attr.name, cls.name, enum_name, "Enum")
                        rels_created["VALUED_BY"] += 1
                    else:
                        resolved = self._resolve_attr_type(attr.attr_type, payload)
                        if resolved is not None:
                            type_label, type_name = resolved
                            await self.repo.merge_valued_by(
                                attr.name, cls.name, type_name, type_label
                            )
                            rels_created["VALUED_BY"] += 1
                    nodes_created["ClassAttribute"] += 1

            # Step 8 — Relation + RelationClassReference (one node per association)
            for assoc in payload.class_models.associations:
                await self.repo.merge_relation_and_references(assoc)
                nodes_created["Relation"] += 1
                nodes_created["RelationClassReference"] += 2
                rels_created["HAS_REFERENCE"] += 2
                rels_created["REFERS_TO"] += 2

            # Step 9 — Actor nodes (root list, keyed by name)
            for actor in payload.actors:
                await self.repo.merge_actor(actor.name, actor.description)
                nodes_created["Actor"] += 1

            # Step 10 — UseCase + Event nodes and edges (HAS_EVENT/TRIGGERS/SATISFIES)
            for uc in payload.usecase_models.usecases:
                await self.repo.merge_use_case(uc.name)
                nodes_created["UseCase"] += 1
                for event in uc.usecase_events:
                    await self.repo.merge_event(event.name)
                    nodes_created["Event"] += 1
                    await self.repo.link_use_case_to_event(uc.name, event.name)
                    rels_created["HAS_EVENT"] += 1
                    for actor_name in event.actor_name:
                        await self.repo.link_actor_to_event(actor_name, event.name)
                        rels_created["TRIGGERS"] += 1
                    for fr_code in event.functional_requirements_codes:
                        await self.repo.link_satisfies(event.name, fr_code)
                        rels_created["SATISFIES"] += 1

            # Step 11 — Steps: nodes, HAS_STEP, and TARGETS_* edges
            declared_classes = self._normalized_class_map(payload)
            declared_attrs = self._normalized_attribute_map(payload)
            step_targets: list[tuple[str, str]] = []
            for uc in payload.usecase_models.usecases:
                for event in uc.usecase_events:
                    for step in event.event_steps:
                        code = f"{event.name}:{step.step_code}"
                        action_label = self._resolve_action_label(step)
                        await self.repo.merge_step(
                            code, step.step_code, step.description, action_label
                        )
                        nodes_created["Step"] += 1
                        await self.repo.link_event_to_step(event.name, code)
                        rels_created["HAS_STEP"] += 1
                        for target_code in self._next_targets(step):
                            step_targets.append((code, f"{event.name}:{target_code}"))
                        if step.category is not None and step.category.attributes:
                            for ref, attr_names in step.category.attributes.items():
                                actual_class = declared_classes.get(normalize_name(ref))
                                if actual_class is None:
                                    continue  # already surfaced as a warning
                                await self.repo.link_target_class(code, actual_class)
                                rels_created["TARGETS_CLASS"] += 1
                                attr_map = declared_attrs.get(actual_class, {})
                                for attr_name in attr_names:
                                    actual_attr = attr_map.get(normalize_name(attr_name))
                                    if actual_attr is None:
                                        continue  # already surfaced as a warning
                                    await self.repo.link_target_attribute(
                                        code, actual_class, actual_attr
                                    )
                                    rels_created["TARGETS_ATTRIBUTE"] += 1

            # Step 11b — NEXT_STEP edges. Every Step node must exist before any
            # link is materialized: forward references point at steps that are
            # merged later in the same event, so linking in the previous loop
            # would silently drop edges.
            for from_code, to_code in step_targets:
                await self.repo.link_next_step(from_code, to_code)
                rels_created["NEXT_STEP"] += 1

        except Exception as exc:
            logger.exception("Ingestion pipeline failed")
            raise RepositoryError(str(exc)) from exc

        return report

    # -- Helpers ---------------------------------------------------------------

    @staticmethod
    def _stereotype_label(stereotype: str) -> str:
        return STEREOTYPE_TO_LABEL.get(stereotype, "Class")

    @staticmethod
    def _resolve_action_label(step: EventStepSchema) -> str:
        if step.category is None:
            return "Decision"
        return OPERATION_TYPE_TO_ACTION_LABEL.get(step.category.operation_type, "Action")

    @staticmethod
    def _next_targets(step: EventStepSchema) -> list[str]:
        if step.next_step is not None:
            return [step.next_step]
        return list(step.next_steps or [])

    @staticmethod
    def _normalized_class_map(payload: RexPayload) -> dict[str, str]:
        """Map normalize_name(class) -> actual declared class name."""
        return {normalize_name(cls.name): cls.name for cls in payload.class_models.classes}

    @staticmethod
    def _normalized_attribute_map(payload: RexPayload) -> dict[str, dict[str, str]]:
        """Map actual class name -> {normalize_name(attr) -> actual attr name}."""
        result: dict[str, dict[str, str]] = {}
        for cls in payload.class_models.classes:
            result[cls.name] = {
                normalize_name(attr.name): attr.name for attr in cls.class_attributes
            }
        return result

    def _resolve_attr_type(
        self, attr_type: str, payload: RexPayload
    ) -> tuple[str, str] | None:
        """Resolve an attr_type to (type_label, canonical_type_name) or None."""
        normalized = attr_type.strip().lower()
        if normalized in PRIMITIVE_ALIASES:
            return "PrimitiveType", PRIMITIVE_ALIASES[normalized]
        for cls in payload.class_models.classes:
            if cls.name == attr_type:
                label = self._stereotype_label(cls.stereotype)
                if label == "Enum":
                    return "Enum", cls.name
                return "Class", cls.name
        return None

    def _validate_against_ontology(self, payload: RexPayload) -> list[dict[str, str]]:
        """Validate payload constructs against the ontology registry.

        The Pydantic schema enforces most invariants at the boundary; this is a
        belt-and-braces pass for programmatic callers that bypass the schema.
        """
        violations: list[dict[str, str]] = []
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
            for v in validate_label(label):
                violations.append(
                    {
                        "code": v.code,
                        "source_path": f"class_models.classes[{cls.name}]",
                        "detail": v.detail,
                    }
                )
            for attr in cls.class_attributes:
                if attr.valid_values:
                    continue
                resolved = self._resolve_attr_type(attr.attr_type, payload)
                if resolved is None:
                    violations.append(
                        {
                            "code": "INVALID_PROPERTY",
                            "source_path": (
                                f"class_models.classes[{cls.name}]"
                                f".class_attributes[{attr.name}].attr_type"
                            ),
                            "detail": (
                                f"attr_type '{attr.attr_type}' does not reference a declared "
                                "class or primitive type"
                            ),
                        }
                    )
        return violations

    def _collect_warnings(self, payload: RexPayload) -> list[dict[str, str]]:
        """Surface tolerated references that could not be resolved to graph entities."""
        warnings: list[dict[str, str]] = []
        declared_classes = self._normalized_class_map(payload)
        declared_attrs = self._normalized_attribute_map(payload)

        for uc in payload.usecase_models.usecases:
            for event in uc.usecase_events:
                for step in event.event_steps:
                    if step.category is None or step.category.attributes is None:
                        continue
                    for ref, attr_names in step.category.attributes.items():
                        source_path = (
                            f"usecase_models.usecases[{uc.name}].usecase_events[{event.name}]"
                            f".event_steps[{step.step_code}].category.attributes[{ref}]"
                        )
                        actual_class = declared_classes.get(normalize_name(ref))
                        if actual_class is None:
                            warnings.append(
                                {
                                    "code": "UNKNOWN_CLASS_REFERENCE",
                                    "source_path": source_path,
                                    "detail": (
                                        f"Step '{step.step_code}' of event '{event.name}' "
                                        f"targets undeclared class '{ref}'."
                                    ),
                                }
                            )
                            continue
                        attr_map = declared_attrs.get(actual_class, {})
                        for attr_name in attr_names:
                            if normalize_name(attr_name) not in attr_map:
                                warnings.append(
                                    {
                                        "code": "UNKNOWN_ATTRIBUTE_REFERENCE",
                                        "source_path": f"{source_path}.{attr_name}",
                                        "detail": (
                                            f"Attribute '{attr_name}' is not declared on class "
                                            f"'{actual_class}' (targeted by step "
                                            f"'{step.step_code}')."
                                        ),
                                    }
                                )
        return warnings
