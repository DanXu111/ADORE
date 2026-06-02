"""Metrics engine — computes derived metrics from repository aggregation data."""

from __future__ import annotations

import time

from nanobot.tracing.metrics_repository import MetricsRepository


class MetricsEngine:
    def __init__(self, repo: MetricsRepository) -> None:
        self._repo = repo

    async def get_global_metrics(self, time_range: str = "all") -> dict:
        since_ns = _resolve_time_range(time_range)
        agg = await self._repo.get_global_aggregation(since_ns)
        tool_calls = agg["tool_calls"]
        tool_success = agg["tool_success"]
        tool_failure = agg["tool_failure"]
        tool_success_rate = round(tool_success / tool_calls * 100, 1) if tool_calls else 0
        tool_failure_rate = round(tool_failure / tool_calls * 100, 1) if tool_calls else 0
        avg_latency, p50_latency, p95_latency = _calc_percentiles(agg["tool_latencies"])
        return {
            "trace_count": agg["trace_count"],
            "span_count": agg["span_count"],
            "tool_calls": tool_calls,
            "tool_success": tool_success,
            "tool_failure": tool_failure,
            "tool_success_rate": tool_success_rate,
            "tool_failure_rate": tool_failure_rate,
            "llm_calls": agg["llm_calls"],
            "prompt_tokens": agg["prompt_tokens"],
            "completion_tokens": agg["completion_tokens"],
            "total_tokens": agg["total_tokens"],
            "error_count": agg["error_count"],
            "avg_latency_ms": avg_latency,
            "p50_latency_ms": p50_latency,
            "p95_latency_ms": p95_latency,
        }

    async def get_tool_metrics(self, time_range: str = "all") -> list[dict]:
        since_ns = _resolve_time_range(time_range)
        rows = await self._repo.get_tool_aggregation(since_ns)
        for r in rows:
            r["success_rate"] = (
                round(r["success"] / r["calls"] * 100, 1) if r["calls"] else 0
            )
        return rows

    async def get_model_metrics(self, time_range: str = "all") -> list[dict]:
        since_ns = _resolve_time_range(time_range)
        return await self._repo.get_model_aggregation(since_ns)

    async def get_session_metrics(self, session_key: str) -> dict | None:
        return await self._repo.get_session_aggregation(session_key)

    async def get_latency_trend(self, time_range: str = "24h") -> list[dict]:
        since_ns = _require_since(time_range)
        bucket = _trend_bucket_minutes(time_range)
        return await self._repo.get_latency_trend(bucket, since_ns)

    async def get_token_trend(self, time_range: str = "24h") -> list[dict]:
        since_ns = _require_since(time_range)
        bucket = _trend_bucket_minutes(time_range)
        return await self._repo.get_token_trend(bucket, since_ns)

    async def get_success_rate_trend(self, time_range: str = "24h") -> list[dict]:
        since_ns = _require_since(time_range)
        bucket = _trend_bucket_minutes(time_range)
        rows = await self._repo.get_success_rate_trend(bucket, since_ns)
        for r in rows:
            r["success_rate"] = (
                round(r["success"] / r["total"] * 100, 1) if r["total"] else 0
            )
        return rows

    async def get_memory_metrics(self, time_range: str = "all") -> dict:
        since_ns = _resolve_time_range(time_range)
        return await self._repo.get_memory_aggregation(since_ns)


def _resolve_time_range(time_range: str) -> int | None:
    now_ns = time.time_ns()
    if time_range == "1h":
        return now_ns - 3_600_000_000_000
    if time_range == "24h":
        return now_ns - 86_400_000_000_000
    if time_range == "7d":
        return now_ns - 604_800_000_000_000
    return None


def _require_since(time_range: str) -> int:
    since = _resolve_time_range(time_range)
    if since is None:
        return _resolve_time_range("24h")
    return since


def _trend_bucket_minutes(time_range: str) -> int:
    if time_range == "1h":
        return 5
    if time_range == "24h":
        return 60
    return 360


def _calc_percentiles(sorted_latencies: list[int]) -> tuple[float, float, float]:
    if not sorted_latencies:
        return 0.0, 0.0, 0.0
    avg = round(sum(sorted_latencies) / len(sorted_latencies), 1)
    p50 = _pctl(sorted_latencies, 50)
    p95 = _pctl(sorted_latencies, 95)
    return avg, p50, p95


def _pctl(sorted_vals: list[int], pct: int) -> float:
    if not sorted_vals:
        return 0.0
    idx = int(len(sorted_vals) * pct / 100.0)
    return float(sorted_vals[min(idx, len(sorted_vals) - 1)])
