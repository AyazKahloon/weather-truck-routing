"""Every error leaves the API as {"error": {"code", "message"}} (Spec §9).

400 validation, 404 no route / unknown plan, 422 domain rule, 503 upstream or quota. Messages
of domain errors are written for the driver; unexpected errors are logged and stay generic.
"""

import logging
from typing import Any

from rest_framework import status
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler

from truckroute.domain.errors import (
    BeyondForecastHorizon,
    DomainError,
    InvalidTripRequest,
    NoRouteFound,
    PlanNotFound,
    QuotaExceeded,
    UnknownScenario,
    UpstreamUnavailable,
)

logger = logging.getLogger(__name__)

DOMAIN_ERRORS: dict[type[DomainError], tuple[int, str]] = {
    InvalidTripRequest: (status.HTTP_400_BAD_REQUEST, "INVALID_REQUEST"),
    UnknownScenario: (status.HTTP_400_BAD_REQUEST, "UNKNOWN_SCENARIO"),
    NoRouteFound: (status.HTTP_404_NOT_FOUND, "NO_ROUTE"),
    PlanNotFound: (status.HTTP_404_NOT_FOUND, "PLAN_NOT_FOUND"),
    BeyondForecastHorizon: (status.HTTP_422_UNPROCESSABLE_ENTITY, "BEYOND_FORECAST"),
    QuotaExceeded: (status.HTTP_503_SERVICE_UNAVAILABLE, "QUOTA_EXCEEDED"),
    UpstreamUnavailable: (status.HTTP_503_SERVICE_UNAVAILABLE, "UPSTREAM_UNAVAILABLE"),
}
OTHER_DOMAIN_ERROR = (status.HTTP_422_UNPROCESSABLE_ENTITY, "DOMAIN_RULE")


def error_response(http_status: int, code: str, message: str) -> Response:
    return Response({"error": {"code": code, "message": message}}, status=http_status)


def api_exception_handler(exc: Exception, context: dict[str, Any]) -> Response:
    if isinstance(exc, DomainError):
        http_status, code = next(
            (mapped for kind, mapped in DOMAIN_ERRORS.items() if isinstance(exc, kind)),
            OTHER_DOMAIN_ERROR,
        )
        return error_response(http_status, code, str(exc))
    response = exception_handler(exc, context)
    if response is None:
        logger.exception("unexpected error", exc_info=exc)
        return error_response(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "INTERNAL_ERROR",
            "Something went wrong on our side. Please try again.",
        )
    if isinstance(exc, ValidationError):
        return error_response(response.status_code, "VALIDATION_ERROR", _first_problem(exc.detail))
    code = exc.default_code if isinstance(exc, APIException) else "not_found"  # Django's Http404
    detail = (
        response.data.get("detail", "Request failed.") if isinstance(response.data, dict) else ""
    )
    error = error_response(response.status_code, str(code).upper(), str(detail))
    for header in ("Retry-After", "Allow"):
        if header in response:
            error[header] = response[header]
    return error


def _first_problem(detail: Any, path: str = "") -> str:
    """The first field error as "origin.lat: Ensure this value...", enough for a form."""
    if isinstance(detail, dict):
        field, value = next(iter(detail.items()))
        prefix = field if field == "non_field_errors" else f"{path}{field}"
        return _first_problem(value, f"{prefix}.")
    if isinstance(detail, list) and detail:
        return _first_problem(detail[0], path)
    return f"{path.rstrip('.')}: {detail}" if path else str(detail)
