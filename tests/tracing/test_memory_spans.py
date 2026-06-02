"""Tests for memory span creation via write_child_span and memory instrumentation."""

from __future__ import annotations

import time
from unittest.mock import AsyncMock, MagicMock

import pytest

from nanobot.tracing.collector import TraceCollector
from nanobot.tracing.models import SpanKind


@pytest.fixture
def mock_store():
    store = MagicMock()
    store.write = AsyncMock()
    return store


@pytest.fixture
def collector(mock_store):
    c = TraceCollector(
        store=mock_store,
        session_key="test-session",
        channel="test",
        model="test-model",
        provider_name="test-provider",
    )
    c.start_turn()
    return c


class TestWriteChildSpan:
    def test_creates_span_returns_id(self, collector):
        span_id = collector.write_child_span("memory.retrieve", {
            "memory.type": "history",
            "memory.retrieved_count": 5,
        })
        assert span_id is not None
        assert len(span_id) == 32  # uuid4().hex

    def test_custom_parent_span_id(self, collector):
        span_id = collector.write_child_span(
            "memory.consolidate",
            {"memory.messages_archived": 10},
            parent_span_id="0000000000000001",
        )
        assert span_id is not None

    def test_custom_timestamps(self, collector):
        t0 = time.time_ns() - 1_000_000_000
        t1 = time.time_ns()
        span_id = collector.write_child_span(
            "memory.dream",
            {"entries": 80},
            start_time_ns=t0,
            end_time_ns=t1,
        )
        assert span_id is not None

    def test_llm_call_kind(self, collector):
        span_id = collector.write_child_span(
            "llm.call",
            {"llm.model": "test"},
            kind=SpanKind.CLIENT,
        )
        assert span_id is not None

    def test_empty_attributes(self, collector):
        span_id = collector.write_child_span("test.span", {})
        assert span_id is not None

    def test_returns_unique_ids(self, collector):
        id1 = collector.write_child_span("span.a", {})
        id2 = collector.write_child_span("span.b", {})
        assert id1 != id2

    def test_uses_turn_span_as_default_parent(self, collector):
        span_id = collector.write_child_span("memory.retrieve", {
            "memory.type": "history",
        })
        assert span_id is not None
