from datetime import date

from pydantic import BaseModel

from app.models import Category, IncidentStatus, Priority


class Day(BaseModel):
    day: date
    raised: int
    resolved: int


class Dashboard(BaseModel):
    open: int
    unassigned: int
    overdue: int
    escalated: int
    # About incidents resolved in the last 30 days. None if there were none.
    resolved: int
    sla_met_percent: float | None
    average_hours: float | None

    open_by_status: dict[IncidentStatus, int]
    open_by_priority: dict[Priority, int]
    open_by_category: dict[Category, int]
    last_days: list[Day]
