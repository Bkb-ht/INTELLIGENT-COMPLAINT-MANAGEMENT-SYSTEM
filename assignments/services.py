"""Assignment, workload balancing, and SLA escalation services."""

from datetime import timedelta
from django.db import transaction
from django.utils import timezone

from accounts.models import StaffProfile, User
from complaints.models import AuditLog, Complaint, StatusHistory
from notifications.models import Notification
from notifications.services import notify_user
from .models import Assignment, EscalationRule


def suggest_least_loaded_staff(department) -> User | None:
    """Return available staff member in department with lowest active case load."""
    profiles = StaffProfile.objects.select_related("user").filter(
        is_available=True,
        user__is_active=True,
        user__role=User.Role.STAFF,
    )
    if department:
        dept_profiles = profiles.filter(department=department)
        if dept_profiles.exists():
            profiles = dept_profiles

    candidates = []
    for profile in profiles:
        count = profile.active_case_count
        if count < profile.max_active_cases:
            candidates.append((count, profile.user))
    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0])
    return candidates[0][1]


@transaction.atomic
def assign_complaint_to_staff(
    complaint: Complaint,
    staff_user: User,
    assigned_by: User | None,
    note: str = "",
) -> Assignment:
    """Assign complaint to a staff member, deactivate previous active assignment, and notify."""
    complaint.assignments.filter(is_active=True).update(is_active=False)
    assignment = Assignment.objects.create(
        complaint=complaint,
        staff=staff_user,
        assigned_by=assigned_by,
        is_active=True,
        note=note,
    )

    staff_profile = getattr(staff_user, "staff_profile", None)
    if staff_profile and staff_profile.department and not complaint.department:
        complaint.department = staff_profile.department

    old_status = complaint.status
    if complaint.status in {Complaint.Status.SUBMITTED, Complaint.Status.UNDER_REVIEW}:
        complaint.status = Complaint.Status.ASSIGNED
        StatusHistory.objects.create(
            complaint=complaint,
            old_status=old_status,
            new_status=Complaint.Status.ASSIGNED,
            changed_by=assigned_by,
            note=f"Assigned to {staff_user.full_name}" + (f": {note}" if note else ""),
        )
    complaint.due_at = complaint.compute_due_at()
    complaint.save()

    notify_user(
        user=staff_user,
        title=f"Assigned complaint {complaint.reference_no}",
        message=f"You have been assigned '{complaint.title}' (Priority: {complaint.get_confirmed_priority_display()}).",
        complaint=complaint,
        level=Notification.Level.INFO,
        send_email=True,
    )
    if complaint.user_id != getattr(assigned_by, "id", None):
        notify_user(
            user=complaint.user,
            title=f"Update on {complaint.reference_no}",
            message=f"Your complaint has been assigned to {staff_user.full_name} for investigation.",
            complaint=complaint,
            level=Notification.Level.INFO,
        )
    AuditLog.record(
        actor=assigned_by,
        action="COMPLAINT_ASSIGNED",
        target_type="Complaint",
        target_id=complaint.reference_no,
        details={"staff_id": staff_user.pk, "staff_email": staff_user.email, "note": note},
    )
    return assignment


def run_sla_escalation_check(actor=None) -> dict:
    """Refresh overdue statuses across open complaints and escalate matching rules."""
    now = timezone.now()
    open_complaints = Complaint.objects.filter(
        status__in=list(Complaint.OPEN_STATUSES)
    ).select_related("department")

    overdue_count = 0
    escalated_refs = []
    rules = list(EscalationRule.objects.filter(active=True))

    for complaint in open_complaints:
        is_overdue = complaint.refresh_sla_state(save=True)
        if not is_overdue:
            continue
        overdue_count += 1
        if complaint.escalated or not complaint.due_at:
            continue

        overdue_hours = (now - complaint.due_at).total_seconds() / 3600.0
        matched_rule = None
        for rule in rules:
            if rule.department_id and rule.department_id != complaint.department_id:
                continue
            if rule.priority and rule.priority != complaint.confirmed_priority:
                continue
            if overdue_hours >= rule.hours_overdue_threshold:
                matched_rule = rule
                break

        if matched_rule:
            complaint.escalated = True
            complaint.escalated_at = now
            complaint.save(update_fields=["escalated", "escalated_at"])
            escalated_refs.append(complaint.reference_no)

            supervisors = User.objects.filter(
                is_active=True,
                role=matched_rule.escalate_to_role,
            )
            for sup in supervisors:
                notify_user(
                    user=sup,
                    title=f"SLA Escalation: {complaint.reference_no}",
                    message=(
                        f"Complaint '{complaint.title}' exceeded SLA by {overdue_hours:.1f}h "
                        f"and matched rule '{matched_rule.name}'."
                    ),
                    complaint=complaint,
                    level=Notification.Level.DANGER,
                    send_email=True,
                )
            AuditLog.record(
                actor=actor,
                action="COMPLAINT_ESCALATED",
                target_type="Complaint",
                target_id=complaint.reference_no,
                details={
                    "rule": matched_rule.name,
                    "overdue_hours": round(overdue_hours, 2),
                },
            )

    return {
        "checked": open_complaints.count(),
        "overdue_count": overdue_count,
        "escalated_count": len(escalated_refs),
        "escalated_refs": escalated_refs,
    }
