from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.executions.views import (
    CiTriggerView,
    SchedulerStatusView,
    TestRunViewSet,
    allure_report_view,
)

app_name = "executions"

router = DefaultRouter()
router.register("runs", TestRunViewSet, basename="run")

urlpatterns = [
    path(
        "scheduler/status/",
        SchedulerStatusView.as_view(),
        name="scheduler-status",
    ),
    path(
        "runs/ci-trigger/",
        CiTriggerView.as_view(),
        name="run-ci-trigger",
    ),
    path("", include(router.urls)),
    path(
        "runs/<int:run_id>/report/<str:ticket>/",
        allure_report_view,
        name="allure-report-index",
    ),
    path(
        "runs/<int:run_id>/report/<str:ticket>/<path:asset>",
        allure_report_view,
        name="allure-report-asset",
    ),
]
