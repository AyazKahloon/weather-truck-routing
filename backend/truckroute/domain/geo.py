"""Spherical-earth geometry in miles (Spec §7.1, §7.9).

Distances between two points use haversine. Point-to-line distances use a local flat projection
centred on the query point: over the tens of miles these checks care about, its error is far
below the half-mile tolerances used by the callers, and it keeps the maths simple and fast.
"""

import math
from collections.abc import Sequence
from itertools import pairwise

from truckroute.domain.constants import (
    CONTIGUOUS_US_MAX_LAT,
    CONTIGUOUS_US_MAX_LON,
    CONTIGUOUS_US_MIN_LAT,
    CONTIGUOUS_US_MIN_LON,
    COORD_CACHE_DECIMALS,
    EARTH_RADIUS_MI,
)
from truckroute.domain.errors import InvalidGeometry
from truckroute.domain.models import LatLon

FULL_CIRCLE_DEG = 360.0
HALF_CIRCLE_DEG = 180.0
MIN_COSINE = 1e-6  # keeps longitude padding finite near the poles
MILES_PER_DEGREE_LAT = math.radians(1) * EARTH_RADIUS_MI


def haversine_miles(a: LatLon, b: LatLon) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (a.lat, a.lon, b.lat, b.lon))
    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_MI * math.asin(min(1.0, math.sqrt(h)))


def bearing(a: LatLon, b: LatLon) -> float:
    """Initial great-circle bearing from a to b, in degrees clockwise from north, [0, 360)."""
    lat1, lon1, lat2, lon2 = map(math.radians, (a.lat, a.lon, b.lat, b.lon))
    y = math.sin(lon2 - lon1) * math.cos(lat2)
    x = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(lon2 - lon1)
    return math.degrees(math.atan2(y, x)) % FULL_CIRCLE_DEG


def interpolate(a: LatLon, b: LatLon, fraction: float) -> LatLon:
    """Linear in lat/lon: exact enough between consecutive points of a routing polyline."""
    return LatLon(a.lat + (b.lat - a.lat) * fraction, a.lon + (b.lon - a.lon) * fraction)


def offset_point(origin: LatLon, bearing_deg: float, distance_mi: float) -> LatLon:
    """Great-circle destination after travelling `distance_mi` along `bearing_deg`."""
    lat1, lon1 = math.radians(origin.lat), math.radians(origin.lon)
    heading = math.radians(bearing_deg)
    angular = distance_mi / EARTH_RADIUS_MI
    lat2 = math.asin(
        math.sin(lat1) * math.cos(angular) + math.cos(lat1) * math.sin(angular) * math.cos(heading)
    )
    lon2 = lon1 + math.atan2(
        math.sin(heading) * math.sin(angular) * math.cos(lat1),
        math.cos(angular) - math.sin(lat1) * math.sin(lat2),
    )
    lon_deg = (math.degrees(lon2) + HALF_CIRCLE_DEG) % FULL_CIRCLE_DEG - HALF_CIRCLE_DEG
    return LatLon(math.degrees(lat2), lon_deg)


def round_coord(point: LatLon) -> LatLon:
    """Snap to the 0.1° grid shared by weather caching and the heatmap (§7.9), so nearby
    checkpoints and heatmap cells reuse the same forecast lookups."""
    return LatLon(round(point.lat, COORD_CACHE_DECIMALS), round(point.lon, COORD_CACHE_DECIMALS))


class _LocalProjection:
    """Flat x/y miles around a reference point (equirectangular)."""

    __slots__ = ("_ref", "_x_scale", "_y_scale")

    def __init__(self, ref: LatLon) -> None:
        self._ref = ref
        self._y_scale = MILES_PER_DEGREE_LAT
        self._x_scale = self._y_scale * math.cos(math.radians(ref.lat))

    def xy(self, point: LatLon) -> tuple[float, float]:
        return (
            (point.lon - self._ref.lon) * self._x_scale,
            (point.lat - self._ref.lat) * self._y_scale,
        )

    def lower_bound(self, a: LatLon, b: LatLon) -> float:
        """A distance no segment between a and b can beat: the gap to their bounding box."""
        dx = max(0.0, min(a.lon, b.lon) - self._ref.lon, self._ref.lon - max(a.lon, b.lon))
        dy = max(0.0, min(a.lat, b.lat) - self._ref.lat, self._ref.lat - max(a.lat, b.lat))
        return math.hypot(dx * self._x_scale, dy * self._y_scale)

    def distance_to_segment(self, a: LatLon, b: LatLon) -> float:
        ax, ay = self.xy(a)
        bx, by = self.xy(b)
        dx, dy = bx - ax, by - ay
        length_sq = dx * dx + dy * dy
        t = 0.0 if length_sq == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / length_sq))
        return math.hypot(ax + t * dx, ay + t * dy)


def distance_point_to_segment_miles(p: LatLon, a: LatLon, b: LatLon) -> float:
    return _LocalProjection(p).distance_to_segment(a, b)


def distance_point_to_polyline_miles(p: LatLon, polyline: Sequence[LatLon]) -> float:
    """Shortest distance from p to any segment. Segments whose bounding box is already farther
    than the best distance found are skipped without computing the exact distance."""
    if not polyline:
        raise InvalidGeometry("cannot measure the distance to an empty polyline")
    projection = _LocalProjection(p)
    if len(polyline) == 1:
        return projection.distance_to_segment(polyline[0], polyline[0])
    best = math.inf
    for a, b in pairwise(polyline):
        if projection.lower_bound(a, b) >= best:
            continue
        best = min(best, projection.distance_to_segment(a, b))
    return best


def in_contiguous_us(point: LatLon) -> bool:
    """D16: only the lower 48 are supported. A bounding box is enough to keep out Alaska,
    Hawaii and other continents; a route still has to exist between the two places."""
    return (
        CONTIGUOUS_US_MIN_LAT <= point.lat <= CONTIGUOUS_US_MAX_LAT
        and CONTIGUOUS_US_MIN_LON <= point.lon <= CONTIGUOUS_US_MAX_LON
    )


def bounding_box(points: Sequence[LatLon], margin_mi: float) -> tuple[float, float, float, float]:
    """[min_lon, min_lat, max_lon, max_lat] (GeoJSON order), padded by margin_mi on every side
    so the heatmap corridor fits inside the frame."""
    if not points:
        raise ValueError("a bounding box needs at least one point")
    min_lat = min(p.lat for p in points)
    max_lat = max(p.lat for p in points)
    lat_margin = margin_mi / MILES_PER_DEGREE_LAT
    widest_lat = max(abs(min_lat), abs(max_lat))
    lon_margin = lat_margin / max(math.cos(math.radians(widest_lat)), MIN_COSINE)
    return (
        min(p.lon for p in points) - lon_margin,
        min_lat - lat_margin,
        max(p.lon for p in points) + lon_margin,
        max_lat + lat_margin,
    )
