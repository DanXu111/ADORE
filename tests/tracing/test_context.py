"""Tests for trace context propagation."""

from __future__ import annotations

import asyncio

from nanobot.tracing.context import capture, reset_context, set_context, set_current, get_trace_id


def test_capture_returns_none_when_not_set():
    assert capture() is None


def test_set_and_capture():
    token = set_current("trace-abc", "span-001")
    try:
        snap = capture()
        assert snap is not None
        assert snap.trace_id == "trace-abc"
        assert snap.span_id == "span-001"
    finally:
        reset_context(token)


def test_get_trace_id():
    token = set_current("trace-xyz", "span-002")
    try:
        assert get_trace_id() == "trace-xyz"
    finally:
        reset_context(token)


def test_set_context_from_snapshot():
    t1 = set_current("trace-1", "span-1")
    snap = capture()
    reset_context(t1)
    assert capture() is None
    t2 = set_context(snap)
    try:
        result = capture()
        assert result.trace_id == "trace-1"
        assert result.span_id == "span-1"
    finally:
        reset_context(t2)


async def test_snapshot_capture_restore_pattern():
    """The snapshot capture/restore pattern used for subagent spawning.

    Python 3.11+ propagates contextvars to asyncio tasks, but subagents may
    run in fresh threads or processes where the pattern is still required.
    We test the pattern explicitly: capture in parent → restore in child.
    """
    t1 = set_current("trace-parent", "span-parent")
    try:
        snap = capture()

        async def inner():
            # Explicitly restore from snapshot (even if contextvars
            # propagated, this ensures the correct parent span)
            t_inner = set_context(snap)
            try:
                inner_snap = capture()
                assert inner_snap.trace_id == "trace-parent"
                assert inner_snap.span_id == "span-parent"
            finally:
                reset_context(t_inner)

        await asyncio.create_task(inner())
    finally:
        reset_context(t1)
