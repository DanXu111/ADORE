"""Exporter metrics — in-memory counters for exporter health monitoring."""

from __future__ import annotations

import time
from dataclasses import dataclass


@dataclass
class ExporterMetrics:
    success_count: int = 0
    failure_count: int = 0
    last_latency_ms: float = 0.0
    last_success_ts: float = 0.0
    last_error: str = ""
    last_error_ts: float = 0.0
    total_latency_ms_sum: float = 0.0

    def record_success(self, latency_ms: float) -> None:
        self.success_count += 1
        self.last_latency_ms = latency_ms
        self.last_success_ts = time.time()
        self.total_latency_ms_sum += latency_ms

    def record_failure(self, error: str) -> None:
        self.failure_count += 1
        self.last_error = error
        self.last_error_ts = time.time()

    def snapshot(self) -> dict:
        total = self.success_count + self.failure_count
        avg_latency = (
            round(self.total_latency_ms_sum / self.success_count, 2)
            if self.success_count else 0.0
        )
        return {
            "success_count": self.success_count,
            "failure_count": self.failure_count,
            "success_rate": round(self.success_count / total * 100, 1) if total else 0.0,
            "last_latency_ms": round(self.last_latency_ms, 2),
            "last_success_ts": self.last_success_ts,
            "last_error": self.last_error,
            "last_error_ts": self.last_error_ts,
            "avg_latency_ms": avg_latency,
        }
