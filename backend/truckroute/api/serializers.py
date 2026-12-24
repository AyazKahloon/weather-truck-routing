"""Request validation and response schemas (Spec §9).

Request serializers check shape and ranges (HTTP 400). Response serializers document the JSON
for drf-spectacular (and the generated frontend types); responses themselves are built by
`presenters`, because running thousands of checkpoints through DRF fields is slow.
"""

from rest_framework import serializers

from truckroute.domain import constants as c

LOCAL_TIME_FORMATS = ["%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S"]
MAX_LABEL_CHARS = 200
MAX_QUERY_CHARS = 100
# Ranking criteria in priority order; one enum in the schema (SPECTACULAR_SETTINGS).
CRITERIA = ["no_travel_mi", "severe_mi", "high_mi", "avg_risk", "duration_s"]


# --- requests --------------------------------------------------------------------------------


class PlaceInputSerializer(serializers.Serializer[dict[str, object]]):
    lat = serializers.FloatField(min_value=-c.MAX_LATITUDE, max_value=c.MAX_LATITUDE)
    lon = serializers.FloatField(min_value=-c.MAX_LONGITUDE, max_value=c.MAX_LONGITUDE)
    label = serializers.CharField(max_length=MAX_LABEL_CHARS, required=False, allow_blank=True)


class PlanRequestSerializer(serializers.Serializer[dict[str, object]]):
    origin = PlaceInputSerializer()
    destination = PlaceInputSerializer()
    departure_local = serializers.DateTimeField(
        input_formats=LOCAL_TIME_FORMATS,
        default_timezone=None,
        help_text="Wall-clock time at the origin, YYYY-MM-DDTHH:MM (D9).",
    )
    load_lb = serializers.FloatField(min_value=c.MIN_LOAD_LB, max_value=c.MAX_LOAD_LB)
    interval_mi = serializers.ChoiceField(
        choices=list(c.CHECKPOINT_INTERVALS_MI), default=c.DEFAULT_CHECKPOINT_INTERVAL_MI
    )
    scenario = serializers.CharField(required=False, allow_null=True, default=None)


class SuggestQuerySerializer(serializers.Serializer[dict[str, object]]):
    q = serializers.CharField(max_length=MAX_QUERY_CHARS, trim_whitespace=True)


# --- responses (schema) ----------------------------------------------------------------------


def _coordinate_pairs() -> serializers.ListField:
    return serializers.ListField(
        child=serializers.ListField(child=serializers.FloatField(), min_length=2, max_length=2),
        help_text="[lon, lat] pairs (GeoJSON order).",
    )


class PlaceSuggestionSerializer(serializers.Serializer[dict[str, object]]):
    label = serializers.CharField()
    lat = serializers.FloatField()
    lon = serializers.FloatField()
    tz = serializers.CharField(help_text="IANA timezone of the place, e.g. America/Chicago.")


class SuggestResponseSerializer(serializers.Serializer[dict[str, object]]):
    results = PlaceSuggestionSerializer(many=True)


class WeatherSerializer(serializers.Serializer[dict[str, object]]):
    wind_mph = serializers.FloatField(allow_null=True)
    gust_mph = serializers.FloatField(allow_null=True)
    rain_in_hr = serializers.FloatField()
    snow_in_hr = serializers.FloatField()


class RiskSerializer(serializers.Serializer[dict[str, object]]):
    level = serializers.ChoiceField(choices=["LOW", "MODERATE", "HIGH", "SEVERE", "NO_TRAVEL"])
    drivers = serializers.ListField(
        child=serializers.ChoiceField(choices=["wind", "wind+load", "rain", "snow"])
    )
    rule = serializers.CharField(allow_null=True)


class CheckpointSerializer(serializers.Serializer[dict[str, object]]):
    index = serializers.IntegerField()
    mile = serializers.FloatField()
    lat = serializers.FloatField()
    lon = serializers.FloatField()
    eta_utc = serializers.DateTimeField()
    tz = serializers.CharField(help_text="IANA timezone of the checkpoint, for local ETAs (D10).")
    weather = WeatherSerializer()
    risk = RiskSerializer()
    data_missing = serializers.BooleanField()


class SummarySerializer(serializers.Serializer[dict[str, object]]):
    no_travel_mi = serializers.FloatField()
    severe_mi = serializers.FloatField()
    high_mi = serializers.FloatField()
    moderate_mi = serializers.FloatField()
    low_mi = serializers.FloatField()
    avg_risk = serializers.FloatField()


class RouteSerializer(serializers.Serializer[dict[str, object]]):
    id = serializers.CharField()
    geometry = _coordinate_pairs()
    distance_mi = serializers.FloatField()
    duration_s = serializers.FloatField()
    summary = SummarySerializer()
    checkpoints = CheckpointSerializer(many=True)


class HeatmapBoundsSerializer(serializers.Serializer[dict[str, object]]):
    bbox = serializers.ListField(
        child=serializers.FloatField(),
        min_length=4,
        max_length=4,
        help_text="[min_lon, min_lat, max_lon, max_lat] of the heatmap corridor.",
    )


class DepartureAdviceSerializer(serializers.Serializer[dict[str, object]]):
    departure_utc = serializers.DateTimeField()
    offset_hours = serializers.IntegerField(min_value=2, max_value=12)
    route_id = serializers.CharField()
    criterion = serializers.ChoiceField(choices=CRITERIA)
    reason = serializers.CharField()


class PlanResponseSerializer(serializers.Serializer[dict[str, object]]):
    plan_id = serializers.CharField()
    departure_utc = serializers.DateTimeField()
    recommended_route_id = serializers.CharField()
    deciding_criterion = serializers.ChoiceField(
        choices=CRITERIA,
        allow_null=True,
        help_text="The summary field that separated the winner from the runner-up.",
    )
    reason = serializers.CharField()
    notice = serializers.CharField(allow_null=True)
    routes = RouteSerializer(many=True)
    heatmap = HeatmapBoundsSerializer()
    departure_advice = DepartureAdviceSerializer(
        allow_null=True,
        help_text="A later departure (2-12 h) that is strictly safer or faster, if one exists.",
    )


class HeatmapResponseSerializer(serializers.Serializer[dict[str, object]]):
    start_utc = serializers.DateTimeField()
    hours = serializers.IntegerField()
    points = _coordinate_pairs()
    levels = serializers.ListField(
        child=serializers.ListField(child=serializers.IntegerField(min_value=0, max_value=4)),
        help_text="One row per point, one risk level (0-4) per hour from departure.",
    )


class ScenarioSerializer(serializers.Serializer[dict[str, object]]):
    id = serializers.CharField()
    name = serializers.CharField()
    description = serializers.CharField()


class ErrorBodySerializer(serializers.Serializer[dict[str, object]]):
    code = serializers.CharField()
    message = serializers.CharField()


class ErrorSerializer(serializers.Serializer[dict[str, object]]):
    error = ErrorBodySerializer()
