"""Heatmap corridor grid (Spec §7.8, §7.9)."""

import pytest

from tests.domain.shapes import great_circle, parallel_line
from truckroute.domain.constants import CORRIDOR_BUFFER_MI, CORRIDOR_MAX_POINTS
from truckroute.domain.corridor import build_corridor
from truckroute.domain.errors import InvalidGeometry
from truckroute.domain.geo import distance_point_to_polyline_miles, haversine_miles, round_coord
from truckroute.domain.models import LatLon

LOS_ANGELES = LatLon(34.0522, -118.2437)
NEW_YORK = LatLon(40.7128, -74.006)
DALLAS = LatLon(32.7767, -96.797)
DENVER = LatLon(39.7392, -104.9903)

SHORT = parallel_line(32.8, -97.3, length_mi=60, step_mi=1)
MEDIUM = great_circle(DALLAS, DENVER, segments=200)
LONG = great_circle(LOS_ANGELES, NEW_YORK, segments=600)
# distance_point_to_polyline uses a local flat projection; allow for its tiny error vs haversine.
PROJECTION_SLACK_MI = 0.1


@pytest.mark.parametrize("route", [SHORT, MEDIUM, LONG], ids=["60mi", "dallas-denver", "la-ny"])
def test_grid_stays_under_the_point_budget(route: list[LatLon]) -> None:
    grid = build_corridor([route])

    assert 0 < len(grid.points) <= CORRIDOR_MAX_POINTS


def test_three_spread_out_cross_country_routes_still_fit_the_budget() -> None:
    """Phase 5: Open-Meteo's free tier allows ~600 locations a minute for a plan and its
    heatmap together, so the worst case (three distinct LA to NY routes) must stay under cap."""
    north = [LatLon(p.lat + 1.5, p.lon) for p in LONG]
    south = [LatLon(p.lat - 1.5, p.lon) for p in LONG]

    grid = build_corridor([LONG, north, south])

    assert 0 < len(grid.points) <= CORRIDOR_MAX_POINTS


@pytest.mark.parametrize("route", [SHORT, MEDIUM], ids=["60mi", "dallas-denver"])
def test_every_point_is_inside_the_buffer(route: list[LatLon]) -> None:
    grid = build_corridor([route])

    assert all(
        distance_point_to_polyline_miles(point, route) <= CORRIDOR_BUFFER_MI + PROJECTION_SLACK_MI
        for point in grid.points
    )


def test_points_are_rounded_unique_and_sorted() -> None:
    grid = build_corridor([MEDIUM])

    assert all(round_coord(point) == point for point in grid.points)
    assert len(set(grid.points)) == len(grid.points)
    assert list(grid.points) == sorted(grid.points, key=lambda p: (p.lat, p.lon))


def test_spacing_grows_with_trip_length() -> None:
    short, medium, long = (build_corridor([route]) for route in (SHORT, MEDIUM, LONG))

    assert short.spacing_deg == pytest.approx(0.15)
    assert short.spacing_deg <= medium.spacing_deg <= long.spacing_deg
    assert long.spacing_deg > short.spacing_deg


def test_grid_covers_the_whole_route() -> None:
    grid = build_corridor([MEDIUM])
    reach = grid.spacing_deg * 69.1 * 1.5

    assert all(
        min(haversine_miles(sample, point) for point in grid.points) <= reach
        for sample in MEDIUM[::10]
    )


def test_several_routes_share_one_deduplicated_grid() -> None:
    alongside = [LatLon(p.lat + 0.3, p.lon) for p in SHORT]

    one = build_corridor([SHORT])
    both = build_corridor([SHORT, alongside])

    assert both.spacing_deg == one.spacing_deg
    assert set(one.points) < set(both.points)
    assert len(set(both.points)) == len(both.points)


def test_no_routes_is_rejected() -> None:
    with pytest.raises(InvalidGeometry):
        build_corridor([])


def test_a_single_point_route_still_gets_a_corridor() -> None:
    grid = build_corridor([[DALLAS, DALLAS]])

    assert grid.points
    assert all(haversine_miles(DALLAS, point) <= CORRIDOR_BUFFER_MI + 0.1 for point in grid.points)
