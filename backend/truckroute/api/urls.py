from django.urls import path
from drf_spectacular.views import SpectacularAPIView

from truckroute.api.views import HealthView

urlpatterns = [
    path("health/", HealthView.as_view(), name="health"),
    path("schema/", SpectacularAPIView.as_view(), name="schema"),
]
