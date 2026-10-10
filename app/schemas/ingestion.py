"""Pydantic schemas for the rex JSON ingestion payload (v2 contract).

Based on .claude/skills/rex-json-ingestion/SKILL.md
"""

from __future__ import annotations

import unicodedata

from pydantic import BaseModel, Field, model_validator

# -- Primitive type aliases ---------------------------------------------------
# `attr_type` in the payload is case-insensitive; these aliases map to canonical
# Neo4j PrimitiveType node names (see app/repositories/migrations).

PRIMITIVE_ALIASES: dict[str, str] = {
    "string": "String",
    "text": "String",
    "integer": "Integer",
    "int": "Integer",
    "boolean": "Boolean",
    "bool": "Boolean",
    "double": "Double",
    "float": "Double",
}

ALLOWED_STEREOTYPES = frozenset({"entity", "enum", "mask", "primitive", "relation"})

OPERATION_TYPES = frozenset({"input", "output", "read", "create", "update", "delete", "math"})


def normalize_name(name: str) -> str:
    """Strip accents/diacritics and surrounding whitespace for tolerant lookups."""
    decomposed = unicodedata.normalize("NFKD", name)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).strip()


class QuestionSchema(BaseModel):
    question: str = ""
    # Business-specific extra keys (class_names / usecase_names) are tolerated.


# -- Narrative model ----------------------------------------------------------


class DomainNarrativeSchema(BaseModel):
    narrative: str = Field(..., min_length=1)


class NarrativeModelsSchema(BaseModel):
    domain_narrative: DomainNarrativeSchema
    questions: list[str] = []


# -- Requirement model --------------------------------------------------------


class FunctionalRequirementSchema(BaseModel):
    code: str = Field(..., min_length=1)
    description: str = ""
    actor_name: str = ""
    objective: str = ""
    depends_on_requirements_codes: list[str] = []
    apply_business_rules_codes: list[str] = []
    priority: str = ""


class NonFunctionalRequirementSchema(BaseModel):
    code: str = Field(..., min_length=1)
    description: str = ""


class BusinessRuleSchema(BaseModel):
    code: str = Field(..., min_length=1)
    description: str = ""


class RequirementModelsSchema(BaseModel):
    functional_requirements: list[FunctionalRequirementSchema] = []
    non_functional_requirements: list[NonFunctionalRequirementSchema] = []
    business_rules: list[BusinessRuleSchema] = []
    questions: list[QuestionSchema] = []


# -- Class model --------------------------------------------------------------


class ClassAttributeSchema(BaseModel):
    name: str = Field(..., min_length=1)
    attr_type: str = Field(..., min_length=1)
    is_multiple: bool
    valid_values: list[str] | None = None


class ClassSchema(BaseModel):
    name: str = Field(..., min_length=1)
    stereotype: str = Field(...)
    class_attributes: list[ClassAttributeSchema] = []

    @model_validator(mode="after")
    def normalize_stereotype(self) -> ClassSchema:
        normalized = self.stereotype.strip().lower()
        if normalized not in ALLOWED_STEREOTYPES:
            raise ValueError(
                f"Unknown stereotype '{self.stereotype}'. "
                f"Allowed: {sorted(ALLOWED_STEREOTYPES)}"
            )
        self.stereotype = normalized
        return self


class AssociationEndpoint(BaseModel):
    class_name: str = Field(..., min_length=1)
    class_min: int = Field(..., ge=0)
    class_max: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def max_gte_min(self) -> AssociationEndpoint:
        if self.class_max is not None and self.class_max < self.class_min:
            raise ValueError("class_max must be >= class_min")
        return self


class AssociationSchema(BaseModel):
    src: AssociationEndpoint
    tgt: AssociationEndpoint


class ClassModelsSchema(BaseModel):
    classes: list[ClassSchema] = []
    associations: list[AssociationSchema] = []
    relations: list[AssociationSchema] = []
    inheritances: list[dict[str, object]] = []
    questions: list[QuestionSchema] = []


# -- Use case model -----------------------------------------------------------


class StepCategorySchema(BaseModel):
    description: str | None = None
    attributes: dict[str, list[str]] | None = None
    operation_type: str = Field(...)

    @model_validator(mode="after")
    def normalize_operation_type(self) -> StepCategorySchema:
        normalized = self.operation_type.strip().lower()
        if normalized not in OPERATION_TYPES:
            raise ValueError(
                f"Unknown operation_type '{self.operation_type}'. "
                f"Allowed: {sorted(OPERATION_TYPES)}"
            )
        self.operation_type = normalized
        return self


class EventStepSchema(BaseModel):
    step_code: str = Field(..., min_length=1)
    description: str = ""
    next_step: str | None = None
    next_steps: list[str] | None = None
    category: StepCategorySchema | None = None

    @model_validator(mode="after")
    def exclusive_next(self) -> EventStepSchema:
        if self.next_step is not None and self.next_steps is not None:
            raise ValueError("Provide either 'next_step' or 'next_steps', not both.")
        return self


class UseCaseEventSchema(BaseModel):
    name: str = Field(..., min_length=1)
    functional_requirements_codes: list[str] = []
    event_steps: list[EventStepSchema] = []
    actor_name: list[str] = []


class UseCaseSchema(BaseModel):
    name: str = Field(..., min_length=1)
    usecase_events: list[UseCaseEventSchema] = []


class UseCaseModelsSchema(BaseModel):
    usecases: list[UseCaseSchema] = []
    questions: list[QuestionSchema] = []


# -- Actors -------------------------------------------------------------------


class ActorSchema(BaseModel):
    name: str = Field(..., min_length=1)
    description: str = ""


# -- Root payload -------------------------------------------------------------


class RexPayload(BaseModel):
    narrative_models: NarrativeModelsSchema
    requirement_models: RequirementModelsSchema
    class_models: ClassModelsSchema
    usecase_models: UseCaseModelsSchema
    actors: list[ActorSchema] = []

    @model_validator(mode="after")
    def validate_cross_refs(self) -> RexPayload:
        self._validate_relations_mirror()
        self._validate_association_refs()
        self._validate_attr_types()
        self._validate_behavior_refs()
        self._validate_step_flow()
        return self

    def _validate_relations_mirror(self) -> None:
        if self.class_models.relations:
            if self.class_models.relations != self.class_models.associations:
                raise ValueError(
                    "class_models.relations must mirror class_models.associations."
                )

    def _validate_association_refs(self) -> None:
        declared = {c.name for c in self.class_models.classes}
        for assoc in self.class_models.associations:
            for endpoint in (assoc.src, assoc.tgt):
                if endpoint.class_name not in declared:
                    raise ValueError(
                        f"Association references undeclared class '{endpoint.class_name}'. "
                        "Declare it in class_models.classes first."
                    )

    def _validate_attr_types(self) -> None:
        declared = {c.name for c in self.class_models.classes}
        for cls in self.class_models.classes:
            for attr in cls.class_attributes:
                normalized = attr.attr_type.strip().lower()
                if normalized in PRIMITIVE_ALIASES:
                    continue
                if attr.attr_type not in declared:
                    raise ValueError(
                        f"attr_type '{attr.attr_type}' on '{cls.name}.{attr.name}' "
                        "does not reference a declared class or primitive type."
                    )

    def _validate_behavior_refs(self) -> None:
        actor_names = {a.name for a in self.actors}
        fr_codes = {fr.code for fr in self.requirement_models.functional_requirements}
        br_codes = {br.code for br in self.requirement_models.business_rules}

        for fr in self.requirement_models.functional_requirements:
            for dep in fr.depends_on_requirements_codes:
                if dep not in fr_codes:
                    raise ValueError(
                        f"FunctionalRequirement '{fr.code}' depends on undeclared "
                        f"requirement '{dep}'."
                    )
            for br in fr.apply_business_rules_codes:
                if br not in br_codes:
                    raise ValueError(
                        f"FunctionalRequirement '{fr.code}' references undeclared "
                        f"business rule '{br}'."
                    )

        for uc in self.usecase_models.usecases:
            for event in uc.usecase_events:
                for actor_name in event.actor_name:
                    if actor_name not in actor_names:
                        raise ValueError(
                            f"Event '{event.name}' references undeclared actor "
                            f"'{actor_name}'."
                        )
                for code in event.functional_requirements_codes:
                    if code not in fr_codes:
                        raise ValueError(
                            f"Event '{event.name}' references undeclared functional "
                            f"requirement '{code}'."
                        )

    def _validate_step_flow(self) -> None:
        for uc in self.usecase_models.usecases:
            for event in uc.usecase_events:
                codes = [s.step_code for s in event.event_steps]
                if len(codes) != len(set(codes)):
                    raise ValueError(
                        f"Event '{event.name}' contains duplicate step_code values."
                    )
                for step in event.event_steps:
                    targets = []
                    if step.next_step is not None:
                        targets.append(step.next_step)
                    if step.next_steps:
                        targets.extend(step.next_steps)
                    for target in targets:
                        if target not in codes:
                            raise ValueError(
                                f"Event '{event.name}' step '{step.step_code}' "
                                f"references unknown next_step '{target}'."
                            )
