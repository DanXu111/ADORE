"""Tests for OtlpExporter."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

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
        "attributes": {},
        "resource": {"service.name": "nanobot"},
    }
    defaults.update(kwargs)
    return Span(**defaults)


@pytest.fixture
def exporter():
    from nanobot.tracing.exporters.otlp_exporter import OtlpExporter
    return OtlpExporter(
        endpoint="http://localhost:4318/v1/traces",
        timeout_s=1.0,
        max_retries=2,
    )


@pytest.mark.asyncio
async def test_export_sends_correct_payload(exporter):
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_client = AsyncMock()
    mock_client.post.return_value = mock_resp
    mock_client.aclose = AsyncMock()

    with patch.object(exporter, "_get_client", return_value=mock_client):
        await exporter.export(_make_span())

    mock_client.post.assert_called_once()
    call_args = mock_client.post.call_args
    assert call_args.kwargs["json"]["resourceSpans"][0]["scopeSpans"][0]["spans"][0]["name"] == "llm.call"
    assert call_args.kwargs["headers"]["Content-Type"] == "application/json"


@pytest.mark.asyncio
async def test_export_records_success_metrics(exporter):
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_client = AsyncMock()
    mock_client.post.return_value = mock_resp

    with patch.object(exporter, "_get_client", return_value=mock_client):
        await exporter.export(_make_span())

    assert exporter.metrics.success_count == 1
    assert exporter.metrics.failure_count == 0


@pytest.mark.asyncio
async def test_export_records_failure_on_http_error(exporter):
    mock_resp = MagicMock()
    mock_resp.status_code = 500
    mock_client = AsyncMock()
    mock_client.post.return_value = mock_resp

    with patch.object(exporter, "_get_client", return_value=mock_client):
        await exporter.export(_make_span())

    # Retries 2 times, both fail → records 1 failure
    assert exporter.metrics.failure_count == 1


@pytest.mark.asyncio
async def test_export_no_retry_on_4xx(exporter):
    mock_resp = MagicMock()
    mock_resp.status_code = 400
    mock_client = AsyncMock()
    mock_client.post.return_value = mock_resp

    with patch.object(exporter, "_get_client", return_value=mock_client):
        await exporter.export(_make_span())

    # Should only try once, not retry on 400
    assert mock_client.post.call_count == 1
    assert exporter.metrics.failure_count == 1


@pytest.mark.asyncio
async def test_export_captures_exception_failure(exporter):
    mock_client = AsyncMock()
    mock_client.post.side_effect = ConnectionError("refused")

    with patch.object(exporter, "_get_client", return_value=mock_client):
        await exporter.export(_make_span())

    assert exporter.metrics.failure_count == 1
    assert "refused" in exporter.metrics.last_error


@pytest.mark.asyncio
async def test_export_retries_before_failing(exporter):
    mock_client = AsyncMock()
    mock_client.post.side_effect = ConnectionError("timeout")

    with patch.object(exporter, "_get_client", return_value=mock_client):
        await exporter.export(_make_span())

    # max_retries=2, so should be called 2 times
    assert mock_client.post.call_count == 2


@pytest.mark.asyncio
async def test_close_cleans_up_client(exporter):
    mock_client = AsyncMock()
    mock_client.aclose = AsyncMock()
    exporter._client = mock_client

    await exporter.close()
    mock_client.aclose.assert_called_once()
    assert exporter._client is None
