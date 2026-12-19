"""Assignment history and SLA escalation rule models."""

from django.conf import settings
from django.db import models

from complaints.models import Complaint
from departments.models import Department


class Assignment(models.Model):
    """Records current and historical staff assignments for a complaint."""

    complaint = models.ForeignKey(
        Complaint,
        on_delete=models.CASCADE,
        related_name="assignments",
    )
    staff = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="assignments_received",
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="assignments_made",
    )
    is_active = models.BooleanField(default=True, db_index=True)
    note = models.CharField(max_length=300, blank=True)
    assigned_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-assigned_at"]

    def __str__(self) -> str:
        status = "Active" if self.is_active else "Historical"
        return f"{self.complaint.reference_no} -> {self.staff.full_name} ({status})"


class EscalationRule(models.Model):
    """Configurable rule to escalate overdue complaints to supervisors/administrators."""

    class EscalateRole(models.TextChoices):
        ADMIN = "ADMIN", "Department / System Administrator"
        SUPER_ADMIN = "SUPER_ADMIN", "Super Administrator"

    name = models.CharField(max_length=120, unique=True)
    department = models.ForeignKey(
        Department,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="escalation_rules",
        help_text="Leave blank to apply across all departments.",
    )
    priority = models.CharField(
        max_length=16,
        choices=Complaint.Priority.choices,
        blank=True,
        help_text="Leave blank to apply to all priorities.",
    )
    hours_overdue_threshold = models.PositiveIntegerField(
        default=0,
        help_text="Escalate once a complaint is overdue by at least this many hours.",
    )
    escalate_to_role = models.CharField(
        max_length=20,
        choices=EscalateRole.choices,
        default=EscalateRole.ADMIN,
    )
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["hours_overdue_threshold", "name"]

    def __str__(self) -> str:
        return self.name
