"""Open-Meteo mapping, request parameters, chunking and concurrency (Spec §8.3, §11.5)."""

import asyncio
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from tests.conftest import load_fixture
from truckroute.domain.errors import BeyondForecastHorizon, UpstreamUnavailable
from truckroute.domain.models import LatLon
from truckroute.infrastructure.openmeteo.client import OpenMeteoWeatherProvider
from truckroute.infrastructure.openmeteo.mappers import series_by_point, series_from_location

START = datetime(2026, 12, 28, 14, tzinfo=UTC)
POINTS = [LatLon(32.78, -96.80), LatLon(35.47, -97.52), LatLon(39.74, -104.99)]


def location(hours: int = 3, **overrides: list) -> dict:
    hourly = {
        "time": [int(START.timestamp()) + 3600 * i for i in range(hours)],
        "wind_speed_10m": [10.0] * hours,
        "wind_gusts_10m": [15.0] * hours,
        "rain": [0.1] * hours,
        "showers": [0.05] * hours,
        "snowfall": [0.0] * hours,
    }
    hourly.update(overrides)
    units = {
        "wind_speed_10m": "mp/h",
        "wind_gusts_10m": "mp/h",
        "rain": "inch",
        "showers": "inch",
        "snowfall": "inch",
    }
    return {"hourly": hourly, "hourly_units": units}


# --- mapper ---------------------------------------------------------------------------------


def test_recorded_multi_location_fixture_maps_in_request_order() -> None:
    payload = load_fixture("openmeteo_multi.json")

    result = series_by_point(payload, POINTS)

    assert list(result) == POINTS
    first = result[POINTS[0]]
    assert first.hours == 49
    hourly = payload[0]["hourly"]
    assert first.start_utc == datetime.fromtimestamp(hourly["time"][0], UTC)
    assert first.wind_mph[0] == hourly["wind_speed_10m"][0]


def test_rain_is_rain_plus_showers() -> None:
    series = series_from_location(location())

    assert series.rain_in_hr[0] == pytest.approx(0.15)


def test_missing_values_zero_precipitation_but_keep_wind_missing() -> None:
    series = series_from_location(
        location(wind_speed_10m=[None, 5, 5], rain=[None, 0.1, 0.1], snowfall=[None, 0, 0])
    )

    assert series.wind_mph[0] is None
    assert series.rain_in_hr[0] == pytest.approx(0.05)
    assert series.snow_in_hr[0] == 0


def test_a_single_location_object_is_accepted() -> None:
    assert list(series_by_point(location(), POINTS[:1])) == POINTS[:1]


def test_wrong_number_of_locations_is_refused() -> None:
    with pytest.raises(UpstreamUnavailable):
        series_by_point([location()], POINTS)


def test_unexpected_units_are_refused() -> None:
    payload = location()
    payload["hourly_units"]["snowfall"] = "cm"

    with pytest.raises(UpstreamUnavailable, match="snowfall"):
        series_from_location(payload)


def test_gaps_in_the_time_axis_are_refused() -> None:
    payload = location()
    payload["hourly"]["time"][2] += 3600

    with pytest.raises(UpstreamUnavailable):
        series_from_location(payload)


# --- client ---------------------------------------------------------------------------------


class FakeOpenMeteo:
    """Answers any forecast request with one location per requested latitude."""

    def __init__(self, delay_s: float = 0.0) -> None:
        self.requests: list[httpx.Request] = []
        self.in_flight = 0
        self.max_in_flight = 0
        self._delay_s = delay_s

    async def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        self.in_flight += 1
        self.max_in_flight = max(self.max_in_flight, self.in_flight)
        await asyncio.sleep(self._delay_s)
        self.in_flight -= 1
        count = len(request.url.params["latitude"].split(","))
        return httpx.Response(200, json=[location(hours=49) for _ in range(count)])

    def provider(self) -> OpenMeteoWeatherProvider:
        transport = httpx.MockTransport(self.handler)
        return OpenMeteoWeatherProvider(
            base_url="https://api.open-meteo.com/v1",
            client_factory=lambda: httpx.AsyncClient(transport=transport),
            backoff_s=0,
        )


def grid(count: int) -> list[LatLon]:
    return [LatLon(30 + i * 0.1, -100.0) for i in range(count)]


@pytest.mark.anyio
async def test_request_parameters_follow_the_verified_api() -> None:
    fake = FakeOpenMeteo()

    await fake.provider().hourly(POINTS, START, hours=49)

    params = fake.requests[0].url.params
    assert params["latitude"] == "32.7800,35.4700,39.7400"
    assert params["longitude"] == "-96.8000,-97.5200,-104.9900"
    assert params["hourly"] == "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall"
    assert params["wind_speed_unit"] == "mph"
    assert params["precipitation_unit"] == "inch"
    assert params["timeformat"] == "unixtime"
    assert params["timezone"] == "GMT"
    assert params["start_hour"] == "2026-12-28T14:00"
    assert params["end_hour"] == (START + timedelta(hours=48)).strftime("%Y-%m-%dT%H:%M")
    assert "forecast_days" not in params


@pytest.mark.anyio
async def test_120_points_are_sent_as_three_requests_of_at_most_50() -> None:
    fake = FakeOpenMeteo()

    result = await fake.provider().hourly(grid(120), START, hours=49)

    sizes = sorted(len(r.url.params["latitude"].split(",")) for r in fake.requests)
    assert sizes == [20, 50, 50]
    assert len(result) == 120


@pytest.mark.anyio
async def test_no_more_than_four_requests_run_at_once() -> None:
    fake = FakeOpenMeteo(delay_s=0.01)

    await fake.provider().hourly(grid(500), START, hours=49)

    assert len(fake.requests) == 10
    assert fake.max_in_flight == 4


@pytest.mark.anyio
async def test_duplicate_points_are_requested_once() -> None:
    fake = FakeOpenMeteo()

    result = await fake.provider().hourly([POINTS[0], POINTS[0], POINTS[1]], START, hours=49)

    assert fake.requests[0].url.params["latitude"] == "32.7800,35.4700"
    assert len(result) == 2


@pytest.mark.anyio
async def test_no_points_means_no_request() -> None:
    fake = FakeOpenMeteo()

    assert await fake.provider().hourly([], START, hours=49) == {}
    assert fake.requests == []


def provider_answering(response: httpx.Response) -> OpenMeteoWeatherProvider:
    transport = httpx.MockTransport(lambda request: response)
    return OpenMeteoWeatherProvider(
        base_url="https://api.open-meteo.com/v1",
        client_factory=lambda: httpx.AsyncClient(transport=transport),
        backoff_s=0,
    )


@pytest.mark.anyio
async def test_out_of_range_is_beyond_the_forecast_horizon() -> None:
    body = {
        "reason": "Parameter 'start_hour' is out of allowed range from 2026-09-22 to 2027-01-08",
        "error": True,
    }

    with pytest.raises(BeyondForecastHorizon):
        await provider_answering(httpx.Response(400, json=body)).hourly(POINTS, START, 49)


@pytest.mark.anyio
@pytest.mark.parametrize("status", [400, 429, 503])
async def test_other_failures_are_upstream_unavailable(status: int) -> None:
    response = httpx.Response(status, json={"reason": "nope", "error": True})

    with pytest.raises(UpstreamUnavailable):
        await provider_answering(response).hourly(POINTS, START, 49)


@pytest.mark.anyio
async def test_the_rate_limit_gets_its_own_message() -> None:
    body = {"reason": "Minutely API request limit exceeded. Please try again in one minute."}

    with pytest.raises(UpstreamUnavailable, match="busy"):
        await provider_answering(httpx.Response(429, json=body)).hourly(POINTS, START, 49)
