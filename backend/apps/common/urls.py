from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.common.views import (
    AuditLogViewSet,
    CiTokenView,
    DashboardView,
    HealthView,
    MetricsView,
    SystemSettingsView,
)

app_name = "common"

router = DefaultRouter()
router.register("audit-logs", AuditLogViewSet, basename="audit-log")

urlpatterns = [
    path("health/", HealthView.as_view(), name="health"),
    path("dashboard/summary/", DashboardView.as_view(), name="dashboard-summary"),
    path("metrics/", MetricsView.as_view(), name="metrics"),
    path("system-settings/", SystemSettingsView.as_view(), name="system-settings"),
    path("system-settings/ci-token/", CiTokenView.as_view(), name="ci-token"),
    path("", include(router.urls)),
]
