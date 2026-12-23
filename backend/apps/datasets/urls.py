from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.datasets.views import DataSetViewSet

app_name = "datasets"

router = DefaultRouter()
router.register("datasets", DataSetViewSet, basename="dataset")

urlpatterns = [path("", include(router.urls))]
