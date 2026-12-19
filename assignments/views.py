"""Views for assignment console, workload overview, and escalation rules."""

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.models import StaffProfile, User
from accounts.permissions import role_required
from complaints.models import Complaint
from .forms import EscalationRuleForm
from .models import Assignment, EscalationRule
from .services import assign_complaint_to_staff, run_sla_escalation_check, suggest_least_loaded_staff


@role_required("ADMIN", "SUPER_ADMIN")
def workload_overview_view(request):
    staff_profiles = StaffProfile.objects.select_related("user", "department").order_by(
        "department__name", "user__full_name"
    )
    unassigned_complaints = (
        Complaint.objects.filter(
            status__in=[Complaint.Status.SUBMITTED, Complaint.Status.UNDER_REVIEW]
        )
        .exclude(assignments__is_active=True)
        .select_related("department", "confirmed_category")
        .order_by("-created_at")
    )
    escalation_rules = EscalationRule.objects.select_related("department").all()
    recent_assignments = Assignment.objects.select_related(
        "complaint", "staff", "assigned_by"
    )[:25]
    return render(
        request,
        "assignments/workload_overview.html",
        {
            "staff_profiles": staff_profiles,
            "unassigned_complaints": unassigned_complaints,
            "escalation_rules": escalation_rules,
            "recent_assignments": recent_assignments,
            "rule_form": EscalationRuleForm(),
        },
    )


@role_required("ADMIN", "SUPER_ADMIN")
@require_POST
def auto_assign_complaint_view(request, reference_no: str):
    complaint = get_object_or_404(Complaint, reference_no=reference_no)
    staff_user = suggest_least_loaded_staff(complaint.department)
    if not staff_user:
        messages.warning(
            request,
            "No available staff with free capacity found for this department.",
        )
        return redirect("complaints:detail", reference_no=complaint.reference_no)

    assign_complaint_to_staff(
        complaint=complaint,
        staff_user=staff_user,
        assigned_by=request.user,
        note="Auto-assigned based on department & lowest active workload.",
    )
    messages.success(
        request,
        f"{complaint.reference_no} assigned to {staff_user.full_name}.",
    )
    next_url = request.POST.get("next")
    if next_url:
        return redirect(next_url)
    return redirect("complaints:detail", reference_no=complaint.reference_no)


@role_required("ADMIN", "SUPER_ADMIN")
@require_POST
def run_sla_check_view(request):
    summary = run_sla_escalation_check(actor=request.user)
    messages.info(
        request,
        f"SLA Check complete: {summary['checked']} open checked, "
        f"{summary['overdue_count']} overdue, {summary['escalated_count']} newly escalated.",
    )
    return redirect("assignments:workload")


@role_required("ADMIN", "SUPER_ADMIN")
@require_POST
def create_escalation_rule_view(request):
    form = EscalationRuleForm(request.POST)
    if form.is_valid():
        rule = form.save()
        messages.success(request, f"Escalation rule '{rule.name}' saved.")
    else:
        messages.error(request, "Could not save escalation rule. Please check the fields.")
    return redirect("assignments:workload")
