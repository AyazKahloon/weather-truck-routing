"""Weather risk classification (Spec §5): base bands per factor, load rules, worst-of aggregation.

Bands are data, not if-chains, so each edge (and whether it is inclusive, D1) is stated once and
the same table produces both the level and the explanation shown to the driver.
"""

import math
from dataclasses import dataclass

from truckroute.domain import constants as c
from truckroute.domain.errors import InvalidLoadWeight, InvalidWeatherValue
from truckroute.domain.models import (
    CheckpointRisk,
    RiskAssessment,
    RiskFactor,
    RiskLevel,
    WeatherSample,
)

RULE_SEPARATOR = "; "


@dataclass(frozen=True, slots=True)
class Band:
    """A value range mapped to a level. `upper=None` means unbounded."""

    level: RiskLevel
    lower: float
    upper: float | None
    lower_inclusive: bool = True
    upper_inclusive: bool = False

    def contains(self, value: float) -> bool:
        above = value >= self.lower if self.lower_inclusive else value > self.lower
        if self.upper is None:
            return above
        below = value <= self.upper if self.upper_inclusive else value < self.upper
        return above and below


@dataclass(frozen=True, slots=True)
class BandTable:
    """All bands for one factor, plus how to print its values."""

    name: str
    unit: str
    decimals: int
    bands: tuple[Band, ...]

    def band_for(self, value: float) -> Band:
        return next(band for band in self.bands if band.contains(value))

    def describe(self, band: Band) -> str:
        upper_op = "≤" if band.upper_inclusive else "<"
        if band.lower == 0 and band.upper is not None:
            return f"{self.name} {upper_op}{self._fmt(band.upper)} {self.unit}"
        lower = f"{'≥' if band.lower_inclusive else '>'}{self._fmt(band.lower)}"
        if band.upper is None:
            return f"{self.name} {lower} {self.unit}"
        return f"{self.name} {lower} and {upper_op}{self._fmt(band.upper)} {self.unit}"

    def _fmt(self, value: float) -> str:
        return f"{value:.{self.decimals}f}"


WIND_TABLE = BandTable(
    name="wind",
    unit="mph",
    decimals=0,
    bands=(
        Band(RiskLevel.LOW, 0.0, c.WIND_MODERATE_MPH),
        Band(RiskLevel.MODERATE, c.WIND_MODERATE_MPH, c.WIND_HIGH_MPH),
        Band(RiskLevel.HIGH, c.WIND_HIGH_MPH, c.WIND_SEVERE_MPH),
        Band(RiskLevel.SEVERE, c.WIND_SEVERE_MPH, c.WIND_NO_TRAVEL_MPH),
        Band(RiskLevel.NO_TRAVEL, c.WIND_NO_TRAVEL_MPH, None),
    ),
)

RAIN_TABLE = BandTable(
    name="rain",
    unit="in/hr",
    decimals=2,
    bands=(
        Band(RiskLevel.LOW, 0.0, c.RAIN_MODERATE_IN_HR),
        Band(RiskLevel.MODERATE, c.RAIN_MODERATE_IN_HR, c.RAIN_HIGH_IN_HR),
        Band(RiskLevel.HIGH, c.RAIN_HIGH_IN_HR, c.RAIN_SEVERE_IN_HR),
        Band(RiskLevel.SEVERE, c.RAIN_SEVERE_IN_HR, c.RAIN_SEVERE_MAX_IN_HR, upper_inclusive=True),
        Band(RiskLevel.NO_TRAVEL, c.RAIN_SEVERE_MAX_IN_HR, None, lower_inclusive=False),
    ),
)

SNOW_TABLE = BandTable(
    name="snow",
    unit="in/hr",
    decimals=1,
    bands=(
        Band(RiskLevel.LOW, 0.0, c.SNOW_MODERATE_IN_HR),
        Band(RiskLevel.MODERATE, c.SNOW_MODERATE_IN_HR, c.SNOW_HIGH_IN_HR),
        Band(RiskLevel.HIGH, c.SNOW_HIGH_IN_HR, c.SNOW_SEVERE_IN_HR),
        Band(RiskLevel.SEVERE, c.SNOW_SEVERE_IN_HR, c.SNOW_SEVERE_MAX_IN_HR, upper_inclusive=True),
        Band(RiskLevel.NO_TRAVEL, c.SNOW_SEVERE_MAX_IN_HR, None, lower_inclusive=False),
    ),
)


@dataclass(frozen=True, slots=True)
class LoadRule:
    """§5.2: in the given wind band, a load strictly above `load_over_lb` raises the level."""

    wind_band: RiskLevel
    load_over_lb: float
    escalated_level: RiskLevel

    def applies(self, band: Band, load_lb: float) -> bool:
        return band.level == self.wind_band and load_lb > self.load_over_lb

    def describe(self, band: Band) -> str:
        return f"{WIND_TABLE.describe(band)} with load >{self.load_over_lb:,.0f} lb"


LOAD_RULES = (
    LoadRule(RiskLevel.SEVERE, c.LOAD_NO_TRAVEL_IN_SEVERE_WIND_LB, RiskLevel.NO_TRAVEL),
    LoadRule(RiskLevel.HIGH, c.LOAD_SEVERE_IN_HIGH_WIND_LB, RiskLevel.SEVERE),
)


def _require_reading(value: float | None, name: str) -> None:
    if value is None or not math.isfinite(value) or value < 0:
        raise InvalidWeatherValue(f"{name} must be a finite, non-negative number, got {value!r}")


def _require_load(load_lb: float) -> None:
    if not math.isfinite(load_lb) or load_lb < 0:
        raise InvalidLoadWeight(f"load must be a finite, non-negative weight, got {load_lb!r}")


def classify_wind(wind_mph: float, load_lb: float) -> RiskAssessment:
    """Sustained wind band (D2), then the brief's load rules (§5.2), which only ever escalate.

    Gusts are deliberately ignored here: the brief's table says "wind", and gusts are shown to the
    driver as information only.
    """
    _require_reading(wind_mph, "wind_mph")
    _require_load(load_lb)
    band = WIND_TABLE.band_for(wind_mph)
    for rule in LOAD_RULES:
        if rule.applies(band, load_lb):
            return RiskAssessment(rule.escalated_level, RiskFactor.WIND_LOAD, rule.describe(band))
    return RiskAssessment(band.level, RiskFactor.WIND, WIND_TABLE.describe(band))


def classify_rain(rain_in_hr: float) -> RiskAssessment:
    """Rain rate is rain + showers (D3); the adapter sums them before calling this."""
    return _classify_precipitation(rain_in_hr, RAIN_TABLE, RiskFactor.RAIN)


def classify_snow(snow_in_hr: float) -> RiskAssessment:
    return _classify_precipitation(snow_in_hr, SNOW_TABLE, RiskFactor.SNOW)


def _classify_precipitation(value: float, table: BandTable, factor: RiskFactor) -> RiskAssessment:
    _require_reading(value, f"{table.name}_in_hr")
    band = table.band_for(value)
    return RiskAssessment(band.level, factor, table.describe(band))


def classify(weather: WeatherSample, load_lb: float) -> CheckpointRisk:
    """Worst factor wins (D4): any single dangerous condition makes the spot dangerous.

    Missing wind is not treated as calm: the level comes from rain and snow, and the checkpoint
    is flagged so the UI can say the wind reading is unavailable.
    """
    assessments: list[RiskAssessment] = []
    if weather.wind_mph is not None:
        assessments.append(classify_wind(weather.wind_mph, load_lb))
    assessments.append(classify_rain(weather.rain_in_hr))
    assessments.append(classify_snow(weather.snow_in_hr))

    data_missing = weather.wind_mph is None
    level = max(assessment.level for assessment in assessments)
    if level == RiskLevel.LOW:
        return CheckpointRisk(level, drivers=(), rule=None, data_missing=data_missing)
    deciding = [assessment for assessment in assessments if assessment.level == level]
    return CheckpointRisk(
        level=level,
        drivers=tuple(assessment.factor for assessment in deciding),
        rule=RULE_SEPARATOR.join(assessment.rule for assessment in deciding),
        data_missing=data_missing,
    )
