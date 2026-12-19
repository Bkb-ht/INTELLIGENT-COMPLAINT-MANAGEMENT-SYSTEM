"""Views for department and category management."""

from django.contrib import messages
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render

from accounts.permissions import role_required
from complaints.models import AuditLog
from .forms import CategoryForm, DepartmentForm
from .models import Category, Department


@role_required("STAFF", "ADMIN", "SUPER_ADMIN")
def department_list_view(request):
    departments = (
        Department.objects.annotate(
            category_count=Count("categories", distinct=True),
            staff_count=Count("staff_members", distinct=True),
            open_complaint_count=Count(
                "complaints",
                filter=Q(
                    complaints__status__in=[
                        "SUBMITTED",
                        "UNDER_REVIEW",
                        "ASSIGNED",
                        "IN_PROGRESS",
                        "WAITING_FOR_USER",
                    ]
                ),
                distinct=True,
            ),
        )
        .prefetch_related("categories")
        .order_by("name")
    )
    categories = Category.objects.select_related("department").order_by("department__name", "name")
    return render(
        request,
        "departments/department_list.html",
        {
            "departments": departments,
            "categories": categories,
            "dept_form": DepartmentForm(),
            "cat_form": CategoryForm(),
        },
    )


@role_required("ADMIN", "SUPER_ADMIN")
def department_create_view(request):
    form = DepartmentForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        dept = form.save()
        AuditLog.record(
            actor=request.user,
            action="DEPARTMENT_CREATED",
            target_type="Department",
            target_id=str(dept.pk),
            details={"name": dept.name, "code": dept.code},
        )
        messages.success(request, f"Department '{dept.name}' created.")
        return redirect("departments:list")
    return render(request, "departments/department_form.html", {"form": form, "mode": "create"})


@role_required("ADMIN", "SUPER_ADMIN")
def department_edit_view(request, pk: int):
    dept = get_object_or_404(Department, pk=pk)
    form = DepartmentForm(request.POST or None, instance=dept)
    if request.method == "POST" and form.is_valid():
        dept = form.save()
        AuditLog.record(
            actor=request.user,
            action="DEPARTMENT_UPDATED",
            target_type="Department",
            target_id=str(dept.pk),
            details={"name": dept.name, "active": dept.active},
        )
        messages.success(request, f"Department '{dept.name}' updated.")
        return redirect("departments:list")
    return render(
        request,
        "departments/department_form.html",
        {"form": form, "mode": "edit", "department": dept},
    )


@role_required("ADMIN", "SUPER_ADMIN")
def category_create_view(request):
    form = CategoryForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        category = form.save()
        AuditLog.record(
            actor=request.user,
            action="CATEGORY_CREATED",
            target_type="Category",
            target_id=str(category.pk),
            details={"name": category.name, "department": category.department.name},
        )
        messages.success(request, f"Category '{category.name}' created.")
        return redirect("departments:list")
    return render(request, "departments/category_form.html", {"form": form, "mode": "create"})


@role_required("ADMIN", "SUPER_ADMIN")
def category_edit_view(request, pk: int):
    category = get_object_or_404(Category, pk=pk)
    form = CategoryForm(request.POST or None, instance=category)
    if request.method == "POST" and form.is_valid():
        category = form.save()
        AuditLog.record(
            actor=request.user,
            action="CATEGORY_UPDATED",
            target_type="Category",
            target_id=str(category.pk),
            details={"name": category.name, "department": category.department.name},
        )
        messages.success(request, f"Category '{category.name}' updated.")
        return redirect("departments:list")
    return render(
        request,
        "departments/category_form.html",
        {"form": form, "mode": "edit", "category": category},
    )
