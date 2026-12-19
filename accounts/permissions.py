"""Role-based permissions for Django views and DRF endpoints."""

from functools import wraps
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from rest_framework.permissions import BasePermission


def role_required(*allowed_roles: str):
    """Decorator restricting view access to authenticated users with matching roles."""

    def decorator(view_func):
        @login_required
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            user = request.user
            if user.is_superuser or user.role in allowed_roles:
                return view_func(request, *args, **kwargs)
            messages.error(request, "You do not have permission to access this area.")
            raise PermissionDenied("Insufficient role permissions.")

        return _wrapped

    return decorator


def user_can_view_complaint(user, complaint) -> bool:
    """Object-level check determining whether user can view a complaint."""
    if not user.is_authenticated:
        return False
    if user.is_superuser or user.role in {"ADMIN", "SUPER_ADMIN"}:
        return True
    if user.role == "CITIZEN":
        return complaint.user_id == user.id
    if user.role == "STAFF":
        if complaint.user_id == user.id:
            return True
        is_assigned = complaint.assignments.filter(staff=user, is_active=True).exists()
        if is_assigned:
            return True
        staff_profile = getattr(user, "staff_profile", None)
        if staff_profile and staff_profile.department_id and complaint.department_id == staff_profile.department_id:
            return True
    return False


def user_can_modify_complaint(user, complaint) -> bool:
    """Object-level check determining whether staff/admin can triage or update complaint."""
    if not user.is_authenticated:
        return False
    if user.is_superuser or user.role in {"ADMIN", "SUPER_ADMIN"}:
        return True
    if user.role == "STAFF":
        if complaint.assignments.filter(staff=user, is_active=True).exists():
            return True
        staff_profile = getattr(user, "staff_profile", None)
        if staff_profile and staff_profile.department_id and complaint.department_id == staff_profile.department_id:
            return True
    return False


class IsStaffOrAdmin(BasePermission):
    """DRF permission allowing Staff, Admin, or Super Admin."""

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and (user.is_superuser or user.role in {"STAFF", "ADMIN", "SUPER_ADMIN"})
        )


class IsAdminOrSuperAdmin(BasePermission):
    """DRF permission allowing Admin or Super Admin."""

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and (user.is_superuser or user.role in {"ADMIN", "SUPER_ADMIN"})
        )


class ComplaintObjectPermission(BasePermission):
    """DRF object-level permission for Complaint records."""

    def has_object_permission(self, request, view, obj):
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return user_can_view_complaint(request.user, obj)
        if user_can_modify_complaint(request.user, obj):
            return True
        # Citizens may comment/reopen/give feedback on their own complaint via dedicated endpoints
        return False
