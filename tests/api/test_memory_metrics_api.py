"""Tests for /api/metrics/memory endpoint."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio

try:
    from aiohttp.test_utils import TestClient, TestServer
    HAS_AIOHTTP = True
except ImportError:
    HAS_AIOHTTP = False

pytest_plugins = ("pytest_asyncio",)


@pytest.fixture
def mock_engine():
    engine = MagicMock()
    engine.get_memory_metrics = AsyncMock(return_value={
        "retrieval_count": 3,
        "retrieved_messages": 45,
        "avg_retrieval_latency_ms": 15.0,
        "consolidation_count": 1,
        "messages_archived": 50,
        "dream_runs": 2,
        "dream_entries_processed": 160,
    })
    return engine


@pytest.fixture
def app(mock_engine):
    from aiohttp import web
    from nanobot.api.metrics import register_metrics_routes
    from nanobot.tracing.trace_service import TraceService

    mock_repo = MagicMock()
    service = TraceService(mock_repo)
    service.metrics_engine = mock_engine

    aiohttp_app = web.Application()
    register_metrics_routes(aiohttp_app)
    aiohttp_app["trace_service"] = service
    return aiohttp_app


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


@pytest.mark.skipif(not HAS_AIOHTTP, reason="aiohttp test utils not available")
@pytest.mark.asyncio
async def test_memory_metrics_returns_data(app, aiohttp_client, mock_engine):
    client = await aiohttp_client(app)
    resp = await client.get("/api/metrics/memory")
    assert resp.status == 200
    data = await resp.json()
    assert data["retrieval_count"] == 3
    assert data["retrieved_messages"] == 45
    assert data["consolidation_count"] == 1


@pytest.mark.skipif(not HAS_AIOHTTP, reason="aiohttp test utils not available")
@pytest.mark.asyncio
async def test_memory_metrics_with_time_range(app, aiohttp_client, mock_engine):
    client = await aiohttp_client(app)
    resp = await client.get("/api/metrics/memory?time_range=24h")
    assert resp.status == 200
    mock_engine.get_memory_metrics.assert_called_with("24h")


@pytest.mark.skipif(not HAS_AIOHTTP, reason="aiohttp test utils not available")
@pytest.mark.asyncio
async def test_memory_metrics_default_time_range(app, aiohttp_client, mock_engine):
    client = await aiohttp_client(app)
    resp = await client.get("/api/metrics/memory")
    assert resp.status == 200
    mock_engine.get_memory_metrics.assert_called_with("all")
