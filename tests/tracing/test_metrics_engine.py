"""Tests for MetricsEngine — percentile calculation and time range logic."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from nanobot.tracing.metrics_engine import MetricsEngine, _calc_percentiles, _resolve_time_range


class TestTimeRangeResolution:
    def test_all_returns_none(self):
        assert _resolve_time_range("all") is None

    def test_1h_returns_approx(self):
        result = _resolve_time_range("1h")
        assert result is not None
        assert result >= 0

    def test_24h_returns_approx(self):
        result = _resolve_time_range("24h")
        assert result is not None
        assert result >= 0

    def test_7d_returns_approx(self):
        result = _resolve_time_range("7d")
        assert result is not None
        assert result >= 0  # may be 0 if system uptime < 7d

    def test_unknown_returns_none(self):
        assert _resolve_time_range("unknown") is None


class TestPercentileCalculations:
    def test_empty_list(self):
        avg, p50, p95 = _calc_percentiles([])
        assert avg == 0.0
        assert p50 == 0.0
        assert p95 == 0.0

    def test_single_value(self):
        avg, p50, p95 = _calc_percentiles([100])
        assert avg == 100.0
        assert p50 == 100.0
        assert p95 == 100.0

    def test_multiple_values(self):
        latencies = list(range(1, 101))  # 1..100
        avg, p50, p95 = _calc_percentiles(latencies)
        assert avg == 50.5
        assert p50 == 51.0
        assert p95 == 96.0

    def test_two_values(self):
        latencies = [10, 100]
        avg, p50, p95 = _calc_percentiles(latencies)
        assert avg == 55.0
        assert p50 == 100.0  # index 1 (2*50/100 = 1)
        assert p95 == 100.0  # index 1 (2*95/100 = 1)


@pytest.fixture
def mock_repo():
    return MagicMock()


@pytest.fixture
def engine(mock_repo):
    return MetricsEngine(mock_repo)


@pytest.mark.asyncio
async def test_get_global_metrics(engine, mock_repo):
    mock_repo.get_global_aggregation = AsyncMock(return_value={
        "trace_count": 10,
        "span_count": 50,
        "tool_calls": 20,
        "tool_success": 18,
        "tool_failure": 2,
        "llm_calls": 5,
        "prompt_tokens": 1000,
        "completion_tokens": 500,
        "total_tokens": 1500,
        "error_count": 2,
        "tool_latencies": [10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 110, 120, 130, 140, 150, 160, 170, 180],
    })

    result = await engine.get_global_metrics()
    assert result["trace_count"] == 10
    assert result["tool_calls"] == 20
    assert result["tool_success"] == 18
    assert result["tool_failure"] == 2
    assert result["tool_success_rate"] == 90.0
    assert result["tool_failure_rate"] == 10.0
    assert result["llm_calls"] == 5
    assert result["total_tokens"] == 1500
    assert result["avg_latency_ms"] > 0
    assert result["p50_latency_ms"] > 0
    assert result["p95_latency_ms"] > 0


@pytest.mark.asyncio
async def test_get_global_metrics_zero_tool_calls(engine, mock_repo):
    mock_repo.get_global_aggregation = AsyncMock(return_value={
        "trace_count": 1, "span_count": 2,
        "tool_calls": 0, "tool_success": 0, "tool_failure": 0,
        "llm_calls": 1, "prompt_tokens": 10, "completion_tokens": 5,
        "total_tokens": 15, "error_count": 0, "tool_latencies": [],
    })

    result = await engine.get_global_metrics()
    assert result["tool_success_rate"] == 0.0
    assert result["tool_failure_rate"] == 0.0
    assert result["avg_latency_ms"] == 0.0
    assert result["p50_latency_ms"] == 0.0
    assert result["p95_latency_ms"] == 0.0


@pytest.mark.asyncio
async def test_get_tool_metrics(engine, mock_repo):
    mock_repo.get_tool_aggregation = AsyncMock(return_value=[
        {"tool_name": "read_file", "calls": 5, "success": 4, "failure": 1,
         "avg_latency_ms": 25.0, "p95_latency_ms": 80.0},
        {"tool_name": "write_file", "calls": 2, "success": 2, "failure": 0,
         "avg_latency_ms": 15.0, "p95_latency_ms": 20.0},
    ])

    rows = await engine.get_tool_metrics()
    assert len(rows) == 2
    assert rows[0]["success_rate"] == 80.0
    assert rows[1]["success_rate"] == 100.0


@pytest.mark.asyncio
async def test_get_model_metrics_passthrough(engine, mock_repo):
    expected = [{"provider": "anthropic", "model": "claude-sonnet", "calls": 10}]
    mock_repo.get_model_aggregation = AsyncMock(return_value=expected)

    rows = await engine.get_model_metrics()
    assert rows == expected
    mock_repo.get_model_aggregation.assert_called()


@pytest.mark.asyncio
async def test_get_session_metrics_passthrough(engine, mock_repo):
    expected = {"session_key": "u1", "trace_count": 5, "tool_calls": 10,
                "llm_calls": 3, "token_usage": 5000}
    mock_repo.get_session_aggregation = AsyncMock(return_value=expected)

    result = await engine.get_session_metrics("u1")
    assert result == expected
    mock_repo.get_session_aggregation.assert_called_with("u1")


@pytest.mark.asyncio
async def test_get_latency_trend_with_time_range(engine, mock_repo):
    mock_repo.get_latency_trend = AsyncMock(return_value=[
        {"bucket_ts": 1000, "avg_latency_ms": 50.0, "count": 3},
    ])

    result = await engine.get_latency_trend("24h")
    assert len(result) == 1
    # should have called with bucket_minutes=60
    assert mock_repo.get_latency_trend.call_args[0][0] == 60


@pytest.mark.asyncio
async def test_get_token_trend_with_time_range(engine, mock_repo):
    mock_repo.get_token_trend = AsyncMock(return_value=[
        {"bucket_ts": 1000, "total_tokens": 500},
    ])

    result = await engine.get_token_trend("1h")
    assert len(result) == 1
    assert mock_repo.get_token_trend.call_args[0][0] == 5  # bucket_minutes=5 for 1h


@pytest.mark.asyncio
async def test_get_success_rate_trend(engine, mock_repo):
    mock_repo.get_success_rate_trend = AsyncMock(return_value=[
        {"bucket_ts": 1000, "total": 10, "success": 8, "failure": 2},
    ])

    result = await engine.get_success_rate_trend("7d")
    assert len(result) == 1
    assert result[0]["success_rate"] == 80.0
