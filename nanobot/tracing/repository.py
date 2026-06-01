"""Trace repository — high-level query API over SqliteTraceStore."""

from __future__ import annotations

import json

from nanobot.tracing.sqlite_store import SqliteTraceStore


class TraceRepository:
    def __init__(self, store: SqliteTraceStore) -> None:
        self._store = store

    async def get_trace_tree(self, trace_id: str) -> dict | None:
        trace = await self._store.get_trace(trace_id)
        if trace is None:
            return None
        spans = await self._store.get_spans_by_trace(trace_id)
        tree = {
            "trace": trace,
            "spans": [_enrich_span(s) for s in spans],
        }
        return tree

    async def get_trace_summary(self, trace_id: str) -> dict | None:
        trace = await self._store.get_trace(trace_id)
        if trace is None:
            return None
        spans = await self._store.get_spans_by_trace(trace_id)
        llm_spans = [s for s in spans if s["name"] == "llm.call"]
        tool_spans = [s for s in spans if s["name"] == "tool.exec"]
        total_prompt = sum(
            _parse_attr_json(s, "attributes_json").get("llm.usage.prompt_tokens", 0)
            for s in llm_spans
        )
        total_completion = sum(
            _parse_attr_json(s, "attributes_json").get("llm.usage.completion_tokens", 0)
            for s in llm_spans
        )
        return {
            "trace_id": trace_id,
            "session_key": trace["session_key"],
            "channel": trace["channel"],
            "start_time_ns": trace["start_time_ns"],
            "end_time_ns": trace["end_time_ns"],
            "duration_ms": (trace["end_time_ns"] - trace["start_time_ns"]) // 1_000_000
            if trace["end_time_ns"] and trace["start_time_ns"]
            else 0,
            "span_count": trace["span_count"],
            "llm_calls": len(llm_spans),
            "tool_calls": len(tool_spans),
            "total_prompt_tokens": total_prompt,
            "total_completion_tokens": total_completion,
            "status": "ok" if trace["status_code"] == 1 else "error" if trace["status_code"] == 2 else "unset",
        }

    async def list_recent_traces(self, limit: int = 100, offset: int = 0) -> list[dict]:
        rows = await self._store.list_traces(limit=limit, offset=offset)
        return [
            {
                "trace_id": r["trace_id"],
                "session_key": r["session_key"],
                "channel": r["channel"],
                "start_time_ns": r["start_time_ns"],
                "span_count": r["span_count"],
                "duration_ms": (r["end_time_ns"] - r["start_time_ns"]) // 1_000_000
                if r["end_time_ns"] and r["start_time_ns"]
                else 0,
                "status": "ok" if r["status_code"] == 1 else "error" if r["status_code"] == 2 else "unset",
            }
            for r in rows
        ]

    async def count_traces(self) -> int:
        return await self._store.count_traces()

    async def search_traces(
        self,
        *,
        session_key: str | None = None,
        status: str | None = None,
        start_time_ns: int | None = None,
        end_time_ns: int | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict]:
        return await self._store.search_traces(
            session_key=session_key,
            status=status,
            start_time_ns=start_time_ns,
            end_time_ns=end_time_ns,
            limit=limit,
            offset=offset,
        )


def _enrich_span(row: dict) -> dict:
    return {
        "span_id": row["span_id"],
        "trace_id": row["trace_id"],
        "parent_span_id": row["parent_span_id"],
        "name": row["name"],
        "kind": row["kind"],
        "start_time_ns": row["start_time_ns"],
        "end_time_ns": row["end_time_ns"],
        "duration_ms": row["duration_ms"],
        "status": {"code": row["status_code"], "description": row["status_desc"]},
        "attributes": _parse_attr_json(row, "attributes_json"),
        "events": _parse_attr_json(row, "events_json"),
        "links": _parse_attr_json(row, "links_json"),
        "resource": _parse_attr_json(row, "resource_json"),
    }


def _parse_attr_json(row: dict, key: str):
    val = row.get(key)
    if val is None:
        return {}
    if isinstance(val, (dict, list)):
        return val
    try:
        return json.loads(val)
    except (json.JSONDecodeError, TypeError):
        return {}
