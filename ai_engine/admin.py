from django.contrib import admin
from .models import AIPrediction


@admin.register(AIPrediction)
class AIPredictionAdmin(admin.ModelAdmin):
    list_display = (
        "complaint",
        "predicted_category_name",
        "category_confidence",
        "predicted_priority",
        "sentiment",
        "needs_human_review",
        "accepted_by_staff",
        "created_at",
    )
    list_filter = ("predicted_priority", "sentiment", "needs_human_review", "accepted_by_staff")
    search_fields = ("complaint__reference_no", "predicted_category_name")
