"""Route recommendation (Spec §6, D6): strict lexicographic priority, stable ties, reason text."""

import random

import pytest
from hypothesis import given
from hypothesis import strategies as st

from truckroute.domain.errors import InvalidRouteSet
from truckroute.domain.models import RankingCriterion, RouteSummary, ScoredRoute
from truckroute.domain.ranking import ranking_key, recommend

HOUR = 3600


def route(
    route_id: str,
    *,
    no_travel: float = 0,
    severe: float = 0,
    high: float = 0,
    avg_risk: float = 0.0,
    hours: float = 10,
    distance: float = 600,
) -> ScoredRoute:
    summary = RouteSummary(
        distance_mi=distance,
        no_travel_mi=no_travel,
        severe_mi=severe,
        high_mi=high,
        moderate_mi=0,
        low_mi=distance - no_travel - severe - high,
        avg_risk=avg_risk,
    )
    return ScoredRoute(route_id=route_id, summary=summary, duration_s=hours * HOUR)


def test_no_travel_miles_are_compared_before_severe_miles() -> None:
    result = recommend([route("A", no_travel=10), route("B", severe=300)])

    assert result.recommended_route_id == "B"
    assert result.deciding_criterion == RankingCriterion.NO_TRAVEL_MILES
    assert result.reason == "Route B recommended: 0 No Travel miles vs 10 on Route A."


def test_severe_miles_decide_when_no_travel_ties() -> None:
    result = recommend([route("A", severe=50), route("B", high=200)])

    assert result.recommended_route_id == "B"
    assert result.deciding_criterion == RankingCriterion.SEVERE_MILES
    assert result.reason == "Route B recommended: 0 severe miles vs 50 on Route A."


def test_high_miles_decide_when_severe_ties() -> None:
    result = recommend([route("A", high=40, hours=8), route("B", high=10, hours=12)])

    assert result.recommended_route_id == "B"
    assert result.deciding_criterion == RankingCriterion.HIGH_MILES
    assert result.reason == "Route B recommended: 10 high miles vs 40 on Route A."


def test_average_risk_decides_when_risk_miles_tie() -> None:
    result = recommend([route("A", avg_risk=0.52, hours=8), route("B", avg_risk=0.35, hours=9)])

    assert result.recommended_route_id == "B"
    assert result.deciding_criterion == RankingCriterion.AVG_RISK
    assert result.reason == (
        "Route B recommended: same No Travel, severe and high miles as Route A, "
        "but lower average risk (0.35 vs 0.52)."
    )


def test_duration_decides_when_all_risk_ties() -> None:
    result = recommend([route("A", hours=10), route("B", hours=11), route("C", hours=9 + 40 / 60)])

    assert result.recommended_route_id == "C"
    assert result.deciding_criterion == RankingCriterion.DURATION
    assert result.reason == "All routes have equal risk; Route C is fastest (9h 40m)."


def test_duration_reason_does_not_claim_all_routes_are_equal_when_one_is_riskier() -> None:
    result = recommend([route("A", hours=10), route("B", hours=9.5), route("C", severe=5)])

    assert result.recommended_route_id == "B"
    assert (
        result.reason == "Route B recommended: same risk as Route A but faster (9h 30m vs 10h 0m)."
    )


def test_worked_example_from_the_brief_picks_c() -> None:
    result = recommend(
        [
            route("A", severe=50, hours=10),
            route("B", high=75, hours=11),
            route("C", high=25, hours=12),
        ]
    )

    assert result.recommended_route_id == "C"
    assert result.ranked_route_ids == ("C", "B", "A")
    assert result.deciding_criterion == RankingCriterion.HIGH_MILES
    assert result.reason == "Route C recommended: 25 high miles vs 75 on Route B."
    assert result.warning is None


def test_miles_are_compared_at_one_decimal() -> None:
    result = recommend([route("A", severe=50.04, hours=9), route("B", severe=50.0, hours=10)])

    assert result.recommended_route_id == "A"
    assert result.deciding_criterion == RankingCriterion.DURATION


def test_reason_keeps_one_decimal_when_needed() -> None:
    result = recommend([route("A", severe=12.34), route("B", severe=3.0)])

    assert result.reason == "Route B recommended: 3 severe miles vs 12.3 on Route A."


def test_full_tie_keeps_provider_order() -> None:
    result = recommend([route("A"), route("B")])

    assert result.recommended_route_id == "A"
    assert result.deciding_criterion is None
    assert result.reason == (
        "Routes A and B are tied on risk and duration; Route A is first in the provider's order."
    )


def test_single_route() -> None:
    result = recommend([route("A", severe=5)])

    assert result.recommended_route_id == "A"
    assert result.deciding_criterion is None
    assert result.reason == "Route A is the only route available."


def test_warning_when_even_the_best_route_has_no_travel_miles() -> None:
    result = recommend([route("A", no_travel=20), route("B", no_travel=30)])

    assert result.recommended_route_id == "A"
    assert result.warning == "No route is fully safe: Route A still has 20 No Travel miles."


def test_no_warning_below_the_comparison_precision() -> None:
    result = recommend([route("A", no_travel=0.04), route("B", no_travel=1)])

    assert result.warning is None


def test_ranking_key_order_and_rounding() -> None:
    key = ranking_key(route("B", no_travel=1.04, severe=2.06, high=3.0, avg_risk=0.416, hours=1))

    assert key == (1.0, 2.1, 3.0, 0.42, 3600, "B")


def test_empty_route_set_is_rejected() -> None:
    with pytest.raises(InvalidRouteSet):
        recommend([])


def test_duplicate_route_ids_are_rejected() -> None:
    with pytest.raises(InvalidRouteSet):
        recommend([route("A"), route("A", severe=3)])


risk_miles = st.sampled_from([0.0, 10.0, 25.0, 50.0])


@st.composite
def route_sets(draw: st.DrawFn) -> list[ScoredRoute]:
    count = draw(st.integers(min_value=1, max_value=5))
    return [
        route(
            route_id,
            no_travel=draw(risk_miles),
            severe=draw(risk_miles),
            high=draw(risk_miles),
            avg_risk=draw(st.sampled_from([0.0, 0.25, 0.5])),
            hours=draw(st.sampled_from([9, 10, 11])),
        )
        for route_id in "ABCDE"[:count]
    ]


@given(route_sets(), st.randoms(use_true_random=False))
def test_ranking_does_not_depend_on_input_order(
    routes: list[ScoredRoute], rng: random.Random
) -> None:
    shuffled = list(routes)
    rng.shuffle(shuffled)

    original, reordered = recommend(routes), recommend(shuffled)
    assert reordered.recommended_route_id == original.recommended_route_id
    assert reordered.ranked_route_ids == original.ranked_route_ids
    assert reordered.reason == original.reason


@given(route_sets())
def test_winner_has_the_smallest_key(routes: list[ScoredRoute]) -> None:
    result = recommend(routes)
    winner = next(r for r in routes if r.route_id == result.recommended_route_id)

    assert all(ranking_key(winner) <= ranking_key(other) for other in routes)
    assert len(result.ranked_route_ids) == len(routes)
