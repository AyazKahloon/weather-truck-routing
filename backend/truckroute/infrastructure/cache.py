"""Caching decorators around the providers (Spec §8.5). Same Protocol in, same Protocol out.

Rules: one batched get_many / set_many per call (Upstash bills per command); a cache failure is
logged and the call falls through to the provider; risk and ranking are never cached.
"""

import logging
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote

import polyline
from django.core.cache.backends.base import BaseCache

from truckroute.domain.constants import HEATMAP_HOURS
from truckroute.domain.errors import UpstreamUnavailable
from truckroute.domain.models import (
    HourlySeries,
    LatLon,
    PlaceSuggestion,
    RawRoute,
    StoredPlan,
    TimeProfile,
)
from truckroute.domain.polyline_tools import route_miles
from truckroute.domain.ports import GeocodingProvider, RoutingProvider, WeatherProvider
from truckroute.infrastructure.stadia.geocoding import normalize_query

logger = logging.getLogger(__name__)

WEATHER_TTL_S = 60 * 60
ROUTE_TTL_S = 6 * 60 * 60
GEOCODE_TTL_S = 30 * 24 * 60 * 60
PLAN_TTL_S = 60 * 60
LOAD_BUCKET_LB = 5_000
MIN_WEATHER_HOURS = HEATMAP_HOURS + 1
POLYLINE_PRECISION = 6


# --- weather ---------------------------------------------------------------------------------


def weather_key(point: LatLon, start_utc: datetime) -> str:
    return f"wx:v1:{point.lat:.1f}:{point.lon:.1f}:{start_utc:%Y%m%d%H}"


def series_to_cache(series: HourlySeries) -> dict[str, Any]:
    return {
        "start": int(series.start_utc.timestamp()),
        "wind": list(series.wind_mph),
        "gust": list(series.gust_mph),
        "rain": list(series.rain_in_hr),
        "snow": list(series.snow_in_hr),
    }


def series_from_cache(value: dict[str, Any]) -> HourlySeries:
    return HourlySeries(
        start_utc=datetime.fromtimestamp(value["start"], UTC),
        wind_mph=tuple(value["wind"]),
        gust_mph=tuple(value["gust"]),
        rain_in_hr=tuple(value["rain"]),
        snow_in_hr=tuple(value["snow"]),
    )


class CachedWeatherProvider:
    """Caches each point's series under its 0.1° cell and start hour. Misses are fetched for at
    least the heatmap's 49 hours, so the plan's checkpoints and the heatmap, which both start
    at the departure hour, share the same entries."""

    def __init__(
        self, inner: WeatherProvider, cache: BaseCache, ttl_s: int = WEATHER_TTL_S
    ) -> None:
        self._inner = inner
        self._cache = cache
        self._ttl_s = ttl_s

    async def hourly(
        self, points: Sequence[LatLon], start_utc: datetime, hours: int
    ) -> dict[LatLon, HourlySeries]:
        keys = {point: weather_key(point, start_utc) for point in dict.fromkeys(points)}
        cached = await _get_many(self._cache, list(keys.values()))
        found: dict[LatLon, HourlySeries] = {}
        for point, key in keys.items():
            value = cached.get(key)
            if value is not None and len(value["wind"]) >= hours:
                found[point] = series_from_cache(value)
        missing = [point for point in keys if point not in found]
        if missing:
            fetched = await self._inner.hourly(missing, start_utc, max(hours, MIN_WEATHER_HOURS))
            await _set_many(
                self._cache,
                {keys[point]: series_to_cache(series) for point, series in fetched.items()},
                self._ttl_s,
            )
            found.update(fetched)
        return found


# --- routing ---------------------------------------------------------------------------------


def route_key(
    origin: LatLon,
    destination: LatLon,
    via: LatLon | None,
    load_lb: float,
    departure_utc: datetime,
    alternatives: int,
) -> str:
    via_part = "none" if via is None else _coord(via)
    bucket = int(load_lb // LOAD_BUCKET_LB)
    return (
        f"route:v1:{_coord(origin)}:{_coord(destination)}:{via_part}:{bucket}:"
        f"{departure_utc:%Y%m%d%H}:{alternatives}"
    )


def _coord(point: LatLon) -> str:
    return f"{point.lat:.5f},{point.lon:.5f}"


def route_to_cache(route: RawRoute) -> dict[str, Any]:
    """Points as an encoded polyline: a 9,000-point route stays a few tens of KB."""
    return {
        "shape": polyline.encode([(p.lat, p.lon) for p in route.points], POLYLINE_PRECISION),
        "distance": route.distance_mi,
        "duration": route.duration_s,
        "profile_miles": list(route.time_profile.cum_miles),
        "profile_seconds": list(route.time_profile.cum_seconds),
    }


def route_from_cache(value: dict[str, Any]) -> RawRoute:
    points = tuple(
        LatLon(lat, lon) for lat, lon in polyline.decode(value["shape"], POLYLINE_PRECISION)
    )
    return RawRoute(
        points=points,
        cum_miles=tuple(route_miles(points, value["distance"])),
        distance_mi=value["distance"],
        duration_s=value["duration"],
        time_profile=TimeProfile(
            cum_miles=tuple(value["profile_miles"]), cum_seconds=tuple(value["profile_seconds"])
        ),
    )


class CachedRoutingProvider:
    """Load is bucketed to 5,000 lb and departure to the hour: routes barely change within
    those, and a cache hit also saves a call against the daily routing quota."""

    def __init__(self, inner: RoutingProvider, cache: BaseCache, ttl_s: int = ROUTE_TTL_S) -> None:
        self._inner = inner
        self._cache = cache
        self._ttl_s = ttl_s

    async def get_routes(
        self,
        origin: LatLon,
        destination: LatLon,
        departure_utc: datetime,
        load_lb: float,
        via: LatLon | None = None,
        alternatives: int = 0,
    ) -> list[RawRoute]:
        key = route_key(origin, destination, via, load_lb, departure_utc, alternatives)
        cached = (await _get_many(self._cache, [key])).get(key)
        if cached is not None:
            return [route_from_cache(value) for value in cached]
        routes = await self._inner.get_routes(
            origin, destination, departure_utc, load_lb, via=via, alternatives=alternatives
        )
        await _set_many(self._cache, {key: [route_to_cache(r) for r in routes]}, self._ttl_s)
        return routes


# --- geocoding -------------------------------------------------------------------------------


def geocode_key(query: str) -> str:
    return f"geo:v1:{quote(normalize_query(query), safe='')}"


class CachedGeocodingProvider:
    def __init__(
        self, inner: GeocodingProvider, cache: BaseCache, ttl_s: int = GEOCODE_TTL_S
    ) -> None:
        self._inner = inner
        self._cache = cache
        self._ttl_s = ttl_s

    async def suggest(self, query: str) -> list[PlaceSuggestion]:
        key = geocode_key(query)
        cached = (await _get_many(self._cache, [key])).get(key)
        if cached is not None:
            return [PlaceSuggestion(label, LatLon(lat, lon)) for label, lat, lon in cached]
        suggestions = await self._inner.suggest(query)
        value = [(s.label, s.position.lat, s.position.lon) for s in suggestions]
        await _set_many(self._cache, {key: value}, self._ttl_s)
        return suggestions


# --- plans -----------------------------------------------------------------------------------


def plan_key(plan_id: str) -> str:
    return f"plan:v1:{plan_id}"


class CachePlanStore:
    """Plans live only in the cache (the app has no database). Unlike the provider caches, a
    write failure here is not hidden: without the stored plan the heatmap cannot be built,
    so the error surfaces and the request fails clearly."""

    def __init__(self, cache: BaseCache, ttl_s: int = PLAN_TTL_S) -> None:
        self._cache = cache
        self._ttl_s = ttl_s

    async def save(self, plan_id: str, plan: StoredPlan) -> None:
        value = {
            "routes": [
                polyline.encode([(p.lat, p.lon) for p in route], POLYLINE_PRECISION)
                for route in plan.routes
            ],
            "start": int(plan.start_utc.timestamp()),
            "load_lb": plan.load_lb,
            "scenario": plan.scenario,
        }
        try:
            await self._cache.aset(plan_key(plan_id), value, timeout=self._ttl_s)
        except Exception as error:
            logger.exception("could not store plan %s", plan_id)
            raise UpstreamUnavailable("Could not save the plan; please try again.") from error

    async def load(self, plan_id: str) -> StoredPlan | None:
        value = (await _get_many(self._cache, [plan_key(plan_id)])).get(plan_key(plan_id))
        if value is None:
            return None
        return StoredPlan(
            routes=tuple(
                tuple(LatLon(lat, lon) for lat, lon in polyline.decode(shape, POLYLINE_PRECISION))
                for shape in value["routes"]
            ),
            start_utc=datetime.fromtimestamp(value["start"], UTC),
            load_lb=value["load_lb"],
            scenario=value["scenario"],
        )


# --- fail-open cache access ------------------------------------------------------------------


async def _get_many(cache: BaseCache, keys: list[str]) -> dict[str, Any]:
    try:
        return await cache.aget_many(keys)
    except Exception:
        logger.exception("cache read failed; falling through to the provider")
        return {}


async def _set_many(cache: BaseCache, values: dict[str, Any], ttl_s: int) -> None:
    if not values:
        return
    try:
        await cache.aset_many(values, timeout=ttl_s)
    except Exception:
        logger.exception("cache write failed; continuing without caching")
