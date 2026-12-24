"""Request-level rules the use cases rely on: coverage area (D16), forecast horizon (D13),
the heatmap bounding box, and the errors they raise."""

from datetime import UTC, datetime, timedelta

import pytest

from truckroute.domain import constants as c
from truckroute.domain.errors import DomainError, InvalidTimestamp, InvalidTripRequest, PlanNotFound
from truckroute.domain.geo import MILES_PER_DEGREE_LAT, bounding_box, in_contiguous_us
from truckroute.domain.models import LatLon
from truckroute.domain.weather_time import last_forecast_hour


@pytest.mark.parametrize(
    ("name", "point"),
    [
        ("Dallas", LatLon(32.7767, -96.797)),
        ("Key West", LatLon(24.5551, -81.78)),
        ("Seattle", LatLon(47.6062, -122.3321)),
        ("Lubec, Maine", LatLon(44.8606, -66.98)),
        ("Northwest Angle", LatLon(49.33, -95.15)),
    ],
)
def test_lower_48_places_are_covered(name: str, point: LatLon) -> None:
    assert in_contiguous_us(point), name


@pytest.mark.parametrize(
    ("name", "point"),
    [
        ("Honolulu", LatLon(21.3069, -157.8583)),
        ("Anchorage", LatLon(61.2181, -149.9003)),
        ("Mexico City", LatLon(19.4326, -99.1332)),
        ("London", LatLon(51.5072, -0.1276)),
    ],
)
def test_places_outside_the_lower_48_area_are_not(name: str, point: LatLon) -> None:
    assert not in_contiguous_us(point), name


def test_forecast_horizon_ends_with_the_sixteenth_utc_day() -> None:
    """Phase 1: on 2026-12-24 Open-Meteo allowed start_hour up to 2027-01-08 (today + 15)."""
    now = datetime(2026, 12, 24, 13, 47, tzinfo=UTC)

    assert last_forecast_hour(now) == datetime(2027, 1, 8, 23, tzinfo=UTC)


def test_forecast_horizon_is_the_same_all_day() -> None:
    early = datetime(2026, 12, 24, 0, 0, tzinfo=UTC)
    late = datetime(2026, 12, 24, 23, 59, tzinfo=UTC)

    assert last_forecast_hour(early) == last_forecast_hour(late)
    assert last_forecast_hour(early) - early == timedelta(days=c.FORECAST_DAYS) - timedelta(hours=1)


def test_forecast_horizon_needs_a_utc_time() -> None:
    with pytest.raises(InvalidTimestamp):
        last_forecast_hour(datetime(2026, 12, 24, 12))


def test_bounding_box_is_lon_lat_order_and_padded() -> None:
    points = [LatLon(32.0, -97.0), LatLon(40.0, -105.0), LatLon(35.0, -100.0)]

    min_lon, min_lat, max_lon, max_lat = bounding_box(points, margin_mi=0)

    assert (min_lon, min_lat, max_lon, max_lat) == (-105.0, 32.0, -97.0, 40.0)


def test_bounding_box_margin_is_measured_in_miles() -> None:
    padded = bounding_box([LatLon(40.0, -100.0)], margin_mi=MILES_PER_DEGREE_LAT)

    min_lon, min_lat, max_lon, max_lat = padded
    assert min_lat == pytest.approx(39.0)
    assert max_lat == pytest.approx(41.0)
    # A degree of longitude is shorter than a degree of latitude away from the equator.
    assert max_lon - min_lon > 2.0


def test_bounding_box_needs_points() -> None:
    with pytest.raises(ValueError, match="at least one point"):
        bounding_box([], margin_mi=10)


def test_new_errors_are_domain_errors() -> None:
    assert issubclass(InvalidTripRequest, DomainError)
    assert issubclass(PlanNotFound, DomainError)
