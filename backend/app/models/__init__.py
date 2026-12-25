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
from app.models.user import STAFF, Role, User

__all__ = [
    "STAFF",
    "AuditLog",
    "Category",
    "Department",
    "Impact",
    "Incident",
    "IncidentComment",
    "IncidentStatus",
    "Priority",
    "Role",
    "Sla",
    "Urgency",
    "User",
]
