from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.models import Category, Impact, IncidentStatus, Priority, Sla, Urgency
from app.schemas.department import DepartmentOut as TeamOut
from app.schemas.user import MAX_ID, TeamId

Title = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=5,
        max_length=150,
        pattern=r"^[^\x00-\x1f]+$",
    ),
]
LongText = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=5000, pattern=r"^[^\x00]+$"
    ),
]


class IncidentCreate(BaseModel):
    title: Title
    description: LongText
    category: Category
    impact: Impact
    urgency: Urgency


class IncidentUpdate(BaseModel):
    version: int
    category: Category
    priority: Priority
    status: IncidentStatus
    assignee_id: Annotated[int, Field(ge=1, le=MAX_ID)] | None
    team_id: TeamId | None
    resolution: LongText | None = None


class CommentCreate(BaseModel):
    body: LongText
    is_internal: bool = False


class Reason(BaseModel):
    reason: LongText


class Person(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str


class IncidentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    number: str
    title: str
    category: Category
    priority: Priority
    status: IncidentStatus
    requester: Person
    assignee: Person | None
    team: TeamOut | None
    created_at: datetime
    sla: Sla
    resolve_due_at: datetime
    escalated_at: datetime | None


class IncidentPage(BaseModel):
    items: list[IncidentOut]
    total: int
    page_size: int


class CommentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    author: Person
    body: str
    is_internal: bool
    created_at: datetime


class HistoryOut(BaseModel):
    id: int
    created_at: datetime
    action: str
    actor_name: str | None
    details: dict[str, Any]


class IncidentFull(IncidentOut):
    description: str
    impact: Impact
    urgency: Urgency
    resolution: str | None
    version: int
    updated_at: datetime
    resolved_at: datetime | None
    closed_at: datetime | None
    response_due_at: datetime
    responded_at: datetime | None
    response_missed: bool


class IncidentDetail(IncidentFull):
    comments: list[CommentOut]
    history: list[HistoryOut]
