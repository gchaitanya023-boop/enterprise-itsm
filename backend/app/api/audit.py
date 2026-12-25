from enum import StrEnum
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import aliased

from app.api.deps import DbSession, require_roles
from app.models import AuditLog, Role, User
from app.schemas.audit import AuditPage

PAGE_SIZE = 25

router = APIRouter(
    prefix="/audit-logs",
    tags=["Audit log"],
    dependencies=[Depends(require_roles(Role.ADMIN))],
)


class Kind(StrEnum):
    LOGINS = "logins"
    USERS = "users"
    DEPARTMENTS = "departments"
    INCIDENTS = "incidents"
    TEAMS = "teams"


FILTERS = {
    Kind.LOGINS: or_(AuditLog.action.startswith("login."), AuditLog.action == "logout"),
    Kind.USERS: AuditLog.action.startswith("user."),
    Kind.DEPARTMENTS: AuditLog.action.startswith("department."),
    Kind.INCIDENTS: AuditLog.action.startswith("incident."),
    Kind.TEAMS: AuditLog.action.startswith("team."),
}


# There is deliberately no way to change or delete entries.
@router.get("", response_model=AuditPage)
def list_audit_logs(
    db: DbSession,
    kind: Kind | None = None,
    page: Annotated[int, Query(ge=1, le=100_000)] = 1,
):
    condition = FILTERS[kind] if kind else AuditLog.id > 0
    actor, target = aliased(User), aliased(User)
    rows = db.execute(
        select(AuditLog, actor.full_name, target.full_name)
        .outerjoin(actor, AuditLog.actor_id == actor.id)
        .outerjoin(
            target,
            and_(AuditLog.entity_type == "user", AuditLog.entity_id == target.id),
        )
        .where(condition)
        .order_by(AuditLog.id.desc())
        .limit(PAGE_SIZE)
        .offset((page - 1) * PAGE_SIZE)
    ).all()
    total = db.scalar(select(func.count()).select_from(AuditLog).where(condition))
    items = [
        {
            "id": entry.id,
            "created_at": entry.created_at,
            "action": entry.action,
            "actor_name": actor_name,
            "target_name": target_name,
            # "key" is only for counting login attempts.
            "details": {k: v for k, v in entry.details.items() if k != "key"},
        }
        for entry, actor_name, target_name in rows
    ]
    return {"items": items, "total": total, "page_size": PAGE_SIZE}
