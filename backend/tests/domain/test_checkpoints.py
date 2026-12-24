"""Checkpoint placement and ETA interpolation (Spec §7.3, §7.4)."""

import itertools
from datetime import UTC, datetime, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.domain.shapes import parallel_line
from truckroute.domain.checkpoints import (
    build_time_profile,
    checkpoint_miles,
    place_checkpoints,
    seconds_at_mile,
)
from truckroute.domain.errors import InvalidCheckpoints, InvalidGeometry, InvalidTimestamp
from truckroute.domain.models import ManeuverTiming, TimeProfile
from truckroute.domain.polyline_tools import point_at_distance, route_miles

DEPARTURE = datetime(2026, 12, 28, 14, tzinfo=UTC)


@pytest.mark.parametrize(
    ("total", "interval", "expected"),
    [
        (100, 25, [0, 25, 50, 75, 100]),
        (110, 25, [0, 25, 50, 75, 100, 110]),
        (100.005, 25, [0, 25, 50, 75, 100.005]),
        (35, 10, [0, 10, 20, 30, 35]),
        (120, 50, [0, 50, 100, 120]),
        (7, 10, [0, 7]),
        (10, 10, [0, 10]),
    ],
)
def test_checkpoint_miles(total: float, interval: int, expected: list[float]) -> None:
    assert checkpoint_miles(total, interval) == expected


@pytest.mark.parametrize("interval", [10, 25, 50])
def test_destination_is_always_the_last_checkpoint(interval: int) -> None:
    miles = checkpoint_miles(888.55, interval)

    assert miles[-1] == 888.55
    assert miles[-2] == (888 // interval) * interval


@pytest.mark.parametrize(("total", "interval"), [(100, 30), (0, 25), (-5, 25)])
def test_invalid_interval_or_length_is_rejected(total: float, interval: int) -> None:
    with pytest.raises(InvalidCheckpoints):
        checkpoint_miles(total, interval)


def test_time_profile_follows_maneuver_boundaries() -> None:
    cum = [float(mile) for mile in range(11)]
    maneuvers = [
        ManeuverTiming(begin_shape_index=0, end_shape_index=6, time_s=360),
        ManeuverTiming(begin_shape_index=6, end_shape_index=10, time_s=960),
        ManeuverTiming(begin_shape_index=10, end_shape_index=10, time_s=0),
    ]

    profile = build_time_profile(cum, maneuvers)

    assert profile.cum_miles == (0, 6, 10, 10)
    assert profile.cum_seconds == (0, 360, 1320, 1320)


@pytest.mark.parametrize(("mile", "seconds"), [(0, 0), (3, 180), (6, 360), (8, 840), (10, 1320)])
def test_seconds_at_mile_spreads_time_in_proportion_to_distance(
    mile: float, seconds: float
) -> None:
    profile = TimeProfile(cum_miles=(0, 6, 10, 10), cum_seconds=(0, 360, 1320, 1320))

    assert seconds_at_mile(profile, mile) == pytest.approx(seconds)


def test_seconds_at_mile_rejects_miles_off_the_route() -> None:
    profile = TimeProfile(cum_miles=(0, 10), cum_seconds=(0, 600))

    with pytest.raises(InvalidCheckpoints):
        seconds_at_mile(profile, 10.5)


def test_time_profile_rejects_bad_maneuvers() -> None:
    cum = [0.0, 1.0, 2.0]
    with pytest.raises(InvalidGeometry):
        build_time_profile(cum, [ManeuverTiming(0, 5, 60)])
    with pytest.raises(InvalidGeometry):
        build_time_profile(cum, [ManeuverTiming(2, 1, 60)])
    with pytest.raises(InvalidGeometry):
        build_time_profile(cum, [ManeuverTiming(0, 2, -1)])
    with pytest.raises(InvalidGeometry):
        build_time_profile(cum, [])


@pytest.mark.parametrize(
    ("cum_miles", "cum_seconds"),
    [((0, 5), (0,)), ((0,), (0,)), ((0, 5, 4), (0, 1, 2)), ((0, 5), (10, 0)), ((1, 5), (0, 5))],
    ids=["length-mismatch", "too-short", "miles-decrease", "time-decreases", "not-at-zero"],
)
def test_time_profile_invariants(
    cum_miles: tuple[float, ...], cum_seconds: tuple[float, ...]
) -> None:
    with pytest.raises(InvalidCheckpoints):
        TimeProfile(cum_miles=cum_miles, cum_seconds=cum_seconds)


def test_uneven_speeds_highway_then_city() -> None:
    """40 mi of highway at 60 mph, then 20 mi of city streets at 20 mph."""
    points = parallel_line(35, -100, length_mi=60, step_mi=1)
    cum = route_miles(points, reported_distance_mi=60)
    profile = build_time_profile(
        cum,
        [
            ManeuverTiming(0, 40, 40 * 60),
            ManeuverTiming(40, 60, 20 * 180),
            ManeuverTiming(60, 60, 0),
        ],
    )

    checkpoints = place_checkpoints(points, cum, profile, interval_mi=10, departure_utc=DEPARTURE)

    offsets = [(cp.eta_utc - DEPARTURE).total_seconds() for cp in checkpoints]
    assert [cp.mile for cp in checkpoints] == [0, 10, 20, 30, 40, 50, 60]
    assert offsets == pytest.approx([0, 600, 1200, 1800, 2400, 4200, 6000])


def test_checkpoints_sit_on_the_route_with_sequential_indexes() -> None:
    points = parallel_line(35, -100, length_mi=60, step_mi=1)
    cum = route_miles(points, reported_distance_mi=60)
    profile = build_time_profile(cum, [ManeuverTiming(0, 60, 3600)])

    checkpoints = place_checkpoints(points, cum, profile, interval_mi=25, departure_utc=DEPARTURE)

    assert [cp.index for cp in checkpoints] == [0, 1, 2, 3]
    assert checkpoints[1].position == point_at_distance(points, cum, 25)
    assert checkpoints[-1].position == points[-1]
    assert checkpoints[-1].eta_utc == DEPARTURE + timedelta(hours=1)


@st.composite
def routes_with_profiles(draw: st.DrawFn) -> tuple[list[float], TimeProfile, int]:
    length = draw(st.integers(min_value=2, max_value=400))
    cum = [float(mile) for mile in range(length + 1)]
    cuts = sorted(draw(st.sets(st.integers(min_value=1, max_value=length - 1), max_size=10)))
    bounds = [0, *cuts, length]
    maneuvers = [
        ManeuverTiming(start, end, draw(st.floats(min_value=0, max_value=5_000)))
        for start, end in itertools.pairwise(bounds)
    ]
    interval = draw(st.sampled_from([10, 25, 50]))
    return cum, build_time_profile(cum, maneuvers), interval


@given(routes_with_profiles())
def test_checkpoint_series_invariants(case: tuple[list[float], TimeProfile, int]) -> None:
    cum, profile, interval = case
    points = parallel_line(35, -100, length_mi=cum[-1], step_mi=1)

    checkpoints = place_checkpoints(points, cum, profile, interval, DEPARTURE)

    miles = [cp.mile for cp in checkpoints]
    etas = [cp.eta_utc for cp in checkpoints]
    assert miles[0] == 0
    assert miles[-1] == cum[-1]
    assert all(b > a for a, b in itertools.pairwise(miles))
    assert all(b >= a for a, b in itertools.pairwise(etas))
    assert etas[0] == DEPARTURE


def test_departure_must_be_utc() -> None:
    points = parallel_line(35, -100, length_mi=20, step_mi=1)
    cum = route_miles(points, reported_distance_mi=20)
    profile = build_time_profile(cum, [ManeuverTiming(0, 20, 1200)])

    with pytest.raises(InvalidTimestamp):
        place_checkpoints(points, cum, profile, 10, datetime(2026, 12, 28, 8))
