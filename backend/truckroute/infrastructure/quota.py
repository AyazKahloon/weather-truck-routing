"""Daily caps on paid API calls (Spec §8.2), counted in the shared cache (Redis in production).

The free Stadia plan never auto-bills, but running out of credits would break the demo for
everyone, so each service gets a per-day budget well inside the monthly allowance.
"""

import logging
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

from django.core.cache.backends.base import BaseCache

from truckroute.domain.errors import QuotaExceeded

logger = logging.getLogger(__name__)

COUNTER_TTL = timedelta(days=2)


def _today_utc() -> date:
    return datetime.now(UTC).date()


class DailyQuota:
    def __init__(
        self,
        cache: BaseCache,
        name: str,
        daily_cap: int,
        today: Callable[[], date] = _today_utc,
    ) -> None:
        self._cache = cache
        self._name = name
        self._daily_cap = daily_cap
        self._today = today

    async def consume(self) -> None:
        """Count one call, refusing it once today's cap is reached. If the cache itself fails
        the call is allowed: a counter outage must not take the whole app down."""
        key = f"{self._name}:calls:{self._today().isoformat()}"
        try:
            await self._cache.aadd(key, 0, timeout=int(COUNTER_TTL.total_seconds()))
            count = await self._cache.aincr(key)
        except Exception:
            logger.exception("quota counter %s unavailable; allowing the call", self._name)
            return
        if count > self._daily_cap:
            raise QuotaExceeded(
                f"The daily limit for {self._name} requests has been reached. "
                "Please try again tomorrow."
            )
