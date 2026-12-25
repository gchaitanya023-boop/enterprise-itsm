from datetime import UTC, datetime, timedelta
from enum import StrEnum

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.team import Team
from app.models.user import User


class Category(StrEnum):
    HARDWARE = "hardware"
    SOFTWARE = "software"
    NETWORK = "network"
    EMAIL = "email"
    ACCESS = "access"
    OTHER = "other"


class Impact(StrEnum):
    """How many people are affected."""

    PERSON = "person"
    TEAM = "team"
    COMPANY = "company"


class Urgency(StrEnum):
    """How badly work is affected."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class Priority(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


# Priority = impact + urgency. Only a company-wide stop is critical.
PRIORITY_SCALE = (
    Priority.LOW,
    Priority.MEDIUM,
    Priority.HIGH,
    Priority.HIGH,
    Priority.CRITICAL,
)


def work_out_priority(impact: Impact, urgency: Urgency) -> Priority:
    return PRIORITY_SCALE[list(Impact).index(impact) + list(Urgency).index(urgency)]


class IncidentStatus(StrEnum):
    NEW = "new"
    IN_PROGRESS = "in_progress"
    ON_HOLD = "on_hold"
    RESOLVED = "resolved"
    CLOSED = "closed"


# The service level agreement (SLA): how quickly IT promises to act. The clock
# runs day and night, and stops while an incident is on hold.
RESPONSE_TIME = {
    Priority.LOW: timedelta(hours=8),
    Priority.MEDIUM: timedelta(hours=4),
    Priority.HIGH: timedelta(hours=1),
    Priority.CRITICAL: timedelta(minutes=15),
}
RESOLVE_TIME = {
    Priority.LOW: timedelta(hours=72),
    Priority.MEDIUM: timedelta(hours=24),
    Priority.HIGH: timedelta(hours=8),
    Priority.CRITICAL: timedelta(hours=4),
}


class Sla(StrEnum):
    ON_TRACK = "on_track"
    AT_RISK = "at_risk"  # less than a quarter of the time is left
    PAUSED = "paused"
    OVERDUE = "overdue"
    MET = "met"
    MISSED = "missed"


def one_of(column: str, values: type[StrEnum]) -> CheckConstraint:
    """The database accepts only the values listed in the enum."""
    allowed = ", ".join(f"'{value}'" for value in values)
    return CheckConstraint(f"{column} IN ({allowed})", name=column)


class Incident(Base):
    __tablename__ = "incidents"
    __table_args__ = (
        one_of("category", Category),
        one_of("impact", Impact),
        one_of("urgency", Urgency),
        one_of("priority", Priority),
        one_of("status", IncidentStatus),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(150))
    description: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(20))
    impact: Mapped[str] = mapped_column(String(20))
    urgency: Mapped[str] = mapped_column(String(20))
    priority: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(
        String(20), server_default=text("'new'"), index=True
    )
    resolution: Mapped[str | None] = mapped_column(Text)
    requester_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    assignee_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    team_id: Mapped[int | None] = mapped_column(
        ForeignKey("teams.id", ondelete="RESTRICT"), index=True
    )
    # Goes up with every change, so two people cannot overwrite each other's work.
    version: Mapped[int] = mapped_column(server_default=text("1"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    response_due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolve_due_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), index=True
    )
    on_hold_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paused_seconds: Mapped[int] = mapped_column(server_default=text("0"))
    escalated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    requester: Mapped[User] = relationship(foreign_keys=[requester_id])
    assignee: Mapped[User | None] = relationship(foreign_keys=[assignee_id])
    team: Mapped[Team | None] = relationship()

    @property
    def number(self) -> str:
        return f"INC-{self.id:05}"

    def set_deadlines(self):
        """Call after the priority or the paused time changes."""
        self.response_due_at = self.created_at + RESPONSE_TIME[self.priority]
        self.resolve_due_at = (
            self.created_at
            + RESOLVE_TIME[self.priority]
            + timedelta(seconds=self.paused_seconds)
        )

    def add_pause(self, since: datetime, until: datetime):
        """Time that does not count towards the SLA."""
        self.paused_seconds += max(0, int((until - since).total_seconds()))

    @property
    def sla(self) -> Sla:
        now = datetime.now(UTC)
        late = (self.resolved_at or self.on_hold_since or now) > self.resolve_due_at
        if self.resolved_at:
            return Sla.MISSED if late else Sla.MET
        if late:
            return Sla.OVERDUE
        if self.on_hold_since:
            return Sla.PAUSED
        if self.resolve_due_at - now < RESOLVE_TIME[self.priority] / 4:
            return Sla.AT_RISK
        return Sla.ON_TRACK

    @property
    def response_missed(self) -> bool:
        return (self.responded_at or datetime.now(UTC)) > self.response_due_at


class IncidentComment(Base):
    __tablename__ = "incident_comments"

    id: Mapped[int] = mapped_column(primary_key=True)
    incident_id: Mapped[int] = mapped_column(
        ForeignKey("incidents.id", ondelete="RESTRICT"), index=True
    )
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    body: Mapped[str] = mapped_column(Text)
    # Internal notes are for IT staff. The person who raised it never sees them.
    is_internal: Mapped[bool] = mapped_column(server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    author: Mapped[User] = relationship()
