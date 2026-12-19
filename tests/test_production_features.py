"""Tests for real-world production features: healthcheck, RBAC media downloads, PDF receipt, live AI preview, system config, and extended REST API."""

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.urls import reverse
from django.utils.text import slugify
from rest_framework.test import APIClient

from accounts.models import User
from complaints.models import Complaint, ComplaintAttachment, SystemConfiguration
from departments.models import Category, Department
from notifications.models import Notification


@pytest.mark.django_db
def test_health_endpoint(client):
    resp = client.get(reverse("health_check"))
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"
    assert resp.json()["database"] == "connected"


@pytest.mark.django_db
def test_protected_attachment_download_and_pdf_receipt(client):
    dept = Department.objects.create(name="Public Utilities", code="UTIL", default_sla_hours=24)
    owner = User.objects.create_user(
        email="owner@icms.local", full_name="Owner Citizen", password="Password123!"
    )
    other = User.objects.create_user(
        email="other@icms.local", full_name="Other Citizen", password="Password123!"
    )
    complaint = Complaint.objects.create(
        user=owner,
        title="Leaking pipe",
        description="Water leaking on street.",
        department=dept,
    )
    att = ComplaintAttachment.objects.create(
        complaint=complaint,
        uploaded_by=owner,
        file=SimpleUploadedFile("evidence.txt", b"leak proof", content_type="text/plain"),
        original_filename="evidence.txt",
        file_size=10,
    )

    # Other citizen is blocked from downloading attachment or PDF receipt
    client.force_login(other)
    assert client.get(
        reverse("complaints:download_attachment", args=[complaint.reference_no, att.pk])
    ).status_code == 403
    assert client.get(
        reverse("complaints:receipt_pdf", args=[complaint.reference_no])
    ).status_code == 403

    # Owner can download both
    client.force_login(owner)
    dl_resp = client.get(
        reverse("complaints:download_attachment", args=[complaint.reference_no, att.pk])
    )
    assert dl_resp.status_code == 200
    assert b"".join(dl_resp.streaming_content) == b"leak proof"

    pdf_resp = client.get(reverse("complaints:receipt_pdf", args=[complaint.reference_no]))
    assert pdf_resp.status_code == 200
    assert pdf_resp["Content-Type"] == "application/pdf"


@pytest.mark.django_db
def test_system_config_and_live_ai_preview(client):
    dept = Department.objects.create(name="Finance & Billing", code="FIN", default_sla_hours=48)
    Category.objects.create(
        name="Billing & Payments",
        slug=slugify("Billing & Payments"),
        department=dept,
        sla_hours=36,
    )
    citizen = User.objects.create_user(
        email="preview_cit@icms.local", full_name="Preview Citizen", password="Password123!"
    )
    superadmin = User.objects.create_user(
        email="preview_sa@icms.local",
        full_name="Super Admin",
        password="Password123!",
        role=User.Role.SUPER_ADMIN,
    )
    Complaint.objects.create(
        user=citizen,
        title="Double charge on invoice 778",
        description="My card was charged twice for monthly invoice 778.",
        department=dept,
    )

    # Citizen cannot open system config
    client.force_login(citizen)
    assert client.get(reverse("complaints:system_config")).status_code == 403

    # Live AI preview returns category & own duplicate match
    prev_resp = client.post(
        reverse("ai_engine:preview"),
        data='{"title": "Double charge on invoice 778", "description": "Card charged twice for invoice 778."}',
        content_type="application/json",
    )
    assert prev_resp.status_code == 200
    payload = prev_resp.json()
    assert payload["ready"] is True
    assert payload["predicted_category"] == "Billing & Payments"
    assert len(payload["own_similar_complaints"]) >= 1

    # Super Admin updates SystemConfiguration
    client.force_login(superadmin)
    cfg_resp = client.post(
        reverse("complaints:system_config"),
        {
            "organization_name": "Metro City Services",
            "ai_confidence_threshold": 0.65,
            "ai_duplicate_threshold": 0.40,
            "auto_route_enabled": "on",
            "email_notifications_enabled": "on",
        },
    )
    assert cfg_resp.status_code == 302
    cfg = SystemConfiguration.get_solo()
    assert cfg.organization_name == "Metro City Services"
    assert cfg.ai_confidence_threshold == 0.65


@pytest.mark.django_db
def test_extended_rest_api_and_cli_commands():
    dept = Department.objects.create(name="Digital Services", code="TECH", default_sla_hours=24)
    Category.objects.create(
        name="IT & Portal Support",
        slug=slugify("IT & Portal Support"),
        department=dept,
        sla_hours=24,
    )
    api = APIClient()

    # Self-registration via API
    reg = api.post(
        "/api/auth/register/",
        {
            "email": "new_api@icms.local",
            "full_name": "New API User",
            "phone": "555-0100",
            "password": "StrongPassword123!",
        },
        format="json",
    )
    assert reg.status_code == 201
    assert reg.data["role"] == "CITIZEN"

    token = api.post(
        "/api/auth/token/",
        {"email": "new_api@icms.local", "password": "StrongPassword123!"},
        format="json",
    ).data["access"]
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

    me = api.get("/api/auth/me/")
    assert me.status_code == 200
    assert me.data["email"] == "new_api@icms.local"

    comp = api.post(
        "/api/complaints/",
        {
            "title": "Login fails with 500 error",
            "description": "Portal returns 500 error on login screen.",
        },
        format="json",
    )
    assert comp.status_code == 201
    ref = comp.data["reference_no"]

    att = api.post(
        f"/api/complaints/{ref}/attachments/",
        {"file": SimpleUploadedFile("log.txt", b"500 trace", content_type="text/plain")},
        format="multipart",
    )
    assert att.status_code == 201

    notif = Notification.objects.filter(user__email="new_api@icms.local").first()
    assert notif is not None
    mark = api.post(f"/api/notifications/{notif.pk}/read/")
    assert mark.status_code == 200
    assert mark.data["is_read"] is True

    # Staff/Admin analytics summary API
    admin = User.objects.create_user(
        email="api_adm2@icms.local",
        full_name="API Admin 2",
        password="Password123!",
        role=User.Role.ADMIN,
    )
    api.force_authenticate(user=admin)
    analytics = api.get("/api/analytics/summary/")
    assert analytics.status_code == 200
    assert analytics.data["total"] >= 1

    # CLI commands execute cleanly
    call_command("check_sla_escalations")
    call_command("bootstrap_system")
