"""Tests for TraceRepository."""

from __future__ import annotations

from pathlib import Path

import pytest

from nanobot.tracing.models import Span, SpanKind, SpanStatus
from nanobot.tracing.repository import TraceRepository
from nanobot.tracing.sqlite_store import SqliteTraceStore


@pytest.fixture
def store(tmp_path: Path):
    return SqliteTraceStore(tmp_path / "test.db")


@pytest.fixture
def repo(store):
    return TraceRepository(store)


def _span(trace_id, span_id, parent_id=None, name="llm.call",
          kind=SpanKind.CLIENT, start=1000, end=2000, attrs=None, resource=None):
    s = Span(name=name, kind=kind, trace_id=trace_id, span_id=span_id,
             parent_span_id=parent_id)
    s.start_time_ns = start
    s.end_time_ns = end
    s.status = SpanStatus.ok()
    if attrs:
        s.attributes = attrs
    if resource:
        s.resource = resource
    return s


@pytest.mark.asyncio
async def test_get_trace_tree(store, repo):
    await store.write(_span("tx", "001", name="agent.turn", kind=SpanKind.INTERNAL,
                             resource={"session.key": "u1", "channel": "cli"}))
    await store.write(_span("tx", "002", parent_id="001", name="agent.iteration.0",
                             kind=SpanKind.INTERNAL))
    await store.write(_span("tx", "003", parent_id="002", name="llm.call",
                             attrs={"llm.usage.prompt_tokens": 100}))

    tree = await repo.get_trace_tree("tx")
    assert tree is not None
    assert tree["trace"]["trace_id"] == "tx"
    assert len(tree["spans"]) == 3
    assert tree["spans"][0]["parent_span_id"] is None  # turn span


@pytest.mark.asyncio
async def test_get_trace_summary(store, repo):
    # Use nanosecond timestamps: 1_000_000 ns = 1 ms
    t0 = 1_000_000
    t1 = 5_000_000
    await store.write(_span("tx", "001", name="agent.turn", kind=SpanKind.INTERNAL,
                             start=t0, end=t1,
                             resource={"session.key": "u1", "channel": "telegram"}))
    await store.write(_span("tx", "002", parent_id="001", name="llm.call",
                             start=t0 + 100_000, end=t0 + 300_000,
                             attrs={"llm.usage.prompt_tokens": 500, "llm.usage.completion_tokens": 80}))
    await store.write(_span("tx", "003", parent_id="001", name="tool.exec",
                             start=t0 + 400_000, end=t0 + 600_000))
    await store.write(_span("tx", "004", parent_id="001", name="tool.exec",
                             start=t0 + 700_000, end=t0 + 900_000))

    summary = await repo.get_trace_summary("tx")
    assert summary is not None
    assert summary["trace_id"] == "tx"
    assert summary["session_key"] == "u1"
    assert summary["channel"] == "telegram"
    assert summary["duration_ms"] == 4  # (5000000-1000000)//1_000_000
    assert summary["span_count"] == 4
    assert summary["llm_calls"] == 1
    assert summary["tool_calls"] == 2
    assert summary["total_prompt_tokens"] == 500
    assert summary["total_completion_tokens"] == 80
    assert summary["status"] == "ok"


@pytest.mark.asyncio
async def test_list_recent_traces(store, repo):
    for i in range(5):
        await store.write(_span(f"t{i}", f"s{i}", start=1000 + i * 100,
                                 resource={"session.key": "u1"}))

    results = await repo.list_recent_traces(limit=3)
    assert len(results) == 3
    # Most recent first (highest start_time_ns)
    assert results[0]["trace_id"] == "t4"


@pytest.mark.asyncio
async def test_get_trace_tree_missing(store, repo):
    tree = await repo.get_trace_tree("nonexistent")
    assert tree is None


@pytest.mark.asyncio
async def test_get_trace_summary_missing(store, repo):
    summary = await repo.get_trace_summary("nonexistent")
    assert summary is None
