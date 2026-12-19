"""Celery tasks for asynchronous email notification delivery."""

import logging
from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3, default_retry_delay=30)
def send_notification_email_task(self, recipient_email: str, subject: str, body: str) -> bool:
    """Send notification email via configured SMTP/console backend with retry."""
    if not recipient_email:
        return False
    try:
        send_mail(
            subject=subject,
            message=body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[recipient_email],
            fail_silently=False,
        )
        return True
    except Exception as exc:
        logger.warning("Email delivery error for %s: %s", recipient_email, exc)
        if not getattr(settings, "CELERY_TASK_ALWAYS_EAGER", True):
            raise self.retry(exc=exc)
        return False
