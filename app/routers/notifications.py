from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from app.services.template_service import templates
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User, Notification
from app.services.time_service import get_utc_now, format_india_time

router = APIRouter(tags=["Notifications"])





def get_notification_access(request: Request, db: Session):
    user_id = request.session.get("user_id")

    if not user_id:
        return RedirectResponse(url="/login", status_code=303)

    user = db.query(User).filter(
        User.id == user_id,
        User.is_active == True
    ).first()

    if not user:
        request.session.clear()
        return RedirectResponse(
            url="/login?error=session_expired",
            status_code=303
        )

    return user


@router.get("/notifications")
def notification_list(
    request: Request,
    db: Session = Depends(get_db)
):
    user = get_notification_access(request, db)

    if isinstance(user, RedirectResponse):
        return user

    profile = user.company_profile if user.role == "company" else None

    notifications = db.query(Notification).filter(
        Notification.user_id == user.id
    ).order_by(
        Notification.created_at.desc(),
        Notification.id.desc()
    ).limit(50).all()

    unread_count = db.query(Notification).filter(
        Notification.user_id == user.id,
        Notification.is_read == False
    ).count()

    return templates.TemplateResponse(
        request=request,
        name="notifications.html",
        context={
            "request": request,
            "user": user,
            "role": user.role,
            "profile": profile,
            "notifications": notifications,
            "unread_count": unread_count
        }
    )


@router.post("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    user = get_notification_access(request, db)

    if isinstance(user, RedirectResponse):
        return user

    notification = db.query(Notification).filter(
        Notification.id == notification_id,
        Notification.user_id == user.id
    ).first()

    if notification and not notification.is_read:
        notification.is_read = True
        notification.read_at = get_utc_now()
        db.commit()

    return RedirectResponse(
        url="/notifications",
        status_code=303
    )


@router.post("/notifications/read-all")
def mark_all_notifications_read(
    request: Request,
    db: Session = Depends(get_db)
):
    user = get_notification_access(request, db)

    if isinstance(user, RedirectResponse):
        return user

    db.query(Notification).filter(
        Notification.user_id == user.id,
        Notification.is_read == False
    ).update(
        {
            Notification.is_read: True,
            Notification.read_at: get_utc_now()
        },
        synchronize_session=False
    )

    db.commit()

    return RedirectResponse(
        url="/notifications",
        status_code=303
    )


@router.post("/notifications/{notification_id}/open")
def open_notification(
    notification_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    user = get_notification_access(request, db)

    if isinstance(user, RedirectResponse):
        return user

    notification = db.query(Notification).filter(
        Notification.id == notification_id,
        Notification.user_id == user.id
    ).first()

    if not notification:
        return RedirectResponse(
            url="/notifications",
            status_code=303
        )

    if not notification.is_read:
        notification.is_read = True
        notification.read_at = get_utc_now()
        db.commit()

    action_url = notification.action_url

    if (
        action_url
        and action_url.startswith("/")
        and not action_url.startswith("//")
        and "\\" not in action_url
    ):
        return RedirectResponse(
            url=action_url,
            status_code=303
        )

    return RedirectResponse(
        url="/notifications",
        status_code=303
    )
