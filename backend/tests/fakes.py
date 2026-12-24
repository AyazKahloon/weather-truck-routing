"""In-memory stand-ins for the ports (Spec §11.4). No network, fully deterministic."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from itertools import pairwise

from truckroute.domain.errors import NoRouteFound
from truckroute.domain.geo import haversine_miles, interpolate
from truckroute.domain.models import (
    HourlySeries,
    LatLon,
    PlaceSuggestion,
    RawRoute,
    StoredPlan,
    TimeProfile,
    WeatherSample,
)
from truckroute.domain.polyline_tools import route_miles

DALLAS = LatLon(32.7767, -96.797)
DENVER = LatLon(39.7392, -104.9903)
STEP_MI = 5.0
MPH = 60.0


def line_route(*stops: LatLon, mph: float = MPH) -> RawRoute:
    """A route through the given stops, with a point every ~5 miles, at a constant speed."""
    points: list[LatLon] = [stops[0]]
    for a, b in pairwise(stops):
        steps = max(1, round(haversine_miles(a, b) / STEP_MI))
        points.extend(interpolate(a, b, i / steps) for i in range(1, steps + 1))
    distance = sum(haversine_miles(a, b) for a, b in pairwise(points))
    duration = distance / mph * 3600
    return RawRoute(
        points=tuple(points),
        cum_miles=tuple(route_miles(points, distance)),
        distance_mi=distance,
        duration_s=duration,
        time_profile=TimeProfile(cum_miles=(0.0, distance), cum_seconds=(0.0, duration)),
    )


ViaAnswer = Callable[[LatLon], RawRoute | Exception]


@dataclass
class FakeRoutingProvider:
    """Answers the first request with `routes`; each via request with `via_answer(via)` (a
    route through the via, unless told otherwise). Records every call."""

    routes: list[RawRoute]
    via_answer: ViaAnswer | None = None
    calls: list[LatLon | None] = field(default_factory=list)

    async def get_routes(
        self,
        origin: LatLon,
        destination: LatLon,
        departure_utc: datetime,
        load_lb: float,
        via: LatLon | None = None,
        alternatives: int = 0,
    ) -> list[RawRoute]:
        self.calls.append(via)
        if via is None:
            if not self.routes:
                raise NoRouteFound("no route")
            return self.routes
        answer = self.via_answer(via) if self.via_answer else line_route(origin, via, destination)
        if isinstance(answer, Exception):
            raise answer
        return [answer]


WeatherAt = Callable[[LatLon, int], WeatherSample]


def calm(point: LatLon, hour: int) -> WeatherSample:
    return WeatherSample(wind_mph=8.0, gust_mph=12.0, rain_in_hr=0.0, snow_in_hr=0.0)


@dataclass
class FakeWeatherProvider:
    """Weather from a function of (point, hour index). Records every call's points and hours."""

    weather_at: WeatherAt = calm
    calls: list[tuple[list[LatLon], datetime, int]] = field(default_factory=list)

    async def hourly(
        self, points: Sequence[LatLon], start_utc: datetime, hours: int
    ) -> dict[LatLon, HourlySeries]:
        self.calls.append((list(points), start_utc, hours))
        result = {}
        for point in points:
            samples = [self.weather_at(point, hour) for hour in range(hours)]
            result[point] = HourlySeries(
                start_utc=start_utc,
                wind_mph=tuple(s.wind_mph for s in samples),
                gust_mph=tuple(s.gust_mph for s in samples),
                rain_in_hr=tuple(s.rain_in_hr for s in samples),
                snow_in_hr=tuple(s.snow_in_hr for s in samples),
            )
        return result


@dataclass
class FixedTimezones:
    zone: str = "America/Chicago"

    def tz_for(self, point: LatLon) -> str:
        return self.zone


@dataclass
class InMemoryPlanStore:
    plans: dict[str, StoredPlan] = field(default_factory=dict)

    async def save(self, plan_id: str, plan: StoredPlan) -> None:
        self.plans[plan_id] = plan

    async def load(self, plan_id: str) -> StoredPlan | None:
        return self.plans.get(plan_id)


@dataclass
class FakeGeocodingProvider:
    calls: list[str] = field(default_factory=list)

    async def suggest(self, query: str) -> list[PlaceSuggestion]:
        self.calls.append(query)
        return [PlaceSuggestion("Dallas, TX, USA", DALLAS)]


def fixed_clock(moment: datetime) -> Callable[[], datetime]:
    return lambda: moment


NOW = datetime(2026, 12, 28, 12, tzinfo=UTC)
