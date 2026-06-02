"""Tests for LangfuseExporter."""

from __future__ import annotations

import sys
from unittest.mock import MagicMock, patch, AsyncMock

import pytest

from nanobot.tracing.models import Span, SpanKind, SpanStatus


def _make_span(name="llm.call", **kwargs):
    defaults = {
        "name": name,
        "kind": SpanKind.CLIENT,
        "trace_id": "a" * 32,
        "span_id": "b" * 32,
        "start_time_ns": 1_000_000_000,
        "end_time_ns": 1_500_000_000,
        "status": SpanStatus.ok(),
        "attributes": {"llm.model": "test"},
        "resource": {"service.name": "nanobot"},
    }
    defaults.update(kwargs)
    return Span(**defaults)


@pytest.mark.asyncio
async def test_export_records_metrics_on_success():
    MockLangfuse = MagicMock()
    mock_trace = MagicMock()
    mock_span = MagicMock()
    mock_trace.span.return_value = mock_span
    MockLangfuse.return_value.trace.return_value = mock_trace
    MockLangfuse.return_value.flush = MagicMock()

    with patch.dict(sys.modules, {"langfuse": MagicMock(Langfuse=MockLangfuse)}):
        from nanobot.tracing.exporters.langfuse_exporter import LangfuseExporter
        exporter = LangfuseExporter(
            public_key="pk-test",
            secret_key="sk-test",
        )
        await exporter.export(_make_span())

    assert exporter.metrics.success_count == 1
    assert exporter.metrics.failure_count == 0


@pytest.mark.asyncio
async def test_export_records_metrics_on_failure():
    MockLangfuse = MagicMock()
    MockLangfuse.return_value.trace.side_effect = RuntimeError("langfuse error")
    MockLangfuse.return_value.flush = MagicMock()

    with patch.dict(sys.modules, {"langfuse": MagicMock(Langfuse=MockLangfuse)}):
        from nanobot.tracing.exporters.langfuse_exporter import LangfuseExporter
        exporter = LangfuseExporter(
            public_key="pk-test",
            secret_key="sk-test",
        )
        await exporter.export(_make_span())

    assert exporter.metrics.failure_count == 1
    assert "langfuse error" in exporter.metrics.last_error


def test_import_error_when_langfuse_not_installed():
    saved = sys.modules.get("langfuse")
    try:
        sys.modules["langfuse"] = None  # trigger ImportError
        with pytest.raises(ImportError, match="langfuse"):
            from nanobot.tracing.exporters.langfuse_exporter import LangfuseExporter
            LangfuseExporter(public_key="pk", secret_key="sk")
    finally:
        if saved is not None:
            sys.modules["langfuse"] = saved
