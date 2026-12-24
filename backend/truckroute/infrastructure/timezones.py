"""Offline lat/lon → IANA timezone (D9, D10), backed by one shared TimezoneFinder."""

import logging
from functools import cache

from timezonefinder import TimezoneFinder

from truckroute.domain.models import LatLon

logger = logging.getLogger(__name__)

FALLBACK_TZ = "UTC"


@cache
def _finder() -> TimezoneFinder:
    """Loading the timezone polygons takes a moment, so it happens once per process."""
    return TimezoneFinder()


class TimezoneFinderLookup:
    def tz_for(self, point: LatLon) -> str:
        name = _finder().timezone_at(lng=point.lon, lat=point.lat)
        if name is None:
            logger.warning("no timezone for %s; using %s", point, FALLBACK_TZ)
            return FALLBACK_TZ
        return str(name)
