"""Forms for registration, authentication, profile, and role management."""

from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from .models import StaffProfile, User
from departments.models import Department


class StyledFormMixin:
    """Applies consistent Bootstrap 5 classes to form widgets."""

    def _apply_widget_classes(self):
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, forms.CheckboxInput):
                widget.attrs.setdefault("class", "form-check-input")
            elif isinstance(widget, (forms.Select, forms.SelectMultiple)):
                widget.attrs.setdefault("class", "form-select")
            else:
                widget.attrs.setdefault("class", "form-control")


class CitizenRegistrationForm(StyledFormMixin, UserCreationForm):
    """Self-service registration form for citizens/customers."""

    full_name = forms.CharField(max_length=150, required=True)
    email = forms.EmailField(required=True)
    phone = forms.CharField(max_length=30, required=False)

    class Meta:
        model = User
        fields = ["full_name", "email", "phone", "password1", "password2"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_widget_classes()
        self.fields["full_name"].widget.attrs["placeholder"] = "Jane Doe"
        self.fields["email"].widget.attrs["placeholder"] = "jane@example.com"
        self.fields["phone"].widget.attrs["placeholder"] = "+1 555 0100"

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = User.Role.CITIZEN
        if commit:
            user.save()
        return user


class EmailAuthenticationForm(StyledFormMixin, AuthenticationForm):
    """Login form using email address."""

    username = forms.EmailField(
        label="Email Address",
        widget=forms.EmailInput(attrs={"autofocus": True, "placeholder": "you@example.com"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_widget_classes()


class ProfileUpdateForm(StyledFormMixin, forms.ModelForm):
    """Allows any authenticated user to update basic profile fields."""

    class Meta:
        model = User
        fields = ["full_name", "phone", "organization_unit", "email_notifications_enabled"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_widget_classes()


class AdminUserUpdateForm(StyledFormMixin, forms.ModelForm):
    """Allows Admin/Super Admin to manage user role, active status, and department."""

    department = forms.ModelChoiceField(
        queryset=Department.objects.filter(active=True),
        required=False,
        empty_label="— No Department —",
    )
    job_title = forms.CharField(max_length=120, required=False, initial="Case Officer")
    max_active_cases = forms.IntegerField(min_value=1, max_value=100, required=False, initial=15)
    is_available = forms.BooleanField(required=False, initial=True)

    class Meta:
        model = User
        fields = ["full_name", "email", "role", "phone", "is_active"]

    def __init__(self, *args, acting_user=None, **kwargs):
        super().__init__(*args, **kwargs)
        # Only Super Admin can assign SUPER_ADMIN role
        if acting_user and not acting_user.is_super_admin_role:
            self.fields["role"].choices = [
                choice for choice in User.Role.choices if choice[0] != User.Role.SUPER_ADMIN
            ]
        if self.instance and self.instance.pk:
            profile = getattr(self.instance, "staff_profile", None)
            if profile:
                self.fields["department"].initial = profile.department
                self.fields["job_title"].initial = profile.job_title
                self.fields["max_active_cases"].initial = profile.max_active_cases
                self.fields["is_available"].initial = profile.is_available
        self._apply_widget_classes()


class AdminUserCreateForm(StyledFormMixin, UserCreationForm):
    """Allows Admin/Super Admin to create staff or admin accounts."""

    department = forms.ModelChoiceField(
        queryset=Department.objects.filter(active=True),
        required=False,
        empty_label="— No Department —",
    )
    job_title = forms.CharField(max_length=120, required=False, initial="Case Officer")

    class Meta:
        model = User
        fields = ["full_name", "email", "role", "phone", "password1", "password2"]

    def __init__(self, *args, acting_user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if acting_user and not acting_user.is_super_admin_role:
            self.fields["role"].choices = [
                choice for choice in User.Role.choices if choice[0] != User.Role.SUPER_ADMIN
            ]
        self._apply_widget_classes()
