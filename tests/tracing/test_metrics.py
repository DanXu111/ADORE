"""Tests for MetricsAccumulator."""

from __future__ import annotations

from nanobot.tracing.metrics import MetricsAccumulator


def test_defaults():
    m = MetricsAccumulator()
    assert m.turns == 0
    assert m.iterations == 0
    assert m.llm_calls == 0
    assert m.llm_errors == 0
    assert m.tool_executions == 0
    assert m.tool_errors == 0
    assert m.total_prompt_tokens == 0
    assert m.total_completion_tokens == 0
    assert m.total_llm_latency_ns == 0
    assert m.tool_counts == {}
    assert m.model_counts == {}


def test_record_llm_call_success():
    m = MetricsAccumulator()
    m.record_llm_call(
        {"prompt_tokens": 100, "completion_tokens": 50},
        error=False,
        latency_ns=1_000_000_000,
    )
    assert m.llm_calls == 1
    assert m.llm_errors == 0
    assert m.total_prompt_tokens == 100
    assert m.total_completion_tokens == 50
    assert m.total_llm_latency_ns == 1_000_000_000


def test_record_llm_call_error():
    m = MetricsAccumulator()
    m.record_llm_call({"prompt_tokens": 200}, error=True, latency_ns=500_000_000)
    assert m.llm_calls == 1
    assert m.llm_errors == 1


def test_record_llm_call_missing_keys():
    m = MetricsAccumulator()
    m.record_llm_call({})
    assert m.total_prompt_tokens == 0
    assert m.total_completion_tokens == 0


def test_record_tool():
    m = MetricsAccumulator()
    m.record_tool("exec")
    m.record_tool("exec")
    m.record_tool("read_file")
    assert m.tool_executions == 3
    assert m.tool_errors == 0
    assert m.tool_counts == {"exec": 2, "read_file": 1}


def test_record_tool_error():
    m = MetricsAccumulator()
    m.record_tool("exec", error=True)
    assert m.tool_executions == 1
    assert m.tool_errors == 1


def test_record_model_use():
    m = MetricsAccumulator()
    m.record_model_use("claude-sonnet-4-6")
    m.record_model_use("claude-sonnet-4-6")
    m.record_model_use("gpt-5")
    assert m.model_counts == {"claude-sonnet-4-6": 2, "gpt-5": 1}


def test_snapshot():
    m = MetricsAccumulator()
    m.turns = 1
    m.iterations = 3
    m.record_llm_call(
        {"prompt_tokens": 1000, "completion_tokens": 200},
        latency_ns=2_000_000_000,
    )
    m.record_llm_call(
        {"prompt_tokens": 500, "completion_tokens": 100},
        latency_ns=1_000_000_000,
    )
    m.record_tool("exec")
    m.record_tool("read_file", error=True)

    snap = m.snapshot()
    assert snap["turns"] == 1
    assert snap["iterations"] == 3
    assert snap["llm"]["calls"] == 2
    assert snap["llm"]["errors"] == 0
    assert snap["llm"]["prompt_tokens"] == 1500
    assert snap["llm"]["completion_tokens"] == 300
    assert snap["llm"]["avg_latency_ms"] == 1500.0
    assert snap["tools"]["total"] == 2
    assert snap["tools"]["errors"] == 1
    assert snap["tools"]["by_name"] == {"exec": 1, "read_file": 1}
