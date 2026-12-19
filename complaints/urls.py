from django.urls import path
from . import views

app_name = "complaints"

urlpatterns = [
    path("dashboard/", views.dashboard_view, name="dashboard"),
    path("", views.complaint_list_view, name="list"),
    path("submit/", views.complaint_create_view, name="create"),
    path("audit-logs/", views.audit_log_view, name="audit_logs"),
    path("system-config/", views.system_config_view, name="system_config"),
    path("<str:reference_no>/", views.complaint_detail_view, name="detail"),
    path("<str:reference_no>/receipt.pdf", views.download_receipt_pdf_view, name="receipt_pdf"),
    path(
        "<str:reference_no>/attachments/<int:attachment_id>/download/",
        views.download_attachment_view,
        name="download_attachment",
    ),
    path("<str:reference_no>/comment/", views.add_comment_view, name="add_comment"),
    path("<str:reference_no>/triage/", views.triage_update_view, name="triage_update"),
    path("<str:reference_no>/accept-ai/", views.accept_ai_suggestion_view, name="accept_ai"),
    path("<str:reference_no>/rerun-ai/", views.rerun_ai_view, name="rerun_ai"),
    path("<str:reference_no>/assign/", views.assign_staff_view, name="assign_staff"),
    path("<str:reference_no>/reopen/", views.reopen_complaint_view, name="reopen"),
    path("<str:reference_no>/feedback/", views.submit_feedback_view, name="feedback"),
]
