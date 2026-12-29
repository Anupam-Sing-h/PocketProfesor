from datetime import date, timedelta
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

MaterialKind = Literal["notes", "schedule", "mind-map"]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Explanation = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class MaterialModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class GenerationRequest(MaterialModel):
    content_id: UUID
    request_id: UUID


class NotesRequest(GenerationRequest):
    kind: Literal["notes"]


class SchedulePreferences(MaterialModel):
    goal: Explanation
    start_date: Annotated[date, Field(le=date.max - timedelta(days=84))]
    weekdays: Annotated[list[Annotated[int, Field(strict=True, ge=0, le=6)]], Field(min_length=1, max_length=7)]
    minutes: Annotated[int, Field(strict=True, ge=10, le=120)]
    session_count: Annotated[int, Field(strict=True, ge=1, le=12)]

    @field_validator("weekdays")
    @classmethod
    def distinct_weekdays(cls, days: list[int]) -> list[int]:
        if len(set(days)) != len(days):
            raise ValueError("Choose each weekday once")
        return days

    def session_dates(self) -> list[date]:
        return [day for offset in range(7 * self.session_count)
                if (day := self.start_date + timedelta(days=offset)).weekday() in self.weekdays][:self.session_count]


class ScheduleRequest(GenerationRequest):
    kind: Literal["schedule"]
    preferences: SchedulePreferences


class MindMapRequest(GenerationRequest):
    kind: Literal["mind-map"]


MaterialRequest = Annotated[NotesRequest | ScheduleRequest | MindMapRequest, Field(discriminator="kind")]


class CitedText(MaterialModel):
    text: Explanation
    sources: Annotated[list[Annotated[int, Field(strict=True, ge=0)]], Field(min_length=1, max_length=4)]


class NotesSection(MaterialModel):
    heading: Label
    points: Annotated[list[CitedText], Field(min_length=1, max_length=5)]


class Notes(MaterialModel):
    title: Label
    sections: Annotated[list[NotesSection], Field(min_length=1, max_length=6)]


class SessionTask(MaterialModel):
    title: Label
    task: CitedText


class ScheduleOutline(MaterialModel):
    title: Label
    sessions: Annotated[list[SessionTask], Field(min_length=1, max_length=12)]


class MindMapTopic(MaterialModel):
    label: Label
    explanation: CitedText


class MindMapBranch(MindMapTopic):
    children: Annotated[list[MindMapTopic], Field(max_length=4)]


class MindMap(MaterialModel):
    title: Label
    root: CitedText
    branches: Annotated[list[MindMapBranch], Field(min_length=1, max_length=5)]

    @model_validator(mode="after")
    def distinct_siblings(self):
        for topics in [self.branches, *(branch.children for branch in self.branches)]:
            if len({topic.label.casefold() for topic in topics}) != len(topics):
                raise ValueError("Repeated mind map topic")
        return self
