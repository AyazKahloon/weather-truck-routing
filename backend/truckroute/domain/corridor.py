"""The grid of heatmap points along the trip corridor (Spec §7.8).

Grid points sit on multiples of the spacing (so different trips share points and therefore
weather cache entries), are snapped to the 0.1° weather grid, and are kept only if the snapped
point is within the buffer of a route. The spacing starts fine and coarsens until the point
count fits the budget, which keeps the forecast request and the heatmap payload bounded.

For speed the buffer is applied row by row: around each route sample, every grid row inside
the buffer contributes one span of columns (the chord of the buffer circle on that row,
measured in a local flat projection). Spans are merged per row, so no per-cell distance is
ever computed and cost grows with the corridor's length, not its area.
"""

import math
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from truckroute.domain import constants as c
from truckroute.domain.errors import InvalidGeometry
from truckroute.domain.geo import MILES_PER_DEGREE_LAT
from truckroute.domain.models import LatLon
from truckroute.domain.polyline_tools import cumulative_distances, sample_every

SPACING_DECIMALS = 2

ColumnSpan = tuple[int, int]


@dataclass(frozen=True, slots=True)
class CorridorGrid:
    points: tuple[LatLon, ...]
    spacing_deg: float


def build_corridor(
    routes: Sequence[Sequence[LatLon]],
    buffer_mi: float = c.CORRIDOR_BUFFER_MI,
    max_points: int = c.CORRIDOR_MAX_POINTS,
) -> CorridorGrid:
    if not routes or any(not route for route in routes):
        raise InvalidGeometry("the corridor needs at least one non-empty route")
    samples = sorted({sample for route in routes for sample in _samples(route)}, key=_lat_lon)
    spacing = c.CORRIDOR_GRID_START_DEG
    points = _points_within(samples, spacing, buffer_mi)
    while len(points) > max_points and spacing < c.CORRIDOR_GRID_MAX_DEG:
        spacing = round(spacing + c.CORRIDOR_GRID_STEP_DEG, SPACING_DECIMALS)
        points = _points_within(samples, spacing, buffer_mi)
    return CorridorGrid(points=tuple(sorted(points, key=_lat_lon)), spacing_deg=spacing)


def _lat_lon(point: LatLon) -> tuple[float, float]:
    return point.lat, point.lon


def _samples(route: Sequence[LatLon]) -> list[LatLon]:
    """Route points every few miles. With a 5 mi step and a 40 mi buffer, a point just inside
    the buffer of the line is at most 0.08 mi outside the buffer of its nearest sample."""
    cum = cumulative_distances(route)
    if cum[-1] == 0:
        return [route[0]]
    return sample_every(route, cum, c.CORRIDOR_SAMPLE_STEP_MI)


def _snap(degrees: float) -> float:
    return round(degrees, c.COORD_CACHE_DECIMALS)


def _points_within(samples: Sequence[LatLon], spacing: float, buffer_mi: float) -> set[LatLon]:
    spans: defaultdict[int, list[ColumnSpan]] = defaultdict(list)
    for sample in samples:
        for row, span in _spans_around(sample, spacing, buffer_mi):
            spans[row].append(span)
    points: set[LatLon] = set()
    for row, row_spans in spans.items():
        lat = _snap(row * spacing)
        points.update(LatLon(lat, _snap(col * spacing)) for col in _merged_columns(row_spans))
    return points


def _spans_around(
    sample: LatLon, spacing: float, buffer_mi: float
) -> Iterable[tuple[int, ColumnSpan]]:
    """For each grid row near the sample, the columns whose snapped point lies in the buffer."""
    lat_reach = buffer_mi / MILES_PER_DEGREE_LAT
    first_row = math.floor((sample.lat - lat_reach) / spacing) - 1
    last_row = math.ceil((sample.lat + lat_reach) / spacing) + 1
    for row in range(first_row, last_row + 1):
        lat = _snap(row * spacing)
        north_mi = (lat - sample.lat) * MILES_PER_DEGREE_LAT
        if abs(north_mi) > buffer_mi:
            continue
        half_chord_mi = math.sqrt(buffer_mi**2 - north_mi**2)
        half_chord_deg = half_chord_mi / (MILES_PER_DEGREE_LAT * math.cos(math.radians(lat)))
        first = _first_column_at_or_after(sample.lon - half_chord_deg, spacing)
        last = _last_column_at_or_before(sample.lon + half_chord_deg, spacing)
        if first <= last:
            yield row, (first, last)


def _first_column_at_or_after(lon: float, spacing: float) -> int:
    col = math.floor(lon / spacing) - 1
    while _snap(col * spacing) < lon:
        col += 1
    return col


def _last_column_at_or_before(lon: float, spacing: float) -> int:
    col = math.ceil(lon / spacing) + 1
    while _snap(col * spacing) > lon:
        col -= 1
    return col


def _merged_columns(spans: list[ColumnSpan]) -> Iterable[int]:
    """Every column covered by at least one span, each once."""
    spans.sort()
    next_unvisited = spans[0][0]
    for first, last in spans:
        yield from range(max(first, next_unvisited), last + 1)
        next_unvisited = max(next_unvisited, last + 1)
