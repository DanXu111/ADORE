"""OTLP HTTP exporter — sends nanobot spans to any OTLP-compatible backend."""

from __future__ import annotations

import asyncio
import time

import httpx
from loguru import logger

from nanobot.tracing.exporters.metrics import ExporterMetrics
from nanobot.tracing.exporters.otlp_mapper import OtlpSpanMapper


class OtlpExporter:
    """Lightweight OTLP exporter via HTTP/JSON POST to /v1/traces.

    No protobuf dependency. Works with Phoenix, Jaeger, Grafana Tempo,
    and any OTLP-compatible collector.
    """

    def __init__(
        self,
        endpoint: str = "http://localhost:4318/v1/traces",
        *,
        timeout_s: float = 5.0,
        max_retries: int = 3,
        headers: dict[str, str] | None = None,
    ) -> None:
        self._endpoint = endpoint
        self._timeout = timeout_s
        self._max_retries = max_retries
        self._headers = {
            "Content-Type": "application/json",
            **(headers or {}),
        }
        self._mapper = OtlpSpanMapper()
        self._client: httpx.AsyncClient | None = None
        self.metrics = ExporterMetrics()

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=self._timeout)
        return self._client

    async def export(self, span) -> None:
        payload = self._mapper.build(span)
        client = await self._get_client()
        t0 = time.monotonic()
        last_error = ""
        for attempt in range(1, self._max_retries + 1):
            try:
                resp = await client.post(
                    self._endpoint,
                    json=payload,
                    headers=self._headers,
                )
                elapsed_ms = (time.monotonic() - t0) * 1000
                if resp.status_code < 400:
                    self.metrics.record_success(elapsed_ms)
                    return
                logger.warning(
                    f"OTLP export attempt {attempt}/{self._max_retries}: "
                    f"HTTP {resp.status_code} — {resp.text[:200]}"
                )
                last_error = f"HTTP {resp.status_code}"
                if resp.status_code < 500:  # 4xx — no retry
                    self.metrics.record_failure(last_error)
                    return
            except Exception as exc:
                logger.warning(
                    f"OTLP export attempt {attempt}/{self._max_retries}: {exc}"
                )
                last_error = str(exc)
                if attempt == self._max_retries:
                    self.metrics.record_failure(last_error)
                    return
            if attempt == self._max_retries:
                self.metrics.record_failure(last_error)
                return
            await asyncio.sleep(min(2 ** (attempt - 1), 10))

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None
