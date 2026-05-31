"""Integration tests for TraceHook with AgentRunner.

Verifies span tree structure across various runner lifecycles:
normal tool turn, empty retry, tool error, span attributes, etc.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from nanobot.agent.hook import AgentHookContext
from nanobot.agent.runner import AgentRunSpec, AgentRunner
from nanobot.config.schema import AgentDefaults
from nanobot.providers.base import LLMProvider, LLMResponse, ToolCallRequest
from nanobot.tracing.collector import TraceCollector, get_current_collector
from nanobot.tracing.store import JsonlTraceStore
from nanobot.tracing.trace_hook import TraceHook

_MAX_TOOL_RESULT_CHARS = AgentDefaults().max_tool_result_chars


async def _drain_writes():
    """Await all pending asyncio tasks so span writes complete."""
    await asyncio.sleep(0)
    loop = asyncio.get_event_loop()
    tasks = asyncio.all_tasks(loop)
    for t in tasks:
        if t is not asyncio.current_task() and not t.done():
            await t


@pytest.mark.asyncio
async def test_normal_tool_turn_span_tree(tmp_path: Path):
    """LLM returns tool calls → tools execute → LLM returns final text.

    Expected span tree:
      agent.turn
        agent.iteration.0
          llm.call (finish_reason=tool_calls)
          tool.exec (list_dir)
          tool.exec (read_file)
        agent.iteration.1
          llm.call (finish_reason=stop)
    """
    store = JsonlTraceStore(tmp_path / "traces" / "test.jsonl")
    collector = TraceCollector(
        store, session_key="test:1", channel="test",
        model="test-model", provider_name="test-provider",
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
                    ToolCallRequest(id="call_1", name="list_dir", arguments={"path": "."}),
                    ToolCallRequest(id="call_2", name="read_file", arguments={"path": "f.txt"}),
                ],
                usage={"prompt_tokens": 100, "completion_tokens": 50},
            )
        return LLMResponse(
            content="All done",
            tool_calls=[],
            usage={"prompt_tokens": 80, "completion_tokens": 20},
            finish_reason="stop",
        )

    provider.chat_with_retry = chat_with_retry
    tools = MagicMock()
    tools.get_definitions.return_value = []
    tools.execute = AsyncMock(return_value="tool result")

    runner = AgentRunner(provider)
    result = await runner.run(AgentRunSpec(
        initial_messages=[],
        tools=tools,
        model="test-model",
        max_iterations=3,
        max_tool_result_chars=_MAX_TOOL_RESULT_CHARS,
        hook=TraceHook(),
    ))

    collector.finish_turn(stop_reason=result.stop_reason or "completed")
    await _drain_writes()

    assert result.final_content == "All done"
    lines = store._path.read_text().strip().split("\n")
    spans = [json.loads(line) for line in lines]

    names = {s["name"] for s in spans}
    assert "agent.turn" in names
    assert "agent.iteration.0" in names
    assert "agent.iteration.1" in names
    assert "llm.call" in names
    assert "tool.exec" in names

    # Verify count
    assert len([s for s in spans if s["name"] == "llm.call"]) == 2
    assert len([s for s in spans if s["name"] == "tool.exec"]) == 2


@pytest.mark.asyncio
async def test_tool_error_turn(tmp_path: Path):
    """Tool throws exception, fail_on_tool_error=True → terminal iteration with error."""
    store = JsonlTraceStore(tmp_path / "traces" / "test.jsonl")
    collector = TraceCollector(
        store, session_key="test:2", channel="test",
        model="test-model", provider_name="test-provider",
    )
    collector.start_turn()

    provider = MagicMock(spec=LLMProvider)

    async def chat_with_retry(**kwargs):
        return LLMResponse(
            content="",
            tool_calls=[ToolCallRequest(id="call_bad", name="exec", arguments={"command": "rm"})],
            usage={"prompt_tokens": 100, "completion_tokens": 30},
        )

    provider.chat_with_retry = chat_with_retry
    tools = MagicMock()
    tools.get_definitions.return_value = []
    tools.execute = AsyncMock(side_effect=RuntimeError("permission denied"))

    runner = AgentRunner(provider)
    result = await runner.run(AgentRunSpec(
        initial_messages=[],
        tools=tools,
        model="test-model",
        max_iterations=3,
        max_tool_result_chars=_MAX_TOOL_RESULT_CHARS,
        fail_on_tool_error=True,
        hook=TraceHook(),
    ))

    collector.finish_turn(stop_reason=result.stop_reason or "tool_error")
    await _drain_writes()

    lines = store._path.read_text().strip().split("\n")
    spans = [json.loads(line) for line in lines]

    turn = next(s for s in spans if s["name"] == "agent.turn")
    assert turn["attributes"]["turn.stop_reason"] == "tool_error"


@pytest.mark.asyncio
async def test_llm_span_attributes(tmp_path: Path):
    """Verify llm.call spans contain provider/model/usage/tokens attributes."""
    store = JsonlTraceStore(tmp_path / "traces" / "test.jsonl")
    collector = TraceCollector(
        store, session_key="test:3", channel="test",
        model="claude-sonnet-4-6", provider_name="anthropic",
    )
    collector.start_turn()

    provider = MagicMock(spec=LLMProvider)

    async def chat_with_retry(**kwargs):
        return LLMResponse(
            content="Hello",
            tool_calls=[],
            usage={"prompt_tokens": 1200, "completion_tokens": 300, "total_tokens": 1500},
            finish_reason="stop",
        )

    provider.chat_with_retry = chat_with_retry
    tools = MagicMock()
    tools.get_definitions.return_value = []
    tools.execute = AsyncMock()

    runner = AgentRunner(provider)
    result = await runner.run(AgentRunSpec(
        initial_messages=[],
        tools=tools,
        model="claude-sonnet-4-6",
        max_iterations=1,
        max_tool_result_chars=_MAX_TOOL_RESULT_CHARS,
        temperature=0.7,
        max_tokens=4096,
        hook=TraceHook(),
    ))

    collector.finish_turn(stop_reason=result.stop_reason or "completed")
    await _drain_writes()

    lines = store._path.read_text().strip().split("\n")
    spans = [json.loads(line) for line in lines]
    llm_spans = [s for s in spans if s["name"] == "llm.call"]
    assert len(llm_spans) == 1
    attrs = llm_spans[0]["attributes"]
    assert attrs["llm.provider"] == "anthropic"
    assert attrs["llm.model"] == "claude-sonnet-4-6"
    assert attrs["llm.usage.prompt_tokens"] == 1200
    assert attrs["llm.usage.completion_tokens"] == 300
    assert attrs["llm.usage.total_tokens"] == 1500
    assert attrs["llm.response.finish_reason"] == "stop"
    assert attrs["llm.response.content_length"] == len("Hello")


@pytest.mark.asyncio
async def test_tool_span_attributes(tmp_path: Path):
    """Verify tool.exec spans contain name, call_id, status, result info."""
    store = JsonlTraceStore(tmp_path / "traces" / "test.jsonl")
    collector = TraceCollector(
        store, session_key="test:4", channel="test",
        model="test-model", provider_name="test-provider",
    )
    collector.start_turn()

    provider = MagicMock(spec=LLMProvider)

    async def chat_with_retry(**kwargs):
        return LLMResponse(
            content="",
            tool_calls=[ToolCallRequest(id="call_abc", name="read_file", arguments={"path": "x"})],
            usage={"prompt_tokens": 50, "completion_tokens": 10},
        )

    provider.chat_with_retry = chat_with_retry
    tools = MagicMock()
    tools.get_definitions.return_value = []
    tools.execute = AsyncMock(return_value="file contents here")

    runner = AgentRunner(provider)
    result = await runner.run(AgentRunSpec(
        initial_messages=[],
        tools=tools,
        model="test-model",
        max_iterations=1,
        max_tool_result_chars=_MAX_TOOL_RESULT_CHARS,
        hook=TraceHook(),
    ))

    collector.finish_turn(stop_reason=result.stop_reason or "completed")
    await _drain_writes()

    lines = store._path.read_text().strip().split("\n")
    spans = [json.loads(line) for line in lines]
    tool_spans = [s for s in spans if s["name"] == "tool.exec"]
    assert len(tool_spans) == 1
    attrs = tool_spans[0]["attributes"]
    assert attrs["tool.name"] == "read_file"
    assert attrs["tool.call_id"] == "call_abc"
    assert attrs["tool.status"] == "ok"
    assert attrs["tool.result_length"] == len("file contents here")
    assert attrs["tool.result_preview"] == "file contents here"


@pytest.mark.asyncio
async def test_empty_response_retry(tmp_path: Path):
    """LLM returns empty content → retry → finalization has content.

    Should produce multiple iteration spans."""
    store = JsonlTraceStore(tmp_path / "traces" / "test.jsonl")
    collector = TraceCollector(
        store, session_key="test:5", channel="test",
        model="test-model", provider_name="test-provider",
    )
    collector.start_turn()

    provider = MagicMock(spec=LLMProvider)
    call_count = {"n": 0}

    async def chat_with_retry(**kwargs):
        call_count["n"] += 1
        if call_count["n"] == 1:
            return LLMResponse(content="", tool_calls=[], usage={"prompt_tokens": 10, "completion_tokens": 0})
        return LLMResponse(content="fixed", tool_calls=[], usage={"prompt_tokens": 10, "completion_tokens": 5})

    provider.chat_with_retry = chat_with_retry
    tools = MagicMock()
    tools.get_definitions.return_value = []
    tools.execute = AsyncMock()

    runner = AgentRunner(provider)
    result = await runner.run(AgentRunSpec(
        initial_messages=[],
        tools=tools,
        model="test-model",
        max_iterations=3,
        max_tool_result_chars=_MAX_TOOL_RESULT_CHARS,
        hook=TraceHook(),
    ))

    collector.finish_turn(stop_reason=result.stop_reason or "completed")
    await _drain_writes()

    lines = store._path.read_text().strip().split("\n")
    spans = [json.loads(line) for line in lines]
    it_spans = [s for s in spans if s["name"].startswith("agent.iteration")]
    # At least 2 iterations (empty retry + finalization)
    assert len(it_spans) >= 2


@pytest.mark.asyncio
async def test_trace_hook_no_collector_is_noop(tmp_path: Path):
    """TraceHook with no collector set should not raise errors."""
    provider = MagicMock(spec=LLMProvider)

    async def chat_with_retry(**kwargs):
        return LLMResponse(content="ok", tool_calls=[], usage={})

    provider.chat_with_retry = chat_with_retry
    tools = MagicMock()
    tools.get_definitions.return_value = []
    tools.execute = AsyncMock()

    runner = AgentRunner(provider)
    result = await runner.run(AgentRunSpec(
        initial_messages=[],
        tools=tools,
        model="test-model",
        max_iterations=1,
        max_tool_result_chars=_MAX_TOOL_RESULT_CHARS,
        hook=TraceHook(),
    ))
    assert result.final_content == "ok"
    # No collector was set → TraceHook should be a no-op, no crash


@pytest.mark.asyncio
async def test_iteration_terminal_flag(tmp_path: Path):
    """Terminal iterations should have stop_reason set; non-terminal should not."""
    store = JsonlTraceStore(tmp_path / "traces" / "test.jsonl")
    collector = TraceCollector(
        store, session_key="test:6", channel="test",
        model="test-model", provider_name="test-provider",
    )
    collector.start_turn()

    provider = MagicMock(spec=LLMProvider)
    call_count = {"n": 0}

    async def chat_with_retry(**kwargs):
        call_count["n"] += 1
        if call_count["n"] == 1:
            return LLMResponse(
                content="",
                tool_calls=[ToolCallRequest(id="c1", name="list_dir", arguments={})],
                usage={"prompt_tokens": 50, "completion_tokens": 20},
            )
        return LLMResponse(content="done", tool_calls=[], usage={"prompt_tokens": 30, "completion_tokens": 10})

    provider.chat_with_retry = chat_with_retry
    tools = MagicMock()
    tools.get_definitions.return_value = []
    tools.execute = AsyncMock(return_value="result")

    runner = AgentRunner(provider)
    result = await runner.run(AgentRunSpec(
        initial_messages=[],
        tools=tools,
        model="test-model",
        max_iterations=3,
        max_tool_result_chars=_MAX_TOOL_RESULT_CHARS,
        hook=TraceHook(),
    ))

    collector.finish_turn(stop_reason=result.stop_reason or "completed")
    await _drain_writes()

    lines = store._path.read_text().strip().split("\n")
    spans = [json.loads(line) for line in lines]
    it_spans = sorted(
        [s for s in spans if s["name"].startswith("agent.iteration")],
        key=lambda s: s["attributes"]["iteration.index"],
    )
    assert len(it_spans) == 2
    # First iteration: had tool calls, not terminal
    assert it_spans[0]["attributes"]["iteration.is_terminal"] is False
    # Second iteration: no tool calls, terminal
    assert it_spans[1]["attributes"]["iteration.is_terminal"] is True
    assert it_spans[1]["attributes"]["iteration.stop_reason"] == "completed"
