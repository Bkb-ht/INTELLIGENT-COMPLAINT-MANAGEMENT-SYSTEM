"""Custom User and StaffProfile models supporting 4 RBAC roles."""

from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.utils.text import slugify


class UserManager(BaseUserManager):
    """Custom manager using email as the unique login identifier."""

    use_in_migrations = True

    def _create_user(self, email: str, password: str | None, **extra_fields):
        if not email:
            raise ValueError("An email address is required.")
        email = self.normalize_email(email)
        if not extra_fields.get("username"):
            base_username = slugify(email.split("@")[0]) or "user"
            username = base_username
            counter = 1
            while self.model.objects.filter(username=username).exists():
                username = f"{base_username}-{counter}"
                counter += 1
            extra_fields["username"] = username
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email: str, password: str | None = None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        extra_fields.setdefault("role", User.Role.CITIZEN)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email: str, password: str | None = None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("role", User.Role.SUPER_ADMIN)
        extra_fields.setdefault("full_name", "System Super Admin")
        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")
        return self._create_user(email, password, **extra_fields)


class User(AbstractUser):
    """System user with explicit role-based access control."""

    class Role(models.TextChoices):
        CITIZEN = "CITIZEN", "Citizen / Customer"
        STAFF = "STAFF", "Department Staff"
        ADMIN = "ADMIN", "Administrator"
        SUPER_ADMIN = "SUPER_ADMIN", "Super Administrator"

    email = models.EmailField(unique=True)
    full_name = models.CharField(max_length=150)
    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.CITIZEN,
        db_index=True,
    )
    phone = models.CharField(max_length=30, blank=True)
    organization_unit = models.CharField(max_length=120, blank=True)
    email_notifications_enabled = models.BooleanField(default=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]

    class Meta:
        ordering = ["full_name", "email"]

    def save(self, *args, **kwargs):
        if not self.username and self.email:
            base_username = slugify(self.email.split("@")[0]) or "user"
            username = base_username
            counter = 1
            while User.objects.filter(username=username).exclude(pk=self.pk).exists():
                username = f"{base_username}-{counter}"
                counter += 1
            self.username = username
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.full_name or self.email} ({self.get_role_display()})"

    @property
    def is_citizen(self) -> bool:
        return self.role == self.Role.CITIZEN

    @property
    def is_staff_member(self) -> bool:
        return self.role == self.Role.STAFF

    @property
    def is_admin_role(self) -> bool:
        return self.role in {self.Role.ADMIN, self.Role.SUPER_ADMIN}

    @property
    def is_super_admin_role(self) -> bool:
        return self.role == self.Role.SUPER_ADMIN or self.is_superuser

    @property
    def can_handle_complaints(self) -> bool:
        return self.role in {self.Role.STAFF, self.Role.ADMIN, self.Role.SUPER_ADMIN}


class StaffProfile(models.Model):
    """Links staff/admin users to a primary department and tracks capacity."""

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="staff_profile",
    )
    department = models.ForeignKey(
        "departments.Department",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="staff_members",
    )
    job_title = models.CharField(max_length=120, default="Case Officer")
    max_active_cases = models.PositiveIntegerField(default=15)
    is_available = models.BooleanField(default=True)

    class Meta:
        ordering = ["user__full_name"]

    def __str__(self) -> str:
        dept_name = self.department.name if self.department else "Unassigned"
        return f"{self.user.full_name} — {dept_name}"

    @property
    def active_case_count(self) -> int:
        return (
            self.user.assignments_received.filter(
                is_active=True,
                complaint__status__in=[
                    "SUBMITTED",
                    "UNDER_REVIEW",
                    "ASSIGNED",
                    "IN_PROGRESS",
                    "WAITING_FOR_USER",
                ],
            )
            .values("complaint_id")
            .distinct()
            .count()
        )
