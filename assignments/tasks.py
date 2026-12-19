"""Celery periodic tasks for SLA overdue checks and escalations."""

from celery import shared_task
from .services import run_sla_escalation_check


@shared_task
def scheduled_sla_escalation_task() -> dict:
    """Periodic task triggered by Celery Beat to check overdue complaints and escalate."""
    return run_sla_escalation_check(actor=None)
