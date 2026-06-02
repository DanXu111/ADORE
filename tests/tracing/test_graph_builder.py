"""Tests for GraphBuilder."""

from __future__ import annotations

from nanobot.tracing.graph.builder import GraphBuilder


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


class TestGraphBuilder:
    def test_build_simple_tree(self):
        builder = GraphBuilder()
        spans = [
            _span("root", None, "agent.turn", 1_000_000, 10_000_000),
            _span("llm1", "root", "llm.call", 1_500_000, 5_000_000),
            _span("tool1", "root", "tool.exec", 5_500_000, 7_000_000),
        ]
        result = builder.build(_make_trace_tree(spans))
        assert result["trace_id"] == "test-trace"
        assert len(result["nodes"]) == 3
        assert len(result["edges"]) == 2
        types = {n["type"] for n in result["nodes"]}
        assert types == {"root", "llm", "tool"}

    def test_classify_all_types(self):
        cases = [
            ("agent.turn", "root"),
            ("agent.iteration.0", "iteration"),
            ("agent.iteration.1", "iteration"),
            ("agent.iteration.42", "iteration"),
            ("llm.call", "llm"),
            ("tool.exec", "tool"),
            ("tool.fetch", "tool"),
            ("dream.analysis", "dream"),
            ("dream.execution", "dream"),
            ("memory.retrieve", "memory"),
            ("memory.consolidate", "memory"),
            ("unknown.span", "other"),
            ("custom_span", "other"),
        ]
        for name, expected in cases:
            assert GraphBuilder._classify(name) == expected, f"{name} -> {expected}"

    def test_node_data_extraction(self):
        builder = GraphBuilder()
        spans = [
            _span("root", None, "agent.turn", 1_000_000, 5_000_000),
            _span("llm1", "root", "llm.call", 1_200_000, 4_000_000,
                  attrs={"llm.model": "claude-sonnet", "llm.usage.prompt_tokens": 100,
                         "llm.usage.completion_tokens": 50, "llm.usage.total_tokens": 150}),
            _span("tool1", "root", "tool.exec", 1_500_000, 2_000_000,
                  attrs={"tool.name": "read_file"}),
        ]
        result = builder.build(_make_trace_tree(spans))
        nodes = {n["type"]: n["data"] for n in result["nodes"]}

        assert nodes["llm"]["model"] == "claude-sonnet"
        assert nodes["llm"]["prompt_tokens"] == 100
        assert nodes["llm"]["completion_tokens"] == 50
        assert nodes["llm"]["total_tokens"] == 150
        assert nodes["tool"]["tool_name"] == "read_file"
        assert nodes["root"]["label"] == "Turn"

    def test_layout_positions(self):
        builder = GraphBuilder()
        spans = [
            _span("root", None, "agent.turn", 1_000_000, 10_000_000),
            _span("a", "root", "agent.iteration.0", 1_100_000, 9_000_000),
            _span("b", "a", "llm.call", 1_200_000, 5_000_000),
            _span("c", "a", "tool.exec", 5_500_000, 7_000_000),
        ]
        result = builder.build(_make_trace_tree(spans))
        pos = {n["id"]: n["position"] for n in result["nodes"]}
        assert pos["root"]["y"] == 0
        assert pos["a"]["y"] == builder.Y_GAP
        assert pos["b"]["y"] == builder.Y_GAP * 2
        assert pos["c"]["y"] == builder.Y_GAP * 2
        # Siblings at same depth
        assert pos["b"]["y"] == pos["c"]["y"]
        assert pos["b"]["x"] != pos["c"]["x"]

    def test_orphan_span(self):
        builder = GraphBuilder()
        spans = [
            _span("root", None, "agent.turn", 1_000_000, 10_000_000),
            _span("orphan", "nonexistent_parent", "llm.call", 2_000_000, 3_000_000),
        ]
        result = builder.build(_make_trace_tree(spans))
        assert result is not None
        assert len(result["nodes"]) == 2
        # Edge should NOT exist for orphan since parent is not in tree
        assert len(result["edges"]) == 0

    def test_empty_spans(self):
        builder = GraphBuilder()
        assert builder.build({"trace": {"trace_id": "t"}, "spans": []}) is None

    def test_none_input(self):
        builder = GraphBuilder()
        assert builder.build(None) is None

    def test_error_status_node(self):
        builder = GraphBuilder()
        spans = [
            _span("root", None, "agent.turn", 1_000_000, 5_000_000),
            _span("bad", "root", "llm.call", 1_500_000, 3_000_000, status_code=2),
        ]
        result = builder.build(_make_trace_tree(spans))
        statuses = {n["id"]: n["data"]["status"] for n in result["nodes"]}
        assert statuses["root"] == "ok"
        assert statuses["bad"] == "error"
