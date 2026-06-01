"""Timeline builder — produces Phoenix-style trace timeline DTOs."""

from __future__ import annotations


class TimelineBuilder:
    """Builds a flat timeline view from a trace tree.

    Input: the dict returned by TraceRepository.get_trace_tree().
    Output: a timeline DTO with summary aggregation and depth-ordered tracks.
    """

    def build(self, trace: dict) -> dict | None:
        if trace is None:
            return None
        spans = trace.get("spans", [])
        if not spans:
            return None
        root = self._find_root_span(spans)
        total_duration_ms = (root["end_time_ns"] - root["start_time_ns"]) // 1_000_000
        depth_map = self._compute_depth_map(spans)
        tracks = self._build_tracks(spans, root["start_time_ns"], depth_map)
        summary = self._compute_summary(spans, total_duration_ms)
        return {
            "trace_id": trace["trace"]["trace_id"],
            "total_duration_ms": total_duration_ms,
            "summary": summary,
            "tracks": tracks,
        }

    @staticmethod
    def _find_root_span(spans: list[dict]) -> dict:
        """Return the span with parent_span_id is None.

        Falls back to earliest start_time_ns if multiple roots (should not happen).
        """
        roots = [s for s in spans if s["parent_span_id"] is None]
        if len(roots) == 1:
            return roots[0]
        return min(spans, key=lambda s: s["start_time_ns"])

    @staticmethod
    def _compute_depth_map(spans: list[dict]) -> dict[str, int]:
        """Compute depth for each span by walking parent_span_id chain.

        Root spans (no parent or parent not in this trace) get depth 0.
        """
        id_to_parent = {s["span_id"]: s["parent_span_id"] for s in spans}
        depth: dict[str, int] = {}

        def _get_depth(span_id: str) -> int:
            if span_id in depth:
                return depth[span_id]
            parent = id_to_parent.get(span_id)
            d = 0 if (parent is None or parent not in id_to_parent) else _get_depth(parent) + 1
            depth[span_id] = d
            return d

        for s in spans:
            _get_depth(s["span_id"])
        return depth

    @staticmethod
    def _build_tracks(spans: list[dict], root_start_ns: int, depth_map: dict[str, int]) -> list[dict]:
        tracks = []
        for s in spans:
            status_code = s.get("status", {}).get("code", 0)
            if status_code == 1:
                status_str = "OK"
            elif status_code == 2:
                status_str = "ERROR"
            else:
                status_str = "UNSET"
            tracks.append({
                "span_id": s["span_id"],
                "parent_span_id": s["parent_span_id"],
                "depth": depth_map.get(s["span_id"], 0),
                "name": s["name"],
                "start_offset_ms": (s["start_time_ns"] - root_start_ns) // 1_000_000,
                "duration_ms": s["duration_ms"],
                "status": status_str,
            })
        return tracks

    @staticmethod
    def _compute_summary(spans: list[dict], total_duration_ms: int) -> dict:
        llm_spans = [s for s in spans if s["name"] == "llm.call"]
        tool_spans = [s for s in spans if s["name"].startswith("tool.")]
        memory_spans = [s for s in spans if s["name"].startswith("memory.")]
        error_count = sum(1 for s in spans if s.get("status", {}).get("code") == 2)

        llm_time_ms = sum(s["duration_ms"] for s in llm_spans)
        tool_time_ms = sum(s["duration_ms"] for s in tool_spans)
        memory_time_ms = sum(s["duration_ms"] for s in memory_spans)
        overhead_ms = total_duration_ms - llm_time_ms - tool_time_ms - memory_time_ms
        if overhead_ms < 0:
            overhead_ms = 0

        total_tokens = 0
        for s in llm_spans:
            attrs = s.get("attributes", {})
            total_tokens += attrs.get("llm.usage.total_tokens", 0)

        return {
            "llm_time_ms": llm_time_ms,
            "tool_time_ms": tool_time_ms,
            "memory_time_ms": memory_time_ms,
            "overhead_ms": overhead_ms,
            "llm_calls": len(llm_spans),
            "tool_calls": len(tool_spans),
            "memory_calls": len(memory_spans),
            "error_count": error_count,
            "total_tokens": total_tokens,
        }
