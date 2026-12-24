"""AutocompleteUseCase: place suggestions for the trip form."""

from truckroute.domain.models import PlaceSuggestion
from truckroute.domain.ports import GeocodingProvider

MIN_QUERY_CHARS = 2


class AutocompleteUseCase:
    def __init__(self, *, geocoding: GeocodingProvider) -> None:
        self._geocoding = geocoding

    async def execute(self, query: str) -> list[PlaceSuggestion]:
        """Queries shorter than two characters match too much to be useful, and each call
        counts against the daily geocoding cap, so they are answered with nothing."""
        if len(query.strip()) < MIN_QUERY_CHARS:
            return []
        return await self._geocoding.suggest(query)
