"""Ports (Spec §8.1): what the application needs from the outside world, and nothing more.

Adapters in `infrastructure/` implement these; tests use fakes. Implementations raise only
domain errors (NoRouteFound, BeyondForecastHorizon, UpstreamUnavailable, QuotaExceeded).
"""

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from truckroute.domain.models import (
    HourlySeries,
    LatLon,
    PlaceSuggestion,
    RawRoute,
    StoredPlan,
)


class RoutingProvider(Protocol):
    async def get_routes(
        self,
        origin: LatLon,
        destination: LatLon,
        departure_utc: datetime,
        load_lb: float,
        via: LatLon | None = None,
        alternatives: int = 0,
    ) -> list[RawRoute]:
        """The primary route first, then up to `alternatives` alternates (none with a via)."""
        ...


class GeocodingProvider(Protocol):
    async def suggest(self, query: str) -> list[PlaceSuggestion]: ...


class WeatherProvider(Protocol):
    async def hourly(
        self, points: Sequence[LatLon], start_utc: datetime, hours: int
    ) -> dict[LatLon, HourlySeries]:
        """At least `hours` hourly records from `start_utc` for every point, keyed as given."""
        ...


class TimezoneLookup(Protocol):
    def tz_for(self, point: LatLon) -> str:
        """IANA timezone name, e.g. "America/Chicago"."""
        ...


class PlanStore(Protocol):
    """Keeps a plan between the plan response and the heatmap request (Spec §8.5)."""

    async def save(self, plan_id: str, plan: StoredPlan) -> None: ...

    async def load(self, plan_id: str) -> StoredPlan | None: ...
