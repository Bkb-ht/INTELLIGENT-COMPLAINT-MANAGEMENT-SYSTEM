"""Forms for complaint assignment and SLA escalation rules."""

from django import forms
from accounts.forms import StyledFormMixin
from accounts.models import User
from .models import EscalationRule


class AssignStaffForm(StyledFormMixin, forms.Form):
    staff = forms.ModelChoiceField(
        queryset=User.objects.filter(
            is_active=True,
            role__in=[User.Role.STAFF, User.Role.ADMIN],
        ).select_related("staff_profile__department"),
        label="Assign to Staff Member",
    )
    note = forms.CharField(max_length=300, required=False, label="Assignment Note")

    def __init__(self, *args, department=None, **kwargs):
        super().__init__(*args, **kwargs)
        if department:
            dept_staff = User.objects.filter(
                is_active=True,
                role__in=[User.Role.STAFF, User.Role.ADMIN],
                staff_profile__department=department,
            )
            if dept_staff.exists():
                self.fields["staff"].queryset = dept_staff
        self._apply_widget_classes()


class EscalationRuleForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = EscalationRule
        fields = [
            "name",
            "department",
            "priority",
            "hours_overdue_threshold",
            "escalate_to_role",
            "active",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_widget_classes()
