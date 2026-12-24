"""Domain exceptions. The API layer maps each one to an HTTP status and error code."""


class DomainError(Exception):
    """Base class for every rule violation the domain can detect."""


class InvalidWeatherValue(DomainError):
    """A weather reading is missing, negative or not finite; adapters must clean data first."""


class InvalidLoadWeight(DomainError):
    """The load weight is negative or not finite."""


class InvalidCoordinate(DomainError):
    """A latitude or longitude is outside the valid range."""


class InvalidGeometry(DomainError):
    """A polyline or route shape is empty, degenerate or inconsistent with its distances."""


class InvalidTimestamp(DomainError):
    """A datetime is naive, not UTC, or not aligned to the hour where an hour is required."""


class InvalidCheckpoints(DomainError):
    """Checkpoints or segments do not form a valid series along a route."""


class InvalidRouteSet(DomainError):
    """The routes handed to the ranking are empty or have duplicate ids."""


class BeyondForecastHorizon(DomainError):
    """A checkpoint ETA falls outside the forecast the weather provider can give (D13)."""


class NoRouteFound(DomainError):
    """The routing provider could not find a truck route between the given points."""


class InvalidTripRequest(DomainError):
    """The request is well-formed but not a trip we can plan (same place, outside the US...)."""


class PlanNotFound(DomainError):
    """The plan id is unknown or its cached plan has expired."""


class UnknownScenario(DomainError):
    """The requested simulated-weather scenario does not exist."""


class UpstreamUnavailable(DomainError):
    """An external provider failed, timed out or answered in an unexpected way."""


class QuotaExceeded(DomainError):
    """The daily cap on calls to a paid external API has been reached."""
