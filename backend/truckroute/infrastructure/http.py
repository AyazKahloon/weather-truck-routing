"""Shared HTTP behaviour for every external API: timeouts, one retry, a named User-Agent.

URLs are never logged: Stadia's API key travels as a query parameter.
"""

import asyncio
import logging
from collections.abc import Callable, Mapping
from typing import Any

import httpx

from truckroute.domain.errors import UpstreamUnavailable

logger = logging.getLogger(__name__)

USER_AGENT = "weather-truck-routing/0.1"
TIMEOUT_S = 10.0
RETRIES = 1
BACKOFF_S = 0.5
FIRST_SERVER_ERROR = 500

ClientFactory = Callable[[], httpx.AsyncClient]


def client_factory(params: Mapping[str, str] | None = None) -> ClientFactory:
    """A new client per provider call. Django may run each async view in its own event loop
    (e.g. under the dev server), and a pooled client must not outlive the loop it was made in."""

    def build() -> httpx.AsyncClient:
        return httpx.AsyncClient(
            timeout=TIMEOUT_S, headers={"User-Agent": USER_AGENT}, params=dict(params or {})
        )

    return build


async def send(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    *,
    service: str,
    params: Mapping[str, str] | None = None,
    json: Any = None,
    backoff_s: float = BACKOFF_S,
) -> httpx.Response:
    """Send once, retrying once on timeouts, network errors and 5xx. Other responses (including
    4xx) are returned for the adapter to interpret, because their meaning is API-specific."""
    for attempt in range(RETRIES + 1):
        try:
            response = await client.request(method, url, params=params, json=json)
        except httpx.TransportError as error:
            failure = f"{type(error).__name__}"
        else:
            if response.status_code < FIRST_SERVER_ERROR:
                return response
            failure = f"HTTP {response.status_code}"
        logger.warning("%s request failed (attempt %d): %s", service, attempt + 1, failure)
        if attempt < RETRIES:
            await asyncio.sleep(backoff_s * 2**attempt)
    raise UpstreamUnavailable(f"{service} is unavailable ({failure}); please try again shortly")
