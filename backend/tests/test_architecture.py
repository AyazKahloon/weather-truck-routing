"""Architecture guard: the domain layer must stay pure (Spec §3.1)."""

import ast
from pathlib import Path

import pytest

DOMAIN_DIR = Path(__file__).resolve().parent.parent / "truckroute" / "domain"
FORBIDDEN_ROOTS = {"django", "rest_framework", "httpx", "redis", "truckroute"}
ALLOWED_INTERNAL_PREFIX = "truckroute.domain"


def _imported_modules(source: str) -> list[str]:
    modules: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            modules.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            modules.append(node.module)
    return modules


def _violations(source: str) -> list[str]:
    return [
        module
        for module in _imported_modules(source)
        if module.split(".")[0] in FORBIDDEN_ROOTS
        and not module.startswith(ALLOWED_INTERNAL_PREFIX)
    ]


@pytest.mark.parametrize("path", sorted(DOMAIN_DIR.rglob("*.py")), ids=lambda p: p.name)
def test_domain_module_imports_nothing_impure(path: Path) -> None:
    assert _violations(path.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("import django", ["django"]),
        ("from httpx import AsyncClient", ["httpx"]),
        ("from truckroute.infrastructure import cache", ["truckroute.infrastructure"]),
        ("from truckroute.domain.models import LatLon", []),
        ("import math\nfrom dataclasses import dataclass", []),
    ],
)
def test_guard_detects_forbidden_imports(source: str, expected: list[str]) -> None:
    assert _violations(source) == expected
