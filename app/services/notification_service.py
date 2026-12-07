from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.db.session import utc_now
from app.models.ai_system import Notification


def create_notification(
    db: Session,
    *,
    user_id: int,
    notif_type: str,
    message: str,
) -> Notification:
    """Create an in-app notification for a user (FR-O8, FR-S6)."""
    notif = Notification(
        user_id=user_id,
        type=notif_type,
        message=message,
        is_read=False,
        created_at=utc_now(),
    )
    db.add(notif)
    return notif


def list_user_notifications(
    db: Session,
    user_id: int,
    unread_only: bool = False,
    limit: int = 50,
) -> list[Notification]:
    query = db.query(Notification).filter(Notification.user_id == user_id)
    if unread_only:
        query = query.filter(Notification.is_read.is_(False))
    return query.order_by(Notification.created_at.desc(), Notification.notification_id.desc()).limit(limit).all()


def get_unread_count(db: Session, user_id: int) -> int:
    return (
        db.query(Notification)
        .filter(Notification.user_id == user_id, Notification.is_read.is_(False))
        .count()
    )


def mark_notification_read(db: Session, user_id: int, notification_id: int) -> Notification:
    notif = (
        db.query(Notification)
        .filter(Notification.notification_id == notification_id, Notification.user_id == user_id)
        .first()
    )
    if not notif:
        raise NotFoundError("Notification not found.")
    notif.is_read = True
    db.commit()
    db.refresh(notif)
    return notif


def mark_all_notifications_read(db: Session, user_id: int) -> int:
    updated = (
        db.query(Notification)
        .filter(Notification.user_id == user_id, Notification.is_read.is_(False))
        .update({"is_read": True}, synchronize_session=False)
    )
    db.commit()
    return updated
