"""Tests for SqliteTraceStore."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from nanobot.tracing.models import Span, SpanKind, SpanStatus
from nanobot.tracing.sqlite_store import SqliteTraceStore


@pytest.fixture
def store(tmp_path: Path):
    s = SqliteTraceStore(tmp_path / "test.db")
    return s


def _make_span(trace_id="abc", span_id="001", parent_id=None, name="llm.call",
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
async def test_write_span_stores_row(store):
    span = _make_span()
    await store.write(span)

    row = await store.get_span("001")
    assert row is not None
    assert row["span_id"] == "001"
    assert row["name"] == "llm.call"
    assert row["kind"] == "CLIENT"
    assert row["status_code"] == 1


@pytest.mark.asyncio
async def test_write_updates_traces_table(store):
    span = _make_span(trace_id="trace-x", resource={"session.key": "s1", "channel": "cli"})
    await store.write(span)

    trace = await store.get_trace("trace-x")
    assert trace is not None
    assert trace["trace_id"] == "trace-x"
    assert trace["session_key"] == "s1"
    assert trace["channel"] == "cli"
    assert trace["span_count"] == 1


@pytest.mark.asyncio
async def test_concurrent_writes(store):
    async def write_one(i: int):
        span = _make_span(trace_id=f"trace-{i:03d}", span_id=f"{i:016x}")
        await store.write(span)

    await asyncio.gather(*(write_one(i) for i in range(50)))

    traces = await store.list_traces(limit=100)
    assert len(traces) == 50


@pytest.mark.asyncio
async def test_get_span_not_found(store):
    assert await store.get_span("nonexistent") is None


@pytest.mark.asyncio
async def test_get_trace_not_found(store):
    assert await store.get_trace("nonexistent") is None


@pytest.mark.asyncio
async def test_list_traces_pagination(store):
    for i in range(10):
        span = _make_span(trace_id=f"trace-{i:03d}", span_id=f"{i:016x}", start=1000 + i * 100)
        await store.write(span)

    page1 = await store.list_traces(limit=4, offset=0)
    page2 = await store.list_traces(limit=4, offset=4)
    page3 = await store.list_traces(limit=4, offset=8)

    assert len(page1) == 4
    assert len(page2) == 4
    assert len(page3) == 2
    # Should be ordered by start_time_ns DESC
    ids_page1 = {t["trace_id"] for t in page1}
    ids_page2 = {t["trace_id"] for t in page2}
    assert ids_page1.isdisjoint(ids_page2)


@pytest.mark.asyncio
async def test_search_by_session(store):
    span = _make_span(trace_id="t1", span_id="s1", resource={"session.key": "user-a"})
    await store.write(span)
    span = _make_span(trace_id="t2", span_id="s2", resource={"session.key": "user-b"})
    await store.write(span)

    results = await store.search_traces(session_key="user-a")
    assert len(results) == 1
    assert results[0]["trace_id"] == "t1"


@pytest.mark.asyncio
async def test_search_by_status(store):
    span = _make_span(trace_id="t1", span_id="s1")
    span.status = SpanStatus.ok()
    await store.write(span)
    span = _make_span(trace_id="t2", span_id="s2")
    span.status = SpanStatus.error("fail")
    await store.write(span)

    ok_results = await store.search_traces(status="ok")
    assert len(ok_results) == 1
    assert ok_results[0]["trace_id"] == "t1"

    err_results = await store.search_traces(status="error")
    assert len(err_results) == 1
    assert err_results[0]["trace_id"] == "t2"


@pytest.mark.asyncio
async def test_search_by_time_range(store):
    span = _make_span(trace_id="t1", span_id="s1", start=1000, end=2000)
    await store.write(span)
    span = _make_span(trace_id="t2", span_id="s2", start=3000, end=4000)
    await store.write(span)

    results = await store.search_traces(start_time_ns=2000, end_time_ns=5000)
    assert len(results) == 1
    assert results[0]["trace_id"] == "t2"


@pytest.mark.asyncio
async def test_get_spans_by_trace(store):
    await store.write(_make_span(trace_id="tx", span_id="001", name="agent.turn",
                                  kind=SpanKind.INTERNAL, parent_id=None))
    await store.write(_make_span(trace_id="tx", span_id="002", name="agent.iteration.0",
                                  kind=SpanKind.INTERNAL, parent_id="001"))
    await store.write(_make_span(trace_id="tx", span_id="003", name="llm.call",
                                  kind=SpanKind.CLIENT, parent_id="002"))

    spans = await store.get_spans_by_trace("tx")
    assert len(spans) == 3
    names = {s["name"] for s in spans}
    assert names == {"agent.turn", "agent.iteration.0", "llm.call"}
    # Ordered by start_time_ns
    assert spans[0]["span_id"] == "001"
    assert spans[-1]["span_id"] == "003"
