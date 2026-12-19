"""Analytics aggregation, KPI calculation, and report export helpers."""

import csv
from datetime import timedelta
from io import BytesIO
from django.db.models import Avg, Count, Q
from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from complaints.models import Complaint, Feedback


def filtered_complaints(params):
    qs = Complaint.objects.select_related(
        "user", "department", "confirmed_category"
    ).prefetch_related("ai_predictions")
    dept_id = params.get("department", "").strip()
    status = params.get("status", "").strip()
    priority = params.get("priority", "").strip()
    start_date = params.get("start_date", "").strip()
    end_date = params.get("end_date", "").strip()

    if dept_id.isdigit():
        qs = qs.filter(department_id=int(dept_id))
    if status:
        qs = qs.filter(status=status)
    if priority:
        qs = qs.filter(confirmed_priority=priority)
    if start_date:
        qs = qs.filter(created_at__date__gte=start_date)
    if end_date:
        qs = qs.filter(created_at__date__lte=end_date)
    return qs


def compute_analytics_summary(qs) -> dict:
    total = qs.count()
    open_count = qs.filter(status__in=list(Complaint.OPEN_STATUSES)).count()
    resolved_qs = qs.filter(resolved_at__isnull=False)
    resolved_count = qs.filter(
        status__in=[Complaint.Status.RESOLVED, Complaint.Status.CLOSED]
    ).count()
    overdue_count = qs.filter(is_overdue=True).count()
    reopened_count = qs.filter(reopened_count__gt=0).count()

    durations = [
        (resolved_at - created_at).total_seconds() / 3600.0
        for created_at, resolved_at in resolved_qs.values_list("created_at", "resolved_at")
    ]
    avg_resolution_hours = round(sum(durations) / len(durations), 1) if durations else 0.0
    overdue_rate = round((overdue_count / total) * 100, 1) if total else 0.0
    reopening_rate = round((reopened_count / total) * 100, 1) if total else 0.0

    avg_csat = Feedback.objects.filter(complaint__in=qs).aggregate(avg=Avg("rating"))["avg"]
    avg_csat = round(avg_csat, 2) if avg_csat else 0.0

    # Volume over last 14 days
    today = timezone.now().date()
    days = [today - timedelta(days=offset) for offset in range(13, -1, -1)]
    counts_by_day = {
        row["created_at__date"]: row["cnt"]
        for row in qs.filter(created_at__date__gte=days[0])
        .values("created_at__date")
        .annotate(cnt=Count("id"))
    }
    volume_labels = [d.strftime("%b %d") for d in days]
    volume_values = [counts_by_day.get(d, 0) for d in days]

    # Category distribution
    cat_rows = (
        qs.values("confirmed_category__name")
        .annotate(cnt=Count("id"))
        .order_by("-cnt")
    )
    category_labels = [row["confirmed_category__name"] or "Unconfirmed" for row in cat_rows]
    category_values = [row["cnt"] for row in cat_rows]

    # Priority breakdown
    prio_map = {
        row["confirmed_priority"]: row["cnt"]
        for row in qs.values("confirmed_priority").annotate(cnt=Count("id"))
    }
    priority_labels = ["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    priority_values = [prio_map.get(p, 0) for p in priority_labels]

    # Department workload
    dept_rows = (
        qs.values("department__name")
        .annotate(
            open_cnt=Count("id", filter=Q(status__in=list(Complaint.OPEN_STATUSES))),
            resolved_cnt=Count(
                "id",
                filter=Q(status__in=[Complaint.Status.RESOLVED, Complaint.Status.CLOSED]),
            ),
        )
        .order_by("department__name")
    )
    dept_labels = [row["department__name"] or "Unassigned" for row in dept_rows]
    dept_open = [row["open_cnt"] for row in dept_rows]
    dept_resolved = [row["resolved_cnt"] for row in dept_rows]

    return {
        "total": total,
        "open_count": open_count,
        "resolved_count": resolved_count,
        "overdue_count": overdue_count,
        "avg_resolution_hours": avg_resolution_hours,
        "overdue_rate": overdue_rate,
        "reopening_rate": reopening_rate,
        "avg_csat": avg_csat,
        "charts": {
            "volume": {"labels": volume_labels, "values": volume_values},
            "category": {"labels": category_labels, "values": category_values},
            "priority": {"labels": priority_labels, "values": priority_values},
            "department": {
                "labels": dept_labels,
                "open": dept_open,
                "resolved": dept_resolved,
            },
        },
    }


def export_complaints_csv(qs) -> HttpResponse:
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="icms_complaints_report.csv"'
    writer = csv.writer(response)
    writer.writerow(
        [
            "Reference No",
            "Title",
            "Complainant",
            "Department",
            "Category",
            "Priority",
            "Status",
            "Overdue",
            "AI Category",
            "AI Confidence",
            "Created At",
            "Resolved At",
        ]
    )
    for c in qs:
        ai = c.latest_ai_prediction
        writer.writerow(
            [
                c.reference_no,
                c.title,
                c.user.full_name,
                c.department.name if c.department else "",
                c.confirmed_category.name if c.confirmed_category else "",
                c.confirmed_priority,
                c.status,
                "Yes" if c.is_overdue else "No",
                ai.predicted_category_name if ai else "",
                f"{ai.category_confidence:.2f}" if ai else "",
                c.created_at.strftime("%Y-%m-%d %H:%M"),
                c.resolved_at.strftime("%Y-%m-%d %H:%M") if c.resolved_at else "",
            ]
        )
    return response


def export_complaints_xlsx(qs) -> HttpResponse:
    wb = Workbook()
    ws = wb.active
    ws.title = "Complaints Report"
    headers = [
        "Reference No",
        "Title",
        "Complainant",
        "Department",
        "Category",
        "Priority",
        "Status",
        "Overdue",
        "AI Category",
        "AI Confidence",
        "Created At",
        "Resolved At",
    ]
    ws.append(headers)
    for c in qs:
        ai = c.latest_ai_prediction
        ws.append(
            [
                c.reference_no,
                c.title,
                c.user.full_name,
                c.department.name if c.department else "",
                c.confirmed_category.name if c.confirmed_category else "",
                c.confirmed_priority,
                c.status,
                "Yes" if c.is_overdue else "No",
                ai.predicted_category_name if ai else "",
                round(ai.category_confidence, 2) if ai else "",
                c.created_at.strftime("%Y-%m-%d %H:%M"),
                c.resolved_at.strftime("%Y-%m-%d %H:%M") if c.resolved_at else "",
            ]
        )
    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    response = HttpResponse(
        buf.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = 'attachment; filename="icms_complaints_report.xlsx"'
    return response


def export_complaints_pdf(qs, summary: dict) -> HttpResponse:
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, title="ICMS Operational Summary")
    styles = getSampleStyleSheet()
    elements = [
        Paragraph("Intelligent Complaint Management System — Executive Summary", styles["Title"]),
        Spacer(1, 10),
        Paragraph(
            f"Total Complaints: {summary['total']} | Open: {summary['open_count']} | "
            f"Resolved/Closed: {summary['resolved_count']} | Overdue Rate: {summary['overdue_rate']}% | "
            f"Avg Resolution: {summary['avg_resolution_hours']}h | Avg CSAT: {summary['avg_csat']}/5",
            styles["Normal"],
        ),
        Spacer(1, 14),
    ]

    table_data = [["Reference", "Title", "Department", "Priority", "Status", "Overdue"]]
    for c in qs[:40]:
        table_data.append(
            [
                c.reference_no,
                (c.title[:36] + "...") if len(c.title) > 36 else c.title,
                c.department.code if c.department else "-",
                c.confirmed_priority,
                c.status,
                "YES" if c.is_overdue else "NO",
            ]
        )

    table = Table(table_data, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#102a43")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ]
        )
    )
    elements.append(table)
    doc.build(elements)
    buf.seek(0)
    response = HttpResponse(buf.getvalue(), content_type="application/pdf")
    response["Content-Disposition"] = 'attachment; filename="icms_summary_report.pdf"'
    return response
