"""Forms for complaint submission, triage, comments, feedback, and system settings."""

from django import forms
from accounts.forms import StyledFormMixin
from departments.models import Category, Department
from .models import Comment, Complaint, Feedback, SystemConfiguration
from .validators import validate_attachment_file


class ComplaintCreateForm(StyledFormMixin, forms.ModelForm):
    """Citizen / customer complaint submission form."""

    category_hint = forms.ModelChoiceField(
        queryset=Category.objects.filter(active=True).select_related("department"),
        required=False,
        empty_label="Let AI recommend a category",
        label="Category Hint (Optional)",
    )

    class Meta:
        model = Complaint
        fields = ["title", "category_hint", "location_or_reference", "description"]
        widgets = {
            "description": forms.Textarea(
                attrs={
                    "rows": 5,
                    "placeholder": "Describe what happened, when it occurred, and any relevant details...",
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_widget_classes()
        self.fields["title"].widget.attrs["placeholder"] = "Brief summary of your complaint"
        self.fields["location_or_reference"].widget.attrs["placeholder"] = (
            "e.g., Ward 4, Oak Ave, Invoice #4421, or Account ID"
        )


def validate_uploaded_files(files) -> list:
    """Validate a list of uploaded files against allowed extensions and max size."""
    errors = []
    for f in files:
        try:
            validate_attachment_file(f)
        except forms.ValidationError as exc:
            errors.append(f"{f.name}: {'; '.join(exc.messages)}")
    return errors


class CommentForm(StyledFormMixin, forms.ModelForm):
    """Public reply or internal staff note."""

    class Meta:
        model = Comment
        fields = ["message", "is_internal", "is_info_request"]
        widgets = {
            "message": forms.Textarea(
                attrs={"rows": 3, "placeholder": "Write an update, question, or resolution note..."}
            )
        }

    def __init__(self, *args, allow_internal: bool = False, **kwargs):
        super().__init__(*args, **kwargs)
        if not allow_internal:
            self.fields.pop("is_internal", None)
            self.fields.pop("is_info_request", None)
        self._apply_widget_classes()


class StaffTriageForm(StyledFormMixin, forms.ModelForm):
    """Staff/Admin operational triage, classification confirmation, and status update."""

    confirmed_category = forms.ModelChoiceField(
        queryset=Category.objects.filter(active=True).select_related("department"),
        required=False,
        empty_label="— Select Category —",
    )
    department = forms.ModelChoiceField(
        queryset=Department.objects.filter(active=True),
        required=False,
        empty_label="— Select Department —",
    )

    class Meta:
        model = Complaint
        fields = [
            "confirmed_category",
            "confirmed_priority",
            "department",
            "status",
            "resolution_notes",
        ]
        widgets = {
            "resolution_notes": forms.Textarea(
                attrs={"rows": 3, "placeholder": "Record investigation findings or resolution summary..."}
            )
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_widget_classes()


class FeedbackForm(StyledFormMixin, forms.ModelForm):
    """Post-resolution citizen satisfaction rating."""

    RATING_CHOICES = [
        (5, "5 — Very Satisfied"),
        (4, "4 — Satisfied"),
        (3, "3 — Neutral"),
        (2, "2 — Dissatisfied"),
        (1, "1 — Very Dissatisfied"),
    ]
    rating = forms.TypedChoiceField(choices=RATING_CHOICES, coerce=int)

    class Meta:
        model = Feedback
        fields = ["rating", "comment"]
        widgets = {
            "comment": forms.Textarea(
                attrs={"rows": 3, "placeholder": "Tell us about your resolution experience (optional)..."}
            )
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_widget_classes()


class SystemConfigurationForm(StyledFormMixin, forms.ModelForm):
    """Super Administrator form to manage system-wide operational & AI thresholds."""

    class Meta:
        model = SystemConfiguration
        fields = [
            "organization_name",
            "ai_confidence_threshold",
            "ai_duplicate_threshold",
            "auto_route_enabled",
            "email_notifications_enabled",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_widget_classes()
