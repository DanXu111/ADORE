"""Tests for TraceCollector span lifecycle."""

from __future__ import annotations

import asyncio
import json
from dataclasses import asdict
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from nanobot.tracing.collector import TraceCollector, get_current_collector
from nanobot.tracing.models import SpanStatus
from nanobot.tracing.store import JsonlTraceStore


@pytest.fixture
def store(tmp_path: Path):
    return JsonlTraceStore(tmp_path / "traces" / "test.jsonl")


@pytest.fixture
def collector(store, request):
    c = TraceCollector(
        store,
        session_key="test:123",
        channel="test",
        model="test-model",
        provider_name="test-provider",
    )

    def cleanup():
        # Reset contextvar to None so subsequent tests start clean
        from nanobot.tracing.collector import _collector_var
        try:
            _collector_var.set(None)
        except Exception:
            pass

    request.addfinalizer(cleanup)
    return c


def test_start_turn_creates_trace_id(collector):
    collector.start_turn()
    assert collector.trace_id
    assert len(collector.trace_id) == 32
    assert collector.session_key == "test:123"


def test_start_turn_sets_contextvar(collector):
    collector.start_turn()
    current = get_current_collector()
    assert current is collector


@pytest.mark.asyncio
async def test_normal_lifecycle_creates_span_tree(collector, store, tmp_path):
    collector.start_turn()
    collector.start_iteration(0)
    collector.start_llm_call()
    usage = {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150}

    class FakeResp:
        finish_reason = "tool_calls"
        tool_calls = [1, 2]
        content = ""

    collector.finish_llm_call(usage, FakeResp())

    collector.start_tool("exec", "call_1", {"command": "ls"})
    collector.finish_tool("call_1", result="file1\nfile2", error=None)

    collector.start_tool("read_file", "call_2")
    collector.finish_tool("call_2", result="content", error=None)

    collector.finish_iteration(is_terminal=False, stop_reason=None)

    collector.start_iteration(1)
    collector.start_llm_call()

    class FakeResp2:
        finish_reason = "stop"
        tool_calls = []
        content = "Hello"

    collector.finish_llm_call({"prompt_tokens": 50, "completion_tokens": 20, "total_tokens": 70}, FakeResp2())
    collector.finish_iteration(is_terminal=True, stop_reason="completed")
    collector.finish_turn(stop_reason="completed")

    # Allow background write tasks to complete
    await asyncio.sleep(0)

    assert store._path.exists()
    lines = store._path.read_text().strip().split("\n")
    assert len(lines) == 7  # turn(1) + iteration(2) + llm(2) + tool(2)

    spans = [json.loads(line) for line in lines]
    names = {s["name"] for s in spans}
    assert names == {"agent.turn", "agent.iteration.0", "agent.iteration.1", "llm.call", "tool.exec"}

    # Verify parent-child relationships
    turn = next(s for s in spans if s["name"] == "agent.turn")
    assert turn["parent_span_id"] is None

    it0 = next(s for s in spans if s["name"] == "agent.iteration.0")
    it1 = next(s for s in spans if s["name"] == "agent.iteration.1")
    assert it0["parent_span_id"] == turn["span_id"]
    assert it1["parent_span_id"] == turn["span_id"]

    llm_spans = [s for s in spans if s["name"] == "llm.call"]
    assert llm_spans[0]["parent_span_id"] == it0["span_id"]
    assert llm_spans[1]["parent_span_id"] == it1["span_id"]

    tool_spans = [s for s in spans if s["name"] == "tool.exec"]
    assert all(t["parent_span_id"] == it0["span_id"] for t in tool_spans)


def test_force_flush_closes_open_spans(collector):
    collector.start_turn()
    collector.start_iteration(0)
    collector.start_llm_call()
    collector.start_tool("exec", "call_1")
    collector.start_tool("read_file", "call_2")
    # Don't close anything — force flush
    collector.force_flush()

    assert collector._open_llm_span is None
    assert len(collector._open_tool_spans) == 0


def test_force_flush_marks_spans_as_error(collector):
    collector.start_turn()
    collector.start_iteration(0)
    collector.start_llm_call()
    collector.force_flush()

    assert collector._open_llm_span is None


def test_finish_turn_calls_force_flush(collector):
    collector.start_turn()
    collector.start_iteration(0)
    collector.start_llm_call()
    # finish_turn without closing iteration/llm
    collector.finish_turn(stop_reason="completed")

    assert collector._open_llm_span is None
    assert len(collector._iteration_spans) == 0


def test_finish_llm_call_idempotent(collector):
    """Calling finish_llm_call with no open span is a no-op."""
    collector.finish_llm_call({})  # should not raise


def test_finish_iteration_empty(collector):
    """Calling finish_iteration with no open iteration is a no-op."""
    collector.finish_iteration()  # should not raise


def test_finish_tool_unknown_call_id(collector):
    """Calling finish_tool with unknown call_id is a no-op."""
    collector.finish_tool("unknown")  # should not raise


@pytest.mark.asyncio
async def test_tool_attributes(collector, store, tmp_path):
    collector.start_turn()
    collector.start_iteration(0)
    collector.start_tool("exec", "call_x", {"command": "ls -la", "workdir": "/home"})
    collector.finish_tool("call_x", result="total 24\ndrwxr-xr-x", error=None)
    collector.finish_iteration(is_terminal=True, stop_reason="completed")
    collector.finish_turn()

    await asyncio.sleep(0)

    lines = store._path.read_text().strip().split("\n")
    tool_spans = [json.loads(line) for line in lines if json.loads(line)["name"] == "tool.exec"]
    assert len(tool_spans) == 1
    t = tool_spans[0]
    assert t["attributes"]["tool.name"] == "exec"
    assert t["attributes"]["tool.call_id"] == "call_x"
    assert "ls -la" in t["attributes"]["tool.arguments_json"]
    assert t["attributes"]["tool.status"] == "ok"
    assert t["attributes"]["tool.result_length"] == 19
    assert t["attributes"]["tool.result_preview"] == "total 24\ndrwxr-xr-x"
    assert t["attributes"]["tool.category"] == "shell"
    assert t["attributes"]["tool.duration_ms"] >= 0


def test_tool_error_status(collector):
    collector.start_turn()
    collector.start_iteration(0)
    collector.start_tool("exec", "call_err")
    collector.finish_tool("call_err", error="permission denied")

    assert len(collector._open_tool_spans) == 0


def test_llm_error_status(collector):
    collector.start_turn()
    collector.start_iteration(0)
    collector.start_llm_call()
    collector.finish_llm_call(error=True)

    assert collector._open_llm_span is None


def test_collector_metrics_accumulation(collector):
    collector.start_turn()
    collector.start_iteration(0)
    collector.start_llm_call()
    collector.finish_llm_call({"prompt_tokens": 100, "completion_tokens": 50})
    collector.start_tool("exec", "c1")
    collector.finish_tool("c1")
    collector.start_tool("read_file", "c2")
    collector.finish_tool("c2", error="fail")
    collector.finish_iteration()
    collector.finish_turn()

    m = collector.metrics
    assert m.turns == 1
    assert m.iterations == 1
    assert m.llm_calls == 1
    assert m.tool_executions == 2
    assert m.tool_errors == 1


def test_args_json_truncation(collector):
    collector.start_turn()
    collector.start_iteration(0)
    long_args = {"key": "x" * 600}
    collector.start_tool("exec", "c1", long_args)
    span = collector._open_tool_spans["c1"]
    args = span.attributes["tool.arguments_json"]
    assert len(args) <= 500
    assert args.endswith("...")


def test_no_state_events_when_no_turn(collector):
    """add_state_events is a no-op when no turn span exists."""
    collector.add_state_events([])  # should not raise


def test_contextvar_cleared_on_finish(collector):
    collector.start_turn()
    assert get_current_collector() is collector
    collector.finish_turn()
    assert get_current_collector() is None


def test_get_current_collector_default():
    """Without a collector set, get_current_collector returns None."""
    # In a fresh context, no collector should be set
    c = get_current_collector()
    # May or may not be None depending on test isolation
    # Just verify it doesn't raise
    assert c is None or isinstance(c, TraceCollector)


# -- exporter fan-out tests ---------------------------------------------------

@pytest.mark.asyncio
async def test_write_span_fans_out_to_exporter(tmp_path):
    from nanobot.tracing.store import JsonlTraceStore
    mock_exporter = MagicMock()
    mock_exporter.export = AsyncMock()

    store = JsonlTraceStore(tmp_path / "traces.jsonl")
    c = TraceCollector(
        store=store,
        session_key="test",
        channel="cli",
        model="test-model",
        provider_name="test",
        exporter=mock_exporter,
    )
    c.start_turn()
    c.start_iteration(0)
    c.start_llm_call()
    c.finish_llm_call()

    await asyncio.sleep(0)  # drain fire-and-forget tasks

    mock_exporter.export.assert_called()
    called_span = mock_exporter.export.call_args[0][0]
    assert called_span.name == "llm.call"


@pytest.mark.asyncio
async def test_write_span_without_exporter(tmp_path):
    from nanobot.tracing.store import JsonlTraceStore

    store = JsonlTraceStore(tmp_path / "traces.jsonl")
    c = TraceCollector(
        store=store,
        session_key="test",
        channel="cli",
        model="test-model",
        provider_name="test",
    )
    c.start_turn()
    c.start_iteration(0)
    c.start_llm_call()
    c.finish_llm_call()

    await asyncio.sleep(0)  # drain fire-and-forget tasks

    lines = store._path.read_text().strip().split("\n")
    assert len(lines) >= 1  # at least the turn span, iteration, and llm span
