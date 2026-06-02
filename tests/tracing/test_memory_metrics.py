"""Tests for memory metrics aggregation in MetricsRepository and MetricsEngine."""

from __future__ import annotations

import time
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from nanobot.tracing.metrics_engine import MetricsEngine
from nanobot.tracing.metrics_repository import MetricsRepository
from nanobot.tracing.models import Span, SpanKind, SpanStatus
from nanobot.tracing.sqlite_store import SqliteTraceStore


@pytest.fixture
def store(tmp_path: Path):
    return SqliteTraceStore(tmp_path / "test.db")


@pytest.fixture
def repo(store):
    return MetricsRepository(store)


def _mem_span(name, attrs, *, trace_id="tx", span_id="sp", start=1_000_000):
    s = Span(name=name, kind=SpanKind.INTERNAL,
             trace_id=trace_id, span_id=span_id)
    s.start_time_ns = start
    s.end_time_ns = start + 1_000_000
    s.attributes = attrs
    s.status = SpanStatus.ok()
    return s


@pytest.mark.asyncio
async def test_memory_aggregation_empty(store, repo):
    result = await repo.get_memory_aggregation()
    assert result["retrieval_count"] == 0
    assert result["retrieved_messages"] == 0
    assert result["avg_retrieval_latency_ms"] == 0.0
    assert result["consolidation_count"] == 0
    assert result["messages_archived"] == 0
    assert result["dream_runs"] == 0
    assert result["dream_entries_processed"] == 0


@pytest.mark.asyncio
async def test_memory_retrieval_count(store, repo):
    now = time.time_ns()
    for i in range(3):
        s = _mem_span("memory.retrieve", {
            "memory.type": "history",
            "memory.retrieved_count": 15,
            "memory.retrieval_latency_ms": 25,
            "memory.source": "session.messages",
        }, trace_id=f"t{i}", span_id=f"r{i}", start=now + i * 1_000_000)
        await store.write(s)

    result = await repo.get_memory_aggregation()
    assert result["retrieval_count"] == 3
    assert result["retrieved_messages"] == 45
    assert result["avg_retrieval_latency_ms"] == 25.0


@pytest.mark.asyncio
async def test_memory_consolidation_count(store, repo):
    now = time.time_ns()
    for i in range(2):
        s = _mem_span("memory.consolidate", {
            "memory.type": "consolidate",
            "memory.messages_before": 200,
            "memory.messages_archived": 50,
            "memory.messages_after": 150,
        }, trace_id=f"t{i}", span_id=f"c{i}", start=now + i * 1_000_000)
        await store.write(s)

    result = await repo.get_memory_aggregation()
    assert result["consolidation_count"] == 2
    assert result["messages_archived"] == 100


@pytest.mark.asyncio
async def test_memory_dream_aggregation(store, repo):
    s = _mem_span("memory.dream", {
        "memory.type": "dream",
        "dream.entries_processed": 80,
    }, trace_id="dream1", span_id="d01")
    await store.write(s)

    result = await repo.get_memory_aggregation()
    assert result["dream_runs"] == 1
    assert result["dream_entries_processed"] == 80


@pytest.mark.asyncio
async def test_memory_time_filter(store, repo):
    old = time.time_ns() - 86_400_000_000_000
    recent = time.time_ns() - 60_000_000_000

    s_old = _mem_span("memory.retrieve", {
        "memory.retrieved_count": 10,
    }, trace_id="old", span_id="o01", start=old)
    s_new = _mem_span("memory.retrieve", {
        "memory.retrieved_count": 20,
    }, trace_id="new", span_id="n01", start=recent)
    await store.write(s_old)
    await store.write(s_new)

    since_ns = time.time_ns() - 3_600_000_000_000
    result = await repo.get_memory_aggregation(since_ns=since_ns)
    assert result["retrieval_count"] == 1
    assert result["retrieved_messages"] == 20


@pytest.mark.asyncio
async def test_engine_get_memory_metrics():
    mock_repo = MagicMock()
    mock_repo.get_memory_aggregation = AsyncMock(return_value={
        "retrieval_count": 5,
        "retrieved_messages": 100,
        "avg_retrieval_latency_ms": 12.5,
        "consolidation_count": 2,
        "messages_archived": 200,
        "dream_runs": 1,
        "dream_entries_processed": 80,
    })
    engine = MetricsEngine(mock_repo)
    result = await engine.get_memory_metrics("all")
    assert result["retrieval_count"] == 5
    assert result["dream_runs"] == 1
    mock_repo.get_memory_aggregation.assert_called_with(None)
