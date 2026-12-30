from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.uiauto.views import UiElementViewSet

app_name = "uiauto"

router = DefaultRouter()
router.register("ui-elements", UiElementViewSet, basename="ui-element")

urlpatterns = [path("", include(router.urls))]
