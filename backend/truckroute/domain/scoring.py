"""Per-route risk scoring (Spec §6, §7.7): miles at each level and distance-weighted average."""

from collections.abc import Sequence
from itertools import pairwise

from truckroute.domain.constants import AVG_RISK_DECIMALS
from truckroute.domain.errors import InvalidCheckpoints
from truckroute.domain.models import RiskLevel, RouteSummary, Segment

MIN_CHECKPOINTS = 2


def build_segments(checkpoint_miles: Sequence[float], levels: Sequence[RiskLevel]) -> list[Segment]:
    """Split the route at its checkpoints. Each segment takes the worse endpoint level (D5):
    weather between two samples is unknown, so we assume the more dangerous one. Because the
    segments tile the route exactly, their lengths always add up to the route distance."""
    _validate_series(checkpoint_miles, levels)
    checkpoints = zip(checkpoint_miles, levels, strict=True)
    return [
        Segment(start_mi=start, end_mi=end, level=max(start_level, end_level))
        for (start, start_level), (end, end_level) in pairwise(checkpoints)
    ]


def summarize(segments: Sequence[Segment]) -> RouteSummary:
    """Total miles per level, plus avg_risk rounded so float noise cannot decide a ranking (D7)."""
    miles = dict.fromkeys(RiskLevel, 0.0)
    for segment in segments:
        miles[segment.level] += segment.length_mi
    distance = sum(miles.values())
    weighted = sum(level * level_miles for level, level_miles in miles.items())
    return RouteSummary(
        distance_mi=distance,
        no_travel_mi=miles[RiskLevel.NO_TRAVEL],
        severe_mi=miles[RiskLevel.SEVERE],
        high_mi=miles[RiskLevel.HIGH],
        moderate_mi=miles[RiskLevel.MODERATE],
        low_mi=miles[RiskLevel.LOW],
        avg_risk=round(weighted / distance, AVG_RISK_DECIMALS),
    )


def score_route(checkpoint_miles: Sequence[float], levels: Sequence[RiskLevel]) -> RouteSummary:
    return summarize(build_segments(checkpoint_miles, levels))


def _validate_series(checkpoint_miles: Sequence[float], levels: Sequence[RiskLevel]) -> None:
    if len(checkpoint_miles) != len(levels):
        raise InvalidCheckpoints(
            f"{len(checkpoint_miles)} checkpoint miles but {len(levels)} risk levels"
        )
    if len(checkpoint_miles) < MIN_CHECKPOINTS:
        raise InvalidCheckpoints("a route needs at least an origin and a destination checkpoint")
    if checkpoint_miles[0] != 0:
        raise InvalidCheckpoints(
            f"the first checkpoint must be at mile 0, not {checkpoint_miles[0]}"
        )
    if any(b <= a for a, b in pairwise(checkpoint_miles)):
        raise InvalidCheckpoints("checkpoint miles must be strictly increasing")
