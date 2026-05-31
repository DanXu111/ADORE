"""In-memory metrics accumulator for agent tracing."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class MetricsAccumulator:
    turns: int = 0
    iterations: int = 0
    llm_calls: int = 0
    llm_errors: int = 0
    tool_executions: int = 0
    tool_errors: int = 0
    total_prompt_tokens: int = 0
    total_completion_tokens: int = 0
    total_llm_latency_ns: int = 0
    tool_counts: dict[str, int] = field(default_factory=dict)
    model_counts: dict[str, int] = field(default_factory=dict)

    def record_llm_call(self, usage: dict, *, error: bool = False, latency_ns: int = 0) -> None:
        self.llm_calls += 1
        if error:
            self.llm_errors += 1
        self.total_prompt_tokens += usage.get("prompt_tokens", 0)
        self.total_completion_tokens += usage.get("completion_tokens", 0)
        self.total_llm_latency_ns += latency_ns

    def record_tool(self, name: str, *, error: bool = False) -> None:
        self.tool_executions += 1
        if error:
            self.tool_errors += 1
        self.tool_counts[name] = self.tool_counts.get(name, 0) + 1

    def record_model_use(self, model: str) -> None:
        self.model_counts[model] = self.model_counts.get(model, 0) + 1

    def snapshot(self) -> dict:
        calls = max(self.llm_calls, 1)
        return {
            "turns": self.turns,
            "iterations": self.iterations,
            "llm": {
                "calls": self.llm_calls,
                "errors": self.llm_errors,
                "prompt_tokens": self.total_prompt_tokens,
                "completion_tokens": self.total_completion_tokens,
                "avg_latency_ms": round(self.total_llm_latency_ns / calls / 1e6, 2),
            },
            "tools": {
                "total": self.tool_executions,
                "errors": self.tool_errors,
                "by_name": dict(self.tool_counts),
            },
        }
