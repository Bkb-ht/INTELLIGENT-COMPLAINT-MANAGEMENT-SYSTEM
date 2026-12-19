"""Seed realistic departments, categories, users, escalation rules, and sample complaints."""

from datetime import timedelta
from django.core.management.base import BaseCommand
from django.utils import timezone
from django.utils.text import slugify

from accounts.models import StaffProfile, User
from ai_engine.classification.classifier import train_and_evaluate as train_cat
from ai_engine.pipeline import run_ai_triage
from ai_engine.priority.predictor import train_and_evaluate as train_prio
from assignments.models import EscalationRule
from assignments.services import assign_complaint_to_staff
from complaints.models import AuditLog, Comment, Complaint, Feedback, StatusHistory
from departments.models import Category, Department


class Command(BaseCommand):
    help = "Populate demo departments, categories, RBAC users, and realistic complaints."

    def handle(self, *args, **options):
        train_cat()
        train_prio()

        departments_spec = [
            ("Finance & Billing", "FIN", 48, "Billing disputes, refunds, invoices, and payment reconciliation.", "Billing & Payments", 36),
            ("Public Utilities", "UTIL", 24, "Water supply, sewer lines, sanitation, and waste collection.", "Water & Sanitation", 24),
            ("Infrastructure & Works", "INFRA", 48, "Roads, streetlights, sidewalks, traffic signals, and signage.", "Roads & Infrastructure", 36),
            ("Digital Services", "TECH", 24, "Online portal, authentication, APIs, and digital document access.", "IT & Portal Support", 24),
            ("Health & Safety", "SAFE", 12, "Electrical hazards, gas leaks, sanitation risks, and public safety.", "Health & Safety", 12),
            ("Customer Relations", "CR", 48, "Staff conduct, service quality, accessibility, and communications.", "Staff Conduct & Service", 48),
        ]

        dept_map = {}
        cat_map = {}
        for d_name, d_code, d_sla, d_desc, c_name, c_sla in departments_spec:
            dept, _ = Department.objects.get_or_create(
                code=d_code,
                defaults={
                    "name": d_name,
                    "default_sla_hours": d_sla,
                    "description": d_desc,
                    "active": True,
                },
            )
            cat, _ = Category.objects.get_or_create(
                name=c_name,
                defaults={
                    "slug": slugify(c_name),
                    "department": dept,
                    "sla_hours": c_sla,
                    "active": True,
                },
            )
            dept_map[d_code] = dept
            cat_map[c_name] = cat

        # Demo Users
        citizen, _ = User.objects.get_or_create(
            email="citizen@icms.local",
            defaults={"full_name": "Alex Rivera", "role": User.Role.CITIZEN, "phone": "+1-555-0142"},
        )
        citizen.set_password("DemoPass123!")
        citizen.save()

        citizen2, _ = User.objects.get_or_create(
            email="maya@icms.local",
            defaults={"full_name": "Maya Lin", "role": User.Role.CITIZEN, "phone": "+1-555-0198"},
        )
        citizen2.set_password("DemoPass123!")
        citizen2.save()

        staff_specs = [
            ("staff.util@icms.local", "Jordan Vance", "UTIL", "Utilities Case Officer"),
            ("staff.fin@icms.local", "Priya Nair", "FIN", "Billing Specialist"),
            ("staff.tech@icms.local", "Marcus Chen", "TECH", "Portal Support Engineer"),
            ("staff.safe@icms.local", "Elena Rostova", "SAFE", "Safety Inspector"),
        ]
        staff_users = {}
        for email, name, dept_code, title in staff_specs:
            u, _ = User.objects.get_or_create(
                email=email,
                defaults={"full_name": name, "role": User.Role.STAFF},
            )
            u.set_password("DemoPass123!")
            u.save()
            StaffProfile.objects.update_or_create(
                user=u,
                defaults={"department": dept_map[dept_code], "job_title": title, "is_available": True},
            )
            staff_users[dept_code] = u

        admin_user, _ = User.objects.get_or_create(
            email="admin@icms.local",
            defaults={"full_name": "Taylor Brooks", "role": User.Role.ADMIN, "is_staff": True},
        )
        admin_user.set_password("DemoPass123!")
        admin_user.save()

        superadmin, _ = User.objects.get_or_create(
            email="superadmin@icms.local",
            defaults={
                "full_name": "Morgan Patel",
                "role": User.Role.SUPER_ADMIN,
                "is_staff": True,
                "is_superuser": True,
            },
        )
        superadmin.set_password("DemoPass123!")
        superadmin.save()

        EscalationRule.objects.get_or_create(
            name="Critical SLA Immediate Escalation",
            defaults={
                "priority": Complaint.Priority.CRITICAL,
                "hours_overdue_threshold": 0,
                "escalate_to_role": EscalationRule.EscalateRole.SUPER_ADMIN,
                "active": True,
            },
        )
        EscalationRule.objects.get_or_create(
            name="Standard Overdue Supervisor Alert",
            defaults={
                "hours_overdue_threshold": 12,
                "escalate_to_role": EscalationRule.EscalateRole.ADMIN,
                "active": True,
            },
        )

        if Complaint.objects.exists():
            self.stdout.write(self.style.WARNING("Complaints already exist; skipping sample complaint seeding."))
            return

        samples = [
            {
                "user": citizen,
                "title": "Water main burst flooding Oak Avenue",
                "description": (
                    "A major water main burst outside 412 Oak Avenue at 6:15 AM. Water is flooding "
                    "the street and seeping toward nearby basements. Several households now have zero "
                    "tap water pressure. Immediate emergency shutoff crew needed."
                ),
                "location": "412 Oak Avenue, Ward 4",
                "status": Complaint.Status.IN_PROGRESS,
                "priority": Complaint.Priority.CRITICAL,
                "dept": "UTIL",
                "cat": "Water & Sanitation",
                "assign": "UTIL",
                "overdue_hours": 3,
            },
            {
                "user": citizen,
                "title": "Double charge on monthly utility invoice #4421",
                "description": (
                    "My bank statement shows two identical deductions of $148.50 on Monday for "
                    "invoice #4421. The online billing ledger only credits one payment. Please refund "
                    "the duplicate charge and confirm my balance is current."
                ),
                "location": "Invoice #4421",
                "status": Complaint.Status.ASSIGNED,
                "priority": Complaint.Priority.HIGH,
                "dept": "FIN",
                "cat": "Billing & Payments",
                "assign": "FIN",
                "overdue_hours": 0,
            },
            {
                "user": citizen2,
                "title": "500 Server Error when uploading PDF evidence on portal",
                "description": (
                    "Every time I attach a 1.8 MB PDF receipt on the submission page, the portal "
                    "crashes with a 500 Internal Server Error. Tried Chrome and Edge on desktop."
                ),
                "location": "Citizen Portal /submit",
                "status": Complaint.Status.WAITING_FOR_USER,
                "priority": Complaint.Priority.HIGH,
                "dept": "TECH",
                "cat": "IT & Portal Support",
                "assign": "TECH",
                "overdue_hours": 0,
            },
            {
                "user": citizen2,
                "title": "Exposed live electrical wires near Station Square",
                "description": (
                    "Storm wind knocked down a junction cover near Station Square bus bay 3, leaving "
                    "exposed live electrical wires hanging low over the pedestrian sidewalk."
                ),
                "location": "Station Square Bay 3",
                "status": Complaint.Status.SUBMITTED,
                "priority": Complaint.Priority.CRITICAL,
                "dept": "SAFE",
                "cat": "Health & Safety",
                "assign": None,
                "overdue_hours": 0,
            },
            {
                "user": citizen,
                "title": "Faded crosswalk paint outside community library",
                "description": (
                    "The pedestrian crosswalk markings in front of the Central Community Library have "
                    "nearly worn off and are hard for drivers to see at dusk. Requesting repainting."
                ),
                "location": "Central Community Library",
                "status": Complaint.Status.RESOLVED,
                "priority": Complaint.Priority.LOW,
                "dept": "INFRA",
                "cat": "Roads & Infrastructure",
                "assign": None,
                "overdue_hours": 0,
                "resolution_notes": "Road markings crew repainted high-visibility thermoplastic crosswalk stripes.",
                "feedback": (5, "Repainted within two days — looks super clear now. Thank you!"),
            },
        ]

        now = timezone.now()
        for item in samples:
            c = Complaint.objects.create(
                user=item["user"],
                title=item["title"],
                description=item["description"],
                location_or_reference=item["location"],
                department=dept_map[item["dept"]],
                confirmed_category=cat_map[item["cat"]],
                confirmed_priority=item["priority"],
                status=item["status"],
                resolution_notes=item.get("resolution_notes", ""),
            )
            StatusHistory.objects.create(
                complaint=c,
                old_status="",
                new_status=Complaint.Status.SUBMITTED,
                changed_by=item["user"],
                note="Complaint submitted.",
            )
            pred = run_ai_triage(c, apply_initial_routing=False)
            if item["assign"]:
                assign_complaint_to_staff(
                    c,
                    staff_users[item["assign"]],
                    admin_user,
                    note="Initial demo assignment.",
                )
            if item["status"] != Complaint.Status.SUBMITTED:
                c.status = item["status"]
                if item["status"] == Complaint.Status.RESOLVED:
                    c.resolved_at = now - timedelta(hours=2)
                    pred.accepted_by_staff = True
                    pred.save(update_fields=["accepted_by_staff"])
                c.save()
                StatusHistory.objects.create(
                    complaint=c,
                    old_status=Complaint.Status.SUBMITTED,
                    new_status=item["status"],
                    changed_by=admin_user,
                    note="Demo workflow progression.",
                )
            if item["overdue_hours"] > 0:
                c.due_at = now - timedelta(hours=item["overdue_hours"])
                c.is_overdue = True
                c.save(update_fields=["due_at", "is_overdue"])
            if "feedback" in item:
                rating, fb_comment = item["feedback"]
                Feedback.objects.create(
                    complaint=c,
                    submitted_by=item["user"],
                    rating=rating,
                    comment=fb_comment,
                )
            if item["status"] == Complaint.Status.WAITING_FOR_USER:
                Comment.objects.create(
                    complaint=c,
                    author=staff_users["TECH"],
                    message="Could you please share the exact timestamp and browser console error screenshot if available?",
                    is_internal=False,
                    is_info_request=True,
                )

        AuditLog.record(
            actor=superadmin,
            action="DEMO_DATA_SEEDED",
            target_type="System",
            target_id="ICMS",
            details={"complaints_seeded": len(samples)},
        )
        self.stdout.write(self.style.SUCCESS("Seeded demo data and trained AI models successfully."))
