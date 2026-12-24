"""Stadia (Valhalla) JSON → domain models. Pure functions, tested against recorded fixtures."""

from typing import Any

import polyline

from truckroute.domain.checkpoints import build_time_profile
from truckroute.domain.errors import NoRouteFound, UpstreamUnavailable
from truckroute.domain.models import LatLon, ManeuverTiming, PlaceSuggestion, RawRoute
from truckroute.domain.polyline_tools import route_miles

POLYLINE_PRECISION = 6
EXPECTED_UNITS = "miles"


def is_valhalla_error(payload: Any) -> bool:
    """Valhalla answers "no route" with a JSON body carrying `error_code` (Phase 1 spike)."""
    return isinstance(payload, dict) and "error_code" in payload


def routes_from_response(payload: dict[str, Any]) -> list[RawRoute]:
    """Primary trip first, then each alternate, in the provider's order."""
    if is_valhalla_error(payload):
        raise NoRouteFound(f"No truck route found: {payload.get('error', 'unknown reason')}")
    if "trip" not in payload:
        raise UpstreamUnavailable("Routing provider returned an unexpected response")
    trips = [payload["trip"], *(alternate["trip"] for alternate in payload.get("alternates", []))]
    return [route_from_trip(trip) for trip in trips]


def route_from_trip(trip: dict[str, Any]) -> RawRoute:
    if trip.get("units") != EXPECTED_UNITS:
        raise UpstreamUnavailable(f"Routing provider answered in {trip.get('units')!r}, not miles")
    points, maneuvers = _concatenate_legs(trip["legs"])
    distance_mi = float(trip["summary"]["length"])
    cum_miles = route_miles(points, distance_mi)
    return RawRoute(
        points=tuple(points),
        cum_miles=tuple(cum_miles),
        distance_mi=distance_mi,
        duration_s=float(trip["summary"]["time"]),
        time_profile=build_time_profile(cum_miles, maneuvers),
    )


def _concatenate_legs(
    legs: list[dict[str, Any]],
) -> tuple[list[LatLon], list[ManeuverTiming]]:
    """Join legs into one shape. Each leg after the first starts at the previous leg's last
    point, so that duplicate is dropped and the leg's shape indices shift accordingly."""
    points: list[LatLon] = []
    maneuvers: list[ManeuverTiming] = []
    for leg in legs:
        decoded = [
            LatLon(lat, lon) for lat, lon in polyline.decode(leg["shape"], POLYLINE_PRECISION)
        ]
        offset = len(points) - 1 if points else 0
        points.extend(decoded[1:] if points else decoded)
        maneuvers.extend(
            ManeuverTiming(
                begin_shape_index=m["begin_shape_index"] + offset,
                end_shape_index=m["end_shape_index"] + offset,
                time_s=float(m["time"]),
            )
            for m in leg["maneuvers"]
        )
    return points, maneuvers


def suggestions_from_response(payload: dict[str, Any]) -> list[PlaceSuggestion]:
    """Features → {label, position}; features without a point are skipped."""
    suggestions = []
    for feature in payload.get("features", []):
        geometry = feature.get("geometry") or {}
        label = (feature.get("properties") or {}).get("label")
        if geometry.get("type") != "Point" or not label:
            continue
        lon, lat = geometry["coordinates"][:2]
        suggestions.append(PlaceSuggestion(label=label, position=LatLon(lat, lon)))
    return suggestions
