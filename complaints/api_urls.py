"""DRF router and JWT auth endpoints."""

from django.urls import include, path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from .api_views import (
    AnalyticsSummaryAPIView,
    CategoryViewSet,
    ComplaintViewSet,
    CurrentUserAPIView,
    DepartmentViewSet,
    NotificationListAPIView,
    NotificationMarkReadAPIView,
    RegisterAPIView,
)

router = DefaultRouter()
router.register("complaints", ComplaintViewSet, basename="api-complaints")
router.register("departments", DepartmentViewSet, basename="api-departments")
router.register("categories", CategoryViewSet, basename="api-categories")

urlpatterns = [
    path("", include(router.urls)),
    path("notifications/", NotificationListAPIView.as_view(), name="api-notifications"),
    path("notifications/<int:pk>/read/", NotificationMarkReadAPIView.as_view(), name="api-notification-read"),
    path("analytics/summary/", AnalyticsSummaryAPIView.as_view(), name="api-analytics-summary"),
    path("auth/register/", RegisterAPIView.as_view(), name="api-register"),
    path("auth/me/", CurrentUserAPIView.as_view(), name="api-me"),
    path("auth/token/", TokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("auth/token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
]
