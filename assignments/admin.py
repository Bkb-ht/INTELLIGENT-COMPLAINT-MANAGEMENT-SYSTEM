from django.contrib import admin
from .models import Assignment, EscalationRule


@admin.register(Assignment)
class AssignmentAdmin(admin.ModelAdmin):
    list_display = ("complaint", "staff", "assigned_by", "is_active", "assigned_at")
    list_filter = ("is_active",)
    search_fields = ("complaint__reference_no", "staff__email", "staff__full_name")


@admin.register(EscalationRule)
class EscalationRuleAdmin(admin.ModelAdmin):
    list_display = ("name", "department", "priority", "hours_overdue_threshold", "escalate_to_role", "active")
    list_filter = ("active", "escalate_to_role")
