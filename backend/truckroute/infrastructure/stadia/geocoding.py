"""Place autocomplete from Stadia Maps (Spec §8.2). v1 is used: v2 returns no coordinates."""

import logging
import re

from truckroute.domain.errors import UpstreamUnavailable
from truckroute.domain.models import PlaceSuggestion
from truckroute.infrastructure.http import BACKOFF_S, ClientFactory, send
from truckroute.infrastructure.quota import DailyQuota
from truckroute.infrastructure.stadia.mappers import suggestions_from_response

logger = logging.getLogger(__name__)

AUTOCOMPLETE_URL = "https://api.stadiamaps.com/geocoding/v1/autocomplete"
SERVICE = "Stadia autocomplete"
MIN_QUERY_CHARS = 2
MAX_QUERY_CHARS = 100
MAX_SUGGESTIONS = 5
HTTP_OK = 200
WHITESPACE = re.compile(r"\s+")


def normalize_query(query: str) -> str:
    """Case- and spacing-insensitive form, shared by the provider and its cache key."""
    return WHITESPACE.sub(" ", query).strip().lower()[:MAX_QUERY_CHARS]


class StadiaGeocodingProvider:
    def __init__(
        self, *, client_factory: ClientFactory, quota: DailyQuota, backoff_s: float = BACKOFF_S
    ) -> None:
        self._client_factory = client_factory
        self._quota = quota
        self._backoff_s = backoff_s

    async def suggest(self, query: str) -> list[PlaceSuggestion]:
        text = normalize_query(query)
        if len(text) < MIN_QUERY_CHARS:
            return []
        await self._quota.consume()
        params = {"text": text, "boundary.country": "USA", "size": str(MAX_SUGGESTIONS)}
        async with self._client_factory() as client:
            response = await send(
                client,
                "GET",
                AUTOCOMPLETE_URL,
                service=SERVICE,
                params=params,
                backoff_s=self._backoff_s,
            )
        if response.status_code != HTTP_OK:
            logger.error("%s answered HTTP %d", SERVICE, response.status_code)
            raise UpstreamUnavailable("Place search is unavailable; please try again shortly")
        return suggestions_from_response(response.json())
