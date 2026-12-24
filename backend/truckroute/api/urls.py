from django.urls import path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from truckroute.api.views import (
    HealthView,
    HeatmapView,
    PlacesSuggestView,
    PlanView,
    ScenariosView,
)

urlpatterns = [
    path("health/", HealthView.as_view(), name="health"),
    path("schema/", SpectacularAPIView.as_view(), name="schema"),
    path("docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
    path("places/suggest", PlacesSuggestView.as_view(), name="places-suggest"),
    path("plan", PlanView.as_view(), name="plan"),
    path("heatmap/<str:plan_id>", HeatmapView.as_view(), name="heatmap"),
    path("scenarios", ScenariosView.as_view(), name="scenarios"),
]
