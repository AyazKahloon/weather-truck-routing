"""Open-Meteo forecast JSON → HourlySeries (Spec §8.3, verified in Phase 1)."""

from collections.abc import Sequence
from datetime import UTC, datetime
from itertools import pairwise
from typing import Any

from truckroute.domain.errors import UpstreamUnavailable
from truckroute.domain.models import HourlySeries, LatLon

HOURLY_VARIABLES = ("wind_speed_10m", "wind_gusts_10m", "rain", "showers", "snowfall")
EXPECTED_UNITS = {
    "wind_speed_10m": "mp/h",
    "wind_gusts_10m": "mp/h",
    "rain": "inch",
    "showers": "inch",
    "snowfall": "inch",
}
SECONDS_PER_HOUR = 3600


def series_by_point(payload: Any, points: Sequence[LatLon]) -> dict[LatLon, HourlySeries]:
    """Open-Meteo returns one object per requested location, in request order (a bare object
    when only one location was asked for). Results are keyed by the points we asked for, not
    the provider's snapped grid coordinates."""
    locations = payload if isinstance(payload, list) else [payload]
    if len(locations) != len(points):
        raise UpstreamUnavailable(
            f"Weather provider returned {len(locations)} locations for {len(points)} requested"
        )
    return {
        point: series_from_location(location)
        for point, location in zip(points, locations, strict=True)
    }


def series_from_location(location: dict[str, Any]) -> HourlySeries:
    _check_units(location.get("hourly_units", {}))
    hourly = location["hourly"]
    times: list[int] = hourly["time"]
    if any(b - a != SECONDS_PER_HOUR for a, b in pairwise(times)):
        raise UpstreamUnavailable("Weather provider returned non-hourly timestamps")
    return HourlySeries(
        start_utc=datetime.fromtimestamp(times[0], UTC),
        wind_mph=tuple(_optional(v) for v in hourly["wind_speed_10m"]),
        gust_mph=tuple(_optional(v) for v in hourly["wind_gusts_10m"]),
        # D3: rain rate is stratiform rain plus convective showers. Missing precipitation is
        # treated as none; missing wind stays None so the checkpoint can be flagged.
        rain_in_hr=tuple(
            _zero_if_missing(rain) + _zero_if_missing(showers)
            for rain, showers in zip(hourly["rain"], hourly["showers"], strict=True)
        ),
        snow_in_hr=tuple(_zero_if_missing(v) for v in hourly["snowfall"]),
    )


def _check_units(units: dict[str, str]) -> None:
    """Guard against silent unit changes: classifying cm as inches would be a safety bug."""
    wrong = {
        name: units.get(name) for name, unit in EXPECTED_UNITS.items() if units.get(name) != unit
    }
    if wrong:
        raise UpstreamUnavailable(f"Weather provider returned unexpected units: {wrong}")


def _optional(value: float | None) -> float | None:
    return None if value is None else max(0.0, float(value))


def _zero_if_missing(value: float | None) -> float:
    return 0.0 if value is None else max(0.0, float(value))
