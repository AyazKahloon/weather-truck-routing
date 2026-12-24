"""Stadia routing and autocomplete over (mocked) HTTP: request shape, errors, retry, quota."""

import json
from datetime import UTC, datetime

import httpx
import pytest
import respx
from django.core.cache import caches

from tests.conftest import load_fixture
from truckroute.domain.errors import NoRouteFound, QuotaExceeded, UpstreamUnavailable
from truckroute.domain.models import LatLon
from truckroute.infrastructure.http import USER_AGENT, client_factory
from truckroute.infrastructure.quota import DailyQuota
from truckroute.infrastructure.stadia.geocoding import AUTOCOMPLETE_URL, StadiaGeocodingProvider
from truckroute.infrastructure.stadia.routing import (
    ROUTE_URL,
    StadiaRoutingProvider,
    gross_weight_tonnes,
)

pytestmark = pytest.mark.anyio

DALLAS = LatLon(32.7767, -96.797)
DENVER = LatLon(39.7392, -104.9903)
OKC = LatLon(35.4676, -97.5164)
DEPARTURE = datetime(2026, 12, 28, 14, tzinfo=UTC)  # 08:00 in Dallas
TEST_KEY = "test-stadia-key"


class ChicagoTimezones:
    def tz_for(self, point: LatLon) -> str:
        return "America/Chicago"


def routing(cap: int = 100) -> StadiaRoutingProvider:
    return StadiaRoutingProvider(
        client_factory=client_factory(params={"api_key": TEST_KEY}),
        timezones=ChicagoTimezones(),
        quota=DailyQuota(caches["default"], "routing", cap),
        empty_truck_lb=35_000,
        backoff_s=0,
    )


def geocoding(cap: int = 100) -> StadiaGeocodingProvider:
    return StadiaGeocodingProvider(
        client_factory=client_factory(params={"api_key": TEST_KEY}),
        quota=DailyQuota(caches["default"], "geocode", cap),
        backoff_s=0,
    )


def sent_json(route: respx.Route) -> dict:
    return json.loads(route.calls.last.request.content)


async def test_route_request_matches_the_verified_body(respx_mock: respx.MockRouter) -> None:
    route = respx_mock.post(ROUTE_URL).respond(json=load_fixture("stadia_route_dallas_denver.json"))

    routes = await routing().get_routes(DALLAS, DENVER, DEPARTURE, 42_000, alternatives=2)

    body = sent_json(route)
    request = route.calls.last.request
    assert len(routes) == 3
    assert body["locations"] == [
        {"lat": 32.7767, "lon": -96.797},
        {"lat": 39.7392, "lon": -104.9903},
    ]
    assert body["costing"] == "truck"
    assert body["costing_options"]["truck"] == {"weight": 34.93, "use_ferry": 0}
    assert body["units"] == "miles"
    assert body["date_time"] == {"type": 1, "value": "2026-12-28T08:00"}
    assert body["alternates"] == 2
    assert request.url.params["api_key"] == TEST_KEY
    assert request.headers["User-Agent"] == USER_AGENT


async def test_via_request_uses_a_through_point_and_no_alternates(
    respx_mock: respx.MockRouter,
) -> None:
    route = respx_mock.post(ROUTE_URL).respond(json=load_fixture("stadia_route_via.json"))

    await routing().get_routes(DALLAS, DENVER, DEPARTURE, 20_000, via=OKC, alternatives=2)

    body = sent_json(route)
    assert body["locations"][1] == {"lat": 35.4676, "lon": -97.5164, "type": "through"}
    assert "alternates" not in body


@pytest.mark.parametrize(("load", "tonnes"), [(1, 15.88), (42_000, 34.93), (60_000, 36.29)])
def test_gross_weight_is_truck_plus_load_capped_at_80000_lb(load: float, tonnes: float) -> None:
    assert gross_weight_tonnes(load, empty_truck_lb=35_000) == tonnes


async def test_valhalla_error_becomes_no_route(respx_mock: respx.MockRouter) -> None:
    respx_mock.post(ROUTE_URL).respond(400, json=load_fixture("stadia_route_error.json"))

    with pytest.raises(NoRouteFound):
        await routing().get_routes(DALLAS, DENVER, DEPARTURE, 20_000)


@pytest.mark.parametrize("status", [401, 403, 429])
async def test_auth_and_rate_limit_errors_are_upstream_failures(
    respx_mock: respx.MockRouter, status: int
) -> None:
    respx_mock.post(ROUTE_URL).respond(status, json={"message": "nope"})

    with pytest.raises(UpstreamUnavailable) as error:
        await routing().get_routes(DALLAS, DENVER, DEPARTURE, 20_000)
    assert TEST_KEY not in str(error.value)


async def test_server_error_is_retried_once(respx_mock: respx.MockRouter) -> None:
    route = respx_mock.post(ROUTE_URL)
    route.side_effect = [
        httpx.Response(502),
        httpx.Response(200, json=load_fixture("stadia_route_via.json")),
    ]

    routes = await routing().get_routes(DALLAS, DENVER, DEPARTURE, 20_000)

    assert len(routes) == 1
    assert route.call_count == 2


async def test_two_timeouts_give_up_without_leaking_the_url(respx_mock: respx.MockRouter) -> None:
    route = respx_mock.post(ROUTE_URL).mock(side_effect=httpx.ConnectTimeout("timed out"))

    with pytest.raises(UpstreamUnavailable) as error:
        await routing().get_routes(DALLAS, DENVER, DEPARTURE, 20_000)
    assert route.call_count == 2
    assert TEST_KEY not in str(error.value)
    assert "api_key" not in str(error.value)


async def test_quota_blocks_the_call_before_any_http(respx_mock: respx.MockRouter) -> None:
    route = respx_mock.post(ROUTE_URL).respond(json=load_fixture("stadia_route_via.json"))
    provider = routing(cap=1)

    await provider.get_routes(DALLAS, DENVER, DEPARTURE, 20_000)
    with pytest.raises(QuotaExceeded):
        await provider.get_routes(DALLAS, DENVER, DEPARTURE, 20_000)
    assert route.call_count == 1


async def test_autocomplete_request_and_mapping(respx_mock: respx.MockRouter) -> None:
    route = respx_mock.get(AUTOCOMPLETE_URL).respond(json=load_fixture("stadia_autocomplete.json"))

    suggestions = await geocoding().suggest("  Dallas  ")

    params = route.calls.last.request.url.params
    assert params["text"] == "dallas"
    assert params["boundary.country"] == "USA"
    assert params["size"] == "5"
    assert params["api_key"] == TEST_KEY
    assert suggestions[0].label == "Dallas, TX, USA"


async def test_autocomplete_ignores_one_letter_queries(respx_mock: respx.MockRouter) -> None:
    route = respx_mock.get(AUTOCOMPLETE_URL).respond(json={"features": []})

    assert await geocoding().suggest(" d ") == []
    assert route.call_count == 0


async def test_autocomplete_failure_is_upstream(respx_mock: respx.MockRouter) -> None:
    respx_mock.get(AUTOCOMPLETE_URL).respond(404)

    with pytest.raises(UpstreamUnavailable):
        await geocoding().suggest("dallas")


async def test_autocomplete_has_its_own_quota(respx_mock: respx.MockRouter) -> None:
    respx_mock.get(AUTOCOMPLETE_URL).respond(json={"features": []})

    with pytest.raises(QuotaExceeded):
        await geocoding(cap=0).suggest("dallas")


async def test_a_non_json_error_page_is_an_upstream_failure(respx_mock: respx.MockRouter) -> None:
    respx_mock.post(ROUTE_URL).respond(400, text="<html>bad gateway</html>")

    with pytest.raises(UpstreamUnavailable):
        await routing().get_routes(DALLAS, DENVER, DEPARTURE, 20_000)
