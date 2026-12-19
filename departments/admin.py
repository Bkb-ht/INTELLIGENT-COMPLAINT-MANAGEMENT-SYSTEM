from django.contrib import admin
from .models import Category, Department


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "default_sla_hours", "active")
    list_filter = ("active",)
    search_fields = ("name", "code")


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "department", "sla_hours", "active")
    list_filter = ("department", "active")
    search_fields = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}
