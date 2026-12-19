from django.urls import path
from . import views

app_name = "assignments"

urlpatterns = [
    path("workload/", views.workload_overview_view, name="workload"),
    path("auto-assign/<str:reference_no>/", views.auto_assign_complaint_view, name="auto_assign"),
    path("sla-check/", views.run_sla_check_view, name="sla_check"),
    path("escalation-rules/create/", views.create_escalation_rule_view, name="create_rule"),
]
