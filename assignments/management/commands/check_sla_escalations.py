"""Management command to run SLA overdue detection and escalation rules (for cron/scheduler)."""

from django.core.management.base import BaseCommand
from assignments.services import run_sla_escalation_check


class Command(BaseCommand):
    help = "Check all open complaints against SLA deadlines and trigger configured escalation rules."

    def handle(self, *args, **options):
        summary = run_sla_escalation_check(actor=None)
        self.stdout.write(
            self.style.SUCCESS(
                f"Checked {summary['checked']} open complaints: "
                f"{summary['overdue_count']} overdue, "
                f"{summary['escalated_count']} newly escalated ({summary['escalated_refs']})."
            )
        )
