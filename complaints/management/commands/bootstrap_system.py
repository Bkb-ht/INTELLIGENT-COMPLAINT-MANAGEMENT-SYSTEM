"""Production bootstrap command: creates SystemConfiguration, default departments/categories, and initial Super Admin."""

import os
from django.core.management.base import BaseCommand
from django.utils.text import slugify

from accounts.models import User
from ai_engine.classification.classifier import train_and_evaluate as train_cat
from ai_engine.priority.predictor import train_and_evaluate as train_prio
from complaints.models import SystemConfiguration
from departments.models import Category, Department


class Command(BaseCommand):
    help = "Initialize production SystemConfiguration, baseline AI models, and optional Super Admin."

    def handle(self, *args, **options):
        SystemConfiguration.get_solo()
        train_cat()
        train_prio()

        if not Department.objects.exists():
            defaults = [
                ("Finance & Billing", "FIN", 48, "Billing & Payments", 36),
                ("Public Utilities", "UTIL", 24, "Water & Sanitation", 24),
                ("Infrastructure & Works", "INFRA", 48, "Roads & Infrastructure", 36),
                ("Digital Services", "TECH", 24, "IT & Portal Support", 24),
                ("Health & Safety", "SAFE", 12, "Health & Safety", 12),
                ("Customer Relations", "CR", 48, "Staff Conduct & Service", 48),
            ]
            for d_name, d_code, d_sla, c_name, c_sla in defaults:
                dept = Department.objects.create(name=d_name, code=d_code, default_sla_hours=d_sla)
                Category.objects.create(
                    name=c_name,
                    slug=slugify(c_name),
                    department=dept,
                    sla_hours=c_sla,
                )

        admin_email = os.environ.get("ICMS_BOOTSTRAP_ADMIN_EMAIL", "").strip()
        admin_pass = os.environ.get("ICMS_BOOTSTRAP_ADMIN_PASSWORD", "").strip()
        if admin_email and admin_pass and not User.objects.filter(email=admin_email).exists():
            User.objects.create_superuser(
                email=admin_email,
                password=admin_pass,
                full_name=os.environ.get("ICMS_BOOTSTRAP_ADMIN_NAME", "System Administrator"),
            )
            self.stdout.write(self.style.SUCCESS(f"Created Super Admin: {admin_email}"))

        self.stdout.write(self.style.SUCCESS("Production bootstrap complete."))
