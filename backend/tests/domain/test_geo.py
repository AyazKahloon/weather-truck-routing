"""Geo math (Spec §7.1, §7.9)."""

import math

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.domain.shapes import MILES_PER_DEGREE_LAT, parallel_line, shifted_north
from truckroute.domain.errors import InvalidGeometry
from truckroute.domain.geo import (
    bearing,
    distance_point_to_polyline_miles,
    distance_point_to_segment_miles,
    haversine_miles,
    interpolate,
    offset_point,
    round_coord,
)
from truckroute.domain.models import LatLon

DALLAS = LatLon(32.7767, -96.797)
DENVER = LatLon(39.7392, -104.9903)


def test_dallas_to_denver_straight_line_is_about_663_miles() -> None:
    assert haversine_miles(DALLAS, DENVER) == pytest.approx(663, rel=0.01)


def test_haversine_is_symmetric_and_zero_for_the_same_point() -> None:
    assert haversine_miles(DALLAS, DENVER) == pytest.approx(haversine_miles(DENVER, DALLAS))
    assert haversine_miles(DALLAS, DALLAS) == 0


def test_one_degree_of_latitude() -> None:
    assert haversine_miles(LatLon(40, -100), LatLon(41, -100)) == pytest.approx(
        MILES_PER_DEGREE_LAT, rel=1e-9
    )


@pytest.mark.parametrize(
    ("target", "expected"),
    [
        (LatLon(1, 0), 0.0),
        (LatLon(0, 1), 90.0),
        (LatLon(-1, 0), 180.0),
        (LatLon(0, -1), 270.0),
    ],
)
def test_bearing_cardinal_directions(target: LatLon, expected: float) -> None:
    assert bearing(LatLon(0, 0), target) == pytest.approx(expected)


def test_interpolate_endpoints_and_midpoint() -> None:
    a, b = LatLon(30, -100), LatLon(32, -96)

    assert interpolate(a, b, 0) == a
    assert interpolate(a, b, 1) == b
    assert interpolate(a, b, 0.5) == LatLon(31, -98)


us_points = st.builds(
    LatLon,
    st.floats(min_value=25, max_value=49),
    st.floats(min_value=-124, max_value=-67),
)


@given(
    us_points,
    st.floats(min_value=0, max_value=359.99),
    st.floats(min_value=1, max_value=500),
)
def test_offset_point_round_trips_distance_and_bearing(
    origin: LatLon, bearing_deg: float, distance_mi: float
) -> None:
    destination = offset_point(origin, bearing_deg, distance_mi)

    assert haversine_miles(origin, destination) == pytest.approx(distance_mi, rel=1e-6)
    angle_error = (bearing(origin, destination) - bearing_deg + 180) % 360 - 180
    assert abs(angle_error) < 1e-6


def test_offset_point_wraps_longitude_across_the_antimeridian() -> None:
    destination = offset_point(LatLon(0, 179.9), 90, 50)

    assert -180 <= destination.lon <= 180
    assert destination.lon < 0


def test_distance_to_segment_perpendicular_and_past_the_ends() -> None:
    line = parallel_line(35, -100, length_mi=100, step_mi=100)
    a, b = line[0], line[-1]
    middle = interpolate(a, b, 0.5)

    assert distance_point_to_segment_miles(shifted_north(middle, 5), a, b) == pytest.approx(
        5, rel=0.01
    )
    beyond_start = offset_point(a, 270, 3)
    assert distance_point_to_segment_miles(beyond_start, a, b) == pytest.approx(3, rel=0.01)


def test_distance_to_a_degenerate_segment_is_distance_to_its_point() -> None:
    point = shifted_north(DALLAS, 2)

    assert distance_point_to_segment_miles(point, DALLAS, DALLAS) == pytest.approx(2, rel=0.01)


def test_distance_to_polyline_takes_the_nearest_segment() -> None:
    line = parallel_line(35, -100, length_mi=50, step_mi=1)
    probe = shifted_north(line[20], 4)

    assert distance_point_to_polyline_miles(probe, line) == pytest.approx(4, rel=0.01)


@given(st.floats(min_value=-20, max_value=20), st.floats(min_value=-30, max_value=30))
def test_polyline_distance_matches_brute_force(north_mi: float, east_mi: float) -> None:
    line = parallel_line(38, -98, length_mi=40, step_mi=0.25)
    heading = 90 if east_mi >= 0 else 270
    probe = offset_point(shifted_north(line[80], north_mi), heading, abs(east_mi))
    brute_force = min(haversine_miles(probe, point) for point in line)

    assert distance_point_to_polyline_miles(probe, line) == pytest.approx(
        brute_force, rel=0.01, abs=0.15
    )


def test_single_point_polyline() -> None:
    assert distance_point_to_polyline_miles(shifted_north(DALLAS, 3), [DALLAS]) == pytest.approx(
        3, rel=0.01
    )


def test_empty_polyline_is_rejected() -> None:
    with pytest.raises(InvalidGeometry):
        distance_point_to_polyline_miles(DALLAS, [])


def test_round_coord_uses_one_decimal() -> None:
    assert round_coord(DALLAS) == LatLon(32.8, -96.8)
    assert round_coord(LatLon(39.7392, -104.9903)) == LatLon(39.7, -105.0)


def test_round_coord_is_idempotent() -> None:
    rounded = round_coord(DENVER)

    assert round_coord(rounded) == rounded
    assert math.isclose(rounded.lat * 10, round(rounded.lat * 10))
