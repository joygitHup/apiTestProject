from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.testcases.views import TestCaseViewSet

app_name = "testcases"

router = DefaultRouter()
router.register("testcases", TestCaseViewSet, basename="testcase")

urlpatterns = [path("", include(router.urls))]
