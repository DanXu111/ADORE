"""TraceCollector manages span lifecycle for a single agent turn."""

from __future__ import annotations

import json
import time
import uuid
from contextvars import ContextVar
from typing import Any

from nanobot.tracing.context import set_current
from nanobot.tracing.metrics import MetricsAccumulator
from nanobot.tracing.models import Span, SpanEvent, SpanKind, SpanStatus
from nanobot.tracing.store import TraceStore

_collector_var: ContextVar["TraceCollector | None"] = ContextVar("trace_collector", default=None)


def get_current_collector() -> TraceCollector | None:
    return _collector_var.get()


_TOOL_CATEGORY_MAP: dict[str, str] = {
    "exec": "shell",
    "shell": "shell",
    "read_file": "filesystem",
    "write_file": "filesystem",
    "edit_file": "filesystem",
    "list_dir": "filesystem",
    "grep": "filesystem",
    "find_files": "filesystem",
    "apply_patch": "filesystem",
    "web_search": "web",
    "web_fetch": "web",
    "spawn": "agent",
    "long_task": "agent",
    "complete_goal": "agent",
    "mcp": "mcp",
    "cron": "mcp",
    "message": "agent",
    "image_generation": "media",
    "run_cli_app": "shell",
}


def _tool_category(name: str) -> str:
    return _TOOL_CATEGORY_MAP.get(name, "tool")


class TraceCollector:
    def __init__(
        self,
        store: TraceStore,
        *,
        session_key: str = "",
        channel: str = "",
        model: str = "",
        provider_name: str = "",
        exporter = None,
    ) -> None:
        self._store = store
        self._session_key = session_key
        self._channel = channel
        self._model = model
        self._provider_name = provider_name
        self._exporter = exporter
        self._trace_id = uuid.uuid4().hex[:32]
        self._turn_span: Span | None = None
        self._iteration_spans: list[Span] = []
        self._open_llm_span: Span | None = None
        self._open_tool_spans: dict[str, Span] = {}
        self._llm_call_t0_ns: int = 0
        self._tool_t0_map: dict[str, int] = {}
        self._total_prompt_tokens = 0
        self._total_completion_tokens = 0
        self._tools_used: set[str] = set()
        self._had_injections = False
        self._had_subagents = False
        self._iteration_count = 0
        self.metrics = MetricsAccumulator()

    @staticmethod
    def _next_span_id() -> str:
        return uuid.uuid4().hex

    def _base_resource(self) -> dict:
        return {
            "service.name": "nanobot",
            "session.key": self._session_key,
            "channel": self._channel,
        }

    # -- turn lifecycle --------------------------------------------------------

    def start_turn(self) -> None:
        self._turn_span = Span(
            name="agent.turn",
            kind=SpanKind.INTERNAL,
            trace_id=self._trace_id,
            span_id=self._next_span_id(),
            start_time_ns=time.time_ns(),
            resource=self._base_resource(),
        )
        _collector_var.set(self)
        set_current(self._trace_id, self._turn_span.span_id)

    def add_state_events(self, state_trace: list) -> None:
        if not self._turn_span:
            return
        for entry in state_trace:
            state_name = getattr(entry, "state", None)
            name = state_name.name.lower() if state_name else "unknown"
            self._turn_span.events.append(SpanEvent(
                name=f"state.{name}",
                timestamp_ns=int(getattr(entry, "started_at", 0) * 1e9),
                attributes={
                    "duration_ms": getattr(entry, "duration_ms", 0),
                    "event": getattr(entry, "event", ""),
                    "error": getattr(entry, "error", "") or "",
                },
            ))

    def finish_turn(
        self,
        *,
        stop_reason: str = "completed",
        state_trace: list | None = None,
    ) -> None:
        if state_trace:
            self.add_state_events(state_trace)
        self.force_flush()
        if self._turn_span is None:
            return
        self._turn_span.end_time_ns = time.time_ns()
        self._turn_span.status = SpanStatus.ok()
        duration_ms = (self._turn_span.end_time_ns - self._turn_span.start_time_ns) // 1_000_000
        self._turn_span.attributes = {
            "turn.iterations": self._iteration_count,
            "turn.tools_used": sorted(self._tools_used),
            "turn.tools_count": len(self._tools_used),
            "turn.stop_reason": stop_reason,
            "turn.had_injections": self._had_injections,
            "turn.had_subagents": self._had_subagents,
            "turn.channel": self._channel,
            "turn.session_key": self._session_key,
            "turn.total_duration_ms": duration_ms,
            "turn.total_prompt_tokens": self._total_prompt_tokens,
            "turn.total_completion_tokens": self._total_completion_tokens,
        }
        self.metrics.turns += 1
        self._write_span(self._turn_span)
        self._turn_span = None
        _collector_var.set(None)

    # -- iteration lifecycle ---------------------------------------------------

    def start_iteration(self, index: int) -> None:
        self._iteration_count += 1
        span = Span(
            name=f"agent.iteration.{index}",
            kind=SpanKind.INTERNAL,
            trace_id=self._trace_id,
            span_id=self._next_span_id(),
            parent_span_id=self._turn_span.span_id if self._turn_span else None,
            start_time_ns=time.time_ns(),
            resource=self._base_resource(),
        )
        self._iteration_spans.append(span)

    def finish_iteration(self, *, is_terminal: bool = False, stop_reason: str | None = None) -> None:
        if not self._iteration_spans:
            return
        span = self._iteration_spans[-1]
        span.end_time_ns = time.time_ns()
        span.status = SpanStatus.ok()
        duration_ms = (span.end_time_ns - span.start_time_ns) // 1_000_000
        had_tools = bool(self._open_tool_spans) or (
            self._iteration_spans and self._open_tool_spans is not None
        )
        span.attributes = {
            "iteration.index": len(self._iteration_spans) - 1,
            "iteration.is_terminal": is_terminal,
            "iteration.stop_reason": stop_reason,
            "iteration.duration_ms": duration_ms,
        }
        self.metrics.iterations += 1
        self._write_span(span)

    # -- LLM call --------------------------------------------------------------

    def start_llm_call(self) -> None:
        parent_id = self._iteration_spans[-1].span_id if self._iteration_spans else None
        self._open_llm_span = Span(
            name="llm.call",
            kind=SpanKind.CLIENT,
            trace_id=self._trace_id,
            span_id=self._next_span_id(),
            parent_span_id=parent_id,
            start_time_ns=time.time_ns(),
            resource=self._base_resource(),
        )
        self._llm_call_t0_ns = self._open_llm_span.start_time_ns

    def finish_llm_call(
        self,
        usage: dict[str, int] | None = None,
        response: Any = None,
        *,
        error: bool = False,
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        streaming: bool = False,
    ) -> None:
        if self._open_llm_span is None:
            return
        span = self._open_llm_span
        self._open_llm_span = None
        span.end_time_ns = time.time_ns()
        usage = usage or {}
        latency_ns = span.end_time_ns - self._llm_call_t0_ns
        duration_ms = latency_ns // 1_000_000

        finish_reason = ""
        tool_calls_count = 0
        content = ""
        if response is not None:
            finish_reason = getattr(response, "finish_reason", "") or ""
            tool_calls = getattr(response, "tool_calls", None)
            tool_calls_count = len(tool_calls) if tool_calls else 0
            content = getattr(response, "content", None) or ""

        if error:
            span.status = SpanStatus.error("LLM call failed")
        else:
            span.status = SpanStatus.ok()

        span.attributes = {
            "llm.provider": self._provider_name,
            "llm.model": model or self._model,
            "llm.temperature": temperature,
            "llm.max_tokens": max_tokens,
            "llm.usage.prompt_tokens": usage.get("prompt_tokens", 0),
            "llm.usage.completion_tokens": usage.get("completion_tokens", 0),
            "llm.usage.total_tokens": usage.get("total_tokens", 0),
            "llm.response.finish_reason": finish_reason,
            "llm.response.tool_calls_count": tool_calls_count,
            "llm.response.content_length": len(content),
            "llm.streaming": streaming,
            "llm.duration_ms": duration_ms,
        }
        self._total_prompt_tokens += usage.get("prompt_tokens", 0)
        self._total_completion_tokens += usage.get("completion_tokens", 0)
        self.metrics.record_llm_call(usage, error=error, latency_ns=latency_ns)
        if model or self._model:
            self.metrics.record_model_use(model or self._model)
        self._write_span(span)

    # -- tool execution --------------------------------------------------------

    def start_tool(self, name: str, call_id: str, arguments: dict | None = None) -> None:
        parent_id = self._iteration_spans[-1].span_id if self._iteration_spans else None
        t0 = time.time_ns()
        span = Span(
            name="tool.exec",
            kind=SpanKind.CLIENT,
            trace_id=self._trace_id,
            span_id=self._next_span_id(),
            parent_span_id=parent_id,
            start_time_ns=t0,
            resource=self._base_resource(),
        )
        args_json = ""
        if arguments:
            try:
                args_json = json.dumps(arguments, ensure_ascii=False, default=str)
                if len(args_json) > 500:
                    args_json = args_json[:497] + "..."
            except (TypeError, ValueError):
                args_json = str(arguments)[:500]
        span.attributes = {
            "tool.name": name,
            "tool.call_id": call_id,
            "tool.arguments_json": args_json,
            "tool.category": _tool_category(name),
        }
        self._open_tool_spans[call_id] = span
        self._tool_t0_map[call_id] = t0

    def finish_tool(self, call_id: str, result: Any = None, *, error: str | None = None) -> None:
        span = self._open_tool_spans.pop(call_id, None)
        if span is None:
            return
        t0 = self._tool_t0_map.pop(call_id, time.time_ns())
        span.end_time_ns = time.time_ns()
        duration_ms = (span.end_time_ns - t0) // 1_000_000

        if error:
            span.status = SpanStatus.error(error)
            span.attributes["tool.status"] = "error"
            span.attributes["tool.error"] = error
        else:
            span.status = SpanStatus.ok()
            span.attributes["tool.status"] = "ok"

        if result is not None:
            result_str = str(result)
            span.attributes["tool.result_length"] = len(result_str)
            span.attributes["tool.result_preview"] = result_str[:200]
        span.attributes["tool.duration_ms"] = duration_ms

        tool_name = span.attributes.get("tool.name", "")
        self._tools_used.add(tool_name)
        self.metrics.record_tool(tool_name, error=bool(error))
        self._write_span(span)

    def finish_all_tools(
        self,
        results: list[Any] | None = None,
        tool_events: list[dict] | None = None,
    ) -> None:
        results = results or []
        tool_events = tool_events or []
        for i, call_id in enumerate(list(self._open_tool_spans)):
            err = None
            if i < len(tool_events) and isinstance(tool_events[i], dict):
                if tool_events[i].get("status") != "ok":
                    err = str(tool_events[i].get("detail", "Tool execution failed"))
            result = results[i] if i < len(results) else None
            self.finish_tool(call_id, result=result, error=err)

    # -- crash recovery --------------------------------------------------------

    def force_flush(self) -> None:
        for call_id in list(self._open_tool_spans):
            self.finish_tool(call_id, error="unfinished (crash/interrupt)")
        if self._open_llm_span is not None:
            self.finish_llm_call(error=True)
        for span in self._iteration_spans:
            if span.end_time_ns == 0:
                span.end_time_ns = time.time_ns()
                span.status = SpanStatus.error("unfinished (crash/interrupt)")
                span.attributes["iteration.duration_ms"] = (
                    (span.end_time_ns - span.start_time_ns) // 1_000_000
                )
                self._write_span(span)
        self._iteration_spans.clear()

    # -- internal --------------------------------------------------------------

    def write_child_span(
        self,
        name: str,
        attributes: dict,
        *,
        parent_span_id: str | None = None,
        start_time_ns: int | None = None,
        end_time_ns: int | None = None,
        kind: SpanKind = SpanKind.INTERNAL,
    ) -> str:
        now = time.time_ns()
        parent_id = parent_span_id
        if parent_id is None and self._turn_span is not None:
            parent_id = self._turn_span.span_id
        span = Span(
            name=name,
            kind=kind,
            trace_id=self._trace_id,
            span_id=self._next_span_id(),
            parent_span_id=parent_id or None,
            start_time_ns=start_time_ns or now,
            end_time_ns=end_time_ns or now,
            resource=self._base_resource(),
            status=SpanStatus.ok(),
            attributes=attributes,
        )
        self._write_span(span)
        return span.span_id

    def _write_span(self, span: Span) -> None:
        import asyncio
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        if loop.is_running():
            loop.create_task(self._store.write(span))
            if self._exporter is not None:
                loop.create_task(self._exporter.export(span))

    @property
    def trace_id(self) -> str:
        return self._trace_id

    @property
    def session_key(self) -> str:
        return self._session_key

    def mark_injection(self) -> None:
        self._had_injections = True

    def mark_subagent(self) -> None:
        self._had_subagents = True
