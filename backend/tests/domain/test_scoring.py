"""Route scoring (Spec §6, §7.7, D5, D7): segment attribution, per-level miles, average risk."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from truckroute.domain.constants import MILES_SUM_TOLERANCE
from truckroute.domain.errors import InvalidCheckpoints
from truckroute.domain.models import RiskLevel, Segment
from truckroute.domain.scoring import build_segments, score_route

LOW = RiskLevel.LOW
MODERATE = RiskLevel.MODERATE
HIGH = RiskLevel.HIGH
SEVERE = RiskLevel.SEVERE
NO_TRAVEL = RiskLevel.NO_TRAVEL


def test_each_segment_takes_the_worse_of_its_two_endpoints() -> None:
    segments = build_segments([0, 25, 50, 100], [LOW, MODERATE, LOW, HIGH])

    assert segments == [
        Segment(start_mi=0, end_mi=25, level=MODERATE),
        Segment(start_mi=25, end_mi=50, level=MODERATE),
        Segment(start_mi=50, end_mi=100, level=HIGH),
    ]


def test_hand_computed_route_summary() -> None:
    summary = score_route([0, 25, 50, 100], [LOW, MODERATE, LOW, HIGH])

    assert summary.distance_mi == 100
    assert summary.low_mi == 0
    assert summary.moderate_mi == 50
    assert summary.high_mi == 50
    assert summary.severe_mi == 0
    assert summary.no_travel_mi == 0
    assert summary.avg_risk == 1.5  # (1 x 50 + 2 x 50) / 100


def test_no_travel_checkpoint_marks_its_adjacent_segment() -> None:
    summary = score_route([0, 10, 20], [NO_TRAVEL, LOW, LOW])

    assert summary.no_travel_mi == 10
    assert summary.low_mi == 10
    assert summary.avg_risk == 2.0


def test_severe_stretch_in_the_middle() -> None:
    summary = score_route([0, 25, 50, 75, 80], [LOW, LOW, SEVERE, LOW, LOW])

    assert summary.severe_mi == 50
    assert summary.low_mi == 30


def test_average_risk_is_rounded_to_two_decimals() -> None:
    summary = score_route([0, 1, 3], [MODERATE, LOW, LOW])

    assert summary.avg_risk == 0.33  # 1 x 1 / 3


def test_two_checkpoint_route_is_one_segment() -> None:
    summary = score_route([0, 7.5], [LOW, SEVERE])

    assert summary.severe_mi == 7.5
    assert summary.distance_mi == 7.5


def test_miles_at_returns_the_miles_for_a_level() -> None:
    summary = score_route([0, 25, 50, 100], [LOW, MODERATE, LOW, HIGH])

    assert summary.miles_at(HIGH) == 50
    assert summary.miles_at(LOW) == 0


@pytest.mark.parametrize(
    ("miles", "levels"),
    [
        ([0], [LOW]),
        ([0, 10], [LOW]),
        ([0, 10, 10], [LOW, LOW, LOW]),
        ([0, 10, 5], [LOW, LOW, LOW]),
        ([2, 10], [LOW, LOW]),
    ],
    ids=["single", "length-mismatch", "repeated-mile", "decreasing", "not-starting-at-zero"],
)
def test_invalid_checkpoint_series_is_rejected(miles: list[float], levels: list[RiskLevel]) -> None:
    with pytest.raises(InvalidCheckpoints):
        score_route(miles, levels)


def test_segment_must_have_positive_length() -> None:
    with pytest.raises(InvalidCheckpoints):
        Segment(start_mi=5, end_mi=5, level=LOW)


@st.composite
def checkpoint_series(draw: st.DrawFn) -> tuple[list[float], list[RiskLevel]]:
    gaps = draw(st.lists(st.floats(min_value=0.01, max_value=60), min_size=1, max_size=60))
    miles = [0.0]
    for gap in gaps:
        miles.append(miles[-1] + gap)
    levels = draw(st.lists(st.sampled_from(RiskLevel), min_size=len(miles), max_size=len(miles)))
    return miles, levels


@given(checkpoint_series())
def test_level_miles_always_sum_to_route_distance(
    series: tuple[list[float], list[RiskLevel]],
) -> None:
    miles, levels = series
    summary = score_route(miles, levels)

    total = sum(summary.miles_at(level) for level in RiskLevel)
    assert abs(total - miles[-1]) <= MILES_SUM_TOLERANCE
    assert 0 <= summary.avg_risk <= RiskLevel.NO_TRAVEL
