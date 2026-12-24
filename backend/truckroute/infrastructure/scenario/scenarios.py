"""Synthetic weather scenarios for demos and tests (Spec §8.4).

Each scenario is a set of moving storm cells. Times are hours after the first forecast hour of
the request (the departure hour), so a scenario looks the same whatever date it is run on.
"""

from dataclasses import dataclass

from truckroute.domain.errors import UnknownScenario
from truckroute.domain.models import LatLon


@dataclass(frozen=True, slots=True)
class StormCell:
    center_start: LatLon
    velocity_mph: tuple[float, float]  # (east, north)
    radius_mi: float
    peak_wind_mph: float
    peak_rain_in_hr: float
    peak_snow_in_hr: float
    start_offset_h: float
    duration_h: float


@dataclass(frozen=True, slots=True)
class Scenario:
    """Cell times are hours after the departure hour, so a scenario looks the same whenever the
    trip leaves. A clock-anchored scenario counts them from midnight UTC of the departure day
    instead, so its weather stays put when the departure moves: that is what lets the departure
    advisor's "leave later" actually leave the storm behind."""

    id: str
    name: str
    description: str
    cells: tuple[StormCell, ...]
    clock_anchored: bool = False


def _cell(
    lat: float,
    lon: float,
    *,
    radius_mi: float,
    wind: float = 0.0,
    rain: float = 0.0,
    snow: float = 0.0,
    velocity: tuple[float, float] = (0.0, 0.0),
    start_h: float = 0.0,
    duration_h: float = 48.0,
) -> StormCell:
    return StormCell(LatLon(lat, lon), velocity, radius_mi, wind, rain, snow, start_h, duration_h)


SCENARIOS: dict[str, Scenario] = {
    scenario.id: scenario
    for scenario in (
        Scenario(
            id="winter-storm-i80",
            name="Winter storm on I-80",
            description=(
                "A slow-moving snow band across southern Wyoming and western Nebraska, heaviest "
                "near Laramie. Try Salt Lake City → Omaha or Denver → Chicago."
            ),
            cells=(
                _cell(41.3, -106.0, radius_mi=70, snow=3.6, wind=30, velocity=(10, 0)),
                _cell(41.1, -103.0, radius_mi=80, snow=2.4, wind=25, velocity=(10, 0)),
                _cell(41.0, -100.5, radius_mi=70, snow=1.4, wind=20, velocity=(10, 0)),
            ),
        ),
        Scenario(
            id="high-wind-plains",
            name="High winds on the plains",
            description=(
                "40 to 58 mph winds over the Texas Panhandle, western Kansas and eastern Colorado. "
                "Compare Dallas → Denver with a 25,000 lb and a 45,000 lb load."
            ),
            cells=(
                _cell(35.2, -101.8, radius_mi=110, wind=42),
                _cell(37.6, -100.3, radius_mi=100, wind=50),
                _cell(39.2, -103.0, radius_mi=60, wind=58),
            ),
        ),
        Scenario(
            id="texas-rain-band",
            name="Texas rain band",
            description=(
                "A north-south line of heavy rain moving east across North and Central Texas. "
                "Try Dallas → Denver or Dallas → El Paso."
            ),
            cells=(
                _cell(31.5, -100.5, radius_mi=70, rain=0.8, velocity=(18, 0)),
                _cell(33.0, -100.0, radius_mi=70, rain=1.3, velocity=(18, 0)),
                _cell(34.5, -99.5, radius_mi=70, rain=0.6, velocity=(18, 0)),
            ),
        ),
        Scenario(
            id="passing-storm",
            name="Passing thunderstorms",
            description=(
                "Severe thunderstorms north-west of Dallas from about 5 AM to noon Central time, "
                "then clear skies. Try Dallas → Denver leaving at 8 AM: the advisor suggests "
                "waiting."
            ),
            cells=(
                _cell(33.5, -97.9, radius_mi=45, wind=52, rain=0.7, start_h=11, duration_h=7),
                _cell(34.1, -98.6, radius_mi=45, wind=48, rain=0.6, start_h=11, duration_h=7),
            ),
            clock_anchored=True,
        ),
        Scenario(
            id="calm",
            name="Calm",
            description="Light winds and dry roads everywhere: the routes tie on risk.",
            cells=(),
        ),
    )
}


def get_scenario(scenario_id: str) -> Scenario:
    try:
        return SCENARIOS[scenario_id]
    except KeyError:
        raise UnknownScenario(
            f"Unknown scenario {scenario_id!r}; choose one of {sorted(SCENARIOS)}"
        ) from None


def list_scenarios() -> list[Scenario]:
    return list(SCENARIOS.values())
