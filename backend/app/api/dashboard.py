from datetime import UTC, date, datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import extract, func, select, text
from sqlalchemy.orm import Session

from app.api.deps import DbSession, require_roles
from app.core.config import settings
from app.core.sla import FINISHED, is_open, is_overdue
from app.models import STAFF, Category, Incident, IncidentStatus, Priority
from app.schemas.dashboard import Dashboard, Day

DAYS_IN_CHART = 14
DAYS_IN_SUMMARY = 30

router = APIRouter(
    prefix="/dashboard",
    tags=["Dashboard"],
    dependencies=[Depends(require_roles(*STAFF))],
)


def local_day(moment):
    return func.date(func.timezone(settings.timezone, moment))


def count_open_by(db: Session, column, values) -> dict[str, int]:
    """Values without incidents are included as 0, so the charts keep their shape."""
    rows = db.execute(select(column, func.count()).where(is_open()).group_by(column))
    found = {value: count for value, count in rows}
    return {value: found.get(value, 0) for value in values}


def count_per_day(db: Session, column, since: datetime) -> dict[date, int]:
    rows = db.execute(
        select(local_day(column).label("day"), func.count())
        .where(column >= since)
        .group_by(text("day"))
    )
    return {day: count for day, count in rows}


@router.get("", response_model=Dashboard)
def get_dashboard(db: DbSession):
    now = datetime.now(UTC)

    def count(*conditions) -> int:
        return db.scalar(select(func.count()).select_from(Incident).where(*conditions))

    recent = Incident.resolved_at >= now - timedelta(days=DAYS_IN_SUMMARY)
    resolved = count(recent)
    seconds = (
        extract("epoch", Incident.resolved_at - Incident.created_at)
        - Incident.paused_seconds
    )
    average = db.scalar(select(func.avg(seconds)).where(recent))

    today = db.scalar(select(local_day(now)))
    days = [today - timedelta(days=ago) for ago in reversed(range(DAYS_IN_CHART))]
    # A little too early on purpose, because time zones differ from UTC.
    since = now - timedelta(days=DAYS_IN_CHART + 1)
    raised_on = count_per_day(db, Incident.created_at, since)
    resolved_on = count_per_day(db, Incident.resolved_at, since)

    return Dashboard(
        open=count(is_open()),
        unassigned=count(is_open(), Incident.assignee_id.is_(None)),
        overdue=count(is_overdue(now)),
        escalated=count(is_open(), Incident.escalated_at.is_not(None)),
        resolved=resolved,
        sla_met_percent=round(
            100
            * count(recent, Incident.resolved_at <= Incident.resolve_due_at)
            / resolved,
            1,
        )
        if resolved
        else None,
        average_hours=round(float(average) / 3600, 1) if resolved else None,
        open_by_status=count_open_by(
            db,
            Incident.status,
            [status for status in IncidentStatus if status not in FINISHED],
        ),
        open_by_priority=count_open_by(db, Incident.priority, Priority),
        open_by_category=count_open_by(db, Incident.category, Category),
        last_days=[
            Day(day=day, raised=raised_on.get(day, 0), resolved=resolved_on.get(day, 0))
            for day in days
        ],
    )
