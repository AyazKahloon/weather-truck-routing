"""HTTP endpoints (Spec §9). Views validate, call one use case and present the result.

The use cases are async (they fan out to the weather and routing APIs concurrently); DRF
views are sync, so each request runs its use case to completion with async_to_sync.
"""

import re
from typing import Any

from asgiref.sync import async_to_sync
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from truckroute.api import presenters
from truckroute.api.response_cache import cached_response, response_key
from truckroute.api.serializers import (
    ErrorSerializer,
    HeatmapResponseSerializer,
    PlanRequestSerializer,
    PlanResponseSerializer,
    ScenarioSerializer,
    SuggestQuerySerializer,
    SuggestResponseSerializer,
)
from truckroute.api.throttling import PlanThrottle, SuggestThrottle
from truckroute.application.dto import PlanRequest
from truckroute.domain.errors import PlanNotFound
from truckroute.domain.models import LatLon
from truckroute.infrastructure.container import get_container
from truckroute.infrastructure.scenario.scenarios import list_scenarios

PLAN_ID = re.compile(r"^[0-9a-f]{32}$")
ERRORS = {code: ErrorSerializer for code in (400, 404, 422, 429, 503)}


class HealthView(APIView):
    """Liveness probe for the host's health check and the uptime monitor."""

    @extend_schema(
        responses=inline_serializer("Health", fields={"status": serializers.CharField()})
    )
    def get(self, request: Request) -> Response:
        return Response({"status": "ok"})


class PlacesSuggestView(APIView):
    throttle_classes = (SuggestThrottle,)

    @extend_schema(
        parameters=[OpenApiParameter("q", str, description="Place name, at least 2 characters")],
        responses={200: SuggestResponseSerializer, **ERRORS},
    )
    def get(self, request: Request) -> Response:
        query = SuggestQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        results = async_to_sync(get_container().autocomplete().execute)(query.validated_data["q"])
        return Response(presenters.suggestions(results))


class PlanView(APIView):
    throttle_classes = (PlanThrottle,)

    @extend_schema(request=PlanRequestSerializer, responses={200: PlanResponseSerializer, **ERRORS})
    def post(self, request: Request) -> Response:
        body = PlanRequestSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        container = get_container()

        def build() -> dict[str, Any]:
            result = async_to_sync(container.plan_trip().execute)(
                _plan_request(body.validated_data)
            )
            return presenters.plan(result)

        key = response_key("plan", body.validated_data)
        return Response(cached_response(container.cache, key, build))


class HeatmapView(APIView):
    @extend_schema(responses={200: HeatmapResponseSerializer, **ERRORS})
    def get(self, request: Request, plan_id: str) -> Response:
        if not PLAN_ID.match(plan_id):
            raise PlanNotFound("This plan has expired or does not exist. Plan the trip again.")
        container = get_container()

        def build() -> dict[str, Any]:
            return presenters.heatmap(async_to_sync(container.build_heatmap().execute)(plan_id))

        return Response(cached_response(container.cache, response_key("heatmap", plan_id), build))


class ScenariosView(APIView):
    @extend_schema(responses=ScenarioSerializer(many=True))
    def get(self, request: Request) -> Response:
        return Response(
            [{"id": s.id, "name": s.name, "description": s.description} for s in list_scenarios()]
        )


def _plan_request(data: dict[str, Any]) -> PlanRequest:
    return PlanRequest(
        origin=LatLon(data["origin"]["lat"], data["origin"]["lon"]),
        destination=LatLon(data["destination"]["lat"], data["destination"]["lon"]),
        departure_local=data["departure_local"],
        load_lb=data["load_lb"],
        interval_mi=data["interval_mi"],
        scenario=data["scenario"],
    )
