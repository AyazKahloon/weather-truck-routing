"""Dependency wiring (Spec §3.1): the only module that knows which concrete adapters exist."""

from dataclasses import dataclass
from functools import cache

from django.conf import settings
from django.core.cache import caches
from django.core.cache.backends.base import BaseCache

from truckroute.application.autocomplete import AutocompleteUseCase
from truckroute.application.build_heatmap import BuildHeatmapUseCase
from truckroute.application.plan_trip import PlanTripUseCase
from truckroute.domain.ports import (
    GeocodingProvider,
    PlanStore,
    RoutingProvider,
    TimezoneLookup,
    WeatherProvider,
)
from truckroute.infrastructure.cache import (
    CachedGeocodingProvider,
    CachedRoutingProvider,
    CachedWeatherProvider,
    CachePlanStore,
)
from truckroute.infrastructure.http import client_factory
from truckroute.infrastructure.openmeteo.client import OpenMeteoWeatherProvider
from truckroute.infrastructure.quota import DailyQuota
from truckroute.infrastructure.scenario.provider import ScenarioWeatherProvider
from truckroute.infrastructure.scenario.scenarios import get_scenario
from truckroute.infrastructure.stadia.geocoding import StadiaGeocodingProvider
from truckroute.infrastructure.stadia.routing import StadiaRoutingProvider
from truckroute.infrastructure.timezones import TimezoneFinderLookup


@dataclass(frozen=True, slots=True)
class Container:
    routing: RoutingProvider
    geocoding: GeocodingProvider
    live_weather: WeatherProvider
    timezones: TimezoneLookup
    plans: PlanStore
    cache: BaseCache

    def weather_for(self, scenario_id: str | None) -> WeatherProvider:
        """Real forecasts, or a named synthetic scenario (raises UnknownScenario)."""
        if scenario_id is None:
            return self.live_weather
        return ScenarioWeatherProvider(get_scenario(scenario_id))

    def plan_trip(self) -> PlanTripUseCase:
        return PlanTripUseCase(
            routing=self.routing,
            weather_for=self.weather_for,
            timezones=self.timezones,
            plans=self.plans,
        )

    def build_heatmap(self) -> BuildHeatmapUseCase:
        return BuildHeatmapUseCase(plans=self.plans, weather_for=self.weather_for)

    def autocomplete(self) -> AutocompleteUseCase:
        return AutocompleteUseCase(geocoding=self.geocoding, timezones=self.timezones)


def build_container() -> Container:
    shared_cache = caches["default"]
    timezones = TimezoneFinderLookup()
    stadia_client = client_factory(params={"api_key": settings.STADIA_MAPS_API_KEY})
    routing = StadiaRoutingProvider(
        client_factory=stadia_client,
        timezones=timezones,
        quota=DailyQuota(shared_cache, "routing", settings.ROUTING_DAILY_CAP),
        empty_truck_lb=settings.EMPTY_TRUCK_LB,
    )
    geocoding = StadiaGeocodingProvider(
        client_factory=stadia_client,
        quota=DailyQuota(shared_cache, "geocode", settings.GEOCODE_DAILY_CAP),
    )
    weather = OpenMeteoWeatherProvider(
        base_url=settings.OPEN_METEO_BASE_URL, client_factory=client_factory()
    )
    return Container(
        routing=CachedRoutingProvider(routing, shared_cache),
        geocoding=CachedGeocodingProvider(geocoding, shared_cache),
        live_weather=CachedWeatherProvider(weather, shared_cache),
        timezones=timezones,
        plans=CachePlanStore(shared_cache),
        cache=shared_cache,
    )


@cache
def get_container() -> Container:
    return build_container()
