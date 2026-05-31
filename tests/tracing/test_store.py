"""Tests for JsonlTraceStore."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from nanobot.tracing.models import Span, SpanKind, SpanStatus
from nanobot.tracing.store import JsonlTraceStore


async def test_write_single_span(tmp_path: Path):
    store_path = tmp_path / "test" / "traces.jsonl"
    store = JsonlTraceStore(store_path)
    s = Span(name="llm.call", kind=SpanKind.CLIENT, trace_id="abc", span_id="001")
    s.status = SpanStatus.ok()
    await store.write(s)
    assert store_path.exists()
    lines = store_path.read_text().strip().split("\n")
    assert len(lines) == 1
    parsed = json.loads(lines[0])
    assert parsed["name"] == "llm.call"


async def test_write_creates_parent_dir(tmp_path: Path):
    store_path = tmp_path / "deeply" / "nested" / "traces.jsonl"
    store = JsonlTraceStore(store_path)
    s = Span(name="test", kind=SpanKind.INTERNAL, trace_id="x", span_id="y")
    await store.write(s)
    assert store_path.exists()


async def test_concurrent_writes(tmp_path: Path):
    store_path = tmp_path / "concurrent" / "traces.jsonl"
    store = JsonlTraceStore(store_path)

    async def write_one(i: int):
        s = Span(name=f"span.{i}", kind=SpanKind.INTERNAL, trace_id="t", span_id=f"{i:04x}")
        await store.write(s)

    await asyncio.gather(*(write_one(i) for i in range(50)))
    lines = store_path.read_text().strip().split("\n")
    assert len(lines) == 50
    names = {json.loads(line)["name"] for line in lines}
    assert "span.0" in names
    assert "span.49" in names
