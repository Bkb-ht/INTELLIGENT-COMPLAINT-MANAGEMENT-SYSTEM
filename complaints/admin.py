from django.contrib import admin
from .models import (
    AuditLog,
    Comment,
    Complaint,
    ComplaintAttachment,
    Feedback,
    StatusHistory,
    SystemConfiguration,
)


@admin.register(Complaint)
class ComplaintAdmin(admin.ModelAdmin):
    list_display = (
        "reference_no",
        "title",
        "user",
        "department",
        "confirmed_category",
        "confirmed_priority",
        "status",
        "is_overdue",
        "created_at",
    )
    list_filter = ("status", "confirmed_priority", "department", "is_overdue", "escalated")
    search_fields = ("reference_no", "title", "description", "user__email", "location_or_reference")
    readonly_fields = ("reference_no", "created_at", "updated_at")


@admin.register(ComplaintAttachment)
class ComplaintAttachmentAdmin(admin.ModelAdmin):
    list_display = ("original_filename", "complaint", "uploaded_by", "file_size", "uploaded_at")


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    list_display = ("complaint", "author", "is_internal", "is_info_request", "created_at")
    list_filter = ("is_internal", "is_info_request")


@admin.register(StatusHistory)
class StatusHistoryAdmin(admin.ModelAdmin):
    list_display = ("complaint", "old_status", "new_status", "changed_by", "changed_at")


@admin.register(Feedback)
class FeedbackAdmin(admin.ModelAdmin):
    list_display = ("complaint", "submitted_by", "rating", "created_at")


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "actor", "action", "target_type", "target_id")
    list_filter = ("action", "target_type")
    search_fields = ("action", "target_id", "actor__email")


@admin.register(SystemConfiguration)
class SystemConfigurationAdmin(admin.ModelAdmin):
    list_display = (
        "organization_name",
        "ai_confidence_threshold",
        "ai_duplicate_threshold",
        "auto_route_enabled",
        "email_notifications_enabled",
        "updated_at",
    )
