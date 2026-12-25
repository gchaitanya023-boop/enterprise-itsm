"""Every model is imported here so that Alembic can find all the tables."""

from app.models.audit_log import AuditLog
from app.models.department import Department
from app.models.incident import (
    Category,
    Impact,
    Incident,
    IncidentComment,
    IncidentStatus,
    Priority,
    Sla,
    Urgency,
)
from app.models.notification import Notification
from app.models.team import CategoryRoute, Team
from app.models.user import STAFF, Role, User

__all__ = [
    "STAFF",
    "AuditLog",
    "Category",
    "CategoryRoute",
    "Department",
    "Impact",
    "Incident",
    "IncidentComment",
    "IncidentStatus",
    "Notification",
    "Priority",
    "Role",
    "Sla",
    "Team",
    "Urgency",
    "User",
]
