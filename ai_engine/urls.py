from django.urls import path
from . import views

app_name = "ai_engine"

urlpatterns = [
    path("insights/", views.ai_insights_view, name="insights"),
    path("retrain/", views.retrain_models_view, name="retrain"),
    path("preview/", views.live_triage_preview_view, name="preview"),
]
