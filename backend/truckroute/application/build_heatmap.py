"""BuildHeatmapUseCase: risk level for every corridor point and every hour from departure.

Same classifier as the checkpoints, load rules included (D12), so the heatmap and the route
cards always agree. Hour 0 is the departure hour (D11).
"""

from collections.abc import Mapping
from datetime import datetime, timedelta

from truckroute.application.dto import (
    Clock,
    HeatmapResult,
    WeatherSelector,
    utc_now,
)
from truckroute.domain import constants as c
from truckroute.domain.corridor import build_corridor
from truckroute.domain.errors import PlanNotFound, UpstreamUnavailable
from truckroute.domain.models import (
    CheckpointRisk,
    HourlySeries,
    LatLon,
    StoredPlan,
    WeatherSample,
)
from truckroute.domain.ports import PlanStore
from truckroute.domain.risk import classify
from truckroute.domain.weather_time import last_forecast_hour

ONE_HOUR = timedelta(hours=1)
FULL_HOURS = c.HEATMAP_HOURS + 1  # hours 0..48 inclusive


class BuildHeatmapUseCase:
    def __init__(
        self, *, plans: PlanStore, weather_for: WeatherSelector, clock: Clock = utc_now
    ) -> None:
        self._plans = plans
        self._weather_for = weather_for
        self._clock = clock

    async def execute(self, plan_id: str) -> HeatmapResult:
        plan = await self._plans.load(plan_id)
        if plan is None:
            raise PlanNotFound("This plan has expired or does not exist. Plan the trip again.")
        grid = build_corridor(plan.routes)
        hours = self._available_hours(plan)
        series = await self._weather_for(plan.scenario).hourly(grid.points, plan.start_utc, hours)
        classifier = _CachedClassifier(plan.load_lb)
        levels = tuple(
            _levels_for(series, point, plan.start_utc, hours, classifier) for point in grid.points
        )
        return HeatmapResult(
            start_utc=plan.start_utc, hours=hours, points=grid.points, levels=levels
        )

    def _available_hours(self, plan: StoredPlan) -> int:
        """Up to 49 hours, shortened when the departure is near the end of the forecast: the
        plan itself already fits, so a shorter slider beats an error."""
        last = min(plan.start_utc + c.HEATMAP_HOURS * ONE_HOUR, last_forecast_hour(self._clock()))
        return max(1, min(FULL_HOURS, int((last - plan.start_utc) / ONE_HOUR) + 1))


class _CachedClassifier:
    """Many corridor cells share identical readings (calm hours especially), and a 1,200 by 49
    grid means ~59,000 classifications, so each distinct reading is classified once."""

    def __init__(self, load_lb: float) -> None:
        self._load_lb = load_lb
        self._known: dict[WeatherSample, CheckpointRisk] = {}

    def level(self, sample: WeatherSample) -> int:
        risk = self._known.get(sample)
        if risk is None:
            risk = self._known[sample] = classify(sample, self._load_lb)
        return int(risk.level)


def _levels_for(
    series: Mapping[LatLon, HourlySeries],
    point: LatLon,
    start_utc: datetime,
    hours: int,
    classifier: _CachedClassifier,
) -> tuple[int, ...]:
    point_series = series.get(point)
    if point_series is None:
        raise UpstreamUnavailable("The weather service returned no forecast for a heatmap point.")
    return tuple(
        classifier.level(point_series.sample_at(start_utc + hour * ONE_HOUR))
        for hour in range(hours)
    )
