"""Phase 1 spike: confirm the Stadia Maps routing and autocomplete API shapes.

Run from backend/:  uv run python scripts/spike_stadia.py [--save-fixtures]

Reads STADIA_MAPS_API_KEY from backend/.env. The key is sent as a query parameter and is
never printed: request URLs are not logged and errors only show status codes and bodies.
"""

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

import environ
import httpx
import polyline

BACKEND_DIR = Path(__file__).resolve().parent.parent
FIXTURES_DIR = BACKEND_DIR / "tests" / "fixtures"
ROUTE_URL = "https://api.stadiamaps.com/route/v1"
AUTOCOMPLETE_URL = "https://api.stadiamaps.com/geocoding/v1/autocomplete"
TIMEOUT_S = 60.0
POLYLINE_PRECISION = 6
LB_TO_TONNES = 0.00045359237
GROSS_WEIGHT_LB = 35_000 + 42_000

DALLAS = {"lat": 32.7767, "lon": -96.797}
DENVER = {"lat": 39.7392, "lon": -104.9903}
LOS_ANGELES = {"lat": 34.0522, "lon": -118.2437}
NEW_YORK = {"lat": 40.7128, "lon": -74.006}
OKLAHOMA_CITY = {"lat": 35.4676, "lon": -97.5164}
HONOLULU = {"lat": 21.3069, "lon": -157.8583}

# Free-text fields that bloat fixtures without affecting anything we parse.
VERBOSE_MANEUVER_FIELDS = (
    "verbal_succinct_transition_instruction",
    "verbal_pre_transition_instruction",
    "verbal_post_transition_instruction",
    "verbal_transition_alert_instruction",
    "verbal_multi_cue",
)


def load_api_key() -> str:
    env = environ.Env()
    environ.Env.read_env(BACKEND_DIR / ".env", parse_comments=True)
    key: str = env("STADIA_MAPS_API_KEY", default="")
    if not key:
        sys.exit("STADIA_MAPS_API_KEY is not set in backend/.env")
    return key


def route_body(locations: list[dict[str, Any]], alternates: int) -> dict[str, Any]:
    body: dict[str, Any] = {
        "locations": locations,
        "costing": "truck",
        "costing_options": {
            "truck": {"weight": round(GROSS_WEIGHT_LB * LB_TO_TONNES, 1), "use_ferry": 0}
        },
        "units": "miles",
        "date_time": {"type": 1, "value": "2026-12-28T08:00"},
    }
    if alternates:
        body["alternates"] = alternates
    return body


def post_route(client: httpx.Client, body: dict[str, Any]) -> tuple[int, dict[str, Any], float]:
    started = time.perf_counter()
    response = client.post(ROUTE_URL, json=body)
    return response.status_code, response.json(), time.perf_counter() - started


def all_trips(payload: dict[str, Any]) -> list[dict[str, Any]]:
    return [payload["trip"], *(alt["trip"] for alt in payload.get("alternates", []))]


def describe_route(name: str, status: int, payload: dict[str, Any], seconds: float) -> None:
    print(f"\n== {name}: HTTP {status} in {seconds:.1f}s")
    if status != 200:
        print(json.dumps(payload)[:400])
        return
    trips = all_trips(payload)
    print(f"routes returned: {len(trips)} (primary + {len(trips) - 1} alternates)")
    for index, trip in enumerate(trips):
        summary = trip["summary"]
        maneuvers = [m for leg in trip["legs"] for m in leg["maneuvers"]]
        print(
            f"  route {index}: {summary['length']:.1f} mi, {summary['time'] / 3600:.2f} h, "
            f"{len(trip['legs'])} leg(s), {len(maneuvers)} maneuvers"
        )
    print(f"  warnings: {payload['trip'].get('warnings')}")
    first = payload["trip"]["legs"][0]["maneuvers"][0]
    print(f"  first maneuver fields: {sorted(first)}")


def check_polyline(payload: dict[str, Any]) -> None:
    leg = payload["trip"]["legs"][0]
    points = polyline.decode(leg["shape"], POLYLINE_PRECISION)
    last_index = leg["maneuvers"][-1]["end_shape_index"]
    print(f"  decoded {len(points)} points; first {points[0]}, last {points[-1]}")
    print(f"  last maneuver end_shape_index = {last_index} (expected {len(points) - 1})")


def trim_route(payload: dict[str, Any]) -> dict[str, Any]:
    for trip in all_trips(payload):
        for leg in trip["legs"]:
            for maneuver in leg["maneuvers"]:
                for field in VERBOSE_MANEUVER_FIELDS:
                    maneuver.pop(field, None)
    return payload


def autocomplete(client: httpx.Client, text: str) -> dict[str, Any]:
    response = client.get(
        AUTOCOMPLETE_URL, params={"text": text, "boundary.country": "USA", "size": 5}
    )
    print(f"\n== autocomplete {text!r}: HTTP {response.status_code}")
    payload: dict[str, Any] = response.json()
    for feature in payload["features"][:3]:
        lon, lat = feature["geometry"]["coordinates"]
        print(f"  {feature['properties']['label']}  ({lat:.4f}, {lon:.4f})")
    return payload


def save_fixture(name: str, payload: dict[str, Any], key: str) -> None:
    text = json.dumps(payload, indent=1)
    if key in text:
        sys.exit(f"Refusing to save {name}: it contains the API key")
    (FIXTURES_DIR / name).write_text(text + "\n", encoding="utf-8")
    print(f"  saved tests/fixtures/{name} ({len(text) // 1024} KB)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save-fixtures", action="store_true")
    args = parser.parse_args()
    key = load_api_key()
    client = httpx.Client(params={"api_key": key}, timeout=TIMEOUT_S)

    status, dallas_denver, seconds = post_route(client, route_body([DALLAS, DENVER], 2))
    describe_route("Dallas -> Denver (truck, alternates=2)", status, dallas_denver, seconds)
    check_polyline(dallas_denver)

    status, la_ny, seconds = post_route(client, route_body([LOS_ANGELES, NEW_YORK], 2))
    describe_route("Los Angeles -> New York (truck, alternates=2)", status, la_ny, seconds)

    via_locations = [DALLAS, {**OKLAHOMA_CITY, "type": "through"}, DENVER]
    status, via, seconds = post_route(client, route_body(via_locations, 0))
    describe_route("Dallas -> (through OKC) -> Denver", status, via, seconds)

    status, no_route, seconds = post_route(client, route_body([DALLAS, HONOLULU], 0))
    describe_route("Dallas -> Honolulu (expected error)", status, no_route, seconds)

    suggestions = autocomplete(client, "dallas")

    if args.save_fixtures:
        print("\n== saving fixtures")
        save_fixture("stadia_route_dallas_denver.json", trim_route(dallas_denver), key)
        save_fixture("stadia_route_via.json", trim_route(via), key)
        save_fixture("stadia_route_error.json", no_route, key)
        save_fixture("stadia_autocomplete.json", suggestions, key)


if __name__ == "__main__":
    main()
