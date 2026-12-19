"""Root URL configuration for Intelligent Complaint Management System."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView
from .health import health_check_view

urlpatterns = [
    path("health/", health_check_view, name="health_check"),
    path("admin/", admin.site.urls),
    path("", RedirectView.as_view(pattern_name="complaints:dashboard", permanent=False), name="home"),
    path("accounts/", include("accounts.urls")),
    path("complaints/", include("complaints.urls")),
    path("departments/", include("departments.urls")),
    path("assignments/", include("assignments.urls")),
    path("notifications/", include("notifications.urls")),
    path("analytics/", include("analytics.urls")),
    path("ai/", include("ai_engine.urls")),
    path("api/", include("complaints.api_urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
