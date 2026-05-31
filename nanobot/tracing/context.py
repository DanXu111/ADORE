"""Trace context propagation via Python contextvars."""

from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass

_trace_id_var: ContextVar[str | None] = ContextVar("trace_id", default=None)
_span_id_var: ContextVar[str | None] = ContextVar("span_id", default=None)


@dataclass(frozen=True, slots=True)
class TraceContextSnapshot:
    trace_id: str
    span_id: str


def capture() -> TraceContextSnapshot | None:
    tid = _trace_id_var.get()
    if tid is None:
        return None
    return TraceContextSnapshot(trace_id=tid, span_id=_span_id_var.get() or "")


def set_context(snapshot: TraceContextSnapshot) -> tuple:
    t1 = _trace_id_var.set(snapshot.trace_id)
    t2 = _span_id_var.set(snapshot.span_id)
    return t1, t2


def reset_context(token: tuple) -> None:
    _trace_id_var.reset(token[0])
    _span_id_var.reset(token[1])


def get_trace_id() -> str | None:
    return _trace_id_var.get()


def set_current(trace_id: str, span_id: str) -> tuple:
    t1 = _trace_id_var.set(trace_id)
    t2 = _span_id_var.set(span_id)
    return t1, t2
