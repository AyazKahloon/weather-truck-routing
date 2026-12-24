"""Phase 1 spike: confirm the Open-Meteo multi-location forecast shape and units.

Run from backend/:  uv run python scripts/spike_openmeteo.py [--save-fixtures]

No API key needed.
"""

import argparse
import datetime as dt
import json
from pathlib import Path
from typing import Any

import httpx

BACKEND_DIR = Path(__file__).resolve().parent.parent
FIXTURES_DIR = BACKEND_DIR / "tests" / "fixtures"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
TIMEOUT_S = 30.0
WINDOW_HOURS = 48
MAX_FORECAST_DAYS = 16

# Dallas, Oklahoma City, Denver
POINTS = [(32.78, -96.80), (35.47, -97.52), (39.74, -104.99)]

BASE_PARAMS = {
    "hourly": "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall",
    "wind_speed_unit": "mph",
    "precipitation_unit": "inch",
    "timeformat": "unixtime",
    "timezone": "GMT",
}


def location_params(points: list[tuple[float, float]]) -> dict[str, str]:
    return {
        "latitude": ",".join(f"{lat}" for lat, _ in points),
        "longitude": ",".join(f"{lon}" for _, lon in points),
    }


def hour_window(start: dt.datetime, hours: int) -> dict[str, str]:
    end = start + dt.timedelta(hours=hours)
    return {
        "start_hour": start.strftime("%Y-%m-%dT%H:%M"),
        "end_hour": end.strftime("%Y-%m-%dT%H:%M"),
    }


def utc(timestamp: int) -> str:
    return dt.datetime.fromtimestamp(timestamp, dt.UTC).isoformat()


def describe(payload: list[dict[str, Any]]) -> None:
    print(f"response is a {type(payload).__name__} of {len(payload)} locations")
    first = payload[0]
    print(f"units: {first['hourly_units']}")
    for location in payload:
        hourly = location["hourly"]
        nulls = {name: sum(v is None for v in values) for name, values in hourly.items()}
        print(
            f"  ({location['latitude']:.3f}, {location['longitude']:.3f}): "
            f"{len(hourly['time'])} hours {utc(hourly['time'][0])} .. {utc(hourly['time'][-1])}, "
            f"nulls {nulls}"
        )


def check_limits(client: httpx.Client, start: dt.datetime) -> None:
    single = client.get(FORECAST_URL, params={**BASE_PARAMS, **location_params(POINTS[:1])})
    print(f"single location -> {type(single.json()).__name__} (not a list)")
    too_many_days = {**BASE_PARAMS, **location_params(POINTS[:1])}
    too_many_days["forecast_days"] = str(MAX_FORECAST_DAYS + 1)
    rejected = client.get(FORECAST_URL, params=too_many_days)
    print(f"forecast_days={MAX_FORECAST_DAYS + 1} -> HTTP {rejected.status_code} {rejected.text}")
    far_start = start + dt.timedelta(days=MAX_FORECAST_DAYS + 2)
    far = {**BASE_PARAMS, **location_params(POINTS[:1]), **hour_window(far_start, 1)}
    response = client.get(FORECAST_URL, params=far)
    print(f"beyond horizon -> HTTP {response.status_code} {response.text}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save-fixtures", action="store_true")
    args = parser.parse_args()
    start = dt.datetime.now(dt.UTC).replace(minute=0, second=0, microsecond=0)
    client = httpx.Client(timeout=TIMEOUT_S)

    params = {**BASE_PARAMS, **location_params(POINTS), **hour_window(start, WINDOW_HOURS)}
    response = client.get(FORECAST_URL, params=params)
    print(f"== multi-location window request: HTTP {response.status_code}")
    payload: list[dict[str, Any]] = response.json()
    describe(payload)
    check_limits(client, start)

    if args.save_fixtures:
        path = FIXTURES_DIR / "openmeteo_multi.json"
        path.write_text(json.dumps(payload, indent=1) + "\n", encoding="utf-8")
        print(f"saved tests/fixtures/{path.name}")


if __name__ == "__main__":
    main()
