from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Incident, Notification, Role, User


def notify(
    db: Session,
    user_ids: Iterable[int | None],
    incident: Incident,
    message: str,
    actor: User | None,
):
    """Tell people about an incident, once each. Nobody is told what they did."""
    for user_id in set(user_ids) - {None, actor.id if actor else None}:
        db.add(
            Notification(
                user_id=user_id,
                incident_id=incident.id,
                message=f"{message}: {incident.title}",
            )
        )


def team_members(db: Session, team_id: int | None) -> list[int]:
    if team_id is None:
        return []
    return list(
        db.scalars(
            select(User.id).where(User.team_id == team_id, User.is_active.is_(True))
        )
    )


def managers(db: Session) -> list[int]:
    return list(
        db.scalars(
            select(User.id).where(User.role == Role.MANAGER, User.is_active.is_(True))
        )
    )
