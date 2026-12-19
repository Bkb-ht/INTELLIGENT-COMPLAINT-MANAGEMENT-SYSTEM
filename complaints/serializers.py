"""DRF serializers for complaints, AI predictions, comments, feedback, and departments."""

from rest_framework import serializers
from accounts.models import User
from ai_engine.models import AIPrediction
from assignments.models import Assignment
from departments.models import Category, Department
from notifications.models import Notification
from .models import Comment, Complaint, ComplaintAttachment, Feedback, StatusHistory


class UserRegistrationAPISerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8)

    class Meta:
        model = User
        fields = ["id", "email", "full_name", "phone", "password", "role"]
        read_only_fields = ["id", "role"]

    def create(self, validated_data):
        password = validated_data.pop("password")
        return User.objects.create_user(password=password, **validated_data)


class UserProfileAPISerializer(serializers.ModelSerializer):
    department = serializers.CharField(
        source="staff_profile.department.name", read_only=True, default=None
    )

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "full_name",
            "role",
            "phone",
            "organization_unit",
            "email_notifications_enabled",
            "department",
        ]
        read_only_fields = ["id", "email", "role", "department"]


class ComplaintAttachmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = ComplaintAttachment
        fields = ["id", "original_filename", "file_size", "uploaded_at"]


class DepartmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Department
        fields = ["id", "name", "code", "description", "default_sla_hours", "active"]


class CategorySerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(source="department.name", read_only=True)

    class Meta:
        model = Category
        fields = ["id", "name", "slug", "department", "department_name", "sla_hours", "active"]


class AIPredictionSerializer(serializers.ModelSerializer):
    recommended_department_name = serializers.CharField(
        source="recommended_department.name", read_only=True, default=None
    )

    class Meta:
        model = AIPrediction
        fields = [
            "id",
            "predicted_category",
            "predicted_category_name",
            "category_confidence",
            "predicted_priority",
            "priority_confidence",
            "priority_rule_triggered",
            "recommended_department",
            "recommended_department_name",
            "sentiment",
            "sentiment_score",
            "summary",
            "similar_complaints",
            "needs_human_review",
            "review_reason",
            "accepted_by_staff",
            "model_version",
            "created_at",
        ]


class CommentSerializer(serializers.ModelSerializer):
    author_name = serializers.CharField(source="author.full_name", read_only=True)
    author_role = serializers.CharField(source="author.role", read_only=True)

    class Meta:
        model = Comment
        fields = [
            "id",
            "author",
            "author_name",
            "author_role",
            "message",
            "is_internal",
            "is_info_request",
            "created_at",
        ]
        read_only_fields = ["author", "created_at"]


class StatusHistorySerializer(serializers.ModelSerializer):
    changed_by_name = serializers.CharField(source="changed_by.full_name", read_only=True, default="System")

    class Meta:
        model = StatusHistory
        fields = ["id", "old_status", "new_status", "changed_by_name", "note", "changed_at"]


class FeedbackSerializer(serializers.ModelSerializer):
    class Meta:
        model = Feedback
        fields = ["id", "rating", "comment", "created_at"]
        read_only_fields = ["created_at"]


class ComplaintSerializer(serializers.ModelSerializer):
    user_email = serializers.EmailField(source="user.email", read_only=True)
    user_name = serializers.CharField(source="user.full_name", read_only=True)
    department_name = serializers.CharField(source="department.name", read_only=True, default=None)
    confirmed_category_name = serializers.CharField(
        source="confirmed_category.name", read_only=True, default=None
    )
    latest_ai_prediction = AIPredictionSerializer(read_only=True)
    status_history = StatusHistorySerializer(many=True, read_only=True)
    feedback = FeedbackSerializer(read_only=True)

    class Meta:
        model = Complaint
        fields = [
            "id",
            "reference_no",
            "user",
            "user_email",
            "user_name",
            "title",
            "description",
            "category_hint",
            "confirmed_category",
            "confirmed_category_name",
            "confirmed_priority",
            "department",
            "department_name",
            "location_or_reference",
            "status",
            "resolution_notes",
            "due_at",
            "is_overdue",
            "escalated",
            "reopened_count",
            "resolved_at",
            "closed_at",
            "created_at",
            "updated_at",
            "latest_ai_prediction",
            "status_history",
            "feedback",
        ]
        read_only_fields = [
            "reference_no",
            "user",
            "is_overdue",
            "escalated",
            "reopened_count",
            "resolved_at",
            "closed_at",
            "created_at",
            "updated_at",
        ]


class ComplaintCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Complaint
        fields = ["title", "description", "category_hint", "location_or_reference"]


class NotificationSerializer(serializers.ModelSerializer):
    complaint_reference = serializers.CharField(
        source="complaint.reference_no", read_only=True, default=None
    )

    class Meta:
        model = Notification
        fields = ["id", "complaint_reference", "title", "message", "level", "is_read", "created_at"]
