"""Property tests for the classifier (Spec §11.2): more weather or more load is never safer."""

from hypothesis import given
from hypothesis import strategies as st

from truckroute.domain.models import RiskLevel, WeatherSample
from truckroute.domain.risk import classify, classify_rain, classify_snow, classify_wind

wind = st.floats(min_value=0, max_value=120, allow_nan=False)
precip = st.floats(min_value=0, max_value=5, allow_nan=False)
load = st.floats(min_value=0, max_value=80_000, allow_nan=False)


def ordered(strategy: st.SearchStrategy[float]) -> st.SearchStrategy[tuple[float, float]]:
    return st.tuples(strategy, strategy).map(lambda pair: (min(pair), max(pair)))


@given(ordered(wind), load)
def test_more_wind_never_lowers_the_level(winds: tuple[float, float], load_lb: float) -> None:
    lower, higher = winds
    assert classify_wind(lower, load_lb).level <= classify_wind(higher, load_lb).level


@given(wind, ordered(load))
def test_more_load_never_lowers_the_level(wind_mph: float, loads: tuple[float, float]) -> None:
    lighter, heavier = loads
    assert classify_wind(wind_mph, lighter).level <= classify_wind(wind_mph, heavier).level


@given(ordered(precip))
def test_more_rain_never_lowers_the_level(rains: tuple[float, float]) -> None:
    lower, higher = rains
    assert classify_rain(lower).level <= classify_rain(higher).level


@given(ordered(precip))
def test_more_snow_never_lowers_the_level(snows: tuple[float, float]) -> None:
    lower, higher = snows
    assert classify_snow(lower).level <= classify_snow(higher).level


@given(st.one_of(st.none(), wind), precip, precip, load)
def test_checkpoint_level_is_in_range_and_equals_worst_factor(
    wind_mph: float | None, rain: float, snow: float, load_lb: float
) -> None:
    weather = WeatherSample(wind_mph=wind_mph, gust_mph=None, rain_in_hr=rain, snow_in_hr=snow)
    risk = classify(weather, load_lb)

    factor_levels = [classify_rain(rain).level, classify_snow(snow).level]
    if wind_mph is not None:
        factor_levels.append(classify_wind(wind_mph, load_lb).level)
    assert RiskLevel.LOW <= risk.level <= RiskLevel.NO_TRAVEL
    assert risk.level == max(factor_levels)
    assert (risk.drivers == ()) == (risk.level == RiskLevel.LOW)
