"""Pydantic schemas for the rex JSON ingestion payload.

Based on .claude/skills/rex-json-ingestion/SKILL.md
"""

from __future__ import annotations

from pydantic import BaseModel, Field, model_validator


class ClassAttributeSchema(BaseModel):
    name: str = Field(..., min_length=1)
    attr_type: str = Field(..., min_length=1)
    is_multiple: bool
    valid_values: list[str] | None = None


class ClassSchema(BaseModel):
    name: str = Field(..., min_length=1)
    stereotype: str = Field(..., pattern=r"^(entity|enum|mask|primitive|relation)$")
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


class ClassModelsSchema(BaseModel):
    classes: list[ClassSchema] = []
    associations: list[AssociationSchema] = []
    relations: list[dict] = []
    inheritances: list[dict] = []


class ActorSchema(BaseModel):
    id: int
    name: str = Field(..., min_length=1)
    description: str = ""


class UseCaseEventSchema(BaseModel):
    id: int
    name: str = Field(..., min_length=1)
    description: str = ""
    actor: ActorSchema


class UseCaseSchema(BaseModel):
    id: int
    name: str = Field(..., min_length=1)
    usecase_events: list[UseCaseEventSchema] = []


class UseCaseModelsSchema(BaseModel):
    usecases: list[UseCaseSchema] = []


class RexPayload(BaseModel):
    class_models: ClassModelsSchema
    usecase_models: UseCaseModelsSchema

    @model_validator(mode="after")
    def validate_association_class_refs(self) -> RexPayload:
        declared = {c.name for c in self.class_models.classes}
        for assoc in self.class_models.associations:
            for ref in (assoc.src.class_name, assoc.tgt.class_name):
                if ref not in declared:
                    raise ValueError(
                        f"Association references undeclared class '{ref}'. "
                        "Declare it in class_models.classes first."
                    )
        return self
