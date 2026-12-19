"""DRF REST API, JWT authentication, and Analytics Export tests."""

import pytest
from django.urls import reverse
from django.utils.text import slugify
from rest_framework.test import APIClient

from accounts.models import User
from complaints.models import Complaint
from departments.models import Category, Department


@pytest.mark.django_db
def test_api_jwt_and_complaint_lifecycle():
    dept = Department.objects.create(name="Finance & Billing", code="FIN", default_sla_hours=48)
    Category.objects.create(
        name="Billing & Payments",
        slug=slugify("Billing & Payments"),
        department=dept,
        sla_hours=36,
    )
    citizen = User.objects.create_user(
        email="api_citizen@icms.local",
        full_name="API Citizen",
        password="Password123!",
    )
    admin = User.objects.create_user(
        email="api_admin@icms.local",
        full_name="API Admin",
        password="Password123!",
        role=User.Role.ADMIN,
    )

    api = APIClient()
    token_resp = api.post(
        "/api/auth/token/",
        {"email": "api_citizen@icms.local", "password": "Password123!"},
        format="json",
    )
    assert token_resp.status_code == 200
    access = token_resp.data["access"]

    api.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    create_resp = api.post(
        "/api/complaints/",
        {
            "title": "Charged twice on utility invoice #901",
            "description": "Double charge appeared on my card statement for invoice #901.",
            "location_or_reference": "Invoice #901",
        },
        format="json",
    )
    assert create_resp.status_code == 201
    ref = create_resp.data["reference_no"]
    assert create_resp.data["latest_ai_prediction"]["predicted_category_name"] == "Billing & Payments"

    # Citizen cannot call staff-only analyze endpoint
    forbidden_resp = api.post(f"/api/complaints/{ref}/analyze/")
    assert forbidden_resp.status_code == 403

    # Admin can analyze & update status
    api.force_authenticate(user=admin)
    analyze_resp = api.post(f"/api/complaints/{ref}/analyze/")
    assert analyze_resp.status_code == 200

    patch_resp = api.patch(
        f"/api/complaints/{ref}/",
        {"status": Complaint.Status.RESOLVED},
        format="json",
    )
    assert patch_resp.status_code == 200
    assert patch_resp.data["status"] == Complaint.Status.RESOLVED


@pytest.mark.django_db
def test_analytics_dashboard_and_exports(client):
    dept = Department.objects.create(name="Public Utilities", code="UTIL", default_sla_hours=24)
    citizen = User.objects.create_user(
        email="exp_cit@icms.local", full_name="Export Citizen", password="Password123!"
    )
    admin = User.objects.create_user(
        email="exp_adm@icms.local",
        full_name="Export Admin",
        password="Password123!",
        role=User.Role.ADMIN,
    )
    Complaint.objects.create(
        user=citizen,
        title="Broken hydrant on Pine",
        description="Fire hydrant leaking continuously.",
        department=dept,
    )

    client.force_login(admin)
    dash_resp = client.get(reverse("analytics:dashboard"))
    assert dash_resp.status_code == 200

    csv_resp = client.get(reverse("analytics:export_csv"))
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp["Content-Type"]
    assert "Broken hydrant on Pine" in csv_resp.content.decode()

    xlsx_resp = client.get(reverse("analytics:export_xlsx"))
    assert xlsx_resp.status_code == 200
    assert "spreadsheetml" in xlsx_resp["Content-Type"]

    pdf_resp = client.get(reverse("analytics:export_pdf"))
    assert pdf_resp.status_code == 200
    assert pdf_resp["Content-Type"] == "application/pdf"
