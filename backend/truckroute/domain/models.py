"""Immutable value objects shared by every domain module."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import IntEnum, StrEnum
from itertools import pairwise

from truckroute.domain.constants import MAX_LATITUDE, MAX_LONGITUDE
from truckroute.domain.errors import InvalidCheckpoints, InvalidCoordinate

MIN_PROFILE_POINTS = 2


class RiskLevel(IntEnum):
    """Ordered so that max() picks the most dangerous level and levels double as weights (D7)."""

    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def label(self) -> str:
        return self.name.replace("_", " ").title()


class RiskFactor(StrEnum):
    """Which condition decided a level; `wind+load` means a load rule escalated the wind band."""

    WIND = "wind"
    WIND_LOAD = "wind+load"
    RAIN = "rain"
    SNOW = "snow"


class RankingCriterion(StrEnum):
    """Ranking keys in priority order (§6, D6). Values match the API summary field names."""

    NO_TRAVEL_MILES = "no_travel_mi"
    SEVERE_MILES = "severe_mi"
    HIGH_MILES = "high_mi"
    AVG_RISK = "avg_risk"
    DURATION = "duration_s"


@dataclass(frozen=True, slots=True)
class LatLon:
    lat: float
    lon: float

    def __post_init__(self) -> None:
        if not (-MAX_LATITUDE <= self.lat <= MAX_LATITUDE):
            raise InvalidCoordinate(f"latitude {self.lat} is outside ±{MAX_LATITUDE}")
        if not (-MAX_LONGITUDE <= self.lon <= MAX_LONGITUDE):
            raise InvalidCoordinate(f"longitude {self.lon} is outside ±{MAX_LONGITUDE}")


@dataclass(frozen=True, slots=True)
class WeatherSample:
    """One forecast hour at one place. Wind may be None when the provider has no value."""

    wind_mph: float | None
    gust_mph: float | None
    rain_in_hr: float
    snow_in_hr: float


@dataclass(frozen=True, slots=True)
class RiskAssessment:
    """The level one factor produces, with the human-readable rule that produced it."""

    level: RiskLevel
    factor: RiskFactor
    rule: str


@dataclass(frozen=True, slots=True)
class CheckpointRisk:
    """Worst level across factors (D4) and the factor(s) responsible, for the checkpoint popup."""

    level: RiskLevel
    drivers: tuple[RiskFactor, ...]
    rule: str | None
    data_missing: bool = False


@dataclass(frozen=True, slots=True)
class ManeuverTiming:
    """One routing maneuver: the shape points it spans and how long it takes to drive."""

    begin_shape_index: int
    end_shape_index: int
    time_s: float


@dataclass(frozen=True, slots=True)
class TimeProfile:
    """Cumulative seconds at increasing route miles; ETAs interpolate linearly between entries."""

    cum_miles: tuple[float, ...]
    cum_seconds: tuple[float, ...]

    def __post_init__(self) -> None:
        if len(self.cum_miles) != len(self.cum_seconds) or len(self.cum_miles) < MIN_PROFILE_POINTS:
            raise InvalidCheckpoints("a time profile needs matching miles and seconds (≥ 2 each)")
        if self.cum_miles[0] != 0 or self.cum_seconds[0] != 0:
            raise InvalidCheckpoints("a time profile must start at mile 0, second 0")
        if not (_non_decreasing(self.cum_miles) and _non_decreasing(self.cum_seconds)):
            raise InvalidCheckpoints("time profile miles and seconds must never decrease")


@dataclass(frozen=True, slots=True)
class RouteShape:
    """Geometry, route miles at each point and duration: all alternatives logic needs."""

    points: tuple[LatLon, ...]
    cum_miles: tuple[float, ...]
    duration_s: float


@dataclass(frozen=True, slots=True)
class Checkpoint:
    index: int
    mile: float
    position: LatLon
    eta_utc: datetime

    def __post_init__(self) -> None:
        if self.index < 0:
            raise InvalidCheckpoints(f"checkpoint index {self.index} is negative")
        if self.mile < 0:
            raise InvalidCheckpoints(f"checkpoint mile {self.mile} is negative")
        if self.eta_utc.utcoffset() != timedelta(0):
            raise InvalidCheckpoints("checkpoint eta_utc must be a timezone-aware UTC datetime")


@dataclass(frozen=True, slots=True)
class Segment:
    """The stretch between two consecutive checkpoints, carrying the worse endpoint level (D5)."""

    start_mi: float
    end_mi: float
    level: RiskLevel

    def __post_init__(self) -> None:
        if self.end_mi <= self.start_mi:
            raise InvalidCheckpoints(
                f"segment must have positive length ({self.start_mi} → {self.end_mi})"
            )

    @property
    def length_mi(self) -> float:
        return self.end_mi - self.start_mi


@dataclass(frozen=True, slots=True)
class RouteSummary:
    distance_mi: float
    no_travel_mi: float
    severe_mi: float
    high_mi: float
    moderate_mi: float
    low_mi: float
    avg_risk: float

    def miles_at(self, level: RiskLevel) -> float:
        return {
            RiskLevel.LOW: self.low_mi,
            RiskLevel.MODERATE: self.moderate_mi,
            RiskLevel.HIGH: self.high_mi,
            RiskLevel.SEVERE: self.severe_mi,
            RiskLevel.NO_TRAVEL: self.no_travel_mi,
        }[level]


@dataclass(frozen=True, slots=True)
class ScoredRoute:
    """A route reduced to what the ranking needs. Ids are labels assigned in provider order."""

    route_id: str
    summary: RouteSummary
    duration_s: float


@dataclass(frozen=True, slots=True)
class Recommendation:
    recommended_route_id: str
    ranked_route_ids: tuple[str, ...]
    deciding_criterion: RankingCriterion | None
    reason: str
    warning: str | None


def _non_decreasing(values: tuple[float, ...]) -> bool:
    return all(b >= a for a, b in pairwise(values))
