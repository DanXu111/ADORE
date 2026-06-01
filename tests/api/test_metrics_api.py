"""Tests for /api/metrics endpoints."""

from __future__ import annotations

import json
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
    engine.get_global_metrics = AsyncMock(return_value={
        "trace_count": 10, "span_count": 50,
        "tool_calls": 20, "tool_success": 18, "tool_failure": 2,
        "tool_success_rate": 90.0, "tool_failure_rate": 10.0,
        "llm_calls": 5,
        "prompt_tokens": 1000, "completion_tokens": 500, "total_tokens": 1500,
        "error_count": 0,
        "avg_latency_ms": 125.5, "p50_latency_ms": 100.0, "p95_latency_ms": 200.0,
    })
    engine.get_tool_metrics = AsyncMock(return_value=[
        {"tool_name": "read_file", "calls": 10, "success": 9, "failure": 1,
         "success_rate": 90.0, "avg_latency_ms": 25.0, "p95_latency_ms": 80.0},
    ])
    engine.get_model_metrics = AsyncMock(return_value=[
        {"provider": "anthropic", "model": "claude-sonnet", "calls": 5,
         "prompt_tokens": 500, "completion_tokens": 200, "total_tokens": 700,
         "avg_latency_ms": 150.0},
    ])
    engine.get_session_metrics = AsyncMock(return_value={
        "session_key": "u1", "trace_count": 5, "tool_calls": 10,
        "llm_calls": 3, "token_usage": 5000,
    })
    engine.get_latency_trend = AsyncMock(return_value=[
        {"bucket_ts": 1000, "avg_latency_ms": 50.0, "count": 3},
    ])
    engine.get_token_trend = AsyncMock(return_value=[
        {"bucket_ts": 1000, "total_tokens": 500},
    ])
    engine.get_success_rate_trend = AsyncMock(return_value=[
        {"bucket_ts": 1000, "total": 10, "success": 8, "failure": 2,
         "success_rate": 80.0},
    ])
    return engine


@pytest.fixture
def app(mock_engine):
    from nanobot.api.server import create_app
    from nanobot.api.metrics import register_metrics_routes
    from nanobot.tracing.trace_service import TraceService

    mock_agent = MagicMock()
    mock_agent.process_direct = AsyncMock()
    mock_agent._connect_mcp = AsyncMock()
    mock_agent.close_mcp = AsyncMock()

    mock_repo = MagicMock()
    service = TraceService(mock_repo)
    service.metrics_engine = mock_engine

    aiohttp_app = create_app(mock_agent, model_name="test-model")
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
async def test_global_metrics(app, aiohttp_client):
    client = await aiohttp_client(app)
    resp = await client.get("/api/metrics")
    assert resp.status == 200
    body = json.loads(await resp.text())
    assert body["trace_count"] == 10
    assert body["tool_success_rate"] == 90.0
    assert body["avg_latency_ms"] == 125.5


@pytest.mark.skipif(not HAS_AIOHTTP, reason="aiohttp test utils not available")
@pytest.mark.asyncio
async def test_global_metrics_with_time_range(app, aiohttp_client, mock_engine):
    client = await aiohttp_client(app)
    await client.get("/api/metrics?time_range=24h")
    mock_engine.get_global_metrics.assert_called_with("24h")


@pytest.mark.skipif(not HAS_AIOHTTP, reason="aiohttp test utils not available")
@pytest.mark.asyncio
async def test_tool_metrics(app, aiohttp_client):
    client = await aiohttp_client(app)
    resp = await client.get("/api/metrics/tools")
    assert resp.status == 200
    body = json.loads(await resp.text())
    assert len(body) == 1
    assert body[0]["tool_name"] == "read_file"
    assert body[0]["success_rate"] == 90.0


@pytest.mark.skipif(not HAS_AIOHTTP, reason="aiohttp test utils not available")
@pytest.mark.asyncio
async def test_model_metrics(app, aiohttp_client):
    client = await aiohttp_client(app)
    resp = await client.get("/api/metrics/models")
    assert resp.status == 200
    body = json.loads(await resp.text())
    assert len(body) == 1
    assert body[0]["provider"] == "anthropic"


@pytest.mark.skipif(not HAS_AIOHTTP, reason="aiohttp test utils not available")
@pytest.mark.asyncio
async def test_session_metrics(app, aiohttp_client):
    client = await aiohttp_client(app)
    resp = await client.get("/api/metrics/sessions/u1")
    assert resp.status == 200
    body = json.loads(await resp.text())
    assert body["session_key"] == "u1"
    assert body["trace_count"] == 5


@pytest.mark.skipif(not HAS_AIOHTTP, reason="aiohttp test utils not available")
@pytest.mark.asyncio
async def test_session_metrics_not_found(app, aiohttp_client, mock_engine):
    mock_engine.get_session_metrics.return_value = None
    client = await aiohttp_client(app)
    resp = await client.get("/api/metrics/sessions/nonexistent")
    assert resp.status == 404


@pytest.mark.skipif(not HAS_AIOHTTP, reason="aiohttp test utils not available")
@pytest.mark.asyncio
async def test_latency_trend(app, aiohttp_client):
    client = await aiohttp_client(app)
    resp = await client.get("/api/metrics/trends/latency?time_range=24h")
    assert resp.status == 200
    body = json.loads(await resp.text())
    assert len(body) == 1
    assert body[0]["avg_latency_ms"] == 50.0


@pytest.mark.skipif(not HAS_AIOHTTP, reason="aiohttp test utils not available")
@pytest.mark.asyncio
async def test_token_trend(app, aiohttp_client):
    client = await aiohttp_client(app)
    resp = await client.get("/api/metrics/trends/tokens")
    assert resp.status == 200
    body = json.loads(await resp.text())
    assert len(body) == 1


@pytest.mark.skipif(not HAS_AIOHTTP, reason="aiohttp test utils not available")
@pytest.mark.asyncio
async def test_success_rate_trend(app, aiohttp_client):
    client = await aiohttp_client(app)
    resp = await client.get("/api/metrics/trends/success-rate")
    assert resp.status == 200
    body = json.loads(await resp.text())
    assert len(body) == 1
    assert body[0]["success_rate"] == 80.0
