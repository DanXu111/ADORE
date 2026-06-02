"""OTLP JSON span mapper — converts nanobot Span to OTLP JSON dict."""

from __future__ import annotations

from nanobot.tracing.models import Span

_KIND_MAP: dict[str, int] = {
    "INTERNAL": 1,
    "SERVER": 2,
    "CLIENT": 3,
    "PRODUCER": 4,
    "CONSUMER": 5,
}


def _to_otlp_kind(kind: str) -> int:
    return _KIND_MAP.get(kind, 1)


def _truncate_hex(hex_str: str) -> str:
    return hex_str[:16]


def _attrs_to_kv(attrs: dict) -> list[dict]:
    return [{"key": k, "value": {"stringValue": str(v)}} for k, v in attrs.items()]


class OtlpSpanMapper:
    """Stateless mapper: nanobot Span → OTLP JSON ResourceSpans payload."""

    def build(self, span: Span) -> dict:
        trace_id = _truncate_hex(span.trace_id)
        span_id = _truncate_hex(span.span_id)

        otlp_span = {
            "traceId": trace_id,
            "spanId": span_id,
            "name": span.name,
            "kind": _to_otlp_kind(span.kind),
            "startTimeUnixNano": str(span.start_time_ns),
            "endTimeUnixNano": str(span.end_time_ns),
            "status": {
                "code": span.status.code,
                "message": span.status.description,
            },
            "attributes": _attrs_to_kv(span.attributes),
            "events": [
                {
                    "timeUnixNano": str(e.timestamp_ns),
                    "name": e.name,
                    "attributes": _attrs_to_kv(e.attributes),
                }
                for e in span.events
            ],
        }

        if span.parent_span_id:
            otlp_span["parentSpanId"] = _truncate_hex(span.parent_span_id)

        return {
            "resourceSpans": [{
                "resource": {
                    "attributes": _attrs_to_kv(span.resource),
                },
                "scopeSpans": [{
                    "scope": {"name": "nanobot", "version": "0.2.0"},
                    "spans": [otlp_span],
                }],
            }],
        }
