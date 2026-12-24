"""Value-object invariants (Spec §3.1): invalid states cannot be constructed."""

import dataclasses
from datetime import UTC, datetime, timedelta, timezone

import pytest

from truckroute.domain.errors import InvalidCheckpoints, InvalidCoordinate
from truckroute.domain.models import Checkpoint, LatLon, RiskLevel


def test_latlon_is_immutable_and_hashable() -> None:
    point = LatLon(32.7767, -96.797)

    with pytest.raises(dataclasses.FrozenInstanceError):
        point.lat = 0  # type: ignore[misc]
    assert {point: "dallas"}[LatLon(32.7767, -96.797)] == "dallas"


@pytest.mark.parametrize(("lat", "lon"), [(90.1, 0), (-90.1, 0), (0, 180.1), (0, -180.1)])
def test_latlon_rejects_out_of_range_values(lat: float, lon: float) -> None:
    with pytest.raises(InvalidCoordinate):
        LatLon(lat, lon)


def test_risk_level_labels_match_the_ui() -> None:
    assert [level.label for level in RiskLevel] == [
        "Low",
        "Moderate",
        "High",
        "Severe",
        "No Travel",
    ]


def make_checkpoint(**overrides: object) -> Checkpoint:
    values: dict[str, object] = {
        "index": 0,
        "mile": 0.0,
        "position": LatLon(32.7767, -96.797),
        "eta_utc": datetime(2026, 12, 28, 14, tzinfo=UTC),
    }
    values.update(overrides)
    return Checkpoint(**values)  # type: ignore[arg-type]


def test_checkpoint_accepts_valid_values() -> None:
    assert make_checkpoint(index=3, mile=75.0).mile == 75.0


@pytest.mark.parametrize(
    "overrides",
    [
        {"index": -1},
        {"mile": -0.5},
        {"eta_utc": datetime(2026, 12, 28, 14)},
        {"eta_utc": datetime(2026, 12, 28, 8, tzinfo=timezone(timedelta(hours=-6)))},
    ],
    ids=["negative-index", "negative-mile", "naive-eta", "non-utc-eta"],
)
def test_checkpoint_rejects_invalid_values(overrides: dict[str, object]) -> None:
    with pytest.raises(InvalidCheckpoints):
        make_checkpoint(**overrides)
