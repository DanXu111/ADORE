"""Agent observability tracing package."""

from nanobot.tracing.collector import TraceCollector, get_current_collector
from nanobot.tracing.context import capture as capture_trace_context
from nanobot.tracing.context import reset_context, set_context, set_current
from nanobot.tracing.exporters.factory import create_exporter
from nanobot.tracing.factory import create_store
from nanobot.tracing.metrics import MetricsAccumulator
from nanobot.tracing.metrics_engine import MetricsEngine
from nanobot.tracing.metrics_repository import MetricsRepository
from nanobot.tracing.models import Span, SpanEvent, SpanKind, SpanLink, SpanStatus
from nanobot.tracing.repository import TraceRepository
from nanobot.tracing.sqlite_store import SqliteTraceStore
from nanobot.tracing.store import JsonlTraceStore, TraceStore
from nanobot.tracing.timeline import TimelineBuilder
from nanobot.tracing.trace_service import TraceService

__all__ = [
    "JsonlTraceStore",
    "MetricsAccumulator",
    "MetricsEngine",
    "MetricsRepository",
    "Span",
    "SpanEvent",
    "SpanKind",
    "SpanLink",
    "SpanStatus",
    "SqliteTraceStore",
    "TimelineBuilder",
    "TraceCollector",
    "TraceHook",
    "TraceRepository",
    "TraceStore",
    "capture_trace_context",
    "create_exporter",
    "create_store",
    "get_current_collector",
    "reset_context",
    "set_context",
    "set_current",
]


def __getattr__(name: str):
    if name == "TraceHook":
        from nanobot.tracing.trace_hook import TraceHook
        return TraceHook
    raise AttributeError(f"module {name!r} has no attribute {name!r}")
