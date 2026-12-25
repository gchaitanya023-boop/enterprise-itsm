from datetime import UTC, datetime

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.core.audit import record
from app.core.notify import managers, notify
from app.models import Incident, IncidentStatus, User

FINISHED = (IncidentStatus.RESOLVED, IncidentStatus.CLOSED)


def is_open():
    return Incident.status.not_in(FINISHED)


def is_overdue(now: datetime):
    """The database version of the rule in Incident.sla. On hold, time stands still."""
    clock = func.coalesce(Incident.on_hold_since, now)
    return and_(is_open(), Incident.resolve_due_at < clock)


def escalate(db: Session, incident: Incident, actor: User | None, reason: str):
    incident.escalated_at = datetime.now(UTC)
    record(db, actor, "incident.escalated", incident.id, reason=reason)
    people = [*managers(db), incident.assignee_id]
    notify(db, people, incident, "Escalated", actor)


def escalate_overdue(bind) -> int:
    """Escalate every incident whose SLA time has passed, and return how many.

    `skip_locked` lets several copies of the API do this without repeating work.
    """
    with Session(bind) as db:
        incidents = db.scalars(
            select(Incident)
            .where(is_overdue(datetime.now(UTC)), Incident.escalated_at.is_(None))
            .with_for_update(skip_locked=True)
        ).all()
        for incident in incidents:
            escalate(db, incident, None, "The time to resolve it has passed")
        db.commit()
        return len(incidents)
