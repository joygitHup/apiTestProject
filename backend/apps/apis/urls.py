from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.apis.views import ApiDefinitionViewSet, MockRuleViewSet

app_name = "apis"

router = DefaultRouter()
router.register("apis", ApiDefinitionViewSet, basename="api")
router.register("mock-rules", MockRuleViewSet, basename="mock-rule")

urlpatterns = [path("", include(router.urls))]
