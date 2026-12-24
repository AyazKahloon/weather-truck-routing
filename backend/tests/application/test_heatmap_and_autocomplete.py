"""BuildHeatmapUseCase and AutocompleteUseCase with fakes (Spec §11.4)."""

from datetime import UTC, datetime

import pytest

from tests.fakes import (
    DALLAS,
    DENVER,
    NOW,
    FakeGeocodingProvider,
    FakeWeatherProvider,
    FixedTimezones,
    InMemoryPlanStore,
    calm,
    fixed_clock,
    line_route,
)
from truckroute.application.autocomplete import AutocompleteUseCase
from truckroute.application.build_heatmap import BuildHeatmapUseCase
from truckroute.domain.constants import CORRIDOR_MAX_POINTS
from truckroute.domain.errors import PlanNotFound, UpstreamUnavailable
from truckroute.domain.models import LatLon, RiskLevel, StoredPlan, WeatherSample
from truckroute.domain.ports import WeatherProvider

pytestmark = pytest.mark.anyio

START = datetime(2026, 12, 28, 14, tzinfo=UTC)
ROUTE = line_route(DALLAS, DENVER)


def stored(
    load_lb: float = 20_000, start: datetime = START, scenario: str | None = None
) -> StoredPlan:
    return StoredPlan(routes=(ROUTE.points,), start_utc=start, load_lb=load_lb, scenario=scenario)


async def heatmap_for(
    plan: StoredPlan, weather: FakeWeatherProvider, now: datetime = NOW
) -> tuple[BuildHeatmapUseCase, InMemoryPlanStore, list[str | None]]:
    plans = InMemoryPlanStore()
    await plans.save("p1", plan)
    chosen: list[str | None] = []

    def weather_for(scenario: str | None) -> WeatherProvider:
        chosen.append(scenario)
        return weather

    return (
        BuildHeatmapUseCase(plans=plans, weather_for=weather_for, clock=fixed_clock(now)),
        plans,
        chosen,
    )


def wind_rising_with_the_hour(point: LatLon, hour: int) -> WeatherSample:
    """Hour 0-9 calm, 10-19 at 40 mph (High band), then 60 mph (No Travel)."""
    wind = 8.0 if hour < 10 else 40.0 if hour < 20 else 60.0
    return WeatherSample(wind, None, 0.0, 0.0)


async def test_unknown_plan_is_not_found() -> None:
    use_case, _, _ = await heatmap_for(stored(), FakeWeatherProvider())

    with pytest.raises(PlanNotFound):
        await use_case.execute("missing")


async def test_matrix_has_one_row_per_point_and_49_hours() -> None:
    weather = FakeWeatherProvider()
    use_case, _, _ = await heatmap_for(stored(), weather)

    result = await use_case.execute("p1")

    assert result.hours == 49
    assert result.start_utc == START
    assert 0 < len(result.points) <= CORRIDOR_MAX_POINTS
    assert len(result.levels) == len(result.points)
    assert all(len(row) == 49 for row in result.levels)
    assert len(weather.calls) == 1
    assert weather.calls[0][1:] == (START, 49)


async def test_levels_follow_the_classifier_including_load_rules() -> None:
    weather = FakeWeatherProvider(weather_at=wind_rising_with_the_hour)
    light, _, _ = await heatmap_for(stored(load_lb=20_000), weather)
    heavy, _, _ = await heatmap_for(stored(load_lb=45_000), weather)

    light_row = (await light.execute("p1")).levels[0]
    heavy_row = (await heavy.execute("p1")).levels[0]

    assert light_row[0] == RiskLevel.LOW
    assert light_row[10] == RiskLevel.HIGH
    assert heavy_row[10] == RiskLevel.SEVERE
    assert light_row[48] == RiskLevel.NO_TRAVEL


async def test_the_plans_weather_choice_is_reused() -> None:
    use_case, _, chosen = await heatmap_for(stored(scenario="calm"), FakeWeatherProvider())

    await use_case.execute("p1")

    assert chosen == ["calm"]


async def test_hours_are_cut_short_at_the_end_of_the_forecast() -> None:
    """The forecast on 2026-12-28 ends at 2027-01-12 23:00 UTC: 10 hours after 14:00."""
    late_start = datetime(2027, 1, 12, 14, tzinfo=UTC)
    weather = FakeWeatherProvider()
    use_case, _, _ = await heatmap_for(stored(start=late_start), weather)

    result = await use_case.execute("p1")

    assert result.hours == 10
    assert weather.calls[0][2] == 10


async def test_a_point_missing_from_the_weather_is_an_upstream_failure() -> None:
    class ForgetfulWeather(FakeWeatherProvider):
        async def hourly(self, points, start_utc, hours):  # type: ignore[no-untyped-def]
            return {}

    use_case, _, _ = await heatmap_for(stored(), ForgetfulWeather())

    with pytest.raises(UpstreamUnavailable):
        await use_case.execute("p1")


async def test_calm_weather_is_low_everywhere() -> None:
    use_case, _, _ = await heatmap_for(stored(), FakeWeatherProvider(weather_at=calm))

    result = await use_case.execute("p1")

    assert {level for row in result.levels for level in row} == {RiskLevel.LOW}


async def test_autocomplete_passes_real_queries_through() -> None:
    geocoding = FakeGeocodingProvider()

    results = await AutocompleteUseCase(geocoding=geocoding, timezones=FixedTimezones()).execute(
        "dal"
    )

    assert results[0].label == "Dallas, TX, USA"
    assert results[0].tz == "America/Chicago"
    assert geocoding.calls == ["dal"]


async def test_autocomplete_skips_one_letter_queries() -> None:
    geocoding = FakeGeocodingProvider()

    use_case = AutocompleteUseCase(geocoding=geocoding, timezones=FixedTimezones())

    assert await use_case.execute(" d ") == []
    assert geocoding.calls == []
