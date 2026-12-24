"""Valhalla JSON → RawRoute / PlaceSuggestion, against the recorded Phase 1 fixtures."""

import polyline
import pytest

from tests.conftest import load_fixture
from truckroute.domain.errors import NoRouteFound, UpstreamUnavailable
from truckroute.domain.geo import haversine_miles
from truckroute.domain.models import LatLon
from truckroute.infrastructure.stadia.mappers import (
    routes_from_response,
    suggestions_from_response,
)

DALLAS = LatLon(32.7767, -96.797)
DENVER = LatLon(39.7392, -104.9903)


def test_dallas_denver_fixture_gives_primary_plus_two_alternates() -> None:
    payload = load_fixture("stadia_route_dallas_denver.json")
    summaries = [payload["trip"]["summary"]] + [a["trip"]["summary"] for a in payload["alternates"]]

    routes = routes_from_response(payload)

    assert len(routes) == 3
    assert [r.distance_mi for r in routes] == [s["length"] for s in summaries]
    assert [r.duration_s for r in routes] == [s["time"] for s in summaries]


def test_routes_start_and_end_at_the_requested_places() -> None:
    for route in routes_from_response(load_fixture("stadia_route_dallas_denver.json")):
        assert haversine_miles(route.points[0], DALLAS) < 0.5
        assert haversine_miles(route.points[-1], DENVER) < 0.5


def test_shape_is_decoded_at_precision_six() -> None:
    route = routes_from_response(load_fixture("stadia_route_dallas_denver.json"))[0]

    assert route.points[0] == LatLon(32.775944, -96.796754)
    assert len(route.points) == 9163


def test_route_miles_and_time_profile_match_the_summary() -> None:
    for route in routes_from_response(load_fixture("stadia_route_dallas_denver.json")):
        assert route.cum_miles[-1] == route.distance_mi
        assert route.time_profile.cum_miles[-1] == route.distance_mi
        assert route.time_profile.cum_seconds[-1] == pytest.approx(route.duration_s, rel=1e-6)


def test_via_fixture_is_a_single_route() -> None:
    routes = routes_from_response(load_fixture("stadia_route_via.json"))

    assert len(routes) == 1
    assert routes[0].distance_mi == pytest.approx(892.7, abs=0.1)


def leg(points: list[tuple[float, float]], maneuvers: list[tuple[int, int, float]]) -> dict:
    return {
        "shape": polyline.encode(points, 6),
        "maneuvers": [
            {"begin_shape_index": b, "end_shape_index": e, "time": t, "length": 0}
            for b, e, t in maneuvers
        ],
    }


def test_multi_leg_trips_are_joined_without_the_duplicate_point() -> None:
    trip = {
        "units": "miles",
        "summary": {"length": 17.0, "time": 900},
        "legs": [
            leg([(35, -100), (35, -99.9), (35, -99.8)], [(0, 2, 600), (2, 2, 0)]),
            leg([(35, -99.8), (35, -99.7)], [(0, 1, 300), (1, 1, 0)]),
        ],
    }

    route = routes_from_response({"trip": trip})[0]

    assert [p.lon for p in route.points] == [-100, -99.9, -99.8, -99.7]
    assert route.time_profile.cum_seconds == (0, 600, 600, 900, 900)
    assert route.time_profile.cum_miles[-1] == 17.0


def test_valhalla_error_body_means_no_route() -> None:
    with pytest.raises(NoRouteFound, match="max distance limit"):
        routes_from_response(load_fixture("stadia_route_error.json"))


def test_unexpected_payload_is_an_upstream_failure() -> None:
    with pytest.raises(UpstreamUnavailable):
        routes_from_response({"message": "something else"})


def test_wrong_units_are_refused() -> None:
    payload = load_fixture("stadia_route_via.json")
    payload["trip"]["units"] = "kilometers"

    with pytest.raises(UpstreamUnavailable):
        routes_from_response(payload)


def test_autocomplete_features_become_suggestions() -> None:
    suggestions = suggestions_from_response(load_fixture("stadia_autocomplete.json"))

    assert len(suggestions) == 5
    assert suggestions[0].label == "Dallas, TX, USA"
    assert suggestions[0].position == LatLon(32.736212, -96.784359)


def test_autocomplete_skips_features_without_a_point_or_label() -> None:
    payload = {
        "features": [
            {"geometry": None, "properties": {"label": "No point"}},
            {"geometry": {"type": "Point", "coordinates": [-96.8, 32.8]}, "properties": {}},
            {
                "geometry": {"type": "Point", "coordinates": [-96.8, 32.8]},
                "properties": {"label": "Ok"},
            },
        ]
    }

    assert [s.label for s in suggestions_from_response(payload)] == ["Ok"]
