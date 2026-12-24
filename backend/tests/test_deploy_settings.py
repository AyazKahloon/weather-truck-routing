"""Production settings guards, checked in a fresh interpreter so the test settings stay intact."""

import os
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
IMPORT_SETTINGS = "import config.settings"


def _import_settings(**overrides: str) -> subprocess.CompletedProcess[str]:
    env = {
        **os.environ,
        "DJANGO_SECRET_KEY": "test-only-secret",
        "UPSTASH_REDIS_URL": "",
        **overrides,
    }
    return subprocess.run(
        [sys.executable, "-c", IMPORT_SETTINGS],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def test_vercel_refuses_to_start_without_a_shared_cache() -> None:
    result = _import_settings(VERCEL="1")

    assert result.returncode != 0
    assert "UPSTASH_REDIS_URL is required on Vercel" in result.stderr


def test_vercel_starts_with_a_shared_cache() -> None:
    result = _import_settings(
        VERCEL="1", UPSTASH_REDIS_URL="rediss://default:x@example.invalid:6379"
    )

    assert result.returncode == 0, result.stderr


def test_local_runs_fall_back_to_memory() -> None:
    assert _import_settings(VERCEL="").returncode == 0


def test_hosts_serve_the_wsgi_app_not_asgi() -> None:
    """Vercel prefers ASGI_APPLICATION over WSGI_APPLICATION when both are set."""
    from django.conf import settings

    assert settings.WSGI_APPLICATION == "config.wsgi.application"
    assert not hasattr(settings, "ASGI_APPLICATION")
