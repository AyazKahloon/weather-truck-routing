"""Alternative routes: dedup, via-points, detour rejection, labels (Spec §7.6)."""

import pytest

from tests.domain.shapes import parallel_line, shifted_north
from truckroute.domain.alternatives import (
    CandidateRejection,
    is_duplicate,
    judge_candidate,
    overlap_fraction,
    route_labels,
    via_offset_miles,
    via_point_candidates,
)
from truckroute.domain.errors import InvalidRouteSet
from truckroute.domain.geo import distance_point_to_polyline_miles, haversine_miles
from truckroute.domain.models import LatLon, RouteShape
from truckroute.domain.polyline_tools import cumulative_distances, point_at_distance

HOUR = 3600.0


def shape(points: list[LatLon], hours: float = 2.0) -> RouteShape:
    return RouteShape(
        points=tuple(points), cum_miles=tuple(cumulative_distances(points)), duration_s=hours * HOUR
    )


BASE_POINTS = parallel_line(35, -100, length_mi=100, step_mi=0.5)
BASE = shape(BASE_POINTS)


def diverging(shared_fraction: float, offset_mi: float = 1.0) -> RouteShape:
    """Follows BASE for `shared_fraction` of its length, then runs parallel `offset_mi` north."""
    split = round(len(BASE_POINTS) * shared_fraction)
    return shape(
        [*BASE_POINTS[:split], *(shifted_north(p, offset_mi) for p in BASE_POINTS[split:])]
    )


def test_identical_route_overlaps_fully_and_is_a_duplicate() -> None:
    assert overlap_fraction(BASE, BASE) == pytest.approx(1.0)
    assert is_duplicate(BASE, [BASE])


def test_route_sharing_90_percent_is_a_duplicate() -> None:
    candidate = diverging(0.9)

    assert overlap_fraction(candidate, BASE) == pytest.approx(0.9, abs=0.03)
    assert is_duplicate(candidate, [BASE])


def test_route_sharing_50_percent_is_distinct() -> None:
    candidate = diverging(0.5)

    assert overlap_fraction(candidate, BASE) == pytest.approx(0.5, abs=0.03)
    assert not is_duplicate(candidate, [BASE])


@pytest.mark.parametrize(("offset_mi", "expected"), [(0.3, 1.0), (2.0, 0.0)])
def test_overlap_uses_half_a_mile_of_tolerance(offset_mi: float, expected: float) -> None:
    parallel = shape([shifted_north(p, offset_mi) for p in BASE_POINTS])

    assert overlap_fraction(parallel, BASE) == pytest.approx(expected)


def test_duplicate_of_any_accepted_route_counts() -> None:
    other = shape(parallel_line(30, -90, length_mi=100, step_mi=0.5))

    assert is_duplicate(BASE, [other, BASE])
    assert not is_duplicate(BASE, [other])
    assert not is_duplicate(BASE, [])


@pytest.mark.parametrize(
    ("straight_mi", "expected"), [(50, 15.0), (125, 15.0), (300, 36.0), (1_000, 80.0)]
)
def test_via_offset_is_twelve_percent_of_the_straight_line_clamped(
    straight_mi: float, expected: float
) -> None:
    origin = LatLon(35, -100)
    destination = parallel_line(35, -100, length_mi=straight_mi, step_mi=straight_mi)[-1]

    assert via_offset_miles(origin, destination) == pytest.approx(expected, rel=5e-3)


def test_via_candidates_are_perpendicular_left_then_right_at_50_33_66_percent() -> None:
    long_points = parallel_line(35, -100, length_mi=400, step_mi=1)
    primary = shape(long_points)
    origin, destination = long_points[0], long_points[-1]
    offset = via_offset_miles(origin, destination)

    candidates = via_point_candidates(primary, origin, destination)

    assert len(candidates) == 6
    for candidate, fraction, side in zip(
        candidates,
        [0.5, 0.5, 0.33, 0.33, 0.66, 0.66],
        ["left", "right"] * 3,
        strict=True,
    ):
        anchor = point_at_distance(
            primary.points, primary.cum_miles, fraction * primary.cum_miles[-1]
        )
        assert haversine_miles(anchor, candidate) == pytest.approx(offset, rel=0.01)
        assert distance_point_to_polyline_miles(candidate, long_points) == pytest.approx(
            offset, rel=0.02
        )
        # The route heads east, so left of travel is north and right is south.
        assert (candidate.lat > anchor.lat) == (side == "left")


def test_detour_longer_than_one_and_a_half_times_the_fastest_is_rejected() -> None:
    far = shape(parallel_line(30, -90, length_mi=100, step_mi=0.5), hours=3.01)

    assert judge_candidate(far, [BASE]) == CandidateRejection.TOO_SLOW


def test_detour_at_exactly_one_and_a_half_times_is_accepted() -> None:
    far = shape(parallel_line(30, -90, length_mi=100, step_mi=0.5), hours=3.0)

    assert judge_candidate(far, [BASE]) is None


def test_fastest_accepted_route_sets_the_detour_limit() -> None:
    quick = shape(parallel_line(31, -90, length_mi=100, step_mi=0.5), hours=1.0)
    candidate = shape(parallel_line(30, -90, length_mi=100, step_mi=0.5), hours=1.6)

    assert judge_candidate(candidate, [BASE, quick]) == CandidateRejection.TOO_SLOW


def test_duplicate_candidate_is_rejected() -> None:
    assert judge_candidate(diverging(0.95), [BASE]) == CandidateRejection.DUPLICATE


def test_first_candidate_is_always_accepted() -> None:
    assert judge_candidate(BASE, []) is None


def test_route_labels_follow_provider_order() -> None:
    assert route_labels(1) == ("A",)
    assert route_labels(3) == ("A", "B", "C")


@pytest.mark.parametrize("count", [0, 4])
def test_route_labels_reject_counts_outside_one_to_three(count: int) -> None:
    with pytest.raises(InvalidRouteSet):
        route_labels(count)
