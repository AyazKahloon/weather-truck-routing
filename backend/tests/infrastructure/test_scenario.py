"""Synthetic scenario weather (Spec §8.4, §11.4): deterministic, and it exercises the rules."""

from datetime import UTC, datetime, timedelta

import pytest

from truckroute.domain.errors import UnknownScenario
from truckroute.domain.geo import haversine_miles
from truckroute.domain.models import LatLon, RiskLevel
from truckroute.domain.risk import classify
from truckroute.infrastructure.scenario.provider import (
    CALM_WIND_MPH,
    GUST_FACTOR,
    ScenarioWeatherProvider,
    cell_center,
)
from truckroute.infrastructure.scenario.scenarios import (
    Scenario,
    StormCell,
    get_scenario,
    list_scenarios,
)

pytestmark = pytest.mark.anyio

START = datetime(2026, 12, 28, 14, tzinfo=UTC)
AMARILLO = LatLon(35.2, -101.8)
EASTERN_COLORADO = LatLon(39.2, -103.0)
LARAMIE = LatLon(41.3, -106.0)
DALLAS = LatLon(32.78, -96.8)


async def first_hour_level(scenario_id: str, point: LatLon, load_lb: float) -> RiskLevel:
    series = (await ScenarioWeatherProvider(get_scenario(scenario_id)).hourly([point], START, 1))[
        point
    ]
    return classify(series.sample_at(START), load_lb).level


def test_the_spec_scenarios_and_the_advisor_demo_exist() -> None:
    assert [s.id for s in list_scenarios()] == [
        "winter-storm-i80",
        "high-wind-plains",
        "texas-rain-band",
        "passing-storm",
        "calm",
    ]


def test_unknown_scenario_is_rejected() -> None:
    with pytest.raises(UnknownScenario):
        get_scenario("hurricane")


async def test_same_input_gives_the_same_output() -> None:
    provider = ScenarioWeatherProvider(get_scenario("texas-rain-band"))
    points = [DALLAS, AMARILLO, LatLon(33.0, -100.0)]

    assert await provider.hourly(points, START, 49) == await provider.hourly(points, START, 49)


async def test_calm_is_low_everywhere() -> None:
    provider = ScenarioWeatherProvider(get_scenario("calm"))
    series = (await provider.hourly([AMARILLO], START, 49))[AMARILLO]

    assert set(series.wind_mph) == {CALM_WIND_MPH}
    assert set(series.rain_in_hr) == {0.0}
    assert set(series.snow_in_hr) == {0.0}


async def test_high_wind_shows_the_load_rule() -> None:
    assert await first_hour_level("high-wind-plains", AMARILLO, 25_000) == RiskLevel.HIGH
    assert await first_hour_level("high-wind-plains", AMARILLO, 45_000) == RiskLevel.SEVERE
    assert await first_hour_level("high-wind-plains", EASTERN_COLORADO, 1) == RiskLevel.NO_TRAVEL


async def test_winter_storm_is_no_travel_near_laramie_and_absent_in_dallas() -> None:
    assert await first_hour_level("winter-storm-i80", LARAMIE, 20_000) == RiskLevel.NO_TRAVEL
    assert await first_hour_level("winter-storm-i80", DALLAS, 20_000) == RiskLevel.LOW


async def test_gusts_scale_with_wind() -> None:
    series = (
        await ScenarioWeatherProvider(get_scenario("high-wind-plains")).hourly([AMARILLO], START, 1)
    )[AMARILLO]

    assert series.gust_mph[0] == pytest.approx(series.wind_mph[0] * GUST_FACTOR, abs=0.01)


def test_cells_drift_with_their_velocity() -> None:
    cell = get_scenario("texas-rain-band").cells[1]

    moved = cell_center(cell, hour=10)

    assert haversine_miles(cell.center_start, moved) == pytest.approx(180, rel=0.01)
    assert moved.lon > cell.center_start.lon
    assert moved.lat == cell.center_start.lat


async def test_a_moving_rain_band_leaves_its_starting_point() -> None:
    cell = get_scenario("texas-rain-band").cells[1]
    origin = cell.center_start
    series = (
        await ScenarioWeatherProvider(get_scenario("texas-rain-band")).hourly([origin], START, 12)
    )[origin]

    assert series.rain_in_hr[0] > 1.0
    assert series.rain_in_hr[11] < 0.1


async def test_a_late_cell_fades_in_and_out() -> None:
    late = StormCell(
        center_start=DALLAS,
        velocity_mph=(0, 0),
        radius_mi=50,
        peak_wind_mph=0,
        peak_rain_in_hr=1.0,
        peak_snow_in_hr=0,
        start_offset_h=5,
        duration_h=10,
    )
    provider = ScenarioWeatherProvider(Scenario("t", "t", "t", (late,)))

    rain = (await provider.hourly([DALLAS], START, 18))[DALLAS].rain_in_hr

    assert rain[4] == 0
    assert rain[6] == pytest.approx(0.5)
    assert rain[10] == pytest.approx(1.0)
    assert rain[14] == pytest.approx(0.5)
    assert rain[16] == 0


async def test_the_passing_storm_keeps_clock_time_whatever_the_departure() -> None:
    """Clock-anchored: 16:00 UTC is stormy whether the series starts at 14:00 or at 10:00, and
    it is clear by 20:00, so leaving later really does miss it."""
    provider = ScenarioWeatherProvider(get_scenario("passing-storm"))
    centre = get_scenario("passing-storm").cells[0].center_start
    day = datetime(2026, 12, 28, tzinfo=UTC)

    from_two = (await provider.hourly([centre], day + timedelta(hours=14), 12))[centre]
    from_ten = (await provider.hourly([centre], day + timedelta(hours=10), 12))[centre]

    assert from_two.wind_mph[2] == from_ten.wind_mph[6] >= 45  # both are 16:00 UTC
    assert from_two.wind_mph[6] < 25  # 20:00 UTC: the storm is over
    assert from_ten.wind_mph[0] < 25  # 10:00 UTC: not started yet
