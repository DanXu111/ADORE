"""Trace service — framework-agnostic query logic shared by aiohttp and gateway."""

from __future__ import annotations

from nanobot.tracing.graph.builder import GraphBuilder
from nanobot.tracing.repository import TraceRepository
from nanobot.tracing.timeline import TimelineBuilder


class TraceService:
    """Query layer that wraps TraceRepository + TimelineBuilder.

    No HTTP dependency — callers handle response serialization.
    """

    def __init__(self, repo: TraceRepository) -> None:
        self._repo = repo
        self._builder = TimelineBuilder()
        self._graph_builder = GraphBuilder()
        self.metrics_engine = None  # set by caller when store is available

    async def list_traces(self, limit: int = 100, offset: int = 0) -> dict:
        total = await self._repo.count_traces()
        items = await self._repo.list_recent_traces(limit=limit, offset=offset)
        return {"total": total, "items": items}

    async def get_trace(self, trace_id: str) -> dict | None:
        return await self._repo.get_trace_tree(trace_id)

    async def get_graph(self, trace_id: str) -> dict | None:
        tree = await self._repo.get_trace_tree(trace_id)
        if tree is None:
            return None
        return self._graph_builder.build(tree)

    async def get_timeline(self, trace_id: str) -> dict | None:
        tree = await self._repo.get_trace_tree(trace_id)
        if tree is None:
            return None
        return self._builder.build(tree)
