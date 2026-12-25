from fastapi import APIRouter, HTTPException
from sqlalchemy import func, select, update

from app.api.deps import CurrentUser, DbSession, RecordId
from app.models import Notification
from app.schemas.notification import NotificationList

NEWEST = 20

# Everyone sees only their own notifications.
router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("", response_model=NotificationList)
def list_notifications(db: DbSession, user: CurrentUser):
    mine = Notification.user_id == user.id
    items = db.scalars(
        select(Notification).where(mine).order_by(Notification.id.desc()).limit(NEWEST)
    ).all()
    unread = db.scalar(
        select(func.count())
        .select_from(Notification)
        .where(mine, Notification.read_at.is_(None))
    )
    return {"unread": unread, "items": items}


@router.post("/read-all", status_code=204)
def mark_all_read(db: DbSession, user: CurrentUser):
    db.execute(
        update(Notification)
        .where(Notification.user_id == user.id, Notification.read_at.is_(None))
        .values(read_at=func.now())
    )
    db.commit()


@router.post("/{notification_id}/read", status_code=204)
def mark_read(notification_id: RecordId, db: DbSession, user: CurrentUser):
    notification = db.get(Notification, notification_id)
    if notification is None or notification.user_id != user.id:
        raise HTTPException(404, "Notification not found")
    if notification.read_at is None:
        notification.read_at = func.now()
        db.commit()
