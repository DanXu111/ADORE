"""Tests for tracing data models."""

from __future__ import annotations

import json
from dataclasses import asdict

from nanobot.tracing.models import Span, SpanEvent, SpanKind, SpanLink, SpanStatus


def test_span_defaults():
    s = Span(name="test", kind=SpanKind.INTERNAL, trace_id="abc", span_id="001")
    assert s.parent_span_id is None
    assert s.start_time_ns == 0
    assert s.status.code == 0
    assert s.attributes == {}
    assert s.events == []  # list[SpanEvent]
    assert s.links == []


def test_span_with_parent():
    s = Span(name="llm.call", kind=SpanKind.CLIENT, trace_id="abc", span_id="002", parent_span_id="001")
    assert s.parent_span_id == "001"


def test_span_status_ok():
    st = SpanStatus.ok()
    assert st.code == 1
    assert st.description == ""


def test_span_status_error():
    st = SpanStatus.error("something broke")
    assert st.code == 2
    assert st.description == "something broke"


def test_span_status_unset():
    st = SpanStatus.unset()
    assert st.code == 0


def test_span_event():
    ev = SpanEvent(name="first_token", timestamp_ns=1000000, attributes={"offset_ms": 100})
    assert ev.name == "first_token"
    assert ev.timestamp_ns == 1000000


def test_span_link():
    lnk = SpanLink(trace_id="abc", span_id="xyz", attributes={"rel": "spawned_by"})
    assert lnk.trace_id == "abc"
    assert lnk.span_id == "xyz"


def test_span_asdict_json():
    s = Span(name="llm.call", kind=SpanKind.CLIENT, trace_id="abc", span_id="002", parent_span_id="001")
    s.start_time_ns = 1000
    s.end_time_ns = 2000
    s.status = SpanStatus.ok()
    s.attributes = {"llm.model": "test-model", "llm.usage.prompt_tokens": 100}
    s.events = [SpanEvent(name="first_token", timestamp_ns=1500)]
    s.resource = {"service.name": "nanobot"}
    d = asdict(s)
    json_str = json.dumps(d, default=str)
    parsed = json.loads(json_str)
    assert parsed["name"] == "llm.call"
    assert parsed["kind"] == "CLIENT"
    assert parsed["attributes"]["llm.model"] == "test-model"
    assert len(parsed["events"]) == 1
