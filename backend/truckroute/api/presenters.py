"""Use-case results → the JSON of Spec §9: GeoJSON [lon, lat] order, 5-decimal coordinates,
UTC timestamps with a Z suffix, and miles rounded for display (ranking already happened)."""

from collections.abc import Iterable
from datetime import datetime
from typing import Any

from truckroute.application.dto import (
    CheckpointPlan,
    HeatmapResult,
    PlaceResult,
    PlanResult,
    RoutePlan,
)
from truckroute.domain import constants as c
from truckroute.domain.departure_advisor import DepartureAdvice
from truckroute.domain.models import LatLon, RouteSummary

MILES_DECIMALS = 1
WEATHER_DECIMALS = 2
HEATMAP_COORD_DECIMALS = 2
UTC_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


def utc(moment: datetime) -> str:
    return moment.strftime(UTC_FORMAT)


def lon_lat(point: LatLon, decimals: int = c.COORDINATE_DECIMALS) -> list[float]:
    return [round(point.lon, decimals), round(point.lat, decimals)]


def _optional(value: float | None) -> float | None:
    return None if value is None else round(value, WEATHER_DECIMALS)


def suggestions(results: Iterable[PlaceResult]) -> dict[str, Any]:
    return {
        "results": [
            {
                "label": s.label,
                "lat": round(s.position.lat, c.COORDINATE_DECIMALS),
                "lon": round(s.position.lon, c.COORDINATE_DECIMALS),
                "tz": s.tz,
            }
            for s in results
        ]
    }


def plan(result: PlanResult) -> dict[str, Any]:
    return {
        "plan_id": result.plan_id,
        "departure_utc": utc(result.departure_utc),
        "recommended_route_id": result.recommended_route_id,
        "deciding_criterion": result.deciding_criterion,
        "reason": result.reason,
        "notice": result.notice,
        "routes": [_route(route) for route in result.routes],
        "heatmap": {"bbox": [round(v, c.COORDINATE_DECIMALS) for v in result.heatmap_bbox]},
        "departure_advice": _advice(result.departure_advice),
    }


def _advice(advice: DepartureAdvice | None) -> dict[str, Any] | None:
    if advice is None:
        return None
    return {
        "departure_utc": utc(advice.departure_utc),
        "offset_hours": advice.offset_hours,
        "route_id": advice.route_id,
        "criterion": advice.criterion,
        "reason": advice.reason,
    }


def _route(route: RoutePlan) -> dict[str, Any]:
    return {
        "id": route.route_id,
        "geometry": [lon_lat(p) for p in route.geometry],
        "distance_mi": round(route.distance_mi, MILES_DECIMALS),
        "duration_s": round(route.duration_s),
        "summary": _summary(route.summary),
        "checkpoints": [_checkpoint(cp) for cp in route.checkpoints],
    }


def _summary(summary: RouteSummary) -> dict[str, float]:
    return {
        "no_travel_mi": round(summary.no_travel_mi, MILES_DECIMALS),
        "severe_mi": round(summary.severe_mi, MILES_DECIMALS),
        "high_mi": round(summary.high_mi, MILES_DECIMALS),
        "moderate_mi": round(summary.moderate_mi, MILES_DECIMALS),
        "low_mi": round(summary.low_mi, MILES_DECIMALS),
        "avg_risk": round(summary.avg_risk, c.AVG_RISK_DECIMALS),
    }


def _checkpoint(planned: CheckpointPlan) -> dict[str, Any]:
    checkpoint, weather, risk = planned.checkpoint, planned.weather, planned.risk
    return {
        "index": checkpoint.index,
        "mile": round(checkpoint.mile, MILES_DECIMALS),
        "lat": round(checkpoint.position.lat, c.COORDINATE_DECIMALS),
        "lon": round(checkpoint.position.lon, c.COORDINATE_DECIMALS),
        "eta_utc": utc(checkpoint.eta_utc),
        "tz": planned.tz,
        "weather": {
            "wind_mph": _optional(weather.wind_mph),
            "gust_mph": _optional(weather.gust_mph),
            "rain_in_hr": round(weather.rain_in_hr, WEATHER_DECIMALS),
            "snow_in_hr": round(weather.snow_in_hr, WEATHER_DECIMALS),
        },
        "risk": {
            "level": risk.level.name,
            "drivers": [str(driver) for driver in risk.drivers],
            "rule": risk.rule,
        },
        "data_missing": risk.data_missing,
    }


def heatmap(result: HeatmapResult) -> dict[str, Any]:
    return {
        "start_utc": utc(result.start_utc),
        "hours": result.hours,
        "points": [lon_lat(p, HEATMAP_COORD_DECIMALS) for p in result.points],
        "levels": [list(row) for row in result.levels],
    }
