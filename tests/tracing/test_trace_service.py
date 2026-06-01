"""Tests for TraceService — framework-agnostic query layer."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from nanobot.tracing.trace_service import TraceService


@pytest.fixture
def mock_repo():
    repo = MagicMock()
    repo.count_traces = AsyncMock(return_value=3)
    repo.list_recent_traces = AsyncMock(return_value=[
        {"trace_id": "t1", "session_key": "u1", "status": "ok", "duration_ms": 100, "span_count": 2},
        {"trace_id": "t2", "session_key": "u1", "status": "ok", "duration_ms": 50, "span_count": 1},
        {"trace_id": "t3", "session_key": "u2", "status": "error", "duration_ms": 200, "span_count": 3},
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
             "status": {"code": 1, "description": ""},
             "attributes": {"llm.usage.total_tokens": 42}, "events": [],
             "links": [], "resource": {}},
        ],
    })
    return repo


@pytest.fixture
def service(mock_repo):
    return TraceService(mock_repo)


@pytest.mark.asyncio
async def test_list_traces_default_params(service, mock_repo):
    result = await service.list_traces()
    assert result["total"] == 3
    assert len(result["items"]) == 3
    assert result["items"][0]["trace_id"] == "t1"
    mock_repo.list_recent_traces.assert_called_with(limit=100, offset=0)


@pytest.mark.asyncio
async def test_list_traces_custom_params(service, mock_repo):
    await service.list_traces(limit=50, offset=10)
    mock_repo.list_recent_traces.assert_called_with(limit=50, offset=10)


@pytest.mark.asyncio
async def test_get_trace_returns_tree(service, mock_repo):
    tree = await service.get_trace("t1")
    assert tree is not None
    assert tree["trace"]["trace_id"] == "t1"
    assert len(tree["spans"]) == 2
    mock_repo.get_trace_tree.assert_called_with("t1")


@pytest.mark.asyncio
async def test_get_trace_not_found(service, mock_repo):
    mock_repo.get_trace_tree.return_value = None
    tree = await service.get_trace("nonexistent")
    assert tree is None


@pytest.mark.asyncio
async def test_get_timeline_returns_built_timeline(service, mock_repo):
    timeline = await service.get_timeline("t1")
    assert timeline is not None
    assert timeline["trace_id"] == "t1"
    assert timeline["total_duration_ms"] == 4
    assert "summary" in timeline
    assert "tracks" in timeline
    assert len(timeline["tracks"]) == 2


@pytest.mark.asyncio
async def test_get_timeline_not_found(service, mock_repo):
    mock_repo.get_trace_tree.return_value = None
    timeline = await service.get_timeline("nonexistent")
    assert timeline is None
