"""Synthetic route shapes with hand-checkable geometry, built without the code under test."""

import math

from truckroute.domain.models import LatLon

MILES_PER_DEGREE_LAT = 2 * math.pi * 3958.7613 / 360


def parallel_line(lat: float, lon_start: float, length_mi: float, step_mi: float) -> list[LatLon]:
    """Points heading due east along a parallel, `step_mi` apart."""
    degrees_per_mile = 1 / (MILES_PER_DEGREE_LAT * math.cos(math.radians(lat)))
    steps = round(length_mi / step_mi)
    return [LatLon(lat, lon_start + i * step_mi * degrees_per_mile) for i in range(steps + 1)]


def same_place(a: LatLon, b: LatLon, tolerance_deg: float = 1e-9) -> bool:
    return abs(a.lat - b.lat) <= tolerance_deg and abs(a.lon - b.lon) <= tolerance_deg


def shifted_north(point: LatLon, miles: float) -> LatLon:
    return LatLon(point.lat + miles / MILES_PER_DEGREE_LAT, point.lon)


def great_circle(a: LatLon, b: LatLon, segments: int) -> list[LatLon]:
    """Points on the great circle from a to b (spherical slerp), for long synthetic routes."""
    lat1, lon1, lat2, lon2 = map(math.radians, (a.lat, a.lon, b.lat, b.lon))
    v1 = (math.cos(lat1) * math.cos(lon1), math.cos(lat1) * math.sin(lon1), math.sin(lat1))
    v2 = (math.cos(lat2) * math.cos(lon2), math.cos(lat2) * math.sin(lon2), math.sin(lat2))
    omega = math.acos(sum(x * y for x, y in zip(v1, v2, strict=True)))
    points = []
    for i in range(segments + 1):
        t = i / segments
        w1, w2 = math.sin((1 - t) * omega) / math.sin(omega), math.sin(t * omega) / math.sin(omega)
        x, y, z = (w1 * p + w2 * q for p, q in zip(v1, v2, strict=True))
        points.append(
            LatLon(math.degrees(math.atan2(z, math.hypot(x, y))), math.degrees(math.atan2(y, x)))
        )
    return points
