"""Checkpoint placement and ETA interpolation (Spec §7.3, §7.4)."""

import math
from bisect import bisect_left
from collections.abc import Sequence
from datetime import datetime, timedelta

from truckroute.domain.constants import (
    CHECKPOINT_INTERVALS_MI,
    DESTINATION_SNAP_MI,
    MILES_SUM_TOLERANCE,
)
from truckroute.domain.errors import InvalidCheckpoints, InvalidGeometry, InvalidTimestamp
from truckroute.domain.models import Checkpoint, LatLon, ManeuverTiming, TimeProfile
from truckroute.domain.polyline_tools import point_at_distance


def build_time_profile(
    route_cum_miles: Sequence[float], maneuvers: Sequence[ManeuverTiming]
) -> TimeProfile:
    """Cumulative driving time at each maneuver boundary, located on the route by shape index.

    Inside a maneuver the provider gives one time for the whole stretch, so ETAs interpolate
    linearly there: time is spread in proportion to distance. Using the maneuvers keeps the
    big speed changes (highway vs. city streets) exactly where the provider puts them.
    """
    if not maneuvers:
        raise InvalidGeometry("a route needs at least one maneuver to time it")
    last_index = len(route_cum_miles) - 1
    for maneuver in maneuvers:
        if not _valid(maneuver, last_index):
            raise InvalidGeometry(
                f"maneuver {maneuver} does not fit a {last_index + 1}-point shape"
            )
    cum_miles = [route_cum_miles[maneuvers[0].begin_shape_index]]
    cum_seconds = [0.0]
    for maneuver in maneuvers:
        cum_miles.append(route_cum_miles[maneuver.end_shape_index])
        cum_seconds.append(cum_seconds[-1] + maneuver.time_s)
    return TimeProfile(cum_miles=tuple(cum_miles), cum_seconds=tuple(cum_seconds))


def _valid(maneuver: ManeuverTiming, last_index: int) -> bool:
    return (
        0 <= maneuver.begin_shape_index <= maneuver.end_shape_index <= last_index
        and math.isfinite(maneuver.time_s)
        and maneuver.time_s >= 0
    )


def seconds_at_mile(profile: TimeProfile, mile: float) -> float:
    """Piecewise-linear driving time from the origin to `mile`."""
    cum_miles, cum_seconds = profile.cum_miles, profile.cum_seconds
    if not (-MILES_SUM_TOLERANCE <= mile <= cum_miles[-1] + MILES_SUM_TOLERANCE):
        raise InvalidCheckpoints(f"mile {mile} is outside the timed route (0 to {cum_miles[-1]})")
    mile = min(max(mile, 0.0), cum_miles[-1])
    index = bisect_left(cum_miles, mile)
    if cum_miles[index] == mile:
        return cum_seconds[index]
    start, end = cum_miles[index - 1], cum_miles[index]
    fraction = (mile - start) / (end - start)
    return cum_seconds[index - 1] + fraction * (cum_seconds[index] - cum_seconds[index - 1])


def checkpoint_miles(total_mi: float, interval_mi: int) -> list[float]:
    """Marks at 0, interval, 2·interval, … and always the destination itself. A mark within
    0.01 mi of the destination becomes the destination, so no sliver segment is left over."""
    if interval_mi not in CHECKPOINT_INTERVALS_MI:
        raise InvalidCheckpoints(f"interval must be one of {CHECKPOINT_INTERVALS_MI} miles")
    if not total_mi > 0:
        raise InvalidCheckpoints(f"route length must be positive, got {total_mi}")
    marks: list[float] = [i * interval_mi for i in range(math.floor(total_mi / interval_mi) + 1)]
    if len(marks) > 1 and total_mi - marks[-1] <= DESTINATION_SNAP_MI:
        marks[-1] = total_mi
    else:
        marks.append(total_mi)
    return marks


def place_checkpoints(
    points: Sequence[LatLon],
    route_cum_miles: Sequence[float],
    profile: TimeProfile,
    interval_mi: int,
    departure_utc: datetime,
) -> list[Checkpoint]:
    if departure_utc.utcoffset() != timedelta(0):
        raise InvalidTimestamp("departure must be a timezone-aware UTC datetime")
    return [
        Checkpoint(
            index=index,
            mile=mile,
            position=point_at_distance(points, route_cum_miles, mile),
            eta_utc=departure_utc + timedelta(seconds=seconds_at_mile(profile, mile)),
        )
        for index, mile in enumerate(checkpoint_miles(route_cum_miles[-1], interval_mi))
    ]
