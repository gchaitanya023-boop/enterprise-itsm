"""Every model is imported here so that Alembic can find all the tables."""

from app.models.audit_log import AuditLog
from app.models.department import Department
from app.models.user import Role, User

__all__ = ["AuditLog", "Department", "Role", "User"]
