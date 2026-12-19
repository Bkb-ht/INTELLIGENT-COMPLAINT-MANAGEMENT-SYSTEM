"""Generate printable PDF case receipt and timeline summary for a complaint."""

from io import BytesIO
from django.http import HttpResponse
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def render_complaint_receipt_pdf(complaint) -> HttpResponse:
    """Build a downloadable PDF receipt for an individual complaint."""
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, title=f"Complaint Receipt {complaint.reference_no}")
    styles = getSampleStyleSheet()

    meta_rows = [
        ["Reference No", complaint.reference_no, "Status", complaint.get_status_display()],
        ["Submitted By", complaint.user.full_name, "Priority", complaint.get_confirmed_priority_display()],
        [
            "Department",
            complaint.department.name if complaint.department else "Pending Routing",
            "Category",
            complaint.confirmed_category.name if complaint.confirmed_category else "Under Review",
        ],
        [
            "Created At",
            complaint.created_at.strftime("%Y-%m-%d %H:%M UTC"),
            "Target SLA Due",
            complaint.due_at.strftime("%Y-%m-%d %H:%M UTC") if complaint.due_at else "—",
        ],
    ]
    meta_table = Table(meta_rows, colWidths=[95, 175, 95, 175])
    meta_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f1f5f9")),
                ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#f1f5f9")),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )

    elements = [
        Paragraph(f"Complaint Case Summary — {complaint.reference_no}", styles["Title"]),
        Spacer(1, 8),
        meta_table,
        Spacer(1, 14),
        Paragraph("Subject", styles["Heading3"]),
        Paragraph(complaint.title, styles["Normal"]),
        Spacer(1, 8),
        Paragraph("Description", styles["Heading3"]),
        Paragraph(complaint.description.replace("\n", "<br/>"), styles["Normal"]),
    ]

    if complaint.location_or_reference:
        elements.extend(
            [
                Spacer(1, 8),
                Paragraph("Location / Service Reference", styles["Heading3"]),
                Paragraph(complaint.location_or_reference, styles["Normal"]),
            ]
        )

    if complaint.resolution_notes:
        elements.extend(
            [
                Spacer(1, 8),
                Paragraph("Resolution Notes", styles["Heading3"]),
                Paragraph(complaint.resolution_notes.replace("\n", "<br/>"), styles["Normal"]),
            ]
        )

    history = list(complaint.status_history.select_related("changed_by").all())
    if history:
        elements.extend([Spacer(1, 12), Paragraph("Status Timeline", styles["Heading3"])])
        hist_rows = [["Timestamp (UTC)", "Transition", "Actor", "Note"]]
        for h in history:
            trans = f"{h.old_status} -> {h.new_status}" if h.old_status else h.new_status
            hist_rows.append(
                [
                    h.changed_at.strftime("%Y-%m-%d %H:%M"),
                    trans,
                    h.changed_by.full_name if h.changed_by else "System",
                    h.note[:60],
                ]
            )
        hist_table = Table(hist_rows, colWidths=[95, 130, 110, 205], repeatRows=1)
        hist_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f2537")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ]
            )
        )
        elements.append(hist_table)

    doc.build(elements)
    buf.seek(0)
    response = HttpResponse(buf.getvalue(), content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{complaint.reference_no}_summary.pdf"'
    return response
