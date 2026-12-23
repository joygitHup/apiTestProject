from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.suites.views import TestSuiteViewSet

app_name = "suites"

router = DefaultRouter()
router.register("suites", TestSuiteViewSet, basename="suite")

urlpatterns = [path("", include(router.urls))]
