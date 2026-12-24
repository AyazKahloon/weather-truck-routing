"""Departure-time advisor (Spec Phase 10): would leaving later be safer?

Re-runs the checkpoint forecast lookup, classification, scoring and ranking for departures
+2 … +12 h, using the forecast already fetched for the plan. No new routing: a route's shape and
drive time do not change with the departure, only the hours at which each checkpoint is reached.
A later departure is suggested only if its winner strictly beats the current winner on the same
lexicographic key as the recommendation (§6), so the advisor can never suggest a worse trip.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from truckroute.domain import constants as c
from truckroute.domain.errors import BeyondForecastHorizon
from truckroute.domain.models import (
    HourlySeries,
    LatLon,
    RankingCriterion,
    ScoredRoute,
)
from truckroute.domain.ranking import (
    CRITERIA_IN_PRIORITY,
    MILES_NOUN,
    criterion_value,
    format_duration,
    ranking_key,
)
from truckroute.domain.risk import classify
from truckroute.domain.scoring import score_route
from truckroute.domain.weather_time import forecast_hour_for

ADVISOR_OFFSETS_HOURS = tuple(
    range(c.ADVISOR_STEP_HOURS, c.ADVISOR_MAX_OFFSET_HOURS + 1, c.ADVISOR_STEP_HOURS)
)
NOON = 12


@dataclass(frozen=True, slots=True)
class TimedRoute:
    """A planned route reduced to what changes with the departure: when each checkpoint is
    reached, and which forecast cell describes it."""

    route_id: str
    duration_s: float
    checkpoint_miles: tuple[float, ...]
    cells: tuple[LatLon, ...]
    seconds_after_departure: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class DepartureAdvice:
    offset_hours: int
    departure_utc: datetime
    route_id: str
    criterion: RankingCriterion
    reason: str


def score_departure(
    routes: Sequence[TimedRoute],
    series: Mapping[LatLon, HourlySeries],
    departure_utc: datetime,
    load_lb: float,
) -> list[ScoredRoute]:
    """Every route scored as if the truck left at `departure_utc`. Raises BeyondForecastHorizon
    when a checkpoint would be reached after the fetched forecast ends."""
    return [_score(route, series, departure_utc, load_lb) for route in routes]


def advise_departure(
    routes: Sequence[TimedRoute],
    series: Mapping[LatLon, HourlySeries],
    departure_utc: datetime,
    load_lb: float,
    *,
    origin_tz: str,
) -> DepartureAdvice | None:
    """The best later departure that strictly improves on the current one, else None. The
    earliest offset wins a tie: waiting longer than needed is never suggested."""
    current = _winner(score_departure(routes, series, departure_utc, load_lb))
    best: tuple[int, ScoredRoute] | None = None
    for offset in ADVISOR_OFFSETS_HOURS:
        try:
            scored = score_departure(routes, series, _later(departure_utc, offset), load_lb)
        except BeyondForecastHorizon:
            break  # later offsets reach even further past the forecast
        winner = _winner(scored)
        if _key(winner) < _key(best[1] if best else current):
            best = (offset, winner)
    if best is None:
        return None
    offset, winner = best
    criterion = _deciding(current, winner)
    leave = _later(departure_utc, offset)
    return DepartureAdvice(
        offset_hours=offset,
        departure_utc=leave,
        route_id=winner.route_id,
        criterion=criterion,
        reason=_reason(current, winner, criterion, _local_label(leave, origin_tz)),
    )


def _score(
    route: TimedRoute,
    series: Mapping[LatLon, HourlySeries],
    departure_utc: datetime,
    load_lb: float,
) -> ScoredRoute:
    levels = [
        classify(series[cell].sample_at(forecast_hour_for(_eta(departure_utc, s))), load_lb).level
        for cell, s in zip(route.cells, route.seconds_after_departure, strict=True)
    ]
    return ScoredRoute(
        route.route_id, score_route(route.checkpoint_miles, levels), route.duration_s
    )


def _winner(scored: Sequence[ScoredRoute]) -> ScoredRoute:
    return min(scored, key=ranking_key)


def _key(route: ScoredRoute) -> tuple[float, float, float, float, float]:
    """The ranking key without its route-id tiebreak: a later departure must be strictly safer
    or faster, not merely win on a letter."""
    no_travel, severe, high, avg_risk, duration, _route_id = ranking_key(route)
    return (no_travel, severe, high, avg_risk, duration)


def _deciding(current: ScoredRoute, better: ScoredRoute) -> RankingCriterion:
    return next(
        criterion
        for criterion in CRITERIA_IN_PRIORITY
        if criterion_value(current, criterion) != criterion_value(better, criterion)
    )


def _reason(
    current: ScoredRoute, better: ScoredRoute, criterion: RankingCriterion, when: str
) -> str:
    route = f"Route {better.route_id}"
    before, after = criterion_value(current, criterion), criterion_value(better, criterion)
    if criterion in MILES_NOUN:
        noun = MILES_NOUN[criterion]
        if after == 0:
            return f"Leaving at {when} avoids all {before:g} {noun} miles ({route})."
        return f"Leaving at {when} cuts {noun} miles from {before:g} to {after:g} ({route})."
    if criterion == RankingCriterion.AVG_RISK:
        return f"Leaving at {when} lowers average risk from {before:.2f} to {after:.2f} ({route})."
    return (
        f"Leaving at {when}, {route} is just as safe and faster "
        f"({format_duration(better.duration_s)} vs {format_duration(current.duration_s)})."
    )


def _local_label(moment: datetime, tz: str) -> str:
    """'Mon 2:30 PM' in the origin's timezone (D9), built by hand because strftime's
    no-padding flags differ between platforms."""
    local = moment.astimezone(ZoneInfo(tz))
    hour = local.hour % NOON or NOON
    suffix = "AM" if local.hour < NOON else "PM"
    return f"{local:%a} {hour}:{local:%M} {suffix}"


def _later(moment: datetime, hours: int) -> datetime:
    return moment + timedelta(hours=hours)


def _eta(departure_utc: datetime, seconds: float) -> datetime:
    return departure_utc + timedelta(seconds=seconds)
