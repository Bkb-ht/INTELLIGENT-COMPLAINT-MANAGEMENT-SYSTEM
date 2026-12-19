"""Notification dispatch helpers for in-app and optional async email alerts."""

import logging
from complaints.models import SystemConfiguration
from .models import Notification
from .tasks import send_notification_email_task

logger = logging.getLogger(__name__)


def notify_user(
    user,
    title: str,
    message: str,
    complaint=None,
    level: str = Notification.Level.INFO,
    send_email: bool = False,
) -> Notification | None:
    """Create an in-app notification and optionally dispatch an email via Celery."""
    if not user or not getattr(user, "is_active", False):
        return None
    notif = Notification.objects.create(
        user=user,
        complaint=complaint,
        title=title,
        message=message,
        level=level,
    )
    if send_email and user.email and getattr(user, "email_notifications_enabled", True):
        try:
            sys_cfg = SystemConfiguration.get_solo()
            if not sys_cfg.email_notifications_enabled:
                return notif
            send_notification_email_task.delay(
                recipient_email=user.email,
                subject=f"[ICMS] {title}",
                body=message,
            )
        except Exception as exc:
            logger.warning("Failed to enqueue email for %s: %s", user.email, exc)
    return notif
