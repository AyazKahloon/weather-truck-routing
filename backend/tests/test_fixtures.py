"""Recorded API fixtures must stay parseable and must never carry credentials."""

import json
from pathlib import Path

import pytest

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
FIXTURE_FILES = sorted(FIXTURES_DIR.glob("*.json"))
EXPECTED_FIXTURES = {
    "openmeteo_multi.json",
    "stadia_autocomplete.json",
    "stadia_route_dallas_denver.json",
    "stadia_route_error.json",
    "stadia_route_via.json",
}


def test_all_phase1_fixtures_are_present() -> None:
    present = {path.name for path in FIXTURE_FILES}

    assert EXPECTED_FIXTURES.issubset(present)


@pytest.mark.parametrize("path", FIXTURE_FILES, ids=lambda p: p.name)
def test_fixture_is_valid_json_without_credentials(path: Path) -> None:
    text = path.read_text(encoding="utf-8")

    json.loads(text)
    assert "api_key" not in text.lower()
