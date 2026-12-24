"""Shared retry behaviour (Spec §8.2: 10 s timeout, one retry on 5xx/timeouts)."""

import httpx
import pytest

from truckroute.domain.errors import UpstreamUnavailable
from truckroute.infrastructure.http import TIMEOUT_S, USER_AGENT, client_factory, send

pytestmark = pytest.mark.anyio

URL = "https://example.test/thing"


def client_with(responses: list[httpx.Response | Exception]) -> tuple[httpx.AsyncClient, list[int]]:
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        outcome = responses[len(calls) - 1]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    return httpx.AsyncClient(transport=httpx.MockTransport(handler)), calls


async def test_success_needs_one_call() -> None:
    client, calls = client_with([httpx.Response(200)])

    assert (await send(client, "GET", URL, service="test", backoff_s=0)).status_code == 200
    assert len(calls) == 1


async def test_client_errors_are_returned_without_retrying() -> None:
    client, calls = client_with([httpx.Response(404)])

    assert (await send(client, "GET", URL, service="test", backoff_s=0)).status_code == 404
    assert len(calls) == 1


async def test_a_server_error_then_success() -> None:
    client, calls = client_with([httpx.Response(503), httpx.Response(200)])

    assert (await send(client, "GET", URL, service="test", backoff_s=0)).status_code == 200
    assert len(calls) == 2


async def test_two_failures_raise_upstream_unavailable() -> None:
    client, calls = client_with([httpx.ReadTimeout("slow"), httpx.Response(500)])

    with pytest.raises(UpstreamUnavailable, match="test is unavailable"):
        await send(client, "GET", URL, service="test", backoff_s=0)
    assert len(calls) == 2


def test_clients_carry_the_timeout_user_agent_and_params() -> None:
    client = client_factory(params={"api_key": "k"})()

    assert client.timeout.read == TIMEOUT_S
    assert client.headers["User-Agent"] == USER_AGENT
    assert client.params["api_key"] == "k"
