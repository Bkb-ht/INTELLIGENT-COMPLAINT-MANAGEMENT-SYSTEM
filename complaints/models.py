"""Complaint lifecycle models: Complaint, Attachment, Comment, StatusHistory, Feedback, AuditLog."""

from datetime import timedelta
import uuid
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction
from django.utils import timezone

from departments.models import Category, Department
from .validators import validate_attachment_file


def attachment_upload_path(instance, filename: str) -> str:
    ext = filename.split(".")[-1].lower() if "." in filename else "bin"
    safe_name = f"{uuid.uuid4().hex}.{ext}"
    return f"complaints/{instance.complaint.reference_no}/{safe_name}"


class Complaint(models.Model):
    """Primary complaint record with confirmed operational fields and SLA tracking."""

    class Status(models.TextChoices):
        SUBMITTED = "SUBMITTED", "Submitted"
        UNDER_REVIEW = "UNDER_REVIEW", "Under Review"
        ASSIGNED = "ASSIGNED", "Assigned"
        IN_PROGRESS = "IN_PROGRESS", "In Progress"
        WAITING_FOR_USER = "WAITING_FOR_USER", "Waiting for User"
        RESOLVED = "RESOLVED", "Resolved"
        CLOSED = "CLOSED", "Closed"

    class Priority(models.TextChoices):
        LOW = "LOW", "Low"
        MEDIUM = "MEDIUM", "Medium"
        HIGH = "HIGH", "High"
        CRITICAL = "CRITICAL", "Critical"

    PRIORITY_SLA_MULTIPLIER = {
        Priority.CRITICAL: 0.25,
        Priority.HIGH: 0.5,
        Priority.MEDIUM: 1.0,
        Priority.LOW: 1.5,
    }

    OPEN_STATUSES = {
        Status.SUBMITTED,
        Status.UNDER_REVIEW,
        Status.ASSIGNED,
        Status.IN_PROGRESS,
        Status.WAITING_FOR_USER,
    }

    reference_no = models.CharField(max_length=24, unique=True, db_index=True, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="complaints",
    )
    title = models.CharField(max_length=220)
    description = models.TextField()
    category_hint = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="hinted_complaints",
        help_text="Optional category selected by the complainant.",
    )
    confirmed_category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="confirmed_complaints",
    )
    confirmed_priority = models.CharField(
        max_length=16,
        choices=Priority.choices,
        default=Priority.MEDIUM,
        db_index=True,
    )
    department = models.ForeignKey(
        Department,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="complaints",
    )
    location_or_reference = models.CharField(
        max_length=180,
        blank=True,
        help_text="Address, ward, account number, or service reference.",
    )
    status = models.CharField(
        max_length=24,
        choices=Status.choices,
        default=Status.SUBMITTED,
        db_index=True,
    )
    resolution_notes = models.TextField(blank=True)
    due_at = models.DateTimeField(null=True, blank=True, db_index=True)
    is_overdue = models.BooleanField(default=False, db_index=True)
    escalated = models.BooleanField(default=False, db_index=True)
    escalated_at = models.DateTimeField(null=True, blank=True)
    reopened_count = models.PositiveIntegerField(default=0)
    resolved_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "confirmed_priority"]),
            models.Index(fields=["department", "status"]),
            models.Index(fields=["user", "created_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.reference_no} — {self.title}"

    @classmethod
    def generate_reference_no(cls) -> str:
        year = timezone.now().year
        prefix = f"CMP-{year}-"
        latest = (
            cls.objects.filter(reference_no__startswith=prefix)
            .order_by("-reference_no")
            .values_list("reference_no", flat=True)
            .first()
        )
        next_num = 1
        if latest:
            try:
                next_num = int(latest.split("-")[-1]) + 1
            except ValueError:
                next_num = cls.objects.count() + 1
        return f"{prefix}{next_num:05d}"

    def compute_due_at(self) -> timezone.datetime:
        base_hours = 48
        if self.confirmed_category:
            base_hours = self.confirmed_category.sla_hours
        elif self.department:
            base_hours = self.department.default_sla_hours
        elif self.category_hint:
            base_hours = self.category_hint.sla_hours
        multiplier = self.PRIORITY_SLA_MULTIPLIER.get(self.confirmed_priority, 1.0)
        hours = max(4, int(round(base_hours * multiplier)))
        anchor = self.created_at or timezone.now()
        return anchor + timedelta(hours=hours)

    def refresh_sla_state(self, save: bool = True) -> bool:
        """Update is_overdue flag based on due_at and current status."""
        if self.status in {self.Status.RESOLVED, self.Status.CLOSED}:
            overdue_now = False
        elif self.due_at:
            overdue_now = timezone.now() > self.due_at
        else:
            overdue_now = False
        changed = overdue_now != self.is_overdue
        if changed:
            self.is_overdue = overdue_now
            if save and self.pk:
                self.save(update_fields=["is_overdue"])
        return self.is_overdue

    @property
    def latest_ai_prediction(self):
        return self.ai_predictions.order_by("-created_at").first()

    @property
    def current_assignment(self):
        return self.assignments.filter(is_active=True).select_related("staff", "assigned_by").first()

    @property
    def is_open(self) -> bool:
        return self.status in self.OPEN_STATUSES

    def save(self, *args, **kwargs):
        if not self.reference_no:
            with transaction.atomic():
                self.reference_no = self.generate_reference_no()
        if not self.due_at:
            self.due_at = self.compute_due_at()
        super().save(*args, **kwargs)


class ComplaintAttachment(models.Model):
    """Evidence attachment linked to a complaint."""

    complaint = models.ForeignKey(
        Complaint,
        on_delete=models.CASCADE,
        related_name="attachments",
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="uploaded_attachments",
    )
    file = models.FileField(
        upload_to=attachment_upload_path,
        validators=[validate_attachment_file],
    )
    original_filename = models.CharField(max_length=255)
    file_size = models.PositiveIntegerField(default=0)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-uploaded_at"]

    def __str__(self) -> str:
        return f"{self.original_filename} ({self.complaint.reference_no})"


class Comment(models.Model):
    """Public replies or private internal staff notes on a complaint."""

    complaint = models.ForeignKey(
        Complaint,
        on_delete=models.CASCADE,
        related_name="comments",
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="complaint_comments",
    )
    message = models.TextField()
    is_internal = models.BooleanField(
        default=False,
        help_text="Internal notes are visible only to staff and administrators.",
    )
    is_info_request = models.BooleanField(
        default=False,
        help_text="Marks a staff request for additional information from the citizen.",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        scope = "Internal" if self.is_internal else "Public"
        return f"{scope} comment on {self.complaint.reference_no} by {self.author.full_name}"


class StatusHistory(models.Model):
    """Auditable chronological log of every status transition."""

    complaint = models.ForeignKey(
        Complaint,
        on_delete=models.CASCADE,
        related_name="status_history",
    )
    old_status = models.CharField(max_length=24, choices=Complaint.Status.choices, blank=True)
    new_status = models.CharField(max_length=24, choices=Complaint.Status.choices)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="status_changes",
    )
    note = models.CharField(max_length=300, blank=True)
    changed_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        verbose_name_plural = "Status histories"
        ordering = ["changed_at"]

    def __str__(self) -> str:
        return f"{self.complaint.reference_no}: {self.old_status or 'NEW'} -> {self.new_status}"


class Feedback(models.Model):
    """Post-resolution citizen satisfaction rating and comment."""

    complaint = models.OneToOneField(
        Complaint,
        on_delete=models.CASCADE,
        related_name="feedback",
    )
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="feedbacks",
    )
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.complaint.reference_no} — {self.rating}/5"


class AuditLog(models.Model):
    """System-wide audit trail for Super Administrators."""

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_logs",
    )
    action = models.CharField(max_length=80, db_index=True)
    target_type = models.CharField(max_length=80, blank=True)
    target_id = models.CharField(max_length=80, blank=True)
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"[{self.created_at:%Y-%m-%d %H:%M}] {self.action} ({self.target_type}:{self.target_id})"

    @classmethod
    def record(cls, actor, action: str, target_type: str = "", target_id: str = "", details: dict | None = None):
        return cls.objects.create(
            actor=actor if getattr(actor, "is_authenticated", False) else None,
            action=action,
            target_type=target_type,
            target_id=str(target_id),
            details=details or {},
        )


class SystemConfiguration(models.Model):
    """Singleton system-wide operational & AI configuration managed by Super Admins."""

    organization_name = models.CharField(max_length=150, default="ICMS Public & Customer Portal")
    ai_confidence_threshold = models.FloatField(
        default=0.55,
        validators=[MinValueValidator(0.1), MaxValueValidator(0.95)],
        help_text="Predictions below this confidence are flagged for human review.",
    )
    ai_duplicate_threshold = models.FloatField(
        default=0.35,
        validators=[MinValueValidator(0.1), MaxValueValidator(0.95)],
        help_text="Minimum cosine similarity to flag potentially duplicate complaints.",
    )
    auto_route_enabled = models.BooleanField(
        default=True,
        help_text="Automatically assign initial department when AI confidence meets threshold.",
    )
    email_notifications_enabled = models.BooleanField(
        default=True,
        help_text="Send email notifications for assignments, status updates, and SLA escalations.",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="system_config_updates",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "System Configuration"
        verbose_name_plural = "System Configuration"

    def __str__(self) -> str:
        return f"System Configuration ({self.organization_name})"

    @classmethod
    def get_solo(cls) -> "SystemConfiguration":
        obj, _ = cls.objects.get_or_create(
            pk=1,
            defaults={
                "ai_confidence_threshold": float(getattr(settings, "AI_CONFIDENCE_THRESHOLD", 0.55)),
                "ai_duplicate_threshold": float(getattr(settings, "AI_DUPLICATE_THRESHOLD", 0.35)),
            },
        )
        return obj
