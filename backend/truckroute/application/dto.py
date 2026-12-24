"""Use-case inputs and outputs (Spec §9), as frozen dataclasses in domain units.

The API layer turns these into JSON; nothing here knows about HTTP or rounding for display.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from truckroute.domain.departure_advisor import DepartureAdvice
from truckroute.domain.models import (
    Checkpoint,
    CheckpointRisk,
    LatLon,
    RankingCriterion,
    RouteSummary,
    WeatherSample,
)
from truckroute.domain.ports import WeatherProvider

WeatherSelector = Callable[[str | None], WeatherProvider]
Clock = Callable[[], datetime]


def utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True, slots=True)
class PlanRequest:
    origin: LatLon
    destination: LatLon
    departure_local: datetime  # naive: wall-clock time at the origin (D9)
    load_lb: float
    interval_mi: int
    scenario: str | None = None


@dataclass(frozen=True, slots=True)
class PlaceResult:
    label: str
    position: LatLon
    tz: str


@dataclass(frozen=True, slots=True)
class CheckpointPlan:
    checkpoint: Checkpoint
    tz: str
    weather: WeatherSample
    risk: CheckpointRisk


@dataclass(frozen=True, slots=True)
class RoutePlan:
    route_id: str
    geometry: tuple[LatLon, ...]  # simplified for display
    distance_mi: float
    duration_s: float
    summary: RouteSummary
    checkpoints: tuple[CheckpointPlan, ...]


@dataclass(frozen=True, slots=True)
class PlanResult:
    plan_id: str
    departure_utc: datetime
    recommended_route_id: str
    deciding_criterion: RankingCriterion | None
    reason: str
    notice: str | None
    routes: tuple[RoutePlan, ...]
    heatmap_bbox: tuple[float, float, float, float]
    departure_advice: DepartureAdvice | None = None


@dataclass(frozen=True, slots=True)
class HeatmapResult:
    start_utc: datetime
    hours: int
    points: tuple[LatLon, ...]
    levels: tuple[tuple[int, ...], ...]  # one row per point, one level (0-4) per hour
