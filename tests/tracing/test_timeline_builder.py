"""Tests for TimelineBuilder."""

from __future__ import annotations

import pytest

from nanobot.tracing.timeline import TimelineBuilder


def _make_trace_tree(spans):
    return {
        "trace": {"trace_id": "test-trace", "session_key": "u1"},
        "spans": spans,
    }


def _span(span_id, parent_id, name, start_ns, end_ns, status_code=1, attrs=None):
    return {
        "span_id": span_id,
        "trace_id": "test-trace",
        "parent_span_id": parent_id,
        "name": name,
        "kind": "INTERNAL" if name == "agent.turn" else "CLIENT",
        "start_time_ns": start_ns,
        "end_time_ns": end_ns,
        "duration_ms": (end_ns - start_ns) // 1_000_000,
        "status": {"code": status_code, "description": ""},
        "attributes": attrs or {},
        "events": [],
        "links": [],
        "resource": {},
    }


class TestTimelineBuilder:
    def test_build_simple_tree(self):
        builder = TimelineBuilder()
        spans = [
            _span("root", None, "agent.turn", 1_000_000, 10_000_000),
            _span("llm1", "root", "llm.call", 1_500_000, 5_000_000),
            _span("tool1", "root", "tool.exec", 5_500_000, 7_000_000),
        ]
        result = builder.build(_make_trace_tree(spans))
        assert result["trace_id"] == "test-trace"
        assert result["total_duration_ms"] == 9
        assert len(result["tracks"]) == 3

    def test_depth_computation(self):
        builder = TimelineBuilder()
        spans = [
            _span("root", None, "agent.turn", 1_000_000, 10_000_000),
            _span("a", "root", "agent.iteration", 1_100_000, 9_000_000),
            _span("b", "a", "llm.call", 1_200_000, 5_000_000),
            _span("c", "b", "tool.exec", 3_000_000, 4_000_000),
        ]
        result = builder.build(_make_trace_tree(spans))
        depths = {t["span_id"]: t["depth"] for t in result["tracks"]}
        assert depths["root"] == 0
        assert depths["a"] == 1
        assert depths["b"] == 2
        assert depths["c"] == 3

    def test_start_offset(self):
        builder = TimelineBuilder()
        spans = [
            _span("root", None, "agent.turn", 10_000_000, 20_000_000),
            _span("child1", "root", "llm.call", 12_000_000, 14_000_000),
        ]
        result = builder.build(_make_trace_tree(spans))
        offsets = {t["span_id"]: t["start_offset_ms"] for t in result["tracks"]}
        assert offsets["root"] == 0
        assert offsets["child1"] == 2

    def test_summary_aggregation(self):
        builder = TimelineBuilder()
        spans = [
            _span("root", None, "agent.turn", 1_000_000, 10_000_000),
            _span("llm1", "root", "llm.call", 1_500_000, 5_000_000),
            _span("llm2", "root", "llm.call", 6_000_000, 8_000_000),
            _span("tool1", "root", "tool.exec", 3_000_000, 4_000_000),
            _span("tool2", "root", "tool.fetch", 7_000_000, 7_500_000),
            _span("mem1", "root", "memory.consolidate", 8_500_000, 9_500_000),
        ]
        result = builder.build(_make_trace_tree(spans))
        s = result["summary"]
        assert s["llm_time_ms"] == 5   # 3ms + 2ms
        assert s["tool_time_ms"] == 1  # 1ms + 0ms
        assert s["memory_time_ms"] == 1
        assert s["llm_calls"] == 2
        assert s["tool_calls"] == 2
        assert s["memory_calls"] == 1

    def test_overhead_clamped_to_zero(self):
        builder = TimelineBuilder()
        spans = [
            _span("root", None, "agent.turn", 1_000_000, 2_000_000),
            _span("llm1", "root", "llm.call", 1_000_000, 3_000_000),
        ]
        result = builder.build(_make_trace_tree(spans))
        assert result["summary"]["overhead_ms"] == 0

    def test_error_count(self):
        builder = TimelineBuilder()
        spans = [
            _span("root", None, "agent.turn", 1_000_000, 10_000_000),
            _span("llm1", "root", "llm.call", 1_500_000, 3_000_000, status_code=2),
            _span("llm2", "root", "llm.call", 4_000_000, 6_000_000, status_code=2),
            _span("tool1", "root", "tool.exec", 7_000_000, 8_000_000),
        ]
        result = builder.build(_make_trace_tree(spans))
        assert result["summary"]["error_count"] == 2

    def test_token_aggregation(self):
        builder = TimelineBuilder()
        spans = [
            _span("root", None, "agent.turn", 1_000_000, 10_000_000),
            _span("llm1", "root", "llm.call", 1_000_000, 2_000_000,
                  attrs={"llm.usage.total_tokens": 100}),
            _span("llm2", "root", "llm.call", 3_000_000, 4_000_000,
                  attrs={"llm.usage.total_tokens": 200}),
        ]
        result = builder.build(_make_trace_tree(spans))
        assert result["summary"]["total_tokens"] == 300

    def test_empty_spans(self):
        builder = TimelineBuilder()
        assert builder.build({"trace": {"trace_id": "t"}, "spans": []}) is None

    def test_none_input(self):
        builder = TimelineBuilder()
        assert builder.build(None) is None

    def test_multiple_roots_fallback(self):
        builder = TimelineBuilder()
        spans = [
            _span("a", None, "a", 5_000_000, 10_000_000),
            _span("b", None, "b", 1_000_000, 4_000_000),
        ]
        result = builder.build(_make_trace_tree(spans))
        # Fallback picks the earliest-start span as root (span "b")
        assert result["total_duration_ms"] == (4_000_000 - 1_000_000) // 1_000_000
