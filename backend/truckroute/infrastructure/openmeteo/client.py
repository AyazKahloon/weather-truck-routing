"""Hourly forecasts from Open-Meteo, batched and chunked (Spec §8.3)."""

import asyncio
import logging
from collections.abc import Sequence
from datetime import datetime, timedelta

import httpx

from truckroute.domain.errors import BeyondForecastHorizon, UpstreamUnavailable
from truckroute.domain.models import HourlySeries, LatLon
from truckroute.infrastructure.http import BACKOFF_S, ClientFactory, send
from truckroute.infrastructure.openmeteo.mappers import HOURLY_VARIABLES, series_by_point

logger = logging.getLogger(__name__)

SERVICE = "Open-Meteo"
CHUNK_SIZE = 50
MAX_CONCURRENT_REQUESTS = 4
HOUR_FORMAT = "%Y-%m-%dT%H:%M"
COORD_FORMAT = "{:.4f}"
HTTP_OK = 200
HTTP_BAD_REQUEST = 400
HTTP_TOO_MANY_REQUESTS = 429
OUT_OF_RANGE_MARKER = "out of allowed range"

FIXED_PARAMS = {
    "hourly": ",".join(HOURLY_VARIABLES),
    "wind_speed_unit": "mph",
    "precipitation_unit": "inch",
    "timeformat": "unixtime",
    "timezone": "GMT",
}


class OpenMeteoWeatherProvider:
    def __init__(
        self,
        *,
        base_url: str,
        client_factory: ClientFactory,
        chunk_size: int = CHUNK_SIZE,
        max_concurrency: int = MAX_CONCURRENT_REQUESTS,
        backoff_s: float = BACKOFF_S,
    ) -> None:
        self._url = f"{base_url.rstrip('/')}/forecast"
        self._client_factory = client_factory
        self._chunk_size = chunk_size
        self._max_concurrency = max_concurrency
        self._backoff_s = backoff_s

    async def hourly(
        self, points: Sequence[LatLon], start_utc: datetime, hours: int
    ) -> dict[LatLon, HourlySeries]:
        """Exactly the hours needed (start_hour/end_hour are inclusive), at most 50 locations
        per request and 4 requests in flight, to stay well inside the free-tier rate limits."""
        unique = list(dict.fromkeys(points))
        if not unique:
            return {}
        chunks = [unique[i : i + self._chunk_size] for i in range(0, len(unique), self._chunk_size)]
        window = {
            "start_hour": start_utc.strftime(HOUR_FORMAT),
            "end_hour": (start_utc + timedelta(hours=hours - 1)).strftime(HOUR_FORMAT),
        }
        limiter = asyncio.Semaphore(self._max_concurrency)
        async with self._client_factory() as client:
            results = await asyncio.gather(
                *(self._fetch(client, limiter, chunk, window) for chunk in chunks),
                return_exceptions=True,
            )
        merged: dict[LatLon, HourlySeries] = {}
        for result in results:
            if isinstance(result, BaseException):
                raise result
            merged.update(result)
        return merged

    async def _fetch(
        self,
        client: httpx.AsyncClient,
        limiter: asyncio.Semaphore,
        chunk: list[LatLon],
        window: dict[str, str],
    ) -> dict[LatLon, HourlySeries]:
        params = {
            **FIXED_PARAMS,
            **window,
            "latitude": ",".join(COORD_FORMAT.format(p.lat) for p in chunk),
            "longitude": ",".join(COORD_FORMAT.format(p.lon) for p in chunk),
        }
        async with limiter:
            response = await send(
                client, "GET", self._url, service=SERVICE, params=params, backoff_s=self._backoff_s
            )
        if response.status_code == HTTP_BAD_REQUEST and OUT_OF_RANGE_MARKER in response.text:
            raise BeyondForecastHorizon(
                "This trip goes beyond the available weather forecast (about 16 days ahead). "
                "Choose an earlier departure."
            )
        if response.status_code == HTTP_TOO_MANY_REQUESTS:
            # The free tier counts every location as one call, with per-minute, per-hour and
            # per-day limits. Retrying at once would only add to the count.
            logger.warning("%s rate limit: %s", SERVICE, response.text[:200])
            raise UpstreamUnavailable(
                "The weather service is busy right now (free-tier rate limit). "
                "Please try again in a minute."
            )
        if response.status_code != HTTP_OK:
            logger.error(
                "%s answered HTTP %d: %s", SERVICE, response.status_code, response.text[:200]
            )
            raise UpstreamUnavailable(
                "The weather service is unavailable; please try again shortly"
            )
        return series_by_point(response.json(), chunk)
