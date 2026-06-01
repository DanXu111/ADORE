"""Tests for MetricsRepository — SQL aggregation from spans table."""

from __future__ import annotations

from pathlib import Path

import pytest

from nanobot.tracing.metrics_repository import MetricsRepository
from nanobot.tracing.models import Span, SpanKind, SpanStatus
from nanobot.tracing.sqlite_store import SqliteTraceStore


@pytest.fixture
def store(tmp_path: Path):
    return SqliteTraceStore(tmp_path / "test.db")


@pytest.fixture
def repo(store):
    return MetricsRepository(store)


def _tool_span(
    trace_id="tx",
    span_id="001",
    tool_name="read_file",
    status_code=1,
    start=1_000_000,
    end=2_000_000,
    parent_id=None,
):
    s = Span(name="tool.exec", kind=SpanKind.CLIENT,
             trace_id=trace_id, span_id=span_id, parent_span_id=parent_id)
    s.start_time_ns = start
    s.end_time_ns = end
    s.attributes = {"tool.name": tool_name}
    s.status = SpanStatus.ok() if status_code == 1 else SpanStatus.error("fail")
    return s


def _llm_span(
    trace_id="tx",
    span_id="001",
    provider="anthropic",
    model="claude-sonnet",
    prompt_tokens=100,
    completion_tokens=50,
    total_tokens=150,
    start=1_000_000,
    end=2_000_000,
    parent_id=None,
):
    s = Span(name="llm.call", kind=SpanKind.CLIENT,
             trace_id=trace_id, span_id=span_id, parent_span_id=parent_id)
    s.start_time_ns = start
    s.end_time_ns = end
    s.attributes = {
        "llm.provider": provider,
        "llm.model": model,
        "llm.usage.prompt_tokens": prompt_tokens,
        "llm.usage.completion_tokens": completion_tokens,
        "llm.usage.total_tokens": total_tokens,
    }
    s.status = SpanStatus.ok()
    return s


@pytest.mark.asyncio
async def test_global_aggregation_empty(store, repo):
    result = await repo.get_global_aggregation()
    assert result["trace_count"] == 0
    assert result["span_count"] == 0
    assert result["tool_calls"] == 0
    assert result["llm_calls"] == 0
    assert result["tool_latencies"] == []


@pytest.mark.asyncio
async def test_global_aggregation_with_data(store, repo):
    await store.write(_tool_span("tx", "001", "read_file", status_code=1,
                                 start=1_000_000, end=2_000_000))
    await store.write(_tool_span("tx", "002", "write_file", status_code=2,
                                 start=2_000_000, end=5_000_000))
    await store.write(_llm_span("tx", "003", prompt_tokens=200, completion_tokens=80,
                                total_tokens=280, start=3_000_000, end=4_000_000))

    result = await repo.get_global_aggregation()
    assert result["trace_count"] == 1
    assert result["span_count"] == 3
    assert result["tool_calls"] == 2
    assert result["tool_success"] == 1
    assert result["tool_failure"] == 1
    assert result["llm_calls"] == 1
    assert result["prompt_tokens"] == 200
    assert result["completion_tokens"] == 80
    assert result["total_tokens"] == 280
    assert result["error_count"] == 1  # one tool failure
    assert len(result["tool_latencies"]) == 2
    assert result["tool_latencies"] == [1, 3]  # sorted: 1ms, 3ms


@pytest.mark.asyncio
async def test_global_aggregation_time_filter(store, repo):
    now_ns = 10_000_000_000_000
    old = now_ns - 86_400_000_000_001  # more than 24h ago
    recent = now_ns - 1_000_000_000     # 1s ago
    await store.write(_tool_span("tx1", "001", "read_file", start=old, end=old + 1_000_000))
    await store.write(_tool_span("tx2", "002", "read_file", start=recent, end=recent + 1_000_000))

    # Filter to only recent spans
    since = now_ns - 3_600_000_000_000  # 1h ago
    result = await repo.get_global_aggregation(since_ns=since)
    assert result["tool_calls"] == 1


@pytest.mark.asyncio
async def test_tool_aggregation(store, repo):
    await store.write(_tool_span("tx", "001", "read_file", status_code=1,
                                 start=1_000_000, end=2_000_000))
    await store.write(_tool_span("tx", "002", "read_file", status_code=1,
                                 start=3_000_000, end=3_500_000))
    await store.write(_tool_span("tx", "003", "write_file", status_code=2,
                                 start=5_000_000, end=7_000_000))

    rows = await repo.get_tool_aggregation()
    assert len(rows) == 2

    read_file = next(r for r in rows if r["tool_name"] == "read_file")
    assert read_file["calls"] == 2
    assert read_file["success"] == 2
    assert read_file["failure"] == 0
    assert read_file["avg_latency_ms"] > 0

    write_file = next(r for r in rows if r["tool_name"] == "write_file")
    assert write_file["calls"] == 1
    assert write_file["failure"] == 1


@pytest.mark.asyncio
async def test_model_aggregation(store, repo):
    await store.write(_llm_span("tx", "001", "anthropic", "claude-sonnet",
                                prompt_tokens=100, completion_tokens=50, total_tokens=150,
                                start=1_000_000, end=2_000_000))
    await store.write(_llm_span("tx", "002", "anthropic", "claude-sonnet",
                                prompt_tokens=200, completion_tokens=80, total_tokens=280,
                                start=3_000_000, end=5_000_000))
    await store.write(_llm_span("tx", "003", "openai", "gpt-4",
                                prompt_tokens=300, completion_tokens=100, total_tokens=400,
                                start=6_000_000, end=8_000_000))

    rows = await repo.get_model_aggregation()
    assert len(rows) == 2

    anthropic_row = next(r for r in rows if r["provider"] == "anthropic")
    assert anthropic_row["calls"] == 2
    assert anthropic_row["prompt_tokens"] == 300
    assert anthropic_row["completion_tokens"] == 130
    assert anthropic_row["total_tokens"] == 430

    openai_row = next(r for r in rows if r["provider"] == "openai")
    assert openai_row["calls"] == 1
    assert openai_row["total_tokens"] == 400


@pytest.mark.asyncio
async def test_session_aggregation(store, repo):
    resource = {"session.key": "user-a", "channel": "telegram"}
    # Write parent span first so trace record gets session_key on INSERT
    parent = Span(name="agent.turn", kind=SpanKind.INTERNAL,
                  trace_id="tx", span_id="root")
    parent.start_time_ns = 1_000_000
    parent.end_time_ns = 5_000_000
    parent.status = SpanStatus.ok()
    parent.resource = resource
    await store.write(parent)

    await store.write(_tool_span("tx", "001", "read_file",
                                 start=1_000_000, end=2_000_000))
    await store.write(_llm_span("tx", "002", total_tokens=500,
                                start=2_000_000, end=3_000_000))

    result = await repo.get_session_aggregation("user-a")
    assert result is not None
    assert result["session_key"] == "user-a"
    assert result["trace_count"] == 1
    assert result["tool_calls"] == 1
    assert result["llm_calls"] == 1
    assert result["token_usage"] == 500


@pytest.mark.asyncio
async def test_session_aggregation_not_found(store, repo):
    result = await repo.get_session_aggregation("nonexistent")
    assert result is None


@pytest.mark.asyncio
async def test_latency_trend(store, repo):
    base = 1_000_000_000_000
    for i in range(3):
        await store.write(_tool_span(f"t{i}", f"s{i}", "read_file",
                                     start=base + i * 60_000_000_000,
                                     end=base + i * 60_000_000_000 + 10_000_000))

    rows = await repo.get_latency_trend(bucket_minutes=1, since_ns=base - 1)
    assert len(rows) == 3
    assert "avg_latency_ms" in rows[0]
    assert "count" in rows[0]


@pytest.mark.asyncio
async def test_token_trend(store, repo):
    base = 1_000_000_000_000
    await store.write(_llm_span("t0", "s0", total_tokens=100,
                                start=base, end=base + 1_000_000))
    await store.write(_llm_span("t1", "s1", total_tokens=200,
                                start=base + 60_000_000_000, end=base + 61_000_000_000))

    rows = await repo.get_token_trend(bucket_minutes=1, since_ns=base - 1)
    assert len(rows) == 2
    assert "total_tokens" in rows[0]


@pytest.mark.asyncio
async def test_success_rate_trend(store, repo):
    base = 1_000_000_000_000
    await store.write(_tool_span("t0", "s0", "read_file", status_code=1,
                                 start=base, end=base + 1_000_000))
    await store.write(_tool_span("t0", "s1", "read_file", status_code=2,
                                 start=base + 1_000_000, end=base + 2_000_000))

    rows = await repo.get_success_rate_trend(bucket_minutes=1, since_ns=base - 1)
    assert len(rows) >= 1
    assert "total" in rows[0]
    assert "success" in rows[0]
    assert "failure" in rows[0]
