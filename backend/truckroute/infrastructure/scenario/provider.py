"""WeatherProvider that computes synthetic weather from storm cells (Spec §8.4).

Deterministic: the same points, start and hours always give the same values. Each cell's
strength falls off as a Gaussian of the distance to its (moving) centre, and fades in and out
over a couple of hours at the start and end of its life. Overlapping cells do not add up:
each variable takes the strongest cell, so a peak value is never exceeded.
"""

import math
from collections.abc import Sequence
from datetime import datetime

from truckroute.domain.geo import MILES_PER_DEGREE_LAT, haversine_miles
from truckroute.domain.models import HourlySeries, LatLon
from truckroute.infrastructure.scenario.scenarios import Scenario, StormCell

CALM_WIND_MPH = 8.0
GUST_FACTOR = 1.4
FADE_HOURS = 2.0
VALUE_DECIMALS = 2


class ScenarioWeatherProvider:
    def __init__(self, scenario: Scenario) -> None:
        self._scenario = scenario

    async def hourly(
        self, points: Sequence[LatLon], start_utc: datetime, hours: int
    ) -> dict[LatLon, HourlySeries]:
        return {point: self._series(point, start_utc, hours) for point in points}

    def _series(self, point: LatLon, start_utc: datetime, hours: int) -> HourlySeries:
        wind, rain, snow = [], [], []
        shift = _hours_since_utc_midnight(start_utc) if self._scenario.clock_anchored else 0
        for index in range(hours):
            hour = index + shift
            strengths = [(cell, _strength(cell, point, hour)) for cell in self._scenario.cells]
            wind.append(max([CALM_WIND_MPH, *(c.peak_wind_mph * s for c, s in strengths)]))
            rain.append(max([0.0, *(c.peak_rain_in_hr * s for c, s in strengths)]))
            snow.append(max([0.0, *(c.peak_snow_in_hr * s for c, s in strengths)]))
        return HourlySeries(
            start_utc=start_utc,
            wind_mph=tuple(round(w, VALUE_DECIMALS) for w in wind),
            gust_mph=tuple(round(w * GUST_FACTOR, VALUE_DECIMALS) for w in wind),
            rain_in_hr=tuple(round(r, VALUE_DECIMALS) for r in rain),
            snow_in_hr=tuple(round(s, VALUE_DECIMALS) for s in snow),
        )


def _hours_since_utc_midnight(moment: datetime) -> int:
    return moment.hour


def cell_center(cell: StormCell, hour: float) -> LatLon:
    """Where the cell is `hour` hours after the scenario starts (straight-line drift)."""
    elapsed = hour - cell.start_offset_h
    east_mi, north_mi = (speed * elapsed for speed in cell.velocity_mph)
    lat = cell.center_start.lat + north_mi / MILES_PER_DEGREE_LAT
    miles_per_degree_lon = MILES_PER_DEGREE_LAT * math.cos(math.radians(cell.center_start.lat))
    return LatLon(lat, cell.center_start.lon + east_mi / miles_per_degree_lon)


def _strength(cell: StormCell, point: LatLon, hour: float) -> float:
    """0..1: spatial Gaussian falloff times a time envelope. A cell that already exists at
    departure (start offset ≤ 0) is at full strength from the first hour; a later one fades in."""
    start, end = cell.start_offset_h, cell.start_offset_h + cell.duration_h
    if not start <= hour <= end:
        return 0.0
    fade_in = 1.0 if start <= 0 else (hour - start) / FADE_HOURS
    envelope = min(1.0, fade_in, (end - hour) / FADE_HOURS)
    if envelope <= 0:
        return 0.0
    distance = haversine_miles(point, cell_center(cell, hour))
    return envelope * math.exp(-((distance / cell.radius_mi) ** 2))
