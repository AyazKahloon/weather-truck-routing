"""Distances along a polyline, point lookup, sampling and simplification (Spec §7.2)."""

import math
from bisect import bisect_left
from collections import defaultdict
from collections.abc import Sequence
from itertools import pairwise

from truckroute.domain.constants import MILES_SUM_TOLERANCE, POLYLINE_INDEX_CELL_DEG
from truckroute.domain.errors import InvalidGeometry
from truckroute.domain.geo import (
    MILES_PER_DEGREE_LAT,
    distance_point_to_segment_miles,
    haversine_miles,
    interpolate,
)
from truckroute.domain.models import LatLon

MIN_POINTS_TO_SIMPLIFY = 3  # a two-point line has nothing to drop
MIN_COSINE = 1e-6  # avoids dividing by zero for cells at the poles


def cumulative_distances(points: Sequence[LatLon]) -> list[float]:
    """Miles from the first point to each point (starts at 0, never decreases)."""
    cum = [0.0]
    for a, b in pairwise(points):
        cum.append(cum[-1] + haversine_miles(a, b))
    return cum


def route_miles(points: Sequence[LatLon], reported_distance_mi: float) -> list[float]:
    """Cumulative miles rescaled so the last point sits exactly at the provider's distance.

    The provider's road distance and the haversine length of its shape differ by a fraction of
    a percent; rescaling keeps checkpoints, segments and the route total in one unit, so the
    per-level miles add up to exactly the distance shown to the driver.
    """
    cum = cumulative_distances(points)
    if cum[-1] <= 0:
        raise InvalidGeometry("a route shape must have a positive length")
    scale = reported_distance_mi / cum[-1]
    rescaled = [mile * scale for mile in cum]
    rescaled[-1] = reported_distance_mi
    return rescaled


def point_at_distance(points: Sequence[LatLon], cum: Sequence[float], distance: float) -> LatLon:
    """Position `distance` miles along the line: binary search for the segment, then linear
    interpolation inside it. Zero-length segments are never interpolated across."""
    if len(points) != len(cum) or not points:
        raise InvalidGeometry("points and cumulative distances must have the same length")
    if not (-MILES_SUM_TOLERANCE <= distance <= cum[-1] + MILES_SUM_TOLERANCE):
        raise InvalidGeometry(f"mile {distance} is outside the route (0 to {cum[-1]})")
    distance = min(max(distance, 0.0), cum[-1])
    index = bisect_left(cum, distance)
    if cum[index] == distance:
        return points[index]
    start, end = cum[index - 1], cum[index]
    return interpolate(points[index - 1], points[index], (distance - start) / (end - start))


def sample_every(points: Sequence[LatLon], cum: Sequence[float], step_mi: float) -> list[LatLon]:
    """Points at 0, step, 2·step, … plus the final point."""
    count = math.floor(cum[-1] / step_mi)
    samples = [point_at_distance(points, cum, i * step_mi) for i in range(count + 1)]
    if cum[-1] - count * step_mi > MILES_SUM_TOLERANCE:
        samples.append(points[-1])
    return samples


def simplify(points: Sequence[LatLon], tolerance_mi: float) -> list[LatLon]:
    """Douglas-Peucker with an explicit stack, so 10,000-point routes cannot hit the recursion
    limit. Always keeps both endpoints."""
    if len(points) < MIN_POINTS_TO_SIMPLIFY:
        return list(points)
    lats = [p.lat for p in points]
    lons = [p.lon for p in points]
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        first, last = stack.pop()
        farthest, farthest_sq = _farthest_from_chord(lats, lons, first, last)
        if farthest_sq > tolerance_mi * tolerance_mi:
            keep[farthest] = True
            stack.extend(((first, farthest), (farthest, last)))
    return [point for point, kept in zip(points, keep, strict=True) if kept]


def _farthest_from_chord(
    lats: Sequence[float], lons: Sequence[float], first: int, last: int
) -> tuple[int, float]:
    """Index of the point farthest from the chord first→last, and its squared distance in
    miles. Uses one flat projection per chord (scaled at the chord's mid-latitude) with the
    arithmetic inlined: simplifying a ~30,000-point cross-country route sits on the request
    path, and per-point function calls made it several times slower."""
    y_scale = MILES_PER_DEGREE_LAT
    x_scale = y_scale * max(math.cos(math.radians((lats[first] + lats[last]) / 2)), MIN_COSINE)
    ax, ay = lons[first] * x_scale, lats[first] * y_scale
    dx, dy = lons[last] * x_scale - ax, lats[last] * y_scale - ay
    length_sq = dx * dx + dy * dy
    farthest, farthest_sq = first + 1, -1.0
    for index in range(first + 1, last):
        px, py = lons[index] * x_scale - ax, lats[index] * y_scale - ay
        t = 0.0 if length_sq == 0 else (px * dx + py * dy) / length_sq
        t = 0.0 if t < 0 else 1.0 if t > 1 else t
        ex, ey = px - t * dx, py - t * dy
        distance_sq = ex * ex + ey * ey
        if distance_sq > farthest_sq:
            farthest, farthest_sq = index, distance_sq
    return farthest, farthest_sq


class PolylineIndex:
    """Answers "is this point within `reach_mi` of the line?" quickly on dense routes.

    Each segment is registered in every grid cell its bounding box (grown by the reach) touches,
    so a query only examines the segments filed under its own cell.
    """

    def __init__(self, points: Sequence[LatLon], reach_mi: float) -> None:
        if not points:
            raise InvalidGeometry("cannot index an empty polyline")
        self._reach_mi = reach_mi
        self._cells: defaultdict[tuple[int, int], list[tuple[LatLon, LatLon]]] = defaultdict(list)
        pairs = list(pairwise(points)) or [(points[0], points[0])]
        for a, b in pairs:
            for cell in self._cells_touched(a, b):
                self._cells[cell].append((a, b))

    def is_near(self, point: LatLon) -> bool:
        return any(
            distance_point_to_segment_miles(point, a, b) <= self._reach_mi
            for a, b in self._cells.get(_cell_of(point.lat, point.lon), ())
        )

    def _cells_touched(self, a: LatLon, b: LatLon) -> list[tuple[int, int]]:
        widest_lat = max(abs(a.lat), abs(b.lat))
        lat_pad = self._reach_mi / MILES_PER_DEGREE_LAT
        lon_pad = lat_pad / max(math.cos(math.radians(widest_lat + lat_pad)), MIN_COSINE)
        low = _cell_of(min(a.lat, b.lat) - lat_pad, min(a.lon, b.lon) - lon_pad)
        high = _cell_of(max(a.lat, b.lat) + lat_pad, max(a.lon, b.lon) + lon_pad)
        return [
            (row, col) for row in range(low[0], high[0] + 1) for col in range(low[1], high[1] + 1)
        ]


def _cell_of(lat: float, lon: float) -> tuple[int, int]:
    return math.floor(lat / POLYLINE_INDEX_CELL_DEG), math.floor(lon / POLYLINE_INDEX_CELL_DEG)
