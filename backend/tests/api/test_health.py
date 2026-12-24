from rest_framework.test import APIClient


def test_health_returns_ok() -> None:
    response = APIClient().get("/api/health/")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_schema_is_served() -> None:
    response = APIClient().get("/api/schema/")

    assert response.status_code == 200
    assert b"/api/health/" in response.content
