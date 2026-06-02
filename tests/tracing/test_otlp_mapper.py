"""Tests for OtlpSpanMapper."""

from nanobot.tracing.exporters.otlp_mapper import OtlpSpanMapper
from nanobot.tracing.models import Span, SpanEvent, SpanKind, SpanStatus


def _make_span(**overrides):
    kwargs = {
        "name": "llm.call",
        "kind": SpanKind.CLIENT,
        "trace_id": "a" * 32,
        "span_id": "b" * 32,
        "parent_span_id": "c" * 32,
        "start_time_ns": 1_000_000_000,
        "end_time_ns": 1_500_000_000,
        "status": SpanStatus.ok(),
        "attributes": {"llm.model": "claude-sonnet"},
        "resource": {"service.name": "nanobot", "session.key": "test"},
    }
    kwargs.update(overrides)
    return Span(**kwargs)


class TestOtlpSpanMapper:
    def test_maps_basic_span_to_otlp_json(self):
        mapper = OtlpSpanMapper()
        result = mapper.build(_make_span())
        rs = result["resourceSpans"][0]
        scope_span = rs["scopeSpans"][0]
        s = scope_span["spans"][0]
        assert s["name"] == "llm.call"
        assert s["kind"] == 3  # CLIENT
        assert s["startTimeUnixNano"] == "1000000000"
        assert s["endTimeUnixNano"] == "1500000000"
        assert s["status"]["code"] == 1
        assert s["status"]["message"] == ""

    def test_truncates_uuid_to_16_chars(self):
        mapper = OtlpSpanMapper()
        result = mapper.build(_make_span(trace_id="aabbccddeeff00112233445566778899",
                                          span_id="fedcba9876543210abcdef0123456789"))
        s = result["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
        assert s["traceId"] == "aabbccddeeff0011"
        assert s["spanId"] == "fedcba9876543210"
        assert s["parentSpanId"] == "c" * 16  # 32 c's → first 16

    def test_maps_span_kind_to_otlp_int(self):
        mapper = OtlpSpanMapper()
        kinds = {
            SpanKind.INTERNAL: 1,
            SpanKind.SERVER: 2,
            SpanKind.CLIENT: 3,
            SpanKind.PRODUCER: 4,
            SpanKind.CONSUMER: 5,
        }
        for kind_str, expected in kinds.items():
            result = mapper.build(_make_span(kind=kind_str))
            s = result["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
            assert s["kind"] == expected

    def test_maps_events(self):
        mapper = OtlpSpanMapper()
        span = _make_span()
        span.events = [
            SpanEvent(name="first_token", timestamp_ns=1_100_000_000,
                       attributes={"token": "hello"}),
            SpanEvent(name="tool.start", timestamp_ns=1_200_000_000,
                       attributes={"tool": "read"}),
        ]
        result = mapper.build(span)
        s = result["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
        assert len(s["events"]) == 2
        assert s["events"][0]["name"] == "first_token"
        assert s["events"][0]["timeUnixNano"] == "1100000000"

    def test_omits_parent_span_id_when_none(self):
        mapper = OtlpSpanMapper()
        result = mapper.build(_make_span(parent_span_id=None))
        s = result["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
        assert "parentSpanId" not in s

    def test_parent_span_id_when_present(self):
        mapper = OtlpSpanMapper()
        result = mapper.build(_make_span(parent_span_id="d" * 32))
        s = result["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
        assert s["parentSpanId"] == "d" * 16

    def test_attributes_converted_to_keyvalue_list(self):
        mapper = OtlpSpanMapper()
        result = mapper.build(_make_span())
        s = result["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
        attrs = s["attributes"]
        assert isinstance(attrs, list)
        assert len(attrs) == 1
        assert attrs[0]["key"] == "llm.model"
        assert attrs[0]["value"] == {"stringValue": "claude-sonnet"}

    def test_resource_maps_to_resource_attributes(self):
        mapper = OtlpSpanMapper()
        result = mapper.build(_make_span())
        rs = result["resourceSpans"][0]
        r_attrs = rs["resource"]["attributes"]
        keys = {a["key"] for a in r_attrs}
        assert "service.name" in keys
        assert "session.key" in keys

    def test_error_status_code(self):
        mapper = OtlpSpanMapper()
        result = mapper.build(_make_span(
            status=SpanStatus.error("something went wrong")
        ))
        s = result["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
        assert s["status"]["code"] == 2
        assert s["status"]["message"] == "something went wrong"

    def test_default_kind_for_unknown(self):
        mapper = OtlpSpanMapper()
        result = mapper.build(_make_span(kind="UNKNOWN_KIND"))
        s = result["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
        assert s["kind"] == 1  # defaults to INTERNAL
