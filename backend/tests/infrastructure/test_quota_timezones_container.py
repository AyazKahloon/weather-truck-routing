"""Quota guard, timezone lookup and dependency wiring (Spec §8.2, D9/D10, §3.1)."""

from datetime import date
from typing import Any

import pytest
from django.core.cache import caches

from truckroute.domain.errors import QuotaExceeded, UnknownScenario
from truckroute.domain.models import LatLon
from truckroute.infrastructure.cache import CachedWeatherProvider
from truckroute.infrastructure.container import build_container, get_container
from truckroute.infrastructure.quota import DailyQuota
from truckroute.infrastructure.scenario.provider import ScenarioWeatherProvider
from truckroute.infrastructure.timezones import FALLBACK_TZ, TimezoneFinderLookup


class BrokenCounter:
    async def aadd(self, *args: Any, **kwargs: Any) -> bool:
        raise ConnectionError("redis is down")


@pytest.mark.anyio
async def test_quota_blocks_after_the_daily_cap() -> None:
    quota = DailyQuota(caches["default"], "routing", daily_cap=2)

    await quota.consume()
    await quota.consume()
    with pytest.raises(QuotaExceeded, match="daily limit"):
        await quota.consume()


@pytest.mark.anyio
async def test_quota_resets_on_a_new_day() -> None:
    today = [date(2026, 12, 28)]
    quota = DailyQuota(caches["default"], "routing", daily_cap=1, today=lambda: today[0])

    await quota.consume()
    today[0] = date(2026, 12, 29)
    await quota.consume()


@pytest.mark.anyio
async def test_quotas_are_counted_per_service() -> None:
    await DailyQuota(caches["default"], "routing", daily_cap=1).consume()
    await DailyQuota(caches["default"], "geocode", daily_cap=1).consume()


@pytest.mark.anyio
async def test_quota_allows_calls_when_the_counter_is_unavailable() -> None:
    await DailyQuota(BrokenCounter(), "routing", daily_cap=0).consume()  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("point", "zone"),
    [
        (LatLon(32.7767, -96.797), "America/Chicago"),
        (LatLon(39.7392, -104.9903), "America/Denver"),
        (LatLon(34.0522, -118.2437), "America/Los_Angeles"),
        (LatLon(40.7128, -74.006), "America/New_York"),
        (LatLon(33.4484, -112.074), "America/Phoenix"),
    ],
)
def test_timezone_lookup_for_us_cities(point: LatLon, zone: str) -> None:
    assert TimezoneFinderLookup().tz_for(point) == zone


def test_timezone_lookup_falls_back_when_there_is_no_zone(monkeypatch: pytest.MonkeyPatch) -> None:
    class NoZones:
        def timezone_at(self, **kwargs: float) -> None:
            return None

    monkeypatch.setattr("truckroute.infrastructure.timezones._finder", lambda: NoZones())

    assert TimezoneFinderLookup().tz_for(LatLon(0, 0)) == FALLBACK_TZ


def test_container_serves_live_or_scenario_weather() -> None:
    container = build_container()

    assert isinstance(container.live_weather, CachedWeatherProvider)
    assert container.weather_for(None) is container.live_weather
    assert isinstance(container.weather_for("calm"), ScenarioWeatherProvider)
    with pytest.raises(UnknownScenario):
        container.weather_for("hurricane")


def test_container_is_built_once_per_process() -> None:
    assert get_container() is get_container()
