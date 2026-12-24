"""Route recommendation (Spec §6): a strict lexicographic order, never a weighted score.

Priority: No Travel miles (D6), Severe miles, High miles, average risk, duration. The route id is
the final key: ids are assigned in the routing provider's order, so a full tie keeps that order
and the result does not depend on how the caller happens to order the list.
"""

from collections.abc import Callable, Sequence

from truckroute.domain import constants as c
from truckroute.domain.errors import InvalidRouteSet
from truckroute.domain.models import RankingCriterion, Recommendation, ScoredRoute

RankingKey = tuple[float, float, float, float, float, str]

CRITERIA_IN_PRIORITY = tuple(RankingCriterion)
RISK_CRITERIA_COUNT = 4  # every criterion except duration
SECONDS_PER_MINUTE = 60
MINUTES_PER_HOUR = 60

MILES_NOUN = {
    RankingCriterion.NO_TRAVEL_MILES: "No Travel",
    RankingCriterion.SEVERE_MILES: "severe",
    RankingCriterion.HIGH_MILES: "high",
}


VALUE_OF: dict[RankingCriterion, Callable[[ScoredRoute], float]] = {
    RankingCriterion.NO_TRAVEL_MILES: lambda r: round(
        r.summary.no_travel_mi, c.RANKING_MILES_DECIMALS
    ),
    RankingCriterion.SEVERE_MILES: lambda r: round(r.summary.severe_mi, c.RANKING_MILES_DECIMALS),
    RankingCriterion.HIGH_MILES: lambda r: round(r.summary.high_mi, c.RANKING_MILES_DECIMALS),
    RankingCriterion.AVG_RISK: lambda r: round(r.summary.avg_risk, c.AVG_RISK_DECIMALS),
    RankingCriterion.DURATION: lambda r: round(r.duration_s, c.RANKING_DURATION_DECIMALS),
}


def criterion_value(route: ScoredRoute, criterion: RankingCriterion) -> float:
    """The value compared for one criterion, rounded to the precision fixed in §6."""
    return VALUE_OF[criterion](route)


def ranking_key(route: ScoredRoute) -> RankingKey:
    no_travel, severe, high, avg_risk, duration = (
        criterion_value(route, criterion) for criterion in CRITERIA_IN_PRIORITY
    )
    return (no_travel, severe, high, avg_risk, duration, route.route_id)


def recommend(routes: Sequence[ScoredRoute]) -> Recommendation:
    _validate(routes)
    ranked = sorted(routes, key=ranking_key)
    winner = ranked[0]
    if len(ranked) == 1:
        deciding, reason = None, f"Route {winner.route_id} is the only route available."
    else:
        deciding = _deciding_criterion(winner, ranked[1])
        reason = _reason(ranked, deciding)
    return Recommendation(
        recommended_route_id=winner.route_id,
        ranked_route_ids=tuple(route.route_id for route in ranked),
        deciding_criterion=deciding,
        reason=reason,
        warning=_no_travel_warning(winner),
    )


def _validate(routes: Sequence[ScoredRoute]) -> None:
    if not routes:
        raise InvalidRouteSet("there are no routes to rank")
    ids = [route.route_id for route in routes]
    if len(set(ids)) != len(ids):
        raise InvalidRouteSet(f"route ids must be unique, got {ids}")


def _deciding_criterion(winner: ScoredRoute, runner_up: ScoredRoute) -> RankingCriterion | None:
    """The first key that separates the winner from the runner-up; None for a full tie."""
    return next(
        (
            criterion
            for criterion in CRITERIA_IN_PRIORITY
            if criterion_value(winner, criterion) != criterion_value(runner_up, criterion)
        ),
        None,
    )


def _reason(ranked: Sequence[ScoredRoute], deciding: RankingCriterion | None) -> str:
    winner, runner_up = ranked[0], ranked[1]
    w, r = winner.route_id, runner_up.route_id
    if deciding is None:
        return (
            f"Routes {w} and {r} are tied on risk and duration; "
            f"Route {w} is first in the provider's order."
        )
    if deciding in MILES_NOUN:
        return (
            f"Route {w} recommended: {_miles(winner, deciding)} {MILES_NOUN[deciding]} miles "
            f"vs {_miles(runner_up, deciding)} on Route {r}."
        )
    if deciding == RankingCriterion.AVG_RISK:
        return (
            f"Route {w} recommended: same No Travel, severe and high miles as Route {r}, "
            f"but lower average risk ({winner.summary.avg_risk:.2f} vs "
            f"{runner_up.summary.avg_risk:.2f})."
        )
    return _duration_reason(ranked)


def _duration_reason(ranked: Sequence[ScoredRoute]) -> str:
    winner, runner_up = ranked[0], ranked[1]
    risk_keys = {ranking_key(route)[:RISK_CRITERIA_COUNT] for route in ranked}
    if len(risk_keys) == 1:
        return (
            f"All routes have equal risk; Route {winner.route_id} is fastest "
            f"({format_duration(winner.duration_s)})."
        )
    return (
        f"Route {winner.route_id} recommended: same risk as Route {runner_up.route_id} but "
        f"faster ({format_duration(winner.duration_s)} vs {format_duration(runner_up.duration_s)})."
    )


def _no_travel_warning(winner: ScoredRoute) -> str | None:
    if criterion_value(winner, RankingCriterion.NO_TRAVEL_MILES) == 0:
        return None
    return (
        f"No route is fully safe: Route {winner.route_id} still has "
        f"{_miles(winner, RankingCriterion.NO_TRAVEL_MILES)} No Travel miles."
    )


def _miles(route: ScoredRoute, criterion: RankingCriterion) -> str:
    """Miles as compared (one decimal), without a trailing '.0' so the text reads naturally."""
    return f"{criterion_value(route, criterion):g}"


def format_duration(seconds: float) -> str:
    hours, minutes = divmod(round(seconds / SECONDS_PER_MINUTE), MINUTES_PER_HOUR)
    return f"{hours}h {minutes}m"
