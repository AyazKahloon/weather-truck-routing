"""Departure-time advisor (Spec Phase 10): re-score later departures from the same forecast."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from hypothesis import given, settings
from hypothesis import strategies as st

from truckroute.domain.departure_advisor import (
    ADVISOR_OFFSETS_HOURS,
    TimedRoute,
    advise_departure,
)
from truckroute.domain.models import HourlySeries, LatLon, RankingCriterion
from truckroute.domain.ranking import ranking_key

DEPARTURE = datetime(2026, 12, 28, 14, tzinfo=UTC)  # Mon 8:00 AM in Chicago
HOUR = timedelta(hours=1)
CALM = 5.0
SEVERE_WIND = 50.0  # Severe band at a light load; No Travel above 30,000 lb
LIGHT_LOAD = 20_000
WEST, EAST = LatLon(32.0, -100.0), LatLon(32.0, -99.0)


def series(winds_by_hour: dict[int, float], hours: int = 40) -> HourlySeries:
    """Calm everywhere except the given hours (offsets from the departure hour)."""
    winds = tuple(winds_by_hour.get(h, CALM) for h in range(hours))
    return HourlySeries(
        start_utc=DEPARTURE,
        wind_mph=winds,
        gust_mph=winds,
        rain_in_hr=(0.0,) * hours,
        snow_in_hr=(0.0,) * hours,
    )


def route(route_id: str = "A", cells: tuple[LatLon, ...] = (WEST, EAST)) -> TimedRoute:
    """Two checkpoints 50 mi apart, the second reached one hour after departure."""
    return TimedRoute(
        route_id=route_id,
        duration_s=3600.0,
        checkpoint_miles=(0.0, 50.0),
        cells=cells,
        seconds_after_departure=(0.0, 3600.0),
    )


def advise(routes: list[TimedRoute], weather: dict[LatLon, HourlySeries]):  # type: ignore[no-untyped-def]
    return advise_departure(routes, weather, DEPARTURE, LIGHT_LOAD, origin_tz="America/Chicago")


def test_offsets_are_two_to_twelve_hours_in_two_hour_steps() -> None:
    assert ADVISOR_OFFSETS_HOURS == (2, 4, 6, 8, 10, 12)


def test_suggests_waiting_for_a_storm_to_pass() -> None:
    # Severe wind at the second checkpoint in hours 1-3, calm afterwards. Departing now reaches
    # it at hour 1; +2 h reaches it at hour 3 (still stormy); +4 h at hour 5, which is clear.
    storm = {1: SEVERE_WIND, 2: SEVERE_WIND, 3: SEVERE_WIND}
    advice = advise([route()], {WEST: series({}), EAST: series(storm)})

    assert advice is not None
    assert advice.offset_hours == 4
    assert advice.departure_utc == DEPARTURE + 4 * HOUR
    assert advice.route_id == "A"
    assert advice.criterion == RankingCriterion.SEVERE_MILES
    assert advice.reason == "Leaving at Mon 12:00 PM avoids all 50 severe miles (Route A)."


def test_no_advice_when_later_is_worse() -> None:
    later_storm = {h: SEVERE_WIND for h in range(3, 40)}
    assert advise([route()], {WEST: series({}), EAST: series(later_storm)}) is None


def test_no_advice_when_nothing_strictly_improves() -> None:
    assert advise([route()], {WEST: series({}), EAST: series({})}) is None


def test_picks_the_best_offset_and_the_earliest_on_a_tie() -> None:
    # Severe until hour 4, then High (40 mph) until hour 8, then calm.
    winds = {h: SEVERE_WIND for h in range(5)} | {h: 40.0 for h in range(5, 9)}
    advice = advise([route()], {WEST: series({}), EAST: series(winds)})

    assert advice is not None
    assert advice.offset_hours == 8  # +4 still meets High wind; +8 reaches calm air first
    assert advice.reason == "Leaving at Mon 4:00 PM avoids all 50 severe miles (Route A)."


def test_reports_a_partial_improvement_with_both_numbers() -> None:
    # Departing now: both stretches Severe. Later: only the second.
    now_storm = {0: SEVERE_WIND, 1: SEVERE_WIND}
    three_checkpoints = TimedRoute(
        route_id="B",
        duration_s=7200.0,
        checkpoint_miles=(0.0, 50.0, 100.0),
        cells=(WEST, EAST, LatLon(32.0, -98.0)),
        seconds_after_departure=(0.0, 3600.0, 7200.0),
    )
    weather = {
        WEST: series(now_storm),
        EAST: series({}),
        LatLon(32.0, -98.0): series({h: SEVERE_WIND for h in range(40)}),
    }
    advice = advise([three_checkpoints], weather)

    assert advice is not None
    assert advice.reason == "Leaving at Mon 10:00 AM cuts severe miles from 100 to 50 (Route B)."


def test_can_switch_the_recommended_route() -> None:
    # A is fastest but stormy now; B is clear now. Later A clears too and wins on time.
    fast, slow = (
        route("A"),
        TimedRoute(
            route_id="B",
            duration_s=7200.0,
            checkpoint_miles=(0.0, 60.0),
            cells=(WEST, LatLon(33.0, -99.0)),
            seconds_after_departure=(0.0, 7200.0),
        ),
    )
    weather = {
        WEST: series({}),
        EAST: series({0: SEVERE_WIND, 1: SEVERE_WIND}),
        LatLon(33.0, -99.0): series({}),
    }
    advice = advise([fast, slow], weather)

    assert advice is not None
    assert advice.offset_hours == 2
    assert advice.route_id == "A"
    assert advice.criterion == RankingCriterion.DURATION
    assert advice.reason == (
        "Leaving at Mon 10:00 AM, Route A is just as safe and faster (1h 0m vs 2h 0m)."
    )


def test_skips_departures_the_forecast_does_not_cover() -> None:
    storm = {1: SEVERE_WIND, 2: SEVERE_WIND, 3: SEVERE_WIND}
    short = {WEST: series({}, hours=4), EAST: series(storm, hours=4)}
    # +2 h needs hour 3 (still stormy); +4 h needs hour 5, which the series does not have.
    assert advise([route()], short) is None


def _key_at(routes: list[TimedRoute], weather: dict[LatLon, HourlySeries], offset: int):  # type: ignore[no-untyped-def]
    from truckroute.domain.departure_advisor import score_departure

    scored = score_departure(routes, weather, DEPARTURE + offset * HOUR, LIGHT_LOAD)
    return min(ranking_key(r) for r in scored)[:5]


@settings(max_examples=60, deadline=None)
@given(
    west=st.lists(st.sampled_from([0.0, 30.0, 40.0, 50.0, 60.0]), min_size=40, max_size=40),
    east=st.lists(st.sampled_from([0.0, 30.0, 40.0, 50.0, 60.0]), min_size=40, max_size=40),
)
def test_never_suggests_a_worse_key_than_the_current_departure(
    west: list[float], east: list[float]
) -> None:
    weather = {
        WEST: series(dict(enumerate(west))),
        EAST: series(dict(enumerate(east))),
    }
    routes = [route()]
    advice = advise(routes, weather)

    baseline = _key_at(routes, weather, 0)
    if advice is None:
        assert all(_key_at(routes, weather, h) >= baseline for h in ADVISOR_OFFSETS_HOURS)
    else:
        assert _key_at(routes, weather, advice.offset_hours) < baseline


def test_a_lower_average_risk_is_explained() -> None:
    moderate = {1: 30.0, 2: 30.0, 3: 30.0}  # Moderate wind: no High/Severe/No Travel miles
    advice = advise([route()], {WEST: series({}), EAST: series(moderate)})

    assert advice is not None
    assert advice.criterion == RankingCriterion.AVG_RISK
    assert advice.reason == (
        "Leaving at Mon 12:00 PM lowers average risk from 1.00 to 0.00 (Route A)."
    )


def test_midnight_reads_as_12_am() -> None:
    late = datetime(2026, 12, 29, 4, tzinfo=UTC)  # Mon 10:00 PM in Chicago
    storm = {1: SEVERE_WIND}  # +2 h (midnight) is already clear
    weather = {
        WEST: HourlySeries(late, (CALM,) * 40, (CALM,) * 40, (0.0,) * 40, (0.0,) * 40),
        EAST: HourlySeries(
            late,
            tuple(storm.get(h, CALM) for h in range(40)),
            (CALM,) * 40,
            (0.0,) * 40,
            (0.0,) * 40,
        ),
    }
    advice = advise_departure([route()], weather, late, LIGHT_LOAD, origin_tz="America/Chicago")

    assert advice is not None
    assert advice.reason.startswith("Leaving at Tue 12:00 AM")
    assert advice.departure_utc.astimezone(ZoneInfo("America/Chicago")).hour == 0
