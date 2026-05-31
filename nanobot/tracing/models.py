"""Span data models compatible with OpenTelemetry semantics."""

from __future__ import annotations

from dataclasses import dataclass, field


class SpanKind:
    INTERNAL = "INTERNAL"
    CLIENT = "CLIENT"
    SERVER = "SERVER"
    PRODUCER = "PRODUCER"
    CONSUMER = "CONSUMER"


@dataclass(slots=True)
class SpanStatus:
    code: int = 0
    description: str = ""

    @classmethod
    def unset(cls) -> SpanStatus:
        return cls(code=0, description="")

    @classmethod
    def ok(cls) -> SpanStatus:
        return cls(code=1, description="")

    @classmethod
    def error(cls, description: str = "") -> SpanStatus:
        return cls(code=2, description=description)


@dataclass(slots=True)
class SpanEvent:
    name: str
    timestamp_ns: int
    attributes: dict = field(default_factory=dict)


@dataclass(slots=True)
class SpanLink:
    trace_id: str
    span_id: str
    attributes: dict = field(default_factory=dict)


@dataclass(slots=True)
class Span:
    name: str
    kind: str
    trace_id: str
    span_id: str
    parent_span_id: str | None = None
    start_time_ns: int = 0
    end_time_ns: int = 0
    status: SpanStatus = field(default_factory=SpanStatus.unset)
    attributes: dict = field(default_factory=dict)
    events: list[SpanEvent] = field(default_factory=list)
    links: list[SpanLink] = field(default_factory=list)
    resource: dict = field(default_factory=dict)
