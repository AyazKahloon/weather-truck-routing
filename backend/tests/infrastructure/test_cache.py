"""Cache decorators (Spec §8.5, §11.5): hits skip the provider, failures fall through."""

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

import pytest
from django.core.cache import caches

from tests.conftest import load_fixture
from truckroute.domain.errors import UpstreamUnavailable
from truckroute.domain.models import HourlySeries, LatLon, PlaceSuggestion, RawRoute, StoredPlan
from truckroute.infrastructure.cache import (
    MIN_WEATHER_HOURS,
    CachedGeocodingProvider,
    CachedRoutingProvider,
    CachedWeatherProvider,
    CachePlanStore,
    route_from_cache,
    route_to_cache,
)
from truckroute.infrastructure.stadia.mappers import routes_from_response

pytestmark = pytest.mark.anyio

START = datetime(2026, 12, 28, 14, tzinfo=UTC)
A, B, C = LatLon(32.8, -96.8), LatLon(35.5, -97.5), LatLon(39.7, -105.0)
DALLAS, DENVER = LatLon(32.7767, -96.797), LatLon(39.7392, -104.9903)


class CountingWeather:
    def __init__(self) -> None:
        self.calls: list[tuple[list[LatLon], int]] = []

    async def hourly(
        self, points: Sequence[LatLon], start_utc: datetime, hours: int
    ) -> dict[LatLon, HourlySeries]:
        self.calls.append((list(points), hours))
        return {
            p: HourlySeries(
                start_utc, (10.0,) * hours, (None,) * hours, (0.0,) * hours, (0.0,) * hours
            )
            for p in points
        }


class CountingRouting:
    def __init__(self) -> None:
        self.calls = 0
        self.routes = routes_from_response(load_fixture("stadia_route_via.json"))

    async def get_routes(self, *args: Any, **kwargs: Any) -> list[RawRoute]:
        self.calls += 1
        return self.routes


class CountingGeocoding:
    def __init__(self) -> None:
        self.calls = 0

    async def suggest(self, query: str) -> list[PlaceSuggestion]:
        self.calls += 1
        return [PlaceSuggestion("Dallas, TX, USA", LatLon(32.736212, -96.784359))]


class BrokenCache:
    async def aget_many(self, keys: list[str]) -> dict[str, Any]:
        raise ConnectionError("redis is down")

    async def aset_many(self, values: dict[str, Any], timeout: int) -> None:
        raise ConnectionError("redis is down")


async def test_weather_hit_avoids_the_provider() -> None:
    inner = CountingWeather()
    cached = CachedWeatherProvider(inner, caches["default"])

    first = await cached.hourly([A, B], START, 49)
    second = await cached.hourly([A, B], START, 49)

    assert len(inner.calls) == 1
    assert second == first


async def test_only_missing_points_are_fetched() -> None:
    inner = CountingWeather()
    cached = CachedWeatherProvider(inner, caches["default"])

    await cached.hourly([A, B], START, 49)
    result = await cached.hourly([A, B, C], START, 49)

    assert inner.calls[-1][0] == [C]
    assert set(result) == {A, B, C}


async def test_misses_are_fetched_for_at_least_the_heatmap_window() -> None:
    inner = CountingWeather()

    await CachedWeatherProvider(inner, caches["default"]).hourly([A], START, 12)

    assert inner.calls == [([A], MIN_WEATHER_HOURS)]


async def test_a_cached_series_that_is_too_short_is_refetched() -> None:
    inner = CountingWeather()
    cached = CachedWeatherProvider(inner, caches["default"])

    await cached.hourly([A], START, 49)
    result = await cached.hourly([A], START, 60)

    assert len(inner.calls) == 2
    assert result[A].hours == 60


async def test_a_different_start_hour_is_a_different_entry() -> None:
    inner = CountingWeather()
    cached = CachedWeatherProvider(inner, caches["default"])

    await cached.hourly([A], START, 49)
    await cached.hourly([A], START.replace(hour=15), 49)

    assert len(inner.calls) == 2


async def test_weather_cache_failure_falls_through() -> None:
    inner = CountingWeather()

    result = await CachedWeatherProvider(inner, BrokenCache()).hourly([A], START, 49)  # type: ignore[arg-type]

    assert set(result) == {A}
    assert len(inner.calls) == 1


def test_route_round_trips_through_the_compact_cache_form() -> None:
    route = routes_from_response(load_fixture("stadia_route_dallas_denver.json"))[0]

    assert route_from_cache(route_to_cache(route)) == route


async def test_route_hit_avoids_the_provider_within_a_load_bucket() -> None:
    inner = CountingRouting()
    cached = CachedRoutingProvider(inner, caches["default"])

    await cached.get_routes(DALLAS, DENVER, START, 41_000, alternatives=2)
    hit = await cached.get_routes(DALLAS, DENVER, START, 44_000, alternatives=2)
    await cached.get_routes(DALLAS, DENVER, START, 46_000, alternatives=2)

    assert hit == inner.routes
    assert inner.calls == 2


async def test_route_key_separates_vias_and_alternates() -> None:
    inner = CountingRouting()
    cached = CachedRoutingProvider(inner, caches["default"])

    await cached.get_routes(DALLAS, DENVER, START, 20_000, alternatives=2)
    await cached.get_routes(DALLAS, DENVER, START, 20_000, via=A)
    await cached.get_routes(DALLAS, DENVER, START, 20_000)

    assert inner.calls == 3


async def test_route_cache_failure_falls_through() -> None:
    inner = CountingRouting()

    routes = await CachedRoutingProvider(inner, BrokenCache()).get_routes(DALLAS, DENVER, START, 1)  # type: ignore[arg-type]

    assert routes == inner.routes


async def test_geocode_hit_is_shared_by_equivalent_queries() -> None:
    inner = CountingGeocoding()
    cached = CachedGeocodingProvider(inner, caches["default"])

    first = await cached.suggest("Dallas")
    second = await cached.suggest("  dallas ")

    assert inner.calls == 1
    assert second == first


async def test_geocode_cache_failure_falls_through() -> None:
    inner = CountingGeocoding()

    suggestions = await CachedGeocodingProvider(inner, BrokenCache()).suggest("dallas")  # type: ignore[arg-type]

    assert suggestions[0].label == "Dallas, TX, USA"


# --- plans -----------------------------------------------------------------------------------


def plan() -> StoredPlan:
    return StoredPlan(
        routes=(routes_from_response(load_fixture("stadia_route_via.json"))[0].points[:200],),
        start_utc=START,
        load_lb=42_000,
        scenario="calm",
    )


class FailingWrites:
    async def aset(self, *args: Any, **kwargs: Any) -> None:
        raise ConnectionError("redis is down")


async def test_a_plan_round_trips_through_the_cache() -> None:
    store = CachePlanStore(caches["default"])

    await store.save("p1", plan())

    assert await store.load("p1") == plan()
    assert await store.load("p2") is None


async def test_a_plan_that_cannot_be_saved_fails_the_request() -> None:
    with pytest.raises(UpstreamUnavailable):
        await CachePlanStore(FailingWrites()).save("p1", plan())  # type: ignore[arg-type]


async def test_a_plan_that_cannot_be_read_is_treated_as_missing() -> None:
    assert await CachePlanStore(BrokenCache()).load("p1") is None  # type: ignore[arg-type]
