from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

MaterialKind = Literal["notes"]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Explanation = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class MaterialModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MaterialRequest(MaterialModel):
    content_id: UUID
    request_id: UUID
    kind: MaterialKind


class CitedText(MaterialModel):
    text: Explanation
    sources: Annotated[list[Annotated[int, Field(strict=True, ge=0)]], Field(min_length=1, max_length=4)]


class NotesSection(MaterialModel):
    heading: Label
    points: Annotated[list[CitedText], Field(min_length=1, max_length=5)]


class Notes(MaterialModel):
    title: Label
    sections: Annotated[list[NotesSection], Field(min_length=1, max_length=6)]
