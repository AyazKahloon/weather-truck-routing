"""AutocompleteUseCase: place suggestions for the trip form, each with its timezone so the
form can label the departure in origin local time (D9) before anything is planned."""

from truckroute.application.dto import PlaceResult
from truckroute.domain.ports import GeocodingProvider, TimezoneLookup

MIN_QUERY_CHARS = 2


class AutocompleteUseCase:
    def __init__(self, *, geocoding: GeocodingProvider, timezones: TimezoneLookup) -> None:
        self._geocoding = geocoding
        self._timezones = timezones

    async def execute(self, query: str) -> list[PlaceResult]:
        """Queries shorter than two characters match too much to be useful, and each call
        counts against the daily geocoding cap, so they are answered with nothing."""
        if len(query.strip()) < MIN_QUERY_CHARS:
            return []
        return [
            PlaceResult(label=s.label, position=s.position, tz=self._timezones.tz_for(s.position))
            for s in await self._geocoding.suggest(query)
        ]
