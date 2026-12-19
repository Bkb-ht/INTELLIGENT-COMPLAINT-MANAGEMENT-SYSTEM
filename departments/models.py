"""Department and complaint category models."""

from django.db import models


class Department(models.Model):
    """Operational department responsible for resolving specific complaint categories."""

    name = models.CharField(max_length=120, unique=True)
    code = models.CharField(max_length=20, unique=True)
    description = models.TextField(blank=True)
    default_sla_hours = models.PositiveIntegerField(
        default=48,
        help_text="Default target resolution time in hours for complaints routed here.",
    )
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Category(models.Model):
    """Complaint category mapped to a responsible department."""

    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=130, unique=True)
    department = models.ForeignKey(
        Department,
        on_delete=models.PROTECT,
        related_name="categories",
    )
    description = models.TextField(blank=True)
    sla_hours = models.PositiveIntegerField(
        default=48,
        help_text="Target resolution hours for complaints in this category.",
    )
    active = models.BooleanField(default=True)

    class Meta:
        verbose_name_plural = "Categories"
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.department.code})"
