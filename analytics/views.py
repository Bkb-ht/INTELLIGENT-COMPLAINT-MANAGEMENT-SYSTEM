"""Views for analytics dashboard and CSV/XLSX/PDF report exports."""

import json
from django.shortcuts import render
from accounts.permissions import role_required
from complaints.models import Complaint
from departments.models import Department
from .services import (
    compute_analytics_summary,
    export_complaints_csv,
    export_complaints_pdf,
    export_complaints_xlsx,
    filtered_complaints,
)


@role_required("STAFF", "ADMIN", "SUPER_ADMIN")
def analytics_dashboard_view(request):
    qs = filtered_complaints(request.GET)
    summary = compute_analytics_summary(qs)
    return render(
        request,
        "analytics/dashboard.html",
        {
            "summary": summary,
            "charts_json": json.dumps(summary["charts"]),
            "departments": Department.objects.filter(active=True),
            "status_choices": Complaint.Status.choices,
            "priority_choices": Complaint.Priority.choices,
            "filters": request.GET,
        },
    )


@role_required("STAFF", "ADMIN", "SUPER_ADMIN")
def export_csv_view(request):
    qs = filtered_complaints(request.GET)
    return export_complaints_csv(qs)


@role_required("STAFF", "ADMIN", "SUPER_ADMIN")
def export_xlsx_view(request):
    qs = filtered_complaints(request.GET)
    return export_complaints_xlsx(qs)


@role_required("STAFF", "ADMIN", "SUPER_ADMIN")
def export_pdf_view(request):
    qs = filtered_complaints(request.GET)
    summary = compute_analytics_summary(qs)
    return export_complaints_pdf(qs, summary)
