from sqlalchemy.orm import Session

from app.models import AuditLog, User


def record(db: Session, actor: User | None, action: str, entity_id: int, **details):
    """Add an audit entry. It is saved together with the change it describes.

    The actor is None when the system does something by itself.
    The first part of the action is the kind of record: "user.updated" -> "user".
    Never pass passwords or other secrets in the details.
    """
    db.add(
        AuditLog(
            actor_id=actor.id if actor else None,
            action=action,
            entity_type=action.split(".")[0],
            entity_id=entity_id,
            details=details,
        )
    )
