"""Views for role-specific dashboards, complaint lifecycle, AI review, and audit logs."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Avg, Count, Q
from django.http import FileResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import User
from accounts.permissions import (
    role_required,
    user_can_modify_complaint,
    user_can_view_complaint,
)
from ai_engine.models import AIPrediction
from ai_engine.pipeline import run_ai_triage
from assignments.forms import AssignStaffForm
from assignments.services import assign_complaint_to_staff
from departments.models import Category, Department
from notifications.models import Notification
from notifications.services import notify_user
from .forms import (
    CommentForm,
    ComplaintCreateForm,
    FeedbackForm,
    StaffTriageForm,
    SystemConfigurationForm,
    validate_uploaded_files,
)
from .models import (
    AuditLog,
    Comment,
    Complaint,
    ComplaintAttachment,
    Feedback,
    StatusHistory,
    SystemConfiguration,
)
from .pdf_receipt import render_complaint_receipt_pdf


def _scoped_complaints_queryset(user):
    """Return complaints visible to the given user role."""
    qs = Complaint.objects.select_related(
        "user",
        "department",
        "confirmed_category",
        "category_hint",
    ).prefetch_related("ai_predictions", "assignments__staff")

    if user.is_superuser or user.role in {User.Role.ADMIN, User.Role.SUPER_ADMIN}:
        return qs
    if user.role == User.Role.STAFF:
        staff_profile = getattr(user, "staff_profile", None)
        if staff_profile and staff_profile.department_id:
            return qs.filter(
                Q(assignments__staff=user, assignments__is_active=True)
                | Q(department_id=staff_profile.department_id)
                | Q(user=user)
            ).distinct()
        return qs.filter(
            Q(assignments__staff=user, assignments__is_active=True) | Q(user=user)
        ).distinct()
    return qs.filter(user=user)


@login_required
def dashboard_view(request):
    """Route authenticated users to their role-tailored dashboard."""
    user = request.user
    scoped = _scoped_complaints_queryset(user)

    # Refresh SLA overdue flags for open complaints in scope
    for comp in scoped.filter(status__in=list(Complaint.OPEN_STATUSES))[:100]:
        comp.refresh_sla_state(save=True)

    open_count = scoped.filter(status__in=list(Complaint.OPEN_STATUSES)).count()
    resolved_count = scoped.filter(
        status__in=[Complaint.Status.RESOLVED, Complaint.Status.CLOSED]
    ).count()
    overdue_count = scoped.filter(is_overdue=True).count()
    total_count = scoped.count()

    if user.is_citizen:
        waiting_count = scoped.filter(status=Complaint.Status.WAITING_FOR_USER).count()
        recent_complaints = scoped[:8]
        return render(
            request,
            "complaints/dashboard_citizen.html",
            {
                "total_count": total_count,
                "open_count": open_count,
                "resolved_count": resolved_count,
                "waiting_count": waiting_count,
                "recent_complaints": recent_complaints,
            },
        )

    if user.role == User.Role.STAFF:
        my_assigned = scoped.filter(
            assignments__staff=user,
            assignments__is_active=True,
        ).distinct()
        needs_review = scoped.filter(
            ai_predictions__needs_human_review=True,
            ai_predictions__accepted_by_staff=False,
        ).distinct()[:6]
        return render(
            request,
            "complaints/dashboard_staff.html",
            {
                "total_count": total_count,
                "open_count": open_count,
                "resolved_count": resolved_count,
                "overdue_count": overdue_count,
                "my_assigned_count": my_assigned.filter(
                    status__in=list(Complaint.OPEN_STATUSES)
                ).count(),
                "my_assigned": my_assigned[:8],
                "needs_review": needs_review,
                "recent_complaints": scoped[:8],
            },
        )

    # Admin & Super Admin dashboard
    unassigned_count = (
        scoped.filter(status__in=[Complaint.Status.SUBMITTED, Complaint.Status.UNDER_REVIEW])
        .exclude(assignments__is_active=True)
        .count()
    )
    needs_review_count = (
        AIPrediction.objects.filter(needs_human_review=True, accepted_by_staff=False)
        .values("complaint_id")
        .distinct()
        .count()
    )
    avg_rating = Feedback.objects.aggregate(avg=Avg("rating"))["avg"]
    dept_stats = (
        Department.objects.filter(active=True)
        .annotate(
            total=Count("complaints", distinct=True),
            open_cases=Count(
                "complaints",
                filter=Q(complaints__status__in=list(Complaint.OPEN_STATUSES)),
                distinct=True,
            ),
            overdue_cases=Count(
                "complaints",
                filter=Q(complaints__is_overdue=True),
                distinct=True,
            ),
        )
        .order_by("-open_cases", "name")
    )
    recent_audit = AuditLog.objects.select_related("actor")[:8] if user.is_super_admin_role else []

    return render(
        request,
        "complaints/dashboard_admin.html",
        {
            "total_count": total_count,
            "open_count": open_count,
            "resolved_count": resolved_count,
            "overdue_count": overdue_count,
            "unassigned_count": unassigned_count,
            "needs_review_count": needs_review_count,
            "avg_rating": round(avg_rating, 2) if avg_rating else None,
            "dept_stats": dept_stats,
            "recent_complaints": scoped[:10],
            "recent_audit": recent_audit,
        },
    )


@login_required
def complaint_list_view(request):
    """Searchable, filterable, sortable, paginated complaint directory."""
    qs = _scoped_complaints_queryset(request.user)

    q = request.GET.get("q", "").strip()
    status = request.GET.get("status", "").strip()
    priority = request.GET.get("priority", "").strip()
    department_id = request.GET.get("department", "").strip()
    overdue_only = request.GET.get("overdue", "").strip()
    needs_review = request.GET.get("needs_review", "").strip()
    sort = request.GET.get("sort", "-created_at").strip()

    if q:
        qs = qs.filter(
            Q(reference_no__icontains=q)
            | Q(title__icontains=q)
            | Q(description__icontains=q)
            | Q(location_or_reference__icontains=q)
            | Q(user__full_name__icontains=q)
        )
    if status:
        qs = qs.filter(status=status)
    if priority:
        qs = qs.filter(confirmed_priority=priority)
    if department_id.isdigit():
        qs = qs.filter(department_id=int(department_id))
    if overdue_only == "1":
        qs = qs.filter(is_overdue=True)
    if needs_review == "1":
        qs = qs.filter(
            ai_predictions__needs_human_review=True,
            ai_predictions__accepted_by_staff=False,
        ).distinct()

    allowed_sorts = {
        "-created_at",
        "created_at",
        "due_at",
        "-due_at",
        "confirmed_priority",
        "status",
    }
    if sort in allowed_sorts:
        qs = qs.order_by(sort)

    paginator = Paginator(qs, 12)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "complaints/complaint_list.html",
        {
            "page_obj": page_obj,
            "q": q,
            "status_filter": status,
            "priority_filter": priority,
            "department_filter": department_id,
            "overdue_only": overdue_only,
            "needs_review": needs_review,
            "sort": sort,
            "status_choices": Complaint.Status.choices,
            "priority_choices": Complaint.Priority.choices,
            "departments": Department.objects.filter(active=True),
        },
    )


@login_required
def complaint_create_view(request):
    """Submit a new complaint, validate attachments, and run AI triage recommendations."""
    form = ComplaintCreateForm(request.POST or None)
    if request.method == "POST":
        files = request.FILES.getlist("attachments")
        file_errors = validate_uploaded_files(files)
        if file_errors:
            for err in file_errors:
                form.add_error(None, err)

        if form.is_valid():
            complaint = form.save(commit=False)
            complaint.user = request.user
            if complaint.category_hint and not complaint.department:
                complaint.department = complaint.category_hint.department
            complaint.save()

            for uploaded in files:
                ComplaintAttachment.objects.create(
                    complaint=complaint,
                    uploaded_by=request.user,
                    file=uploaded,
                    original_filename=uploaded.name,
                    file_size=uploaded.size,
                )

            StatusHistory.objects.create(
                complaint=complaint,
                old_status="",
                new_status=Complaint.Status.SUBMITTED,
                changed_by=request.user,
                note="Complaint submitted.",
            )

            prediction = run_ai_triage(complaint, apply_initial_routing=True)

            notify_user(
                user=request.user,
                title=f"Complaint {complaint.reference_no} received",
                message=(
                    f"Your complaint '{complaint.title}' has been logged. "
                    f"AI suggested category: {prediction.predicted_category_name}."
                ),
                complaint=complaint,
                level=Notification.Level.SUCCESS,
            )

            # Notify admins if flagged for review or critical priority
            if prediction.needs_human_review or prediction.predicted_priority == Complaint.Priority.CRITICAL:
                admins = User.objects.filter(
                    is_active=True,
                    role__in=[User.Role.ADMIN, User.Role.SUPER_ADMIN],
                )
                for admin_user in admins:
                    notify_user(
                        user=admin_user,
                        title=f"Triage Review Needed: {complaint.reference_no}",
                        message=f"Priority: {prediction.predicted_priority}. {prediction.review_reason}",
                        complaint=complaint,
                        level=Notification.Level.WARNING,
                    )

            AuditLog.record(
                actor=request.user,
                action="COMPLAINT_SUBMITTED",
                target_type="Complaint",
                target_id=complaint.reference_no,
                details={
                    "ai_category": prediction.predicted_category_name,
                    "ai_confidence": prediction.category_confidence,
                    "ai_priority": prediction.predicted_priority,
                },
            )
            messages.success(
                request,
                f"Complaint submitted successfully! Reference number: {complaint.reference_no}",
            )
            return redirect("complaints:detail", reference_no=complaint.reference_no)

    return render(request, "complaints/complaint_create.html", {"form": form})


@login_required
def complaint_detail_view(request, reference_no: str):
    """Detailed complaint workspace with timeline, comments, attachments, AI triage & assignment."""
    complaint = get_object_or_404(
        Complaint.objects.select_related(
            "user", "department", "confirmed_category", "category_hint"
        ),
        reference_no=reference_no,
    )
    if not user_can_view_complaint(request.user, complaint):
        raise PermissionDenied("You do not have access to this complaint.")

    complaint.refresh_sla_state(save=True)
    can_modify = user_can_modify_complaint(request.user, complaint)

    comments_qs = complaint.comments.select_related("author")
    if not can_modify and not request.user.is_admin_role:
        comments_qs = comments_qs.filter(is_internal=False)

    ai_prediction = complaint.latest_ai_prediction
    triage_form = StaffTriageForm(instance=complaint)
    assign_form = AssignStaffForm(department=complaint.department)
    comment_form = CommentForm(allow_internal=can_modify)
    feedback_obj = getattr(complaint, "feedback", None)
    feedback_form = FeedbackForm() if (
        complaint.user_id == request.user.id
        and complaint.status in {Complaint.Status.RESOLVED, Complaint.Status.CLOSED}
        and feedback_obj is None
    ) else None

    return render(
        request,
        "complaints/complaint_detail.html",
        {
            "complaint": complaint,
            "can_modify": can_modify,
            "ai_prediction": ai_prediction,
            "comments": comments_qs,
            "status_history": complaint.status_history.select_related("changed_by"),
            "assignments": complaint.assignments.select_related("staff", "assigned_by"),
            "attachments": complaint.attachments.all(),
            "triage_form": triage_form,
            "assign_form": assign_form,
            "comment_form": comment_form,
            "feedback_obj": feedback_obj,
            "feedback_form": feedback_form,
        },
    )


@login_required
@require_POST
def add_comment_view(request, reference_no: str):
    complaint = get_object_or_404(Complaint, reference_no=reference_no)
    if not user_can_view_complaint(request.user, complaint):
        raise PermissionDenied("Cannot comment on this complaint.")

    can_modify = user_can_modify_complaint(request.user, complaint)
    files = request.FILES.getlist("attachments")
    file_errors = validate_uploaded_files(files)
    if file_errors:
        messages.error(request, "Attachment error: " + "; ".join(file_errors))
        return redirect("complaints:detail", reference_no=complaint.reference_no)

    form = CommentForm(request.POST, allow_internal=can_modify)
    if form.is_valid():
        comment = form.save(commit=False)
        comment.complaint = complaint
        comment.author = request.user
        if not can_modify:
            comment.is_internal = False
            comment.is_info_request = False
        comment.save()

        for uploaded in files:
            ComplaintAttachment.objects.create(
                complaint=complaint,
                uploaded_by=request.user,
                file=uploaded,
                original_filename=uploaded.name,
                file_size=uploaded.size,
            )

        # Transition status cleanly on info request or citizen reply
        if comment.is_info_request and can_modify and complaint.status != Complaint.Status.WAITING_FOR_USER:
            old_status = complaint.status
            complaint.status = Complaint.Status.WAITING_FOR_USER
            complaint.save(update_fields=["status", "updated_at"])
            StatusHistory.objects.create(
                complaint=complaint,
                old_status=old_status,
                new_status=Complaint.Status.WAITING_FOR_USER,
                changed_by=request.user,
                note="Staff requested additional information.",
            )
        elif (
            request.user.id == complaint.user_id
            and complaint.status == Complaint.Status.WAITING_FOR_USER
        ):
            old_status = complaint.status
            complaint.status = Complaint.Status.IN_PROGRESS
            complaint.save(update_fields=["status", "updated_at"])
            StatusHistory.objects.create(
                complaint=complaint,
                old_status=old_status,
                new_status=Complaint.Status.IN_PROGRESS,
                changed_by=request.user,
                note="Citizen responded to information request.",
            )

        if not comment.is_internal:
            # Notify the other party
            if request.user.id == complaint.user_id:
                active_assignment = complaint.current_assignment
                if active_assignment:
                    notify_user(
                        user=active_assignment.staff,
                        title=f"New reply on {complaint.reference_no}",
                        message=f"{request.user.full_name} replied: {comment.message[:120]}",
                        complaint=complaint,
                    )
            else:
                notify_user(
                    user=complaint.user,
                    title=f"Update on {complaint.reference_no}",
                    message=f"{request.user.full_name} commented: {comment.message[:120]}",
                    complaint=complaint,
                    send_email=comment.is_info_request,
                )
        messages.success(request, "Comment posted.")
    else:
        messages.error(request, "Please enter a valid comment.")

    return redirect("complaints:detail", reference_no=complaint.reference_no)


@login_required
@require_POST
def triage_update_view(request, reference_no: str):
    complaint = get_object_or_404(Complaint, reference_no=reference_no)
    if not user_can_modify_complaint(request.user, complaint):
        raise PermissionDenied("Only assigned staff or admins can update triage details.")

    old_status = complaint.status
    form = StaffTriageForm(request.POST, instance=complaint)
    if form.is_valid():
        updated = form.save(commit=False)
        # Keep department aligned if category changed and department wasn't explicitly set
        if updated.confirmed_category and not updated.department:
            updated.department = updated.confirmed_category.department
        if updated.status == Complaint.Status.RESOLVED and not updated.resolved_at:
            updated.resolved_at = timezone.now()
            updated.is_overdue = False
        elif updated.status == Complaint.Status.CLOSED and not updated.closed_at:
            updated.closed_at = timezone.now()
            if not updated.resolved_at:
                updated.resolved_at = updated.closed_at
            updated.is_overdue = False
        updated.due_at = updated.compute_due_at()
        updated.save()

        if old_status != updated.status:
            StatusHistory.objects.create(
                complaint=updated,
                old_status=old_status,
                new_status=updated.status,
                changed_by=request.user,
                note=request.POST.get("status_note", "").strip() or "Status updated by staff.",
            )
            notify_user(
                user=updated.user,
                title=f"{updated.reference_no} is now {updated.get_status_display()}",
                message=f"Your complaint status changed from {old_status} to {updated.get_status_display()}.",
                complaint=updated,
                level=(
                    Notification.Level.SUCCESS
                    if updated.status in {Complaint.Status.RESOLVED, Complaint.Status.CLOSED}
                    else Notification.Level.INFO
                ),
                send_email=True,
            )

        AuditLog.record(
            actor=request.user,
            action="COMPLAINT_UPDATED",
            target_type="Complaint",
            target_id=updated.reference_no,
            details={
                "old_status": old_status,
                "new_status": updated.status,
                "priority": updated.confirmed_priority,
                "category": updated.confirmed_category.name if updated.confirmed_category else None,
            },
        )
        messages.success(request, "Complaint classification & status updated.")
    else:
        messages.error(request, "Could not save triage changes.")
    return redirect("complaints:detail", reference_no=complaint.reference_no)


@login_required
@require_POST
def accept_ai_suggestion_view(request, reference_no: str):
    """One-click accept of AI-recommended category, priority, and department."""
    complaint = get_object_or_404(Complaint, reference_no=reference_no)
    if not user_can_modify_complaint(request.user, complaint):
        raise PermissionDenied("Only assigned staff or admins can accept AI suggestions.")

    prediction = complaint.latest_ai_prediction
    if not prediction:
        prediction = run_ai_triage(complaint, apply_initial_routing=False)

    old_status = complaint.status
    if prediction.predicted_category:
        complaint.confirmed_category = prediction.predicted_category
    if prediction.recommended_department:
        complaint.department = prediction.recommended_department
    complaint.confirmed_priority = prediction.predicted_priority
    if complaint.status == Complaint.Status.SUBMITTED:
        complaint.status = Complaint.Status.UNDER_REVIEW
    complaint.due_at = complaint.compute_due_at()
    complaint.save()

    if old_status != complaint.status:
        StatusHistory.objects.create(
            complaint=complaint,
            old_status=old_status,
            new_status=complaint.status,
            changed_by=request.user,
            note="AI triage recommendation reviewed and accepted.",
        )

    prediction.accepted_by_staff = True
    prediction.needs_human_review = False
    prediction.save(update_fields=["accepted_by_staff", "needs_human_review"])

    AuditLog.record(
        actor=request.user,
        action="AI_SUGGESTION_ACCEPTED",
        target_type="Complaint",
        target_id=complaint.reference_no,
        details={
            "category": prediction.predicted_category_name,
            "priority": prediction.predicted_priority,
        },
    )
    messages.success(request, "AI recommendations applied to operational complaint record.")
    return redirect("complaints:detail", reference_no=complaint.reference_no)


@login_required
@require_POST
def rerun_ai_view(request, reference_no: str):
    complaint = get_object_or_404(Complaint, reference_no=reference_no)
    if not user_can_modify_complaint(request.user, complaint):
        raise PermissionDenied("Only staff or admins can re-run AI analysis.")

    prediction = run_ai_triage(complaint, apply_initial_routing=False)
    messages.info(
        request,
        f"AI re-analyzed {complaint.reference_no}: {prediction.predicted_category_name} "
        f"({prediction.category_confidence:.0%}) / {prediction.predicted_priority}.",
    )
    return redirect("complaints:detail", reference_no=complaint.reference_no)


@login_required
@require_POST
def assign_staff_view(request, reference_no: str):
    complaint = get_object_or_404(Complaint, reference_no=reference_no)
    if not (request.user.is_admin_role or user_can_modify_complaint(request.user, complaint)):
        raise PermissionDenied("Insufficient permissions to assign complaint.")

    form = AssignStaffForm(request.POST)
    if form.is_valid():
        assign_complaint_to_staff(
            complaint=complaint,
            staff_user=form.cleaned_data["staff"],
            assigned_by=request.user,
            note=form.cleaned_data.get("note", ""),
        )
        messages.success(
            request,
            f"Assigned {complaint.reference_no} to {form.cleaned_data['staff'].full_name}.",
        )
    else:
        messages.error(request, "Please select a valid staff member.")
    return redirect("complaints:detail", reference_no=complaint.reference_no)


@login_required
@require_POST
def reopen_complaint_view(request, reference_no: str):
    """Allow citizen (owner) or admin to reopen a resolved/closed complaint."""
    complaint = get_object_or_404(Complaint, reference_no=reference_no)
    if complaint.user_id != request.user.id and not request.user.is_admin_role:
        raise PermissionDenied("Only the complainant or an administrator can reopen this case.")
    if complaint.status not in {Complaint.Status.RESOLVED, Complaint.Status.CLOSED}:
        messages.warning(request, "Only resolved or closed complaints can be reopened.")
        return redirect("complaints:detail", reference_no=complaint.reference_no)

    old_status = complaint.status
    complaint.status = Complaint.Status.UNDER_REVIEW
    complaint.reopened_count += 1
    complaint.resolved_at = None
    complaint.closed_at = None
    complaint.due_at = complaint.compute_due_at()
    complaint.save()

    reason = request.POST.get("reason", "").strip() or "Complaint reopened for further review."
    StatusHistory.objects.create(
        complaint=complaint,
        old_status=old_status,
        new_status=Complaint.Status.UNDER_REVIEW,
        changed_by=request.user,
        note=reason,
    )
    active_assignment = complaint.current_assignment
    if active_assignment:
        notify_user(
            user=active_assignment.staff,
            title=f"Reopened: {complaint.reference_no}",
            message=f"{request.user.full_name} reopened this complaint: {reason}",
            complaint=complaint,
            level=Notification.Level.WARNING,
        )
    AuditLog.record(
        actor=request.user,
        action="COMPLAINT_REOPENED",
        target_type="Complaint",
        target_id=complaint.reference_no,
        details={"reason": reason, "reopened_count": complaint.reopened_count},
    )
    messages.info(request, f"{complaint.reference_no} has been reopened.")
    return redirect("complaints:detail", reference_no=complaint.reference_no)


@login_required
@require_POST
def submit_feedback_view(request, reference_no: str):
    complaint = get_object_or_404(Complaint, reference_no=reference_no)
    if complaint.user_id != request.user.id:
        raise PermissionDenied("Only the complainant can submit satisfaction feedback.")
    if complaint.status not in {Complaint.Status.RESOLVED, Complaint.Status.CLOSED}:
        messages.warning(request, "Feedback can be submitted once the complaint is resolved.")
        return redirect("complaints:detail", reference_no=complaint.reference_no)
    if hasattr(complaint, "feedback"):
        messages.info(request, "Feedback has already been submitted for this complaint.")
        return redirect("complaints:detail", reference_no=complaint.reference_no)

    form = FeedbackForm(request.POST)
    if form.is_valid():
        fb = form.save(commit=False)
        fb.complaint = complaint
        fb.submitted_by = request.user
        fb.save()
        messages.success(request, "Thank you for your feedback!")
    else:
        messages.error(request, "Please select a rating between 1 and 5.")
    return redirect("complaints:detail", reference_no=complaint.reference_no)


@role_required("SUPER_ADMIN")
def audit_log_view(request):
    logs = AuditLog.objects.select_related("actor").all()
    action_filter = request.GET.get("action", "").strip()
    if action_filter:
        logs = logs.filter(action=action_filter)
    paginator = Paginator(logs, 30)
    page_obj = paginator.get_page(request.GET.get("page"))
    distinct_actions = (
        AuditLog.objects.values_list("action", flat=True).distinct().order_by("action")
    )
    return render(
        request,
        "complaints/audit_logs.html",
        {
            "page_obj": page_obj,
            "action_filter": action_filter,
            "distinct_actions": distinct_actions,
        },
    )


@login_required
def download_attachment_view(request, reference_no: str, attachment_id: int):
    """Serve complaint evidence attachments only to authorized users."""
    complaint = get_object_or_404(Complaint, reference_no=reference_no)
    if not user_can_view_complaint(request.user, complaint):
        raise PermissionDenied("You do not have permission to download this attachment.")
    attachment = get_object_or_404(ComplaintAttachment, pk=attachment_id, complaint=complaint)
    return FileResponse(
        attachment.file.open("rb"),
        as_attachment=True,
        filename=attachment.original_filename,
    )


@login_required
def download_receipt_pdf_view(request, reference_no: str):
    """Generate and return a PDF case summary/receipt for an authorized user."""
    complaint = get_object_or_404(
        Complaint.objects.select_related("user", "department", "confirmed_category"),
        reference_no=reference_no,
    )
    if not user_can_view_complaint(request.user, complaint):
        raise PermissionDenied("You do not have permission to access this receipt.")
    return render_complaint_receipt_pdf(complaint)


@role_required("SUPER_ADMIN")
def system_config_view(request):
    """Allow Super Administrators to adjust system-wide AI and notification settings."""
    config = SystemConfiguration.get_solo()
    form = SystemConfigurationForm(request.POST or None, instance=config)
    if request.method == "POST" and form.is_valid():
        updated = form.save(commit=False)
        updated.updated_by = request.user
        updated.save()
        AuditLog.record(
            actor=request.user,
            action="SYSTEM_CONFIG_UPDATED",
            target_type="SystemConfiguration",
            target_id=str(updated.pk),
            details={
                "ai_confidence_threshold": updated.ai_confidence_threshold,
                "ai_duplicate_threshold": updated.ai_duplicate_threshold,
                "auto_route_enabled": updated.auto_route_enabled,
                "email_notifications_enabled": updated.email_notifications_enabled,
            },
        )
        messages.success(request, "System configuration saved.")
        return redirect("complaints:system_config")
    return render(
        request,
        "complaints/system_config.html",
        {"form": form, "config": config},
    )
