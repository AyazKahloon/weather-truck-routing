"""PlanTripUseCase (Spec §17 Prompt 7): from two places and a departure to three scored,
ranked routes.

Steps: validate → origin-local departure to UTC (D9) → routes with alternates → via-point
detours until three distinct routes (D15, §7.6) → checkpoints and ETAs → ONE batched weather
fetch for the unique 0.1° cells of every checkpoint → classify → score → rank → per-checkpoint
local timezone (D10) → store the plan for the heatmap.
"""

import asyncio
import logging
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from truckroute.application.dto import (
    CheckpointPlan,
    Clock,
    PlanRequest,
    PlanResult,
    RoutePlan,
    WeatherSelector,
    utc_now,
)
from truckroute.domain import constants as c
from truckroute.domain.alternatives import judge_candidate, route_labels, via_point_candidates
from truckroute.domain.checkpoints import place_checkpoints
from truckroute.domain.departure_advisor import TimedRoute, advise_departure
from truckroute.domain.errors import (
    BeyondForecastHorizon,
    InvalidTripRequest,
    NoRouteFound,
    QuotaExceeded,
    UpstreamUnavailable,
)
from truckroute.domain.geo import bounding_box, haversine_miles, in_contiguous_us, round_coord
from truckroute.domain.models import (
    Checkpoint,
    HourlySeries,
    LatLon,
    RawRoute,
    RouteShape,
    ScoredRoute,
    StoredPlan,
)
from truckroute.domain.polyline_tools import route_miles, simplify
from truckroute.domain.ports import PlanStore, RoutingProvider, TimezoneLookup
from truckroute.domain.ranking import recommend
from truckroute.domain.risk import classify
from truckroute.domain.scoring import score_route
from truckroute.domain.weather_time import (
    ForecastWindow,
    forecast_window_for,
    last_forecast_hour,
)

logger = logging.getLogger(__name__)

VIAS_PER_ROUND = 2  # left and right of the same anchor are requested together


@dataclass(frozen=True, slots=True)
class _Candidate:
    """A provider route plus its display-simplified shape. Simplifying once, up front, keeps
    a cross-country plan fast: duplicate checks, display and the heatmap corridor all work on
    ~2,000 points instead of ~30,000. The 0.05 mi tolerance is far below the 0.5 mi used to
    detect duplicates, so it cannot change which routes are kept. Checkpoints still use the
    full-resolution route."""

    raw: RawRoute
    display: RouteShape


def _candidate(route: RawRoute) -> _Candidate:
    points = simplify(route.points, c.DISPLAY_SIMPLIFY_TOLERANCE_MI)
    shape = RouteShape(
        points=tuple(points),
        cum_miles=tuple(route_miles(points, route.distance_mi)),
        duration_s=route.duration_s,
    )
    return _Candidate(raw=route, display=shape)


class PlanTripUseCase:
    def __init__(
        self,
        *,
        routing: RoutingProvider,
        weather_for: WeatherSelector,
        timezones: TimezoneLookup,
        plans: PlanStore,
        clock: Clock = utc_now,
    ) -> None:
        self._routing = routing
        self._weather_for = weather_for
        self._timezones = timezones
        self._plans = plans
        self._clock = clock

    async def execute(self, request: PlanRequest) -> PlanResult:
        weather = self._weather_for(request.scenario)  # an unknown scenario fails before any call
        _validate_places(request.origin, request.destination)
        now = self._clock()
        departure_utc = self._departure_utc(request, now)

        candidates = await self._distinct_routes(request, departure_utc)
        ids = route_labels(len(candidates))
        checkpoints = [
            place_checkpoints(
                r.raw.points,
                r.raw.cum_miles,
                r.raw.time_profile,
                request.interval_mi,
                departure_utc,
            )
            for r in candidates
        ]
        window = forecast_window_for([cp.eta_utc for route in checkpoints for cp in route])
        if window.last_hour > last_forecast_hour(now):
            raise _beyond_forecast()

        cells = list(dict.fromkeys(round_coord(cp.position) for r in checkpoints for cp in r))
        series = await weather.hourly(
            cells, window.first_hour, window.hours + _advisor_hours(window, now)
        )

        planned = [
            self._route_plan(route_id, route, route_checkpoints, series, request.load_lb, window)
            for route_id, route, route_checkpoints in zip(ids, candidates, checkpoints, strict=True)
        ]
        recommendation = recommend(
            [ScoredRoute(p.route_id, p.summary, p.duration_s) for p in planned]
        )
        advice = advise_departure(
            [_timed(p, departure_utc) for p in planned],
            series,
            departure_utc,
            request.load_lb,
            origin_tz=self._timezones.tz_for(request.origin),
        )

        plan_id = uuid.uuid4().hex
        corridor_routes = tuple(
            tuple(simplify(r.display.points, c.CORRIDOR_SIMPLIFY_TOLERANCE_MI)) for r in candidates
        )
        await self._plans.save(
            plan_id,
            StoredPlan(
                routes=corridor_routes,
                start_utc=window.first_hour,
                load_lb=request.load_lb,
                scenario=request.scenario,
            ),
        )
        all_points = [p for route in corridor_routes for p in route]
        return PlanResult(
            plan_id=plan_id,
            departure_utc=departure_utc,
            recommended_route_id=recommendation.recommended_route_id,
            deciding_criterion=recommendation.deciding_criterion,
            reason=recommendation.reason,
            notice=_notice(len(candidates), recommendation.warning),
            routes=tuple(planned),
            heatmap_bbox=bounding_box(all_points, margin_mi=c.CORRIDOR_BUFFER_MI),
            departure_advice=advice,
        )

    # --- departure ---------------------------------------------------------------------------

    def _departure_utc(self, request: PlanRequest, now: datetime) -> datetime:
        """D9: the driver enters wall-clock time at the origin."""
        zone = ZoneInfo(self._timezones.tz_for(request.origin))
        departure = request.departure_local.replace(tzinfo=zone).astimezone(UTC)
        if departure < now - timedelta(hours=c.MAX_DEPARTURE_PAST_HOURS):
            raise InvalidTripRequest("The departure time is in the past.")
        if departure > last_forecast_hour(now):
            raise _beyond_forecast()
        return departure

    # --- routes ------------------------------------------------------------------------------

    async def _distinct_routes(
        self, request: PlanRequest, departure_utc: datetime
    ) -> list[_Candidate]:
        """Provider routes first, then via-point detours, keeping only routes that are neither
        near-copies nor absurdly slow (§7.6). Detours are fetched two at a time (left and right
        of one anchor) to keep a cross-country plan responsive."""
        provider_routes = await self._routing.get_routes(
            request.origin,
            request.destination,
            departure_utc,
            request.load_lb,
            alternatives=c.REQUESTED_ALTERNATES,
        )
        if not provider_routes:
            raise NoRouteFound("No truck route was found between these places.")
        accepted: list[_Candidate] = []
        for route in provider_routes:
            _accept_if_distinct(route, accepted)

        vias = via_point_candidates(accepted[0].display, request.origin, request.destination)
        for start in range(0, len(vias), VIAS_PER_ROUND):
            if len(accepted) >= c.MAX_ROUTES:
                break
            batch = vias[start : start + VIAS_PER_ROUND]
            detours = await self._detours(request, departure_utc, batch)
            if detours is None:
                break
            for detour in detours:
                if detour is not None and len(accepted) < c.MAX_ROUTES:
                    _accept_if_distinct(detour, accepted)
        return accepted[: c.MAX_ROUTES]

    async def _detours(
        self, request: PlanRequest, departure_utc: datetime, vias: Sequence[LatLon]
    ) -> list[RawRoute | None] | None:
        """One route per via (None where routing found nothing), or None to stop trying because
        the routing service is down or today's quota is used up: the plan still has routes."""
        results = await asyncio.gather(
            *(
                self._routing.get_routes(
                    request.origin, request.destination, departure_utc, request.load_lb, via=via
                )
                for via in vias
            ),
            return_exceptions=True,
        )
        detours: list[RawRoute | None] = []
        for result in results:
            if isinstance(result, QuotaExceeded | UpstreamUnavailable):
                logger.warning("stopping via-point detours: %s", result)
                return None
            if isinstance(result, NoRouteFound):
                detours.append(None)
            elif isinstance(result, BaseException):
                raise result
            else:
                detours.append(result[0] if result else None)
        return detours

    # --- weather and risk --------------------------------------------------------------------

    def _route_plan(
        self,
        route_id: str,
        route: _Candidate,
        checkpoints: Sequence[Checkpoint],
        series: dict[LatLon, HourlySeries],
        load_lb: float,
        window: ForecastWindow,
    ) -> RoutePlan:
        planned = []
        for checkpoint in checkpoints:
            cell = round_coord(checkpoint.position)
            if cell not in series:
                raise UpstreamUnavailable("The weather service returned no forecast for a place.")
            sample = series[cell].sample_at(window.hour_for(checkpoint.eta_utc))
            planned.append(
                CheckpointPlan(
                    checkpoint=checkpoint,
                    tz=self._timezones.tz_for(checkpoint.position),
                    weather=sample,
                    risk=classify(sample, load_lb),
                )
            )
        summary = score_route([cp.mile for cp in checkpoints], [p.risk.level for p in planned])
        return RoutePlan(
            route_id=route_id,
            geometry=route.display.points,
            distance_mi=route.raw.distance_mi,
            duration_s=route.raw.duration_s,
            summary=summary,
            checkpoints=tuple(planned),
        )


def _advisor_hours(window: ForecastWindow, now: datetime) -> int:
    """Extra forecast hours fetched with the plan so the departure advisor can look up to 12 h
    later without another request; fewer near the end of the forecast."""
    spare = int((last_forecast_hour(now) - window.last_hour) / timedelta(hours=1))
    return max(0, min(c.ADVISOR_MAX_OFFSET_HOURS, spare))


def _timed(route: RoutePlan, departure_utc: datetime) -> TimedRoute:
    checkpoints = [p.checkpoint for p in route.checkpoints]
    return TimedRoute(
        route_id=route.route_id,
        duration_s=route.duration_s,
        checkpoint_miles=tuple(cp.mile for cp in checkpoints),
        cells=tuple(round_coord(cp.position) for cp in checkpoints),
        seconds_after_departure=tuple(
            (cp.eta_utc - departure_utc).total_seconds() for cp in checkpoints
        ),
    )


def _validate_places(origin: LatLon, destination: LatLon) -> None:
    if haversine_miles(origin, destination) < c.SAME_PLACE_MI:
        raise InvalidTripRequest("Origin and destination must be different places.")
    for name, point in (("Origin", origin), ("Destination", destination)):
        if not in_contiguous_us(point):
            raise InvalidTripRequest(f"{name} must be in the contiguous United States.")


def _accept_if_distinct(route: RawRoute, accepted: list[_Candidate]) -> None:
    candidate = _candidate(route)
    if judge_candidate(candidate.display, [r.display for r in accepted]) is None:
        accepted.append(candidate)


def _notice(route_count: int, warning: str | None) -> str | None:
    parts = []
    if route_count < c.MAX_ROUTES:
        found = "route" if route_count == 1 else "routes"
        parts.append(f"Only {route_count} distinct truck {found} could be found for this trip.")
    if warning:
        parts.append(warning)
    return " ".join(parts) or None


def _beyond_forecast() -> BeyondForecastHorizon:
    return BeyondForecastHorizon(
        "This trip goes beyond the available weather forecast (about 16 days ahead). "
        "Choose an earlier departure."
    )
