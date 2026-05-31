"""End-to-end integration tests for tracing system.

Covers: AgentRunner + TraceHook + JsonlTraceStore full pipeline,
and subagent contextvars propagation.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from nanobot.agent.runner import AgentRunSpec, AgentRunner
from nanobot.config.schema import AgentDefaults
from nanobot.providers.base import LLMProvider, LLMResponse, ToolCallRequest
from nanobot.tracing.collector import TraceCollector
from nanobot.tracing.context import capture, get_trace_id, reset_context, set_context, set_current
from nanobot.tracing.store import JsonlTraceStore
from nanobot.tracing.trace_hook import TraceHook

_MAX_TOOL_RESULT_CHARS = AgentDefaults().max_tool_result_chars


async def _drain_writes():
    await asyncio.sleep(0)
    loop = asyncio.get_event_loop()
    tasks = asyncio.all_tasks(loop)
    for t in tasks:
        if t is not asyncio.current_task() and not t.done():
            await t


@pytest.mark.asyncio
async def test_full_pipeline_jsonl_output(tmp_path: Path):
    """End-to-end: AgentRunner + TraceHook + JsonlTraceStore produces valid JSONL."""
    store_path = tmp_path / "traces" / "full.jsonl"
    store = JsonlTraceStore(store_path)
    collector = TraceCollector(
        store, session_key="e2e:1", channel="telegram",
        model="claude-sonnet-4-6", provider_name="anthropic",
    )
    collector.start_turn()

    provider = MagicMock(spec=LLMProvider)
    call_count = {"n": 0}

    async def chat_with_retry(**kwargs):
        call_count["n"] += 1
        if call_count["n"] == 1:
            return LLMResponse(
                content="",
                tool_calls=[
                    ToolCallRequest(id="c1", name="exec", arguments={"command": "ls"}),
                    ToolCallRequest(id="c2", name="read_file", arguments={"path": "out.txt"}),
                ],
                usage={"prompt_tokens": 500, "completion_tokens": 100, "total_tokens": 600},
            )
        return LLMResponse(
            content="Task completed successfully",
            tool_calls=[],
            usage={"prompt_tokens": 300, "completion_tokens": 80, "total_tokens": 380},
            finish_reason="stop",
        )

    provider.chat_with_retry = chat_with_retry
    tools = MagicMock()
    tools.get_definitions.return_value = []
    tools.execute = AsyncMock(return_value="output data")

    runner = AgentRunner(provider)
    result = await runner.run(AgentRunSpec(
        initial_messages=[],
        tools=tools,
        model="claude-sonnet-4-6",
        max_iterations=3,
        max_tool_result_chars=_MAX_TOOL_RESULT_CHARS,
        hook=TraceHook(),
    ))

    collector.finish_turn(stop_reason=result.stop_reason or "completed")
    await _drain_writes()

    assert store_path.exists()
    lines = store_path.read_text().strip().split("\n")
    assert len(lines) == 7  # turn + 2 iterations + 2 llm + 2 tool

    for line in lines:
        span = json.loads(line)
        # Every span must have required fields
        assert "name" in span
        assert "kind" in span
        assert "trace_id" in span
        assert "span_id" in span
        assert "start_time_ns" in span
        assert span["start_time_ns"] > 0
        if span["name"] != "agent.turn":
            assert "parent_span_id" in span
        # All spans should have the same trace_id
        assert span["trace_id"] == collector.trace_id

    # Verify span hierarchy
    spans = [json.loads(line) for line in lines]
    turn = next(s for s in spans if s["name"] == "agent.turn")
    turn_id = turn["span_id"]

    for s in spans:
        if s["name"] == "agent.turn":
            continue
        if s["name"].startswith("agent.iteration"):
            assert s["parent_span_id"] == turn_id

    # Verify turn attributes
    assert turn["attributes"]["turn.iterations"] == 2
    assert turn["attributes"]["turn.channel"] == "telegram"
    assert turn["attributes"]["turn.session_key"] == "e2e:1"
    assert turn["attributes"]["turn.total_prompt_tokens"] == 800
    assert turn["attributes"]["turn.total_completion_tokens"] == 180
    assert "exec" in turn["attributes"]["turn.tools_used"]
    assert "read_file" in turn["attributes"]["turn.tools_used"]


@pytest.mark.asyncio
async def test_subagent_context_propagation():
    """Contextvars snapshot pattern enables parent-child trace linking.

    This tests the capture → set_context → reset_context pattern used
    in subagent.py's spawn() and _run_subagent(). Verifies that:
    1. capture() in parent records the parent's trace_id
    2. set_context(snapshot) in child restores the trace context
    3. The snapshot carries the correct trace_id for linking
    """
    from nanobot.tracing.context import capture, set_context, reset_context

    # Simulate parent setting trace context
    t1 = set_current("parent-trace-id-123", "parent-span-456")
    try:
        snap = capture()
        assert snap is not None
        assert snap.trace_id == "parent-trace-id-123"
        assert snap.span_id == "parent-span-456"

        # Reset parent context
        reset_context(t1)

        # Simulate subagent restoring from snapshot
        t2 = set_context(snap)
        try:
            inner_snap = capture()
            assert inner_snap.trace_id == "parent-trace-id-123"
            assert inner_snap.span_id == "parent-span-456"
        finally:
            reset_context(t2)

        # After reset, context should be clear
        assert capture() is None
    finally:
        # Ensure cleanup even if test fails mid-way
        pass
