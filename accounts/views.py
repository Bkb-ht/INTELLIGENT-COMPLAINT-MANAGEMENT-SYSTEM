"""Views for authentication, profiles, and user role administration."""

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import (
    LoginView,
    LogoutView,
    PasswordResetCompleteView,
    PasswordResetConfirmView,
    PasswordResetDoneView,
    PasswordResetView,
)
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy

from complaints.models import AuditLog
from .forms import (
    AdminUserCreateForm,
    AdminUserUpdateForm,
    CitizenRegistrationForm,
    EmailAuthenticationForm,
    ProfileUpdateForm,
)
from .models import StaffProfile, User
from .permissions import role_required


class CustomLoginView(LoginView):
    template_name = "accounts/login.html"
    authentication_form = EmailAuthenticationForm
    redirect_authenticated_user = True


class CustomLogoutView(LogoutView):
    next_page = reverse_lazy("accounts:login")


def register_view(request):
    if request.user.is_authenticated:
        return redirect("complaints:dashboard")
    form = CitizenRegistrationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        AuditLog.record(
            actor=user,
            action="USER_REGISTERED",
            target_type="User",
            target_id=str(user.pk),
            details={"email": user.email, "role": user.role},
        )
        messages.success(request, "Welcome! Your account has been created.")
        return redirect("complaints:dashboard")
    return render(request, "accounts/register.html", {"form": form})


@login_required
def profile_view(request):
    form = ProfileUpdateForm(request.POST or None, instance=request.user)
    staff_profile = getattr(request.user, "staff_profile", None)
    if request.method == "POST" and form.is_valid():
        form.save()
        if staff_profile and "is_available" in request.POST:
            staff_profile.is_available = request.POST.get("is_available") == "on"
            staff_profile.save(update_fields=["is_available"])
        messages.success(request, "Your profile has been updated.")
        return redirect("accounts:profile")
    return render(
        request,
        "accounts/profile.html",
        {"form": form, "staff_profile": staff_profile},
    )


@role_required("ADMIN", "SUPER_ADMIN")
def user_management_list(request):
    query = request.GET.get("q", "").strip()
    role_filter = request.GET.get("role", "").strip()
    users = User.objects.select_related("staff_profile__department").all()
    if query:
        users = users.filter(
            Q(full_name__icontains=query)
            | Q(email__icontains=query)
            | Q(organization_unit__icontains=query)
        )
    if role_filter:
        users = users.filter(role=role_filter)

    return render(
        request,
        "accounts/user_list.html",
        {
            "users": users,
            "query": query,
            "role_filter": role_filter,
            "role_choices": User.Role.choices,
        },
    )


@role_required("ADMIN", "SUPER_ADMIN")
def user_create_view(request):
    form = AdminUserCreateForm(request.POST or None, acting_user=request.user)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        if user.role in {User.Role.STAFF, User.Role.ADMIN} or form.cleaned_data.get("department"):
            StaffProfile.objects.update_or_create(
                user=user,
                defaults={
                    "department": form.cleaned_data.get("department"),
                    "job_title": form.cleaned_data.get("job_title") or "Case Officer",
                },
            )
        AuditLog.record(
            actor=request.user,
            action="USER_CREATED",
            target_type="User",
            target_id=str(user.pk),
            details={"email": user.email, "role": user.role},
        )
        messages.success(request, f"Created account for {user.full_name}.")
        return redirect("accounts:user_list")
    return render(request, "accounts/user_form.html", {"form": form, "mode": "create"})


@role_required("ADMIN", "SUPER_ADMIN")
def user_edit_view(request, pk: int):
    target_user = get_object_or_404(User, pk=pk)
    if target_user.is_super_admin_role and not request.user.is_super_admin_role:
        messages.error(request, "Only a Super Administrator can edit a Super Administrator.")
        return redirect("accounts:user_list")

    form = AdminUserUpdateForm(
        request.POST or None, instance=target_user, acting_user=request.user
    )
    if request.method == "POST" and form.is_valid():
        old_role = target_user.role
        user = form.save()
        if user.role in {User.Role.STAFF, User.Role.ADMIN} or form.cleaned_data.get("department"):
            StaffProfile.objects.update_or_create(
                user=user,
                defaults={
                    "department": form.cleaned_data.get("department"),
                    "job_title": form.cleaned_data.get("job_title") or "Case Officer",
                    "max_active_cases": form.cleaned_data.get("max_active_cases") or 15,
                    "is_available": bool(form.cleaned_data.get("is_available")),
                },
            )
        AuditLog.record(
            actor=request.user,
            action="USER_UPDATED",
            target_type="User",
            target_id=str(user.pk),
            details={"old_role": old_role, "new_role": user.role, "is_active": user.is_active},
        )
        messages.success(request, f"Updated account for {user.full_name}.")
        return redirect("accounts:user_list")
    return render(
        request,
        "accounts/user_form.html",
        {"form": form, "mode": "edit", "target_user": target_user},
    )


class CustomPasswordResetView(PasswordResetView):
    template_name = "accounts/password_reset.html"
    email_template_name = "accounts/password_reset_email.txt"
    success_url = reverse_lazy("accounts:password_reset_done")


class CustomPasswordResetDoneView(PasswordResetDoneView):
    template_name = "accounts/password_reset_done.html"


class CustomPasswordResetConfirmView(PasswordResetConfirmView):
    template_name = "accounts/password_reset_confirm.html"
    success_url = reverse_lazy("accounts:password_reset_complete")


class CustomPasswordResetCompleteView(PasswordResetCompleteView):
    template_name = "accounts/password_reset_complete.html"
