"""Integration, RBAC permission, upload validation, and SLA workflow tests."""

from datetime import timedelta
import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify

from accounts.models import StaffProfile, User
from assignments.models import EscalationRule
from assignments.services import assign_complaint_to_staff, run_sla_escalation_check
from complaints.models import Comment, Complaint
from complaints.validators import validate_attachment_file
from departments.models import Category, Department


@pytest.fixture
def workflow_setup(db):
    dept = Department.objects.create(name="Digital Services", code="TECH", default_sla_hours=24)
    cat = Category.objects.create(
        name="IT & Portal Support",
        slug=slugify("IT & Portal Support"),
        department=dept,
        sla_hours=24,
    )
    citizen1 = User.objects.create_user(
        email="c1@icms.local", full_name="Citizen One", password="Password123!"
    )
    citizen2 = User.objects.create_user(
        email="c2@icms.local", full_name="Citizen Two", password="Password123!"
    )
    staff = User.objects.create_user(
        email="staff@icms.local",
        full_name="Tech Officer",
        password="Password123!",
        role=User.Role.STAFF,
    )
    StaffProfile.objects.create(user=staff, department=dept, job_title="Support Engineer")
    admin = User.objects.create_user(
        email="admin@icms.local",
        full_name="Admin User",
        password="Password123!",
        role=User.Role.ADMIN,
    )
    return {
        "dept": dept,
        "cat": cat,
        "citizen1": citizen1,
        "citizen2": citizen2,
        "staff": staff,
        "admin": admin,
    }


@pytest.mark.django_db
def test_rbac_isolation_and_internal_notes(client, workflow_setup):
    c1 = workflow_setup["citizen1"]
    c2 = workflow_setup["citizen2"]
    staff = workflow_setup["staff"]
    dept = workflow_setup["dept"]

    complaint = Complaint.objects.create(
        user=c1,
        title="Portal throws 500 error",
        description="Uploading a PDF crashes with HTTP 500.",
        department=dept,
    )
    assign_complaint_to_staff(complaint, staff, workflow_setup["admin"])
    Comment.objects.create(
        complaint=complaint,
        author=staff,
        message="INTERNAL_SECRET_NOTE: checking stack trace.",
        is_internal=True,
    )
    Comment.objects.create(
        complaint=complaint,
        author=staff,
        message="PUBLIC_REPLY: We are investigating your issue.",
        is_internal=False,
    )

    # Citizen 2 cannot view Citizen 1's complaint
    client.force_login(c2)
    resp = client.get(reverse("complaints:detail", args=[complaint.reference_no]))
    assert resp.status_code == 403

    # Citizen 1 cannot access admin workload or see internal note
    resp_admin = client.get(reverse("assignments:workload"))
    assert resp_admin.status_code == 403

    client.force_login(c1)
    resp_detail = client.get(reverse("complaints:detail", args=[complaint.reference_no]))
    assert resp_detail.status_code == 200
    body = resp_detail.content.decode()
    assert "PUBLIC_REPLY" in body
    assert "INTERNAL_SECRET_NOTE" not in body

    # Staff can view internal note and accept AI suggestion
    client.force_login(staff)
    resp_staff = client.get(reverse("complaints:detail", args=[complaint.reference_no]))
    assert "INTERNAL_SECRET_NOTE" in resp_staff.content.decode()


@pytest.mark.django_db
def test_file_upload_validation():
    bad_ext = SimpleUploadedFile("malware.exe", b"MZ...", content_type="application/octet-stream")
    with pytest.raises(ValidationError):
        validate_attachment_file(bad_ext)

    too_big = SimpleUploadedFile("huge.pdf", b"x" * (6 * 1024 * 1024), content_type="application/pdf")
    with pytest.raises(ValidationError):
        validate_attachment_file(too_big)

    good = SimpleUploadedFile("receipt.pdf", b"%PDF-1.4 test", content_type="application/pdf")
    validate_attachment_file(good)


@pytest.mark.django_db
def test_end_to_end_submit_accept_resolve_feedback_and_sla(client, workflow_setup):
    c1 = workflow_setup["citizen1"]
    staff = workflow_setup["staff"]
    admin = workflow_setup["admin"]

    client.force_login(c1)
    resp = client.post(
        reverse("complaints:create"),
        {
            "title": "Password reset email never arrives",
            "location_or_reference": "Login Portal",
            "description": "I requested password reset three times and received no email.",
        },
        follow=True,
    )
    assert resp.status_code == 200
    complaint = Complaint.objects.get(user=c1)
    assert complaint.reference_no.startswith("CMP-")
    assert complaint.latest_ai_prediction is not None

    # Staff accepts AI suggestion and resolves complaint
    client.force_login(staff)
    resp_accept = client.post(reverse("complaints:accept_ai", args=[complaint.reference_no]))
    assert resp_accept.status_code == 302
    complaint.refresh_from_db()
    assert complaint.latest_ai_prediction.accepted_by_staff is True

    resp_resolve = client.post(
        reverse("complaints:triage_update", args=[complaint.reference_no]),
        {
            "confirmed_category": complaint.confirmed_category_id or "",
            "confirmed_priority": "HIGH",
            "department": complaint.department_id or "",
            "status": Complaint.Status.RESOLVED,
            "resolution_notes": "SMTP relay fixed and tested.",
        },
    )
    assert resp_resolve.status_code == 302
    complaint.refresh_from_db()
    assert complaint.status == Complaint.Status.RESOLVED

    # Citizen submits CSAT feedback
    client.force_login(c1)
    resp_fb = client.post(
        reverse("complaints:feedback", args=[complaint.reference_no]),
        {"rating": 5, "comment": "Quick resolution!"},
    )
    assert resp_fb.status_code == 302
    complaint.refresh_from_db()
    assert complaint.feedback.rating == 5

    # SLA escalation check on an overdue open complaint
    EscalationRule.objects.create(
        name="Immediate Overdue Rule",
        hours_overdue_threshold=0,
        escalate_to_role=EscalationRule.EscalateRole.ADMIN,
    )
    overdue_case = Complaint.objects.create(
        user=c1,
        title="Overdue test case",
        description="Testing SLA escalation trigger.",
        department=workflow_setup["dept"],
        due_at=timezone.now() - timedelta(hours=2),
    )
    summary = run_sla_escalation_check(actor=admin)
    assert summary["overdue_count"] >= 1
    assert overdue_case.reference_no in summary["escalated_refs"]
