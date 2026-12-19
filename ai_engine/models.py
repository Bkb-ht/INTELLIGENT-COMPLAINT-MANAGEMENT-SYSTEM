"""AIPrediction model storing ML recommendations separately from confirmed operational fields."""

from django.db import models
from complaints.models import Complaint
from departments.models import Category, Department


class AIPrediction(models.Model):
    """Stores AI recommendations separately from staff-confirmed category and priority."""

    complaint = models.ForeignKey(
        Complaint,
        on_delete=models.CASCADE,
        related_name="ai_predictions",
    )
    predicted_category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="ai_predicted_complaints",
    )
    predicted_category_name = models.CharField(max_length=120, blank=True)
    category_confidence = models.FloatField(default=0.0)

    predicted_priority = models.CharField(
        max_length=16,
        choices=Complaint.Priority.choices,
        default=Complaint.Priority.MEDIUM,
    )
    priority_confidence = models.FloatField(default=0.0)
    priority_rule_triggered = models.CharField(max_length=160, blank=True)

    recommended_department = models.ForeignKey(
        Department,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="ai_recommended_complaints",
    )

    sentiment = models.CharField(max_length=20, default="Neutral")
    sentiment_score = models.FloatField(default=0.0)

    summary = models.TextField(blank=True)
    similar_complaints = models.JSONField(default=list, blank=True)

    needs_human_review = models.BooleanField(default=False, db_index=True)
    review_reason = models.CharField(max_length=255, blank=True)
    accepted_by_staff = models.BooleanField(default=False)
    model_version = models.CharField(max_length=64, default="v1.0-tfidf-logreg")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return (
            f"AI Prediction for {self.complaint.reference_no}: "
            f"{self.predicted_category_name} ({self.category_confidence:.0%}) / {self.predicted_priority}"
        )

    @property
    def category_confidence_pct(self) -> int:
        return int(round(self.category_confidence * 100))

    @property
    def priority_confidence_pct(self) -> int:
        return int(round(self.priority_confidence * 100))
