"""Tests for exporter status API endpoint."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
import pytest_asyncio

try:
    from aiohttp.test_utils import TestClient, TestServer
    HAS_AIOHTTP = True
except ImportError:
    HAS_AIOHTTP = False

pytest_plugins = ("pytest_asyncio",)


def _make_mock_exporter(success=5, failure=1, latency=12.3):
    mock = MagicMock()
    mock.metrics.snapshot.return_value = {
        "success_count": success,
        "failure_count": failure,
        "success_rate": 83.3,
        "last_latency_ms": latency,
        "last_success_ts": 1234567890.0,
        "last_error": "",
        "last_error_ts": 0.0,
        "avg_latency_ms": 10.5,
    }
    mock._endpoint = "http://localhost:4318/v1/traces"
    return mock


@pytest_asyncio.fixture
async def aiohttp_client():
    clients: list[TestClient] = []

    async def _make_client(app):
        client = TestClient(TestServer(app))
        await client.start_server()
        clients.append(client)
        return client

    try:
        yield _make_client
    finally:
        for c in clients:
            await c.close()


@pytest.fixture
def app():
    from aiohttp import web
    from nanobot.api.exporters import register_exporter_routes

    aiohttp_app = web.Application()
    register_exporter_routes(aiohttp_app)
    return aiohttp_app


@pytest.mark.skipif(not HAS_AIOHTTP, reason="aiohttp test utils not available")
@pytest.mark.asyncio
async def test_exporter_status_disabled(app, aiohttp_client):
    client = await aiohttp_client(app)
    resp = await client.get("/api/exporters")
    assert resp.status == 200
    data = await resp.json()
    assert data["status"] == "disabled"


@pytest.mark.skipif(not HAS_AIOHTTP, reason="aiohttp test utils not available")
@pytest.mark.asyncio
async def test_exporter_status_enabled(app, aiohttp_client):
    exporter = _make_mock_exporter()
    app["exporter"] = exporter
    client = await aiohttp_client(app)
    resp = await client.get("/api/exporters")
    assert resp.status == 200
    data = await resp.json()
    assert data["status"] == "enabled"
    assert data["metrics"]["success_count"] == 5
    assert data["metrics"]["failure_count"] == 1
    assert data["config"]["type"] == "MagicMock"
    assert data["config"]["endpoint"] == "http://localhost:4318/v1/traces"
