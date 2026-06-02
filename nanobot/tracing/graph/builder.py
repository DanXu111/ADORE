"""Graph builder — produces DAG DTOs from trace trees."""

from __future__ import annotations


class GraphBuilder:
    """Builds a node+edge graph view from a trace tree.

    Input: the dict returned by TraceRepository.get_trace_tree().
    Output: a graph DTO with typed nodes, positioned for a layered DAG layout.
    """

    X_GAP = 220
    Y_GAP = 120

    def build(self, trace: dict) -> dict | None:
        if trace is None:
            return None
        spans = trace.get("spans", [])
        if not spans:
            return None
        positions = self._compute_positions(spans)
        nodes = self._build_nodes(spans, positions)
        edges = self._build_edges(spans)
        return {
            "trace_id": trace["trace"]["trace_id"],
            "nodes": nodes,
            "edges": edges,
        }

    # ── classification ──────────────────────────────────────────────────

    @staticmethod
    def _classify(name: str) -> str:
        if name == "agent.turn":
            return "root"
        if name.startswith("agent.iteration."):
            return "iteration"
        if name == "llm.call":
            return "llm"
        if name.startswith("tool."):
            return "tool"
        if name.startswith("dream."):
            return "dream"
        if name.startswith("memory."):
            return "memory"
        return "other"

    # ── node data extraction ────────────────────────────────────────────

    @staticmethod
    def _extract_node_data(span: dict, node_type: str) -> dict:
        attrs = span.get("attributes", {})
        status = "ok"
        st = span.get("status", {})
        if isinstance(st, dict):
            code = st.get("code", 0)
            if code == 2:
                status = "error"
            elif code != 1:
                status = "unset"

        tool_name: str | None = None
        if node_type == "tool":
            tool_name = attrs.get("tool.name") or span["name"]

        model: str | None = None
        prompt_tokens: int | None = None
        completion_tokens: int | None = None
        total_tokens: int | None = None
        if node_type == "llm":
            model = attrs.get("llm.model")
            prompt_tokens = attrs.get("llm.usage.prompt_tokens")
            completion_tokens = attrs.get("llm.usage.completion_tokens")
            total_tokens = attrs.get("llm.usage.total_tokens")

        label = GraphBuilder._make_label(span["name"], node_type, attrs)

        return {
            "label": label,
            "name": span["name"],
            "duration_ms": span.get("duration_ms", 0),
            "status": status,
            "tool_name": tool_name,
            "model": model,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": total_tokens,
            "attributes": attrs,
        }

    @staticmethod
    def _make_label(name: str, node_type: str, attrs: dict) -> str:
        if node_type == "root":
            return "Turn"
        if node_type == "iteration":
            parts = name.rsplit(".", 1)
            return f"Iteration {parts[1]}" if len(parts) == 2 else name
        if node_type == "llm":
            model = attrs.get("llm.model", "")
            return f"LLM: {model}" if model else "LLM Call"
        if node_type == "tool":
            return attrs.get("tool.name", name)
        if node_type == "dream":
            return name.replace("dream.", "Dream: ").replace("_", " ").title()
        if node_type == "memory":
            return name.replace("memory.", "Memory: ").replace("_", " ").title()
        return name

    # ── layout ──────────────────────────────────────────────────────────

    @staticmethod
    def _compute_positions(spans: list[dict]) -> dict[str, dict]:
        id_to_parent = {s["span_id"]: s["parent_span_id"] for s in spans}
        children: dict[str | None, list[str]] = {}
        orphans: list[str] = []
        for s in spans:
            pid = s["parent_span_id"]
            if pid is not None and pid not in id_to_parent:
                orphans.append(s["span_id"])
            else:
                children.setdefault(pid, []).append(s["span_id"])

        # BFS from root(s)
        depth: dict[str, int] = {}
        order: dict[str, int] = {}
        roots = children.get(None, [])
        if not roots and spans:
            roots = [spans[0]["span_id"]]
        queue = list(roots)
        for sid in queue:
            depth[sid] = 0
        if orphans:
            queue.extend(orphans)
            for sid in orphans:
                depth[sid] = 0

        idx = 0
        while idx < len(queue):
            sid = queue[idx]
            idx += 1
            d = depth.get(sid, 0)
            child_list = children.get(sid, [])
            # order children by start_time_ns
            span_map = {s["span_id"]: s for s in spans}
            child_list.sort(key=lambda cid: span_map.get(cid, {}).get("start_time_ns", 0))
            for i, child_id in enumerate(child_list):
                depth[child_id] = d + 1
                order[child_id] = i
                queue.append(child_id)

        # Count how many siblings at each depth to centre rows
        depth_count: dict[int, int] = {}
        for sid in queue:
            d = depth.get(sid, 0)
            depth_count[d] = depth_count.get(d, -1) + 1
        # Assign sequential x per depth
        depth_next: dict[int, int] = {}
        positions: dict[str, dict] = {}
        for sid in queue:
            d = depth.get(sid, 0)
            ox = depth_next.get(d, 0)
            depth_next[d] = ox + 1
            positions[sid] = {"x": ox * GraphBuilder.X_GAP, "y": d * GraphBuilder.Y_GAP}

        return positions

    # ── node / edge lists ───────────────────────────────────────────────

    @staticmethod
    def _build_nodes(spans: list[dict], positions: dict[str, dict]) -> list[dict]:
        nodes = []
        for s in spans:
            sid = s["span_id"]
            node_type = GraphBuilder._classify(s["name"])
            data = GraphBuilder._extract_node_data(s, node_type)
            pos = positions.get(sid, {"x": 0, "y": 0})
            nodes.append({
                "id": sid,
                "type": node_type,
                "data": data,
                "position": pos,
            })
        return nodes

    @staticmethod
    def _build_edges(spans: list[dict]) -> list[dict]:
        edges = []
        span_ids = {s["span_id"] for s in spans}
        for s in spans:
            pid = s.get("parent_span_id")
            if pid and pid in span_ids:
                edges.append({
                    "id": f"{pid}->{s['span_id']}",
                    "source": pid,
                    "target": s["span_id"],
                })
        return edges
