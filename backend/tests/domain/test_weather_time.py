"""Forecast-hour selection (Spec §7.5, D8, D13)."""

from datetime import UTC, datetime, timedelta, timezone

import pytest

from truckroute.domain.errors import BeyondForecastHorizon, InvalidTimestamp
from truckroute.domain.weather_time import ForecastWindow, forecast_hour_for, forecast_window_for


def at(hour: int, minute: int = 0, second: int = 0, micro: int = 0, day: int = 28) -> datetime:
    return datetime(2026, 12, day, hour, minute, second, micro, tzinfo=UTC)


@pytest.mark.parametrize(
    ("eta", "expected"),
    [
        (at(10), at(10)),
        (at(10, 1), at(11)),
        (at(10, 0, 0, 1), at(11)),
        (at(10, 59, 59), at(11)),
        (at(23, 30), at(0, day=29)),
    ],
)
def test_forecast_hour_is_the_eta_rounded_up(eta: datetime, expected: datetime) -> None:
    assert forecast_hour_for(eta) == expected


def test_forecast_hour_accepts_other_zero_offset_timezones() -> None:
    assert forecast_hour_for(at(10, 5).replace(tzinfo=timezone(timedelta(0)))) == at(11)


@pytest.mark.parametrize(
    "eta",
    [datetime(2026, 12, 28, 10), datetime(2026, 12, 28, 4, tzinfo=timezone(timedelta(hours=-6)))],
    ids=["naive", "non-utc"],
)
def test_forecast_hour_requires_utc(eta: datetime) -> None:
    with pytest.raises(InvalidTimestamp):
        forecast_hour_for(eta)


def test_window_hour_lookup_inside_and_at_the_edges() -> None:
    window = ForecastWindow(first_hour=at(10), last_hour=at(20))

    assert window.hour_for(at(10)) == at(10)
    assert window.hour_for(at(19, 30)) == at(20)
    assert window.hours == 11


@pytest.mark.parametrize("eta", [at(9), at(20, 1)], ids=["before", "after"])
def test_eta_outside_the_window_is_beyond_the_horizon(eta: datetime) -> None:
    window = ForecastWindow(first_hour=at(10), last_hour=at(20))

    with pytest.raises(BeyondForecastHorizon):
        window.hour_for(eta)


def test_window_must_be_on_hour_boundaries_in_order() -> None:
    with pytest.raises(InvalidTimestamp):
        ForecastWindow(first_hour=at(10, 30), last_hour=at(12))
    with pytest.raises(InvalidTimestamp):
        ForecastWindow(first_hour=at(12), last_hour=at(10))


def test_window_for_etas_covers_every_forecast_hour_needed() -> None:
    window = forecast_window_for([at(14), at(15, 20), at(22, 5)])

    assert window == ForecastWindow(first_hour=at(14), last_hour=at(23))


def test_window_for_no_etas_is_rejected() -> None:
    with pytest.raises(InvalidTimestamp):
        forecast_window_for([])
