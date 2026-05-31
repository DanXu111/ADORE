"""TraceHook: AgentHook subclass that builds spans from runner lifecycle events."""

from __future__ import annotations

from nanobot.agent.hook import AgentHook, AgentHookContext
from nanobot.tracing.collector import TraceCollector, get_current_collector


class TraceHook(AgentHook):
    def __init__(self) -> None:
        super().__init__(reraise=False)

    async def before_iteration(self, context: AgentHookContext) -> None:
        c = get_current_collector()
        if c is None:
            return
        c.start_iteration(context.iteration)
        c.start_llm_call()

    async def before_execute_tools(self, context: AgentHookContext) -> None:
        c = get_current_collector()
        if c is None:
            return
        c.finish_llm_call(context.usage, context.response)
        for tc in context.tool_calls:
            c.start_tool(tc.name, tc.id, getattr(tc, "arguments", None))

    async def after_iteration(self, context: AgentHookContext) -> None:
        c = get_current_collector()
        if c is None:
            return
        if context.tool_calls:
            c.finish_all_tools(context.tool_results, context.tool_events)
        elif context.response is not None:
            c.finish_llm_call(context.usage, context.response)
        is_terminal = context.stop_reason is not None
        c.finish_iteration(is_terminal=is_terminal, stop_reason=context.stop_reason)
