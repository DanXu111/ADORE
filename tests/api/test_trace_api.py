"""Tests for /api/traces endpoints."""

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
def mock_repo():
    repo = MagicMock()
    repo.count_traces = AsyncMock(return_value=2)
    repo.list_recent_traces = AsyncMock(return_value=[
        {"trace_id": "t1", "session_key": "u1", "status": "ok", "duration_ms": 400, "span_count": 3},
        {"trace_id": "t2", "session_key": "u2", "status": "error", "duration_ms": 200, "span_count": 1},
    ])
    repo.get_trace_tree = AsyncMock(return_value={
        "trace": {"trace_id": "t1", "session_key": "u1"},
        "spans": [
            {"span_id": "s1", "parent_span_id": None, "name": "agent.turn",
             "start_time_ns": 1_000_000, "end_time_ns": 5_000_000, "duration_ms": 4,
             "status": {"code": 1, "description": ""}, "attributes": {}, "events": [],
             "links": [], "resource": {}},
            {"span_id": "s2", "parent_span_id": "s1", "name": "llm.call",
             "start_time_ns": 1_200_000, "end_time_ns": 4_000_000, "duration_ms": 2,
             "status": {"code": 1, "description": ""}, "attributes": {},
             "events": [], "links": [], "resource": {}},
        ],
    })
    return repo


@pytest.fixture
def app(mock_repo):
    from nanobot.api.server import create_app

    mock_agent = MagicMock()
    mock_agent.process_direct = AsyncMock()
    mock_agent._connect_mcp = AsyncMock()
    mock_agent.close_mcp = AsyncMock()

    from nanobot.api.traces import register_trace_routes
    from nanobot.tracing.trace_service import TraceService
    aiohttp_app = create_app(mock_agent, model_name="test-model")
    register_trace_routes(aiohttp_app, TraceService(mock_repo))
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
async def test_list_traces(app, aiohttp_client):
    client = await aiohttp_client(app)
    resp = await client.get("/api/traces")
    assert resp.status == 200
    body = json.loads(await resp.text())
    assert body["total"] == 2
    assert len(body["items"]) == 2
    assert body["items"][0]["trace_id"] == "t1"


@pytest.mark.skipif(not HAS_AIOHTTP, reason="aiohttp test utils not available")
@pytest.mark.asyncio
async def test_list_traces_with_params(app, aiohttp_client, mock_repo):
    client = await aiohttp_client(app)
    await client.get("/api/traces?limit=50&offset=10")
    mock_repo.list_recent_traces.assert_called_with(limit=50, offset=10)


@pytest.mark.skipif(not HAS_AIOHTTP, reason="aiohttp test utils not available")
@pytest.mark.asyncio
async def test_get_trace(app, aiohttp_client):
    client = await aiohttp_client(app)
    resp = await client.get("/api/traces/t1")
    assert resp.status == 200
    body = json.loads(await resp.text())
    assert body["trace"]["trace_id"] == "t1"
    assert len(body["spans"]) == 2


@pytest.mark.skipif(not HAS_AIOHTTP, reason="aiohttp test utils not available")
@pytest.mark.asyncio
async def test_get_trace_not_found(app, aiohttp_client, mock_repo):
    mock_repo.get_trace_tree.return_value = None
    client = await aiohttp_client(app)
    resp = await client.get("/api/traces/nonexistent")
    assert resp.status == 404


@pytest.mark.skipif(not HAS_AIOHTTP, reason="aiohttp test utils not available")
@pytest.mark.asyncio
async def test_get_timeline(app, aiohttp_client):
    client = await aiohttp_client(app)
    resp = await client.get("/api/traces/t1/timeline")
    assert resp.status == 200
    body = json.loads(await resp.text())
    assert body["trace_id"] == "t1"
    assert "total_duration_ms" in body
    assert "summary" in body
    assert "tracks" in body


@pytest.mark.skipif(not HAS_AIOHTTP, reason="aiohttp test utils not available")
@pytest.mark.asyncio
async def test_get_timeline_not_found(app, aiohttp_client, mock_repo):
    mock_repo.get_trace_tree.return_value = None
    client = await aiohttp_client(app)
    resp = await client.get("/api/traces/nonexistent/timeline")
    assert resp.status == 404


@pytest.mark.skipif(not HAS_AIOHTTP, reason="aiohttp test utils not available")
@pytest.mark.asyncio
async def test_get_graph(app, aiohttp_client):
    client = await aiohttp_client(app)
    resp = await client.get("/api/traces/t1/graph")
    assert resp.status == 200
    body = json.loads(await resp.text())
    assert body["trace_id"] == "t1"
    assert "nodes" in body
    assert "edges" in body
    assert len(body["nodes"]) == 2
    assert len(body["edges"]) == 1


@pytest.mark.skipif(not HAS_AIOHTTP, reason="aiohttp test utils not available")
@pytest.mark.asyncio
async def test_get_graph_not_found(app, aiohttp_client, mock_repo):
    mock_repo.get_trace_tree.return_value = None
    client = await aiohttp_client(app)
    resp = await client.get("/api/traces/nonexistent/graph")
    assert resp.status == 404
