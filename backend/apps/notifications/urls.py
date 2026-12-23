from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.notifications.views import NotificationChannelViewSet

app_name = "notifications"

router = DefaultRouter()
router.register("notifications", NotificationChannelViewSet, basename="notification")

urlpatterns = [path("", include(router.urls))]
