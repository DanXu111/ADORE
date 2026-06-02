"""Langfuse exporter — uses langfuse Python SDK (non-OTLP protocol)."""

from __future__ import annotations

import time

from loguru import logger

from nanobot.tracing.exporters.metrics import ExporterMetrics

try:
    import langfuse  # noqa: F401
    _HAS_LANGFUSE = True
except ImportError:
    _HAS_LANGFUSE = False


class LangfuseExporter:
    """Exports spans to Langfuse using the official SDK."""

    def __init__(
        self,
        public_key: str,
        secret_key: str,
        *,
        host: str = "https://cloud.langfuse.com",
    ) -> None:
        if not _HAS_LANGFUSE:
            raise ImportError(
                "langfuse package is required for Langfuse exporter. "
                "Install with: pip install langfuse"
            )
        from langfuse import Langfuse  # noqa: F811

        self._client = Langfuse(
            public_key=public_key,
            secret_key=secret_key,
            host=host,
        )
        self.metrics = ExporterMetrics()

    async def export(self, span) -> None:
        try:
            t0 = time.monotonic()
            lf_trace = self._client.trace(
                id=span.trace_id,
                name=f"nanobot-{span.trace_id[:8]}",
            )
            start_s = span.start_time_ns / 1e9 if span.start_time_ns else None
            end_s = span.end_time_ns / 1e9 if span.end_time_ns else None
            lf_span = lf_trace.span(
                id=span.span_id,
                name=span.name,
                parent_span_id=span.parent_span_id,
                start_time=start_s,
                end_time=end_s,
                metadata=span.attributes,
            )
            lf_span.end()
            self._client.flush()
            elapsed_ms = (time.monotonic() - t0) * 1000
            self.metrics.record_success(elapsed_ms)
        except Exception as exc:
            logger.warning(f"Langfuse export failed: {exc}")
            self.metrics.record_failure(str(exc))

    async def close(self) -> None:
        self._client.flush()
