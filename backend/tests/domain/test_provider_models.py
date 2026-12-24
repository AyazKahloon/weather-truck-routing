"""Value objects exchanged through the ports (Spec §8.1)."""

from datetime import UTC, datetime, timedelta

import pytest

from truckroute.domain.errors import (
    BeyondForecastHorizon,
    InvalidGeometry,
    InvalidTimestamp,
    InvalidWeatherValue,
)
from truckroute.domain.models import HourlySeries, LatLon, RawRoute, TimeProfile, WeatherSample

START = datetime(2026, 12, 28, 14, tzinfo=UTC)


def series(hours: int = 3, start: datetime = START) -> HourlySeries:
    return HourlySeries(
        start_utc=start,
        wind_mph=tuple([10.0, None, 30.0][:hours]),
        gust_mph=tuple([15.0, None, 41.0][:hours]),
        rain_in_hr=tuple([0.0, 0.2, 0.0][:hours]),
        snow_in_hr=tuple([0.0, 0.0, 1.5][:hours]),
    )


def test_series_knows_its_hours() -> None:
    hourly = series()

    assert hourly.hours == 3
    assert hourly.last_hour == START + timedelta(hours=2)


def test_series_returns_the_sample_for_an_hour() -> None:
    hourly = series()

    assert hourly.sample_at(START + timedelta(hours=2)) == WeatherSample(
        wind_mph=30.0, gust_mph=41.0, rain_in_hr=0.0, snow_in_hr=1.5
    )
    assert hourly.sample_at(START + timedelta(hours=1)).wind_mph is None


@pytest.mark.parametrize("offset_h", [-1, 3], ids=["before", "after"])
def test_series_refuses_hours_it_does_not_cover(offset_h: int) -> None:
    with pytest.raises(BeyondForecastHorizon):
        series().sample_at(START + timedelta(hours=offset_h))


def test_series_refuses_hours_off_the_hour() -> None:
    with pytest.raises(InvalidTimestamp):
        series().sample_at(START + timedelta(minutes=30))


def test_series_columns_must_have_the_same_length() -> None:
    with pytest.raises(InvalidWeatherValue):
        HourlySeries(START, (1.0,), (1.0, 2.0), (0.0,), (0.0,))
    with pytest.raises(InvalidWeatherValue):
        HourlySeries(START, (), (), (), ())


@pytest.mark.parametrize(
    "start", [datetime(2026, 12, 28, 14), datetime(2026, 12, 28, 14, 30, tzinfo=UTC)]
)
def test_series_starts_on_a_utc_hour(start: datetime) -> None:
    with pytest.raises(InvalidTimestamp):
        series(start=start)


def raw_route(points: int = 3) -> RawRoute:
    return RawRoute(
        points=tuple(LatLon(35, -100 + i * 0.1) for i in range(points)),
        cum_miles=tuple(float(i) * 5.66 for i in range(points)),
        distance_mi=5.66 * (points - 1),
        duration_s=600,
        time_profile=TimeProfile(cum_miles=(0, 5.66 * (points - 1)), cum_seconds=(0, 600)),
    )


def test_raw_route_exposes_its_shape_for_alternatives() -> None:
    route = raw_route()
    shape = route.shape()

    assert shape.points == route.points
    assert shape.cum_miles == route.cum_miles
    assert shape.duration_s == 600


def test_raw_route_needs_matching_points_and_miles() -> None:
    route = raw_route()
    with pytest.raises(InvalidGeometry):
        RawRoute(route.points, route.cum_miles[:2], 10, 600, route.time_profile)
    with pytest.raises(InvalidGeometry):
        RawRoute(route.points[:1], route.cum_miles[:1], 10, 600, route.time_profile)
