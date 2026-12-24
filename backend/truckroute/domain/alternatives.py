"""Getting to three genuinely different routes (Spec §7.6, D15).

Pure decisions only: which via-points to try and whether a candidate route is worth keeping.
The use case calls the routing provider; nothing here does I/O.
"""

from collections.abc import Sequence
from enum import StrEnum

from truckroute.domain import constants as c
from truckroute.domain.errors import InvalidRouteSet
from truckroute.domain.geo import bearing, haversine_miles, offset_point
from truckroute.domain.models import LatLon, RouteShape
from truckroute.domain.polyline_tools import PolylineIndex, point_at_distance, sample_every

LEFT_DEG = -90.0
RIGHT_DEG = 90.0


class CandidateRejection(StrEnum):
    DUPLICATE = "duplicate"
    TOO_SLOW = "too_slow"


def overlap_fraction(candidate: RouteShape, existing: RouteShape) -> float:
    """Share of the candidate's 1-mile samples lying within 0.5 mi of the existing route."""
    samples = sample_every(candidate.points, candidate.cum_miles, c.DEDUP_SAMPLE_STEP_MI)
    index = PolylineIndex(existing.points, reach_mi=c.DEDUP_NEAR_MI)
    return sum(index.is_near(sample) for sample in samples) / len(samples)


def is_duplicate(candidate: RouteShape, accepted: Sequence[RouteShape]) -> bool:
    """A route that mostly retraces one already shown adds nothing for the driver."""
    return any(
        overlap_fraction(candidate, route) > c.DUPLICATE_OVERLAP_FRACTION for route in accepted
    )


def via_offset_miles(origin: LatLon, destination: LatLon) -> float:
    """Far enough sideways to force a different corridor, scaled to the trip but bounded."""
    raw = c.VIA_OFFSET_FRACTION_OF_STRAIGHT_LINE * haversine_miles(origin, destination)
    return min(max(raw, c.VIA_OFFSET_MIN_MI), c.VIA_OFFSET_MAX_MI)


def via_point_candidates(primary: RouteShape, origin: LatLon, destination: LatLon) -> list[LatLon]:
    """Via-points in the order to try them: at 50%, then 33%, then 66% of the primary route,
    each offset perpendicular to the origin→destination line, left of travel before right."""
    heading = bearing(origin, destination)
    offset = via_offset_miles(origin, destination)
    total = primary.cum_miles[-1]
    candidates: list[LatLon] = []
    for fraction in c.VIA_POSITIONS:
        anchor = point_at_distance(primary.points, primary.cum_miles, fraction * total)
        candidates.extend(
            offset_point(anchor, heading + side, offset) for side in (LEFT_DEG, RIGHT_DEG)
        )
    return candidates


def judge_candidate(
    candidate: RouteShape, accepted: Sequence[RouteShape]
) -> CandidateRejection | None:
    """None when the candidate should be kept. Detours slower than 1.5 times the fastest kept route
    are absurd for a driver; near-copies of a kept route are pointless."""
    if not accepted:
        return None
    fastest = min(route.duration_s for route in accepted)
    if candidate.duration_s > c.MAX_DETOUR_DURATION_RATIO * fastest:
        return CandidateRejection.TOO_SLOW
    if is_duplicate(candidate, accepted):
        return CandidateRejection.DUPLICATE
    return None


def route_labels(count: int) -> tuple[str, ...]:
    """A, B, C in provider order (primary first)."""
    if not 1 <= count <= c.MAX_ROUTES:
        raise InvalidRouteSet(f"can label 1 to {c.MAX_ROUTES} routes, got {count}")
    return c.ROUTE_LABELS[:count]
