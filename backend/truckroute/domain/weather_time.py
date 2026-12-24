"""Which forecast hour describes the truck's arrival (Spec §7.5, D8, D13)."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from truckroute.domain.constants import FORECAST_DAYS
from truckroute.domain.errors import BeyondForecastHorizon, InvalidTimestamp

ONE_HOUR = timedelta(hours=1)


def _require_utc(moment: datetime, name: str) -> datetime:
    if moment.utcoffset() != timedelta(0):
        raise InvalidTimestamp(f"{name} must be a timezone-aware UTC datetime, got {moment!r}")
    return moment.astimezone(UTC)


def forecast_hour_for(eta_utc: datetime) -> datetime:
    """The ETA rounded up to the hour (D8). Open-Meteo's value at hour T covers T-1h to T, so
    the record for the hour the truck is driving through is the next full hour; an ETA exactly
    on the hour maps to itself."""
    eta = _require_utc(eta_utc, "eta_utc")
    hour = eta.replace(minute=0, second=0, microsecond=0)
    return hour if hour == eta else hour + ONE_HOUR


@dataclass(frozen=True, slots=True)
class ForecastWindow:
    """The hourly records a provider returned, first to last inclusive."""

    first_hour: datetime
    last_hour: datetime

    def __post_init__(self) -> None:
        for name in ("first_hour", "last_hour"):
            moment = _require_utc(getattr(self, name), name)
            if moment != moment.replace(minute=0, second=0, microsecond=0):
                raise InvalidTimestamp(f"{name} must fall exactly on the hour, got {moment}")
        if self.last_hour < self.first_hour:
            raise InvalidTimestamp("a forecast window cannot end before it starts")

    @property
    def hours(self) -> int:
        return int((self.last_hour - self.first_hour) / ONE_HOUR) + 1

    def hour_for(self, eta_utc: datetime) -> datetime:
        """The forecast hour for an ETA, refusing to guess beyond the forecast (D13)."""
        hour = forecast_hour_for(eta_utc)
        if not (self.first_hour <= hour <= self.last_hour):
            raise BeyondForecastHorizon(
                f"no forecast for {hour.isoformat()}: available {self.first_hour.isoformat()} "
                f"to {self.last_hour.isoformat()}"
            )
        return hour


def forecast_window_for(etas_utc: Sequence[datetime]) -> ForecastWindow:
    """The smallest window of hourly records that covers every ETA."""
    if not etas_utc:
        raise InvalidTimestamp("at least one ETA is needed to size a forecast window")
    return ForecastWindow(
        first_hour=forecast_hour_for(min(etas_utc)), last_hour=forecast_hour_for(max(etas_utc))
    )


def last_forecast_hour(now_utc: datetime) -> datetime:
    """The last hour the forecast provider can serve: the end of the 16th UTC day counting
    today (Open-Meteo's limit, verified in Phase 1). Lets a request fail fast and lets the
    heatmap shorten its time axis instead of asking for hours that do not exist."""
    today = _require_utc(now_utc, "now_utc").replace(hour=0, minute=0, second=0, microsecond=0)
    return today + timedelta(days=FORECAST_DAYS) - ONE_HOUR
