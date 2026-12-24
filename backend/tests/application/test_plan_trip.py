"""PlanTripUseCase end to end with fakes (Spec §11.4)."""

from datetime import UTC, datetime, timedelta

import pytest

from tests.fakes import (
    DALLAS,
    DENVER,
    NOW,
    FakeRoutingProvider,
    FakeWeatherProvider,
    FixedTimezones,
    InMemoryPlanStore,
    calm,
    fixed_clock,
    line_route,
)
from truckroute.application.dto import PlanRequest
from truckroute.application.plan_trip import PlanTripUseCase
from truckroute.domain.errors import (
    BeyondForecastHorizon,
    InvalidTripRequest,
    NoRouteFound,
    QuotaExceeded,
    UnknownScenario,
    UpstreamUnavailable,
)
from truckroute.domain.geo import bearing, haversine_miles, interpolate, offset_point, round_coord
from truckroute.domain.models import LatLon, RankingCriterion, RiskFactor, RiskLevel, WeatherSample
from truckroute.domain.ports import WeatherProvider

pytestmark = pytest.mark.anyio

MIDPOINT = interpolate(DALLAS, DENVER, 0.5)
HEADING = bearing(DALLAS, DENVER)
NORTH_VIA = offset_point(MIDPOINT, HEADING + 90, 80)  # right of travel: north-east
SOUTH_VIA = offset_point(MIDPOINT, HEADING - 90, 60)  # left of travel: south-west
STRAIGHT = line_route(DALLAS, DENVER)
VIA_NORTH = line_route(DALLAS, NORTH_VIA, DENVER)
VIA_SOUTH = line_route(DALLAS, SOUTH_VIA, DENVER)
DEPARTURE_LOCAL = datetime(2026, 12, 28, 8, 0)  # 14:00 UTC in Chicago (CST)


def request(**overrides: object) -> PlanRequest:
    values: dict[str, object] = {
        "origin": DALLAS,
        "destination": DENVER,
        "departure_local": DEPARTURE_LOCAL,
        "load_lb": 20_000,
        "interval_mi": 25,
        "scenario": None,
    }
    values.update(overrides)
    return PlanRequest(**values)  # type: ignore[arg-type]


def use_case(
    routing: FakeRoutingProvider,
    weather: FakeWeatherProvider | None = None,
    plans: InMemoryPlanStore | None = None,
    timezones: object = None,
    now: datetime = NOW,
) -> PlanTripUseCase:
    provider = weather or FakeWeatherProvider()

    def weather_for(scenario: str | None) -> WeatherProvider:
        if scenario not in (None, "calm"):
            raise UnknownScenario(scenario)
        return provider

    return PlanTripUseCase(
        routing=routing,
        weather_for=weather_for,
        timezones=timezones or FixedTimezones(),  # type: ignore[arg-type]
        plans=plans or InMemoryPlanStore(),
        clock=fixed_clock(now),
    )


def storm_on_the_straight_line(point: LatLon, hour: int) -> WeatherSample:
    """Severe wind within 40 mi of the trip's midpoint: only the direct route crosses it."""
    if haversine_miles(point, MIDPOINT) < 40:
        return WeatherSample(wind_mph=50.0, gust_mph=70.0, rain_in_hr=0.0, snow_in_hr=0.0)
    return calm(point, hour)


# --- getting three routes --------------------------------------------------------------------


async def test_three_distinct_provider_routes_need_no_detours() -> None:
    routing = FakeRoutingProvider(routes=[STRAIGHT, VIA_NORTH, VIA_SOUTH])

    result = await use_case(routing).execute(request())

    assert [r.route_id for r in result.routes] == ["A", "B", "C"]
    assert routing.calls == [None]
    assert result.notice is None


async def test_one_provider_route_is_topped_up_with_via_detours() -> None:
    routing = FakeRoutingProvider(routes=[STRAIGHT])

    result = await use_case(routing).execute(request())

    assert len(result.routes) == 3
    assert routing.calls[0] is None
    assert len(routing.calls) == 3  # the first pair of vias (50% left and right) both succeed
    assert result.routes[0].distance_mi == pytest.approx(STRAIGHT.distance_mi)


async def test_a_duplicate_provider_alternate_is_dropped_and_replaced() -> None:
    near_copy = line_route(DALLAS, offset_point(MIDPOINT, HEADING + 90, 0.2), DENVER)
    routing = FakeRoutingProvider(routes=[STRAIGHT, near_copy])

    result = await use_case(routing).execute(request())

    assert len(result.routes) == 3
    assert all(via is not None for via in routing.calls[1:])


async def test_two_provider_routes_need_one_more() -> None:
    routing = FakeRoutingProvider(routes=[STRAIGHT, VIA_NORTH])

    result = await use_case(routing).execute(request())

    assert len(result.routes) == 3
    assert len(routing.calls) == 3  # one round of two vias; the first distinct one is kept


async def test_failed_detours_leave_fewer_routes_with_a_notice() -> None:
    routing = FakeRoutingProvider(routes=[STRAIGHT], via_answer=lambda via: NoRouteFound("x"))

    result = await use_case(routing).execute(request())

    assert len(result.routes) == 1
    assert len(routing.calls) == 7  # primary + all six via candidates
    assert result.notice == "Only 1 distinct truck route could be found for this trip."
    assert result.reason == "Route A is the only route available."


async def test_slow_detours_are_rejected() -> None:
    crawl = line_route(DALLAS, NORTH_VIA, DENVER, mph=20)
    routing = FakeRoutingProvider(routes=[STRAIGHT], via_answer=lambda via: crawl)

    result = await use_case(routing).execute(request())

    assert len(result.routes) == 1


@pytest.mark.parametrize("error", [QuotaExceeded("cap"), UpstreamUnavailable("down")])
async def test_detours_stop_when_routing_is_exhausted(error: Exception) -> None:
    routing = FakeRoutingProvider(routes=[STRAIGHT], via_answer=lambda via: error)

    result = await use_case(routing).execute(request())

    assert len(result.routes) == 1
    assert len(routing.calls) == 3  # one round, then it stops
    assert result.notice is not None


async def test_two_routes_get_a_plural_notice() -> None:
    routing = FakeRoutingProvider(
        routes=[STRAIGHT, VIA_NORTH], via_answer=lambda v: NoRouteFound("x")
    )

    result = await use_case(routing).execute(request())

    assert result.notice == "Only 2 distinct truck routes could be found for this trip."


async def test_no_route_at_all_is_an_error() -> None:
    with pytest.raises(NoRouteFound):
        await use_case(FakeRoutingProvider(routes=[])).execute(request())


async def test_unexpected_detour_errors_are_not_swallowed() -> None:
    routing = FakeRoutingProvider(routes=[STRAIGHT], via_answer=lambda via: RuntimeError("bug"))

    with pytest.raises(RuntimeError):
        await use_case(routing).execute(request())


# --- weather -----------------------------------------------------------------------------


async def test_weather_is_fetched_once_for_each_unique_rounded_cell() -> None:
    weather = FakeWeatherProvider()
    routing = FakeRoutingProvider(routes=[STRAIGHT, VIA_NORTH, VIA_SOUTH])

    result = await use_case(routing, weather).execute(request(interval_mi=10))

    assert len(weather.calls) == 1
    points, start, hours = weather.calls[0]
    expected = {
        round_coord(cp.checkpoint.position) for route in result.routes for cp in route.checkpoints
    }
    assert len(points) == len(set(points))
    assert set(points) == expected
    assert start == datetime(2026, 12, 28, 14, tzinfo=UTC)
    last_eta = max(cp.checkpoint.eta_utc for r in result.routes for cp in r.checkpoints)
    assert start + timedelta(hours=hours - 1) >= last_eta


async def test_missing_wind_is_flagged_on_the_checkpoint() -> None:
    weather = FakeWeatherProvider(
        weather_at=lambda p, h: WeatherSample(None, None, rain_in_hr=0.3, snow_in_hr=0.0)
    )

    result = await use_case(FakeRoutingProvider(routes=[STRAIGHT]), weather).execute(request())

    checkpoint = result.routes[0].checkpoints[0]
    assert checkpoint.risk.data_missing
    assert checkpoint.risk.level == RiskLevel.HIGH


async def test_a_cell_missing_from_the_weather_answer_is_an_upstream_failure() -> None:
    class ForgetfulWeather(FakeWeatherProvider):
        async def hourly(self, points, start_utc, hours):  # type: ignore[no-untyped-def]
            return {}

    with pytest.raises(UpstreamUnavailable):
        await use_case(FakeRoutingProvider(routes=[STRAIGHT]), ForgetfulWeather()).execute(
            request()
        )


# --- risk and recommendation -------------------------------------------------------------


async def test_the_route_around_the_storm_is_recommended() -> None:
    faster_south = line_route(DALLAS, SOUTH_VIA, DENVER, mph=70)
    routing = FakeRoutingProvider(routes=[STRAIGHT, VIA_NORTH, faster_south])
    weather = FakeWeatherProvider(weather_at=storm_on_the_straight_line)

    result = await use_case(routing, weather).execute(request())

    route_a = result.routes[0]
    assert route_a.summary.severe_mi > 0
    assert result.routes[1].summary.severe_mi == 0
    assert result.recommended_route_id == "C"
    # B and C both avoid the storm, so speed decides between the winner and the runner-up.
    assert result.deciding_criterion == RankingCriterion.DURATION
    assert result.reason.startswith("Route C recommended")


async def test_load_rules_reach_the_checkpoints() -> None:
    weather = FakeWeatherProvider(weather_at=storm_on_the_straight_line)
    routing = FakeRoutingProvider(routes=[STRAIGHT], via_answer=lambda via: NoRouteFound("x"))

    light = await use_case(routing, weather).execute(request(load_lb=20_000))
    heavy = await use_case(routing, weather).execute(request(load_lb=30_001))

    assert max(cp.risk.level for cp in light.routes[0].checkpoints) == RiskLevel.SEVERE
    worst = max(heavy.routes[0].checkpoints, key=lambda cp: cp.risk.level)
    assert worst.risk.level == RiskLevel.NO_TRAVEL
    assert worst.risk.drivers == (RiskFactor.WIND_LOAD,)
    assert heavy.notice is not None and "No Travel" in heavy.notice


async def test_level_miles_add_up_to_each_route_distance() -> None:
    weather = FakeWeatherProvider(weather_at=storm_on_the_straight_line)
    routing = FakeRoutingProvider(routes=[STRAIGHT, VIA_NORTH, VIA_SOUTH])

    result = await use_case(routing, weather).execute(request(interval_mi=50))

    for route in result.routes:
        s = route.summary
        total = s.no_travel_mi + s.severe_mi + s.high_mi + s.moderate_mi + s.low_mi
        assert total == pytest.approx(route.distance_mi, abs=0.01)


# --- time --------------------------------------------------------------------------------


async def test_departure_is_entered_in_origin_local_time() -> None:
    result = await use_case(FakeRoutingProvider(routes=[STRAIGHT])).execute(request())

    assert result.departure_utc == datetime(2026, 12, 28, 14, tzinfo=UTC)
    assert result.routes[0].checkpoints[0].checkpoint.eta_utc == result.departure_utc


@pytest.mark.parametrize(
    ("local", "now", "expected_utc"),
    [
        # 02:30 does not exist on the spring-forward night; it is read with the standard-time
        # offset (-6 h), so the truck leaves at 03:30 daylight time, never an hour early.
        (datetime(2027, 3, 14, 2, 30), datetime(2027, 3, 13, tzinfo=UTC), (2027, 3, 14, 8, 30)),
        # 01:30 happens twice on the fall-back night; the first one (daylight time, -5 h) is used.
        (datetime(2027, 11, 7, 1, 30), datetime(2027, 11, 6, tzinfo=UTC), (2027, 11, 7, 6, 30)),
    ],
)
async def test_daylight_saving_edges_resolve_deterministically(
    local: datetime, now: datetime, expected_utc: tuple[int, ...]
) -> None:
    result = await use_case(FakeRoutingProvider(routes=[STRAIGHT]), now=now).execute(
        request(departure_local=local)
    )

    assert result.departure_utc == datetime(*expected_utc, tzinfo=UTC)


async def test_each_checkpoint_gets_its_own_timezone() -> None:
    class ByLongitude:
        def tz_for(self, point: LatLon) -> str:
            return "America/Denver" if point.lon < -102 else "America/Chicago"

    result = await use_case(
        FakeRoutingProvider(routes=[STRAIGHT]), timezones=ByLongitude()
    ).execute(request())

    zones = [cp.tz for cp in result.routes[0].checkpoints]
    assert zones[0] == "America/Chicago"
    assert zones[-1] == "America/Denver"


async def test_a_departure_more_than_an_hour_ago_is_refused() -> None:
    with pytest.raises(InvalidTripRequest, match="past"):
        await use_case(
            FakeRoutingProvider(routes=[STRAIGHT]), now=datetime(2026, 12, 28, 15, 1, tzinfo=UTC)
        ).execute(request())


async def test_a_departure_up_to_an_hour_ago_is_accepted() -> None:
    plan = use_case(
        FakeRoutingProvider(routes=[STRAIGHT]), now=datetime(2026, 12, 28, 15, 0, tzinfo=UTC)
    )

    assert (await plan.execute(request())).routes


async def test_a_departure_beyond_the_forecast_is_refused_before_routing() -> None:
    routing = FakeRoutingProvider(routes=[STRAIGHT])

    with pytest.raises(BeyondForecastHorizon):
        await use_case(routing).execute(request(departure_local=datetime(2027, 1, 13, 8, 0)))
    assert routing.calls == []


async def test_a_trip_that_ends_beyond_the_forecast_is_refused() -> None:
    """Departs at 17:00 local on the last forecast day; arrives (11 h later) the next day."""
    with pytest.raises(BeyondForecastHorizon):
        await use_case(FakeRoutingProvider(routes=[STRAIGHT])).execute(
            request(departure_local=datetime(2027, 1, 12, 12, 0))
        )


# --- request rules -----------------------------------------------------------------------


async def test_origin_and_destination_must_differ() -> None:
    with pytest.raises(InvalidTripRequest, match="different"):
        await use_case(FakeRoutingProvider(routes=[STRAIGHT])).execute(
            request(destination=LatLon(32.78, -96.80))
        )


async def test_places_outside_the_contiguous_us_are_refused() -> None:
    with pytest.raises(InvalidTripRequest, match="Destination"):
        await use_case(FakeRoutingProvider(routes=[STRAIGHT])).execute(
            request(destination=LatLon(61.2181, -149.9003))
        )


async def test_an_unknown_scenario_fails_before_any_routing() -> None:
    routing = FakeRoutingProvider(routes=[STRAIGHT])

    with pytest.raises(UnknownScenario):
        await use_case(routing).execute(request(scenario="hurricane"))
    assert routing.calls == []


# --- stored plan and display -------------------------------------------------------------


async def test_the_plan_is_stored_for_the_heatmap() -> None:
    plans = InMemoryPlanStore()
    routing = FakeRoutingProvider(routes=[STRAIGHT, VIA_NORTH, VIA_SOUTH])

    result = await use_case(routing, plans=plans).execute(request(load_lb=42_000, scenario="calm"))

    stored = plans.plans[result.plan_id]
    assert len(stored.routes) == 3
    assert stored.start_utc == datetime(2026, 12, 28, 14, tzinfo=UTC)
    assert stored.load_lb == 42_000
    assert stored.scenario == "calm"
    min_lon, min_lat, max_lon, max_lat = result.heatmap_bbox
    assert min_lon < DENVER.lon and max_lon > DALLAS.lon
    assert min_lat < DALLAS.lat and max_lat > DENVER.lat


async def test_plan_ids_are_unique() -> None:
    plan = use_case(FakeRoutingProvider(routes=[STRAIGHT]))

    first, second = await plan.execute(request()), await plan.execute(request())

    assert first.plan_id != second.plan_id


async def test_display_geometry_is_simplified_but_keeps_the_ends() -> None:
    result = await use_case(FakeRoutingProvider(routes=[STRAIGHT])).execute(request())

    geometry = result.routes[0].geometry
    assert len(geometry) < len(STRAIGHT.points)
    assert geometry[0] == STRAIGHT.points[0]
    assert geometry[-1] == STRAIGHT.points[-1]


async def test_an_empty_route_list_is_no_route() -> None:
    class EmptyRouting(FakeRoutingProvider):
        async def get_routes(self, *args, **kwargs):  # type: ignore[no-untyped-def]
            return []

    with pytest.raises(NoRouteFound):
        await use_case(EmptyRouting(routes=[STRAIGHT])).execute(request())


# --- departure-time advisor (Phase 10) --------------------------------------------------------


def storm_for_the_first_hours(point: LatLon, hour: int) -> WeatherSample:
    """Severe wind everywhere until hour index 3, calm afterwards."""
    wind = 50.0 if hour < 4 else 5.0
    return WeatherSample(wind_mph=wind, gust_mph=wind, rain_in_hr=0.0, snow_in_hr=0.0)


async def test_the_plan_fetches_twelve_spare_hours_for_the_advisor() -> None:
    weather = FakeWeatherProvider()
    result = await use_case(FakeRoutingProvider(routes=[STRAIGHT]), weather).execute(request())

    _, start, hours = weather.calls[0]
    last_eta = max(cp.checkpoint.eta_utc for cp in result.routes[0].checkpoints)
    trip_hours = int((last_eta - start) / timedelta(hours=1)) + 1  # ceil'd ETA hours, inclusive
    assert hours in (trip_hours + 12, trip_hours + 13)  # +1 when the last ETA is not on the hour


async def test_calm_weather_gives_no_departure_advice() -> None:
    result = await use_case(FakeRoutingProvider(routes=[STRAIGHT])).execute(request())

    assert result.departure_advice is None


async def test_waiting_out_a_storm_is_suggested() -> None:
    weather = FakeWeatherProvider(weather_at=storm_for_the_first_hours)
    result = await use_case(FakeRoutingProvider(routes=[STRAIGHT]), weather).execute(request())

    advice = result.departure_advice
    assert advice is not None
    assert advice.offset_hours == 4
    assert advice.departure_utc == result.departure_utc + timedelta(hours=4)
    assert advice.reason.startswith("Leaving at Mon 12:00 PM avoids all ")
    assert advice.reason.endswith(" severe miles (Route A).")


async def test_no_spare_hours_are_fetched_past_the_end_of_the_forecast() -> None:
    weather = FakeWeatherProvider()
    # Leaves 01:00 local on the last forecast day (07:00 UTC Jan 12); the forecast ends 23:00 UTC.
    await use_case(FakeRoutingProvider(routes=[STRAIGHT]), weather).execute(
        request(departure_local=datetime(2027, 1, 12, 1, 0))
    )

    _, start, hours = weather.calls[0]
    assert start + timedelta(hours=hours - 1) <= datetime(2027, 1, 12, 23, tzinfo=UTC)
