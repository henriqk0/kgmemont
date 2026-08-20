"""Pydantic schemas for the rex JSON ingestion payload.

Based on .claude/skills/rex-json-ingestion/SKILL.md
"""

from __future__ import annotations

from pydantic import BaseModel, Field, model_validator


class QuestionSchema(BaseModel):
    question: str = Field(..., min_length=1)


class ClassAttributeSchema(BaseModel):
    name: str = Field(..., min_length=1)
    attr_type: str = Field(..., min_length=1)
    is_multiple: bool
    valid_values: list[str] | None = None


class ClassSchema(BaseModel):
    name: str = Field(..., min_length=1)
    stereotype: str = Field(..., pattern=r"^(entity|enum|mask|primitive|relation|kind|subkind)$")
    class_attributes: list[ClassAttributeSchema] = []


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


class InheritanceSchema(BaseModel):
    parent_class_name: str = Field(..., min_length=1)
    child_class_name: str = Field(..., min_length=1)


class ClassModelsSchema(BaseModel):
    classes: list[ClassSchema] = []
    associations: list[AssociationSchema] = []
    relations: list[AssociationSchema] = []
    inheritances: list[InheritanceSchema] = []
    questions: list[QuestionSchema] = []


class DomainNarrativeSchema(BaseModel):
    narrative: str = ""
    questions: list[QuestionSchema] = []


class NarrativeModelsSchema(BaseModel):
    domain_narrative: DomainNarrativeSchema = DomainNarrativeSchema()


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
    category: str = ""
    applies_on_requirements_codes: list[str] = []
    priority: str = ""


class BusinessRuleSchema(BaseModel):
    code: str = Field(..., min_length=1)
    description: str = ""


class RequirementModelsSchema(BaseModel):
    functional_requirements: list[FunctionalRequirementSchema] = []
    non_functional_requirements: list[NonFunctionalRequirementSchema] = []
    business_rules: list[BusinessRuleSchema] = []
    questions: list[QuestionSchema] = []


class ActorSchema(BaseModel):
    name: str = Field(..., min_length=1)
    description: str = ""


class EventStepSchema(BaseModel):
    step_code: str = Field(..., min_length=1)
    description: str = Field(..., min_length=1)
    class_name: str | None = None
    next_step: str | None = None
    next_steps: list[str] | None = None
    category: str | None = Field(
        default=None, pattern=r"^(input|create|read|update|success|failure|validation|output)$"
    )

    @model_validator(mode="after")
    def next_step_xor_next_steps(self) -> EventStepSchema:
        if self.next_step is not None and self.next_steps is not None:
            raise ValueError("Use either 'next_step' or 'next_steps', not both.")
        return self


class UseCaseEventSchema(BaseModel):
    name: str = Field(..., min_length=1)
    functional_requirements_codes: list[str] = []
    event_steps: list[EventStepSchema] = []
    actor_name: list[str] = []

    @model_validator(mode="after")
    def unique_step_codes(self) -> UseCaseEventSchema:
        codes = [s.step_code for s in self.event_steps]
        if len(codes) != len(set(codes)):
            raise ValueError("step_code values must be unique within an event.")
        return self


class UseCaseSchema(BaseModel):
    name: str = Field(..., min_length=1)
    usecase_events: list[UseCaseEventSchema] = []


class UseCaseModelsSchema(BaseModel):
    usecases: list[UseCaseSchema] = []
    questions: list[QuestionSchema] = []


class RexPayload(BaseModel):
    class_models: ClassModelsSchema
    usecase_models: UseCaseModelsSchema
    narrative_models: NarrativeModelsSchema = NarrativeModelsSchema()
    requirement_models: RequirementModelsSchema = RequirementModelsSchema()
    actors: list[ActorSchema] = []

    @model_validator(mode="after")
    def validate_association_class_refs(self) -> RexPayload:
        """Association and inheritance class_name references must resolve."""
        declared = {c.name for c in self.class_models.classes}
        for assoc in self.class_models.associations:
            for ref in (assoc.src.class_name, assoc.tgt.class_name):
                if ref not in declared:
                    raise ValueError(
                        f"Association references undeclared class '{ref}'. "
                        "Declare it in class_models.classes first."
                    )
        for inh in self.class_models.inheritances:
            for ref in (inh.parent_class_name, inh.child_class_name):
                if ref not in declared:
                    raise ValueError(
                        f"Inheritance references undeclared class '{ref}'. "
                        "Declare it in class_models.classes first."
                    )
        return self

    @model_validator(mode="after")
    def validate_actor_refs(self) -> RexPayload:
        """Event actor_name entries must reference declared root actors."""
        declared = {a.name for a in self.actors}
        for uc in self.usecase_models.usecases:
            for event in uc.usecase_events:
                for actor_name in event.actor_name:
                    if actor_name not in declared:
                        raise ValueError(
                            f"Event '{event.name}' references undeclared actor '{actor_name}'. "
                            "Declare it in actors first."
                        )
        return self
