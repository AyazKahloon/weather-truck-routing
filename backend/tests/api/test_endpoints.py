"""HTTP contract (Spec §9, §11.6): status codes, error shape and response schema, with fakes."""

import gzip
import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from django.core.cache import caches
from rest_framework.test import APIClient

from tests.fakes import (
    DALLAS,
    DENVER,
    FakeGeocodingProvider,
    FakeRoutingProvider,
    FakeWeatherProvider,
    FixedTimezones,
    InMemoryPlanStore,
    line_route,
)
from truckroute.api.response_cache import cached_response
from truckroute.api.serializers import (
    HeatmapResponseSerializer,
    PlanResponseSerializer,
    SuggestResponseSerializer,
)
from truckroute.domain.errors import QuotaExceeded, UpstreamUnavailable
from truckroute.infrastructure.container import Container

STRAIGHT = line_route(DALLAS, DENVER)


class QuotaRouting(FakeRoutingProvider):
    async def get_routes(self, *args: Any, **kwargs: Any) -> list[Any]:
        raise QuotaExceeded("The daily limit for routing requests has been reached.")


class BrokenRouting(FakeRoutingProvider):
    async def get_routes(self, *args: Any, **kwargs: Any) -> list[Any]:
        raise UpstreamUnavailable("The routing service is unavailable; please try again shortly")


class ExplodingRouting(FakeRoutingProvider):
    async def get_routes(self, *args: Any, **kwargs: Any) -> list[Any]:
        raise RuntimeError("secret internals")


@pytest.fixture
def container(monkeypatch: pytest.MonkeyPatch) -> Container:
    fake = Container(
        routing=FakeRoutingProvider(routes=[STRAIGHT]),
        geocoding=FakeGeocodingProvider(),
        live_weather=FakeWeatherProvider(),
        timezones=FixedTimezones(),
        plans=InMemoryPlanStore(),
        cache=caches["default"],
    )
    monkeypatch.setattr("truckroute.api.views.get_container", lambda: fake)
    return fake


@pytest.fixture
def client() -> APIClient:
    return APIClient()


def use_routing(
    container: Container, routing: FakeRoutingProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    changed = replace(container, routing=routing)
    monkeypatch.setattr("truckroute.api.views.get_container", lambda: changed)


def tomorrow_8am_dallas() -> str:
    local = datetime.now(UTC).astimezone(ZoneInfo("America/Chicago")) + timedelta(days=1)
    return local.replace(hour=8, minute=0).strftime("%Y-%m-%dT%H:%M")


def plan_body(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "origin": {"lat": DALLAS.lat, "lon": DALLAS.lon, "label": "Dallas, TX"},
        "destination": {"lat": DENVER.lat, "lon": DENVER.lon, "label": "Denver, CO"},
        "departure_local": tomorrow_8am_dallas(),
        "load_lb": 42000,
        "interval_mi": 25,
        "scenario": None,
    }
    body.update(overrides)
    return body


def post_plan(client: APIClient, **overrides: Any) -> Any:
    return client.post("/api/plan", plan_body(**overrides), format="json")


def assert_error(response: Any, status: int, code: str) -> None:
    assert response.status_code == status, response.content
    assert set(response.json()) == {"error"}
    assert response.json()["error"]["code"] == code
    assert response.json()["error"]["message"]


# --- POST /api/plan ------------------------------------------------------------------------


def test_plan_happy_path_matches_the_schema(client: APIClient, container: Container) -> None:
    response = post_plan(client)

    assert response.status_code == 200
    payload = response.json()
    assert PlanResponseSerializer(data=payload).is_valid(), PlanResponseSerializer(
        data=payload
    ).errors
    assert payload["departure_utc"].endswith("Z")
    assert payload["recommended_route_id"] == "A"
    assert len(payload["routes"]) == 3


def test_plan_geometry_is_lon_lat_with_five_decimals(
    client: APIClient, container: Container
) -> None:
    route = post_plan(client).json()["routes"][0]

    lon, lat = route["geometry"][0]
    assert (lon, lat) == (round(DALLAS.lon, 5), round(DALLAS.lat, 5))
    assert all(len(str(v).split(".")[-1]) <= 5 for pair in route["geometry"] for v in pair)


def test_plan_checkpoint_shape(client: APIClient, container: Container) -> None:
    checkpoint = post_plan(client).json()["routes"][0]["checkpoints"][0]

    assert checkpoint["index"] == 0
    assert checkpoint["mile"] == 0
    assert checkpoint["tz"] == "America/Chicago"
    assert checkpoint["risk"] == {"level": "LOW", "drivers": [], "rule": None}
    assert checkpoint["data_missing"] is False
    assert set(checkpoint["weather"]) == {"wind_mph", "gust_mph", "rain_in_hr", "snow_in_hr"}


def test_scenario_weather_can_be_chosen(client: APIClient, container: Container) -> None:
    assert post_plan(client, scenario="calm").status_code == 200


@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        ({"load_lb": 0}, "load_lb"),
        ({"load_lb": 80_001}, "load_lb"),
        ({"interval_mi": 30}, "interval_mi"),
        ({"departure_local": "tomorrow"}, "departure_local"),
        ({"departure_local": "2026-12-28T08:00Z"}, "departure_local"),
        ({"origin": {"lat": 95, "lon": -96.8}}, "origin.lat"),
        ({"destination": None}, "destination"),
    ],
)
def test_plan_validation_errors_are_400(
    client: APIClient, container: Container, overrides: dict[str, Any], field: str
) -> None:
    response = post_plan(client, **overrides)

    assert_error(response, 400, "VALIDATION_ERROR")
    assert response.json()["error"]["message"].startswith(f"{field}:")


def test_same_origin_and_destination_is_400(client: APIClient, container: Container) -> None:
    response = post_plan(client, destination={"lat": DALLAS.lat, "lon": DALLAS.lon})

    assert_error(response, 400, "INVALID_REQUEST")


def test_unknown_scenario_is_400(client: APIClient, container: Container) -> None:
    assert_error(post_plan(client, scenario="hurricane"), 400, "UNKNOWN_SCENARIO")


def test_a_departure_beyond_the_forecast_is_422(client: APIClient, container: Container) -> None:
    far = (datetime.now(UTC) + timedelta(days=20)).strftime("%Y-%m-%dT%H:%M")

    assert_error(post_plan(client, departure_local=far), 422, "BEYOND_FORECAST")


def test_no_route_is_404(
    client: APIClient, container: Container, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_routing(container, FakeRoutingProvider(routes=[]), monkeypatch)

    assert_error(post_plan(client), 404, "NO_ROUTE")


def test_quota_exceeded_is_503(
    client: APIClient, container: Container, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_routing(container, QuotaRouting(routes=[]), monkeypatch)

    assert_error(post_plan(client), 503, "QUOTA_EXCEEDED")


def test_upstream_down_is_503(
    client: APIClient, container: Container, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_routing(container, BrokenRouting(routes=[]), monkeypatch)

    assert_error(post_plan(client), 503, "UPSTREAM_UNAVAILABLE")


def test_unexpected_errors_are_500_without_internals(
    client: APIClient, container: Container, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_routing(container, ExplodingRouting(routes=[]), monkeypatch)

    response = post_plan(client)

    assert_error(response, 500, "INTERNAL_ERROR")
    assert "secret" not in response.content.decode()


def test_plan_is_throttled_at_20_an_hour(client: APIClient, container: Container) -> None:
    body = plan_body(load_lb=-1)  # rejected cheaply, but still counted
    for _ in range(20):
        client.post("/api/plan", body, format="json")

    response = client.post("/api/plan", body, format="json")

    assert_error(response, 429, "THROTTLED")
    assert "Retry-After" in response
    assert response.json()["error"]["message"] == (
        "Too many requests from your network. Try again in 60 minutes."
    )


def test_wrong_method_is_405(client: APIClient, container: Container) -> None:
    assert_error(client.get("/api/plan"), 405, "METHOD_NOT_ALLOWED")


def test_large_responses_are_gzipped(client: APIClient, container: Container) -> None:
    response = client.post("/api/plan", plan_body(), format="json", HTTP_ACCEPT_ENCODING="gzip")

    assert response["Content-Encoding"] == "gzip"
    assert json.loads(gzip.decompress(response.content))["routes"]


# --- GET /api/heatmap/{plan_id} ----------------------------------------------------------


def test_heatmap_for_a_fresh_plan(client: APIClient, container: Container) -> None:
    plan_id = post_plan(client).json()["plan_id"]

    response = client.get(f"/api/heatmap/{plan_id}")

    assert response.status_code == 200
    payload = response.json()
    assert HeatmapResponseSerializer(data=payload).is_valid()
    assert payload["hours"] == 49
    assert len(payload["levels"]) == len(payload["points"])
    assert len(response.content) < 150_000


def test_identical_plans_are_answered_from_the_response_cache(
    client: APIClient, container: Container
) -> None:
    first = post_plan(client).json()
    routing_calls = len(container.routing.calls)  # type: ignore[attr-defined]
    weather_calls = len(container.live_weather.calls)  # type: ignore[attr-defined]

    second = post_plan(client).json()

    assert second == first
    assert len(container.routing.calls) == routing_calls  # type: ignore[attr-defined]
    assert len(container.live_weather.calls) == weather_calls  # type: ignore[attr-defined]


def test_different_inputs_are_not_confused(client: APIClient, container: Container) -> None:
    light = post_plan(client, load_lb=20_000).json()
    heavy = post_plan(client, load_lb=45_000).json()

    assert light["plan_id"] != heavy["plan_id"]


def test_heatmap_is_answered_from_the_response_cache(
    client: APIClient, container: Container
) -> None:
    plan_id = post_plan(client).json()["plan_id"]
    first = client.get(f"/api/heatmap/{plan_id}").json()
    weather_calls = len(container.live_weather.calls)  # type: ignore[attr-defined]

    assert client.get(f"/api/heatmap/{plan_id}").json() == first
    assert len(container.live_weather.calls) == weather_calls  # type: ignore[attr-defined]


def test_responses_are_computed_when_the_cache_is_down() -> None:
    class BrokenCache:
        def get(self, *args: Any, **kwargs: Any) -> None:
            raise ConnectionError("redis is down")

        def set(self, *args: Any, **kwargs: Any) -> None:
            raise ConnectionError("redis is down")

    data = cached_response(BrokenCache(), "key", lambda: {"ok": True})  # type: ignore[arg-type]

    assert data == {"ok": True}


@pytest.mark.parametrize("plan_id", ["0" * 32, "not-a-plan-id"])
def test_unknown_heatmap_is_404(client: APIClient, container: Container, plan_id: str) -> None:
    assert_error(client.get(f"/api/heatmap/{plan_id}"), 404, "PLAN_NOT_FOUND")


# --- GET /api/places/suggest -------------------------------------------------------------


def test_suggest_returns_label_lat_lon(client: APIClient, container: Container) -> None:
    response = client.get("/api/places/suggest", {"q": "dallas"})

    assert response.status_code == 200
    assert SuggestResponseSerializer(data=response.json()).is_valid()
    assert response.json()["results"][0] == {
        "label": "Dallas, TX, USA",
        "lat": DALLAS.lat,
        "lon": DALLAS.lon,
        "tz": "America/Chicago",
    }


def test_suggest_needs_a_query(client: APIClient, container: Container) -> None:
    assert_error(client.get("/api/places/suggest"), 400, "VALIDATION_ERROR")


def test_suggest_is_throttled_at_120_an_hour(client: APIClient, container: Container) -> None:
    for _ in range(120):
        client.get("/api/places/suggest", {"q": "d"})

    assert_error(client.get("/api/places/suggest", {"q": "d"}), 429, "THROTTLED")


# --- GET /api/scenarios and the schema ---------------------------------------------------


def test_scenarios_list(client: APIClient) -> None:
    response = client.get("/api/scenarios")

    assert response.status_code == 200
    assert [s["id"] for s in response.json()] == [
        "winter-storm-i80",
        "high-wind-plains",
        "texas-rain-band",
        "passing-storm",
        "calm",
    ]
    assert set(response.json()[0]) == {"id", "name", "description"}


def test_schema_documents_every_endpoint(client: APIClient) -> None:
    response = client.get("/api/schema/", HTTP_ACCEPT="application/json")

    paths = set(json.loads(response.content)["paths"])
    assert {"/api/plan", "/api/heatmap/{plan_id}", "/api/places/suggest", "/api/scenarios"} <= paths


def test_cors_allows_only_the_configured_origin(client: APIClient) -> None:
    allowed = client.get("/api/scenarios", HTTP_ORIGIN="http://localhost:5173")
    other = client.get("/api/scenarios", HTTP_ORIGIN="https://evil.example")

    assert allowed["Access-Control-Allow-Origin"] == "http://localhost:5173"
    assert "Access-Control-Allow-Origin" not in other


def test_unknown_url_is_404(client: APIClient) -> None:
    assert client.get("/api/nope").status_code == 404


def test_interactive_api_docs_render(client: APIClient) -> None:
    response = client.get("/api/docs/")

    assert response.status_code == 200
    assert "swagger-ui" in response.content.decode()
    assert "/api/schema/" in response.content.decode()
