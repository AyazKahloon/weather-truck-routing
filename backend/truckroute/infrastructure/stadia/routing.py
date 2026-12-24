"""Truck routes from the Stadia Maps Valhalla API (Spec §8.2, verified in Phase 1)."""

import logging
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from truckroute.domain.errors import UpstreamUnavailable
from truckroute.domain.models import LatLon, RawRoute
from truckroute.domain.ports import TimezoneLookup
from truckroute.infrastructure.http import BACKOFF_S, ClientFactory, send
from truckroute.infrastructure.quota import DailyQuota
from truckroute.infrastructure.stadia.mappers import is_valhalla_error, routes_from_response

logger = logging.getLogger(__name__)

ROUTE_URL = "https://api.stadiamaps.com/route/v1"
SERVICE = "Stadia routing"
LB_TO_TONNES = 0.00045359237
MAX_GROSS_WEIGHT_LB = 80_000  # US federal gross vehicle weight limit (D17)
WEIGHT_DECIMALS = 2
DEPART_AT = 1
LOCAL_TIME_FORMAT = "%Y-%m-%dT%H:%M"
HTTP_OK = 200
HTTP_BAD_REQUEST = 400


def gross_weight_tonnes(load_lb: float, empty_truck_lb: float) -> float:
    """Valhalla's truck weight is the whole vehicle, in metric tonnes (D17)."""
    gross_lb = min(empty_truck_lb + load_lb, MAX_GROSS_WEIGHT_LB)
    return round(gross_lb * LB_TO_TONNES, WEIGHT_DECIMALS)


class StadiaRoutingProvider:
    def __init__(
        self,
        *,
        client_factory: ClientFactory,
        timezones: TimezoneLookup,
        quota: DailyQuota,
        empty_truck_lb: float,
        backoff_s: float = BACKOFF_S,
    ) -> None:
        self._client_factory = client_factory
        self._timezones = timezones
        self._quota = quota
        self._empty_truck_lb = empty_truck_lb
        self._backoff_s = backoff_s

    async def get_routes(
        self,
        origin: LatLon,
        destination: LatLon,
        departure_utc: datetime,
        load_lb: float,
        via: LatLon | None = None,
        alternatives: int = 0,
    ) -> list[RawRoute]:
        body = self.request_body(origin, destination, departure_utc, load_lb, via, alternatives)
        await self._quota.consume()
        async with self._client_factory() as client:
            response = await send(
                client, "POST", ROUTE_URL, service=SERVICE, json=body, backoff_s=self._backoff_s
            )
        payload = _json_or_none(response)
        no_route = response.status_code == HTTP_BAD_REQUEST and is_valhalla_error(payload)
        if not (response.status_code == HTTP_OK or no_route) or not isinstance(payload, dict):
            logger.error("%s answered HTTP %d", SERVICE, response.status_code)
            raise UpstreamUnavailable(
                "The routing service is unavailable; please try again shortly"
            )
        return routes_from_response(payload)

    def request_body(
        self,
        origin: LatLon,
        destination: LatLon,
        departure_utc: datetime,
        load_lb: float,
        via: LatLon | None,
        alternatives: int,
    ) -> dict[str, Any]:
        """Valhalla only offers alternates between two locations, so a via request has none."""
        locations: list[dict[str, Any]] = [_location(origin)]
        if via is not None:
            locations.append({**_location(via), "type": "through"})
        locations.append(_location(destination))
        local_departure = departure_utc.astimezone(ZoneInfo(self._timezones.tz_for(origin)))
        body: dict[str, Any] = {
            "locations": locations,
            "costing": "truck",
            "costing_options": {
                "truck": {
                    "weight": gross_weight_tonnes(load_lb, self._empty_truck_lb),
                    "use_ferry": 0,
                }
            },
            "units": "miles",
            "date_time": {"type": DEPART_AT, "value": local_departure.strftime(LOCAL_TIME_FORMAT)},
        }
        if via is None and alternatives > 0:
            body["alternates"] = alternatives
        return body


def _location(point: LatLon) -> dict[str, float]:
    return {"lat": point.lat, "lon": point.lon}


def _json_or_none(response: httpx.Response) -> Any:
    try:
        return response.json()
    except ValueError:
        return None
