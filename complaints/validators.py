"""File upload validators for complaint attachments."""

from pathlib import Path
from django.conf import settings
from django.core.exceptions import ValidationError


def validate_attachment_file(file_obj) -> None:
    """Validate uploaded attachment extension and size."""
    max_bytes = getattr(settings, "MAX_UPLOAD_SIZE_BYTES", 5 * 1024 * 1024)
    allowed_exts = getattr(
        settings,
        "ALLOWED_ATTACHMENT_EXTENSIONS",
        {".pdf", ".png", ".jpg", ".jpeg", ".txt", ".docx"},
    )
    ext = Path(file_obj.name).suffix.lower()
    if ext not in allowed_exts:
        allowed_str = ", ".join(sorted(allowed_exts))
        raise ValidationError(f"Unsupported file type '{ext}'. Allowed types: {allowed_str}.")
    if file_obj.size > max_bytes:
        max_mb = max_bytes / (1024 * 1024)
        raise ValidationError(f"File exceeds the maximum size limit of {max_mb:.1f} MB.")
