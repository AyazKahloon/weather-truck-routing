"""Boundary tests for the risk table (Spec §5, §11.1). Every edge of every band is pinned."""

import math

import pytest

from truckroute.domain.errors import InvalidLoadWeight, InvalidWeatherValue
from truckroute.domain.models import RiskFactor, RiskLevel, WeatherSample
from truckroute.domain.risk import classify, classify_rain, classify_snow, classify_wind

LOW = RiskLevel.LOW
MODERATE = RiskLevel.MODERATE
HIGH = RiskLevel.HIGH
SEVERE = RiskLevel.SEVERE
NO_TRAVEL = RiskLevel.NO_TRAVEL


@pytest.mark.parametrize(
    ("wind_mph", "load_lb", "expected"),
    [
        (0.0, 10_000, LOW),
        (24.99, 10_000, LOW),
        (25.0, 10_000, MODERATE),
        (34.99, 10_000, MODERATE),
        (35.0, 40_000, HIGH),
        (35.0, 40_001, SEVERE),
        (44.99, 40_000, HIGH),
        (44.99, 45_000, SEVERE),
        (45.0, 30_000, SEVERE),
        (45.0, 30_001, NO_TRAVEL),
        (54.99, 10_000, SEVERE),
        (54.99, 30_001, NO_TRAVEL),
        (55.0, 1, NO_TRAVEL),
        (80.0, 1, NO_TRAVEL),
    ],
)
def test_wind_bands_with_load_rules(wind_mph: float, load_lb: float, expected: RiskLevel) -> None:
    assert classify_wind(wind_mph, load_lb).level == expected


@pytest.mark.parametrize(
    ("wind_mph", "load_lb", "factor"),
    [
        (30.0, 50_000, RiskFactor.WIND),
        (35.0, 40_000, RiskFactor.WIND),
        (35.0, 40_001, RiskFactor.WIND_LOAD),
        (45.0, 30_000, RiskFactor.WIND),
        (45.0, 30_001, RiskFactor.WIND_LOAD),
        (55.0, 80_000, RiskFactor.WIND),
    ],
)
def test_wind_factor_says_whether_the_load_rule_decided(
    wind_mph: float, load_lb: float, factor: RiskFactor
) -> None:
    assert classify_wind(wind_mph, load_lb).factor == factor


def test_load_rule_explanations_name_wind_band_and_load() -> None:
    assert classify_wind(35.0, 40_001).rule == "wind ≥35 and <45 mph with load >40,000 lb"
    assert classify_wind(45.0, 30_001).rule == "wind ≥45 and <55 mph with load >30,000 lb"


def test_base_wind_explanations() -> None:
    assert classify_wind(10.0, 1).rule == "wind <25 mph"
    assert classify_wind(50.0, 1).rule == "wind ≥45 and <55 mph"
    assert classify_wind(60.0, 1).rule == "wind ≥55 mph"


@pytest.mark.parametrize(
    ("rain_in_hr", "expected"),
    [
        (0.0, LOW),
        (0.0999, LOW),
        (0.10, MODERATE),
        (0.2499, MODERATE),
        (0.25, HIGH),
        (0.4999, HIGH),
        (0.50, SEVERE),
        (1.00, SEVERE),
        (1.0001, NO_TRAVEL),
    ],
)
def test_rain_bands(rain_in_hr: float, expected: RiskLevel) -> None:
    assessment = classify_rain(rain_in_hr)

    assert assessment.level == expected
    assert assessment.factor == RiskFactor.RAIN


@pytest.mark.parametrize(
    ("snow_in_hr", "expected"),
    [
        (0.0, LOW),
        (0.49, LOW),
        (0.5, MODERATE),
        (0.99, MODERATE),
        (1.0, HIGH),
        (1.99, HIGH),
        (2.0, SEVERE),
        (3.0, SEVERE),
        (3.01, NO_TRAVEL),
    ],
)
def test_snow_bands(snow_in_hr: float, expected: RiskLevel) -> None:
    assessment = classify_snow(snow_in_hr)

    assert assessment.level == expected
    assert assessment.factor == RiskFactor.SNOW


def test_precipitation_explanations_show_inclusive_and_exclusive_edges() -> None:
    assert classify_rain(0.3).rule == "rain ≥0.25 and <0.50 in/hr"
    assert classify_rain(1.0).rule == "rain ≥0.50 and ≤1.00 in/hr"
    assert classify_rain(1.5).rule == "rain >1.00 in/hr"
    assert classify_snow(2.5).rule == "snow ≥2.0 and ≤3.0 in/hr"
    assert classify_snow(0.1).rule == "snow <0.5 in/hr"


def sample(wind: float | None = 5.0, rain: float = 0.0, snow: float = 0.0) -> WeatherSample:
    return WeatherSample(wind_mph=wind, gust_mph=None, rain_in_hr=rain, snow_in_hr=snow)


def test_checkpoint_takes_the_worst_factor_and_names_it() -> None:
    risk = classify(sample(wind=10.0, rain=0.30, snow=0.0), load_lb=20_000)

    assert risk.level == HIGH
    assert risk.drivers == (RiskFactor.RAIN,)
    assert risk.rule == "rain ≥0.25 and <0.50 in/hr"
    assert risk.data_missing is False


def test_checkpoint_lists_every_factor_that_ties_for_worst() -> None:
    risk = classify(sample(wind=40.0, rain=0.30), load_lb=20_000)

    assert risk.level == HIGH
    assert risk.drivers == (RiskFactor.WIND, RiskFactor.RAIN)
    assert risk.rule == "wind ≥35 and <45 mph; rain ≥0.25 and <0.50 in/hr"


def test_checkpoint_reports_wind_plus_load_driver() -> None:
    risk = classify(sample(wind=40.0), load_lb=42_000)

    assert risk.level == SEVERE
    assert risk.drivers == (RiskFactor.WIND_LOAD,)
    assert RiskFactor.WIND_LOAD.value == "wind+load"


def test_calm_checkpoint_has_no_drivers_and_no_rule() -> None:
    risk = classify(sample(wind=5.0, rain=0.01, snow=0.0), load_lb=20_000)

    assert risk.level == LOW
    assert risk.drivers == ()
    assert risk.rule is None


def test_missing_wind_is_flagged_and_level_comes_from_the_other_factors() -> None:
    risk = classify(sample(wind=None, snow=1.5), load_lb=20_000)

    assert risk.level == HIGH
    assert risk.drivers == (RiskFactor.SNOW,)
    assert risk.data_missing is True


@pytest.mark.parametrize("bad", [-0.01, math.nan, math.inf, None])
def test_invalid_weather_values_are_rejected(bad: float) -> None:
    with pytest.raises(InvalidWeatherValue):
        classify_wind(bad, 10_000)
    with pytest.raises(InvalidWeatherValue):
        classify_rain(bad)
    with pytest.raises(InvalidWeatherValue):
        classify_snow(bad)


def test_classify_rejects_negative_values_from_a_sample() -> None:
    with pytest.raises(InvalidWeatherValue):
        classify(sample(rain=-1.0), load_lb=10_000)


@pytest.mark.parametrize("bad_load", [-1.0, math.nan, math.inf])
def test_invalid_load_is_rejected(bad_load: float) -> None:
    with pytest.raises(InvalidLoadWeight):
        classify_wind(30.0, bad_load)
