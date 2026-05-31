"""Store factory — dispatches based on observability config backend."""

from __future__ import annotations

from pathlib import Path


def create_store(config) -> "TraceStore":
    """Create the trace store for the given observability config.

    Args:
        config: ObservabilityConfig instance (duck-typed — needs backend, trace_dir).
    """
    from nanobot.tracing.store import JsonlTraceStore

    backend = getattr(config, "backend", "jsonl") or "jsonl"
    trace_dir = Path(getattr(config, "trace_dir", ".")).expanduser()

    if backend == "sqlite":
        from nanobot.tracing.sqlite_store import SqliteTraceStore
        return SqliteTraceStore(trace_dir)

    return JsonlTraceStore(trace_dir)
