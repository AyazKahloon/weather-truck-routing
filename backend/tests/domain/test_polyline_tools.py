"""Polyline tools (Spec §7.2)."""

import itertools

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.domain.shapes import great_circle, parallel_line, same_place, shifted_north
from truckroute.domain.errors import InvalidGeometry
from truckroute.domain.geo import distance_point_to_polyline_miles, haversine_miles, interpolate
from truckroute.domain.models import LatLon
from truckroute.domain.polyline_tools import (
    PolylineIndex,
    cumulative_distances,
    point_at_distance,
    route_miles,
    sample_every,
    simplify,
)

LINE = parallel_line(35, -100, length_mi=100, step_mi=10)


def test_cumulative_distances_start_at_zero_and_add_up() -> None:
    cum = cumulative_distances(LINE)

    assert cum[0] == 0
    assert len(cum) == len(LINE)
    assert all(b >= a for a, b in itertools.pairwise(cum))
    assert cum[-1] == pytest.approx(100, rel=1e-3)


def test_cumulative_distances_of_repeated_points_do_not_advance() -> None:
    assert cumulative_distances([LINE[0], LINE[0], LINE[1]])[:2] == [0, 0]


def test_route_miles_are_rescaled_to_the_reported_distance() -> None:
    cum = route_miles(LINE, reported_distance_mi=110)

    assert cum[-1] == 110
    assert cum[5] == pytest.approx(55, rel=1e-6)


def test_route_miles_rejects_a_zero_length_route() -> None:
    with pytest.raises(InvalidGeometry):
        route_miles([LINE[0], LINE[0]], reported_distance_mi=5)


def test_point_at_distance_interpolates_inside_a_segment() -> None:
    cum = route_miles(LINE, reported_distance_mi=100)

    assert same_place(point_at_distance(LINE, cum, 15), interpolate(LINE[1], LINE[2], 0.5))
    assert same_place(point_at_distance(LINE, cum, 30), LINE[3])
    assert point_at_distance(LINE, cum, 0) == LINE[0]
    assert point_at_distance(LINE, cum, 100) == LINE[-1]


def test_point_at_distance_skips_zero_length_segments() -> None:
    points = [LINE[0], LINE[1], LINE[1], LINE[2]]
    cum = cumulative_distances(points)

    assert point_at_distance(points, cum, cum[1]) == LINE[1]
    assert point_at_distance(points, cum, cum[-1]) == LINE[2]


@pytest.mark.parametrize("distance", [-0.5, 100.5])
def test_point_at_distance_outside_the_route_is_rejected(distance: float) -> None:
    cum = route_miles(LINE, reported_distance_mi=100)

    with pytest.raises(InvalidGeometry):
        point_at_distance(LINE, cum, distance)


def test_point_at_distance_requires_matching_lengths() -> None:
    with pytest.raises(InvalidGeometry):
        point_at_distance(LINE, [0.0, 1.0], 0.5)


@given(st.floats(min_value=0, max_value=100))
def test_point_at_distance_lands_on_the_line_at_that_distance(distance: float) -> None:
    dense = parallel_line(35, -100, length_mi=100, step_mi=1)
    cum = cumulative_distances(dense)
    distance = min(distance, cum[-1])

    point = point_at_distance(dense, cum, distance)

    assert haversine_miles(dense[0], point) == pytest.approx(distance, rel=0.01, abs=0.01)


def test_sample_every_includes_both_ends() -> None:
    cum = route_miles(LINE, reported_distance_mi=100)

    samples = sample_every(LINE, cum, step_mi=30)

    expected = [LINE[0], LINE[3], LINE[6], LINE[9], LINE[-1]]
    assert len(samples) == len(expected)
    assert all(same_place(got, want) for got, want in zip(samples, expected, strict=True))


def test_simplify_collapses_a_straight_line_to_its_endpoints() -> None:
    dense = parallel_line(35, -100, length_mi=20, step_mi=0.1)

    assert simplify(dense, tolerance_mi=0.5) == [dense[0], dense[-1]]


def test_simplify_keeps_a_corner_bigger_than_the_tolerance() -> None:
    dense = parallel_line(35, -100, length_mi=20, step_mi=0.5)
    corner = len(dense) // 2
    bent = [*dense[:corner], shifted_north(dense[corner], 3), *dense[corner + 1 :]]

    simplified = simplify(bent, tolerance_mi=0.5)

    assert simplified[0] == bent[0]
    assert simplified[-1] == bent[-1]
    assert bent[corner] in simplified
    assert len(simplified) < len(bent)


def test_simplify_drops_wiggles_below_the_tolerance() -> None:
    dense = parallel_line(35, -100, length_mi=20, step_mi=0.5)
    wiggly = [shifted_north(p, 0.1 if i % 2 else -0.1) for i, p in enumerate(dense)]

    assert len(simplify(wiggly, tolerance_mi=0.5)) == 2


def test_simplify_leaves_short_inputs_alone() -> None:
    assert simplify(LINE[:2], tolerance_mi=1) == LINE[:2]
    assert simplify(LINE[:1], tolerance_mi=1) == LINE[:1]


def test_simplify_a_long_curved_route_stays_within_tolerance() -> None:
    """A 10,000-point cross-country curve: few points survive, none of the dropped ones is
    farther than the tolerance from the simplified line."""
    curve = great_circle(LatLon(34.05, -118.24), LatLon(40.71, -74.01), segments=10_000)

    simplified = simplify(curve, tolerance_mi=0.5)

    assert simplified[0] == curve[0]
    assert simplified[-1] == curve[-1]
    assert len(simplified) < 100
    assert all(distance_point_to_polyline_miles(point, simplified) <= 0.5 for point in curve[::250])


def test_polyline_index_answers_within_reach() -> None:
    dense = parallel_line(35, -100, length_mi=50, step_mi=0.5)
    index = PolylineIndex(dense, reach_mi=0.5)

    assert index.is_near(shifted_north(dense[30], 0.3))
    assert not index.is_near(shifted_north(dense[30], 0.7))
    assert not index.is_near(LatLon(40, -90))


def test_polyline_index_finds_long_segments_across_cells() -> None:
    sparse = parallel_line(35, -100, length_mi=60, step_mi=60)
    index = PolylineIndex(sparse, reach_mi=0.5)

    assert index.is_near(shifted_north(interpolate(sparse[0], sparse[1], 0.5), 0.2))


def test_polyline_index_rejects_an_empty_line() -> None:
    with pytest.raises(InvalidGeometry):
        PolylineIndex([], reach_mi=0.5)


def test_sample_every_does_not_repeat_an_end_on_an_exact_multiple() -> None:
    cum = route_miles(LINE, reported_distance_mi=100)

    samples = sample_every(LINE, cum, step_mi=25)

    assert len(samples) == 5
    assert samples[-1] == LINE[-1]
